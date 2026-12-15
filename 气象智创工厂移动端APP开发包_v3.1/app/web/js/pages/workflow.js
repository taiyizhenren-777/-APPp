import * as api from "../api.js";
import { el, toast, promptDialog } from "../ui.js";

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

    let generation = 0;
    function invalidate() {
      generation++;
      ui.result = null;
      if (ui.el.result) ui.el.result.textContent = "参数已变更，请重新运行。";
      ui.el.summary?.replaceChildren();
    }

    function draw() {
      invalidate();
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
          if (dsl.nodes.length > 30 || dsl.nodes.some(n => !n || typeof n.id !== "string" ||
              !ui.components.some(item => item.id === n.component) ||
              (n.params !== undefined && (!n.params || typeof n.params !== "object" || Array.isArray(n.params)))) ||
              dsl.edges.some(e => !e || typeof e.from !== "string" || typeof e.to !== "string")) {
            throw new Error("请检查节点、参数和连线，最多支持 30 个已注册节点。");
          }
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
          el("p", { class: "page-desc", text: "用连线传递观测。质控节点可选择高度范围，后续计算只读取保留的层。" }),
        ]),
        el("div", { class: "toolbar" }, [
          savedSelect,
          el("button", { class: "btn", text: "载入分支示例", onclick: () => {
            if (ui.dsl.nodes.length && !confirm("用示例替换未保存的工作流？")) return;
            ui.dsl = {
              nodes: [
                { id: "n1", component: "dbs-csv-reader", params: {} },
                { id: "n2", component: "radar-data-qc", params: { min_height_m: 127, max_height_m: 142 } },
                { id: "n3", component: "weather-risk-index", params: { threshold: 8 } },
                { id: "n4", component: "weather-risk-index", params: { threshold: 8 } },
              ],
              edges: [{ from: "n1", to: "n2" }, { from: "n2", to: "n3" }, { from: "n1", to: "n4" }],
            };
            draw();
          } }),
          el("button", { class: "btn", text: "保存", onclick: saveWorkflow }),
          el("button", { class: "btn", text: "导出 DSL", onclick: exportDsl }),
          el("button", { class: "btn", text: "导入 DSL", onclick: () => fileInput.click() }),
          fileInput,
        ]),
      ]);
    }

    function controlsFor(node) {
      const params = node.params ||= {};
      const number = (label, key, placeholder) => el("label", { class: "wf-param" }, [
        label, el("input", {
          type: "number", class: "input", min: "0", step: "any", placeholder, value: params[key] ?? "",
          "aria-label": node.id + " " + label,
          oninput: e => {
            invalidate();
            if (e.target.value === "") delete params[key];
            else params[key] = e.target.valueAsNumber;
          },
        }),
      ]);
      let controls = [];
      if (node.component === "radar-data-qc") {
        controls = [number("最低层 m", "min_height_m", "不限"), number("最高层 m", "max_height_m", "不限")];
      } else if (["weather-risk-index", "wind-shear-analyzer"].includes(node.component)) {
        const speed = node.component === "weather-risk-index";
        controls = [
          number(speed ? "最大风速 m/s" : "相邻风速梯度 s⁻¹", "threshold", "默认阈值"),
          el("label", { class: "wf-param" }, ["判定符", el("select", { class: "input",
            onchange: e => { invalidate(); params.operator = e.target.value; } },
          ["≥", ">"].map(op => option(op, op, params.operator || "≥")))]),
        ];
      }
      return controls.length ? el("div", { class: "wf-params" }, controls) : null;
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
            node.params = {};
            draw();
          } }, ui.components.map((item) => option(item.id, item.name, node.component))),
          el("button", { class: "btn sm danger", text: "删除", onclick: () => removeNode(node.id) }),
          controlsFor(node),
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
      ui.el.summary = el("div", { class: "wf-summary", "aria-live": "polite" });

      setTimeout(drawGraph, 0);
      if (ui.result) renderResult();
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "结构图" }),
        wrap,
        el("h3", { class: "card-title", style: "margin-top:10px", text: "运行结果" }),
        ui.el.summary,
        el("details", { class: "wf-detail" }, [el("summary", { text: "节点输出与执行顺序" }), result]),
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
      const width = Math.max(390, canvas.parentElement.clientWidth - 16);
      const height = Math.max(194, ...nodes.map(node => (node.pos || defaultPos(node, ui)).y + 85));
      canvas.style.width = width + "px";
      canvas.style.height = height + "px";
      const dpr = window.devicePixelRatio || 1;
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const positions = Object.create(null);
      nodes.forEach(node => {
        positions[node.id] = node.pos || defaultPos(node, ui);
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
        ctx.fillStyle = "#102840";
        ctx.strokeStyle = ui.result?.outputs[node.id]?.result.status === "ok" ? "#5de9da" : "#538cb9";
        ctx.lineWidth = 1;
        roundRect(ctx, pos.x, pos.y, 140, 44, 8);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#e2ecf9";
        ctx.font = '11px "Microsoft YaHei", sans-serif';
        ctx.textAlign = "left";
        ctx.fillText(node.id + " · " + componentName(node.component).slice(0, 12), pos.x + 8, pos.y + 18, 124);
        ctx.fillStyle = "#8fa3bf";
        ctx.font = '9px Consolas, monospace';
        ctx.fillText(node.component, pos.x + 8, pos.y + 33, 124);
      }

      if (!nodes.length) {
        ctx.fillStyle = "#8fa3bf";
        ctx.font = '12px "Microsoft YaHei", sans-serif';
        ctx.textAlign = "center";
        ctx.fillText("添加节点后，这里会显示 DAG 结构", width / 2, height / 2);
      }
    }

    async function runWorkflow() {
      const invalid = page.querySelector("input:invalid");
      if (invalid) { invalid.reportValidity(); return; }
      invalidate();
      const started = generation;
      ui.el.result.textContent = "计算中…";
      try {
        const result = await api.post("/api/workflows/run", {
          dsl: ui.dsl,
          dataset_id: stateDatasetId(),
        });
        if (started !== generation) return;
        ui.result = result;
        renderResult();
        drawGraph();
        toast("运行完成", "ok");
      } catch (err) {
        if (started !== generation) return;
        ui.el.result.textContent = err.message;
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
        const r = item.result;
        const state = { skipped: "已跳过", empty: "无有效输入", ok: "已计算" }[r.status] || r.status;
        const details = r.hits != null
          ? `${r.operator} ${r.threshold} · ${r.valid} 个有效时次，${r.hits} 个命中`
          : r.message || (r.missing_rate != null ? `风速缺测 ${(r.missing_rate * 100).toFixed(1)}%`
            : r.note || (r.rows != null ? `${r.rows} 行 × ${r.cols} 列` : "详见节点输出"));
        ui.el.summary.append(el("div", { class: "wf-output", "data-state": r.status }, [
          el("strong", { text: nodeId + " · " + state }),
          el("span", { text: item.upstream.length ? "来自 " + item.upstream.join("、") : "源数据" }),
          el("span", { text: item.layers ? item.layers + " 层 · " + item.height_range_m.join("–") + " m" : "" }),
          el("p", { text: details }),
        ]));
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
    const observer = new ResizeObserver(drawGraph);
    observer.observe(page);
    return () => { observer.disconnect(); generation++; };
  },
};

function attachDrag(canvas, uiRef, redraw, posFn) {
      let dragging = null;
      let offset = { x: 0, y: 0 };

      canvas.addEventListener("pointerdown", (event) => {
        const rect = canvas.getBoundingClientRect();
        const x = event.clientX - rect.left;
        const y = event.clientY - rect.top;
        for (const node of uiRef.dsl.nodes) {
          const pos = node.pos || posFn(node);
          if (x >= pos.x && x <= pos.x + 140 && y >= pos.y && y <= pos.y + 44) {
            canvas.setPointerCapture(event.pointerId);
            dragging = node;
            offset = { x: x - pos.x, y: y - pos.y };
            break;
          }
        }
      });
      canvas.addEventListener("pointermove", (event) => {
        if (!dragging) return;
        const rect = canvas.getBoundingClientRect();
        dragging.pos = {
          x: Math.max(4, Math.min(rect.width - 145, event.clientX - rect.left - offset.x)),
          y: Math.max(4, Math.min(rect.height - 48, event.clientY - rect.top - offset.y)),
        };
        redraw();
      });
      canvas.addEventListener("lostpointercapture", () => {
        dragging = null;
      });
    }

    function defaultPos(node, uiRef) {
      const index = uiRef.dsl.nodes.indexOf(node);
      const cols = Math.max(2, Math.floor((uiRef.el.graph.parentElement.clientWidth - 24) / 175));
      return { x: 14 + (index % cols) * 175, y: 22 + Math.floor(index / cols) * 88 };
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
