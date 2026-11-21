# -*- coding: utf-8 -*-
"""剔除非对话行（注释/署名/说明框——动漫配音惯例不念这些），并重绑受影响面板的说话人键。

DROP 按 (page, 精确台词) 匹配；被剔面板的剩余行重新枚举，speakers.json
按 文本→说话人 映射重建该面板条目（备份 speakers.pre_drop.json）。

用法: py -3.12 tools/drop_nondialogue.py
产出: 原地更新 jobs/video_script_zh_rtl.json 与 jobs/speakers.json
"""
import json
import pathlib
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
ZH = ROOT / "jobs" / "video_script_zh_rtl.json"
SPK = ROOT / "jobs" / "speakers.json"
SPK_BAK = ROOT / "jobs" / "speakers.pre_drop.json"

# (page, 台词) —— 非对话（说明框/署名），配音剔除
DROP = {
    ("ch03_p002", "「妈——嘛」是「妈妈」的意思"),  # 词语注释框
    ("ch05_p006", "前雇主家主妇谈"),              # 家族の奥さん談 署名
}


def main():
    zh = json.loads(ZH.read_text(encoding="utf-8"))
    if not SPK_BAK.exists():
        SPK_BAK.write_text(SPK.read_text(encoding="utf-8"), encoding="utf-8")
    spk = json.loads(SPK_BAK.read_text(encoding="utf-8"))

    touched = {p for p, _ in DROP}
    for e in zh:
        if e["page"] not in touched:
            continue
        for pn in e["panels"]:
            before = [l.strip() for l in pn["lines"] if l.strip()]
            kept = [l for l in before
                    if (e["page"], l) not in DROP]
            if kept == before:
                continue
            print(f"{e['page']}#{pn['idx']}: 剔除 "
                  f"{[l for l in before if l not in kept]}")
            pn["lines"] = kept

    # 受影响面板按文本重绑说话人键（.line 序号在新枚举下重建）
    by_text = {(o["page"], o["panel"], o["text"]): o["speaker"]
               for o in spk}
    others = [o for o in spk if o["page"] not in touched]
    for e in zh:
        if e["page"] not in touched:
            continue
        for pn in e["panels"]:
            for i, l in enumerate(x.strip() for x in pn["lines"] if x.strip()):
                if not l:
                    continue
                others.append({
                    "key": f"{e['page']}#{pn['idx']}.{i}",
                    "page": e["page"], "panel": pn["idx"], "line": i,
                    "text": l,
                    "speaker": by_text.get((e["page"], pn["idx"], l), "F"),
                })
    order = {o["key"]: n for n, o in enumerate(others)}
    others.sort(key=lambda o: order.get(o["key"], 1 << 30))
    SPK.write_text(json.dumps(others, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    ZH.write_text(json.dumps(zh, ensure_ascii=False, indent=1),
                  encoding="utf-8")
    print("OK：剔除完成，speakers 已重绑（备份", SPK_BAK.name, "）")


if __name__ == "__main__":
    main()
