"""Bounded HTTP forwarding to explicitly selected, catalogued loopback applications."""
import base64
import http.client
import re
import json
from pathlib import Path
from urllib.parse import urlsplit, unquote

CATALOG = json.loads(Path(__file__).with_name("apps.json").read_text(encoding="utf-8"))
PORTS = {app: entry["port"] for app,entry in CATALOG.items()}

def matching_app(name, port):
    key = name.lower()
    return key if PORTS.get(key) == port else None
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}
HEADERS = {"accept", "accept-language", "content-type", "authorization", "x-api-key",
           "x-requested-with", "x-csrf-token", "x-xsrf-token", "requestverificationtoken",
           "cookie", "range", "if-none-match", "if-modified-since"}
MAX_BODY = 5 * 1024 * 1024

def safe_path(path):
    if not isinstance(path, str) or len(path) > 8192 or not path.startswith("/") or path.startswith("//"):
        return False
    raw = path.split("?", 1)[0]
    decoded = unquote(raw)
    return not (any(c in path for c in "\r\n\\#") or any(c in decoded for c in "\r\n\\\x00")
                or decoded.startswith(("//", "/_md/")) or any(c in (".", "..") for c in decoded.split("/"))
                or re.search(r"%(2f|5c|2e|25)", raw, re.I))

def login_required(port, app=None):
    """Fail closed if a loopback browser can open the root without authenticating."""
    spec = CATALOG.get(app, {}) if app else {}
    if app and spec.get("port") != port:
        return False
    path = spec.get("probe", "/")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        conn.request("GET", path, headers={"Accept": "application/json" if path != "/" else "text/html"})
        res = conn.getresponse()
        location = urlsplit(res.getheader("Location", ""))
        local = not location.netloc or (location.hostname in ("127.0.0.1", "localhost") and location.port == port)
        if res.status == 401:
            return True
        # qBittorrent commonly serves the login form at / and denies its
        # unauthenticated API with 403. Confirm both, not a generic 403 alone.
        if spec.get("qbittorrent") and res.status == 403:
            conn.close()
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
            conn.request("GET", "/", headers={"Accept": "text/html"})
            root = conn.getresponse()
            body = root.read(131072).lower()
            return root.status == 200 and b"qbittorrent" in body and b"login" in body
        return (res.status in (301, 302, 303, 307, 308) and local and
                location.path.lower().rstrip("/") in ("/login", "/signin", "/sign-in", "/auth/login"))
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()

def result(status, message=b""):
    return {"status": status, "headers": [["Content-Type", "text/plain; charset=utf-8"]],
            "body": base64.b64encode(message).decode("ascii")}

def proxy(message, allowed, origin, relay_only=()):
    app = message.get("app")
    if app not in allowed or app not in PORTS:
        return result(403, b"Native application not enabled on host")
    port = PORTS[app]
    expected = origin.replace("media-dock-relay.", "media-dock-" + app + ".", 1)
    if message.get("origin") != expected or not safe_path(message.get("path")) or message.get("method") not in METHODS:
        return result(403, b"Invalid application request")
    # Preserve native login by default; only explicit owner consent permits relay-only access.
    if app not in relay_only and not login_required(port, app):
        return result(403, b"Enable native application authentication (including local connections)")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=12)
    try:
        data = base64.b64decode(message.get("body", ""), validate=True)
        if len(data) > 1024 * 1024:
            return result(413, b"Request too large")
        headers = {}
        for key, value in message.get("headers", {}).items():
            if key.lower() in HEADERS and isinstance(value, str) and "\r" not in value and "\n" not in value:
                if key.lower() == "cookie":
                    value = "; ".join(c.strip() for c in value.split(";") if not c.strip().lower().startswith("__host-md-"))
                headers[key.lower()] = value
        headers["Accept-Encoding"] = "identity"
        headers["X-Forwarded-Proto"] = "https"
        headers["X-Forwarded-Host"] = urlsplit(expected).netloc
        conn.request(message["method"], message["path"], body=data or None, headers=headers)
        response = conn.getresponse()
        if response.getheader("Content-Encoding", "identity").lower() not in ("", "identity"):
            return result(502, b"Compressed upstream response not supported")
        content = response.read(MAX_BODY + 1)
        if len(content) > MAX_BODY:
            return result(502, b"Application response too large")
        return {"status": response.status, "headers": response.getheaders(),
                "body": base64.b64encode(content).decode("ascii")}
    except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
        return result(502, b"Local application request failed")
    finally:
        conn.close()
