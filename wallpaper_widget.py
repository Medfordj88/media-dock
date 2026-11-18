#!/usr/bin/python3
"""Wallpaper-level Media Dock status panel for Conky on Xorg.

No Docker credentials are stored, no containers are changed, and status does
not depend on opening the Gluetun control API to the network.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

from config import default_config, load_config, resolve_url
from stack_health import get_vpn_report

APP_DIR = Path(__file__).resolve().parent
CONKY_CONFIG = APP_DIR / "wallpaper.conky"
PID_FILE = Path.home() / ".cache/media-dock-wallpaper.pid"
AUTOSTART = Path.home() / ".config/autostart/media-dock-wallpaper.desktop"


def conky_escape(text: str) -> str:
    # Prevent service names and user-controlled config fields from expanding
    # as Conky expressions or injecting new UI sections.
    return str(text).replace("$", "").replace("{", "").replace("}", "").replace("\n", " ")[:38]


def tcp_reachable(url: str) -> bool:
    import socket
    from urllib.parse import urlsplit
    try:
        url = urlsplit(url)
        port = url.port or (443 if url.scheme == "https" else 80)
        with socket.create_connection((url.hostname, port), timeout=0.7):
            return True
    except (OSError, TypeError, ValueError):
        return False


def draw_status(color: str, title: str, description: str) -> str:
    colors = {"green": "6DDDAB", "red": "FA858A", "amber": "F5C66C"}
    name = conky_escape(title).ljust(15)
    detail = conky_escape(description)
    return f"${{color {colors.get(color, colors['amber'])}}}●${{color E7EAF3}}  {name} ${{color 91A3C3}}{detail}${{color}}"


def render() -> str:
    try:
        cfg = load_config()
    except ValueError:
        cfg = default_config()
    report = get_vpn_report(cfg.get("vpn_container", "gluetun"),
                            cfg.get("torrent_container", "qbittorrent"))
    vpn = report["vpn"]
    vpn_colors = {"healthy": "green", "unhealthy": "red", "stopped": "red",
                  "starting": "amber", "unverified": "amber"}
    if vpn.state == "healthy":
        vpn_text = "HEALTHY"
    elif vpn.state in ("stopped", "unhealthy"):
        vpn_text = "VPN DOWN"
    elif vpn.state == "starting":
        vpn_text = "STARTING"
    else:
        vpn_text = "UNKNOWN"
    route = report["torrent_vpn_route"]
    route_color = "green" if route is True and vpn.state == "healthy" else "red" if route is False else "amber"
    route_text = "VERIFIED" if route is True else "DIRECT / OTHER" if route is False else "UNVERIFIED"
    lines = [
        "${font Sans:bold:size=13}${color EFF2FB}MEDIA DOCK${font}",
        "${color 7183A3}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${color}",
        "${font Sans:bold:size=10}${color CAD5E9}VPN / NETWORK${font}${color}",
        draw_status(vpn_colors.get(vpn.state, "amber"), "Gluetun", vpn_text),
        draw_status(route_color, "qBit → VPN", route_text),
        "${voffset 7}${font Sans:bold:size=10}${color CAD5E9}MEDIA SERVICES${font}${color}",
    ]
    # Limit wall widget to main services; other links remain in GTK launcher.
    featured = ("plex", "seerr", "sonarr", "radarr", "lidarr", "prowlarr", "qbittorrent", "sabnzbd", "immich")
    lookups = {x.get("id"): x for x in cfg["services"]}
    to_probe = [lookups[sid] for sid in featured if sid in lookups]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(tcp_reachable, resolve_url(svc["url"], cfg["server_host"])): svc for svc in to_probe}
        results = {}
        for future, svc in futures.items():
            try:
                results[svc["id"]] = future.result(timeout=2)
            except Exception:
                results[svc["id"]] = False
    for svc in to_probe:
        reachable = results[svc["id"]]
        lines.append(draw_status("green" if reachable else "red", svc["name"],
                                 "Reachable" if reachable else "No response"))
    lines.append("${voffset 8}${color 8290A8}${font Sans:size=8}Docker health = VPN status${font}${color}")
    lines.append("${color 8290A8}${font Sans:size=8}App dots = open TCP ports only${font}${color}")
    return "\n".join(lines)


def running_pid() -> int | None:
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
        cmd = (Path(f"/proc/{pid}/cmdline").read_bytes()).replace(b"\x00", b" ").decode("utf-8", "replace")
        if "conky" in cmd and str(CONKY_CONFIG) in cmd:
            return pid
    except (OSError, ValueError, ProcessLookupError):
        pass
    return None


def start() -> int:
    if running_pid():
        print("Media Dock wallpaper widget is already running")
        return 0
    if not shutil.which("conky"):
        print("Conky missing: sudo apt install conky-all", file=sys.stderr)
        return 1
    if not CONKY_CONFIG.exists():
        print("Wallpaper config missing. Re-run the installer.", file=sys.stderr)
        return 1
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(["conky", "-c", str(CONKY_CONFIG)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    PID_FILE.write_text(f"{proc.pid}\n", encoding="utf-8")
    print("Media Dock wallpaper started")
    return 0


def stop() -> int:
    pid = running_pid()
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    PID_FILE.unlink(missing_ok=True)
    print("Media Dock wallpaper stopped")
    return 0


def enable_autostart() -> None:
    AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
    AUTOSTART.write_text(
        "[Desktop Entry]\nType=Application\nName=Media Dock Wallpaper\n"
        "Comment=Conky home media status widget\n"
        f"Exec=/usr/bin/python3 {APP_DIR / 'wallpaper_widget.py'} --start\n"
        "Terminal=false\nX-GNOME-Autostart-enabled=true\n",
        encoding="utf-8",
    )
    print("Wallpaper widget enabled at login")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Media Dock Conky wallpaper widget")
    action = parser.add_mutually_exclusive_group(required=True)
    for opt in ("render", "start", "stop", "enable-autostart", "disable-autostart", "status"):
        action.add_argument("--" + opt, action="store_true")
    args = parser.parse_args(argv)
    if args.render:
        print(render())
    elif args.start:
        return start()
    elif args.stop:
        return stop()
    elif args.enable_autostart:
        enable_autostart()
    elif args.disable_autostart:
        AUTOSTART.unlink(missing_ok=True)
        print("Wallpaper widget disabled at login")
    elif args.status:
        print("running" if running_pid() else "stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
