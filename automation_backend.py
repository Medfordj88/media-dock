"""Discovery and opt-in controls for local media automation.

No application-specific scripts, passwords, Docker stacks, or filesystem paths
are required. Discovery is read-only; mutation is explicitly enabled per item.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

NAME_PATTERN = re.compile(r"^[\w.@:-]+\.service$", re.ASCII)
SCRIPT_LIMIT = 32
OUTPUT_LIMIT = 30000


def script_log_file(path: str, home: Path | None = None) -> Path:
    base = (home or Path.home()) / ".cache" / "media-dock" / "script-logs"
    digest = hashlib.sha256(path.encode("utf-8")).hexdigest()[:20]
    return base / (digest + ".log")


@dataclass(frozen=True)
class Integration:
    kind: str
    name: str
    state: str
    detail: str = ""
    scope: str = ""

    @property
    def key(self) -> str:
        return self.kind + ":" + self.name


def settings(config: dict) -> dict:
    """Read settings without mutating the caller's configuration."""
    value = config.get("automation")
    value = value if isinstance(value, dict) else {}
    return {
        "managed_containers": list(value.get("managed_containers", [])),
        "managed_user_units": list(value.get("managed_user_units", [])),
        "scripts": list(value.get("scripts", [])),
        "system_units": list(value.get("system_units", [])),
    }


def _call(argv: list[str], timeout: int = 8, runner=subprocess.run):
    try:
        return runner(argv, capture_output=True, text=True, timeout=timeout,
                      check=False)
    except (FileNotFoundError, PermissionError, subprocess.TimeoutExpired, OSError):
        return None


def _state_from_docker(data: dict) -> tuple[str, str]:
    state = str(data.get("State") or "").lower()
    status = str(data.get("Status") or state)
    if state == "running":
        if "unhealthy" in status.lower():
            return "unhealthy", status
        return "running", status
    return state or "unknown", status


def discover_docker(runner=subprocess.run) -> list[Integration]:
    result = _call(["docker", "ps", "-a", "--format", "{{json .}}"], runner=runner)
    if result is None or result.returncode != 0:
        return []
    found = []
    for line in result.stdout.splitlines():
        try:
            item = json.loads(line)
        except (ValueError, TypeError):
            continue
        name = item.get("Names")
        if not isinstance(name, str) or not name:
            continue
        state, detail = _state_from_docker(item)
        found.append(Integration("docker", name, state, detail,
                                 str(item.get("Label", ""))))
    return sorted(found, key=lambda x: x.name.casefold())


def discover_user_units(runner=subprocess.run) -> list[Integration]:
    result = _call(["systemctl", "--user", "list-units", "--type=service",
                    "--all", "--no-legend", "--plain", "--no-pager"], runner=runner)
    if result is None or result.returncode != 0:
        return []
    found = []
    for line in result.stdout.splitlines():
        cells = line.lstrip("● ").split(maxsplit=4)
        if len(cells) < 4 or not valid_unit(cells[0]):
            continue
        unit, _load, active, sub = cells[:4]
        if _load == "not-found":
            continue
        description = cells[4] if len(cells) == 5 else ""
        found.append(Integration("user_service", unit, sub, description,
                                 "user session / " + active))
    return sorted(found, key=lambda x: x.name.casefold())


def valid_unit(value: str) -> bool:
    return isinstance(value, str) and len(value) < 180 and bool(NAME_PATTERN.fullmatch(value))


def discover_system_units(names: list[str], runner=subprocess.run) -> list[Integration]:
    found = []
    for name in names[:32]:
        if not valid_unit(name):
            continue
        result = _call(["systemctl", "show", name, "--no-pager",
                        "--property=LoadState,ActiveState,SubState,Description"], runner=runner)
        if not result or result.returncode:
            continue
        data = dict(x.split("=", 1) for x in result.stdout.splitlines() if "=" in x)
        if data.get("LoadState") != "loaded":
            continue
        found.append(Integration("system_service", name, data.get("SubState", "unknown"),
                                 data.get("Description", ""), data.get("ActiveState", "")))
    return found


def script_is_safe(path: str, home: Path | None = None) -> bool:
    """Only explicitly added scripts in the user's own home may be launched."""
    if not isinstance(path, str) or not path.startswith("/"):
        return False
    home = (home or Path.home()).resolve()
    try:
        resolved = Path(path).resolve(strict=True)
        resolved.relative_to(home)
        stat = resolved.stat()
        return resolved.is_file() and stat.st_uid == os.getuid() and resolved.suffix in (".sh", ".py")
    except (ValueError, OSError):
        return False


def discover_scripts(entries: list[dict], home: Path | None = None) -> list[Integration]:
    found = []
    for entry in entries[:SCRIPT_LIMIT]:
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        if not isinstance(path, str):
            continue
        name = entry.get("name") or Path(path).name
        ok = script_is_safe(path, home)
        found.append(Integration("script", path, "ready" if ok else "unavailable",
                                 str(name), "user-selected"))
    return found


def discover_media_scripts(home: Path | None = None) -> list[Integration]:
    """Find media-stack helper scripts without scanning unrelated home folders.

    Only the stack root and conventional automation directories are checked;
    vendor/application source files in container folders are not listed.
    Discovery never runs a script or grants permission to execute it.
    """
    home = (home or Path.home()).resolve()
    root = home / "docker" / "media-stack"
    folders = [root] + [root / name for name in
                         ("scripts", "automation", "automations", "bin", "tasks")]
    found = []
    seen = set()
    for folder in folders:
        try:
            paths = sorted(folder.iterdir(), key=lambda p: p.name.casefold())
        except OSError:
            continue
        for path in paths:
            name = str(path)
            if name in seen or path.suffix not in (".sh", ".py"):
                continue
            if not script_is_safe(name, home):
                continue
            seen.add(name)
            found.append(Integration("script", name, "ready", path.name, "media-stack"))
            if len(found) >= SCRIPT_LIMIT:
                return found
    return found


def snapshot(config: dict, runner=subprocess.run, home: Path | None = None) -> list[Integration]:
    """Show only scripts associated with the media stack and its updater.

    Never enumerate generic Docker containers, GNOME systemd user services,
    or unrelated system services for the Automation Center.
    """
    opts = settings(config)
    scripts = discover_media_scripts(home)
    seen = {item.name for item in scripts}
    for item in discover_scripts(opts["scripts"], home):
        if item.name not in seen:
            scripts.append(item)
            seen.add(item.name)
    # The scheduled updater runs /usr/local/bin/update-docker-stacks.
    # It remains read-only here; the existing Docker updates panel runs it.
    return scripts + discover_system_units(["docker-weekly-update.service"], runner)


def music_pipeline(items: list[Integration]) -> list[dict]:
    """A best-effort *service* overview, not per-song job tracking."""
    containers = [item for item in items if item.kind == "docker"]
    names = (
        ("Soulseek download", ("slskd", "soulseek")),
        ("Music requests / sync", ("soularr", "soulsync")),
        ("Library management", ("lidarr",)),
    )
    result = []
    for title, markers in names:
        selected = [item for item in containers
                    if any(marker in item.name.casefold() for marker in markers)]
        if selected:
            result.append({"stage": title, "services": selected,
                           "state": "running" if all(i.state == "running" for i in selected)
                           else "attention"})
    return result


def may_control(item: Integration, config: dict) -> bool:
    opts = settings(config)
    if item.kind == "docker":
        return item.name in opts["managed_containers"]
    if item.kind == "user_service":
        return item.name in opts["managed_user_units"] and valid_unit(item.name)
    if item.kind == "script":
        return item.state == "ready" and any(
            x.get("path") == item.name for x in opts["scripts"] if isinstance(x, dict))
    return False


def set_control(config: dict, item: Integration, enabled: bool) -> None:
    if item.kind not in ("docker", "user_service"):
        raise ValueError("Control approval is supported only for Docker and user services.")
    if item.kind == "user_service" and not valid_unit(item.name):
        raise ValueError("Invalid systemd user unit")
    config.setdefault("automation", {})
    key = "managed_containers" if item.kind == "docker" else "managed_user_units"
    values = set(settings(config)[key])
    values.add(item.name) if enabled else values.discard(item.name)
    config["automation"][key] = sorted(values)


def add_script(config: dict, path: str, home: Path | None = None) -> None:
    if not script_is_safe(path, home):
        raise ValueError("Choose a .sh or .py file owned by you inside your home folder.")
    entries = settings(config)["scripts"]
    if any(isinstance(x, dict) and x.get("path") == path for x in entries):
        raise ValueError("Script is already listed.")
    if len(entries) >= SCRIPT_LIMIT:
        raise ValueError("Maximum custom script count reached.")
    config.setdefault("automation", {})["scripts"] = entries + [{"path": path, "name": Path(path).name}]


def add_system_unit(config: dict, name: str) -> None:
    if not valid_unit(name):
        raise ValueError("Enter a valid system service name ending in .service.")
    values = set(settings(config)["system_units"])
    values.add(name)
    config.setdefault("automation", {})["system_units"] = sorted(values)


def perform_action(item: Integration, config: dict, action: str,
                   runner=subprocess.run, popen=subprocess.Popen,
                   home: Path | None = None) -> str:
    if not may_control(item, config):
        raise PermissionError("Enable controls for this integration first.")
    if item.kind in ("docker", "user_service"):
        allowed = ("start", "stop", "restart")
        if action not in allowed:
            raise ValueError("Unsupported action")
        argv = (["docker", action, item.name] if item.kind == "docker" else
                ["systemctl", "--user", action, item.name])
        result = _call(argv, timeout=90, runner=runner)
        if result is None:
            raise RuntimeError("Unable to invoke management command.")
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Command failed")[:1000])
        return (result.stdout or action + " requested").strip()[:1000]
    if item.kind == "script" and action == "run":
        if not script_is_safe(item.name, home):
            raise PermissionError("Script is missing or no longer safe to launch.")
        python = sys.executable if item.name.endswith(".py") else "/bin/bash"
        # No shell, no sudo, no implicit arguments. Script execution is user-approved.
        log_path = script_log_file(item.name, home)
        log_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "wb") as output:
                proc = popen([python, item.name], cwd=str(Path(item.name).parent),
                             stdout=output, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True)
        except OSError as exc:
            raise RuntimeError("Could not launch script: " + str(exc)) from exc
        return "Launched PID " + str(proc.pid) + ". Output: " + str(log_path)
    raise ValueError("Action not supported")


def recent_logs(item: Integration, runner=subprocess.run) -> str:
    if item.kind == "docker":
        cmd = ["docker", "logs", "--tail", "100", "--", item.name]
    elif item.kind == "user_service":
        if not valid_unit(item.name):
            raise ValueError("Invalid unit")
        cmd = ["journalctl", "--user", "-u", item.name, "-n", "100", "--no-pager"]
    elif item.kind == "system_service":
        if not valid_unit(item.name):
            raise ValueError("Invalid unit")
        cmd = ["journalctl", "-u", item.name, "-n", "100", "--no-pager"]
    elif item.kind == "script":
        file = script_log_file(item.name)
        try:
            return file.read_text(encoding="utf-8", errors="replace")[-OUTPUT_LIMIT:]
        except OSError:
            return "No output available for this custom script yet."
    else:
        return "Unsupported integration type."
    result = _call(cmd, timeout=12, runner=runner)
    if result is None:
        return "Log tool is unavailable."
    return ((result.stdout or "") + ("\n" + result.stderr if result.returncode else ""))[-OUTPUT_LIMIT:] or "(No log entries.)"
