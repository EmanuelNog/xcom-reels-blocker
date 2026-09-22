#!/usr/bin/env python3
"""phonectl — fast phone UI driving over adb (single round-trip per action).

Subcommands:
  dump                 -> print the a11y tree (uiautomator) as compact text lines
  tap <regex>          -> find first node whose text/content-desc matches, tap center
  tapxy <x> <y>        -> raw tap
  swipe <x1> <y1> <x2> <y2> [ms]
  type <text>          -> input text
  key <keycode|name>   -> keyevent (e.g. 4=back, 66=enter, 3=home)
  state                -> focus window + keyguard + wakefulness in one shot
  snap [path]          -> screenshot to path (default /tmp/phonectl.png)
  wait <secs>

Examples:
  phonectl dump | grep -i settings
  phonectl tap "install extension"
  phonectl state && phonectl tap "about firefox"
"""
import re, subprocess, sys, os, time

def sh(cmd, capture=True):
    r = subprocess.run(cmd, shell=True, capture_output=capture, text=True)
    return r.stdout or "" if capture else r

def dump():
    # one round trip: uiautomator prints XML to stdout via exec-out /dev/tty
    r = subprocess.run(["adb", "exec-out", "uiautomator", "dump", "/dev/tty"],
                       capture_output=True, text=True, timeout=30)
    xml = r.stdout
    if "<hierarchy" not in xml:  # fallback: file + pull
        sh("adb shell uiautomator dump /sdcard/ui.xml", capture=False)
        xml = sh("adb pull /sdcard/ui.xml /tmp/ui.xml && cat /tmp/ui.xml")
    nodes = []
    for m in re.finditer(r'<node[^>]*/?>', xml):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(0)))
        t = (a.get("text") or a.get("content-desc") or "").strip()
        b = a.get("bounds", "")
        if t and b:
            nodes.append((t, b))
    return nodes

def center(bounds):
    xs = [int(x) for x in re.findall(r"\d+", bounds)]
    return (xs[0] + xs[2]) // 2, (xs[1] + xs[3]) // 2

def tap_match(pattern):
    nodes = dump()
    rx = re.compile(pattern, re.I)
    for t, b in nodes:
        if rx.search(t):
            x, y = center(b)
            sh(f"adb shell input tap {x} {y}", capture=False)
            print(f"tapped [{t[:40]}] at {x},{y}")
            return
    print(f"NO MATCH for /{pattern}/ — available:", file=sys.stderr)
    for t, b in nodes[:20]:
        print("   ", t[:60], b, file=sys.stderr)
    sys.exit(1)

def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__); sys.exit(1)
    c = args[0]
    if c == "dump":
        for t, b in dump(): print(f"{t[:52]:56} | {b}")
    elif c == "tap":
        tap_match(args[1])
    elif c == "tapxy":
        sh(f"adb shell input tap {args[1]} {args[2]}", capture=False)
    elif c == "swipe":
        ms = args[5] if len(args) > 5 else "250"
        sh(f"adb shell input swipe {' '.join(args[1:5])} {ms}", capture=False)
    elif c == "type":
        sh(f"adb shell input text '{args[1]}'", capture=False)
    elif c == "key":
        sh(f"adb shell input keyevent {args[1]}", capture=False)
    elif c == "state":
        out = sh("adb shell dumpsys window | grep -E 'mCurrentFocus|isKeyguardShowing' ; "
                 "adb shell dumpsys power | grep mWakefulness")
        print(out.strip())
    elif c == "snap":
        out = args[1] if len(args) > 1 else "/tmp/phonectl.png"
        sh(f"adb exec-out screencap -p > {out}", capture=False)
        print(out, os.path.getsize(out), "bytes")
    elif c == "wait":
        time.sleep(float(args[1]))
    else:
        print("unknown:", c); sys.exit(1)

if __name__ == "__main__":
    main()
