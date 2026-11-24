import * as api from "../api.js";
import { el, toast, openModal } from "../ui.js";

const CATEGORIES = ["全部", "数据读取解析", "数据质量控制", "图表与可视化", "数值计算与风险"];

export default {
  title: "组件库",
  async mount(root) {
    const page = el("div", { class: "page" });
    root.appendChild(page);

    const ui = { items: [], keyword: "", category: "全部" };

    try {
      ui.items = (await api.get("/api/components")).items;
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载组件失败：" + err.message }));
      return () => {};
    }

    function draw() {
      page.innerHTML = "";
      page.appendChild(buildHead());
      page.appendChild(buildGrid());
    }

    function buildHead() {
      const search = el("input", { class: "input", placeholder: "搜索组件名 / 用途，如 风切变", style: "max-width:320px" });
      search.value = ui.keyword;
      search.addEventListener("input", () => {
        ui.keyword = search.value.trim();
        draw();
        document.querySelector(".page input")?.focus();
      });
      const select = el("select", { class: "input", style: "max-width:180px" },
        CATEGORIES.map((category) => option(category, category, ui.category)));
      select.addEventListener("change", () => {
        ui.category = select.value;
        draw();
      });
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "组件库" }),
          el("p", { class: "page-desc", text: "16 个标准气象组件：参数、输入输出、缺测策略与试用。" }),
        ]),
        el("div", { class: "toolbar" }, [search, select]),
      ]);
    }

    function filtered() {
      const keyword = ui.keyword.toLowerCase();
      return ui.items.filter((item) => {
        const categoryOk = ui.category === "全部" || item.category === ui.category;
        const text = `${item.id} ${item.name} ${item.description}`.toLowerCase();
        return categoryOk && (!keyword || text.includes(keyword));
      });
    }

    function buildGrid() {
      const items = filtered();
      if (!items.length) return el("div", { class: "empty", text: "没有匹配的组件。" });
      return el("div", { class: "component-grid" }, items.map((item) =>
        el("div", { class: "card component-card", onclick: () => openDetail(item) }, [
          el("div", { class: "card-head" }, [
            el("div", { class: "component-name", text: item.name }),
            el("span", { class: "tag sky", text: item.category }),
          ]),
          el("div", { class: "component-id mono small", text: item.id }),
          el("div", { class: "component-desc", text: item.description }),
        ])));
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
          resultBox.textContent = JSON.stringify(result.outputs.n1.result, null, 2);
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
          el("p", { class: "small muted", text: item.description }),
          el("h4", { class: "small", text: "输入" }),
          inputs,
          el("h4", { class: "small", text: "输出" }),
          outputs,
          el("h4", { class: "small", text: "试跑结果" }),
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

    draw();
    return () => {
      const modalRoot = document.getElementById("modalRoot");
      if (modalRoot) modalRoot.innerHTML = "";
    };
  },
};

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}