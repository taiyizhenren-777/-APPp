// 极简 CDP 交互测试器：启动 Edge/Chrome headless，按步骤执行页面脚本，输出 JSON 结果。
// 用法：node cdp_runner.mjs '{"chrome":"...","port":9222,"steps":[...]}'
//
// 每个步骤可使用的字段（全部可选）：
//   nav      跳转地址
//   wait     导航后额外等待毫秒（仅保留给无法用条件表达的场景，脚本内等待优先）
//   wait_for 页面条件表达式，轮询直到为真；超时则本步骤失败并给出该表达式
//   eval     在页面执行的脚本（awaitPromise）；抛错或 wait_for 超时都会记为失败
//   expect   对 eval 返回值的断言表达式（表达式可用 v 引用返回值），失败时记入 error
//   shot     截图保存路径
// 输出：{ok, results:[{label, ok, value, error}], errors:[{label,step,type,message,location}]}
// 进程退出码：所有步骤成功为 0，否则为 1。

import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const cfg = JSON.parse(process.argv[2] || "{}");
const chromePath = cfg.chrome;
const port = cfg.port;
const steps = cfg.steps || [];
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "ws-cdp-"));

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const clip = (value, size = 4000) => String(value).slice(0, size);

if (!chromePath) {
  process.stdout.write(JSON.stringify({
    ok: false, results: [], errors: [{ step: -1, type: "config", message: "缺少 cfg.chrome" }],
  }));
  process.exit(2);
}

const chrome = spawn(chromePath, [
  "--headless=new",
  "--disable-gpu",
  "--no-first-run",
  "--no-default-browser-check",
  "--disable-extensions",
  "--disable-sync",
  "--disable-background-networking",
  "--no-proxy-server",
  "--remote-allow-origins=*",
  `--remote-debugging-port=${port}`,
  `--user-data-dir=${profile}`,
  "about:blank",
], { stdio: "ignore" });

const errors = [];
const results = [];
let currentStep = -1;

chrome.on("error", (err) => {
  errors.push({ step: currentStep, type: "process", message: String(err) });
});
chrome.on("exit", (code) => {
  if (results.length !== steps.length) {
    recordBrowserError({ message: `浏览器进程提前退出 code=${code}` }, "process");
  }
});

function killChrome() {
  try { chrome.kill(); } catch (err) { /* ignore */ }
}

async function waitForDevtools(timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let lastError = "";
  while (Date.now() < deadline) {
    if (chrome.exitCode !== null) break;
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await res.json();
      const page = list.find((item) => item.type === "page");
      if (page && page.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
    } catch (err) {
      lastError = String(err);
    }
    await sleep(120);
  }
  throw new Error(`浏览器 DevTools 未就绪（端口 ${port}，退出码 ${chrome.exitCode}，最后错误：${lastError || "无"}）`);
}

let ws;
let messageId = 0;
const pending = new Map();
let lastDialogText = "";

function send(method, params = {}, timeoutMs = 30000) {
  return new Promise((resolve, reject) => {
    const id = ++messageId;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`CDP 调用 ${method} 超时（${timeoutMs}ms）`));
    }, timeoutMs);
    pending.set(id, {
      resolve: (value) => { clearTimeout(timer); resolve(value); },
      reject: (err) => { clearTimeout(timer); reject(err); },
    });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

function recordBrowserError(message, type = "browser") {
  const entry = { step: currentStep, label: steps[currentStep]?.label || "", type, ...message };
  errors.push(entry);
}

async function evaluate(expression, { awaitPromise = true, userGesture = false, timeoutMs = 30000 } = {}) {
  const res = await send("Runtime.evaluate", {
    expression,
    awaitPromise,
    returnByValue: true,
    userGesture,
  }, timeoutMs);
  if (res.exceptionDetails) {
    const detail = res.exceptionDetails || {};
    const description = detail.exception?.description || detail.text || "执行异常";
    const line = detail.lineNumber != null ? ` (行 ${detail.lineNumber + 1})` : "";
    throw new Error(`页面脚本异常${line}：${description}`);
  }
  return res.result?.value;
}

/**
 * 轮询页面条件直到为真。用条件而不是固定睡眠，避免慢机器上的竞态。
 * 导航替换了旧页面时重新取执行上下文。页面条件自身的异常直接报告。
 */
async function waitFor(expression, timeoutMs = 15000, intervalMs = 100) {
  const deadline = Date.now() + timeoutMs;
  let last = "";
  let lastError = "";
  while (Date.now() < deadline) {
    try {
      const value = await evaluate(expression, { awaitPromise: true, timeoutMs: Math.max(1000, deadline - Date.now()) });
      last = value;
      lastError = "";
      if (value) return value;
    } catch (err) {
      lastError = String(err.message || err);
      if (!/Execution context was destroyed|Cannot find context with specified id/i.test(lastError)) {
        throw err;
      }
    }
    await sleep(intervalMs);
  }
  const detail = lastError ? `；最后一次异常：${clip(lastError, 500)}` : `；最后一次取值：${clip(JSON.stringify(last), 300)}`;
  throw new Error(`等待条件超时（${timeoutMs}ms）：${clip(expression, 400)}${detail}`);
}

async function goto(url, timeoutMs = 20000) {
  const navigated = await send("Page.navigate", { url }, timeoutMs);
  if (navigated.errorText) throw new Error(`导航失败 (${url})：${navigated.errorText}`);
  await waitFor("document.readyState === 'complete'", timeoutMs);
}

async function runStep(step, index) {
  currentStep = index;
  const label = step.label || "";
  if (step.nav) {
    await goto(step.nav);
    if (step.wait) await sleep(step.wait);
  }
  if (step.wait_for) {
    const timeout = step.timeout || 15000;
    await waitFor(step.wait_for, timeout);
  }
  if (step.eval) {
    const value = await evaluate(step.eval, { timeoutMs: step.timeout || 30000, userGesture: true });
    if (step.expect) {
      const ok = await evaluate(
        `(v => Boolean(${step.expect}))(${JSON.stringify(value === undefined ? null : value)})`,
      );
      if (!ok) {
        throw new Error(`断言未通过 (${clip(step.expect, 400)})；实际值：${clip(JSON.stringify(value), 1000)}`);
      }
    }
    results.push({ label, ok: true, value });
  } else {
    results.push({ label, ok: true, value: null });
  }
}

async function main() {
  const wsUrl = await waitForDevtools();
  ws = new WebSocket(wsUrl);
  ws.onerror = () => { /* onclose/open 会给出更具体错误 */ };
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = () => reject(new Error("WebSocket 连接失败（DevTools）"));
  });
  ws.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const entry = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) entry.reject(new Error(`${message.error.message}（code ${message.error.code}）`));
      else entry.resolve(message.result);
      return;
    }
    if (message.method === "Runtime.exceptionThrown") {
      const detail = message.params.exceptionDetails || {};
      recordBrowserError({
        message: detail.exception?.description || detail.text || "页面异常",
        location: detail.url ? `${detail.url}:${(detail.lineNumber ?? 0) + 1}` : "",
      }, "exception");
    }
    if (message.method === "Log.entryAdded") {
      const entry = message.params.entry || {};
      const url = entry.url || "";
      if (url.includes("favicon")) return;
      if (entry.level === "error") {
        recordBrowserError({
          message: entry.text || "console error",
          location: url ? `${url}:${entry.lineNumber ?? 0}` : "",
          source: entry.source || "",
        }, "log");
      }
    }
    if (message.method === "Runtime.consoleAPICalled" && message.params.type === "error") {
      const args = message.params.args || [];
      const text = args.map((item) => item.value ?? item.description ?? item.type).join(" ");
      recordBrowserError({ message: text || "console.error" }, "console");
    }
    if (message.method === "Inspector.targetCrashed") {
      recordBrowserError({ message: "渲染进程崩溃 targetCrashed" }, "process");
    }
    if (message.method === "Page.javascriptDialogOpening") {
      lastDialogText = message.params.message || "";
      recordBrowserError({ message: `未预期的对话框：${lastDialogText}` }, "dialog");
      send("Page.handleJavaScriptDialog", { accept: false }).catch(() => {});
    }
  };
  ws.onclose = () => {
    if (results.length !== steps.length) {
      recordBrowserError({ message: "DevTools WebSocket 意外关闭" }, "process");
    }
  };

  await send("Runtime.enable");
  await send("Page.enable");
  await send("Log.enable");
  await send("Inspector.enable").catch(() => {});
  if (cfg.cookie) {
    await send("Network.enable");
    const set = await send("Network.setCookie", {
      name: "ws_session",
      value: cfg.cookie,
      url: cfg.origin || "http://127.0.0.1",
      path: "/",
      httpOnly: true,
    });
    if (set.success === false) throw new Error("设置会话 Cookie ws_session 失败");
  }
  if (cfg.viewport) {
    await send("Emulation.setDeviceMetricsOverride", {
      width: cfg.viewport.width || 1600,
      height: cfg.viewport.height || 1000,
      deviceScaleFactor: 1,
      mobile: false,
    });
  }
  if (cfg.mobile) {
    await send("Emulation.setDeviceMetricsOverride", {
      width: cfg.mobile.width || 390,
      height: cfg.mobile.height || 844,
      deviceScaleFactor: 2,
      mobile: true,
    });
    await send("Emulation.setTouchEmulationEnabled", { enabled: true });
  }

  for (let index = 0; index < steps.length; index += 1) {
    const step = steps[index];
    const label = step.label || `step-${index + 1}`;
    try {
      await runStep(step, index);
    } catch (err) {
      results.push({ label, ok: false, error: clip(err && err.message ? err.message : String(err)) });
    }
    try {
      if (step.shot) {
        const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
        fs.mkdirSync(path.dirname(path.resolve(step.shot)), { recursive: true });
        fs.writeFileSync(step.shot, Buffer.from(shot.data, "base64"));
      }
    } catch (err) {
      results.push({ label: `${label}#shot`, ok: false, error: "截图失败：" + String(err) });
    }
    if (step.post_wait) await sleep(step.post_wait);
  }

  const ok = results.every((item) => item.ok) && errors.length === 0;
  process.stdout.write(JSON.stringify({ ok, results, errors }));
  return ok ? 0 : 1;
}

function cleanup() {
  try { ws?.close(); } catch (err) { /* ignore */ }
  killChrome();
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch (err) { /* ignore */ }
}

main().then(async (code) => {
  await sleep(100);
  cleanup();
  process.exit(code);
}).catch(async (err) => {
  recordBrowserError({ message: clip(err && err.message ? err.message : String(err), 4000) }, "runner");
  process.stdout.write(JSON.stringify({ ok: false, results, errors }));
  await sleep(100);
  cleanup();
  process.exit(1);
});
