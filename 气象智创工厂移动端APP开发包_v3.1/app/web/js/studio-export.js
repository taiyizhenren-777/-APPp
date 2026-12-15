import { analyze, engineSource } from "./studio-engine.js";
import { compareRules, sampleCsv, labStyle } from "./studio-lab.js";
import { replayObservations, replayStyle } from "./studio-replay.js";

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
    const paired = metric === "vector_shear" || (metric === "formula" && formulaSpec?.upper_m != null);
    field("upper_m").disabled = !paired;
    field("upper_m").required = paired;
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
    byId("currentTime").textContent = sample ? sample.time + "　" + quantity(sample.value) : "无采样";
    byId("eventList").querySelectorAll("button").forEach((button, i) => {
      const event = result.events[i];
      button.setAttribute("aria-pressed", String(!!sample && index >= event.startIndex && index <= event.endIndex));
    });
    if (!sample) {
      drawTrace();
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
    const tickLabel = value => {
      const digits = spec.metric === "wind_speed" ? 1 : 3;
      const fixed = value.toFixed(digits);
      return fixed.length > 7 || (value && +fixed === 0) ? value.toExponential(1) : fixed;
    };
    const left = 61, right = width - 12, top = 11, bottom = 104;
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
      const text = svg("text", { x: px, y: py, "text-anchor": anchor, fill: "var(--sub)", "font-size": 11 });
      text.textContent = value;
      plot.append(text);
    }
    for (let i = 0; i <= 2; i += 1) {
      const h = top + (bottom - top) * i / 2;
      plot.append(svg("line", { x1: left, x2: right, y1: h, y2: h, stroke: "var(--border)" }));
      label(tickLabel(yMax - (yMax - yMin) * i / 2), left - 6, h + 4, "end");
    }
    const tickSamples = [inWindow[0]];
    const intervals = Math.min(8, Math.floor((right - left) / 86));
    for (let i = 1; i < intervals; i++) {
      const target = left + (right - left) * i / intervals;
      const closest = inWindow.reduce((a, b) => Math.abs(x(a.index) - target) < Math.abs(x(b.index) - target) ? a : b);
      if (x(closest.index) - x(tickSamples.at(-1).index) > 60 && right - x(closest.index) > 60) tickSamples.push(closest);
    }
    if (inWindow.length > 1) tickSamples.push(inWindow.at(-1));
    tickSamples.forEach((s, i) => {
      const time = String(s.time).match(/(?:^|[ T])(\d\d:\d\d)/)?.[1] || String(s.time);
      label(time, x(s.index), 132, i === 0 ? "start" : i === tickSamples.length - 1 ? "end" : "middle");
    });
    plot.append(svg("line", { x1: left, x2: right, y1: y(spec.threshold), y2: y(spec.threshold),
      stroke: "var(--gold)", "stroke-dasharray": "6 5" }));
    let line = "";
    let previous = null;
    const dots = [];
    for (const sample of inWindow) {
      if (sample.value === null) {
        previous = null;
        plot.append(svg("line", { x1: x(sample.index), x2: x(sample.index),
          y1: bottom + 4, y2: bottom + 9, stroke: "var(--missing)", "stroke-width": 2 }));
        continue;
      }
      const adjacent = previous && sample.contiguous && sample.index === previous.index + 1;
      line += (adjacent ? " L" : " M") + x(sample.index) + " " + y(sample.value);
      if (sample.hit || !adjacent) dots.push(svg("circle", {
        cx: x(sample.index), cy: y(sample.value), r: sample.hit ? 2.6 : 1.6, fill: sample.hit ? "var(--gold)" : "var(--aqua)",
      }));
      previous = sample;
    }
    plot.append(svg("path", { d: line, fill: "none", stroke: "var(--aqua)", "stroke-width": 2.4 }));
    dots.forEach(dot => plot.append(dot));
    if (selected !== null && result.samples[selected]?.eligible) {
      plot.append(svg("line", { x1: x(selected), x2: x(selected), y1: top, y2: bottom + 9, stroke: "var(--ink)" }));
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
    byId("hits").textContent = result.validCount ? result.hitCount : "—";
    byId("count").textContent = result.validCount ? result.events.length : "—";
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
      btn.onclick = () => {
        updateEvidence(event.peakIndex);
        if (window.innerWidth < 730) byId("reading").parentElement.scrollIntoView({ block: "center" });
      };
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
      title: metric === initialSpec.metric ? initialSpec.title : titles[metric],
      metric, lower_m: field("lower_m").valueAsNumber,
      upper_m: field("upper_m").disabled ? null : field("upper_m").valueAsNumber,
      threshold: field("threshold").valueAsNumber,
      min_samples: Number(field("min_samples").value), start_time: field("start_time").value,
      end_time: field("end_time").value,
    };
    try {
      const next = run(bundle, update);
      spec = update;
      result = next;
      selected = null;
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
      if (file.size > 32 * 1024 * 1024) throw Error("请选择 32 MB 以内的单份廓线。");
      const replacement = JSON.parse((await file.text()).replace(/^\uFEFF/, ""));
      validateReplacement(replacement);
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
  function validateReplacement(data) {
    const { times, heights, metrics } = data || {};
    if ((data.kind && data.kind !== "dbs") || !Array.isArray(heights) || !Array.isArray(times) ||
        !times.length || !heights.length || times.length > 100000 || heights.length > 4096 ||
        heights.some(h => !Number.isFinite(h) || h < 0) || new Set(heights).size !== heights.length) {
      throw Error("请检查 DBS 时间表与高度层表，高度须为不重复的非负数。");
    }
    let previous = -Infinity;
    for (const time of times) {
      const stamp = timestamp(time);
      if (typeof time !== "string" || !Number.isFinite(stamp) || stamp <= previous) {
        throw Error("时间须有效、递增且不重复。");
      }
      previous = stamp;
    }
    for (const matrix of [metrics?.wind, ...(metrics?.dir == null ? [] : [metrics.dir])]) {
      if (!Array.isArray(matrix) || matrix.length !== times.length || matrix.some(row =>
        !Array.isArray(row) || row.length !== heights.length || row.some(v => v !== null && !Number.isFinite(v)))) {
        throw Error("风速、风向矩阵须与时次和高度一一对应，缺测请填 null。");
      }
    }
  }
  byId("replay").onclick = () => replayObservations({
    spec, result, name: datasetName, selected, onSelect: updateEvidence,
  });
  byId("compare").onclick = () => compareRules({
    bundle, spec, result, run, name: datasetName, action: "应用试算",
    apply: (rule, next) => {
      spec = rule;
      result = next;
      selected = null;
      syncForm();
      paint();
      byId("status").textContent = "已应用 B 版参数，随附观测与初始版本仍可还原。";
    },
  });
  byId("reset").onclick = () => {
    spec = initialSpec;
    bundle = firstBundle;
    datasetName = metadata.dataset_name || bundle.name || bundle.date || "随附观测";
    result = run(bundle, spec);
    selected = null;
    syncForm();
    paint();
    byId("status").textContent = "已还原随附数据与初始条件";
  };
  function download(content, name, type) {
    const link = element("a");
    link.href = URL.createObjectURL(new Blob([content], { type: type + ";charset=utf-8" }));
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 2000);
  }
  byId("csv").onclick = () => download(sampleCsv(datasetName, spec, result), "风场逐时次判定.csv", "text/csv");
  byId("print").onclick = () => window.print();
  byId("brief").onclick = () => {
    const lines = [spec.title, datasetName + " · " + sourceLabel(), byId("scope").textContent,
      byId("coverage").textContent, result.validCount ? "达阈时次 " + result.hitCount + "，连续事件 " + result.events.length : "无有效观测，无法判定",
      byId("continuity").textContent, byId("method").textContent, ""];
    for (const event of result.events) lines.push(result.samples[event.startIndex].time + " 至 " +
      result.samples[event.endIndex].time + " · " + event.count + " 点 · 峰值 " + quantity(event.peak));
    if (selected !== null) {
      const sample = result.samples[selected];
      lines.push("", "当前证据 " + sample.time + " · " + quantity(sample.value));
      for (const r of sample.readings) lines.push(r.height + " m · 风速 " +
        (r.wind === null ? "缺测" : r.wind + " m/s") + " · 风向 " + (r.dir === null ? "缺测" : r.dir + "°"));
    }
    download("\uFEFF" + lines.join("\n"), "风场值班简报.txt", "text/plain");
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
  color-scheme: dark;
  --bg: #07101e; --panel: #0d1d30; --border: #253d56; --ink: #edf6ff; --sub: #abc0d7;
  --aqua: #64efdb; --sky: #83baff; --gold: #ffc381; --missing: #b4a4d5; --input: #081525;
  font: 15px/1.55 "Segoe UI","Noto Sans SC","Microsoft YaHei",sans-serif;
  background: var(--bg); color: var(--ink); font-variant-numeric: tabular-nums;
}
* { box-sizing: border-box; }
body { margin: 0; background: radial-gradient(ellipse 800px 450px at 72% 0,#11335475,transparent); }
h1,h2,h3,p { margin: 0; overflow-wrap: anywhere; }
h1 { margin: 9px 0; line-height: 1.24; font-size: clamp(24px,3vw,40px); letter-spacing: .02em; }
h2 { font-size: 18px; margin-bottom: 9px; }
h3 { font-size: 16px; margin: 12px 0 7px; }
p { color: var(--sub); margin: 4px 0; }
.mast,main { width: min(1170px,94vw); margin: auto; }
.mast { display: flex; align-items: center; gap: 12px; justify-content: space-between; padding: 25px 2px 17px; }
.mast > div { min-width: 0; }
.brand { color: var(--aqua); font-size: 13px; letter-spacing: .08em; display: flex; align-items: center; gap: 9px; }
.brand svg { height: 28px; width: 28px; }
.brand small { font: 11px "Bahnschrift",sans-serif; letter-spacing: .17em; }
#scope { margin-top: 6px; font-size: 14px; color: var(--ink); }
#dataset,.note,.legend,#status { color: var(--sub); font-size: 13px; }
main { display: grid; gap: 14px; padding-bottom: 44px; }
.metrics,.columns { display: grid; gap: 14px; grid-template-columns: repeat(4,minmax(0,1fr)); }
.columns { grid-template-columns: minmax(0,1fr) minmax(0,1.15fr); }
.metric,.panel {
  min-width: 0; padding: 17px 22px; border: 1px solid var(--border);
  border-radius: 15px; background: var(--panel);
}
.metric { display: grid; gap: 3px; padding-block: 13px; }
.metric small { color: var(--sub); font-size: 14px; }
.metric strong { font: 600 clamp(22px,2.4vw,34px)/1.2 "Bahnschrift","Segoe UI",sans-serif; overflow-wrap: anywhere; }
#peak { color: var(--aqua); }
#hits,#count { color: var(--gold); }
.trace { width: 100%; height: 171px; display: block; cursor: crosshair; }
.trace text { font-family: Consolas,monospace; }
.legend,.actions,.axis,.panel-title { display: flex; gap: 8px 16px; align-items: center; flex-wrap: wrap; }
.legend b { margin-right: 5px; }
.panel-title { justify-content: space-between; margin-bottom: 4px; }
.panel-title h2 { margin: 0; }
.panel-title .note { margin: 0; }
.axis { justify-content: space-between; margin-top: 8px; font-size: 13px; }
.axis label { flex: 1 1 320px; display: flex; gap: 12px; justify-content: flex-start; align-items: center; flex-wrap: wrap; }
.axis output { color: var(--aqua); font-weight: 600; }
.axis input { min-width: 120px; margin: 0; flex: 1; accent-color: var(--aqua); cursor: pointer; }
.controls { display: grid; gap: 10px; align-items: end; grid-template-columns: 1.4fr repeat(6,minmax(0,1fr)) .7fr; }
.controls label,.actions label { display: grid; gap: 6px; color: var(--sub); font-size: 13px; min-width: 0; }
.controls :is(select,input),.file {
  border: 1px solid var(--border); background: var(--input); color: var(--ink); padding: 6px 9px;
  min-width: 0; width: 100%; border-radius: 8px; height: 39px; font: inherit; font-size: 14px;
}
.actions { gap: 9px; margin-top: 14px; align-items: end; }
.mast .actions { margin-top: 0; justify-content: flex-end; }
.actions label { width: min(100%,360px); margin-right: auto; }
button {
  height: auto; min-height: 39px; padding: 7px 14px; border: 1px solid var(--aqua); color: #07262f;
  border-radius: 9px; background: var(--aqua); font: inherit; font-weight: 650; cursor: pointer;
}
button:not(.event) { white-space: nowrap; font-size: 14px; }
.secondary,.event { background: var(--input); border-color: var(--border); color: var(--ink); }
button:hover { filter: brightness(1.12); border-color: var(--aqua); }
button:disabled,input:disabled { cursor: default; opacity: .44; }
:focus-visible { outline: 2px solid var(--gold); outline-offset: 2px; }
#status { margin: 12px 0 0; color: var(--gold); }
#status:empty { display: none; }
#eventList { max-height: 281px; overflow: auto; display: grid; gap: 6px; scrollbar-width: thin; padding: 3px; }
.event { display: grid; gap: 4px; text-align: left; font-size: 14px; overflow-wrap: anywhere; }
.event[aria-pressed=true] { border-color: var(--aqua); background: #5cf4df11; }
.event span { color: var(--sub); font-size: 13px; font-weight: normal; }
#reading h3 { color: var(--aqua); }
table { width: 100%; border-collapse: collapse; margin-block: 12px; font-size: 14px; }
td,th { border-bottom: 1px solid var(--border); padding: 8px 6px; text-align: left; overflow-wrap: anywhere; }
th { color: var(--sub); }
summary { cursor: pointer; font-weight: bold; }
details[open] summary { margin-bottom: 12px; color: var(--aqua); }
pre { background: var(--input); padding: 16px; border-radius: 9px; max-height: 340px; white-space: pre-wrap; overflow-wrap: anywhere; overflow: auto; }
@media(max-width: 1120px) {
  .controls { grid-template-columns: repeat(4,minmax(0,1fr)); }
  .metric { padding: 12px 14px; }
}
@media(max-width: 730px) {
  :root { font-size: 14px; }
  .mast { display: grid; padding-block: 17px 12px; }
  .mast .actions { justify-content: flex-start; }
  .metrics,.controls { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .columns { grid-template-columns: minmax(0,1fr); }
  .columns .panel:last-child { order: -1; }
  .metrics,main,.columns { gap: 9px; }
  main { grid-template-columns: minmax(0,1fr); }
  .panel { padding: 14px; }
  .metric { padding: 12px; }
  .metric small { font-size: 12px; }
  .metric strong { font-size: 20px; }
  .brand small { font-size: 9px; }
  .legend { gap: 5px 12px; font-size: 12px; }
  .actions { gap: 7px; }
  button { padding-inline: 10px; }
  .axis output { width: 100%; }
  .axis input { flex-basis: 100%; }
  .axis { gap: 0; }
  .axis label { gap: 5px; }
  #timeAxis { font-size: 11px; }
  td,th { padding: 7px 3px; font-size: 12px; }
  #checks table { table-layout: fixed; }
}
@page { margin: 13mm; }
@media print {
  :root { color-scheme: light; --bg: white; --panel: white; --border: #bdccd8; --ink: #182538; --sub: #304a61;
    --aqua: #02655e; --gold: #a24610; --missing: #7c649b; --input: white; font-size: 10pt; }
  body { background: white; }
  .mast,main { display: block; width: 100%; padding: 0; }
  .actions,.controls-panel,details,.axis input,.lab,.brand svg { display: none !important; }
  #timeAxis { font-size: 10pt; }
  .metrics { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); }
  .columns { display: flex; flex-direction: column; gap: 0; }
  .columns .panel:last-child { order: -1; }
  .panel,.metrics { break-inside: avoid; margin-top: 8pt; }
  .metric,.panel { border-radius: 0; padding: 9pt; }
  .columns .panel:first-child { break-inside: auto; }
  #eventList { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); max-height: none; overflow: visible; }
  .event { break-inside: avoid; padding: 5pt; }
  .metric strong { font-size: 14pt; }
}
</style></head><body>
<header class="mast"><div>
<div class="brand"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
  <defs>
    <linearGradient id="a" x2="0.7" y2="1">
      <stop stop-color="#cbfff4"/><stop offset=".53" stop-color="#52edda"/><stop offset="1" stop-color="#459aff"/>
    </linearGradient>
  </defs>
  <g fill="url(#a)">
    <path d="M4 19C10 5 25 1 37 8C23 5 21 24 4 19Z"/>
    <path d="M2 25C23 31 27 5 43 14C27 14 22 42 2 25Z"/>
    <path d="M7 34C24 39 31 16 46 21C39 26 25 51 7 34Z"/>
    <path d="M21 43C31 42 40 29 45 28C42 40 31 46 21 43Z"/>
  </g>
</svg> 气象智创工厂 <small>OFFLINE &nbsp;/&nbsp; 离线复盘</small></div>
<h1 id="title">风场观测复盘</h1><p id="dataset"></p><p id="scope"></p></div>
<div class="actions"><button id="compare">对照实验</button><button class="secondary" id="replay">大屏回放</button><button class="secondary" id="reset">还原初始版本</button></div></header>
<main><section class="metrics" aria-label="观测统计">
<div class="metric"><small>有效 / 窗内时次</small><strong id="valid"></strong></div><div class="metric"><small>达阈时次</small><strong id="hits"></strong></div>
<div class="metric"><small>连续事件</small><strong id="count"></strong></div><div class="metric"><small>窗内峰值</small><strong id="peak"></strong></div></section>
<section class="panel"><div class="panel-title"><h2>观测时序</h2><p class="note" id="coverage"></p></div><svg class="trace" id="trace" viewBox="0 0 720 122" preserveAspectRatio="none" role="img" aria-label="观测时序，可拖动下方滑块查看原始读数"></svg>
<p class="legend"><span><b style="color:var(--aqua)">━</b>有效数值</span><span><b style="color:var(--gold)">●</b>达到阈值</span><span><b style="color:var(--missing)">╵</b>缺测</span><span><b style="color:var(--gold)">┄</b>阈值</span></p>
<div class="axis"><label><output id="currentTime"></output><input aria-label="证据时刻" id="cursor" type="range" step="1"></label><p id="timeAxis" class="note"></p></div></section>
<section class="panel controls-panel"><h2>复盘条件</h2><form id="rules" class="controls">
<label>指标<select name="metric"><option value="vector_shear">矢量风切变</option><option value="wind_speed">水平风速</option></select></label>
<label>高度 / 下层 m<input type="number" step="any" name="lower_m" list="heights" required></label>
<label>上层 m<input type="number" step="any" name="upper_m" list="heights" required></label>
<label><span>阈值 <span id="thresholdUnit"></span></span><input type="number" min="0" step="any" name="threshold" required></label>
<label>最少连续点数<input name="min_samples" type="number" min="1" step="1" required></label>
<label>开始时分<input type="time" name="start_time"></label><label>结束时分<input type="time" name="end_time"></label>
<button type="submit">重算</button><datalist id="heights"></datalist></form>
<div class="actions"><label>更换 DBS 数据文件<input class="file" id="replace" type="file" accept=".json,application/json"></label>
<button class="secondary" id="csv">逐时次 CSV</button>
<button class="secondary" id="brief">下载值班简报</button><button class="secondary" id="print">打印复盘</button></div><p id="status" role="status"></p></section>
<div class="columns"><section class="panel"><h2>连续事件</h2><div id="eventList"></div></section><section class="panel"><h2>原始读数</h2><div id="reading"></div></section></div>
<details class="panel" id="checks"><summary>算法验算</summary><div class="actions"><button id="checkButton">重跑 5 项验算</button><span id="checkTotal" role="status"></span></div>
<table><thead><tr><th>输入</th><th>预期</th><th>实算</th><th>结果</th></tr></thead><tbody id="checkRows"></tbody></table></details>
<details class="panel"><summary>计算方法与应用源码</summary><p id="method"></p><p id="continuity"></p><p>来源文件 · <span id="sourceFile"></span></p>
<h3>当前应用绑定</h3><pre id="currentCode"></pre><h3>初始生成记录 · <span id="generation"></span></h3><pre id="originalCode"></pre></details></main>
<script type="application/json" id="snapshot">${payload}</script><script>
${engineSource()}
${compareRules.toString()}
${replayObservations.toString()}
const replayStyle = ${jsonScript(replayStyle)};
${sampleCsv.toString()}
const labStyle = ${jsonScript(labStyle)};
${mountReport.toString()}
const initial = JSON.parse(document.getElementById("snapshot").textContent);
const initialSpec = ${jsonScript(spec)};
${formulaFunction}
function run(bundle, spec) { return analyze(bundle, spec${formulaFunction ? ", metric" : ""}); }
mountReport(run, verifyPhysics, initialSpec, initial.bundle, initial.metadata);
</script></body></html>`;
}
