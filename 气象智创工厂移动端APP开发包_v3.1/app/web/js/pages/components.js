import * as api from "../api.js";
import { el, openModal } from "../ui.js";

import { trialScope } from "../component-catalog.js";
import { currentDataset } from "../store.js";

const GLYPHS = [
  "",
  "M4 6C4 2 20 2 20 6S4 10 4 6V18C4 22 20 22 20 18V6M4 12C4 16 20 16 20 12",
  "M12 2L21 6V12C20 17 17 20 12 22C7 20 4 17 3 12V6ZM8 12L11 15L16 9",
  "M3 3V20H21M6 14L11 9L15 13L21 6",
  "M2 13H6L10 3L14 21L18 10L20 13H23",
];

const CATEGORIES = ["全部", "数据读取解析", "数据质量控制", "图表与可视化", "数值计算与风险"];

export default {
  title: "组件库",
  async mount(root) {
    const page = el("div", { class: "page registry" });
    root.appendChild(page);

    const ui = { items: [], keyword: "", category: "全部" };

    try {
      ui.items = (await api.get("/api/components")).items;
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
          el("p", { class: "page-desc", text: "查看标准接口与缺测策略，试跑当前数据，或将组件加入工作流。" }),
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
        const text = trialScope(item.id).toLowerCase() + " " + `${item.id} ${item.name} ${item.description}`.toLowerCase();
        return categoryOk && (!keyword || text.includes(keyword));
      });
    }

    function buildGrid(items) {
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
          el("span", { class: "component-desc", text: trialScope(item.id) }),
          el("span", { class: "component-info" }, [
            el("span", { class: "component-id mono", text: item.id }),
            el("span", { text: (item.inputs || []).length + " 入 · " + (item.outputs || []).length + " 出" }),
          ]),
        ]);
      }));
    }

    function openDetail(item) {
      const inputs = el("div", {}, (item.inputs || []).map((input) =>
        el("div", { class: "kv-row" }, [
          el("span", { class: "mono", text: input.name }),
          el("span", { class: "small muted", text: `${input.type} · ${input.unit || "-"} · ${input.required ? "必填" : "可选"}` }),
          el("span", { class: "small", text: input.desc || "" }),
        ])));
      const outputs = el("div", {}, (item.outputs || []).map((output) =>
        el("div", { class: "kv-row" }, [
          el("span", { class: "mono", text: output.name }),
          el("span", { class: "small muted", text: `${output.type} · ${output.unit || "-"}` }),
          el("span", { class: "small", text: output.desc || "" }),
        ])));
      const resultBox = el("pre", { class: "result-pre", text: "尚未运行。" });
      const runBtn = el("button", { class: "btn", text: "用当前数据试跑" });
      runBtn.addEventListener("click", async () => {
        runBtn.disabled = true;
        runBtn.textContent = "运行中…";
        try {
          const result = await api.post("/api/workflows/run", {
            dsl: { nodes: [{ id: "n1", component: item.id }], edges: [] },
          });
          resultBox.textContent = (result.dataset_name || "未选择数据集") + "\n" +
            JSON.stringify(result.outputs.n1.result, null, 2);
          resultBox.scrollIntoView({ block: "nearest" });
        } catch (err) {
          resultBox.textContent = "运行失败：" + err.message;
        } finally {
          runBtn.disabled = false;
          runBtn.textContent = "用当前数据试跑";
        }
      });

      const modal = openModal({
        title: item.name,
        width: "min(720px, 94vw)",
        body: el("div", { class: "wizard" }, [
          el("p", { class: "muted", text: item.description }),
          el("details", { class: "registry-schema" }, [
            el("summary", { text: "参数、缺测策略与依赖 · " + (item.version || "接口定义") }),
            el("p", { text: "适用场景　" + (item.scenario || "未指定") }),
            el("p", { text: "上游依赖　" + ((item.dependencies || []).join("、") || "无") }),
            el("pre", { class: "result-pre", text: JSON.stringify(item.schema || {}, null, 2) }),
          ]),
          el("h4", { class: "small", text: "输入" }),
          inputs,
          el("h4", { class: "small", text: "输出" }),
          outputs,
          el("h4", { text: "工作流试跑 · " + (currentDataset()?.name || "当前数据") }),
          el("p", { class: "registry-scope", text: trialScope(item.id) }),
          resultBox,
        ]),
        footer: [
          runBtn,
          el("button", {
            class: "btn", text: "加入工作流",
            onclick: () => {
              modal.close();
              location.hash = `#/workflow?component=${item.id}`;
            },
          }),
          el("button", { class: "btn primary", text: "关闭", onclick: () => modal.close() }),
        ],
      });
    }

    refresh();
    return () => {
      const modalRoot = document.getElementById("modalRoot");
      if (modalRoot) modalRoot.innerHTML = "";
    };
  },
};
