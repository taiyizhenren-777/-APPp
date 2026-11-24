import * as api from "../api.js";
import { el, toast, promptDialog, confirmDialog } from "../ui.js";

export default {
  title: "工作流",
  async mount(root, ctx) {
    const page = el("div", { class: "page" });
    root.appendChild(page);

    const ui = {
      components: [],
      saved: [],
      dsl: { nodes: [], edges: [] },
      result: null,
      el: {},
    };

    try {
      ui.components = (await api.get("/api/components")).items;
      ui.saved = (await api.get("/api/workflows")).items;
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载失败：" + err.message }));
      return () => {};
    }

    const prefill = ctx && ctx.params && ctx.params.component;
    if (prefill && ui.components.some((item) => item.id === prefill)) {
      ui.dsl.nodes.push({ id: "n1", component: prefill, params: {} });
    }

    function componentName(id) {
      const item = ui.components.find((entry) => entry.id === id);
      return item ? item.name : id;
    }

    function draw() {
      page.innerHTML = "";
      ui.el = {};
      page.appendChild(buildHead());
      page.appendChild(el("div", { class: "workflow-grid" }, [buildLeft(), buildRight()]));
      updateEdgeSelectors();
    }

    function buildHead() {
      const savedSelect = el("select", { class: "input", style: "max-width:230px" }, [
        option("", "载入已保存工作流…", ""),
        ...ui.saved.map((item) => option(item.id, item.name, "")),
      ]);
      savedSelect.addEventListener("change", () => {
        const item = ui.saved.find((entry) => entry.id === savedSelect.value);
        if (!item) return;
        ui.dsl = JSON.parse(JSON.stringify(item.dsl_json || { nodes: [], edges: [] }));
        ui.result = null;
        draw();
        toast("已载入：" + item.name, "ok");
      });

      const fileInput = el("input", { type: "file", accept: ".json", style: "display:none" });
      fileInput.addEventListener("change", async () => {
        const file = fileInput.files && fileInput.files[0];
        if (!file) return;
        try {
          const text = await file.text();
          const dsl = JSON.parse(text);
          if (!Array.isArray(dsl.nodes) || !Array.isArray(dsl.edges)) throw new Error("缺少 nodes/edges");
          ui.dsl = dsl;
          ui.result = null;
          draw();
          toast("已导入 DSL", "ok");
        } catch (err) {
          toast("导入失败：" + err.message, "error");
        }
      });

      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "工作流" }),
          el("p", { class: "page-desc", text: "把组件串成 DAG：加节点、连线、校验、运行、导出 DSL。" }),
        ]),
        el("div", { class: "toolbar" }, [
          savedSelect,
          el("button", { class: "btn", text: "保存", onclick: saveWorkflow }),
          el("button", { class: "btn", text: "导出 DSL", onclick: exportDsl }),
          el("button", { class: "btn", text: "导入 DSL", onclick: () => fileInput.click() }),
          fileInput,
        ]),
      ]);
    }

    function buildLeft() {
      const palette = el("div", { class: "toolbar" }, [
        el("select", { class: "input", id: "wfComponent" },
          ui.components.map((item) => option(item.id, `${item.category} · ${item.name}`, ""))),
        el("button", { class: "btn primary", text: "添加节点", onclick: addNode }),
      ]);

      const nodeList = el("div", { class: "node-list" }, ui.dsl.nodes.map((node) =>
        el("div", { class: "node-row" }, [
          el("span", { class: "mono node-id", text: node.id }),
          el("select", { class: "input", onchange: (event) => {
            node.component = event.target.value;
            drawGraph();
            updateEdgeSelectors();
          } }, ui.components.map((item) => option(item.id, item.name, node.component))),
          el("button", { class: "btn sm danger", text: "删除", onclick: () => removeNode(node.id) }),
        ])));
      if (!ui.dsl.nodes.length) {
        nodeList.appendChild(el("div", { class: "empty", text: "还没有节点，先从上方添加一个。" }));
      }

      const edgeEditor = el("div", { class: "toolbar", style: "margin-top:10px" }, [
        el("span", { class: "small muted", text: "连线" }),
        el("select", { class: "input", id: "wfFrom" }, []),
        el("span", { class: "small muted", text: "→" }),
        el("select", { class: "input", id: "wfTo" }, []),
        el("button", { class: "btn", text: "添加连线", onclick: addEdge }),
      ]);

      const edgeList = el("div", { class: "edge-list" }, ui.dsl.edges.map((edge) =>
        el("div", { class: "edge-row" }, [
          el("span", { class: "mono", text: `${edge.from} → ${edge.to}` }),
          el("button", { class: "btn sm danger", text: "删除", onclick: () => {
            ui.dsl.edges = ui.dsl.edges.filter((item) => item !== edge);
            draw();
            toast("已删除连线", "ok");
          } }),
        ])));

      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "节点与连线" }),
        palette,
        nodeList,
        edgeEditor,
        edgeList,
        el("div", { class: "toolbar", style: "margin-top:12px" }, [
          el("button", { class: "btn primary", text: "▶ 运行工作流", onclick: runWorkflow }),
        ]),
      ]);
    }

    function buildRight() {
      const wrap = el("div", { class: "graph-wrap" });
      const canvas = el("canvas");
      wrap.appendChild(canvas);
      ui.el.graph = canvas;
      attachDrag(canvas, ui, drawGraph, (node) => defaultPos(node, ui));

      const result = el("pre", { class: "result-pre", text: "运行后在这里看每个节点的输出。" });
      ui.el.result = result;

      setTimeout(drawGraph, 0);
      if (ui.result) renderResult();
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "结构图" }),
        wrap,
        el("h3", { class: "card-title", style: "margin-top:10px", text: "运行结果" }),
        result,
      ]);
    }

    function updateEdgeSelectors() {
      const from = document.getElementById("wfFrom");
      const to = document.getElementById("wfTo");
      if (!from || !to) return;
      from.innerHTML = "";
      to.innerHTML = "";
      for (const node of ui.dsl.nodes) {
        from.appendChild(option(node.id, node.id, ""));
        to.appendChild(option(node.id, node.id, ""));
      }
    }

    function addNode() {
      const select = document.getElementById("wfComponent");
      if (!select) return;
      const id = "n" + (Math.max(0, ...ui.dsl.nodes.map((node) => Number(String(node.id).slice(1)) || 0)) + 1);
      ui.dsl.nodes.push({ id, component: select.value, params: {} });
      draw();
      toast(`已添加 ${id}`, "ok");
    }

    function removeNode(id) {
      ui.dsl.nodes = ui.dsl.nodes.filter((node) => node.id !== id);
      ui.dsl.edges = ui.dsl.edges.filter((edge) => edge.from !== id && edge.to !== id);
      draw();
    }

    function addEdge() {
      const from = document.getElementById("wfFrom");
      const to = document.getElementById("wfTo");
      if (!from || !to || !from.value || !to.value) {
        toast("请选择起点和终点", "error");
        return;
      }
      if (from.value === to.value) {
        toast("不能连到自己", "error");
        return;
      }
      if (ui.dsl.edges.some((edge) => edge.from === from.value && edge.to === to.value)) {
        toast("这条连线已存在", "error");
        return;
      }
      ui.dsl.edges.push({ from: from.value, to: to.value });
      draw();
      toast("已连线", "ok");
    }

    function drawGraph() {
      const canvas = ui.el.graph;
      if (!canvas) return;
      const nodes = ui.dsl.nodes;
      const width = Math.max(680, nodes.length * 175 + 80);
      const height = 240;
      canvas.style.width = width + "px";
      canvas.style.height = height + "px";
      const dpr = window.devicePixelRatio || 1;
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const positions = {};
      nodes.forEach((node, index) => {
        positions[node.id] = node.pos || { x: 40 + index * 175, y: 100 };
      });

      ctx.strokeStyle = "rgba(56,189,248,.6)";
      ctx.lineWidth = 1.2;
      for (const edge of ui.dsl.edges) {
        const a = positions[edge.from];
        const b = positions[edge.to];
        if (!a || !b) continue;
        ctx.beginPath();
        ctx.moveTo(a.x + 140, a.y + 20);
        ctx.bezierCurveTo(a.x + 160, a.y + 60, b.x - 20, b.y - 20, b.x, b.y + 20);
        ctx.stroke();
        ctx.fillStyle = "rgba(56,189,248,.8)";
        ctx.beginPath();
        ctx.arc(b.x, b.y + 20, 3, 0, Math.PI * 2);
        ctx.fill();
      }

      for (const node of nodes) {
        const pos = positions[node.id];
        ctx.fillStyle = "#16233a";
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 1;
        roundRect(ctx, pos.x, pos.y, 140, 44, 8);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#e2ecf9";
        ctx.font = '11px "Microsoft YaHei", sans-serif';
        ctx.textAlign = "left";
        ctx.fillText(node.id + " · " + componentName(node.component).slice(0, 12), pos.x + 8, pos.y + 18);
        ctx.fillStyle = "#8fa3bf";
        ctx.font = '9px Consolas, monospace';
        ctx.fillText(node.component, pos.x + 8, pos.y + 33);
      }

      if (!nodes.length) {
        ctx.fillStyle = "#8fa3bf";
        ctx.font = '12px "Microsoft YaHei", sans-serif';
        ctx.textAlign = "center";
        ctx.fillText("添加节点后，这里会显示 DAG 结构", width / 2, height / 2);
      }
    }

    async function runWorkflow() {
      try {
        const result = await api.post("/api/workflows/run", {
          dsl: ui.dsl,
          dataset_id: stateDatasetId(),
        });
        ui.result = result;
        renderResult();
        toast("运行完成", "ok");
      } catch (err) {
        toast(err.message, "error", 5000);
      }
    }

    function stateDatasetId() {
      return window.__APP__?.bootstrap?.current_dataset?.id || null;
    }

    function renderResult() {
      if (!ui.el.result || !ui.result) return;
      const lines = [];
      lines.push(`执行顺序：${ui.result.order.join(" → ")}`);
      lines.push(`数据集：${ui.result.dataset_name || "无"}`);
      lines.push("");
      for (const nodeId of ui.result.order) {
        const item = ui.result.outputs[nodeId];
        lines.push(`[${nodeId}] ${item.component}`);
        lines.push("  " + JSON.stringify(item.result, null, 2).replace(/\n/g, "\n  "));
      }
      ui.el.result.textContent = lines.join("\n");
    }

    async function saveWorkflow() {
      const name = await promptDialog("保存工作流", "工作流名称", "我的工作流");
      if (!name) return;
      try {
        await api.post("/api/workflows", { name, dsl: ui.dsl });
        ui.saved = (await api.get("/api/workflows")).items;
        draw();
        toast("已保存", "ok");
      } catch (err) {
        toast(err.message, "error", 4000);
      }
    }

    function exportDsl() {
      const blob = new Blob([JSON.stringify(ui.dsl, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "weather_workflow_dsl.json";
      link.click();
      URL.revokeObjectURL(url);
      toast("已导出 DSL", "ok");
    }

    draw();
    return () => {};
  },
};

function attachDrag(canvas, uiRef, redraw, posFn) {
      let dragging = null;
      let offset = { x: 0, y: 0 };

      canvas.addEventListener("mousedown", (event) => {
        const rect = canvas.getBoundingClientRect();
        const x = event.clientX - rect.left;
        const y = event.clientY - rect.top;
        for (const node of uiRef.dsl.nodes) {
          const pos = node.pos || posFn(node);
          if (x >= pos.x && x <= pos.x + 140 && y >= pos.y && y <= pos.y + 44) {
            dragging = node;
            offset = { x: x - pos.x, y: y - pos.y };
            break;
          }
        }
      });
      window.addEventListener("mousemove", (event) => {
        if (!dragging) return;
        const rect = canvas.getBoundingClientRect();
        dragging.pos = {
          x: Math.max(4, event.clientX - rect.left - offset.x),
          y: Math.max(4, event.clientY - rect.top - offset.y),
        };
        redraw();
      });
      window.addEventListener("mouseup", () => {
        dragging = null;
      });
    }

    function defaultPos(node, uiRef) {
      const index = uiRef.dsl.nodes.indexOf(node);
      return { x: 40 + Math.max(0, index) * 175, y: 100 };
    }

    function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}
