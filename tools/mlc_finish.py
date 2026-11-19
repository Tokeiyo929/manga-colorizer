# -*- coding: utf-8 -*-
"""sharky172 manga-light-colorizer 输出的调色收尾层。

调研结论（vendor/manga-colorizer-mobai white_rescue.dart + finish 思路, Apache-2.0）：
- 纸白：原稿近白且连通页边 → 强制纯白（模型暖偏/冷偏中和）
- 白色前景：原稿近白但被墨线包围（白衣/白衬衫/白发）→ 色度弱则拉回中性，
  治模型给白衣染冷色的毛病；色度超过窄门限的保留（有意的浅彩）
- 种子盆地调色：pbw 分水岭的盆地当区域掩码（羽化），Lab a/b 色向拉向
  官方色板、L 部分靠拢——只修色相映射错，不碰质感

用法:
  venv/Scripts/python -I tools/mlc_finish.py --jobs jobs.json --pages ch02_p004 \
      --in-dir output/mlc_1024 --out output/final_mlc
"""
import argparse
import importlib.util
import json
import pathlib
import sys

import cv2
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent

NEAR_WHITE_L = 234  # 原稿近白阈值（Lab L）


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def hex2lab(h):
    h = h.lstrip("#")
    bgr = np.array([[[int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)]]],
                   dtype=np.uint8)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)[0, 0].astype(np.float64)
    return lab  # L,a,b (cv2 8bit 尺度)


def white_rescue(out, gray):
    """纸白强制纯白；封闭近白前景弱色度归中性。out/gray 均 BGR/灰 uint8。"""
    lab_o = cv2.cvtColor(out, cv2.COLOR_BGR2LAB).astype(np.float64)
    # 原稿灰度 → 近白判定（灰度≈Lab L 对灰度图成立）
    near = gray >= NEAR_WHITE_L
    if near.mean() < 0.002 or near.mean() > 0.999:
        return out
    n, lab_c = cv2.connectedComponents(near.astype(np.uint8), connectivity=4)
    band = np.zeros_like(lab_c)
    band[0, :] = band[-1, :] = band[:, 0] = band[:, -1] = 1
    border_ids = set(int(v) for v in np.unique(lab_c[(band > 0) & (lab_c > 0)]))
    paper = np.isin(lab_c, list(border_ids)) & (lab_c > 0) & near
    enclosed = near & ~paper
    # 纸白 → 纯白
    lab_o[paper] = [255.0, 128.0, 128.0]
    # 封闭近白：门限 = 纸白色度中位数(模型暖偏) + 1.5, clamp [2.5, 8]，窄门限 +2
    c_all = np.sqrt((lab_o[..., 1] - 128) ** 2 + (lab_o[..., 2] - 128) ** 2)
    bias = float(np.median(c_all[paper])) if paper.any() else 3.4
    c0 = min(max(bias + 1.5, 2.5), 8.0)
    c1 = c0 + 2.0
    # 封闭近白前景：冷偏中和（模型给白衣染蓝的毛病），暖偏/强彩保留。
    # 门限依据 qc_r10：衬衫蓝染 L≈150-215、B-R 21-29（Lab b≈-9~-14），
    # 蓝分量 b_cold≥12 全中和、≤4 保留。
    c_enc = c_all[enclosed]
    keep = np.clip((c_enc - c0) / max(c1 - c0, 1e-6), 0, 1)
    keep = keep * keep * (3 - 2 * keep)  # smoothstep
    scale = np.ones_like(c_all)
    scale[enclosed] = keep
    lab_o[..., 1] = 128 + (lab_o[..., 1] - 128) * scale
    lab_o[..., 2] = 128 + (lab_o[..., 2] - 128) * scale
    # 冷偏支：只作用于蓝方向（b<128），黄/红偏不动；b_cold≥8 全中和，
    # 总色度 C≥18 的强彩（有意的彩色白衣）不碰
    b_ch = lab_o[..., 2]
    b_cold = np.clip(128 - b_ch, 0, None)
    k = np.clip((b_cold - 3.0) / 5.0, 0, 1)
    k = k * np.clip((18.0 - c_all) / 6.0, 0, 1)
    k[~enclosed] = 0.0
    lab_o[..., 2] = b_ch + (128 - b_ch) * k
    return cv2.cvtColor(np.clip(lab_o, 0, 255).astype(np.uint8),
                        cv2.COLOR_LAB2BGR)


def basin_masks(job, page):
    """pbw 分水岭盆地 → label 掩码组。返回 {seed_label: mask}。"""
    pbw = load_module("pbw", str(ROOT / "tools" / "paint_by_watershed.py"))
    pbw.process_page(page, job["seeds"], walls_spec=job.get("walls"),
                     grids=job.get("grids"))
    labels = pbw.LAST[page][0]
    out = {}
    for i, s in enumerate(job["seeds"], 1):
        out[s["label"]] = (labels == i)
    # 网格种子标签形如 发网1/发网2 → 归并到前缀
    for g in job.get("grids", []):
        prefix = g.get("label", "grid")
        merged = np.zeros_like(labels, dtype=bool)
        for lab, m in list(out.items()):
            if lab.startswith(prefix):
                merged |= m
                del out[lab]
        if merged.any():
            out[prefix] = merged
    return out


def palette_enforce(out, masks, spec):
    """spec: [{"basins":[...]} 或 {"box":[x1,y1,x2,y2]}, "color":"#..",
    "strength":0.8, "dilate":10, "keep_l":true(纯去饱和不动亮度)]"""
    lab_o = cv2.cvtColor(out, cv2.COLOR_BGR2LAB).astype(np.float64)
    tgt = hex2lab(spec["color"])
    strength = float(spec.get("strength", 0.8))
    mask = np.zeros(lab_o.shape[:2], np.float64)
    if spec.get("box"):
        x1, y1, x2, y2 = spec["box"]
        mask[y1:y2, x1:x2] = 1.0
    for bx in spec.get("boxes", []):
        x1, y1, x2, y2 = bx
        mask[y1:y2, x1:x2] = 1.0
    if spec.get("mask"):  # 预生成的区域掩码 PNG（255=命中，原稿分辨率）
        mpng = cv2.imread(spec["mask"], cv2.IMREAD_GRAYSCALE)
        if mpng is None:
            print(f"  调色跳过: 掩码缺失 {spec['mask']}")
            return out
        mask = mask + (mpng.astype(np.float64) / 255.0)
    for b in spec.get("basins", []):
        if b in masks:
            mask = mask + masks[b].astype(np.float64)
    if mask.max() == 0:
        print(f"  调色跳过: 盆地全空 {spec['basins']}")
        return out
    dil = int(spec.get("dilate", 0))
    if dil > 0:  # 盆地只是灌色可达区，半调阴影格常在盆地外——膨胀伸进去
        k = np.ones((dil * 2 + 1, dil * 2 + 1), np.uint8)
        mask = cv2.dilate(mask.astype(np.float32), k).astype(np.float64)
    mask = (mask > 0).astype(np.float64)
    mask = cv2.GaussianBlur(mask, (0, 0), 6)
    m2 = np.clip(mask * strength, 0, 1)
    hw = spec.get("hue_window")  # 只改指定 Lab 色相带（防误伤皮肤/头发）
    if hw:
        a_c = lab_o[..., 1] - 128
        b_c = lab_o[..., 2] - 128
        chroma = np.sqrt(a_c * a_c + b_c * b_c)
        hue = np.degrees(np.arctan2(b_c, a_c)) % 360
        if hw[0] <= hw[1]:
            inwin = (hue >= hw[0]) & (hue <= hw[1])
        else:
            inwin = (hue >= hw[0]) | (hue <= hw[1])
        m2 = m2 * (inwin & (chroma > 6))
    if spec.get("max_l") is not None:  # Lab 带门控：只染指定亮度/色度带
        m2 = m2 * (lab_o[..., 0] <= spec["max_l"])
    if spec.get("min_l") is not None:
        m2 = m2 * (lab_o[..., 0] >= spec["min_l"])
    if spec.get("max_c") is not None:
        c_all2 = np.sqrt((lab_o[..., 1] - 128) ** 2 + (lab_o[..., 2] - 128) ** 2)
        m2 = m2 * (c_all2 <= spec["max_c"])
    da = (tgt[1] - 128) * m2
    db = (tgt[2] - 128) * m2
    lab_o[..., 1] = lab_o[..., 1] * (1 - m2) + (128 + da) * m2
    lab_o[..., 2] = lab_o[..., 2] * (1 - m2) + (128 + db) * m2
    if not spec.get("keep_l"):  # 纯去饱和模式不动亮度（治白衣阴影冷染）
        lab_o[..., 0] = lab_o[..., 0] + (tgt[0] - lab_o[..., 0]) * 0.35 * m2
    return cv2.cvtColor(np.clip(lab_o, 0, 255).astype(np.uint8),
                        cv2.COLOR_LAB2BGR)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--pages", nargs="*", default=[])
    ap.add_argument("--in-dir", default=str(ROOT / "output" / "mlc_1024"))
    ap.add_argument("--out", default=str(ROOT / "output" / "final_mlc"))
    ap.add_argument("--rescue-only", action="store_true",
                    help="无种子表页面：只跑白区救援（纸白提纯+白衣冷偏中和）")
    args = ap.parse_args()

    jobs = {j["page"]: j for j in json.loads(
        pathlib.Path(args.jobs).read_text(encoding="utf-8"))}
    in_dir, out_dir = pathlib.Path(args.in_dir), pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    names = args.pages or sorted(p.stem for p in in_dir.glob("*.png"))
    for name in names:
        job = jobs.get(name)
        src = cv2.imread(str(in_dir / f"{name}.png"))
        gray = cv2.imread(str(ROOT / "input" / f"{name}.png"),
                          cv2.IMREAD_GRAYSCALE)
        if src is None or gray is None:
            print(f"跳过 {name}: 缺文件")
            continue
        out = white_rescue(src, gray)
        palette = [] if (args.rescue_only or job is None) else (job.get("palette") or [])
        if palette and job is not None:
            if any("basins" in s for s in palette):
                masks = basin_masks(job, name)
            else:
                masks = {}
            for spec in palette:
                out = palette_enforce(out, masks, spec)
        cv2.imwrite(str(out_dir / f"{name}.png"), out)
        print(f"{name}: white_rescue + {len(palette)} palette -> "
              f"{out_dir / (name + '.png')}", flush=True)


if __name__ == "__main__":
    main()
