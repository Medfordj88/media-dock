import unittest
from unittest.mock import patch
from native_agent import safe_path, proxy, PORTS, matching_app

class NativeTests(unittest.TestCase):
    def test_catalog_port_matching(self):
        self.assertEqual(len(PORTS), 14)
        self.assertEqual(matching_app("ROMM", 8095), "romm")
        self.assertIsNone(matching_app("ROMM", 22))
        self.assertIsNone(matching_app("Unknown", 8095))

    def test_paths(self):
        for p in ("//evil", "/../x", "/%2e%2e/x", "/_md/connect", "/%2f/x"):
            self.assertFalse(safe_path(p), p)
        self.assertTrue(safe_path("/api/v3/movie?x=1"))

    def test_disabled_and_wrong_origin(self):
        with patch("native_agent.login_required") as login:
            self.assertEqual(proxy({"app":"sonarr"}, set(), "https://media-dock-relay.mediadock.workers.dev")["status"],403)
            self.assertEqual(proxy({"app":"radarr","origin":"https://evil.test"}, {"radarr"}, "https://media-dock-relay.mediadock.workers.dev")["status"],403)
            login.assert_not_called()

    def test_authentication_required(self):
        with patch("native_agent.login_required", return_value=False):
            request={"app":"radarr","origin":"https://media-dock-radarr.mediadock.workers.dev","path":"/","method":"GET"}
            self.assertEqual(proxy(request,{"radarr"},"https://media-dock-relay.mediadock.workers.dev")["status"],403)

if __name__ == "__main__":
    unittest.main()
