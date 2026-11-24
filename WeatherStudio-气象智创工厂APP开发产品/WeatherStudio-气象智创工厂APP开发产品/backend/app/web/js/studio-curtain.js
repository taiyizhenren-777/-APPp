import { el } from "./ui.js";
import { windValue } from "./studio-engine.js";

// Each pixel contains one measured wind. Keep instrument gates and time steps discrete.
// The axes use sample and gate order so irregular source spacings are never interpolated.
const stops = [
  [0, 34, 43, 102], [3, 41, 91, 151], [6, 38, 155, 164],
  [9, 151, 202, 128], [12, 251, 191, 92], [15, 239, 99, 68],
];
function color(speed) {
  if (speed === null) return [32, 44, 54];
  const i = Math.min(stops.length - 2, Math.floor(speed / 3));
  const t = Math.min(1, (speed - stops[i][0]) / 3);
  return [1, 2, 3].map(c => Math.round(stops[i][c] * (1 - t) + stops[i + 1][c] * t));
}

export function windCurtain(bundle) {
  const { heights, times } = bundle;
  const figure = el("figure", { class: "wind-curtain" });
  if (!times.length || !heights.length) return figure;
  const gates = heights.map((height, index) => ({ height: Number(height), index })).sort((a, b) => a.height - b.height);
  const lower = gates.filter(gate => gate.height <= 1500);
  const controls = el("div", { class: "curtain-controls", role: "group", "aria-label": "剖面显示高度" });
  const content = el("div");
  function display(layers) {
    for (const button of controls.children) button.setAttribute("aria-pressed", String(button.value === (layers === lower ? "low" : "all")));
    content.replaceChildren(curtainPlot(bundle, layers));
  }
  const canFocus = lower.length >= 2 && lower.length < gates.length;
  if (canFocus) {
    controls.append(el("button", { type: "button", value: "low", text: "低层 ≤1.5 km", onclick: () => display(lower) }),
      el("button", { type: "button", value: "all", text: "全部高度", onclick: () => display(gates) }));
  }
  figure.append(el("figcaption", {}, [el("strong", { text: "水平风速剖面" }), controls]), content);
  display(canFocus ? lower : gates);
  return figure;
}

function curtainPlot(bundle, gates) {
  const { times, metrics } = bundle;
  const plot = el("div");
  const canvas = el("canvas", { tabindex: "0", role: "img",
    "aria-label": "逐层水平风速剖面。左右键切换采样时次，上下键切换高度层。" });
  canvas.width = times.length;
  canvas.height = gates.length;
  const context = canvas.getContext("2d");
  const pixels = context.createImageData(canvas.width, canvas.height);
  function read(t, z) {
    return windValue(metrics.wind[t]?.[gates[z].index]);
  }
  for (let z = 0; z < gates.length; z++) {
    for (let t = 0; t < times.length; t++) {
      const offset = 4 * ((gates.length - z - 1) * times.length + t);
      pixels.data.set([...color(read(t, z)), 255], offset);
    }
  }
  context.putImageData(pixels, 0, 0);
  const readout = el("output", { class: "curtain-readout" });
  const cursor = el("i", { class: "curtain-cursor", "aria-hidden": "true" });
  const clock = t => String(times[t]).match(/(?:^|[ T])(\d\d:\d\d)/)?.[1] || String(times[t]);
  let time = Math.floor(times.length / 2), gate = 0;
  function mark(t, z) {
    time = Math.max(0, Math.min(times.length - 1, t));
    gate = Math.max(0, Math.min(gates.length - 1, z));
    const wind = read(time, gate);
    readout.textContent = clock(time) + "  /  " + gates[gate].height + " m  /  " + (wind === null ? "缺测" : wind + " m/s");
    cursor.style.left = (100 * (time + 0.5) / times.length) + "%";
    cursor.style.top = (100 * (gates.length - gate - 0.5) / gates.length) + "%";
  }
  function pick(event) {
    const rect = canvas.getBoundingClientRect();
    mark(Math.floor((event.clientX - rect.left) / rect.width * times.length),
      gates.length - 1 - Math.floor((event.clientY - rect.top) / rect.height * gates.length));
  }
  canvas.addEventListener("pointerdown", pick);
  canvas.addEventListener("pointermove", e => { if (e.pointerType === "mouse") pick(e); });
  canvas.addEventListener("keydown", e => {
    const delta = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowDown: [0, -1], ArrowUp: [0, 1] }[e.key];
    if (delta) { e.preventDefault(); mark(time + delta[0], gate + delta[1]); }
  });
  mark(time, gate);
  const labels = values => values.map(text => el("span", { text }));
  plot.append(el("div", { class: "curtain-body" }, [
      el("div", { class: "curtain-y" }, labels([gates.at(-1).height + " m", gates[Math.floor(gates.length / 2)].height + " m", gates[0].height + " m"])),
      el("div", { class: "curtain-field" }, [canvas, cursor]),
    ]),
    el("div", { class: "curtain-x" }, labels([clock(0), clock(Math.floor(times.length / 2)), clock(times.length - 1)])),
    el("div", { class: "curtain-legend" }, [readout, el("span", { text: "0" }), el("i", { class: "curtain-scale" }),
      el("span", { text: "≥15 m/s" }), el("i", { class: "curtain-gap" }), el("span", { text: "缺测" })]));
  return plot;
}
