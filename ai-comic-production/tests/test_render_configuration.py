"""离线检查讲解片配置与场景数据。运行 python3 -m unittest discover -s tests。"""
import ast
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def load_scene_constants():
    tree = ast.parse((SCRIPTS / "生成旁白与音乐.py").read_text(encoding="utf-8"))
    names = {"PACE", "SCENES", "STEPS", "STAGE_OF"}
    result = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in names:
                result[name] = ast.literal_eval(node.value)
    return result


def load_config():
    spec = importlib.util.spec_from_file_location("render_config", SCRIPTS / "render_config.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RenderConfigurationTests(unittest.TestCase):
    def test_scene_data_matches_renderer(self):
        data = load_scene_constants()
        scenes = data["SCENES"]
        self.assertEqual(len(data["STEPS"]), 12)
        self.assertEqual(len(data["STAGE_OF"]), 12)
        self.assertEqual(set(data["STAGE_OF"]), {1, 2, 3, 4})
        self.assertEqual(len({scene["id"] for scene in scenes}), len(scenes))
        self.assertEqual(set(data["PACE"]), {scene["id"] for scene in scenes})
        for scene in scenes:
            self.assertGreater(scene["min_dur"], 0)
            self.assertTrue(scene["narration"])
            self.assertTrue(all(1 <= n <= 12 for n in scene["hl"]))
        loop = next(scene for scene in scenes if scene["id"] == "loop")
        self.assertGreaterEqual(loop["min_dur"], 16.5)

    def test_path_overrides(self):
        with tempfile.TemporaryDirectory() as directory:
            font = Path(directory) / "font.ttc"
            font.touch()
            with patch.dict(os.environ, {
                "COMIC_OUTPUT_DIR": directory,
                "COMIC_FFMPEG": "/custom/ffmpeg",
                "COMIC_FONT": str(font),
            }):
                config = load_config()
                self.assertEqual(config.OUT, directory)
                self.assertEqual(config.ffmpeg_path(), "/custom/ffmpeg")
                self.assertEqual(config.font_path(), str(font))

    def test_missing_font_override_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"COMIC_FONT": str(Path(directory) / "missing.ttc")}):
                with self.assertRaises(FileNotFoundError):
                    load_config().font_path()


if __name__ == "__main__":
    unittest.main()
