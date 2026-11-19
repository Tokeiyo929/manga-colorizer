# Build hair/eyes recolor masks for ch03_p002 + ch04_p003 (1836x1826? no: 1284x1826).
# Gates are color-based on the OUTPUT (original hair fill is largely white paper, so
# original-gray gating alone cannot capture highlight/dot failures). Polys are generous;
# skin/wood/bubbles are excluded by Lab gates + component audit. 255=hit, 1284x1826.
import cv2, numpy as np, os

ROOT = r"D:\GitHub\manga-colorizer"
H, W = 1826, 1284

def load(pin, pout):
    g = cv2.imread(os.path.join(ROOT, pin), cv2.IMREAD_GRAYSCALE)
    col = cv2.imread(os.path.join(ROOT, pout))
    lab = cv2.cvtColor(col, cv2.COLOR_BGR2LAB).astype(np.float64)
    return g, col, lab

def rect(x1, y1, x2, y2):
    m = np.zeros((H, W), np.uint8); m[y1:y2, x1:x2] = 1; return m

def sub(m, boxes):
    m = m.copy()
    for x1, y1, x2, y2 in boxes: m[y1:y2, x1:x2] = 0
    return m

def clean(mask, min_area, open_k=5, close_k=9, excl=None, max_ov=0.25, label=""):
    m = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (open_k, open_k)))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_k, close_k)))
    n, lc, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    out = np.zeros_like(m); kept = dropped = 0
    for i in range(1, n):
        a = st[i, cv2.CC_STAT_AREA]
        if a < min_area: dropped += 1; continue
        if excl is not None:
            ov = float(excl[lc == i].mean())
            if ov > max_ov: dropped += 1
            else: out[lc == i] = 255; kept += 1
            continue
        out[lc == i] = 255; kept += 1
    print(f"  clean[{label}] kept={kept} dropped={dropped}")
    return out

def iris(col_lab, box, min_area, label):
    x1, y1, x2, y2 = box
    L, a, b = col_lab[..., 0], col_lab[..., 1], col_lab[..., 2]
    g = ((b <= 114) & (L >= 35) & (L <= 228)).astype(np.uint8) * 255
    g[~rect(x1, y1, x2, y2).astype(bool)] = 0
    g = cv2.morphologyEx(g, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    n, lc, st, _ = cv2.connectedComponentsWithStats(g, connectivity=8)
    if n <= 1: print(f"  iris[{label}] NONE"); return np.zeros((H, W), np.uint8)
    big = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    if st[big, cv2.CC_STAT_AREA] < min_area:
        print(f"  iris[{label}] too small {st[big, cv2.CC_STAT_AREA]}"); return np.zeros((H, W), np.uint8)
    out = np.zeros((H, W), np.uint8); out[lc == big] = 255
    ys, xs = np.where(out > 0)
    print(f"  iris[{label}] area={int((out>0).sum())} bbox=({xs.min()},{ys.min()})-({xs.max()},{ys.max()})")
    return out

def stats(mask, lab, tag):
    m = mask > 0
    px = lab[m]
    mean, med = px.mean(axis=0), np.median(px, axis=0)
    print(f"  {tag}: px={int(m.sum())} LabMean=({mean[0]:.0f},{mean[1]:.0f},{mean[2]:.0f}) LabMed=({med[0]:.0f},{med[1]:.0f},{med[2]:.0f})")
    return int(m.sum())

def overlay(col, hair, eyes, crops, scale, path):
    vis = col.copy()
    cv2.drawContours(vis, cv2.findContours(hair, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (0, 0, 255), 2)
    cv2.drawContours(vis, cv2.findContours(eyes, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (0, 255, 0), 2)
    tiles = []
    for (x1, y1, x2, y2, s) in crops:
        tiles.append(cv2.resize(vis[y1:y2, x1:x2], None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST))
    full = cv2.resize(vis, None, fx=0.27, fy=0.27, interpolation=cv2.INTER_AREA)
    rows = [tiles, [full]]
    cw = max(sum(t.shape[1] + 10 for t in row) for row in rows)
    ch = sum(max(t.shape[0] for t in row) for row in rows) + 30
    canvas = np.full((ch, cw, 3), 255, np.uint8)
    y = 5
    for row in rows:
        x, rh = 5, 0
        for t in row:
            canvas[y:y + t.shape[0], x:x + t.shape[1]] = t
            x += t.shape[1] + 10; rh = max(rh, t.shape[0])
        y += rh + 10
    cv2.imwrite(path, canvas)
    print(f"  overlay -> {path} ({canvas.shape[1]}x{canvas.shape[0]})")

def save(mask, path):
    cv2.imwrite(os.path.join(ROOT, path), mask)
    print(f"  saved {path} px={int((mask>0).sum())}")

print("== ch03_p002")
g3, col3, lab3 = load("input/ch03_p002.png", "output/mlc_1024_descreen/ch03_p002.png")
L, a, b = lab3[..., 0], lab3[..., 1], lab3[..., 2]
khaki = (L >= 120) & (L <= 245) & ((b - a) >= 14) & (b >= 140) & (a <= 141)
darkP1 = (L < 120) & (a >= 122) & (a <= 142) & (b >= 116) & (b <= 152)
# boy panel1: dark hair + khaki highlight blocks; eyes subtracted
p1_poly = rect(495, 122, 1002, 540)
p1_eyes = [(635, 400, 775, 540), (795, 335, 920, 470)]
p1 = sub(p1_poly & (darkP1 | khaki), p1_eyes).astype(np.uint8) * 255
p1 = clean(p1, 350, label="boy_p1")
boy_khaki_only = sub(p1_poly & khaki, p1_eyes).astype(np.uint8) * 255
# heroine panel2: dark hair only (towel/skin/collar/wood-wall excluded by tight gate)
p2_poly = sub(rect(540, 768, 1000, 1136), [(748, 1056, 884, 1136)])
darkP2 = (L < 120) & (a >= 122) & (a <= 133) & (b >= 118) & (b <= 134)
p2 = sub(p2_poly & darkP2, [(650, 940, 725, 1010), (735, 930, 815, 1005)]).astype(np.uint8) * 255
p2 = clean(p2, 350, label="her_p2")
# heroine panel3: silver fill + dark strands (wood/clothes/paper excluded)
p3_poly = rect(293, 1192, 480, 1698)
darkP3 = (L < 120) & (a >= 120) & (a <= 136) & (b >= 116) & (b <= 140)
silverP3 = (L >= 120) & (L <= 238) & (a >= 120) & (a <= 136) & (b >= 116) & (b <= 136)
p3 = sub(p3_poly & (darkP3 | silverP3), [(293, 1256, 336, 1545)]).astype(np.uint8) * 255
p3 = clean(p3, 350, excl=rect(293, 1256, 336, 1545).astype(bool), label="her_p3")
hair_hero = ((p2 > 0) | (p3 > 0)).astype(np.uint8) * 255
hair_boy = p1.copy()
hair = ((hair_hero > 0) | (hair_boy > 0)).astype(np.uint8) * 255
e1 = iris(lab3, (635, 400, 775, 540), 150, "boy_L")
e2 = iris(lab3, (795, 335, 920, 470), 150, "boy_R")
e3 = iris(lab3, (650, 940, 725, 1010), 120, "her2_L")
e4 = iris(lab3, (735, 930, 815, 1005), 120, "her2_R")
eyes = ((e1 > 0) | (e2 > 0) | (e3 > 0) | (e4 > 0)).astype(np.uint8) * 255
os.makedirs(os.path.join(ROOT, "jobs/ch03_p002_masks"), exist_ok=True)
D = "jobs/ch03_p002_masks"
save(hair, f"{D}/hair.png"); save(eyes, f"{D}/eyes.png")
save(hair_boy, f"{D}/hair_boy_p1.png"); save(hair_hero, f"{D}/hair_heroine_p2p3.png")
print(" block stats:")
stats(p1, lab3, "boy_p1_hair(dark+khaki)"); stats(boy_khaki_only & p1, lab3, "  of which khaki blocks")
stats(p2, lab3, "heroine_p2_hair"); stats(p3, lab3, "heroine_p3_hair(silver+strands)")
for e, t in ((e1, "boy_eyeL"), (e2, "boy_eyeR"), (e3, "her2_eyeL"), (e4, "her2_eyeR")):
    if e.any(): stats(e, lab3, t)
overlay(col3, hair, eyes, [(460, 100, 1030, 660, 0.75), (520, 740, 1050, 1160, 0.75), (80, 1170, 540, 1720, 0.75)], 0.75, os.path.join(ROOT, f"{D}/selfcheck_overlay.png"))

print("== ch04_p003")
g4, col4, lab4 = load("input/ch04_p003.png", "output/mlc_1024_ds75/ch04_p003.png")
L, a, b = lab4[..., 0], lab4[..., 1], lab4[..., 2]
khaki = (L >= 120) & (L <= 245) & ((b - a) >= 14) & (b >= 140) & (a <= 141)
darkQ1 = (L < 120) & (a >= 122) & (a <= 142) & (b >= 116) & (b <= 152)
copper = (L >= 120) & (L <= 170) & (a >= 134) & (a <= 141) & (b >= 116) & (b <= 152)
q1_poly = sub(rect(540, 122, 1176, 672), [(760, 596, 1004, 672)])
q1_eyes = [(715, 388, 832, 508), (918, 278, 1082, 428)]
q1 = sub(q1_poly & (darkQ1 | copper | khaki), q1_eyes).astype(np.uint8) * 255
q1 = clean(q1, 350, label="prot_p1")
q1_khaki = sub(q1_poly & khaki, q1_eyes).astype(np.uint8) * 255
q3_poly = rect(293, 1440, 488, 1680)
darkQ3 = (L < 120) & (a >= 122) & (a <= 142) & (b >= 116) & (b <= 140)
# dotted hair: khaki dots + dark dot-base on original white -> gentle open(3) so the
# speckle field survives, close(11) merges dots into solid blocks, small comps kept (min 60)
q3_eyes = [(378, 1620, 420, 1676), (436, 1620, 478, 1676)]
q3 = sub(q3_poly & (darkQ3 | khaki), q3_eyes + [(293, 1440, 336, 1495)]).astype(np.uint8) * 255
q3 = clean(q3, 60, open_k=3, close_k=11, excl=rect(293, 1440, 336, 1495).astype(bool), label="boy_p3")
q3_khaki = sub(q3_poly & khaki, q3_eyes).astype(np.uint8) * 255
hair_q1 = q1.copy(); hair_q3 = q3.copy()
hair = ((q1 > 0) | (q3 > 0)).astype(np.uint8) * 255
f1 = iris(lab4, (715, 388, 832, 508), 300, "prot_L")
f2 = iris(lab4, (918, 278, 1082, 428), 300, "prot_R")
eyes = ((f1 > 0) | (f2 > 0)).astype(np.uint8) * 255
os.makedirs(os.path.join(ROOT, "jobs/ch04_p003_masks"), exist_ok=True)
D = "jobs/ch04_p003_masks"
save(hair, f"{D}/hair.png"); save(eyes, f"{D}/eyes.png")
save(hair_q1, f"{D}/hair_heroine_p1.png"); save(hair_q3, f"{D}/hair_boy_p3.png")
print(" block stats:")
stats(q1, lab4, "prot_p1_hair(dark+copper+khaki)")
stats(q1_khaki & q1, lab4, "  of which khaki/dots")
stats(q3, lab4, "boy_p3_hair(dark+khaki-dots)")
stats(q3_khaki & q3, lab4, "  of which khaki/dots")
for e, t in ((f1, "prot_eyeL"), (f2, "prot_eyeR")):
    if e.any(): stats(e, lab4, t)
overlay(col4, hair, eyes, [(490, 90, 1200, 700, 0.62), (260, 1430, 640, 1710, 0.9)], 0.9, os.path.join(ROOT, f"{D}/selfcheck_overlay.png"))
