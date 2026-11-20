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

# ---- 开源移植层（2026-11-19 调研，案例与参数见 skill references/finish-layer.md）----
# Mobai0z0/manga-colorizer（Apache-2.0，同引擎同栈）: 全局WB/主色相填充/色度保底/救援L压低
# vikast908/ColorComic（MIT）: cel_flatten/guided filter/气泡沟槽中性
# luoyeguishanhe/manga-colorization-v2 实录: 中性灰暖棕偏置是权重固有, 灰世界WB治本
WB_KEEP = 0.65        # 纸白偏置全局校正强度（实录 wb 0.4-0.8, 过强杀肤色）
_RESCUE_DL = 16.0     # 有色前景白 L 压低（留色的白衣降 L, 免得读成纸）
_DH_CONF = 10.0       # 自信像素门限（Lab 色度幅值, 8bit 尺度）
_DH_R = 140           # 主色相投票窗口半径（px）
_DH_SPREAD = 45.0     # 截尾窗口（与均值圆距 ±度）——收敛到主色相簇而非混色
_DH_SHARE = 0.50      # 主色相簇占比门限
_DH_MIN_MAG = 4.0     # 票色幅值门限（无颜色能量不填）
_DH_MIN_CONF = 0.03   # 窗口内自信像素占比门限（防纯噪声区）
_DH_WEAK_C = 10.0     # 待填像素门限（C 低于此视为灰区）
_DH_L_MAX = 210.0     # 只填 L∈[64,210)（更亮是高光/纸白, 更暗是墨线）
_DH_BANDS = ((64, 110), (110, 150), (150, 190), (190, 234))  # L 带（材质明暗代理）
_FLOOR_MAX = 14.0     # 中性区保底色度上限
_FLOOR_BLUR_R = 40    # 局部主色统计窗口半径
_FLOOR_VOTE_C = 4.0   # 局部主色投票色度门槛（低于此不投票）
_CEL_STRENGTH = 0.6   # cel 平涂强度（ColorComic 默认 0.7, 保守取 0.6）
_CEL_LINE_LOW = 70    # 墨线判定阈值（低于此=线, 不参与区域平涂）
_CEL_MIN_REGION = 600 # 平涂区域最小像素数（小碎片保持原色度）
_GF_RADIUS = 2        # guided filter 收边参数（guide=原稿, a/b 对齐墨线）
_GF_EPS = 0.01
_GF_MAX_EDGE = 2048   # 超过则降采样跑（防大页 CPU 卡顿）


def _smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3 - 2 * t)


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


def white_rescue(out, gray, wb=True, paper_only=False, cold2=True):
    """纸白强制纯白；封闭近白前景弱色度归中性。out/gray 均 BGR/灰 uint8。

    paper_only=True 只做页边纸白（彩稿官方原图用：低饱和粉是其固有
    色，封闭近白中和会把发饰/装饰面板吃白，2026-11-20 QC 实锤）。
    cold2=False 关闭墨线包围区中调冷偏抑制（消融实验用）。"""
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
    # 全局白平衡：偏置在纸白上测最纯（模型在那里该输出中性），全页减
    # 0.65×偏置——治"中性灰被输出成暖棕/冷蓝"的权重固有偏置（移植
    # luoyeguishanhe 实录 wb 0.65 + Mobai 纸白偏置测量法）
    if wb and paper.any():
        da = float(np.clip(np.median(lab_o[..., 1][paper]) - 128.0, -3.5, 3.5))
        db = float(np.clip(np.median(lab_o[..., 2][paper]) - 128.0, -3.5, 3.5))
        if abs(da) > 0.2 or abs(db) > 0.2:  # Mobai 实录偏置 ~3.4 量级, 超出=误测(彩稿皮肤混入), 不校正
            lab_o[..., 1] -= da * WB_KEEP
            lab_o[..., 2] -= db * WB_KEEP
    # 纸白 → 纯白
    lab_o[paper] = [255.0, 128.0, 128.0]
    if paper_only:
        return cv2.cvtColor(np.clip(lab_o, 0, 255).astype(np.uint8),
                            cv2.COLOR_LAB2BGR)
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
    # 封闭区域中调冷偏抑制（白布阴影偏冷灰，2026-11-20 QC 连续扣分项）：
    # 墨线包围区的中调（L 140-240 渐变窗、C<16、蓝偏）部分去蓝 0.6——
    # 暖侧（肤色 b≥128）与主文字（L<140）天然不在窗内
    ink = cv2.dilate((gray <= 100).astype(np.uint8),
                     cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))).astype(bool)
    _, rc = cv2.connectedComponents((~ink).astype(np.uint8), connectivity=4)
    rband = np.zeros_like(rc)
    rband[0, :] = rband[-1, :] = rband[:, 0] = rband[:, -1] = 1
    rborder = set(int(v) for v in np.unique(rc[(rband > 0) & (rc > 0)]))
    region = ~np.isin(rc, list(rborder))
    Lc = lab_o[..., 0]
    ck = (np.clip((126.0 - lab_o[..., 2]) / 4.0, 0, 1)
          * np.clip((16.0 - c_all) / 6.0, 0, 1)
          * np.clip((Lc - 140.0) / 20.0, 0, 1)
          * np.clip((240.0 - Lc) / 20.0, 0, 1))
    ck[~region] = 0.0
    lab_o[..., 2] = lab_o[..., 2] + (128 - lab_o[..., 2]) * (0.0 if not cold2 else 0.6 * ck)
    # 有色前景白 L 压低（Mobai rescue_dl=16）：留色的白衣降 L，免得读成纸
    keep_img = scale * enclosed
    lab_o[..., 0] -= _RESCUE_DL * keep_img * _smoothstep(244.0, 252.0, lab_o[..., 0])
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
    # 羽化随掩码面积自适应：小掩码（虹膜~1.5k px）σ6 会把内部强度吃光。
    # 发丝状掩码即使面积大也全是"边"（σ6 稀释到有效强度 ~0.5，发顶拉不
    # 动残留棕黄，2026-11-20 实锤）——spec 可用 feather 强制覆盖。
    sigma = spec.get("feather") or min(6.0, max(1.5, (mask.sum() / np.pi) ** 0.5 / 6.0))
    mask = cv2.GaussianBlur(mask, (0, 0), sigma)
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
        l_mix = spec.get("l_mix", 0.35)
        lab_o[..., 0] = lab_o[..., 0] + (tgt[0] - lab_o[..., 0]) * l_mix * m2
    hfd = spec.get("hf_smooth_l")  # 掩码内 L 双边平滑：杀网点残余周期，保边
    if hfd:
        Lc = lab_o[..., 0]
        Lf = cv2.bilateralFilter(Lc.astype(np.float32), int(hfd), 12.0, 5.0)
        lab_o[..., 0] = Lc * (1 - m2) + Lf.astype(np.float64) * m2
    return cv2.cvtColor(np.clip(lab_o, 0, 255).astype(np.uint8),
                        cv2.COLOR_LAB2BGR)


# ---- 开源移植层 pass（全部只动 Lab a/b，L 恒取原稿；顺序遵循 Mobai 文档）----

def dominant_hue_fill(gray, lab):
    """主色相填充（Mobai _dominant_hue_fill 逐参数移植）。

    每 L 带：窗口内自信像素(C≥10)向量均值定向 → 只用 ±45° 内像素重算（截尾
    收敛到主色相簇而非混色）→ 簇占比 ≥50% 且幅值 ≥4 才把带内弱色度像素
    (C<10, L∈[64,210)) 整块填成簇平均色。治"密集排线区被平涂成低色度灰蓝/
    灰棕"。不旋转自信像素（Mobai 实证旋转会把脸部/背景带黄绿）。"""
    a = lab[..., 1] - 128.0
    b = lab[..., 2] - 128.0
    C = np.hypot(a, b)
    pix_h = np.degrees(np.arctan2(b, a)) % 360.0
    lf = gray.astype(np.float64)
    ks = (_DH_R * 2 + 1, _DH_R * 2 + 1)

    def box(x):
        return cv2.boxFilter(x.astype(np.float32), -1, ks, normalize=False,
                             borderType=cv2.BORDER_CONSTANT).astype(np.float64)

    cnt = np.maximum(box(np.ones_like(C)), 1.0)
    for lo, hi in _DH_BANDS:
        mf = ((C >= _DH_CONF) & (lf >= lo) & (lf < hi)).astype(np.float64)
        if not mf.any():
            continue
        n1 = box(mf)
        sa1 = box(a * mf)
        sb1 = box(b * mf)
        mean_h = np.degrees(np.arctan2(sb1, sa1)) % 360.0
        dev1 = np.abs((pix_h - mean_h + 180.0) % 360.0 - 180.0)
        near = mf * (dev1 <= _DH_SPREAD)
        n2 = box(near)
        va = box(a * near) / np.maximum(n2, 1.0)
        vb = box(b * near) / np.maximum(n2, 1.0)
        vote_mag = np.hypot(va, vb)
        ok = (n2 / np.maximum(n1, 1.0) >= _DH_SHARE) & (vote_mag >= _DH_MIN_MAG) \
            & (n1 >= _DH_MIN_CONF * cnt)
        if not ok.any():
            continue
        sel = ok & (lf >= lo) & (lf < hi) & (C < _DH_WEAK_C) \
            & (lf >= 64) & (lf < _DH_L_MAX)
        if sel.any():
            lab[..., 1][sel] = va[sel] + 128.0
            lab[..., 2][sel] = vb[sel] + 128.0


def neutral_chroma_floor(gray, lab):
    """中性区色度保底（Mobai _neutral_chroma_floor 逐参数移植）。

    明度居中而色度≈0 的区域读作"没上色的灰块"。给 L∈[64,234) 且色度低于
    保底曲线（14·smoothstep(6,48,234−L)，越暗越需要色度才读作有色阴影）的
    像素，沿局部主色（r=40 窗口内 C>4 有色像素加权均值）方向抬到保底值；
    上限为局部主色强度−4——周围没有可借色的孤立灰区不发明颜色。"""
    L = gray.astype(np.float64)
    a = lab[..., 1] - 128.0
    b = lab[..., 2] - 128.0
    C = np.hypot(a, b)
    cw = np.maximum(C - _FLOOR_VOTE_C, 0.0)
    ks = (_FLOOR_BLUR_R * 2 + 1, _FLOOR_BLUR_R * 2 + 1)

    def box(x):
        return cv2.boxFilter(x.astype(np.float32), -1, ks, normalize=False,
                             borderType=cv2.BORDER_CONSTANT).astype(np.float64)

    sw = box(cw)
    Va = box(a * cw) / np.maximum(sw, 1e-6)
    Vb = box(b * cw) / np.maximum(sw, 1e-6)
    Vm = np.hypot(Va, Vb)
    target = np.minimum(_FLOOR_MAX * _smoothstep(6.0, 48.0, 234.0 - L),
                        np.maximum(Vm - _FLOOR_VOTE_C, 0.0))
    target[(L < 64.0) | (L >= 234.0)] = 0.0  # 墨线不染, 纸白走救援
    grow = (C < target)
    if not grow.any():
        return
    inv = 1.0 / np.maximum(Vm, 1e-6)
    lab[..., 1][grow] = a[grow] + (Va * inv * target - a)[grow] + 128.0
    lab[..., 2][grow] = b[grow] + (Vb * inv * target - b)[grow] + 128.0


def cel_flatten(gray, lab, strength=_CEL_STRENGTH):
    """cel 平涂（ColorComic _cel_flatten 移植）。

    按墨线包围区域把每像素 a/b 拉向区域均值——"区域内的渐变涂抹坍缩成干净
    平涂，不同区域各保各色"。只动色度不动 L，明暗描绘保留。"""
    if strength <= 0:
        return
    mask = (gray > _CEL_LINE_LOW).astype(np.uint8)
    n, labels = cv2.connectedComponents(mask, connectivity=4)
    if n <= 1:
        return
    flat = labels.ravel()
    counts = np.bincount(flat, minlength=n).astype(np.float64)
    safe = np.maximum(counts, 1.0)
    mean_a = np.bincount(flat, weights=lab[..., 1].ravel(), minlength=n) / safe
    mean_b = np.bincount(flat, weights=lab[..., 2].ravel(), minlength=n) / safe
    keep = counts >= _CEL_MIN_REGION
    keep[0] = False  # label 0 = 墨线本身
    # 近白像素（眼白/高光/白衣）不进均值也不被拉——否则把整块区域均值拖向
    # 中性, 脸部皮肤跟着发灰（2026-11-19 v2 实测回归）
    nw = (lab[..., 0] < 235.0)
    flat_nw = flat[nw.ravel()]
    counts_nw = np.bincount(flat_nw, minlength=n).astype(np.float64)
    safe_nw = np.maximum(counts_nw, 1.0)
    mean_a = np.bincount(flat_nw, weights=lab[..., 1].ravel()[nw.ravel()],
                         minlength=n) / safe_nw
    mean_b = np.bincount(flat_nw, weights=lab[..., 2].ravel()[nw.ravel()],
                         minlength=n) / safe_nw
    w = (keep.astype(np.float64) * strength)[labels] * nw
    lab[..., 1] += (mean_a[labels] - lab[..., 1]) * w
    lab[..., 2] += (mean_b[labels] - lab[..., 2]) * w


def guided_filter_ab(gray, lab):
    """guided filter 收边（ColorComic _apply_guided_filter 移植）。

    以原稿灰度为 guide 滤 a/b——色块边缘对齐墨线，治色渗出线。"""
    h, w = lab.shape[:2]
    if max(h, w) > _GF_MAX_EDGE:
        sc = _GF_MAX_EDGE / max(h, w)
        sw, sh = int(w * sc), int(h * sc)
        a_f = cv2.resize(lab[..., 1], (sw, sh), interpolation=cv2.INTER_AREA) / 255.0
        b_f = cv2.resize(lab[..., 2], (sw, sh), interpolation=cv2.INTER_AREA) / 255.0
        guide = cv2.resize(gray, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float64) / 255.0
    else:
        a_f = lab[..., 1] / 255.0
        b_f = lab[..., 2] / 255.0
        guide = gray.astype(np.float64) / 255.0
    try:
        a_f = cv2.ximgproc.guidedFilter(guide.astype(np.float32),
                                        a_f.astype(np.float32), _GF_RADIUS, _GF_EPS)
        b_f = cv2.ximgproc.guidedFilter(guide.astype(np.float32),
                                        b_f.astype(np.float32), _GF_RADIUS, _GF_EPS)
    except AttributeError:  # opencv-contrib 未装: 双边滤波保边兜底
        a_f = cv2.bilateralFilter(a_f.astype(np.float32), 5, 0.05, 5)
        b_f = cv2.bilateralFilter(b_f.astype(np.float32), 5, 0.05, 5)
    if max(h, w) > _GF_MAX_EDGE:
        a_f = cv2.resize(a_f, (w, h), interpolation=cv2.INTER_CUBIC)
        b_f = cv2.resize(b_f, (w, h), interpolation=cv2.INTER_CUBIC)
    lab[..., 1] = a_f * 255.0
    lab[..., 2] = b_f * 255.0


def bubble_gutter_neutral(gray, lab):
    """气泡/沟槽/墨线强制中性（ColorComic combined_neutral_mask 移植）。

    墨线(gray≤55 膨胀1) | 气泡内部(大白连通域,不触边) | 页边沟槽(四边4%带
    近白) → 色度归零（软化边缘）。治"气泡染成奶油色/页面边缘暖偏"。"""
    g = gray
    h, w = g.shape[:2]
    line = cv2.dilate((g <= 55).astype(np.uint8),
                      cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))).astype(bool)
    _, white = cv2.threshold(g, 235, 255, cv2.THRESH_BINARY)
    white = cv2.morphologyEx(white, cv2.MORPH_OPEN, cv2.getStructuringElement(
        cv2.MORPH_RECT, (3, 3)))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(white, connectivity=8)
    bubble = np.zeros_like(g, dtype=bool)
    if n > 1:
        x, y, ww, hh, area = (stats[:, cv2.CC_STAT_LEFT], stats[:, cv2.CC_STAT_TOP],
                              stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT],
                              stats[:, cv2.CC_STAT_AREA])
        keep = ((area >= max(64, int(h * w * 0.0008))) & (area <= h * w * 0.4)
                & (x > 0) & (y > 0) & (x + ww < w) & (y + hh < h))
        keep[0] = False
        # 输出色度门控：真气泡内部是中性的。被墨线围住的浅色皮肤/白衣也满足
        # "大块近白不触边", 强制中和就是白面具（2026-11-19 v2 实测回归）——
        # 输出块色度均值 ≥4 判为有意浅色, 整块跳过（Mobai: 无证据不猜）
        c_out = np.hypot(lab[..., 1] - 128.0, lab[..., 2] - 128.0)
        flat_l = labels.ravel()
        mean_c = (np.bincount(flat_l, weights=c_out.ravel(), minlength=n)
                  / np.maximum(np.bincount(flat_l, minlength=n), 1))
        keep &= (mean_c < 4.0)
        bubble = keep[labels]
    band_h, band_w = max(8, int(h * 0.04)), max(8, int(w * 0.04))
    gutter = np.zeros_like(g, dtype=bool)
    gutter[:band_h] |= g[:band_h] >= 240
    gutter[-band_h:] |= g[-band_h:] >= 240
    gutter[:, :band_w] |= g[:, :band_w] >= 240
    gutter[:, -band_w:] |= g[:, -band_w:] >= 240
    neutral = line | bubble | gutter
    keepf = (~neutral).astype(np.float32)
    keepf = cv2.GaussianBlur(keepf, (5, 5), 0)  # ColorComic 默认 blur5; 11 会把中性晕染进肤色(2026-11-20 实测)
    np.clip(keepf, 0.0, 1.0, out=keepf)
    lab[..., 1] = 128.0 + (lab[..., 1] - 128.0) * keepf
    lab[..., 2] = 128.0 + (lab[..., 2] - 128.0) * keepf


def enhance_passes(out, gray):
    """开源移植层总入口。顺序：主色相填充 → 色度保底 → cel 平涂 →
    guided filter 收边 → 气泡/沟槽/墨线中性。全部秒级（cv2 积分图）。"""
    lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB).astype(np.float64)
    dominant_hue_fill(gray, lab)
    neutral_chroma_floor(gray, lab)
    cel_flatten(gray, lab)
    guided_filter_ab(gray, lab)
    bubble_gutter_neutral(gray, lab)
    return cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--pages", nargs="*", default=[])
    ap.add_argument("--in-dir", default=str(ROOT / "output" / "mlc_1024"))
    ap.add_argument("--out", default=str(ROOT / "output" / "final_mlc"))
    ap.add_argument("--rescue-only", action="store_true",
                    help="无种子表页面：只跑白区救援（纸白提纯+白衣冷偏中和）")
    ap.add_argument("--gray-dir", default=str(ROOT / "input"),
                    help="结构参考灰度目录（descreen 页传 input_descreen，enhance 层用）")
    ap.add_argument("--no-enhance", action="store_true",
                    help="关闭开源移植层（主色相填充/色度保底/cel平涂/guided filter/气泡沟槽中性）")
    ap.add_argument("--no-preserve", action="store_true",
                    help="关闭彩稿保色模式（默认彩稿输入直接用原稿彩图+纸白清理，不重上色）")
    ap.add_argument("--no-cold2", action="store_true",
                    help="关闭墨线包围区中调冷偏抑制（消融实验用）")
    args = ap.parse_args()

    jobs = {j["page"]: j for j in json.loads(
        pathlib.Path(args.jobs).read_text(encoding="utf-8"))}
    in_dir, out_dir = pathlib.Path(args.in_dir), pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    names = args.pages or sorted(p.stem for p in in_dir.glob("*.png"))
    for name in names:
        job = jobs.get(name)
        src = cv2.imread(str(in_dir / f"{name}.png"))
        gray = cv2.imread(str(pathlib.Path(args.gray_dir) / f"{name}.png"),
                          cv2.IMREAD_GRAYSCALE)
        if src is None or gray is None:
            print(f"跳过 {name}: 缺文件")
            continue
        # 彩稿输入（重上色页）：原稿就是官方配色，重上色必然漂移（2026-11-20
        # 终评最大失分项）——preserve 模式直接用原稿彩图，只做纸白清理。
        # sat 必须从原稿算：引擎输出永远是彩色的（灰度页输出 sat≈22-27），
        # 拿它判定会把所有灰度页误判成彩稿——enhance 层因此整轮失效过
        # （2026-11-20 实锤），门控判据永远用原稿。
        src0 = cv2.imread(str(ROOT / "input" / f"{name}.png"))
        sat = (cv2.cvtColor(src0, cv2.COLOR_BGR2HSV)[..., 1].mean()
               if src0 is not None else 0.0)
        gray_input = sat < 8
        preserve = (not gray_input) and not args.no_preserve
        if preserve:
            # 彩稿重上色页：官方配色就是标准答案，引擎重上色必然漂移
            # （实测围裙官方粉格被重上色成灰格）——直接采用原稿彩图，
            # 只做页边纸白清理；白衣中和不跑（会把低饱和粉当纸吃），
            # palette 也不跑（spec 全是为引擎漂移设计的，套官方图反而
            # 扭曲固有色，2026-11-20 QC 实锤 spec6 一条改掉 8.5% 页面）。
            base = src0 if src0 is not None else src
            out = white_rescue(base, gray, wb=False, paper_only=True)
        else:
            out = white_rescue(src, gray, wb=gray_input,
                               cold2=not args.no_cold2)
            # enhance 移植层只在有 palette 指令的页启用：cel 平涂/主色相
            # 填充会把无调色方向页的引擎原色抹闷（消融实验 ch03_p001 彩度
            # 3.65→1.31，-64%，2026-11-20 用户目检+消融实锤）；有 palette
            # 的页后续会重新拉色，才配得上这套色管理
            wants_enhance = (not args.no_enhance and gray_input
                             and job is not None and (job.get("palette") or []))
            if wants_enhance:
                out = enhance_passes(out, gray)
        palette = ([] if (args.rescue_only or job is None or preserve)
                   else (job.get("palette") or []))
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
