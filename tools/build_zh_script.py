# -*- coding: utf-8 -*-
"""生成中文配音脚本 jobs/video_script_zh.json。

译文来源：tools/write_translations.py 的人工校对译文（页级，OCR 顺序）。
脚本台词与 OCR 行用 difflib 对齐后按索引取译文；ch01_p001 无存档译文，
7 句旁白为本次人工补译。标题/噪声行脚本本就未收录，天然跳过。
"""
import difflib
import json
import pathlib
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "jobs" / "video_script.json"
OCR_DIR = ROOT / "output" / "ocr_texts"
OUT = ROOT / "jobs" / "video_script_zh.json"

# ch01_p001 人工补译（与脚本 7 句按序一一对应）
P001_ZH = [
    "我是保姆用机器人MAKI17",
    "今天也被卖掉了",
    "菲——",
    "没办法，孩子长到一定岁数就把保姆卖掉的人并不少见",
    "这样就足够了",
    "与宝宝们相处的丰富经历，让我心中萌生出了类似「心」的东西",
    "……那么，下一个会遇见怎样的宝宝呢",
]

# 页内修正：脚本合并行导致丢前半句的，手动补全
MERGE_FIX = {
    ("ch02_p006", 7): "除了体型和年龄感之外，完全符合我认知里的宝宝定义…！",
}

BAD_CHARS = {"♡": "", "・": "", "⁉": "！", "※": ""}


def tidy(s):
    s = s.strip()
    for k, v in BAD_CHARS.items():
        s = s.replace(k, v)
    return s.strip()


ns = {}
exec((ROOT / "tools" / "write_translations.py").read_text(encoding="utf-8")
     .split("def main")[0], ns)
TR = ns["TRANSLATIONS"]
TR["ch01_p001"] = None  # 走 P001_ZH

OCR = {}
for f in OCR_DIR.glob("*_translations.txt"):
    OCR[f.name.replace("_translations.txt", "")] = [
        m.group(1).strip()
        for m in re.finditer(r"^text:\s*(.*)$", f.read_text(encoding="utf-8"), re.M)]


def align(page, jp_lines):
    """脚本台词行 -> OCR 行索引（difflib 块匹配；对不上用最长公共子串兜底）"""
    o = OCR.get(page) or []
    sm = difflib.SequenceMatcher(None, o, jp_lines, autojunk=False)
    idx = {}
    for b in sm.get_matching_blocks():
        for k in range(b.size):
            idx[b.b + k] = b.a + k
    unmapped = []
    for i, line in enumerate(jp_lines):
        if i in idx:
            continue
        best, score = None, 0.0
        for j, ol in enumerate(o):
            r = difflib.SequenceMatcher(None, line, ol).ratio()
            if r > score:
                best, score = j, r
        if best is not None and score >= 0.5:
            idx[i] = best
        else:
            unmapped.append(line)
    return idx, unmapped


def main():
    script = json.loads(SCRIPT.read_text(encoding="utf-8"))
    zh_script, problems = [], []
    n_total = n_ok = 0
    for e in script:
        page = e["page"]
        jp = [l.strip() for p in e["panels"] for l in p["lines"] if l.strip()]
        zh_page = TR.get(page)
        panels = []
        if page == "ch01_p001":
            flat = iter(P001_ZH)
            for p in e["panels"]:
                lines = [l.strip() for l in p["lines"] if l.strip()]
                panels.append({**p, "lines": [next(flat) for _ in lines]})
            n_ok += len(jp)
        elif zh_page:
            idx, unmapped = align(page, jp)
            if unmapped:
                problems.append((page, unmapped))
            flat_i = 0
            for p in e["panels"]:
                lines = [l.strip() for l in p["lines"] if l.strip()]
                zh_lines = []
                for l in lines:
                    i = idx.get(flat_i)
                    z = zh_page[i] if i is not None else f"⟨未对齐⟩{l}"
                    z = MERGE_FIX.get((page, i), z)
                    z = tidy(z)
                    if z:
                        zh_lines.append(z)
                    if i is not None:
                        n_ok += 1
                    flat_i += 1
                if zh_lines:
                    panels.append({**p, "lines": zh_lines})
        else:
            problems.append((page, "无译文存档"))
            panels = [dict(p, lines=[f"⟨无译文⟩{l.strip()}" for l in p["lines"]
                                     if l.strip()]) for p in e["panels"]]
        zh_script.append({**e, "panels": panels})
    OUT.write_text(json.dumps(zh_script, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    n_total = sum(len(p["lines"]) for e in zh_script for p in e["panels"])
    print(f"-> {OUT}  台词 {n_total} 句  对齐 {n_ok}  问题页 {len(problems)}")
    for page, u in problems:
        print("  !!", page, u)


if __name__ == "__main__":
    main()
