import * as api from "../api.js";
import { el, toast, confirmDialog, fmtBytes } from "../ui.js";
import { THEMES, WIND_UNITS, applyTheme, setUnit } from "../prefs.js";

export default {
  title: "设置",
  async mount(root) {
    const page = el("div", { class: "page" });
    root.appendChild(page);

    const ui = { settings: {}, llm: null, backups: [], storage: null, cloud: false, owner: true };

    async function load() {
      const data = await api.get("/api/settings");
      ui.settings = data.settings || {};
      ui.llm = data.llm || {};
      const backups = await api.get("/api/backups");
      ui.backups = backups.items || [];
      ui.cloud = Boolean(backups.cloud);
      ui.owner = backups.owner !== false;
      ui.storage = await api.get("/api/storage");
      try { ui.totp = await api.get("/api/auth/2fa"); } catch (err) { ui.totp = { enabled: false }; }
      ui.cloud = ui.cloud || ui.storage.backend === "postgres";
    }

    async function reload() {
      await load();
      draw();
    }

    function draw() {
      page.innerHTML = "";
      page.appendChild(buildHead());
      page.appendChild(el("div", { class: "settings-grid" }, [
        buildAiCard(),
        buildNetworkCard(),
      ]));
      page.appendChild(buildPrefsCard());
      page.appendChild(buildSecurityCard());
      page.appendChild(buildWecomCard());
      page.appendChild(buildPushCard());
      page.appendChild(buildBackupCard());
      page.appendChild(buildAboutCard());
    }

    function buildHead() {
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "设置" }),
          el("p", { class: "page-desc", text: "AI 服务、联网开关、备份恢复与存储位置。" }),
        ]),
        el("div", { class: "toolbar" }, [
          ui.cloud || !ui.owner
            ? el("span", { class: "tag amber", text: ui.cloud ? "云模式 · 用 pg_dump 备份" : "仅管理员可备份" })
            : el("button", { class: "btn primary", text: "立即备份", onclick: createBackup }),
        ]),
      ]);
    }

    function buildAiCard() {
      const llm = ui.llm || {};
      const providers = llm.providers || [];

      const status = el("div", {
        class: `llm-status ${llm.ready ? "ok" : "warn"}`,
        text: llm.ready
          ? `已就绪：${llm.provider_name} / ${llm.model}`
          : `未就绪：${llm.reason || "还没有配置 AI 服务"}（助手会退回离线回答）`,
      });

      const provider = el("select", { class: "input", id: "llmProvider" },
        providers.map((item) => option(item.id, item.name, llm.provider)));

      const endpoint = el("input", {
        class: "input", id: "llmEndpoint", value: llm.endpoint || "",
        placeholder: "留空即用服务商默认地址；也可以粘完整的 chat/completions 地址",
      });
      const model = el("input", {
        class: "input", id: "llmModel", value: llm.model || "", placeholder: "如 deepseek-chat",
      });
      const key = el("input", {
        class: "input", id: "llmKey", type: "password",
        placeholder: llm.has_key ? `已保存 ${llm.masked_key}，留空表示不修改` : "粘贴 API Key（只存本机，不写日志）",
      });
      const keyHint = el("div", { class: "small muted" });
      const resolved = el("div", { class: "small muted mono", id: "llmResolved" });
      const resultBox = el("div", { class: "llm-result hidden", id: "llmResult" });

      function currentProvider() {
        return providers.find((item) => item.id === provider.value) || {};
      }

      function preview(base, info) {
        let text = String(base || "").trim().replace(/\/+$/, "");
        if (!text) text = String(info.base || "").replace(/\/+$/, "");
        if (!text) return "";
        if (text.endsWith("/chat/completions")) return text;
        if (info.path && text === String(info.base || "").replace(/\/+$/, "")) return text + info.path;
        if (/\/v\d+(beta)?$/.test(text)) return text + "/chat/completions";
        return text + "/chat/completions";
      }

      function repaint(fill) {
        const info = currentProvider();
        keyHint.textContent = (info.key_hint || "") + "　已保存的密钥仅用于原服务商与接口地址。";
        if (fill) {
          endpoint.value = info.base || "";
          model.value = info.model || "";
        }
        endpoint.placeholder = info.base || "https://...";
        const url = preview(endpoint.value, info);
        resolved.textContent = url ? `实际请求：POST ${url}` : "";
      }

      provider.addEventListener("change", () => {
        key.value = "";
        key.placeholder = "按需填写当前服务商的密钥";
        repaint(true);
      });
      endpoint.addEventListener("input", () => repaint(false));
      repaint(false);
      if (!provider.value) provider.value = "deepseek";
      if (!endpoint.value && !model.value) repaint(true);

      const saveBtn = el("button", { class: "btn primary", text: "保存 AI 配置" });
      saveBtn.addEventListener("click", async () => {
        saveBtn.disabled = true;
        saveBtn.textContent = "保存中…";
        const payload = {
          provider: provider.value,
          endpoint: endpoint.value.trim(),
          model: model.value.trim(),
          backend: provider.value === "ollama" ? "ollama" : "custom",
        };
        if (key.value.trim()) payload.key = key.value.trim();
        try {
          await api.put("/api/settings/llm", payload);
          toast("已保存", "ok");
          await reload();
        } catch (err) {
          toast(err.message, "error", 5000);
        } finally {
          saveBtn.disabled = false;
          saveBtn.textContent = "保存 AI 配置";
        }
      });

      const testBtn = el("button", { class: "btn", text: "测试连接" });
      testBtn.addEventListener("click", async () => {
        testBtn.disabled = true;
        testBtn.textContent = "测试中…";
        resultBox.classList.remove("hidden");
        resultBox.className = "llm-result";
        resultBox.textContent = "正在请求…";
        try {
          const payload = {
            provider: provider.value, endpoint: endpoint.value.trim(),
            model: model.value.trim(),
            backend: provider.value === "ollama" ? "ollama" : "custom",
          };
          if (key.value.trim()) payload.key = key.value.trim();
          await api.put("/api/settings/llm", payload);
          const result = await api.post("/api/settings/test-llm", {});
          resultBox.className = "llm-result ok";
          resultBox.innerHTML = "";
          resultBox.appendChild(el("div", { text: `✓ 连接成功，${result.latency_ms} ms` }));
          resultBox.appendChild(el("div", { class: "small muted mono", text: `POST ${result.url}` }));
          resultBox.appendChild(el("div", { class: "small muted", text: `模型：${result.model}` }));
          resultBox.appendChild(el("div", { class: "small", text: `返回：${result.sample || "（空）"}` }));
          toast(`连接成功，${result.latency_ms} ms`, "ok");
        } catch (err) {
          resultBox.className = "llm-result error";
          resultBox.textContent = err.message;
          toast("连接失败，详见下方说明", "error", 5000);
        } finally {
          testBtn.disabled = false;
          testBtn.textContent = "测试连接";
        }
      });

      const clearBtn = el("button", { class: "btn danger", text: "清除 Key" });
      clearBtn.addEventListener("click", async () => {
        const ok = await confirmDialog("清除 Key", "清除后助手会退回离线回答，确定？", "清除");
        if (!ok) return;
        try {
          await api.put("/api/settings/llm", { key: "" });
          toast("已清除", "ok");
          await reload();
        } catch (err) {
          toast(err.message, "error");
        }
      });

      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "AI 服务" }),
        status,
        row("服务商", provider),
        row("Endpoint", endpoint),
        row("模型名", model),
        row("API Key", key),
        keyHint,
        resolved,
        el("div", { class: "toolbar", style: "margin-top:10px" }, [saveBtn, testBtn, clearBtn]),
        resultBox,
        el("p", { class: "small muted", style: "margin-top:8px",
          text: "Key 按账号保存在本机 data/secrets.json：不写日志、不进数据库、不进备份。" }),
      ]);
    }

    function buildNetworkCard() {
      const network = ui.llm.network || {};
      const cityInput = el("input", { class: "input", style: "max-width:180px",
        value: ui.settings.home_city || "青岛", placeholder: "城市名，如 青岛" });

      const switchRow = (key, label, desc) => {
        const on = Boolean(network[key]);
        const state = el("span", { class: `switch-state ${on ? "on" : ""}`, text: on ? "已开启" : "已关闭" });
        const button = el("button", {
          type: "button",
          class: `switch ${on ? "on" : ""}`,
          role: "switch",
          "aria-checked": on ? "true" : "false",
          "data-net": key,
          title: on ? "点击关闭" : "点击开启",
        }, [el("i", { class: "knob" })]);

        button.addEventListener("click", async () => {
          const next = !network[key];
          button.disabled = true;
          try {
            await api.put("/api/settings", { [netKey(key)]: next ? "1" : "0" });
            network[key] = next;
            button.classList.toggle("on", next);
            button.setAttribute("aria-checked", next ? "true" : "false");
            state.textContent = next ? "已开启" : "已关闭";
            state.className = `switch-state ${next ? "on" : ""}`;
            toast(`${label}已${next ? "开启" : "关闭"}`, "ok");
          } catch (err) {
            toast(err.message, "error");
          } finally {
            button.disabled = false;
          }
        });

        return el("div", { class: "switch-row" }, [
          el("div", { class: "switch-text" }, [
            el("div", { class: "small", text: label }),
            el("div", { class: "small muted", text: desc }),
          ]),
          el("div", { class: "switch-ctrl" }, [state, button]),
        ]);
      };

      return el("div", { class: "card" }, [
        el("div", { class: "card-head" }, [
          el("h3", { class: "card-title", text: "联网" }),
          el("a", { class: "small", href: "#/net", text: "打开联网中心（诊断/搜索/代理）↗" }),
        ]),
        el("div", { class: "form-row" }, [
          el("div", { class: "small muted", text: "首页城市" }),
          el("div", { class: "toolbar" }, [
            cityInput,
            el("button", {
              class: "btn", text: "保存",
              onclick: async () => {
                try {
                  await api.put("/api/settings", { home_city: cityInput.value.trim() || "青岛" });
                  ui.settings.home_city = cityInput.value.trim() || "青岛";
                  toast("已保存", "ok");
                } catch (err) {
                  toast(err.message, "error");
                }
              },
            }),
          ]),
        ]),
        switchRow("weather", "实时天气", "首页实况与助手查询 Open-Meteo"),
        switchRow("literature", "文献与百科", "维基百科与 Crossref 论文"),
        switchRow("datasource", "数据源检索", "按关键词返回公开数据源清单"),
        el("div", { class: "toolbar", style: "margin-top:10px" }, [
          el("button", {
            class: "btn primary", text: "测试联网",
            onclick: async (event) => {
              const button = event.currentTarget;
              button.disabled = true;
              button.textContent = "请求中…";
              try {
                const result = await api.get("/api/live/weather?force=1");
                if (!result.enabled) {
                  toast(result.reason || "联网已关闭", "error", 5000);
                } else {
                  const w = result.weather;
                  toast(`联网正常：${w.place.name} ${Number(w.temperature).toFixed(1)}°C，`
                    + `10m 风 ${Number(w.wind_speed_10m).toFixed(1)} m/s`, "ok", 5000);
                }
              } catch (err) {
                toast("联网失败：" + err.message, "error", 6000);
              } finally {
                button.disabled = false;
                button.textContent = "测试联网";
              }
            },
          }),
          el("span", { class: "small muted", text: "会真实请求一次 Open-Meteo" }),
        ]),
        el("p", { class: "small muted", style: "margin-top:8px",
          text: "开关立即生效：关闭后助手不再发起对应外部请求，页面其余功能不受影响。" }),
      ]);
    }

    function buildPrefsCard() {
      const theme = el("select", { class: "input" },
        THEMES.map((item) => option(item.id, item.label, ui.settings.theme || "dark")));
      const units = el("select", { class: "input" },
        WIND_UNITS.map((item) => option(item.id, item.label, ui.settings.units || "ms")));
      const save = el("button", { class: "btn primary", text: "保存外观与单位" });
      save.addEventListener("click", async () => {
        save.disabled = true;
        try {
          await api.put("/api/settings", { theme: theme.value, units: units.value });
          ui.settings.theme = theme.value;
          ui.settings.units = units.value;
          applyTheme(theme.value);
          setUnit(units.value);
          toast("已保存", "ok");
        } catch (err) {
          toast(err.message, "error");
        } finally {
          save.disabled = false;
        }
      });
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "外观与单位" }),
        el("div", { class: "form-row" }, [
          el("div", { class: "small muted", text: "主题" }), theme,
        ]),
        el("div", { class: "form-row" }, [
          el("div", { class: "small muted", text: "风速单位" }), units,
        ]),
        el("div", { class: "toolbar", style: "margin-top:10px" }, [save]),
        el("p", { class: "small muted", style: "margin-top:8px",
          text: "单位只影响显示，不改变存储的数据；切换后刷新图表生效。" }),
      ]);
    }

    function buildSecurityCard() {
      const box = el("div", { class: "card" });
      box.appendChild(el("h3", { class: "card-title", text: "两步验证（2FA）" }));
      const status = el("div", { class: "small muted",
        text: ui.totp?.enabled ? "已开启：登录时需要验证码。" : "未开启：建议开启，保护账号。" });
      box.appendChild(status);
      const code = el("input", { class: "input", placeholder: "6 位验证码", style: "max-width:180px" });
      const setupBtn = el("button", { class: "btn", text: "生成密钥" });
      const enableBtn = el("button", { class: "btn primary", text: "启用", disabled: true });
      const disableBtn = el("button", { class: "btn danger", text: "关闭", disabled: !ui.totp?.enabled });
      const output = el("pre", { class: "small mono", style: "white-space:pre-wrap" });
      setupBtn.addEventListener("click", async () => {
        try {
          const data = await api.post("/api/auth/2fa/setup", {});
          output.textContent = `密钥：${data.secret}\n\notpauth：${data.otpauth}\n\n恢复码（只显示一次）：\n${data.recovery.join("\n")}`;
          enableBtn.disabled = false;
          toast("已生成，请把密钥加入验证器", "ok", 5000);
        } catch (err) { toast(err.message, "error"); }
      });
      enableBtn.addEventListener("click", async () => {
        try {
          await api.post("/api/auth/2fa/enable", { code: code.value.trim() });
          toast("两步验证已开启", "ok");
          await reload();
        } catch (err) { toast(err.message, "error"); }
      });
      disableBtn.addEventListener("click", async () => {
        try {
          await api.post("/api/auth/2fa/disable", { code: code.value.trim() });
          toast("已关闭", "ok");
          await reload();
        } catch (err) { toast(err.message, "error"); }
      });
      box.appendChild(el("div", { class: "toolbar" }, [setupBtn, code, enableBtn, disableBtn]));
      box.appendChild(output);
      return box;
    }

    function buildWecomCard() {
      const input = el("input", { class: "input", value: ui.settings.wecom_webhook || "",
        placeholder: "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=..." });
      const test = el("button", { class: "btn primary", text: "发送测试" });
      test.addEventListener("click", async () => {
        test.disabled = true;
        try {
          await api.post("/api/notify/test", { webhook: input.value.trim(), save: true,
            text: "气象工作台：企业微信告警测试成功。" });
          toast("已发送到企业微信", "ok", 4500);
        } catch (err) { toast(err.message, "error", 5000); }
        finally { test.disabled = false; }
      });
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "企业微信告警" }),
        el("div", { class: "form-row" }, [el("div", { class: "small muted", text: "Webhook" }), input]),
        el("div", { class: "toolbar", style: "margin-top:10px" }, [test]),
        el("p", { class: "small muted", style: "margin-top:8px",
          text: "在群机器人里复制 Webhook；只允许 qyapi.weixin.qq.com 地址。" }),
      ]);
    }

    function buildPushCard() {
      const status = el("div", { class: "small muted", text: "浏览器推送需要 HTTPS（localhost 也可以）。" });
      const enable = el("button", { class: "btn primary", text: "启用推送" });
      const test = el("button", { class: "btn", text: "发送测试" });
      const disable = el("button", { class: "btn danger", text: "取消订阅" });
      enable.addEventListener("click", async () => {
        enable.disabled = true;
        try {
          if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
            throw new Error("当前浏览器不支持推送");
          }
          const permission = await Notification.requestPermission();
          if (permission !== "granted") throw new Error("你拒绝了通知权限");
          const key = await api.get("/api/push/key");
          const registration = await navigator.serviceWorker.ready;
          const subscription = await registration.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: urlBase64ToUint8Array(key.publicKey),
          });
          await api.post("/api/push/subscribe", { subscription });
          status.textContent = "推送已启用。";
          toast("已启用推送", "ok");
        } catch (err) {
          status.textContent = err.message;
          toast(err.message, "error", 5000);
        } finally { enable.disabled = false; }
      });
      test.addEventListener("click", async () => {
        try {
          await api.post("/api/push/test", { title: "气象工作台", body: "测试推送：低空风切变提醒。" });
          toast("已发送", "ok");
        } catch (err) { toast(err.message, "error", 5000); }
      });
      disable.addEventListener("click", async () => {
        try {
          await api.post("/api/push/unsubscribe", {});
          status.textContent = "已取消订阅。";
        } catch (err) { toast(err.message, "error"); }
      });
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "浏览器推送" }),
        el("div", { class: "toolbar" }, [enable, test, disable]),
        status,
      ]);
    }

    function urlBase64ToUint8Array(base64String) {
      const padding = "=".repeat((4 - base64String.length % 4) % 4);
      const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
      const raw = atob(base64);
      return Uint8Array.from([...raw].map((char) => char.charCodeAt(0)));
    }

    function buildBackupCard() {
      if (!ui.owner) {
        return el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: "备份与恢复" }),
          el("div", { class: "empty", text: "仅管理员（第一个注册的账号）可以执行备份与恢复。" }),
        ]);
      }
      if (ui.cloud) {
        return el("div", { class: "card" }, [
          el("h3", { class: "card-title", text: "备份与恢复" }),
          el("div", { class: "empty", text:
            "云模式（PostgreSQL）下，请在服务器上使用 pg_dump 备份数据库，并备份 /app/data 卷。" }),
          el("p", { class: "small muted", text: "具体命令见 deploy/README.md 第 6 节。" }),
        ]);
      }
      const rows = ui.backups.map((item) => el("div", { class: "backup-row" }, [
        el("div", {}, [
          el("div", { class: "small", text: item.name }),
          el("div", { class: "small muted", text: `${item.created_at.replace("T", " ")} · ${fmtBytes(item.size)} · ${item.kind}` }),
        ]),
        el("div", { class: "toolbar" }, [
          el("a", { class: "btn sm", href: `/api/backups/${encodeURIComponent(item.name)}/download`, download: item.name, text: "下载" }),
          el("button", { class: "btn sm", text: "恢复", onclick: () => restore(item) }),
          el("button", { class: "btn sm danger", text: "删除", onclick: () => remove(item) }),
        ]),
      ]));
      if (!rows.length) rows.push(el("div", { class: "empty", text: "还没有备份。" }));

      return el("div", { class: "card" }, [
        el("div", { class: "card-head" }, [
          el("h3", { class: "card-title", text: "备份与恢复" }),
          el("span", { class: "small muted", text: `备份目录占用 ${fmtBytes(ui.storage.backup_bytes)}` }),
        ]),
        el("div", { class: "backup-list" }, rows),
        el("p", { class: "small muted", style: "margin-top:8px",
          text: "恢复会覆盖当前数据，恢复前会自动再备份一份；AI Key 不会被覆盖。" }),
      ]);
    }

    function buildAboutCard() {
      const counts = ui.storage.counts || {};
      return el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "关于" }),
        el("div", { class: "stat-row" }, [
          stat("版本", ui.settings.app_version || "—"),
          stat("数据后端", ui.cloud ? "PostgreSQL" : "SQLite"),
          stat("数据集", String(counts.datasets || 0)),
          stat("计划", String(counts.plans || 0)),
          stat("应用", String(counts.apps || 0)),
          stat("工作流", String(counts.workflows || 0)),
          stat("数据占用", fmtBytes(ui.storage.total_bytes)),
        ]),
        el("div", { class: "small muted", style: "margin-top:10px",
          text: `数据目录：${ui.storage.data_dir}` }),
      ]);
    }

    async function createBackup() {
      if (ui.cloud) {
        toast("云模式请用 pg_dump 备份", "error");
        return;
      }
      try {
        const result = await api.post("/api/backup", {});
        toast(`已备份：${result.name}（${fmtBytes(result.size)}）`, "ok", 4000);
        await reload();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    async function restore(item) {
      const ok = await confirmDialog(
        "恢复备份",
        `将用「${item.name}」覆盖当前数据（数据集、计划、应用、工作流）。恢复前会自动备份当前状态。确定？`,
        "恢复",
      );
      if (!ok) return;
      try {
        const result = await api.post("/api/restore", { name: item.name });
        toast(`已恢复，恢复前备份：${result.pre_restore}`, "ok", 5000);
        setTimeout(() => location.reload(), 900);
      } catch (err) {
        toast(err.message, "error", 5000);
      }
    }

    async function remove(item) {
      const ok = await confirmDialog("删除备份", `确定删除「${item.name}」？`, "删除");
      if (!ok) return;
      try {
        await api.del(`/api/backups/${encodeURIComponent(item.name)}`);
        toast("已删除", "ok");
        await reload();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    try {
      await load();
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载失败：" + err.message }));
      return () => {};
    }
    draw();
    return () => {
      const modalRoot = document.getElementById("modalRoot");
      if (modalRoot) modalRoot.innerHTML = "";
    };
  },
};

function netKey(key) {
  return { weather: "net_weather", literature: "net_literature", datasource: "net_datasource" }[key];
}

function row(label, control) {
  return el("div", { class: "form-row" }, [
    el("div", { class: "small muted", text: label }),
    control,
  ]);
}

function stat(label, value) {
  return el("div", { class: "stat" }, [
    el("div", { class: "label", text: label }),
    el("div", { class: "value", text: value }),
  ]);
}

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}