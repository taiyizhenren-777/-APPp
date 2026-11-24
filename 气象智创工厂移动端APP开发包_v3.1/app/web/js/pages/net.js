import * as api from "../api.js";
import { el, toast } from "../ui.js";
import { formatWind } from "../prefs.js";

export default {
  title: "联网中心",
  async mount(root) {
    const page = el("div", { class: "page" });
    root.appendChild(page);
    const ui = { status: null, probe: null, city: "青岛", provider: "auto",
      proxy: "", hasQweather: false, searchProvider: "auto",
      net: { weather: true, literature: true, datasource: true, search: true }, el: {} };

    async function load() {
      ui.status = await api.get("/api/net/status");
      ui.city = ui.status.city || "青岛";
      ui.provider = ui.status.provider || "auto";
      ui.proxy = ui.status.proxy || "";
      ui.hasQweather = Boolean(ui.status.qweather_key);
      ui.searchProvider = ui.status.search_provider || "auto";
      const cfg = await api.get("/api/settings");
      ui.net = (cfg.llm || {}).network || ui.net;
    }

    async function reload() { await load(); draw(); }

    function draw() {
      page.innerHTML = "";
      page.appendChild(buildHead());
      page.appendChild(buildSearchCard());
      page.appendChild(buildStatusCard());
      page.appendChild(buildProbeCard());
      page.appendChild(buildDataCard());
      page.appendChild(buildConfigCard());
    }

    function buildHead() {
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "联网中心" }),
          el("p", { class: "page-desc",
            text: "联网与 AI 完全独立：不填 Key、不开助手也能取数；这里能看到卡在哪一步。" }),
        ]),
        el("div", { class: "toolbar" }, [
          el("button", { class: "btn primary", text: "立即测试连通性", onclick: runProbe }),
        ]),
      ]);
    }

    function buildSearchCard() {
      const input = el("input", { class: "input search-input", id: "netSearchInput",
        placeholder: "输入关键词联网搜索：政策、案例、论文、新闻…" });
      const go = () => {
        const text = input.value.trim();
        if (text) location.hash = "#/search?q=" + encodeURIComponent(text);
      };
      input.addEventListener("keydown", (event) => { if (event.key === "Enter") go(); });
      return el("div", { class: "card" }, [
        el("div", { class: "card-head" }, [
          el("h3", { class: "card-title", text: "联网搜索" }),
          el("a", { class: "small", href: "#/search", text: "打开完整搜索页 ↗" }),
        ]),
        el("div", { class: "search-bar" }, [
          input, el("button", { class: "btn primary", text: "搜索", onclick: go }),
        ]),
      ]);
    }

    function buildStatusCard() {
      const s = ui.status || {};
      return el("div", { class: `card net-status ${s.has_cache ? "ok" : "warn"}` }, [
        el("div", { class: "card-head" }, [
          el("h3", { class: "card-title", text: "状态" }),
          el("span", { class: `tag ${s.enabled ? "green" : "amber"}`,
            text: s.enabled ? "联网已开启" : "联网已关闭" }),
        ]),
        el("div", { class: "stat-row" }, [
          stat("当前城市", s.city || "—"),
          stat("数据源", s.provider === "auto" ? "自动回退" : (s.provider || "自动回退")),
          stat("上次成功", s.last_success ? s.last_success.replace("T", " ") : "还没有成功记录"),
          stat("缓存", s.has_cache ? "有" : "无"),
          stat("代理", s.proxy ? "已设置" : "未设置"),
          stat("和风 Key", s.qweather_key ? "已保存" : "未配置"),
        ]),
      ]);
    }

    function buildProbeCard() {
      const card = el("div", { class: "card" });
      card.appendChild(el("div", { class: "card-head" }, [
        el("h3", { class: "card-title", text: "连通性诊断" }),
        el("span", { class: "small muted", text: "DNS → TCP → HTTPS 逐层检查" }),
      ]));
      const box = el("div", { id: "probeResult" });
      ui.el.probe = box;
      if (ui.probe) renderProbe(box, ui.probe);
      else box.appendChild(el("div", { class: "empty", text: "点右上角「立即测试连通性」。" }));
      card.appendChild(box);
      return card;
    }

    function renderProbe(box, data) {
      box.innerHTML = "";
      const verdict = data.verdict || {};
      box.appendChild(el("div", { class: `verdict ${verdict.level || ""}`,
        text: (verdict.level === "ok" ? "✓ " : "! ") + (verdict.message || "") }));
      const rows = (data.items || []).map((item) => el("tr", {}, [
        el("td", {}, [el("div", { class: "small", text: item.name }),
          el("div", { class: "small muted mono", text: (item.addresses || []).join(", ") || "—" })]),
        el("td", { class: "num mono", text: item.dns_ms == null ? "—" : item.dns_ms + "ms" }),
        el("td", { class: "num mono", text: item.tcp_ms == null ? "—" : item.tcp_ms + "ms" }),
        el("td", { class: "num mono", text: item.ms == null ? "—" : item.ms + "ms" }),
        el("td", {}, [el("span", { class: `tag ${item.ok ? "green" : "amber"}`,
          text: item.skipped ? "跳过" : (item.ok ? "通" : "不通") })]),
        el("td", { class: "small muted", text: item.error || item.snippet || "" }),
      ]));
      box.appendChild(el("div", { class: "table-wrap", style: "margin-top:8px" }, [
        el("table", { class: "table" }, [
          el("thead", {}, [el("tr", {}, ["目标", "DNS", "TCP", "HTTPS", "结果", "说明"]
            .map((text) => el("th", { text })))]),
          el("tbody", {}, rows),
        ]),
      ]));
    }

    async function runProbe() {
      const box = ui.el.probe;
      if (!box) return;
      box.innerHTML = "";
      box.appendChild(el("div", { class: "empty", text: "正在测试（最长约 40 秒）…" }));
      try {
        ui.probe = await api.get("/api/net/probe?timeout=8");
        renderProbe(box, ui.probe);
      } catch (err) {
        box.innerHTML = "";
        box.appendChild(el("div", { class: "llm-result error", text: err.message }));
      }
    }

    function buildDataCard() {
      const cityInput = el("input", { class: "input", style: "max-width:180px", value: ui.city });
      const providerSelect = el("select", { class: "input", style: "max-width:200px" }, [
        option("auto", "自动回退（推荐）", ui.provider),
        ...(ui.status?.providers || []).map((item) =>
          option(item.id, item.name + (item.needs_key ? "（需 Key）" : ""), ui.provider)),
      ]);
      const pull = el("button", { class: "btn primary", text: "拉取实况" });
      const importBtn = el("button", { class: "btn", text: "拉取 48h 风温入库" });
      const out = el("div", { class: "net-result" });
      pull.addEventListener("click", async () => {
        pull.disabled = true;
        pull.textContent = "拉取中…";
        out.innerHTML = "";
        try {
          const query = `?city=${encodeURIComponent(cityInput.value.trim())}&force=1`
            + (providerSelect.value !== "auto" ? `&provider=${providerSelect.value}` : "");
          const result = await api.get("/api/live/weather" + query);
          if (!result.enabled) {
            out.appendChild(el("div", { class: "llm-result error", text: result.reason || "联网已关闭" }));
          } else {
            const w = result.weather;
            out.appendChild(el("div", { class: "llm-result ok" }, [
              el("div", { text: w.stale ? `⚠ 缓存数据（${w.fetched_at || ""}）` : `✓ ${w.place.name} · ${w.time || ""}` }),
              el("div", { class: "net-stats" }, [
                stat("气温", fmt(w.temperature, "°C")),
                stat("10m 风", formatWind(w.wind_speed_10m)),
                stat("阵风", formatWind(w.gust)),
                stat("湿度", fmt(w.humidity, "%", 0)),
              ]),
            ]));
          }
        } catch (err) {
          out.appendChild(el("div", { class: "llm-result error", text: err.message }));
        } finally {
          pull.disabled = false;
          pull.textContent = "拉取实况";
        }
      });
      importBtn.addEventListener("click", async () => {
        importBtn.disabled = true;
        try {
          const result = await api.post("/api/datasets/import-city", { city: cityInput.value.trim() });
          toast(`已入库：${result.dataset.name}（${result.hours} 小时）`, "ok", 4500);
        } catch (err) {
          toast(err.message, "error", 5000);
        } finally {
          importBtn.disabled = false;
        }
      });
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "取数" }),
        el("div", { class: "toolbar" }, [cityInput, providerSelect, pull, importBtn]),
        out,
      ]);
    }

    function buildConfigCard() {
      const provider = el("select", { class: "input" }, [
        option("auto", "自动回退（推荐）", ui.provider),
        ...(ui.status?.providers || []).map((item) => option(item.id, item.name, ui.provider)),
      ]);
      const searchProvider = el("select", { class: "input" }, [
        option("auto", "自动（Bing → DuckDuckGo → 360 → 百度）", ui.searchProvider),
        ...[["bing", "Bing"], ["duckduckgo", "DuckDuckGo"], ["so360", "360 搜索"],
            ["baidu", "百度"], ["wikipedia", "维基百科"]].map(([id, name]) =>
          option(id, name, ui.searchProvider)),
      ]);
      const proxy = el("input", { class: "input", value: ui.proxy,
        placeholder: "例如 http://127.0.0.1:7890" });
      const qkey = el("input", { class: "input", type: "password",
        placeholder: ui.hasQweather ? "已保存，留空表示不修改" : "和风天气 Key" });
      const saveBtn = el("button", { class: "btn primary", text: "保存联网配置" });
      saveBtn.addEventListener("click", async () => {
        saveBtn.disabled = true;
        try {
          const payload = { provider: provider.value, proxy: proxy.value.trim(),
                            search_provider: searchProvider.value };
          if (qkey.value.trim()) payload.qweather_key = qkey.value.trim();
          await api.put("/api/net/settings", payload);
          toast("已保存", "ok");
          await reload();
        } catch (err) {
          toast(err.message, "error", 5000);
        } finally {
          saveBtn.disabled = false;
        }
      });
      const row = (key, label, desc) => {
        const on = Boolean(ui.net[key]);
        const state = el("span", { class: `switch-state ${on ? "on" : ""}`, text: on ? "已开启" : "已关闭" });
        const button = el("button", { class: `switch ${on ? "on" : ""}`, role: "switch",
          "aria-checked": on ? "true" : "false", "data-net": key }, [el("i", { class: "knob" })]);
        button.addEventListener("click", async () => {
          const next = !ui.net[key];
          button.disabled = true;
          try {
            await api.put("/api/settings", { [netKey(key)]: next ? "1" : "0" });
            ui.net[key] = next;
            button.classList.toggle("on", next);
            button.setAttribute("aria-checked", next ? "true" : "false");
            state.textContent = next ? "已开启" : "已关闭";
            state.className = `switch-state ${next ? "on" : ""}`;
          } catch (err) {
            toast(err.message, "error");
          } finally {
            button.disabled = false;
          }
        });
        return el("div", { class: "switch-row" }, [
          el("div", { class: "switch-text" }, [
            el("div", { class: "small", text: label }),
            el("div", { class: "small muted", text: desc }),
          ]),
          el("div", { class: "switch-ctrl" }, [state, button]),
        ]);
      };
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "配置" }),
        el("div", { class: "form-row" }, [el("div", { class: "small muted", text: "数据源策略" }), provider]),
        el("div", { class: "form-row" }, [el("div", { class: "small muted", text: "搜索源" }), searchProvider]),
        el("div", { class: "form-row" }, [el("div", { class: "small muted", text: "代理" }), proxy]),
        el("div", { class: "form-row" }, [el("div", { class: "small muted", text: "和风 Key" }), qkey]),
        el("div", { class: "toolbar", style: "margin:10px 0" }, [saveBtn]),
        row("weather", "允许取实时天气", "关闭后不再请求天气接口"),
        row("literature", "允许查文献与百科", "维基百科 / Crossref"),
        row("datasource", "允许数据源检索", "公开数据源清单"),
        row("search", "允许联网搜索", "搜索结果与链接抓取"),
      ]);
    }

    try { await load(); } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载失败：" + err.message }));
      return () => {};
    }
    draw();
    return () => {};
  },
};

function stat(label, value) {
  return el("div", { class: "stat" }, [
    el("div", { class: "label", text: label }),
    el("div", { class: "value", text: value }),
  ]);
}

function fmt(value, unit, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(digits) + (unit ? " " + unit : "");
}

function netKey(key) {
  return { weather: "net_weather", literature: "net_literature",
    datasource: "net_datasource", search: "net_search" }[key];
}

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}