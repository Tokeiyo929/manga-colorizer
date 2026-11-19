# -*- coding: utf-8 -*-
"""把子智能体标注的部位点对 JSON 编译成 MangaNinja 的 point npy 矩阵。

npy 编码（与官方 test_cases/hz01_*.npy 一致）：512x512 uint8，非零值=点编号，
ref 与 main 两侧按相同编号配对。每页独立一对（ref 侧按页重编号）。

输入 JSON 格式：
  {"labels": [{"id":1,"label":"...","ref":[y,x],"ch02_p004":[y,x],"ch05_p002":[y,x]}, ...]}

用法: venv/Scripts/python -I tools/build_point_npy.py <labels.json> <输出目录>
"""
import json
import pathlib
import sys

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RES = 512


def build(points, path):
    m = np.zeros((RES, RES), dtype=np.uint8)
    for i, (y, x) in enumerate(points, 1):
        m[int(y), int(x)] = i
    np.save(path, m)
    print(f"{path.name}: {len(points)} 点")


def main():
    labels_path, out_dir = sys.argv[1], pathlib.Path(sys.argv[2])
    data = json.loads(open(labels_path, encoding="utf-8").read())
    out_dir.mkdir(parents=True, exist_ok=True)

    labels = data["labels"]
    # 找出所有页面字段（除 id/label/ref 外的 key）
    page_keys = [k for k in labels[0] if k not in ("id", "label", "ref")]
    for page in page_keys:
        pairs = []
        for lab in labels:
            ref_pt, main_pt = lab.get("ref"), lab.get(page)
            if ref_pt and main_pt:
                pairs.append((ref_pt, main_pt))
        # 重编号为连续 1..N，ref/main 两侧同编号配对
        build([p[0] for p in pairs], out_dir / f"ref_for_{page}.npy")
        build([p[1] for p in pairs], out_dir / f"{page}_main.npy")


if __name__ == "__main__":
    main()
