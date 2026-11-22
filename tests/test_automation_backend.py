"""Portable, offline tests for the optional automation integrations."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess

from automation_backend import (
    Integration, add_script, add_system_unit, discover_docker, discover_user_units,
    may_control, music_pipeline, perform_action, script_is_safe, set_control,
    settings, snapshot, valid_unit,
)


class FakeRunner:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        return CompletedProcess(argv, 0, self.responses.get(tuple(argv), ""), "")


class BackendTests(unittest.TestCase):
    def test_discovery_uses_existing_containers_not_static_inventory(self):
        argv = ("docker", "ps", "-a", "--format", "{{json .}}")
        response = "\n".join([
            json.dumps({"Names": "my-media-app", "State": "running", "Status": "Up 10 minutes"}),
            json.dumps({"Names": "my-soularr", "State": "exited", "Status": "Exited (1)"}),
        ])
        items = discover_docker(FakeRunner({argv: response}))
        self.assertEqual([x.name for x in items], ["my-media-app", "my-soularr"])
        self.assertEqual([x.state for x in items], ["running", "exited"])

    def test_user_unit_discovery(self):
        argv = ("systemctl", "--user", "list-units", "--type=service", "--all",
                "--no-legend", "--plain", "--no-pager")
        fake = FakeRunner({argv: ("my-sync.service loaded active running A sync task\n"
                                  "other.service loaded inactive dead Other task\n")})
        items = discover_user_units(fake)
        self.assertEqual([x.name for x in items], ["my-sync.service", "other.service"])
        self.assertEqual([x.state for x in items], ["running", "dead"])

    def test_controls_require_explicit_approval(self):
        item = Integration("docker", "film-server", "running")
        cfg = {}
        self.assertFalse(may_control(item, cfg))
        set_control(cfg, item, True)
        self.assertTrue(may_control(item, cfg))
        fake = FakeRunner({})
        result = perform_action(item, cfg, "restart", runner=fake)
        self.assertIn("restart", result)
        self.assertEqual(fake.calls, [["docker", "restart", "film-server"]])
        set_control(cfg, item, False)
        with self.assertRaises(PermissionError):
            perform_action(item, cfg, "restart", runner=fake)

    def test_system_service_never_controlled(self):
        item = Integration("system_service", "some-system.service", "running")
        cfg = {"automation": {"managed_user_units": [item.name]}}
        self.assertFalse(may_control(item, cfg))
        with self.assertRaises(PermissionError):
            perform_action(item, cfg, "stop")

    def test_no_shell_injection_through_unit_names(self):
        self.assertTrue(valid_unit("backup@daily.service"))
        self.assertFalse(valid_unit("unit.service;rm -rf ~"))
        with self.assertRaises(ValueError):
            set_control({}, Integration("user_service", "a;bad.service", "running"), True)
        with self.assertRaises(ValueError):
            add_system_unit({}, "../bad.service")

    def test_only_user_owned_explicit_scripts(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            script = Path(tmp) / "check.py"
            script.write_text("print('hello')\n", encoding="utf-8")
            self.assertTrue(script_is_safe(str(script)))
            cfg = {}
            add_script(cfg, str(script))
            self.assertEqual(settings(cfg)["scripts"][0]["path"], str(script))
            with self.assertRaises(ValueError):
                add_script(cfg, str(script))
            self.assertFalse(script_is_safe("/etc/passwd"))

    def test_music_status_is_not_fake_job_tracking(self):
        items = [
            Integration("docker", "some-slskd", "running"),
            Integration("docker", "my-lidarr", "exited"),
            Integration("docker", "movies", "running"),
        ]
        stages = music_pipeline(items)
        self.assertEqual(len(stages), 2)
        self.assertEqual(stages[0]["state"], "running")
        self.assertEqual(stages[1]["state"], "attention")

    def test_missing_services_does_not_break_discovery(self):
        fake = FakeRunner({})
        self.assertEqual(snapshot({}, runner=fake), [])
        self.assertNotIn("docker-weekly-update.service", settings({})["system_units"])


if __name__ == "__main__":
    unittest.main()
