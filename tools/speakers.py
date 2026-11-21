# -*- coding: utf-8 -*-
"""说话人标注：台词 → M(男声 jvnv-M1) / F(女声 jvnv-F1)。

判据：日文语尾/人称强性别线索 + 角色结构。
- マキナ（保姆机器人女主，叙述者）：語尾 のよ/だわ/よね/かしら → F
- こーくん（巨大婴儿，后期用敬语说话）：です/ます/まーあ/だべ → M
- 快递员/妈妈留言等配角按内容标注。
默认 F（本作 90% 台词是マキナ），例外清单标 M。
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# 男声例外清单（page#panel.line）
MALE = {
    # こーくん（敬语/冷静吐槽）
    "ch02_p004#1.0", "ch02_p007#1.0", "ch02_p007#1.1", "ch02_p007#1.2",
    "ch02_p008#1.0", "ch02_p008#1.1",
    "ch03_p002#0.0", "ch03_p002#2.0",
    "ch03_p003#1.0",
    "ch03_p004#0.0", "ch03_p004#1.0",
    "ch03_p009#1.2",
    "ch03_p010#0.0", "ch03_p010#2.0",
    "ch04_p006#0.0", "ch04_p006#1.0",
    "ch04_p008#1.0",
    "ch04_p009#1.0",
    "ch04_p010#0.0",
    "ch05_p006#0.5", "ch05_p006#1.1",
    # 配角（快递员）
    "ch02_p009#3.0", "ch02_p010#0.0",
}


def build():
    script = json.loads((ROOT / "jobs" / "video_script.json").read_text(
        encoding="utf-8"))
    out = []
    for e in script:
        for p in e["panels"]:
            for i, text in enumerate(p["lines"]):
                key = f"{e['page']}#{p['idx']}.{i}"
                out.append({"key": key, "page": e["page"],
                            "panel": p["idx"], "line": i,
                            "text": text,
                            "speaker": "M" if key in MALE else "F"})
    (ROOT / "jobs" / "speakers.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    n_m = sum(1 for o in out if o["speaker"] == "M")
    print(f"标注 {len(out)} 块：M {n_m} / F {len(out) - n_m} -> jobs/speakers.json")


if __name__ == "__main__":
    build()
