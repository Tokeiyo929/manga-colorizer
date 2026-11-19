# diagnostic: draw suspect clusters + existing mask contours + candidate additions
import cv2, numpy as np

H, W = 1826, 1284
ELL = cv2.MORPH_ELLIPSE
def el(k): return cv2.getStructuringElement(ELL, (k, k))

fin3 = cv2.imread('output/final_mlc_full/ch03_p002.png')
fin5 = cv2.imread('output/final_mlc_full/ch05_p002.png')
boy = cv2.imread('jobs/ch03_p002_masks/hair_boy_p1.png', 0)
her = cv2.imread('jobs/ch03_p002_masks/hair_heroine_p2p3.png', 0)
h5 = cv2.imread('jobs/ch05_p002_masks/hair.png', 0)

def comps(mask, min_area):
    n, lbl, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    out = []
    for i in range(1, n):
        a = st[i, cv2.CC_STAT_AREA]
        if a < min_area: continue
        out.append((i, int(a), [int(v) for v in st[i, :4]]))
    return out, lbl

# ---- candidate additions ----
# ch03 p1: warm cream on head top
p1 = np.zeros((H, W), bool)
x1, y1, x2, y2 = 540, 108, 1020, 330
b, g, r = fin3[..., 0].astype(np.int32), fin3[..., 1].astype(np.int32), fin3[..., 2].astype(np.int32)
warm = ((r - b) >= 20) & (r >= 205) & (g >= 180)
p1[y1:y2, x1:x2] = warm[y1:y2, x1:x2]
p1c, p1l = comps(p1, 150)
add_p1 = np.isin(p1l, [i for i, a, bb in p1c]).astype(np.uint8) * 255
add_p1 = cv2.morphologyEx(add_p1, cv2.MORPH_CLOSE, el(7))

# ch03 p3: cream block on left figure head top
p3 = np.zeros((H, W), bool)
x1, y1, x2, y2 = 295, 1172, 470, 1300
warm3 = ((r - b) >= 15) & (r >= 195)
p3[y1:y2, x1:x2] = warm3[y1:y2, x1:x2]
p3c, p3l = comps(p3, 150)
add_p3 = np.isin(p3l, [i for i, a, bb in p3c]).astype(np.uint8) * 255
add_p3 = cv2.morphologyEx(add_p3, cv2.MORPH_CLOSE, el(7))

# ch05 bottom panel: warm-brown hair
EXCL5 = [(900, 1335, 1045, 1555), (925, 1545, 1040, 1705), (1045, 1045, 1115, 1305),
         (385, 1268, 575, 1575), (635, 1230, 768, 1332), (98, 1655, 900, 1706),
         (1040, 1355, 1130, 1706)]
b5, g5, r5 = fin5[..., 0].astype(np.int32), fin5[..., 1].astype(np.int32), fin5[..., 2].astype(np.int32)
w5 = ((r5 - b5) >= 12) & (r5 >= 50) & (r5 <= 170) & (g5 >= 45) & (g5 <= 150)
m5 = np.zeros((H, W), bool); m5[992:1704, 98:1162] = w5[992:1704, 98:1162]
for xa, ya, xb, yb in EXCL5: m5[ya:yb, xa:xb] = False
m5c, m5l = comps(m5, 250)
add_5 = np.isin(m5l, [i for i, a, bb in m5c]).astype(np.uint8) * 255
add_5 = cv2.morphologyEx(add_5, cv2.MORPH_CLOSE, el(7))

def draw(img, crops):
    vis = img.copy()
    cv2.drawContours(vis, cv2.findContours(boy, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (255, 0, 0), 2)
    cv2.drawContours(vis, cv2.findContours(her, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (0, 0, 128), 2)
    cv2.drawContours(vis, cv2.findContours(h5, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (255, 0, 0), 2)
    cv2.drawContours(vis, cv2.findContours(add_p1, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (0, 200, 255), 2)
    cv2.drawContours(vis, cv2.findContours(add_p3, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (0, 200, 255), 2)
    cv2.drawContours(vis, cv2.findContours(add_5, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (0, 200, 255), 2)
    tiles = []
    for (cx1, cy1, cx2, cy2, s) in crops:
        c = vis[cy1:cy2, cx1:cx2]
        tiles.append(cv2.resize(c, None, fx=s, fy=s, interpolation=cv2.INTER_AREA))
    wmax = max(t.shape[1] for t in tiles)
    tiles = [np.pad(t, ((0, 10), (0, wmax - t.shape[1]), (0, 0)), constant_values=60) for t in tiles]
    out = np.vstack(tiles)
    cv2.imwrite('jobs/gapfix_diag.png', out)
    print('diag -> jobs/gapfix_diag.png', out.shape)

draw(fin3, [(500, 100, 1170, 520, 0.85), (98, 1170, 960, 1520, 0.85)])
draw5 = cv2.imread('jobs/gapfix_diag.png')
vis5 = fin5.copy()
cv2.drawContours(vis5, cv2.findContours(h5, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (255, 0, 0), 2)
cv2.drawContours(vis5, cv2.findContours(add_5, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (0, 200, 255), 2)
for xa, ya, xb, yb in EXCL5: cv2.rectangle(vis5, (xa, ya), (xb, yb), (0, 0, 255), 2)
c5 = cv2.resize(vis5[992:1704, 98:1162], None, fx=0.62, fy=0.62, interpolation=cv2.INTER_AREA)
comb = np.vstack([draw5, np.pad(c5, ((10, 0), (0, draw5.shape[1] - c5.shape[1]), (0, 0)), constant_values=60)])
cv2.imwrite('jobs/gapfix_diag.png', comb)
print('combined -> jobs/gapfix_diag.png', comb.shape)

print('p1 comps:', sorted(((a, bb) for i, a, bb in p1c), reverse=True))
print('p3 comps:', sorted(((a, bb) for i, a, bb in p3c), reverse=True))
print('ch05 comps:')
for a, bb in sorted(((a, bb) for i, a, bb in m5c), reverse=True):
    print(f'  area={a:6d} bbox={tuple(bb)}')
print('add px: p1=%d p3=%d ch05=%d' % (int((add_p1 > 0).sum()), int((add_p3 > 0).sum()), int((add_5 > 0).sum())))
