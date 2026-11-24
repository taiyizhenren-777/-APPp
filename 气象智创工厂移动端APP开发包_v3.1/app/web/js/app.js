import { ROUTES } from "./routes.js";
import { render } from "./router.js";
import * as api from "./api.js";
import { el, toast, fmtBytes } from "./ui.js";
import { initAssistant } from "./assistant.js";
import { showAuth } from "./auth.js";
import { state, setBootstrap, markSaved } from "./store.js";
import { applyTheme, setUnit } from "./prefs.js";

const GROUPS = ["看", "数据", "建", "系统"];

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
    const timer = setTimeout(dismissLaunch, 2150);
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
    "/studio": "◇", "/home": "⌂", "/plan": "✓", "/cockpit": "◉", "/bizapp": "⚑",
    "/docs": "⌑", "/search": "⌕", "/net": "↯", "/datasets": "▤", "/generate": "✦", "/components": "▦",
    "/workflow": "⇄", "/preview": "▷", "/logs": "≡", "/settings": "⚙",
  };
  const primary = new Set(["/studio", "/home", "/cockpit", "/datasets"]);
  for (const route of ROUTES.filter(route => primary.has(route.path))) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "bottom-btn";
    button.dataset.path = route.path;
    button.innerHTML = `<span>${icons[route.path] || "•"}</span>${route.title}`;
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
    onclick: () => dialog.showModal() }, [el("span", { text: "···", "aria-hidden": "true" }), "更多"]);
  bar.append(more);
  document.body.append(bar, dialog);
}

function buildNav() {
  const nav = document.getElementById("nav");
  nav.innerHTML = "";
  for (const group of GROUPS) {
    const wrap = document.createElement("div");
    wrap.className = "nav-group";
    const label = document.createElement("span");
    label.className = "nav-label";
    label.textContent = group;
    wrap.appendChild(label);
    for (const route of ROUTES.filter((item) => item.group === group)) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "nav-btn";
      btn.dataset.path = route.path;
      btn.textContent = route.title;
      btn.addEventListener("click", () => {
        location.hash = "#" + route.path;
      });
      wrap.appendChild(btn);
    }
    nav.appendChild(wrap);
  }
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
    const node = document.getElementById("statusNet");
    const versionNode = document.getElementById("statusVersion");
    if (versionNode) versionNode.textContent = "v" + ((state.bootstrap?.app?.version) || "?");
    const netChip = document.getElementById("btnNet");
    if (netChip) {
      netChip.textContent = netOn ? (llm.ready ? "联网 · AI 在线" : "联网可用") : "联网关闭";
      netChip.title = netOn ? "点击打开联网中心" : "联网开关已关闭，点击开启";
    }
    if (node) {
      if (llm.ready && netOn) {
        node.textContent = "在线";
        node.className = "ok";
      } else if (llm.ready) {
        node.textContent = "AI 在线 · 联网关闭";
        node.className = "warn";
      } else if (netOn) {
        node.textContent = "联网可用 · AI 未配置";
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
  if (!location.hash || location.hash.startsWith("#/studio") ||
      window.matchMedia("(max-width: 900px)").matches) {
    document.getElementById("assistant")?.classList.add("collapsed");
  }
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
