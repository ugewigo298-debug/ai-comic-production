# -*- coding: utf-8 -*-
"""讲解片脚本共享配置。可通过环境变量覆盖本机路径。"""
import os
import tempfile
from pathlib import Path

OUT = os.environ.get("COMIC_OUTPUT_DIR", str(Path(tempfile.gettempdir()) / "v2"))


def ffmpeg_path():
    override = os.environ.get("COMIC_FFMPEG")
    if override:
        return override
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def font_path():
    override = os.environ.get("COMIC_FONT")
    if override:
        if not Path(override).is_file():
            raise FileNotFoundError(f"找不到 COMIC_FONT 指定的字体：{override}")
        return override
    candidates = [
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/msyh.ttc",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    raise FileNotFoundError("未找到中文字体，请用 COMIC_FONT 指定字体文件")
