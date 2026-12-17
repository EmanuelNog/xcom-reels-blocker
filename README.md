# x.com reels blocker

A Firefox extension that stops x.com's reel behaviour: no swiping to the next
video, and no auto-advance when a video ends. You watch the video you chose,
and it stays there.

## What it does

```
        BEFORE                                AFTER
┌──────────────────┐                  ┌──────────────────┐
│   ▶  reel 1      │                  │   ▶  reel 1      │
│        ↓         │  swipe / scroll  │        ▓         │  swiping to
│   ▶  reel 2      │  → next reel     │                  │  the next reel
│        ↓         │                  │   (video ends    │  is locked
│   ▶  reel 3      │                  │    here, stays)  │
└──────────────────┘                  └──────────────────┘
   reels pull you into the feed          you watch what you chose
```

## Install

- **From AMO (desktop and Firefox for Android 120+)** —
  <https://addons.mozilla.org/en-US/firefox/addon/xcom-reels-blocker/>
  (on Android the listing is also at `/en-US/android/addon/xcom-reels-blocker/`;
  the manifest's `browser_specific_settings.gecko_android` is what makes AMO list it
  for Android — without it AMO treats the add-on as desktop-only)
- **From a file (desktop only)** — grab a signed `.xpi` from
  [Releases](https://github.com/EmanuelNog/xcom-reels-blocker/releases) and
  install it: `about:addons` → gear icon → *Install Add-On From File…*
- **Firefox for Android release does not offer "Install extension from file"**
  (that entry is Nightly/debug-build only; the About-Firefox logo tap on 162 release
  unlocks nothing else). Install from AMO; for development on an emulator/device use a
  temporary add-on over the remote-debugging protocol — recipe in
  [docs/android-emulator-proof.md](docs/android-emulator-proof.md).

## How it works

x.com's immersive media viewer is a vertical scroll-snap strip, and x.com
advances it when a video ends. The extension finds the strip by **behaviour,
not class names** (x.com is a virtual DOM that regenerates its class names on
every render):

- the strip = a wide element whose computed `scroll-snap-type` contains `y`
  and whose content overflows vertically
- once found it is locked: `scroll-snap-type: none` + `overflow: hidden`
  (swipes do nothing), `scrollTop` frozen (programmatic advance bounces
  straight back), and `Element.scrollIntoView` blocked while the viewer is
  open
- a `MutationObserver` re-applies the lock on every re-render

Auto-advance is killed one layer earlier: the active video is **paused a
fraction of a second before it ends** (frame-accurate via
`requestVideoFrameCallback`, with a `timeupdate` fallback), so the `ended`
event never fires and no player handler can move to the next reel. Listener
order at the media element cannot be relied on — at `AT_TARGET` the capture
flag does not reorder listeners, so an earlier-registered page listener always
wins; not-ending is the only order-independent guarantee. Inline feed videos
are left alone: they end normally, so their replay/loop UI still works.

The viewer is recognised by its route (`/mediaviewer`, any capitalisation) and
by structure (a video covering most of the viewport), so a future route rename
cannot silently disable the extension.

No permissions beyond the x.com content script. No data collection, no
network requests, nothing leaves your browser.

## Development

- `python3 tests/run_guard_test.py` — behaviour test for the guard: loads
  `blocker.js` as a content script (isolated JS world) into a harness page that
  reproduces the viewer (scroll-snap strip + advance-on-ended) and asserts the
  advance is blocked on the viewer routes and *not* blocked on the feed. Needs
  `chromium`, `ffmpeg` and python `websockets`.
- `web-ext lint` / `web-ext build` — packaging (ignores configured in
  `.web-ext-config.mjs`)
- `python3 tools/generate_icons.py` — regenerates the icons (blocked-play
  glyph, deterministic, stdlib only)
- `python3 amo_sign.py` — signs a self-distributed version
- `python3 amo_list.py` — submits a listed version to AMO
  (both read `.amo-credentials`: line 1 = AMO API issuer, line 2 = secret —
  that file is gitignored, never commit it)
- `phonectl.py`, `wifi.sh` — Android-on-device testing helpers (adb)

## Repo layout

```
manifest.json            MV3 manifest (id xcom-reels-blocker@local)
blocker.js               content script — the whole logic
icons/                   48/96/128 px, generated
tools/generate_icons.py  deterministic icon generator
amo_sign.py              AMO self-distribution signing
amo_list.py              AMO listed submission
phonectl.py wifi.sh      adb-based phone testing helpers
.web-ext-config.mjs      web-ext packaging config
```

## License

[MPL-2.0](LICENSE).
