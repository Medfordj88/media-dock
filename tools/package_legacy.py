#!/usr/bin/env python3
"""Build a Media Dock release compatible with the v0.4.1+ OTA file allowlist.

Development stays modular. The release inlines optional modules into the
existing config.py and media_dock.py paths, so installed older updaters can
safely accept the archive without granting permissions to unknown new files.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def without_future(source: str) -> str:
    token = "from __future__ import annotations\n"
    if token not in source:
        raise ValueError("Expected future import missing from module")
    return source.split(token, 1)[1]


def bundle(destination: Path, source_root: Path = ROOT) -> None:
    config_file = destination / "config.py"
    launcher_file = destination / "media_dock.py"
    backend_file = source_root / "automation_backend.py"
    center_file = source_root / "automation_center.py"

    backend = without_future(backend_file.read_text(encoding="utf-8"))
    center = without_future(center_file.read_text(encoding="utf-8"))
    imports = re.compile(r"from automation_backend import \(\n.*?\)\n", re.DOTALL)
    center, count = imports.subn("", center, count=1)
    if count != 1:
        raise ValueError("Cannot locate automation imports in GTK module")

    config = config_file.read_text(encoding="utf-8")
    config += "\n\n# --- Bundled Automation Center backend (legacy OTA compatibility) ---\n"
    config += backend
    config_file.write_text(config, encoding="utf-8")

    source = launcher_file.read_text(encoding="utf-8")
    remove = "        from automation_center import AutomationCenter\n"
    if source.count(remove) != 1:
        raise ValueError("Expected lazy import for automation UI missing")
    source = source.replace(remove, "", 1)
    anchor = "CSS = \"\"\""
    if source.count(anchor) != 1:
        raise ValueError("Could not find launcher import boundary")
    import_line = ("from config import (add_script, add_system_unit, may_control, "
                   "music_pipeline, perform_action, recent_logs, set_control, snapshot)\n\n")
    source = source.replace(anchor, import_line + anchor, 1)
    guard = '\nif __name__ == "__main__":\n'
    if source.count(guard) != 1:
        raise ValueError("Could not find entrypoint boundary")
    source = source.replace(
        guard,
        "\n\n# --- Bundled Automation Center UI (legacy OTA compatibility) ---\n"
        + center + "\n" + guard,
        1,
    )
    launcher_file.write_text(source, encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: package_legacy.py <already-copied-package-directory>")
    bundle(Path(sys.argv[1]))
