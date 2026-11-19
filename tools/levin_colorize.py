# -*- coding: utf-8 -*-
"""Levin 色度扩散上色（Mobai0z0/manga-colorizer Dart 引擎的 Python 移植）。

调研结论（vendor/manga-colorizer-mobai, Apache-2.0）：
- Levin-Lischinski-Weiss 2004: 最小化 Σ w_ij·(u_i-u_j)²，
  w = exp(-|ΔY|/σ) + ε，σ=0.03、ε=1e-6，Y 恒取原稿
- 网点页 descreen: 权重/锁定/展平均用 5×5 均值场（网点→灰阶反解）
- 纯黑(Y≤0.05)/纸白(Y≥0.95)锁定中性：墨线和纸白永不上色（hint 优先于锁定）
- 金字塔 V-cycle 预解 + 粗层强边锁定(|∇Y|>0.09 中性屏障)防跨轮廓渗漏
- hint 色度按 亮度/提示色亮度 自适应缩放（clamp 0.2-5）
- 区域色度校正：按最近 hint（空间归一 + 4·ΔL²）归属，幅值/色向拉向 hint 目标
- 肤色扇区约束（role=skin，label 含「肤」）：色相钳进暖色窄带
- 输出色域映射：超界等比缩色度，不逐通道截断（保色相）

实现差异：Mobai 用 SOR(ω=1.93)——9 点模板上实测浮点发散，这里改
scipy 稀疏 CG（SPD 系统无条件稳定，金字塔初值下全分辨率几十步收敛）。

用法:
  venv/Scripts/python -I tools/levin_colorize.py --jobs jobs.json --pages ch02_p004
"""
import argparse
import json
import pathlib
import sys
import time

import cv2
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent

# ---- Mobai 引擎默认参数 ----
SIGMA = 0.03
EPSILON = 1e-6
CG_RTOL = 1e-6
CG_MAXITER = 600
MONO_LOW = 0.05
MONO_HIGH = 0.95
EDGE_LOCK_GRAD = 0.09
REGION_LUM_WEIGHT = 4.0
HUE_CORRECTION_STRENGTH = 0.35

# 肤色扇区种子（color-hex Skin Tones 五档）
SKIN_SEEDS = np.array([[141, 85, 36], [198, 134, 66], [224, 172, 105],
                       [241, 194, 125], [255, 219, 172]], dtype=np.float64)

OFFS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def hex2rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)],
                    dtype=np.float64)


def rgb2yuv(rgb):
    """rgb (...,3) 0-255 → y,u,v ∈ [0,1]/[-0.5,0.5]（BT.601，Mobai 约定）。"""
    c = rgb / 255.0
    y = 0.299 * c[..., 0] + 0.587 * c[..., 1] + 0.114 * c[..., 2]
    u = (c[..., 2] - y) / 1.772
    v = (c[..., 0] - y) / 1.402
    return y, u, v


def yuv2rgb_gamut(y, u, v):
    """色域超界时等比缩小色度（保色相），逐像素向量化。"""
    r_dir = 1.402 * v
    g_dir = -0.344136 * u - 0.714136 * v
    b_dir = 1.772 * u
    s = np.ones_like(y)
    for d in (r_dir, g_dir, b_dir):
        with np.errstate(divide="ignore", invalid="ignore"):
            upper = np.where(d > 0, (1 - y) / np.where(d > 0, d, 1),
                             np.where(d < 0, y / np.where(d < 0, -d, 1), np.inf))
        s = np.minimum(s, np.where(np.isfinite(upper), upper, np.inf))
    s = np.clip(np.nan_to_num(s, nan=1.0), 0, 1)
    return (np.clip(y + s * r_dir, 0, 1),
            np.clip(y + s * g_dir, 0, 1),
            np.clip(y + s * b_dir, 0, 1))


def skin_sector():
    y, u, v = rgb2yuv(SKIN_SEEDS)
    phi = np.degrees(np.arctan2(v, -u)) % 360
    mag = np.sqrt(u * u + v * v)
    return phi.min() - 4, phi.max() + 4, 0.05, min(max(mag.max() * 2.2, 0.30), 0.50)


def enforce_skin(u, v):
    lo, hi, cmin, cmax = skin_sector()
    mag = np.sqrt(u * u + v * v)
    phi = np.degrees(np.arctan2(v, -u)) % 360
    inside = (phi >= lo) & (phi <= hi)
    d_lo = np.minimum(np.abs(phi - lo) % 360, 360 - np.abs(phi - lo) % 360)
    d_hi = np.minimum(np.abs(phi - hi) % 360, 360 - np.abs(phi - hi) % 360)
    phi2 = np.where(inside, phi, np.where(d_lo <= d_hi, lo, hi))
    mag2 = np.clip(mag, cmin, cmax)
    rad = np.radians(phi2)
    return -mag2 * np.cos(rad), mag2 * np.sin(rad)


def box_blur(lum, r=2):
    return cv2.blur(lum, (2 * r + 1, 2 * r + 1))


def downsample(lum, w2, h2):
    return cv2.resize(lum, (w2, h2), interpolation=cv2.INTER_AREA)


def upsample(u, w2, h2):
    return cv2.resize(u, (w2, h2), interpolation=cv2.INTER_LINEAR)


def scaled_hints(hints, lum, lw, lh, src_w, src_h):
    """hint 按层尺寸映射坐标，色度按目标像素亮度适配。"""
    out = []
    sx, sy = lw / src_w, lh / src_h
    for t in hints:
        cx = min(int(t["x"] * sx), lw - 1)
        cy = min(int(t["y"] * sy), lh - 1)
        scale = 1.0
        if t["y_hint"] > 1 / 255:
            scale = min(max(float(lum[cy, cx]) / t["y_hint"], 0.2), 5.0)
        out.append((cx, cy, t["u"] * scale, t["v"] * scale))
    return out


def cg_solve(lum, fixed, u0, v0):
    """Levin 稀疏系统 CG 求解。fixed 像素为边界条件（值取 u0/v0）。
    A: 自由行 = (Σ_{j 自由} w_ij)·δ_ii - w_ij；固定行 = 单位行。
    b: 固定像素 = 其值；自由像素 = Σ_{j 固定} w_ij·val_j。"""
    h, w = lum.shape
    n = h * w
    lum = lum.astype(np.float64)
    fixedf = fixed.ravel()
    u0f = u0.ravel().astype(np.float64)
    v0f = v0.ravel().astype(np.float64)
    free = ~fixedf

    padded = np.pad(lum, 1, mode="edge")
    idxp = np.full((h + 2, w + 2), -1, np.int64)
    idxp[1:-1, 1:-1] = np.arange(n).reshape(h, w)

    rows_all, cols_all, vals_all = [], [], []
    b_u = np.zeros(n)
    b_v = np.zeros(n)
    diag = np.where(fixedf, 1.0, 0.0)

    for dy, dx in OFFS:
        wk = (np.exp(-np.abs(lum - padded[1 + dy:1 + dy + h, 1 + dx:1 + dx + w])
                     / SIGMA) + EPSILON).ravel()
        nb = idxp[1 + dy:1 + dy + h, 1 + dx:1 + dx + w].ravel()
        nb_ok = nb >= 0
        nb_safe = np.where(nb_ok, nb, 0)
        nb_free = np.zeros(n, dtype=bool)
        nb_free[nb_safe[nb_ok]] = free[nb_safe[nb_ok]]
        # 自由 i ↔ 自由 j：非对角 -w
        m = free & nb_ok & nb_free[nb_safe]
        i_m = np.flatnonzero(m)
        rows_all.append(i_m)
        cols_all.append(nb[m])
        vals_all.append(-wk[m])
        # 自由 i ← 固定 j：移到右端
        m2 = free & nb_ok & ~nb_free[nb_safe]
        i_m2 = np.flatnonzero(m2)
        b_u[i_m2] += wk[m2] * u0f[nb[m2]]
        b_v[i_m2] += wk[m2] * v0f[nb[m2]]
        # 自由对角累加（全部邻居，固定邻居的权重进 b 后对角只剩自由侧）
        np.add.at(diag, i_m, wk[m])

    rows_all.append(np.arange(n))
    cols_all.append(np.arange(n))
    diag[~fixedf] += 1e-8  # 数值安全垫（孤立自由分量奇异核）
    vals_all.append(diag)
    A = sp.csr_matrix((np.concatenate(vals_all),
                       (np.concatenate(rows_all), np.concatenate(cols_all))),
                      shape=(n, n))
    b_u[fixedf] = u0f[fixedf]
    b_v[fixedf] = v0f[fixedf]

    M = sp.diags(1.0 / np.maximum(diag, 1e-12), format="csr")
    x_u, info_u = spla.cg(A, b_u, x0=u0f, rtol=CG_RTOL, maxiter=CG_MAXITER, M=M)
    x_v, info_v = spla.cg(A, b_v, x0=v0f, rtol=CG_RTOL, maxiter=CG_MAXITER, M=M)
    return (x_u.reshape(h, w).astype(np.float32),
            x_v.reshape(h, w).astype(np.float32), info_u, info_v)


def solve_level(lum, hints_px, u0=None, v0=None, lock_edges=False):
    """单尺度求解：hints_px = [(x, y, u, v)]（已含亮度适配）。"""
    h, w = lum.shape
    fixed = np.zeros((h, w), bool)
    u = np.zeros((h, w), np.float32) if u0 is None else u0.astype(np.float32).copy()
    v = np.zeros((h, w), np.float32) if v0 is None else v0.astype(np.float32).copy()
    for x, y, hu, hv in hints_px:
        fixed[y, x] = True
        u[y, x] = np.clip(hu, -0.5, 0.5)
        v[y, x] = np.clip(hv, -0.5, 0.5)
    if lock_edges:
        gx = np.abs(np.diff(lum, axis=1, prepend=lum[:, :1])) * 0.5
        gy = np.abs(np.diff(lum, axis=0, prepend=lum[:1, :])) * 0.5
        fixed |= np.sqrt(gx * gx + gy * gy) > EDGE_LOCK_GRAD
    uu, vv, iu, iv = cg_solve(lum, fixed, u, v)
    return uu, vv, iu, iv


def colorize(gray, seeds, descreen=True):
    """gray: (h,w) uint8；seeds: [{"point":[y,x],"color":"#..","label":..}]"""
    h, w = gray.shape
    # gray 已是单通道灰度：BT.601 亮度 = gray/255（灰度图的 YUV y 即自身）
    lum = (gray.astype(np.float32) / 255.0)
    weight_lum = box_blur(lum) if descreen else lum

    cols = np.array([hex2rgb(s["color"]) for s in seeds])
    hy, hu, hv = rgb2yuv(cols)
    hints = [{"x": int(s["point"][1]), "y": int(s["point"][0]),
              "u": float(hu[i]), "v": float(hv[i]), "y_hint": float(hy[i]),
              "skin": "肤" in s.get("label", "")}
             for i, s in enumerate(seeds)]

    # ---- 金字塔 V-cycle 预解（不含全分辨率层）----
    levels = []
    lw, lh = w, h
    while lw >= 96 and lh >= 96:
        levels.append((lw, lh, downsample(weight_lum, lw, lh)))
        lw, lh = lw // 2, lh // 2
    u = v = None
    if len(levels) >= 2:
        for li in range(len(levels) - 1, 0, -1):
            lw2, lh2, llum = levels[li]
            uu, vv, _, _ = solve_level(llum, scaled_hints(hints, llum, lw2, lh2, w, h),
                                       u0=u, v0=v, lock_edges=True)
            u = upsample(uu, *levels[li - 1][:2])
            v = upsample(vv, *levels[li - 1][:2])

    # ---- 全分辨率主求解（锁定：纸白/墨黑中性，hint 优先）----
    mono = (weight_lum <= MONO_LOW) | (weight_lum >= MONO_HIGH)
    fixed = np.zeros((h, w), bool)
    uf = np.zeros((h, w), np.float32) if u is None else u.astype(np.float32)
    vf = np.zeros((h, w), np.float32) if v is None else v.astype(np.float32)
    hint_mask = np.zeros((h, w), bool)
    for x, y, hu_, hv_ in scaled_hints(hints, weight_lum, w, h, w, h):
        fixed[y, x] = True
        hint_mask[y, x] = True
        uf[y, x] = np.clip(hu_, -0.5, 0.5)
        vf[y, x] = np.clip(hv_, -0.5, 0.5)
    fixed |= mono
    uf[mono & ~hint_mask] = 0.0
    vf[mono & ~hint_mask] = 0.0
    uf, vf, iu, iv = cg_solve(weight_lum, fixed, uf, vf)
    print(f"  CG full-res: info_u={iu} info_v={iv}", flush=True)

    n = len(hints)
    if n:
        # hint 像素回写精确值（后处理不覆盖用户意图）
        for t in hints:
            uf[t["y"], t["x"]] = t["u"]
            vf[t["y"], t["x"]] = t["v"]

        # 区域归属：空间归一 + 4·ΔL²（归属亮度用原稿）
        hx = np.array([t["x"] for t in hints], np.float64)
        hyy = np.array([t["y"] for t in hints], np.float64)
        hu_arr = np.array([t["u"] for t in hints])
        hv_arr = np.array([t["v"] for t in hints])
        hint_luma = np.array([lum[min(t["y"], h - 1), min(t["x"], w - 1)]
                              for t in hints], np.float32)

        assign = np.full(h * w, -1, np.int32)
        flat_lum = lum.ravel().astype(np.float32)
        chunk = 240_000
        for i0 in range(0, h * w, chunk):
            i1 = min(i0 + chunk, h * w)
            yyf, xxf = np.divmod(np.arange(i0, i1), w)
            dy = (yyf[:, None] - hyy[None, :]) / h
            dx = (xxf[:, None] - hx[None, :]) / w
            dlu = np.abs(flat_lum[i0:i1][:, None] - hint_luma[None, :])
            dist = np.sqrt(dx * dx + dy * dy + REGION_LUM_WEIGHT * dlu * dlu).astype(np.float32)
            assign[i0:i1] = dist.argmin(1)
        assign = assign.reshape(h, w)

        # 区域色度校正：幅值拉向 hint 目标·亮度适配，色向插值（全程 1D）
        uf_f, vf_f = uf.ravel(), vf.ravel()
        assign_flat = assign.ravel()
        lum_flat = lum.ravel().astype(np.float32)
        cm = np.sqrt(uf_f ** 2 + vf_f ** 2)
        ok = (cm >= 1e-4) & (assign_flat >= 0)
        idx = assign_flat[ok]
        adapt = np.clip(lum_flat[ok] / np.maximum(hint_luma[idx], 1 / 255), 0.2, 5.0)
        tu, tv = hu_arr[idx], hv_arr[idx]
        t_mag = np.sqrt(tu * tu + tv * tv)
        wanted = np.clip(t_mag * adapt, 0, 0.5)
        delta_m = np.clip(wanted - cm[ok], -0.5 * cm[ok], 0.5 * cm[ok])
        scale = (cm[ok] + delta_m) / np.maximum(cm[ok], 1e-12)
        uf_f[ok] *= scale
        vf_f[ok] *= scale
        dir_u, dir_v = tu * adapt, tv * adapt
        dir_mag = np.sqrt(dir_u * dir_u + dir_v * dir_v)
        strong = (t_mag > 0.04) & (dir_mag > 1e-6)
        gi = np.flatnonzero(ok)[strong]  # ok2 的全局扁平索引
        idx2 = assign_flat[gi]
        adapt2 = np.clip(lum_flat[gi] / np.maximum(hint_luma[idx2], 1 / 255), 0.2, 5.0)
        du2, dv2 = hu_arr[idx2] * adapt2, hv_arr[idx2] * adapt2
        dm2 = np.sqrt(du2 * du2 + dv2 * dv2)
        cm2 = np.sqrt(uf_f[gi] ** 2 + vf_f[gi] ** 2)
        uf_f[gi] = uf_f[gi] * (1 - HUE_CORRECTION_STRENGTH) + (du2 / dm2) * cm2 * HUE_CORRECTION_STRENGTH
        vf_f[gi] = vf_f[gi] * (1 - HUE_CORRECTION_STRENGTH) + (dv2 / dm2) * cm2 * HUE_CORRECTION_STRENGTH
        # hint 像素最终回写
        for t in hints:
            uf[t["y"], t["x"]] = t["u"]
            vf[t["y"], t["x"]] = t["v"]
        # 肤色扇区约束
        skin_names = [i for i, t in enumerate(hints) if t["skin"]]
        if skin_names:
            sm = np.isin(assign, skin_names) & (np.sqrt(uf * uf + vf * vf) > 1e-4)
            uf[sm], vf[sm] = enforce_skin(uf[sm], vf[sm])

    # 输出：亮度取原稿；descreen 开时网点像素展平为均值场
    out_y = lum if not descreen else np.where(weight_lum > 0.12, weight_lum, lum)
    r, g, b = yuv2rgb_gamut(out_y, uf, vf)
    rgb = np.stack([r, g, b], -1)
    return (rgb * 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--pages", nargs="*", default=[])
    ap.add_argument("--output", default=str(ROOT / "output" / "levin"))
    ap.add_argument("--no-descreen", action="store_true")
    args = ap.parse_args()

    jobs = {j["page"]: j for j in json.loads(
        pathlib.Path(args.jobs).read_text(encoding="utf-8"))}
    out_dir = pathlib.Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    names = args.pages or sorted(jobs)
    for name in names:
        job = jobs.get(name)
        gray = cv2.imread(str(ROOT / "input" / f"{name}.png"), cv2.IMREAD_GRAYSCALE)
        if gray is None or job is None:
            print(f"跳过 {name}: 缺文件/缺种子表")
            continue
        t0 = time.time()
        rgb = colorize(gray, job["seeds"], descreen=not args.no_descreen)
        cv2.imwrite(str(out_dir / f"{name}.png"), rgb[..., ::-1])
        print(f"{name}: {len(job['seeds'])} hints, {time.time()-t0:.1f}s "
              f"-> {out_dir / (name + '.png')}", flush=True)


if __name__ == "__main__":
    main()
