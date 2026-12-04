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
GROUPS = ["Watch", "Requests", "Library", "Downloads", "Music", "Photos", "Games", "Tools"]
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

# Storage and folder shortcut helpers are embedded for compatibility with
# legacy v0.4.1 updaters that only accept the original release file manifest.
import json
import os
import re
import subprocess
from pathlib import Path

_MOUNT_ESCAPES = re.compile(r"\\([0-7]{3})")
_STORAGE_FS = {
    "ext2", "ext3", "ext4", "btrfs", "xfs", "zfs", "ntfs", "ntfs3",
    "exfat", "vfat", "fuseblk", "apfs", "hfsplus", "udf", "iso9660",
    "cifs", "smb3", "nfs", "nfs4", "fuse.sshfs", "fuse.rclone", "fuse.mergerfs",
    "fuse.davfs", "davfs", "fuse.gvfsd-fuse", "bcachefs", "f2fs",
}
_SKIP_PREFIXES = (
    "/proc", "/sys", "/dev", "/snap", "/var/lib", "/var/snap",
    "/run/credentials", "/run/systemd", "/tmp", "/var/tmp",
)
_SKIP_EXACT = {"/", "/boot", "/boot/efi", "/efi"}


def decode_mount_path(value: str) -> str:
    return _MOUNT_ESCAPES.sub(lambda match: chr(int(match.group(1), 8)), value)


def parse_mountinfo(contents: str) -> list[dict]:
    """Read /proc/self/mountinfo without confusing its optional fields."""
    found = []
    for line in contents.splitlines():
        before, separator, after = line.partition(" - ")
        if not separator:
            continue
        fields, detail = before.split(), after.split()
        if len(fields) < 5 or len(detail) < 2:
            continue
        found.append({
            "path": decode_mount_path(fields[4]),
            "fstype": detail[0].lower(),
            "source": decode_mount_path(detail[1]),
        })
    return found


def is_user_volume(mount: dict, home: Path) -> bool:
    path = str(mount.get("path", "")).rstrip("/") or "/"
    fstype = str(mount.get("fstype", "")).lower()
    if fstype not in _STORAGE_FS or path in _SKIP_EXACT:
        return False
    if any(path == prefix or path.startswith(prefix + "/") for prefix in _SKIP_PREFIXES):
        return False
    # GVFS itself is a virtual mount root, not a physical drive.
    # Its actual remote shares are enumerated as child folders separately.
    if path.startswith("/run/") and not path.startswith("/run/media/"):
        return False
    # Separate actual block/network mounts can be anywhere, including /srv,
    # /tank, /data or a subdirectory of the user's home.
    return os.path.isabs(path) and path != str(home)


def volume_labels() -> dict[str, str]:
    """Use lsblk labels where available; failure must never hide the drives."""
    try:
        completed = subprocess.run(
            ["lsblk", "--json", "-o", "NAME,LABEL,MOUNTPOINTS"],
            capture_output=True, text=True, check=True, timeout=3,
        )
        payload = json.loads(completed.stdout)
    except (OSError, ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return {}
    result: dict[str, str] = {}

    def visit(device: dict):
        label = device.get("label")
        if isinstance(label, str) and label.strip():
            for mount in device.get("mountpoints") or []:
                if isinstance(mount, str) and mount:
                    result[mount] = label.strip()
        for child in device.get("children") or []:
            if isinstance(child, dict):
                visit(child)

    for device in payload.get("blockdevices") or []:
        if isinstance(device, dict):
            visit(device)
    return result


def preferred_volume_name(path: str, disk_label: str | None = None) -> str:
    """Use recognizable mount names rather than generic filesystem labels."""
    overrides = {"/mnt/plexmedia": "Plex Media 1", "/mnt/plexmedia2": "Plex Media 2"}
    label = disk_label.strip() if isinstance(disk_label, str) else ""
    if label.casefold() in {"new volume", "untitled", "untitled volume", "local disk"}:
        label = ""
    return overrides.get(path) or label or Path(path).name or path


def mounted_volumes(mountinfo: str, home: Path, labels: dict[str, str] | None = None) -> list[dict]:
    labels = labels or {}
    volumes = []
    seen = set()
    for mount in parse_mountinfo(mountinfo):
        if not is_user_volume(mount, home):
            continue
        path = mount["path"]
        if path in seen or not Path(path).is_dir():
            continue
        seen.add(path)
        fs = mount["fstype"]
        is_network = fs in {"cifs", "smb3", "nfs", "nfs4"} or fs.startswith("fuse.") and fs not in {"fuseblk", "fuse.mergerfs"}
        name = preferred_volume_name(path, labels.get(path))
        volumes.append({"name": name, "path": path, "kind": "network" if is_network else "drive", "available": True})
    # GVFS mounts appear as directories *beneath* the FUSE mount point.
    # Reading them is best-effort: they might not exist on some Linux desktops.
    gvfs = Path(f"/run/user/{os.getuid()}/gvfs")
    try:
        for share in gvfs.iterdir() if gvfs.is_dir() else []:
            if share.is_dir() and str(share) not in seen:
                volumes.append({"name": share.name.replace(",", " · "), "path": str(share), "kind": "network", "available": True})
                seen.add(str(share))
    except OSError:
        pass
    return sorted(volumes, key=lambda item: (item["kind"] != "drive", item["name"].casefold(), item["path"]))[:40]


def discover_volumes(home: Path | None = None) -> list[dict]:
    home = home or Path.home()
    try:
        mountinfo = Path("/proc/self/mountinfo").read_text(encoding="utf-8")
    except OSError:
        mountinfo = ""
    return mounted_volumes(mountinfo, home, volume_labels())


def validate_folder_path(value: str, *, require_exists: bool = True) -> str:
    value = value.strip()
    if not value or "\x00" in value or "\n" in value:
        raise ValueError("Enter a valid folder path.")
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError("Use an absolute folder path, such as /mnt/Media.")
    if require_exists and not path.is_dir():
        raise ValueError("That folder is not currently accessible. Mount the drive first.")
    return os.path.normpath(str(path))


def combine_shortcuts(pinned: list[dict], volumes: list[dict], home: Path | None = None) -> list[dict]:
    """Show actual mounted drives and explicitly pinned folders, deduplicated."""
    results = []
    by_path = {}
    for item in volumes:
        path = os.path.normpath(item["path"])
        if path not in by_path:
            by_path[path] = len(results)
            results.append({**item, "path": path, "pinned": False})
    for pin in pinned:
        if not isinstance(pin, dict) or not isinstance(pin.get("path"), str):
            continue
        try:
            path = validate_folder_path(pin["path"], require_exists=False)
        except ValueError:
            continue
        name = str(pin.get("name") or Path(path).name or path).strip()[:64]
        if path in by_path:
            item = results[by_path[path]]
            item["name"] = name
            item["pinned"] = True
            item["id"] = pin.get("id")
        else:
            by_path[path] = len(results)
            results.append({"name": name, "path": path, "kind": "folder", "available": Path(path).is_dir(), "pinned": True, "id": pin.get("id")})
    return results


# Live service I/O: exact Docker Engine counters, sampled without root or SDK.
import concurrent.futures
import http.client
import socket
import time


class _DockerUnixHTTP(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=4)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def _io_docker(*args):
    return subprocess.run(["docker", *args], text=True, capture_output=True,
                          check=True, timeout=5).stdout


def _io_socket():
    endpoint = os.environ.get("DOCKER_HOST")
    if not endpoint or os.environ.get("DOCKER_CONTEXT"):
        endpoint = _io_docker("context", "inspect", "--format",
                              "{{.Endpoints.docker.Host}}").strip()
    if not endpoint.startswith("unix://"):
        raise ValueError("Local Unix Docker socket required")
    return endpoint[len("unix://"):]


def io_counters(payload):
    """Return RX, TX, block read, block write bytes; unknown values stay None."""
    networks = payload.get("networks")
    rx = tx = None
    if networks:
        rx = sum(int(n.get("rx_bytes", 0)) for n in networks.values())
        tx = sum(int(n.get("tx_bytes", 0)) for n in networks.values())
    entries = (payload.get("blkio_stats") or {}).get("io_service_bytes_recursive")
    read = write = None
    if isinstance(entries, list):
        read = sum(int(e.get("value", 0)) for e in entries if e.get("op", "").lower() == "read")
        write = sum(int(e.get("value", 0)) for e in entries if e.get("op", "").lower() == "write")
    return rx, tx, read, write


def io_rates(previous, current, elapsed):
    """Never turn a missing sample, counter reset or restart into false traffic."""
    if elapsed <= 0:
        return (None,) * 4
    return tuple((b - a) / elapsed if a is not None and b is not None and b >= a else None
                 for a, b in zip(previous, current))


def _io_sample_one(path, cid):
    client = _DockerUnixHTTP(path)
    try:
        client.request("GET", "/containers/" + cid + "/stats?stream=false&one-shot=true")
        response = client.getresponse()
        if response.status != 200:
            return None
        return time.monotonic(), io_counters(json.loads(response.read()))
    except (OSError, ValueError, TypeError, http.client.HTTPException):
        return None
    finally:
        client.close()


def _io_normalize(value):
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def _io_match(service, containers):
    if service.get("container_name"):
        exact = [c for c in containers if c["name"] == service["container_name"]]
        if len(exact) == 1:
            return exact[0]
    keys = {_io_normalize(service.get("id", "")), _io_normalize(service.get("name", ""))}
    aliases = {"immich": {"immichserver"}, "seerr": {"jellyseerr", "overseerr"},
               "qbittorrent": {"qbittorrentvpn"}}
    for key in list(keys):
        keys.update(aliases.get(key, set()))
    keys.discard("")
    matches = [c for c in containers if keys.intersection(
        {_io_normalize(c["name"]), _io_normalize(c["compose"])})]
    return matches[0] if len(matches) == 1 else None


def _io_owner(container, containers):
    mode = container["network"]
    if not mode.startswith("container:"):
        return container
    target = mode.split(":", 1)[1]
    matches = [c for c in containers if c["id"].startswith(target) or c["name"] == target]
    return matches[0] if len(matches) == 1 else None


def io_format_rate(value):
    if value is None:
        return "—"
    if value < 1024:
        return f"{value:.0f} B/s"
    if value < 1024 ** 2:
        return f"{value / 1024:.1f} KiB/s"
    if value < 1024 ** 3:
        return f"{value / 1024 ** 2:.1f} MiB/s"
    return f"{value / 1024 ** 3:.1f} GiB/s"


def sample_service_io(config, previous):
    """Collect one batch; return per-card strings and a new counter baseline."""
    result = {}
    local_hosts = {"localhost", "127.0.0.1", "::1", socket.gethostname().lower(),
                   socket.getfqdn().lower()}
    services = [s for s in config["services"] if
                (urlsplit(resolve_url(s["url"], config["server_host"])).hostname or "").lower()
                in local_hosts]
    for s in config["services"]:
        result[s["id"]] = ("Net: —", "Disk: —", "Local Docker metrics unavailable for this launcher.")
    if not services:
        return result, {}
    try:
        path = _io_socket()
        ids = _io_docker("ps", "--no-trunc", "--quiet").split()
        if not ids:
            return result, {}
        template = '{{json .Id}}\t{{json .Name}}\t{{json (index .Config.Labels "com.docker.compose.service")}}\t{{json .HostConfig.NetworkMode}}\t{{json .State.StartedAt}}'
        lines = _io_docker("inspect", "--format", template, *ids).splitlines()
        containers = []
        for line in lines:
            cid, name, compose, network, started = [json.loads(x) for x in line.split("\t")]
            containers.append({"id": cid, "name": name.lstrip("/"), "compose": compose or "",
                               "network": network, "started": started})
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return result, {}

    matched = {s["id"]: _io_match(s, containers) for s in services}
    owners = {c["id"]: _io_owner(c, containers) for c in containers}
    shared = {o["id"] for c in containers if (o := owners[c["id"]]) and o["id"] != c["id"]}
    wanted = {}
    for c in matched.values():
        if c:
            wanted[c["id"]] = c
            owner = owners[c["id"]]
            if owner:
                wanted[owner["id"]] = owner
    baseline = {}
    rates = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        tasks = {cid: pool.submit(_io_sample_one, path, cid) for cid in wanted}
        for cid, task in tasks.items():
            sample = task.result()
            if sample is None:
                continue
            now, counters = sample
            key = (cid, wanted[cid]["started"])
            baseline[key] = (now, counters)
            if key in previous:
                before, old = previous[key]
                rates[cid] = io_rates(old, counters, now - before)

    for sid, c in matched.items():
        if not c:
            continue
        cid = c["id"]
        owner = owners[cid]
        disk = rates.get(cid, (None,) * 4)[2:]
        net = (None, None)
        network_label = "Net"
        tooltip = "Live Docker network RX/TX and block-device read/write rates. Disk cache and network filesystems may not be counted."
        if owner and owner["network"] not in ("host", "none") and not owner["network"].startswith("container:"):
            net = rates.get(owner["id"], (None,) * 4)[:2]
            if owner["id"] in shared:
                network_label = "Net shared"
                tooltip += " Network counters are shared through " + owner["name"] + "; not individual app traffic."
        elif c["network"] == "host":
            tooltip += " Host networking cannot be attributed per container."
        result[sid] = (f"{network_label}: ↓ {io_format_rate(net[0])}  ↑ {io_format_rate(net[1])}",
                       f"Disk: R {io_format_rate(disk[0])}  W {io_format_rate(disk[1])}", tooltip)
    return result, baseline


# Read-only discovery of locally published Compose web applications.
_DISCOVERY_KNOWN = {
    "romarr": ("ROMarr", "Games", "RA", "violet", 6868),
    "romm": ("RomM", "Games", "RM", "green", 8080),
}
_DISCOVERY_INFRA = re.compile(
    r"(^|[-_.])(?:db|database|mariadb|mysql|postgres(?:ql)?|redis|memcached|"
    r"mongo(?:db)?|gluetun|vpn|worker|sidecar|flaresolverr)(?:$|[-_.])", re.I
)


def _discovery_local(config):
    host = config.get("server_host", "").strip("[]").lower()
    return host in {"localhost", "127.0.0.1", "::1",
                    socket.gethostname().lower(), socket.getfqdn().lower()}


def _discovery_web(port):
    for cls, scheme in ((http.client.HTTPConnection, "http"),
                        (http.client.HTTPSConnection, "https")):
        conn = cls("127.0.0.1", port, timeout=0.6)
        try:
            conn.request("HEAD", "/")
            response = conn.getresponse()
            if 100 <= response.status <= 599:
                return scheme
        except (OSError, http.client.HTTPException, ValueError):
            pass
        finally:
            conn.close()
    return None


def discovery_candidates(config, containers, probe=_discovery_web, include_ignored=False):
    """Propose launchers without modifying configuration or Docker."""
    if not _discovery_local(config):
        return []
    ignored = set(config.get("discovery_ignored", [])) if not include_ignored else set()
    names = {_io_normalize(s.get(k, "")) for s in config["services"] for k in ("id", "name")}
    identities = {s.get("discovery_key") for s in config["services"]}
    used_ports = set()
    for s in config["services"]:
        parsed = urlsplit(resolve_url(s["url"], config["server_host"]))
        if _discovery_local({"server_host": parsed.hostname or ""}):
            used_ports.add(parsed.port or (443 if parsed.scheme == "https" else 80))
    results = []
    for item in sorted(containers, key=lambda x: x.get("Name", "")):
        labels = (item.get("Config") or {}).get("Labels") or {}
        project = labels.get("com.docker.compose.project")
        service = labels.get("com.docker.compose.service")
        name = item.get("Name", "").lstrip("/")
        if not project or not service or not name or not (item.get("State") or {}).get("Running"):
            continue
        key = project + "/" + service
        if key in ignored or key in identities:
            continue
        if any(_io_normalize(n) in names for n in (service, name)):
            continue
        if _DISCOVERY_INFRA.search(service) or _DISCOVERY_INFRA.search(name):
            continue
        known = _DISCOVERY_KNOWN.get(service.lower()) or _DISCOVERY_KNOWN.get(name.lower())
        bindings = (item.get("NetworkSettings") or {}).get("Ports") or {}
        ports = set()
        for internal, entries in bindings.items():
            if not internal.endswith("/tcp") or not entries:
                continue
            if known and internal != f"{known[4]}/tcp":
                continue
            for entry in entries:
                if entry.get("HostIp") not in ("0.0.0.0", "127.0.0.1", ""):
                    continue
                try:
                    port = int(entry["HostPort"])
                except (ValueError, TypeError, KeyError):
                    continue
                if 0 < port < 65536 and port not in used_ports:
                    ports.add(port)
        for port in sorted(ports):
            scheme = "http" if known else probe(port)
            if scheme not in ("http", "https"):
                continue
            title, group, mark, accent = known[:4] if known else (
                name, "Tools", name[:2].upper(), "blue")
            results.append({"id": "docker:" + key, "discovery_key": key,
                            "container_name": name, "name": title,
                            "url": f"{scheme}://{{host}}:{port}", "group": group,
                            "mark": mark, "accent": accent, "widget": True})
            identities.add(key)
            used_ports.add(port)
            break
    return results


def discover_dashboard_apps(config, include_ignored=False):
    if not _discovery_local(config):
        return []
    _io_socket()  # Refuse remote Docker contexts.
    ids = _io_docker("ps", "-q").split()
    if not ids:
        return []
    items = json.loads(_io_docker("inspect", *ids))
    return discovery_candidates(config, items, include_ignored=include_ignored)



# --- ChatGPT request bridge (kept in an OTA-compatible module) ---
BRIDGE_CONFIG = CONFIG_FILE.parent / "chatgpt-bridge.json"
BRIDGE_UNIT = "media-dock-chatgpt-bridge.service"
BRIDGE_HEADERS = ["request_id", "type", "title", "year", "quality", "seasons",
                  "status", "result"]
BRIDGE_SCOPE = "https://www.googleapis.com/auth/spreadsheets"


def bridge_load():
    if not BRIDGE_CONFIG.exists():
        return {"sheet_id": "", "credentials": "", "api_key": "",
                "interval": 15, "enabled": False}
    return json.loads(BRIDGE_CONFIG.read_text(encoding="utf-8"))


def bridge_validate(settings):
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,200}", settings["sheet_id"]):
        raise ValueError("Enter the Google spreadsheet ID (not the full URL).")
    key = settings["api_key"]
    if not key or any(c.isspace() for c in key):
        raise ValueError("Enter the Seerr API key.")
    path = Path(settings["credentials"]).expanduser()
    if not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("Service account JSON must exist and be private (chmod 600).")
    if not 15 <= int(settings["interval"]) <= 3600:
        raise ValueError("Polling interval must be 15–3600 seconds.")
    return dict(settings, credentials=str(path.resolve()), interval=int(settings["interval"]))


def bridge_save(settings):
    BRIDGE_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=BRIDGE_CONFIG.parent, prefix=".bridge-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
        os.replace(name, BRIDGE_CONFIG)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def bridge_systemd(enabled):
    unit_dir = Path.home() / ".config/systemd/user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit = unit_dir / BRIDGE_UNIT
    if enabled:
        unit.write_text(
            "[Unit]\nDescription=Media Dock ChatGPT request bridge\n"
            "[Service]\nType=simple\n"
            "ExecStart=/usr/bin/python3 %h/.local/share/media-dock/config.py --chatgpt-bridge\n"
            "Restart=on-failure\nRestartSec=15\nUMask=0077\nNoNewPrivileges=true\n"
            "[Install]\nWantedBy=default.target\n", encoding="utf-8")
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True, timeout=15)
        subprocess.run(["systemctl", "--user", "enable", "--now", BRIDGE_UNIT], check=True, timeout=15)
        subprocess.run(["systemctl", "--user", "restart", BRIDGE_UNIT], check=True, timeout=15)
    elif unit.exists():
        subprocess.run(["systemctl", "--user", "disable", "--now", BRIDGE_UNIT], check=True, timeout=15)


class BridgeReview(ValueError):
    """A queue row needs a human decision rather than automatic retries."""


def bridge_normalize(title):
    import unicodedata
    text = unicodedata.normalize("NFKD", str(title)).casefold()
    return "".join(c for c in text if c.isalnum())


def bridge_match(results, kind, title, year):
    target = bridge_normalize(title)
    matches = {}
    for item in results:
        if item.get("mediaType") != kind:
            continue
        date = item.get("releaseDate" if kind == "movie" else "firstAirDate") or ""
        names = [item.get("title"), item.get("originalTitle")] if kind == "movie" else [
            item.get("name"), item.get("originalName")]
        if str(date)[:4] == str(year) and any(bridge_normalize(n or "") == target for n in names):
            if isinstance(item.get("id"), int):
                matches[item["id"]] = item
    if len(matches) != 1:
        raise BridgeReview("No unique exact title/year match; verify title and year.")
    return next(iter(matches.values()))


def bridge_request(row, seerr):
    """Accept only structured movie/TV requests; never execute queue content."""
    rid, kind, title, year, quality, seasons, status, result = (list(row) + [""] * 8)[:8]
    if not rid or kind not in ("movie", "tv") or not title or len(str(title)) > 250:
        raise BridgeReview("Missing ID, title, or valid media type.")
    if not str(year).isdigit() or not 1880 <= int(year) <= 2100:
        raise BridgeReview("A four-digit release year is required.")
    if quality not in ("", "standard", "4k"):
        raise BridgeReview("Quality must be standard or 4k.")
    if kind == "tv" and seasons != "all":
        raise BridgeReview("This version supports TV requests for all seasons only.")
    if kind == "movie" and seasons:
        raise BridgeReview("Movie rows cannot specify seasons.")
    four_k = quality == "4k"
    from urllib.parse import urlencode
    query = "/search?" + urlencode({"query": title, "page": 1})
    first = seerr("GET", query)
    pages = int(first.get("totalPages", 1))
    if pages > 10:
        raise BridgeReview("Too many search results; use a more specific title.")
    items = list(first.get("results", []))
    for page in range(2, pages + 1):
        items.extend(seerr("GET", "/search?" + urlencode({"query": title, "page": page})).get("results", []))
    match = bridge_match(items, kind, title, year)
    details = seerr("GET", f"/{kind}/{match['id']}")
    info = details.get("mediaInfo") or {}
    state = info.get("status4k" if four_k else "status", 1)
    if state == 5:
        return "available", f"Already available (TMDB {match['id']})"
    if state in (2, 3):
        return "duplicate", f"Already pending or processing (TMDB {match['id']})"
    if state == 4:
        raise BridgeReview("Partially available; inspect missing seasons in Seerr.")
    if state not in (1, 6, None):
        raise BridgeReview("Unexpected Seerr media status.")
    # A failed or declined request needs manual inspection, not repeated submissions.
    existing = [x for x in info.get("requests", []) if bool(x.get("is4k")) == four_k]
    if existing:
        raise BridgeReview("Existing request history; inspect in Seerr before resubmitting.")
    body = {"mediaType": kind, "mediaId": match["id"], "is4k": four_k}
    if kind == "tv":
        body["seasons"] = "all"
    created = seerr("POST", "/request", body)
    if not isinstance(created.get("id"), int):
        raise RuntimeError("Seerr did not return a request ID")
    return "submitted", f"Seerr request {created['id']} (TMDB {match['id']})"


def bridge_seerr_client(key):
    from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = build_opener(ProxyHandler({}), NoRedirect())
    def call(method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request("http://127.0.0.1:5055/api/v1" + path, data=data,
                      method=method, headers={"X-Api-Key": key, "Content-Type": "application/json"})
        with opener.open(req, timeout=20) as response:
            return json.load(response)
    return call


def bridge_poll(settings):
    # Optional dependency: installed only when the integration is configured.
    from google.oauth2.service_account import Credentials
    from google.auth.transport.requests import AuthorizedSession
    from urllib.parse import quote
    from urllib.error import HTTPError
    credentials = Credentials.from_service_account_file(settings["credentials"], scopes=[BRIDGE_SCOPE])
    url = "https://sheets.googleapis.com/v4/spreadsheets/" + settings["sheet_id"] + "/values/"
    seerr = bridge_seerr_client(settings["api_key"])
    with AuthorizedSession(credentials) as session:
        def read(range_name):
            response = session.get(url + quote(range_name, safe=""), timeout=30)
            response.raise_for_status()
            return response.json().get("values", [])
        def write(index, status, result):
            response = session.put(url + quote(f"Requests!G{index}:H{index}", safe=""),
                                   params={"valueInputOption": "RAW"},
                                   json={"values": [[status, result]]}, timeout=30)
            response.raise_for_status()
        rows = read("Requests!A1:H")
        if not rows or rows[0] != BRIDGE_HEADERS:
            raise ValueError("Queue header mismatch; see bridge setup instructions.")
        ids = [str(r[0]) for r in rows[1:] if r and r[0]]
        for index, row in enumerate(rows[1:], 2):
            row = (row + [""] * 8)[:8]
            if row[6] != "queued":
                continue
            # Re-read immediately before any external mutation. Queue must be append-only.
            current = read(f"Requests!A{index}:H{index}")
            if not current or (current[0] + [""] * 8)[:8] != row:
                continue
            if ids.count(str(row[0])) != 1:
                write(index, "review", "Missing or duplicated request ID.")
                continue
            # Claim before sending. A crash leaves a visible 'processing' row for
            # manual reconciliation rather than blindly issuing a second request.
            write(index, "processing", "Checking Seerr")
            try:
                status, detail = bridge_request(row, seerr)
            except BridgeReview as exc:
                status, detail = "review", str(exc)
            except HTTPError as exc:
                status, detail = "review", f"Seerr HTTP {exc.code}; check service before retrying."
            except Exception:
                status, detail = "review", "Request outcome uncertain; inspect Seerr before retrying."
            # Never overwrite a moved/edited row.
            current = read(f"Requests!A{index}:G{index}")
            if current and (current[0] + [""] * 7)[:7] == row[:6] + ["processing"]:
                write(index, status, detail)


def bridge_run():
    import time
    import sys
    import fcntl
    BRIDGE_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with (BRIDGE_CONFIG.parent / "chatgpt-bridge.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        while True:
            settings = bridge_load()
            if not settings.get("enabled"):
                return
            try:
                bridge_poll(bridge_validate(settings))
                print("Media Dock bridge: queue checked", flush=True)
            except Exception as exc:
                # Do not log URLs, credentials, response bodies, or user queue data.
                print("Media Dock bridge: " + type(exc).__name__ +
                      "; check configuration and connection", file=sys.stderr, flush=True)
            time.sleep(max(15, min(3600, int(settings.get("interval", 15)))))



# --- Opt-in remote access ---

import contextlib
import html
import re
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import ProxyHandler, build_opener

REMOTE_FILE = Path.home() / ".config/media-dock/remote-access.json"
REMOTE_ORIGIN = "127.0.0.1:8765"
REMOTE_AUTH = "127.0.0.1:8766"
REMOTE_METRICS = "127.0.0.1:8767"
REMOTE_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}")


def remote_load(path=REMOTE_FILE):
    return remote_validate(json.loads(path.read_text(encoding="utf-8")))


def remote_validate(settings):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", settings["team"]):
        raise ValueError("Use the short Cloudflare Access team name.")
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", settings["tunnel"]):
        raise ValueError("Use the named tunnel UUID.")
    routes = [settings["portal"], *settings["services"]]
    hosts = set()
    audiences = set()
    for route in routes:
        host = route["host"]
        if not REMOTE_HOST.fullmatch(host) or host in hosts:
            raise ValueError("Use distinct lowercase fully qualified hostnames.")
        hosts.add(host)
        if (not re.fullmatch(r"[a-f0-9]{64}", route["audience"])
                or route["audience"] in audiences):
            raise ValueError("Each hostname needs its Cloudflare Access application audience.")
        audiences.add(route["audience"])
        emails = route["users"]
        if not isinstance(emails, list) or not emails or any(
            not isinstance(email, str) or not re.fullmatch(r"[^\s@]+@[^\s@]+", email)
            for email in emails
        ):
            raise ValueError("Each hostname needs an explicit list of permitted email addresses.")
    if "port" in settings["portal"]:
        raise ValueError("The Media Dock portal cannot be a native service.")
    for route in settings["services"]:
        if (type(route["port"]) is not int or not 1 <= route["port"] <= 65535
                or route["port"] in (8765, 8766, 8767)):
            raise ValueError("Use an existing local web service port.")
        if route.get("native_auth_verified") is not True:
            raise ValueError("Verify that the native app requires login from loopback first.")
        if not isinstance(route["name"], str) or not route["name"].strip():
            raise ValueError("Enter a service name.")
    return settings


def remote_save(settings, path=REMOTE_FILE):
    remote_validate(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(settings, file, indent=2)
            file.write("\n")
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def remote_identity(token, route, issuer, keys):
    import jwt

    if not token or len(token) > 8192:
        return None
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
            return None
        key = keys.get_signing_key(header["kid"]).key
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=issuer,
                            audience=route["audience"],
                            options={"require": ["exp", "iat", "sub", "email"]})
        email = claims["email"]
        if isinstance(email, str) and email.casefold() in {
            value.casefold() for value in route["users"]
        }:
            return email.casefold()
    except (jwt.PyJWTError, OSError, ValueError):
        return None
    return None


def remote_proxy_config(settings):
    routes = []

    def proxy(address, request_headers=None, response_headers=None, rewrite=None):
        handler = {"handler": "reverse_proxy", "upstreams": [{"dial": address}]}
        headers = {}
        if request_headers:
            headers["request"] = request_headers
        if response_headers:
            headers["response"] = response_headers
        if headers:
            handler["headers"] = headers
        if rewrite:
            handler["rewrite"] = rewrite
        return handler

    for route in [settings["portal"], *settings["services"]]:
        host = route["host"]
        auth = proxy(REMOTE_AUTH, {"set": {"Host": [host], "X-Media-Dock-Authorize": ["1"],
                                       "X-Media-Dock-Method": ["{http.request.method}"]}},
                     rewrite={"method": "GET", "uri": "/authorize?"})
        auth["handle_response"] = [{"match": {"status_code": [204]}, "routes": [{"handle": [{
            "handler": "headers", "request": {"set": {
                "X-Media-Dock-Cookie": ["{http.reverse_proxy.header.X-Media-Dock-Cookie}"]}}}]}]}]
        if "port" in route:
            target = proxy(
                f"127.0.0.1:{route['port']}",
                {"delete": ["Cf-*", "Forwarded", "X-Forwarded-For", "X-Forwarded-Port",
                            "X-Forwarded-User", "X-Forwarded-Email", "X-Real-IP", "Remote-User",
                            "X-Media-Dock-Authorize", "X-Media-Dock-Method"],
                 "set": {"Cookie": ["{http.request.header.X-Media-Dock-Cookie}"],
                         "X-Forwarded-Proto": ["https"], "X-Forwarded-Host": [host]}},
                {"delete": ["Service-Worker-Allowed"],
                 "set": {"Cache-Control": ["private, no-store"]},
                 "replace": {"Set-Cookie": [{"search_regexp": r"(?i);\s*Domain=[^;]*",
                                            "replace": ""}]}},
            )
            target["headers"]["request"]["delete"].append("X-Media-Dock-Cookie")
        else:
            target = proxy(REMOTE_AUTH, {"set": {"Host": [host]},
                                         "delete": ["X-Media-Dock-Authorize", "X-Media-Dock-Method", "X-Media-Dock-Cookie"]})
        # The authorization response handler resumes only on an explicit HTTP 204.
        handlers = [{"handle": [auth, target]}]
        routes.append({"match": [{"host": [host]}],
                       "handle": [{"handler": "subroute", "routes": handlers}],
                       "terminal": True})
    routes.append({"handle": [{"handler": "static_response", "status_code": 404}]})
    return {"admin": {"disabled": True}, "apps": {"http": {"servers": {
        "media_dock": {"listen": [REMOTE_ORIGIN], "automatic_https": {"disable": True},
                       "routes": routes}}}}}


def remote_portal_handler(settings):
    import jwt

    portal = settings["portal"]
    routes = {route["host"]: route for route in [portal, *settings["services"]]}
    issuer = f"https://{settings['team']}.cloudflareaccess.com"
    keys = jwt.PyJWKClient(issuer + "/cdn-cgi/access/certs", lifespan=300, timeout=5)
    opener = build_opener(ProxyHandler({}))

    class Gateway(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def send_content(self, status, body="", content_type="text/plain; charset=utf-8",
                         native_cookie=None):
            content = body.encode() if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'unsafe-inline'; "
                             "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            if native_cookie:
                self.send_header("X-Media-Dock-Cookie", native_cookie)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)

        def do_GET(self):
            route = routes.get(self.headers.get("Host"))
            token = self.headers.get_all("Cf-Access-Jwt-Assertion", [])
            email = remote_identity(token[0], route, issuer, keys) if route and len(token) == 1 else None
            if not email:
                self.send_content(403, "Access denied")
                return
            if self.path == "/authorize" and self.headers.get("X-Media-Dock-Authorize") == "1":
                origin = self.headers.get("Origin")
                method = self.headers.get("X-Media-Dock-Method")
                if (origin and origin != f"https://{route['host']}"
                        and (method not in ("GET", "HEAD", "OPTIONS") or self.headers.get("Upgrade"))):
                    self.send_content(403, "Cross-origin request denied")
                    return
                cookies = "; ".join(
                    part.strip() for line in self.headers.get_all("Cookie", [])
                    for part in line.split(";")
                    if part.strip() and not part.strip().partition("=")[0].strip().lower().startswith(("cf_", "__cf"))
                )
                self.send_content(204, native_cookie=cookies)
                return
            if route != portal or self.path == "/authorize":
                self.send_content(404)
                return
            if self.path == "/status":
                try:
                    with opener.open(f"http://{REMOTE_METRICS}/ready", timeout=2) as response:
                        connected = response.status == 200
                except OSError:
                    connected = False
                self.send_content(200, json.dumps({"connected": connected}), "application/json")
            elif self.path == "/manifest.webmanifest":
                manifest = {"name": "Media Dock", "short_name": "Media Dock", "start_url": "/",
                            "display": "standalone", "background_color": "#101923",
                            "theme_color": "#101923",
                            "icons": [{"src": f"/icon-{size}.png", "type": "image/png",
                                       "sizes": f"{size}x{size}", "purpose": "any"}
                                      for size in (192, 512)]}
                self.send_content(200, json.dumps(manifest), "application/manifest+json")
            elif self.path in ("/icon-192.png", "/icon-512.png"):
                import gi

                gi.require_version("GdkPixbuf", "2.0")
                from gi.repository import GdkPixbuf
                size = int(self.path.removeprefix("/icon-").removesuffix(".png"))
                icon = Path(__file__).resolve().parent / "assets/media-dock.svg"
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon), size, size, True)
                _, data = pixbuf.save_to_bufferv("png", [], [])
                self.send_content(200, data, "image/png")
            elif self.path == "/connection.js":
                self.send_content(200, """
const state = document.querySelector('#connection');
async function update() {
  try {
    const response = await fetch('/status', {cache: 'no-store', redirect: 'error'});
    if (!response.ok) throw Error();
    state.textContent = (await response.json()).connected ? 'Tunnel connected' : 'Tunnel reconnecting';
  } catch { state.textContent = 'Connection unavailable. Sign in again if it persists.'; }
}
addEventListener('online', update);
setInterval(update, 10000);
update();
""", "text/javascript")
            elif self.path == "/":
                cards = "".join(
                    f'<a class="service" href="https://{item["host"]}/">{html.escape(item["name"])}</a>'
                    for item in settings["services"]
                    if email in {user.casefold() for user in item["users"]}
                )
                self.send_content(200, """<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#101923"><link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="/icon-192.png"><link rel="apple-touch-icon" href="/icon-192.png"><title>Media Dock</title>
<style>
body{background:#101923;color:#eaf2f8;font:1rem system-ui;margin:0}
main{max-width:65rem;margin:auto;padding:clamp(1rem,4vw,3rem)}
h1{font-size:clamp(2rem,6vw,3.5rem);margin-bottom:.25rem}
nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr));gap:1rem}
.service{background:#1e3144;border:1px solid #48627a;padding:1rem;color:inherit;
border-radius:.65rem;text-decoration:none;font-weight:650}
.service:hover,.service:focus-visible{background:#2e4962}
#connection{color:#b3cadd;margin-bottom:2rem}
</style><script defer src="/connection.js"></script></head><body><main>
<h1>Media Dock</h1><p id="connection" role="status">Checking tunnel connection…</p>
<nav aria-label="Media services">""" + (cards or "<p>No services assigned to your account.</p>") +
                                  "</nav></main></body></html>", "text/html; charset=utf-8")
            else:
                self.send_content(404)

        do_HEAD = do_GET

    return Gateway


def remote_run():
    settings = remote_load()
    credential = REMOTE_FILE.parent / (settings["tunnel"] + ".json")
    if not credential.is_file() or credential.stat().st_mode & 0o077:
        raise ValueError("Store the named tunnel credential in a private local file (mode 0600).")
    tunnel_routes = [
        {"hostname": route["host"], "service": f"http://{REMOTE_ORIGIN}",
         "originRequest": {"access": {"required": True, "teamName": settings["team"],
                                      "audTag": [route["audience"]]}}}
        for route in [settings["portal"], *settings["services"]]
    ]
    tunnel_routes.append({"service": "http_status:404"})
    with tempfile.TemporaryDirectory(prefix="media-dock-remote-") as directory:
        proxy_file = Path(directory) / "caddy.json"
        proxy_file.write_text(json.dumps(remote_proxy_config(settings)), encoding="utf-8")
        tunnel_file = Path(directory) / "tunnel.yml"
        # JSON is a subset of YAML accepted by cloudflared's config parser.
        tunnel_file.write_text(json.dumps({
            "tunnel": settings["tunnel"], "credentials-file": str(credential),
            "metrics": REMOTE_METRICS, "no-autoupdate": True, "ingress": tunnel_routes,
        }), encoding="utf-8")
        host, port = REMOTE_AUTH.split(":")
        with ThreadingHTTPServer((host, int(port)), remote_portal_handler(settings)) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            with contextlib.ExitStack() as cleanup:
                cleanup.callback(server.shutdown)
                processes = []
                for command in [
                    ["caddy", "run", "--config", str(proxy_file)],
                    ["cloudflared", "tunnel", "--config", str(tunnel_file), "run", settings["tunnel"]],
                ]:
                    process = subprocess.Popen(command)
                    processes.append(process)
                    cleanup.callback(remote_stop, process)
                previous = signal.signal(signal.SIGTERM, remote_interrupt)
                cleanup.callback(signal.signal, signal.SIGTERM, previous)
                while all(process.poll() is None for process in processes):
                    time.sleep(1)
                raise RuntimeError("Remote gateway stopped. Check the user service journal.")


def remote_interrupt(_signal_number, _frame):
    raise SystemExit(0)


def remote_stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

def remote_service_unit():
    import sys

    unit = Path.home() / ".config/systemd/user/media-dock-remote.service"
    credential = REMOTE_FILE.parent / (remote_load()["tunnel"] + ".json")
    if not credential.is_file() or credential.stat().st_mode & 0o077:
        raise ValueError("Install the named tunnel credential with permissions set to 0600.")
    # Validate optional runtime dependencies before changing service state.
    import shutil
    import jwt
    if not hasattr(jwt, "PyJWKClient") or not jwt.algorithms.has_crypto:
        raise RuntimeError("Install PyJWT and cryptography for system Python.")
    for command in ("caddy", "cloudflared"):
        if not shutil.which(command):
            raise RuntimeError(f"Install {command} before enabling remote access.")
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(
        "[Unit]\nDescription=Media Dock Cloudflare remote access\n"
        "[Service]\nType=simple\n"
        f"ExecStart={sys.executable} %h/.local/share/media-dock/config.py --remote-run\n"
        "Restart=on-failure\nRestartSec=10\nUMask=0077\nNoNewPrivileges=true\n"
        "[Install]\nWantedBy=default.target\n", encoding="utf-8",
    )
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", unit.name], check=True)
    subprocess.run(["systemctl", "--user", "restart", unit.name], check=True)


# --- Flight Recorder: local, read-only monitoring ---
import sqlite3
import hashlib
import stat
from contextlib import closing

FR_DIR = Path.home() / ".local/state/media-dock/flight-recorder"
FR_UNIT = "media-dock-flight-recorder.service"
FR_RETENTION = 90 * 86400
FR_INTERVAL = 60

def fr_db(path=None):
    path = Path(path) if path is not None else FR_DIR / "events.sqlite3"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Restrict the directory as well as the database and temporary journals.
    path.parent.chmod(0o700)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    path.chmod(0o600)
    db = sqlite3.connect(path, timeout=8)
    try:
        db.execute("PRAGMA busy_timeout=8000")
        db.execute("PRAGMA max_page_count=64000")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS fr_event (
                id INTEGER PRIMARY KEY, ts REAL NOT NULL, category TEXT NOT NULL,
                subject TEXT NOT NULL, detail TEXT NOT NULL, event_key TEXT UNIQUE);
            CREATE INDEX IF NOT EXISTS fr_event_ts ON fr_event(ts);
            CREATE TABLE IF NOT EXISTS fr_state (
                key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        return db
    except Exception:
        db.close()
        raise

def fr_get(db, key, default=None):
    row = db.execute("SELECT value FROM fr_state WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default

def fr_set(db, key, value):
    db.execute("INSERT OR REPLACE INTO fr_state VALUES (?,?)",
               (key, json.dumps(value, sort_keys=True)))

def fr_add(db, category, subject, detail, ts=None, event_key=None):
    db.execute("INSERT OR IGNORE INTO fr_event(ts,category,subject,detail,event_key) VALUES (?,?,?,?,?)",
               (time.time() if ts is None else ts, category, str(subject)[:300],
                str(detail)[:1500], event_key))

def fr_prune(db, now):
    db.execute("DELETE FROM fr_event WHERE ts < ?", (now - FR_RETENTION,))
    db.execute("DELETE FROM fr_event WHERE id IN (SELECT id FROM fr_event ORDER BY id DESC LIMIT -1 OFFSET 100000)")

def fr_command(*args):
    p = subprocess.run(args, text=True, capture_output=True, timeout=15)
    if p.returncode:
        raise RuntimeError("Monitoring command failed")
    return p.stdout

def fr_compose_hash(path):
    # No raw configuration, environment variables, or application logs saved.
    try:
        path = Path(path)
        if path.is_symlink() or not path.is_file():
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            meta = os.fstat(f.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_size > 2 * 1024 * 1024:
                return None
            data = f.read(2 * 1024 * 1024 + 1)
            return hashlib.sha256(data).hexdigest() if len(data) <= 2 * 1024 * 1024 else None
    except OSError:
        return None

def fr_collect():
    result = {}
    try:
        result["system"] = {"boot": Path("/proc/sys/kernel/random/boot_id").read_text().strip()}
    except OSError:
        pass
    try:
        mounts = {}
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            pre, post = line.split(" - ", 1)
            fields = pre.split()
            path = decode_mount_path(fields[4])
            fs = post.split()[0]
            if path == "/" or path.startswith(("/mnt/", "/media/", "/run/media/")) or fs in ("nfs", "nfs4", "cifs", "smb3"):
                mounts[path] = fs
        result["storage"] = mounts
        disk = {}
        for path in mounts:
            try:
                # Avoid a direct filesystem call in the recorder on a stale network mount.
                if mounts[path] in ("nfs", "nfs4", "cifs", "smb3", "fuse.sshfs"):
                    continue
                blocks, available = map(int, fr_command("stat", "-f", "-c", "%b %a", "--", path).split())
                if blocks:
                    disk[path] = "low (less than 10% free)" if available / blocks < .10 else "normal"
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                continue
        result["disk"] = disk
    except (OSError, ValueError, IndexError):
        pass
    try:
        ids = fr_command("docker", "ps", "-aq").split()
        containers, configs = {}, {}
        fmt = ('{{json .Name}}\t{{json .State.Status}}\t{{if .State.Health}}{{json .State.Health.Status}}{{else}}null{{end}}\t'
               '{{json .Image}}\t{{json .HostConfig.NetworkMode}}\t'
               '{{json (index .Config.Labels "com.docker.compose.project")}}\t'
               '{{json (index .Config.Labels "com.docker.compose.project.config_files")}}\t'
               '{{json .RestartCount}}')
        for start in range(0, len(ids), 80):
            for line in fr_command("docker", "inspect", "--format", fmt, *ids[start:start+80]).splitlines():
                name, state, health, image, network, project, files, restarts = map(json.loads, line.split("\t"))
                # Do not retain healthcheck command output, labels, secrets or raw inspect data.
                containers[name.lstrip("/")] = {"state": state,
                    "health": health,
                    "image": image, "network": network, "project": project,
                    "restarts": restarts}
                for filename in (files or "").split(","):
                    if filename and filename not in configs:
                        digest = fr_compose_hash(filename)
                        if digest is not None:
                            configs[filename] = digest
        result["docker"] = containers
        result["compose"] = configs
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        # Missing observations are unknown, not proof containers disappeared.
        pass
    return result

def fr_diff(db, old, new, now):
    for category, values in new.items():
        if category not in old:
            continue
        prior = old[category]
        for name in sorted(set(prior) | set(values)):
            if name not in values:
                fr_add(db, category, name, "No longer observed", now)
            elif name not in prior:
                fr_add(db, category, name, "Newly observed", now)
            elif prior[name] != values[name]:
                if category == "compose":
                    detail = "Configuration fingerprint changed"
                elif category == "docker":
                    detail = "; ".join(f"{k}: {prior[name].get(k)} → {v}" for k, v in values[name].items() if prior[name].get(k) != v)
                else:
                    detail = f"{prior[name]} → {values[name]}"
                fr_add(db, category, name, detail, now)

def fr_docker_events(db, since, until):
    # Docker retains only a limited recent event buffer. Poll overlapping windows
    # and deduplicate; this is not a guarantee of complete historical coverage.
    fmt = '{{json .TimeNano}}\t{{json .Action}}\t{{json .Actor.ID}}\t{{json (index .Actor.Attributes "name")}}'
    raw = fr_command("docker", "events", "--since", str(max(0, int(since))),
                     "--until", str(int(until)), "--filter", "type=container", "--format", fmt)
    for line in raw.splitlines():
        try:
            nano, action, cid, name = map(json.loads, line.split("\t"))
            if action not in ("create", "start", "stop", "die", "kill", "restart", "destroy", "oom", "pause", "unpause") and action not in ("health_status: healthy", "health_status: unhealthy", "health_status: starting"):
                continue
            fr_add(db, "docker-event", name or cid[:12], action, nano / 1e9,
                   f"{nano}:{cid}:{action}")
        except (ValueError, TypeError, AttributeError):
            continue

def fr_record_once(db, current, now):
    previous = fr_get(db, "snapshot", {})
    missing = sorted(set(("system", "storage", "disk", "docker", "compose")) - set(current))
    if fr_get(db, "missing") != missing:
        fr_add(db, "recorder", "Coverage",
               "Unavailable: " + ", ".join(missing) if missing else "All snapshot sources available", now)
    fr_diff(db, previous, current, now)
    # Preserve the prior observations of a temporarily unavailable source.
    fr_set(db, "snapshot", {**previous, **current})
    fr_set(db, "missing", missing)
    fr_set(db, "heartbeat", now)
    fr_prune(db, now)

def fr_run():
    with closing(fr_db()) as db:
        with db:
            fr_add(db, "recorder", "Flight Recorder", "Recording session started")
        last_sample = 0
        while True:
            now = time.time()
            if now - last_sample >= FR_INTERVAL or not last_sample:
                current = fr_collect()
                with db:
                    fr_record_once(db, current, time.time())
                last_sample = time.time()
            # Use a short past window on first launch rather than claiming old history.
            until = time.time() - 1
            since = fr_get(db, "event_cursor", until - 15)
            try:
                with db:
                    fr_docker_events(db, max(since - 2, until - FR_RETENTION), until)
                    fr_set(db, "event_cursor", until)
                    if fr_get(db, "event_source") != "available":
                        fr_add(db, "recorder", "Docker events", "Event source available")
                    fr_set(db, "event_source", "available")
            except (OSError, RuntimeError, subprocess.SubprocessError):
                with db:
                    if fr_get(db, "event_source") != "unavailable":
                        fr_add(db, "recorder", "Docker events", "Event source unavailable; history may be incomplete")
                    fr_set(db, "event_source", "unavailable")
            time.sleep(10)

def fr_mark_working(path=None):
    with closing(fr_db(path)) as db, db:
        heartbeat = fr_get(db, "heartbeat", 0)
        if time.time() - heartbeat > 150 or fr_get(db, "missing", ["unknown"]):
            raise RuntimeError("Wait for a fresh, complete snapshot before marking working.")
        fr_set(db, "baseline", {"ts": time.time(), "snapshot": fr_get(db, "snapshot", {})})
        fr_add(db, "baseline", "Known-good reference", "User marked the current observed configuration as working")

def fr_timeline(query="", category="", path=None):
    with closing(fr_db(path)) as db:
        rows = db.execute("""SELECT ts,category,subject,detail FROM fr_event
            WHERE (?='' OR category=?) AND
            (instr(lower(subject),lower(?)) OR instr(lower(detail),lower(?)) OR instr(lower(category),lower(?)))
            ORDER BY ts DESC,id DESC LIMIT 500""", (category, category, query, query, query)).fetchall()
        baseline = fr_get(db, "baseline")
        current = fr_get(db, "snapshot", {})
        changes = []
        if baseline:
            for kind, values in baseline["snapshot"].items():
                for name in sorted(set(values) | set(current.get(kind, {}))):
                    if values.get(name) != current.get(kind, {}).get(name):
                        changes.append(f"{kind}: {name}")
            for kind in sorted(set(current) - set(baseline["snapshot"])):
                changes.append(f"{kind}: newly observed")
        return {"rows": rows, "heartbeat": fr_get(db, "heartbeat", 0),
                "missing": fr_get(db, "missing", ["waiting for first snapshot"]) + (["Docker events"] if fr_get(db, "event_source") == "unavailable" else []),
                "baseline": baseline["ts"] if baseline else None, "changes": changes}

def fr_service(action):
    import sys
    unit = Path.home() / ".config/systemd/user" / FR_UNIT
    marker = FR_DIR / "disabled"
    FR_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    if action == "disable":
        marker.touch(mode=0o600)
        subprocess.run(["systemctl", "--user", "disable", "--now", FR_UNIT], check=True, timeout=30)
        return
    if action == "install" and marker.exists():
        return
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text("[Unit]\nDescription=Media Dock Flight Recorder\n"
        "[Service]\nType=simple\nExecStart=/usr/bin/python3 %h/.local/share/media-dock/config.py --flight-run\n"
        "Restart=on-failure\nRestartSec=15\nUMask=0077\nNoNewPrivileges=true\n"
        "[Install]\nWantedBy=default.target\n", encoding="utf-8")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True, timeout=30)
    subprocess.run(["systemctl", "--user", "enable", "--now", FR_UNIT], check=True, timeout=30)
    if action == "enable":
        marker.unlink(missing_ok=True)
    subprocess.run(["systemctl", "--user", "restart", FR_UNIT], check=True, timeout=30)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--flight-run"]:
        fr_run()
    elif len(sys.argv) == 2 and sys.argv[1] in ("--flight-enable", "--flight-disable", "--flight-install"):
        fr_service(sys.argv[1].removeprefix("--flight-"))
    elif sys.argv[1:] == ["--chatgpt-bridge"]:
        bridge_run()

    elif sys.argv[1:] == ["--remote-run"]:
        remote_run()
    elif sys.argv[1:] == ["--remote-enable"]:
        remote_service_unit()
    elif sys.argv[1:] == ["--remote-check"]:
        portal = remote_load()["portal"]["host"]
        print(f"Configuration valid for https://{portal}/")
        raise SystemExit(subprocess.call(["systemctl", "--user", "status",
                                          "media-dock-remote.service", "--no-pager"]))
    elif sys.argv[1:] == ["--remote-disable"]:
        subprocess.run(["systemctl", "--user", "disable", "--now",
                        "media-dock-remote.service"], check=True)
