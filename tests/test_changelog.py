import unittest

from version import VERSION, CHANGELOG, changes_between


class ChangelogTests(unittest.TestCase):
    def test_current_version_has_notes(self):
        self.assertTrue(CHANGELOG[VERSION])

    def test_skipped_releases_and_numeric_order(self):
        versions = [version for version, _ in changes_between("0.5.8", "0.5.11")]
        self.assertEqual(versions, ["0.5.11", "0.5.10", "0.5.9"])

    def test_same_version_and_invalid_version(self):
        self.assertEqual(changes_between("0.5.11", "0.5.11"), [])
        self.assertEqual(changes_between("invalid", "0.5.11"), [])

    def test_v_prefix(self):
        self.assertEqual(changes_between("v0.5.10", "v0.5.11"),
                         [("0.5.11", CHANGELOG["0.5.11"])])


if __name__ == "__main__":
    unittest.main()
