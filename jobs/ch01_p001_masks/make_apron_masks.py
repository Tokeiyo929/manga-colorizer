import cv2, numpy as np

gray = cv2.imread(r"D:\GitHub\manga-colorizer\input\ch01_p001.png", cv2.IMREAD_GRAYSCALE)
col = cv2.imread(r"D:\GitHub\manga-colorizer\output\final_mlc_full\ch01_p001.png")
lab = cv2.cvtColor(col, cv2.COLOR_BGR2Lab)
H, W = gray.shape

poly = np.array([[536,756],[748,756],[748,802],[819,802],[819,924],[502,924],[502,808]], np.int32)
polygon = np.zeros((H, W), np.uint8); cv2.fillPoly(polygon, [poly], 1)
cand = ((gray >= 135) & (polygon > 0)).astype(np.uint8)

band_dark_raw = ((gray >= 140) & (gray <= 181) & (polygon > 0)).astype(np.uint8)
blob = cv2.morphologyEx(band_dark_raw, cv2.MORPH_OPEN,
                        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
n, labc, stc, _ = cv2.connectedComponentsWithStats(blob, connectivity=8)
big = [i for i in range(1, n) if stc[i, cv2.CC_STAT_AREA] >= 800]
blob = np.isin(labc, big).astype(np.uint8)
ys_step = np.full(W, -1.0)
for x in range(W):
    cy = np.where(blob[:, x] > 0)[0]
    if len(cy): ys_step[x] = cy.min() - 6.0
xs_v = np.where(ys_step > 0)[0]
ys_step = np.clip(np.interp(np.arange(W), xs_v, ys_step[xs_v]), 838, 882)
print("y_step @520,570,620,670,700,730,780:", [int(ys_step[x]) for x in (520, 570, 620, 670, 700, 730, 780)])

# zones: lit dy<-14 T=213.5 | straddle -14<=dy<=+22 T=205 | band dy>+22 T=181.5
yy = np.arange(H)[:, None].astype(np.float32)
dy = yy - ys_step[None, :]
T = np.where(dy > 22, 181.5, np.where(dy < -14, 213.5, 205.0)).astype(np.float32)
g32 = gray.astype(np.float32)
zone = np.where(dy > 22, 2, np.where(dy < -14, 0, 1))  # 0 lit 1 straddle 2 band
zn, zc = np.unique(zone[cand > 0], return_counts=True)
print("zone px (lit/straddle/band):", dict(zip(zn.tolist(), zc.tolist())))

dark = ((cand > 0) & (g32 <= T)).astype(np.uint8) * 255
light = ((cand > 0) & (g32 > T)).astype(np.uint8) * 255

# band-ground flip audit: gray 182-205 in straddle zone that now goes dark
flips = int((((dark > 0) & (zone == 1) & (g32 >= 182) & (g32 <= 205))).sum())
print("straddle-zone px with gray 182-205 now dark (ground-fringe risk):", flips)

excl = {"face": (430,275,725,585), "neck_chest": (520,580,760,757),
        "board_body": (518,923,820,1112), "corner_BL": (496,904,519,924),
        "clip_L": (561,906,588,923), "clip_R": (730,906,757,923), "corner_BR": (795,884,820,923)}
emap = np.zeros((H, W), np.uint8)
for x1, y1, x2, y2 in excl.values():
    emap[y1:y2, x1:x2] = 1
    dark[y1:y2, x1:x2] = 0
    light[y1:y2, x1:x2] = 0

def post(mask, name, min_area=150):
    m = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    out = np.zeros_like(m); kept = dropped = 0
    for i in range(1, n2):
        a = st2[i, cv2.CC_STAT_AREA]
        x, y, w, h = st2[i, 0], st2[i, 1], st2[i, 2], st2[i, 3]
        comp = lab2 == i
        ov = float(emap[comp].mean())
        reason = None
        if a < min_area or a > 50000: reason = f"size{a}"
        elif ov > 0.20: reason = f"overlap{ov:.2f}"
        if y < 920 and y + h > 740 and (reason or a >= 150):
            print(f"  {name} comp y={y}-{y+h} x={x}-{x+w} area={a} ov={ov:.2f} -> "
                  f"{'DROP ' + reason if reason else 'keep'}")
        if reason: dropped += 1; continue
        out[comp] = 255; kept += 1
    return out, kept, dropped

print("component audit (bbox intersecting y740-920):")
dark, kd, dd = post(dark, "DARK", min_area=80)
light, kl, dl = post(light, "LIGHT")
cv2.imwrite(r"D:\Temp\cw\p001_apron_dark.png", dark)
cv2.imwrite(r"D:\Temp\cw\p001_apron_light.png", light)

bbox_area = (819-476)*(925-755)
dpx, lpx = int((dark>0).sum()), int((light>0).sum())
yyv = np.arange(H)[:, None]
print(f"\nDARK {dpx} px ({dpx/bbox_area*100:.1f}%), kept {kd} dropped {dd}; lit-zone(y<845) dark px: {int(((dark>0)&(yyv<845)).sum())}")
print(f"LIGHT {lpx} px ({lpx/bbox_area*100:.1f}%), kept {kl} dropped {dl}")
ys2, xs2 = np.where(dark > 0); print("dark extent x", xs2.min(), xs2.max(), "y", ys2.min(), ys2.max())
ys3, xs3 = np.where(light > 0); print("light extent x", xs3.min(), xs3.max(), "y", ys3.min(), ys3.max())
print("colored Lab DARK: L=%.1f a=%.1f b=%.1f" % tuple(lab[dark>0].mean(axis=0)))
print("colored Lab LIGHT: L=%.1f a=%.1f b=%.1f" % tuple(lab[light>0].mean(axis=0)))
for x, y in [(617,795),(715,825),(635,870),(600,880),(700,850),(700,854),(640,880)]:
    print(f"  probe ({x},{y}): gray={int(gray[y,x])} dark={int(dark[y,x])} light={int(light[y,x])}")

g3 = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
for base, tag in ((g3, "gray"), (col, "col")):
    vis = base.copy()
    c1, _ = cv2.findContours(dark, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(vis, c1, -1, (0, 0, 255), 1)
    c2, _ = cv2.findContours(light, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(vis, c2, -1, (0, 255, 255), 1)
    top = cv2.resize(vis[700:960, 440:880], None, fx=1.9, fy=1.9, interpolation=cv2.INTER_LINEAR)
    cv2.imwrite(rf"D:\Temp\cw\ov7_{tag}_top.png", top)
    crop = cv2.resize(vis[620:1180, 400:900], None, fx=1.6, fy=1.6, interpolation=cv2.INTER_LINEAR)
    cv2.imwrite(rf"D:\Temp\cw\ov7_{tag}_zoom.png", crop)
cv2.imwrite(r"D:\Temp\cw\ov7_gray_full.png", cv2.resize(g3, None, fx=0.45, fy=0.45))
print("saved ov7 overlays")
