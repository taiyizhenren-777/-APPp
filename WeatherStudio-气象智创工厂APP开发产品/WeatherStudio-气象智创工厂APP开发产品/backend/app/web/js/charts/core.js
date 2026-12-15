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
  const ticks = Math.min(4, heights.length - 1);
  for (let i = 0; i <= ticks; i += 1) {
    const layer = ticks ? Math.round(i / ticks * (heights.length - 1)) : 0;
    const position = ticks ? layer / (heights.length - 1) : .5;
    label(ctx, String(heights[layer]), m.l - 6, m.t + ph - position * ph, "right");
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

  if (Number.isFinite(highlightHeight) && heights.length > 1 && heights.includes(highlightHeight)) {
    const layer = heights.indexOf(highlightHeight);
    const y = m.t + ph - layer * ph / (heights.length - 1);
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
    const value = values[tIndex][hIndex];
    const reading = isValid(value) ? value.toFixed(unit === "s⁻¹" ? 5 : 2) + " " + unit : "缺测";
    const angle = barbs?.dir?.[tIndex]?.[hIndex];
    const bearing = isValid(angle) && angle >= 0 && angle <= 360 ? `  ${angle.toFixed(1)}°` : "";
    const text = `${pw < 280 ? time.slice(-5) : time}  ${heights[hIndex]} m  ${reading}${bearing}`;
    const line = y > m.t + ph / 2 ? m.t + 12 : m.t + ph - 12;
    ctx.fillStyle = "#06162beb";
    ctx.fillRect(m.l, line - 10, pw, 20);
    label(ctx, text, m.l + 5, line, "left", "#d9ffe9", 10);
  };
  canvas.onpointerdown = canvas.onmousemove;
  canvas.onmouseleave = () => ctx.putImageData(base, 0, 0);
}

function drawBarbs(ctx, { x0, y0, pw, ph, times, heights, speed, dir, index }) {
  const rows = speed.length;
  const cols = rows ? speed[0].length : 0;
  if (!rows || !cols) return;
  const stepX = Math.max(15, Math.floor(pw / 30));
  const stepY = Math.max(15, Math.floor(ph / 16));
  ctx.fillStyle = ctx.strokeStyle = "rgba(4,17,37,.88)";
  ctx.lineWidth = 1;
  for (let x = stepX; x < pw - 4; x += stepX) {
    const ti = Math.min(rows - 1, Math.max(0, Math.round((x / (pw - 1)) * (rows - 1))));
    for (let y = stepY; y < ph - 4; y += stepY) {
      const hi = Math.min(cols - 1, Math.max(0, Math.round((1 - y / (ph - 1)) * (cols - 1))));
      const value = speed[ti][hi];
      const angle = dir?.[ti]?.[hi];
      if (!isValid(value) || value < 0 || !isValid(angle) || angle < 0 || angle > 360) continue;
      drawBarbGlyph(ctx, x0 + x, y0 + y, value, angle);
    }
  }
}

// 来向从正北顺时针量。按最接近的 5 节画半羽，长羽 10 节，三角旗 50 节。
// 图例和换算示例见 https://www.weather.gov/hfo/windbarbinfo
export function drawBarbGlyph(ctx, x, y, speed, direction) {
  const ticks = Math.round(speed * 3600 / 1852 / 5);
  if (!ticks) {
    ctx.beginPath();
    ctx.arc(x, y, 2, 0, Math.PI * 2);
    ctx.stroke();
    return;
  }
  const angle = direction * Math.PI / 180;
  const ux = Math.sin(angle), uy = -Math.cos(angle);
  const endX = x + ux * 7, endY = y + uy * 7;
  ctx.beginPath();
  ctx.moveTo(x - ux * 4, y - uy * 4);
  ctx.lineTo(endX, endY);
  ctx.stroke();

  const flags = Math.min(4, Math.floor(ticks / 10));
  const feathers = Math.floor(ticks % 10 / 2);
  const spacing = Math.min(2.2, 10 / (flags * 1.5 + feathers + 1));
  let offset = ticks === 1 ? spacing : 0;
  // 从杆端起依次画旗、长羽和半羽。低于半羽的风速以圆圈表示。
  for (let i = 0; i < flags + feathers + ticks % 2; i++) {
    const bx = endX - ux * offset, by = endY - uy * offset;
    const size = i < flags + feathers ? 4.4 : 2.3;
    ctx.beginPath();
    ctx.moveTo(bx, by);
    ctx.lineTo(bx - uy * size + ux * size * .35, by + ux * size + uy * size * .35);
    if (i < flags) {
      ctx.lineTo(bx - ux * spacing * 1.3, by - uy * spacing * 1.3);
      ctx.closePath();
      ctx.fill();
      offset += spacing * 1.5;
    } else {
      ctx.stroke();
      offset += spacing;
    }
  }
}

export function drawShearMatrix(canvas, { times, heights, shear, index = 0, height = 248, highlightHeight = null }) {
  drawTimeHeight(canvas, {
    times, heights, values: shear, index, height, highlightHeight,
    forceRange: [0, .05], unit: "s⁻¹", title: "相邻层风速梯度 · s⁻¹",
  });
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
    label(ctx, `${Math.round(i * 100 / 3)}%`, m.l + pw + 4, m.t + ph - (i / 3) * ph, "left", "#67e8f9");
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
  label(ctx, isValid(current) ? `当前 ${Math.round(current)}` : "当前证据不足",
    m.l + pw - 6, m.t + 10, "right", "#e2ecf9", 11);
}

// Map a bearing/range to a measured ray and gate. Keep the last sweep at repeated
// bearings, handle the north seam, and leave large unobserved sectors unpainted.
export function scanCoordinates(azimuths, gates) {
  function axis(values, circular) {
    const positions = new Map();
    values.forEach((value, index) => {
      if (Number.isFinite(value)) positions.set(circular ? (value % 360 + 360) % 360 : value, index);
    });
    const coords = [...positions.keys()].sort((a, b) => a - b);
    const gaps = coords.slice(1).map((v, i) => v - coords[i]);
    if (circular && coords.length > 1) gaps.push(360 + coords[0] - coords.at(-1));
    gaps.sort((a, b) => a - b);
    const step = gaps[Math.floor((gaps.length - 1) / 2)] || 1;
    const entries = coords.map(value => ({ value, index: positions.get(value) }));
    if (circular && entries.length) {
      const first = entries[0], last = entries.at(-1);
      entries.unshift({ value: last.value - 360, index: last.index });
      entries.push({ value: first.value + 360, index: first.index });
    }
    function nearest(value) {
      if (!entries.length || !Number.isFinite(value)) return -1;
      if (circular) value = (value % 360 + 360) % 360;
      else if (value < coords[0] || value > coords.at(-1)) return -1;
      let lo = 0, hi = entries.length - 1;
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (entries[mid].value < value) lo = mid + 1;
        else hi = mid;
      }
      const left = entries[lo - 1], right = entries[lo];
      const pick = left && value - left.value <= right.value - value ? left : right;
      return Math.abs(pick.value - value) > step * .8 ? -1 : pick.index;
    }
    return { nearest, min: coords[0], max: coords.at(-1), count: coords.length };
  }
  const rays = axis(azimuths, true), ranges = axis(gates, false);
  return { ray: rays.nearest, gate: ranges.nearest, min: ranges.min, max: ranges.max, bearings: rays.count };
}

const RADIAL = [
  [0, [72, 104, 254]], [.25, [44, 206, 245]], [.5, [15, 40, 62]],
  [.75, [255, 176, 76]], [1, [255, 81, 102]],
];

function scanScale(values, signed) {
  let [min, max] = finiteRange(values);
  if (signed) {
    max = Math.max(Math.abs(min), Math.abs(max));
    min = -max;
  }
  const colors = signed ? RADIAL : WIND_STOPS;
  const lut = Array.from({ length: 512 }, (_, i) => sample(colors, i / 511));
  return { min, max, colors, color: value => lut[Math.round((value - min) * 511 / (max - min))] };
}

function scanLegend(ctx, w, h, scale, unit) {
  const length = Math.min(210, w - 132);
  const gradient = ctx.createLinearGradient((w - length) / 2, 0, (w + length) / 2, 0);
  for (const [t, color] of scale.colors) gradient.addColorStop(t, "rgb(" + color.join(",") + ")");
  ctx.fillStyle = gradient;
  ctx.fillRect((w - length) / 2, h - 15, length, 5);
  label(ctx, scale.min.toFixed(1), (w - length) / 2 - 7, h - 12, "right", "#c5d8ed");
  label(ctx, scale.max.toFixed(1) + " " + unit, (w + length) / 2 + 7, h - 12, "left", "#c5d8ed");
}

export function drawPolar(canvas, { azimuths, gates, values, height = 260, title = "", unit = "m/s", signed = true }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  const coords = scanCoordinates(azimuths, gates);
  canvas.onpointermove = canvas.onpointerdown = canvas.onpointerleave = null;
  if (!values.length || !coords.bearings || !(coords.max > 0)) {
    drawEmpty(canvas, "无扫描数据", height);
    return;
  }
  const top = title ? 36 : 19;
  const cx = w / 2, cy = top + (h - top - 41) / 2;
  const radius = Math.min(w / 2 - 19, cy - top);
  const scale = scanScale(values, signed);
  const size = Math.max(80, Math.round(radius * 2 * Math.min(2, window.devicePixelRatio || 1)));
  const off = document.createElement("canvas");
  off.width = off.height = size;
  const octx = off.getContext("2d");
  const image = octx.createImageData(size, size);
  const data = image.data;
  const ray = (x, y) => coords.ray(Math.atan2(x, -y) * 180 / Math.PI);

  for (let y = 0; y < size; y += 1) {
    const dy = (y + .5) * 2 / size - 1;
    for (let x = 0; x < size; x += 1) {
      const dx = (x + .5) * 2 / size - 1;
      const r = Math.sqrt(dx * dx + dy * dy);
      if (r > 1) continue;
      const gi = gates.length === 1 ? (r > 1 - 3 / radius ? 0 : -1) : coords.gate(r * coords.max);
      if (gi < 0) continue;
      const value = values[ray(dx, dy)]?.[gi];
      if (!isValid(value)) continue;
      const offset = (y * size + x) * 4;
      const color = scale.color(value);
      data[offset] = color[0];
      data[offset + 1] = color[1];
      data[offset + 2] = color[2];
      data[offset + 3] = 255;
    }
  }
  octx.putImageData(image, 0, 0);
  ctx.drawImage(off, cx - radius, cy - radius, radius * 2, radius * 2);
  ctx.strokeStyle = "#b8ecff75";
  ctx.lineWidth = 1;
  ctx.setLineDash([3, 4]);
  ctx.beginPath();
  for (let i = 0; i < 4; i++) {
    const t = i * Math.PI / 4, x = Math.cos(t) * radius, y = Math.sin(t) * radius;
    ctx.moveTo(cx - x, cy - y);
    ctx.lineTo(cx + x, cy + y);
  }
  ctx.stroke();
  ctx.setLineDash([]);
  for (let i = 1; i <= 3; i += 1) {
    ctx.beginPath();
    ctx.arc(cx, cy, radius * i / 3, 0, Math.PI * 2);
    ctx.stroke();
    const km = Number((coords.max * i / 3000).toFixed(2));
    const y = cy - radius * i / 3 + 8;
    ctx.fillStyle = "#051225d9";
    ctx.fillRect(cx + 1, y - 6, 46, 13);
    label(ctx, km + " km", cx + 4, y, "left", "#cff3ff", 9);
  }
  for (const [direction, x, y] of [["N", 0, -1], ["E", 1, 0], ["S", 0, 1], ["W", -1, 0]]) {
    label(ctx, direction, cx + (radius + 10) * x, cy + (radius + 10) * y, "center", "#e2ecf9", 11);
  }
  if (title) label(ctx, title, 8, 11, "left", "#c5d8ed", 11);
  scanLegend(ctx, w, h, scale, unit);

  const base = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const clear = () => ctx.putImageData(base, 0, 0);
  function inspect(event) {
    clear();
    const rect = canvas.getBoundingClientRect();
    const x = (event.clientX - rect.left) * w / rect.width, y = (event.clientY - rect.top) * h / rect.height;
    const bearing = ray(x - cx, y - cy);
    const dist = Math.hypot(x - cx, y - cy);
    const gate = gates.length === 1 && Math.abs(dist - radius) <= 5 ? 0 : coords.gate(dist * coords.max / radius);
    if (bearing < 0 || gate < 0) return;
    const raw = values[bearing]?.[gate];
    const text = `${azimuths[bearing]}°   ${gates[gate]} m   ${isValid(raw) ? raw.toFixed(2) + " " + unit : "缺测"}`;
    ctx.strokeStyle = "#fff";
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.stroke();
    const pos = y > cy ? top : h - 54;
    ctx.fillStyle = "#031222ec";
    ctx.fillRect(cx - 112, pos - 11, 224, 23);
    label(ctx, text, cx, pos, "center", "#e5f9ff", 12);
  }
  canvas.onpointerdown = inspect;
  canvas.onpointermove = inspect;
  canvas.onpointerleave = event => { if (event.pointerType !== "touch") clear(); };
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

export function maxValid(values) {
  let max = null;
  for (const value of values || []) {
    if (isValid(value) && (max === null || value > max)) max = value;
  }
  return max;
}

export function buildRiskSeries(values, shear) {
  return values.map((row, t) => {
    const maxWind = maxValid(row);
    const maxShear = maxValid(shear[t]);
    if (maxWind === null || maxShear === null) return null;
    const windPart = Math.min(1, maxWind / 20) * 55;
    const shearPart = Math.min(1, maxShear / 0.05) * 45;
    return Math.round(windPart + shearPart);
  });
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
  const coords = scanCoordinates(azimuths, gates);
  const scale = scanScale(values, true);
  const off = document.createElement("canvas");
  off.width = pw;
  off.height = ph;
  const octx = off.getContext("2d");
  const image = octx.createImageData(pw, ph);
  const data = image.data;
  for (let y = 0; y < ph; y += 1) {
    const ai = coords.ray((1 - y / (ph - 1)) * 360);
    for (let x = 0; x < pw; x += 1) {
      const gi = coords.gate(coords.min + (x / (pw - 1)) * (coords.max - coords.min));
      const value = values[ai]?.[gi];
      const offset = (y * pw + x) * 4;
      if (!isValid(value)) {
        data[offset + 3] = 0;
        continue;
      }
      const color = scale.color(value);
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
  const ticks = coords.min === coords.max ? 0 : pw < 300 ? 2 : 3;
  for (let i = 0; i <= ticks; i += 1) {
    const t = ticks ? i / ticks : .5;
    const gate = coords.min + (coords.max - coords.min) * t;
    label(ctx, `${Number((gate / 1000).toFixed(2))} km`, m.l + t * pw, h - 9, t === 1 ? "right" : "center");
  }
  if (title) label(ctx, title, m.l + 4, m.t + 8, "left", "rgba(226,236,249,.8)", 10);
}

export function drawProfile(canvas, { heights, values, height = 300, title = "风廓线", direction = false, fit = false }) {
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
    if (!isValid(value) || value < 0 || (direction && value > 360)) return;
    max = Math.max(max, value);
    points.push({ value, height: heights[index], layer: index });
  });
  if (!points.length) {
    drawEmpty(canvas, direction ? "本帧无有效风向观测" : "本帧无有效风速观测", height);
    return;
  }
  max = direction ? 360 : Math.max(1, Math.ceil(max / 5) * 5);
  const hMin = fit ? points[0].height : heights[0];
  const hMax = fit ? points.at(-1).height : heights.at(-1);
  const xFor = (v) => m.l + (v / max) * pw;
  const yFor = (hg) => m.t + ph - (hMax === hMin ? .5 : (hg - hMin) / (hMax - hMin)) * ph;

  ctx.strokeStyle = "rgba(34,49,77,.9)";
  ctx.strokeRect(m.l, m.t, pw, ph);
  const ticks = direction ? 4 : 3;
  for (let i = 0; i <= ticks; i += 1) {
    const v = (max * i) / ticks;
    label(ctx, String(Number(v.toFixed(1))) + (direction ? "°" : ""), xFor(v), h - 10, "center");
    if (hMax === hMin && i) continue;
    const hg = hMin + ((hMax - hMin) * i) / ticks;
    label(ctx, String(Number(hg.toFixed(1))), m.l - 6, yFor(hg), "right");
  }
  ctx.strokeStyle = direction ? "#ffcb77" : "#38bdf8";
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  points.forEach((point, index) => {
    const x = xFor(point.value);
    const y = yFor(point.height);
    const prev = points[index - 1];
    const connected = prev && point.layer === prev.layer + 1 && (!direction || Math.abs(point.value - prev.value) <= 180);
    if (connected) ctx.lineTo(x, y);
    else ctx.moveTo(x, y);
  });
  ctx.stroke();
  ctx.fillStyle = direction ? "#ffcb77" : "#38bdf8";
  for (const point of points) {
    ctx.beginPath();
    ctx.arc(xFor(point.value), yFor(point.height), points.length > 60 ? 1.2 : 2.2, 0, Math.PI * 2);
    ctx.fill();
  }
  if (!direction) label(ctx, "m/s", m.l + pw - 4, m.t + 8, "right", "rgba(226,236,249,.7)", 9);
  if (title) label(ctx, title, m.l + 4, m.t + 8, "left", "rgba(226,236,249,.8)", 10);
}
