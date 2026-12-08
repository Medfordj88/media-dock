import unittest
from wallpaper_widget import parse_monitors, select_monitor, runtime_config, validate_placement

class WallpaperPlacementTests(unittest.TestCase):
    def setUp(self):
        self.monitors = parse_monitors("""Monitors: 2
 0: +*DP-1 2560/600x1440/340+0+0 DP-1
 1: +HDMI-1 1920/500x1080/280+2560+0 HDMI-1
""")
        self.config = "conky.config = {\n    alignment = 'top_right',\n    gap_x = 48,\n    gap_y = 90,\n};\n"
        self.settings = {"alignment": "bottom_left", "monitor": "rightmost", "gap_x": 20, "gap_y": 30}

    def test_select_monitor(self):
        self.assertEqual(select_monitor(self.monitors, "rightmost")["name"], "HDMI-1")
        self.assertEqual(select_monitor(self.monitors, "primary")["name"], "DP-1")
        self.assertEqual(select_monitor(self.monitors, "missing")["name"], "DP-1")

    def test_layout_change(self):
        changed = parse_monitors("""Monitors: 2
 0: +*DP-1 2560/600x1440/340+1920+0 DP-1
 1: +HDMI-1 1920/500x1080/280+0+0 HDMI-1
""")
        self.assertNotEqual(self.monitors, changed)
        self.assertEqual(select_monitor(changed, "rightmost")["head"], 0)

    def test_runtime_config(self):
        out = runtime_config(self.config, self.settings, self.monitors)
        self.assertIn("xinerama_head = 1,", out)
        self.assertIn("alignment = 'bottom_left',", out)
        self.assertIn("gap_x = 20,", out)
        self.assertIn("gap_y = 30,", out)

    def test_invalid_position(self):
        with self.assertRaises(ValueError):
            validate_placement({**self.settings, "alignment": "arbitrary"})
        with self.assertRaises(ValueError):
            validate_placement({**self.settings, "gap_x": -1})

if __name__ == "__main__":
    unittest.main()
