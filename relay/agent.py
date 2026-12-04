"""Opt-in relay prototype. Only explicitly selected native loopback apps can be proxied."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import stat
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
try:
    from .native_agent import proxy, login_required, PORTS, matching_app
except ImportError:
    from native_agent import proxy, login_required, PORTS, matching_app
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

CONFIG = Path.home() / ".config/media-dock/relay-prototype.json"

def validate_origin(origin):
    p = urlsplit(origin)
    if (p.scheme != "https" or not p.hostname or p.username or p.password
            or p.port or p.path not in ("", "/") or p.query or p.fragment):
        raise ValueError("Use the HTTPS origin of your deployed Worker")
    return "https://" + p.hostname

def parse_service(value):
    name, sep, port = value.rpartition(":")
    if not sep or not name.strip() or len(name) > 80 or not port.isascii() or not port.isdecimal():
        raise ValueError("Services must use Name:port")
    port = int(port)
    if not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    return name.strip(), port

def host_id(secret):
    return hashlib.sha256(secret.encode("ascii")).hexdigest()

def save_new(settings):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(settings, f)

def load():
    if CONFIG.is_symlink() or stat.S_IMODE(CONFIG.stat().st_mode) & 0o077:
        raise ValueError("Relay credentials must be a private file (mode 0600)")
    return json.loads(CONFIG.read_text())

def request(settings, action, body=""):
    # Do not follow redirects: never send the owner credential to another origin.
    from urllib.request import build_opener, HTTPRedirectHandler
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    endpoint = settings["origin"] + "/h/" + host_id(settings["secret"]) + "/" + action
    req = Request(endpoint, data=body.encode("utf-8"), headers={"User-Agent": "MediaDock-Relay/0.6.0", "Authorization": "Bearer " + settings["secret"]})
    with build_opener(NoRedirect()).open(req, timeout=15) as result:
        return json.load(result)

def snapshot(services, native=(), relay_only=()):
    allowed = set(native)
    consent = set(relay_only) & allowed
    def check(service):
        name, port = service
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                reachable = True
        except OSError:
            reachable = False
        result = {"name": name, "reachable": reachable}
        app = matching_app(name, port)
        if reachable and app in allowed and (app in consent or login_required(port, app)):
            result["native"] = app
        return result
    with ThreadPoolExecutor(max_workers=8) as workers:
        return list(workers.map(check, services))

def run(settings, native=(), relay_only=()):
    import websocket
    origin = settings["origin"]
    endpoint = "wss://" + urlsplit(origin).netloc + "/h/" + host_id(settings["secret"]) + "/agent"
    allowed = set(native)
    consent = set(relay_only) & allowed
    configured = {(name.lower(), port) for name, port in settings["services"]}
    for app in allowed:
        if app not in PORTS or (app, PORTS[app]) not in configured:
            raise SystemExit(f"{app}: native application does not match the selected local service")
    pool = ThreadPoolExecutor(max_workers=8)
    slots = BoundedSemaphore(16)
    def forward(connection, message):
        try:
            answer = proxy(message, allowed, origin, consent)
            connection.send(json.dumps({"type":"http-result","id":message["id"],**answer}))
        except Exception:
            pass  # Never print request data, credentials or cookies.
        finally:
            slots.release()
    delay = 1
    while True:
        ws = None
        try:
            ws = websocket.create_connection(endpoint,
                header={"User-Agent": "MediaDock-Relay/0.6.0", "Authorization": "Bearer " + settings["secret"]},
                timeout=15, sslopt={"cert_reqs": ssl.CERT_REQUIRED},
                redirect_limit=0, enable_multithread=True)
            print("Relay connected", flush=True)
            # Receive only bounded HTTP requests for explicitly enabled applications.
            ws.settimeout(1)
            next_send = 0
            while True:
                now = time.monotonic()
                if now >= next_send:
                    ws.send(json.dumps(snapshot(settings["services"], allowed, consent)))
                    next_send = now + 45
                    delay = 1
                try:
                    opcode, payload = ws.recv_data(control_frame=True)
                    if opcode == websocket.ABNF.OPCODE_CLOSE:
                        raise ConnectionError("Relay closed")
                    if opcode == websocket.ABNF.OPCODE_TEXT and len(payload) <= 1500000:
                        try:
                            message = json.loads(payload)
                            if isinstance(message, dict) and message.get("type") == "http" and isinstance(message.get("id"), str) and slots.acquire(False):
                                pool.submit(forward, ws, message)
                        except (ValueError, TypeError):
                            pass
                except websocket.WebSocketTimeoutException:
                    pass
        except (OSError, websocket.WebSocketException, ConnectionError):
            print("Relay disconnected; retrying", flush=True)
        finally:
            if ws is not None:
                ws.close()
        time.sleep(delay)
        delay = min(delay * 2, 60)

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("origin")
    init.add_argument("services", nargs="+")
    for command in ("revoke", "host-id", "devices", "run-configured"):
        sub.add_parser(command)
    pair = sub.add_parser("pair")
    pair.add_argument("--name", default="Paired device")
    revoke = sub.add_parser("revoke-device")
    revoke.add_argument("device")
    runner = sub.add_parser("run")
    runner.add_argument("--native", nargs="+", choices=sorted(PORTS), default=[])
    args = parser.parse_args()
    if args.command == "init":
        services = [parse_service(s) for s in args.services]
        if len(services) > 64:
            parser.error("Maximum 64 services")
        save_new({"origin":validate_origin(args.origin),
                  "secret":secrets.token_hex(32), "services":services})
        print("Relay credentials created")
        return
    settings = load()
    if args.command == "run":
        run(settings, args.native)
    elif args.command == "run-configured":
        run(settings, settings.get("native", []), settings.get("relay_only", []))
    elif args.command == "devices":
        print(json.dumps(request(settings, "devices")))
    elif args.command == "revoke-device":
        request(settings, "revoke-device", args.device)
        print("Device revoked")
    elif args.command == "host-id":
        print(host_id(settings["secret"]))
    elif args.command == "pair":
        url = request(settings, "pair", args.name)["url"]
        print(url)
        # qrencode is optional; the link can also be opened manually.
        try:
            subprocess.run(["qrencode", "-t", "ANSIUTF8"], input=url, text=True, check=True)
        except (FileNotFoundError, subprocess.CalledProcessError):
            pass
    elif args.command == "revoke":
        request(settings, "revoke")
        print("All paired devices revoked")

if __name__ == "__main__":
    main()
