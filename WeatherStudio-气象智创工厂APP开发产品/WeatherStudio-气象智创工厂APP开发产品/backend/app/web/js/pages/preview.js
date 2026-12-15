import * as api from "../api.js";
import { state } from "../store.js";
import { el, toast } from "../ui.js";
import {
  buildRiskSeries, buildShearGrid, drawDualLine, drawEmpty, drawPolar,
  drawProfile, drawRisk, drawShearMatrix, drawSpatial, drawTimeHeight, isValid, maxValid,
} from "../charts/core.js";

function nearest(values, target) {
  let best = 0;
  let diff = Infinity;
  values.forEach((value, index) => {
    if (Math.abs(value - target) < diff) {
      diff = Math.abs(value - target);
      best = index;
    }
  });
  return best;
}

export default {
  title: "应用预览",
  async mount(root, ctx) {
    const page = el("div", { class: "page" });
    root.appendChild(page);

    const ui = {
      apps: [],
      app: null,
      payload: null,
      scanPayload: null,
      dataset: null,
      idx: 0,
      shear: null,
      risk: null,
      el: {},
      charts: [],
    };

    try {
      ui.apps = ((await api.get("/api/apps")).items || []).map(normalizeApp);
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载应用失败：" + err.message }));
      return () => {};
    }

    const wanted = ctx && ctx.params && ctx.params.app;
    ui.app = ui.apps.find((item) => item.id === wanted) || ui.apps[0] || null;
    const datasets = (await api.get("/api/datasets")).items || [];
    const scans = datasets.filter((item) => item.kind === "scan");

    async function loadApp(app) {
      ui.app = app;
      ui.dataset = null;
      ui.payload = null;
      if (!app || app.kind === "studio") return;
      const datasetId = app.dataset_id || state.bootstrap?.current_dataset?.id;
      const dataset = datasets.find((item) => item.id === datasetId)
        || datasets.find((item) => item.id === state.bootstrap?.current_dataset?.id)
        || datasets.find((item) => item.kind === "dbs");
      if (!dataset) return;
      ui.dataset = dataset;
      ui.payload = await api.get(`/api/datasets/${dataset.id}/bundle`);
      ui.idx = Math.max(0, (ui.payload.times || []).length - 1);
      ui.shear = buildShearGrid(ui.payload.metrics.wind || [], ui.payload.heights || []);
      ui.risk = buildRiskSeries(ui.payload.metrics.wind || [], ui.shear, ui.payload.heights || []);
      ui.scanPayload = null;
      if (scans.length) {
        try {
          ui.scanPayload = await api.get(`/api/datasets/${scans[0].id}/bundle`);
        } catch (err) {
          ui.scanPayload = null;
        }
      }
    }

    if (ui.app) {
      try {
        await loadApp(ui.app);
      } catch (err) {
        page.appendChild(el("div", { class: "page-error", text: "加载应用数据失败：" + err.message }));
        return () => {};
      }
    }

    function shell() {
      page.innerHTML = "";
      ui.el = {};
      page.appendChild(buildHead());
      if (!ui.app) {
        page.appendChild(el("a", { class: "btn", href: "#/studio", text: "去工坊生成第一个应用" }));
        return;
      }
      if (ui.app.kind === "studio") {
        page.appendChild(el("div", { class: "card" }, [
          el("a", { class: "btn primary", href: "#/studio?app=" + encodeURIComponent(ui.app.id), text: "打开已保存的应用" }),
        ]));
        return;
      }
      page.appendChild(buildKpis());
      page.appendChild(buildCharts());
    }

    function buildHead() {
      const select = el("select", { class: "input", style: "max-width:300px" },
        ui.apps.map((app) => option(app.id, app.name, ui.app ? ui.app.id : "")));
      select.addEventListener("change", async () => {
        const next = ui.apps.find((item) => item.id === select.value);
        if (!next) return;
        if (next.kind === "studio") {
          location.hash = "/studio?app=" + encodeURIComponent(next.id);
          return;
        }
        try {
          await loadApp(next);
          shell();
          render();
        } catch (err) {
          toast(err.message, "error");
        }
      });
      const slider = el("input", { type: "range", class: "time-slider",
        min: "0", max: String(Math.max(0, (ui.payload?.times?.length || 1) - 1)),
        value: String(ui.idx) });
      slider.addEventListener("input", () => {
        ui.idx = Number(slider.value);
        render();
      });
      ui.el.slider = slider;
      ui.el.time = el("span", { class: "mono small",
        text: ui.payload?.times?.[ui.idx] || "--" });

      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: ui.app ? ui.app.name : "应用预览" }),
          el("p", { class: "page-desc", text:
            ui.app?.kind === "studio" ? "打开保存的版本可重新计算、查看源码或下载应用。" :
            ui.dataset ? `数据集：${ui.dataset.name} · ${ui.app.components.length} 个组件 · ${ui.app.charts.length} 张图` : "" }),
        ]),
        el("div", { class: "toolbar" }, [
          select,
          el("button", { class: "btn", text: "全屏", onclick: () => {
            if (page.requestFullscreen) page.requestFullscreen().catch(() => toast("全屏不可用", "error"));
          } }),
          el("a", { class: "btn", href: "#/generate", text: "返回生成" }),
        ]),
      ]);
    }

    function buildKpis() {
      const app = ui.app;
      ui.el.thresholds = el("div", { class: "small" });
      return el("div", { class: "card" }, [
        el("div", { class: "toolbar", style: "justify-content:space-between" }, [
          el("div", { class: "small muted", text:
            `场景 ${app.scenario} · 当前时次阈值判读` }),
          el("div", { class: "toolbar" }, [ui.el.slider, ui.el.time]),
        ]),
        ui.el.thresholds,
        el("div", { class: "chips", style: "margin-top:8px" },
          app.components.map((component) => el("span", { class: "chip2", text: component }))),
      ]);
    }

    function buildCharts() {
      const grid = el("div", { class: "preview-grid" });
      ui.charts = [];
      for (const chart of ui.app.charts.slice(0, 6)) {
        const canvas = el("canvas");
        canvas.style.display = "block";
        canvas.style.width = "100%";
        canvas.style.height = chart.type === "barb" || chart.type === "zwind" ? "240px" : "210px";
        const card = el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: chart.title }),
          canvas,
        ]);
        const note = el("div", { class: "small muted" });
        if (["power", "gust", "fusion", "inversion"].includes(chart.type)) {
          canvas.remove();
          card.appendChild(note);
        }
        if (chart.type === "risk") {
          card.appendChild(el("p", { class: "small muted",
            text: "参考指数采用风速 20 m/s 和相邻层梯度 0.05 s⁻¹ 归一化。当前时次的自设阈值判读见页首。" }));
        }
        grid.appendChild(card);
        ui.charts.push({ chart, canvas, note });
      }
      if (!ui.app.charts.length) {
        grid.appendChild(el("div", { class: "empty", text: "这个应用没有配置图表。" }));
      }
      return grid;
    }

    function render() {
      if (!ui.payload) return;
      if (ui.el.time) ui.el.time.textContent = ui.payload.times?.[ui.idx] || "--";
      const heights = ui.payload.heights || [];
      const wind = ui.payload.metrics.wind || [];
      if (ui.el.thresholds) {
        const limits = ui.app.thresholds || { wind: 12, shear: 0.02 };
        const checks = [["wind", "最大风速", "m/s", maxValid(wind[ui.idx])],
          ["shear", "相邻层最大风速梯度", "s⁻¹", maxValid(ui.shear[ui.idx])]];
        ui.el.thresholds.textContent = checks.map(([key, label, unit, peak]) => {
          const op = ui.app.operators?.[key] || "≥";
          const hit = op === ">" ? peak > limits[key] : peak >= limits[key];
          const status = peak === null ? "观测不足" : (hit ? "触发" : "未触发");
          return `${label} ${op} ${limits[key]} ${unit}：${status}`;
        }).join(" · ");
      }
      for (const item of ui.charts) {
        const { chart, canvas, note } = item;
        if (chart.type === "barb") {
          drawTimeHeight(canvas, {
            times: ui.payload.times, heights, values: wind, index: ui.idx, unit: "m/s",
            barbs: { speed: wind, dir: ui.payload.metrics.dir },
          });
        } else if (chart.type === "zwind") {
          drawTimeHeight(canvas, {
            times: ui.payload.times, heights, values: ui.payload.metrics.zwind || [],
            index: ui.idx, unit: "m/s", palette: "diverging", forceRange: [-4, 4],
          });
        } else if (chart.type === "temp") {
          drawDualLine(canvas, {
            times: ui.payload.times,
            seriesA: ui.payload.series.temperature || [],
            seriesB: ui.payload.series.humidity || [],
            index: ui.idx,
          });
        } else if (chart.type === "shear") {
          drawShearMatrix(canvas, { times: ui.payload.times, heights, shear: ui.shear, index: ui.idx });
        } else if (chart.type === "risk") {
          drawRisk(canvas, { times: ui.payload.times, risk: ui.risk, index: ui.idx });
        } else if (chart.type === "profile") {
          drawProfile(canvas, { heights, values: wind[ui.idx] || [] });
        } else if (chart.type === "scan") {
          if (ui.scanPayload) {
            drawPolar(canvas, {
              azimuths: ui.scanPayload.azimuths, gates: ui.scanPayload.gates,
              values: (ui.scanPayload.metrics || {}).wind || [],
            });
          } else {
            drawEmpty(canvas, "没有扫描数据");
          }
        } else if (chart.type === "spatial") {
          if (ui.scanPayload) {
            drawSpatial(canvas, {
              azimuths: ui.scanPayload.azimuths, gates: ui.scanPayload.gates,
              values: (ui.scanPayload.metrics || {}).wind || [],
            });
          } else {
            drawEmpty(canvas, "没有扫描数据");
          }
        } else {
          renderKpiChart(chart, note);
        }
      }
    }

    function renderKpiChart(chart, note) {
      const wind = ui.payload.metrics.wind || [];
      const row = wind[ui.idx] || [];
      const heights = ui.payload.heights || [];
      if (chart.type === "power") {
        const index = nearest(heights, 135);
        const value = row[index];
        note.textContent = isValid(value)
          ? `实际层 ${heights[index]} m 风速 ${value.toFixed(1)} m/s，功率密度估算 ${(0.5 * 1.225 * value ** 3).toFixed(0)} W/m²（目标 135 m）`
          : "参考层缺少有效风速";
      } else if (chart.type === "gust") {
        const std = ((ui.payload.metrics.std || [])[ui.idx] || []);
        const valid = std.filter(isValid);
        note.textContent = valid.length ? `当前帧最大脉动 ${Math.max(...valid).toFixed(2)} m/s` : "本帧无有效脉动数据";
      } else if (chart.type === "fusion") {
        note.textContent = "多源融合：当前以单数据集演示，联网数据可在助手侧查询。";
      } else {
        note.textContent = "该组件在当前数据集上以指标形式展示。";
      }
    }

    shell();
    render();
    return () => {
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    };
  },
};

function normalizeApp(item) {
  if (!item) return null;
  const config = item.config_json || {};
  return { ...config, id: item.id, name: item.name || config.name || "未命名应用" };
}

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}
