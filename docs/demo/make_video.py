# -*- coding: utf-8 -*-
"""把 Playwright 录下的 webm 转成 H.264 mp4（依赖 imageio-ffmpeg 自带 ffmpeg）。

用法：
    python make_video.py tmp/video/raw/page@xxxx.webm 输出.mp4
"""
import sys
from pathlib import Path

import imageio_ffmpeg


def convert(src, dst):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    import subprocess
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
        "-i", str(src),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
        str(dst),
    ]
    subprocess.run(cmd, check=True)
    print("mp4:", dst, Path(dst).stat().st_size // 1024, "KB")


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "tmp/video/raw"
    src_path = Path(src)
    if src_path.is_dir():
        src_path = sorted(src_path.glob("*.webm"))[-1]
    dst = sys.argv[2] if len(sys.argv) > 2 else str(src_path.with_suffix(".mp4"))
    convert(src_path, dst)
