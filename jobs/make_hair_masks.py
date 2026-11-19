import cv2, numpy as np

IN = r"D:/GitHub/manga-colorizer/input"
OUT = r"D:/GitHub/manga-colorizer/output/mlc_1024_descreen"
ELL = cv2.MORPH_ELLIPSE

def el(k): return cv2.getStructuringElement(ELL, (k, k))

def load(page):
    gray = cv2.imread(f"{IN}/{page}.png", cv2.IMREAD_GRAYSCALE)
    col = cv2.imread(f"{OUT}/{page}.png")
    lab = cv2.cvtColor(col, cv2.COLOR_BGR2LAB).astype(np.float32)
    return gray, col, lab

def exclmap(shape, boxes):
    m = np.zeros(shape[:2], np.uint8)
    for (x1, y1, x2, y2) in boxes:
        m[y1:y2, x1:x2] = 1
    return m

def clean_dark(mask, emap, min_area=250, tag=""):
    m = cv2.morphologyEx(mask, cv2.MORPH_OPEN, el(5))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, el(9))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    out = np.zeros_like(m); kept = dropped = 0
    for i in range(1, n):
        a = st[i, cv2.CC_STAT_AREA]
        comp = lbl == i
        ov = float(emap[comp].mean())
        if a < min_area or ov > 0.25:
            dropped += 1; continue
        out[comp] = 255; kept += 1
    print(f"  dark[{tag}] kept {kept} dropped {dropped}")
    return out

def light_comps(cand, zones, min_area=250, tag="", drop=None):
    n, lbl, st, _ = cv2.connectedComponentsWithStats(cand, connectivity=8)
    out = np.zeros_like(cand); kept = 0
    for i in range(1, n):
        x, y, w, h, a = st[i, 0], st[i, 1], st[i, 2], st[i, 3], st[i, cv2.CC_STAT_AREA]
        if a < min_area: continue
        inbox = any(zx1 <= x and x + w <= zx2 and zy1 <= y and y + h <= zy2 for (zx1, zy1, zx2, zy2) in zones)
        if not inbox: continue
        if drop and drop(x, y, x + w, y + h):
            print(f"    light[{tag}] DROP comp x={x}-{x+w} y={y}-{y+h} area={a}")
            continue
        out[lbl == i] = 255; kept += 1
        print(f"    light[{tag}] keep x={x}-{x+w} y={y}-{y+h} area={a}")
    print(f"  light[{tag}] kept {kept} comps")
    return out

def report(mask, lab, tag):
    m = mask > 0
    px = int(m.sum())
    if px == 0:
        print(f"  {tag}: EMPTY"); return
    L, a, b = lab[..., 0][m], lab[..., 1][m], lab[..., 2][m]
    print(f"  {tag}: {px} px  mean L={L.mean():.1f} a={a.mean():.1f} b={b.mean():.1f} | "
          f"med L={np.median(L):.1f} a={np.median(a):.1f} b={np.median(b):.1f}")

def overlay(col, masks_colors, path, crops):
    vis = col.copy()
    for m, color in masks_colors:
        cnt, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(vis, cnt, -1, color, 2)
    parts = [cv2.resize(vis, None, fx=0.30, fy=0.30, interpolation=cv2.INTER_AREA)]
    for (x1, y1, x2, y2, fx) in crops:
        c = vis[y1:y2, x1:x2]
        parts.append(cv2.resize(c, None, fx=fx, fy=fx, interpolation=cv2.INTER_LINEAR))
    wmax = max(p.shape[1] for p in parts)
    parts = [np.pad(p, ((0, 12), (0, wmax - p.shape[1]), (0, 0)), constant_values=40) for p in parts]
    comp = np.vstack(parts)
    cv2.imwrite(path, comp)
    print(f"  overlay -> {path} {comp.shape}")

# ============================ ch02_p001 ============================
print("==== ch02_p001")
gray, col, lab = load("ch02_p001")
H, W = gray.shape
Lc, Ac, Bc = lab[..., 0], lab[..., 1], lab[..., 2]
chroma = np.abs(Ac - 128) + np.abs(Bc - 128)

polyA = [[505, 560], [505, 340], [515, 240], [560, 190], [640, 172], [730, 168], [800, 185],
         [860, 230], [895, 300], [900, 370], [880, 430], [870, 470], [860, 520], [845, 558]]
polyB = [[762, 430], [885, 430], [885, 735], [762, 735]]
polyC = [[790, 1330], [850, 1310], [930, 1315], [1000, 1340], [1040, 1390], [1050, 1450],
         [1030, 1520], [1000, 1580], [965, 1640], [920, 1680], [860, 1695], [820, 1650],
         [800, 1590], [785, 1500], [780, 1420]]
polys = np.zeros(gray.shape, np.uint8)
for p in (polyA, polyB, polyC):
    cv2.fillPoly(polys, [np.array(p, np.int32)], 1)

excl_boxes = {
    "horn_top": (770, 190, 855, 285), "face_top": (588, 392, 788, 568),
    "left_jaw": (536, 495, 590, 560), "neck_chest": (630, 565, 795, 690),
    "strawberry_top": (820, 450, 905, 550), "baby": (715, 733, 1050, 920),
    "bg_right_strand": (885, 430, 902, 735),
    "above_head_bot": (770, 1300, 1060, 1339), "right_strip_bot": (1022, 1340, 1062, 1542),
    "eye_nose_mouth_bot": (795, 1435, 885, 1600), "chin_bot": (798, 1585, 862, 1645),
    "horn_bot": (920, 1335, 1015, 1435), "strawberry_bot": (940, 1545, 1085, 1690),
}
emap = exclmap(gray.shape, list(excl_boxes.values()))
pm = (polys > 0) & (emap == 0)

hair_dark = clean_dark(((gray <= 110) & pm).astype(np.uint8) * 255, emap, 250, "ch02")

cand_light = ((gray >= 205) & pm).astype(np.uint8)
cand_light = cv2.morphologyEx(cand_light, cv2.MORPH_OPEN, el(3))
zones_top = [(505, 170, 915, 480), (762, 425, 885, 735)]
zones_bot = [(770, 1300, 1060, 1695)]
hair_light = light_comps(cand_light, zones_top + zones_bot, 250, "ch02",
                         drop=lambda x, y, x2, y2: (x >= 830 and y2 <= 460) or (y >= 670 and y2 <= 740))
hair = cv2.bitwise_or(hair_dark, hair_light)
hair = cv2.morphologyEx(hair, cv2.MORPH_CLOSE, el(7))
hair[emap > 0] = 0
n, lbl, st, _ = cv2.connectedComponentsWithStats(hair, connectivity=8)
hair = np.where(np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 200]), 255, 0).astype(np.uint8)
cv2.imwrite(r"D:/GitHub/manga-colorizer/jobs/ch02_p001_masks/hair.png", hair)
report(hair, lab, "hair ch02 total")
for tag, (x1, y1, x2, y2) in {"top": (0, 0, W, 900), "bottom": (0, 1250, W, H)}.items():
    sub = np.zeros_like(hair); sub[y1:y2, x1:x2] = hair[y1:y2, x1:x2]
    report(sub, lab, f"hair ch02 {tag}")

def eye_mask(box, teal=False, core=None, min_area=20, chroma_min=13, db=3):
    x1, y1, x2, y2 = box
    sub = np.zeros(gray.shape, np.uint8); sub[y1:y2, x1:x2] = 1
    if not teal:
        r = ((chroma >= chroma_min) & (Lc >= 35) & (Lc <= 215) & (Bc >= Ac + db) & (sub > 0))
    else:
        r = (((chroma >= 10) & (Lc >= 25) & (Lc <= 190) &
              ((Bc >= Ac + 3) | (Bc <= 124)) & ~((Ac >= 144) & (Bc >= 132))) & (sub > 0))
    m = r.astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, el(3))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, el(5))
    n2, l2, s2, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    out = np.zeros_like(m); tot = 0
    for i in range(1, n2):
        x, y, w, h, a2 = s2[i, 0], s2[i, 1], s2[i, 2], s2[i, 3], s2[i, cv2.CC_STAT_AREA]
        if a2 < min_area or a2 > 1600: continue
        touches = x <= x1 + 1 or y <= y1 + 1 or x + w >= x2 - 1 or y + h >= y2 - 1
        if core:
            cx1, cy1, cx2, cy2 = core
            if not (x < cx2 and x + w > cx1 and y < cy2 and y + h > cy1): continue
        elif touches:
            print(f"    eye drop edge-touch comp x={x}-{x+w} y={y}-{y+h} area={a2}")
            continue
        out[l2 == i] = 255; tot += a2
        print(f"    eye comp x={x}-{x+w} y={y}-{y+h} area={a2}")
    print(f"  eye box {box}: {tot} px")
    return out

eyes = cv2.bitwise_or(eye_mask((622, 458, 666, 518), chroma_min=16, db=2),
                      eye_mask((733, 423, 790, 502)))
eyes = cv2.bitwise_or(eyes, eye_mask((795, 1440, 870, 1560), teal=True, core=(804, 1470, 852, 1535), min_area=40))
cv2.imwrite(r"D:/GitHub/manga-colorizer/jobs/ch02_p001_masks/eyes.png", eyes)
report(eyes, lab, "eyes ch02")

overlay(col, [(hair, (0, 0, 255)), (eyes, (0, 255, 255))],
        r"D:/GitHub/manga-colorizer/jobs/ch02_p001_masks/overlay_check.png",
        [(440, 150, 960, 800, 1.35), (740, 1290, 1130, 1710, 1.5)])

# ============================ ch05_p002 ============================
print("==== ch05_p002")
gray, col, lab = load("ch05_p002")
Lc, Ac, Bc = lab[..., 0], lab[..., 1], lab[..., 2]
chroma = np.abs(Ac - 128) + np.abs(Bc - 128)

polys = np.zeros(gray.shape, np.uint8)
cv2.fillPoly(polys, [np.array([[600, 645], [655, 645], [672, 660], [668, 700], [665, 795],
                               [582, 795], [582, 760], [588, 700], [596, 660]], np.int32)], 1)  # mid bob, tight
cv2.rectangle(polys, (566, 998), (1110, 1700), 1, -1)                                            # bottom panel

excl_boxes = {
    "horn_mid": (583, 645, 657, 700),
    "above_head": (600, 996, 960, 1012), "head_left_bg": (566, 1028, 624, 1118),
    "head_right_bg": (985, 1040, 1050, 1290), "horn_bot": (824, 1015, 900, 1088),
    "face_bot": (640, 1180, 840, 1350), "chest_neck": (640, 1345, 840, 1490),
    "right_shoulder": (838, 1385, 935, 1548), "left_skin": (558, 1420, 572, 1480),
    "left_body": (558, 1480, 690, 1700), "apron": (598, 1478, 968, 1700),
    "can": (900, 1335, 1045, 1555), "strawberry": (930, 1550, 1035, 1700),
    "right_sleeve": (1082, 1555, 1110, 1700), "bubble": (1050, 1050, 1110, 1300),
}
emap = exclmap(gray.shape, list(excl_boxes.values()))
pm = (polys > 0) & (emap == 0)

hair_dark = clean_dark(((gray <= 110) & pm).astype(np.uint8) * 255, emap, 200, "ch05")

# mid bob: full silhouette (halftone midtones are output-navy, near target already)
mid_only = np.zeros(gray.shape, np.uint8)
cv2.fillPoly(mid_only, [np.array([[600, 645], [655, 645], [672, 660], [668, 700], [665, 795],
                                  [582, 795], [582, 760], [588, 700], [596, 660]], np.int32)], 1)
mid_rule = (((gray <= 155) | ((Lc <= 95) & (chroma >= 8))) & (mid_only > 0) & (emap == 0))
mid_rule = cv2.morphologyEx(mid_rule.astype(np.uint8) * 255, cv2.MORPH_OPEN, el(3))
mid_rule = cv2.morphologyEx(mid_rule, cv2.MORPH_CLOSE, el(7))
n, lbl, st, _ = cv2.connectedComponentsWithStats(mid_rule, connectivity=8)
mid_bob = np.where(np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 150]), 255, 0).astype(np.uint8)
print(f"  mid-bob px: {int((mid_bob>0).sum())}")

brown = ((chroma >= 14) & (Ac >= 130) & (Ac <= 150) & (Bc >= 129) & (Lc >= 35) & (Lc <= 220) & (pm > 0))
brown = cv2.morphologyEx(brown.astype(np.uint8) * 255, cv2.MORPH_OPEN, el(5))
n, lbl, st, _ = cv2.connectedComponentsWithStats(brown, connectivity=8)
brown = np.where(np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 250]), 255, 0).astype(np.uint8)
print(f"  brown-rule px: {int((brown>0).sum())}")

# head-top highlight: cream indistinguishable from warm bg by color -> spatial sub-polygon
subpoly = np.array([[652, 1089], [684, 1054], [724, 1034], [784, 1022], [844, 1024], [894, 1044],
                    [934, 1074], [956, 1114], [965, 1160], [950, 1195], [900, 1200], [840, 1195],
                    [780, 1190], [720, 1185], [670, 1170], [645, 1140]], np.int32)
subm = np.zeros(gray.shape, np.uint8)
cv2.fillPoly(subm, [subpoly], 1)
# clip crown band to BELOW the actual head outline: topmost dark run per column
# (run must be followed by light pixels, so horn/bg structures don't false-trigger)
clip = np.full(gray.shape[1], -9999, np.int32)
for x in range(600, 1010):
    colv = gray[1000:1140, x]
    dark = colv <= 110
    for y in range(len(dark) - 6):
        if dark[y] and dark[y + 1] and colv[y + 2:y + 7].mean() >= 180:
            clip[x] = 1000 + y + 2
            break
xs = np.where(clip > 0)[0]
print(f"  outline clip: {len(xs)} cols, y p5/50/95 = "
      f"{np.percentile(clip[xs],5):.0f}/{np.percentile(clip[xs],50):.0f}/{np.percentile(clip[xs],95):.0f}")
for x in range(600, 1010):
    if clip[x] < 0:
        lx = xs[xs < x]; rx = xs[xs > x]
        if len(lx) and len(rx):
            clip[x] = int(np.interp(x, [lx[-1], rx[0]], [clip[lx[-1]], clip[rx[0]]]))
        elif len(lx): clip[x] = clip[lx[-1]]
        elif len(rx): clip[x] = clip[rx[0]]
ys_ = np.arange(gray.shape[0])[:, None]
crown = ((ys_ >= clip[None, :]) & (subm > 0)).astype(np.uint8)
print(f"  crown band after outline clip: {int((crown>0).sum())} px (subpoly fill was {int((subm>0).sum())} px)")
cand_top = ((gray >= 205) & (Lc <= 242) & (crown > 0) & (pm > 0)).astype(np.uint8)
cand_top = cv2.morphologyEx(cand_top, cv2.MORPH_OPEN, el(3))
n, lbl, st, _ = cv2.connectedComponentsWithStats(cand_top, connectivity=8)
hair_top = np.where(np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 200]), 255, 0).astype(np.uint8)
print(f"  head-top highlight px: {int((hair_top>0).sum())}")

cand_light = ((gray >= 205) & (Bc >= Ac + 4) & (Lc <= 240) & (pm > 0)).astype(np.uint8)
cand_light = cv2.morphologyEx(cand_light, cv2.MORPH_OPEN, el(3))
zones = [(600, 1030, 1010, 1240), (566, 1130, 665, 1470), (950, 1400, 1105, 1700)]
hair_light = light_comps(cand_light, zones, 150, "ch05")

hair = cv2.bitwise_or(cv2.bitwise_or(cv2.bitwise_or(hair_dark, mid_bob), brown),
                      cv2.bitwise_or(hair_light, hair_top))
hair = cv2.morphologyEx(hair, cv2.MORPH_CLOSE, el(7))
hair[emap > 0] = 0
n, lbl, st, _ = cv2.connectedComponentsWithStats(hair, connectivity=8)
hair = np.where(np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 200]), 255, 0).astype(np.uint8)
cv2.imwrite(r"D:/GitHub/manga-colorizer/jobs/ch05_p002_masks/hair.png", hair)
report(hair, lab, "hair ch05 total")
for tag, (x1, y1, x2, y2) in {"mid": (500, 600, 750, 900), "bottom": (0, 950, W, H)}.items():
    sub = np.zeros_like(hair); sub[y1:y2, x1:x2] = hair[y1:y2, x1:x2]
    report(sub, lab, f"hair ch05 {tag}")

overlay(col, [(hair, (0, 0, 255))],
        r"D:/GitHub/manga-colorizer/jobs/ch05_p002_masks/overlay_check.png",
        [(530, 620, 740, 900, 1.6), (530, 960, 1150, 1740, 0.95)])

print("target #453F6B cv2 Lab = (74, 142, 103)")
