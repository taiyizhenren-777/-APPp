// A time × height waterfall. Coordinates use observation order. Missing samples
// break the traces. This is one vertical profiler, not a geographic reconstruction.
import { el } from "./ui.js";
import { windValue } from "./studio-engine.js";
import { windCurtain } from "./studio-curtain.js";

const clock = value => String(value).match(/(?:^|[ T])(\d\d:\d\d)/)?.[1] || String(value);
const clamp = (i, n) => Math.min(n - 1, Math.max(0, i));
const ramp = ["#356cb3", "#459bfc", "#1edfd9", "#9bffd4", "#ffd395", "#ff985e"];

export function windSurface(bundle, onPick) {
  const { heights, times, metrics } = bundle;
  const gates = heights.map((h, i) => ({ h, i })).sort((a, b) => a.h - b.h);
  const low = gates.filter(g => g.h <= 1500);
  let rows = low.length >= 2 ? low : gates;
  const plot = el("div", { class: "ws-plot" });
  if (!rows.length || !times.length) return { node: plot, dispose() {} };
  const scale = el("input", { type: "range", min: 0, max: times.length - 1, step: 1, "aria-label": "剖面观测时次" });
  const layer = el("select", { class: "ws-gate", "aria-label": "剖面选中高度" });
  const range = el("button", { type: "button", class: "ws-range", hidden: rows.length === gates.length });
  const note = el("p", { class: "ws-note" });
  const key = el("span", { class: "ws-gradient" });
  const canvas = el("canvas", { class: "ws-terrain", tabindex: "0", role: "img",
    "aria-label": "按时次与高度层排列的水平风速，曲线抬升表示风速增大。左右键切换时次，上下键切换高度。" });
  const plane = el("canvas", { "aria-hidden": "true" });
  const value = el("output", { class: "ws-speed" });
  const timestamp = el("strong", { class: "ws-stamp" });
  const surface = el("div", { class: "ws-waterfall" });
  const curtain = el("div", { hidden: true });
  const play = el("button", { type: "button", class: "ws-play" });
  const pick = el("button", { type: "button", class: "ws-use", text: "用这一层 ↗", title: "将这一层的风速分析填入需求" });
  const tabs = ["三维剖面", "热力图"].map((text, i) => el("button", {
    type: "button", text, "aria-pressed": String(!i), onclick: () => switchMode(i),
  }));
  const read = (t, z) => windValue(metrics.wind[t]?.[rows[z].i]);
  let top = 1, t = 0, z = 0, ticker = 0, frame = 0, layers = [];
  for (let i = 0; i < times.length; i++) {
    if ((read(i, 0) ?? -1) > (read(t, 0) ?? -1)) t = i;
  }
  function refreshRange() {
    z = clamp(z, rows.length);
    layer.replaceChildren(...rows.map(({ h }, i) => el("option", { value: String(i), text: h + " m" })));
    range.textContent = rows === gates ? "只看低层" : "展开全高度";
    let peak = 0;
    for (const line of metrics.wind) {
      for (const { i } of rows) peak = Math.max(peak, windValue(line?.[i]) || 0);
    }
    top = Math.max(1, Math.ceil(peak));
    key.textContent = "0 – " + top + " m/s";
    const n = Math.min(rows.length, 56);
    layers = Array.from({ length: n }, (_, j) => Math.round(j * (rows.length - 1) / Math.max(1, n - 1)));
    note.textContent = rows[0].h + (rows.length > 1 ? "–" + rows.at(-1).h : "") + " m · " +
      (n < rows.length ? "抽绘 " : "绘制 ") + n + " 层。曲线越高，风速越大。缺测留空。";
    paintBase(); mark();
  }
  // Limit rendering to a readable number of instrument gates. All layers remain selectable.
  const width = 1100, height = 390;
  canvas.width = plane.width = 2 * width;
  canvas.height = plane.height = 2 * height;
  const at = (i, j, v = 0) => {
    const x = i / Math.max(1, times.length - 1), depth = j / Math.max(1, rows.length - 1);
    return [54 + x * 820 + 165 * depth, 302 + 42 * x - depth * 126 - 165 * v / top];
  };
  function line(ctx, a, b, color, weight = 1) {
    ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.strokeStyle = color; ctx.lineWidth = weight; ctx.stroke();
  }
  function paintBase() {
    const ctx = plane.getContext("2d");
    ctx.setTransform(2, 0, 0, 2, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const last = times.length - 1, back = rows.length - 1;
    const compact = (canvas.clientWidth || window.innerWidth) < 500;
    ctx.font = (compact ? "29px" : "19px") + " Consolas, monospace";
    ctx.fillStyle = "#95afc9";
    ctx.textAlign = "center";
    const marks = Math.min(last, compact ? 2 : 4);
    for (let i = 0; i <= marks; i++) {
      const n = Math.round(last * i / (marks || 1));
      const [x, y] = at(n, 0);
      line(ctx, [x, y], at(n, back), "#45668890");
      ctx.fillText(clock(times[n]), x, y + 36);
    }
    for (const j of layers) line(ctx, at(0, j), at(last, j), "#30507155");
    for (const j of new Set([0, back])) {
      const [x, y] = at(last, j);
      ctx.save(); ctx.textAlign = "left"; ctx.fillText(rows[j].h + "m", Math.min(x + 12, width - (compact ? 92 : 61)), y + 9);
      ctx.restore();
    }
    // A separate gradient per ridge encodes wind speed, independent of height.
    ctx.lineJoin = "round";
    for (const j of layers.slice().reverse()) {
      const [x0, y0] = at(0, j);
      const gradient = ctx.createLinearGradient(x0, y0, x0 + 8.45, y0 - 165);
      ramp.forEach((c, i) => gradient.addColorStop(i / (ramp.length - 1), c));
      for (let start = 0; start < times.length;) {
        if (read(start, j) === null) { start++; continue; }
        let i = start;
        ctx.beginPath();
        while (i < times.length && read(i, j) !== null) {
          const pos = at(i, j, read(i, j));
          if (i === start) ctx.moveTo(...pos);
          else ctx.lineTo(...pos);
          i++;
        }
        if (i - start === 1) {
          ctx.arc(...at(start, j, read(start, j)), 1.3, 0, Math.PI * 2);
          ctx.fillStyle = gradient; ctx.fill();
        } else {
          ctx.strokeStyle = gradient; ctx.lineWidth = j ? 1.65 : 2.8; ctx.stroke();
          ctx.lineTo(...at(i - 1, j)); ctx.lineTo(...at(start, j)); ctx.closePath();
          ctx.fillStyle = "#06132b66"; ctx.fill();
          ctx.globalAlpha = .095; ctx.fillStyle = gradient; ctx.fill(); ctx.globalAlpha = 1;
        }
        start = i;
      }
    }
  }
  function mark() {
    const ctx = canvas.getContext("2d");
    ctx.setTransform(2, 0, 0, 2, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.drawImage(plane, 0, 0, width, height);
    const speed = read(t, z);
    const [x, y] = at(t, z, speed ?? 0);
    ctx.setLineDash([4, 6]);
    line(ctx, at(t, 0), at(t, rows.length - 1), "#d0f9ff9c", 1.5);
    line(ctx, at(t, z), [x, y - 35], "#e1fcffdd", 1.6);
    ctx.setLineDash([]);
    let last = null;
    for (let j = rows.length - 1; j >= 0; j--) {
      const v = read(t, j);
      const point = v === null ? null : at(t, j, v);
      if (last && point) line(ctx, last, point, "#ffffffcc", 2.2);
      last = point;
    }
    ctx.shadowColor = "#39f1ff"; ctx.shadowBlur = 18;
    ctx.beginPath(); ctx.arc(x, y, 7, 0, Math.PI * 2); ctx.fillStyle = "#051020"; ctx.fill();
    ctx.lineWidth = 3; ctx.strokeStyle = speed === null ? "#ffbe83" : "white"; ctx.stroke();
    ctx.shadowBlur = 0;
    timestamp.textContent = clock(times[t]);
    value.textContent = speed === null ? "缺测" : speed.toFixed(2) + " m/s";
    scale.value = t;
    scale.setAttribute("aria-valuetext", timestamp.textContent);
    layer.value = z;
  }
  function playback(start) {
    cancelAnimationFrame(frame);
    ticker = 0;
    play.textContent = start ? "Ⅱ" : "▶";
    play.title = start ? "暂停回放" : "逐时次回放";
    play.setAttribute("aria-label", play.title);
    if (!start) return;
    function tick(now) {
      if (now - ticker >= 130) {
        t = (t + 1) % times.length;
        mark(); ticker = now;
      }
      frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
  }
  function switchMode(flat) {
    playback(false);
    tabs.forEach((button, i) => button.setAttribute("aria-pressed", String(flat === i)));
    surface.hidden = Boolean(flat);
    curtain.hidden = !flat;
    if (flat && !curtain.childElementCount) curtain.append(windCurtain(bundle));
  }
  function focus(event) {
    playback(false);
    const bounds = canvas.getBoundingClientRect();
    const x = (event.clientX - bounds.left) * width / bounds.width;
    const y = (event.clientY - bounds.top) * height / bounds.height;
    let best = Infinity;
    for (const j of layers) {
      const middle = Math.round((x - at(0, j)[0]) * (times.length - 1) / 820);
      const radius = Math.max(2, Math.ceil(times.length * .02));
      for (let i = Math.max(0, middle - radius); i <= Math.min(times.length - 1, middle + radius); i++) {
        const v = read(i, j);
        if (v === null) continue;
        const pos = at(i, j, v);
        const d = Math.hypot(x - pos[0], y - pos[1]);
        if (d < best) { best = d; z = j; t = i; }
      }
    }
    mark();
  }
  canvas.addEventListener("pointerdown", focus);
  canvas.addEventListener("pointermove", event => { if (event.buttons === 1) focus(event); });
  canvas.addEventListener("keydown", event => {
    const key = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowDown: [0, -1], ArrowUp: [0, 1] }[event.key];
    if (!key) return;
    event.preventDefault(); playback(false);
    t = clamp(t + key[0], times.length); z = clamp(z + key[1], rows.length); mark();
  });
  play.onclick = () => playback(play.textContent === "▶");
  range.onclick = () => {
    playback(false);
    rows = rows === gates ? low : gates;
    refreshRange();
  };
  pick.onclick = () => { playback(false); onPick(rows[z].h); };
  scale.oninput = () => { playback(false); t = Number(scale.value); mark(); };
  layer.onchange = () => { z = Number(layer.value); mark(); };
  surface.append(el("div", { class: "ws-viewport" }, [canvas, key]),
    el("div", { class: "ws-controls" }, [play, timestamp, scale, layer, value, pick]),
    el("div", { class: "ws-caption" }, [note, range]));
  plot.append(el("header", {}, [el("strong", { text: "水平风速" }),
    el("div", { class: "ws-toggle", role: "group", "aria-label": "风速视图" }, tabs)]), surface, curtain);
  refreshRange(); playback(false);
  const observer = new ResizeObserver(() => {
    if (!surface.hidden) { paintBase(); mark(); }
  });
  observer.observe(canvas);
  return { node: plot, dispose: () => { playback(false); observer.disconnect(); } };
}
