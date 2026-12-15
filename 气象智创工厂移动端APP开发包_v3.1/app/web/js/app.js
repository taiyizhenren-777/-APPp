import { ROUTES } from "./routes.js";
import { render } from "./router.js";
import * as api from "./api.js";
import { el, toast, fmtBytes } from "./ui.js";
import { initAssistant } from "./assistant.js";
import { showAuth } from "./auth.js";
import { state, setBootstrap, markSaved } from "./store.js";
import { applyTheme, setUnit } from "./prefs.js";

const GROUPS = { 看: "观测", 数据: "数据", 建: "开发", 系统: "系统" };

window.__APP__ = state;

const PARAMS = new URLSearchParams(location.search);
const NO_LAUNCH = PARAMS.has("selftest") || PARAMS.has("nolaunch");

function dismissLaunch() {
  const launch = document.getElementById("launchScreen");
  if (!launch || launch.classList.contains("done")) return;
  launch.classList.add("done");
  setTimeout(() => launch.remove(), 600);
}

if (NO_LAUNCH) {
  document.getElementById("launchScreen")?.remove();
} else {
  const launch = document.getElementById("launchScreen");
  if (launch) {
    const timer = setTimeout(dismissLaunch, window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 950);
    launch.addEventListener("click", () => {
      clearTimeout(timer);
      dismissLaunch();
    });
  }
}

function buildBottomNav() {
  if (document.getElementById("bottomNav")) return;
  const bar = document.createElement("nav");
  bar.id = "bottomNav";
  bar.className = "bottom-nav";
  const icons = {
    "/studio": "M4 20L14 10M4 16L8 20M17 3L18 6L21 7L18 8L17 11L16 8L13 7L16 6ZM6 4V10M3 7H9M18 15V21M15 18H21",
    "/home": "M3 10L12 3L21 10V20H15V14H9V20H3Z",
    "/cockpit": "M4 19A10 10 0 1 1 20 19ZM12 14L17 9M11 14A1 1 0 1 0 13 14A1 1 0 1 0 11 14",
    "/datasets": "M4 6C4 2 20 2 20 6S4 10 4 6V18C4 22 20 22 20 18V6M4 12C4 16 20 16 20 12",
    more: "M4 5H10V11H4ZM14 5H20V11H14ZM4 15H10V21H4ZM14 15H20V21H14Z",
  };
  function glyph(id) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", icons[id]);
    svg.append(path);
    return svg;
  }
  const primary = new Set(["/studio", "/home", "/cockpit", "/datasets"]);
  for (const route of ROUTES.filter(route => primary.has(route.path))) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "bottom-btn";
    button.dataset.path = route.path;
    button.append(glyph(route.path), route.title);
    button.addEventListener("click", () => {
      location.hash = "#" + route.path;
    });
    bar.appendChild(button);
  }
  const dialog = el("dialog", { class: "mobile-route-menu", "aria-label": "更多页面" });
  const links = ROUTES.filter(route => !primary.has(route.path)).map(route =>
    el("a", { href: "#" + route.path, text: route.title, onclick: () => dialog.close() }));
  dialog.append(el("div", { class: "mobile-menu-head" }, [
    el("strong", { text: "更多页面" }), el("button", { class: "btn", text: "关闭", onclick: () => dialog.close() }),
  ]), el("nav", { "aria-label": "其他页面" }, links));
  const more = el("button", { type: "button", class: "bottom-btn", id: "bottomMore", "aria-haspopup": "dialog",
    onclick: () => dialog.showModal() }, [glyph("more"), "更多"]);
  bar.append(more);
  document.body.append(bar, dialog);
}

function buildNav() {
  const nav = document.getElementById("nav");
  nav.innerHTML = "";
  const primary = ["/studio", "/cockpit", "/datasets", "/components", "/workflow"];
  const other = el("details", { class: "nav-more" });
  const menu = el("div", { class: "route-menu" });
  const trigger = el("summary", { text: "更多" });
  function link(route) {
    return el("button", {
      type: "button", class: "nav-btn", "data-path": route.path, text: route.title,
      onclick: () => {
        other.open = false;
        location.hash = "#" + route.path;
      },
    });
  }
  for (const path of primary) nav.append(link(ROUTES.find(r => r.path === path)));
  for (const [key, title] of Object.entries(GROUPS)) {
    const items = ROUTES.filter(route => route.group === key && !primary.includes(route.path));
    menu.append(el("div", { class: "nav-group" }, [
      el("strong", { class: "nav-label", text: title }), ...items.map(link),
    ]));
  }
  other.append(trigger, menu);
  nav.append(other);
  document.addEventListener("pointerdown", event => {
    if (!other.contains(event.target)) other.open = false;
  });
  other.addEventListener("keydown", event => {
    if (event.key === "Escape") { other.open = false; trigger.focus(); }
  });
  other.addEventListener("focusout", event => {
    if (!other.contains(event.relatedTarget)) other.open = false;
  });
}

function applyBootstrap() {
  const data = state.bootstrap;
  const chip = document.getElementById("btnCurrentDataset");
  if (data?.current_dataset) {
    chip.textContent = data.current_dataset.name;
    chip.title = `当前数据集：${data.current_dataset.name}`;
  } else {
    chip.textContent = "未选择数据";
    chip.title = "还没有设置当前数据集";
  }
  const storage = document.getElementById("statusStorage");
  if (storage) storage.textContent = "存储正常";
  if (data?.today) {
    document.getElementById("statusSaved").textContent = "今天 " + data.today;
  }
}

function bindShell() {
  document.getElementById("btnCurrentDataset").addEventListener("click", () => {
    location.hash = "#/datasets";
  });
  document.getElementById("btnAssistant").addEventListener("click", toggleAssistant);
  document.getElementById("btnAssistantClose").addEventListener("click", toggleAssistant);
  document.getElementById("btnBackup").addEventListener("click", runBackup);
  document.getElementById("btnNet")?.addEventListener("click", () => { location.hash = "#/net"; });
  const userBtn = document.getElementById("btnUser");
  if (state.user) {
    userBtn.hidden = false;
    userBtn.textContent = state.user.username + (state.user.role === "owner" ? " · 管理员" : "");
    userBtn.title = "退出登录";
    userBtn.addEventListener("click", async () => {
      if (!confirm("退出登录？")) return;
      try {
        await api.post("/api/auth/logout", {});
      } catch (err) {
        /* ignore */
      }
      location.reload();
    });
  }
}

function toggleAssistant() {
  document.getElementById("assistant").classList.toggle("collapsed");
}

async function runBackup() {
  const button = document.getElementById("btnBackup");
  if (!button || button.disabled) return;
  const label = button.textContent;
  button.disabled = true;
  button.textContent = "备份中…";
  try {
    const result = await api.post("/api/backup", {});
    toast(`已备份：${result.name}（${fmtBytes(result.size)}）`, "ok", 4500);
    const link = document.createElement("a");
    link.href = `/api/backups/${encodeURIComponent(result.name)}/download`;
    link.download = result.name;
    document.body.appendChild(link);
    link.click();
    link.remove();
  } catch (err) {
    toast(err.message, "error", 6000);
  } finally {
    button.disabled = false;
    button.textContent = label;
  }
}

async function refreshBootstrap() {
  try {
    setBootstrap(await api.get("/api/bootstrap"));
    applyBootstrap();
    applyTheme(state.bootstrap?.settings?.theme || "dark");
    setUnit(state.bootstrap?.settings?.units || "ms");
    const config = await api.get("/api/settings");
    const llm = config.llm || {};
    const network = llm.network || {};
    const netOn = Object.values(network).some(Boolean);
    const localAI = llm.ready && /^https?:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?=[:/]|$)/i.test(llm.resolved_endpoint);
    const node = document.getElementById("statusNet");
    const versionNode = document.getElementById("statusVersion");
    if (versionNode) versionNode.textContent = "v" + ((state.bootstrap?.app?.version) || "?");
    const netChip = document.getElementById("btnNet");
    if (netChip) {
      netChip.textContent = localAI && !netOn ? "本地 AI" : netOn ? (llm.ready ? "已配置 AI" : "联网已启用") : "联网关闭";
      netChip.title = netOn ? "点击打开联网中心" : "联网开关已关闭，点击开启";
    }
    if (node) {
      if (localAI && !netOn) {
        node.textContent = "本地 AI 已配置 · 联网工具关闭";
        node.className = "ok";
      } else if (llm.ready && netOn) {
        node.textContent = "已配置 AI";
        node.className = "ok";
      } else if (llm.ready) {
        node.textContent = "已配置 AI · 联网关闭";
        node.className = "warn";
      } else if (netOn) {
        node.textContent = "联网已启用 · AI 未配置";
        node.className = "warn";
      } else {
        node.textContent = "离线";
        node.className = "";
      }
    }
    const storageNode = document.getElementById("statusStorage");
    if (storageNode) {
      try {
        const info = await api.get("/api/storage");
        storageNode.textContent = "存储正常 · " + fmtBytes(info.total_bytes);
      } catch (err) { storageNode.textContent = "存储异常"; }
    }
  } catch (err) {
    toast("初始化失败：" + err.message, "error", 5000);
  }
}

async function runSelftest() {
  const results = [];
  const errors = [];
  window.addEventListener("error", (event) => errors.push(event.message));

  for (const route of ROUTES) {
    const host = document.createElement("div");
    try {
      const cleanup = await route.page.mount(host, { params: {} });
      if (!host.childElementCount) throw new Error("空页面");
      if (typeof cleanup === "function") await cleanup();
      results.push("OK " + route.path);
    } catch (err) {
      results.push(`FAIL ${route.path} ${err.message}`);
    }
  }

  const failures = results.filter((item) => item.startsWith("FAIL")).concat(errors.map((item) => "ERR " + item));
  const box = document.createElement("div");
  box.id = "selftest-result";
  box.textContent = failures.length
    ? "SELFTEST FAIL " + failures.join(" | ")
    : "SELFTEST OK " + results.length;
  document.body.appendChild(box);
}

let started = false;

async function startApp(user) {
  if (started) return;
  started = true;
  state.user = user;
  applyTheme(state.bootstrap?.settings?.theme || "dark");
  setUnit(state.bootstrap?.settings?.units || "ms");
  document.body.classList.remove("auth-mode");
  document.getElementById("authScreen")?.remove();
  document.getElementById("assistant")?.classList.add("collapsed");
  buildNav();
  buildBottomNav();
  bindShell();
  await refreshBootstrap();
  try {
    await initAssistant();
  } catch (err) {
    console.warn("assistant init failed", err);
  }

  if (!location.hash) {
    history.replaceState(null, "", "#/studio");
  }
  window.addEventListener("hashchange", () => {
    render();
  });

  await render();

  if (new URLSearchParams(location.search).get("selftest") === "1") {
    await runSelftest();
  }

  if ("serviceWorker" in navigator && location.protocol !== "file:" && !NO_LAUNCH) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}

function showConnectionError(err) {
  const view = document.getElementById("view");
  if (!view) return;
  view.innerHTML = "";
  const box = document.createElement("div");
  box.className = "page-error";
  const title = document.createElement("div");
  title.textContent = "连不上服务器";
  const detail = document.createElement("div");
  detail.className = "small muted";
  detail.textContent = (err && err.message) || "请检查网络后重试";
  const retry = document.createElement("button");
  retry.className = "btn primary";
  retry.textContent = "重新连接";
  retry.addEventListener("click", () => location.reload());
  box.appendChild(title); box.appendChild(detail); box.appendChild(retry);
  view.appendChild(box);
}

async function boot() {
  try {
    const me = await api.get("/api/auth/me");
    await startApp(me.user);
  } catch (err) {
    if (err && err.status === 401) {
      showAuth(async (user) => { await startApp(user); });
    } else {
      showConnectionError(err);
    }
  }
}

boot();

export { refreshBootstrap, markSaved };
