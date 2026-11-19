# -*- coding: utf-8 -*-
"""检查 MangaNinja 官方 test_cases 的点色 npy 编码格式。"""
import sys

import numpy as np
from PIL import Image

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

base = r"D:/GitHub/manga-colorizer/vendor/manga-ninja/test_cases"
for name in ["hz01_0.npy", "hz01_1.npy"]:
    a = np.load(base + "/" + name)
    ys, xs = np.nonzero(a)
    print(f"== {name}: shape={a.shape} dtype={a.dtype} 非零点数={len(ys)}")
    vals = sorted(set(a[ys, xs].tolist()))
    print("   非零值域:", vals[:30])
    print("   点样本(前8):", [(int(y), int(x), int(a[y, x])) for y, x in list(zip(ys, xs))[:8]])
for name in ["hz01_0.png", "hz01_1.png", "hz0.png", "hz1.png"]:
    img = Image.open(base + "/" + name)
    print(f"== {name}: size={img.size} mode={img.mode}")
