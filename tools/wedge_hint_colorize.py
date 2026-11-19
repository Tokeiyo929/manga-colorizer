# -*- coding: utf-8 -*-
"""融合管线：GLM 种子 → watershed 楔形分割 → 每区域网格点阵 hint → mc-v2 上色
→ L 保持 + 肤色校正（ColorComic 架构的本地化完整实现）。

mc-v2 对稀疏单点不强买账（大面积区域会被自身先验接管），
用分割驱动的密集 hint（区域级投票）压住先验，同时保留网络的阴影/纹理生成。

用法:
  venv/Scripts/python -I tools/wedge_hint_colorize.py --jobs jobs.json [--step 36]
"""
import argparse
import importlib.util
import json
import os
import pathlib
import sys
import time

import cv2
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
MC = ROOT / "vendor" / "manga-colorization-v2"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def hex2rgb(h):
    h = h.lstrip("#")
    return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--size", type=int, default=1024)
    ap.add_argument("--sigma", type=int, default=26)
    ap.add_argument("--step", type=int, default=18, help="区域内网格点距")
    ap.add_argument("--edge-gap", type=int, default=0, help="离线稿最小距离（0=hint 可落在网点/线上）")
    ap.add_argument("--radius", type=int, default=4, help="hint 色点半径（网络分辨率像素）")
    ap.add_argument("--grow", type=int, default=9, help="label 向墙区(网点)膨胀像素——网点墙区没有 label 就永远没有 hint")
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    pbw = load_module("pbw", str(ROOT / "tools" / "paint_by_watershed.py"))
    lp = load_module("lp", str(ROOT / "tools" / "l_preserve.py"))

    jobs = json.loads(open(args.jobs, encoding="utf-8").read())
    out_dir = pathlib.Path(args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    import torch
    sys.path.insert(0, str(MC))
    from colorizator import MangaColorizator

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    cwd0 = os.getcwd()
    os.chdir(MC)  # mc-v2 权重相对 cwd
    colorizator = MangaColorizator(device)
    os.chdir(cwd0)
    print(f"设备: {device}", flush=True)

    for job in jobs:
        page = job["page"]
        t0 = time.time()
        # 1) watershed 楔形分割（复用 paint_by_watershed 的全部墙/补口/页边逻辑）
        src = cv2.imread(str(ROOT / "input" / f"{page}.png"))
        h, w = src.shape[:2]
        pbw.process_page(page, job["seeds"], vis=False, grids=job.get("grids"),
                         walls_spec=job.get("walls"))
        labels, walls, gray = pbw.LAST[page]

        # 2) 区域 → 网格 hint 点阵
        img = plt.imread(str(ROOT / "input" / f"{page}.png"))
        if img.dtype == np.uint8:
            img = img.astype(np.float64) / 255
        cwd0 = os.getcwd()
        os.chdir(MC)
        colorizator.set_image(img, args.size, apply_denoise=True, denoise_sigma=args.sigma)
        os.chdir(cwd0)
        H, W = colorizator.current_image.shape[2], colorizator.current_image.shape[3]
        s = W / w

        labels_s = cv2.resize(labels.astype(np.float64), (W, H),
                              interpolation=cv2.INTER_NEAREST)
        walls_s = cv2.resize(walls.astype(np.float64), (W, H),
                             interpolation=cv2.INTER_NEAREST) > 0
        dist = cv2.distanceTransform((~walls_s).astype(np.uint8), cv2.DIST_L2, 3)
        # 浅色 hint 点禁落在近黑线稿(文字/描边)上及其 5px 邻域：白点压字会把
        # 字洗成灰团（省略号实测黑点→灰团+字周灰晕），深色种子不受限（深压深无害）
        gray_net = cv2.resize(gray, (W, H), interpolation=cv2.INTER_NEAREST)
        dark_line = cv2.dilate((walls_s & (gray_net < 80)).astype(np.uint8),
                               np.ones((11, 11), np.uint8)) > 0

        hint = np.zeros((H, W, 3), np.uint8)
        mask = np.zeros((H, W), np.uint8)
        n_dots = 0
        for i, sd in enumerate(job["seeds"], 1):
            if sd.get("box") == "pad512":
                continue  # wedge 分割用 orig 坐标种子，pad512 的先补坐标再启用
            base = labels_s == i
            # label 只覆盖 pbw 可灌的自由缝；网点墙区永远拿不到 hint，
            # 网络先验就会接管（头发被画成红棕/黑）。向墙区膨胀 grow px 抢回覆盖。
            grow = cv2.dilate(base.astype(np.uint8), np.ones((args.grow, args.grow), np.uint8)).astype(bool)
            reg = (base | (grow & (labels_s == 0)))
            if args.edge_gap > 0:
                reg &= dist > args.edge_gap
            ys, xs = np.nonzero(reg)
            if len(ys) == 0:
                continue
            col = hex2rgb(sd["color"])[::-1]  # cv2 BGR 面板无关，hint 是 RGB → 用 RGB
            col = hex2rgb(sd["color"])
            light = sum(col) > 550
            for gy in range(ys.min(), ys.max() + 1, args.step):
                for gx in range(xs.min(), xs.max() + 1, args.step):
                    if reg[gy, gx]:
                        if light and dark_line[gy, gx]:
                            continue
                        cv2.circle(mask, (gx, gy), args.radius, 1, -1)
                        cv2.circle(hint, (gx, gy), args.radius, col, -1)
                        n_dots += 1

        os.chdir(MC)
        colorizator.update_hint(hint, mask)
        result = colorizator.colorize()
        os.chdir(cwd0)
        result = cv2.resize(result, (w, h), interpolation=cv2.INTER_LANCZOS4)
        plt.imsave(str(out_dir / f"{page}.png"), np.clip(result, 0, 1))

        # 3) L 保持 + 肤色校正
        tmp = out_dir / f"{page}.png"
        colored = cv2.imread(str(tmp))
        gray_big = gray.astype(np.float64)
        lab = cv2.cvtColor(colored, cv2.COLOR_BGR2LAB).astype(np.float64)
        lp.chroma_aware_l(lab, gray_big)
        lp.correct_skin_tones(lab)
        final = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
        cv2.imwrite(str(out_dir / f"{page}_L.png"), final)
        print(f"{page}: {n_dots} hint点 {time.time()-t0:.1f}s -> {out_dir}", flush=True)


if __name__ == "__main__":
    main()
