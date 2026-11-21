# -*- coding: utf-8 -*-
"""按日漫阅读顺序（右→左）重排 video_script.json 的格内台词。

排序权威 = manga-image-translator 的 sort_regions（vendor/mit-src，含分格检测
+ 行填充排序 + 格内 RTL 智能排序；旧管线跑 OCR 时用的旧版没有此步，存的是
检测枚举序，多气泡格里会左先右后）。不重新 OCR——只重排现有块，
保住 build_zh_script 的 difflib 译文对齐。

用法: /e/AIModels/train_venv/Scripts/python -I tools/reorder_script_rtl.py
产出: jobs/video_script_rtl.json + 控制台逐页顺序变化报告
"""
import difflib
import json
import pathlib
import re
import sys
from types import SimpleNamespace

import cv2
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
MIT = ROOT / "vendor" / "mit-src"

# mit 的 utils/__init__ 会拖全量依赖（einops/torch 翻译器链）。这里搭一个
# 迷你 shim 包，只复制 sort 链路真正需要的 4 件：sort.py / textblock.py /
# generic2.py / panel/（kumiko 分格），相对导入原样可用。
import shutil  # noqa: E402

SHIM = ROOT / "tools" / "_mit_sort_shim"
if not SHIM.exists():
    U = MIT / "manga_translator" / "utils"
    SHIM.mkdir(parents=True)
    (SHIM / "__init__.py").write_text("", encoding="utf-8")
    for f in ("sort.py", "textblock.py", "generic2.py"):
        shutil.copy(U / f, SHIM / f)
    shutil.copytree(U / "panel", SHIM / "panel",
                    ignore=shutil.ignore_patterns("__pycache__"))

sys.path.insert(0, str(ROOT / "tools"))
from _mit_sort_shim.sort import sort_regions  # noqa: E402

SRC = ROOT / "input"
OCR = ROOT / "output" / "ocr_texts"
IN_JSON = ROOT / "jobs" / "video_script.json"
OUT_JSON = ROOT / "jobs" / "video_script_rtl.json"

NUM = re.compile(r"np\.int32\((\d+)\)")


def parse_blocks(page):
    """*_translations.txt → [(text, cx, cy, x1, y1, x2, y2), ...]（原枚举序）"""
    raw = (OCR / f"{page}_translations.txt").read_text(encoding="utf-8")
    blocks = []
    for chunk in re.split(r"\r?\n-- \d+ --", raw)[1:]:
        text = next((m.group(1).strip() for m in
                     re.finditer(r"^text:\s*(.*)$", chunk, re.M)), "")
        pts = [int(v) for v in NUM.findall(chunk)]
        if not pts or not text:
            continue
        xs, ys = pts[0::2], pts[1::2]
        blocks.append((text, sum(xs) // len(xs), sum(ys) // len(ys),
                       min(xs), min(ys), max(xs), max(ys)))
    return blocks


def mit_rank(page, blocks):
    """格内 mit sort_regions（img=None 智能排序）→ {原索引: 阅读序名次}。

    分格用 jobs/panels_bbox.json（kumiko rtl，与视频分镜同一来源），
    避开 mit 内嵌分格在本地 numpy 上的崩溃；格内顺序才是本次要修的东西。
    """
    regions = [SimpleNamespace(center=(b[1], b[2]),
                               xyxy=[b[3], b[4], b[5], b[6]],
                               panel_index=-1, lines=[], min_rect=[], text=b[0])
               for b in blocks]
    idx_of = {id(r): i for i, r in enumerate(regions)}
    panels = json.loads((ROOT / "jobs" / "panels_bbox.json").read_text(
        encoding="utf-8")).get(page, [])

    def in_panel(r, p):
        x, y, w, h = p
        return x <= r.center[0] <= x + w and y <= r.center[1] <= y + h

    rank, next_rank = {}, 0
    assigned = set()
    for p in panels:
        members = [r for r in regions if in_panel(r, p)]
        for r in sort_regions(members, right_to_left=True, img=None):
            rank[idx_of[id(r)]] = next_rank
            next_rank += 1
        assigned.update(id(r) for r in members)
    leftover = [r for r in regions if id(r) not in assigned]
    for r in sort_regions(leftover, right_to_left=True, img=None):
        rank[idx_of[id(r)]] = next_rank
        next_rank += 1
    return rank


def main():
    script = json.loads(IN_JSON.read_text(encoding="utf-8"))
    changed_pages = []
    for entry in script:
        page = entry["page"]
        blocks = parse_blocks(page)
        if not blocks:
            continue
        rank = mit_rank(page, blocks)
        page_changed = False
        for panel in entry["panels"]:
            # 行 → OCR 块（文本相似度匹配；与 build_video_script 同一中心点归属，
            # 这里用块文本匹配回找）
            ranks = []
            for line in panel["lines"]:
                line = line.strip()
                if not line:
                    ranks.append((1 << 30, line))
                    continue
                best, score = None, 0.0
                for bi, (text, *_rest) in enumerate(blocks):
                    r = difflib.SequenceMatcher(None, text, line).ratio()
                    if r > score:
                        best, score = bi, r
                ranks.append(((rank.get(best, 1 << 29) if score >= 0.5
                               else 1 << 29), line))
            before = [l for _, l in ranks]
            order = sorted(range(len(ranks)), key=lambda i: ranks[i][0])
            panel["lines"] = [ranks[i][1] for i in order]
            if order != list(range(len(order))):
                page_changed = True
        if page_changed:
            changed_pages.append(page)

    OUT_JSON.write_text(json.dumps(script, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(f"重排页数: {len(changed_pages)} / {len(script)}")
    for p in changed_pages:
        print(" ", p)


if __name__ == "__main__":
    main()
