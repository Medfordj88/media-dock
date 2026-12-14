"""Exercise updater progress parsing without a GTK display."""
import ast
import re
import unittest
from pathlib import Path


def load_parser():
    source = Path(__file__).resolve().parents[1] / "media_dock.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    panel = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                 and node.name == "DockerUpdatePanel")
    names = {"percent_of", "layer_progress", "route_update_line", "track_line", "finalize_rows", "render_update_summary"}
    panel.body = [node for node in panel.body
                  if (isinstance(node, ast.FunctionDef) and node.name in names)
                  or (isinstance(node, ast.Assign) and any(
                      isinstance(target, ast.Name) and target.id in {"BYTES", "PERCENT"}
                      for target in node.targets))]
    env = {"re": re}
    exec(compile(ast.Module(body=[panel], type_ignores=[]), str(source), "exec"), env)
    return env["DockerUpdatePanel"]


Panel = load_parser()


class DockerProgressTests(unittest.TestCase):
    def test_known_total(self):
        self.assertEqual(Panel.layer_progress("d23e67400a80 Downloading [==> ] 250MB/1GB"),
                         ("d23e67400a80", "Downloading", "250MB/1GB", .25))

    def test_unknown_total(self):
        self.assertEqual(Panel.layer_progress("55d6aff20023 Downloading 5.243MB"),
                         ("55d6aff20023", "Downloading", "5.243MB", None))

    def test_completion_and_extraction(self):
        self.assertEqual(Panel.layer_progress("40748add9f4f Pull complete")[-1], 1)
        self.assertIsNone(Panel.layer_progress("40748add9f4f Extracting 10B")[-1])

    def test_percent(self):
        self.assertEqual(Panel.layer_progress("d23e67400a80 Downloading 42%")[-1], .42)

    def test_errors_not_filtered_as_layers(self):
        self.assertIsNone(Panel.layer_progress("d23e67400a80 Downloading failed: timeout"))
        self.assertIsNone(Panel.layer_progress("ERROR: Pull failed for media-stack"))

    def test_routine_progress_does_not_append_log(self):
        panel = Panel()
        updates, logs, services = [], [], []
        panel.show_layer = updates.append
        panel.append_log = logs.append
        panel.track_line = services.append
        for i in range(100):
            panel.route_update_line(f"d23e67400a80 Downloading {i}%")
        panel.route_update_line("ERROR: Pull failed for media-stack")
        panel.route_update_line("SUCCESS: immich is running.")
        self.assertEqual(len(updates), 100)
        self.assertEqual(len({row[0] for row in updates}), 1)
        self.assertEqual(logs, ["ERROR: Pull failed for media-stack", "SUCCESS: immich is running."])


    def test_sequential_pull_summary_and_stack_failure(self):
        panel = Panel()
        panel.current_stack = ""
        panel.rows = {"media-stack/sonarr": None, "media-stack/radarr": None}
        panel.image_checks = {}
        panel.image_results = {}
        panel.stack_results = {}
        panel.recreated = set()
        labels = {}
        panel.set_row = lambda key, label, *args: labels.update({key: label})
        panel.set_stage = lambda stage: None
        panel.stage_label = type("Label", (), {"set_text": lambda self, text: None})()
        panel.render_update_summary = lambda final=False: None
        for line in (
            "━━━ media-stack: scanning services ━━━",
            "Checking sonarr lscr.io/linuxserver/sonarr:latest",
            "Checking radarr lscr.io/linuxserver/radarr:latest",
            "Pulling sonarr (attempt 1 of 2)",
            "SUCCESS: sonarr image check completed.",
            "✓ sonarr up to date",
            "Pulling radarr (attempt 1 of 2)",
            "ERROR: radarr failed after retries.",
            "ERROR: Pull failed for media-stack; skipping restart.",
        ):
            panel.track_line(line)
        panel.finalize_rows()
        self.assertEqual(panel.image_checks, {"media-stack/sonarr": "checked", "media-stack/radarr": "failed"})
        self.assertEqual(panel.stack_results, {"media-stack": "failed"})
        self.assertEqual(labels["media-stack/radarr"], "Failed")
        self.assertIn("Stack failed", labels["media-stack/sonarr"])
        self.assertEqual(panel.image_results, {"media-stack/sonarr": "unchanged"})

    def test_successful_deployment_retains_image_outcome(self):
        panel = Panel()
        panel.current_stack = ""
        panel.rows = {"media-stack/sonarr": None}
        panel.image_checks = {}
        panel.image_results = {}
        panel.stack_results = {}
        panel.recreated = set()
        labels = {}
        panel.set_row = lambda key, label, *args: labels.update({key: label})
        panel.set_stage = lambda stage: None
        panel.stage_label = type("Label", (), {"set_text": lambda self, text: None})()
        panel.render_update_summary = lambda final=False: None
        for line in (
            "━━━ media-stack: scanning services ━━━",
            "Checking sonarr lscr.io/linuxserver/sonarr:latest",
            "SUCCESS: sonarr image check completed.",
            "↻ sonarr update downloaded",
            "Applying changes (1 new/changed images)...",
            "Container sonarr Recreated",
            "Container sonarr Healthy",
            "SUCCESS: media-stack is running.",
        ):
            panel.track_line(line)
        panel.finalize_rows()
        self.assertEqual(labels["media-stack/sonarr"], "Updated")
        self.assertEqual(panel.recreated, {"media-stack/sonarr"})


if __name__ == "__main__":
    unittest.main()
