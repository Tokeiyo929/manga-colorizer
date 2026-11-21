# -*- coding: utf-8 -*-
"""生成中文 TTS 克隆用参考音频：SBV2 日语合成 → output/tts_refs/*.wav。

F=凛音エル（Neutral/Happy/Sad），M=阿井田 茂（Neutral/Surprise）。
refs.json 记录每条音频的日文文本（供需要参考文本的引擎用）。
用法: /e/AIModels/train_venv/Scripts/python -I tools/gen_zh_refs.py
"""
import json
import pathlib
import sys
import wave

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "tts_refs"
MODELS = {"F": pathlib.Path("E:/AIModels/sbv2_aivm/凛音エル_dir"),
          "M": pathlib.Path("E:/AIModels/sbv2_aivm/aida_dir")}

# (voice, style, 日文台词)  选自本作真实台词，5-10 秒为宜
REFS = [
    ("F", "Neutral", "私の知る赤ちゃんの定義に当てはまってる…！"
     "わからないけど…きっと特殊な赤ちゃんなんだわ"),
    ("F", "Happy", "こーくんおいで！抱きしめてあげる！元気元気！"),
    ("F", "Sad", "あ…喋らないんだ…あ…これは嬉してる？"),
    ("M", "Neutral", "平均の20倍くらいだけど…"
     "ウマの赤ちゃんくらいだけど…"),
    ("M", "Neutral", "あなたは私のママなので"
     "もうちょっと積極的に笑顔で対応してもらえると"
     "ありがたいんですけど…"),
    ("M", "Surprise", "ああ…ごめんごめん…いや"
     "ひとかけらも涙流れてないじゃないですか"),
]

from style_bert_vits2.tts_model import TTSModel  # noqa: E402

OUT.mkdir(parents=True, exist_ok=True)
meta = []
for voice, style, text in REFS:
    d = MODELS[voice]
    tts = TTSModel(model_path=d / "model.safetensors",
                   config_path=d / "config.json",
                   style_vec_path=d / "style_vectors.npy",
                   device="cuda")
    sr, audio = tts.infer(text, style=style, length=1.05)
    name = f"{voice.lower()}_{style.lower()}_{len(meta)}.wav"
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(audio.astype("<i2", copy=False).tobytes())
    meta.append({"file": name, "voice": voice, "style": style, "text": text})
    print(f"{name}  {len(audio) / sr:.1f}s  [{style}]", flush=True)
    del tts
    try:
        import torch
        torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001
        pass

(OUT / "refs.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                               encoding="utf-8")
print(f"-> {OUT}")
