# -*- coding: utf-8 -*-
"""把 video_script_rtl.json 的行序置换应用到中文配音脚本与说话人映射。

zh 行与 jp 行按格内位置一一对应（build_zh_script 逐行翻译产物）；
说话人 speakers.json 以行文本为键重绑，顺序变化不串音。
ch01_p001 的「フェイ/菲——」为画面内立牌 SFX，双语一并剔除。

用法: py -3.12 tools/apply_rtl_to_zh.py
产出: jobs/video_script_zh_rtl.json；jobs/speakers.json 原地更新
（备份 jobs/speakers.pre_rtl.json）。
"""
import difflib
import json
import pathlib
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
JP_OLD = ROOT / "jobs" / "video_script.json"
JP_NEW = ROOT / "jobs" / "video_script_rtl.json"
ZH_OLD = ROOT / "jobs" / "video_script_zh.json"
ZH_OUT = ROOT / "jobs" / "video_script_zh_rtl.json"
SPK = ROOT / "jobs" / "speakers.json"
SPK_BAK = ROOT / "jobs" / "speakers.pre_rtl.json"

DROP_JP = {"フェイ"}
DROP_ZH = {"菲——"}


def permute(old_lines, new_lines, tag):
    """新旧行文本匹配 → 置换表 [新位置i -> 旧位置j]；对不上的追加在尾部。"""
    used, perm = set(), []
    for nl in new_lines:
        best, score = None, 0.0
        for j, ol in enumerate(old_lines):
            if j in used:
                continue
            r = difflib.SequenceMatcher(None, ol, nl).ratio()
            if r > score:
                best, score = j, r
        if best is not None and score >= 0.6:
            perm.append(best)
            used.add(best)
        else:
            perm.append(-1)
    leftover = [j for j in range(len(old_lines)) if j not in used]
    return [p if p >= 0 else (leftover.pop(0) if leftover else -1)
            for p in perm]


def main():
    jp_old = json.loads(JP_OLD.read_text(encoding="utf-8"))
    jp_new = json.loads(JP_NEW.read_text(encoding="utf-8"))
    zh_old = json.loads(ZH_OLD.read_text(encoding="utf-8"))
    zh_new = []

    for eo, en, ez in zip(jp_old, jp_new, zh_old):
        assert eo["page"] == en["page"] == ez["page"], "页序不一致"
        zh_by_idx = {p["idx"]: p for p in ez["panels"]}
        panels = []
        for po, pn in zip(eo["panels"], en["panels"]):
            assert po["idx"] == pn["idx"]
            pz = zh_by_idx.get(po["idx"])
            if pz is None:
                continue  # 该格台词全空，zh 脚本本就没有
            old_l = [l for l in po["lines"]]
            new_l = [l for l in pn["lines"]]
            zh_l = list(pz["lines"])
            if len(old_l) == len(zh_l):
                p = permute(old_l, new_l, f"{eo['page']}#{po['idx']}")
                new_zh = [zh_l[j] if 0 <= j < len(zh_l) else ""
                          for j in p]
                # 剔除 SFX 行
                new_zh = [z for z, nl in zip(new_zh, new_l)
                          if nl.strip() not in DROP_JP
                          and z.strip() not in DROP_ZH]
                if new_zh:
                    panels.append({**pz, "lines": new_zh})
                if p != list(range(len(p))):
                    print(f"{eo['page']}#{po['idx']}: {p}")
            else:
                # 行数不一致（曾有翻译空行被剔）——保原序并报告
                print(f"!! {eo['page']}#{po['idx']}: jp {len(old_l)} 行 / "
                      f"zh {len(zh_l)} 行，保原序")
                panels.append(pz)
        zh_new.append({**ez, "panels": panels})
    ZH_OUT.write_text(json.dumps(zh_new, ensure_ascii=False, indent=1),
                      encoding="utf-8")

    # speakers 重绑（文本键）
    if not SPK_BAK.exists():
        SPK_BAK.write_text(SPK.read_text(encoding="utf-8"), encoding="utf-8")
    spk = json.loads(SPK_BAK.read_text(encoding="utf-8"))
    by_panel_text = {}
    for e in spk:
        by_panel_text[(e["page"], e["panel"], e["text"])] = e["speaker"]
    changed_pages = {eo["page"] for eo, en in zip(jp_old, jp_new)
                     if json.dumps(eo, ensure_ascii=False) !=
                     json.dumps(en, ensure_ascii=False)}
    new_spk = [e for e in spk if e["page"] not in changed_pages]
    for en in jp_new:
        if en["page"] not in changed_pages:
            continue
        for pn in en["panels"]:
            for i, l in enumerate(x for x in pn["lines"] if x.strip()):
                key = f"{en['page']}#{pn['idx']}.{i}"
                if l.strip() in DROP_JP:
                    continue
                spk_name = by_panel_text.get(
                    (en["page"], pn["idx"], l.strip()), "F")
                new_spk.append({"key": key, "page": en["page"],
                                "panel": pn["idx"], "line": i,
                                "text": l.strip(), "speaker": spk_name})
    order = {e["key"]: i for i, e in enumerate(new_spk)}
    new_spk.sort(key=lambda e: order.get(e["key"], 10 ** 9))
    SPK.write_text(json.dumps(new_spk, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"-> {ZH_OUT.name}; speakers 重绑 {len(changed_pages)} 页 "
          f"(备份 {SPK_BAK.name})")


if __name__ == "__main__":
    main()
