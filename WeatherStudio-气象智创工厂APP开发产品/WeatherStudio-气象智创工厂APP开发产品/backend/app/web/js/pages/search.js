import * as api from "../api.js";
import { el, toast } from "../ui.js";

export default {
  title: "联网搜索",
  async mount(root, ctx) {
    const page = el("div", { class: "page" });
    root.appendChild(page);
    const ui = { query: (ctx?.params?.q) || "", provider: "auto", providers: [],
      results: null, error: "", busy: false, history: loadHistory(),
      favorites: loadFavorites(), filter: "all", status: null };

    try {
      const info = await api.get("/api/search/providers");
      ui.providers = info.providers || [];
      ui.provider = info.provider || "auto";
      try { ui.status = await api.get("/api/net/status"); } catch (err) { ui.status = null; }
    } catch (err) { ui.error = err.message; }

    draw();
    if (ui.query) runSearch(ui.query);

    async function runSearch(text) {
      const query = (text || "").trim();
      if (!query) { toast("请输入要搜索的内容", "error"); return; }
      ui.query = query;
      try { history.replaceState(null, "", "#/search?q=" + encodeURIComponent(query)); } catch (err) {}
      ui.busy = true; ui.error = ""; ui.results = null; draw();
      try {
        const params = new URLSearchParams({ q: query, limit: "10" });
        if (ui.provider !== "auto") params.set("provider", ui.provider);
        const data = await api.get("/api/search?" + params.toString());
        if (!data.enabled) ui.error = data.reason || "联网搜索已关闭";
        else { ui.results = data; remember(query); }
      } catch (err) { ui.error = err.message; }
      finally { ui.busy = false; draw(); }
    }

    function draw() {
      page.innerHTML = "";
      page.appendChild(buildHead());
      page.appendChild(buildHealthCard());
      page.appendChild(buildBar());
      if (ui.busy) page.appendChild(el("div", { class: "card search-loading" }, [
        el("div", { class: "spinner" }), el("span", { text: "正在联网搜索…" })]));
      else if (ui.error) page.appendChild(buildError());
      else if (ui.results) page.appendChild(buildResults());
      else page.appendChild(buildEmpty());
    }

    function buildHead() {
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "联网搜索" }),
          el("p", { class: "page-desc", text: "不填 AI Key 也能用：直接搜索、点开结果、导入数据集。" }),
        ]),
        el("div", { class: "toolbar" }, [el("a", { class: "btn", href: "#/net", text: "联网诊断" })]),
      ]);
    }

    function buildHealthCard() {
      const s = ui.status || {};
      const text = s.enabled
        ? `联网已开启 · 搜索源 ${s.search_provider === "auto" ? "自动" : (s.search_provider || "自动")} · 代理 ${s.proxy ? "已设置" : "未设置"}`
        : "联网搜索已关闭，请到联网中心开启";
      return el("div", { class: "card" }, [
        el("div", { class: "card-head" }, [
          el("h3", { class: "card-title", text: "搜索状态" }),
          el("a", { class: "small", href: "#/net", text: "联网中心 ↗" }),
        ]),
        el("div", { class: "small muted", text }),
      ]);
    }

    function buildBar() {
      const input = el("input", { class: "input search-input", id: "searchInput", value: ui.query,
        placeholder: "输入关键词，例如：低空经济 气象 政策 / 青岛 风切变 案例" });
      input.addEventListener("keydown", (event) => { if (event.key === "Enter") runSearch(input.value); });
      const provider = el("select", { class: "input", style: "max-width:150px" },
        [option("auto", "自动", ui.provider)].concat(
          ui.providers.map((item) => option(item.id, item.name, ui.provider))));
      provider.addEventListener("change", () => { ui.provider = provider.value; });
      const button = el("button", { class: "btn primary", text: "搜索" });
      button.addEventListener("click", () => runSearch(input.value));
      return el("div", { class: "card search-bar-card" }, [
        el("div", { class: "search-bar" }, [input, provider, button]),
      ]);
    }

    function buildError() {
      return el("div", { class: "card" }, [
        el("div", { class: "llm-result error", text: ui.error }),
        el("div", { class: "toolbar", style: "margin-top:10px" }, [
          el("a", { class: "btn", href: "#/net", text: "打开联网中心诊断" }),
          el("button", { class: "btn", text: "重试", onclick: () => runSearch(ui.query) }),
        ]),
      ]);
    }

    function buildResults() {
      const data = ui.results;
      const all = data.results || [];
      const filtered = all.filter((item) => {
        if (ui.filter === "favorite") return ui.favorites.some((fav) => fav.url === item.url);
        if (ui.filter === "all") return true;
        return item.source === ui.filter;
      });
      const list = el("div", { class: "search-results" });
      const filters = el("div", { class: "chip-row" }, [
        ["all", "全部"], ["favorite", "收藏"], ...ui.providers.map((item) => [item.id, item.name]),
      ].map(([id, label]) => el("button", {
        class: `chip ${ui.filter === id ? "active" : ""}`, text: label,
        onclick: () => { ui.filter = id; draw(); },
      })));
      for (const item of filtered) {
        list.appendChild(el("div", { class: "search-item" }, [
          el("div", { class: "search-title" }, [
            el("a", { href: item.url, target: "_blank", rel: "noopener noreferrer", text: item.title }),
          ]),
          el("div", { class: "search-url mono", text: `${safeHost(item.url)} · ${sourceName(item.source)}` }),
          item.snippet ? el("p", { class: "search-snippet", text: item.snippet }) : null,
          el("div", { class: "search-actions" }, [
            el("a", { class: "btn sm", href: item.url, target: "_blank",
              rel: "noopener noreferrer", text: "打开" }),
            el("button", { class: "btn sm", text: "复制链接", onclick: () => copyText(item.url) }),
            el("button", { class: "btn sm", text: "导入为数据集", onclick: () => importUrl(item.url) }),
            el("button", { class: `btn sm fav-btn ${isFavorite(item.url) ? "active" : ""}`,
              text: isFavorite(item.url) ? "★ 已收藏" : "☆ 收藏",
              onclick: () => { toggleFavorite(item); ui.favorites = loadFavorites(); draw(); } }),
          ]),
        ]));
      }
      return el("div", {}, [
        el("div", { class: "search-summary small muted", text:
          `“${data.query}” 共 ${data.results.length} 条 · ${data.provider_name} · ${data.took_ms} ms` }),
        data.errors && data.errors.length
          ? el("div", { class: "llm-result", text: "部分服务商失败：" + data.errors.join("；") })
          : null,
        list,
      ]);
    }

    function buildEmpty() {
      const box = el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "试试这些" }),
        el("div", { class: "chip-row" }, ["低空经济 气象 政策", "青岛 风切变 案例",
          "港口 大风 预警", "风电场 功率预测 方法", "Open-Meteo 数据说明"]
          .map((text) => el("button", { class: "chip", text,
            onclick: () => { ui.query = text; runSearch(text); } }))),
      ]);
      if (ui.favorites.length) {
        box.appendChild(el("h3", { class: "card-title", style: "margin-top:14px", text: "我的收藏" }));
        box.appendChild(el("div", { class: "chip-row" }, ui.favorites.slice(0, 8).map((item) =>
          el("a", { class: "chip", href: item.url, target: "_blank",
            rel: "noopener noreferrer", text: item.title }))));
      }
      if (ui.history.length) {
        box.appendChild(el("h3", { class: "card-title", style: "margin-top:14px", text: "最近搜索" }));
        box.appendChild(el("div", { class: "chip-row" }, ui.history.map((text) =>
          el("button", { class: "chip", text, onclick: () => { ui.query = text; runSearch(text); } }))));
      }
      return box;
    }
  },
};

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}

function safeHost(url) {
  try { return new URL(url).host; } catch (err) { return url.slice(0, 40); }
}

function sourceName(id) {
  return { baidu: "百度", bing: "Bing", duckduckgo: "DuckDuckGo",
    so360: "360 搜索", wikipedia: "维基百科" }[id] || id;
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); toast("已复制链接", "ok"); }
  catch (err) { toast("复制失败，请手动选择", "error"); }
}

async function importUrl(url) {
  try {
    const result = await api.post("/api/search/import", { url });
    toast(`已导入：${result.dataset.name}（${result.dataset.rows} 行）`, "ok", 4500);
  } catch (err) { toast(err.message, "error", 5000); }
}

function loadHistory() {
  try { return JSON.parse(localStorage.getItem("ws_search_history") || "[]").slice(0, 8); }
  catch (err) { return []; }
}

function remember(query) {
  try {
    const items = loadHistory().filter((item) => item !== query);
    items.unshift(query);
    localStorage.setItem("ws_search_history", JSON.stringify(items.slice(0, 8)));
  } catch (err) {}
}

function loadFavorites() {
  try { return JSON.parse(localStorage.getItem("ws_search_favorites") || "[]"); }
  catch (err) { return []; }
}

function saveFavorites(items) {
  try { localStorage.setItem("ws_search_favorites", JSON.stringify(items.slice(0, 100))); }
  catch (err) {}
}

function isFavorite(url) {
  return loadFavorites().some((item) => item.url === url);
}

function toggleFavorite(item) {
  const items = loadFavorites();
  const index = items.findIndex((entry) => entry.url === item.url);
  if (index >= 0) items.splice(index, 1);
  else items.unshift({ title: item.title, url: item.url, source: item.source });
  saveFavorites(items);
  toast(index >= 0 ? "已取消收藏" : "已收藏", "ok");
}
