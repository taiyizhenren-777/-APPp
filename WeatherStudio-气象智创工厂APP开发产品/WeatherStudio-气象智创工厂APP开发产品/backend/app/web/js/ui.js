export function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (key === "class") node.className = value;
    else if (key === "html") node.innerHTML = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else if (value !== undefined && value !== null && value !== false) {
      node.setAttribute(key, value === true ? "" : value);
    }
  }
  const list = Array.isArray(children) ? children : [children];
  for (const child of list) {
    if (child == null) continue;
    node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return node;
}

let toastTimer = null;
export function toast(message, type = "info", ms = 2600) {
  const node = document.getElementById("toast");
  if (!node) return;
  node.textContent = message;
  node.className = `toast show ${type}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    node.className = "toast";
  }, ms);
}

export function fmtBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[index]}`;
}

export function fmtTime(value) {
  if (!value) return "--";
  return String(value).replace("T", " ").slice(0, 19);
}

export function fmtNumber(value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return "--";
  return Number(value).toFixed(digits);
}

export function confirmDialog(title, text, okText = "确定", cancelText = "取消") {
  return new Promise((resolve) => {
    const root = document.getElementById("modalRoot");
    const mask = el("div", { class: "modal-mask" });
    const modal = el("div", { class: "modal" }, [
      el("h3", { text: title }),
      el("p", { text }),
      el("div", { class: "modal-actions" }, [
        el("button", {
          class: "btn",
          text: cancelText,
          onclick: () => close(false),
        }),
        el("button", {
          class: "btn primary",
          text: okText,
          onclick: () => close(true),
        }),
      ]),
    ]);
    mask.appendChild(modal);
    root.appendChild(mask);
    function close(value) {
      root.innerHTML = "";
      resolve(value);
    }
  });
}

export function openModal({ title, body, footer, width = "min(520px, 92vw)" }) {
  const root = document.getElementById("modalRoot");
  root.innerHTML = "";
  const mask = el("div", { class: "modal-mask" });
  const modal = el("div", { class: "modal" }, [
    el("h3", { text: title }),
    body,
    footer ? el("div", { class: "modal-actions" }, footer) : null,
  ]);
  modal.style.width = width;
  mask.appendChild(modal);
  root.appendChild(mask);
  const close = () => {
    root.innerHTML = "";
  };
  return { close, modal };
}

export function promptDialog(title, label, value = "") {
  return new Promise((resolve) => {
    const input = el("input", { class: "input", value });
    const { close } = openModal({
      title,
      body: el("div", { class: "field" }, [el("label", { text: label }), input]),
      footer: [
        el("button", { class: "btn", text: "取消", onclick: () => { close(); resolve(null); } }),
        el("button", {
          class: "btn primary",
          text: "确定",
          onclick: () => { const result = input.value.trim(); close(); resolve(result || null); },
        }),
      ],
    });
    input.focus();
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        const result = input.value.trim();
        close();
        resolve(result || null);
      }
    });
  });
}

export function pageShell(title, description, badge) {
  const head = el("div", { class: "page-head" }, [
    el("div", {}, [
      el("h2", { class: "page-title" }, [
        document.createTextNode(title),
        badge ? el("span", { class: `badge ${badge.cls || ""}`, text: badge.text }) : null,
      ]),
      description ? el("p", { class: "page-desc", text: description }) : null,
    ]),
  ]);
  return head;
}

export function skeleton(lines = 3) {
  return el("div", { class: "skeleton" }, Array.from({ length: lines }, () => el("span")));
}

export async function saveFile(content, filename, mime) {
  if (window.WeatherShell?.saveFile) {
    const saved = await window.WeatherShell.saveFile({ filename, mime, content });
    if (saved != null) toast("已保存 " + filename, "ok");
  } else {
    const url = URL.createObjectURL(new Blob([content], { type: mime + ";charset=utf-8" }));
    const link = el("a", { href: url, download: filename, hidden: true });
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    toast("已生成 " + filename, "ok");
  }
}
