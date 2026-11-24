import { fitCanvas, isValid, windColorCss } from "./core.js";

/**
 * 轻量 2.5D 风场：按高度分层做透视投影，旋转视角。
 * 不引入 WebGL/Three.js，低端设备也能降级到普通 Canvas。
 */
export function drawWind3D(canvas, { values, heights, index = 0, height = 320, rotation = 0 }) {
  const { ctx, w, h } = fitCanvas(canvas, height);
  ctx.clearRect(0, 0, w, h);
  if (!values || !values.length || !heights || !heights.length) {
    ctx.fillStyle = "#6f8a92";
    ctx.font = "12px sans-serif";
    ctx.fillText("无风场数据", 16, 24);
    return;
  }
  const rows = values.length;
  const cols = heights.length;
  const rowStep = Math.max(1, Math.ceil(rows / 24));
  const colStep = Math.max(1, Math.ceil(cols / 18));
  const timeIndex = Math.min(rows - 1, Math.max(0, index));
  const cx = w / 2;
  const cy = h / 2 + 36;
  const span = Math.max(1, heights[cols - 1] - heights[0]);
  const maxWind = Math.max(1, ...values[timeIndex].filter((v) => isValid(v)));
  const sin = Math.sin(rotation);
  const cos = Math.cos(rotation);

  const points = [];
  for (let hi = 0; hi < cols; hi += colStep) {
    const z = ((heights[hi] - heights[0]) / span - 0.5) * 210;
    for (let ti = 0; ti < rows; ti += rowStep) {
      const value = (values[ti] || [])[hi];
      if (!isValid(value)) continue;
      const x = ((ti / Math.max(1, rows - 1)) - 0.5) * 520;
      const rx = x * cos - z * sin;
      const rz = x * sin + z * cos;
      const depth = 1 / (1 + (rz + 260) / 900);
      points.push({
        x: cx + rx * depth * 0.9,
        y: cy - (heights[hi] / span) * 200 * depth - rz * 0.08,
        depth,
        value,
      });
    }
  }
  points.sort((a, b) => a.depth - b.depth);
  for (const point of points) {
    const t = Math.min(1, point.value / maxWind);
    ctx.fillStyle = windColorCss(t);
    ctx.globalAlpha = Math.max(0.15, point.depth);
    const size = 1 + 2.4 * point.depth;
    ctx.beginPath();
    ctx.arc(point.x, point.y, size, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#8fb3a8";
  ctx.font = "11px monospace";
  ctx.fillText(`2.5D 风场 · 帧 ${timeIndex + 1}/${rows} · ${Math.round(rotation * 57)}°`, 12, 18);
  ctx.fillStyle = "#5c7294";
  ctx.fillText("拖动旋转 / 自动旋转", 12, 34);
}