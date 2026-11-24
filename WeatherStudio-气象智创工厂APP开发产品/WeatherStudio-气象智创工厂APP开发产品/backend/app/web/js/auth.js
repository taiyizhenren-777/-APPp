import * as api from "./api.js";
import { el } from "./ui.js";

export function showAuth(onSuccess) {
  document.body.classList.add("auth-mode");
  const existing = document.getElementById("authScreen");
  if (existing) existing.remove();

  let mode = "login";

  const username = el("input", {
    class: "input", id: "authUser", placeholder: "用户名", autocomplete: "username",
  });
  const password = el("input", {
    class: "input", type: "password", id: "authPass", placeholder: "密码",
    autocomplete: "current-password",
  });
  const code = el("input", { class: "input hidden", id: "authCode",
    placeholder: "两步验证码 / 恢复码", autocomplete: "one-time-code" });
  const error = el("div", { class: "auth-error" });
  let challenge = "";
  const submit = el("button", { class: "btn primary auth-submit", text: "登录" });
  const hint = el("p", {
    class: "auth-hint",
    text: "首次使用请注册；第一个账号会成为管理员，并接管本机已有数据。",
  });

  const loginTab = el("button", { class: "auth-tab active", text: "登录" });
  const registerTab = el("button", { class: "auth-tab", text: "注册" });

  function setMode(next) {
    mode = next;
    loginTab.classList.toggle("active", mode === "login");
    registerTab.classList.toggle("active", mode === "register");
    submit.textContent = mode === "login" ? "登录" : "注册并进入";
    password.autocomplete = mode === "login" ? "current-password" : "new-password";
    error.textContent = "";
  }

  loginTab.addEventListener("click", () => setMode("login"));
  registerTab.addEventListener("click", () => setMode("register"));

  async function do2fa() {
    const value = code.value.trim();
    if (!value) { error.textContent = "请输入两步验证码"; return; }
    submit.disabled = true;
    submit.textContent = "验证中…";
    try {
      const result = await api.post("/api/auth/login/2fa", { challenge, code: value });
      if (onSuccess) await onSuccess(result.user);
      else location.reload();
    } catch (err) {
      error.textContent = err.message;
      submit.disabled = false;
      submit.textContent = "验证并登录";
    }
  }

  async function doSubmit() {
    if (challenge) { await do2fa(); return; }
    const name = username.value.trim();
    const pass = password.value;
    if (!name || !pass) {
      error.textContent = "请填写用户名和密码";
      return;
    }
    submit.disabled = true;
    submit.textContent = mode === "login" ? "登录中…" : "注册中…";
    try {
      const endpoint = mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const result = await api.post(endpoint, { username: name, password: pass });
      if (result.twofa_required) {
        challenge = result.challenge;
        code.classList.remove("hidden");
        submit.textContent = "验证并登录";
        submit.disabled = false;
        code.focus();
        return;
      }
      if (onSuccess) {
        await onSuccess(result.user);
      } else {
        location.reload();
      }
    } catch (err) {
      error.textContent = err.message;
      submit.disabled = false;
      submit.textContent = mode === "login" ? "登录" : "注册并进入";
    }
  }

  submit.addEventListener("click", doSubmit);
  password.addEventListener("keydown", (event) => {
    if (event.key === "Enter") doSubmit();
  });
  code.addEventListener("keydown", (event) => {
    if (event.key === "Enter") do2fa();
  });

  const screen = el("div", { class: "auth-screen", id: "authScreen" }, [
    el("div", { class: "auth-rings" }, [
      el("span", { class: "ring r1" }),
      el("span", { class: "ring r2" }),
      el("span", { class: "ring r3" }),
    ]),
    el("div", { class: "auth-card" }, [
      el("div", { class: "auth-logo", text: "气" }),
      el("h1", { class: "auth-title", text: "气象工作台" }),
      el("p", { class: "auth-sub", text: "Radar-grade weather workspace" }),
      el("div", { class: "auth-tabs" }, [loginTab, registerTab]),
      el("div", { class: "auth-fields" }, [username, password, code]),
      error,
      submit,
      hint,
    ]),
  ]);
  document.body.appendChild(screen);
  setTimeout(() => username.focus(), 100);
}