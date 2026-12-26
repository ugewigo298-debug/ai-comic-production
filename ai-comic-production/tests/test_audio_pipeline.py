"""使用静音样本检查音轨与时间轴，不调用在线配音。"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

from test_render_configuration import SCRIPTS

HAS_AUDIO_DEPS = all(importlib.util.find_spec(name) for name in ("numpy", "edge_tts", "imageio_ffmpeg"))


@unittest.skipUnless(HAS_AUDIO_DEPS, "需要 numpy、edge-tts 和 imageio-ffmpeg")
class AudioPipelineTests(unittest.TestCase):
    def test_timeline_with_local_samples(self):
        code = """
import runpy, sys, wave
from pathlib import Path
script = Path(sys.argv[1])
sys.path.insert(0, str(script.parent))
m = runpy.run_path(str(script))
g = m['main'].__globals__
out = Path(g['OUT'])
async def local_voices():
    for i, scene in enumerate(g['SCENES']):
        with wave.open(str(out / f'n{i}.wav'), 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(g['SR'])
            audio.writeframes(b'\\0\\0' * 4410)
        scene['voice_len'] = 4410 / g['SR']
g['gen_voices'] = local_voices
g['make_music'] = lambda dur: g['np'].zeros(int(dur * g['SR']))
m['main']()
"""
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(
                [sys.executable, "-c", code, str(SCRIPTS / "生成旁白与音乐.py")],
                env={**os.environ, "COMIC_OUTPUT_DIR": directory, "PYTHONDONTWRITEBYTECODE": "1"},
                check=True, capture_output=True, text=True, timeout=120,
            )
            out = Path(directory)
            timeline = json.loads((out / "timeline.json").read_text(encoding="utf-8"))
            self.assertEqual(len(timeline["scenes"]), 8)
            self.assertAlmostEqual(sum(s["dur"] for s in timeline["scenes"]), timeline["total"])
            with wave.open(str(out / "final_audio.wav"), "rb") as audio:
                self.assertEqual(audio.getframerate(), timeline["sr"])


if __name__ == "__main__":
    unittest.main()
