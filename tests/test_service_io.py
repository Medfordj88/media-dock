import ast
import unittest
from pathlib import Path
from unittest.mock import patch

from config import io_counters, io_rates, io_format_rate, sample_service_io


def load_compact_io_helper():
    source = Path(__file__).resolve().parents[1] / "media_dock.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    dock = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                and node.name == "MediaDock")
    dock.body = [node for node in dock.body
                 if isinstance(node, ast.FunctionDef) and node.name == "compact_io_text"]
    env = {}
    exec(compile(ast.Module(body=[dock], type_ignores=[]), str(source), "exec"), env)
    return env["MediaDock"].compact_io_text


compact_io_text = load_compact_io_helper()


class ServiceIOTests(unittest.TestCase):
    def test_counters_and_rates(self):
        payload = {
            "networks": {"eth0": {"rx_bytes": 2000, "tx_bytes": 1000},
                         "eth1": {"rx_bytes": 100, "tx_bytes": 20}},
            "blkio_stats": {"io_service_bytes_recursive": [
                {"op": "Read", "value": 3000}, {"op": "Write", "value": 4000},
                {"op": "Total", "value": 7000}]},
        }
        self.assertEqual(io_counters(payload), (2100, 1020, 3000, 4000))
        self.assertEqual(io_rates((100, 20, 1000, 0), io_counters(payload), 2),
                         (1000, 500, 1000, 2000))
        self.assertEqual(io_rates((10, None, 0, 0), (1, 20, 0, None), 1),
                         (None, None, 0, None))
        self.assertEqual(io_counters({}), (None, None, None, None))
        self.assertEqual(io_format_rate(1024), "1.0 KiB/s")
        self.assertEqual(io_format_rate(0), "0 B/s")

    def test_shared_network_and_independent_disk(self):
        import json
        entries = [("vpn", "/gluetun", "gluetun", "bridge", "started"),
                   ("torrent", "/qbittorrent", "qbittorrent", "container:vpn", "started")]
        listing = "\n".join("\t".join(json.dumps(x) for x in row) for row in entries)
        config = {"server_host": "127.0.0.1", "services": [
            {"id": "qbittorrent", "name": "qBittorrent", "url": "http://{host}:8080"},
            {"id": "remote", "name": "Remote", "url": "http://192.0.2.1:8080"}]}
        previous = {("vpn", "started"): (10, (0, 0, 0, 0)),
                    ("torrent", "started"): (10, (0, 0, 0, 0))}
        def sample(path, cid):
            return (12, (2048, 4096, 0, 0) if cid == "vpn" else (0, 0, 8192, 16384))
        with patch("config._io_socket", return_value="/unused"), \
             patch("config._io_docker", side_effect=["vpn\ntorrent", listing]), \
             patch("config._io_sample_one", side_effect=sample):
            result, baseline = sample_service_io(config, previous)
        self.assertIn("Net shared", result["qbittorrent"][0])
        self.assertIn("1.0 KiB/s", result["qbittorrent"][0])
        self.assertIn("4.0 KiB/s", result["qbittorrent"][1])
        self.assertEqual(result["remote"][0], "Net: —")
        self.assertEqual(len(baseline), 2)

    def test_compact_card_io_text(self):
        self.assertEqual(compact_io_text("Net: —"), "Net: —")
        self.assertEqual(
            compact_io_text("Net shared: ↓ 1.9 KiB/s  ↑ 2.0 KiB/s"),
            "Net*: ↓ 1.9 K/s ↑ 2.0 K/s",
        )
        self.assertEqual(
            compact_io_text("Net: ↓ 947 B/s  ↑ 3.4 KiB/s"),
            "Net: ↓ 947 B/s ↑ 3.4 K/s",
        )
        self.assertEqual(
            compact_io_text("Disk: R 12.4 MiB/s  W 1.2 GiB/s"),
            "Disk: R 12.4 M/s W 1.2 G/s",
        )


if __name__ == "__main__":
    unittest.main()
