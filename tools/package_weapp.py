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

PKG_VIEWER_ASSETS = ROOT / "tools" / "assets" / "pkg_viewer"


def write_pkg_viewer(pkg_root: pathlib.Path, pkg: str):
    """每个分包内嵌一份阅读页：导航进分包页面会自动下载整个分包，
    同分包图片必定可读，绕开主包跨分包读资源的限制。"""
    for fname in ("viewer.js", "viewer.wxml", "viewer.wxss", "viewer.json"):
        text = (PKG_VIEWER_ASSETS / fname).read_text(encoding="utf-8")
        (pkg_root / fname).write_text(text.replace("__PKG__", pkg), encoding="utf-8")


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

    entries = []          # 全局清单（主包 data.js 用）
    pkg_pages = {}        # pkg -> 本分包页清单（分包内 data.js 用，路径相对分包根）
    pkg_starts = {}       # pkg -> 该分包第一页的全局序号
    pkg_sizes = {}        # pkg -> 累计字节
    pkg_no, cur_count, cur_bytes = 0, 0, 0
    budget = int(args.budget * 1024 * 1024)

    for gi, name in enumerate(pages):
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
        pkg_starts.setdefault(pkg, gi)
        pkg_pages.setdefault(pkg, []).append({
            "name": name, "orig": f"orig/{name}.jpg", "color": f"color/{name}.jpg",
        })
        entries.append({
            "name": name, "pkg": pkg,
            "orig": f"{pkg}/orig/{name}.jpg", "color": f"{pkg}/color/{name}.jpg",
        })
        print(f"{name}: orig {len(orig_data)//1024}KB + color {len(color_data)//1024}KB -> {pkg}")

    # 每个分包内嵌阅读页 + 自包含清单（导航进分包=自动下载分包；分包不 require 主包文件）
    n_pkgs = pkg_no + 1
    pkg_map = [{"pkg": f"pkg{i:02d}", "count": len(pkg_pages[f"pkg{i:02d}"])} for i in range(n_pkgs)]
    for i in range(n_pkgs):
        pkg = f"pkg{i:02d}"
        pkg_root = WEAPP / pkg
        write_pkg_viewer(pkg_root, pkg)
        manifest = {
            "total": len(entries),
            "start": pkg_starts[pkg],
            "pkgMap": pkg_map,
            "pages": pkg_pages[pkg],
        }
        (pkg_root / "data.js").write_text(
            "// 由 tools/package_weapp.py 生成，勿手改\n"
            + "module.exports = " + json.dumps(manifest, ensure_ascii=False) + ";\n",
            encoding="utf-8",
        )    # data.js
    data_lines = ",\n".join(
        '  {{name:"{name}", pkg:"{pkg}", orig:"{orig}", color:"{color}"}}'.format(**e)
        for e in entries
    )
    (WEAPP / "data.js").write_text(
        "// 由 tools/package_weapp.py 生成，勿手改\nmodule.exports = {pages: [\n" + data_lines + "\n]};\n",
        encoding="utf-8",
    )

    # app.json：主包=启动页，分包各自带阅读页；逐级预热下一个分包
    # （preloadRule 每处页面共享 2MB 限额，只够预热一个 ~1.7MB 的相邻分包）
    preload = {"pages/viewer/viewer": {"network": "all", "packages": ["pkg00"]}}
    for i in range(n_pkgs - 1):
        preload[f"pkg{i:02d}/viewer"] = {"network": "all", "packages": [f"pkg{i + 1:02d}"]}
    app_json = {
        "pages": ["pages/viewer/viewer"],
        "subPackages": [
            {"root": f"pkg{i:02d}", "pages": ["viewer"]} for i in range(n_pkgs)
        ],
        "preloadRule": preload,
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
