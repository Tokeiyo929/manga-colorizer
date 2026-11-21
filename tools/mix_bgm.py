# -*- coding: utf-8 -*-
"""给成片铺 BGM：循环音轨 + 对话侧链闪避（说话时音乐自动压低）。

用法: py -3.12 tools/mix_bgm.py <成片mp4> <bgm.mp3> [输出mp4]
BGM 音量 0.32，对话触发闪避（threshold 0.02 / ratio 6 / 闪避回复 0.9s）。
视频流直接 copy，仅重编码音频。
"""
import subprocess
import sys


def main():
    src = sys.argv[1]
    bgm = sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else src.replace(
        ".mp4", "_bgm.mp4")
    fc = ("[1:a]volume=0.32,asplit=2[bg][mix2];"
          "[0:a][bg]sidechaincompress=threshold=0.02:ratio=6:"
          "attack=150:release=900[duck];"
          "[duck][mix2]amix=inputs=2:duration=first:normalize=0[a]")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", src,
        "-stream_loop", "-1", "-i", bgm,
        "-filter_complex", fc,
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
        "-b:a", "160k", "-shortest", out,
    ], check=True)
    print("->", out)


if __name__ == "__main__":
    main()
