/*
 * 应用工坊（/studio）
 * 一句话需求 → /api/studio/compile 得到判据 spec → analyze() 在真实 DBS 时序上逐时次验证
 * → 追问修改（携带 previous spec）→ 对比前后数字 → 单文件 HTML 导出。
 * 约定：所有动态文本一律 textContent；SVG 原生绘制，无第三方依赖。
 */
import * as api from "../api.js";
import { state } from "../store.js";
import { saveFile, toast } from "../ui.js";
import { analyze, windValue, directionValue } from "../studio-engine.js";
import { compareRules, sampleCsv } from "../studio-lab.js";
import { exportHtml } from "../studio-export.js";
import { methodPanel } from "../studio-verification.js";
import { windSurface } from "../studio-surface.js";
import { replayObservations } from "../studio-replay.js";

const SVG_NS = "http://www.w3.org/2000/svg";
let uidSeed = 0;

/* ------------------------------------------------------------------ */
/* 常量                                                                */
/* ------------------------------------------------------------------ */

const METRIC_LABEL = { vector_shear: "矢量风切变", wind_speed: "水平风速", formula: "自定义公式" };
const MODE_LABEL = { tuned: "手动调参", model: "模型生成", local: "本地编译", local_fallback: "模型失败后本地编译" };

const FIELDS = [
  ["metric", "指标"],
  ["lower_m", "下层高度"],
  ["upper_m", "上层高度"],
  ["threshold", "阈值"],
  ["min_samples", "最少连续"],
  ["start_time", "开始时刻"],
  ["end_time", "结束时刻"],
  ["title", "名称"],
  ["formula_label", "指标名"], ["formula_unit", "指标单位"], ["formula", "指标公式"],
];

function examplesFor(bundle) {
  const heights = bundle?.heights || [];
  if (!heights.length) return [];
  const sorted = [...heights].sort((a, b) => a - b);
  const low = heights.includes(127) && sorted.at(-1) > 127 ? 127 : sorted[0];
  const upper = sorted.find(height => height > low);
  const items = [];
  if (upper !== undefined && bundle.metrics.dir?.length) items.push({
    id: "shear", tag: "矢量风切变", title: "两层风切变事件",
    prompt: `分析 ${low}–${upper} 米矢量风切变，阈值 0.020 s⁻¹。`,
  });
  items.push({ id: "gale", tag: "风速", title: "持续大风过程",
    prompt: `分析 ${low} 米风速，阈值 8 m/s，至少连续 2 个时次。` });
  items.push({ id: "formula", tag: "自定义指标", title: "用风速生成动压应用",
    prompt: `分析 ${low} 米的动压，空气密度取 1.225 kg/m³，阈值 40 Pa。` });
  if (upper !== undefined) items.push({
    id: "rms", tag: "双层公式", title: "均方根风速",
    prompt: `分析 ${low}–${upper} 米，指标名为双层均方根风速，单位 m/s，公式 Math.sqrt((low*low+high*high)/2)，阈值 8 m/s，至少连续 2 个时次。`,
    caption: `${low} m 和 ${upper} m 两层风速各自平方，取平均后开方。`,
  });
  return items;
}

const SYMBOLS = {
  shear: "M3 7h16l-4-4M21 17H5l4 4M10 13l4-2",
  gale: "M2 8h11a3 3 0 1 0-3-3M2 12h17a2 2 0 1 0-2-2M2 16h11a3 3 0 1 1-3 3",
  formula: "M3 17a10 10 0 1 1 18 0M12 15l5-6M6 11l2 1M12 6v2M5 20h14",
  rms: "M2 13h3l3 7L12 4h10M14 11l6 6M14 17l6-6",
};
function exampleIcon(id) {
  return sv("svg", { viewBox: "0 0 24 24", width: "24", height: "24", fill: "none", stroke: "currentColor",
    "stroke-linecap": "round", "stroke-linejoin": "round", "stroke-width": "1.6", "aria-hidden": "true" },
    [sv("path", { d: SYMBOLS[id] })]);
}

const COMPASS = ["北", "北东北", "东北", "东东北", "东", "东东南", "东南", "南东南",
  "南", "南西南", "西南", "西西南", "西", "西西北", "西北", "北西北"];

const LAYER_COLORS = ["st-c0", "st-c1", "st-c2", "st-c3"];

/* ------------------------------------------------------------------ */
/* DOM 工具（只用 textContent）                                         */
/* ------------------------------------------------------------------ */

function append(node, children) {
  for (const child of [].concat(children)) {
    if (child == null || child === false) continue;
    node.appendChild(typeof child === "string" || typeof child === "number"
      ? document.createTextNode(String(child)) : child);
  }
  return node;
}

function h(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value == null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = String(value);
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else node.setAttribute(key, value === true ? "" : String(value));
  }
  return append(node, children);
}

function sv(tag, attrs = {}, children = []) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value == null || value === false) continue;
    if (key === "text") node.textContent = String(value);
    else node.setAttribute(key, String(value));
  }
  return append(node, children);
}

function clear(node) {
  while (node && node.firstChild) node.removeChild(node.firstChild);
  return node;
}

/* ------------------------------------------------------------------ */
/* 数值与时间                                                          */
/* ------------------------------------------------------------------ */

const isNum = (v) => typeof v === "number" && Number.isFinite(v);
const rawValid = (v) => isNum(v) && v !== 999 && v > -999 && v < 900;

function fmtVal(v) {
  if (!isNum(v)) return "—";
  const a = Math.abs(v);
  if (a === 0) return "0";
  if (a >= 100000) return v.toExponential(2);
  if (a >= 100) return v.toFixed(0);
  if (a >= 10) return v.toFixed(1);
  if (a >= 1) return v.toFixed(2);
  return String(Number(v.toPrecision(4)));
}

function fmtDelta(v) {
  if (!isNum(v) || v === 0) return "±0";
  return (v > 0 ? "+" : "−") + fmtVal(Math.abs(v));
}

function pct(a, b) {
  if (!b) return "—";
  return `${Math.round((a / b) * 100)}%`;
}

function parseStamp(text) {
  const str = String(text == null ? "" : text);
  const full = /(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?/.exec(str);
  if (full) {
    return Date.UTC(+full[1], +full[2] - 1, +full[3], +full[4], +full[5], +(full[6] || 0));
  }
  const short = /^(\d{1,2}):(\d{2})/.exec(str.trim());
  if (short) return (+short[1] * 60 + +short[2]) * 60000;
  return null;
}

function hhmm(text) {
  const m = /(\d{1,2}):(\d{2})/.exec(String(text == null ? "" : text));
  return m ? `${m[1].padStart(2, "0")}:${m[2]}` : String(text || "—");
}

function stampLabel(ms) {
  const d = new Date(ms);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
}

function compass(deg) {
  if (!rawValid(deg)) return "";
  return COMPASS[Math.round((((deg % 360) + 360) % 360) / 22.5) % 16];
}

function niceTicks(min, max, count = 5) {
  if (!isNum(min) || !isNum(max)) return { lo: 0, hi: 1, ticks: [0, 0.5, 1] };
  if (max <= min) max = min + (Math.abs(min) || 1);
  const raw = (max - min) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const norm = raw / mag;
  const step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Number(v.toPrecision(12)));
  return { lo, hi, ticks };
}

function basename(path) {
  const parts = String(path || "").split(/[\\/]/);
  return parts[parts.length - 1] || "";
}

function nearestIdx(list, target) {
  let best = -1;
  let diff = Infinity;
  (list || []).forEach((value, index) => {
    const d = Math.abs(Number(value) - target);
    if (d < diff) { diff = d; best = index; }
  });
  return best;
}

/* ------------------------------------------------------------------ */
/* spec 展示                                                           */
/* ------------------------------------------------------------------ */

function fieldText(key, value, unit) {
  if (key === "metric") return METRIC_LABEL[value] || String(value || "—");
  if (key === "lower_m" || key === "upper_m") return isNum(Number(value)) && value !== "" && value != null ? `${value} m` : "—";
  if (key === "threshold") return isNum(Number(value)) && value != null ? `${fmtVal(Number(value))}${unit ? " " + unit : ""}` : "—";
  if (key === "min_samples") return value != null && value !== "" ? `${value} 个时次` : "—";
  if (key === "start_time") return value ? hhmm(value) : "不限（全天）";
  if (key === "end_time") return value ? hhmm(value) : "不限（全天）";
  return value == null || value === "" ? "—" : String(value);
}

function specDiff(prev, next) {
  if (!prev || !next) return [];
  const out = [];
  for (const [key, label] of FIELDS) {
    const a = prev[key] == null ? "" : prev[key];
    const b = next[key] == null ? "" : next[key];
    if (String(a) !== String(b)) out.push({ key, label, from: a, to: b });
  }
  return out;
}

function layerText(spec) {
  if (!spec) return "—";
  const lo = spec.lower_m;
  const up = spec.upper_m;
  if (spec.metric === "vector_shear" || (up != null && up !== "" && Number(up) !== Number(lo))) {
    return `${lo ?? "?"}–${up ?? "?"} m`;
  }
  return `${lo ?? "?"} m`;
}

function windowText(spec) {
  if (!spec) return "—";
  if (!spec.start_time && !spec.end_time) return "全天";
  return `${spec.start_time ? hhmm(spec.start_time) : "00:00"}–${spec.end_time ? hhmm(spec.end_time) : "24:00"}`;
}

/* ------------------------------------------------------------------ */
/* 编译返回的规范化                                                     */
/* ------------------------------------------------------------------ */

function statusOf(raw) {
  if (raw === true) return "pass";
  if (raw === false) return "fail";
  const r = String(raw == null ? "" : raw).toLowerCase();
  if (/pass|ok|success|通过|true/.test(r)) return "pass";
  if (/warn|警告|adjust|clamp|修正|default/.test(r)) return "warn";
  if (/fail|error|错误|失败|false|reject/.test(r)) return "fail";
  return "info";
}

function shortJson(value, max = 160) {
  let text;
  try { text = typeof value === "string" ? value : JSON.stringify(value); } catch (err) { text = String(value); }
  return text.length > max ? text.slice(0, max) + "…" : text;
}

function normChecks(checks) {
  if (!checks) return [];
  const list = Array.isArray(checks)
    ? checks
    : Object.entries(checks).map(([k, v]) => (v && typeof v === "object" ? { name: k, ...v } : { name: k, status: v }));
  return list.map((c) => {
    if (c == null) return null;
    if (typeof c !== "object") return { label: String(c), status: "info", detail: "" };
    const label = c.label || c.name || c.title || c.id || c.check || c.rule || c.message || "校验项";
    let status = "info";
    if (c.ok != null) status = statusOf(c.ok);
    else if (c.passed != null) status = statusOf(c.passed);
    else if (c.pass != null) status = statusOf(c.pass);
    else if (c.status != null || c.level != null || c.result != null) status = statusOf(c.status ?? c.level ?? c.result);
    let detail = c.detail || c.reason || c.hint || (c.message && c.message !== label ? c.message : "");
    if (!detail) {
      const rest = { ...c };
      ["label", "name", "title", "id", "check", "rule", "message", "ok", "passed", "pass", "status", "level", "result"]
        .forEach((k) => delete rest[k]);
      if (Object.keys(rest).length) detail = shortJson(rest);
    }
    return { label: String(label), status, detail: detail ? String(detail) : "" };
  }).filter(Boolean);
}

function normChanges(changes) {
  if (!changes) return [];
  if (typeof changes === "string") return [{ text: changes }];
  const list = Array.isArray(changes)
    ? changes
    : Object.entries(changes).map(([k, v]) => {
      if (Array.isArray(v)) return { field: k, from: v[0], to: v[1] };
      if (v && typeof v === "object") return { field: k, ...v };
      return { field: k, to: v };
    });
  return list.map((c) => {
    if (c == null) return null;
    if (typeof c !== "object") return { text: String(c) };
    const field = c.field || c.key || c.path || c.name || "";
    const from = c.from ?? c.before ?? c.old ?? c.previous;
    const to = c.to ?? c.after ?? c.new ?? c.value ?? c.next;
    const note = c.reason || c.note || c.message || c.detail || "";
    return { field: String(field), from, to, note: String(note), text: "" };
  }).filter(Boolean);
}

/* ------------------------------------------------------------------ */
/* 分析结果规范化                                                       */
/* ------------------------------------------------------------------ */

function normalizeAnalysis(raw, spec) {
  const samples = Array.isArray(raw && raw.samples) ? raw.samples : [];
  const events = Array.isArray(raw && raw.events) ? raw.events : [];
  const posMap = new Map();
  samples.forEach((smp, pos) => posMap.set(Number.isInteger(smp && smp.index) ? smp.index : pos, pos));
  const pos = (index) => (posMap.has(index) ? posMap.get(index) : index);
  let eligibleCount = 0;
  let validCount = 0;
  let missingCount = 0;
  let hitCount = 0;
  samples.forEach((smp) => {
    if (!smp || !smp.eligible) return;
    eligibleCount += 1;
    if (isNum(smp.value)) validCount += 1; else missingCount += 1;
    if (smp.hit) hitCount += 1;
  });
  let peakPos = -1;
  let peakVal = null;
  const p = raw && raw.peak;
  if (p && typeof p === "object") {
    if (isNum(p.value)) peakVal = p.value;
    if (Number.isInteger(p.index)) peakPos = pos(p.index);
  } else if (isNum(p)) peakVal = p;
  if (peakPos < 0) {
    samples.forEach((smp, i) => {
      if (smp && smp.eligible && isNum(smp.value) && (peakPos < 0 || smp.value > samples[peakPos].value)) peakPos = i;
    });
    if (peakVal == null && peakPos >= 0) peakVal = samples[peakPos].value;
  }
  const evs = events.map((ev, k) => ({
    k,
    start: pos(ev.startIndex),
    end: pos(ev.endIndex),
    peakPos: pos(ev.peakIndex),
    count: isNum(ev.count) ? ev.count : pos(ev.endIndex) - pos(ev.startIndex) + 1,
    peak: isNum(ev.peak) ? ev.peak : null,
  }));
  return {
    raw,
    spec,
    samples,
    events: evs,
    unit: (raw && raw.unit) || (spec && spec.metric === "wind_speed" ? "m/s" : ""),
    eligibleCount,
    validCount: isNum(raw && raw.validCount) ? raw.validCount : validCount,
    missingCount: isNum(raw && raw.missingCount) ? raw.missingCount : missingCount,
    hitCount: isNum(raw && raw.hitCount) ? raw.hitCount : hitCount,
    peakPos,
    peakVal,
    missingHeights: Array.isArray(raw && raw.missingHeights) ? raw.missingHeights : [],
  };
}

/* ------------------------------------------------------------------ */
/* 图表公共部分                                                         */
/* ------------------------------------------------------------------ */

function buildTimeline(samples, bundle) {
  const times = (bundle && bundle.times) || [];
  const n = samples.length;
  const labels = samples.map((smp, i) => times[Number.isInteger(smp.index) ? smp.index : i] || smp.time || "");
  const stamps = labels.map(parseStamp);
  const ok = n > 1 && stamps.every((t) => t != null) && stamps[n - 1] > stamps[0];
  const pos = ok ? stamps : samples.map((_, i) => i);
  return {
    n,
    ok,
    labels,
    pos,
    t0: pos[0] || 0,
    t1: n > 1 ? pos[n - 1] : 1,
  };
}

function makeFrame(host, timeline, opt) {
  const width = Math.max(300, Math.round(host.clientWidth || 640));
  const height = opt.height;
  const m = opt.margin;
  const plot = { l: m.l, t: m.t, w: width - m.l - m.r, h: height - m.t - m.b };
  const span = timeline.t1 - timeline.t0 || 1;
  const xs = timeline.pos.map((p) => plot.l + ((p - timeline.t0) / span) * plot.w);
  const half = timeline.n > 1 ? plot.w / (timeline.n - 1) / 2 : plot.w / 2;
  const svg = sv("svg", {
    class: opt.cls,
    viewBox: `0 0 ${width} ${height}`,
    width: "100%",
    height,
    preserveAspectRatio: "none",
    "aria-hidden": "true",
    focusable: "false",
  });
  return { svg, width, height, plot, xs, half };
}

function drawXAxis(g, frame, timeline, y) {
  const { plot, xs } = frame;
  g.appendChild(sv("line", { class: "st-axis", x1: plot.l, x2: plot.l + plot.w, y1: y, y2: y }));
  if (timeline.ok) {
    const span = timeline.t1 - timeline.t0;
    const minute = 60000, day = 1440;
    const maxLabels = Math.max(2, Math.floor(plot.w / (span > day * minute ? 84 : 58)));
    const minStep = span / minute / maxLabels;
    const step = [1, 2, 5, 10, 15, 30, 60, 120, 180, 240, 360, 720, day].find(n => n >= minStep)
      || day * Math.ceil(minStep / day);
    // Long or sparsely sampled imports must not create a DOM tick per elapsed hour.
    const tick = (step < 60 || step >= day ? step : 60) * minute;
    const xOf = (t) => plot.l + ((t - timeline.t0) / span) * plot.w;
    for (let t = Math.ceil(timeline.t0 / tick) * tick; t <= timeline.t1 + 1; t += tick) {
      const major = t % (step * minute) === 0;
      const date = new Date(t).toISOString();
      const label = step >= day ? date.slice(span >= 365 * day * minute ? 0 : 5, 10)
        : span > day * minute && t % (day * minute) === 0 ? date.slice(5, 10) : stampLabel(t);
      const x = xOf(t);
      g.appendChild(sv("line", { class: major ? "st-tick" : "st-tick minor", x1: x, x2: x, y1: y, y2: y + (major ? 5 : 3) }));
      if (major) g.appendChild(sv("text", { class: "st-tick-label", x, y: y + 16, "text-anchor": "middle", text: label }));
    }
  } else {
    const every = Math.max(1, Math.ceil(timeline.n / Math.max(2, Math.floor(plot.w / 58))));
    for (let i = 0; i < timeline.n; i += every) {
      g.appendChild(sv("line", { class: "st-tick", x1: xs[i], x2: xs[i], y1: y, y2: y + 5 }));
      g.appendChild(sv("text", { class: "st-tick-label", x: xs[i], y: y + 16, "text-anchor": "middle", text: hhmm(timeline.labels[i]) }));
    }
  }
}

function drawYAxis(g, frame, scale, yOf, fmt) {
  const { plot } = frame;
  for (const tick of scale.ticks) {
    const y = yOf(tick);
    if (y < plot.t - 1 || y > plot.t + plot.h + 1) continue;
    g.appendChild(sv("line", { class: "st-grid", x1: plot.l, x2: plot.l + plot.w, y1: y, y2: y }));
    g.appendChild(sv("text", { class: "st-tick-label", x: plot.l - 6, y: y + 3.5, "text-anchor": "end", text: fmt(tick) }));
  }
}

/** 连续有效值连线，缺测处断开；孤立点单独返回以画点。 */
function segmentPath(n, xs, yOf, valueAt, include, adjacent) {
  let d = "";
  let runStart = -1;
  const isolated = [];
  for (let i = 0; i <= n; i += 1) {
    if (i < n && runStart >= 0 && adjacent && !adjacent(i)) {
      if (runStart === i - 1) isolated.push(runStart);
      runStart = -1;
    }
    const v = i < n && include(i) ? valueAt(i) : null;
    if (isNum(v)) {
      d += `${runStart < 0 ? "M" : "L"}${xs[i].toFixed(1)} ${yOf(v).toFixed(1)}`;
      if (runStart < 0) runStart = i;
    } else {
      if (runStart >= 0 && runStart === i - 1) isolated.push(runStart);
      runStart = -1;
    }
  }
  return { d, isolated };
}

function runsOf(n, test) {
  const runs = [];
  let start = -1;
  for (let i = 0; i <= n; i += 1) {
    const on = i < n && test(i);
    if (on && start < 0) start = i;
    if (!on && start >= 0) { runs.push([start, i - 1]); start = -1; }
  }
  return runs;
}

function arrowPath(cx, cy, size, deg) {
  // 气象风向为“来向”，箭头指向去向（+180°）
  const rot = (((deg + 180) % 360) * Math.PI) / 180;
  const pt = (dx, dy) => {
    const x = cx + dx * Math.cos(rot) - dy * Math.sin(rot);
    const y = cy + dx * Math.sin(rot) + dy * Math.cos(rot);
    return `${x.toFixed(1)} ${y.toFixed(1)}`;
  };
  const s = size / 2;
  // 屏幕坐标 y 向下：未旋转时指向正上方（北），旋转后按罗盘方向
  return `M${pt(0, s)}L${pt(0, -s)}M${pt(-s * 0.55, -s * 0.35)}L${pt(0, -s)}L${pt(s * 0.55, -s * 0.35)}`;
}

function windArrowSvg(deg, size = 18) {
  const svg = sv("svg", { class: "st-arrow", viewBox: `0 0 ${size} ${size}`, width: size, height: size, "aria-hidden": "true" });
  if (rawValid(deg)) svg.appendChild(sv("path", { d: arrowPath(size / 2, size / 2, size - 4, deg) }));
  else svg.appendChild(sv("circle", { cx: size / 2, cy: size / 2, r: 1.5 }));
  return svg;
}

/* ------------------------------------------------------------------ */
/* 页面                                                                */
/* ------------------------------------------------------------------ */

export default {
  title: "应用工坊",
  async mount(root, ctx = {}) {
    const params = (ctx && ctx.params) || {};
    const uid = `st${++uidSeed}`;
    let alive = true;
    let surface, lab, replay;
    let loading = false;
    let samplePrompt = "";
    let resizeRaf = 0;
    let resizeObs = null;
    const programs = new WeakMap();

    const S = {
      datasets: [],
      dataset: null,
      bundle: null,
      spec: null,
      prevSpec: null,
      compile: null,
      an: null,
      prevAn: null,
      revisions: [],
      current: -1,
      selected: 0,
      hover: null,
      mode: "followup",
      busy: false,
      tab: "checks",
      token: 0,
      savedKey: "", savedId: "", saving: false,
    };
    const R = {};
    const charts = [];

    const page = h("section", { class: "page studio", "data-testid": "studio-page", "aria-busy": "true" });
    root.appendChild(page);

    buildShell();
    if (params.prompt) R.prompt.value = String(params.prompt).slice(0, 600);
    await loadInitial();

    return () => {
      alive = false;
      lab?.close();
      replay?.close();
      surface?.dispose();
      cancelAnimationFrame(resizeRaf);
      if (resizeObs) resizeObs.disconnect();
    };

    /* ============================== 骨架 ============================== */

    function buildShell() {
      R.dsSelect = h("select", {
        class: "input st-ds-select",
        id: `${uid}-ds`,
        "data-testid": "studio-dataset",
        disabled: true,
        onchange: () => {
          const item = S.datasets.find((d) => d.id === R.dsSelect.value);
          if (item) loadBundle(item);
        },
      });
      R.dsMeta = h("div", { class: "st-ds-meta", "data-testid": "studio-dataset-meta", text: "正在载入数据集…" });

      const head = h("header", { class: "st-head" }, [
        h("div", { class: "st-head-text" }, [
          h("h2", { class: "st-title", text: "应用工坊" }),
          h("p", { class: "st-sub", text: "用中文描述需求，生成一款能追溯到原始观测的气象应用。" }),
        ]),
        h("div", { class: "st-head-tools" }, [
          h("div", { class: "st-data-label" }, [
            h("label", { class: "st-label", for: `${uid}-ds`, text: "观测数据" }),
            h("a", { href: "#/datasets", text: "导入数据 ↗" }),
          ]),
          R.dsSelect,
          R.dsMeta,
        ]),
      ]);

      R.fatal = h("div", { class: "st-fatal", role: "alert", "data-testid": "studio-fatal", hidden: true });

      R.side = h("aside", { class: "st-side" }, [buildComposer(), buildSpecPanel(), buildHistoryPanel()]);
      R.main = h("div", { class: "st-main", "data-testid": "studio-main" }, [buildEmpty(), buildResult()]);

      page.appendChild(head);
      page.appendChild(R.fatal);
      page.append(h("div", { class: "st-grid" }, [R.side, R.main]), R.library);
    }

    function buildComposer() {
      R.localOnly = h("input", { type: "checkbox", id: uid + "-local", "data-testid": "studio-local" });
      R.progress = h("div", { class: "st-progress", hidden: true, role: "status" });
      R.modeTag = h("span", { class: "st-chip-tag", "data-testid": "studio-mode-tag", text: "新建" });
      R.prompt = h("textarea", {
        class: "input st-prompt",
        id: `${uid}-prompt`,
        rows: "4",
        maxlength: "600",
        "data-testid": "studio-prompt",
        placeholder: "例如：300 米风速超过 10 m/s 连续 2 个时次就报警，只看 08:00–20:00",
        onkeydown: (event) => {
          if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            submit(R.prompt.value);
          }
        },
      });

      R.modeFollow = h("button", {
        type: "button", class: "st-seg-btn", "data-testid": "studio-mode-followup", "aria-pressed": "true",
        onclick: () => setMode("followup"),
      }, "在当前配置上追问");
      R.modeNew = h("button", {
        type: "button", class: "st-seg-btn", "data-testid": "studio-mode-new", "aria-pressed": "false",
        onclick: () => setMode("new"),
      }, "重新生成");
      R.modeSeg = h("div", { class: "st-seg", role: "group", "aria-label": "提交方式", hidden: true }, [R.modeFollow, R.modeNew]);

      R.chips = h("div", { class: "st-chips", "data-testid": "studio-suggestions" });
      R.chipsLabel = h("div", { class: "st-label", text: "可用示例" });

      R.submit = h("button", {
        type: "button", class: "btn primary st-submit", "data-testid": "studio-compile", onclick: () => submit(R.prompt.value),
      }, "生成应用");
      R.error = h("div", { class: "st-error", role: "alert", "data-testid": "studio-error", hidden: true });

      return h("section", { class: "st-panel st-compose", "data-testid": "studio-composer", "aria-labelledby": `${uid}-compose-h` }, [
        h("div", { class: "st-panel-head" }, [
          h("h3", { class: "st-h", id: `${uid}-compose-h` }, [h("label", { for: `${uid}-prompt`, text: "描述你的应用" })]),
          R.modeTag,
        ]),
        R.modeSeg,
        h("p", { class: "st-compose-hint", text: "写下高度、指标和阈值，或直接试用下方示例。" }),
        R.prompt,
        h("div", { class: "st-compose-row" }, [
          R.submit,
          h("span", { class: "st-kbd-hint" }, [h("kbd", { text: "Ctrl" }), "+", h("kbd", { text: "Enter" })]),
        ]),
        R.progress,
        h("div", { class: "st-compiler-option" }, [
          h("label", { title: "跳过模型服务，使用本地规则编译标准指标或显式公式。" }, [R.localOnly, " 仅用本地规则"]),
          h("a", { href: "#/settings", text: "模型设置 ↗" }),
        ]),
        R.error,
        R.chipsLabel,
        R.chips,
      ]);
    }

    function buildSpecPanel() {
      R.specVersion = h("span", { class: "st-chip-tag", "data-testid": "studio-spec-version", text: "—" });
      R.specBody = h("dl", { class: "st-spec-list" });
      R.specPanel = h("section", { class: "st-panel st-spec", "data-testid": "studio-spec", hidden: true }, [
        h("div", { class: "st-panel-head" }, [h("h3", { class: "st-h", text: "当前判据" }), R.specVersion]),
        R.specBody,
      ]);
      return R.specPanel;
    }

    function buildHistoryPanel() {
      R.historyList = h("ol", { class: "st-history-list" });
      R.historyPanel = h("section", { class: "st-panel st-history", "data-testid": "studio-history", hidden: true }, [
        h("div", { class: "st-panel-head" }, [h("h3", { class: "st-h", text: "本次修订" })]),
        R.historyList,
      ]);
      return R.historyPanel;
    }

    function buildEmpty() {
      R.emptyCards = h("div", { class: "st-example-grid" });
      R.library = h("section", { class: "st-library" }, [
        h("div", { class: "st-library-head" }, [
          h("h3", { class: "st-empty-title", text: "试运行一个应用" }),
          h("a", { href: "#/preview", text: "已保存的应用 ↗" }),
        ]), R.emptyCards,
      ]);
      R.curtain = h("div", { "data-testid": "studio-curtain" });
      R.empty = h("section", { class: "st-panel st-empty", "data-testid": "studio-empty" }, [R.curtain]);
      return R.empty;
    }

    function renderExamples() {
      clear(R.emptyCards);
      examplesFor(S.bundle).forEach((ex) => {
        R.emptyCards.appendChild(h("button", {
          type: "button",
          class: "st-example",
          "data-testid": `studio-example-${ex.id}`,
          onclick: () => { R.prompt.value = ex.prompt; setMode("new"); submit(ex.prompt); },
        }, [
          h("div", { class: "st-example-head" }, [
            h("span", { class: "st-symbol" }, [exampleIcon(ex.id)]),
            h("span", { class: "st-example-tag", text: ex.tag }),
            h("span", { class: "st-example-go", text: "运行" }),
          ]),
          h("span", { class: "st-example-title", text: ex.title }),
          h("span", { class: "st-example-prompt", text: ex.caption || ex.prompt }),
        ]));
      });
    }

    function buildResult() {
      R.resultBar = h("div", { class: "st-result-meta", "data-testid": "studio-result-meta" });
      R.exportBtn = h("button", {
        type: "button", class: "btn st-export", "data-testid": "studio-export", onclick: doExport,
      }, "下载单文件 HTML");
      R.saveBtn = h("button", { type: "button", class: "btn", "data-testid": "studio-save", onclick: saveSnapshot }, "保存应用");
      R.savedLink = h("a", { class: "btn", "data-testid": "studio-reopen", hidden: true }, "打开已保存版本");
      R.reuseLink = h("a", { class: "btn", "data-testid": "studio-reuse", hidden: true }, "复用为组件 ↗");
      R.verification = h("div", { "data-testid": "studio-verification" });
      R.kpis = h("div", { class: "st-kpis", "data-testid": "studio-kpis" });

      // 主图
      R.chartTitle = h("h3", { class: "st-h st-chart-title", "data-testid": "studio-chart-title" });
      R.provenance = h("div", { class: "st-prov", "data-testid": "studio-provenance" });
      R.readout = h("div", { class: "st-readout", "data-testid": "studio-readout", "aria-live": "polite" });
      R.chartHost = h("div", {
        class: "st-chart",
        "data-testid": "studio-chart",
        tabindex: "0",
        role: "slider",
        "aria-label": "判据时序图。左右方向键逐时次移动，Shift 加方向键跳 1 小时，PageUp/PageDown 跳到上/下一个事件",
        "aria-valuemin": "0",
        "aria-valuemax": "0",
        "aria-valuenow": "0",
        onkeydown: onChartKey,
      });
      R.legend = h("div", { class: "st-legend", "aria-hidden": "true" });
      R.layerLegend = h("div", { class: "st-legend" });
      R.layerHost = h("div", { class: "st-chart st-chart-layer", "data-testid": "studio-layer-chart" });
      R.layerWrap = h("div", { class: "st-layer-wrap" }, [
        h("div", { class: "st-sub-head" }, [h("span", { class: "st-label", text: "分层风速 · 风向（箭头指向去向）" }), R.layerLegend]),
        R.layerHost,
      ]);
      R.chartPanel = h("section", { class: "st-panel st-chart-panel", "aria-labelledby": `${uid}-chart-h` }, [
        h("div", { class: "st-chart-head" }, [
          h("div", { class: "st-chart-head-text", id: `${uid}-chart-h` }, [R.chartTitle, R.provenance]),
          R.legend,
          h("button", { type: "button", class: "btn st-replay", "data-testid": "studio-replay", onclick: () => {
            if (S.busy || !S.an || replay?.open) return;
            replay = replayObservations({ spec: S.spec, result: S.an.raw, name: S.dataset.name,
              selected: S.selected, onSelect: i => { if (alive) select(i); } });
          } }, "大屏回放"),
        ]),
        R.readout,
        R.chartHost,
        R.layerWrap,
        h("p", { class: "st-keyhint" }, [
          h("kbd", { text: "←" }), h("kbd", { text: "→" }), " 逐时次  ",
          h("kbd", { text: "Shift" }), " 跳 1 小时  ",
          h("kbd", { text: "PgUp" }), h("kbd", { text: "PgDn" }), " 上/下一事件  ",
          h("kbd", { text: "Home" }), h("kbd", { text: "End" }),
        ]),
      ]);

      // 事件与证据
      R.events = h("div", { class: "st-events-body" });
      R.eventsCount = h("span", { class: "st-chip-tag", "data-testid": "studio-events-count" });
      R.eventsPanel = h("section", { class: "st-panel st-events", "data-testid": "studio-events" }, [
        h("div", { class: "st-panel-head" }, [h("h3", { class: "st-h", text: "事件" }), R.eventsCount]),
        R.events,
      ]);
      R.evidence = h("div", { class: "st-evidence-body" });
      R.evidencePanel = h("section", { class: "st-panel st-evidence", "data-testid": "studio-evidence" }, [
        h("div", { class: "st-panel-head" }, [h("h3", { class: "st-h", text: "原始证据" })]),
        R.evidence,
      ]);

      // 源码与校验
      R.tabs = h("div", { class: "st-tabs", role: "tablist", "aria-label": "源码与校验" });
      R.tabPanel = h("div", { class: "st-tab-panel", role: "tabpanel", id: `${uid}-tabpanel`, tabindex: "0" });
      R.audit = h("section", { class: "st-panel st-audit", "data-testid": "studio-audit" }, [
        h("div", { class: "st-panel-head" }, [h("h3", { class: "st-h", text: "源码与校验" }), R.tabs]),
        R.tabPanel,
      ]);

      R.compare = h("button", { type: "button", class: "btn primary st-compare", "data-testid": "studio-compare",
        onclick: openLab }, "对照实验");
      R.csv = h("button", { type: "button", class: "btn", title: "下载逐时次观测与判定", "data-testid": "studio-csv",
        onclick: downloadCsv }, "逐时次 CSV");
      R.track = h("div", { class: "st-track", "aria-label": "本版计算过程", "data-testid": "studio-track" });
      R.insight = h("div", { class: "st-insight", "data-testid": "studio-insight" });
      R.result = h("div", { class: "st-result", "data-testid": "studio-result", hidden: true }, [
        h("div", { class: "st-result-bar" }, [R.resultBar, R.compare, R.saveBtn, R.savedLink, R.reuseLink, R.exportBtn]),
        R.track, R.kpis, R.insight,
        R.chartPanel,
        h("div", { class: "st-split" }, [R.eventsPanel, R.evidencePanel]),
        R.verification, R.audit,
        h("div", { class: "st-archive" }, [h("span", { text: "带走所选时窗内的原始读数、指标值与事件编号" }), R.csv]),
      ]);

      bindChart(R.chartHost);
      bindChart(R.layerHost);
      if (typeof ResizeObserver === "function") {
        let lastW = 0;
        resizeObs = new ResizeObserver(() => {
          const w = R.chartHost.clientWidth;
          if (Math.abs(w - lastW) < 2) return;
          lastW = w;
          cancelAnimationFrame(resizeRaf);
          resizeRaf = requestAnimationFrame(() => { if (alive && S.an) drawCharts(); });
        });
        resizeObs.observe(R.chartHost);
      }
      return R.result;
    }

    /* ============================== 数据 ============================== */

    async function loadInitial() {
      R.fatal.hidden = true;
      page.setAttribute("aria-busy", "true");
      try {
        const list = await api.get("/api/datasets");
        if (!alive) return;
        S.datasets = ((list && list.items) || []).filter((d) => d && d.kind === "dbs");
        if (!S.datasets.length) {
          showFatal("还没有垂直廓线（DBS）数据集。请先到「数据管理」恢复内置数据或导入。");
          return;
        }
        clear(R.dsSelect);
        S.datasets.forEach((d) => R.dsSelect.appendChild(h("option", { value: d.id, text: d.name || d.id })));
        if (params.app) {
          const list = await api.get("/api/apps");
          const row = list.items.find(item => item.id === params.app);
          const saved = row?.config_json;
          if (saved?.kind !== "studio" || !saved.studio_versions?.length) throw Error("该应用没有可重新打开的工坊版本。");
          const dataset = S.datasets.find(item => item.id === saved.dataset_id);
          if (!dataset) throw Error("保存此应用时使用的数据集已不可用。");
          S.revisions = saved.studio_versions;
          if (!await loadBundle(dataset)) return;
          await restoreRevision(saved.studio_current ?? S.revisions.length - 1, false);
          if (!S.spec) throw Error("保存的版本无法还原。");
          S.savedId = row.id;
          S.savedKey = snapshotKey();
          updateSaveButton();
        } else {
          await loadBundle(pickDataset(S.datasets));
        }
      } catch (err) {
        showFatal(`载入数据集失败：${err.message}`);
      }
    }

    function pickDataset(list) {
      const currentId = state.bootstrap && state.bootstrap.current_dataset && state.bootstrap.current_dataset.id;
      if (params.dataset) {
        const requested = list.find(d => d.id === params.dataset);
        if (!requested) throw Error("指定的廓线不可用。请返回数据管理核对原数据集。");
        return requested;
      }
      return list.find((d) => d.id === currentId)
        || list.find((d) => d.origin === "builtin" && d.source_path === "seed:2026-09-02")
        || list.find((d) => d.source_path === "seed:2026-09-02")
        || list.find((d) => /09-02/.test(String(d.name || "")) || /2026-09-02/.test(String(d.time_start || "")))
        || list[0];
    }

    function compatible(spec, bundle) {
      return spec && (spec.metric !== "vector_shear" || bundle.metrics.dir?.length) &&
        [spec.lower_m, spec.upper_m].every(z => z == null || bundle.heights.includes(z));
    }

    async function loadBundle(item) {
      if (loading || S.busy) return;
      loading = true;
      setBusy(true);
      R.dsSelect.value = item.id;
      R.dsMeta.textContent = "正在载入数据…";
      page.setAttribute("aria-busy", "true");
      try {
        const bundle = await api.get(`/api/datasets/${encodeURIComponent(item.id)}/bundle`);
        if (!alive) return;
        if (!bundle?.times?.length || !bundle.heights?.length || !bundle.metrics?.wind?.length) {
          throw new Error("该数据集缺少时间、高度或水平风速。请选择含风速的垂直廓线。");
        }
        const an = compatible(S.spec, bundle) ? await runAnalysis(S.spec, S.compile, bundle) : null;
        const prior = an && compatible(S.prevSpec, bundle)
          ? await runAnalysis(S.prevSpec, S.revisions[S.revisions[S.current]?.parent]?.compile, bundle) : null;
        if (!alive) return;
        if (S.spec && !an) {
          S.spec = S.prevSpec = S.compile = S.an = S.prevAn = null;
          S.current = -1;
          S.mode = "new";
          R.prompt.value = "";
          toast("新数据缺少所需高度或风向。已保留原版本，请按新数据生成应用。", "info", 5000);
        }
        S.hover = null;
        showError("");
        S.bundle = bundle;
        S.dataset = item;
        R.fatal.hidden = true;
        renderDatasetMeta();
        renderExamples();
        if (!S.spec && (!R.prompt.value || R.prompt.value === samplePrompt)) {
          samplePrompt = examplesFor(bundle)[0]?.prompt || "";
          R.prompt.value = samplePrompt;
        }
        surface?.dispose();
        surface = windSurface(bundle, height => {
          R.prompt.value = `分析 ${height} 米风速，阈值 8 m/s，至少连续 2 个时次。`;
          R.prompt.focus();
        });
        R.curtain.replaceChildren(surface.node);
        if (S.spec) {
          S.an = an;
          S.prevAn = prior;
          S.selected = defaultSelection(S.an);
          toast("已切换数据集，判据已在新数据上重算", "ok");
        }
        renderAll();
        return true;
      } catch (err) {
        if (!alive) return;
        if (S.dataset) {
          R.dsSelect.value = S.dataset.id;
          renderDatasetMeta();
          toast(`载入数据失败：${err.message}`, "error", 5000);
        } else {
          showFatal(`载入数据失败：${err.message}`);
        }
      } finally {
        if (alive) {
          loading = false;
          setBusy(false);
          page.setAttribute("aria-busy", "false");
        }
      }
    }

    async function runAnalysis(spec, compiled, bundle = S.bundle) {
      if (compiled?.module_url && !programs.has(compiled)) await loadProgram(compiled);
      const run = compiled && programs.get(compiled);
      const raw = run ? run(bundle) : analyze(bundle, spec);
      return normalizeAnalysis(raw, spec);
    }

    async function loadProgram(compiled) {
      const url = new URL(compiled.module_url, location.origin);
      if (url.origin !== location.origin || url.pathname !== "/api/studio/module.js") throw Error("生成的模块地址无效。");
      const module = await import(url.href);
      // A saved dataset can be reopened in another session; its source and binding must still agree.
      if (!module.spec || !Object.keys(compiled.spec).every(key =>
        JSON.stringify(module.spec[key]) === JSON.stringify(compiled.spec[key]))) throw Error("模块参数与保存的应用版本不一致。");
      programs.set(compiled, module.run);
    }

    function datasetFacts() {
      const b = S.bundle;
      if (!b) return "";
      const wind = (b.metrics && b.metrics.wind) || [];
      let total = 0;
      let bad = 0;
      for (const row of wind) {
        for (const v of row || []) { total += 1; if (windValue(v) === null) bad += 1; }
      }
      const heights = b.heights || [];
      const step = b.step_sec ? `${Math.round(b.step_sec / 60)} 分钟` : "—";
      const parts = [
        b.date || String(b.times[0]).slice(0, 10),
        `${b.times.length} 个时次 · ${step}`,
        heights.length ? `${heights.length} 层 ${heights[0]}–${heights[heights.length - 1]} m` : null,
        total ? `全层缺测 ${pct(bad, total)}` : null,
      ];
      return parts.filter(Boolean).join(" · ");
    }

    function renderDatasetMeta() {
      const facts = datasetFacts();
      R.dsMeta.textContent = facts;
    }

    function showFatal(message) {
      clear(R.fatal);
      R.fatal.appendChild(h("span", { text: message }));
      R.fatal.appendChild(h("button", { type: "button", class: "btn sm", "data-testid": "studio-retry", onclick: loadInitial }, "重试"));
      R.fatal.hidden = false;
      R.dsMeta.textContent = "未载入";
      page.setAttribute("aria-busy", "false");
    }

    /* ============================== 编译 ============================== */

    function setMode(mode) {
      S.mode = mode;
      renderComposer();
    }

    function showError(message) {
      R.error.textContent = message || "";
      R.error.hidden = !message;
    }

    async function submit(text, parameters = null) {
      const prompt = String(text || "").trim();
      if (S.busy) return;
      if (!prompt) {
        showError("先写一句需求，或点下方示例。");
        R.prompt.focus();
        return;
      }
      if (!S.bundle || !S.dataset) {
        showError("数据还没载入完成，请稍后再试。");
        return;
      }
      showError("");
      const followup = Boolean(S.spec && (parameters || S.mode === "followup"));
      const body = { prompt, dataset_id: S.dataset.id };
      if (followup) body.previous = S.spec;
      if (parameters) body.parameters = parameters;
      if (R.localOnly.checked) body.local_only = true;
      const token = ++S.token;
      setBusy(true);
      try {
        R.progress.hidden = false;
        R.progress.textContent = parameters ? "正在绑定参数…" : "正在生成模块并校验代码…";
        const res = await api.post("/api/studio/compile", body, { timeout: 110000 });
        if (!alive || token !== S.token) return;
        if (!res || !res.spec || typeof res.spec !== "object") throw new Error("编译结果缺少 spec");
        if (!res.module_url) throw Error("编译服务没有提供可运行的模块。");
        R.progress.textContent = "正在载入模块并计算 " + S.bundle.times.length + " 个时次…";
        const an = await runAnalysis(res.spec, res);
        if (!alive || token !== S.token) return;
        const prevSpec = followup ? S.spec : null;
        const prevAn = followup ? S.an : null;
        S.prevSpec = prevSpec;
        S.prevAn = prevAn;
        S.spec = res.spec;
        S.compile = res;
        S.an = an;
        S.selected = defaultSelection(an);
        S.hover = null;
        const revision = {
          v: S.revisions.length + 1,
          prompt,
          followup,
          spec: res.spec,
          compile: res,
          parent: followup ? S.current : -1,
          datasetId: S.dataset.id, datasetName: S.dataset.name,
          at: new Date().toISOString(),
          summary: { valid: an.validCount, eligible: an.eligibleCount, hits: an.hitCount, events: an.events.length, peak: an.peakVal, unit: an.unit },
        };
        S.revisions.push(revision);
        S.current = S.revisions.length - 1;
        S.mode = "followup";
        R.prompt.value = "";
        renderAll();
        if (window.matchMedia("(max-width: 760px)").matches) {
          requestAnimationFrame(() => {
            if (!alive) return;
            const topbar = document.querySelector(".topbar")?.getBoundingClientRect().height || 0;
            R.result.style.scrollMarginTop = (topbar + 8) + "px";
            R.result.scrollIntoView({ block: "start" });
          });
        }
        if (!window.matchMedia("(max-width: 760px)").matches) page.scrollIntoView({block: "start"});
        page.dispatchEvent(new CustomEvent("studio:revision", {
          bubbles: true,
          detail: {
            version: revision.v,
            prompt,
            followup,
            dataset_id: S.dataset.id,
            spec: res.spec,
            previous: prevSpec,
            response: res,
          },
        }));
        R.resultBar.setAttribute("role", "status");
      } catch (err) {
        if (!alive || token !== S.token) return;
        if (parameters) throw err;
        showError(`生成失败：${err.message}。需求已保留，可修改后重试。`);
      } finally {
        if (alive && token === S.token) setBusy(false);
      }
    }

    function setBusy(busy) {
      S.busy = busy;
      if (!busy) R.progress.hidden = true;
      R.localOnly.disabled = R.modeNew.disabled = R.modeFollow.disabled = busy;
      R.submit.disabled = busy;
      R.prompt.disabled = busy;
      R.dsSelect.disabled = busy || !S.datasets.length;
      R.submit.textContent = busy ? (loading ? "正在载入数据…" : "正在生成…") : (S.spec && S.mode === "followup" ? "提交追问" : "生成应用");
      R.main.setAttribute("aria-busy", busy ? "true" : "false");
      page.classList.toggle("is-busy", busy);
      R.chips.querySelectorAll("button").forEach((b) => { b.disabled = busy; });
      R.emptyCards.querySelectorAll("button").forEach((b) => { b.disabled = busy; });
      if (S.spec) {
        updateSaveButton();
        R.exportBtn.disabled = R.csv.disabled = R.compare.disabled = busy;
      }
    }

    async function restoreRevision(index, restoreDataset = true) {
      const rev = S.revisions[index];
      if (!rev || S.busy) return;
      const parent = rev.parent >= 0 ? S.revisions[rev.parent] : null;
      try {
        if (restoreDataset && rev.datasetId !== S.dataset.id) {
          const priorDataset = S.datasets.find(item => item.id === rev.datasetId);
          if (!priorDataset) throw Error("该版本的原始数据集已不可用。");
          if (!await loadBundle(priorDataset)) return;
        }
        const an = await runAnalysis(rev.spec, rev.compile);
        const prevAn = parent && compatible(parent.spec, S.bundle) ? await runAnalysis(parent.spec, parent.compile) : null;
        if (!alive) return;
        S.hover = null;
        R.prompt.value = "";
        showError("");
        S.spec = rev.spec;
        S.compile = rev.compile;
        S.prevSpec = parent ? parent.spec : null;
        S.an = an;
        S.prevAn = prevAn;
        S.current = index;
        S.selected = defaultSelection(S.an);
        S.mode = "followup";
        renderAll();
      } catch (err) {
        toast(`恢复失败：${err.message}`, "error");
      }
    }

    function defaultSelection(an) {
      if (!an || !an.samples.length) return 0;
      if (an.events.length) return an.events.reduce((best, e) => e.count > best.count ? e : best).peakPos;
      if (an.peakPos >= 0) return an.peakPos;
      const first = an.samples.findIndex((smp) => smp.eligible);
      return first >= 0 ? first : 0;
    }

    function clampPos(i) {
      const n = S.an ? S.an.samples.length : 0;
      if (!n) return 0;
      return Math.max(0, Math.min(n - 1, Number.isFinite(i) ? Math.round(i) : 0));
    }

    /* ============================== 渲染 ============================== */

    function renderAll() {
      renderComposer();
      renderSpec();
      renderHistory();
      const has = Boolean(S.an);
      R.empty.hidden = has;
      R.library.hidden = has;
      page.classList.toggle("has-result", has);
      if (has) surface?.dispose();
      R.result.hidden = !has;
      if (!has) return;
      renderResultMeta();
      renderTrack();
      renderKpis();
      renderChartHead();
      drawCharts();
      renderEvents();
      updateSelection();
      renderTabs();
      R.verification.replaceChildren(methodPanel(S.spec, S.an.raw, index => select(index, { reveal: true })));
      updateSaveButton();
    }

    function renderComposer() {
      const has = Boolean(S.spec);
      const follow = has && S.mode === "followup";
      const cur = S.revisions[S.current];
      R.modeSeg.hidden = !has;
      page.querySelector(".st-compose label[for]").textContent = follow ? "修改需求" : "描述你的应用";
      R.modeFollow.setAttribute("aria-pressed", follow ? "true" : "false");
      R.modeNew.setAttribute("aria-pressed", follow ? "false" : "true");
      R.modeFollow.textContent = cur ? `在 v${cur.v} 上追问` : "在当前配置上追问";
      R.modeTag.textContent = follow ? `追问 · 基于 v${cur ? cur.v : "?"}` : "新建";
      R.modeTag.classList.toggle("is-follow", follow);
      R.prompt.placeholder = follow
        ? "继续修改，例如：阈值调到 0.012；只看 12:00–18:00；最少连续改为 2 个时次"
        : examplesFor(S.bundle)[0]?.prompt || "输入指标、高度和阈值";
      if (!S.busy) R.submit.textContent = follow ? "提交追问" : "生成应用";
      R.chipsLabel.textContent = follow ? "常用追问" : "可用示例";
      clear(R.chips);
      const items = follow ? followupSuggestions(S.spec, S.an) : examplesFor(S.bundle).map((ex) => ({ id: ex.id, label: ex.title, prompt: ex.prompt }));
      items.forEach((item) => {
        R.chips.appendChild(h("button", {
          type: "button",
          class: "st-chip",
          "data-testid": `studio-suggest-${item.id}`,
          title: item.prompt,
          disabled: S.busy,
          onclick: () => { R.prompt.value = item.prompt; submit(item.prompt); },
        }, item.label));
      });
    }

    function followupSuggestions(spec, an) {
      const out = [];
      const thr = Number(spec.threshold);
      const unit = an && an.unit ? ` ${an.unit}` : "";
      if (isNum(thr) && thr > 0) {
        const lower = Number((thr * 0.8).toPrecision(2));
        out.push({ id: "thr-down", label: `阈值降到 ${fmtVal(lower)}`, prompt: `把阈值改成 ${fmtVal(lower)}${unit}` });
        const higher = thr === 0.020 && spec.metric === "vector_shear" ? 0.030 : Number((thr * 1.2).toPrecision(2));
        out.push({ id: "thr-up", label: `阈值升到 ${fmtVal(higher)}`, prompt: `把阈值改成 ${fmtVal(higher)}${unit}` });
      }
      if (spec.start_time || spec.end_time) out.push({ id: "window-all", label: "取消时间窗", prompt: "不限时段，统计全天" });
      else out.push({ id: "window-pm", label: "只看 12:00–18:00", prompt: "只看 12:00–18:00" });
      const ms = Number(spec.min_samples);
      if (isNum(ms)) {
        const next = ms > 1 ? ms - 1 : 2;
        out.push({ id: "min-samples", label: `最少连续 ${next} 个时次`, prompt: `至少连续 ${next} 个时次` });
      }
      const lo = Number(spec.lower_m);
      const up = Number(spec.upper_m);
      const heights = S.bundle.heights;
      if (spec.upper_m != null && heights.length > 1) {
        const j = heights.includes(2956) && lo !== 2956 ? heights.indexOf(2956) : Math.min(heights.indexOf(up), heights.length - 2);
        if (j >= 0) out.push({ id: "layer", label: `改看 ${heights[j]}–${heights[j + 1]} m`, prompt: `高度层改为 ${heights[j]}–${heights[j + 1]} 米` });
      } else {
        const nh = heights.find(height => height !== lo);
        if (nh != null) out.push({ id: "layer", label: `改看 ${nh} m`, prompt: `把目标高度改成 ${nh} 米` });
      }
      return out;
    }

    function renderSpec() {
      const spec = S.spec;
      R.specPanel.hidden = !spec;
      if (!spec) return;
      const cur = S.revisions[S.current];
      R.specVersion.textContent = cur ? `v${cur.v} · ${MODE_LABEL[S.compile?.mode] || "已保存"}` : "—";
      clear(R.specBody);
      const unit = S.an ? S.an.unit : "";
      const prevUnit = S.prevAn ? S.prevAn.unit : unit;
      const diff = new Map(specDiff(S.prevSpec, spec).map((d) => [d.key, d]));
      for (const [key, label] of FIELDS) {
        if (key.startsWith("formula") && spec.metric !== "formula") continue;
        const changed = diff.get(key);
        const dd = h("dd", { "data-field": key });
        if (changed) {
          dd.appendChild(h("s", { class: "st-old", text: fieldText(key, changed.from, prevUnit) }));
          dd.appendChild(h("span", { class: "st-arrow-txt", "aria-hidden": "true", text: "→" }));
          dd.appendChild(h("span", { class: "st-sr", text: "改为" }));
        }
        dd.appendChild(h("span", { class: "st-new", text: fieldText(key, spec[key], unit) }));
        R.specBody.appendChild(h("div", { class: `st-spec-row${changed ? " is-changed" : ""}`, "data-testid": `studio-spec-${key}` }, [
          h("dt", { text: label }), dd,
        ]));
      }
    }

    function renderHistory() {
      R.historyPanel.hidden = !S.revisions.length;
      clear(R.historyList);
      S.revisions.slice().reverse().forEach((rev) => {
        const index = rev.v - 1;
        const isCur = index === S.current && rev.datasetId === S.dataset.id;
        const sum = rev.summary;
        R.historyList.appendChild(h("li", {}, [
          h("button", {
            type: "button",
            class: `st-rev${isCur ? " is-current" : ""}`,
            "aria-current": isCur ? "true" : null,
            "data-testid": `studio-rev-${rev.v}`,
            onclick: () => restoreRevision(index),
          }, [
            h("span", { class: "st-rev-v", text: `v${rev.v}` }),
            h("span", { class: "st-rev-kind", text: rev.compile?.mode === "tuned" ? "调参自 v" + (rev.parent + 1) : rev.followup ? `追问自 v${rev.parent + 1}` : "新建" }),
            h("span", { class: "st-rev-prompt", text: rev.prompt }),
            h("span", { class: "st-rev-ds", text: rev.datasetName || S.datasets.find(d => d.id === rev.datasetId)?.name || "原始数据不可用" }),
            h("span", { class: "st-rev-sum", text: !sum.eligible ? "时窗内没有采样"
              : !sum.valid ? "有效 0/" + sum.eligible + "，无法判断是否达阈"
              : sum.events + " 段事件 · " + sum.hits + " 次达阈 · 峰值 " + fmtVal(sum.peak) + " " + sum.unit }),
          ]),
        ]));
      });
    }

    function renderResultMeta() {
      clear(R.resultBar);
      const cur = S.revisions[S.current];
      const res = S.compile || {};
      R.resultBar.appendChild(h("span", { class: "st-ver", text: cur ? `v${cur.v}` : "" }));
      R.resultBar.appendChild(h("span", { class: "st-meta-item", text: S.spec.formula_label || METRIC_LABEL[S.spec.metric] }));
      R.resultBar.appendChild(h("span", { class: "st-meta-item", text: `${layerText(S.spec)} · ${windowText(S.spec)}` }));
      if (res.mode) R.resultBar.appendChild(h("span", { class: "st-chip-tag", "data-testid": "studio-compile-mode", title: res.notice || "", text: MODE_LABEL[res.mode] || res.mode }));
      const checks = normChecks(res.checks);
      const fails = checks.filter((c) => c.status === "fail").length;
      const warns = checks.filter((c) => c.status === "warn").length;
      if (checks.length) {
        R.resultBar.appendChild(h("span", {
          class: `st-chip-tag ${res.mode === "local_fallback" || warns ? "is-warn" : "is-pass"}`,
          text: fails ? (res.mode === "model" ? "修正后已通过" : "本地绑定已通过") : warns ? `${warns} 项提示` : `${checks.length} 项校验通过`,
        }));
      }
    }

    function renderKpis() {
      const an = S.an;
      const prev = S.prevAn;
      clear(R.kpis);
      const items = [
        {
          id: "coverage", label: "有效覆盖",
          value: `${an.validCount}/${an.eligibleCount}`, sub: pct(an.validCount, an.eligibleCount),
          now: an.validCount, before: prev ? prev.validCount : null, beforeText: prev ? `${prev.validCount}/${prev.eligibleCount}` : "",
        },
        { id: "missing", label: "缺测时次", value: String(an.missingCount), now: an.missingCount, before: prev ? prev.missingCount : null },
        { id: "hits", label: "达阈时次", value: an.validCount ? String(an.hitCount) : "—", now: an.hitCount, before: prev ? prev.hitCount : null },
        { id: "events", label: "事件", value: an.validCount ? String(an.events.length) : "—", now: an.events.length, before: prev ? prev.events.length : null },
        {
          id: "peak", label: "窗口峰值",
          value: fmtVal(an.peakVal), sub: an.unit, now: an.peakVal, before: prev ? prev.peakVal : null,
          beforeText: prev ? `${fmtVal(prev.peakVal)}${prev.unit && prev.unit !== an.unit ? " " + prev.unit : ""}` : "",
          time: an.peakPos >= 0 ? hhmm(sampleStamp(an.peakPos)) : "",
          jump: an.peakPos,
        },
      ];
      for (const item of items) {
        const block = h(item.jump != null && item.jump >= 0 ? "button" : "div", {
          class: "st-kpi",
          type: item.jump != null && item.jump >= 0 ? "button" : null,
          "data-testid": `studio-kpi-${item.id}`,
          title: item.jump != null && item.jump >= 0 ? "跳到峰值时刻" : null,
          onclick: item.jump != null && item.jump >= 0 ? () => select(item.jump, { reveal: true }) : null,
        }, [
          h("span", { class: "st-kpi-label", text: item.label }),
          h("span", { class: "st-kpi-value" }, [
            h("span", { class: "st-kpi-num", text: item.value }),
            item.sub ? h("span", { class: "st-kpi-sub", text: item.sub }) : null,
          ]),
          item.time ? h("span", { class: "st-kpi-time", text: `@ ${item.time}` }) : null,
        ]);
        if (prev && item.before != null && (["coverage", "missing"].includes(item.id) || (prev.validCount && an.validCount)) &&
            (item.id !== "peak" || (prev.unit === an.unit &&
            S.prevSpec.metric === S.spec.metric && S.prevSpec.formula === S.spec.formula))) {
          const version = 'v' + (S.revisions[S.current].parent + 1);
          const delta = item.now - item.before;
          let change;
          if (item.id === "coverage" && an.eligibleCount !== prev.eligibleCount) {
            change = version + " 为 " + item.beforeText;
          } else if (!delta) {
            change = "与 " + version + " 相同";
          } else if (item.id === "peak") {
            change = version + " 为 " + item.beforeText;
          } else {
            const unit = item.id === "events" ? " 段" : " 次";
            change = "较 " + version + (delta > 0 ? " 增加 " : " 减少 ") + Math.abs(delta) + unit;
          }
          block.appendChild(h("span", {
            class: "st-kpi-delta" + (delta ? " is-changed" : ""),
            "data-testid": "studio-kpi-" + item.id + "-delta", text: change,
          }));
        }
        R.kpis.appendChild(block);
      }
    }

    function renderChartHead() {
      const an = S.an;
      const spec = S.spec;
      const b = S.bundle;
      R.chartTitle.textContent = spec.title || `${METRIC_LABEL[spec.metric] || "判据"} · ${layerText(spec)}`;
      clear(R.provenance);
      const item = (label, value, testid, warn) => h("span", { class: `st-prov-item${warn ? " is-warn" : ""}`, "data-testid": testid }, [
        h("span", { class: "st-prov-k", text: label }),
        h("span", { class: "st-prov-v", text: value }),
      ]);
      const layerMeta = layerText(spec) + (spec.metric === "vector_shear" ? " 矢量差/层厚" : "");
      R.provenance.appendChild(item("选中层", layerMeta, "studio-prov-layer"));
      R.provenance.appendChild(item("时窗", windowText(spec), "studio-prov-window"));
      R.provenance.appendChild(item("有效覆盖",
        `${an.validCount}/${an.eligibleCount}（${pct(an.validCount, an.eligibleCount)}）· 缺测 ${an.missingCount}`, "studio-prov-coverage", an.missingCount > 0));
      const sourceKind = b.meta?.synthetic ? "合成示例" : b.meta?.source === "open-meteo" ? "数值天气模式" :
        b.meta?.badge || (S.dataset?.name?.startsWith("实测") ? "项目实测廓线" : "导入数据");
      R.provenance.appendChild(h("details", { class: "st-source", "data-testid": "studio-prov-source" }, [
        h("summary", { text: "数据来源 · " + sourceKind }),
        h("span", { text: [S.dataset?.name, basename(b.source_file)].filter(Boolean).join(" · ") }),
      ]));
      if (an.missingHeights.length) {
        R.provenance.appendChild(item("缺层", an.missingHeights.map((x) => `${x} m`).join("、"), "studio-prov-missing-heights", true));
      }
      clear(R.legend);
      const lg = (cls, text) => h("span", { class: "st-lg" }, [h("i", { class: cls }), text]);
      R.legend.appendChild(lg("st-lg-line", "窗口内"));
      if (an.samples.some(s => !s.eligible)) R.legend.appendChild(lg("st-lg-ctx", "窗外未计算"));
      R.legend.appendChild(lg("st-lg-thr", "阈值"));
      R.legend.appendChild(lg("st-lg-event", "事件"));
      R.legend.appendChild(lg("st-lg-miss", "缺测"));
    }

    /* ============================== 图表 ============================== */

    function sampleStamp(i) {
      const smp = S.an && S.an.samples[i];
      if (!smp) return "";
      const times = (S.bundle && S.bundle.times) || [];
      return times[Number.isInteger(smp.index) ? smp.index : i] || smp.time || "";
    }

    function drawCharts() {
      charts.length = 0;
      clear(R.chartHost);
      clear(R.layerHost);
      const an = S.an;
      if (!an || !an.samples.length) {
        R.chartHost.appendChild(h("div", { class: "st-chart-empty", text: "分析没有返回样本。" }));
        R.layerWrap.hidden = true;
        return;
      }
      const timeline = buildTimeline(an.samples, S.bundle);
      charts.push(drawMainChart(timeline));
      const layer = drawLayerChart(timeline);
      R.layerWrap.hidden = !layer;
      if (layer) charts.push(layer);
      R.chartHost.setAttribute("aria-valuemax", String(an.samples.length - 1));
      paintCursor();
    }

    function drawMainChart(timeline) {
      const an = S.an;
      const spec = S.spec;
      const samples = an.samples;
      const n = samples.length;
      const narrow = (R.chartHost.clientWidth || 640) < 560;
      const frame = makeFrame(R.chartHost, timeline, {
        cls: "st-svg st-svg-main",
        height: narrow ? 230 : 290,
        margin: { l: 55, r: 18, t: 30, b: 40 },
      });
      const { svg, plot, xs, half } = frame;
      const thr = Number(spec.threshold);
      const values = samples.map((smp) => (isNum(smp.value) ? smp.value : null));
      const finite = values.filter(isNum);
      let vmin = finite.length ? finite.reduce((a, b) => Math.min(a, b)) : 0;
      let vmax = finite.length ? finite.reduce((a, b) => Math.max(a, b)) : 1;
      if (isNum(thr)) { vmin = Math.min(vmin, thr); vmax = Math.max(vmax, thr); }
      vmin = Math.min(0, vmin);
      const scale = niceTicks(vmin, vmax + (vmax - vmin) * 0.06, narrow ? 4 : 5);
      const yOf = (v) => plot.t + plot.h - ((v - scale.lo) / (scale.hi - scale.lo || 1)) * plot.h;

      const hatchId = `${uid}-hatch`;
      svg.appendChild(sv("defs", {}, [
        sv("pattern", { id: hatchId, width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, [
          sv("line", { class: "st-hatch-line", x1: 0, y1: 0, x2: 0, y2: 6 }),
        ]),
        sv("clipPath", { id: `${uid}-clip` }, [sv("rect", { x: plot.l, y: 0, width: plot.w, height: plot.h + plot.t })]),
      ]));

      const gBack = sv("g", { "clip-path": `url(#${uid}-clip)` });
      // 时窗外
      for (const [a, b] of runsOf(n, (i) => !samples[i].eligible)) {
        gBack.appendChild(sv("rect", {
          class: "st-outside", x: xs[a] - half, y: plot.t, width: xs[b] - xs[a] + half * 2, height: plot.h, fill: `url(#${hatchId})`,
        }));
      }
      // 缺测（窗口内）
      for (const [a, b] of runsOf(n, (i) => samples[i].eligible && !isNum(samples[i].value))) {
        gBack.appendChild(sv("rect", { class: "st-missing-band", x: xs[a] - half, y: plot.t, width: xs[b] - xs[a] + half * 2, height: plot.h }));
      }
      // 事件
      const eventRects = [];
      an.events.forEach((ev) => {
        if (!Number.isFinite(ev.start) || !Number.isFinite(ev.end) || xs[ev.start] == null) return;
        const x = xs[ev.start] - half;
        const w = Math.max(2, (xs[ev.end] ?? xs[ev.start]) - xs[ev.start] + half * 2);
        const band = sv("rect", { class: "st-event-band", x, y: plot.t, width: w, height: plot.h, "data-event": ev.k });
        const bar = sv("rect", { class: "st-event-bar", x, y: plot.t - 10, width: w, height: 5, "data-event": ev.k });
        gBack.appendChild(band);
        gBack.appendChild(bar);
        if (w > 20) svg.appendChild(sv("text", { class: "st-event-label", x: x + w / 2, y: plot.t - 14, "text-anchor": "middle", text: `E${ev.k + 1}` }));
        eventRects.push({ k: ev.k, band, bar });
      });
      svg.appendChild(gBack);

      const gAxes = sv("g");
      drawYAxis(gAxes, frame, scale, yOf, fmtVal);
      gAxes.appendChild(sv("text", { class: "st-unit-label", x: 4, y: plot.t - 6, text: an.unit || "" }));
      svg.appendChild(gAxes);

      if (isNum(thr)) {
        const y = yOf(thr);
        svg.appendChild(sv("line", { class: "st-threshold", x1: plot.l, x2: plot.l + plot.w, y1: y, y2: y, "data-testid": "studio-threshold-line" }));
        svg.appendChild(sv("text", {
          class: "st-threshold-label", x: plot.l + plot.w - 4, y: y - 5, "text-anchor": "end", text: `阈值 ${fmtVal(thr)}${an.unit ? " " + an.unit : ""}`,
        }));
      }

      const ctx = segmentPath(n, xs, yOf, (i) => values[i], (i) => !samples[i].eligible, i => samples[i].contiguous);
      const main = segmentPath(n, xs, yOf, (i) => values[i], (i) => samples[i].eligible, i => samples[i].contiguous);
      if (ctx.d) svg.appendChild(sv("path", { class: "st-line-ctx", d: ctx.d }));
      if (main.d) svg.appendChild(sv("path", { class: "st-line", d: main.d, "data-testid": "studio-series-path" }));
      for (const i of ctx.isolated) svg.appendChild(sv("circle", { class: "st-dot-ctx", cx: xs[i], cy: yOf(values[i]), r: 1.8 }));
      for (const i of main.isolated) svg.appendChild(sv("circle", { class: "st-dot", cx: xs[i], cy: yOf(values[i]), r: 2 }));
      samples.forEach((smp, i) => {
        if (smp.hit && isNum(smp.value)) svg.appendChild(sv("circle", { class: "st-hit", cx: xs[i], cy: yOf(smp.value), r: narrow ? 2 : 2.4 }));
      });

      // 时间轴 + 覆盖条
      const gX = sv("g");
      const covY = plot.t + plot.h + 4;
      samples.forEach((smp, i) => {
        const cls = !smp.eligible ? "st-cov-out" : isNum(smp.value) ? "st-cov-ok" : "st-cov-miss";
        gX.appendChild(sv("rect", { class: cls, x: xs[i] - half + 0.25, y: covY, width: Math.max(0.6, half * 2 - 0.5), height: 4 }));
      });
      drawXAxis(gX, frame, timeline, covY + 7);
      svg.appendChild(gX);

      // 游标
      const hoverLine = sv("line", { class: "st-hover-line", x1: 0, x2: 0, y1: plot.t, y2: plot.t + plot.h, visibility: "hidden" });
      const cursorLine = sv("line", { class: "st-cursor-line", x1: 0, x2: 0, y1: plot.t - 12, y2: plot.t + plot.h + 8 });
      const cursorDot = sv("circle", { class: "st-cursor-dot", r: 4, cx: 0, cy: 0 });
      svg.appendChild(hoverLine);
      svg.appendChild(cursorLine);
      svg.appendChild(cursorDot);
      R.chartHost.appendChild(svg);
      const tip = h("div", { class: "st-tip", hidden: true });
      R.chartHost.appendChild(tip);

      return {
        host: R.chartHost,
        frame,
        tip,
        setCursor(i) {
          const x = xs[i];
          cursorLine.setAttribute("x1", x);
          cursorLine.setAttribute("x2", x);
          const v = values[i];
          cursorDot.setAttribute("visibility", isNum(v) ? "visible" : "hidden");
          if (isNum(v)) { cursorDot.setAttribute("cx", x); cursorDot.setAttribute("cy", yOf(v)); }
          const evPos = eventAt(i);
          for (const r of eventRects) {
            const on = evPos && evPos.k === r.k;
            r.band.classList.toggle("is-active", Boolean(on));
            r.bar.classList.toggle("is-active", Boolean(on));
          }
        },
        setHover(i) {
          if (i == null) { hoverLine.setAttribute("visibility", "hidden"); tip.hidden = true; return; }
          hoverLine.setAttribute("visibility", "visible");
          hoverLine.setAttribute("x1", xs[i]);
          hoverLine.setAttribute("x2", xs[i]);
          const smp = samples[i];
          tip.textContent = `${hhmm(sampleStamp(i))}  ${!smp.eligible ? "窗外未计算" : isNum(smp.value) ? fmtVal(smp.value) + " " + (an.unit || "") : "缺测"}${smp.hit ? " · 超阈" : ""}`;
          placeTip(tip, frame, xs[i]);
        },
      };
    }

    function drawLayerChart(timeline) {
      const an = S.an;
      const samples = an.samples;
      const n = samples.length;
      const heights = [];
      for (const smp of samples) {
        for (const r of smp.readings || []) {
          if (r && r.height != null && !heights.includes(r.height)) heights.push(r.height);
        }
        if (heights.length >= 4) break;
      }
      if (!heights.length) return null;
      const series = heights.map((ht) => samples.map((smp) => {
        const r = (smp.readings || []).find((x) => x && x.height === ht);
        return { wind: windValue(r?.wind), dir: directionValue(r?.dir) };
      }));
      const rows = heights.length;
      const narrow = (R.layerHost.clientWidth || 640) < 560;
      const rowH = 15;
      const frame = makeFrame(R.layerHost, timeline, {
        cls: "st-svg st-svg-layer",
        height: (narrow ? 130 : 150) + rows * rowH,
        margin: { l: 48, r: 14, t: 8 + rows * rowH, b: 26 },
      });
      const { svg, plot, xs } = frame;
      const all = series.flat().map((p) => p.wind).filter(isNum);
      const scale = niceTicks(0, all.length ? all.reduce((a, b) => Math.max(a, b)) * 1.05 : 1, 3);
      const yOf = (v) => plot.t + plot.h - ((v - scale.lo) / (scale.hi - scale.lo || 1)) * plot.h;

      const g = sv("g");
      drawYAxis(g, frame, scale, yOf, (v) => String(Number(v.toPrecision(3))));
      g.appendChild(sv("text", { class: "st-unit-label", x: 4, y: plot.t - 2, text: "m/s" }));
      // 窗口外淡化
      for (const [a, b] of runsOf(n, (i) => !samples[i].eligible)) {
        g.appendChild(sv("rect", { class: "st-outside-soft", x: xs[a] - frame.half, y: plot.t, width: xs[b] - xs[a] + frame.half * 2, height: plot.h }));
      }
      series.forEach((pts, k) => {
        const cls = LAYER_COLORS[k % LAYER_COLORS.length];
        const path = segmentPath(n, xs, yOf, (i) => pts[i].wind, () => true, i => samples[i].contiguous);
        if (path.d) g.appendChild(sv("path", { class: `st-layer-line ${cls}`, d: path.d }));
        for (const i of path.isolated) g.appendChild(sv("circle", { class: `st-layer-dot ${cls}`, cx: xs[i], cy: yOf(pts[i].wind), r: 1.8 }));
        // 风向箭头行
        const every = Math.max(1, Math.ceil(n / Math.max(4, Math.floor(plot.w / 20))));
        const y = 6 + k * rowH + rowH / 2;
        for (let i = 0; i < n; i += every) {
          const dir = pts[i].dir;
          if (isNum(dir)) g.appendChild(sv("path", { class: `st-dir ${cls}`, d: arrowPath(xs[i], y, 10, dir) }));
          else g.appendChild(sv("circle", { class: "st-dir-miss", cx: xs[i], cy: y, r: 1 }));
        }
      });
      drawXAxis(g, frame, timeline, plot.t + plot.h);
      svg.appendChild(g);

      const hoverLine = sv("line", { class: "st-hover-line", x1: 0, x2: 0, y1: 4, y2: plot.t + plot.h, visibility: "hidden" });
      const cursorLine = sv("line", { class: "st-cursor-line", x1: 0, x2: 0, y1: 4, y2: plot.t + plot.h });
      svg.appendChild(hoverLine);
      svg.appendChild(cursorLine);
      R.layerHost.appendChild(svg);
      const tip = h("div", { class: "st-tip", hidden: true });
      R.layerHost.appendChild(tip);

      clear(R.layerLegend);
      heights.forEach((ht, k) => {
        R.layerLegend.appendChild(h("span", { class: "st-lg" }, [h("i", { class: `st-lg-layer ${LAYER_COLORS[k % LAYER_COLORS.length]}` }), `${ht} m`]));
      });

      return {
        host: R.layerHost,
        frame,
        tip,
        setCursor(i) {
          cursorLine.setAttribute("x1", xs[i]);
          cursorLine.setAttribute("x2", xs[i]);
        },
        setHover(i) {
          if (i == null) { hoverLine.setAttribute("visibility", "hidden"); tip.hidden = true; return; }
          hoverLine.setAttribute("visibility", "visible");
          hoverLine.setAttribute("x1", xs[i]);
          hoverLine.setAttribute("x2", xs[i]);
          tip.textContent = `${hhmm(sampleStamp(i))}  ` + heights.map((ht, k) => {
            const p = series[k][i];
            return `${ht}m ${isNum(p.wind) ? fmtVal(p.wind) : "缺测"}${isNum(p.dir) ? "/" + Math.round(p.dir) + "°" : ""}`;
          }).join("  ");
          placeTip(tip, frame, xs[i]);
        },
      };
    }

    function placeTip(tip, frame, x) {
      tip.hidden = false;
      const hostW = tip.parentElement ? tip.parentElement.clientWidth : frame.width;
      const ratio = hostW / frame.width;
      const px = x * ratio;
      const w = tip.offsetWidth || 120;
      const left = Math.max(0, Math.min(hostW - w, px - w / 2));
      tip.style.left = `${left}px`;
    }

    function bindChart(host) {
      let dragging = false;
      const indexAt = (clientX) => {
        const chart = charts.find((c) => c.host === host);
        if (!chart) return null;
        const rect = host.getBoundingClientRect();
        const x = ((clientX - rect.left) / (rect.width || 1)) * chart.frame.width;
        const xs = chart.frame.xs;
        let lo = 0;
        let hi = xs.length - 1;
        while (hi - lo > 1) {
          const mid = (lo + hi) >> 1;
          if (xs[mid] < x) lo = mid; else hi = mid;
        }
        return Math.abs(xs[lo] - x) <= Math.abs(xs[hi] - x) ? lo : hi;
      };
      host.addEventListener("pointermove", (event) => {
        const i = indexAt(event.clientX);
        if (i == null) return;
        if (dragging) select(i);
        if (event.pointerType === "mouse") setHover(i);
      });
      host.addEventListener("pointerdown", (event) => {
        if (event.button != null && event.button !== 0) return;
        const i = indexAt(event.clientX);
        if (i == null) return;
        dragging = true;
        try { host.setPointerCapture(event.pointerId); } catch (err) { /* ignore */ }
        select(i);
      });
      const stop = (event) => {
        dragging = false;
        try { host.releasePointerCapture(event.pointerId); } catch (err) { /* ignore */ }
      };
      host.addEventListener("pointerup", stop);
      host.addEventListener("pointercancel", stop);
      host.addEventListener("pointerleave", () => { if (!dragging) setHover(null); });
    }

    function setHover(i) {
      S.hover = i;
      for (const c of charts) c.setHover(i);
    }

    function eventAt(i) {
      if (!S.an) return null;
      return S.an.events.find((ev) => i >= ev.start && i <= ev.end) || null;
    }

    function onChartKey(event) {
      if (!S.an || !S.an.samples.length) return;
      const n = S.an.samples.length;
      const hourStep = Math.max(1, Math.round(3600 / ((S.bundle && S.bundle.step_sec) || 600)));
      let next = null;
      switch (event.key) {
        case "ArrowLeft": case "ArrowDown": next = S.selected - (event.shiftKey ? hourStep : 1); break;
        case "ArrowRight": case "ArrowUp": next = S.selected + (event.shiftKey ? hourStep : 1); break;
        case "Home": next = 0; break;
        case "End": next = n - 1; break;
        case "PageDown": {
          const ev = S.an.events.find((e) => e.start > S.selected) || null;
          if (ev) next = ev.peakPos; else { toast("后面没有事件了", "info", 1400); event.preventDefault(); return; }
          break;
        }
        case "PageUp": {
          const cur = eventAt(S.selected);
          const list = S.an.events.filter((e) => e.end < (cur ? cur.start : S.selected));
          const ev = list[list.length - 1];
          if (ev) next = ev.peakPos; else { toast("前面没有事件了", "info", 1400); event.preventDefault(); return; }
          break;
        }
        default: return;
      }
      event.preventDefault();
      select(next);
    }

    function select(i, opts = {}) {
      if (!S.an) return;
      S.selected = clampPos(i);
      updateSelection();
      if (opts.reveal) {
        const rect = R.chartPanel.getBoundingClientRect();
        if (rect.top < 0 || rect.top > window.innerHeight - 120) {
          R.chartPanel.scrollIntoView({ block: "start", behavior: "smooth" });
        }
        R.chartHost.focus({ preventScroll: true });
      }
    }

    function paintCursor() {
      for (const c of charts) c.setCursor(S.selected);
    }

    function updateSelection() {
      if (!S.an) return;
      paintCursor();
      const i = S.selected;
      const smp = S.an.samples[i];
      if (!smp) return;
      const status = statusText(smp);
      const time = sampleStamp(i);
      R.chartHost.setAttribute("aria-valuenow", String(i));
      const valueText = !smp.eligible ? "窗外未计算" : isNum(smp.value) ? fmtVal(smp.value) : "缺测";
      R.chartHost.setAttribute("aria-valuetext", `${hhmm(time)}，${valueText} ${isNum(smp.value) ? S.an.unit : ""}，${status.text}`);
      clear(R.readout);
      R.readout.appendChild(h("span", { class: "st-ro-time", "data-testid": "studio-readout-time", text: hhmm(time) }));
      R.readout.appendChild(h("span", { class: "st-ro-val", "data-testid": "studio-readout-value" }, [
        valueText,
        isNum(smp.value) && S.an.unit ? h("small", { text: ` ${S.an.unit}` }) : null,
      ]));
      R.readout.appendChild(h("span", { class: `st-status is-${status.cls}`, text: status.text }));
      const ev = eventAt(i);
      if (ev) R.readout.appendChild(h("span", { class: "st-status is-event", text: `事件 E${ev.k + 1}` }));
      R.readout.appendChild(h("span", { class: "st-ro-idx", text: `#${i + 1}/${S.an.samples.length}` }));
      renderEvidence();
      R.events.querySelectorAll("[data-event-row]").forEach((row) => {
        const on = ev && Number(row.getAttribute("data-event-row")) === ev.k;
        row.classList.toggle("is-active", Boolean(on));
        row.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }

    function statusText(smp) {
      if (!smp.eligible) return { cls: "out", text: "时窗外" };
      if (!isNum(smp.value)) return { cls: "miss", text: "缺测" };
      if (smp.hit) return { cls: "hit", text: "达阈" };
      return { cls: "ok", text: "未达阈" };
    }

    /* ============================== 事件 ============================== */

    function renderEvents() {
      const an = S.an;
      clear(R.events);
      R.eventsCount.textContent = an.validCount ? an.events.length + " 段" : "—";
      if (!an.events.length) {
        const ms = Number(S.spec.min_samples);
        R.events.appendChild(h("div", { class: "st-none", "data-testid": "studio-events-empty" }, [
          h("p", { text: !an.eligibleCount ? "时窗内没有采样记录。"
            : !an.validCount ? "时窗内没有有效观测，证据不足，无法判断是否达到阈值。"
            : an.hitCount
            ? `有 ${an.hitCount} 个时次达阈，但没有连续达到 ${isNum(ms) ? ms : "?"} 个时次。`
            : "有效观测均未达到阈值。" }),
          h("p", { class: "st-muted", text: an.validCount ? "可修改阈值、连续点数或时间窗后再比较。" : "可选择有观测的高度或放宽时间窗。" }),
        ]));
        return;
      }
      const table = h("table", { class: "st-table st-event-table" }, [
        h("thead", {}, [h("tr", {}, [
          h("th", { scope: "col", text: "#" }),
          h("th", { scope: "col", text: "起止" }),
          h("th", { scope: "col", class: "num", text: "跨度 / 点数" }),
          h("th", { scope: "col", class: "num", text: "峰值" }),
          h("th", { scope: "col", text: "峰值时刻" }),
        ])]),
      ]);
      const tbody = h("tbody");
      an.events.forEach((ev) => {
        const span = (an.samples[ev.end].timestampMs - an.samples[ev.start].timestampMs) / 60000;
        const dur = isNum(span) ? `${+span.toFixed(2)} 分 · ${ev.count} 点` : `${ev.count} 点`;
        const peakTime = hhmm(sampleStamp(ev.peakPos));
        const row = h("tr", {
          class: "st-event-row",
          tabindex: "0",
          role: "button",
          "aria-pressed": "false",
          "data-event-row": ev.k,
          "data-testid": `studio-event-${ev.k + 1}`,
          "aria-label": `事件 E${ev.k + 1}，${hhmm(sampleStamp(ev.start))} 至 ${hhmm(sampleStamp(ev.end))}，峰值 ${fmtVal(ev.peak)}，跳到 ${peakTime}`,
          onclick: () => select(ev.peakPos, { reveal: true }),
          onkeydown: (event) => {
            if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(ev.peakPos, { reveal: true }); }
          },
        }, [
          h("td", { class: "st-ev-k", text: `E${ev.k + 1}` }),
          h("td", { text: `${hhmm(sampleStamp(ev.start))}–${hhmm(sampleStamp(ev.end))}` }),
          h("td", { class: "num", text: dur }),
          h("td", { class: "num st-ev-peak", text: `${fmtVal(ev.peak)}` }),
          h("td", { class: "st-ev-jump", text: `${peakTime} →` }),
        ]);
        tbody.appendChild(row);
      });
      table.appendChild(tbody);
      R.events.appendChild(h("div", { class: "st-table-wrap" }, table));
      R.events.appendChild(h("p", { class: "st-muted st-foot", text: `峰值单位 ${an.unit || "—"}。跨度按首末采样时刻计算。点选事件可查看峰值读数。` }));
    }

    /* ============================== 证据 ============================== */

    function renderEvidence() {
      const an = S.an;
      const i = S.selected;
      const smp = an.samples[i];
      clear(R.evidence);
      if (!smp) return;
      const b = S.bundle;
      const rawIndex = Number.isInteger(smp.index) ? smp.index : i;
      const time = sampleStamp(i);
      const status = statusText(smp);
      const thr = Number(S.spec.threshold);

      R.evidence.appendChild(h("div", { class: "st-ev-head" }, [
        h("div", {}, [
          h("div", { class: "st-ev-time", "data-testid": "studio-evidence-time", text: String(time || "—") }),
          h("div", { class: "st-muted", text: `bundle.times[${rawIndex}] · ${status.text}` }),
        ]),
        h("div", { class: "st-ev-value" }, [
          h("span", { class: "st-ev-num", text: !smp.eligible ? "窗外未计算" : isNum(smp.value) ? fmtVal(smp.value) : "缺测" }),
          isNum(smp.value) ? h("span", { class: "st-ev-unit", text: an.unit }) : null,
          isNum(smp.value) && isNum(thr)
            ? h("span", { class: `st-ev-cmp ${smp.value >= thr ? "is-hit" : ""}`, text: `较阈值 ${fmtDelta(smp.value - thr)}` })
            : null,
        ]),
      ]));

      const readings = Array.isArray(smp.readings) ? smp.readings : [];
      const heights = b.heights || [];
      const metrics = b.metrics || {};
      if (readings.length) {
        const tbody = h("tbody");
        readings.forEach((r) => {
          const j = heights.indexOf(Number(r.height));
          const rawW = j >= 0 && metrics.wind ? (metrics.wind[rawIndex] || [])[j] : undefined;
          const rawD = j >= 0 && metrics.dir ? (metrics.dir[rawIndex] || [])[j] : undefined;
          const snr = j >= 0 && metrics.snr ? (metrics.snr[rawIndex] || [])[j] : undefined;
          const wind = windValue(r.wind);
          const dir = directionValue(r.dir);
          tbody.appendChild(h("tr", { "data-testid": "studio-reading" }, [
            h("td", { class: "num", text: `${r.height} m` }),
            h("td", { class: "num", text: isNum(wind) ? fmtVal(wind) : "缺测" }),
            h("td", { class: "st-dir-cell" }, [
              windArrowSvg(dir),
              h("span", { text: isNum(dir) ? `${Math.round(dir)}° ${compass(dir)}` : "—" }),
            ]),
            h("td", { class: "num st-raw", title: j >= 0 ? `bundle.metrics.*[${rawIndex}][${j}]，实际高度 ${heights[j]} m` : "" , text:
              j >= 0 ? `${isNum(r.wind) ? rawW : "缺测"} / ${isNum(r.dir) ? rawD + "°" : "缺测"}${rawValid(snr) ? " · SNR " + snr : ""}` : "无此高度" }),
          ]));
        });
        R.evidence.appendChild(h("div", { class: "st-table-wrap" }, h("table", { class: "st-table st-reading-table" }, [
          h("thead", {}, [h("tr", {}, [
            h("th", { scope: "col", class: "num", text: "高度" }),
            h("th", { scope: "col", class: "num", text: "风速 m/s" }),
            h("th", { scope: "col", text: "风向（来向）" }),
            h("th", { scope: "col", class: "num", text: "原始行 风速/风向" }),
          ])]),
          tbody,
        ])));
      } else {
        R.evidence.appendChild(h("p", { class: "st-muted", text: "该样本没有分层读数。" }));
      }

      const profile = drawProfile(rawIndex, readings);
      if (profile) R.evidence.appendChild(profile);

      R.evidence.appendChild(h("p", { class: "st-muted st-foot", "data-testid": "studio-evidence-source", text:
        `来源：${basename(b.source_file) || (S.dataset && S.dataset.name) || "数据集"} · 第 ${rawIndex + 1} 行 · 无效值（999/空）按缺测处理` }));
    }

    function drawProfile(rawIndex, readings) {
      const b = S.bundle;
      const heights = b.heights || [];
      const winds = (b.metrics && b.metrics.wind && b.metrics.wind[rawIndex]) || [];
      if (!heights.length || !winds.length) return null;
      const lo = Number(S.spec.lower_m);
      const up = Number(S.spec.upper_m);
      const top = Math.max(isNum(up) ? up : 0, isNum(lo) ? lo : 0);
      const hMax = Math.min(heights[heights.length - 1], Math.max(1000, top * 1.8, top + 400));
      const pts = heights.map((ht, j) => ({ ht, w: windValue(winds[j]) })).filter((p) => p.ht <= hMax);
      const vals = pts.map((p) => p.w).filter(isNum);
      const width = 300;
      const height = 220;
      const m = { l: 44, r: 12, t: 10, b: 28 };
      const pw = width - m.l - m.r;
      const ph = height - m.t - m.b;
      const xs = niceTicks(0, vals.length ? vals.reduce((a, b) => Math.max(a, b)) * 1.05 : 1, 4);
      const ys = niceTicks(0, hMax, 4);
      const xOf = (v) => m.l + ((v - xs.lo) / (xs.hi - xs.lo || 1)) * pw;
      const yOf = (v) => m.t + ph - ((v - ys.lo) / (ys.hi - ys.lo || 1)) * ph;
      const svg = sv("svg", { class: "st-svg st-profile", viewBox: `0 0 ${width} ${height}`, role: "img",
        "aria-label": `该时刻 0–${Math.round(hMax)} 米风速廓线` });
      if (isNum(lo)) {
        const yTop = yOf(isNum(up) && up > lo ? up : lo);
        const yBot = yOf(lo);
        svg.appendChild(sv("rect", { class: "st-layer-band", x: m.l, y: Math.min(yTop, yBot) - (yTop === yBot ? 1 : 0), width: pw, height: Math.max(2, Math.abs(yBot - yTop)) }));
      }
      for (const t of ys.ticks) {
        if (t > ys.hi) continue;
        svg.appendChild(sv("line", { class: "st-grid", x1: m.l, x2: m.l + pw, y1: yOf(t), y2: yOf(t) }));
        svg.appendChild(sv("text", { class: "st-tick-label", x: m.l - 5, y: yOf(t) + 3.5, "text-anchor": "end", text: `${t}` }));
      }
      for (const t of xs.ticks) {
        svg.appendChild(sv("line", { class: "st-tick", x1: xOf(t), x2: xOf(t), y1: m.t + ph, y2: m.t + ph + 4 }));
        svg.appendChild(sv("text", { class: "st-tick-label", x: xOf(t), y: m.t + ph + 15, "text-anchor": "middle", text: `${t}` }));
      }
      svg.appendChild(sv("line", { class: "st-axis", x1: m.l, x2: m.l + pw, y1: m.t + ph, y2: m.t + ph }));
      svg.appendChild(sv("text", { class: "st-unit-label", x: m.l + pw, y: height - 2, "text-anchor": "end", text: "风速 m/s" }));
      svg.appendChild(sv("text", { class: "st-unit-label", x: 2, y: m.t + 2, text: "m" }));
      let d = "";
      let pen = false;
      pts.forEach((p) => {
        if (isNum(p.w)) { d += `${pen ? "L" : "M"}${xOf(p.w).toFixed(1)} ${yOf(p.ht).toFixed(1)}`; pen = true; } else pen = false;
      });
      if (d) svg.appendChild(sv("path", { class: "st-profile-line", d }));
      pts.forEach((p) => {
        if (!isNum(p.w)) svg.appendChild(sv("line", { class: "st-profile-miss", x1: m.l, x2: m.l + 5, y1: yOf(p.ht), y2: yOf(p.ht) }));
      });
      readings.forEach((r) => {
        if (windValue(r.wind) !== null && Number(r.height) <= hMax) {
          svg.appendChild(sv("circle", { class: "st-profile-pick", cx: xOf(r.wind), cy: yOf(Number(r.height)), r: 3.5 }));
        }
      });
      return h("figure", { class: "st-profile-fig" }, [
        svg,
        h("figcaption", { class: "st-muted", text: "该时刻风速廓线（bundle 原始值，缺测处断开，左侧短线为缺测层；色带为判据层）" }),
      ]);
    }

    /* ============================== 源码与校验 ============================== */

    function renderTabs() {
      const res = S.compile || {};
      const checks = normChecks(res.checks);
      const fails = checks.filter((c) => c.status === "fail").length;
      const tabs = [
        ["checks", `校验记录 ${checks.length}${fails ? " · " + fails + " 未通过" : ""}`],
        ["changes", "更改"],
        ["spec", "配置 JSON"],
        ["source", "源码"],
      ];
      clear(R.tabs);
      tabs.forEach(([id, label], k) => {
        const on = S.tab === id;
        R.tabs.appendChild(h("button", {
          type: "button",
          role: "tab",
          id: `${uid}-tab-${id}`,
          class: "st-tab",
          "aria-selected": on ? "true" : "false",
          "aria-controls": `${uid}-tabpanel`,
          tabindex: on ? "0" : "-1",
          "data-testid": `studio-tab-${id}`,
          onclick: () => { S.tab = id; renderTabs(); },
          onkeydown: (event) => {
            if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
            event.preventDefault();
            const next = tabs[(k + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length][0];
            S.tab = next;
            renderTabs();
            const btn = R.tabs.querySelector(`[data-testid="studio-tab-${next}"]`);
            if (btn) btn.focus();
          },
        }, label));
      });
      R.tabPanel.setAttribute("aria-labelledby", `${uid}-tab-${S.tab}`);
      R.tabPanel.setAttribute("data-testid", `studio-tabpanel-${S.tab}`);
      clear(R.tabPanel);
      if (S.tab === "checks") renderChecks(checks);
      else if (S.tab === "changes") renderChanges(res);
      else if (S.tab === "spec") renderCode(JSON.stringify(S.spec, null, 2), "studio-spec-json", "复制 JSON");
      else renderSource(res);
    }

    function renderChecks(checks) {
      if (!checks.length) {
        R.tabPanel.appendChild(h("p", { class: "st-muted", text: "编译器没有返回校验记录。" }));
        return;
      }
      const list = h("ul", { class: "st-check-list", "data-testid": "studio-checks" });
      const label = { pass: "通过", warn: "提示", fail: "未通过", info: "信息" };
      checks.forEach((c) => {
        list.appendChild(h("li", { class: `st-check is-${c.status}` }, [
          h("span", { class: "st-check-badge", text: label[c.status] }),
          h("span", { class: "st-check-label", text: c.label }),
          c.detail ? h("span", { class: "st-check-detail", text: c.detail }) : null,
        ]));
      });
      R.tabPanel.appendChild(list);
    }

    function renderChanges(res) {
      const cur = S.revisions[S.current];
      const diff = specDiff(S.prevSpec, S.spec);
      const unit = S.an ? S.an.unit : "";
      const prevUnit = S.prevAn ? S.prevAn.unit : unit;
      const wrap = h("div", { class: "st-changes", "data-testid": "studio-changes" });
      if (!S.prevSpec) {
        wrap.appendChild(h("p", { class: "st-muted", text: "这是首个版本，没有前序配置可比较。提交一次追问后这里会列出逐项前后对比。" }));
      } else if (!diff.length) {
        wrap.appendChild(h("p", { class: "st-muted", text: "追问没有改变任何判据字段。" }));
      } else {
        const tbody = h("tbody");
        diff.forEach((d) => {
          tbody.appendChild(h("tr", { "data-testid": `studio-change-${d.key}` }, [
            h("th", { scope: "row", text: d.label }),
            h("td", { class: "num st-old", text: fieldText(d.key, d.from, prevUnit) }),
            h("td", { class: "num st-new", text: fieldText(d.key, d.to, unit) }),
          ]));
        });
        wrap.appendChild(h("h4", { class: "st-h4", text: `判据差异 v${cur && cur.parent >= 0 ? cur.parent + 1 : "?"} → v${cur ? cur.v : "?"}` }));
        wrap.appendChild(h("div", { class: "st-table-wrap" }, h("table", { class: "st-table st-diff-table" }, [
          h("thead", {}, [h("tr", {}, [h("th", { scope: "col", text: "字段" }), h("th", { scope: "col", class: "num", text: "之前" }), h("th", { scope: "col", class: "num", text: "之后" })])]),
          tbody,
        ])));
        if (S.prevAn && S.an) {
          const pair = display => [S.prevAn, S.an].map(a => a.validCount ? display(a) : "无法判断");
          const r = (label, a, b) => h("tr", {}, [h("th", { scope: "row", text: label }), h("td", { class: "num", text: a }), h("td", { class: "num", text: b })]);
          wrap.appendChild(h("h4", { class: "st-h4", text: "结果差异" }));
          wrap.appendChild(h("div", { class: "st-table-wrap" }, h("table", { class: "st-table st-diff-table", "data-testid": "studio-result-diff" }, [
            h("thead", {}, [h("tr", {}, [h("th", { scope: "col", text: "指标" }), h("th", { scope: "col", class: "num", text: "之前" }), h("th", { scope: "col", class: "num", text: "之后" })])]),
            h("tbody", {}, [
              r("有效覆盖", `${S.prevAn.validCount}/${S.prevAn.eligibleCount}`, `${S.an.validCount}/${S.an.eligibleCount}`),
              r("缺测时次", String(S.prevAn.missingCount), String(S.an.missingCount)),
              r("达阈时次", ...pair(a => String(a.hitCount))),
              r("事件", ...pair(a => String(a.events.length))),
              r("窗口峰值", ...pair(a => fmtVal(a.peakVal) + " " + a.unit)),
            ]),
          ])));
        }
      }
      const notes = normChanges(res.changes);
      if (notes.length) {
        wrap.appendChild(h("h4", { class: "st-h4", text: "编译器说明" }));
        const ul = h("ul", { class: "st-note-list", "data-testid": "studio-compiler-changes" });
        notes.forEach((c) => {
          if (c.text) { ul.appendChild(h("li", { text: c.text })); return; }
          const parts = [];
          if (c.field) parts.push(c.field);
          if (c.from !== undefined || c.to !== undefined) parts.push(`${shortJson(c.from ?? "—", 60)} → ${shortJson(c.to ?? "—", 60)}`);
          if (c.note) parts.push(c.note);
          ul.appendChild(h("li", { text: parts.join("：") }));
        });
        wrap.appendChild(ul);
      }
      R.tabPanel.appendChild(wrap);
    }

    function renderSource(res) {
      const src = res.source;
      if (src == null || src === "") {
        R.tabPanel.appendChild(h("p", { class: "st-muted", text: "编译器没有返回源码。" }));
      } else {
        renderCode(typeof src === "string" ? src : JSON.stringify(src, null, 2), "studio-source", "复制源码");
      }
    }

    function renderCode(text, testid, copyLabel) {
      // Only decorate the small expression/module grammar. Never inject model output as HTML.
      const code = h("code");
      const token = /"(?:[^"\\]|\\.)*"|\b(?:import|from|export|function|const|return|true|false|null)\b|\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b/g;
      let offset = 0;
      for (const match of text.matchAll(token)) {
        const value = match[0];
        const kind = value[0] === '"' ? "string" : /^\d/.test(value) ? "number" : "keyword";
        code.append(text.slice(offset, match.index), h("span", { class: "st-" + kind, text: value }));
        offset = match.index + value.length;
      }
      code.append(text.slice(offset));
      const pre = h("pre", { class: "st-code", "data-testid": testid, tabindex: 0 }, [code]);
      R.tabPanel.appendChild(h("div", { class: "st-code-tools" }, [
        h("span", { text: testid === "studio-source" ? "JavaScript · ES 模块" : "JSON · 当前参数" }),
        h("button", {
          type: "button",
          class: "btn sm",
          onclick: async () => {
            try {
              await navigator.clipboard.writeText(text);
              toast("已复制", "ok", 1400);
            } catch (err) {
              toast("浏览器不允许复制，请手动选择文本", "error");
            }
          },
        }, copyLabel),
      ]));
      R.tabPanel.appendChild(pre);
    }

    /* ============================== 导出 ============================== */

    function snapshotKey() {
      return [S.dataset.id, S.revisions.length, S.current].join("/");
    }

    function updateSaveButton() {
      const saved = S.savedKey === snapshotKey();
      R.saveBtn.disabled = S.busy || S.saving || saved;
      R.saveBtn.textContent = saved ? "已保存" : "保存应用";
      R.savedLink.hidden = R.reuseLink.hidden = !saved;
      if (saved) R.reuseLink.href = "#/components?saved=" + encodeURIComponent(S.savedId);
      if (saved) R.savedLink.href = "#/studio?app=" + encodeURIComponent(S.savedId);
    }

    async function saveSnapshot() {
      if (!S.spec || R.saveBtn.disabled) return;
      const key = snapshotKey();
      S.saving = true;
      R.saveBtn.disabled = true;
      try {
        const app = {
          kind: "studio", name: S.spec.title + " · v" + S.revisions[S.current].v,
          dataset_id: S.dataset.id, components: ["studio"], studio_versions: S.revisions,
          studio_current: S.current,
        };
        const row = await api.post("/api/apps", { app });
        if (!alive) return;
        S.savedId = row.id;
        S.savedKey = key;
        toast("已保存应用和修订记录", "ok");
      } catch (err) {
        if (alive) toast("保存失败：" + err.message, "error");
      } finally {
        S.saving = false;
        if (alive) updateSaveButton();
      }
    }

    function openLab() {
      if (S.busy || !S.an || lab?.open) return;
      lab = compareRules({
        bundle: S.bundle, spec: S.spec, result: S.an.raw, run: analyze, name: S.dataset.name,
        action: "应用为新版本",
        apply: async candidate => {
          const keys = ["lower_m", "upper_m", "threshold", "min_samples", "start_time", "end_time"];
          const params = Object.fromEntries(keys.map(key => [key, candidate[key]]));
          const desc = [layerText(candidate), "≥ " + candidate.threshold + " " + S.an.unit,
            "连续 " + candidate.min_samples + " 点", windowText(candidate)].join(" · ");
          await submit("对照实验 · " + desc, params);
        },
      });
    }

    function renderTrack() {
      const { an, compile } = S;
      const jump = (tab, title, detail) => h("button", {
        type: "button", title: detail, onclick: () => {
          S.tab = tab;
          renderTabs();
          R.audit.scrollIntoView({ block: "start" });
          R.tabs.querySelector('[aria-selected="true"]')?.focus({ preventScroll: true });
        },
      }, title + " ↗");
      const rev = S.revisions[S.current];
      R.track.replaceChildren(
        h("span", { class: "st-track-origin", text: rev?.datasetId && rev.datasetId !== S.dataset.id
          ? "本版已在新数据上重算" : compile.mode === "model" ? compile.model || "模型生成" : compile.notice,
          title: compile.notice }),
        jump("source", "查看源码", "查看本版实际运行的模块"),
        jump("checks", "校验记录", "检查生成结果与数据绑定"),
        jump(rev?.followup ? "changes" : "spec", rev?.followup ? "版本差异" : "参数配置", "查看判据详情")
      );
      const longest = an.events.reduce((best, e) => !best || e.count > best.count ? e : best, null);
      const detail = longest
        ? "最长事件　" + hhmm(sampleStamp(longest.start)) + " – " + hhmm(sampleStamp(longest.end)) +
          "　连续 " + longest.count + " 个采样点"
        : !an.eligibleCount ? "时窗内没有采样，请调整起止时间"
        : !an.validCount ? "时窗内无有效观测，无法判断是否达阈"
        : an.hitCount ? "有达阈时次，未满足连续点数要求" : "有效观测均未达阈";
      R.insight.dataset.state = !an.validCount ? "unknown" : longest ? "event" : "quiet";
      R.insight.replaceChildren(h("span", { text: detail }), h("button", {
        type: "button", onclick: () => {
          if (!an.eligibleCount) { openLab(); return; }
          select(defaultSelection(an));
          R.evidencePanel.scrollIntoView({ block: "start" });
        },
      }, an.eligibleCount ? "查看证据 ↓" : "调整时窗 ↗"));
    }

    function exportName(suffix) {
      const name = String(S.spec.title).replace(/[\\/:*?"<>|\s]+/g, "_").slice(0, 60);
      return name + "_v" + S.revisions[S.current].v + suffix;
    }

    async function downloadCsv() {
      if (!S.an || S.busy) return;
      R.csv.disabled = true;
      try {
        await saveFile(sampleCsv(S.dataset.name, S.spec, S.an.raw), exportName("_逐时次.csv"), "text/csv");
      } catch (err) {
        toast("导出失败：" + err.message, "error", 5000);
      } finally {
        if (alive) R.csv.disabled = S.busy;
      }
    }

    async function doExport() {
      if (!S.spec || !S.an || !S.bundle || S.busy) return;
      R.exportBtn.disabled = true;
      try {
        const html = exportHtml(S.bundle, S.spec, {
          dataset_name: S.dataset.name, source: S.compile.source, mode: MODE_LABEL[S.compile.mode] || S.compile.mode,
        });
        await saveFile(html, exportName(".html"), "text/html");
      } catch (err) {
        toast("导出失败：" + err.message, "error", 5000);
      } finally {
        if (alive) R.exportBtn.disabled = S.busy;
      }
    }
  },
};
