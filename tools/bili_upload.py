# -*- coding: utf-8 -*-
"""上传视频到 B 站（搬运自 vn-subtitle-studio/skill/scripts/bili_upload.py，
去掉其流水线门禁，其余逻辑保持）。

  py -3.12 tools/bili_upload.py --video X.mp4 --cover Y.jpg --title "T" \
      --desc-file d.txt --tags "a,b,c" [--tid 21] [--source URL] [--cred path]

注意：不走代理（NO_PROXY=*，上传端点国内直连）；搬运件 original=False + 原源 URL +
简介署名；新投稿返回 bvid 但审核中 get_info -404 不等于失败。
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from bilibili_api import Credential, login_v2, user  # noqa: E402
from bilibili_api.video_uploader import (  # noqa: E402
    VideoMeta, VideoUploader, VideoUploaderPage)

# 原版 _preupload 在 HTTP>=400 时只抛 NetworkException(code)，丢弃响应体，
# 导致 B 站 601「上传过快」这类业务限流被误读成玄学 406（2026-11-21 实测）。
# 包一层：失败时把 body 打出来再抛，601 直接说明并停（重试会续限）。
_orig_preupload = VideoUploader._preupload


async def _preupload_verbose(self, page):
    from bilibili_api.utils.network import get_client
    from bilibili_api.video_uploader import _choose_line
    api_url = "https://member.bilibili.com/preupload"
    session = get_client()
    resp = await session.request(
        method="GET", url=api_url,
        params={
            "profile": "ugcfx/bup", "name": page.path.split("/")[-1].split("\\")[-1],
            "size": page.get_size(), "r": self.line["os"], "ssl": "0",
            "version": "2.14.0", "build": "2100400",
            "upcdn": self.line["upcdn"], "probe_version": self.line["probe_version"],
        },
        cookies=await self.credential.get_buvid_cookies(),
        headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
                 "Referer": "https://www.bilibili.com"})
    if resp.code >= 400:
        body = resp.raw.decode("utf-8", "replace")[:300]
        print(f"PREUPLOAD HTTP {resp.code}: {body}", flush=True)
        if '"code":601' in body:
            raise SystemExit("STOP: B 站限流（601 上传过快）；等 1 小时以上再试，"
                             "期间不要再发 preupload（重试会续限）")
    return await _orig_preupload(self, page)


VideoUploader._preupload = _preupload_verbose


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


async def run(a):
    root = Path(a.workdir).resolve() if a.workdir else Path(a.video).resolve().parent
    desc = Path(a.desc_file).read_text(encoding="utf-8-sig") if a.desc_file else a.desc or ""
    if not a.source.startswith(("https://", "http://")) or not desc.strip():
        raise SystemExit("STOP: 需要原作来源 URL（--source）和署名简介（--desc-file/--desc）")
    os.environ["NO_PROXY"] = "*"
    cred_path = a.cred or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "bili_cred.json")
    d = read_json(cred_path)
    buvid3 = d.get("buvid3") or (await login_v2.get_buvid())[0]
    cred = Credential(sessdata=d["sessdata"], bili_jct=d["bili_jct"],
                      dedeuserid=d["dedeuserid"], buvid3=buvid3,
                      ac_time_value=d.get("ac_time_value"))
    info = await user.User(cred.dedeuserid, credential=cred).get_user_info()
    print("登录身份:", info.get("name"))

    meta = VideoMeta(
        tid=a.tid, title=a.title, desc=desc, cover=a.cover,
        tags=[t.strip() for t in a.tags.split(",") if t.strip()],
        original=False, source=a.source, no_reprint=False,
    )
    uploader = VideoUploader(
        [VideoUploaderPage(path=a.video, title=a.title)],
        meta, cred, cover=a.cover,
    )
    result = await uploader.start()
    print("UPLOAD RESULT:", json.dumps(result, ensure_ascii=False))
    if not result or not result.get("bvid"):
        raise SystemExit("STOP: 返回无 bvid；先人工核查账号再考虑重试")
    write_json(root / "publication.json", {"bvid": result["bvid"], "aid": result.get("aid")})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--video", required=True)
    p.add_argument("--cover", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--desc-file")
    p.add_argument("--desc", default="")
    p.add_argument("--tags", required=True)
    p.add_argument("--tid", type=int, default=21)
    p.add_argument("--source", required=True)
    p.add_argument("--cred", default=None)
    p.add_argument("--workdir", default=None)
    asyncio.run(run(p.parse_args()))
