import cv2, numpy as np

IN = r"D:/GitHub/manga-colorizer/input"
OUT = r"D:/GitHub/manga-colorizer/output/mlc_1024_descreen"

def lab_stats(img_lab, box, tag):
    x1, y1, x2, y2 = box
    p = img_lab[y1:y2, x1:x2].reshape(-1, 3)
    p5, p50, p95 = np.percentile(p, 5, axis=0), np.percentile(p, 50, axis=0), np.percentile(p, 95, axis=0)
    print(f"    Lab5  {np.round(p5,1)}  50 {np.round(p50,1)}  95 {np.round(p95,1)}")

def probe(page, boxes):
    gray = cv2.imread(f"{IN}/{page}.png", cv2.IMREAD_GRAYSCALE)
    col = cv2.imread(f"{OUT}/{page}.png")
    lab = cv2.cvtColor(col, cv2.COLOR_BGR2LAB)
    hsv = cv2.cvtColor(col, cv2.COLOR_BGR2HSV)
    print(f"== {page}  gray shape {gray.shape}")
    for tag, box in boxes.items():
        x1, y1, x2, y2 = box
        g = gray[y1:y2, x1:x2].reshape(-1)
        g5, g50, g95 = np.percentile(g, 5), np.percentile(g, 50), np.percentile(g, 95)
        print(f"  {tag:22s} box={box} gray p5/50/95 = {g5:.0f}/{g50:.0f}/{g95:.0f}")
        lab_stats(lab, box, tag)
        s = hsv[y1:y2, x1:x2, 1].reshape(-1)
        print(f"    HSV S p5/50/95 = {np.percentile(s,5):.0f}/{np.percentile(s,50):.0f}/{np.percentile(s,95):.0f}")

ch02 = {
    "head_dark_bangs":  (580, 311, 777, 394),
    "olive_highlight":  (611, 207, 829, 342),
    "cheek_L":          (633, 528, 683, 570),
    "cheek_R":          (725, 518, 787, 570),
    "wall_bg":          (414, 207, 497, 311),
    "turtleneck":       (642, 611, 787, 673),
    "baby_hair":        (901, 746, 1026, 829),
    "side_strand":      (798, 570, 891, 725),
    "bot_hair_dark":    (818, 1554, 1088, 1616),
    "bot_highlight":    (880, 1440, 1036, 1523),
    "bot_eye_zone":     (834, 1497, 891, 1554),
    "top_eyes_zone":    (622, 466, 777, 523),
    "bot_bg_bokeh":     (300, 1100, 500, 1250),
}
ch05 = {
    "bot_hair_left":    (580, 1202, 663, 1347),
    "bot_hair_right":   (995, 1471, 1098, 1709),
    "bot_head_top":     (663, 1046, 1015, 1160),
    "bot_face":         (642, 1202, 829, 1378),
    "bot_bokeh_bg":     (155, 1088, 414, 1243),
    "mid_bob":          (585, 684, 684, 829),
    "mid_counter":      (466, 725, 570, 829),
    "beer_can":         (912, 1347, 1036, 1544),
    "turtleneck":       (704, 1368, 818, 1450),
    "child_tl":         (238, 311, 373, 466),
    "child_tr":         (798, 290, 922, 435),
    "bot_apron":        (620, 1500, 900, 1650),
}
probe("ch02_p001", ch02)
probe("ch05_p002", ch05)

# green iris detection in ch02 face zones (output): greenish = a<128, b>120, chroma>15
for page, zones in [("ch02_p001", {"top": (560, 420, 860, 560), "bottom": (800, 1460, 940, 1580)})]:
    col = cv2.imread(f"{OUT}/{page}.png")
    lab = cv2.cvtColor(col, cv2.COLOR_BGR2LAB).astype(np.int16)
    a, b, L = lab[..., 1], lab[..., 2], lab[..., 0]
    chroma = np.abs(a - 128) + np.abs(b - 128)
    green = ((a < 128) & (b > 120) & (chroma > 15) & (L > 50) & (L < 200)).astype(np.uint8)
    green = cv2.morphologyEx(green, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(green, connectivity=8)
    print(f"-- green blobs {page}:")
    for i in range(1, n):
        x, y, w, h, area = st[i, 0], st[i, 1], st[i, 2], st[i, 3], st[i, cv2.CC_STAT_AREA]
        if area >= 30:
            print(f"   comp x={x}-{x+w} y={y}-{y+h} area={area}")

# target #453F6B in cv2 Lab
tgt = np.uint8([[[107, 63, 69]]])  # BGR of #453F6B
tlab = cv2.cvtColor(tgt, cv2.COLOR_BGR2LAB)[0, 0]
print("target #453F6B cv2 Lab:", tlab, "(L,a,b)")
