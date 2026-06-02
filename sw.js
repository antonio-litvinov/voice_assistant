const CACHE_NAME = "home-voice-cache-v2";
const APP_ASSETS = ["./", "./index.html", "./devices.html", "./settings.html", "./styles.css", "./app.js", "./manifest.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_ASSETS)),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== CACHE_NAME)
          .map((key) => caches.delete(key)),
      ),
    ),
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") {
    return;
  }

  const requestUrl = new URL(event.request.url);
  const isAppAsset =
    requestUrl.origin === self.location.origin &&
    (APP_ASSETS.includes(requestUrl.pathname === "/" ? "./" : `.${requestUrl.pathname}`) ||
      requestUrl.pathname === "/" ||
      requestUrl.pathname.endsWith(".html") ||
      requestUrl.pathname.endsWith(".css") ||
      requestUrl.pathname.endsWith(".js"));

  event.respondWith(
    (async () => {
      if (isAppAsset) {
        try {
          const fresh = await fetch(event.request);
          const cache = await caches.open(CACHE_NAME);
          cache.put(event.request, fresh.clone());
          return fresh;
        } catch (error) {
          const cached = await caches.match(event.request);
          return cached || caches.match("./index.html");
        }
      }

      const cached = await caches.match(event.request);
      if (cached) {
        return cached;
      }

      return fetch(event.request).catch(() => caches.match("./index.html"));
    })(),
  );
});
