import * as api from "../api.js";
import { el } from "../ui.js";

import { catalog, metricScope, nodeFor, resultText, trialScope } from "../component-catalog.js";
import { trialDialog, viewButton } from "../component-view.js";
import { currentDataset } from "../store.js";

const GLYPHS = [
  "",
  "M4 6C4 2 20 2 20 6S4 10 4 6V18C4 22 20 22 20 18V6M4 12C4 16 20 16 20 12",
  "M12 2L21 6V12C20 17 17 20 12 22C7 20 4 17 3 12V6ZM8 12L11 15L16 9",
  "M3 3V20H21M6 14L11 9L15 13L21 6",
  "M2 13H6L10 3L14 21L18 10L20 13H23",
  "M12 2L15 9L22 12L15 15L12 22L9 15L2 12L9 9Z",
];

const CATEGORIES = ["全部", "数据读取解析", "数据质量控制", "图表与可视化", "数值计算与风险", "我的指标"];

export default {
  title: "组件库",
  async mount(root, ctx) {
    const page = el("div", { class: "page registry" });
    root.appendChild(page);

    const ui = { items: [], datasets: [], keyword: "", category: ctx?.params?.saved ? "我的指标" : "全部" };

    try {
      const [library, datasets] = await Promise.all([api.get("/api/components?saved=1"), api.get("/api/datasets")]);
      ui.items = catalog(library);
      ui.datasets = datasets.items;
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载组件失败：" + err.message }));
      return () => {};
    }

    const count = el("span", { class: "registry-count", role: "status" });
    const results = el("div");
    const search = el("input", { type: "search", class: "input", placeholder: "搜索名称、用途或组件 ID",
      "aria-label": "搜索气象组件", oninput: () => { ui.keyword = search.value.trim(); refresh(); } });
    const filters = el("div", { class: "registry-filters", role: "group", "aria-label": "组件类别" },
      CATEGORIES.map(category => {
        const number = ui.items.filter(item => item.category === category || category === "全部").length;
        return el("button", { class: "btn", type: "button", onclick: () => {
          ui.category = category;
          refresh();
        } }, [category, el("span", { text: number })]);
      }));
    page.append(
      el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "组件库" }),
          el("p", { class: "page-desc", text: "选一份数据试跑组件。工坊里保存的应用可在「我的指标」复用。" }),
        ]),
        search,
      ]),
      el("div", { class: "registry-bar" }, [filters, count]), results
    );

    // Retain focus, IME composition and the text cursor while filtering.
    function refresh() {
      const items = filtered();
      count.textContent = "匹配 " + items.length + " 个组件";
      Array.from(filters.children).forEach((button, i) => {
        button.setAttribute("aria-pressed", String(CATEGORIES[i] === ui.category));
      });
      results.replaceChildren(buildGrid(items));
    }

    function filtered() {
      const keyword = ui.keyword.toLowerCase();
      return ui.items.filter((item) => {
        const categoryOk = ui.category === "全部" || item.category === ui.category;
        const text = (item.params ? metricScope(item.params.spec) : trialScope(item.id)).toLowerCase() + " " + `${item.id} ${item.name} ${item.description}`.toLowerCase();
        return categoryOk && (!keyword || text.includes(keyword));
      });
    }

    function buildGrid(items) {
      if (!items.length && ui.category === "我的指标" && !ui.keyword) {
        return el("div", { class: "empty" }, [
          el("p", { text: "在应用工坊生成并保存应用。保存时选中的版本会出现在这里，可以换数据重算或接入工作流。" }),
          el("a", { href: "#/studio", class: "btn primary", text: "前往应用工坊 ↗" }),
        ]);
      }
      if (!items.length) return el("div", { class: "empty", text: "没有匹配的组件。试试更短的关键词或切换类别。" });
      return el("div", { class: "component-grid" }, items.map(item => {
        const group = CATEGORIES.indexOf(item.category);
        const glyph = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        glyph.setAttribute("viewBox", "0 0 24 24");
        glyph.setAttribute("aria-hidden", "true");
        const shape = document.createElementNS(glyph.namespaceURI, "path");
        shape.setAttribute("d", GLYPHS[group] || GLYPHS[1]);
        glyph.append(shape);
        return el("button", { class: "component-card", type: "button", "data-group": group,
          onclick: () => openDetail(item) }, [
          el("span", { class: "component-category" }, [glyph, item.category, el("span", { text: "↗" })]),
          el("strong", { class: "component-name", text: item.name }),
          el("span", { class: "component-desc", text: item.params ? metricScope(item.params.spec) : trialScope(item.id) }),
          el("span", { class: "component-info" }, [
            el("span", { class: "component-id mono", text: item.params ? item.description : item.id }),
            el("span", { text: (item.inputs || []).length + " 入 · " + (item.outputs || []).length + " 出" }),
          ]),
        ]);
      }));
    }

    function openDetail(item) {
      const dialog = trialDialog(item.name);
      const node = { id: "n1", ...nodeFor(item) };
      const inputKind = ["ppi-csv-reader", "ppi-scan-chart"].includes(item.id) ? "scan" : "dbs";
      const datasets = ui.datasets;
      const wanted = item.dataset_id || currentDataset()?.id;
      const initial = (item.id === "satellite-open-fusion-engine" ? datasets.find(d => d.origin === "builtin" && d.mapping_json?.seed_key?.startsWith("EXT_")) : null)
        || datasets.find(d => d.id === wanted && (d.kind === inputKind || item.id === "spatial-fusion-gis-chart"))
        || datasets.find(d => d.kind === inputKind) || datasets[0];
      const select = el("select", { class: "input", "aria-label": "试跑数据集" },
        datasets.map(d => el("option", { text: d.name, value: d.id, selected: initial === d })));
      const output = el("section", { class: "trial-result", role: "status" });
      const run = el("button", { class: "btn primary", text: "试跑组件", disabled: !initial });
      select.onchange = () => { output.replaceChildren(); };
      run.onclick = async () => {
        select.disabled = run.disabled = true;
        output.textContent = "正在计算…";
        try {
          const result = await api.post("/api/workflows/run", {
            dataset_id: select.value, dsl: { nodes: [node], edges: [] },
          });
          const one = result.outputs.n1;
          const r = one.result;
          const state = { ok: "已计算", skipped: "已跳过", empty: "无有效输入" }[r.status];
          output.dataset.state = r.status;
          const visual = viewButton(one, node, result);
          output.replaceChildren(
            el("strong", { text: state }),
            el("p", { text: resultText(one) }),
            el("div", { class: "trial-actions" }, [
              visual,
              el("details", { class: "registry-schema" }, [
                el("summary", { text: "查看输出 JSON" }),
                el("pre", { class: "result-pre", text: JSON.stringify(r, null, 2) }),
              ]),
            ])
          );
        } catch (err) {
          output.dataset.state = "error";
          output.textContent = "运行失败。" + err.message;
        } finally {
          select.disabled = run.disabled = false;
        }
      };

      const ports = (title, list) => el("div", { class: "trial-ports" }, [
        el("h4", { text: title }),
        ...list.map(port => el("div", { class: "kv-row" }, [
          el("strong", { class: "mono", text: port.name }),
          el("span", { class: "small muted", text: [port.type, port.unit,
            port.required == null ? "" : port.required ? "必填" : "可选"].filter(Boolean).join(" · ") }),
          el("span", { class: "small", text: port.desc || "" }),
        ])),
      ]);
      dialog.append(
        el("div", { class: "trial-meta" }, [
          el("strong", { text: item.category + "　/　" + item.version }),
          el("span", { class: "mono", text: item.params ? "studio-metric" : item.id }),
        ]),
        el("p", { class: "registry-scope", text: item.params ? metricScope(item.params.spec) : trialScope(item.id) }),
        item.params ? el("code", { class: "trial-code", text: item.description }) :
          el("p", { class: "trial-source", text: item.description }),
        el("div", { class: "trial-controls" }, [select, run]),
        output,
        el("details", { class: "registry-schema trial-definition" }, [
          el("summary", { text: "输入输出、参数与缺测策略" }),
          ports("输入", item.inputs || []), ports("输出", item.outputs || []),
          el("p", { text: item.params ? "保留计算条件，试跑时读取所选观测。缺测和采样中断都会结束当前事件。"
            : "适用场景　" + (item.scenario || "未指定") }),
          el("p", { text: "上游依赖　" + ((item.dependencies || []).join("、") || "无") }),
          el("pre", { class: "result-pre", text: JSON.stringify(item.schema || {}, null, 2) }),
        ]),
        el("footer", {}, [
          item.params ? el("button", { class: "btn", text: "打开原应用", onclick: () => {
            dialog.close();
            location.hash = "#/studio?app=" + encodeURIComponent(item.id);
          } }) : null,
          el("button", { class: "btn", text: "加入工作流 ↗", onclick: () => {
            dialog.close();
            const query = new URLSearchParams({ component: item.id, dataset: select.value });
            location.hash = "#/workflow?" + query;
          } }),
        ])
      );
      page.append(dialog);
      dialog.showModal();
    }

    refresh();
    const chosen = ui.items.find(item => item.params && item.id === ctx?.params?.saved);
    if (chosen) openDetail(chosen);
    return () => page.querySelector(".registry-dialog")?.close();
  },
};
