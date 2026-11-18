"""Updater behavior is tested without making network requests or changing HOME."""
import hashlib
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import updater


class ReleaseTests(unittest.TestCase):
    def release(self, tag="v0.4.1", digest="sha256:" + "a" * 64):
        return {"tag_name": tag, "draft": False, "prerelease": False,
                "html_url": "https://github.com/Medfordj88/media-dock/releases/tag/" + tag,
                "assets": [{"name": "media-dock-linux.zip", "digest": digest,
                            "browser_download_url": "https://github.com/Medfordj88/media-dock/releases/download/" + tag + "/media-dock-linux.zip"}]}

    def test_semver_comparison(self):
        self.assertTrue(updater.inspect_release(self.release("v99.0.0"))["available"])
        self.assertFalse(updater.inspect_release(self.release("v0.3.9"))["available"])
        self.assertFalse(updater.inspect_release(self.release("v0.4.1"))["available"])
        self.assertFalse(updater.inspect_release(self.release("v" + updater.VERSION))["available"])

    def test_rejects_prereleases_missing_digest_and_bad_versions(self):
        for bad in ("v2.0.0-rc1", "not-a-version", "v2.0"):
            with self.assertRaises(updater.UpdateError):
                updater.inspect_release(self.release(bad))
        with self.assertRaises(updater.UpdateError):
            updater.inspect_release(self.release(digest=""))
        release = self.release()
        release["prerelease"] = True
        with self.assertRaises(updater.UpdateError):
            updater.inspect_release(release)

    def test_archive_validation_and_tag(self):
        with tempfile.TemporaryDirectory() as td:
            zip_path = Path(td) / "archive.zip"
            with zipfile.ZipFile(zip_path, "w") as z:
                z.writestr("media-dock/install.sh", "#!/bin/bash\n")
                z.writestr("media-dock/version.py", 'VERSION = "0.4.1"\n')
            extracted = updater.safe_extract(zip_path, Path(td), "v0.4.1")
            self.assertTrue((extracted / "version.py").exists())
            with self.assertRaises(updater.UpdateError):
                updater.safe_extract(zip_path, Path(td), "v0.4.2")

    def test_rejects_unexpected_paths(self):
        for name in ("media-dock/../../.ssh/id_rsa", "media-dock/evil.py", "other/install.sh"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as td:
                archive = Path(td) / "x.zip"
                with zipfile.ZipFile(archive, "w") as z:
                    z.writestr(name, "danger")
                with self.assertRaises(updater.UpdateError):
                    updater.safe_extract(archive, Path(td))

    def test_sha256_verification(self):
        with tempfile.TemporaryDirectory() as td:
            contents = b"a random fake archive"
            meta = {"latest": "v0.4.1", "digest": hashlib.sha256(contents).hexdigest(),
                    "asset": {"browser_download_url": "https://github.com/Medfordj88/media-dock/releases/download/v0.4.1/media-dock-linux.zip"}}
            class FakeResponse(io.BytesIO):
                pass
            target = Path(td) / "media-dock-linux.zip"
            with patch.object(updater, "github_cli_available", return_value=False), patch.object(updater.urllib.request, "urlopen", return_value=FakeResponse(contents)):
                updater.download_release(meta, target)
            self.assertEqual(target.read_bytes(), contents)
            target.unlink()
            meta["digest"] = "0" * 64
            with patch.object(updater, "github_cli_available", return_value=False), patch.object(updater.urllib.request, "urlopen", return_value=FakeResponse(contents)):
                with self.assertRaisesRegex(updater.UpdateError, "SHA-256"):
                    updater.download_release(meta, target)


if __name__ == "__main__":
    unittest.main()
