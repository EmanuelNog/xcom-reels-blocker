#!/usr/bin/env python3
"""Guard-behaviour test for blocker.js.

Loads blocker.js the way Firefox does — as a content script in its OWN JS world
(tests are worthless if the script runs in the page's world, where ordering and
prototype patches differ) — into a harness page that reproduces x.com's media
viewer: a vertical scroll-snap strip, and a page handler that advances to the
next reel when the current video ends.

Cases
  1 viewer, lowercase route  /<user>/status/<id>/mediaviewer   advance must NOT happen
  2 viewer, legacy route     /<user>/status/<id>/mediaViewer   advance must NOT happen
  3 viewer, page handler at document capture phase             advance must NOT happen
  4 feed (small inline video), route /<user>/status/<id>       page MUST still see the end

Case 4 is the negative case: a naive "guard every video" fix breaks the feed.

The harness is a fixture, not proof — live proof is the extension on the phone
against real x.com. What this pins down is the mechanism the fix rests on.

Usage: python3 tests/run_guard_test.py [--keep] [--blocker PATH]
Requires: chromium, ffmpeg, python websockets.
"""
import argparse
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request

from websockets.sync.client import connect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, "tests", ".generated")
VIDEO = os.path.join(GEN, "reel.webm")
VIEWER = os.path.join(ROOT, "tests", "viewer.html")


def ensure_video():
    os.makedirs(GEN, exist_ok=True)
    if not os.path.exists(VIDEO):
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "testsrc=size=160x120:rate=15:duration=2",
             "-c:v", "libvpx-vp9", "-b:v", "200k", VIDEO],
            check=True,
        )


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            if path == "/reel.webm":
                body = open(VIDEO, "rb").read()
                ctype = "video/webm"
            else:
                body = open(VIEWER, "rb").read()
                ctype = "text/html; charset=utf-8"
        except OSError:
            self.send_error(500)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class CDP:
    def __init__(self, ws_url):
        self.ws = connect(ws_url, max_size=None, open_timeout=30)
        self.next_id = 0

    def send(self, method, params=None, session_id=None, timeout=30):
        self.next_id += 1
        mid = self.next_id
        msg = {"id": mid, "method": method, "params": params or {}}
        if session_id:
            msg["sessionId"] = session_id
        self.ws.send(json.dumps(msg))
        deadline = time.time() + timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise TimeoutError(method)
            frame = json.loads(self.ws.recv(timeout=remaining))
            if frame.get("id") == mid:
                if "error" in frame:
                    raise RuntimeError(f"{method}: {frame['error']}")
                return frame.get("result", {})


def launch_chromium(port, profile):
    exe = shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")
    if not exe:
        sys.exit("chromium not found")
    proc = subprocess.Popen(
        [exe, "--headless=new", f"--remote-debugging-port={port}",
         "--remote-allow-origins=*", f"--user-data-dir={profile}",
         "--no-sandbox", "--disable-dev-shm-usage", "--no-first-run",
         "--mute-audio", "--autoplay-policy=no-user-gesture-required",
         "--disable-extensions", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as r:
                return proc, json.load(r)["webSocketDebuggerUrl"]
        except Exception:
            time.sleep(0.2)
    proc.kill()
    sys.exit("chromium did not expose CDP")


def run_case(cdp, blocker_src, url, settle=5.0):
    target = cdp.send("Target.createTarget", {"url": "about:blank"})["targetId"]
    sid = cdp.send("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
    try:
        cdp.send("Page.enable", {}, sid)
        cdp.send("Runtime.enable", {}, sid)
        # isolated world == how a content script sees the page
        cdp.send("Page.addScriptToEvaluateOnNewDocument",
                 {"source": blocker_src, "worldName": "xrb", "runImmediately": False}, sid)
        cdp.send("Page.navigate", {"url": url}, sid)
        time.sleep(settle)
        out = cdp.send("Runtime.evaluate",
                       {"expression": "JSON.stringify(window.__page || null)",
                        "returnByValue": True}, sid)
        value = out["result"].get("value")
        return json.loads(value) if value else None
    finally:
        cdp.send("Target.closeTarget", {"targetId": target})


def played_near_end(p):
    """The video really played and got stopped just short of its end — proves
    the guard worked, rather than the video never having played at all."""
    if not p or p.get("playError"):
        return False
    t = p.get("t") or 0
    dur = p.get("dur") or 0
    return dur > 0 and t > dur * 0.6 and p.get("paused") is True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocker", default=os.path.join(ROOT, "blocker.js"))
    args = ap.parse_args()

    ensure_video()
    blocker_src = open(args.blocker, encoding="utf-8").read()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    profile = os.path.join(GEN, "chrome-profile")
    shutil.rmtree(profile, ignore_errors=True)
    proc, ws_url = launch_chromium(free_port(), profile)
    cdp = CDP(ws_url)
    base = f"http://127.0.0.1:{port}"

    cases = [
        ("viewer / lowercase route", f"{base}/doodlestein/status/123/mediaviewer?handler=target",
         lambda p: p and not p["advanced"] and p["endedSeen"] == 0 and played_near_end(p)),
        ("viewer / legacy camelCase route", f"{base}/doodlestein/status/123/mediaViewer?handler=target",
         lambda p: p and not p["advanced"] and p["endedSeen"] == 0 and played_near_end(p)),
        ("viewer / page handler at document capture", f"{base}/doodlestein/status/123/mediaviewer?handler=capture",
         lambda p: p and not p["advanced"] and played_near_end(p)),
        ("viewer / unknown future route (structural fallback)",
         f"{base}/doodlestein/status/123/video/1?handler=target",
         lambda p: p and not p["advanced"] and p["endedSeen"] == 0 and played_near_end(p)),
        ("feed / page MUST still see the end", f"{base}/doodlestein/status/123?mode=feed&handler=target",
         lambda p: p and p["feedEnded"] >= 1),
    ]

    failures = 0
    try:
        for label, url, ok in cases:
            page = run_case(cdp, blocker_src, url)
            passed = bool(ok(page))
            failures += 0 if passed else 1
            print(f"{'PASS' if passed else 'FAIL'}  {label}")
            print(f"      {json.dumps(page)}")
    finally:
        proc.terminate()
        srv.shutdown()

    print(f"\n{len(cases) - failures}/{len(cases)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
