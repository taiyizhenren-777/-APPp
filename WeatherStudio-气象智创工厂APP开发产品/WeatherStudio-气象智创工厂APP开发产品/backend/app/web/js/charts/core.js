// 轻量 Canvas 图表引擎：时高图、切变矩阵、双轴曲线、风险曲线、极坐标扫描。

const WIND_STOPS = [
  [0.00, [8, 48, 40]],
  [0.18, [16, 150, 96]],
  [0.38, [57, 255, 136]],
  [0.55, [190, 242, 100]],
  [0.72, [255, 196, 0]],
  [0.86, [255, 112, 32]],
  [1.00, [255, 64, 96]],
];

const DIVERGING = [
  [0.00, [34, 211, 238]],
  [0.35, [16, 120, 96]],
  [0.50, [226, 255, 240]],
  [0.65, [255, 196, 0]],
  [1.00, [255, 64, 96]],
];

export function isValid(value) {
  return Number.isFinite(value) && value !== 999 && value > -999;
}

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function sample(stops, t) {
  const clamped = Math.max(0, Math.min(1, t));
  for (let i = 1; i < stops.length; i += 1) {
    if (clamped <= stops[i][0]) {
      const [p0, c0] = stops[i - 1];
      const [p1, c1] = stops[i];
      const k = (clamped - p0) / (p1 - p0 || 1);
      return [lerp(c0[0], c1[0], k), lerp(c0[1], c1[1], k), lerp(c0[2], c1[2], k)];
    }
  }
  return stops[stops.length - 1][1];
}

export function fitCanvas(canvas, height) {
  const dpr = window.devicePixelRatio || 1;
  const width = Math.max(240, canvas.parentElement ? canvas.parentElement.clientWidth : 600);
  canvas.style.width = "100%";
  canvas.style.height = height + "px";
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w: width, h: height };
}

function finiteRange(matrix, fallback = [0, 10]) {
  let min = Infinity;
  let max = -Infinity;
  for (const row of matrix) {
    for (const value of row) {
      if (!isValid(value)) continue;
      if (value < min) min = value;
      if (value > max) max = value;
    }
  }
  if (!Number.isFinite(min) || !Number.isFinite(max)) return fallback;
  if (min === max) max = min + 1;
  return [min, max];
}

function drawFrame(ctx, m, w, h) {
  ctx.strokeStyle = "rgba(34,49,77,.9)";
  ctx.lineWidth = 1;
  ctx.strokeRect(m.l, m.t, w, h);
}

function label(ctx, text, x, y, align = "left", color = "#8fa3bf", size = 10) {
  ctx.fillStyle = color;
  ctx.font = `${size}px "Microsoft YaHei", sans-serif`;
  ctx.textAlign = align;
  ctx.textBaseline = "middle";
  ctx.fillText(text, x, y);
}

export function drawTimeHeight(canvas, options) {
  const {
    times, heights, values, index = 0, unit = "", barbs = null,
    palette = "wind", forceRange = null, height = 248, title = "",
    highlightHeight = null,
  } = options;
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const m = { l: 56, r: 12, t: 12, b: 24 };
  const pw = Math.max(10, Math.floor(w - m.l - m.r));
  const ph = Math.max(10, Math.floor(h - m.t - m.b));
  const rows = values.length;
  const cols = rows ? values[0].length : 0;
  if (!rows || !cols) {
    drawEmpty(canvas, "无数据", height);
    return;
  }
  const [min, max] = forceRange || finiteRange(values);

  const off = document.createElement("canvas");
  off.width = pw;
  off.height = ph;
  const octx = off.getContext("2d");
  const image = octx.createImageData(pw, ph);
  const data = image.data;
  for (let y = 0; y < ph; y += 1) {
    const hi = Math.min(cols - 1, Math.max(0, Math.round((1 - y / (ph - 1)) * (cols - 1))));
    for (let x = 0; x < pw; x += 1) {
      const ti = Math.min(rows - 1, Math.max(0, Math.round((x / (pw - 1)) * (rows - 1))));
      const value = values[ti][hi];
      const offset = (y * pw + x) * 4;
      if (!isValid(value)) {
        data[offset + 3] = 0;
        continue;
      }
      const t = (value - min) / (max - min);
      const color = palette === "diverging" ? sample(DIVERGING, t) : sample(WIND_STOPS, t);
      data[offset] = color[0];
      data[offset + 1] = color[1];
      data[offset + 2] = color[2];
      data[offset + 3] = 235;
    }
  }
  octx.putImageData(image, 0, 0);
  ctx.fillStyle = "#0d1524";
  ctx.fillRect(m.l, m.t, pw, ph);
  ctx.drawImage(off, m.l, m.t, pw, ph);
  drawFrame(ctx, m, pw, ph);

  // 高度刻度
  const ticks = 4;
  for (let i = 0; i <= ticks; i += 1) {
    const value = heights[0] + (heights[heights.length - 1] - heights[0]) * (i / ticks);
    const y = m.t + ph - (i / ticks) * ph;
    label(ctx, `${Math.round(value)}`, m.l - 6, y, "right");
  }
  label(ctx, "m", 8, m.t + 6, "left", "#5c7294");

  // 时间刻度
  const timeTicks = Math.min(4, times.length);
  for (let i = 0; i < timeTicks; i += 1) {
    const position = timeTicks === 1 ? 0.5 : i / (timeTicks - 1);
    const x = m.l + position * pw;
    const time = times[Math.round(position * (times.length - 1))] || "";
    label(ctx, time.slice(11, 16), x, h - 10, i === 0 ? "left" : (i === timeTicks - 1 ? "right" : "center"));
  }

  // 当前帧
  const markerX = m.l + (rows === 1 ? 0.5 : index / (rows - 1)) * pw;
  ctx.strokeStyle = "rgba(255,255,255,.85)";
  ctx.setLineDash([4, 3]);
  ctx.beginPath();
  ctx.moveTo(markerX, m.t);
  ctx.lineTo(markerX, m.t + ph);
  ctx.stroke();
  ctx.setLineDash([]);

  if (Number.isFinite(highlightHeight) && heights.length > 1) {
    const span = heights[heights.length - 1] - heights[0] || 1;
    const y = m.t + ph - ((highlightHeight - heights[0]) / span) * ph;
    ctx.strokeStyle = "rgba(255,255,255,.45)";
    ctx.setLineDash([2, 3]);
    ctx.beginPath();
    ctx.moveTo(m.l, y);
    ctx.lineTo(m.l + pw, y);
    ctx.stroke();
    ctx.setLineDash([]);
    label(ctx, `${Math.round(highlightHeight)}m`, m.l + pw - 4, y - 7, "right", "#e2ecf9", 9);
  }

  if (barbs) {
    drawBarbs(ctx, {
      x0: m.l, y0: m.t, pw, ph, times, heights,
      speed: barbs.speed, dir: barbs.dir, index,
    });
  }

  if (title) label(ctx, title, m.l + 6, m.t + 10, "left", "rgba(226,236,249,.85)", 11);

  const base = ctx.getImageData(0, 0, canvas.width, canvas.height);
  canvas.onmousemove = (event) => {
    const rect = canvas.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    if (x < m.l || x > m.l + pw || y < m.t || y > m.t + ph) {
      ctx.putImageData(base, 0, 0);
      return;
    }
    ctx.putImageData(base, 0, 0);
    ctx.strokeStyle = "rgba(57,255,136,.75)";
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(x, m.t); ctx.lineTo(x, m.t + ph);
    ctx.moveTo(m.l, y); ctx.lineTo(m.l + pw, y);
    ctx.stroke();
    ctx.setLineDash([]);
    const tIndex = Math.round(((x - m.l) / pw) * (rows - 1));
    const hIndex = Math.round(((m.t + ph - y) / ph) * (cols - 1));
    const time = (times[tIndex] || "").slice(5, 16);
    const height = heights[hIndex] == null ? "" : Math.round(heights[hIndex]) + "m";
    label(ctx, `${time}  ${height}`, m.l + 8, m.t + ph - 8, "left", "#d9ffe9", 10);
  };
  canvas.onmouseleave = () => ctx.putImageData(base, 0, 0);
}

function drawBarbs(ctx, { x0, y0, pw, ph, times, heights, speed, dir, index }) {
  const rows = speed.length;
  const cols = rows ? speed[0].length : 0;
  if (!rows || !cols) return;
  const stepX = Math.max(6, Math.floor(pw / 30));
  const stepY = Math.max(10, Math.floor(ph / 16));
  ctx.strokeStyle = "rgba(15,23,42,.65)";
  ctx.lineWidth = 1;
  for (let x = stepX; x < pw - 4; x += stepX) {
    const ti = Math.min(rows - 1, Math.max(0, Math.round((x / (pw - 1)) * (rows - 1))));
    for (let y = stepY; y < ph - 4; y += stepY) {
      const hi = Math.min(cols - 1, Math.max(0, Math.round((1 - y / (ph - 1)) * (cols - 1))));
      const value = speed[ti][hi];
      const angle = dir && dir[ti] ? dir[ti][hi] : 0;
      if (!isValid(value) || !isValid(angle)) continue;
      drawBarbGlyph(ctx, x0 + x, y0 + y, value, angle);
    }
  }
}

function drawBarbGlyph(ctx, x, y, speed, direction) {
  const toward = ((direction + 180) * Math.PI) / 180;
  const ux = Math.sin(toward);
  const uy = -Math.cos(toward);
  const length = 11;
  const x2 = x + ux * length * 0.7;
  const y2 = y + uy * length * 0.7;
  const x1 = x - ux * length * 0.3;
  const y1 = y - uy * length * 0.3;
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();

  const feathers = Math.min(5, Math.max(1, Math.round(speed / 5)));
  const px = -uy;
  const py = ux;
  for (let i = 0; i < feathers; i += 1) {
    const bx = x2 - ux * i * 2.2;
    const by = y2 - uy * i * 2.2;
    ctx.beginPath();
    ctx.moveTo(bx, by);
    ctx.lineTo(bx + px * 3 - ux * 1.2, by + py * 3 - uy * 1.2);
    ctx.stroke();
  }
}

export function drawShearMatrix(canvas, { times, heights, shear, index = 0, height = 248, highlightHeight = null }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const m = { l: 56, r: 12, t: 12, b: 24 };
  const pw = Math.max(10, w - m.l - m.r);
  const ph = Math.max(10, h - m.t - m.b);
  const rows = shear.length;
  const cols = rows ? shear[0].length : 0;
  if (!rows || !cols) {
    drawEmpty(canvas, "无数据", height);
    return;
  }
  const max = 0.05;
  const off = document.createElement("canvas");
  off.width = pw;
  off.height = ph;
  const octx = off.getContext("2d");
  const image = octx.createImageData(pw, ph);
  const data = image.data;
  for (let y = 0; y < ph; y += 1) {
    const hi = Math.min(cols - 1, Math.max(0, Math.round((1 - y / (ph - 1)) * (cols - 1))));
    for (let x = 0; x < pw; x += 1) {
      const ti = Math.min(rows - 1, Math.max(0, Math.round((x / (pw - 1)) * (rows - 1))));
      const value = shear[ti][hi];
      const offset = (y * pw + x) * 4;
      if (!isValid(value)) {
        data[offset + 3] = 0;
        continue;
      }
      const color = sample(WIND_STOPS, Math.min(1, value / max));
      data[offset] = color[0];
      data[offset + 1] = color[1];
      data[offset + 2] = color[2];
      data[offset + 3] = 235;
    }
  }
  octx.putImageData(image, 0, 0);
  ctx.fillStyle = "#0d1524";
  ctx.fillRect(m.l, m.t, pw, ph);
  ctx.drawImage(off, m.l, m.t, pw, ph);
  drawFrame(ctx, m, pw, ph);

  for (let i = 0; i <= 3; i += 1) {
    const value = heights[0] + (heights[heights.length - 1] - heights[0]) * (i / 3);
    const y = m.t + ph - (i / 3) * ph;
    label(ctx, `${Math.round(value)}`, m.l - 6, y, "right");
  }
  label(ctx, "切变 (1/s)", m.l + 6, m.t + 10, "left", "rgba(226,236,249,.8)", 10);

  const markerX = m.l + (rows === 1 ? 0.5 : index / (rows - 1)) * pw;
  ctx.strokeStyle = "rgba(255,255,255,.85)";
  ctx.setLineDash([4, 3]);
  ctx.beginPath();
  ctx.moveTo(markerX, m.t);
  ctx.lineTo(markerX, m.t + ph);
  ctx.stroke();
  ctx.setLineDash([]);

  if (Number.isFinite(highlightHeight) && heights.length > 1) {
    const span = heights[heights.length - 1] - heights[0] || 1;
    const y = m.t + ph - ((highlightHeight - heights[0]) / span) * ph;
    ctx.strokeStyle = "rgba(255,255,255,.45)";
    ctx.setLineDash([2, 3]);
    ctx.beginPath();
    ctx.moveTo(m.l, y);
    ctx.lineTo(m.l + pw, y);
    ctx.stroke();
    ctx.setLineDash([]);
  }
}

export function drawDualLine(canvas, { times, seriesA, seriesB, index = 0, height = 180, labelA = "温度", labelB = "湿度" }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const m = { l: 44, r: 44, t: 14, b: 22 };
  const pw = Math.max(10, w - m.l - m.r);
  const ph = Math.max(10, h - m.t - m.b);

  const rangeA = finiteRange([seriesA], [0, 30]);
  const rangeA2 = [rangeA[0] - 2, rangeA[1] + 2];
  const xFor = (i) => m.l + (seriesA.length <= 1 ? 0.5 : (i / (seriesA.length - 1)) * pw);
  const yA = (v) => m.t + ph - ((v - rangeA2[0]) / (rangeA2[1] - rangeA2[0])) * ph;
  const yB = (v) => m.t + ph - (v / 100) * ph;

  ctx.strokeStyle = "rgba(34,49,77,.9)";
  ctx.strokeRect(m.l, m.t, pw, ph);

  for (let i = 0; i <= 3; i += 1) {
    const value = rangeA2[0] + (rangeA2[1] - rangeA2[0]) * (i / 3);
    label(ctx, value.toFixed(0), m.l - 4, m.t + ph - (i / 3) * ph, "right");
    label(ctx, `${i * 33}%`, m.l + pw + 4, m.t + ph - (i / 3) * ph, "left", "#67e8f9");
  }
  label(ctx, "°C", 6, m.t + 4, "left", "#fbbf24");
  label(ctx, "%", w - 8, m.t + 4, "right", "#67e8f9");

  const drawSeries = (values, color, mapper) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    let started = false;
    values.forEach((value, i) => {
      if (!isValid(value)) {
        started = false;
        return;
      }
      const x = xFor(i);
      const y = mapper(value);
      if (!started) {
        ctx.moveTo(x, y);
        started = true;
      } else {
        ctx.lineTo(x, y);
      }
    });
    ctx.stroke();
  };
  drawSeries(seriesA, "#fbbf24", yA);
  drawSeries(seriesB, "#67e8f9", yB);

  const markerX = xFor(index);
  ctx.strokeStyle = "rgba(255,255,255,.8)";
  ctx.setLineDash([4, 3]);
  ctx.beginPath();
  ctx.moveTo(markerX, m.t);
  ctx.lineTo(markerX, m.t + ph);
  ctx.stroke();
  ctx.setLineDash([]);

  label(ctx, labelA, m.l + 4, m.t + 8, "left", "#fbbf24");
  label(ctx, labelB, m.l + pw - 4, m.t + 8, "right", "#67e8f9");
}

export function drawRisk(canvas, { times, risk, index = 0, height = 180 }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const m = { l: 40, r: 12, t: 14, b: 22 };
  const pw = Math.max(10, w - m.l - m.r);
  const ph = Math.max(10, h - m.t - m.b);
  const xFor = (i) => m.l + (risk.length <= 1 ? 0.5 : (i / (risk.length - 1)) * pw);
  const yFor = (v) => m.t + ph - (Math.max(0, Math.min(100, v)) / 100) * ph;

  // 背景分层
  const bands = [[0, 40, "rgba(52,211,153,.10)"], [40, 70, "rgba(251,191,36,.10)"], [70, 100, "rgba(248,113,113,.12)"]];
  for (const [from, to, color] of bands) {
    ctx.fillStyle = color;
    ctx.fillRect(m.l, yFor(to), pw, yFor(from) - yFor(to));
  }
  ctx.strokeStyle = "rgba(34,49,77,.9)";
  ctx.strokeRect(m.l, m.t, pw, ph);
  for (let i = 0; i <= 4; i += 1) {
    label(ctx, String(i * 25), m.l - 4, m.t + ph - (i / 4) * ph, "right");
  }

  ctx.beginPath();
  let started = false;
  risk.forEach((value, i) => {
    if (!isValid(value)) {
      started = false;
      return;
    }
    const x = xFor(i);
    const y = yFor(value);
    if (!started) {
      ctx.moveTo(x, m.t + ph);
      ctx.lineTo(x, y);
      started = true;
    } else {
      ctx.lineTo(x, y);
    }
  });
  if (started) {
    ctx.lineTo(xFor(risk.length - 1), m.t + ph);
    ctx.closePath();
    ctx.fillStyle = "rgba(56,189,248,.15)";
    ctx.fill();
  }

  ctx.beginPath();
  started = false;
  risk.forEach((value, i) => {
    if (!isValid(value)) {
      started = false;
      return;
    }
    const x = xFor(i);
    const y = yFor(value);
    if (!started) {
      ctx.moveTo(x, y);
      started = true;
    } else {
      ctx.lineTo(x, y);
    }
  });
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 1.6;
  ctx.stroke();

  const markerX = xFor(index);
  ctx.strokeStyle = "rgba(255,255,255,.8)";
  ctx.setLineDash([4, 3]);
  ctx.beginPath();
  ctx.moveTo(markerX, m.t);
  ctx.lineTo(markerX, m.t + ph);
  ctx.stroke();
  ctx.setLineDash([]);

  const current = risk[index];
  if (isValid(current)) {
    label(ctx, `当前 ${Math.round(current)}`, m.l + pw - 6, m.t + 10, "right", "#e2ecf9", 11);
  }
}

export function drawPolar(canvas, { azimuths, gates, values, height = 260, title = "" }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const cx = w / 2;
  const cy = h / 2 + 4;
  const radius = Math.min(w / 2 - 18, h / 2 - 18);
  const rows = values.length;
  const cols = rows ? values[0].length : 0;
  if (!rows || !cols) {
    drawEmpty(canvas, "无扫描数据", height);
    return;
  }
  const range = finiteRange(values, [0, 10]);

  const size = Math.max(120, Math.floor(radius * 2));
  const off = document.createElement("canvas");
  off.width = size;
  off.height = size;
  const octx = off.getContext("2d");
  const image = octx.createImageData(size, size);
  const data = image.data;
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const dx = (x - size / 2) / (size / 2);
      const dy = (y - size / 2) / (size / 2);
      const r = Math.hypot(dx, dy);
      const offset = (y * size + x) * 4;
      if (r > 1) {
        data[offset + 3] = 0;
        continue;
      }
      let theta = (Math.atan2(dx, -dy) * 180) / Math.PI;
      if (theta < 0) theta += 360;
      const gate = Math.min(cols - 1, Math.round(r * (cols - 1)));
      const azimuth = Math.round((theta / 360) * rows) % rows;
      const value = values[azimuth][gate];
      if (!isValid(value)) {
        data[offset + 3] = 0;
        continue;
      }
      const color = sample(WIND_STOPS, (value - range[0]) / (range[1] - range[0] || 1));
      data[offset] = color[0];
      data[offset + 1] = color[1];
      data[offset + 2] = color[2];
      data[offset + 3] = 240;
    }
  }
  octx.putImageData(image, 0, 0);
  ctx.save();
  ctx.beginPath();
  ctx.arc(cx, cy, radius, 0, Math.PI * 2);
  ctx.clip();
  ctx.fillStyle = "#0d1524";
  ctx.fillRect(cx - radius, cy - radius, radius * 2, radius * 2);
  ctx.drawImage(off, cx - radius, cy - radius, radius * 2, radius * 2);
  ctx.restore();

  ctx.strokeStyle = "rgba(148,163,184,.5)";
  ctx.lineWidth = 1;
  for (let i = 1; i <= 3; i += 1) {
    ctx.beginPath();
    ctx.arc(cx, cy, (radius * i) / 3, 0, Math.PI * 2);
    ctx.stroke();
    const km = Math.round((gates[gates.length - 1] * i) / 3 / 1000);
    label(ctx, `${km}km`, cx + 4, cy - (radius * i) / 3 + 6, "left", "#8fa3bf", 9);
  }
  ctx.beginPath();
  ctx.moveTo(cx - radius, cy);
  ctx.lineTo(cx + radius, cy);
  ctx.moveTo(cx, cy - radius);
  ctx.lineTo(cx, cy + radius);
  ctx.stroke();
  label(ctx, "N", cx, cy - radius - 8, "center", "#e2ecf9", 11);
  if (title) label(ctx, title, 8, 12, "left", "rgba(226,236,249,.85)", 11);
}

export function drawEmpty(canvas, text, height = 180) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#0d1524";
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "#8fa3bf";
  ctx.font = '12px "Microsoft YaHei", sans-serif';
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, w / 2, h / 2);
}

export function windColorCss(t) {
  const [r, g, b] = sample(WIND_STOPS, t);
  return `rgb(${Math.round(r)}, ${Math.round(g)}, ${Math.round(b)})`;
}

export function shearAtRow(values, heights, timeIndex) {
  const row = values[timeIndex] || [];
  return row.map((value, index) => {
    if (index >= row.length - 1) return null;
    const next = row[index + 1];
    const dz = heights[index + 1] - heights[index];
    if (!isValid(value) || !isValid(next) || !dz) return null;
    return Math.abs(next - value) / dz;
  });
}

export function buildShearGrid(values, heights) {
  const grid = [];
  for (let t = 0; t < values.length; t += 1) {
    grid.push(shearAtRow(values, heights, t));
  }
  return grid;
}

export function buildRiskSeries(values, shear, heights) {
  const risk = [];
  for (let t = 0; t < values.length; t += 1) {
    const row = values[t] || [];
    let maxWind = 0;
    for (const value of row) {
      if (isValid(value) && value > maxWind) maxWind = value;
    }
    let maxShear = 0;
    for (const value of (shear[t] || [])) {
      if (isValid(value) && value > maxShear) maxShear = value;
    }
    const windPart = Math.min(1, maxWind / 20) * 55;
    const shearPart = Math.min(1, maxShear / 0.05) * 45;
    risk.push(Math.round(windPart + shearPart));
  }
  return risk;
}
export function drawLayeredField(canvas, { times, heights, values, index = 0, height = 340 }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const m = { l: 62, r: 18, t: 16, b: 26 };
  const pw = Math.max(20, w - m.l - m.r);
  const ph = Math.max(20, h - m.t - m.b);
  const rows = values.length;
  const cols = rows ? values[0].length : 0;
  if (!rows || !cols) {
    drawEmpty(canvas, "无数据", height);
    return;
  }
  const levels = Math.min(6, cols);
  const bandH = Math.min(28, ph / (levels * 1.45));
  const skew = Math.min(12, pw * 0.018);
  const baseY = m.t + ph;
  const maxV = 18;

  for (let li = 0; li < levels; li += 1) {
    const hi = Math.round((li / Math.max(1, levels - 1)) * (cols - 1));
    const offset = li * skew;
    const bandW = pw - offset;
    const yTop = baseY - li * bandH * 1.15 - bandH;
    const steps = 120;
    for (let s = 0; s < steps; s += 1) {
      const ti = Math.round((s / (steps - 1)) * (rows - 1));
      const value = values[ti][hi];
      if (!isValid(value)) continue;
      const color = sample(WIND_STOPS, Math.max(0, Math.min(1, value / maxV)));
      ctx.fillStyle = `rgb(${color[0] | 0},${color[1] | 0},${color[2] | 0})`;
      ctx.fillRect(m.l + offset + (s / steps) * bandW, yTop, bandW / steps + 0.8, bandH);
    }
    ctx.strokeStyle = "rgba(10,16,28,.55)";
    ctx.strokeRect(m.l + offset, yTop, bandW, bandH);
    label(ctx, `${Math.round(heights[hi])}m`, 8, yTop + bandH / 2, "left", "#8fa3bf", 10);
  }

  const markerX = m.l + (rows <= 1 ? 0.5 : index / (rows - 1)) * pw;
  ctx.strokeStyle = "rgba(255,255,255,.85)";
  ctx.setLineDash([5, 4]);
  ctx.beginPath();
  ctx.moveTo(markerX, baseY - levels * bandH * 1.15);
  ctx.lineTo(markerX, baseY);
  ctx.stroke();
  ctx.setLineDash([]);

  label(ctx, times[0] ? times[0].slice(11, 16) : "", m.l, h - 10, "left");
  label(ctx, times[times.length - 1] ? times[times.length - 1].slice(11, 16) : "", m.l + pw, h - 10, "right");
  label(ctx, "高度层", 8, 8, "left", "#5c7294", 10);
}

export function drawTrack(canvas, { index = 0, frames = 144, speed = 8, height = 210 }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const m = { l: 34, r: 16, t: 16, b: 26 };
  const pw = Math.max(40, w - m.l - m.r);
  const ph = Math.max(40, h - m.t - m.b);
  const points = Array.from({ length: 8 }, (_, i) => ({
    x: m.l + (i / 7) * pw,
    y: m.t + ph * 0.52 + Math.sin(i * 0.95) * ph * 0.22,
  }));

  ctx.strokeStyle = "rgba(34,49,77,.9)";
  ctx.strokeRect(m.l, m.t, pw, ph);
  for (let i = 1; i < 4; i += 1) {
    const y = m.t + (i / 4) * ph;
    ctx.strokeStyle = "rgba(34,49,77,.5)";
    ctx.beginPath();
    ctx.moveTo(m.l, y);
    ctx.lineTo(m.l + pw, y);
    ctx.stroke();
  }

  const color = sample(WIND_STOPS, Math.max(0, Math.min(1, speed / 18)));
  for (let i = 0; i < points.length - 1; i += 1) {
    ctx.strokeStyle = `rgba(${color[0] | 0},${color[1] | 0},${color[2] | 0},.9)`;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(points[i].x, points[i].y);
    ctx.lineTo(points[i + 1].x, points[i + 1].y);
    ctx.stroke();
  }
  ctx.lineWidth = 1;
  for (const [i, point] of points.entries()) {
    ctx.fillStyle = "#0f172a";
    ctx.strokeStyle = "#38bdf8";
    ctx.beginPath();
    ctx.arc(point.x, point.y, 3.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    if (i === 0 || i === points.length - 1 || i % 3 === 0) {
      label(ctx, `${Math.round((i / 7) * 28)}km`, point.x, point.y + 14, "center", "#8fa3bf", 9);
    }
  }

  const t = Math.max(0, Math.min(1, index / Math.max(1, frames - 1)));
  const segment = Math.min(points.length - 2, Math.floor(t * (points.length - 1)));
  const local = t * (points.length - 1) - segment;
  const a = points[segment];
  const b = points[segment + 1];
  const px = a.x + (b.x - a.x) * local;
  const py = a.y + (b.y - a.y) * local;
  const angle = Math.atan2(b.y - a.y, b.x - a.x);
  ctx.save();
  ctx.translate(px, py);
  ctx.rotate(angle);
  ctx.fillStyle = "#e2ecf9";
  ctx.beginPath();
  ctx.moveTo(8, 0);
  ctx.lineTo(-5, 4.5);
  ctx.lineTo(-5, -4.5);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
  label(ctx, "走廊航迹 0–28km", m.l + 4, m.t + 8, "left", "rgba(226,236,249,.8)", 10);
}

export function drawSpatial(canvas, { azimuths, gates, values, height = 240, title = "" }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const m = { l: 46, r: 12, t: 14, b: 24 };
  const pw = Math.max(10, w - m.l - m.r);
  const ph = Math.max(10, h - m.t - m.b);
  const rows = values.length;
  const cols = rows ? values[0].length : 0;
  if (!rows || !cols) {
    drawEmpty(canvas, "无扫描数据", height);
    return;
  }
  const range = finiteRange(values, [0, 10]);
  const off = document.createElement("canvas");
  off.width = pw;
  off.height = ph;
  const octx = off.getContext("2d");
  const image = octx.createImageData(pw, ph);
  const data = image.data;
  for (let y = 0; y < ph; y += 1) {
    const ai = Math.min(rows - 1, Math.max(0, Math.round((1 - y / (ph - 1)) * (rows - 1))));
    for (let x = 0; x < pw; x += 1) {
      const gi = Math.min(cols - 1, Math.max(0, Math.round((x / (pw - 1)) * (cols - 1))));
      const value = values[ai][gi];
      const offset = (y * pw + x) * 4;
      if (!isValid(value)) {
        data[offset + 3] = 0;
        continue;
      }
      const color = sample(WIND_STOPS, (value - range[0]) / (range[1] - range[0] || 1));
      data[offset] = color[0];
      data[offset + 1] = color[1];
      data[offset + 2] = color[2];
      data[offset + 3] = 240;
    }
  }
  octx.putImageData(image, 0, 0);
  ctx.fillStyle = "#0d1524";
  ctx.fillRect(m.l, m.t, pw, ph);
  ctx.drawImage(off, m.l, m.t, pw, ph);
  drawFrame(ctx, m, pw, ph);

  for (let i = 0; i < 4; i += 1) {
    const azimuth = (i / 4) * 360;
    const y = m.t + ph - (i / 4) * ph;
    label(ctx, `${Math.round(azimuth)}°`, m.l - 5, y, "right");
  }
  for (let i = 0; i <= 3; i += 1) {
    const gate = gates[0] + (gates[gates.length - 1] - gates[0]) * (i / 3);
    label(ctx, `${(gate / 1000).toFixed(0)}km`, m.l + (i / 3) * pw, h - 9, "center");
  }
  if (title) label(ctx, title, m.l + 4, m.t + 8, "left", "rgba(226,236,249,.8)", 10);
}

export function drawProfile(canvas, { heights, values, height = 300, title = "风廓线" }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  const m = { l: 56, r: 16, t: 16, b: 26 };
  const pw = Math.max(20, w - m.l - m.r);
  const ph = Math.max(20, h - m.t - m.b);
  if (!values || !values.length) {
    drawEmpty(canvas, "无数据", height);
    return;
  }
  let max = 0;
  const points = [];
  values.forEach((value, index) => {
    if (!isValid(value)) return;
    max = Math.max(max, value);
    points.push({ value, height: heights[index] });
  });
  max = Math.max(1, Math.ceil(max / 5) * 5);
  const hMin = heights[0];
  const hMax = heights[heights.length - 1];
  const xFor = (v) => m.l + (v / max) * pw;
  const yFor = (hg) => m.t + ph - ((hg - hMin) / (hMax - hMin || 1)) * ph;

  ctx.strokeStyle = "rgba(34,49,77,.9)";
  ctx.strokeRect(m.l, m.t, pw, ph);
  for (let i = 0; i <= 3; i += 1) {
    const v = (max * i) / 3;
    label(ctx, v.toFixed(0), m.l + (i / 3) * pw, h - 10, "center");
    const hg = hMin + ((hMax - hMin) * i) / 3;
    label(ctx, `${Math.round(hg)}`, m.l - 6, m.t + ph - (i / 3) * ph, "right");
  }
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  points.forEach((point, index) => {
    const x = xFor(point.value);
    const y = yFor(point.height);
    if (index === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.fillStyle = "rgba(56,189,248,.5)";
  for (const point of points) {
    ctx.beginPath();
    ctx.arc(xFor(point.value), yFor(point.height), 1.2, 0, Math.PI * 2);
    ctx.fill();
  }
  label(ctx, "m/s", m.l + pw - 4, m.t + 8, "right", "rgba(226,236,249,.7)", 9);
  if (title) label(ctx, title, m.l + 4, m.t + 8, "left", "rgba(226,236,249,.8)", 10);
}
