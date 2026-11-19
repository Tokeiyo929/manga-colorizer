# probe: validate estimated coordinates for ch03_p002 / ch04_p003 hair+eye masks (numeric only)
import cv2, numpy as np

PAGES = {
    "ch03_p002": ("input/ch03_p002.png", "output/mlc_1024_descreen/ch03_p002.png"),
    "ch04_p003": ("input/ch04_p003.png", "output/mlc_1024_ds75/ch04_p003.png"),
}

PROBES = {
    "ch03_p002": [
        ("boy_hair_dark", 600, 320), ("boy_hair_dark2", 760, 300), ("boy_hair_dark3", 850, 330),
        ("boy_khaki", 540, 300), ("boy_khaki2", 560, 250), ("boy_khaki3", 620, 380),
        ("boy_khaki4", 750, 190), ("boy_khaki5", 700, 160),
        ("boy_skin", 780, 480), ("boy_skin2", 820, 520),
        ("boy_eyeL", 700, 470), ("boy_eyeR", 855, 400),
        ("p1_bg", 300, 300), ("p1_bg2", 250, 500),
        ("p2_hair", 600, 1000), ("p2_hair2", 900, 950), ("p2_hair3", 700, 850), ("p2_hair4", 870, 860),
        ("p2_headwhite", 800, 820),
        ("p2_skin", 740, 1030), ("p2_skin2", 700, 1000),
        ("p2_eyeL", 685, 975), ("p2_eyeR", 775, 965),
        ("p2_collar", 780, 1080),
        ("p3_silver", 250, 1400), ("p3_silver2", 300, 1550), ("p3_silver3", 200, 1300), ("p3_silver4", 350, 1450),
        ("p3_top", 380, 1250), ("p3_top2", 300, 1220),
        ("p3_wood", 600, 1350), ("p3_wood2", 550, 1500),
        ("p3_man_hair", 790, 1330), ("p3_shoulder", 250, 1650),
    ],
    "ch04_p003": [
        ("p1_hair_copper", 700, 250), ("p1_hair_copper2", 900, 200), ("p1_hair_copper3", 1050, 300),
        ("p1_hair_copper4", 620, 180),
        ("p1_hair_dark", 1120, 160), ("p1_hair_dark2", 950, 130), ("p1_hair_dark3", 800, 140),
        ("p1_strand", 760, 430), ("p1_strand2", 820, 350),
        ("p1_skin", 850, 480), ("p1_skin2", 750, 540), ("p1_skin3", 950, 500),
        ("p1_eyeL", 770, 445), ("p1_eyeR", 1000, 350),
        ("p1_rhair_low", 1150, 550), ("p1_rhair_low2", 1130, 620),
        ("p1_collar", 1160, 660),
        ("p1_bg", 300, 300), ("p1_bg2", 400, 500),
        ("p3_boy_dot", 420, 1545), ("p3_boy_dot2", 480, 1560), ("p3_boy_dot3", 370, 1530),
        ("p3_boy_dark", 350, 1620), ("p3_boy_dark2", 540, 1600),
        ("p3_boy_face", 430, 1660),
        ("p3_boy_eyeL", 395, 1655), ("p3_boy_eyeR", 465, 1655),
        ("p3_wall", 600, 1560), ("p3_wall2", 250, 1560),
        ("p3_her_hair", 760, 1420), ("p3_her_hair2", 820, 1500), ("p3_her_hair3", 700, 1470),
    ],
}

def patch(im, x, y, r=4):
    p = im[max(0,y-r):y+r+1, max(0,x-r):x+r+1]
    return p.reshape(-1, p.shape[-1]) if p.ndim == 3 else p.reshape(-1, 1)

for page, (in_p, out_p) in PAGES.items():
    g = cv2.imread(in_p, cv2.IMREAD_GRAYSCALE)
    col = cv2.imread(out_p)
    lab = cv2.cvtColor(col, cv2.COLOR_BGR2LAB)
    H, W = g.shape
    print(f"== {page}  in{g.shape} out{col.shape}")
    for name, x, y in PROBES[page]:
        gp = patch(g, x, y)
        cp = patch(col, x, y)
        lp = patch(lab, x, y)
        b, gc, r = np.median(cp, axis=0).astype(int)
        L, a, bb = np.median(lp, axis=0)
        gmed = int(np.median(gp))
        g95 = int(np.percentile(gp, 95))
        print(f"  {name:15s} ({x:4d},{y:4d}) gray={gmed:3d}/{g95:3d} rgb=#{r:02X}{gc:02X}{b:02X} Lab=({L:.0f},{a:.0f},{bb:.0f})")

# cover palette sampling (numeric only)
cov = cv2.imread("output/ref_cover.jpg")
lab = cv2.cvtColor(cov, cv2.COLOR_BGR2LAB).astype(np.float64)
H, W = cov.shape[:2]
print(f"== ref_cover {cov.shape}")
ys, xs = np.mgrid[0:H, 0:W]
# heroine hair: dark navy mass, upper-left region
m = (xs < 250) & (ys < 330) & (lab[..., 0] < 90) & (lab[..., 2] > 115)
for tag, mm in [("hero_hair", m)]:
    px = lab[mm]
    med = np.median(px, axis=0)
    print(f"  {tag}: n={mm.sum()} Lab=({med[0]:.0f},{med[1]:.0f},{med[2]:.0f})")
# baby hair: bottom-right head, warm dark
mb = (xs > 330) & (xs < 460) & (ys > 500) & (ys < 620) & (lab[..., 0] < 110) & (lab[..., 1] > 128) & (lab[..., 2] > 120)
if mb.sum() > 50:
    med = np.median(lab[mb], axis=0)
    print(f"  baby_hair: n={mb.sum()} Lab=({med[0]:.0f},{med[1]:.0f},{med[2]:.0f})")
else:
    print("  baby_hair: weak mask n=%d, widen" % mb.sum())
    mb2 = (xs > 300) & (ys > 480) & (lab[..., 0] < 130) & (lab[..., 1] > 126)
    med = np.median(lab[mb2], axis=0)
    print(f"  baby_hair_wide: n={mb2.sum()} Lab=({med[0]:.0f},{med[1]:.0f},{med[2]:.0f})")
