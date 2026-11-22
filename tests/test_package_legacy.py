"""Regression coverage for backwards-compatible Media Dock release ZIP builds."""
import ast
import shutil
import tempfile
import unittest
from pathlib import Path

from tools.package_legacy import ROOT, bundle


class PackageTests(unittest.TestCase):
    def test_bundle_keeps_old_release_manifest_and_parses(self):
        with tempfile.TemporaryDirectory() as tmp:
            location = Path(tmp) / "media-dock"
            location.mkdir()
            for file in ("config.py", "media_dock.py"):
                shutil.copy2(ROOT / file, location / file)
            bundle(location)
            config = (location / "config.py").read_text(encoding="utf-8")
            launcher = (location / "media_dock.py").read_text(encoding="utf-8")
            ast.parse(config)
            ast.parse(launcher)
            self.assertIn("def discover_docker", config)
            self.assertIn("class AutomationCenter", launcher)
            self.assertNotIn("from automation_center import", launcher)
            self.assertNotIn("from automation_backend import", launcher)
            self.assertEqual(sorted(x.name for x in location.iterdir()),
                             ["config.py", "media_dock.py"])

    def test_prevents_double_bundling(self):
        with tempfile.TemporaryDirectory() as tmp:
            location = Path(tmp) / "media-dock"
            location.mkdir()
            for file in ("config.py", "media_dock.py"):
                shutil.copy2(ROOT / file, location / file)
            bundle(location)
            with self.assertRaises(ValueError):
                bundle(location)


if __name__ == "__main__":
    unittest.main()
