# -*- coding: utf-8 -*-
"""给 fp16 转换时丢失 metadata 的 safetensors 文件补 {"format": "pt"}。

transformers/diffusers 的 from_pretrained 会检查 safetensors header 的
metadata["format"]，缺失会 AttributeError。读入 -> 带 metadata 重写。

用法: venv/Scripts/python -I tools/fix_st_metadata.py <file1> <file2> ...
"""
import sys

from safetensors.torch import load_file, save_file

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

for path in sys.argv[1:]:
    sd = load_file(path)
    save_file(sd, path, metadata={"format": "pt"})
    print("fixed:", path)
