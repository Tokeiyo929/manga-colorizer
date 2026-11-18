# -*- coding: utf-8 -*-
"""批量上色：input/ 下所有页面 -> output/colorized/（同名文件）。

封装 vendor/manga-colorization-v2 的 MangaColorizator，支持断点续跑
（已存在的输出直接跳过）。原图不动。

用法:
  venv/Scripts/python -I tools/colorize_batch.py            # 默认 input -> output/colorized
  venv/Scripts/python -I tools/colorize_batch.py --size 576 --sigma 25
"""

import argparse
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
VENDOR = HERE.parent / "vendor" / "manga-colorization-v2"
sys.path.insert(0, str(VENDOR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import matplotlib
matplotlib.use("Agg")  # 无窗口环境
import matplotlib.pyplot as plt
import torch

from colorizator import MangaColorizator


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="input")
    ap.add_argument("--output", default="output/colorized")
    ap.add_argument("--size", type=int, default=576, help="上色分辨率（推荐 576）")
    ap.add_argument("--sigma", type=int, default=25, help="去网点强度")
    ap.add_argument("--no-denoise", action="store_true")
    ap.add_argument("--gpu", action="store_true")
    args = ap.parse_args()

    device = torch.device("cuda" if args.gpu and torch.cuda.is_available() else "cpu")
    in_dir, out_dir = pathlib.Path(args.input).resolve(), pathlib.Path(args.output).resolve()
    os.chdir(VENDOR)  # colorizator 用相对路径加载权重，必须以 vendor 目录为 cwd
    out_dir.mkdir(parents=True, exist_ok=True)

    pages = sorted(p for p in in_dir.glob("*.png") if "_colorized" not in p.name)
    print(f"设备: {device} | 页面: {len(pages)} 张 | size={args.size}")
    colorizator = MangaColorizator(device)

    done = 0
    t0 = time.time()
    for i, page in enumerate(pages, 1):
        out_path = out_dir / page.name
        if out_path.exists():
            print(f"[{i}/{len(pages)}] 跳过（已存在）: {page.name}")
            continue
        image = plt.imread(page)
        colorizator.set_image(
            image, args.size, apply_denoise=not args.no_denoise, denoise_sigma=args.sigma
        )
        result = colorizator.colorize()
        plt.imsave(out_path, result)
        done += 1
        dt = time.time() - t0
        print(f"[{i}/{len(pages)}] {page.name} ok | 累计 {dt:.0f}s")

    print(f"完成: 新上色 {done} 张 -> {out_dir}")


if __name__ == "__main__":
    main()
