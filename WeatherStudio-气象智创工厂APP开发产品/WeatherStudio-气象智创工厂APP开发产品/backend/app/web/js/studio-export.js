import { analyze, engineSource } from "./studio-engine.js";

function mountReport(run, verify, initialSpec, firstBundle, metadata) {
  const byId = id => document.getElementById(id);
  const form = byId("rules");
  const field = name => form.elements.namedItem(name);
  const ns = "http://www.w3.org/2000/svg";
  const formulaSpec = initialSpec.metric === "formula" ? initialSpec : null;
  const labels = { vector_shear: "矢量风切变", wind_speed: "水平风速", formula: formulaSpec?.formula_label };
  const titles = { vector_shear: "风切变事件复盘", wind_speed: "风速超阈复盘", formula: formulaSpec?.title };
  const units = { vector_shear: "s⁻¹", wind_speed: "m/s", formula: formulaSpec?.formula_unit };
  let spec = initialSpec;
  let bundle = firstBundle;
  let datasetName = metadata.dataset_name || bundle.name || bundle.date || "随附观测";
  let result;
  let selected = null;

  function element(tag, value) {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = value;
    return node;
  }

  function svg(tag, attrs) {
    const node = document.createElementNS(ns, tag);
    for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
    return node;
  }

  function quantity(value) {
    return value == null ? "缺测" : value.toFixed(spec.metric === "wind_speed" ? 2 : 5) + " " + result.unit;
  }

  function heightLabel() {
    return spec.upper_m == null || spec.metric === "wind_speed"
      ? spec.lower_m + " m" : spec.lower_m + "–" + spec.upper_m + " m";
  }

  function sourceLabel() {
    if (bundle.meta?.synthetic) return "合成示例";
    if (bundle.meta?.source === "open-meteo") return "Open-Meteo 数值天气模式";
    return bundle.meta?.badge || bundle.meta?.provider || bundle.meta?.source || "导入文件";
  }

  function metricControls(metric) {
    field("upper_m").disabled = metric === "wind_speed";
    field("upper_m").required = metric === "vector_shear";
    field("threshold").min = metric === "formula" ? "" : "0";
    byId("thresholdUnit").textContent = units[metric];
  }

  function syncForm() {
    for (const name of ["metric", "lower_m", "upper_m", "threshold", "min_samples", "start_time", "end_time"]) {
      field(name).value = spec[name] ?? "";
    }
    metricControls(spec.metric);
    const list = byId("heights");
    list.replaceChildren();
    bundle.heights.forEach(value => {
      const option = element("option");
      option.value = value;
      list.append(option);
    });
  }

  function updateEvidence(index) {
    selected = index;
    const sample = result.samples[index];
    const box = byId("reading");
    box.replaceChildren();
    if (!sample) {
      box.append(element("p", "当前时窗没有可回看的采样点。"));
      return;
    }
    box.append(element("h3", sample.time), element("p", sample.value === null
      ? "当前高度组合的有效观测不足。"
      : (sample.hit ? "达到阈值" : "未达阈值") + " · " + quantity(sample.value)));
    const table = element("table");
    const top = table.createTHead().insertRow();
    ["高度", "水平风速", "风向"].forEach(label => top.append(element("th", label)));
    const body = table.createTBody();
    for (const item of sample.readings) {
      const row = body.insertRow();
      row.insertCell().textContent = item.height + " m";
      row.insertCell().textContent = item.wind === null ? "缺测" : item.wind + " m/s";
      row.insertCell().textContent = item.dir === null ? "缺测" : item.dir + "°";
    }
    box.append(table);
    if (spec.metric === "vector_shear") {
      const scalar = sample.scalarGradient === null ? "缺测" : sample.scalarGradient.toFixed(5) + " s⁻¹";
      box.append(element("p", "仅用风速差计算的标量梯度 · " + scalar));
    }
    byId("cursor").value = index;
    drawTrace();
  }

  function drawTrace() {
    const plot = byId("trace");
    plot.replaceChildren();
    plot.onclick = null;
    const inWindow = result.samples.filter(s => s.eligible);
    if (!inWindow.length) return;
    const width = Math.max(240, Math.round(plot.getBoundingClientRect().width));
    plot.setAttribute("viewBox", "0 0 " + width + " 138");
    const left = 48, right = width - 12, top = 11, bottom = 104;
    const byTime = inWindow.every((s, i) => Number.isFinite(s.timestampMs) &&
      (i === 0 || s.timestampMs > inWindow[i - 1].timestampMs));
    const axisValue = s => byTime ? s.timestampMs : s.index;
    const first = axisValue(inWindow[0]), last = axisValue(inWindow.at(-1));
    const x = i => first === last ? (left + right) / 2 :
      left + (right - left) * (axisValue(result.samples[i]) - first) / (last - first);
    const minimum = inWindow.reduce((low, s) => s.value === null ? low : Math.min(low, s.value),
      Math.min(0, spec.threshold));
    const maximum = Math.max(0, result.peak ?? 0, spec.threshold);
    const padding = (maximum - minimum || 0.001) * 0.1;
    const yMin = minimum < 0 ? minimum - padding : 0;
    const yMax = maximum + padding;
    const y = v => bottom - (bottom - top) * (v - yMin) / (yMax - yMin);
    function label(value, px, py, anchor) {
      const text = svg("text", { x: px, y: py, "text-anchor": anchor, fill: "#51666a", "font-size": 11 });
      text.textContent = value;
      plot.append(text);
    }
    for (let i = 0; i <= 2; i += 1) {
      const h = top + (bottom - top) * i / 2;
      plot.append(svg("line", { x1: left, x2: right, y1: h, y2: h, stroke: "#d3dcd8" }));
      label((yMax - (yMax - yMin) * i / 2).toFixed(spec.metric === "wind_speed" ? 1 : 3), left - 6, h + 4, "end");
    }
    const tickSamples = inWindow.length <= 2 ? inWindow
      : [inWindow[0], inWindow[Math.floor(inWindow.length / 2)], inWindow.at(-1)];
    tickSamples.forEach((s, i) => {
      const time = String(s.time).match(/(?:^|[ T])(\d\d:\d\d)/)?.[1] || String(s.time);
      label(time, x(s.index), 132, i === 0 ? "start" : i === tickSamples.length - 1 ? "end" : "middle");
    });
    plot.append(svg("line", { x1: left, x2: right, y1: y(spec.threshold), y2: y(spec.threshold),
      stroke: "#a95c27", "stroke-dasharray": "6 5" }));
    let line = "";
    let previous = null;
    const dots = [];
    for (const sample of inWindow) {
      if (sample.value === null) {
        previous = null;
        plot.append(svg("line", { x1: x(sample.index), x2: x(sample.index),
          y1: bottom + 4, y2: bottom + 9, stroke: "#8e9599", "stroke-width": 2 }));
        continue;
      }
      const adjacent = previous && sample.contiguous && sample.index === previous.index + 1;
      line += (adjacent ? " L" : " M") + x(sample.index) + " " + y(sample.value);
      if (sample.hit || !adjacent) dots.push(svg("circle", {
        cx: x(sample.index), cy: y(sample.value), r: sample.hit ? 2.6 : 1.6, fill: sample.hit ? "#ac591e" : "#0e7065",
      }));
      previous = sample;
    }
    plot.append(svg("path", { d: line, fill: "none", stroke: "#0e7065", "stroke-width": 2.4 }));
    dots.forEach(dot => plot.append(dot));
    if (selected !== null && result.samples[selected]?.eligible) {
      plot.append(svg("line", { x1: x(selected), x2: x(selected), y1: top, y2: bottom + 9, stroke: "#1e3645" }));
    }
    plot.onclick = event => {
      const position = event.clientX - plot.getBoundingClientRect().left;
      const nearest = inWindow.reduce((best, sample) =>
        Math.abs(x(sample.index) - position) < Math.abs(x(best.index) - position) ? sample : best);
      updateEvidence(nearest.index);
    };
  }

  function paint() {
    const inWindow = result.samples.filter(sample => sample.eligible);
    document.title = spec.title || "风场观测复盘";
    byId("title").textContent = document.title;
    byId("dataset").textContent = datasetName + " · " + sourceLabel();
    byId("scope").textContent = labels[spec.metric] + "  /  " + heightLabel() + "  /  " + (spec.start_time || "00:00") +
      "–" + (spec.end_time || "23:59") + "  /  ≥ " + spec.threshold + " " + result.unit;
    byId("valid").textContent = result.validCount + " / " + inWindow.length;
    byId("hits").textContent = result.hitCount;
    byId("count").textContent = result.events.length;
    byId("peak").textContent = result.peak === null ? "无有效观测" : quantity(result.peak);
    const note = result.missingHeights.length
      ? "数据中没有 " + result.missingHeights.join("、") + " m 层。请从实际层表选择，高度不做替换。"
      : !inWindow.length ? "选择的时窗没有采样记录。"
      : !result.validCount ? "这个时窗没有足够的有效观测，无法判定是否超阈。"
      : "有效 " + result.validCount + " 个时次，观测不足 " + result.missingCount + " 个时次。";
    byId("coverage").textContent = note;
    byId("timeAxis").textContent = inWindow.length ? inWindow[0].time + "  至  " + inWindow.at(-1).time : "";
    const cursor = byId("cursor");
    cursor.disabled = !inWindow.length;
    cursor.min = inWindow[0]?.index ?? 0;
    cursor.max = inWindow.at(-1)?.index ?? 0;
    const events = byId("eventList");
    events.replaceChildren();
    const longest = result.events.reduce((best, event) =>
      !best || event.count > best.count ? event : best, null);
    if (!result.events.length) {
      const reason = !result.validCount ? "缺少有效观测。" : result.hitCount
        ? "已有超阈点，但连续点数未达到所设下限。" : "有效时次均未达到阈值。";
      events.append(element("p", reason));
    }
    for (const event of result.events) {
      const btn = element("button");
      btn.className = "event";
      const times = [result.samples[event.startIndex].time, result.samples[event.endIndex].time];
      const sameDate = times[0].slice(0, 11) === times[1].slice(0, 11);
      const endLabel = sameDate && times[1].length > 11 ? times[1].slice(11) : times[1];
      btn.append(element("strong", times[0] + " — " + endLabel),
        element("span", (event === longest ? "最长段 · " : "") + event.count + " 个采样点 · 峰值 " + quantity(event.peak)));
      btn.onclick = () => updateEvidence(event.peakIndex);
      events.append(btn);
    }
    byId("method").textContent = spec.metric === "formula"
      ? spec.formula_label + " = " + spec.formula + "（" + spec.formula_unit + "）。low、high 为下层、上层风速（m/s），dz 为层间距（m）。"
      : spec.metric === "vector_shear"
      ? "两层水平风按气象风向求矢量差的模，再除以层间距。两层均须有效，静风取零矢量。"
      : "使用所选实际高度的水平风速。静风按零值参与计算。";
    byId("continuity").textContent = "按未舍入值比较 ≥ " + spec.threshold + " " + result.unit +
      "。单段至少 " + spec.min_samples + " 个连续超阈点，缺测或采样时间中断时重新计段。";
    byId("sourceFile").textContent = bundle.source_file || "文件未提供原始文件名";
    const formulaCode = spec.metric === "formula"
      ? "export function metric(low, high, dz) {\n  return " + spec.formula + ";\n}\n\n" : "";
    byId("currentCode").textContent = "import { analyze } from './studio-engine.js';\n\nexport const spec = " +
      JSON.stringify(spec, null, 2) + ";\n\n" + formulaCode + "export function run(bundle) {\n  return analyze(bundle, spec" +
      (formulaCode ? ", metric" : "") + ");\n}";
    if (selected === null || !result.samples[selected]?.eligible) {
      selected = longest?.peakIndex ?? result.peakIndex ?? inWindow[0]?.index ?? null;
    }
    updateEvidence(selected);
  }

  field("metric").addEventListener("change", () => {
    const metric = field("metric").value;
    metricControls(metric);
    const defaultThreshold = { wind_speed: 8, vector_shear: 0.02, formula: formulaSpec?.threshold };
    field("threshold").value = metric === spec.metric ? spec.threshold : defaultThreshold[metric];
    if (metric === "formula" && spec.metric !== metric) {
      field("lower_m").value = formulaSpec.lower_m;
      field("upper_m").value = formulaSpec.upper_m ?? "";
    }
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    const metric = field("metric").value;
    const update = {
      ...(metric === "formula" ? formulaSpec : {}),
      title: spec.title === titles[spec.metric] ? titles[metric] : spec.title,
      metric, lower_m: field("lower_m").valueAsNumber,
      upper_m: metric === "wind_speed" || !field("upper_m").value ? null : field("upper_m").valueAsNumber,
      threshold: field("threshold").valueAsNumber,
      min_samples: Number(field("min_samples").value), start_time: field("start_time").value,
      end_time: field("end_time").value,
    };
    try {
      const next = run(bundle, update);
      spec = update;
      result = next;
      byId("status").textContent = "已按新条件重算";
      paint();
    } catch (err) {
      byId("status").textContent = err.message;
    }
  });
  byId("replace").addEventListener("change", async event => {
    const input = event.target;
    const file = input.files[0];
    if (!file) return;
    try {
      const replacement = JSON.parse((await file.text()).replace(/^\uFEFF/, ""));
      const next = run(replacement, spec);
      bundle = replacement;
      datasetName = bundle.name || file.name;
      selected = null;
      result = next;
      syncForm();
      paint();
      byId("status").textContent = "已载入 " + file.name;
    } catch (err) {
      byId("status").textContent = "文件未载入 · " + err.message;
    }
    input.value = "";
  });
  byId("cursor").oninput = event => {
    const index = Number(event.target.value);
    if (result.samples[index]?.eligible) updateEvidence(index);
    else {
      const step = index >= selected ? 1 : -1;
      let next = index;
      while (result.samples[next] && !result.samples[next].eligible) next += step;
      if (result.samples[next]) updateEvidence(next);
    }
  };
  window.addEventListener("resize", drawTrace);
  byId("brief").onclick = () => {
    const lines = [spec.title, datasetName + " · " + sourceLabel(), byId("scope").textContent,
      byId("coverage").textContent, "超阈时次 " + result.hitCount + "，连续事件 " + result.events.length,
      byId("continuity").textContent, byId("method").textContent, ""];
    for (const event of result.events) lines.push(result.samples[event.startIndex].time + " 至 " +
      result.samples[event.endIndex].time + " · " + event.count + " 点 · 峰值 " + quantity(event.peak));
    if (selected !== null) {
      const sample = result.samples[selected];
      lines.push("", "当前证据 " + sample.time + " · " + quantity(sample.value));
      for (const r of sample.readings) lines.push(r.height + " m · 风速 " +
        (r.wind === null ? "缺测" : r.wind + " m/s") + " · 风向 " + (r.dir === null ? "缺测" : r.dir + "°"));
    }
    const link = element("a");
    link.href = URL.createObjectURL(new Blob(["\uFEFF" + lines.join("\n")], { type: "text/plain;charset=utf-8" }));
    link.download = "风场值班简报.txt";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };

  byId("generation").textContent = metadata.mode || "本地应用";
  byId("originalCode").textContent = metadata.source || "此应用以随附初始参数生成。";
  function checkPhysics() {
    const rows = verify();
    byId("checkTotal").textContent = rows.filter(item => item.passed).length + " / " + rows.length + " 项通过";
    const body = byId("checkRows");
    body.replaceChildren();
    for (const item of rows) {
      const row = body.insertRow();
      for (const value of [item.name, item.expected, item.actual, item.passed ? "通过" : "失败"]) {
        row.insertCell().textContent = value;
      }
    }
  }
  byId("checkButton").onclick = checkPhysics;
  byId("checks").ontoggle = () => {
    if (byId("checks").open && !byId("checkRows").children.length) checkPhysics();
  };
  if (formulaSpec) field("metric").add(new Option(formulaSpec.formula_label, "formula"));
  syncForm();
  result = run(bundle, spec);
  paint();
}

function jsonScript(value) {
  // A dataset name or source filename may contain HTML, even inside an application/json element.
  return JSON.stringify(value).replace(/</g, "\\u003c");
}

// Emit only the arithmetic operations accepted by the engine. No free-form text is
// interpolated in the executable script (titles and source archives remain JSON).
function formulaJavascript(node) {
  if (Number.isFinite(node)) return String(node);
  if (["low", "high", "dz"].includes(node)) return node;
  const [op, ...children] = node;
  const args = children.map(formulaJavascript);
  if (["+", "-", "*", "/"].includes(op)) return "(" + args[0] + " " + op + " " + args[1] + ")";
  if (op === "neg") return "(-(" + args[0] + "))";
  if (["abs", "sqrt", "hypot", "min", "max"].includes(op)) return "Math." + op + "(" + args.join(", ") + ")";
  throw new Error("无法导出此公式运算。");
}

export function exportHtml(bundle, spec, metadata = {}) {
  const checked = analyze(bundle, spec);
  const formulaFunction = spec.metric === "formula"
    ? "function metric(low, high, dz) { return " + formulaJavascript(spec.expression) + "; }" : "";
  const snapshot = {
    name: bundle.name, date: bundle.date, kind: bundle.kind, origin: bundle.origin,
    meta: { badge: bundle.meta?.badge, synthetic: bundle.meta?.synthetic,
      provider: bundle.meta?.provider, source: bundle.meta?.source },
    source_file: String(bundle.source_file || "").split(/[\\/]/).pop(),
    times: bundle.times, heights: bundle.heights, step_sec: checked.stepSeconds,
    metrics: { wind: bundle.metrics.wind, dir: bundle.metrics.dir },
  };
  const context = { dataset_name: metadata.dataset_name, mode: metadata.mode, source: metadata.source };
  const payload = jsonScript({ bundle: snapshot, metadata: context });
  return `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>风场观测复盘</title><style>
:root {
  color-scheme:light;
  --ink:#193746;
  --secondary:#51666a;
  --line:#cbd7d3;
  --green:#0d645a;
  --paper:#f3f5ee;
  --white:#fffef9;
}
* {
  box-sizing:border-box;
}
body {
  margin:0;
  background:var(--paper);
  color:var(--ink);
  font:16px/1.55 "Segoe UI","Microsoft YaHei",sans-serif;
}
button,input,select {
  font:inherit;
}
button,select,input {
  color:var(--ink);
}
button {
  cursor:pointer;
}
button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible {
  outline:3px solid #b16d27;
  outline-offset:3px;
}
header {
  background:#173b3f;
  color:white;
  border-bottom:4px solid #cca666;
}
header>div,main {
  max-width:1120px;
  margin:auto;
  padding:28px clamp(16px,4vw,48px);
}
header>div {
  padding-top:35px;
  padding-bottom:28px;
}
.brand {
  font-size:13px;
  letter-spacing:.12em;
  color:#b7d5c6;
  font-weight:650;
}
h1,h2,h3,p {
  margin:0;
}
h1 {
  font-size:clamp(1.6rem,4vw,2.75rem);
  line-height:1.15;
  margin:13px 0;
}
h2 {
  font-size:1.18rem;
}
h3 {
  font-size:1rem;
}
#dataset {
  color:#d1e0d7;
}
#scope {
  font-variant-numeric:tabular-nums;
  color:#ddc398;
  margin-top:4px;
}
.metrics {
  display:grid;
  grid-template-columns:repeat(4,1fr);
  border-top:1px solid var(--ink);
  border-bottom:1px solid var(--ink);
  margin-bottom:20px;
}
.metric {
  padding:14px 8px;
  min-width:0;
}
.metric small,.legend,.note,label,.event span {
  color:var(--secondary);
}
.metric strong {
  display:block;
  font:650 clamp(1.05rem,3vw,2rem)/1.4 "Segoe UI",sans-serif;
  font-variant-numeric:tabular-nums;
}
.panel {
  background:var(--white);
  border:1px solid var(--line);
  border-radius:10px;
  padding:clamp(16px,3vw,25px);
  margin-top:15px;
}
.controls {
  display:flex;
  align-items:end;
  gap:10px 14px;
  flex-wrap:wrap;
  margin-top:12px;
}
label {
  display:flex;
  flex-direction:column;
  gap:4px;
  font-size:.83rem;
}
input,select {
  max-width:100%;
  border:1px solid #aabcb4;
  border-radius:5px;
  background:white;
  padding:7px 8px;
}
input[type=number] {
  width:96px;
}
input[disabled] {
  opacity:.45;
}
button,.action {
  display:inline-flex;
  align-items:center;
  justify-content:center;
  border:1px solid var(--green);
  border-radius:5px;
  background:var(--green);
  color:white;
  padding:8px 13px;
  font-weight:600;
  cursor:pointer;
}
.secondary {
  color:var(--green);
  background:white;
}
.action input {
  max-width:min(100%,240px);
}
.file {
  max-width:100%;
  font-size:.82rem;
}
#status {
  min-height:1.5em;
  color:var(--green);
  margin:8px 0 0;
}
.legend,.note,.event span {
  font-size:.85rem;
}
.legend {
  display:flex;
  gap:12px;
  flex-wrap:wrap;
}
.legend b {
  margin-right:4px;
}
.trace {
  display:block;
  width:100%;
  height:150px;
  cursor:crosshair;
}
#cursor {
  width:100%;
  accent-color:var(--green);
  padding:0;
}
.columns {
  display:grid;
  grid-template-columns:1fr 1fr;
  gap:16px;
}
.event {
  background:transparent;
  color:var(--ink);
  border:0;
  border-bottom:1px solid var(--line);
  border-radius:0;
  padding:11px 0;
  display:grid;
  justify-content:start;
  text-align:left;
  width:100%;
}
.event:hover {
  color:var(--green);
  background:#eef4ed;
}
#eventList {
  max-height:315px;
  overflow:auto;
}
#reading h3 {
  font-family:Consolas,monospace;
  color:var(--green);
  margin:12px 0 4px;
}
table {
  width:100%;
  border-collapse:collapse;
  margin-top:12px;
}
td,th {
  text-align:left;
  padding:7px 4px;
  border-bottom:1px solid var(--line);
  font-variant-numeric:tabular-nums;
}
th {
  font-size:.83rem;
}
.actions {
  display:flex;
  align-items:center;
  flex-wrap:wrap;
  gap:15px;
  margin-top:16px;
}
summary {
  cursor:pointer;
  font-weight:650;
}
pre {
  overflow:auto;
  background:#f2f5ef;
  padding:12px;
  font-size:.8rem;
}
details h3 {
  margin:15px 0 4px;
}
@media(max-width:650px) {
  .metrics {
    grid-template-columns:repeat(2,minmax(0,1fr));
  }
  .columns {
    grid-template-columns:1fr;
    gap:0;
  }
  .controls>label {
    flex:1 0 40%;
  }
  .controls input,.controls select {
    width:100%;
  }
  .trace {
    height:120px;
  }
}
#sourceFile {overflow-wrap:anywhere}
</style></head><body>
<header><div><div class="brand">气象智创工厂 · 离线复盘应用</div><h1 id="title">风场观测复盘</h1><p id="dataset"></p><p id="scope"></p></div></header>
<main><section class="metrics" aria-label="观测统计">
<div class="metric"><small>有效 / 窗内时次</small><strong id="valid"></strong></div><div class="metric"><small>超阈时次</small><strong id="hits"></strong></div>
<div class="metric"><small>连续事件</small><strong id="count"></strong></div><div class="metric"><small>窗内峰值</small><strong id="peak"></strong></div></section>
<section class="panel"><h2>观测时序</h2><p class="note" id="coverage"></p><svg class="trace" id="trace" viewBox="0 0 720 122" preserveAspectRatio="none" role="img" aria-label="观测时序，可拖动下方滑块查看原始读数"></svg>
<p class="legend"><span><b style="color:#0e7065">━</b>有效数值</span><span><b style="color:#ac591e">●</b>达到阈值</span><span><b style="color:#8e9599">╵</b>缺测</span><span><b style="color:#a95c27">┄</b>阈值</span></p>
<label>证据时刻<input id="cursor" type="range" step="1"></label><p id="timeAxis" class="note"></p></section>
<section class="panel"><h2>复盘条件</h2><form id="rules" class="controls">
<label>指标<select name="metric"><option value="vector_shear">矢量风切变</option><option value="wind_speed">水平风速</option></select></label>
<label>高度 / 下层 m<input type="number" step="any" name="lower_m" list="heights" required></label>
<label>上层 m<input type="number" step="any" name="upper_m" list="heights" required></label>
<label><span>阈值 <span id="thresholdUnit"></span></span><input type="number" min="0" step="any" name="threshold" required></label>
<label>最少连续点数<input name="min_samples" type="number" min="1" step="1" required></label>
<label>开始时分<input type="time" name="start_time"></label><label>结束时分<input type="time" name="end_time"></label>
<button type="submit">重算</button><datalist id="heights"></datalist></form>
<div class="actions"><label>更换 DBS 数据文件<input class="file" id="replace" type="file" accept=".json,application/json"></label>
<button class="secondary" id="brief">下载值班简报</button></div><p id="status" role="status"></p></section>
<div class="columns"><section class="panel"><h2>连续事件</h2><div id="eventList"></div></section><section class="panel"><h2>原始读数</h2><div id="reading"></div></section></div>
<details class="panel" id="checks"><summary>算法验算</summary><div class="actions"><button id="checkButton">重跑 5 项验算</button><span id="checkTotal" role="status"></span></div>
<table><thead><tr><th>输入</th><th>预期</th><th>实算</th><th>结果</th></tr></thead><tbody id="checkRows"></tbody></table></details>
<details class="panel"><summary>计算方法与应用源码</summary><p id="method"></p><p id="continuity"></p><p>来源文件 · <span id="sourceFile"></span></p>
<h3>当前应用绑定</h3><pre id="currentCode"></pre><h3>初始生成记录 · <span id="generation"></span></h3><pre id="originalCode"></pre></details></main>
<script type="application/json" id="snapshot">${payload}</script><script>
${engineSource()}
${mountReport.toString()}
const initial = JSON.parse(document.getElementById("snapshot").textContent);
const initialSpec = ${jsonScript(spec)};
${formulaFunction}
function run(bundle, spec) { return analyze(bundle, spec${formulaFunction ? ", metric" : ""}); }
mountReport(run, verifyPhysics, initialSpec, initial.bundle, initial.metadata);
</script></body></html>`;
}
