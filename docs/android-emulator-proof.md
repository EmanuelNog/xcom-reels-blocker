# Phone proof: auto-advance blocked on Firefox for Android (1.2.2)

Run 2026-12-16 on an Android 15 AOSP x86_64 emulator (1080x2340, 405 dpi — mobile aspect
ratio), Firefox for Android 162.0.1, x.com logged in with a real session. The add-on under
test is the AMO-signed `xcom_reels_blocker-1.2.2.xpi` (25,349 bytes), installed for the
session as a temporary add-on through Firefox's remote-debugging protocol.

Screenshot files referenced below live on the test machine (`~/.hermes/cache/scratch/`) and
are not committed — they show a personal timeline.

## 1. Media viewer route — with the add-on

`https://x.com/closeairgame/status/2133031235048116347/mediaviewer?source=home` (~30 s video)

| observation | evidence |
| --- | --- |
| viewer opens, video plays | `m1.png`, `m2.png` |
| at the end the video **pauses itself**, progress bar full, play icon, `-0:00` | `m2.png`, `m3.png` |
| 8 s later: same post, still paused — **no auto-advance** | `m4.png` |
| swipe up inside the viewer: **same post, same frame** | `m5.png` |

## 2. Same URL — control, add-on removed

| evidence | outcome |
| --- | --- |
| `c0.png` → `c1.png` (30 s apart) | viewer **advanced by itself** from `@closeairgame` to `@5elemento` |
| `c2.png` → `c3.png` (swipe) | advanced again, to `@13Zombo13` |

So both behaviours the extension exists to suppress — advance-on-end and swipe-to-next —
happen without it, and neither happens with it.

## 3. Immersive player opened from the feed — with the add-on

- Portrait clip (`@Bitflicker64`, ~32 s) opened full-screen from the timeline:
  `-0:32` → after 40 s same post, play icon, `-0:00` (`f3.png`→`f5.png`).
- Landscape clip (`@ayubio`, truck billboard, 36 s) opened from the profile's video tab:
  `-0:36` → 45 s and 20 s later the same post, play icon, `-0:00` (`g5.png`→`g7.png`).

Landscape videos are letterboxed in the player but their `<video>` box still covers the
viewport, so the structural "video covers the viewport" test catches them too — no route
spelling needed.

Harness-level guard test: `python3 tests/run_guard_test.py` → 5/5 (viewer routes both
spellings, document-capture handler ordering, unknown future route, and the feed negative
case where the page MUST still get `ended`).

## Reproduce

1. Boot the emulator, install fenix, seed the x.com session (the Windows Firefox profile's
   `.x.com` cookies; delete `cookies.sqlite-wal`/`-shm` first or the pushed DB is ignored).
2. `adb forward tcp:9222 localabstract:org.mozilla.firefox/firefox-debugger-socket` with
   *Settings → Advanced → Remote debugging via USB* on.
3. `installTemporaryAddon` with
   `addonPath=/storage/emulated/0/Android/data/org.mozilla.firefox/files/xcom_reels_blocker-1.2.2.xpi`
   (push the signed xpi there first — `/sdcard/Download` is not readable by the app).
4. Open the target in a **new** tab (content scripts inject only on fresh documents).
5. Watch the video to its end, then swipe. Then `am force-stop org.mozilla.firefox`, redo
   steps 4–5 without installing the add-on and compare — the control advances by itself.

Full pitfall list: skill `firefox-android-rdp-devtools`, section "Emulator instead of the
phone (AVD) — and what breaks there".

## 4. AMO install on Firefox for Android **release** (1.2.3)

1.2.2 could not be installed from AMO on Firefox Android release: its manifest had no
`browser_specific_settings.gecko_android`, so AMO reported
`compatibility: {"firefox": {"min": "115.0", "max": "*"}}` with **no `android` entry**
(AMO only lists an add-on for Android when that object is present). 1.2.3 adds
`"gecko_android": {"strict_min_version": "120.0"}` (file id 5422129, 25,383 bytes,
`sha256:59dfce74…00cf4`).

On the same emulator, Firefox Android 162.0.1 release:

- opened `https://addons.mozilla.org/en-US/android/addon/xcom-reels-blocker/` → blue
  **Add to Firefox** button (1.2.3 now listed for Android);
- tapped it → Firefox dialog **"Add x.com reels blocker"** with
  *Access your data for x.com* and **Cancel / Add** (`a7.png`);
- tapped **Add** → *"x.com reels blocker was added"* (`a8.png`), page shows **Remove**;
- profile afterwards: `extensions/xcom-reels-blocker@local.xpi` (25,383 bytes, AMO-signed,
  `META-INF/`) registered in `extensions.json`, manifest `version: 1.2.3` with
  `gecko_android: {"strict_min_version": "120.0"}`.

So the release-channel install path is AMO (there is no "Install extension from file" on
release); the RDP temporary add-on above stays the dev/testing path.
