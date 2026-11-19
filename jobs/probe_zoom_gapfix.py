# zoom verification: confirm wedge ownership + skin-vs-hair on risky comps
import cv2, numpy as np

H, W = 1826, 1284
ELL = cv2.MORPH_ELLIPSE
def el(k): return cv2.getStructuringElement(ELL, (k, k))

fin3 = cv2.imread('output/final_mlc_full/ch03_p002.png')
fin5 = cv2.imread('output/final_mlc_full/ch05_p002.png')
gray3 = cv2.imread('input/ch03_p002.png', cv2.IMREAD_GRAYSCALE)
boy = cv2.imread('jobs/ch03_p002_masks/hair_boy_p1.png', 0)
her = cv2.imread('jobs/ch03_p002_masks/hair_heroine_p2p3.png', 0)
h5 = cv2.imread('jobs/ch05_p002_masks/hair.png', 0)

# rebuild candidate additions (same gates as diag)
b, g, r = fin3[..., 0].astype(np.int32), fin3[..., 1].astype(np.int32), fin3[..., 2].astype(np.int32)
p1 = np.zeros((H, W), bool); p1[108:330, 540:1020] = (((r - b) >= 20) & (r >= 205) & (g >= 180))[108:330, 540:1020]
n, lbl, st, _ = cv2.connectedComponentsWithStats(p1.astype(np.uint8), 8)
add_p1 = np.where(np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 150]), 255, 0).astype(np.uint8)
add_p1 = cv2.morphologyEx(add_p1, cv2.MORPH_CLOSE, el(7))
p3 = np.zeros((H, W), bool); p3[1172:1300, 295:470] = (((r - b) >= 15) & (r >= 195))[1172:1300, 295:470]
n, lbl, st, _ = cv2.connectedComponentsWithStats(p3.astype(np.uint8), 8)
add_p3 = np.where(np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 150]), 255, 0).astype(np.uint8)
add_p3 = cv2.morphologyEx(add_p3, cv2.MORPH_CLOSE, el(7))

EXCL5 = [(900, 1335, 1045, 1555), (925, 1545, 1040, 1705), (1045, 1045, 1115, 1305),
         (385, 1268, 575, 1575), (635, 1230, 768, 1332), (98, 1655, 900, 1706),
         (1040, 1355, 1130, 1706), (575, 1465, 770, 1660)]
b5, g5, r5 = fin5[..., 0].astype(np.int32), fin5[..., 1].astype(np.int32), fin5[..., 2].astype(np.int32)
m5 = np.zeros((H, W), bool)
w5 = ((r5 - b5) >= 12) & (r5 >= 50) & (r5 <= 170) & (g5 >= 45) & (g5 <= 150)
m5[992:1704, 98:1162] = w5[992:1704, 98:1162]
for xa, ya, xb, yb in EXCL5: m5[ya:yb, xa:xb] = False
n, lbl, st, _ = cv2.connectedComponentsWithStats(m5.astype(np.uint8), 8)
add_5 = np.where(np.isin(lbl, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 250]), 255, 0).astype(np.uint8)
add_5 = cv2.morphologyEx(add_5, cv2.MORPH_CLOSE, el(7))
print('ch05 comps after new excl:')
for i in range(1, n):
    if st[i, cv2.CC_STAT_AREA] >= 250:
        print(f'  area={st[i, cv2.CC_STAT_AREA]} bbox=({st[i,0]},{st[i,1]})-({st[i,0]+st[i,2]},{st[i,1]+st[i,3]})')

def tile(img, box, s, contours):
    x1, y1, x2, y2 = box
    vis = img.copy()
    for m, col in contours:
        cs = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]
        cv2.drawContours(vis, cs, -1, col, 2)
    c = vis[y1:y2, x1:x2]
    return cv2.resize(c, None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)

tA = tile(fin3, (700, 100, 1020, 360), 2.0, [(boy, (255, 0, 0)), (add_p1, (0, 200, 255))])
# input-gray side-by-side for the same region (to see the drawn highlight vs skin)
tAg = tile(cv2.cvtColor(gray3, cv2.COLOR_GRAY2BGR), (700, 100, 1020, 360), 2.0, [])
tB = tile(fin3, (280, 1150, 500, 1330), 2.0, [(her, (0, 0, 128)), (add_p3, (0, 200, 255))])
tC = tile(fin5, (560, 1060, 900, 1360), 1.55, [(h5, (255, 0, 0)), (add_5, (0, 200, 255))])
tD = tile(fin5, (740, 1090, 990, 1500), 1.2, [(h5, (255, 0, 0)), (add_5, (0, 200, 255))])
tiles = [tA, tAg, tB, tC, tD]
wmax = max(t.shape[1] for t in tiles)
tiles = [np.pad(t, ((0, 8), (0, wmax - t.shape[1]), (0, 0)), constant_values=60) for t in tiles]
out = np.vstack(tiles)
cv2.imwrite('jobs/gapfix_zoom.png', out)
print('zoom -> jobs/gapfix_zoom.png', out.shape)
print('add px: p1=%d p3=%d ch05=%d' % (int((add_p1 > 0).sum()), int((add_p3 > 0).sum()), int((add_5 > 0).sum())))
