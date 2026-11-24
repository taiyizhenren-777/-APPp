import * as api from "../api.js";
import { el, toast, skeleton } from "../ui.js";
import { formatWind, formatTemp, animateNumber } from "../prefs.js";
import { state } from "../store.js";
import { focusAssistant } from "../assistant.js";

function greeting() {
  const hour = new Date().getHours();
  if (hour < 6) return "凌晨好";
  if (hour < 12) return "上午好";
  if (hour < 14) return "中午好";
  if (hour < 18) return "下午好";
  return "晚上好";
}

function todayLabel() {
  return new Date().toLocaleDateString("zh-CN", {
    year: "numeric", month: "long", day: "numeric", weekday: "long",
  });
}

function scenarioHref(key) {
  const page = key === "windpower" || key === "public" ? "cockpit" : "bizapp";
  return `#/${page}?scenario=${key}`;
}

export default {
  title: "首页",
  async mount(root) {
    const page = el("div", { class: "page" });
    root.appendChild(page);
    let data = null;

    async function load() {
      data = await api.get("/api/home");
    }

    async function reload() {
      await load();
      draw();
    }

    function draw() {
      page.innerHTML = "";
      page.appendChild(buildHead());
      page.appendChild(buildLive());
      page.appendChild(buildMain());
      page.appendChild(buildData());
      page.appendChild(buildFooter());
    }

    function buildLive() {
      const card = el("div", { class: "card live-card" });
      const city = (state.bootstrap?.settings?.home_city) || "青岛";
      card.appendChild(el("div", { class: "card-head" }, [
        el("h3", { class: "card-title", text: "城市天气 · " + city }),
        el("button", {
          class: "btn sm", text: "刷新",
          onclick: () => loadLive(card, true),
        }),
      ]));
      card.appendChild(el("div", { class: "live-body", text: "正在获取实况…" }));
      setTimeout(() => loadLive(card, false), 0);
      return card;
    }

    async function loadLive(card, force) {
      const body = card.querySelector(".live-body");
      if (!body) return;
      body.innerHTML = "";
      body.appendChild(skeleton(3));
      try {
        const result = await api.get("/api/live/weather" + (force ? "?force=1" : ""));
        if (!result.enabled) {
          body.textContent = `${result.reason || "联网已关闭"}，可在「设置 → 联网开关」里开启。`;
          return;
        }
        const w = result.weather;
        const rounded = (value, suffix) => Number.isFinite(value) ? Math.round(value) + suffix : "—";
        body.innerHTML = "";
        body.appendChild(el("div", { class: "live-stats" }, [
          liveStat("气温", formatTemp(w.temperature)),
          liveStat("湿度", rounded(w.humidity, " %")),
          liveStat("10m 风速", formatWind(w.wind_speed_10m)),
          liveStat("阵风", formatWind(w.gust)),
          liveStat("气压", rounded(w.pressure, " hPa")),
          liveStat("风向", rounded(w.wind_direction_10m, "°")),
        ]));
        body.querySelectorAll(".live-value").forEach((node) => {
          const match = String(node.textContent).match(/^([\d.]+)(.*)$/);
          if (!match) return;
          animateNumber(node, Number(match[1]), {
            digits: match[1].includes(".") ? 1 : 0,
            suffix: match[2],
          });
        });
        body.appendChild(el("div", { class: "small muted", style: "margin-top:6px" }, [
          el("span", { text: `${w.place.name} · ${w.time} ${w.timezone || ""} · ${w.source_type || (w.provider === "open-meteo" ? "模式当前值" : "天气服务")}${w.stale ? " · 过期缓存" : ""} · ` }),
          el("a", { href: w.source, target: "_blank", rel: "noopener noreferrer", text: `来源 ${w.provider || "提供方"} ↗` }),
        ]));
      } catch (err) {
        body.textContent = `天气获取失败：${err.message}`;
      }
    }

    function buildHead() {
      const plan = data.plan || { done: 0, total: 0 };
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: `${greeting()}，今天 ${todayLabel()}` }),
          el("p", {
            class: "page-desc",
            text: `今日计划 ${plan.done}/${plan.total}` +
              (plan.overdue_count ? ` · 逾期 ${plan.overdue_count} 条` : "") +
              (data.dataset ? ` · 当前数据集：${data.dataset.name}` : " · 还没有选择数据集"),
          }),
        ]),
        el("a", { class: "btn primary", href: "#/studio", text: "进入应用工坊" }),
      ]);
    }

    function buildMain() {
      const wrap = el("div", { class: "home-cols" });
      wrap.appendChild(buildPlanCard());
      wrap.appendChild(buildScenes());
      return wrap;
    }

    function buildPlanCard() {
      const plan = data.plan || { items: [], overdue: [], done: 0, total: 0, progress: 0 };
      const card = el("div", { class: "card" });
      card.appendChild(el("div", { class: "card-head" }, [
        el("h3", { class: "card-title", text: "今日计划" }),
        el("a", { class: "small", href: "#/plan", text: "查看全部 →" }),
      ]));
      card.appendChild(el("div", { class: "progress" }, [
        el("i", { style: `width:${Math.round((plan.progress || 0) * 100)}%` }),
      ]));
      card.appendChild(el("div", { class: "small muted", style: "margin:6px 0 8px",
        text: `完成 ${plan.done} / ${plan.total}` }));

      const list = el("div", { class: "plan-list" });
      for (const item of plan.items || []) list.appendChild(planRow(item));
      for (const item of (plan.overdue || []).slice(0, 2)) {
        list.appendChild(planRow(item, true));
      }
      if (!(plan.items || []).length && !(plan.overdue || []).length) {
        list.appendChild(el("div", { class: "empty", text: "今天还没有安排，加一条？" }));
      }
      card.appendChild(list);

      const input = el("input", { class: "input", placeholder: "加一条今天要做的事，回车保存" });
      input.addEventListener("keydown", async (event) => {
        if (event.key === "Enter") {
          const title = input.value.trim();
          if (!title) return;
          try {
            await api.post("/api/plans", { title });
            toast("已添加", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "error");
          }
        }
      });
      card.appendChild(el("div", { class: "toolbar", style: "margin-top:10px" }, [input]));
      return card;
    }

    function planRow(item, overdue = false) {
      const checkbox = el("input", { type: "checkbox", checked: item.status === "done" });
      checkbox.addEventListener("change", async () => {
        try {
          await api.patch(`/api/plans/${item.id}`, {
            status: item.status === "done" ? "todo" : "done",
          });
          await reload();
        } catch (err) {
          toast(err.message, "error");
        }
      });
      return el("div", { class: `plan-item ${item.status === "done" ? "done" : ""}` }, [
        checkbox,
        el("div", { style: "flex:1" }, [
          el("div", { class: "title" }, [
            item.link_page
              ? el("a", { href: linkHref(item), text: item.title })
              : el("span", { text: item.title }),
          ]),
          el("div", { class: "meta", text:
            (overdue ? `逾期 · ${item.plan_date}` : "") +
            (item.link_page ? ` · ${linkLabel(item.link_page)}` : "") }),
        ]),
      ]);
    }

    function buildScenes() {
      const grid = el("div", { class: "grid cols-2" });
      for (const scene of data.scenarios || []) {
        grid.appendChild(el("div", { class: `card scene-card ${scene.level}` }, [
          el("div", { class: "scene-title", text: `${scene.icon} ${scene.title}` }),
          el("div", { class: "scene-metric", text: scene.metric }),
          el("a", { class: "btn sm", href: scenarioHref(scene.key), text: "进入 →" }),
        ]));
      }
      return grid;
    }

    function buildData() {
      const dataset = data.dataset;
      const latest = data.latest;
      const parts = [];
      if (dataset) {
        parts.push(el("div", { class: "stat-row" }, [
          stat("当前数据集", dataset.name),
          stat("规模", `${dataset.rows} × ${dataset.cols}`),
          stat("时间范围", `${dataset.time_start.slice(5, 16)} ~ ${dataset.time_end.slice(5, 16)}`),
          stat("高度", dataset.height_min != null ? `${dataset.height_min} ~ ${dataset.height_max}` : "--"),
          stat("缺测率", `${(Number(dataset.missing_rate) * 100).toFixed(1)}%`),
          stat("最新帧", latest && latest.time ? latest.time.slice(5, 16) : "--"),
        ]));
      } else {
        parts.push(el("div", { class: "empty", text: "还没有数据集，先去数据管理导入或恢复内置数据。" }));
      }
      return el("div", { class: "card" }, [
        el("div", { class: "card-head" }, [
          el("h3", { class: "card-title", text: "数据概览" }),
          el("a", { class: "small", href: "#/datasets", text: "数据管理 →" }),
        ]),
        ...parts,
      ]);
    }

    function buildFooter() {
      const recent = data.recent || [];
      return el("div", { class: "home-cols" }, [
        el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: "最近使用" }),
          recent.length
            ? el("div", {}, recent.map((item) => el("div", { class: "recent-row" }, [
                el("a", { href: "#/datasets", text: item.name }),
                el("span", { class: "small muted", text: item.updated_at.slice(5, 16) }),
              ])))
            : el("div", { class: "empty", text: "从导入数据或生成应用开始。" }),
        ]),
        el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: "快捷操作" }),
          el("div", { class: "quick-row" }, [
            el("a", { class: "btn", href: "#/datasets", text: "导入数据" }),
            el("a", { class: "btn", href: "#/generate", text: "生成应用" }),
            el("a", { class: "btn", href: "#/plan", text: "新建计划" }),
            el("button", {
              class: "btn", text: "问助手",
              onclick: focusAssistant,
            }),
          ]),
        ]),
      ]);
    }

    try {
      await load();
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载失败：" + err.message }));
      return () => {};
    }
    draw();
    return () => {};
  },
};

function stat(label, value) {
  return el("div", { class: "stat" }, [
    el("div", { class: "label", text: label }),
    el("div", { class: "value", text: String(value == null ? "--" : value), title: String(value) }),
  ]);
}

function liveStat(label, value) {
  return el("div", { class: "live-stat" }, [
    el("div", { class: "live-label", text: label }),
    el("div", { class: "live-value", text: value }),
  ]);
}

function linkHref(item) {
  if (!item.link_page) return "#/home";
  const params = item.link_params && Object.keys(item.link_params).length
    ? "?" + new URLSearchParams(item.link_params).toString()
    : "";
  return "#" + item.link_page + params;
}

function linkLabel(page) {
  return ({
    "/cockpit": "驾驶舱",
    "/bizapp": "业务应用",
    "/datasets": "数据管理",
    "/generate": "AI 生成",
    "/workflow": "工作流",
    "/preview": "应用预览",
    "/home": "首页",
  })[page] || page;
}
