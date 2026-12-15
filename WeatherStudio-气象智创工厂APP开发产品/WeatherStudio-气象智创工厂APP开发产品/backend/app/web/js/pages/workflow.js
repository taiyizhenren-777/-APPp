import * as api from "../api.js";
import { METRIC, catalog, metricName, metricScope, metricUnit, nodeFor, resultText, trialName } from "../component-catalog.js";
import { viewButton } from "../component-view.js";
import { currentDataset } from "../store.js";
import { el, toast, promptDialog, saveFile } from "../ui.js";

export default {
  title: "工作流",
  async mount(root, ctx) {
    const page = el("div", { class: "page flow-editor" });
    root.appendChild(page);

    const ui = {
      components: [],
      saved: [],
      dsl: { nodes: [], edges: [] },
      result: null,
      el: {},
    };

    try {
      const [library, workflows, datasets] = await Promise.all([
        api.get("/api/components?saved=1"), api.get("/api/workflows"), api.get("/api/datasets"),
      ]);
      ui.components = catalog(library);
      ui.saved = workflows.items;
      ui.datasets = datasets.items;
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载失败：" + err.message }));
      return () => {};
    }

    const prefill = ui.components.find(item => item.id === ctx?.params?.component);
    if (prefill) ui.dsl.nodes.push({ id: "n1", ...nodeFor(prefill) });
    const wanted = ctx?.params?.dataset || prefill?.dataset_id || currentDataset()?.id;
    ui.dataset = ui.datasets.find(item => item.id === wanted)?.id || ui.datasets[0]?.id || "";

    let generation = 0;
    function invalidate() {
      generation++;
      ui.result = null;
      if (ui.el.result) ui.el.result.textContent = "参数已变更，请重新运行。";
      ui.el.summary?.replaceChildren();
      if (ui.el.run) ui.el.run.disabled = !ui.dsl.nodes.length;
      if (ui.el.graph?.isConnected) drawGraph();
    }

    function draw(keepResult = false) {
      if (!keepResult) invalidate();
      page.innerHTML = "";
      ui.el = {};
      page.appendChild(buildHead());
      page.appendChild(el("div", { class: "workflow-grid" }, [buildLeft(), buildRight()]));
      updateEdgeSelectors();
    }

    function buildHead() {
      const savedSelect = el("select", { "aria-label": "载入工作流", class: "input", style: "max-width:230px" }, [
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
          if (file.size > 1024 * 1024) throw Error("工作流配置文件不能超过 1 MB");
          const text = await file.text();
          const dsl = JSON.parse(text);
          if (!Array.isArray(dsl.nodes) || !Array.isArray(dsl.edges)) throw new Error("缺少 nodes/edges");
          const ids = new Set(dsl.nodes.map(node => node?.id));
          if (dsl.nodes.length > 30 || ids.size !== dsl.nodes.length || dsl.edges.length > 435 ||
              dsl.nodes.some(n => !n || typeof n.id !== "string" || !n.id.trim() ||
              (n.component !== METRIC && !ui.components.some(item => !item.params && item.id === n.component)) ||
              (n.params !== undefined && (!n.params || typeof n.params !== "object" || Array.isArray(n.params)))) ||
              dsl.edges.some(e => !e || !ids.has(e.from) || !ids.has(e.to))) {
            throw new Error("请检查节点、参数和连线，最多支持 30 个已注册节点。");
          }
          await api.post("/api/workflows/validate", { dsl });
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
          ui.el.example = el("button", { class: "btn", text: "载入分支示例", onclick: () => {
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
      if (node.component === METRIC) {
        const spec = params.spec;
        const field = (label, key, min, step = "any") => el("label", { class: "wf-param" }, [
          label, el("input", { type: "number", class: "input", value: spec[key], min, step, required: true,
            "aria-label": node.id + " " + label, oninput: e => {
              spec[key] = e.target.valueAsNumber;
              invalidate();
              desc.textContent = e.target.validity.valid ? metricScope(spec) : "请核对计算条件";
            } }),
        ]);
        const desc = el("span", { text: metricScope(spec) });
        return el("details", { class: "wf-snapshot" }, [
          el("summary", {}, [el("strong", { text: "调整副本参数　" }), desc]),
          el("div", { class: "wf-params" }, [
            field(spec.upper_m == null ? "高度 m" : "下层 m", "lower_m", 0),
            spec.upper_m == null ? null : field("上层 m", "upper_m", 0),
            field("阈值 " + metricUnit(spec), "threshold", spec.metric === "formula" ? undefined : 0),
            field("最少连续点数", "min_samples", 1, 1),
          ]),
          el("p", { text: spec.formula || spec.title }),
        ]);
      }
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
      const palette = el("div", { class: "toolbar wf-palette" }, [
        el("select", { class: "input", id: "wfComponent", "aria-label": "可用组件" },
          ui.components.map((item) => option(item.id, optionName(item), ""))),
        el("button", { class: "btn primary", text: "添加节点", onclick: addNode }),
      ]);

      const nodeList = el("div", { class: "node-list" }, ui.dsl.nodes.map((node) =>
        el("div", { class: "node-row" }, [
          el("span", { class: "mono node-id", text: node.id }),
          el("select", { class: "input", "aria-label": node.id + " 选择组件", onchange: (event) => {
            const item = ui.components.find(c => c.id === event.target.value);
            if (item) Object.assign(node, nodeFor(item));
            draw();
          } }, [
            ...(node.component === METRIC ? [option(METRIC, metricName(node.params.spec) + " · v" + node.params.version + " 副本", METRIC)] : []),
            ...ui.components.map(item => option(item.id, item.params ? optionName(item) : item.name, node.component)),
          ]),
          el("button", { class: "btn sm danger", text: "删除", onclick: () => removeNode(node.id) }),
          controlsFor(node),
        ])));
      if (!ui.dsl.nodes.length) {
        nodeList.appendChild(el("div", { class: "empty", text: "从组件库选择第一个节点，或载入分支示例。" }));
      }

      const edgeEditor = el("div", { class: "toolbar wf-link", hidden: ui.dsl.nodes.length < 2 }, [
        el("span", { class: "small muted", text: "连线" }),
        el("select", { class: "input", id: "wfFrom", "aria-label": "连线起点" }, []),
        el("span", { class: "small muted", text: "→" }),
        el("select", { class: "input", id: "wfTo", "aria-label": "连线终点" }, []),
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
      ]);
    }

    function buildRight() {
      const wrap = el("div", { class: "graph-wrap" });
      const canvas = el("canvas", { role: "img", "aria-label": "工作流结构图，可拖动节点调整布局" });
      if (ui.dsl.nodes.length) wrap.appendChild(canvas);
      else wrap.appendChild(el("div", { class: "wf-empty" }, [
        el("strong", { text: "同一份观测，两条计算路径" }),
        el("p", { text: "载入分支示例，比较 127–142 m 与全高度范围的风速达阈情况。" }),
        el("button", { class: "btn", text: "试用分支示例 ↗", onclick: () => ui.el.example.click() }),
      ]));
      ui.el.graph = canvas;
      attachDrag(canvas, ui, drawGraph);
      ui.el.run = el("button", { class: "btn primary", text: "▶ 运行工作流", disabled: !ui.dsl.nodes.length, onclick: runWorkflow });

      const result = el("pre", { class: "result-pre", text: "运行后在这里看每个节点的输出。" });
      ui.el.result = result;
      ui.el.summary = el("div", { class: "wf-summary", "aria-live": "polite" });

      requestAnimationFrame(drawGraph);
      if (ui.result) renderResult();
      return el("div", { class: "card" }, [
        el("div", { class: "wf-heading" }, [
          el("h3", { class: "card-title", text: "结构图" }),
          el("button", { class: "btn sm", text: "自动布局", disabled: !ui.dsl.nodes.length, onclick: () => {
            for (const node of ui.dsl.nodes) delete node.pos;
            drawGraph();
          } }),
          ui.el.run,
        ]),
        el("label", { class: "wf-source" }, ["输入数据", el("select", { class: "input", "aria-label": "工作流输入数据",
          onchange: event => { ui.dataset = event.target.value; invalidate(); },
        }, ui.datasets.map(item => option(item.id, item.name, ui.dataset)))]),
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
      if (ui.dsl.nodes.length > 1) {
        from.selectedIndex = from.length - 2;
        to.selectedIndex = to.length - 1;
      }
    }

    function addNode() {
      const select = document.getElementById("wfComponent");
      if (!select) return;
      if (ui.dsl.nodes.length >= 30) { toast("最多添加 30 个节点", "error"); return; }
      const id = "n" + (Math.max(0, ...ui.dsl.nodes.map((node) => Number(String(node.id).slice(1)) || 0)) + 1);
      const item = ui.components.find(c => c.id === select.value);
      if (!item) return;
      ui.dsl.nodes.push({ id, ...nodeFor(item) });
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
      if (!canvas?.isConnected) return;
      const ctx = canvas.getContext("2d");
      const { nodes, edges } = ui.dsl;
      const width = Math.max(202, canvas.parentElement.clientWidth - 14);
      const narrow = width < 490;
      const cardWidth = Math.min(165, Math.floor((width - (narrow ? 38 : 98)) / (narrow ? 2 : 3)));
      const block = Math.max(98, cardWidth);
      const cardH = 58;
      const layout = layoutNodes(nodes, edges, width, block, narrow);
      const height = Math.max(170, ...[...layout.values()].map(p => p.y + cardH + 14));
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.style.width = width + "px";
      canvas.style.height = height + "px";
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ui.layout = { points: layout, width: block, height: cardH };
      const center = p => ({ x: p.x + block / 2, y: p.y + cardH / 2 });

      for (const edge of edges) {
        const from = layout.get(edge.from), to = layout.get(edge.to);
        if (!from || !to) continue;
        const a = center(from), b = center(to);
        const horizontal = Math.abs(b.x - a.x) > block * .9 && (!narrow || Math.abs(b.y - a.y) < cardH);
        let x1 = a.x, x2 = b.x, y1 = a.y, y2 = b.y;
        const sign = horizontal ? Math.sign(x2 - x1) : Math.sign(y2 - y1) || 1;
        if (horizontal) { x1 += sign * block / 2; x2 -= sign * block / 2; }
        else { y1 += sign * cardH / 2; y2 -= sign * cardH / 2; }
        const dx = horizontal ? (x2 - x1) / 2 : 0, dy = horizontal ? 0 : (y2 - y1) / 2;
        ctx.strokeStyle = ui.result ? "#51dacb" : "#669ed1";
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.bezierCurveTo(x1 + dx, y1 + dy, x2 - dx, y2 - dy, x2, y2);
        ctx.stroke();
        ctx.save();
        ctx.translate(x2, y2);
        ctx.rotate((horizontal ? 0 : Math.PI / 2) + (sign < 0 ? Math.PI : 0));
        ctx.beginPath();
        ctx.moveTo(0, 0); ctx.lineTo(-6, -4); ctx.lineTo(-6, 4); ctx.closePath();
        ctx.fillStyle = ctx.strokeStyle;
        ctx.fill();
        ctx.restore();
      }

      for (const node of nodes) {
        const { x, y } = layout.get(node.id);
        const active = ui.result?.outputs[node.id];
        const accent = !active ? "#85baff" : active.result.status === "ok" ? "#61efdb" : "#ffbd76";
        ctx.fillStyle = "#102840";
        ctx.strokeStyle = active ? accent : "#395b7c";
        ctx.lineWidth = 1.1;
        roundRect(ctx, x, y, block, cardH, 10);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = accent;
        ctx.font = '600 12px "Segoe UI", sans-serif';
        ctx.fillText(node.id, x + 10, y + 18, block * .38);
        ctx.textAlign = "right";
        ctx.fillStyle = "#b5cbe2";
        ctx.font = '12px "Microsoft YaHei", sans-serif';
        const state = { ok: "已运行", empty: "无观测", skipped: "已跳过" }[active?.result.status];
        ctx.fillText(state || "待运行", x + block - 10, y + 18, block / 2);
        ctx.textAlign = "left";
        ctx.fillStyle = "#eef5ff";
        ctx.font = 'bold 14px "Microsoft YaHei", sans-serif';
        ctx.fillText(trialName(node.component, node.params), x + 10, y + 42, block - 20);
      }
    }

    async function runWorkflow() {
      if (!validateFields()) return;
      invalidate();
      const started = generation;
      ui.el.run.disabled = true;
      ui.el.result.textContent = "计算中…";
      try {
        const result = await api.post("/api/workflows/run", {
          dsl: ui.dsl,
          dataset_id: ui.dataset || null,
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
      } finally { if (started === generation) ui.el.run.disabled = false; }
    }

    function renderResult() {
      if (!ui.el.result || !ui.result) return;
      const lines = [];
      lines.push(`执行顺序：${ui.result.order.join(" → ")}`);
      lines.push(`数据集：${ui.result.dataset_name || "无"}`);
      lines.push("");
      const branches = ui.result.order.filter(id => ui.result.outputs[id].result.hits != null);
      if (branches.length === 2) {
        const [a, b] = branches.map(id => ui.result.outputs[id]);
        if (a.component !== METRIC && a.component === b.component && a.result.threshold === b.result.threshold && a.result.operator === b.result.operator) {
          const unit = a.component === "weather-risk-index" ? "m/s" : "s⁻¹";
          const label = node => node.height_range_m.join("–") + " m　" +
            (node.result.valid ? node.result.hits + "/" + node.result.valid : "无有效观测");
          ui.el.summary.append(el("div", { class: "wf-comparison" }, [
            el("strong", { text: trialName(a.component) + " " + a.result.operator + " " + a.result.threshold + " " + unit }),
            el("span", { text: "达阈 / 有效时次" }),
            el("p", { text: label(a) + "　·　" + label(b) }),
          ]));
        }
      }
      for (const nodeId of ui.result.order) {
        const item = ui.result.outputs[nodeId];
        const r = item.result;
        const state = { skipped: "已跳过", empty: "无有效输入", ok: "已计算" }[r.status] || r.status;
        const node = ui.dsl.nodes.find(n => n.id === nodeId);
        const details = resultText(item);
        ui.el.summary.append(el("div", { class: "wf-output", "data-state": r.status }, [
          el("strong", { text: nodeId + " · " + state }),
          el("span", { text: item.upstream.length ? "来自 " + item.upstream.join("、") : "源数据" }),
          el("span", { text: item.layers ? item.layers + " 层 · " + item.height_range_m.join("–") + " m" : "" }),
          el("p", { text: details }),
          viewButton(item, node, ui.result),
        ]));
        lines.push(`[${nodeId}] ${item.component}`);
        lines.push("  " + JSON.stringify(item.result, null, 2).replace(/\n/g, "\n  "));
      }
      ui.el.result.textContent = lines.join("\n");
    }

    async function saveWorkflow() {
      if (!validateFields()) return;
      const name = await promptDialog("保存工作流", "工作流名称", "我的工作流");
      if (!name) return;
      try {
        await api.post("/api/workflows", { name, dsl: ui.dsl });
        ui.saved = (await api.get("/api/workflows")).items;
        draw(true);
        toast("已保存", "ok");
      } catch (err) {
        toast(err.message, "error", 4000);
      }
    }

    function validateFields() {
      const invalid = page.querySelector("input:invalid");
      if (invalid) invalid.reportValidity();
      return !invalid;
    }

    async function exportDsl() {
      if (!validateFields()) return;
      try {
        await saveFile(JSON.stringify(ui.dsl, null, 2), "weather_workflow_dsl.json", "application/json");
      } catch (err) {
        toast("导出失败：" + err.message, "error");
      }
    }

    draw();
    const observer = new ResizeObserver(drawGraph);
    observer.observe(page);
    return () => { observer.disconnect(); generation++; };
  },
};

// Lay out parallel branches by depth. Invalid cycles can still be edited and
// are reported by the server on run/save. Positions are only display metadata.
function layoutNodes(nodes, edges, width, block, narrow) {
  const levels = new Map();
  const positions = new Map();
  for (let i = 0; i < nodes.length; i++) {
    for (const { id } of nodes) {
      if (levels.has(id)) continue;
      const parents = edges.filter(e => e.to === id).map(e => e.from);
      if (parents.every(key => levels.has(key))) {
        levels.set(id, Math.max(0, ...parents.map(key => levels.get(key) + 1)));
      }
    }
  }
  const depth = Math.max(0, ...levels.values()) + 1;
  const groups = Array.from({ length: depth }, () => []);
  for (const node of nodes) groups[levels.get(node.id) || 0].push(node);
  const across = !narrow && depth <= 3;
  const capacity = Math.max(1, Math.floor((width - 6) / (block + 10)));
  const maxRows = Math.max(...groups.map(group => group.length));
  const columnX = (i, n) => n === 1 ? (width - block) / 2 : 10 + (width - block - 20) * i / (n - 1);
  let offset = 20;
  groups.forEach((group, level) => {
    group.forEach((node, i) => {
      const rows = Math.floor(i / capacity);
      const x = across ? columnX(level, depth) : columnX(i % capacity, Math.min(capacity, group.length - rows * capacity));
      const y = across ? 20 + (i + (maxRows - group.length) / 2) * 94 : offset + rows * 90;
      const manual = node.pos && Number.isFinite(node.pos.x) && Number.isFinite(node.pos.y);
      positions.set(node.id, manual ? {
        x: Math.max(4, Math.min(width - block - 4, node.pos.x)),
        y: Math.max(4, Math.min(3000, node.pos.y)),
      } : { x, y });
    });
    offset += Math.ceil(group.length / capacity) * 90;
  });
  return positions;
}

function attachDrag(canvas, ui, redraw) {
  let drag;
  canvas.addEventListener("pointerdown", event => {
    if (!ui.layout || drag || event.button !== 0) return;
    const rect = canvas.getBoundingClientRect();
    const x = event.clientX - rect.left, y = event.clientY - rect.top;
    const { points, width, height } = ui.layout;
    for (const node of [...ui.dsl.nodes].reverse()) {
      const pos = points.get(node.id);
      if (x >= pos.x && x <= pos.x + width && y >= pos.y && y <= pos.y + height) {
        canvas.setPointerCapture(event.pointerId);
        drag = { pointer: event.pointerId, node, dx: x - pos.x, dy: y - pos.y, maxY: rect.height - height - 5 };
        break;
      }
    }
  });
  canvas.addEventListener("pointermove", event => {
    if (drag?.pointer !== event.pointerId) return;
    const rect = canvas.getBoundingClientRect();
    drag.node.pos = {
      x: Math.max(4, Math.min(rect.width - ui.layout.width - 4, event.clientX - rect.left - drag.dx)),
      y: Math.max(4, Math.min(drag.maxY, event.clientY - rect.top - drag.dy)),
    };
    redraw();
  });
  canvas.addEventListener("lostpointercapture", () => { drag = null; });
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

function optionName(item) {
  const info = item.params ? " · " + metricScope(item.params.spec) : "";
  return item.category + " · " + item.name + info;
}

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}
