/* Service worker for static widget assets and safe runtime caching. */

const CACHE_VERSION = 'v4';
const STATIC_CACHE = `knotbase-static-${CACHE_VERSION}`;
const RUNTIME_CACHE = `knotbase-runtime-${CACHE_VERSION}`;
const PRECACHE_URLS = ['/', '/index.html', '/chatbot-widget.js', '/index.css'];
const CDN_HOSTS = new Set(['cdn.jsdelivr.net', 'huggingface.co']);

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((cacheNames) => Promise.all(
        cacheNames
          .filter((cacheName) => ![STATIC_CACHE, RUNTIME_CACHE].includes(cacheName))
          .map((cacheName) => caches.delete(cacheName))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // Chat is an SSE POST. Leaving every non-GET request alone also keeps forms,
  // uploads, and other mutations out of the caches.
  if (request.method !== 'GET') return;
  if (url.origin !== self.location.origin && !isCdnRequest(url)) return;

  if (isStaticAsset(url)) {
    event.respondWith(cacheFirst(request));
    return;
  }

  if (isRuntimeApiRequest(url)) {
    event.respondWith(networkFirst(request, RUNTIME_CACHE));
    return;
  }

  if (isCdnRequest(url)) {
    event.respondWith(networkFirst(request, RUNTIME_CACHE, true));
  }
});

function isCdnRequest(url) {
  return Array.from(CDN_HOSTS).some((host) => url.hostname === host || url.hostname.endsWith(`.${host}`));
}

function isStaticAsset(url) {
  return url.origin === self.location.origin
    && (url.pathname === '/' || url.pathname === '/index.html'
      || /\.(?:js|css|html|png|jpe?g|gif|svg|ico|woff2?|ttf|eot)$/i.test(url.pathname));
}

function isRuntimeApiRequest(url) {
  return url.origin === self.location.origin
    && (url.pathname.includes('/api/') || url.pathname.includes('/knowledge/'));
}

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;

  try {
    const response = await fetch(request);
    await putIfCacheable(STATIC_CACHE, request, response);
    return response;
  } catch (error) {
    if (request.mode === 'navigate') {
      return (await caches.match('/index.html')) || offlineResponse();
    }
    throw error;
  }
}

async function networkFirst(request, cacheName, external = false) {
  try {
    const response = await fetch(request);
    await putIfCacheable(cacheName, request, response);
    return response;
  } catch (error) {
    return (await caches.match(request)) || offlineResponse(external ? 'External resource unavailable offline' : 'Offline');
  }
}

async function putIfCacheable(cacheName, request, response) {
  if (!response || response.status !== 200 || response.type === 'error') return;
  const cache = await caches.open(cacheName);
  await cache.put(request, response.clone());
}

function offlineResponse(message = 'Offline') {
  return new Response(message, { status: 503, statusText: message });
}
