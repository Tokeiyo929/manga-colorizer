# -*- coding: utf-8 -*-
"""中文配音版视频：video_script_zh.json → 分镜 + 克隆 TTS + 中文字幕烧录。

用法: /e/AIModels/Bert-VITS2/venv/Scripts/python -I tools/zh_video.py <engine> <tag> [page前缀]
  （必须用 BVITS 自带 venv；train_venv 缺 vector_quantize_pytorch/sentencepiece）
  engine: tools/zh_tts_<engine>.py 模块名，需提供 Synth 类:
          Synth(refs_dir) ，实例调用 synth(voice, style, text) -> (sr, int16ndarray)
产出: output/video/zh_<tag>_<范围>.mp4
"""
import json
import pathlib
import random
import subprocess
import sys
import wave as wavmod

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
# argv[4] 可指定脚本路径（默认 video_script_zh.json；RTL 重排版用 video_script_zh_rtl.json）
ZH_SCRIPT = (pathlib.Path(sys.argv[4]) if len(sys.argv) > 4
             else ROOT / "jobs" / "video_script_zh.json")
SPEAKERS = ROOT / "jobs" / "speakers.json"
PANELS = ROOT / "output" / "panels"
OUTD = ROOT / "output" / "video"
REFS = ROOT / "output" / "tts_refs"
FPS = 25
FONT = "Microsoft YaHei"

# 中文台词 → 情感（决定用哪条参考音频）
EMO_ZH = {
    "F": [("Fear", ["怕", "吓"]),
          ("Sad", ["对不起", "难过", "哭", "可怜", "孤单"]),
          ("Happy", ["！", "过来", "抱抱", "活力", "乖"])],
    "M": [("Surprise", ["诶？", "怎么回事", "居然", "！？"]),
          ("Shout", ["住手", "危险", "！！"])],
    # B=小幸（丹恒变调男童）；情绪规则与 gsv_precompute_all 的 B 分支一致
    "B": [("Sad", ["哭", "呜"]),
          ("Happy", ["！", "哒", "抱"])],
}


def pick_style(voice, text):
    if voice == "F" and "！" in text and "…！" not in text and "…！" not in text:
        if "Happy" in [s for s, _ in EMO_ZH["F"]]:
            return "Happy"
    for st, words in EMO_ZH[voice]:
        if any(w in text for w in words):
            return st
    return "Neutral"


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Zh,{font},56,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,3,1,2,60,60,42,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def hms(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):0>2}:{t % 60:0>5.2f}"


def main():
    engine_name, tag = sys.argv[1], sys.argv[2]
    prefix = sys.argv[3] if len(sys.argv) > 3 else ""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    mod = __import__(f"zh_tts_{engine_name}")
    synth = mod.Synth(REFS)

    spk = {o["key"]: o["speaker"] for o in json.loads(
        SPEAKERS.read_text(encoding="utf-8"))}
    script = json.loads(ZH_SCRIPT.read_text(encoding="utf-8"))

    segs = []
    for entry in script:
        page = entry["page"]
        if prefix and not page.startswith(prefix):
            continue
        for p in entry["panels"]:
            img = PANELS / page / f"{p['idx']:03d}.png"
            lines = [l.strip() for l in p["lines"] if l.strip()]
            if not lines:
                continue
            frames, sr, durs = [], None, []
            for i, text in enumerate(lines):
                voice = spk.get(f"{page}#{p['idx']}.{i}", "F")
                style = pick_style(voice, text)
                sr_i, audio = synth(voice, style, text)
                frames.append(audio)
                sr = sr_i
                durs.append(len(audio) / sr)
            gap = np.zeros(int(sr * 0.35), dtype=frames[0].dtype)
            buf = []
            for i, f in enumerate(frames):
                if i:
                    buf.append(gap)
                buf.append(f)
            full = np.concatenate(buf)
            wav = OUTD / f"zh_wav_{page}_{p['idx']:03d}_{tag}.wav"
            with wavmod.open(str(wav), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes(full.astype("<i2", copy=False).tobytes())

            # 字幕：逐行计时（含 0.35s 间隔）
            events, t = [], 0.0
            for text, d in zip(lines, durs):
                events.append(f"Dialogue: 0,{hms(t)},{hms(t + d)},Zh,,0,0,0,,{text}")
                t += d + 0.35
            ass = OUTD / f"zh_sub_{page}_{p['idx']:03d}_{tag}.ass"
            ass.write_text(ASS_HEADER.format(font=FONT) + "\n".join(events),
                           encoding="utf-8")

            dur = sum(durs) + 0.35 * (len(frames) - 1) + 0.8
            d = max(1, round(dur * FPS))
            fc = (
                "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,"
                "crop=1920:1080,boxblur=25:5[bg];"
                "[0:v]scale=1920:1080:force_original_aspect_ratio=decrease[fg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2[base];"
                f"[base]subtitles=zh_sub_{page}_{p['idx']:03d}_{tag}.ass[v]")
            mp4 = OUTD / f"zh_seg_{page}_{p['idx']:03d}_{tag}.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1",
                 "-i", str(img), "-i", str(wav),
                 "-t", f"{dur:.2f}", "-filter_complex", fc,
                 "-map", "[v]", "-map", "1:a", "-c:a", "aac", "-b:a", "128k",
                 "-c:v", "libx264", "-preset", "veryfast", "-r", str(FPS),
                 str(mp4)], check=True, cwd=str(OUTD))
            segs.append(mp4)
            style_note = pick_style(spk.get(f"{page}#{p['idx']}.0", "F"),
                                    lines[0])
            print(f"{page}#{p['idx']}: {dur:.1f}s [{style_note}] "
                  f"{lines[0][:18]}", flush=True)

    name = f"zh_{tag}_{prefix or 'full'}.mp4"
    lst = OUTD / f"zh_concat_{tag}_{prefix or 'full'}.txt"
    lst.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs),
                   encoding="utf-8")
    final = OUTD / name
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(lst), "-c", "copy", str(final)], check=True)
    print(f"-> {final}（{len(segs)} 段）")


if __name__ == "__main__":
    main()
