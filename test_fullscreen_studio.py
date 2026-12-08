"""Fast source-level contracts for both fullscreen viewer variants."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTROL_IDS = (
    "play", "reset", "freeze", "speed", "fullscreen", "replayTime", "loop",
    "scrub", "lanes", "pitches", "pairs", "mode", "decision", "game", "group",
    "hand", "type", "count", "batter", "loadArsenal", "view", "align", "trail",
    "analysisPreset", "pitcherPreset", "all", "clear", "addTray", "showTray", "clearTray",
)


class FullscreenStudioTests(unittest.TestCase):
    def setUp(self):
        self.sources = [(ROOT / p).read_text(encoding="utf-8") for p in (
            "explorer.html", "phase8_static/index.html"
        )]

    def test_shared_studio_fragment(self):
        pattern = r'<style id="fullscreen-studio-style">[\s\S]*?</style>\s*<script id="fullscreen-studio-script">[\s\S]*?</script>'
        fragments = [re.findall(pattern, s) for s in self.sources]
        self.assertTrue(all(len(f) == 1 for f in fragments))
        self.assertEqual(fragments[0], fragments[1])

    def test_original_controls_are_not_duplicated(self):
        for source in self.sources:
            for control in CONTROL_IDS:
                self.assertEqual(source.count(f'id="{control}"'), 1, control)

    def test_workspace_fullscreen_and_full_width_scene(self):
        for source in self.sources:
            self.assertIn("await root.requestFullscreen()", source)
            self.assertIn("await document.exitFullscreen()", source)
            self.assertIn("dock.append(el)", source)
            self.assertIn("width:100%!important;height:100%!important", source)
            self.assertIn("position:absolute;left:16px", source)
            self.assertIn("ResizeObserver(resizeStudio)", source)
            self.assertIn("document.activeElement?.isContentEditable", source)

    def test_dashboard_adapter_hooks_preserved(self):
        source = self.sources[1]
        self.assertEqual(source.count("l.append(c,dot,tx);return l"), 1)
        self.assertEqual(source.count("catcher:{eye:[0,-11.6,4.15],target:[0,18.8,1.35],fov:24}"), 1)


if __name__ == "__main__":
    unittest.main()
