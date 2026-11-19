# -*- coding: utf-8 -*-
"""合并 input/ 下所有 *_translations.txt 为翻译工作文件。"""
import glob
import io
import os
import re

files = sorted(glob.glob(r"D:/GitHub/manga-colorizer/input/*_translations.txt"))
out = io.open(r"D:/Temp/cw/ocr_consolidated.txt", "w", encoding="utf-8")
total = 0
for f in files:
    raw = io.open(f, encoding="utf-8").read()
    lines = [m.group(1).strip() for m in re.finditer(r"^text:\s*(.*)$", raw, re.M)]
    stem = os.path.basename(f).replace("_translations.txt", "")
    out.write("### %s (%d 句)\n" % (stem, len(lines)))
    for i, t in enumerate(lines, 1):
        out.write("%d. %s\n" % (i, t))
    total += len(lines)
out.close()
print("pages:", len(files), "| total lines:", total)
