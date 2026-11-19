import cv2, numpy as np

IN = r"D:/GitHub/manga-colorizer/input"
OUT = r"D:/GitHub/manga-colorizer/output/mlc_1024_descreen"

def comps(mask, min_area=40):
    n, lbl, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i, 0], st[i, 1], st[i, 2], st[i, 3], st[i, cv2.CC_STAT_AREA]
        if a >= min_area:
            out.append((x, y, x + w, y + h, a))
    return out

for page in ("ch02_p001", "ch05_p002"):
    gray = cv2.imread(f"{IN}/{page}.png", cv2.IMREAD_GRAYSCALE)
    col = cv2.imread(f"{OUT}/{page}.png")
    lab = cv2.cvtColor(col, cv2.COLOR_BGR2LAB).astype(np.int16)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    chroma = np.abs(a - 128) + np.abs(b - 128)

    regions = {
        "ch02_p001": {"top_head": (480, 150, 950, 800), "bot_head": (760, 1300, 1120, 1700),
                      "top_face": (540, 390, 860, 600), "bot_face": (790, 1380, 980, 1620)},
        "ch05_p002": {"mid_panel": (540, 620, 720, 880), "bot_head": (500, 960, 1150, 1780)},
    }[page]
    for tag, (x1, y1, x2, y2) in regions.items():
        print(f"== {page} {tag} region={x1,y1,x2,y2}")
        sub = np.zeros_like(gray); sub[y1:y2, x1:x2] = 1
        dark = ((gray <= 100) & (sub > 0)).astype(np.uint8)
        dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        dc = [c for c in comps(dark, 300)]
        dc.sort(key=lambda c: -c[4])
        print("  DARK(gray<=100) comps (x1,y1,x2,y2,area):")
        for c in dc[:14]: print("   ", c)
        light = ((gray >= 215) & (sub > 0)).astype(np.uint8)
        lc = [c for c in comps(light, 400)]
        lc.sort(key=lambda c: -c[4])
        print("  LIGHT(gray>=215) comps:")
        for c in lc[:14]: print("   ", c)

    # iris-like blobs: compact saturated colored blobs
    zones = {"ch02_p001": [("top", (540, 390, 880, 600)), ("bot", (780, 1380, 990, 1640))],
             "ch05_p002": [("bot", (560, 1100, 900, 1420))]}[page]
    print(f"  IRIS scan {page}:")
    for ztag, (x1, y1, x2, y2) in zones:
        m = np.zeros_like(gray); m[y1:y2, x1:x2] = 1
        cand = ((chroma >= 22) & (L >= 45) & (L <= 200) & (m > 0)).astype(np.uint8)
        cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
        for (cx1, cy1, cx2, cy2, area) in comps(cand, 60):
            if cx2 - cx1 <= 90 and cy2 - cy1 <= 90:
                mm = np.zeros_like(cand); mm[cy1:cy2, cx1:cx2] = cand[cy1:cy2, cx1:cx2]
                sel = mm > 0
                print(f"   {ztag} blob x={cx1}-{cx2} y={cy1}-{cy2} area={area} "
                      f"L={L[sel].mean():.0f} a={a[sel].mean():.0f} b={b[sel].mean():.0f}")
