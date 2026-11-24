import * as api from "./api.js";
import { state } from "./store.js";
import { el, escapeHtml, toast } from "./ui.js";

let initialized = false;
let busy = false;
let statusNode = null;

const CHIPS = [
  "分析当前数据",
  "青岛现在风速",
  "帮我导入青岛风温数据并分析",
  "帮我找风速公开数据源",
];

function currentPage() {
  const raw = (location.hash || "#/home").slice(1);
  return raw.split("?")[0];
}

function renderMarkdown(text, sources = []) {
  return escapeHtml(text)
    .replace(/^### (.*)$/gm, "<strong>$1</strong>")
    .replace(/^## (.*)$/gm, "<strong>$1</strong>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/\n/g, "<br>")
    .replace(/\[(\d+)\]/g, (match, number) => {
      const source = sources[Number(number) - 1];
      if (!source || !/^https?:\/\//i.test(source.url)) return match;
      return `<a class="cite" href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer">[${number}]</a>`;
    });
}

function typeWriter(node, text, finalHtml, done) {
  const value = String(text || "");
  let index = 0;
  node.textContent = "";
  const timer = setInterval(() => {
    index = Math.min(value.length, index + 8);
    node.textContent = value.slice(0, index);
    if (index >= value.length) {
      clearInterval(timer);
      node.innerHTML = finalHtml;
      if (done) done();
    }
  }, 16);
  return () => clearInterval(timer);
}

export async function initAssistant() {
  if (initialized) return;
  initialized = true;

  const aside = document.getElementById("assistant");
  const messages = el("div", { class: "agent-messages", id: "agentMessages" });
  const chips = el("div", { class: "agent-chips" }, CHIPS.map((text) =>
    el("button", { class: "chip2", text, onclick: () => send(text) })));
  const input = el("textarea", { rows: "2", placeholder: "问数据、换图、找资料；Enter 发送，Shift+Enter 换行" });
  const sendBtn = el("button", { class: "btn primary", text: "发送" });

  statusNode = el("span", { class: "badge", text: "离线可用" });

  const head = el("div", { class: "assistant-head" }, [
    el("div", { class: "assistant-title" }, [el("span", { text: "AI 助手" }), statusNode]),
    el("button", {
      class: "icon-btn", text: "×", title: "收起",
      onclick: () => aside.classList.add("collapsed"),
    }),
  ]);

  sendBtn.addEventListener("click", () => send());
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  });

  aside.innerHTML = "";
  aside.appendChild(head);
  aside.appendChild(messages);
  aside.appendChild(chips);
  aside.appendChild(el("div", { class: "assistant-input" }, [input, sendBtn]));

  async function send(text) {
    if (busy) return;
    const message = String(text || input.value || "").trim();
    if (!message) return;
    input.value = "";
    const page = currentPage();
    const observed = state.observation?.page === page ? state.observation : null;
    appendUser(message, observed);
    const thinking = appendThinking();
    busy = true;
    sendBtn.disabled = true;
    try {
      const result = await api.post("/api/agent/chat", {
        message,
        page,
        dataset_id: observed?.dataset_id || state.bootstrap?.current_dataset?.id || null,
        selection: observed ? { frame: observed.frame, height: observed.height } : null,
      }, { timeout: 120000 });
      thinking.remove();
      appendAssistant(result);
      setStatus(result.offline ? "本地规则整理" : "模型回答");
    } catch (err) {
      thinking.remove();
      messages.appendChild(el("div", { class: "msg assistant error" }, [
        el("div", { class: "msg-body", text: "出错了：" + err.message }),
      ]));
      toast(err.message, "error");
    } finally {
      busy = false;
      sendBtn.disabled = false;
      messages.scrollTop = messages.scrollHeight;
    }
  }

  function appendUser(text, observed) {
    messages.appendChild(el("div", { class: "msg user" }, [
      el("div", { class: "msg-meta", text: observed ? `我 · ${observed.time} · ${observed.height} m` : "我" }),
      el("div", { class: "msg-body", text }),
    ]));
    messages.scrollTop = messages.scrollHeight;
  }

  function appendThinking() {
    const node = el("div", { class: "msg assistant thinking" }, [
      el("div", { class: "msg-meta", text: "助手" }),
      el("div", { class: "msg-body", text: "正在分析…" }),
    ]);
    messages.appendChild(node);
    messages.scrollTop = messages.scrollHeight;
    return node;
  }

  function appendAssistant(result, restore = false) {
    const body = el("div", { class: "msg-body" });
    const node = el("div", { class: "msg assistant" }, [
      el("div", { class: "msg-meta", text: "助手" + (result.offline ? " · 本地规则" : "") }),
      body,
    ]);
    const html = renderMarkdown(result.reply || "", result.sources || []);
    if (restore) body.innerHTML = html;
    else typeWriter(body, result.reply || "", html);
    if (result.tools && result.tools.length) {
      node.appendChild(el("div", { class: "msg-tools", text: "用到：" + result.tools.join("、") }));
    }
    if (result.sources && result.sources.length) {
      const sources = el("div", { class: "msg-sources" }, result.sources.slice(0, 6).map((source) => {
        if (source.kind === "frame" && source.url.startsWith("#/cockpit?")) {
          return el("a", { href: source.url, text: "回到观测 · " + source.title, onclick: () => {
            if (location.hash === source.url) window.dispatchEvent(new Event("hashchange"));
            if (matchMedia("(max-width: 900px)").matches) aside.classList.add("collapsed");
          } });
        }
        return /^https?:\/\//i.test(source.url)
          ? el("a", { href: source.url, target: "_blank", rel: "noopener noreferrer", text: source.title })
          : el("span", { text: source.title });
      }));
      node.appendChild(sources);
    }
    messages.appendChild(node);
    messages.scrollTop = messages.scrollHeight;
  }

  function setStatus(text) {
    if (statusNode) statusNode.textContent = text;
  }

  try {
    const history = await api.get("/api/chat/history?limit=20");
    for (const item of history.items || []) {
      if (item.role === "user") {
        messages.appendChild(el("div", { class: "msg user" }, [
          el("div", { class: "msg-meta", text: "我" }),
          el("div", { class: "msg-body", text: item.content }),
        ]));
      } else {
        appendAssistant({ reply: item.content, sources: item.sources }, true);
      }
    }
    messages.scrollTop = messages.scrollHeight;
  } catch (err) {
    /* 历史加载失败不影响使用 */
  }

  try {
    const config = await api.get("/api/settings");
    const llm = config.llm || {};
    const net = llm.network || {};
    const netAny = Boolean(net.weather || net.literature || net.datasource || net.search);
    const aiReady = Boolean(llm.ready || llm.has_key || llm.backend === "ollama");
    if (aiReady && netAny) setStatus("已配置模型 · 联网工具已开启");
    else if (aiReady) setStatus("已配置模型 · 联网工具已关闭");
    else if (netAny) setStatus("本地规则 · 联网工具已开启");
    else setStatus("离线可用");
  } catch (err) {
    setStatus("离线可用");
  }
}

export function focusAssistant() {
  document.getElementById("assistant")?.classList.remove("collapsed");
  const input = document.querySelector("#assistant textarea");
  if (!input) return;
  if (!input.value && state.observation?.page === currentPage()) {
    input.value = "解释我选中的时次和高度，并列出能复核的读数。";
  }
  input.focus();
}
