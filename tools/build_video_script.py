# -*- coding: utf-8 -*-
"""组装视频脚本：分镜 bbox + 台词坐标 → 每分镜台词表。

kumiko 重取 bbox（存 jobs/panels_bbox.json）→ 解析 ocr_texts 台词块（text + coords
中心点）→ 中心点落进哪个 panel bbox 即归属 → jobs/video_script.json。

用法: venv/Scripts/python -I tools/build_video_script.py
"""
import json
import pathlib
import re
import sys

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "vendor" / "kumiko"))

from kumikolib import Kumiko  # noqa: E402

from filter_bubbles import box_of, is_bubble  # noqa: E402

SRC = ROOT / "output" / "final_v1_animegan"
OCR = ROOT / "output" / "ocr_texts"
BBOX = ROOT / "jobs" / "panels_bbox.json"
OUT = ROOT / "jobs" / "video_script.json"


def collect_bbox():
    k = Kumiko({"rtl": True})
    bbox = {}
    for src in sorted(SRC.glob("*.png")):
        k.page_list = []
        k.parse_images([str(src)])
        infos = k.get_infos()
        panels = [[int(v) for v in p[:4]] for p in infos[0]["panels"]] if infos else []
        bbox[src.stem] = panels
    BBOX.write_text(json.dumps(bbox, ensure_ascii=False), encoding="utf-8")
    return bbox


def parse_ocr(path):
    """解析 *_translations.txt → [(text, [(x,y) 顶点...]), ...]"""
    blocks = []
    cur_text, cur_pts = None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("text:"):
            cur_text = line[5:].strip()
        elif line.startswith("coords:"):
            # coords 行是 np.int32(1079) 形式，只取括号内数值（否则 "32" 会被提走）
            nums = [int(v) for v in
                    re.findall(r"np\.int32\((-?\d+)\)", line)]
            pts = list(zip(nums[0::2], nums[1::2]))
            if pts:
                cur_pts.extend(pts)
        elif line == "" and cur_text is not None:
            blocks.append((cur_text, cur_pts))
            cur_text, cur_pts = None, []
    if cur_text is not None:
        blocks.append((cur_text, cur_pts))
    return blocks


def main():
    import cv2

    bbox = collect_bbox()
    n_panels = sum(len(v) for v in bbox.values())
    script = []
    assigned = 0
    unassigned = []
    n_filtered = 0
    for ocr in sorted(OCR.glob("*_translations.txt")):
        page = ocr.stem.replace("_translations", "")
        panels = bbox.get(page, [])
        entry = {"page": page, "panels": []}
        panel_lines = [[] for _ in panels]
        gray = cv2.imread(str(ROOT / "input" / f"{page}.png"),
                          cv2.IMREAD_GRAYSCALE)
        for text, pts in parse_ocr(ocr):
            # 只保留对话框气泡里的台词（剔除衣服字/告示牌/标题）
            if gray is not None and pts and not is_bubble(gray, box_of(pts)):
                n_filtered += 1
                continue
            if not pts:
                unassigned.append((page, text))
                continue
            cx = float(np.mean([p[0] for p in pts]))
            cy = float(np.mean([p[1] for p in pts]))
            hit = None
            for i, (x, y, w, h) in enumerate(panels):
                if x <= cx <= x + w and y <= cy <= y + h:
                    hit = i
                    break
            if hit is None:
                unassigned.append((page, text))
            else:
                panel_lines[hit].append(text)
                assigned += 1
        entry["panels"] = [
            {"idx": i, "bbox": panels[i], "lines": panel_lines[i]}
            for i in range(len(panels))
        ]
        script.append(entry)
    OUT.write_text(json.dumps(script, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    n_lines = sum(len(p["lines"]) for e in script for p in e["panels"])
    print(f"分镜 {n_panels} 个 | 气泡外剔除 {n_filtered} 块 | 台词块 {assigned + len(unassigned)}：归属 {assigned}，落框外 {len(unassigned)}")
    if unassigned:
        print("未归属示例:", unassigned[:3])
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
