"""Configuration and URL handling for Media Dock (standard-library only)."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

APP_NAME = "Media Dock"
CONFIG_FILE = Path.home() / ".config" / "media-dock" / "config.json"
GROUPS = ["Watch", "Requests", "Library", "Downloads", "Music", "Photos", "Tools"]
ACCENTS = ["orange", "coral", "violet", "blue", "green", "cyan", "pink"]

# These are starting values for the user's *existing* Zorin media stack.
# They are not a Docker compose definition; no containers are created or altered.
DEFAULT_SERVICES = [
    {"id": "plex", "name": "Plex", "url": "http://{host}:32400/web", "group": "Watch", "mark": "P", "accent": "orange"},
    {"id": "seerr", "name": "Seerr", "url": "http://{host}:5055", "group": "Requests", "mark": "S", "accent": "coral"},
    {"id": "radarr", "name": "Radarr", "url": "http://{host}:7878", "group": "Library", "mark": "R", "accent": "blue"},
    {"id": "sonarr", "name": "Sonarr", "url": "http://{host}:8989", "group": "Library", "mark": "S", "accent": "cyan"},
    {"id": "lidarr", "name": "Lidarr", "url": "http://{host}:8686", "group": "Library", "mark": "L", "accent": "green"},
    {"id": "prowlarr", "name": "Prowlarr", "url": "http://{host}:9696", "group": "Library", "mark": "P", "accent": "violet"},
    {"id": "qbittorrent", "name": "qBittorrent", "url": "http://{host}:8080", "group": "Downloads", "mark": "qB", "accent": "blue"},
    {"id": "sabnzbd", "name": "SABnzbd", "url": "http://{host}:8081", "group": "Downloads", "mark": "NZ", "accent": "green"},
    {"id": "slskd", "name": "slskd", "url": "http://{host}:5030", "group": "Downloads", "mark": "SL", "accent": "violet"},
    {"id": "soularr", "name": "Soularr", "url": "http://{host}:8265", "group": "Music", "mark": "SO", "accent": "pink"},
    {"id": "soulsync", "name": "SoulSync", "url": "http://{host}:8008", "group": "Music", "mark": "SY", "accent": "orange"},
    {"id": "immich", "name": "Immich", "url": "http://{host}:2283", "group": "Photos", "mark": "I", "accent": "coral"},
]


def default_config() -> dict:
    return {"server_host": "127.0.0.1", "services": copy.deepcopy(DEFAULT_SERVICES),
            "vpn_container": "gluetun", "torrent_container": "qbittorrent"}


# The widget follows the same service list used by the full launcher.
# Older config files without this field display all services by default.
def widget_services(config: dict) -> list[dict]:
    return [service for service in config["services"] if service.get("widget", True)]


def resolve_url(template: str, server_host: str) -> str:
    return template.replace("{host}", server_host.strip())


def validate_server_host(host: str) -> str:
    host = host.strip()
    if not host or "/" in host or " " in host or "://" in host or "?" in host or "#" in host:
        raise ValueError("Enter a hostname or IP only, without http://, ports, or paths.")
    # IPv6 addresses must be entered bracketed, e.g., [::1].
    if ":" in host and not (host.startswith("[") and host.endswith("]")):
        raise ValueError("For IPv6, use brackets, such as [::1]. No port is needed.")
    return host


def validate_service_url(template: str, server_host: str) -> str:
    url = resolve_url(template.strip(), server_host)
    try:
        parsed = urlsplit(url)
        _ = parsed.port  # Detect invalid port values.
    except ValueError as exc:
        raise ValueError("The URL has an invalid hostname or port.") from exc
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Use a full http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("Do not put login credentials in the URL.")
    return url


def load_config(path: Path = CONFIG_FILE) -> dict:
    if not path.exists():
        return default_config()
    try:
        with path.open("r", encoding="utf-8") as fh:
            loaded = json.load(fh)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc
    if not isinstance(loaded, dict) or not isinstance(loaded.get("services"), list):
        raise ValueError(f"Invalid config layout in {path}")
    host = validate_server_host(str(loaded.get("server_host", "127.0.0.1")))
    for svc in loaded["services"]:
        if not isinstance(svc, dict) or not all(svc.get(k) for k in ("id", "name", "url", "group")):
            raise ValueError("Every service requires an id, name, URL and group.")
        validate_service_url(str(svc["url"]), host)
    loaded["server_host"] = host
    return loaded


def save_config(config: dict, path: Path = CONFIG_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    validate_server_host(config["server_host"])
    for svc in config["services"]:
        validate_service_url(svc["url"], config["server_host"])
    fd, tmp_name = tempfile.mkstemp(prefix=".config-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(config, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
