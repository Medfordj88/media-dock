"""Regression assertions for Docker update process lifecycle.

This deliberately parses GTK source without importing gi on CI runners.
"""
import ast
import unittest
from pathlib import Path


class DockerUpdateLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (Path(__file__).resolve().parents[1] / "media_dock.py").read_text()
        cls.code = code
        tree = ast.parse(code)
        cls.klass = next(x for x in tree.body
                         if isinstance(x, ast.ClassDef) and x.name == "DockerUpdatePanel")

    def test_watchdog_handlers_exist(self):
        methods = {x.name for x in self.klass.body if isinstance(x, ast.FunctionDef)}
        for name in ("watch_update", "confirm_cancel", "cancel_update",
                     "stop_process_group", "finish_process", "read_pty"):
            self.assertIn(name, methods)

    def test_real_subprocess_poll_is_used(self):
        self.assertIn("self.process.poll()", self.code)
        self.assertIn("os.killpg(self.process.pid, signum)", self.code)
        self.assertIn("self.last_output_at = time.monotonic()", self.code)

    def test_no_misleading_frozen_pty_exit(self):
        self.assertIn("self.watchdog_id = GLib.timeout_add_seconds(1, self.watch_update)",
                      self.code)
        self.assertIn('self.cancel_btn = Gtk.Button(label="Cancel update")', self.code)


if __name__ == "__main__":
    unittest.main()
