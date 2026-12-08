#!/usr/bin/python3
"""Wallpaper-level Media Dock status panel for Conky on Xorg.

No Docker credentials are stored, no containers are changed, and status does
not depend on opening the Gluetun control API to the network.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import re
import tempfile
import time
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
PLACEMENT = Path.home() / ".config/media-dock/wallpaper-placement.json"
RUNTIME_CONFIG = Path.home() / ".cache/media-dock-wallpaper.conky"
ALIGNMENTS = ("top_right", "top_left", "top_middle", "middle_right", "middle_left", "middle_middle", "bottom_right", "bottom_left", "bottom_middle")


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


def placement_settings():
    defaults = {"alignment": "top_right", "monitor": "rightmost", "gap_x": 48, "gap_y": 90}
    try:
        data = json.loads(PLACEMENT.read_text(encoding="utf-8"))
        return validate_placement({**defaults, **data})
    except (OSError, ValueError, TypeError):
        return defaults


def validate_placement(data):
    alignment, monitor = data["alignment"], data["monitor"]
    if alignment not in ALIGNMENTS:
        raise ValueError("Choose a valid wallpaper position.")
    if not isinstance(monitor, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", monitor):
        raise ValueError("Choose a valid monitor.")
    x, y = int(data["gap_x"]), int(data["gap_y"])
    if not (0 <= x <= 1000 and 0 <= y <= 1000):
        raise ValueError("Margins must be between 0 and 1000 pixels.")
    return {"alignment": alignment, "monitor": monitor, "gap_x": x, "gap_y": y}


def save_placement(data):
    data = validate_placement(data)
    PLACEMENT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=PLACEMENT.parent, delete=False) as f:
        try:
            json.dump(data, f)
            f.flush()
            os.replace(f.name, PLACEMENT)
        finally:
            Path(f.name).unlink(missing_ok=True)


def parse_monitors(text):
    monitors = []
    for line in text.splitlines():
        match = re.match(r"^\s*(\d+):\s+([+*]*)(\S+)\s+(\d+)/\d+x(\d+)/\d+([+-]\d+)([+-]\d+)(?:\s+.*)?$", line)
        if match:
            head, flags, name, width, height, x, y = match.groups()
            monitors.append({"head": int(head), "name": name, "primary": "*" in flags,
                             "width": int(width), "height": int(height), "x": int(x), "y": int(y)})
    return monitors


def display_monitors():
    try:
        result = subprocess.run(["xrandr", "--listmonitors"], capture_output=True, text=True, timeout=3)
        return parse_monitors(result.stdout) if result.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        return []


def select_monitor(monitors, preference):
    if not monitors:
        return None
    primary = next((m for m in monitors if m["primary"]), monitors[0])
    if preference == "rightmost":
        return max(monitors, key=lambda m: (m["x"] + m["width"], -m["y"], m["primary"]))
    if preference == "primary":
        return primary
    return next((m for m in monitors if m["name"] == preference), primary)


def runtime_config(source, settings, monitors):
    target = select_monitor(monitors, settings["monitor"])
    changes = {"alignment": repr(settings["alignment"]),
               "gap_x": str(settings["gap_x"]), "gap_y": str(settings["gap_y"])}
    for key, value in changes.items():
        source = re.sub(r"(?m)^([ \t]*)" + key + r"\s*=.*?,[ \t]*$",
                        lambda m: m.group(1) + key + " = " + value + ",", source, count=1)
    if target is not None:
        source = re.sub(r"(?m)^[ \t]*xinerama_head\s*=.*?,[ \t]*$", "", source)
        source = source.replace("conky.config = {", "conky.config = {\n    xinerama_head = " + str(target["head"]) + ",", 1)
    return source


def running_pid() -> int | None:
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
        args = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "replace").split("\x00")
        if args and ((Path(args[0]).name == "conky" and str(CONKY_CONFIG) in args)
                     or (str(Path(__file__).resolve()) in args and "--watch" in args)):
            return pid
    except (OSError, ValueError, ProcessLookupError):
        pass
    return None


def stop_child(child):
    if child is None or child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=4)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=4)


def watch():
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    with PID_FILE.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        PID_FILE.write_text(str(os.getpid()) + "\n", encoding="utf-8")
        stopping = False
        def request_stop(*_):
            nonlocal stopping
            stopping = True
        signal.signal(signal.SIGTERM, request_stop)
        signal.signal(signal.SIGINT, request_stop)
        child = None
        previous = None
        pending = None
        failures = 0
        try:
            while not stopping:
                monitors = display_monitors()
                settings = placement_settings()
                if not monitors and previous is not None:
                    monitors = previous[0]
                current = (monitors, settings)
                if current == pending or previous is None:
                    if current != previous or child is None or child.poll() is not None:
                        if current != previous:
                            failures = 0
                        elif child is not None:
                            failures += 1
                            if failures >= 3:
                                return 1
                        stop_child(child)
                        RUNTIME_CONFIG.write_text(runtime_config(CONKY_CONFIG.read_text(encoding="utf-8"), settings, monitors), encoding="utf-8")
                        child = subprocess.Popen(["conky", "-c", str(RUNTIME_CONFIG)],
                                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                 stderr=subprocess.DEVNULL)
                        previous = current
                pending = current
                time.sleep(2)
        finally:
            stop_child(child)
            if running_pid() == os.getpid():
                PID_FILE.unlink(missing_ok=True)
    return 0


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
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--watch"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    print("Media Dock wallpaper started with automatic display realignment")
    return 0


def stop() -> int:
    pid = running_pid()
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        for _ in range(100):
            if running_pid() != pid:
                break
            time.sleep(.1)
        else:
            print("Wallpaper widget is still stopping; try again shortly.", file=sys.stderr)
            return 1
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
    for opt in ("render", "start", "stop", "watch", "restart", "enable-autostart", "disable-autostart", "status"):
        action.add_argument("--" + opt, action="store_true")
    args = parser.parse_args(argv)
    if args.render:
        print(render())
    elif args.start:
        return start()
    elif args.stop:
        return stop()
    elif args.watch:
        return watch()
    elif args.restart:
        return stop() or start()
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
