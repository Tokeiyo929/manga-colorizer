# FINAL v2: ch05 additions with original-gray comp filter (drops skin-shadow/bg comps)
import cv2, numpy as np

H, W = 1826, 1284
ELL = cv2.MORPH_ELLIPSE
def el(k): return cv2.getStructuringElement(ELL, (k, k))

fin5 = cv2.imread('output/final_mlc_full/ch05_p002.png')
gray5 = cv2.imread('input/ch05_p002.png', cv2.IMREAD_GRAYSCALE)
h5 = cv2.imread('jobs/ch05_p002_masks/hair.png', 0)
assert int((h5 > 0).sum()) == 42205, 'hair.png must be the restored original'

EXCL5 = [(900, 1335, 1045, 1555), (925, 1545, 1040, 1705), (1045, 1045, 1115, 1305),
         (385, 1268, 575, 1575), (635, 1230, 768, 1332), (98, 1655, 900, 1706),
         (1040, 1355, 1130, 1706), (575, 1465, 770, 1660), (628, 1108, 800, 1240)]
b5, g5, r5 = fin5[..., 0].astype(np.int32), fin5[..., 1].astype(np.int32), fin5[..., 2].astype(np.int32)
w5 = ((r5 - b5) >= 12) & (r5 >= 50) & (r5 <= 170) & (g5 >= 45) & (g5 <= 150)
m5 = np.zeros((H, W), bool); m5[992:1704, 98:1162] = w5[992:1704, 98:1162]
for xa, ya, xb, yb in EXCL5: m5[ya:yb, xa:xb] = False
n, lbl, st, _ = cv2.connectedComponentsWithStats(m5.astype(np.uint8), 8)
keep, drop = [], []
print('[ch05 additions v2] (comp kept only if medGrayOrig<=190, i.e. on original hair):')
for i in range(1, n):
    a = st[i, cv2.CC_STAT_AREA]
    if a < 250: continue
    x, y, w, h = [int(v) for v in st[i, :4]]
    sel = lbl == i
    mg = int(np.median(gray5[sel]))
    mr = [int(np.median(fin5[..., c][sel])) for c in (2, 1, 0)]
    tag = 'KEEP' if mg <= 190 else 'DROP(orig-light=skin/bg)'
    (keep if mg <= 190 else drop).append(i)
    print(f'  {tag} area={a:5d} ({x},{y})-({x + w},{y + h}) medGrayOrig={mg} medRGB={mr}')
add_5 = np.where(np.isin(lbl, keep), 255, 0).astype(np.uint8)
add_5 = cv2.morphologyEx(add_5, cv2.MORPH_CLOSE, el(7))
print('add_5 px:', int((add_5 > 0).sum()), '| on original-hair(gray<=190):',
      round(float((gray5[add_5 > 0] <= 190).mean()), 3))

h52 = cv2.bitwise_or(h5, add_5)
cv2.imwrite('jobs/ch05_p002_masks/hair.png', h52)
print(f'hair.png: {int((h5 > 0).sum())} -> {int((h52 > 0).sum())} px (+{int((h52 > 0).sum()) - int((h5 > 0).sum())})')

for tag, box in [('eyes', (628, 1108, 800, 1240)), ('mouth', (635, 1230, 768, 1332)),
                 ('shoulders', (575, 1465, 770, 1660)), ('bottle', (385, 1268, 575, 1575)),
                 ('can', (900, 1335, 1045, 1555)), ('strawberry', (925, 1545, 1040, 1705)),
                 ('bubble', (1045, 1045, 1115, 1305)), ('hand', (1040, 1355, 1130, 1706))]:
    x1, y1, x2, y2 = box
    print(f'  safety {tag}: {int((add_5[y1:y2, x1:x2] > 0).sum())}')

def cover(img, rgb, tol, region, mask, tag, min_area=80):
    x1, y1, x2, y2 = region
    d = np.abs(img.astype(np.int32) - np.array(rgb[::-1], np.int32)).sum(2)
    m = (d <= tol)
    mm = np.zeros_like(m); mm[y1:y2, x1:x2] = m[y1:y2, x1:x2]
    nn, ll, s2, _ = cv2.connectedComponentsWithStats(mm.astype(np.uint8), 8)
    tot = in_ = 0
    print(tag)
    for i in range(1, nn):
        a = s2[i, cv2.CC_STAT_AREA]
        if a < min_area: continue
        sel = ll == i
        bb = (int(s2[i, 0]), int(s2[i, 1]), int(s2[i, 0] + s2[i, 2]), int(s2[i, 1] + s2[i, 3]))
        ov = float((mask[sel] > 0).mean())
        print(f'  cluster area={a:5d} bbox={bb} -> inMask={ov:.2f}')

raw5 = cv2.imread('output/mlc_1024_full/ch05_p002.png')
cover(raw5, (0x62, 0x58, 0x4F), 40, (98, 990, 1164, 1706), h52, 'ch05 RAW #62584F:')

col = cv2.imread('output/mlc_1024_descreen/ch05_p002.png')
vis = col.copy()
cv2.drawContours(vis, cv2.findContours(h52, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], -1, (0, 0, 255), 2)
parts = [cv2.resize(vis, None, fx=0.30, fy=0.30, interpolation=cv2.INTER_AREA)]
for (x1, y1, x2, y2, fx) in [(530, 620, 740, 900, 1.6), (530, 960, 1150, 1740, 0.95)]:
    parts.append(cv2.resize(vis[y1:y2, x1:x2], None, fx=fx, fy=fx, interpolation=cv2.INTER_LINEAR))
wmax = max(p.shape[1] for p in parts)
parts = [np.pad(p, ((0, 12), (0, wmax - p.shape[1]), (0, 0)), constant_values=40) for p in parts]
comp = np.vstack(parts)
cv2.imwrite('jobs/ch05_p002_masks/overlay_check.png', comp)
print('overlay_check.png refreshed', comp.shape)
