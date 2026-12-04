"""Desktop integration for the account-free relay development preview."""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit

from . import agent
from .native_agent import PORTS, CATALOG, login_required, matching_app

ORIGIN = "https://media-dock-relay.mediadock.workers.dev"
UNIT = "media-dock-relay-preview.service"

def local_services(config):
    out = []
    for item in config.get("services", []):
        try:
            p = urlsplit(item["url"].replace("{host}", config["server_host"]))
            if p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost", "::1") and p.port:
                out.append(agent.parse_service(f'{item["name"]}:{p.port}'))
        except (ValueError, KeyError, TypeError):
            continue
    return out[:64]

def settings_for(services, native, allow_relay_only=False):
    if agent.CONFIG.exists():
        settings = agent.load()
        if settings["origin"] != ORIGIN:
            raise ValueError("Existing relay uses a different origin")
    else:
        settings = {"origin": ORIGIN, "secret": secrets.token_hex(32)}
    settings["services"] = list(services)
    settings["native"] = list(native)
    settings["relay_only"] = list(native) if allow_relay_only is True else []
    return settings

def save(settings):
    agent.CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix=".relay-", dir=agent.CONFIG.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(settings,f)
        os.replace(path,agent.CONFIG)
    finally:
        if os.path.exists(path):
            os.unlink(path)

def systemctl(*args, check=True):
    return subprocess.run(["systemctl","--user",*args],capture_output=True,text=True,timeout=30,check=check)

def active():
    return systemctl("is-active","--quiet",UNIT,check=False).returncode == 0

def enable(services,native,allow_relay_only=False):
    import websocket  # Verify dependency before changing config.
    if not services:
        raise ValueError("Select at least one local application")
    configured = {(n.lower(),p) for n,p in services}
    for app in native:
        if app not in PORTS or (app,PORTS[app]) not in configured:
            raise ValueError(f"{app}: native application does not match the selected local service")
    settings=settings_for(services,native,allow_relay_only)
    save(settings)
    # Development preview uses the current checkout, never changes the stable install.
    script=str(Path(agent.__file__).resolve()).replace("%","%%").replace("\\","\\\\").replace('"','\\"')
    if "\n" in script or "\r" in script:
        raise ValueError("Invalid relay installation path")
    unit=Path.home()/".config/systemd/user"/UNIT
    unit.parent.mkdir(parents=True,exist_ok=True)
    unit.write_text("[Unit]\nDescription=Media Dock relay preview\n[Service]\nType=simple\n"
                    f'ExecStart=/usr/bin/python3 "{script}" run-configured\n'
                    "Restart=on-failure\nRestartSec=5\nUMask=0077\nNoNewPrivileges=true\n"
                    "[Install]\nWantedBy=default.target\n",encoding="utf-8")
    systemctl("daemon-reload")
    systemctl("enable","--now",UNIT)
    systemctl("restart",UNIT)

def disable():
    systemctl("disable","--now",UNIT)

def devices():
    return agent.request(agent.load(),"devices")["devices"]

def pair(name):
    settings=agent.load()
    url=agent.request(settings,"pair",name[:60])["url"]
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc!=urlsplit(ORIGIN).netloc or not p.path.endswith("/dashboard"):
        raise ValueError("Invalid pairing URL")
    png=None
    if shutil.which("qrencode"):
        png=subprocess.run(["qrencode","-t","PNG","-o","-"],input=url.encode(),capture_output=True,timeout=10,check=True).stdout
    return url,png

def revoke(device):
    agent.request(agent.load(),"revoke-device",device)

def revoke_all():
    agent.request(agent.load(),"revoke")
