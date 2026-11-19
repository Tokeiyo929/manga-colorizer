# flood-connectivity discriminator: enclosed white islands inside black hair = drawn sheen -> mask;
# whites connected to bg/face/wall = background/skin -> exclude
import cv2, numpy as np

H, W = 1826, 1284
fin3 = cv2.imread('output/final_mlc_full/ch03_p002.png')
gray3 = cv2.imread('input/ch03_p002.png', cv2.IMREAD_GRAYSCALE)
her = cv2.imread('jobs/ch03_p002_masks/hair_heroine_p2p3.png', 0)

light = (gray3 >= 200).astype(np.uint8)
n, lbl = cv2.connectedComponentsWithStats(light, connectivity=4)[:2]
seeds = {'p1bg': (300, 1200), 'p1face': (450, 700), 'p3wall': (1250, 450), 'margin': (900, 100)}
seedlbl = {}
for k, (y, x) in seeds.items():
    seedlbl[k] = int(lbl[y, x])
    print(f'seed {k} at (x={x},y={y}) -> comp {seedlbl[k]} area={int((lbl == seedlbl[k]).sum())}')

def classify(box, gate_fn, min_area=60, tag=''):
    x1, y1, x2, y2 = box
    b, g, r = fin3[..., 0].astype(np.int32), fin3[..., 1].astype(np.int32), fin3[..., 2].astype(np.int32)
    w = gate_fn(r, g, b)
    m = np.zeros((H, W), bool); m[y1:y2, x1:x2] = w[y1:y2, x1:x2]
    nn, ll, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    out = []
    for i in range(1, nn):
        a = st[i, cv2.CC_STAT_AREA]
        if a < min_area: continue
        sel = ll == i
        fr = {k: float((lbl[sel] == v).mean()) for k, v in seedlbl.items()}
        other = 1.0 - sum(fr.values())
        x, y, ww, hh = [int(v) for v in st[i, :4]]
        print(f'{tag} area={a:5d} ({x},{y})+{ww}x{hh} bg={fr["p1bg"]:.2f} face={fr["p1face"]:.2f} '
              f'wall={fr["p3wall"]:.2f} margin={fr["margin"]:.2f} ENCLOSED={other:.2f}')
        out.append((a, (x, y, ww, hh), other, sel))
    return out

g1 = lambda r, g, b: ((r - b) >= 20) & (r >= 205) & (g >= 180)
print('== panel1:')
c1 = classify((540, 108, 1020, 330), g1, tag='  p1')
g3 = lambda r, g, b: ((r - b) >= 15) & (r >= 195)
print('== panel3:')
c3 = classify((295, 1172, 470, 1300), g3, tag='  p3')

# where exactly is the ENCLOSED part of the big p3 blob? split blob by flood label per pixel
big = [c for c in c3 if c[0] > 5000]
if big:
    a, bb, other, sel = big[0]
    ys, xs = np.where(sel)
    for xlo, xhi in [(313, 360), (360, 400), (400, 440), (440, 471)]:
        s = sel & (np.arange(W)[None, :] >= xlo) & (np.arange(W)[None, :] < xhi)
        if s.sum() < 50: continue
        fr = {k: float((lbl[s] == v).mean()) for k, v in seedlbl.items()}
        print(f'  p3 blob x{xlo}-{xhi}: px={int(s.sum())} wall={fr["p3wall"]:.2f} ENCLOSED={1 - sum(fr.values()):.2f} '
              f'medGray={int(np.median(gray3[s]))}')
