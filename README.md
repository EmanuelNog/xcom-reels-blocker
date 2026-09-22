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

- **From AMO (recommended)** — desktop and Firefox for Android:
  <https://addons.mozilla.org/en-US/firefox/addon/xcom-reels-blocker/>
- **From a file** — grab a signed `.xpi` from
  [Releases](https://github.com/EmanuelNog/xcom-reels-blocker/releases) and
  install it:
  - Desktop: `about:addons` → gear icon → *Install Add-On From File…*
  - Android: Settings → About Firefox → tap the Firefox logo 5–7× →
    Advanced → *Install extension from file* (the flag resets on app restart;
    re-tap if the entry is missing)

## How it works

x.com's immersive media viewer is a vertical scroll-snap strip, and x.com
advances it programmatically when a video ends. The extension finds the strip
by **behaviour, not class names** (x.com is a virtual DOM that regenerates
its class names on every render):

- the strip = a wide element whose computed `scroll-snap-type` contains `y`
  and whose content overflows vertically
- once found it is locked: `scroll-snap-type: none` + `overflow: hidden`
  (swipes do nothing), `scrollTop` frozen (programmatic advance bounces
  straight back), and `Element.scrollIntoView` blocked while the viewer is
  open
- a `MutationObserver` re-applies the lock on every re-render

No permissions beyond the x.com content script. No data collection, no
network requests, nothing leaves your browser.

## Development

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
