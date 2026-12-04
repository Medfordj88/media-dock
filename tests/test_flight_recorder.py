import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing

from config import (fr_db, fr_add, fr_get, fr_set, fr_record_once, fr_mark_working,
                    fr_timeline, fr_prune, fr_compose_hash, fr_docker_events)


class FlightRecorderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "events.sqlite3"
        self.now = time.time()
        self.sample = {"system": {"boot": "boot-a"}, "storage": {"/mnt/media": "ext4"},
                       "disk": {"/": "normal"}, "docker": {"sonarr": {"state": "running", "image": "sha256:old"}},
                       "compose": {"/compose.yaml": "fingerprint-a"}}

    def record(self, snapshot):
        with closing(fr_db(self.path)) as db, db:
            fr_record_once(db, snapshot, self.now)

    def test_changes_and_reference(self):
        self.record(self.sample)
        fr_mark_working(self.path)
        later = {**self.sample, "docker": {"sonarr": {"state": "running", "image": "sha256:new"}}, "storage": {}}
        self.record(later)
        view = fr_timeline(path=self.path)
        self.assertIn("docker: sonarr", view["changes"])
        self.assertIn("storage: /mnt/media", view["changes"])
        self.assertTrue(any("sha256:old" in r[3] and "sha256:new" in r[3] for r in view["rows"]))
        self.assertTrue(any(r[2] == "/mnt/media" and r[3] == "No longer observed" for r in view["rows"]))

    def test_missing_docker_is_not_container_removal(self):
        self.record(self.sample)
        self.record({k: v for k, v in self.sample.items() if k not in ("docker", "compose")})
        view = fr_timeline(path=self.path)
        self.assertIn("docker", view["missing"])
        self.assertFalse(any(r[1] == "docker" and "No longer observed" in r[3] for r in view["rows"]))
        with self.assertRaises(RuntimeError):
            fr_mark_working(self.path)
        with closing(fr_db(self.path)) as db:
            self.assertEqual(fr_get(db, "snapshot")["docker"], self.sample["docker"])

    def test_filter_and_deduplicate_and_retention(self):
        with closing(fr_db(self.path)) as db, db:
            fr_add(db, "docker-event", "sonarr", "start", self.now, "unique")
            fr_add(db, "docker-event", "sonarr", "start", self.now, "unique")
            fr_add(db, "storage", "/mnt/media", "mounted", self.now)
            fr_add(db, "docker-event", "old", "start", self.now - 91*86400)
            fr_prune(db, self.now)
        self.assertEqual(len(fr_timeline("SONARR", "docker-event", self.path)["rows"]), 1)
        self.assertEqual(len(fr_timeline(path=self.path)["rows"]), 2)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_compose_fingerprint_not_contents(self):
        compose = Path(self.temp.name) / "compose.yaml"
        compose.write_text("SECRET=example")
        before = fr_compose_hash(compose)
        self.assertEqual(len(before), 64)
        compose.write_text("SECRET=changed")
        self.assertNotEqual(before, fr_compose_hash(compose))
        link = Path(self.temp.name) / "link"
        link.symlink_to(compose)
        self.assertIsNone(fr_compose_hash(link))

    def test_docker_event_fields_and_deduplication(self):
        raw = '123000000000\t"start"\t"abcdef"\t"sonarr"\n124000000000\t"exec_create: private command"\t"abcdef"\t"sonarr"\n'
        with closing(fr_db(self.path)) as db, db, patch("config.fr_command", return_value=raw):
            fr_docker_events(db, 0, 200)
            fr_docker_events(db, 0, 200)
        rows = fr_timeline(path=self.path)["rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1:], ("docker-event", "sonarr", "start"))


if __name__ == "__main__":
    unittest.main()
