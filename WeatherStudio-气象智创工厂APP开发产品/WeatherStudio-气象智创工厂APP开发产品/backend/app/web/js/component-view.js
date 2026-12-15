import * as api from "./api.js";
import { el, toast } from "./ui.js";
import { METRIC, trialName } from "./component-catalog.js";
import { drawDualLine, drawPolar, drawProfile, drawTimeHeight, isValid } from "./charts/core.js";
import { analyze } from "./studio-engine.js";
import { replayObservations } from "./studio-replay.js";

const CHARTS = new Set(["wind-profile-chart", "barb-thi-chart", "ppi-scan-chart",
  "temp-humidity-dual-line", "vertical-wind-thi"]);

export function trialDialog(title) {
  const dialog = el("dialog", { class: "registry-dialog", "aria-label": title });
  const close = el("button", { class: "btn sm", text: "关闭", onclick: () => dialog.close() });
  dialog.append(el("header", {}, [el("h3", { text: title }), close]));
  dialog.onclose = () => dialog.remove();
  return dialog;
}

// A node receives only the height window passed by the preceding QC nodes.
function chartDialog(item, data, name) {
  const type = item.component;
  const dialog = trialDialog(trialName(type));
  const canvas = el("canvas", { role: "img", "aria-label": trialName(type) });
  const time = el("output");
  const text = el("p", { class: "trial-source", text: name });
  const { times = [], metrics, series = {} } = data;
  const [lo, hi] = item.height_range_m;
  const from = data.heights?.indexOf(lo), to = data.heights?.indexOf(hi);
  const heights = data.heights?.slice(from, to + 1);
  const trim = values => values?.map(row => row.slice(from, to + 1));
  const wind = type === "ppi-scan-chart" ? metrics.wind : trim(metrics?.wind);
  const dir = type === "barb-thi-chart" ? trim(metrics.dir) : null;
  const vertical = type === "vertical-wind-thi" ? trim(metrics.zwind) : null;
  const slider = el("input", { type: "range", min: 0, max: Math.max(times.length - 1, 0),
    "aria-label": "图表时次", value: 0, oninput: render });
  const info = el("p", { class: "registry-scope" });
  const frame = el("div", { class: "trial-canvas" }, [canvas]);
  dialog.append(text, frame, info);
  if (times.length && type !== "ppi-scan-chart") dialog.append(el("div", { class: "trial-time" }, [time, slider]));
  document.body.append(dialog);
  dialog.showModal();

  function render() {
    const index = slider.valueAsNumber || 0;
    time.textContent = times[index] || "";
    const height = Math.max(200, Math.min(355, window.innerHeight * .43));
    if (type === "ppi-scan-chart") {
      drawPolar(canvas, { azimuths: data.azimuths, gates: data.gates, values: wind, height });
      info.textContent = `径向风 m/s　·　${data.azimuths.length} 个方位 × ${data.gates.length} 个距离门`;
    } else if (type === "temp-humidity-dual-line") {
      const fmt = v => isValid(v) ? v.toFixed(1) : "—";
      drawDualLine(canvas, { times, seriesA: series.temperature, seriesB: series.humidity, index, height });
      info.textContent = `气温 ${fmt(series.temperature[index])} °C　·　相对湿度 ${fmt(series.humidity[index])} %`;
    } else if (type === "wind-profile-chart") {
      const row = wind[index];
      drawProfile(canvas, { heights, values: row, height, title: "高度 m" });
      const valid = row.filter(isValid);
      let peak = -Infinity;
      for (const v of valid) peak = Math.max(peak, v);
      info.textContent = `有效 ${valid.length}/${heights.length} 层` + (valid.length
        ? `　·　最大风速 ${peak.toFixed(2)} m/s，位于 ${heights[row.indexOf(peak)]} m` : "");
    } else {
      const barbs = dir?.length ? { speed: wind, dir } : null;
      drawTimeHeight(canvas, { times, heights, values: vertical || wind, index, height, barbs,
        palette: vertical ? "diverging" : "wind", forceRange: vertical ? [-4, 4] : null, unit: "m/s" });
      info.textContent = `${lo}–${hi} m　·　` + (vertical ? "垂直风速，色标 −4 至 4 m/s"
        : barbs ? "水平风速与风向，空白处缺测" : "水平风速，当前输入未提供风向");
    }
  }
  const observer = new ResizeObserver(render);
  observer.observe(frame);
  dialog.addEventListener("close", () => observer.disconnect());
  render();
  return dialog;
}

function replayMetric(spec, item, data, name) {
  const r = analyze(data, spec);
  const summary = item.result;
  // Re-run the portable module's engine and verify that the displayed trace explains this exact output.
  if (r.validCount !== summary.valid || r.hitCount !== (summary.hits ?? 0) ||
      r.events.length !== summary.spans.length || r.events.some((event, i) =>
        event.startIndex !== summary.spans[i][0] || event.endIndex !== summary.spans[i][1])) {
    throw Error("观测回放与节点结果不一致，请重跑并核对数据。");
  }
  return replayObservations({ spec, result: r, name, onSelect: () => {} });
}

// Shared by the catalogue and the workflow. Load the full observation matrix only on demand.
export function viewButton(item, node, run) {
  const metric = item.component === METRIC;
  if (!(metric ? item.result.eligible : CHARTS.has(item.component) && item.result.points)) return null;
  const button = el("button", { type: "button", class: "btn sm trial-view", text: metric ? "观测回放" : "查看图表" });
  button.onclick = async () => {
    button.disabled = true;
    try {
      const data = await api.get(`/api/datasets/${encodeURIComponent(run.dataset_id)}/bundle`);
      if (!button.isConnected) return;
      const panel = metric ? replayMetric(node.params.spec, item, data, run.dataset_name)
        : chartDialog(item, data, run.dataset_name);
      const close = () => panel.close();
      window.addEventListener("hashchange", close, { once: true });
      panel.addEventListener("close", () => window.removeEventListener("hashchange", close));
    } catch (error) {
      if (!button.isConnected) return;
      const log = button.closest(".registry-dialog")?.querySelector("[role=status]");
      if (log) log.textContent = error.message;
      else toast(error.message, "error");
    } finally {
      button.disabled = false;
    }
  };
  return button;
}
