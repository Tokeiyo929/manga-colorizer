# -*- coding: utf-8 -*-
"""重点页精修：调用 HuggingFace Space 上的 MangaNinja（CVPR 2025，参考图驱动上色）。

manga-colorization-v2 是全自动上色，跨页颜色一致性一般；对封面/名场面等重点页，
用 MangaNinja 给一张彩色参考图（官方彩图/封面截图/手涂一页）让效果大幅提升。

依赖:
  venv/Scripts/python -m pip install gradio_client

用法:
  venv/Scripts/python -I tools/hf_refine.py input/ch02_p001.png ref.jpg output/refined/ch02_p001.png

注意:
  - Space 直连 huggingface.co，本网络如超时需代理（HTTP_PROXY/HTTPS_PROXY），
    或改用 HF_ENDPOINT=https://hf-mirror.com 的镜像变量（gradio_client 认该变量）。
  - Space 的 API 签名可能变化，报错时先跑 --probe 打印接口定义再对应调整。
"""

import argparse
import pathlib
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SPACE = "fffiloni/MangaNinja-demo"


def probe(client):
    client.view_api(all_endpoints=True)


def refine(line_path: pathlib.Path, ref_path: pathlib.Path, out_path: pathlib.Path, client):
    result = client.predict(
        line_image=str(line_path),
        reference_image=str(ref_path),
        api_name="/process",  # 旧签名 /predict；以 view_api 输出为准
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(result, str) and result.startswith("http"):
        import urllib.request
        urllib.request.urlretrieve(result, out_path)
    else:
        import shutil
        tmp = pathlib.Path(result)
        if tmp.exists():
            shutil.copy(tmp, out_path)
        else:
            raise RuntimeError(f"未知返回类型: {type(result)} {result!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("line", nargs="?", help="线稿页 PNG")
    ap.add_argument("ref", nargs="?", help="彩色参考图")
    ap.add_argument("out", nargs="?", help="输出 PNG 路径")
    ap.add_argument("--probe", action="store_true", help="只打印 Space API 定义")
    args = ap.parse_args()

    from gradio_client import Client
    client = Client(SPACE)
    if args.probe:
        probe(client)
        return
    if not (args.line and args.ref and args.out):
        ap.error("需要 <line> <ref> <out> 三个参数")
    refine(pathlib.Path(args.line), pathlib.Path(args.ref), pathlib.Path(args.out), client)
    print(f"完成 -> {args.out}")


if __name__ == "__main__":
    main()
