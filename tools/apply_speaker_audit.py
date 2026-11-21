# -*- coding: utf-8 -*-
"""合并视觉说话人审计 → 重建 jobs/speakers.json（权威说话人=看图定人）。

角色→声线映射：
  马基娜/妈妈/婶婶/其他女 → F（知更鸟）
  爸爸/快递员/其他男     → M（丹恒）
  小幸                   → B（丹恒变调升高，工具链在预生成侧处理）

用法: py -3.12 tools/apply_speaker_audit.py
产出: 原地更新 jobs/speakers.json（备份 speakers.pre_audit.json），
      打印 F/M/B 分布与改判清单。
"""
import json
import pathlib
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPK = ROOT / "jobs" / "speakers.json"
SPK_BAK = ROOT / "jobs" / "speakers.pre_audit.json"
# 批次1（11页）备份 + 补批 0..5；speaker_audit_input.json 是台词条，不并入
AUDITS = [ROOT / "jobs" / "speaker_audit_batch1.json"] + [
    ROOT / "jobs" / f"speaker_audit_{i}.json" for i in range(6)]

VOICE = {
    "马基娜": "F", "妈妈": "F", "婶婶": "F", "其他女": "F",
    "爸爸": "M", "快递员": "M", "其他男": "M",
    "小幸": "B",
}


def main():
    audit = {}
    for p in AUDITS:
        if p.exists():
            audit.update(json.loads(p.read_text(encoding="utf-8")))
        else:
            print(f"WARN 缺 {p.name}，其页回退旧映射")

    if not SPK_BAK.exists():
        SPK_BAK.write_text(SPK.read_text(encoding="utf-8"), encoding="utf-8")
    old = json.loads(SPK_BAK.read_text(encoding="utf-8"))
    old_map = {(o["page"], o["panel"], o["text"]): o["speaker"] for o in old}

    zh = json.loads((ROOT / "jobs" / "video_script_zh_rtl.json")
                    .read_text(encoding="utf-8"))
    covered = set()
    new, changed, uncovered = [], [], []
    for e in zh:
        for pn in e["panels"]:
            lines = [l.strip() for l in pn["lines"] if l.strip()]
            labels = audit.get(e["page"], {}).get(str(pn["idx"]), [])
            if labels and len(labels) != len(lines):
                print(f"WARN {e['page']}#{pn['idx']}: 审计 {len(labels)} 行 "
                      f"!= 台词 {len(lines)} 行，该格跳过")
                labels = []
            for i, text in enumerate(lines):
                if labels:
                    covered.add(e["page"])
                    spk_name = VOICE.get(labels[i], "F")
                else:
                    spk_name = old_map.get((e["page"], pn["idx"], text), "F")
                prev = old_map.get((e["page"], pn["idx"], text))
                if prev != spk_name:
                    changed.append((f"{e['page']}#{pn['idx']}.{i}", prev,
                                    spk_name, text[:14]))
                new.append({"key": f"{e['page']}#{pn['idx']}.{i}",
                            "page": e["page"], "panel": pn["idx"], "line": i,
                            "text": text, "speaker": spk_name})
    order = {o["key"]: n for n, o in enumerate(new)}
    new.sort(key=lambda o: order.get(o["key"], 1 << 30))
    SPK.write_text(json.dumps(new, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    from collections import Counter
    print("分布:", dict(Counter(o["speaker"] for o in new)))
    dial_pages = {o["page"] for o in new if o["text"]}
    uncovered = sorted(dial_pages - covered)
    if uncovered:
        print(f"WARN {len(uncovered)} 页无审计（回退旧映射）:", uncovered)
    print(f"改判 {len(changed)} 条:")
    for k, a, b, t in changed[:40]:
        print(f"  {k} {a}->{b}  {t}")
    if len(changed) > 40:
        print(f"  ... 其余 {len(changed)-40} 条见 {SPK.name}")


if __name__ == "__main__":
    main()
