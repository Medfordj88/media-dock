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
