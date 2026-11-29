import base64
import hashlib
import http.client
import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import config


PORTAL = {"host": "dock.example.test", "audience": "a" * 64, "users": ["owner@example.test", "guest@example.test"]}
SERVICE = {"host": "radarr.example.test", "audience": "b" * 64,
           "users": ["owner@example.test"], "port": 7878, "name": "Radarr",
           "native_auth_verified": True}


class RemoteConfigTests(unittest.TestCase):
    def test_opt_in_validates_origins_and_permissions(self):
        settings = {"team": "example", "tunnel": "00000000-0000-0000-0000-000000000000",
                    "portal": PORTAL, "services": [SERVICE]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "remote.json"
            path.write_text(json.dumps(settings))
            self.assertEqual(config.remote_load(path), settings)
            for changes in ({"native_auth_verified": False}, {"port": 8766},
                            {"host": PORTAL["host"]}, {"users": []},
                            {"audience": PORTAL["audience"]}):
                path.write_text(json.dumps(dict(settings, services=[dict(SERVICE, **changes)])))
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    config.remote_load(path)


try:
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
except ImportError:
    jwt = None


@unittest.skipUnless(shutil.which("caddy") and jwt, "requires Caddy and PyJWT")
class RemoteProxyTests(unittest.TestCase):
    def setUp(self):
        class Native(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.headers.get("Upgrade", "").lower() == "websocket":
                    key = self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
                    accept = base64.b64encode(hashlib.sha1(key.encode()).digest()).decode()
                    self.send_response(101)
                    self.send_header("Connection", "Upgrade")
                    self.send_header("Upgrade", "websocket")
                    self.send_header("Sec-WebSocket-Accept", accept)
                    self.end_headers()
                    self.wfile.write(b"\x81\x02ok")
                    return
                data = json.dumps({"path": self.path, "cookie": self.headers.get("Cookie"),
                                   "authorization": self.headers.get("Authorization"),
                                   "proto": self.headers.get("X-Forwarded-Proto"),
                                   "edge_token": self.headers.get("Cf-Access-Jwt-Assertion")}).encode()
                self.send_response(200 if self.headers.get("Authorization") else 401)
                self.send_header("Set-Cookie", "session=next; Domain=.example.test; Path=/; HttpOnly")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_POST = do_GET

            def log_message(self, *_args):
                pass

        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        keys = SimpleNamespace(get_signing_key=lambda _kid: SimpleNamespace(key=self.key.public_key()))
        native = self.serve(Native)
        settings = {"team": "example", "portal": PORTAL,
                    "services": [dict(SERVICE, port=native.server_port)]}
        with patch.object(jwt, "PyJWKClient", return_value=keys):
            auth = self.serve(config.remote_portal_handler(settings))
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            self.port = listener.getsockname()[1]
        with patch.multiple(config, REMOTE_ORIGIN=f"127.0.0.1:{self.port}",
                            REMOTE_AUTH=f"127.0.0.1:{auth.server_port}"):
            proxy = config.remote_proxy_config(settings)
        directory = self.enterContext(tempfile.TemporaryDirectory())
        filename = Path(directory) / "caddy.json"
        filename.write_text(json.dumps(proxy))
        log = self.enterContext(tempfile.TemporaryFile())
        process = subprocess.Popen(["caddy", "run", "--config", str(filename)], stdout=log, stderr=log)
        self.addCleanup(config.remote_stop, process)
        for _ in range(60):
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=.2):
                    return
            except OSError:
                if process.poll() is not None:
                    break
                time.sleep(.05)
        log.seek(0)
        self.fail(log.read().decode())

    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return server

    def request(self, route, path="/", *, access=True, claims=None, headers=None, method="GET"):
        values = {"Host": route["host"], **(headers or {})}
        if access:
            now = int(time.time())
            payload = {"iss": "https://example.cloudflareaccess.com", "iat": now, "exp": now + 60,
                       "aud": [route["audience"]], "email": route["users"][0], "sub": "user123"}
            payload.update(claims or {})
            values["Cf-Access-Jwt-Assertion"] = jwt.encode(
                payload, self.key, algorithm="RS256", headers={"kid": "test"})
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request(method, path, headers=values)
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    def test_every_path_requires_matching_identity(self):
        for route, path in [(PORTAL, "/"), (PORTAL, "/status"), (PORTAL, "/manifest.webmanifest"),
                            (PORTAL, "/connection.js"), (PORTAL, "/icon-192.png"), (PORTAL, "/icon-512.png"),
                            (SERVICE, "/api/v3/movie")]:
            with self.subTest(path=path):
                self.assertEqual(self.request(route, path, access=False)[0], 403)
        for claims in ({"aud": PORTAL["audience"]}, {"email": "other@example.test"},
                       {"iss": "https://elsewhere.test"}, {"exp": 1}):
            self.assertEqual(self.request(SERVICE, claims=claims)[0], 403)
        self.assertEqual(self.request(PORTAL, "/authorize", headers={
            "X-Media-Dock-Authorize": "1", "Cookie": "session=secret"})[0], 404)

    def test_native_auth_and_session_are_forwarded_without_edge_secrets(self):
        self.assertEqual(self.request(SERVICE)[0], 401)
        status, headers, body = self.request(SERVICE, "/api/v3/movie?x=1", headers={
            "Cookie": "CF_Authorization=secret; session=native; __cf_bm=secret",
            "Authorization": "Basic example", "X-Media-Dock-Cookie": "injected=1",
            "X-Forwarded-Proto": "http"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"path": "/api/v3/movie?x=1", "cookie": "session=native",
                                            "authorization": "Basic example", "proto": "https",
                                            "edge_token": None})
        self.assertNotIn("Domain", headers["Set-Cookie"])
        self.assertEqual(self.request(SERVICE, method="POST", headers={
            "Origin": "https://dock.example.test"})[0], 403)

    def test_authenticated_portal(self):
        status, _, body = self.request(PORTAL)
        self.assertEqual(status, 200)
        self.assertIn(b"https://radarr.example.test/", body)
        status, _, body = self.request(PORTAL, claims={"email": "guest@example.test"})
        self.assertEqual(status, 200)
        self.assertNotIn(b"https://radarr.example.test/", body)
        status, headers, body = self.request(PORTAL, "/manifest.webmanifest")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "private, no-store")
        self.assertEqual(json.loads(body)["display"], "standalone")

    def test_websocket_upgrade_requires_access_and_same_origin(self):
        headers = {"Connection": "Upgrade", "Upgrade": "websocket",
                   "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ==", "Sec-WebSocket-Version": "13",
                   "Origin": "https://" + SERVICE["host"]}
        self.assertEqual(self.request(SERVICE, "/socket", access=False, headers=headers)[0], 403)
        self.assertEqual(self.request(SERVICE, "/socket", headers=dict(
            headers, Origin="https://elsewhere.test"))[0], 403)
        self.assertEqual(self.request(SERVICE, "/socket", headers=headers)[0], 101)

    def test_install_icons(self):
        import struct

        try:
            import gi  # noqa: F401
        except ImportError:
            self.skipTest("requires system GdkPixbuf bindings")
        for size in (192, 512):
            status, headers, body = self.request(PORTAL, f"/icon-{size}.png")
            self.assertEqual(status, 200)
            self.assertEqual(headers["Content-Type"], "image/png")
            self.assertEqual(struct.unpack(">II", body[16:24]), (size, size))
