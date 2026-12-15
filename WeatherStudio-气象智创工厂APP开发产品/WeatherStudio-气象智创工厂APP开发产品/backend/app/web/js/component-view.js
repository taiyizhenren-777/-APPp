import * as api from "./api.js";
import { el, toast } from "./ui.js";
import { METRIC, trialName } from "./component-catalog.js";
import { drawDualLine, drawPolar, drawProfile, drawSpatial, drawTimeHeight, isValid } from "./charts/core.js";
import { analyze, vectorShearGrid } from "./studio-engine.js";
import { replayObservations } from "./studio-replay.js";

const CHARTS = new Set(["wind-profile-chart", "barb-thi-chart", "ppi-scan-chart",
  "temp-humidity-dual-line", "vertical-wind-thi", "spatial-fusion-gis-chart"]);

export function trialDialog(title) {
  const dialog = el("dialog", { class: "registry-dialog", "aria-label": title });
  const close = el("button", { class: "btn sm", text: "关闭", onclick: () => dialog.close() });
  dialog.append(el("header", {}, [el("h3", { text: title }), close]));
  dialog.onclose = () => dialog.remove();
  return dialog;
}

// A node receives only the height window passed by the preceding QC nodes.
function chartDialog(item, data, name, datasetId) {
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
  const spatial = type === "spatial-fusion-gis-chart";
  const wind = data.kind === "scan" ? metrics.wind : trim(metrics?.wind);
  const shear = spatial && data.kind === "dbs" ? vectorShearGrid(wind, trim(metrics.dir), heights) : null;
  const profile = type === "wind-profile-chart";
  const dir = profile || type === "barb-thi-chart" ? trim(metrics.dir) : null;
  const vertical = type === "vertical-wind-thi" ? trim(metrics.zwind) : null;
  const slider = el("input", { type: "range", min: 0, max: Math.max(times.length - 1, 0),
    "aria-label": "图表时次", value: shear ? times.indexOf(item.result.peak.time) : 0, oninput: render });
  const info = el("p", { class: "registry-scope" });
  // In the catalogue, take the selected time's strongest observed pair into a new,
  // editable request. Keep the user on the page if a workflow is being edited.
  const compose = shear && datasetId ? el("a", { class: "btn sm", hidden: true }) : null;
  const frame = el("div", { class: "trial-canvas" }, [canvas]);
  dialog.append(text);
  const focus = el("input", { type: "checkbox", checked: true, onchange: render });
  const angle = el("input", { type: "checkbox", onchange: render });
  if (profile) dialog.append(el("div", { class: "trial-actions trial-profile" }, [
    el("label", {}, [focus, "聚焦有效层"]),
    dir?.length ? el("label", {}, [angle, "查看风向"]) : null,
  ]));
  dialog.append(frame, info);
  if (times.length && type !== "ppi-scan-chart") dialog.append(el("div", { class: "trial-time" }, [time, slider]));
  if (compose) dialog.append(el("footer", {}, [compose]));
  document.body.append(dialog);
  dialog.showModal();

  function render() {
    const index = slider.valueAsNumber || 0;
    time.textContent = times[index] || "";
    const height = Math.max(200, Math.min(355, window.innerHeight * .43));
    if (type === "ppi-scan-chart") {
      drawPolar(canvas, { azimuths: data.azimuths, gates: data.gates, values: wind, height });
      const unique = new Set(data.azimuths.map(angle => angle % 360)).size;
      info.textContent = `径向风 m/s　·　${data.azimuths.length} 条射线 × ${data.gates.length} 个距离门。点按查看原值。` +
        (unique < data.azimuths.length ? `共 ${unique} 个方位，重复方位取最后一行。` : "");
    } else if (spatial && data.kind === "scan") {
      drawSpatial(canvas, { azimuths: data.azimuths, gates: data.gates, values: wind, height });
      info.textContent = "纵轴为方位角，横轴为距离。冷色为负径向风，暖色为正径向风。";
    } else if (shear) {
      drawTimeHeight(canvas, { times, heights: heights.slice(0, -1), values: shear, index, height,
        forceRange: [0, .05], unit: "s⁻¹" });
      info.textContent = "相邻层矢量风切变 · 纵轴为每对观测的下层高度，色标 0 至 0.05 s⁻¹，超出上限同色。";
      let peak = null;
      shear[index].forEach((value, j) => {
        if (value != null && (!peak || value > peak.value)) peak = { value, j };
      });
      if (compose) compose.hidden = !peak;
      if (peak) {
        const range = `${heights[peak.j]}–${heights[peak.j + 1]}`;
        info.textContent += `此刻最大 ${peak.value.toFixed(5)} s⁻¹（${range} m）。`;
        if (compose) {
          const prompt = `分析 ${range} 米矢量风切变，阈值 0.020 s⁻¹。`;
          compose.href = "#/studio?" + new URLSearchParams({ dataset: datasetId, prompt });
          compose.textContent = `带入 ${range} m 到工坊 ↗`;
        }
      } else info.textContent += "此刻没有可配对的观测。";
    } else if (type === "temp-humidity-dual-line") {
      const fmt = v => isValid(v) ? v.toFixed(1) : "—";
      drawDualLine(canvas, { times, seriesA: series.temperature, seriesB: series.humidity, index, height });
      info.textContent = `气温 ${fmt(series.temperature[index])} °C　·　相对湿度 ${fmt(series.humidity[index])} %`;
    } else if (profile) {
      const direction = angle.checked;
      const row = direction ? dir[index] : wind[index];
      drawProfile(canvas, { heights, values: row, height, title: "高度 m", direction, fit: focus.checked });
      const valid = row.filter(v => isValid(v) && v >= 0 && (!direction || v <= 360));
      info.textContent = `有效 ${valid.length}/${heights.length} 层`;
      if (direction) info.textContent += "　·　风向从正北顺时针量，跨越 0° 时断线。";
      else if (valid.length) {
        const peak = valid.reduce((a, b) => Math.max(a, b));
        info.textContent += `　·　最大风速 ${peak.toFixed(2)} m/s，位于 ${heights[row.indexOf(peak)]} m`;
      }
    } else {
      const barbs = dir?.length ? { speed: wind, dir } : null;
      drawTimeHeight(canvas, { times, heights, values: vertical || wind, index, height, barbs,
        palette: vertical ? "diverging" : "wind", forceRange: vertical ? [-4, 4] : null, unit: "m/s" });
      info.textContent = `${lo}–${hi} m　·　` + (vertical ? "垂直风速，色标 −4 至 4 m/s"
        : barbs ? "羽尾指向来风。半羽 5 节，长羽 10 节，三角旗 50 节。点按查看 m/s 和角度。" : "水平风速，当前输入未提供风向");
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
        : chartDialog(item, data, run.dataset_name, button.closest(".registry-dialog") && run.dataset_id);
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
