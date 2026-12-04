"""Opt-in, read-only relay prototype. No inbound listener or remote commands."""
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

def request(settings, action):
    # Do not follow redirects: never send the owner credential to another origin.
    from urllib.request import build_opener, HTTPRedirectHandler
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    endpoint = settings["origin"] + "/h/" + host_id(settings["secret"]) + "/" + action
    req = Request(endpoint, data=b"", headers={"Authorization": "Bearer " + settings["secret"]})
    with build_opener(NoRedirect()).open(req, timeout=15) as result:
        return json.load(result)

def snapshot(services):
    output = []
    for name, port in services:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                reachable = True
        except OSError:
            reachable = False
        output.append({"name": name, "reachable": reachable})
    return output

def run(settings):
    import websocket
    origin = settings["origin"]
    endpoint = "wss://" + urlsplit(origin).netloc + "/h/" + host_id(settings["secret"]) + "/agent"
    delay = 1
    while True:
        ws = None
        try:
            ws = websocket.create_connection(endpoint,
                header={"Authorization": "Bearer " + settings["secret"]},
                timeout=15, sslopt={"cert_reqs": ssl.CERT_REQUIRED},
                redirect_limit=0, enable_multithread=True)
            # Read control frames and detect closed connections; no remote messages are acted on.
            ws.settimeout(1)
            next_send = 0
            while True:
                now = time.monotonic()
                if now >= next_send:
                    ws.send(json.dumps(snapshot(settings["services"])))
                    next_send = now + 45
                    delay = 1
                try:
                    opcode, _ = ws.recv_data(control_frame=True)
                    if opcode == websocket.ABNF.OPCODE_CLOSE:
                        raise ConnectionError("Relay closed")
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
    for command in ("pair", "revoke", "run"):
        sub.add_parser(command)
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
        run(settings)
    elif args.command == "pair":
        url = request(settings, "pair")["url"]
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
