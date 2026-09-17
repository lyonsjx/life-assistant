const CACHE_VERSION = "fitness-planner-shell-v5";
const APP_SHELL = ["/", "/today", "/index.html", "/manifest.webmanifest", "/favicon.svg", "/icons/icon-192.svg", "/icons/icon-512.svg", "/icons/maskable.svg"];
const API_PREFIXES = [
  "/assistant",
  "/calendar",
  "/core",
  "/dashboard",
  "/finance",
  "/fitness",
  "/habits",
  "/housework",
  "/inbox",
  "/insights",
  "/meals",
  "/reminders",
  "/scheduling",
  "/settings",
  "/tasks",
  "/weekly-review"
];

function isApiRequest(url) {
  // The self-hosted frontend proxies every API call below /api. Keep those
  // responses out of the app-shell cache so Planner data is always live.
  if (url.pathname === "/api" || url.pathname.startsWith("/api/")) return true;
  return API_PREFIXES.some((prefix) => url.pathname === prefix || url.pathname.startsWith(`${prefix}/`));
}

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_VERSION).then((cache) => cache.addAll(APP_SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE_VERSION).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || isApiRequest(url)) return;

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const clone = response.clone();
          caches.open(CACHE_VERSION).then((cache) => cache.put("/index.html", clone));
          return response;
        })
        .catch(() => caches.match("/index.html"))
    );
    return;
  }

  event.respondWith(
    caches.match(request).then((cached) => {
      const network = fetch(request)
        .then((response) => {
          if (response.ok) {
            const clone = response.clone();
            caches.open(CACHE_VERSION).then((cache) => cache.put(request, clone));
          }
          return response;
        })
        .catch(() => cached);
      return cached || network;
    })
  );
});
