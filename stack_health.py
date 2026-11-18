"""Read-only Docker/VPN checks for Media Dock.

Green is reserved for Docker's Gluetun *healthy* verdict, never merely for a
running container or an open web UI port. No sudo, Docker mutations, or keys.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class DockerState:
    name: str
    state: str  # healthy, unhealthy, starting, stopped, unverified
    description: str
    identifier: str = ""
    network_mode: str = ""
    raw_health: str = ""

    @property
    def color(self) -> str:
        return {"healthy": "green", "unhealthy": "red", "stopped": "red",
                "starting": "amber", "unverified": "amber"}.get(self.state, "amber")


def inspect_container(name: str, runner: Callable = subprocess.run) -> DockerState:
    """Inspect one container. An inaccessible daemon is unknown, not 'down'."""
    try:
        completed = runner(
            ["docker", "inspect", "--type", "container", name],
            capture_output=True, text=True, timeout=4, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return DockerState(name, "unverified", "Docker unavailable or timed out")
    if completed.returncode:
        error = (completed.stderr or completed.stdout or "").lower()
        if "no such object" in error or "no such container" in error:
            return DockerState(name, "stopped", "Container not found")
        if "permission denied" in error:
            return DockerState(name, "unverified", "Docker access denied (check docker group)")
        return DockerState(name, "unverified", "Could not inspect container")
    try:
        record = json.loads(completed.stdout)[0]
        state = record["State"]
        running = bool(state["Running"])
        health = (state.get("Health") or {}).get("Status", "")
        mode = str(record.get("HostConfig", {}).get("NetworkMode", ""))
        identifier = str(record.get("Id", ""))
        if not running:
            return DockerState(name, "stopped", "Container stopped", identifier, mode, health)
        if health == "healthy":
            return DockerState(name, "healthy", "Docker healthcheck passed", identifier, mode, health)
        if health == "unhealthy":
            return DockerState(name, "unhealthy", "Docker healthcheck failed", identifier, mode, health)
        if health == "starting":
            return DockerState(name, "starting", "VPN healthcheck starting", identifier, mode, health)
        return DockerState(name, "unverified", "Running, but no Docker healthcheck", identifier, mode, health)
    except (ValueError, KeyError, IndexError, TypeError):
        return DockerState(name, "unverified", "Unexpected Docker inspect response")


def shares_network_namespace(container: DockerState, target: DockerState) -> bool | None:
    """True only if Docker proves the container shares target's net namespace.

    None means verification is unavailable. False means it has a distinct
    namespace (which doesn't rule out a separately configured application proxy).
    """
    if not container.identifier or not target.identifier or not container.network_mode:
        return None
    mode = container.network_mode
    if not mode.startswith("container:"):
        return False
    target_key = mode.split(":", 1)[1].lstrip("/")
    return target_key in (target.name, target.identifier) or (
        len(target_key) >= 12 and target.identifier.startswith(target_key)
    )


def get_vpn_report(container_name: str = "gluetun", torrent_name: str = "qbittorrent",
                   runner: Callable = subprocess.run) -> dict:
    vpn = inspect_container(container_name, runner)
    torrent = inspect_container(torrent_name, runner)
    shared = shares_network_namespace(torrent, vpn)
    if shared is True:
        route_text = "Docker VPN namespace verified"
    elif shared is False:
        route_text = "Not sharing Gluetun namespace (check proxy/config)"
    else:
        route_text = "VPN route not verified"
    return {"vpn": vpn, "torrent": torrent, "torrent_vpn_route": shared,
            "route_description": route_text}


if __name__ == "__main__":
    import sys
    report = get_vpn_report()
    state = report["vpn"]
    print(f"Gluetun: {state.state.upper()} — {state.description}")
    print(f"qBittorrent: {report['route_description']}")
    sys.exit(0)
