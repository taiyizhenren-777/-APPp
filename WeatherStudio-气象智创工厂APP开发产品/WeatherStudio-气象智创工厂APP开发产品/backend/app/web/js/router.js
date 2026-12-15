import { escapeHtml } from "./ui.js";
import { ROUTES } from "./routes.js";

let activeCleanup = null;
let renderToken = 0;

export function parseLocation() {
  const raw = (location.hash || "#/studio").slice(1);
  const [pathPart, queryPart = ""] = raw.split("?");
  const path = pathPart || "/studio";
  const params = {};
  new URLSearchParams(queryPart).forEach((value, key) => {
    params[key] = value;
  });
  return { path, params };
}

export function activeRoute() {
  const { path } = parseLocation();
  return ROUTES.find((route) => route.path === path) || ROUTES[0];
}

export async function render() {
  const token = ++renderToken;
  const { path, params } = parseLocation();
  const route = ROUTES.find((item) => item.path === path) || ROUTES[0];
  const view = document.getElementById("view");
  if (!view) return;

  if (typeof activeCleanup === "function") {
    try {
      await activeCleanup();
    } catch (err) {
      console.warn("cleanup failed", err);
    }
    activeCleanup = null;
  }
  if (token !== renderToken) return;

  const progress = document.getElementById("routeProgress");
  if (progress) {
    progress.className = "route-progress active";
  }
  view.innerHTML = "";
  view.dataset.page = route.path;
  window.scrollTo(0, 0);
  document.title = `${route.title} · 气象智创工厂`;

  try {
    const cleanup = await route.page.mount(view, { params, route });
    if (token !== renderToken) {
      if (typeof cleanup === "function") { try { await cleanup(); } catch (err) { console.warn(err); } }
      return;
    }
    activeCleanup = typeof cleanup === "function" ? cleanup : null;
    view.classList.remove("page-enter");
    void view.offsetWidth;
    view.classList.add("page-enter");
    if (progress) {
      progress.className = "route-progress done";
      setTimeout(() => { progress.className = "route-progress"; }, 260);
    }
  } catch (err) {
    console.error(err);
    view.innerHTML = `<div class="page-error">页面加载失败：${escapeHtml(err.message)}</div>`;
  }

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    const active = btn.dataset.path === route.path;
    btn.classList.toggle("active", active);
    if (active) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  document.querySelectorAll(".bottom-btn").forEach((btn) => {
    const active = btn.id === "bottomMore"
      ? !document.querySelector(`.bottom-btn[data-path="${route.path}"]`) : btn.dataset.path === route.path;
    btn.classList.toggle("active", active);
    if (active) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
}

export function navigate(path, params) {
  const search = params ? "?" + new URLSearchParams(params).toString() : "";
  const next = "#" + path + search;
  if (location.hash === next) {
    render();
  } else {
    location.hash = next;
  }
}
