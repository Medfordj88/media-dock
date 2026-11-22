#!/usr/bin/env python3
"""User-initiated, digest-verified GitHub Releases updater for Media Dock.

By default --check only reads release metadata; --install is deliberately
explicit. A local authenticated GitHub CLI lets private repositories work
without placing tokens in app files. User preferences are stored elsewhere.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from version import VERSION, REPOSITORY, RELEASE_ASSET

INSTALL_DIR = Path.home() / ".local/share/media-dock"
BACKUP_DIR = Path.home() / ".local/share/media-dock-previous"
MAX_ARCHIVE = 8 * 1024 * 1024
MAX_UNPACKED = 22 * 1024 * 1024
ALLOWED = {
    "install.sh", "uninstall.sh", "update.py", "updater.py", "version.py",
    "config.py", "drive_shortcuts.py", "media_dock.py", "widget.py", "wallpaper_widget.py",
    "stack_health.py", "flow_chart.py", "automation_backend.py",
    "automation_center.py", "wallpaper.conky.in",
    "assets/media-dock.svg", "README.md",
}


class UpdateError(Exception):
    pass


def numeric_version(value: str) -> tuple[int, int, int]:
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", value):
        raise UpdateError("Invalid release version tag")
    return tuple(map(int, value.lstrip("v").split(".")))


def github_cli_available() -> bool:
    if not shutil.which("gh"):
        return False
    try:
        return subprocess.run(["gh", "auth", "status", "-h", "github.com"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=6).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def latest_release() -> dict:
    """Prefer locally authenticated gh (works with private repositories)."""
    if github_cli_available():
        try:
            proc = subprocess.run(["gh", "api", f"repos/{REPOSITORY}/releases/latest"],
                                  check=True, capture_output=True, text=True, timeout=20)
            return json.loads(proc.stdout)
        except (subprocess.CalledProcessError, ValueError, subprocess.TimeoutExpired) as exc:
            raise UpdateError(f"GitHub CLI release lookup failed: {exc}") from exc
    request = urllib.request.Request(
        f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
        headers={"User-Agent": "Media-Dock-Updater", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except (urllib.error.URLError, ValueError, OSError) as exc:
        raise UpdateError(
            "Could not check releases. For a private repository, install GitHub CLI "
            "and run 'gh auth login' on this computer. " + str(exc)
        ) from exc


def inspect_release(release: dict, current: str = VERSION) -> dict:
    tag = str(release.get("tag_name", ""))
    if not release or release.get("draft") or release.get("prerelease"):
        raise UpdateError("No stable published release found")
    remote = numeric_version(tag)
    current_tuple = numeric_version(current)
    assets = [a for a in release.get("assets", []) if a.get("name") == RELEASE_ASSET]
    if not assets:
        raise UpdateError(f"Release {tag} is missing {RELEASE_ASSET}")
    asset = assets[0]
    digest = asset.get("digest", "")
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", str(digest)):
        raise UpdateError("Release asset has no verified SHA-256 digest; refusing update")
    # Download only the file published with the release, never arbitrary URLs.
    return {"current": current, "latest": tag, "available": remote > current_tuple,
            "digest": digest.split(":", 1)[1].lower(), "asset": asset,
            "release_url": release.get("html_url", "")}


def download_release(meta: dict, destination: Path) -> None:
    if github_cli_available():
        try:
            subprocess.run(["gh", "release", "download", meta["latest"],
                            "--repo", REPOSITORY, "--pattern", RELEASE_ASSET,
                            "--dir", str(destination.parent), "--clobber"],
                           check=True, capture_output=True, timeout=90)
        except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired) as exc:
            raise UpdateError(f"Release download failed: {exc}") from exc
    else:
        url = str(meta["asset"].get("browser_download_url", ""))
        expected_prefix = f"https://github.com/{REPOSITORY}/releases/download/"
        if not url.startswith(expected_prefix) or not url.endswith("/" + RELEASE_ASSET):
            raise UpdateError("Unexpected release download URL")
        request = urllib.request.Request(url, headers={"User-Agent": "Media-Dock-Updater"})
        try:
            with urllib.request.urlopen(request, timeout=30) as stream, destination.open("wb") as output:
                shutil.copyfileobj(_LimitedReader(stream, MAX_ARCHIVE), output)
        except (OSError, urllib.error.URLError, ValueError) as exc:
            raise UpdateError(f"Download failed: {exc}") from exc
    if not destination.exists() or destination.stat().st_size > MAX_ARCHIVE:
        raise UpdateError("Update archive is missing or unexpectedly large")
    with destination.open("rb") as download:
        digest = hashlib.file_digest(download, "sha256").hexdigest()
    if digest != meta["digest"]:
        raise UpdateError("Downloaded archive SHA-256 does not match GitHub release digest")


class _LimitedReader:
    def __init__(self, input_stream, max_bytes):
        self.input_stream = input_stream
        self.remaining = max_bytes
    def read(self, count=-1):
        if count == -1:
            count = self.remaining + 1
        data = self.input_stream.read(min(count, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise UpdateError("Update archive is too large")
        return data


def safe_extract(archive: Path, destination: Path, expected_tag: str | None = None) -> Path:
    with zipfile.ZipFile(archive) as zf:
        members = [i for i in zf.infolist() if not i.is_dir()]
        if not members or sum(i.file_size for i in members) > MAX_UNPACKED:
            raise UpdateError("Invalid or oversized release archive")
        for member in members:
            p = Path(member.filename)
            if len(p.parts) != 2 and not (len(p.parts) == 3 and p.parts[1] == "assets"):
                raise UpdateError("Unexpected file in release archive")
            if p.parts[0] != "media-dock" or str(Path(*p.parts[1:])) not in ALLOWED:
                raise UpdateError("Unexpected file in release archive")
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise UpdateError("Symlinks are not allowed in releases")
        zf.extractall(destination)
    extracted = destination / "media-dock"
    if not (extracted / "install.sh").is_file() or not (extracted / "version.py").is_file():
        raise UpdateError("Release archive missing installer or version")
    if expected_tag:
        try:
            tree = ast.parse((extracted / "version.py").read_text(encoding="utf-8"))
            versions = [node.value.value for node in tree.body
                        if isinstance(node, ast.Assign)
                        and any(isinstance(t, ast.Name) and t.id == "VERSION" for t in node.targets)
                        and isinstance(node.value, ast.Constant)
                        and isinstance(node.value.value, str)]
            if len(versions) != 1 or numeric_version(versions[0]) != numeric_version(expected_tag):
                raise UpdateError("Release version does not match the GitHub tag")
        except (SyntaxError, UnicodeDecodeError, OSError) as exc:
            raise UpdateError("Release has invalid version metadata") from exc
    return extracted


def install_release(extracted: Path) -> None:
    """Keep last installation for rollback; config remains in ~/.config."""
    # Previous backup is kept until installation successfully completes.
    old_backup = BACKUP_DIR.with_name(BACKUP_DIR.name + ".older")
    if old_backup.exists():
        shutil.rmtree(old_backup)
    if BACKUP_DIR.exists():
        BACKUP_DIR.rename(old_backup)
    if INSTALL_DIR.exists():
        shutil.copytree(INSTALL_DIR, BACKUP_DIR)
    try:
        subprocess.run(["bash", str(extracted / "install.sh"), "--no-deps"],
                       check=True, timeout=80)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        if BACKUP_DIR.exists():
            if INSTALL_DIR.exists():
                shutil.rmtree(INSTALL_DIR)
            shutil.copytree(BACKUP_DIR, INSTALL_DIR)
        raise UpdateError(f"Install failed; previous app files restored: {exc}") from exc
    finally:
        if old_backup.exists():
            shutil.rmtree(old_backup)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Media Dock GitHub Releases updates")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--check", action="store_true", help="Check GitHub for a newer release")
    actions.add_argument("--install", action="store_true", help="Download and install latest release")
    actions.add_argument("--rollback", action="store_true", help="Restore the previous application version")
    args = parser.parse_args(argv)
    try:
        if args.rollback:
            if not BACKUP_DIR.exists():
                raise UpdateError("No previous installation to restore")
            with tempfile.TemporaryDirectory(prefix="media-dock-rollback-") as td:
                snapshot = Path(td) / "current"
                if INSTALL_DIR.exists():
                    shutil.copytree(INSTALL_DIR, snapshot)
                    shutil.rmtree(INSTALL_DIR)
                shutil.copytree(BACKUP_DIR, INSTALL_DIR)
                shutil.rmtree(BACKUP_DIR)
                if snapshot.exists():
                    shutil.copytree(snapshot, BACKUP_DIR)
            print("Previous Media Dock version restored. Restart the application.")
            return 0
        meta = inspect_release(latest_release())
        if args.check:
            print(json.dumps({k: meta[k] for k in ("current", "latest", "available", "release_url")}))
            return 0
        if not meta["available"]:
            print("Already on the latest published stable version.")
            return 0
        with tempfile.TemporaryDirectory(prefix="media-dock-update-") as temp:
            archive = Path(temp) / RELEASE_ASSET
            download_release(meta, archive)
            extracted = safe_extract(archive, Path(temp), meta["latest"])
            install_release(extracted)
        print(f"Media Dock updated to {meta['latest']}. Restart the launcher and widget.")
        return 0
    except UpdateError as exc:
        print(f"Update error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
