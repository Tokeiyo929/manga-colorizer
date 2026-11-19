# decisive: (1) p1 comps vs bubble/interior light comps + directional dark contact
# (2) p3 crown-top-edge profile: which side of the hair silhouette is each candidate on
import cv2, numpy as np

H, W = 1826, 1284
fin3 = cv2.imread('output/final_mlc_full/ch03_p002.png')
gray3 = cv2.imread('input/ch03_p002.png', cv2.IMREAD_GRAYSCALE)

light = (gray3 >= 200).astype(np.uint8)
n, lbl = cv2.connectedComponentsWithStats(light, connectivity=4)[:2]
print('top-8 light comps in panel1 top-right / panel3 areas:')
for i in range(1, n):
    x, y, w, h, a = [int(v) for v in st] if False else (0, 0, 0, 0, 0)
# list big light comps manually
stats = []
for i in range(1, n):
    a = int((lbl == i).sum())
    if a > 3000:
        ys, xs = np.where(lbl == i)
        stats.append((a, i, int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())))
stats.sort(reverse=True)
for a, i, x1, y1, x2, y2 in stats[:12]:
    print(f'  lightcomp {i}: area={a} bbox=({x1},{y1})-({x2},{y2})')

def compsig(box, gate_fn, min_area=60, tag=''):
    x1, y1, x2, y2 = box
    b, g, r = fin3[..., 0].astype(np.int32), fin3[..., 1].astype(np.int32), fin3[..., 2].astype(np.int32)
    w = gate_fn(r, g, b)
    m = np.zeros((H, W), bool); m[y1:y2, x1:x2] = w[y1:y2, x1:x2]
    nn, ll, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    for i in range(1, nn):
        a = st[i, cv2.CC_STAT_AREA]
        if a < min_area: continue
        x, y, ww, hh = [int(v) for v in st[i, :4]]
        sel = ll == i
        # flood membership
        vals, cnts = np.unique(lbl[sel], return_counts=True)
        top = [(int(v), int(c)) for v, c in sorted(zip(vals, cnts), key=lambda t: -t[1])[:3]]
        # directional dark contact (5px bands just outside bbox)
        ya = max(0, y - 5); yb = min(H, y + hh + 5)
        xa = max(0, x - 5); xb = min(W, x + ww + 5)
        band_top = float((gray3[ya:y, x:x + ww] <= 110).mean()) if y > 0 else 0
        band_bot = float((gray3[y + hh:yb, x:x + ww] <= 110).mean())
        band_lft = float((gray3[y:y + hh, xa:x] <= 110).mean()) if x > 0 else 0
        band_rgt = float((gray3[y:y + hh, x + ww:xb] <= 110).mean())
        medg = int(np.median(gray3[sel]))
        print(f'{tag} area={a:5d} ({x},{y})+{ww}x{hh} medGray={medg} flood={top} '
              f'dark T={band_top:.2f} B={band_bot:.2f} L={band_lft:.2f} R={band_rgt:.2f}')

g1 = lambda r, g, b: ((r - b) >= 20) & (r >= 205) & (g >= 180)
print('== panel1 comps (flood + directional dark):')
compsig((540, 108, 1020, 330), g1, tag='  p1')

# p3: crown-top-edge = topmost dark run (len>=5) per column below panel border
print('== p3 crown edge profile (topmost dark y per column):')
edge = {}
for x in range(300, 478):
    col = gray3[1180:1450, x]
    dark = col <= 110
    run = 0; edge_y = None
    for i, d in enumerate(dark):
        run = run + 1 if d else 0
        if run >= 5:
            edge_y = 1180 + i - 4
            break
    edge[x] = edge_y
xs = sorted(e for e in edge.values() if e)
import statistics
print(f'  edge y percentiles p10/p50/p90: {np.percentile(xs,10):.0f}/{np.percentile(xs,50):.0f}/{np.percentile(xs,90):.0f}')
prof = [(x, edge[x]) for x in range(300, 478, 12)]
print('  profile:', prof)

g3 = lambda r, g, b: ((r - b) >= 15) & (r >= 195)
print('== p3 comps vs crown edge (comp bottom vs edge y):')
compsig((295, 1172, 470, 1300), g3, tag='  p3')
# explicit: for each p3 comp, edge y at its x-center
for (cx, cy, cw, ch) in [(313, 1180, 157, 102), (335, 1212, 37, 54)]:
    cxs = range(cx, min(cx + cw, 478))
    es = [edge[x] for x in cxs if edge[x] is not None]
    print(f'  comp ({cx},{cy})+{cw}x{ch}: crown edge y med={np.median(es) if es else None} '
          f'min={min(es) if es else None} max={max(es) if es else None}')
