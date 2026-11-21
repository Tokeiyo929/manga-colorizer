# -*- coding: utf-8 -*-
"""纯缓存引擎（zh_video.py 的 engine 模块，无 GPU）：读 gsv_all 预生成 wav。

音频由 tools/gsv_precompute_all.py 在 gsv_venv 单模型流水线预合成（断点
续跑），这里按 voice+text md5 读缓存。SR 以各 wav 文件头为准（GSV 32k），
zh_video 同面板内两声线均为 32k，拼接无问题。

用法（zh_video.py 内）: engine 名传 cached
"""
import hashlib
import pathlib
import sys
import wave as wavmod

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / "output" / "video" / "gsv_all"
_MEM = {}


class Synth:
    def __init__(self, refs_dir=None):
        if not CACHE.exists():
            raise SystemExit(f"缓存目录缺失：{CACHE}，先跑 gsv_precompute_all.py")

    def synth(self, voice, style, text):
        voice = voice if voice in ("F", "M", "B") else "F"
        h = f"{voice}_{hashlib.md5(text.encode('utf-8')).hexdigest()[:12]}"
        if h in _MEM:
            return _MEM[h]
        p = CACHE / f"{h}.wav"
        if not p.exists():
            raise FileNotFoundError(f"缓存缺 {h}（{text[:14]}…），重跑预生成")
        with wavmod.open(str(p), "rb") as w:
            sr = w.getframerate()
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").copy()
        _MEM[h] = (sr, pcm)
        return sr, pcm

    __call__ = synth
