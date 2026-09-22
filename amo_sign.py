#!/usr/bin/env python3
"""Sign the xcom-reels-blocker xpi via the AMO API v5 (self-distribution).

Pure stdlib: JWT (HS256) auth + multipart upload + poll + download.
Usage: python3 amo_sign.py  (creds in .amo-credentials: line1=issuer, line2=secret)
Output: signed/<guid>-<version>-an+fx.xpi  (or similar from AMO)
"""
import base64, hashlib, hmac, json, os, sys, time, uuid, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
CREDS = os.path.join(HERE, ".amo-credentials")
XPI   = os.path.join(HERE, "xcom-reels-blocker.xpi")
API   = "https://addons.mozilla.org/api/v5"
GUID  = "xcom-reels-blocker@local"

def creds():
    lines = open(CREDS).read().strip().splitlines()
    return lines[0].strip(), lines[1].strip()

def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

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
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raw = e.read()
        try: parsed = json.loads(raw)
        except Exception: parsed = raw[:400].decode(errors="replace")
        return e.code, parsed

def multipart(field, filename, data, extra=None):
    boundary = "----amo" + uuid.uuid4().hex
    parts = []
    if extra:
        for k, v in extra.items():
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    parts += [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n".encode(),
        data, b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"

def main():
    issuer, secret = creds()
    token = jwt(issuer, secret)
    print(f"signing {os.path.basename(XPI)} for {GUID}")

    # 1. upload (v5 requires the channel at upload time)
    data, ctype = multipart("upload", os.path.basename(XPI), open(XPI, "rb").read(),
                            extra={"channel": "unlisted"})
    st, resp = req("POST", f"{API}/addons/upload/", token, data, {"Content-Type": ctype})
    if st != 201:
        print("upload failed:", st, json.dumps(resp)[:300]); return 1
    uuid_ = resp["uuid"]
    print("upload ok, uuid:", uuid_)

    # 2. poll upload processing
    for _ in range(60):
        st, resp = req("GET", f"{API}/addons/upload/{uuid_}/", token)
        if resp.get("processed"):
            break
        time.sleep(3)
    if not resp.get("processed"):
        print("upload never processed"); return 1
    if not resp.get("valid"):
        errs = resp.get("validation_results", {}).get("errors", [])
        print("VALIDATION FAILED:", json.dumps(errs)[:500]); return 1
    print("validation passed")

    # 3. create addon (unlisted / self-distribution) — or add version if exists
    body = json.dumps({"version": {"upload": uuid_}}).encode()
    st, resp = req("POST", f"{API}/addons/addon/", token, body, {"Content-Type": "application/json"})
    if st == 201:
        slug = resp["slug"]
        version = resp["version"]["version"]
        print(f"addon created slug={slug} version={version} (channel unlisted, signing…)")
    else:
        print("create addon response:", st, json.dumps(resp)[:300])
        st2, ex = req("GET", f"{API}/addons/addon/{GUID}/", token)
        if st2 == 200:
            slug = ex["slug"]
            st, resp = req("POST", f"{API}/addons/addon/{slug}/versions/", token,
                           json.dumps({"upload": uuid_}).encode(),
                           {"Content-Type": "application/json"})
            print("version add response:", st, json.dumps(resp)[:200])
            if st not in (201, 202):
                return 1
            version = resp["version"]
        else:
            print("cannot resolve existing addon:", st2, json.dumps(ex)[:200]); return 1

    # 4. poll until the file is signed (status public)
    fobj = {}
    for _ in range(80):
        st, v = req("GET", f"{API}/addons/addon/{slug}/versions/{version}/", token)
        if st == 200 and isinstance(v, dict):
            fobj = v.get("file") or {}
            status = fobj.get("status")
            if status == "public":
                break
        time.sleep(3)
    if not fobj.get("status") == "public":
        print("signing did not complete:", st, json.dumps(v)[:300]); return 1
    print("signed! status=public, file id:", fobj.get("id"))

    # 5. download
    url = fobj.get("url")
    st, content = req("GET", url, token)
    if st == 200 and isinstance(content, bytes):
        os.makedirs(os.path.join(HERE, "signed"), exist_ok=True)
        out = os.path.join(HERE, "signed", f"xcom-reels-blocker-{version}-signed.xpi")
        open(out, "wb").write(content)
        print("saved:", out, len(content), "bytes")
        return 0
    print("download failed:", st, str(content)[:200]); return 1

if __name__ == "__main__":
    sys.exit(main())
