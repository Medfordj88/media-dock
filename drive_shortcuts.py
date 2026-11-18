"""Discover user-accessible Linux drives and build persistent folder shortcuts.

Only *mounted* volumes are auto-listed. A missing pinned location remains in
settings but is shown as unavailable; no mount commands or shell are executed.
This module intentionally does not depend on GTK to keep discovery testable.
"""
from __future__ import annotations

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
    # Inside /run, only removable-drive and GVFS locations belong here.
    if path.startswith("/run/") and not (
        path.startswith("/run/media/") or
        re.match(r"^/run/user/\d+/gvfs(?:/|$)", path)
    ):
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
        name = labels.get(path) or Path(path).name or path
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
    """Combine standard places, live mounts and pins, deduplicated by path."""
    home = home or Path.home()
    defaults = [
        {"name": "Home", "path": str(home), "kind": "home", "available": home.is_dir()},
        {"name": "File system", "path": "/", "kind": "drive", "available": True},
    ]
    downloads = home / "Downloads"
    if downloads.is_dir():
        defaults.insert(1, {"name": "Downloads", "path": str(downloads), "kind": "folder", "available": True})
    results = []
    by_path = {}
    for item in defaults + volumes:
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
