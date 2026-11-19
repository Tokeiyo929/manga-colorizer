# gap analysis: gated hair pixels that did NOT make it into the final masks
import cv2, numpy as np, os

ROOT = r"D:\GitHub\manga-colorizer"
H, W = 1826, 1284

def rectm(x1, y1, x2, y2):
    m = np.zeros((H, W), bool); m[y1:y2, x1:x2] = True; return m

def gaps(tag, poly, gate, mask, df=None):
    miss = poly & gate & ~(mask > 0)
    n = int(miss.sum())
    print(f"{tag}: gate px in poly not in mask = {n}")
    if n == 0: return
    mm = miss.astype(np.uint8)
    n2, lc, st, _ = cv2.connectedComponentsWithStats(mm, connectivity=8)
    comps = sorted(((st[i, cv2.CC_STAT_AREA], st[i, 0], st[i, 1], st[i, 2], st[i, 3]) for i in range(1, n2)), reverse=True)[:8]
    for a, x, y, w, h in comps:
        d = f" df={df[y:y+h, x:x+w].mean():.2f}" if df is not None else ""
        print(f"   miss comp area={a} bbox=({x},{y})+{w}x{h}{d}")

for page, pin, pout, mdir in [
    ("ch03", "input/ch03_p002.png", "output/mlc_1024_descreen/ch03_p002.png", "jobs/ch03_p002_masks"),
    ("ch04", "input/ch04_p003.png", "output/mlc_1024_ds75/ch04_p003.png", "jobs/ch04_p003_masks")]:
    g = cv2.imread(os.path.join(ROOT, pin), cv2.IMREAD_GRAYSCALE)
    col = cv2.imread(os.path.join(ROOT, pout))
    lab = cv2.cvtColor(col, cv2.COLOR_BGR2LAB).astype(np.float64)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    hair = cv2.imread(os.path.join(ROOT, mdir, "hair.png"), cv2.IMREAD_GRAYSCALE)
    df = cv2.boxFilter((g < 80).astype(np.float32), -1, (31, 31))
    khaki = (L >= 120) & (L <= 245) & ((b - a) >= 14) & (b >= 140) & (a <= 141)
    warmL = (L >= 170) & (L <= 238) & (a >= 132) & (a <= 143) & (b >= 136) & (b <= 155)
    if page == "ch03":
        gaps("ch03P1 boy khaki left", rectm(495, 122, 660, 540), khaki, hair)
        gaps("ch03P1 boy khaki top-center", rectm(660, 122, 1002, 300), khaki, hair)
        gaps("ch03P2 dark hair", rectm(540, 768, 1000, 1136), (L < 120) & (a >= 122) & (a <= 133) & (b >= 118) & (b <= 134), hair)
        gaps("ch03P3 silver", rectm(293, 1192, 480, 1698), (L >= 120) & (L <= 238) & (a >= 120) & (a <= 136) & (b >= 116) & (b <= 136), hair)
        # what is the light-warm population inside boy head poly (skin check)
        wl = rectm(495, 122, 1002, 540) & warmL & ~(hair > 0)
        print(f"ch03P1 warm-light not in mask: {int(wl.sum())} px (skin expected)")
    else:
        gaps("ch04P1 copper mid", rectm(540, 122, 1176, 672), (L >= 120) & (L <= 170) & (a >= 134) & (a <= 141) & (b >= 116) & (b <= 152), hair)
        gaps("ch04P1 warm-light (copper sheen?)", rectm(540, 122, 1176, 672), warmL, hair, df)
        gaps("ch04P1 khaki", rectm(540, 122, 1176, 672), khaki, hair)
        gaps("ch04P3 boy khaki", rectm(293, 1440, 488, 1680), khaki, hair)
        gaps("ch04P3 boy dark", rectm(293, 1440, 488, 1680), (L < 120) & (a >= 122) & (a <= 142) & (b >= 116) & (b <= 140), hair)
