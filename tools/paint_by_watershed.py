# -*- coding: utf-8 -*-
"""数字油画式上色 v3：距离场分水岭（Krita Colorize Mask 同源思路）。

调研结论（KDE/krita libs/image/lazybrush/）：
- prefilter: alpha = max(原线稿, 高斯模糊) 软膨胀补口
- 线稿反转当海拔，key strokes 当 marker，priority-flood 分水岭竞速
本实现（cv2 等价）：
- 形态学 opening 区分「细线墙」(线稿/黑块边缘) 与「可灌色区域」(黑块内部如头发)
- 海拔 = 到墙的距离场，墙=高地 → 颜色跨缺口要翻越缺口处高地，
  永远抢不过区域内部自己的颜色 → 对任意大小分格缺口稳健
- cv2.watershed 竞速 + -1/未达像素回填最近 label
- 明暗：区域灰度(中值滤波去网点) min-max 归一 → light/dark 色插值（色相守恒）

用法:
  venv/Scripts/python -I tools/paint_by_watershed.py --jobs jobs.json
"""
import argparse
import colorsys
import json
import pathlib
import sys
import time

import cv2
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAD = 512

# wedge_hint_colorize 复用：process_page 跑完后缓存 (labels, walls, gray)
LAST = {}


def hex2bgr(h):
    """cv2 图像是 BGR 序，色卡 hex 是 RGB —— 存 BGR 避免通道反置。"""
    h = h.lstrip("#")
    return np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)], dtype=np.float64)


def darken(hex_color, v_factor=0.82, s_factor=1.05):
    """压暗 = 逐通道乘系数（色相不变）。colorsys 的 HLS 饱和度换算会把
    粉白顶成艳桃红（实测 #F8DCE6 -> #EC94B3），弃用。s_factor 仅为兼容签名。"""
    return hex2bgr(hex_color) * v_factor


def unpad_point(pt, orig_size):
    w, h = orig_size
    scale = PAD / max(w, h)
    nw, nh = round(w * scale), round(h * scale)
    left, top = (PAD - nw) // 2, (PAD - nh) // 2
    y, x = pt
    return int((x - left) / scale), int((y - top) / scale)


def expand_grids(seeds, grids, gray):
    """网格种子：网点碎裂把头发等大片暗色区切成几十个小楔，单种子只灌
    种子所在那一个。在 box 内按 step 点阵撒种子（只落在实际是暗色调的
    像素上，白缝/肤色跳过），每格自有种子 → 整片灌满。"""
    if not grids:
        return seeds
    out = list(seeds)
    for g in grids:
        y1, x1, y2, x2 = g["box"]
        step = g.get("step", 55)
        n = 0
        for gy in range(y1, y2 + 1, step):
            for gx in range(x1, x2 + 1, step):
                patch = gray[max(gy - 2, 0):gy + 3, max(gx - 2, 0):gx + 3]
                med = float(np.median(patch))
                # 中值 60-200（线稿黑块太暗/皮肤白缝太亮都不要），
                # 且补丁内无强线稿（min>40）——落在嘴线/眉线上的点会被
                # 就近挪进脸里，变成靛蓝脸块
                if not (60 <= med <= 200) or float(patch.min()) < 40:
                    continue
                n += 1
                out.append({"point": [gy, gx], "box": "orig", "grid": True,
                            "color": g["color"], "label": f"{g.get('label', 'grid')}{n}"})
        print(f"  网格种子 {g.get('label')}: +{n} 个 (step={step})")
    return out


def process_page(page, seeds, line_thresh=110, blob_radius=6, fuzzy=4.0, vis=False, walls_spec=None, grids=None):
    src = cv2.imread(str(ROOT / "input" / f"{page}.png"))
    h, w = src.shape[:2]
    gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY)
    gray_s = cv2.medianBlur(gray, 5)  # 去网点噪声，用于明暗计算

    seeds = expand_grids(seeds, grids or [], gray)

    # 1) dark 全集 → opening 分离细线(墙)与黑块(可灌色区域)
    dark = (gray < line_thresh).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (blob_radius * 2 + 1,) * 2)
    opened = cv2.morphologyEx(dark, cv2.MORPH_OPEN, kernel)
    walls = ((dark - opened) > 0).astype(np.uint8)

    # 2a-0) 人工补墙段（可选）：jobs JSON 页级 "walls":[{box,line,w}]，用于
    #        人物跨格打断分格框等自动补口封不住的缺口
    manual = np.zeros_like(walls)
    for wl_ in (walls_spec or []):
        pts = wl_["line"]
        if wl_.get("box") == "pad512":
            p1 = unpad_point([pts[1], pts[0]], (w, h))
            p2 = unpad_point([pts[3], pts[2]], (w, h))
            a, b = (p1[0], p1[1]), (p2[0], p2[1])
        else:
            a, b = (pts[0], pts[1]), (pts[2], pts[3])
        cv2.line(manual, a, b, 1, int(wl_.get("w", 7)))
    if manual.any():
        print(f"  人工补墙: {len(walls_spec or [])} 段")

    # 2a) Hough 结构补口：分格框是长直线，断裂处用重画直线封口（不伤有机白区）
    seal_mask = manual
    lines = cv2.HoughLinesP((walls * 255).astype(np.uint8), 1, np.pi / 180,
                            threshold=120,
                            minLineLength=int(0.30 * min(h, w)), maxLineGap=30)
    sealed = 0
    if lines is not None:
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            ang = abs(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
            if ang < 12 or ang > 78:  # 近水平/近垂直才是分格框
                cv2.line(seal_mask, (x1, y1), (x2, y2), 1, 7)
                sealed += 1
    print(f"  Hough 补口: {sealed} 条长直线")

    # 2b) Krita 式软补口：alpha = max(墙, 高斯模糊) 桥接 ≤~2σ 的缺口，
    #    再 1px 膨胀封抗锯齿缝。σ 自适应增大，直到页边/分格漏白网络不含种子
    def build_walls(sigma):
        wl = (((dark - opened) > 0) | (seal_mask > 0)).astype(np.uint8)
        if sigma > 0:
            alpha = cv2.GaussianBlur(wl.astype(np.float32), (0, 0), sigma)
            wl = ((wl | (alpha > 0.08)) > 0).astype(np.uint8)
        # 线稿加粗 2px：封住黑发轮廓 ≤4px 的缺口（缺口会让洪水灌进脸/墙）
        wl = cv2.dilate(wl, np.ones((3, 3), np.uint8), 2)
        return wl

    def place_markers(free_m):
        mk = np.zeros((h, w), np.int32)
        fu = free_m.astype(np.uint8)
        # 白纸巨域禁种：和页边连通的自由区是「纸」，种子落上去其盆地会
        # 沿纸网吞掉半页（实测 866k px）。paper 域种子强制迁出到最近实体。
        _, lab_f = cv2.connectedComponents(fu, connectivity=8)
        band = np.zeros_like(lab_f)
        band[0:3, :] = band[-3:, :] = band[:, 0:3] = band[:, -3:] = 1
        paper = set(int(v) for v in np.unique(lab_f[(band > 0) & (lab_f > 0)]))
        nonpaper_free = fu & ~np.isin(lab_f, list(paper))
        dm_np = cv2.distanceTransform(nonpaper_free, cv2.DIST_L2, 3)
        for i, s in enumerate(seeds, 1):
            y, x = s["point"]
            if s.get("box") == "pad512":
                x0, y0 = unpad_point([y, x], (w, h))
            else:
                x0, y0 = x, y
            x0, y0 = min(max(x0, 0), w - 1), min(max(y0, 0), h - 1)
            if lab_f[y0, x0] in paper:
                moved = False
                for r in range(5, 44, 6):
                    yy1, yy2 = max(y0 - r, 0), min(y0 + r + 1, h)
                    xx1, xx2 = max(x0 - r, 0), min(x0 + r + 1, w)
                    patch = dm_np[yy1:yy2, xx1:xx2]
                    if patch.max() > 0:
                        py, px = np.unravel_index(patch.argmax(), patch.shape)
                        y0, x0 = yy1 + py, xx1 + px
                        print(f"  种子 {s.get('label')} 落在纸域，迁出到实体 ({x0},{y0})")
                        moved = True
                        break
                if not moved:
                    print(f"  种子 {s.get('label')} 附近全是纸域，弃种")
                    continue
            blob = np.zeros((h, w), np.uint8)
            cv2.circle(blob, (x0, y0), 2, 1, -1)
            if not (blob & fu).any():
                dm = cv2.distanceTransform(fu, cv2.DIST_L2, 3)
                moved = False
                if s.get("grid"):
                    g0 = int(gray[y0, x0])  # 原始色调上下文
                    for r in range(3, 15, 2):
                        yy1, yy2 = max(y0 - r, 0), min(y0 + r + 1, h)
                        xx1, xx2 = max(x0 - r, 0), min(x0 + r + 1, w)
                        patch = dm[yy1:yy2, xx1:xx2]
                        if patch.max() > 0:
                            # 网格种子只挑色调与原点一致的（±45）——发区网格
                            # 种子挪进白脸=脸上开靛蓝楔，宁可弃种
                            cand = (patch > 0) & (np.abs(gray[yy1:yy2, xx1:xx2].astype(np.int32) - g0) <= 45)
                            if cand.any():
                                dm_c = np.where(cand, patch, -1)
                                py, px = np.unravel_index(dm_c.argmax(), dm_c.shape)
                                y0, x0 = yy1 + py, xx1 + px
                                print(f"  种子 {s.get('label')} 落墙内，就近挪到 ({x0},{y0}) (gray={gray[y0, x0]})")
                                moved = True
                            break
                    if not moved:
                        print(f"  种子 {s.get('label')} 周边无色调一致的可安放位置，弃种")
                        continue
                else:
                    for r in range(3, 15, 2):
                        yy1, yy2 = max(y0 - r, 0), min(y0 + r + 1, h)
                        xx1, xx2 = max(x0 - r, 0), min(x0 + r + 1, w)
                        patch = dm[yy1:yy2, xx1:xx2]
                        if patch.max() > 0:
                            py, px = np.unravel_index(patch.argmax(), patch.shape)
                            y0, x0 = yy1 + py, xx1 + px
                            print(f"  种子 {s.get('label')} 落墙内，就近挪到 ({x0},{y0})")
                            moved = True
                            break
                    if not moved:
                        print(f"  种子 {s.get('label')} 周边无可安放位置，弃种")
                        continue
                blob = np.zeros((h, w), np.uint8)
                cv2.circle(blob, (x0, y0), 2, 1, -1)
            blob &= fu
            mk[blob > 0] = i
            print(f"  seed {s.get('label')} @({x0},{y0}) gray={gray[y0, x0]} px={int(blob.sum())}")
        return mk

    def border_labels(free_m):
        _, lb = cv2.connectedComponents(free_m.astype(np.uint8), connectivity=8)
        band = np.zeros_like(lb)
        band[0:3, :] = band[-3:, :] = band[:, 0:3] = band[:, -3:] = 1
        return set(int(v) for v in np.unique(lb[(band > 0) & (lb > 0)])), lb

    for sigma in (4.0, 6.0, 9.0, 13.0, 18.0):
        walls = build_walls(sigma)
        free = (1 - walls).astype(bool)
        markers = place_markers(free)
        bl, lb = border_labels(free)
        in_border = int((((lb > 0) & np.isin(lb, list(bl))) & (markers > 0)).sum()) if bl else 0
        print(f"  σ={sigma}: 种子落页边网络 {in_border} 个")
        if in_border == 0:
            break

    # 4) 分水岭竞速（真实现）：海拔 = 反向距离场（区域内部低洼、缺口高耸），
    #    种子 blob 为 marker。洪水先淹各自开阔地、最后才翻缺口高地 →
    #    界线天然落在缺口上，不再像欧氏近邻那样切过脸/气泡/背景。
    elev = cv2.distanceTransform(free.astype(np.uint8), cv2.DIST_L2, 3)
    elev_inv = (elev.max() - elev)
    elev_n = (elev_inv / max(elev_inv.max(), 1) * 255).astype(np.uint8)
    ws_markers = markers.copy()
    ws_markers[~free] = -1  # 墙=已有主之地，不参与竞速
    cv2.watershed(cv2.merge([elev_n, elev_n, elev_n]), ws_markers)
    labels = np.where(ws_markers > 0, ws_markers, 0).astype(np.int32)

    # 页边保护：边界带所在连通域永不涂（页边/分格外的留白）
    bl_all, lab_c = border_labels(free)
    border_px = np.isin(lab_c, list(bl_all)) & (lab_c > 0)
    labels[border_px] = 0

    # 窄颈保护：口小肚大的无种子袋（气泡/窗户等）洪水终究会翻缺口灌入，
    # 腐蚀后与种子失连的核心即袋区，膨胀回原尺寸禁涂
    er = cv2.erode(free.astype(np.uint8), np.ones((9, 9), np.uint8))
    n_e, lab_e = cv2.connectedComponents(er, connectivity=8)
    seed_e = np.bincount(lab_e.ravel(),
                         weights=((markers > 0) & (er > 0)).ravel().astype(np.float64),
                         minlength=n_e)
    pocket = np.isin(lab_e, np.where(seed_e == 0)[0]) & (lab_e > 0)
    pocket = cv2.dilate(pocket.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    labels[pocket & free] = 0
    print(f"  窄颈袋区禁涂: {int((pocket & free).sum()/1000)}k px")

    # 5) 灌色
    out = src.astype(np.float64)
    t0 = time.time()
    painted = np.zeros((h, w), dtype=bool)
    for i, s in enumerate(seeds, 1):
        region = (labels == i) & ~painted
        region &= (walls == 0)
        if region.sum() < 4:
            print(f"  跳过 seed={s['point']} label={s.get('label')} ({int(region.sum())}px)")
            continue
        painted |= region
        color_l = hex2bgr(s["color"])
        color_d = darken(s["color"])
        g = gray_s[region].astype(np.float64)
        gmin, gmax = np.percentile(g, 2), np.percentile(g, 98)
        t = np.ones_like(g) if gmax - gmin < 1 else np.clip((g - gmin) / (gmax - gmin), 0, 1)
        for c in range(3):
            ch = out[..., c]
            ch[region] = color_l[c] * t + color_d[c] * (1 - t)
        print(f"  {s.get('label')}: {region.sum()/1000:.0f}k px")
    print(f"  {page}: {len(seeds)} 种子, 灌色 {painted.sum()/1000:.0f}k px, "
          f"{time.time()-t0:.2f}s (线稿判读+分水岭不含)")

    # 压黑只对未填充区
    out[(gray < 70) & (~painted)] = 20.0

    LAST[page] = (labels, walls, gray)

    if vis:
        vis_img = src.copy()
        rng = np.random.default_rng(0)
        for i in range(1, len(seeds) + 1):
            m = labels == i
            if m.any():
                vis_img[m] = rng.integers(60, 255, 3)
        cv2.imwrite(str(ROOT / "output" / "diag" / f"{page}_wsh_regions.png"), vis_img)
    return np.clip(out, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--line-thresh", type=int, default=110)
    ap.add_argument("--blob-radius", type=int, default=6)
    ap.add_argument("--fuzzy", type=float, default=4.0, help="软补口高斯 sigma")
    ap.add_argument("--output", default=str(ROOT / "output" / "paint"))
    ap.add_argument("--vis", action="store_true")
    args = ap.parse_args()

    jobs = json.loads(open(args.jobs, encoding="utf-8").read())
    out_dir = pathlib.Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    for job in jobs:
        t = time.time()
        res = process_page(job["page"], job["seeds"], args.line_thresh,
                           args.blob_radius, args.fuzzy, args.vis,
                           job.get("walls"), job.get("grids"))
        cv2.imwrite(str(out_dir / f"{job['page']}.png"), res)
        print(f"  -> {out_dir / (job['page'] + '.png')} 总耗时 {time.time()-t:.2f}s")


if __name__ == "__main__":
    main()
