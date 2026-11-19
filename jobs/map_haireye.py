# ASCII classification maps to draw hair polygons precisely (numeric only, no image reads)
import cv2, numpy as np

def load(page_in, page_out):
    g = cv2.imread(page_in, cv2.IMREAD_GRAYSCALE)
    col = cv2.imread(page_out)
    lab = cv2.cvtColor(col, cv2.COLOR_BGR2LAB).astype(np.float64)
    return g, col, lab

def classify(L, a, b):
    if L >= 238: return '.'
    lowC = abs(a-128) <= 9 and abs(b-128) <= 9
    if L < 120 and lowC: return 'D'
    if 120 <= L < 238 and lowC: return 'S'
    if L >= 120 and (b - a) >= 14 and a <= 132 and b >= 140: return 'K'
    if L < 200 and a >= 132 and b < 139: return 'C'
    if L >= 200 and a >= 133 and b >= 138: return 'p'
    if b >= 139 and L < 210: return 'W'
    return '?'

def draw(g, lab, x0, y0, x1, y1, cell=24, title=""):
    print(f"-- {title} ({x0},{y0})-({x1},{y1}) cell={cell}  cols are x={x0}+c*{cell}")
    hdr = "     " + "".join(str(((x0 + c*cell)//100) % 10) for c in range((x1-x0)//cell + 1))
    hdr2 = "     " + "".join(str(((x0 + c*cell)//10) % 10) for c in range((x1-x0)//cell + 1))
    print(hdr); print(hdr2)
    for r in range((y1-y0)//cell + 1):
        y = y0 + r*cell
        row = []
        for c in range((x1-x0)//cell + 1):
            x = x0 + c*cell
            cell_px = lab[y:y+cell, x:x+cell].reshape(-1, 3)
            med = np.median(cell_px, axis=0)
            gpx = g[y:y+cell, x:x+cell].reshape(-1)
            df = float((gpx < 80).mean())
            ch = classify(*med)
            if ch in '.?' and df > 0.10: ch = 'i'   # white output but inked in original = white-on-ink (tone/highlight)
            row.append(ch if df < 0.30 else ch.upper())
        print(f"{y:4d} " + "".join(row))

g3, c3, l3 = load("input/ch03_p002.png", "output/mlc_1024_descreen/ch03_p002.png")
draw(g3, l3, 460, 120, 1010, 620, title="ch03 P1 boy head")
draw(g3, l3, 540, 760, 1030, 1150, title="ch03 P2 heroine head")
draw(g3, l3, 90, 1185, 520, 1710, title="ch03 P3 left figure")

g4, c4, l4 = load("input/ch04_p003.png", "output/mlc_1024_ds75/ch04_p003.png")
draw(g4, l4, 500, 105, 1190, 690, title="ch04 P1 protagonist head")
draw(g4, l4, 280, 1470, 620, 1705, title="ch04 P3 small boy")

# extra probes
def pr(lab, g, pts, tag):
    print(tag)
    for name, x, y in pts:
        p = lab[y-3:y+4, x-3:x+4].reshape(-1, 3)
        med = np.median(p, axis=0)
        gp = g[y-3:y+4, x-3:x+4].reshape(-1)
        print(f"   {name:14s} ({x},{y}) Lab=({med[0]:.0f},{med[1]:.0f},{med[2]:.0f}) graymed={np.median(gp):.0f} df={(gp<80).mean():.2f}")

pr(l3, g3, [("mouth?",790,530),("mouth2?",810,560),("pacif?",840,590),("pacif2?",860,620),
            ("collar_a",740,1060),("collar_b",780,1100),("collar_c",820,1120),
            ("p3_low_hair",200,1600),("p3_low_hair2",300,1620),("p3_low_hair3",400,1600)], "ch03 extra:")
pr(l4, g4, [("collarBR",1150,640),("collarBR2",1180,670),("collarBR3",1100,650),
            ("boyeye_a",390,1640),("boyeye_b",410,1660),("boyeye_c",450,1640),("boyeye_d",470,1660),
            ("boy_hair_top",420,1500),("boy_hair_top2",450,1520),
            ("her_p3_top",760,1330)], "ch04 extra:")

# cover palette hexes
cov = cv2.imread("output/ref_cover.jpg")
labv = cv2.cvtColor(cov, cv2.COLOR_BGR2LAB).astype(np.float64)
H, W = cov.shape[:2]
ys, xs = np.mgrid[0:H, 0:W]
mh = (xs < 250) & (ys < 330) & (labv[..., 0] < 90) & (labv[..., 2] > 115)
mb = (xs > 330) & (xs < 460) & (ys > 500) & (ys < 620) & (labv[..., 0] < 110) & (labv[..., 1] > 128) & (labv[..., 2] > 120)
for tag, m in (("hero_hair", mh), ("baby_hair", mb)):
    px = cov[m]; lp = labv[m]
    b, gc, r = np.median(px, axis=0).astype(int)
    lm = np.median(lp, axis=0)
    print(f"cover {tag}: n={int(m.sum())} hex=#{r:02X}{gc:02X}{b:02X} Lab=({lm[0]:.0f},{lm[1]:.0f},{lm[2]:.0f})")
for hx in ("#453F6B", "#55453F"):
    rgb = tuple(int(hx[i:i+2], 16) for i in (1, 3, 5))
    bgr = np.uint8([[[rgb[2], rgb[1], rgb[0]]]])
    lv = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)[0, 0].astype(int)
    print(f"ref {hx}: cv2 Lab=({lv[0]},{lv[1]},{lv[2]})")
