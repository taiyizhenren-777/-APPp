export const WIND_UNITS = [
  { id: "ms", label: "米/秒 (m/s)", factor: 1, suffix: "m/s", digits: 1 },
  { id: "kmh", label: "公里/小时 (km/h)", factor: 3.6, suffix: "km/h", digits: 1 },
  { id: "knots", label: "节 (kn)", factor: 1.943844, suffix: "kn", digits: 1 },
];

export const THEMES = [
  { id: "dark", label: "雷达绿（默认）" },
  { id: "blue", label: "深海蓝" },
  { id: "amber", label: "琥珀" },
];

let unitId = "ms";

export function setUnit(value) {
  unitId = WIND_UNITS.some((item) => item.id === value) ? value : "ms";
  document.documentElement.dataset.unit = unitId;
}

export function currentUnit() {
  return WIND_UNITS.find((item) => item.id === unitId) || WIND_UNITS[0];
}

export function formatWind(value, digits) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  const unit = currentUnit();
  const number = Number(value) * unit.factor;
  return `${number.toFixed(digits == null ? unit.digits : digits)} ${unit.suffix}`;
}

export function formatTemp(value) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  return `${Number(value).toFixed(1)} °C`;
}

export function applyTheme(theme) {
  const known = THEMES.some((item) => item.id === theme) ? theme : "dark";
  document.documentElement.dataset.theme = known;
}

export function animateNumber(node, to, { digits = 1, suffix = "", duration = 600 } = {}) {
  if (!node || !Number.isFinite(Number(to))) {
    if (node) node.textContent = "—";
    return;
  }
  const from = Number(node.dataset.value || 0);
  const target = Number(to);
  const start = performance.now();
  node.dataset.value = String(target);
  const frame = (now) => {
    const progress = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - progress, 3);
    const value = from + (target - from) * eased;
    node.textContent = `${value.toFixed(digits)}${suffix}`;
    if (progress < 1) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}