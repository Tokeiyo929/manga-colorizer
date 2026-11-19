# -*- coding: utf-8 -*-
"""上色增强样张：v2 上色 + 线稿回叠锐化。

旧管线痛点：v2 直出的彩色图线稿发灰、像水彩糊。
做法：上色后，从原黑白图提取暗度图，把暗像素按暗度压回彩色图，
让轮廓线/眼睛/发丝重新变黑变锐。

用法:
  venv/Scripts/python -I tools/colorize_v2_enhanced.py --pages ch02_p004 ch05_p002
  可选: --size 576 --sigma 25 --strength 0.75 --threshold 100
"""

import argparse
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
VENDOR = ROOT / "vendor" / "manga-colorization-v2"
sys.path.insert(0, str(VENDOR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch

from colorizator import MangaColorizator


def line_overlay(color_rgb, orig_gray, strength=0.75, threshold=100):
    """把原黑白图的暗线按暗度压回上色结果。

    color_rgb: HxWx3 float(0~1)；orig_gray: HxW float(0~1，白=1)
    """
    gray255 = orig_gray * 255.0
    # 暗度：比阈值暗多少（0~1），线性渐变避免硬边
    darkness = np.clip((threshold - gray255) / threshold, 0.0, 1.0)
    factor = 1.0 - strength * darkness  # 1.0=不变，暗到 threshold 以下=1-strength
    out = color_rgb * factor[..., None]
    return np.clip(out, 0.0, 1.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", nargs="*", default=[], help="页名（不带扩展名）")
    ap.add_argument("--all", action="store_true", help="处理 input/ 下全部页")
    ap.add_argument("--input", default=str(ROOT / "input"))
    ap.add_argument("--output", default=str(ROOT / "output" / "colorized_v2fix"))
    ap.add_argument("--size", type=int, default=576)
    ap.add_argument("--sigma", type=int, default=25)
    ap.add_argument("--strength", type=float, default=0.75, help="线稿回叠强度 0~1")
    ap.add_argument("--threshold", type=int, default=100, help="暗线灰度阈值 0~255")
    args = ap.parse_args()

    device = torch.device("cpu")
    os.chdir(VENDOR)  # 权重相对路径
    out_dir = pathlib.Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    colorizator = MangaColorizator(device)
    t0 = time.time()
    names = (
        sorted(p.stem for p in pathlib.Path(args.input).glob("*.png"))
        if args.all
        else args.pages
    )
    for i, name in enumerate(names, 1):
        src = pathlib.Path(args.input) / f"{name}.png"
        image = plt.imread(src)
        colorizator.set_image(
            image, args.size, apply_denoise=True, denoise_sigma=args.sigma
        )
        result = colorizator.colorize()
        # colorize() 返回的分辨率可能 ≠ 原图，对齐到原图尺寸再回叠
        if result.shape[:2] != image.shape[:2]:
            from skimage.transform import resize as sk_resize

            result = sk_resize(
                result, image.shape[:2], order=3, anti_aliasing=True
            )
        # 原图灰度（兼容 RGBA）
        orig = image[..., :3]
        gray = orig[..., 0] * 0.299 + orig[..., 1] * 0.587 + orig[..., 2] * 0.114
        final = line_overlay(result, gray, args.strength, args.threshold)
        plt.imsave(out_dir / f"{name}.png", np.clip(final, 0.0, 1.0))
        print(f"[{i}/{len(names)}] {name} ok | 累计 {time.time()-t0:.0f}s")

    print(f"完成 -> {out_dir}")


if __name__ == "__main__":
    main()
