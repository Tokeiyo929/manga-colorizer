# -*- coding: utf-8 -*-
"""把视觉校对（子智能体逐页读图得出的日漫阅读顺序）落进 video_script_rtl.json。

mit sort_regions 的几何排序在散点旁白框页会出错（ch01_p001 扉页把画面内
标牌 SFX「フェイ」排到独白前），7 个改动页全部经视觉校对后，只有 3 处
需要人工定序，其余保持 mit 结果。此脚本是最终定序的权威记录。

用法: py -3.12 tools/apply_vision_order.py
"""
import json
import pathlib
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
J = ROOT / "jobs" / "video_script_rtl.json"

# page -> panel idx -> 行前缀列表（该格台词的最终顺序；前缀匹配行文本）
OVERRIDES = {
    "ch01_p001": {
        0: ["私はベビーシッター用のアンドロイド", "今日も売られている",
            "仕方がない子供がある程度大きくなったら私を売る"],
        # フェイ=画面右缘裁切立牌（SFX），非台词，剔除
        1: ["赤ちゃんたちとの豊かな関わり", "それだけで十分"],
    },
    "ch03_p006": {
        1: ["おーよしよし", "元気元気", "そっかく抱きしめて"],
    },
    "ch05_p006": {
        0: ["20代前半のときは", "アラサーを越えてくると", "それが大人！",
            "※前に関わっていた", "家族の奥さん談", "あの…偏見…"],
    },
}


def main():
    script = json.loads(J.read_text(encoding="utf-8"))
    for entry in script:
        page = entry["page"]
        if page not in OVERRIDES:
            continue
        for panel in entry["panels"]:
            want = OVERRIDES[page].get(panel["idx"])
            if not want:
                continue
            lines = panel["lines"]
            picked, used = [], set()
            for prefix in want:
                for i, l in enumerate(lines):
                    if i in used or not l.strip():
                        continue
                    if l.startswith(prefix) or prefix.startswith(l):
                        picked.append(l)
                        used.add(i)
                        break
                else:
                    print(f"WARN {page}#{panel['idx']}: 找不到 {prefix!r}")
            rest = [l for i, l in enumerate(lines) if i not in used]
            # 画面内标牌/SFX 不进配音（フェイ=右缘裁切立牌）
            drop = {"フェイ"}
            rest = [l for l in rest if l.strip() not in drop]
            panel["lines"] = picked + rest
            print(f"{page}#{panel['idx']}: {[l[:14] for l in panel['lines']]}")
    J.write_text(json.dumps(script, ensure_ascii=False, indent=1),
                 encoding="utf-8")
    print("OK ->", J.name)


if __name__ == "__main__":
    main()
