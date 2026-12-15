const CACHE = "weather-studio-3.3.0-r7";
const ASSETS = [
  "/",
  "/css/app.css",
  "/css/theme.css",
  "/css/studio.css",
  "/css/workspace.css",
  "/icons/mark.svg",
  "/icons/station.webp",
  "/js/app.js",
  "/js/api.js",
  "/js/assistant.js",
  "/js/auth.js",
  "/js/router.js",
  "/js/routes.js",
  "/js/store.js",
  "/js/studio-engine.js",
  "/js/studio-curtain.js",
  "/js/studio-surface.js",
  "/js/studio-lab.js",
  "/js/studio-replay.js",
  "/js/component-catalog.js",
  "/js/component-view.js",
  "/js/studio-export.js",
  "/js/studio-verification.js",
  "/js/pages/studio.js",
  "/js/prefs.js",
  "/js/charts/wind3d.js",
  "/js/pages/docs.js",
  "/js/ui.js",
  "/js/charts/core.js",
  "/js/pages/home.js",
  "/js/pages/plan.js",
  "/js/pages/cockpit.js",
  "/js/pages/bizapp.js",
  "/js/pages/datasets.js",
  "/js/pages/generate.js",
  "/js/pages/components.js",
  "/js/pages/workflow.js",
  "/js/pages/preview.js",
  "/js/pages/logs.js",
  "/js/pages/settings.js",
  "/js/pages/net.js",
  "/js/pages/search.js",
  "/manifest.webmanifest",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/icons/apple-touch-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key.startsWith("weather-studio-") && key !== CACHE).map((key) => caches.delete(key)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  const isCode = url.pathname === "/" || url.pathname.endsWith(".html")
    || url.pathname.startsWith("/js/") || url.pathname.startsWith("/css/");
  if (isCode) {
    event.respondWith(fetch(request).then((response) => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy));
      }
      return response;
    }).catch(() => caches.match(request).then((cached) => cached || caches.match("/"))));
    return;
  }
  event.respondWith(caches.match(request).then((cached) => cached || fetch(request)));
});


self.addEventListener("push", (event) => {
  let data = { title: "气象工作台", body: "有新的气象提醒", url: "/#/home" };
  try { data = Object.assign(data, event.data.json()); } catch (err) {}
  event.waitUntil(self.registration.showNotification(data.title, {
    body: data.body,
    icon: "/icons/icon-192.png",
    badge: "/icons/icon-192.png",
    data: { url: data.url || "/#/home" },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/#/home";
  event.waitUntil(clients.matchAll({ type: "window" }).then((list) => {
    for (const client of list) {
      if ("focus" in client) return client.focus();
    }
    return clients.openWindow(url);
  }));
});
