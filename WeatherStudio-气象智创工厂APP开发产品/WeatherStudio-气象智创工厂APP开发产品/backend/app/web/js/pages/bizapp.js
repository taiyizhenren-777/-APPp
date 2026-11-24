import * as api from "../api.js";
import { state } from "../store.js";
import { el, toast, openModal } from "../ui.js";
import { focusAssistant } from "../assistant.js";
import {
  isValid, maxValid, buildRiskSeries, buildShearGrid, drawLayeredField, drawSpatial, drawTrack, drawEmpty,
} from "../charts/core.js";

const SCENARIOS = {
  lowalt: { label: "低空飞行保障", icon: "🚁", wind: 12, shear: 0.02 },
  port: { label: "港口作业", icon: "⚓", wind: 15, shear: 0.02 },
};

const RULE_GUST = 1.5;

function fmt(value, digits = 1) {
  if (value == null || !Number.isFinite(Number(value))) return "--";
  return Number(value).toFixed(digits);
}

function nearest(values, target) {
  if (!values.length) return 0;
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

function riskColor(risk) {
  if (!isValid(risk)) return "#1e293b";
  if (risk >= 70) return "rgba(248,113,113,.85)";
  if (risk >= 40) return "rgba(251,191,36,.8)";
  return "rgba(52,211,153,.75)";
}

export default {
  title: "业务应用",
  async mount(root, ctx) {
    const page = el("div", { class: "page" });
    root.appendChild(page);

    const ui = {
      payload: null,
      dataset: null,
      scans: [],
      scan: null,
      scanPayload: null,
      idx: 0,
      scenario: Object.hasOwn(SCENARIOS, ctx?.params?.scenario) ? ctx.params.scenario : "lowalt",
      rules: {
        lowalt: { wind: SCENARIOS.lowalt.wind, shear: SCENARIOS.lowalt.shear },
        port: { wind: SCENARIOS.port.wind, shear: SCENARIOS.port.shear },
      },
      timer: null,
      el: {},
      shear: null,
      risk: null,
      advice: "",
    };

    let datasets = [];
    try {
      datasets = (await api.get("/api/datasets")).items || [];
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载数据集失败：" + err.message }));
      return () => {};
    }

    const dbsList = datasets.filter((item) => item.kind === "dbs");
    ui.scans = datasets.filter((item) => item.kind === "scan");
    if (!dbsList.length) {
      page.appendChild(el("div", { class: "page-error", text: "还没有垂直廓线数据，请先到数据管理导入。" }));
      return () => {};
    }

    const requested = ctx?.params?.dataset;
    const currentId = requested || state.bootstrap?.current_dataset?.id;
    const main = dbsList.find((item) => item.id === currentId) || (!requested && dbsList[0]);

    try {
      if (!main) throw new Error("计划引用的数据集已不可用");
      ui.payload = await api.get(`/api/datasets/${main.id}/bundle`);
      ui.dataset = main;
      ui.heightIndex = nearest(ui.payload.heights, 127);
      ui.height = ui.payload.heights[ui.heightIndex];
      ui.shear = buildShearGrid(ui.payload.metrics.wind, ui.payload.heights);
      ui.risk = buildRiskSeries(ui.payload.metrics.wind, ui.shear, ui.payload.heights);
      if (requested) {
        const frame = Number(ctx.params.frame);
        if (!Number.isInteger(frame) || frame < 0 || frame >= ui.payload.times.length) throw new Error("引用的时次已不可用");
        ui.idx = frame;
      }
      if (ui.scans.length) {
        ui.scan = ui.scans[0];
        ui.scanPayload = await api.get(`/api/datasets/${ui.scan.id}/bundle`);
      }
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载数据失败：" + err.message }));
      return () => {};
    }

    function currentRule() {
      return ui.rules[ui.scenario];
    }

    function stats() {
      const payload = ui.payload;
      const index = ui.idx;
      const heights = payload.heights;
      const windRow = (payload.metrics.wind || [])[index] || [];
      const shearRow = (ui.shear || [])[index] || [];
      const stdRow = (payload.metrics.std || [])[index] || [];
      const dirRow = (payload.metrics.dir || [])[index] || [];
      const h127 = ui.heightIndex;
      const h135 = nearest(heights, 135);
      const wind127 = windRow[h127];
      const wind135 = windRow[h135];
      const windMax = maxValid(windRow);
      const shearMax = maxValid(shearRow);
      const stdMax = maxValid(stdRow);
      const dir127 = dirRow[h127];
      const series = payload.series || {};
      const temp = (series.temperature || [])[index];
      const hum = (series.humidity || [])[index];
      const pressure = (series.pressure || [])[index];
      const risk = ui.risk[index];
      const rule = currentRule();

      const alerts = [];
      if (windMax >= rule.wind) {
        alerts.push({ type: "大风", value: windMax, threshold: rule.wind, unit: "m/s" });
      }
      if (shearMax >= rule.shear) {
        alerts.push({ type: "风速垂直梯度", value: shearMax, threshold: rule.shear, unit: "1/s" });
      }
      if (stdMax >= RULE_GUST) {
        alerts.push({ type: "阵风脉动", value: stdMax, threshold: RULE_GUST, unit: "m/s" });
      }
      return {
        index, time: (payload.times || [])[index] || "",
        wind127, wind135, windMax, shearMax, stdMax, dir127,
        temp, hum, pressure, risk, rule, alerts, stdMax,
        validLevels: windRow.filter(isValid).length,
      };
    }

    function shell() {
      page.innerHTML = "";
      ui.el = {};
      page.appendChild(buildHead());
      page.appendChild(buildKpis());
      page.appendChild(buildTop());
      page.appendChild(buildWindowStrip());
      page.appendChild(buildBottom());
      if (ui.timer && ui.el.play) ui.el.play.textContent = "⏸ 暂停";
    }

    function buildHead() {
      const buttons = el("div", { class: "scenario-btns" },
        Object.entries(SCENARIOS).map(([key, config]) =>
          el("button", {
            class: `btn sm ${ui.scenario === key ? "primary" : ""}`,
            text: `${config.icon} ${config.label}`,
            onclick: () => {
              ui.scenario = key;
              ui.idx = 0;
              shell();
              refresh();
            },
          })));
      const play = el("button", { class: "btn primary", text: "▶ 回放" });
      ui.el.play = play;
      play.addEventListener("click", togglePlay);
      const brief = el("button", { class: "btn", text: "📋 生成值班简报", onclick: openBriefing });
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "低空飞行保障与港口作业气象平台" }),
          el("p", { class: "page-desc", text:
            `场景：${SCENARIOS[ui.scenario].label} · 数据集：${ui.dataset.name} · 帧 ${ui.idx + 1}/${ui.payload.times.length}` }),
        ]),
        el("div", { class: "toolbar" }, [buttons, play, brief,
          el("button", { class: "btn", text: "问这一帧", onclick: focusAssistant })]),
      ]);
    }

    function buildKpis() {
      const nodes = [
        kpi("有效风速层", "coverage"),
        kpi(`${ui.height} m 风速`, "wind"),
        kpi("最大风速垂直梯度", "shear"),
        kpi("风险等级", "level"),
        kpi("当前告警", "alerts"),
      ];
      return el("div", { class: "kpi-grid" }, nodes);
    }

    function kpi(label, key) {
      const value = el("div", { class: "kpi-value", text: "--" });
      const sub = el("div", { class: "kpi-sub", text: "" });
      ui.el["kpi_" + key] = { value, sub };
      return el("div", { class: "card kpi" }, [
        el("div", { class: "kpi-label", text: label }), value, sub,
      ]);
    }

    function buildTop() {
      const f1 = el("canvas");
      f1.style.display = "block";
      f1.style.width = "100%";
      f1.style.height = "340px";
      ui.el.f1 = f1;
      const f2 = el("canvas");
      f2.style.display = "block";
      f2.style.width = "100%";
      f2.style.height = "200px";
      ui.el.f2 = f2;

      const elements = el("div", { class: "elements" });
      const keys = ["温度", "湿度", "气压", `风速 (${ui.height} m)`, `风向 (${ui.height} m)`, "能见度"];
      ui.el.elements = keys.map((label) => {
        const value = el("div", { class: "element-value", text: "--" });
        elements.appendChild(el("div", { class: "element" }, [
          el("div", { class: "element-label", text: label }), value,
        ]));
        return value;
      });

      return el("div", { class: "biz-top" }, [
        el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: "F1 分层风场（高度层 × 时间，颜色=风速）" }),
          f1,
        ]),
        el("div", { class: "biz-side" }, [
          el("div", { class: "card" }, [
            el("h3", { class: "card-title", text: "F2 走廊航迹示意（0–28 km）" }),
            f2,
          ]),
          el("div", { class: "card" }, [
            el("h3", { class: "card-title", text: "F3 所选时次的气象要素" }),
            elements,
          ]),
        ]),
      ]);
    }

    function buildWindowStrip() {
      const strip = el("div", { class: "window-strip" });
      ui.el.strip = strip;
      return el("div", { class: "card" }, [
        el("div", { class: "card-head" }, [
          el("h3", { class: "card-title", text: `F5 风况回放 · ${ui.payload.times.length} 个时次` }),
          el("span", { class: "small muted", text: "点选时次 · 绿/黄/红为经验等级 · 灰为数据不足" }),
        ]),
        strip,
      ]);
    }

    function buildBottom() {
      const alerts = el("div", { class: "alert-list" });
      ui.el.alerts = alerts;

      const windSlider = el("input", { type: "range", min: "5", max: "25", step: "1",
        value: String(currentRule().wind), class: "time-slider" });
      const shearSlider = el("input", { type: "range", min: "0.005", max: "0.06", step: "0.001",
        value: String(currentRule().shear), class: "time-slider" });
      const windLabel = el("span", { class: "mono small", text: `${currentRule().wind} m/s` });
      const shearLabel = el("span", { class: "mono small", text: `${currentRule().shear.toFixed(3)} 1/s` });
      windSlider.addEventListener("input", () => {
        currentRule().wind = Number(windSlider.value);
        windLabel.textContent = `${currentRule().wind} m/s`;
        refresh();
      });
      shearSlider.addEventListener("input", () => {
        currentRule().shear = Number(shearSlider.value);
        shearLabel.textContent = `${currentRule().shear.toFixed(3)} 1/s`;
        refresh();
      });

      const rules = el("div", { class: "rules" }, [
        ruleRow("大风阈值", windSlider, windLabel),
        ruleRow("风速梯度阈值", shearSlider, shearLabel),
        ruleRow("阵风脉动阈值", el("span", { class: "mono small", text: `${RULE_GUST} m/s` }), el("span")),
        el("div", { class: "small muted", text: "规则公开：超过阈值即进入告警列表，阈值改动立即重算。" }),
      ]);

      const f9 = el("canvas");
      f9.style.display = "block";
      f9.style.width = "100%";
      f9.style.height = "240px";
      ui.el.f9 = f9;

      return el("div", { class: "biz-bottom" }, [
        el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: "F6 当前帧超阈值告警" }),
          alerts,
        ]),
        el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: "F8 透明判定规则与阈值" }),
          rules,
        ]),
        el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: "F9 空间分布热力图（扫描）" }),
          f9,
        ]),
      ]);
    }

    function ruleRow(label, control, valueNode) {
      return el("div", { class: "rule-row" }, [
        el("div", { class: "rule-label", text: label }),
        control,
        valueNode,
      ]);
    }

    function refresh() {
      const data = stats();
      if (page.isConnected) state.observation = {
        page: "/bizapp", dataset_id: ui.dataset.id, frame: ui.idx, height: ui.height, time: data.time,
      };
      setKpi("coverage", `${data.validLevels} / ${ui.payload.heights.length}`, "当前时次 · 高度层");
      setKpi("wind", isValid(data.wind127) ? fmt(data.wind127) + " m/s" : "缺测",
        `目标 127 m · 本帧廓线最大 ${fmt(data.windMax)} m/s`);
      setKpi("shear", isValid(data.shearMax) ? data.shearMax.toFixed(4) + " 1/s" : "数据不足",
        `阈值 ${data.rule.shear.toFixed(3)} 1/s`);
      setKpi("level", !isValid(data.risk) ? "无法判定" : data.risk >= 70 ? "高" : data.risk >= 40 ? "中" : "低",
        isValid(data.risk) ? `经验指数 ${data.risk} / 100` : "需要有效风速及相邻层梯度");
      setKpi("alerts", String(data.alerts.length), "仅计可计算的超阈项");

      ui.el.elements[0].textContent = isValid(data.temp) ? `${fmt(data.temp)} °C` : "--";
      ui.el.elements[1].textContent = isValid(data.hum) ? `${fmt(data.hum, 0)} %` : "--";
      ui.el.elements[2].textContent = isValid(data.pressure) ? `${fmt(data.pressure, 1)} hPa` : "--";
      ui.el.elements[3].textContent = isValid(data.wind127) ? `${fmt(data.wind127)} m/s` : "--";
      ui.el.elements[4].textContent = isValid(data.dir127) ? `${fmt(data.dir127, 0)}°` : "--";
      ui.el.elements[5].textContent = "无实测（不推算）";

      ui.el.elements[5].style.color = "#8fa3bf";
      ui.el.kpi_level.value.style.color = !isValid(data.risk) ? "#8fa3bf" : data.risk >= 70 ? "#f87171" : (data.risk >= 40 ? "#fbbf24" : "#34d399");

      renderAlerts(data.alerts, data);
      renderStrip();
      drawLayeredField(ui.el.f1, {
        times: ui.payload.times, heights: ui.payload.heights,
        values: ui.payload.metrics.wind, index: ui.idx,
      });
      if (isValid(data.wind135)) {
        drawTrack(ui.el.f2, { index: ui.idx, frames: ui.payload.times.length, speed: data.wind135 });
      } else {
        drawEmpty(ui.el.f2, "该时次缺少有效风速", 200);
      }
      renderSpatial();
      const headDesc = page.querySelector(".page-desc");
      if (headDesc) {
        headDesc.textContent = `场景：${SCENARIOS[ui.scenario].label} · 数据集：${ui.dataset.name} · 帧 ${ui.idx + 1}/${ui.payload.times.length} · ${data.time}`;
      }
      ui.advice = buildAdvice(data);
    }

    function setKpi(key, value, sub) {
      const node = ui.el["kpi_" + key];
      if (!node) return;
      node.value.textContent = value;
      node.sub.textContent = sub || "";
    }

    function renderAlerts(alerts, data) {
      const list = ui.el.alerts;
      list.innerHTML = "";
      if (!alerts.length) {
        list.appendChild(el("div", { class: "empty", text:
          !isValid(data.windMax) ? "风速缺测，无法判定风况。"
            : "本帧已有数据中未发现超阈值项。缺测指标不参与判定。" }));
        return;
      }
      for (const alert of alerts) {
        list.appendChild(el("div", { class: "alert-row" }, [
          el("span", { class: "tag amber", text: alert.type }),
          el("span", { class: "alert-value", text: `${alert.unit === "1/s" ? alert.value.toFixed(4) : fmt(alert.value)} ${alert.unit}` }),
          el("span", { class: "small muted", text: `阈值 ${alert.threshold}` }),
          el("button", {
            class: "btn sm", text: "加入今日计划",
            onclick: async () => {
              try {
                await api.post("/api/plans", {
                  title: `跟进${alert.type}告警（${fmt(alert.value)}${alert.unit}）`,
                  link_page: "/bizapp",
                  link_params: { scenario: ui.scenario, dataset: ui.dataset.id, frame: data.index },
                });
                toast("已加入今日计划", "ok");
              } catch (err) {
                toast(err.message, "error");
              }
            },
          }),
        ]));
      }
    }

    function renderStrip() {
      const strip = ui.el.strip;
      strip.innerHTML = "";
      (ui.risk || []).forEach((risk, index) => {
        const cell = el("div", {
          class: `window-cell ${index === ui.idx ? "current" : ""}`,
          title: `${ui.payload.times[index]} · ${isValid(risk) ? "经验指数 " + risk : "证据不足"}`,
        });
        cell.style.background = riskColor(risk);
        cell.addEventListener("click", () => {
          ui.idx = index;
          refresh();
        });
        strip.appendChild(cell);
      });
    }

    function renderSpatial() {
      if (!ui.scanPayload) {
        drawSpatial(ui.el.f9, { azimuths: [], gates: [], values: [] });
        return;
      }
      drawSpatial(ui.el.f9, {
        azimuths: ui.scanPayload.azimuths,
        gates: ui.scanPayload.gates,
        values: (ui.scanPayload.metrics || {}).wind || [],
        title: `${ui.scan.name} · 仰角 ${ui.scanPayload.pitch}°`,
      });
    }

    function buildAdvice(data) {
      if (!isValid(data.windMax)) return "本帧风速全部缺测，无法判定。请查看相邻时次或补充观测。";
      if (ui.scenario === "port") {
        return data.windMax >= data.rule.wind
          ? `本帧有效层最大风速 ${fmt(data.windMax)} m/s，达到配置阈值 ${data.rule.wind} m/s，请结合实际作业高度复核。`
          : `本帧有效层最大风速 ${fmt(data.windMax)} m/s，低于所设风速阈值 ${data.rule.wind} m/s。`;
      }
      if (!isValid(data.shearMax)) return "缺少有效的相邻高度配对，无法判断风速垂直梯度。";
      return data.shearMax >= data.rule.shear
        ? `本帧最大风速垂直梯度 ${data.shearMax.toFixed(4)} 1/s，达到阈值 ${data.rule.shear} 1/s，建议复核对应高度层。`
        : `有效配对的最大风速垂直梯度 ${data.shearMax.toFixed(4)} 1/s，低于所设阈值 ${data.rule.shear} 1/s。`;
    }

    function openBriefing() {
      const data = stats();
      const text = [
        "低空飞行保障与港口作业值班气象简报",
        `时间：${data.time}`,
        `数据集：${ui.dataset.name}`,
        `场景：${SCENARIOS[ui.scenario].label}`,
        "",
        `温度：${isValid(data.temp) ? fmt(data.temp) + " °C" : "无实测"}`,
        `湿度：${isValid(data.hum) ? fmt(data.hum, 0) + " %" : "无实测"}`,
        `气压：${isValid(data.pressure) ? fmt(data.pressure, 1) + " hPa" : "无实测"}`,
        `取值高度：${ui.height} m（目标 127 m） · 风速有效层 ${data.validLevels}/${ui.payload.heights.length}`,
        `${ui.height} m 风速：${isValid(data.wind127) ? fmt(data.wind127) + " m/s" : "缺测"}`,
        `${ui.height} m 风向：${isValid(data.dir127) ? fmt(data.dir127, 0) + "°" : "缺测"}`,
        `能见度：无实测（不推算）`,
        `最大风速：${fmt(data.windMax)} m/s`,
        `最大风速垂直梯度：${isValid(data.shearMax) ? data.shearMax.toFixed(4) + " 1/s" : "有效层对不足"}（阈值 ${data.rule.shear} 1/s）`,
        `经验风险指数：${isValid(data.risk) ? data.risk + " / 100" : "证据不足，无法判定"}`,
        "",
        `告警 ${data.alerts.length} 条：`,
        ...(data.alerts.length
          ? data.alerts.map((alert) => `· ${alert.type}：${alert.unit === "1/s" ? alert.value.toFixed(4) : fmt(alert.value)} ${alert.unit}（阈值 ${alert.threshold}）`)
          : ["· 在可计算的指标中未发现超阈值项"]),
        "",
        `建议：${ui.advice}`,
      ].join("\n");

      const textarea = el("textarea", { class: "input", rows: "14" });
      textarea.value = text;
      textarea.style.fontFamily = "Consolas, monospace";
      const modal = openModal({
        title: "F7 值班气象简报",
        body: textarea,
        width: "min(720px, 94vw)",
        footer: [
          el("button", {
            class: "btn", text: "复制",
            onclick: async () => {
              try {
                await navigator.clipboard.writeText(text);
                toast("已复制", "ok");
              } catch (err) {
                textarea.select();
                document.execCommand("copy");
                toast("已复制", "ok");
              }
            },
          }),
          el("button", {
            class: "btn primary", text: "导出 .txt",
            onclick: () => {
              const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
              const url = URL.createObjectURL(blob);
              const link = document.createElement("a");
              link.href = url;
              link.download = `值班简报_${data.time.replace(/[: ]/g, "-")}.txt`;
              link.click();
              URL.revokeObjectURL(url);
              toast("已导出", "ok");
            },
          }),
          el("button", { class: "btn", text: "关闭", onclick: () => modal.close() }),
        ],
      });
    }

    function togglePlay() {
      if (ui.timer) {
        clearInterval(ui.timer);
        ui.timer = null;
        if (ui.el.play) ui.el.play.textContent = "▶ 回放";
        return;
      }
      if (ui.el.play) ui.el.play.textContent = "⏸ 暂停";
      ui.timer = setInterval(() => {
        ui.idx = (ui.idx + 1) % ui.payload.times.length;
        refresh();
      }, 420);
    }

    shell();
    refresh();

    return () => {
      if (state.observation?.page === "/bizapp") state.observation = null;
      if (ui.timer) clearInterval(ui.timer);
      const modalRoot = document.getElementById("modalRoot");
      if (modalRoot) modalRoot.innerHTML = "";
    };
  },
};
