# -*- coding: utf-8 -*-
"""FFDNet 去网点预处理：input/*.png 灰度 → input_descreen/*.png。

调研结论（qweasdd/manga-colorization-v2 denoiser + issue #17）：
- 去噪强度（sigma）是网点彩影的第一杠杆，默认 sigma=25
- FFDNet 是小 CNN，CPU 毫秒-秒级；>1200px 内部缩图，输出线性放大回原尺寸
  （引擎还会 resize 到 1024 方形，细节损失对推理无关紧要）
- 用途：给 sharky172 引擎喂去网点灰度，治"网点被当纹理彩色化"（头发点阵）

用法: venv/Scripts/python -I tools/descreen_input.py [--sigma 25] [--pages ch04_p003 ...]
"""
import argparse
import pathlib
import sys

import cv2
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
V2 = ROOT / "vendor" / "manga-colorization-v2"
sys.path.insert(0, str(V2))
from denoising.denoiser import FFDNetDenoiser  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sigma", type=int, default=25)
    ap.add_argument("--pages", nargs="*", default=[])
    ap.add_argument("--in-dir", default=str(ROOT / "input"))
    ap.add_argument("--out-dir", default=str(ROOT / "input_descreen"))
    args = ap.parse_args()

    den = FFDNetDenoiser("cpu", args.sigma, str(V2 / "denoising" / "models"), 3)
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    in_dir = pathlib.Path(args.in_dir)
    pages = args.pages or sorted(f.stem for f in in_dir.glob("*.png"))
    for name in pages:
        src = in_dir / f"{name}.png"
        gray = cv2.imread(str(src), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            print(f"跳过 {name}: 缺文件")
            continue
        bgr = den.get_denoised_image(gray, args.sigma)  # ≤1200px BGR
        g2 = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        g2 = cv2.resize(g2, (gray.shape[1], gray.shape[0]),
                        interpolation=cv2.INTER_LINEAR)
        cv2.imwrite(str(out_dir / f"{name}.png"), g2)
        print(f"{name}: sigma={args.sigma} -> {out_dir / (name + '.png')}",
              flush=True)


if __name__ == "__main__":
    main()
