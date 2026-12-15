import { markSaved } from "./store.js";

async function request(method, path, body, options = {}) {
  const headers = {};
  let payload;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const controller = new AbortController();
  const timeout = options.timeout || (body instanceof FormData ? 300000 : 30000);
  const timer = setTimeout(() => controller.abort(), timeout);
  let res;
  try {
    res = await fetch(path, { method, headers, body: payload, signal: controller.signal });
  } catch (err) {
    const error = new Error(err && err.name === "AbortError"
      ? "请求超时，请检查网络后重试" : "连不上服务器，请检查网络或稍后重试");
    error.code = err && err.name === "AbortError" ? "timeout" : "network";
    throw error;
  } finally { clearTimeout(timer); }
  let json;
  try { json = await res.json(); }
  catch (err) {
    const error = new Error(`接口返回异常（HTTP ${res.status}）`);
    error.status = res.status;
    throw error;
  }
  if (!json.ok) {
    const code = json.error && json.error.code;
    if (code === "db_healing" && !options._retried) {
      await new Promise((r) => setTimeout(r, 800));
      return request(method, path, body, { ...options, _retried: true });
    }
    const error = new Error((json.error && json.error.message) || "请求失败");
    error.code = code || "api_error"; error.status = res.status;
    throw error;
  }
  if (method !== "GET" && !["/api/studio/compile", "/api/workflows/run", "/api/datasets/preview", "/api/settings/test-llm"].includes(path)) markSaved();
  return json.data;
}

export const get = (path) => request("GET", path);
export const post = (path, body, options) => request("POST", path, body === undefined ? {} : body, options);
export const put = (path, body) => request("PUT", path, body === undefined ? {} : body);
export const patch = (path, body) => request("PATCH", path, body === undefined ? {} : body);
export const del = (path) => request("DELETE", path);
export const upload = (path, formData) => request("POST", path, formData, { timeout: 300000 });
