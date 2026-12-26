"""使用临时时间轴验证画面与编码，不调用在线配音服务。"""
import importlib.util
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

from test_render_configuration import SCRIPTS, load_config, load_scene_constants

HAS_RENDER_DEPS = all(importlib.util.find_spec(name) for name in ("PIL", "imageio_ffmpeg"))


@unittest.skipUnless(HAS_RENDER_DEPS, "需要 Pillow 和 imageio-ffmpeg")
class RenderSmokeTests(unittest.TestCase):
    def test_draw_and_encode(self):
        try:
            font = load_config().font_path()
        except FileNotFoundError:
            self.skipTest("需要中文字体")
        data = load_scene_constants()
        scenes = data["SCENES"]
        for i, scene in enumerate(scenes):
            scene["start"] = i * 0.5
            scene["dur"] = 0.5
        timeline = {
            "fps": 2, "total": len(scenes) * 0.5,
            "steps": data["STEPS"], "stage_of": data["STAGE_OF"], "scenes": scenes,
        }
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            (out / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False), encoding="utf-8")
            with wave.open(str(out / "final_audio.wav"), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(44100)
                audio.writeframes(b"\0\0" * int(44100 * timeline["total"]))
            env = {"COMIC_OUTPUT_DIR": directory, "COMIC_FONT": font}
            # 在独立进程中加载配置，避免已导入模块缓存环境变量。
            code = """
import runpy, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
m = runpy.run_path(sys.argv[1])
for scene in m['SCENES']:
    frame = m['draw_scene'](scene, 17.0 if scene['id'] == 'loop' else 4.0)
    assert frame.size == (1280, 720)
m['main']()
"""
            subprocess.run(
                [sys.executable, "-c", code, str(SCRIPTS / "生成画面与合成.py")],
                env={**os.environ, **env, "PYTHONDONTWRITEBYTECODE": "1"},
                check=True, capture_output=True, text=True, timeout=120,
            )
            video = out / "AI漫剧生产全流程介绍-第二版.mp4"
            self.assertTrue(video.is_file())
            self.assertGreater(video.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
