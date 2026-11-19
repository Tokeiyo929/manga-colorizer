# ring-density discriminator probe: hair-highlight wedges sit INSIDE dark hair mass
import cv2, numpy as np

H, W = 1826, 1284
fin3 = cv2.imread('output/final_mlc_full/ch03_p002.png')
gray3 = cv2.imread('input/ch03_p002.png', cv2.IMREAD_GRAYSCALE)
boy = cv2.imread('jobs/ch03_p002_masks/hair_boy_p1.png', 0)
her = cv2.imread('jobs/ch03_p002_masks/hair_heroine_p2p3.png', 0)

dark = (gray3 <= 110).astype(np.float32)
def ringstat(mask, tag):
    ring = (cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))) > 0) & ~(mask > 0)
    d31 = float(dark[ring].mean())
    ring11 = (cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0) & ~(mask > 0)
    d11 = float(dark[ring11].mean())
    mg = int(np.median(gray3[mask > 0]))
    print(f'{tag}: medGrayOrig={mg} ringDark11={d11:.2f} ringDark31={d31:.2f}')

def comp_mask(box, gate_fn, min_area=60):
    x1, y1, x2, y2 = box
    b, g, r = fin3[..., 0].astype(np.int32), fin3[..., 1].astype(np.int32), fin3[..., 2].astype(np.int32)
    w = gate_fn(r, g, b)
    m = np.zeros((H, W), bool); m[y1:y2, x1:x2] = w[y1:y2, x1:x2]
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    out = np.zeros((H, W), np.uint8)
    res = []
    for i in range(1, n):
        a = st[i, cv2.CC_STAT_AREA]
        if a < min_area: continue
        mm = (lbl == i).astype(np.uint8)
        res.append((int(a), [int(v) for v in st[i, :4]], mm))
    return res

g1 = lambda r, g, b: ((r - b) >= 20) & (r >= 205) & (g >= 180)
print('== panel1 candidates (warm cream, ungated):')
for a, bb, mm in sorted(comp_mask((540, 108, 1020, 330), g1), reverse=True):
    x, y, w, h = bb
    ringstat(mm, f'  p1 area={a} ({x},{y})+{w}x{h}')

g3 = lambda r, g, b: ((r - b) >= 15) & (r >= 195)
print('== panel3 candidates:')
for a, bb, mm in sorted(comp_mask((295, 1172, 470, 1300), g3), reverse=True):
    x, y, w, h = bb
    ringstat(mm, f'  p3 area={a} ({x},{y})+{w}x{h}')

# also: reference stats — a known on-hair highlight (khaki bit already in boy mask) vs known skin
ref_hair = ((boy > 0) & (gray3 <= 200)).astype(np.uint8)
ref_hair = cv2.morphologyEx(ref_hair, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
n, lbl, st, _ = cv2.connectedComponentsWithStats(ref_hair, 8)
big = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
ringstat((lbl == big).astype(np.uint8), '  REF on-hair khaki (in boy mask):')
ref_skin = np.zeros((H, W), np.uint8); ref_skin[300:420, 700:820] = 1  # cheek area (skin)
ringstat(ref_skin, '  REF cheek skin (700-820,300-420):')
ref_wall = np.zeros((H, W), np.uint8); ref_wall[1220:1300, 480:560] = 1  # panel3 wall right of head
ringstat(ref_wall, '  REF p3 wall (480-560,1220-1300):')

# distance of each p3 candidate to existing heroine mask (head part should be adjacent)
print('== p3 distance-to-her-mask:')
dt = cv2.distanceTransform((her == 0).astype(np.uint8), cv2.DIST_L2, 3)
for a, bb, mm in sorted(comp_mask((295, 1172, 470, 1300), g3), reverse=True):
    sel = mm > 0
    print(f'  area={a} bbox={tuple(bb)} medDistToHerMask={np.median(dt[sel]):.1f} p75={np.percentile(dt[sel], 75):.1f}')
