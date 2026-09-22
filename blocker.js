// x.com reels blocker — content script.
//
// Goal: in x.com's immersive media viewer (the reels-style vertical video
// player), make scrolling to the next video IMPOSSIBLE.
//
// Why structural detection: x.com uses a virtual DOM (React) with hashed,
// regenerated class names (css-xxxxx r-xxxxx). Locking by class name breaks
// on every re-render, so we never match classes. We find the strip by its
// behavior instead:
//   - it is a <div> roughly full viewport width,
//   - its computed `scroll-snap-type` contains "y" (the reels snap axis),
//   - its content overflows vertically (scrollHeight > clientHeight).
//
// Once found we:
//   1. force scroll-snap-type: none        -> no snapping to the next video,
//   2. force overflow: hidden              -> user swipes cannot scroll it,
//   3. freeze scrollTop                     -> programmatic advance (video
//      ended -> scrollIntoView(next)) bounces straight back,
//   4. block Element.scrollIntoView while the viewer is open (belt+braces).
//
// A MutationObserver re-scans on every DOM mutation because the virtual DOM
// re-creates the strip on each navigation/advance attempt.

(() => {
  "use strict";

  const LOCKED = new WeakSet(); // elements already locked
  const FROZEN = new WeakMap();  // el -> frozen scrollTop

  const viewerOpen = () => /\/mediaViewer/.test(location.pathname);

  // True for the reels strip: wide, vertically overflowing, y-scroll-snap.
  const isStrip = (el) => {
    if (el.tagName === "HTML" || el.tagName === "BODY") return false;
    if (el.scrollHeight <= el.clientHeight + 50) return false; // cheap pre-filter
    const cs = getComputedStyle(el);
    const snap = cs.scrollSnapType || "";
    if (snap === "none") return false;
    if (!/y/i.test(snap)) return false; // only vertical snap strips
    const r = el.getBoundingClientRect();
    return r.width >= 250; // near-full-width on a phone
  };

  const lock = (el) => {
    if (LOCKED.has(el)) return;
    LOCKED.add(el);
    el.style.setProperty("scroll-snap-type", "none", "important");
    el.style.setProperty("overscroll-behavior", "contain", "important");
    el.style.setProperty("overflow", "hidden", "important");
    FROZEN.set(el, el.scrollTop);
    // Freeze position: even if x.com scrolls the strip programmatically
    // (e.g. video ended -> advance), we snap it straight back.
    el.addEventListener(
      "scroll",
      () => {
        const top = FROZEN.get(el);
        if (typeof top === "number" && el.scrollTop !== top) {
          el.scrollTop = top;
        }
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
      if (!viewerOpen()) return; // cheap gate: only work inside the viewer
      for (const el of document.querySelectorAll("div")) {
        if (el.scrollHeight > el.clientHeight + 50) {
          const snap = getComputedStyle(el).scrollSnapType || "";
          if (snap !== "none" && /y/i.test(snap)) lock(el);
        }
      }
    });
  };

  // ---------------------------------------------------------------------
  // Video-END auto-advance guard (the "reels" behaviour that matters most):
  // when the active video reaches its end, x.com advances to the next one.
  // We kill it at the source by intercepting the media element's `ended`
  // event. `ended` does not bubble but a CAPTURE-phase listener on the
  // <video> still runs, and `stopImmediatePropagation()` from there prevents
  // every later listener on that element from firing — including the page's
  // React auto-advance handler (listeners from all worlds participate in the
  // same dispatch). The video simply stays parked at its final frame.
  const END_GUARDED = new WeakSet();
  const guardEnded = (vid) => {
    if (END_GUARDED.has(vid)) return;
    END_GUARDED.add(vid);
    vid.addEventListener(
      "ended",
      (e) => {
        e.stopImmediatePropagation(); // React handler never runs -> no advance
        try { vid.pause(); } catch (_) {}
      },
      true // capture phase: beats the page's bubble-phase handler
    );
    // Belt-and-braces: if a page handler is ALSO capture-phase and added first,
    // never let the video actually reach the very end.
    vid.addEventListener(
      "timeupdate",
      () => {
        const d = vid.duration;
        if (Number.isFinite(d) && d > 0 && d - vid.currentTime < 0.2 && !vid.paused) {
          vid.pause();
        }
      },
      true
    );
  };

  // Block programmatic scroll-to-next while the viewer is open.
  // (Overriding Element.prototype only affects the isolated world, so this is
  // best-effort; the real teeth are the freeze listener above and the ended
  // interception here.)
  const origScrollIntoView = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = function () {
    if (viewerOpen()) return;
    return origScrollIntoView.apply(this, arguments);
  };

  // The virtual DOM re-creates the strip constantly -> re-scan on mutations.
  const mo = new MutationObserver(() => scan());
  mo.observe(document.documentElement, { childList: true, subtree: true });

  // Guard every <video> that appears (the viewer lazily mounts them).
  const vo = new MutationObserver(() => {
    if (!viewerOpen()) return;
    for (const v of document.querySelectorAll("video")) guardEnded(v);
  });
  vo.observe(document.documentElement, { childList: true, subtree: true });

  scan();
  setInterval(scan, 1000); // safety net for route changes without mutations
  setInterval(() => {
    if (viewerOpen()) for (const v of document.querySelectorAll("video")) guardEnded(v);
  }, 1000);
})();
