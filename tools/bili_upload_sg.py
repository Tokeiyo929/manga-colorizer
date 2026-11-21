# -*- coding: utf-8 -*-
"""上传视频到 B 站（stream_gears 内核，替代过时的 bilibili-api VideoUploader；
后者 preupload 已被 B 站 404/406 拦截，2026-11-21 实测）。

  py -3.12 tools/bili_upload_sg.py --video X.mp4 --cover Y.jpg --title "T" \
      --desc-file d.txt --tags "a,b" --tid 47 --source URL

凭证复用 data/bili_cred.json（bili_login.py 扫码产物），经
stream_gears.login_by_web_cookies 转成其 cookies.json 格式。
搬运件 copyright=2 转载 + --source 溯源 + 简介署名。
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os_environ = __import__("os").environ
os_environ["NO_PROXY"] = "*"

from stream_gears import login_by_web_cookies, upload  # noqa: E402


async def run(a):
    root = Path(a.workdir).resolve() if a.workdir else Path(a.video).resolve().parent
    desc = Path(a.desc_file).read_text(encoding="utf-8-sig") if a.desc_file else a.desc
    if not a.source.startswith(("https://", "http://")) or not desc.strip():
        raise SystemExit("STOP: 需要原作来源 URL（--source）和署名简介（--desc-file/--desc）")

    cred_path = Path(a.cred or Path(__file__).resolve().parent.parent / "data" / "bili_cred.json")
    d = json.loads(cred_path.read_text(encoding="utf-8"))
    cookie_file = cred_path.with_name("bili_cookies_sg.json")
    ok = await asyncio.to_thread(
        login_by_web_cookies, d["sessdata"], d["bili_jct"], None, str(cookie_file))
    if not ok:
        raise SystemExit("STOP: stream_gears 登录校验失败（SESSDATA 可能过期，重跑 tools/bili_login.py）")
    print("登录校验通过:", cookie_file, flush=True)

    # upload 是阻塞 Rust 调用，丢线程池避免卡事件循环
    await asyncio.to_thread(
        upload,
        [str(Path(a.video).resolve())], str(cookie_file),
        a.title,
        tid=a.tid,
        tag=a.tags,
        copyright=2, source=a.source, desc=desc,
        cover=a.cover, no_reprint=0,
    )
    print("UPLOAD DONE（bvid 需到创作中心核实；stream_gears 不回传 bvid）")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--video", required=True)
    p.add_argument("--cover", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--desc-file", default=None)
    p.add_argument("--desc", default="")
    p.add_argument("--tags", required=True)
    p.add_argument("--tid", type=int, default=47)
    p.add_argument("--source", required=True)
    p.add_argument("--cred", default=None)
    p.add_argument("--workdir", default=None)
    asyncio.run(run(p.parse_args()))
