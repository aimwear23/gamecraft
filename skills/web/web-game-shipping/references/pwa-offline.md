# PWA and offline play for a web game

Use this for games you host yourself (GitHub Pages, Netlify, your own domain). On itch.io the game runs inside an
iframe on a separate domain; a service worker there is unreliable and installing it as an app is not possible, so
skip this section for itch-only releases.

## 1. Web app manifest

`public/manifest.webmanifest` (names, colours and orientation come from the user's game):

```json
{
  "name": "Game Title",
  "short_name": "Game",
  "start_url": "./",
  "scope": "./",
  "display": "fullscreen",
  "orientation": "landscape",
  "background_color": "#000000",
  "theme_color": "#000000",
  "icons": [
    { "src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png" },
    { "src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png" },
    { "src": "icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
  ]
}
```

In `index.html`:

```html
<link rel="manifest" href="./manifest.webmanifest">
<link rel="apple-touch-icon" href="./icons/icon-192.png">
<meta name="theme-color" content="#000000">
```

- `display: "fullscreen"` hides browser UI on Android; iOS treats it like `standalone` (no status-bar-free mode).
  This is the only way to get a near-fullscreen game on iPhone, where the Fullscreen API is not available for
  non-video elements.
- `orientation` is honoured by installed apps on Android; iOS ignores it, so keep the rotate-device overlay.
- Relative `start_url`/`scope` keep it working under a project subpath (`/repo/`).

## 2. Service worker with a build-time precache list

`public/sw.js` (Vite copies it to `dist/sw.js` unchanged). The two placeholders are filled by
`scripts/make_precache.py` after every build.

```js
const VERSION = '__BUILD_VERSION__';
const PRECACHE = __PRECACHE_LIST__;
const CACHE = `game-${VERSION}`;

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(PRECACHE)).then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('game-') && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;
  if (req.headers.has('range')) return;          // media range requests: let the network handle them
  if (req.mode === 'navigate') {                 // page: network first so updates arrive, cache when offline
    event.respondWith(fetch(req).catch(() => caches.match('./index.html')));
    return;
  }
  event.respondWith(caches.match(req).then((hit) => hit || fetch(req)));  // hashed assets: cache first
});
```

Build script:

```json
"scripts": {
  "build": "vite build && python3 scripts/make_precache.py dist"
}
```

(On Windows without `python3` on PATH, use `py -3` or run the script manually.) Large optional content such as
music can be left out of the precache with `--exclude 'assets/music/*'`; it is then fetched on demand.

Register it only in production builds:

```js
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => navigator.serviceWorker.register('./sw.js'));
}
```

## 3. Updating

- Each build changes `sw.js` (new version hash), so the browser installs the new worker on the next visit;
  `skipWaiting` + `clients.claim` activate it immediately and old caches are deleted.
- Players with the game open keep running old code until reload. For a long-running session, listen for
  `navigator.serviceWorker.addEventListener('controllerchange', ...)` and show "Update ready, restart?" rather than
  reloading mid-game.
- Save data lives in `localStorage`/IndexedDB, not in the cache; clearing caches does not lose saves. Ask the
  browser to keep storage with `navigator.storage.persist()` after the player's first save.

## 4. Test offline

1. `npm run build && npx vite preview --host`.
2. Load once, then DevTools > Application > Service Workers: status "activated"; Cache Storage lists every file.
3. Network tab: set "Offline", reload: the game must start and play, including audio.
4. Lighthouse "Installable" check passes; on Android Chrome the install prompt appears.
