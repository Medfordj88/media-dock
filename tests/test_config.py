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
