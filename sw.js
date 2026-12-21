/**
 * Service Worker：線上版／手機版離線也能用（先用快取、背景更新）。
 * 改版時 CACHE 名稱跟著 js/version.js 一起改，舊快取會被清掉。
 */
const CACHE = 'hp-0.9.0';
const CORE = [
  './',
  'index.html',
  'manifest.webmanifest',
  'favicon.ico',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'icons/favicon-32.png',
  'css/app.css',
  'js/app.js',
  'js/fmt.js',
  'js/guide.js',
  'js/lessons.js',
  'js/local.js',
  'js/platform.js',
  'js/ui.js',
  'js/version.js',
  'js/worldmap.js',
  'js/pages/admin.js',
  'js/pages/antivirus.js',
  'js/pages/apps.js',
  'js/pages/clean.js',
  'js/pages/guard.js',
  'js/pages/home.js',
  'js/pages/honey.js',
  'js/pages/learn.js',
  'js/pages/map.js',
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.endsWith('version.json')) return;
  e.respondWith(fetch(e.request).then((resp) => {
    if (resp.ok) { const copy = resp.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); }
    return resp;
  }).catch(() => caches.match(e.request).then((r) => r || caches.match('index.html'))));
});
