// Shared by the workbench and exported HTML. Only display DOM is created here.
// The caller supplies the same metric and event engine used by the actual app.
export function compareRules({ bundle, spec, result, run, apply, action, name }) {
  const dialog = document.createElement("dialog");
  dialog.className = "lab";
  const style = document.createElement("style");
  style.textContent = labStyle;
  dialog.setAttribute("aria-labelledby", "lab-title");
  dialog.innerHTML = `<div class="lab-body">
    <header><div><small>WEATHER STUDIO &nbsp; / &nbsp; A + B</small><h2 id="lab-title">对照实验</h2></div>
    <button type="button" data-close aria-label="关闭对照实验">×</button></header>
    <p class="lab-source"></p>
    <div class="lab-compare">
      <div class="lab-card" data-base><strong>A　当前版本</strong><p></p><div></div></div>
      <div class="lab-card" data-next><strong>B　试算</strong><p></p><div></div></div>
    </div>
    <canvas aria-label="两版逐时次取值和阈值线，点击任意时次可核对结果" tabindex="0"></canvas>
    <div class="lab-read"><span></span><span>● 达阈　╱ 缺测　虚线为阈值</span></div>
    <form>
      <div class="lab-adjust">
        <label><span data-unit></span><input name="threshold" type="number" step="any" required></label>
        <input class="lab-slider" type="range" aria-label="滑动调整试算阈值">
        <label>最少连续点数<input name="min_samples" type="number" min="1" step="1" required></label>
      </div>
      <div class="lab-layers">
        <label>下层高度 m<select name="lower_m" required></select></label>
        <label>上层高度 m<select name="upper_m"></select></label>
        <label>开始时刻<input name="start_time" type="time"></label>
        <label>结束时刻<input name="end_time" type="time"></label>
      </div>
      <p class="lab-change" role="status"></p>
      <footer><button type="button" data-reset>恢复 A 的条件</button><button type="submit"></button></footer>
    </form>
  </div>`;
  const q = selector => dialog.querySelector(selector);
  const form = q("form"), inputs = form.elements, slider = q(".lab-slider");
  const canvas = q("canvas"), readout = q(".lab-read span"), info = q(".lab-change");
  const save = q("[type=submit]"), baseline = q("[data-base]"), trial = q("[data-next]");
  const paired = spec.upper_m != null;
  const keys = ["lower_m", "upper_m", "min_samples", "threshold", "start_time", "end_time"];
  const format = n => n == null ? "缺测" : String(+n.toPrecision(5));
  const clock = time => String(time).match(/(?:^|[ T])(\d\d:\d\d)/)?.[1] || String(time);
  const unit = result.unit;
  const rawMin = result.samples.reduce((min, s) => s.value == null ? min : Math.min(min, s.value), 0);
  const span = Math.max(Math.abs(rawMin), Math.abs(spec.threshold), Math.abs(result.peak || 0)) || 1;
  const step = Math.pow(10, Math.floor(Math.log10(span)) - 2);
  slider.min = String(spec.metric === "formula" ? -Math.ceil(span * 1.5 / step) * step : 0);
  slider.max = String(span * 1.6);
  slider.step = String(step);
  if (spec.metric !== "formula") inputs.threshold.min = "0";
  inputs.upper_m.required = paired;
  if (!paired) {
    inputs.upper_m.parentElement.hidden = true;
    inputs.lower_m.parentElement.firstChild.textContent = "高度 m";
  }
  for (const field of [inputs.lower_m, inputs.upper_m]) {
    for (const h of bundle.heights) field.add(new Option(h, h));
  }
  q(".lab-source").textContent = name + " · " + (spec.formula_label || spec.title) + " · 同一份观测";
  q("[data-unit]").textContent = "阈值 " + unit;
  save.textContent = action;
  let candidate, next, selected = result.peakIndex ?? 0, busy = false;

  function summary(host, rule, data) {
    const heights = rule.lower_m + (paired ? "–" + rule.upper_m : "") + " m";
    host.querySelector("p").textContent = heights + "　≥ " + format(rule.threshold) + " " + unit +
      "　连续 " + rule.min_samples + " 点　" + (rule.start_time || "00:00") + "–" + (rule.end_time || "23:59");
    const stats = host.querySelector("div");
    stats.replaceChildren();
    const total = data.validCount + data.missingCount;
    for (const [label, number] of [["有效时次", data.validCount + "/" + total],
      ["达阈时次", data.validCount ? data.hitCount : "—"], ["连续事件", data.validCount ? data.events.length : "—"]]) {
      const tile = document.createElement("span"), b = document.createElement("b");
      b.textContent = number;
      tile.append(b, label);
      stats.append(tile);
    }
  }
  const stamps = result.samples.map(s => s.timestampMs);
  const timed = stamps.every((value, i) => Number.isFinite(value) && (!i || value > stamps[i - 1]));
  const positions = stamps.map((value, i) => stamps.length === 1 ? .5 :
    timed ? (value - stamps[0]) / (stamps.at(-1) - stamps[0]) : i / (stamps.length - 1));
  const closest = fraction => positions.reduce((best, pos, i) =>
    Math.abs(pos - fraction) < Math.abs(positions[best] - fraction) ? i : best, 0);

  function draw() {
    if (!next || !dialog.open) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = w * ratio; canvas.height = h * ratio;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const pad = 28, gap = 8, rowH = (h - 26 - gap) / 2, n = bundle.times.length;
    const x = i => pad + (w - pad * 2) * positions[i];
    const lo = Math.min(rawMin, spec.threshold, candidate.threshold,
      next.samples.reduce((min, s) => s.value == null ? min : Math.min(min, s.value), 0));
    const hi = Math.max(0, result.peak ?? 0, next.peak ?? 0, spec.threshold, candidate.threshold);
    const display = [];
    function trace(series, rule, row, color) {
      const bottom = (row + 1) * (rowH + gap) - gap, top = bottom - rowH;
      const y = value => bottom - 6 - (rowH - 16) * (value - lo) / (hi - lo || 1);
      ctx.fillStyle = "#081629"; ctx.fillRect(pad, top, w - 2 * pad, rowH);
      ctx.font = "bold 14px Segoe UI,sans-serif";
      ctx.fillStyle = color; ctx.fillText(row ? "B" : "A", 4, top + rowH / 2 + 6);
      ctx.strokeStyle = "#ffb465"; ctx.setLineDash([5, 4]); ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(pad, y(rule.threshold)); ctx.lineTo(w - pad, y(rule.threshold)); ctx.stroke();
      ctx.setLineDash([]); ctx.strokeStyle = color; ctx.lineWidth = 1.7; ctx.lineJoin = "round";
      ctx.beginPath();
      let prev = null;
      for (const s of series.samples) {
        const left = x(s.index);
        if (!s.eligible || s.value === null) {
          ctx.fillStyle = s.eligible ? "#baa7e766" : "#071120d0";
          const size = (w - 2 * pad) / Math.max(1, n - 1);
          const start = Math.max(pad, left - size / 2);
          ctx.fillRect(start, top, Math.min(w - pad, left + size / 2) - start, rowH);
          prev = null;
          continue;
        }
        if (prev && s.contiguous) ctx.lineTo(left, y(s.value));
        else ctx.moveTo(left, y(s.value));
        ctx.fillStyle = color; ctx.fillRect(left - 1, y(s.value) - 1, 2, 2);
        prev = s;
      }
      ctx.stroke();
      for (const s of series.samples) {
        if (s.hit) {
          ctx.beginPath(); ctx.arc(x(s.index), y(s.value), 2.5, 0, Math.PI * 2);
          ctx.fillStyle = "#ffc47d"; ctx.fill();
        }
      }
      const point = series.samples[selected];
      display.push(!point?.eligible ? "窗外" : format(point.value));
      if (point?.value != null) {
        ctx.beginPath(); ctx.arc(x(selected), y(point.value), 4.3, 0, Math.PI * 2);
        ctx.fillStyle = "#fff"; ctx.fill();
      }
    }
    trace(result, spec, 0, "#78afff");
    trace(next, candidate, 1, "#5cf0d2");
    ctx.fillStyle = "#e0eaffbd"; ctx.fillRect(x(selected), 0, 1.3, h - 25);
    ctx.font = "12px Consolas,monospace"; ctx.textAlign = "center";
    const marks = Math.min(n - 1, w < 580 ? 3 : 6);
    let lastTick = -100;
    for (let j = 0; j <= marks; j++) {
      const index = closest(j / (marks || 1));
      if (x(index) - lastTick < 48 || (j < marks && w - pad - x(index) < 48)) continue;
      lastTick = x(index);
      ctx.fillText(clock(bundle.times[index]), x(index), h - 5);
    }
    readout.textContent = bundle.times[selected] + "　A " + display[0] + "　B " + display[1] + "　" + unit;
  }
  function recalculate() {
    save.disabled = true;
    if (!form.checkValidity()) {
      info.textContent = "请检查数字和时窗。";
      return;
    }
    const proposal = { ...spec };
    for (const key of keys) {
      const field = inputs[key];
      if (key === "upper_m" && !paired) continue;
      proposal[key] = field.type === "time" ? field.value : Number(field.value);
    }
    slider.value = proposal.threshold;
    try {
      next = run(bundle, proposal);
      candidate = proposal;
      summary(trial, candidate, next);
      let added = 0, removed = 0, common = 0;
      for (const b of next.samples) {
        const a = result.samples[b.index];
        if (a.value === null || b.value === null) continue;
        common++;
        if (b.hit && !a.hit) added++;
        if (a.hit && !b.hit) removed++;
      }
      info.textContent = !next.validCount ? "B 没有有效观测，无法判断达阈情况。"
        : common ? "两版共同有效 " + common + " 个时次。B 新增 " + added + " 个达阈时次，减少 " + removed +
          " 个。缺测中断连续事件。"
        : "两版没有共同有效的时次，无法逐点比较。";
      draw();
      save.disabled = busy || keys.every(key => candidate[key] === spec[key]);
    } catch (error) {
      info.textContent = error.message + " 图表保留上次有效试算。";
    }
  }
  function reset() {
    for (const key of keys) inputs[key].value = spec[key] ?? "";
    recalculate();
  }
  canvas.onpointerdown = event => {
    const rect = canvas.getBoundingClientRect();
    selected = closest((event.clientX - rect.left - 28) / (rect.width - 56));
    draw();
  };
  canvas.onkeydown = event => {
    if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    selected = Math.max(0, Math.min(bundle.times.length - 1, selected + (event.key === "ArrowRight" ? 1 : -1)));
    draw();
  };
  form.oninput = event => {
    if (event.target === slider) inputs.threshold.value = String(+Number(slider.value).toPrecision(10));
    recalculate();
  };
  form.onsubmit = async event => {
    event.preventDefault();
    recalculate();
    if (save.disabled || busy) return;
    busy = true; save.disabled = true;
    try {
      await apply(candidate, next);
      dialog.close();
    } catch (error) {
      info.textContent = error.message;
    } finally { busy = false; save.disabled = !form.checkValidity(); }
  };
  q("[data-reset]").onclick = reset;
  q("[data-close]").onclick = () => dialog.close();
  const observer = new ResizeObserver(draw);
  dialog.onclose = () => { observer.disconnect(); dialog.remove(); };
  dialog.append(style);
  document.body.append(dialog);
  dialog.showModal();
  summary(baseline, spec, result);
  reset();
  observer.observe(canvas);
  return dialog;
}

export function sampleCsv(name, spec, result) {
  const escape = value => {
    let text = String(value ?? "");
    if (typeof value === "string" && /^\s*[=+\-@]/.test(value)) text = "'" + text;
    return '"' + text.replaceAll('"', '""') + '"';
  };
  const rows = [["数据集", "观测时间", "指标", "单位", "阈值", "最少连续点数", "下层 m", "风速 m/s", "风向 °",
    "上层 m", "上层风速 m/s", "上层风向 °", "计算值", "判定", "事件序号"]];
  const metric = spec.formula_label || (spec.metric === "vector_shear" ? "矢量风切变" : "水平风速");
  let e = 0;
  for (const s of result.samples) {
    if (!s.eligible) continue;
    while (result.events[e]?.endIndex < s.index) e++;
    const [a, b] = s.readings;
    rows.push([name, s.time, metric, result.unit, spec.threshold, spec.min_samples, a.height, a.wind, a.dir,
      b?.height, b?.wind, b?.dir, s.value, s.value == null ? "缺测" : s.hit ? "达阈" : "未达阈",
      result.events[e]?.startIndex <= s.index ? e + 1 : ""]);
  }
  return "\uFEFF" + rows.map(row => row.map(escape).join(",")).join("\r\n") + "\r\n";
}


// Kept with the view so a downloaded report needs no linked stylesheet.
export const labStyle = `
body:has(dialog.lab[open]) { overflow: hidden; }
dialog.lab {
  width: min(990px, 95vw); max-width: none; max-height: 94dvh; background: #0b192b; color: #e8f4ff;
  border: 1px solid #314c69; padding: 0; margin: auto; border-radius: 20px; box-shadow: 0 26px 110px #0009;
  font: 15px/1.5 "Segoe UI", "Noto Sans SC", "Microsoft YaHei", sans-serif; font-variant-numeric: tabular-nums;
  color-scheme: dark; overscroll-behavior: contain; overflow: auto;
}
.lab::backdrop { background: #020714c7; backdrop-filter: blur(8px); }
.lab-body { padding: clamp(18px,2vw,32px); }
.lab [hidden] { display: none !important; }
.lab h2, .lab p { margin: 0; }
.lab h2 { font-size: 26px; color: white; }
.lab small { color: #62f0dd; font: 11px "Bahnschrift",sans-serif; letter-spacing: .21em; }
.lab header, .lab footer, .lab-read, .lab-card > div {
  display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
}
.lab header { padding: 0; background: none; border: 0; }
.lab header > div { margin: 0; padding: 0; }
.lab button {
  background: #122c45; border: 1px solid #3c5672; color: #ebf5ff; border-radius: 9px;
  padding: 10px 16px; font-family: inherit; font-size: 14px; font-weight: 600; cursor: pointer;
}
.lab button:hover { border-color: #5cf0d2; }
.lab [data-close] { font-size: 24px; padding: 0 10px; }
.lab button[type=submit] { font-weight: bold; color: #062623; background: #5cf0d2; }
.lab button:disabled { opacity: .5; cursor: default; }
.lab-source, .lab-card p, .lab-read, .lab label { font-size: 13px; color: #b5cade; }
.lab-source { overflow-wrap: anywhere; }
.lab-compare { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin: 17px 0; }
.lab-card {
  background: linear-gradient(118deg,#142e4e,#0f2139); padding: 14px 19px; border-radius: 13px;
  border: 1px solid #29476a; color: #88bbff;
}
.lab-card[data-next] { background: linear-gradient(118deg,#10363f,#0b2537); color: #5cf0d2; border-color: #236068; }
.lab-card p { font-size: 12px; margin: 3px 0 10px; overflow-wrap: anywhere; }
.lab-card span { display: grid; gap: 2px; font-size: 12px; color: #b6cde5; }
.lab-card b { font: 600 clamp(19px,2.4vw,32px)/1.15 "Bahnschrift","Segoe UI",sans-serif; color: #fff; }
.lab-card[data-next] b { color: #79f9de; }
.lab canvas { display: block; width: 100%; height: clamp(148px,23vh,252px); cursor: crosshair; }
.lab-read { margin: 4px 0 16px; gap: 4px; }
.lab-read span:first-child { color: #f1f6ff; }
.lab label { display: grid; gap: 5px; min-width: 0; }
.lab input, .lab select {
  box-sizing: border-box; width: 100%; min-width: 0; font-size: 15px; padding: 6px 10px;
  color: #fff; background: #071527; border: 1px solid #385471; border-radius: 8px; height: 39px;
}
.lab input[type=range] { cursor: pointer; padding: 0; accent-color: #60ecd5; }
.lab-adjust, .lab-layers { display: grid; align-items: end; gap: 16px; }
.lab-adjust { grid-template-columns: 1fr 3fr 1fr; }
.lab-layers { grid-template-columns: repeat(auto-fit,minmax(150px,1fr)); margin: 12px 0; }
.lab p.lab-change { margin: 16px 0; padding: 10px 14px; border-radius: 8px; background: #172d43; color: #dcefff; font-size: 14px; }
@media (min-width:651px) and (max-height:840px) {
  .lab-body { padding: 15px 22px; }
  .lab header > div { display: flex; align-items: center; gap: 15px; }
  .lab h2 { font-size: 23px; order: -1; }
  .lab-compare { margin: 10px 0; }
  .lab-card { padding: 10px 16px; }
  .lab-card p { margin: 2px 0 4px; }
  .lab-read { margin-bottom: 8px; }
  .lab canvas { height: clamp(112px,20vh,168px); }
  .lab p.lab-change { margin: 10px 0; padding: 8px 12px; }
}
@media (max-width: 650px) {
  .lab header > div { display: flex; align-items: center; gap: 10px; }
  .lab h2 { font-size: 20px; order: -1; }
  .lab small { font-size: 9px; }
  .lab footer { position: sticky; bottom: 0; padding: 10px 0; background: #0b192bf5; }
  .lab p.lab-change { font-size: 13px; margin: 8px 0 0; }
  .lab-read { margin: 3px 0 5px; }
  .lab-body { padding: 14px; }
  .lab-compare { gap: 8px; grid-template-columns: 1fr; margin: 9px 0; }
  .lab-card { padding: 9px 14px; }
  .lab-card p { margin: 0 0 5px; }
  .lab-card b { font-size: 20px; }
  .lab-card span { display: flex; flex-direction: column; }
  .lab canvas { height: 130px; }
  .lab-adjust,.lab-layers { grid-template-columns: 1fr 1fr; gap: 8px; }
  .lab input.lab-slider { grid-column: 1 / -1; grid-row: 2; height: 28px; }
  .lab-read, .lab-source { font-size: 11px; }
  .lab button { padding: 9px; font-size: 13px; }
}
`;
