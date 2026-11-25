import tempfile
import unittest
from pathlib import Path
from config import (
    default_config, load_config, resolve_url, save_config,
    validate_server_host, validate_service_url,
)


class ConfigTests(unittest.TestCase):
    def test_defaults_match_stack(self):
        data = default_config()
        assert data["server_host"] == "127.0.0.1"
        assert len(data["services"]) == 12
        assert next(s for s in data["services"] if s["id"] == "immich")["url"].endswith(":2283")

    def test_host_template(self):
        assert resolve_url("http://{host}:8989", "192.168.0.113") == "http://192.168.0.113:8989"

    def test_valid_host(self):
        assert validate_server_host("myserver.local") == "myserver.local"
        assert validate_server_host(" [::1] ") == "[::1]"

    def test_bad_host(self):
        for bad in ("", "http://localhost", "192.168.0.1:8080", "a/b", "a b"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_server_host(bad)

    def test_safe_web_urls_only(self):
        with self.assertRaises(ValueError):
            validate_service_url("file:///etc/passwd", "127.0.0.1")
        with self.assertRaises(ValueError):
            validate_service_url("http://admin:pwd@127.0.0.1", "127.0.0.1")
        assert validate_service_url("https://{host}:443/foo", "box.local") == "https://box.local:443/foo"

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "myconfig.json"
            original = default_config()
            original["services"][0]["name"] = "My Plex"
            save_config(original, path)
            restored = load_config(path)
            self.assertEqual(original, restored)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_invalid_json_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "broken.json"
            path.write_text("{broken", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)
            self.assertEqual(path.read_text(), "{broken")


if __name__ == "__main__":
    unittest.main()

class WidgetTests(unittest.TestCase):
    def test_older_configs_show_everything(self):
        from config import default_config, widget_services
        config = default_config()
        self.assertEqual(len(widget_services(config)), len(config['services']))

    def test_widget_selection_is_shared(self):
        from config import default_config, widget_services
        config = default_config()
        config['services'][0]['widget'] = False
        shown = widget_services(config)
        self.assertEqual(len(shown), len(config['services']) - 1)
        self.assertNotIn(config['services'][0]['id'], [s['id'] for s in shown])


class DiscoveryTests(unittest.TestCase):
    @staticmethod
    def container(name, port, hostport, running=True):
        return {
            "Name": "/" + name,
            "Config": {"Labels": {"com.docker.compose.project": "media-stack",
                                  "com.docker.compose.service": name}},
            "State": {"Running": running},
            "NetworkSettings": {"Ports": {str(port) + "/tcp": [
                {"HostIp": "0.0.0.0", "HostPort": str(hostport)},
                {"HostIp": "::", "HostPort": str(hostport)}]}},
        }

    def test_game_apps_and_infrastructure(self):
        from config import discovery_candidates
        containers = [self.container("romarr", 6868, 6868),
                      self.container("romm", 8080, 8095),
                      self.container("romm-db", 3306, 3306),
                      self.container("radarr", 7878, 7878)]
        config = default_config()
        candidates = discovery_candidates(config, containers, probe=lambda p: "http")
        self.assertEqual([s["name"] for s in candidates], ["ROMarr", "RomM"])
        self.assertEqual(candidates[1]["url"], "http://{host}:8095")
        self.assertEqual(candidates[0]["group"], "Games")
        self.assertEqual(len(config["services"]), 12)

    def test_ignored_and_existing(self):
        from config import discovery_candidates
        config = default_config()
        items = [self.container("romarr", 6868, 6868), self.container("romm", 8080, 8095)]
        config["discovery_ignored"] = ["media-stack/romarr"]
        candidates = discovery_candidates(config, items)
        self.assertEqual(len(candidates), 1)
        config["services"].extend(candidates)
        self.assertEqual(discovery_candidates(config, items), [])
        self.assertEqual([s["name"] for s in discovery_candidates(config, items, include_ignored=True)], ["ROMarr"])

    def test_unknown_http_and_remote(self):
        from config import discovery_candidates
        config = default_config()
        items = [self.container("newapp", 80, 7777),
                 self.container("nonweb", 22, 2222),
                 self.container("stopped", 80, 7778, running=False)]
        found = discovery_candidates(config, items, probe=lambda p: "http" if p == 7777 else None)
        self.assertEqual([s["name"] for s in found], ["newapp"])
        config["server_host"] = "remote.invalid"
        self.assertEqual(discovery_candidates(config, items, probe=lambda p: "http"), [])
