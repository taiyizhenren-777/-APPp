// 极简 CDP 交互测试器：启动 Chrome headless，执行一串页面脚本，输出 JSON 结果。
// 用法：node cdp_runner.mjs '{"chrome":"...","port":9222,"steps":[...]}'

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

const chrome = spawn(chromePath, [
  "--headless=new",
  "--disable-gpu",
  "--no-first-run",
  "--no-default-browser-check",
  "--disable-extensions",
  "--remote-allow-origins=*",
  `--remote-debugging-port=${port}`,
  `--user-data-dir=${profile}`,
  "about:blank",
], { stdio: "ignore" });

const errors = [];
const results = [];

function killChrome() {
  try { chrome.kill(); } catch (err) { /* ignore */ }
}

async function waitForDevtools(timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await res.json();
      const page = list.find((item) => item.type === "page");
      if (page && page.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
    } catch (err) { /* retry */ }
    await sleep(120);
  }
  throw new Error("Chrome DevTools 未就绪");
}

let ws;
let messageId = 0;
const pending = new Map();

function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++messageId;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function main() {
  const wsUrl = await waitForDevtools();
  ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = () => reject(new Error("WebSocket 连接失败"));
  });
  ws.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const entry = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) entry.reject(new Error(message.error.message));
      else entry.resolve(message.result);
      return;
    }
    if (message.method === "Runtime.exceptionThrown") {
      const detail = message.params.exceptionDetails || {};
      errors.push(detail.exception?.description || detail.text || "页面异常");
    }
    if (message.method === "Log.entryAdded") {
      const entry = message.params.entry || {};
      const url = entry.url || "";
      if (url.includes("favicon")) return;
      if (entry.level === "error") errors.push(entry.text || "console error");
    }
  };

  await send("Runtime.enable");
  await send("Page.enable");
  await send("Log.enable");
  if (cfg.cookie) {
    await send("Network.enable");
    await send("Network.setCookie", {
      name: "ws_session",
      value: cfg.cookie,
      url: cfg.origin || "http://127.0.0.1",
      path: "/",
      httpOnly: true,
    });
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

  async function goto(url) {
    await send("Page.navigate", { url });
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      try {
        const res = await send("Runtime.evaluate", {
          expression: "document.readyState",
          returnByValue: true,
        });
        if (res.result?.value === "complete") break;
      } catch (err) { /* retry */ }
      await sleep(120);
    }
    await sleep(250);
  }

  for (const step of steps) {
    const label = step.label || "";
    try {
      if (step.nav) {
        await goto(step.nav);
        if (step.wait) await sleep(step.wait);
      }
      if (step.eval) {
        const res = await send("Runtime.evaluate", {
          expression: step.eval,
          awaitPromise: true,
          returnByValue: true,
          userGesture: true,
        });
        if (res.exceptionDetails) {
          const description = res.exceptionDetails.exception?.description
            || res.exceptionDetails.text || "执行异常";
          results.push({ label, ok: false, error: description });
          continue;
        }
        results.push({ label, ok: true, value: res.result?.value });
      }
      if (step.shot) {
        const shot = await send("Page.captureScreenshot", { format: "png" });
        fs.writeFileSync(step.shot, Buffer.from(shot.data, "base64"));
      }
      if (step.wait) await sleep(step.wait);
    } catch (err) {
      results.push({ label, ok: false, error: String(err) });
    }
  }

  const output = { results, errors };
  process.stdout.write(JSON.stringify(output));
  killChrome();
  await sleep(100);
  process.exit(0);
}

main().catch(async (err) => {
  process.stdout.write(JSON.stringify({ results, errors: errors.concat([String(err)]) }));
  killChrome();
  await sleep(100);
  process.exit(1);
});