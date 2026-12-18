/* The service worker (Plan §26.1) — the PWA shell.
 *
 * The terminal installs on the phone: the shell (HTML/CSS/JS) is cached
 * so the kill switch opens instantly, even on a bad connection. The API
 * is ALWAYS network-first — no offline trading, no queued orders, no
 * cached positions shown as live (§55.6: staleness is a state, not a
 * default). If the network is gone, the kill-switch POST fails loudly:
 * D8's switch is real state on the platform, and pretending to flip it
 * offline would be the one dishonest thing this app could do.
 */

const SHELL_CACHE = "chronos-shell-v1";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(["/trade", "/kill"])),
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== SHELL_CACHE).map((k) => caches.delete(k))),
    ),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.pathname.startsWith("/api/")) {
    return; // the API never serves from cache; non-GETs are never cached
  }
  event.respondWith(
    fetch(event.request)
      .then((resp) => {
        const copy = resp.clone();
        caches.open(SHELL_CACHE).then((cache) => cache.put(event.request, copy));
        return resp;
      })
      .catch(() => caches.match(event.request, { ignoreSearch: true })),
  );
});
