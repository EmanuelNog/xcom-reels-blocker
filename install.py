#!/usr/bin/env python3
"""Reinstall the x.com reels blocker on the phone's Firefox Nightly.

Installs as a TEMPORARY add-on via the RDP addonsActor. Temporary means it
survives the session but is removed when Firefox is fully closed. Run this
after each Firefox app restart.

Usage: python3 install.py
Requires: adb + USB phone, Firefox remote debugging enabled
(firefox-debugger-socket), phone unlocked, Firefox open.
"""
import socket, json, time, subprocess

XPI_HOST = "/home/agentuser/Projects/xcom-reels-blocker/xcom-reels-blocker.xpi"
# scoped storage blocks /sdcard/Download raw reads by the app, so place the xpi
# in the app's OWN external dir (Android/data/<pkg>/files) which the app CAN
# read by raw path -> nsIZipReader.open succeeds.
ADB_SHORT = "/sdcard/Android/data/org.mozilla.fenix/files/xcom-reels-blocker.xpi"
DEV_PATH  = "/storage/emulated/0/Android/data/org.mozilla.fenix/files/xcom-reels-blocker.xpi"

def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()

def send_frame(s, obj):
    body = json.dumps(obj).encode(); s.sendall(str(len(body)).encode() + b":" + body)

def read_frames(s, timeout=5):
    s.settimeout(timeout); frames = []; buf = b""; end = time.time() + timeout
    while time.time() < end:
        try:
            ch = s.recv(8192)
            if not ch: break
        except socket.timeout: break
        buf += ch
        while b":" in buf:
            hdr, _, rest = buf.partition(b":")
            try: ln = int(hdr)
            except: break
            if len(rest) < ln: break
            frames.append(json.loads(rest[:ln])); buf = rest[ln:]
    return frames

def main():
    rc, out = sh("adb forward tcp:9222 localabstract:org.mozilla.fenix/firefox-debugger-socket")
    print("forward:", out.splitlines()[0] if out else "ok")
    rc, out = sh(f"adb push {XPI_HOST} {ADB_SHORT}")
    print("push:", out.splitlines()[-1] if out else "ok")

    cs = socket.create_connection(("127.0.0.1", 9222), 5); read_frames(cs, 1)
    send_frame(cs, {"to": "root", "type": "getRoot"})
    addons = None
    for f in read_frames(cs, 4):
        if isinstance(f, dict) and f.get("from") == "root":
            addons = f.get("addonsActor")
    if not addons:
        print("ERROR: no addonsActor (Firefox open? forward up?)"); return 1
    send_frame(cs, {"to": addons, "type": "installTemporaryAddon", "addonPath": DEV_PATH})
    ok = False
    for f in read_frames(cs, 6):
        if isinstance(f, dict) and f.get("from") == addons:
            if "addon" in f:
                print("INSTALLED:", f["addon"]["id"]); ok = True
            else:
                print("ERROR:", json.dumps(f)[:300])
    cs.close()
    if ok:
        print("OK - x.com reels blocker re-applied.")
    return 0 if ok else 1

if __name__ == "__main__":
    main()