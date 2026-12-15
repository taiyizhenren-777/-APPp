import * as api from "../api.js";
import { state } from "../store.js";
import { el, toast } from "../ui.js";
import { drawWind3D } from "../charts/wind3d.js";
import { formatWind } from "../prefs.js";
import { focusAssistant } from "../assistant.js";
import {
  isValid, maxValid, buildRiskSeries, buildShearGrid, drawDualLine, drawEmpty, drawPolar,
  drawRisk, drawShearMatrix, drawTimeHeight, shearAtRow,
} from "../charts/core.js";

const SCENARIOS = {
  lowalt: { label: "低空飞行", icon: "🚁" },
  port: { label: "港口作业", icon: "⚓" },
  windpower: { label: "风电功率", icon: "⚡" },
  public: { label: "公共服务", icon: "🏙️" },
};

function fmt(value, digits = 1) {
  if (!isValid(value)) return "--";
  return Number(value).toFixed(digits);
}

function nearestIndex(values, target) {
  if (!values.length) return 0;
  let best = 0;
  let bestDiff = Infinity;
  values.forEach((value, index) => {
    const diff = Math.abs(value - target);
    if (diff < bestDiff) {
      bestDiff = diff;
      best = index;
    }
  });
  return best;
}

export default {
  title: "驾驶舱",
  async mount(root, ctx) {
    const page = el("div", { class: "page cockpit" });
    root.appendChild(page);

    const ui = {
      dataset: null,
      payload: null,
      idx: 0,
      heightIdx: 0,
      playing: false,
      timer: null,
      scenario: (ctx && ctx.params && ctx.params.scenario) || "lowalt",
      shear: null,
      risk: null,
      scans: [],
      scan: null,
      scanPayload: null,
      scanMetric: "wind",
      resizeTimer: null,
    };

    let datasets = [];
    try {
      const list = await api.get("/api/datasets");
      datasets = list.items || [];
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载数据集失败：" + err.message }));
      return () => {};
    }

    const dbsList = datasets.filter((item) => item.kind === "dbs");
    ui.scans = datasets.filter((item) => item.kind === "scan");
    if (!dbsList.length) {
      page.appendChild(el("div", { class: "page-error", text: "还没有垂直廓线数据，请先到数据管理导入或恢复内置数据。" }));
      return () => {};
    }
    const requested = ctx?.params?.dataset;
    const currentId = requested || state.bootstrap?.current_dataset?.id;
    const initial = dbsList.find((item) => item.id === currentId) || (!requested && dbsList[0]);
    if (!initial) {
      page.appendChild(el("div", { class: "page-error", text: "引用的数据集已不可用，请从数据管理重新选择。" }));
      return () => {};
    }

    async function loadDataset(item) {
      const payload = await api.get(`/api/datasets/${item.id}/bundle`);
      ui.dataset = item;
      ui.payload = payload;
      ui.idx = 0;
      ui.heightIdx = nearestIndex(payload.heights || [], 127);
      if (payload.metrics && payload.metrics.wind) {
        ui.shear = buildShearGrid(payload.metrics.wind, payload.heights || []);
        ui.risk = buildRiskSeries(payload.metrics.wind, ui.shear, payload.heights || []);
      } else {
        ui.shear = [];
        ui.risk = [];
      }
    }

    async function loadScan(item) {
      ui.scan = item;
      ui.scanPayload = item ? await api.get(`/api/datasets/${item.id}/bundle`) : null;
    }

    try {
      await loadDataset(initial);
      if (requested) {
        const frame = Number(ctx.params.frame);
        const layer = ui.payload.heights.indexOf(Number(ctx.params.height));
        if (!Number.isInteger(frame) || frame < 0 || frame >= ui.payload.times.length || layer < 0) {
          throw new Error("引用的时次或高度已不可用");
        }
        ui.idx = frame;
        ui.heightIdx = layer;
      }
      if (ui.scans.length) await loadScan(ui.scans[0]);
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载数据失败：" + err.message }));
      return () => {};
    }

    function shell() {
      page.innerHTML = "";
      ui.el = {};
      page.appendChild(buildHead());
      page.appendChild(buildKpis());
      page.appendChild(buildControls());
      page.appendChild(buildCharts());
      page.appendChild(buildCompareCard());
      page.appendChild(buildScanCard());
      page.appendChild(buildSourceNote());
      if (ui.timer && ui.el.play) ui.el.play.textContent = "⏸ 暂停";
    }

    function buildHead() {
      const select = el("select", { class: "input", style: "max-width:420px" },
        dbsList.map((item) => option(item.id, item.name, ui.dataset.id)));
      select.addEventListener("change", async () => {
        const item = dbsList.find((entry) => entry.id === select.value);
        if (!item) return;
        try {
          select.disabled = true;
          await loadDataset(item);
          await api.post(`/api/datasets/${item.id}/current`);
          if (state.bootstrap) state.bootstrap.current_dataset = item;
          const chip = document.getElementById("btnCurrentDataset");
          if (chip) chip.textContent = item.name;
          shell();
          render();
          toast("已切换数据集", "ok");
        } catch (err) {
          toast(err.message, "error");
        } finally {
          select.disabled = false;
        }
      });
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "驾驶舱" }),
          el("p", { class: "page-desc", text: "时间回放、多图联动；虚线是当前时刻，横向虚线是当前监测高度。" }),
        ]),
        el("div", { class: "toolbar" }, [
          select,
          el("button", {
            class: "btn", text: "导入城市预报",
            onclick: async () => {
              try {
                const city = state.bootstrap?.settings?.home_city || "青岛";
                const result = await api.post("/api/datasets/import-city", { city });
                toast(`已拉取 ${result.dataset.name}（${result.hours} 小时）`, "ok", 4000);
                setTimeout(() => location.reload(), 800);
              } catch (err) {
                toast(err.message, "error", 5000);
              }
            },
          }),
          el("button", { class: "btn", text: "问这一帧", onclick: focusAssistant }),
          el("a", { class: "btn", href: "#/datasets", text: "数据管理" }),
        ]),
      ]);
    }

    function buildKpis() {
      return el("div", { class: "kpi-grid" }, [
        kpi("① 综合气象状态", "weather"),
        kpi("② 选定高度风速 / 风向", "wind"),
        kpi("③ 风速垂直梯度", "shear"),
        kpi("④ 经验风况指数", "risk"),
        kpi("🤖 场景建议", "advice"),
      ]);
    }

    function kpi(label, key) {
      const value = el("div", { class: "kpi-value", text: "--" });
      const sub = el("div", { class: "kpi-sub", text: "" });
      ui.el["kpi_" + key] = { value, sub };
      return el("div", { class: "card kpi" }, [
        el("div", { class: "kpi-label", text: label }),
        value,
        sub,
      ]);
    }

    function buildControls() {
      const bar = el("div", { class: "card control-bar" });

      const scen = el("div", { class: "scenario-btns" },
        Object.entries(SCENARIOS).map(([key, config]) =>
          el("button", {
            class: `btn sm ${ui.scenario === key ? "primary" : ""}`,
            text: `${config.icon} ${config.label}`,
            onclick: () => {
              ui.scenario = key;
              shell();
              render();
            },
          })));

      const heightSelect = el("select", { class: "input", style: "max-width:150px" },
        ui.payload.heights.map((height, index) => option(String(index), `${height} m`, ui.heightIdx)));
      heightSelect.addEventListener("change", () => {
        ui.heightIdx = Number(heightSelect.value);
        renderFrame();
      });

      const slider = el("input", {
        type: "range", min: "0", max: String(Math.max(0, ui.payload.times.length - 1)),
        value: String(ui.idx), class: "time-slider",
      });
      ui.el.slider = slider;
      slider.addEventListener("input", () => {
        ui.idx = Number(slider.value);
        renderFrame();
      });

      const playBtn = el("button", { class: "btn primary", text: "▶ 回放" });
      ui.el.play = playBtn;
      playBtn.addEventListener("click", togglePlay);

      const speedSelect = el("select", { class: "input", style: "max-width:90px" }, [
        option("320", "1x", "320"), option("160", "2x", "320"), option("80", "4x", "320"),
      ]);
      speedSelect.addEventListener("change", () => {
        ui.speed = Number(speedSelect.value);
        if (ui.timer) {
          clearInterval(ui.timer);
          ui.timer = null;
          togglePlay();
        }
      });
      const prevBtn = el("button", { class: "btn", text: "‹" });
      const nextBtn = el("button", { class: "btn", text: "›" });
      prevBtn.addEventListener("click", () => stepFrame(-1));
      nextBtn.addEventListener("click", () => stepFrame(1));

      const timeLabel = el("span", { class: "mono small", text: ui.payload.times[ui.idx] || "--" });
      ui.el.time = timeLabel;

      bar.appendChild(scen);
      bar.appendChild(el("div", { class: "control-row" }, [
        el("span", { class: "small muted", text: "监测高度" }),
        heightSelect,
        prevBtn,
        playBtn,
        nextBtn,
        speedSelect,
        slider,
        timeLabel,
      ]));
      bar.appendChild(buildLayerToggles());
      return bar;
    }

    function buildLayerToggles() {
      const wrap = el("div", { class: "control-row", style: "margin-top:6px" });
      const layers = [["barb", "风羽"], ["zwind", "垂直风"], ["temp", "温湿"], ["shear", "切变"], ["risk", "风险"]];
      ui.layers = ui.layers || {};
      for (const [key, label] of layers) {
        const box = el("input", { type: "checkbox", checked: ui.layers[key] !== false });
        box.addEventListener("change", () => {
          ui.layers[key] = box.checked;
          const node = page.querySelector(`[data-layer="${key}"]`);
          if (node) node.classList.toggle("hidden", !box.checked);
        });
        wrap.appendChild(el("label", { class: "small muted", style: "display:flex;gap:4px;align-items:center" }, [box, label]));
      }
      return wrap;
    }

    function buildCompareCard() {
      const others = dbsList.filter((item) => item.id !== ui.dataset.id);
      if (!others.length) return el("div", {});
      const select = el("select", { class: "input", style: "max-width:420px" },
        [option("", "选择要对比的数据集…", "")].concat(
          others.map((item) => option(item.id, item.name, ""))));
      const out = el("div", { class: "small muted", text: "对比两个数据集末帧的廓线最大风速，以及各自最接近 127 m 的实际高度层风速。" });
      select.addEventListener("change", async () => {
        if (!select.value) return;
        out.textContent = "正在加载对比数据…";
        try {
          const payload = await api.get(`/api/datasets/${select.value}/bundle`);
          const left = summarize(ui.payload, 127);
          const right = summarize(payload, 127);
          out.innerHTML = "";
          out.appendChild(el("div", { class: "stat-row" }, [
            stat(`当前 ${left.height} m`, fmt(left.speed)),
            stat(`对比 ${right.height} m`, fmt(right.speed)),
            stat("当前最大", fmt(left.max)),
            stat("对比最大", fmt(right.max)),
          ]));
        } catch (err) {
          out.textContent = "加载失败：" + err.message;
        }
      });
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "数据集对比" }),
        select,
        out,
      ]);
    }

    function summarize(payload, targetHeight) {
      const heights = payload.heights || [];
      const index = nearestIndex(heights, targetHeight);
      const wind = payload.metrics.wind || [];
      const row = wind[wind.length - 1] || [];
      return { height: heights[index], speed: row[index], max: maxValid(row) };
    }

    function buildCharts() {
      const barb = chartCard("风羽时高图（来向，半羽 5 节，长羽 10 节，旗 50 节）", 258, "barb");
      const zwind = chartCard("垂直风速（颜色=W，蓝负红正）", 258, "zwind");
      const temp = chartCard("地面温湿双轴", 196, "temp");
      const shear = chartCard("风速垂直梯度（1/s）", 258, "shear");
      const risk = chartCard("风险指数（0–100）", 196, "risk");
      const wind3d = chartCard("3D 风场（2.5D 透视）", 340, "wind3d");
      ui.el.barb = barb.canvas;
      ui.el.zwind = zwind.canvas;
      ui.el.temp = temp.canvas;
      ui.el.shear = shear.canvas;
      ui.el.risk = risk.canvas;
      ui.el.wind3d = wind3d.canvas;
      return el("div", { class: "charts" }, [
        el("div", { class: "chart-grid two" }, [barb.card, zwind.card]),
        el("div", { class: "chart-grid three" }, [temp.card, shear.card, risk.card]),
        wind3d.card,
      ]);
    }

    function chartCard(title, height, layer) {
      const canvas = el("canvas");
      canvas.style.display = "block";
      canvas.style.width = "100%";
      canvas.style.height = height + "px";
      const focus = el("button", { class: "btn sm", text: "⤢", title: "放大/还原" });
      const tools = el("div", { class: "chart-tools" }, [focus]);
      const card = el("div", { class: "card chart-card", "data-layer": layer || "" }, [
        el("h3", { class: "card-title", text: title }),
        tools,
        canvas,
      ]);
      focus.addEventListener("click", () => card.classList.toggle("chart-focus"));
      return { card, canvas };
    }

    function buildScanCard() {
      const card = el("div", { class: "card" });
      card.appendChild(el("h3", { class: "card-title", text: "PPI 平面扫描（方位 × 距离）" }));
      if (!ui.scans.length) {
        card.appendChild(el("div", { class: "empty", text: "没有扫描数据，可在数据管理导入。" }));
        return card;
      }
      const scanSelect = el("select", { class: "input", style: "max-width:420px" },
        ui.scans.map((item) => option(item.id, item.name, ui.scan ? ui.scan.id : "")));
      const metricSelect = el("select", { class: "input", style: "max-width:150px" }, [
        option("wind", "径向风", ui.scanMetric),
        option("snr", "信噪比", ui.scanMetric),
        option("spectralWidth", "谱宽", ui.scanMetric),
      ]);
      scanSelect.addEventListener("change", async () => {
        const item = ui.scans.find((entry) => entry.id === scanSelect.value);
        if (!item) return;
        try {
          await loadScan(item);
          renderScan();
        } catch (err) {
          toast(err.message, "error");
        }
      });
      metricSelect.addEventListener("change", () => {
        ui.scanMetric = metricSelect.value;
        renderScan();
      });
      card.appendChild(el("div", { class: "toolbar", style: "margin-bottom:8px" }, [scanSelect, metricSelect]));
      const canvas = el("canvas");
      canvas.style.display = "block";
      canvas.style.width = "100%";
      canvas.style.height = "300px";
      ui.el.scan = canvas;
      card.appendChild(canvas);
      return card;
    }

    function buildSourceNote() {
      const item = ui.dataset;
      return el("div", { class: "small muted" , text:
        `数据来源：${item.name} · ${item.rows} 帧 × ${item.cols} 层 · ` +
        `${item.time_start} ~ ${item.time_end} · 缺测 ${(Number(item.missing_rate) * 100).toFixed(1)}%` });
    }

    function togglePlay() {
      if (ui.timer) {
        clearInterval(ui.timer);
        ui.timer = null;
        ui.playing = false;
        if (ui.el.play) ui.el.play.textContent = "▶ 回放";
        return;
      }
      ui.playing = true;
      if (ui.el.play) ui.el.play.textContent = "⏸ 暂停";
      ui.timer = setInterval(() => {
        const max = ui.payload.times.length - 1;
        if (ui.idx >= max) {
          ui.idx = 0;
        } else {
          ui.idx += 1;
        }
        if (ui.el.slider) ui.el.slider.value = String(ui.idx);
        renderFrame();
      }, ui.speed || 320);
    }

    function stepFrame(delta) {
      const max = Math.max(0, (ui.payload.times || []).length - 1);
      ui.idx = Math.max(0, Math.min(max, ui.idx + delta));
      if (ui.el.slider) ui.el.slider.value = String(ui.idx);
      renderFrame();
    }

    function currentWind() {
      const wind = ui.payload.metrics.wind || [];
      return (wind[ui.idx] || [])[ui.heightIdx];
    }

    function updateKpis() {
      const payload = ui.payload;
      const series = payload.series || {};
      const at = (list) => (list && isValid(list[ui.idx]) ? list[ui.idx] : null);
      const temp = at(series.temperature);
      const hum = at(series.humidity);
      const pressure = at(series.pressure);
      setNode(ui.el.kpi_weather.value, temp == null ? "--" : `${fmt(temp)} °C`);
      setNode(ui.el.kpi_weather.sub, `湿度 ${hum == null ? "--" : fmt(hum, 0) + "%"} · 气压 ${pressure == null ? "--" : fmt(pressure, 1) + " hPa"}`);

      const wind = currentWind();
      const dirs = payload.metrics.dir || [];
      const dir = (dirs[ui.idx] || [])[ui.heightIdx];
      const std = ((payload.metrics.std || [])[ui.idx] || [])[ui.heightIdx];
      setNode(ui.el.kpi_wind.value, isValid(wind) ? formatWind(wind) : "--");
      setNode(ui.el.kpi_wind.sub, `风向 ${isValid(dir) ? fmt(dir, 0) + "°" : "--"} · 标准差 ${isValid(std) ? fmt(std) : "--"}`);

      const shearRow = shearAtRow(payload.metrics.wind || [], payload.heights || [], ui.idx);
      const shear = shearRow[ui.heightIdx];
      setNode(ui.el.kpi_shear.value, isValid(shear) ? `${shear.toFixed(4)} 1/s` : "--");
      setNode(ui.el.kpi_shear.sub, `阈值 0.0200 1/s · ${isValid(shear) ? (shear >= 0.02 ? "达到阈值" : "未达阈值") : "相邻层对不足"}`);

      const risk = ui.risk[ui.idx];
      setNode(ui.el.kpi_risk.value, isValid(risk) ? String(risk) : "--");
      if (ui.el.kpi_risk.value) {
        ui.el.kpi_risk.value.style.color = !isValid(risk) ? "#8fa3bf" : risk >= 70 ? "#f87171" : (risk >= 40 ? "#fbbf24" : "#34d399");
      }
      setNode(ui.el.kpi_risk.sub, !isValid(risk) ? "证据不足，无法判定" : risk >= 70 ? "高风险" : (risk >= 40 ? "需关注" : "低风险"));

      const advice = buildAdvice(payload, ui.idx, ui.heightIdx, shear);
      setNode(ui.el.kpi_advice.value, advice.title);
      setNode(ui.el.kpi_advice.sub, advice.detail);
    }

    function buildAdvice(payload, index, heightIndex, shear) {
      const wind = (payload.metrics.wind || [])[index] || [];
      const heights = payload.heights || [];
      const speed = wind[heightIndex];
      const height = heights[heightIndex];
      const windMax = maxValid(wind);
      if (windMax == null) return { title: "风速缺测", detail: "本时次各层均无有效风速。" };
      if (ui.scenario === "port") {
        return windMax >= 15
          ? { title: "值班复核", detail: `廓线最大 ${formatWind(windMax)}，已达 15 m/s 阈值，请核对作业高度。` }
          : { title: "未达风速阈值", detail: `有效观测层最大 ${formatWind(windMax)}，低于 15 m/s。` };
      }
      if (ui.scenario === "windpower") {
        return isValid(speed)
          ? { title: `${height} m · ${Math.round(0.5 * 1.225 * speed ** 3)} W/m²`,
              detail: "按标准空气密度 1.225 kg/m³ 估算所选层风功率密度。" }
          : { title: `${height} m 无有效风速`, detail: "暂无法估算该层功率密度。" };
      }
      if (ui.scenario === "public") {
        return windMax >= 17
          ? { title: "廓线大风提示", detail: `有效层最大 ${formatWind(windMax)}，达到本例 17 m/s 阈值。` }
          : { title: "未达风速阈值", detail: `有效层最大 ${formatWind(windMax)}，低于 17 m/s。` };
      }
      return { title: isValid(speed) ? `${height} m · ${formatWind(speed)}` : `${height} m 缺测`,
        detail: !isValid(shear) ? "相邻高度缺少有效配对，无法判定风速梯度。"
          : shear >= 0.02 ? "所选层与上邻层的风速梯度达到阈值。" : "所选层与上邻层的风速梯度未达阈值。" };
    }

    function renderFrame() {
      const payload = ui.payload;
      if (page.isConnected) state.observation = {
        page: "/cockpit", dataset_id: ui.dataset.id, frame: ui.idx,
        height: payload.heights[ui.heightIdx], time: payload.times[ui.idx],
      };
      setNode(ui.el.time, payload.times[ui.idx] || "--");
      updateKpis();
      drawTimeHeight(ui.el.barb, {
        times: payload.times, heights: payload.heights,
        values: payload.metrics.wind, index: ui.idx, unit: "m/s",
        barbs: { speed: payload.metrics.wind, dir: payload.metrics.dir },
        highlightHeight: payload.heights[ui.heightIdx],
      });
      drawTimeHeight(ui.el.zwind, {
        times: payload.times, heights: payload.heights,
        values: payload.metrics.zwind || [],
        index: ui.idx, unit: "m/s", palette: "diverging", forceRange: [-4, 4],
        highlightHeight: payload.heights[ui.heightIdx],
      });
      drawDualLine(ui.el.temp, {
        times: payload.times,
        seriesA: payload.series.temperature || [],
        seriesB: payload.series.humidity || [],
        index: ui.idx,
      });
      drawShearMatrix(ui.el.shear, {
        times: payload.times, heights: payload.heights, shear: ui.shear, index: ui.idx,
        highlightHeight: payload.heights[ui.heightIdx],
      });
      drawWind3D(ui.el.wind3d, {
        values: payload.metrics.wind || [], heights: payload.heights || [],
        index: ui.idx, rotation: ui.rotation || 0,
      });
      drawRisk(ui.el.risk, {
        times: payload.times, risk: ui.risk, index: ui.idx,
      });
    }

    function renderScan() {
      if (!ui.el.scan || !ui.scanPayload) return;
      drawPolar(ui.el.scan, {
        azimuths: ui.scanPayload.azimuths,
        gates: ui.scanPayload.gates,
        values: (ui.scanPayload.metrics || {})[ui.scanMetric] || [],
        unit: ui.scanMetric === "wind" ? "m/s" : "原值", signed: ui.scanMetric === "wind",
        title: `${ui.scan.name} · 仰角 ${ui.scanPayload.pitch}°`,
      });
    }

    function render() {
      renderFrame();
      renderScan();
    }

    ui.rotation = 0;
    ui.rotating = true;
    ui.wind3dTimer = setInterval(() => {
      if (!ui.rotating || !ui.el.wind3d) return;
      ui.rotation += 0.02;
      drawWind3D(ui.el.wind3d, {
        values: ui.payload.metrics.wind || [], heights: ui.payload.heights || [],
        index: ui.idx, rotation: ui.rotation,
      });
    }, 80);
    if (ui.el && ui.el.wind3d) {
      let dragging = false;
      let lastX = 0;
      ui.el.wind3d.addEventListener("pointerdown", (event) => {
        dragging = true; lastX = event.clientX; ui.rotating = false;
      });
      window.addEventListener("pointerup", () => { dragging = false; });
      ui.el.wind3d.addEventListener("pointermove", (event) => {
        if (!dragging) return;
        ui.rotation += (event.clientX - lastX) * 0.01;
        lastX = event.clientX;
        drawWind3D(ui.el.wind3d, {
          values: ui.payload.metrics.wind || [], heights: ui.payload.heights || [],
          index: ui.idx, rotation: ui.rotation,
        });
      });
    }
    shell();
    render();
    if (ui.el.wind3d) {
      let dragging = false;
      let lastX = 0;
      ui.el.wind3d.addEventListener("pointerdown", (event) => {
        dragging = true; lastX = event.clientX; ui.rotating = false;
      });
      window.addEventListener("pointerup", () => { dragging = false; });
      ui.el.wind3d.addEventListener("pointermove", (event) => {
        if (!dragging) return;
        ui.rotation += (event.clientX - lastX) * 0.01;
        lastX = event.clientX;
        drawWind3D(ui.el.wind3d, {
          values: ui.payload.metrics.wind || [], heights: ui.payload.heights || [],
          index: ui.idx, rotation: ui.rotation,
        });
      });
    }

    const onResize = () => {
      clearTimeout(ui.resizeTimer);
      ui.resizeTimer = setTimeout(render, 180);
    };
    window.addEventListener("resize", onResize);

    return () => {
      if (state.observation?.page === "/cockpit") state.observation = null;
      if (ui.timer) clearInterval(ui.timer);
      clearTimeout(ui.resizeTimer);
      if (ui.wind3dTimer) clearInterval(ui.wind3dTimer);
      window.removeEventListener("resize", onResize);
    };
  },
};

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}

function setNode(node, text) {
  if (node) node.textContent = text;
}
