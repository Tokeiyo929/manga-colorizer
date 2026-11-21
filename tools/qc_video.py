# -*- coding: utf-8 -*-
"""成片自动审查：分段音轨体检 + 台词覆盖核对 + 情绪分布健康检查。

用法: py -3.12 tools/qc_video.py <tag>
退出码 0=PASS 1=FAIL；输出逐项报告。
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import wave as wavmod

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent
VID = ROOT / "output" / "video"

TH = dict(clip_pct=0.5, rms_min=300, dur_min=0.8, dur_max=90.0)


def seg_stats(path):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as t:
        tmp = t.name
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
                    "-vn", "-acodec", "pcm_s16le", "-ar", "32000", "-ac", "1",
                    tmp], check=True)
    with wavmod.open(tmp, "rb") as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    np.int64
    x = pcm.astype(np.int64)
    clip = (np.abs(x) >= 32700).mean() * 100
    rms = int(np.sqrt((x ** 2).mean())) if len(x) else 0
    dur = len(x) / 32000
    pathlib.Path(tmp).unlink(missing_ok=True)
    return clip, rms, dur


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else "v3"
    fails = []

    segs = sorted(VID.glob(f"zh_seg_*_{tag}.mp4"))
    final = VID / f"zh_{tag}_full.mp4"
    print(f"分段数: {len(segs)}  最终文件: {final.name} "
          f"({'存在' if final.exists() else '缺失!'})")
    if not final.exists():
        fails.append("final missing")

    # 台词覆盖：脚本中非空台词格数 应等于 分段数
    spk = {o["key"]: o["speaker"] for o in json.loads(
        (ROOT / "jobs" / "speakers.json").read_text(encoding="utf-8"))}
    script = json.loads((ROOT / "jobs" / "video_script_zh_rtl.json")
                        .read_text(encoding="utf-8"))
    expect = 0
    emo_dist = {}
    for e in script:
        for p in e["panels"]:
            lines = [l.strip() for l in p["lines"] if l.strip()]
            if not lines:
                continue
            expect += 1
            v = spk.get(f"{e['page']}#{p['idx']}.0", "F")
            emo_dist[v] = emo_dist.get(v, 0) + 1
    if len(segs) != expect:
        fails.append(f"segment count {len(segs)} != expect {expect}")
    print(f"脚本非空台词格: {expect}  (说话人分布 {emo_dist})")
    # v4 起说话人以视觉审计为准（男声本来就少）；只防「映射塌底全回落 F」
    if expect and emo_dist.get("M", 0) == 0 and emo_dist.get("B", 0) == 0:
        fails.append("no male/baby voices at all — speakers.json collapse?")
    mb = sorted(k for k, v in spk.items() if v in ("M", "B"))
    print(f"M/B 行清单({len(mb)}):", " ".join(mb))

    # 非对话残留抽查
    bad = []
    for e in script:
        for p in e["panels"]:
            for l in p["lines"]:
                ls = l.strip()
                if ls and (ls.startswith("※") or ls.endswith("谈")
                           or "」是「" in ls or "的意思" in ls):
                    bad.append(f"{e['page']}#{p['idx']}: {ls[:20]}")
    if bad:
        fails.append(f"non-dialogue leftovers: {bad}")
    print(f"非对话残留: {len(bad)}")

    # 逐段音频体检
    flagged = 0
    for s in segs:
        clip, rms, dur = seg_stats(s)
        problems = []
        if clip > TH["clip_pct"]:
            problems.append(f"clip {clip:.1f}%")
        if rms < TH["rms_min"]:
            problems.append(f"rms {rms}")
        if dur < TH["dur_min"] or dur > TH["dur_max"]:
            problems.append(f"dur {dur:.1f}s")
        if problems:
            flagged += 1
            fails.append(f"{s.name}: {', '.join(problems)}")
    print(f"音频体检: {len(segs)} 段, 异常 {flagged}")

    if fails:
        print("== FAIL ==")
        for f in fails:
            print("  ", f)
        sys.exit(1)
    print("== PASS ==")


if __name__ == "__main__":
    main()
