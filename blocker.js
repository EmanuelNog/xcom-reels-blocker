// x.com reels blocker — content script.
//
// Goal: in x.com's immersive media viewer (the reels-style vertical video
// player), make scrolling to the next video IMPOSSIBLE and stop the player
// from advancing to the next video by itself.
//
// Two lessons are baked into this file — both cost a broken release:
//
// 1. NEVER gate on the route spelling. x.com renamed the viewer route from
//    /mediaViewer to /mediaviewer (its router now emits
//    /$username/status/$id/mediaviewer). A case-sensitive path test silently
//    disabled the whole extension. Detection is case-insensitive and falls
//    back to structure (a video that fills the viewport).
//
// 2. NEVER rely on listener order at the media element. `ended` does not
//    bubble, so a player attaches its own listener straight on the <video>,
//    and at AT_TARGET the capture flag does NOT reorder listeners — a handler
//    registered before ours runs first, no matter what. stopImmediatePropagation
//    from a later listener is therefore useless on its own. The load-bearing
//    mechanism is instead: pause the video a fraction of a second BEFORE it
//    ends, so `ended` never fires and no handler — theirs or ours — can
//    advance the strip.
//
// The strip itself is found by behaviour, not class names (x.com regenerates
// hashed class names on every render): a wide element whose computed
// scroll-snap-type contains "y" and whose content overflows vertically.

(() => {
  "use strict";

  const LOCKED = new WeakSet();   // strips already locked
  const FROZEN = new WeakMap();   // strip -> frozen scrollTop
  const GUARDED = new WeakSet();  // videos already instrumented

  // Route test: any case, any prefix (/i/status/<id>/mediaviewer included).
  const pathViewer = () => /mediaviewer/i.test(location.pathname);

  // Structural test: the immersive player always renders a video that covers
  // most of the viewport. Survives a future route rename.
  const isImmersive = (vid) => {
    const r = vid.getBoundingClientRect();
    const w = window.innerWidth || document.documentElement.clientWidth;
    const h = window.innerHeight || document.documentElement.clientHeight;
    return r.height >= h * 0.6 && r.width >= w * 0.5;
  };

  // "We are watching a reel" — used by the strip lock and the scroll guards.
  const inViewer = () => {
    if (pathViewer()) return true;
    for (const vid of document.querySelectorAll("video")) {
      if (isImmersive(vid)) return true;
    }
    return false;
  };

  // ---------------------------------------------------------------------
  // Strip lock: no swipe to the next reel.
  const isStrip = (el) => {
    if (el.tagName === "HTML" || el.tagName === "BODY") return false;
    if (el.scrollHeight <= el.clientHeight + 50) return false;
    const snap = getComputedStyle(el).scrollSnapType || "";
    if (snap === "none") return false;
    if (!/y/i.test(snap)) return false;
    return el.getBoundingClientRect().width >= 250;
  };

  const lock = (el) => {
    if (LOCKED.has(el)) return;
    LOCKED.add(el);
    el.style.setProperty("scroll-snap-type", "none", "important");
    el.style.setProperty("overscroll-behavior", "contain", "important");
    el.style.setProperty("overflow", "hidden", "important");
    FROZEN.set(el, el.scrollTop);
    el.addEventListener(
      "scroll",
      () => {
        const top = FROZEN.get(el);
        if (typeof top === "number" && el.scrollTop !== top) el.scrollTop = top;
      },
      { capture: true, passive: true }
    );
    el.setAttribute("data-reels-locked", "1");
  };

  let scanning = false;
  const scan = () => {
    if (scanning) return;
    scanning = true;
    requestAnimationFrame(() => {
      scanning = false;
      if (!inViewer()) return; // cheap gate: only work inside the viewer
      for (const el of document.querySelectorAll("div")) {
        if (el.scrollHeight > el.clientHeight + 50) {
          const snap = getComputedStyle(el).scrollSnapType || "";
          if (snap !== "none" && /y/i.test(snap)) lock(el);
        }
      }
    });
  };

  // ---------------------------------------------------------------------
  // Video-END guard: keep the video from ever reaching its end while the
  // viewer is open, so no end handler can advance to the next reel.
  const remaining = (vid) => {
    const d = vid.duration;
    if (!Number.isFinite(d) || d <= 0) return Infinity;
    return d - vid.currentTime;
  };

  const nearEnd = (vid) => {
    if (!vid.paused && !vid.loop && remaining(vid) < 0.35) {
      try { vid.pause(); } catch (_) {}
    }
  };

  // Frame-accurate pacer: timeupdate only fires ~4x/s, which can land after
  // the media already ended. requestVideoFrameCallback sees every frame.
  // It must ONLY run for the immersive player: pacing a feed video would stop
  // it 250 ms short of its end and the page would never get its `ended`.
  const PACING = new WeakSet();
  const paceFrames = (vid, relevant) => {
    if (typeof vid.requestVideoFrameCallback !== "function") return;
    if (PACING.has(vid)) return;
    PACING.add(vid);
    const tick = (_now, meta) => {
      if (!vid.isConnected) { PACING.delete(vid); return; }
      if (relevant() && !vid.paused && !vid.loop) {
        const d = vid.duration;
        if (Number.isFinite(d) && d > 0 && d - meta.mediaTime < 0.25) {
          try { vid.pause(); } catch (_) {}
        }
      }
      vid.requestVideoFrameCallback(tick);
    };
    vid.requestVideoFrameCallback(tick);
  };

  const guard = (vid) => {
    if (GUARDED.has(vid)) return;
    GUARDED.add(vid);
    const relevant = () => isImmersive(vid) || pathViewer();

    // Backup: if `ended` still fires, keep it away from the player's handler.
    // Order at the target is not guaranteed, so this is belt, not braces.
    vid.addEventListener(
      "ended",
      (e) => {
        if (!relevant()) return; // feed / inline video: let the page react
        e.stopImmediatePropagation();
        try { vid.pause(); } catch (_) {}
      },
      true
    );

    // Main mechanism: never let the media reach its end.
    vid.addEventListener("timeupdate", () => { if (relevant()) nearEnd(vid); }, true);
    vid.addEventListener("play", () => paceFrames(vid, relevant), true);
    paceFrames(vid, relevant);
  };

  // Best-effort: block programmatic scroll-to-next inside the viewer.
  // (Element.prototype is per-world, so this only affects our own world.)
  const origScrollIntoView = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = function () {
    if (inViewer()) return;
    return origScrollIntoView.apply(this, arguments);
  };

  // Re-check constantly: the virtual DOM re-creates the strip and the videos
  // on every navigation, and the route changes without a page load.
  // NOTE: at document_start (Chrome isolated worlds, some Firefox loads)
  // document.documentElement is still null — observing it throws and kills the
  // whole content script. `document` always exists.
  const mo = new MutationObserver(() => {
    for (const v of document.querySelectorAll("video")) guard(v);
    scan();
  });
  mo.observe(document.documentElement || document, { childList: true, subtree: true });

  const sweep = () => {
    for (const v of document.querySelectorAll("video")) guard(v);
    scan();
  };
  sweep();
  setInterval(sweep, 1000);
})();
