# gap-fix probe: locate the exact sampled missed-hair colors and audit against existing masks
import cv2, numpy as np

H, W = 1826, 1284
fin3 = cv2.imread('output/final_mlc_full/ch03_p002.png')
raw3 = cv2.imread('output/mlc_1024_full/ch03_p002.png')
boy = cv2.imread('jobs/ch03_p002_masks/hair_boy_p1.png', 0)
her = cv2.imread('jobs/ch03_p002_masks/hair_heroine_p2p3.png', 0)

def exact(img, rgb, tol, region, tag, min_area=80):
    x1, y1, x2, y2 = region
    d = np.abs(img.astype(np.int32) - np.array(rgb[::-1], np.int32)).sum(2)
    m = (d <= tol)
    mm = np.zeros_like(m); mm[y1:y2, x1:x2] = m[y1:y2, x1:x2]; m = mm
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    rows = []
    for i in range(1, n):
        a = st[i, cv2.CC_STAT_AREA]
        if a < min_area: continue
        x, y, w, h = [int(v) for v in st[i, :4]]
        sel = lbl == i
        bov = float((boy[sel] > 0).mean()); hov = float((her[sel] > 0).mean())
        rows.append((a, x, y, w, h, bov, hov))
    rows.sort(reverse=True)
    print(tag)
    for a, x, y, w, h, bov, hov in rows[:10]:
        print(f'  area={a:5d} bbox=({x},{y})-({x + w},{y + h}) boyOv={bov:.2f} herOv={hov:.2f}')

P1 = (98, 116, 1164, 716)
P3 = (98, 1170, 1164, 1706)
exact(fin3, (0xF4, 0xD7, 0xBD), 45, P1, 'ch03 FINAL #F4D7BD tol45 in panel1:')
exact(fin3, (0xFB, 0xCD, 0xB4), 45, P3, 'ch03 FINAL #FBCDB4 tol45 in panel3:')
exact(raw3, (0xF4, 0xD7, 0xBD), 45, P1, 'ch03 RAW #F4D7BD tol45 in panel1:')
exact(raw3, (0xFB, 0xCD, 0xB4), 45, P3, 'ch03 RAW #FBCDB4 tol45 in panel3:')

# ch05: exact #62584F + warm-brown clusters vs existing hair.png (raw image = what finish sees)
fin5 = cv2.imread('output/final_mlc_full/ch05_p002.png')
raw5 = cv2.imread('output/mlc_1024_full/ch05_p002.png')
h5 = cv2.imread('jobs/ch05_p002_masks/hair.png', 0)
BOT = (98, 990, 1164, 1706)
exact(fin5, (0x62, 0x58, 0x4F), 40, BOT, 'ch05 FINAL #62584F tol40 in bottom panel:', 100)
exact(raw5, (0x62, 0x58, 0x4F), 40, BOT, 'ch05 RAW #62584F tol40 in bottom panel:', 100)

def warmbrown(img, tag):
    b, g, r = img[..., 0].astype(np.int32), img[..., 1].astype(np.int32), img[..., 2].astype(np.int32)
    m = ((r - b) >= 12) & (r >= 60) & (r <= 150) & (g >= 55) & (g <= 135)
    mm = np.zeros((H, W), bool); mm[990:1706, 98:1164] = m[990:1706, 98:1164]
    n, lbl, st, _ = cv2.connectedComponentsWithStats(mm.astype(np.uint8), 8)
    rows = []
    for i in range(1, n):
        a = st[i, cv2.CC_STAT_AREA]
        if a < 300: continue
        x, y, w, h = [int(v) for v in st[i, :4]]
        sel = lbl == i
        ov = float((h5[sel] > 0).mean())
        med = [int(np.median(img[..., c][sel])) for c in (2, 1, 0)]
        rows.append((a, x, y, w, h, ov, med))
    rows.sort(reverse=True)
    print(tag)
    for a, x, y, w, h, ov, med in rows[:12]:
        print(f'  area={a:6d} bbox=({x},{y})-({x + w},{y + h}) maskOv={ov:.2f} medRGB={med}')

warmbrown(raw5, 'ch05 RAW warm-brown clusters in bottom panel (vs hair.png):')
warmbrown(fin5, 'ch05 FINAL warm-brown clusters in bottom panel (vs hair.png):')
