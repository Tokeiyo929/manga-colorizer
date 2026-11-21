# -*- coding: utf-8 -*-
"""全量台词预生成（GSV 双角色）：output/video/gsv_all/<voice>_<text_md5>.wav。

单模型一次只载一个（1050Ti 4GB 双模型常驻会爆显存抖成 2min/段）：
先合成全部 F（知更鸟，6 情绪），再换 M（丹恒，4 情绪）。已有 wav 跳过
（断点续跑）。情绪：F=关键词规则，M=EMO_TABLE 导演表。

用法: /e/AIModels/gsv_venv/Scripts/python -I tools/gsv_precompute_all.py
产出: output/video/gsv_all/*.wav + manifest.json
"""
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import wave as wavmod

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path("D:/GitHub/manga-colorizer")
GSV = pathlib.Path("E:/AIModels/GPT-SoVITS")
ZIPD = pathlib.Path("E:/AIModels/gsv_models")
OUTD = ROOT / "output" / "video" / "gsv_all"
OUTD.mkdir(parents=True, exist_ok=True)
EMO_RE = re.compile(r"【([^】]+)】(.+)\.wav$")

EMO_RULES = [  # F 知更鸟
    ("生气", ("住手", "危险", "适可而止", "不可以", "闭嘴", "！！")),
    ("恐惧", ("吓", "可怕", "怕", "恐怖")),
    ("难过", ("对不起", "抱歉", "难过", "哭", "孤单", "可怜")),
    ("吃惊", ("诶？", "怎么回事", "居然", "！？", "什么？", "会说话")),
    ("开心", ("！", "过来", "抱抱", "活力", "元气", "哇", "棒", "开心",
              "快乐", "壮实")),
]
EMO_TABLE = {  # M 丹恒导演表
    "哒——哒": "开心",
    "虽然约是平均20倍…": "开心",
    "真壮实啊": "开心",
    "虽然和马驹差不多就是了…": "开心",
    "快递到——": "开心",
    "妈——嘛？": "开心",
    "一时间太感动了…": "开心",
    "才不是宝宝语呢": "生气",
    "妈妈不可以对孩子说这种话！": "生气",
    "啊…抱歉抱歉…": "难过",
}

MODELS = {"F": ("知更鸟", "210"), "M": ("丹恒", "670")}


def collect():
    spk = {o["key"]: o["speaker"] for o in json.loads(
        (ROOT / "jobs" / "speakers.json").read_text(encoding="utf-8"))}
    script = json.loads((ROOT / "jobs" / "video_script_zh_rtl.json")
                        .read_text(encoding="utf-8"))
    todo = {}
    for e in script:
        for p in e["panels"]:
            lines = [l.strip() for l in p["lines"] if l.strip()]
            for i, text in enumerate(lines):
                if not text:
                    continue
                voice = spk.get(f"{e['page']}#{p['idx']}.{i}", "F")
                voice = voice if voice in ("F", "M", "B") else "F"
                h = f"{voice}_{hashlib.md5(text.encode('utf-8')).hexdigest()[:12]}"
                if h not in todo:
                    if voice == "F":
                        emo = "中立"
                        for em, words in EMO_RULES:
                            if any(w in text for w in words):
                                emo = em
                                break
                    elif voice == "B":  # 小幸：婴语基本都是活泼的
                        emo = "难过" if any(w in text for w in ("哭", "呜")) \
                            else "开心"
                    else:
                        emo = EMO_TABLE.get(text, "中立")
                    todo[h] = (voice, text, emo)
    return todo


def main():
    todo = collect()
    from collections import Counter
    print("总台词", len(todo),
          dict(Counter(v[0] for v in todo.values())), flush=True)

    import os
    os.chdir(GSV)
    sys.path.insert(0, str(GSV))
    sys.path.insert(0, str(GSV / "GPT_SoVITS"))
    from GPT_SoVITS.TTS_infer_pack.TTS import TTS  # noqa: E402

    refs = {}
    for voice, (name, _) in MODELS.items():
        d = ZIPD / "v2ProPlus" / name / "reference_audios" / "中文" / "emotions"
        refs[voice] = {}
        for p in sorted(d.glob("*.wav")):
            m = EMO_RE.search(p.name)
            if m:
                refs[voice][m.group(1)] = (p, m.group(2))

    manifest_path = OUTD / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) \
        if manifest_path.exists() else {}

    for voice in ("F", "M", "B"):  # B=小幸：用 M 模型合成后变调升高
        model_voice = "M" if voice == "B" else voice
        todo_v = {h: t for h, t in todo.items() if t[0] == voice}
        if not todo_v:
            continue
        name, sidx = MODELS[model_voice]
        cfg = {"custom": {
            "device": "cuda", "is_half": True, "version": "v2ProPlus",
            "t2s_weights_path": str(ZIPD / "v2ProPlus" / name
                                    / f"{name}-e10.ckpt"),
            "vits_weights_path": str(ZIPD / "v2ProPlus" / name
                                     / f"{name}_e10_s{sidx}.pth"),
            "bert_base_path": str(GSV / "GPT_SoVITS" / "pretrained_models"
                                  / "chinese-roberta-wwm-ext-large"),
            "cnhuhbert_base_path": str(GSV / "GPT_SoVITS" / "pretrained_models"
                                       / "chinese-hubert-base"),
        }}
        tts = TTS(configs=cfg)
        done = 0
        for h, (_, text, emo) in sorted(todo_v.items()):
            out = OUTD / f"{h}.wav"
            manifest[h] = {"voice": voice, "text": text, "emo": emo}
            if out.exists():
                done += 1
                continue
            rp, ptext = refs[model_voice][emo]
            chunks, sr = [], None
            for sr_i, a in tts.run({
                "text": text, "text_lang": "all_zh",
                "ref_audio_path": str(rp), "prompt_text": ptext,
                "prompt_lang": "zh", "speed_factor": 1.0,
                "text_split_method": "cut3",
                "max_text_tokens_per_segment": 80,
            }):
                sr = sr_i
                chunks.append(np.asarray(a).astype("int32"))
            audio = np.clip(np.concatenate(chunks), -32768, 32767).astype("<i2")
            with wavmod.open(str(out), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes(audio.tobytes())
            if voice == "B":  # 男童变调：升 ~3 个半音，时长不变；回样 32k 对齐 F/M
                subprocess.run(
                    ["ffmpeg", "-y", "-loglevel", "error", "-i", str(out),
                     "-filter_complex",
                     f"[0:a]asetrate={sr}*1.19,atempo=1/1.19[a]",
                     "-map", "[a]", "-ar", "32000",
                     str(out) + ".tmp.wav"], check=True)
                pathlib.Path(str(out) + ".tmp.wav").replace(out)
            done += 1
            print(f"[{voice}:{emo}] {text[:14]} {len(audio)/sr:.1f}s "
                  f"({done}/{len(todo_v)})", flush=True)
        del tts
        import torch
        torch.cuda.empty_cache()
        print(f"== {voice} 完成 {done}/{len(todo_v)} ==", flush=True)

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                             encoding="utf-8")
    print(f"-> 全部完成 {len(todo)} 条", flush=True)


if __name__ == "__main__":
    main()
