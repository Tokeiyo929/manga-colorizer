# -*- coding: utf-8 -*-
"""上色后处理（移植自 ColorComic core/postprocessor.py，MIT）：
- chroma-aware L：线稿像素用原稿亮度，平坦区混入少量上色 L（防饱和区变暗）
- 肤色校正：把过红/过黄的皮肤色度旋到 CIELAB 42° 合理肤色带
用法:
  venv/Scripts/python -I tools/l_preserve.py <colored> <orig_bw> [out]
"""
import pathlib
import sys

import cv2
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def chroma_aware_l(lab, gray_f, alpha=0.15):
    gray32 = gray_f.astype(np.float32)
    sobelx = cv2.Sobel(gray32, cv2.CV_32F, 1, 0, ksize=3)
    sobely = cv2.Sobel(gray32, cv2.CV_32F, 0, 1, ksize=3)
    edge = cv2.magnitude(sobelx, sobely)
    edge = cv2.GaussianBlur(edge, (5, 5), 0)
    edge = np.clip(edge / (float(edge.max()) or 1.0), 0.0, 1.0)
    ink = (255.0 - gray_f) * (0.6 / 255.0)
    line_w = np.clip(np.maximum(edge, ink), 0.0, 1.0)
    L_blend = gray_f * (1.0 - alpha) + lab[..., 0] * alpha
    lab[..., 0] = np.clip(gray_f * line_w + L_blend * (1.0 - line_w), 0, 255)


def correct_skin_tones(lab, target_hue_deg=42.0, strength=0.55):
    L = lab[..., 0]
    a_f = lab[..., 1] - 128.0
    b_f = lab[..., 2] - 128.0
    chroma = cv2.magnitude(a_f, b_f)
    hue = np.degrees(np.arctan2(b_f, a_f))
    skin_like = ((chroma > 8.0) & (chroma < 45.0)
                 & (hue > -8.0) & (hue < 34.0)
                 & (L > 100.0) & (L < 238.0))
    if not skin_like.any():
        return
    rot = np.zeros_like(hue)
    rot[skin_like] = np.clip((target_hue_deg - hue[skin_like]) * strength, -14.0, 14.0)
    rad = np.radians(rot)
    a_new = a_f * np.cos(rad) - b_f * np.sin(rad)
    b_new = a_f * np.sin(rad) + b_f * np.cos(rad)
    lab[..., 1] = 128.0 + a_new
    lab[..., 2] = 128.0 + b_new


def main():
    colored_p, orig_p = sys.argv[1], sys.argv[2]
    out_p = (sys.argv[3] if len(sys.argv) > 3 else
             str(pathlib.Path(colored_p).with_name(pathlib.Path(colored_p).stem + "_L.png")))
    colored = cv2.imread(colored_p)
    orig = cv2.imread(orig_p, cv2.IMREAD_GRAYSCALE)
    h, w = colored.shape[:2]
    gray = (cv2.resize(orig, (w, h), interpolation=cv2.INTER_LANCZOS4)
            if orig.shape[:2] != (h, w) else orig).astype(np.float64)

    lab = cv2.cvtColor(colored, cv2.COLOR_BGR2LAB).astype(np.float64)
    chroma_aware_l(lab, gray)
    correct_skin_tones(lab)
    out = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    cv2.imwrite(out_p, out)
    print(f"-> {out_p}")


if __name__ == "__main__":
    main()
