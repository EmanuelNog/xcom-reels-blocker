#!/usr/bin/env python3
"""Submit xcom-reels-blocker 1.2.0 as a LISTED (public store) version via AMO API v5.

Flow: upload (channel=listed) -> set addon metadata (name/summary/categories)
-> create listed version (license) -> poll until approved (public) -> set slug.
Creds: .amo-credentials (line1=issuer, line2=secret). XPI: xcom-reels-blocker.xpi
"""
import base64, hashlib, hmac, json, os, sys, time, uuid, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
CREDS = os.path.join(HERE, ".amo-credentials")
XPI   = os.path.join(HERE, "xcom-reels-blocker.xpi")
API   = "https://addons.mozilla.org/api/v5"
SLUG  = "xcom-reels-blocker"           # custom slug (the hex id only worked before the slug was set)
GUID  = "xcom-reels-blocker@local"
# version always follows the packaging manifest — never restate it here
VERSION = json.load(open(os.path.join(HERE, "manifest.json")))["version"]

NOTES = {"en-US": "Firefox for Android support: adds browser_specific_settings.gecko_android so the extension is listed and installable on Firefox for Android."}

NAME    = "x.com reels blocker"
SUMMARY = ("Blocks x.com vertical video (reels) auto-advance: no swipe-to-next, "
           "no auto-advance when a video ends.")
CATEGORY = "privacy-security"
LICENSE  = "MPL-2.0"

def b64u(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

def jwt(issuer, secret):
    h = b64u(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    now = int(time.time())
    p = b64u(json.dumps({"iss": issuer, "jti": str(uuid.uuid4()), "iat": now, "exp": now + 120}).encode())
    sig = b64u(hmac.new(secret.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{sig}"

def req(method, url, token, body=None, headers=None):
    h = {"Authorization": f"JWT {token}"}
    if headers: h.update(headers)
    r = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            raw = resp.read()
            try: parsed = json.loads(raw) if raw else None
            except Exception: parsed = raw
            return resp.status, parsed
    except urllib.error.HTTPError as e:
        raw = e.read()
        try: parsed = json.loads(raw)
        except Exception: parsed = raw[:300].decode(errors="replace")
        return e.code, parsed

def multipart(field, filename, data, extra=None):
    boundary = "----amo" + uuid.uuid4().hex
    parts = []
    if extra:
        for k, v in extra.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts += [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        f'Content-Type: application/octet-stream\r\n\r\n'.encode(),
        data, b"\r\n", f"--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"

def main():
    issuer, secret = open(CREDS).read().strip().splitlines()
    token = jwt(issuer.strip(), secret.strip())
    print(f"listing {os.path.basename(XPI)} as {GUID} v{VERSION}")

    # 1. upload (listed channel!)
    data, ctype = multipart("upload", os.path.basename(XPI), open(XPI, "rb").read(),
                            extra={"channel": "listed"})
    st, resp = req("POST", f"{API}/addons/upload/", token, data, {"Content-Type": ctype})
    if st != 201:
        print("upload failed:", st, json.dumps(resp)[:300]); return 1
    uuid_ = resp["uuid"]; print("upload ok:", uuid_)
    for _ in range(60):
        st, resp = req("GET", f"{API}/addons/upload/{uuid_}/", token)
        if resp.get("processed"): break
        time.sleep(3)
    if not resp.get("valid"):
        print("validation FAILED:", json.dumps(resp.get("validation_results", {}).get("errors", []))[:400]); return 1
    print("validation passed")

    # 2. set addon metadata (needed for a listed version) — AMO uses PATCH
    meta = {"name": {"en-US": NAME}, "summary": {"en-US": SUMMARY},
            "categories": {"firefox": [CATEGORY]}}
    st, resp = req("PATCH", f"{API}/addons/addon/{SLUG}/", token,
                   json.dumps(meta).encode(), {"Content-Type": "application/json"})
    print("metadata PATCH:", st, json.dumps(resp)[:150] if isinstance(resp, dict) else resp)

    # 3. create the listed version
    body = json.dumps({"upload": uuid_, "license": LICENSE,
                       "release_notes": NOTES}).encode()
    st, resp = req("POST", f"{API}/addons/addon/{SLUG}/versions/", token, body,
                   {"Content-Type": "application/json"})
    if st not in (201, 202):
        print("version create failed:", st, json.dumps(resp)[:400]); return 1
    ver = resp.get("version") or resp.get("id")
    print("version submitted:", ver, "| channel:", resp.get("channel"), "| file status:", resp.get("file", {}).get("status"))
    open(os.path.join(HERE, ".last_listed_ver"), "w").write(str(ver))
    return 0

if __name__ == "__main__":
    sys.exit(main())
