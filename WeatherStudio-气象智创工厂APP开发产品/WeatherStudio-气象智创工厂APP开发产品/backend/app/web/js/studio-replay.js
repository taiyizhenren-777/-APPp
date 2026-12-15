// The studio and its single-file export use exactly the same replay and analysis result.
export function replayObservations({ spec, result, name, selected, onSelect }) {
  const dlg = document.createElement("dialog");
  dlg.className = "obs-replay";
  dlg.setAttribute("aria-labelledby", "obs-title");
  dlg.innerHTML = `<div class="obs-shell">
    <div class="obs-top">
      <div><div class="obs-label">WEATHER STUDIO　 /　观测回放</div><h2 id="obs-title"></h2></div>
      <button data-back autofocus>退出回放</button>
    </div>
    <div class="obs-desc"></div>
    <div class="obs-figures"></div>
    <div class="obs-content">
      <div class="obs-plot">
        <div class="obs-row"><strong data-segment></strong><span data-status></span></div>
        <canvas aria-label="指标时序，点击选取时次，虚线表示阈值"></canvas>
        <div class="obs-legend"><span>● 达阈</span><span>◆ 缺测</span><span>┄ 阈值</span><span data-index></span></div>
      </div>
      <div class="obs-detail">
        <div class="obs-label">原始观测</div>
        <div data-time></div>
        <div data-value></div>
        <div data-table></div>
      </div>
    </div>
    <div class="obs-controls">
      <button data-prev title="PageUp">上一事件</button>
      <button data-play></button>
      <button data-next title="PageDown">下一事件</button>
      <input type="range" aria-label="逐时次回放" min="0" step="1">
      <button data-long>最长事件</button>
      <button data-peak>窗内峰值</button>
    </div>
  </div>`;
  const style = document.createElement("style");
  style.textContent = replayStyle;
  dlg.append(style);
  const q = selector => dlg.querySelector(selector);
  const put = (selector, text) => { q(selector).textContent = text; };
  const { samples, events, validCount, hitCount, missingCount, peak, peakIndex, unit } = result;
  const visible = samples.filter(s => s.eligible);
  const count = visible.length;
  const longest = events.reduce((best, event) => !best || event.count > best.count ? event : best, null);
  const slider = q("input");
  const canvas = q("canvas");
  const clock = text => String(text).match(/(?:^|[T ])(\d\d:\d\d)(?::00)?/)?.[1] || String(text);
  const quantity = n => n == null ? "—" : n.toFixed(spec.metric === "wind_speed" ? 2 : 5);
  const heights = spec.upper_m == null || spec.metric === "wind_speed"
    ? spec.lower_m + " m" : spec.lower_m + "–" + spec.upper_m + " m";
  const windowLabel = (spec.start_time || "00:00") + "–" + (spec.end_time || "23:59");
  const metric = { wind_speed: "水平风速", vector_shear: "矢量风切变", formula: spec.formula_label }[spec.metric];
  put("#obs-title", spec.title || metric + "复盘");
  put(".obs-desc", [name, heights, windowLabel, metric + " ≥ " + spec.threshold + " " + unit,
    "至少连续 " + (spec.min_samples ?? 1) + " 点"].join("　·　"));
  for (const [label, value] of [["有效时次", validCount + "/" + count], ["达阈时次", validCount ? hitCount : "—"],
    ["连续事件", validCount ? events.length : "—"], ["窗内峰值 " + unit, quantity(peak)]]) {
    const tile = document.createElement("div"), figure = document.createElement("b");
    figure.textContent = value;
    tile.append(label, figure);
    q(".obs-figures").append(tile);
  }

  const span = count ? visible.at(-1).timestampMs - visible[0].timestampMs : 0;
  const timed = span > 0 && visible.every((s, i) => Number.isFinite(s.timestampMs)
    && (!i || s.timestampMs > visible[i - 1].timestampMs));
  const fractions = visible.map((s, i) => timed ? (s.timestampMs - visible[0].timestampMs) / span
    : count > 1 ? i / (count - 1) : 0.5);
  const initial = selected ?? longest?.peakIndex ?? peakIndex;
  let pos = Math.max(0, visible.findIndex(s => s.index === initial));
  let timer = 0;
  slider.max = Math.max(0, count - 1);
  slider.disabled = q("[data-play]").disabled = count < 2;
  q("[data-prev]").disabled = q("[data-next]").disabled = q("[data-long]").disabled = !events.length;
  q("[data-peak]").disabled = peakIndex == null;
  let low = Math.min(0, spec.threshold), high = Math.max(0, spec.threshold);
  for (const s of visible) {
    if (s.value === null) continue;
    low = Math.min(low, s.value);
    high = Math.max(high, s.value);
  }
  const range = high - low || 1;
  const pad = 17;

  function draw() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const scale = Math.min(3, window.devicePixelRatio || 1);
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
    const c = canvas.getContext("2d");
    c.scale(scale, scale);
    const x = i => pad + fractions[i] * (w - 2 * pad);
    const y = value => 28 + (high - value) / range * (h - 69);
    const line = (x1, y1, x2, y2, color, width = 1) => {
      c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2);
      c.strokeStyle = color; c.lineWidth = width; c.stroke();
    };
    const dot = (i, radius, color) => {
      c.beginPath(); c.arc(x(i), y(visible[i].value), radius, 0, Math.PI * 2);
      c.fillStyle = color; c.fill();
    };
    c.font = (w < 550 ? 12 : 16) + "px Consolas, monospace";
    c.textAlign = "center";
    for (let i = 0; i <= 4; i++) {
      const row = y(high - range * i / 4);
      line(pad, row, w - pad, row, "#284058");
    }
    if (!count || missingCount === count) {
      c.fillStyle = "#c2d6e9";
      c.fillText(count ? "无有效观测，无法判定" : "该时窗没有采样", w / 2, h / 2);
      return;
    }
    const bottom = y(low);
    const gold = "#ffbd6a", cyan = "#50f5dd";
    const current = visible[pos].index;
    const active = events.find(e => e.startIndex <= current && current <= e.endIndex);
    if (active) {
      const left = x(pos - (current - active.startIndex)), right = x(pos + (active.endIndex - current));
      c.fillStyle = "#ffb85617";
      c.fillRect(left - 6, 7, right - left + 12, bottom);
      line(left - 6, 7, right + 6, 7, gold, 3);
    }
    c.setLineDash([7, 5]);
    line(pad, y(spec.threshold), w - pad, y(spec.threshold), gold, 1.6);
    c.setLineDash([]);
    c.fillStyle = gold;
    c.textAlign = "right";
    c.fillText(String(spec.threshold) + " " + unit, w - pad, y(spec.threshold) - 9);
    const gradient = c.createLinearGradient(0, 28, 0, bottom);
    gradient.addColorStop(0, "#22d6bf4a"); gradient.addColorStop(1, "#098ab709");
    let nextLabel = 0;
    const sameDay = String(visible[0].time).slice(0, 10) === String(visible.at(-1).time).slice(0, 10);
    visible.forEach((s, i) => {
      const col = x(i);
      if (col > nextLabel && w - col > 28) {
        c.textAlign = i ? "center" : "left";
        c.fillStyle = "#b0cbdf";
        const day = String(s.time).match(/^\d{4}-(\d\d-\d\d)/)?.[1];
        c.fillText((!sameDay && day ? day + " " : "") + clock(s.time), col, h - 10);
        nextLabel = col + (sameDay ? 82 : 144);
      }
      if (s.value === null) {
        c.fillStyle = "#cc93bd";
        c.save(); c.translate(col, bottom - 6); c.rotate(Math.PI / 4); c.fillRect(-3, -3, 6, 6); c.restore();
        return;
      }
      const prev = visible[i - 1];
      if (s.contiguous && prev && prev.index + 1 === s.index && prev.value !== null) {
        const start = x(i - 1), sy = y(prev.value);
        c.beginPath(); c.moveTo(start, bottom); c.lineTo(start, sy); c.lineTo(col, y(s.value)); c.lineTo(col, bottom);
        c.fillStyle = gradient; c.fill();
        line(start, sy, col, y(s.value), cyan, w > 500 ? 2.6 : 1.8);
      }
      if (s.hit || !prev || prev.value === null || !s.contiguous) dot(i, s.hit ? 4 : 3, s.hit ? gold : cyan);
    });
    line(x(pos), 5, x(pos), bottom + 6, "#dbefff", 1.5);
    if (visible[pos].value !== null) {
      dot(pos, 13, "#99ffec49"); dot(pos, 7, "#ffffff"); dot(pos, 4, "#0b685e");
    }
  }

  function stop() {
    clearInterval(timer);
    timer = 0;
    put("[data-play]", "播放");
  }

  function show(i) {
    pos = Math.min(Math.max(0, i), Math.max(0, count - 1));
    slider.value = pos;
    const sample = visible[pos];
    const active = sample && events.find(e => e.startIndex <= sample.index && sample.index <= e.endIndex);
    const tag = !sample ? "无采样" : sample.value === null ? "无法判定" : sample.hit ? "达阈" : "未达阈";
    put("[data-segment]", active ? "事件 " + (events.indexOf(active) + 1) + "　" +
      clock(samples[active.startIndex].time) + "–" + clock(samples[active.endIndex].time) + "　" + active.count + " 点"
      : !sample ? "当前时窗" : sample.hit ? "连续点数不足" : "观测时序");
    put("[data-status]", tag);
    q("[data-status]").classList.toggle("obs-hit", !!sample?.hit);
    put("[data-time]", sample?.time || "—");
    put("[data-value]", sample?.value == null ? "—" : quantity(sample.value) + " " + unit);
    put("[data-index]", count ? (pos + 1) + " / " + count : "");
    const table = q("[data-table]");
    table.replaceChildren();
    for (const reading of sample?.readings || []) {
      const row = document.createElement("div");
      const speed = reading.wind == null ? "风速缺测" : reading.wind + " m/s";
      const direction = reading.dir == null ? "风向缺测" : "来向 " + reading.dir + "°";
      for (const text of [reading.height + " m", speed, direction]) {
        const cell = document.createElement("span");
        cell.textContent = text;
        row.append(cell);
      }
      table.append(row);
    }
    slider.setAttribute("aria-valuetext", (sample?.time || "") + " " + tag);
    draw();
  }

  function seek(index) {
    stop();
    const target = visible.findIndex(s => s.index === index);
    if (target >= 0) show(target);
  }

  function skip(direction) {
    if (!events.length) return;
    const index = visible[pos].index;
    const event = direction > 0 ? events.find(e => e.startIndex > index) || events[0]
      : [...events].reverse().find(e => e.endIndex < index) || events.at(-1);
    seek(event.peakIndex);
  }

  q("[data-back]").onclick = () => dlg.close();
  q("[data-prev]").onclick = () => skip(-1);
  q("[data-next]").onclick = () => skip(1);
  q("[data-long]").onclick = () => seek(longest.peakIndex);
  q("[data-peak]").onclick = () => seek(peakIndex);
  q("[data-play]").onclick = () => {
    if (timer) return stop();
    if (pos === count - 1) show(0);
    put("[data-play]", "暂停");
    timer = setInterval(() => {
      show(pos + 1);
      if (pos >= count - 1) stop();
    }, 620);
  };
  slider.oninput = () => { stop(); show(Number(slider.value)); };
  canvas.onpointerdown = event => {
    if (!count) return;
    const fraction = (event.clientX - canvas.getBoundingClientRect().left - pad) / (canvas.clientWidth - pad * 2);
    stop();
    show(fractions.reduce((best, f, i) => Math.abs(f - fraction) < Math.abs(fractions[best] - fraction) ? i : best, 0));
  };
  dlg.onkeydown = event => {
    if (event.altKey || event.metaKey || event.ctrlKey || !count) return;
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      stop();
      show(pos + (event.key === "ArrowRight" ? 1 : -1));
    } else if (event.key === "PageDown" || event.key === "PageUp") {
      skip(event.key === "PageDown" ? 1 : -1);
    } else return;
    event.preventDefault();
  };
  const observer = new ResizeObserver(draw);
  dlg.onclose = () => {
    stop();
    observer.disconnect();
    dlg.remove();
    if (visible[pos]) onSelect(visible[pos].index);
  };
  document.body.append(dlg);
  dlg.showModal();
  stop();
  show(pos);
  observer.observe(canvas);
  return dlg;
}

export const replayStyle = `
body:has(dialog.obs-replay[open]) { overflow: hidden; }
dialog.obs-replay {
  padding: 0; margin: 0; border: 0; border-radius: 0; inset: 0; width: 100%; max-width: none;
  height: 100%; max-height: none; overflow: auto; color: #ecf6ff;
  font: clamp(15px,1.32vw,23px)/1.45 "Segoe UI", "Microsoft YaHei UI", sans-serif;
  font-variant-numeric: tabular-nums;
  background: radial-gradient(ellipse at 75% 10%, #103251 0, transparent 48%), #050d19;
}
.obs-replay::backdrop { background: #050d19; }
.obs-replay * { box-sizing: border-box; }
.obs-shell {
  display: flex; flex-direction: column; gap: clamp(12px,2.1vh,30px); margin: auto;
  padding: clamp(20px,3.8vh,54px) clamp(18px,4vw,95px); height: 100%; max-width: 2300px;
}
.obs-top, .obs-row, .obs-legend, .obs-controls { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.obs-label { color: #66ead8; font-size: .74em; font-weight: 650; letter-spacing: .17em; }
.obs-replay #obs-title { margin: 5px 0 0; font-size: clamp(24px,2.6vw,55px); line-height: 1.2; color: inherit; overflow-wrap: anywhere; }
.obs-desc,.obs-legend { color: #aac2dc; font-size: .92em; }
.obs-desc { overflow-wrap: anywhere; }
.obs-figures, .obs-content { display: grid; gap: clamp(10px,1.2vw,23px); }
.obs-figures { grid-template-columns: repeat(4,minmax(0,1fr)); }
.obs-figures > div,.obs-plot,.obs-detail {
  border-radius: 18px; background: #0d1c2eeb; border: 1px solid #284157; min-width: 0;
  padding: clamp(14px,1.42vw,32px);
}
.obs-figures > div { color: #b3c9de; padding-block: .84em; }
.obs-figures b, .obs-detail [data-value] {
  display: block; color: #f4fbff; font: 620 clamp(28px,3.4vw,68px)/1.1 Bahnschrift, "Segoe UI", sans-serif;
  margin-top: 6px; overflow-wrap: anywhere;
}
.obs-figures > div:nth-child(2) b,.obs-figures > div:nth-child(3) b,.obs-row .obs-hit { color: #ffbf72; }
.obs-content { grid-template-columns: minmax(0,2.05fr) minmax(320px,1fr); grid-template-rows: minmax(0,1fr); flex: 1; min-height: 310px; }
.obs-plot { display: flex; flex-direction: column; gap: 9px; }
.obs-row { flex-wrap: wrap; }
.obs-row strong { font-size: 1.1em; }
.obs-row [data-status] { font-weight: 600; padding: 4px 12px; background: #173049; border-radius: 9px; }
.obs-replay canvas { display: block; width: 100%; flex: 1; height: 0; contain: size; min-height: 148px; cursor: crosshair; }
.obs-legend { justify-content: flex-start; font-size: .84em; }
.obs-legend span:first-child, .obs-legend span:nth-child(3) { color: #ffbf72; }
.obs-legend span:nth-child(2) { color: #d9aed4; }
.obs-legend [data-index] { margin-left: auto; }
.obs-detail { display: grid; align-content: center; gap: .81em; background: linear-gradient(152deg,#113751,#0a1829 94%); }
.obs-detail [data-time] { font-size: 1.18em; }
.obs-detail [data-value] { color: #7af7e3; margin: 0 0 .2em; font-size: clamp(28px,2.56vw,58px); }
.obs-detail [data-table] > div { padding: .69em 0; border-top: 1px solid #33526b; display: flex; flex-wrap: wrap; align-items: baseline; gap: .5em; }
.obs-detail [data-table] span:first-child { color: #a7c4df; }
.obs-detail [data-table] span:nth-child(2) { font-size: 1.15em; font-weight: 600; }
.obs-detail [data-table] span:last-child { margin-left: auto; color: #c8d9ec; font-size: .88em; }
.obs-replay button {
  background: #10233a; color: #eaf4ff; border: 1px solid #35506c; border-radius: .6em;
  padding: .6em 1em; font: 550 .92em/1.38 "Segoe UI", "Microsoft YaHei UI", sans-serif;
  white-space: nowrap; min-height: 44px; cursor: pointer;
}
.obs-replay button[data-play] { background: #60ecd7; color: #021819; border-color: transparent; padding-inline: 1.72em; }
.obs-replay button:hover:enabled { border-color: #6df6e0; }
.obs-replay button:disabled { opacity: .48; cursor: default; }
.obs-replay :focus-visible { outline: 2px solid #70f0da; outline-offset: 3px; }
.obs-controls input { flex: 1; min-width: 0; cursor: pointer; accent-color: #6df6e0; padding: 0; background: transparent; border: 0; }
@media(max-width: 900px) {
  .obs-content { grid-template-columns: 1fr; grid-template-rows: auto; min-height: auto; }
  .obs-figures { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .obs-controls { display: grid; gap: 8px; grid-template-columns: repeat(6, minmax(0, 1fr)); }
  .obs-controls input { grid-column: 1/-1; width: 100%; grid-row: 1; height: 30px; }
  .obs-controls button { grid-column: span 2; padding-inline: 3px; }
  .obs-controls button[data-long], .obs-controls button[data-peak] { grid-column: span 3; }
  .obs-shell { padding: 16px 12px; height: auto; min-height: 100%; }
  .obs-detail { gap: 6px; }
  .obs-figures b { font-size: clamp(21px,5.3vw,34px); }
  .obs-replay canvas { min-height: 176px; }
  .obs-legend { font-size: 12px; gap: 8px; }
  .obs-replay .obs-controls button[data-play] { padding-inline: 3px; }
}
`;
