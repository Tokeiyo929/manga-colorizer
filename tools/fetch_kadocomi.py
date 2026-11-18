# -*- coding: utf-8 -*-
"""从 KADOKAWA 官方 ComicWalker(カドコミ) 拉取**官方免费 web_trial 章节**的页面图。

仅用于个人学习。只抓 serviceId=web_trial 的免费公开章节；
付费章节需要账号与付款，本脚本不支持也不会尝试。

接口流程（公开元数据接口，与浏览器阅读时相同）：
  1) GET /api/contents/details/work?workCode=XXX          -> 章节列表
  2) GET /api/contents/viewer?episodeId=UUID&imageSizeType=width:1284
        -> manuscripts[]: {drmMode, drmHash, drmImageUrl}
  3) 下载 drmImageUrl；drmMode=raw 直接存，drmMode=xor 时整文件按 drmHash 前8字节循环 XOR
     （密钥由官方接口随图下发，此处只是按官方阅读器同样的方式还原显示效果）
  4) 统一转成 PNG 存入输出目录（官方返回的是 WebP）

用法:
  python -I tools/fetch_kadocomi.py KC_005652_S input/
"""

import sys
import time
import pathlib
import requests
from io import BytesIO

from PIL import Image

# Windows 控制台常是 cp1252/gbk，中文输出会炸；强制 UTF-8 输出
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

API = "https://comic-walker.com/api/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Referer": "https://comic-walker.com/",
}


def get_json(session, url):
    r = session.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def list_free_episodes(session, work_code):
    d = get_json(session, f"{API}contents/details/work?workCode={work_code}")
    eps = []
    for comic in d.get("comics", {}).get("result", []):
        for ep in comic.get("episodes", []):
            if ep.get("serviceId") == "web_trial" and ep.get("isActive", False):
                eps.append(ep)
    eps.sort(key=lambda e: e.get("internal", {}).get("episodeNo", 0))
    return eps


def fetch_episode(session, ep, out_dir, ep_no):
    ep_id = ep["id"]
    viewer = get_json(
        session,
        f"{API}contents/viewer?episodeId={ep_id}&imageSizeType=width:1284",
    )
    manuscripts = viewer.get("manuscripts", [])
    saved = 0
    for i, m in enumerate(manuscripts, 1):
        mode = m.get("drmMode")
        if mode not in ("raw", "xor"):
            print(f"  跳过第{i}页: 不支持的 drmMode={mode!r}")
            continue
        r = session.get(m["drmImageUrl"], headers=HEADERS, timeout=30)
        r.raise_for_status()
        data = bytearray(r.content)
        if mode == "xor":
            key = bytes.fromhex(m["drmHash"][:16])
            for j in range(len(data)):
                data[j] ^= key[j % len(key)]
        # 官方返回 WebP，统一转 PNG，后续流水线只认 PNG/JPG
        im = Image.open(BytesIO(bytes(data))).convert("RGB")
        path = out_dir / f"ch{ep_no:02d}_p{i:03d}.png"
        im.save(path)
        saved += 1
        time.sleep(0.4)  # 对官方站点保持礼貌
    return saved


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    work_code, out_root = sys.argv[1], pathlib.Path(sys.argv[2])
    out_root.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    eps = list_free_episodes(session, work_code)
    print(f"官方免费章节: {len(eps)} 话")
    total = 0
    for ep in eps:
        no = ep.get("internal", {}).get("episodeNo", len(eps))
        title = ep.get("title", "")
        out_dir = out_root
        n = fetch_episode(session, ep, out_dir, no)
        total += n
        print(f"  第{no}话 {title}: {n} 页")
    print(f"共 {total} 页 -> {out_root}")


if __name__ == "__main__":
    main()
