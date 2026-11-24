import * as api from "../api.js";
import { state } from "../store.js";
import { el, toast } from "../ui.js";

export default {
  title: "场景模板",
  async mount(root) {
    const page = el("div", { class: "page" });
    root.appendChild(page);

    const ui = {
      meta: null,
      preset: null,
      wizard: null,
      app: null,
      savedId: null,
      steps: [],
      busy: false,
      el: {},
    };

    try {
      ui.meta = await api.get("/api/generate/meta");
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载生成配置失败：" + err.message }));
      return () => {};
    }

    const dataset = state.bootstrap?.current_dataset;

    function shell() {
      page.innerHTML = "";
      ui.el = {};
      page.appendChild(buildHead());
      page.appendChild(el("div", { class: "gen-grid" }, [buildLeft(), buildRight()]));
    }

    function buildHead() {
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "场景模板生成" }),
          el("p", { class: "page-desc", text:
            "选用预设组件，调整风速或相邻层风速梯度阈值。当前数据集：" +
            (dataset ? dataset.name : "未选择") }),
        ]),
        el("div", { class: "toolbar" }, [
          el("a", { class: "btn", href: "#/studio", text: "应用工坊 · 自定义指标" }),
          el("a", { class: "btn", href: "#/components", text: "组件库" }),
          el("a", { class: "btn", href: "#/preview", text: "应用预览" }),
        ]),
      ]);
    }

    function buildLeft() {
      const presets = el("div", { class: "preset-grid" }, ui.meta.presets.map((preset) =>
        el("button", {
          class: `preset-card ${ui.preset === preset.id ? "active" : ""}`,
          onclick: () => {
            if (ui.busy) return;
            ui.app = null;
            ui.steps = [];
            ui.preset = preset.id;
            ui.wizard = null;
            promptInput.value = preset.prompt;
            shell();
          },
        }, [
          el("div", { class: "preset-title", text: preset.title }),
          el("div", { class: "preset-sub", text: `${preset.components.length} 个组件 · ${preset.scenario}` }),
        ])));

      const promptInput = el("textarea", { class: "input", rows: "3",
        placeholder: "例如：港口强风预警，风速超过 15 m/s，切变阈值 0.02 s⁻¹" });
      ui.el.prompt = promptInput;
      if (ui.preset) {
        const selected = ui.meta.presets.find((item) => item.id === ui.preset);
        if (selected) promptInput.value = selected.prompt;
      }

      const wizards = el("div", { class: "wiz-grid" }, ui.meta.wizards.map((wizard) =>
        el("button", {
          class: `wiz-card ${ui.wizard === wizard.id ? "active" : ""}`,
          onclick: () => {
            if (ui.busy) return;
            ui.app = null;
            ui.steps = [];
            ui.wizard = wizard.id;
            ui.preset = null;
            promptInput.value = wizard.pain;
            shell();
            ui.el.prompt.value = wizard.pain;
          },
        }, [
          el("div", { class: "wiz-title", text: wizard.title }),
          el("div", { class: "wiz-sub", text: wizard.pain }),
        ])));

      const generateBtn = el("button", { class: "btn primary", text: "生成应用" });
      generateBtn.addEventListener("click", () => runGenerate(generateBtn));

      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "① 选场景" }),
        presets,
        el("h3", { class: "card-title", style: "margin-top:14px", text: "没有思路？用选题向导" }),
        wizards,
        el("h3", { class: "card-title", style: "margin-top:14px", text: "② 补充需求（可选）" }),
        promptInput,
        el("div", { class: "toolbar", style: "margin-top:10px" }, [
          generateBtn,
          el("span", { class: "small muted", text: "可在模板描述后追加「风速达到 12 m/s，切变阈值 0.02 s⁻¹」。" }),
        ]),
      ]);
    }

    function buildRight() {
      const card = el("div", { class: "card" });
      card.appendChild(el("h3", { class: "card-title", text: "③ 生成过程与结果" }));
      const stepsBox = el("div", { class: "step-list" });
      ui.el.steps = stepsBox;
      if (ui.steps.length) {
        for (const step of ui.steps) stepsBox.appendChild(stepRow(step));
      } else {
        stepsBox.appendChild(el("div", { class: "empty", text: "选好场景后点「生成应用」。" }));
      }
      card.appendChild(stepsBox);

      const result = el("div", { class: "gen-result" });
      ui.el.result = result;
      card.appendChild(result);
      if (ui.app) renderResult();
      return card;
    }

    function stepRow(step) {
      return el("div", { class: `step-row ${step.status}` }, [
        el("span", { class: "step-index", text: String(step.index).padStart(2, "0") }),
        el("span", { class: "step-title", text: step.title }),
        el("span", { class: "step-detail", text: step.detail || "" }),
        el("span", { class: "tag", text: step.status === "done" ? "完成" : (step.status === "skipped" ? "跳过" : step.status) }),
      ]);
    }

    async function runGenerate(button) {
      if (ui.busy) return;
      ui.busy = true;
      ui.app = null;
      ui.savedId = null;
      ui.steps = [];
      ui.el.steps.replaceChildren();
      ui.el.result.replaceChildren();
      button.disabled = true;
      ui.el.prompt.disabled = true;
      button.textContent = "生成中…";
      try {
        const result = await api.post("/api/generate", {
          preset_id: ui.preset,
          wizard_id: ui.wizard,
          prompt: ui.el.prompt ? ui.el.prompt.value.trim() : "",
          dataset_id: dataset ? dataset.id : null,
        });
        ui.app = result.app;
        ui.savedId = null;
        ui.steps = result.steps;
        ui.el.steps.replaceChildren(...result.steps.map(stepRow));
        renderResult();
        toast("生成完成", "ok");
      } catch (err) {
        if (err.code === "studio_required") {
          const params = new URLSearchParams({ prompt: ui.el.prompt.value.trim() });
          if (dataset) params.set("dataset", dataset.id);
          ui.el.result.replaceChildren(el("p", { text: err.message }),
            el("a", { class: "btn primary", href: "#/studio?" + params, text: "带着这段需求打开应用工坊" }));
        }
        toast(err.message, "error", 5000);
      } finally {
        ui.busy = false;
        button.disabled = false;
        ui.el.prompt.disabled = false;
        button.textContent = "生成应用";
      }
    }

    function renderResult() {
      const result = ui.el.result;
      if (!result) return;
      result.innerHTML = "";
      if (!ui.app) return;
      const app = ui.app;

      result.appendChild(el("div", { class: "card-head", style: "margin-top:12px" }, [
        el("h3", { class: "card-title", text: app.name }),
        el("span", { class: "tag sky", text: app.scenario }),
      ]));
      result.appendChild(el("div", { class: "chips" },
        app.components.map((component) => el("span", { class: "chip2", text: component }))));
      result.appendChild(el("div", { class: "small muted", style: "margin-top:8px",
        text: `数据集：${app.dataset_name || "未绑定"} · 图表 ${app.charts.length} 张` }));
      if (app.threshold_check) {
        for (const [key, label, unit] of [["wind", "全廓线最大风速", "m/s"], ["shear", "相邻层最大风速梯度", "s⁻¹"]]) {
          const check = app.threshold_check[key];
          const outcome = check.valid ? `命中 ${check.hits} / ${check.valid} 个有效时次` : "没有可判定的廓线时次";
          result.appendChild(el("p", { class: "small threshold-readback",
            text: `${label} ${app.operators[key]} ${app.thresholds[key]} ${unit} · ${outcome}` }));
        }
      }

      const actions = el("div", { class: "toolbar", style: "margin-top:12px" });
      actions.appendChild(el("button", {
        class: "btn primary", text: ui.savedId ? "已保存" : "保存应用",
        disabled: Boolean(ui.savedId),
        onclick: saveApp,
      }));
      actions.appendChild(el("button", {
        class: "btn", text: "保存并预览",
        onclick: async () => {
          const id = await saveApp();
          if (id) location.hash = `#/preview?app=${id}`;
        },
      }));
      actions.appendChild(el("button", {
        class: "btn", text: "导出 JSON",
        onclick: () => {
          const blob = new Blob([JSON.stringify(app, null, 2)], { type: "application/json" });
          const url = URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = url;
          link.download = `${app.name}.json`;
          link.click();
          URL.revokeObjectURL(url);
          toast("已导出", "ok");
        },
      }));
      actions.appendChild(el("button", {
        class: "btn", text: "加入今日计划",
        onclick: async () => {
          try {
            await api.post("/api/plans", {
              title: `试用应用：${app.name}`,
              link_page: ui.savedId ? "/preview" : "/generate",
              link_params: ui.savedId ? { app: ui.savedId } : {},
            });
            toast("已加入今日计划", "ok");
          } catch (err) {
            toast(err.message, "error");
          }
        },
      }));
      result.appendChild(actions);
    }

    async function saveApp() {
      if (ui.savedId) return ui.savedId;
      try {
        const saved = await api.post("/api/apps", { app: ui.app });
        ui.savedId = saved.id;
        ui.app = saved;
        toast("已保存", "ok");
        renderResult();
        return saved.id;
      } catch (err) {
        toast(err.message, "error");
        return null;
      }
    }

    shell();
    return () => {};
  },
};
