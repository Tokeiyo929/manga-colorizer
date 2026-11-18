# -*- coding: utf-8 -*-
"""把 input/ 原页 + output/colorized/ 上色结果打包进小程序分包。

- 每页产出两张 JPEG：原图(降采样) + 上色图(放大回同宽)
- 按 ~1.7MB/分包预算切分包：weapp/pkgN/{orig,color}/*.jpg + 占位页
- 生成 weapp/data.js（页面清单）和 weapp/app.json（subPackages 声明）

用法:
  venv/Scripts/python -I tools/package_weapp.py
  可选: --width 760 --quality 80 --budget 1.7
"""

import argparse
import io
import json
import pathlib
import shutil
import sys

from PIL import Image

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
WEAPP = ROOT / "weapp"

PLACEHOLDER_PAGE = {
    "index.js": "Page({});\n",
    "index.wxml": "<view/>\n",
    "index.json": '{"usingComponents":{}}\n',
    "index.wxss": "",
}


def jpeg_bytes(src: pathlib.Path, width: int, quality: int) -> bytes:
    im = Image.open(src).convert("RGB")
    if im.width != width:
        h = round(im.height * width / im.width)
        im = im.resize((width, h), Image.LANCZOS)  # 原图降采样 / 上色图(576宽)放大
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "input"))
    ap.add_argument("--colorized", default=str(ROOT / "output" / "colorized"))
    ap.add_argument("--width", type=int, default=760)
    ap.add_argument("--quality", type=int, default=80)
    ap.add_argument("--budget", type=float, default=1.7, help="每分包 MB 上限")
    args = ap.parse_args()

    pages = sorted(p.stem for p in pathlib.Path(args.colorized).glob("*.png"))
    if not pages:
        print("没有上色结果，先跑 tools/colorize_batch.py")
        sys.exit(1)

    # 清掉旧分包
    for old in WEAPP.glob("pkg*"):
        shutil.rmtree(old)

    entries = []          # 每页 {name, pkg, orig, color}
    pkg_sizes = {}        # pkg -> bytes
    pkg_no, cur_count, cur_bytes = 0, 0, 0
    budget = int(args.budget * 1024 * 1024)

    for name in pages:
        orig_data = jpeg_bytes(pathlib.Path(args.input) / f"{name}.png", args.width, args.quality)
        color_data = jpeg_bytes(pathlib.Path(args.colorized) / f"{name}.png", args.width, args.quality + 2)
        size = len(orig_data) + len(color_data)
        if cur_count and cur_bytes + size > budget:
            pkg_no += 1
            cur_count, cur_bytes = 0, 0
        pkg = f"pkg{pkg_no:02d}"
        pkg_root = WEAPP / pkg
        (pkg_root / "orig").mkdir(parents=True, exist_ok=True)
        (pkg_root / "color").mkdir(parents=True, exist_ok=True)
        (pkg_root / "orig" / f"{name}.jpg").write_bytes(orig_data)
        (pkg_root / "color" / f"{name}.jpg").write_bytes(color_data)
        cur_count += 1
        cur_bytes += size
        pkg_sizes[pkg] = cur_bytes
        entries.append({
            "name": name, "pkg": pkg,
            "orig": f"{pkg}/orig/{name}.jpg", "color": f"{pkg}/color/{name}.jpg",
        })
        print(f"{name}: orig {len(orig_data)//1024}KB + color {len(color_data)//1024}KB -> {pkg}")

    # 占位页（分包需要至少一个页面声明）
    n_pkgs = pkg_no + 1
    for i in range(n_pkgs):
        pkg_root = WEAPP / f"pkg{i:02d}"
        for fname, content in PLACEHOLDER_PAGE.items():
            (pkg_root / fname).write_text(content, encoding="utf-8")    # data.js
    data_lines = ",\n".join(
        '  {{name:"{name}", pkg:"{pkg}", orig:"{orig}", color:"{color}"}}'.format(**e)
        for e in entries
    )
    (WEAPP / "data.js").write_text(
        "// 由 tools/package_weapp.py 生成，勿手改\nmodule.exports = {pages: [\n" + data_lines + "\n]};\n",
        encoding="utf-8",
    )

    # app.json
    app_json = {
        "pages": ["pages/viewer/viewer"],
        "subPackages": [
            {"root": f"pkg{i:02d}", "pages": ["index"]} for i in range(n_pkgs)
        ],
        "window": {
            "navigationBarTitleText": "漫画上色预览",
            "navigationBarBackgroundColor": "#111111",
            "navigationBarTextStyle": "white",
            "backgroundColor": "#111111",
        },
        "lazyCodeLoading": "requiredComponents",
    }
    (WEAPP / "app.json").write_text(
        json.dumps(app_json, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    total = sum(pkg_sizes.values())
    print(f"\n{n_pkgs} 个分包 | {len(entries)} 页 | 共 {total/1048576:.1f}MB")
    for p in sorted(pkg_sizes):
        print(f"  {p}: {pkg_sizes[p]/1048576:.2f}MB")


if __name__ == "__main__":
    main()
