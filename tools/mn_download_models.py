# -*- coding: utf-8 -*-
"""MangaNinja 模型下载器（磁盘受限版）。

策略：
- 大 ckpt 用「流式下载→内存→转 fp16→落盘」，磁盘峰值 = fp16 体积
- hf 走 hf-mirror.com，SD1.5 走 modelscope 直链
- 目标目录 manga-ninja/checkpoints/{StableDiffusion,models,MangaNinjia}

用法: venv/Scripts/python -I tools/mn_download_models.py
"""
import io
import json
import pathlib
import sys

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CKPT = pathlib.Path(__file__).resolve().parent.parent / "vendor" / "manga-ninja" / "checkpoints"
HF = "https://hf-mirror.com"
MS = "https://modelscope.cn/api/v1/models/AI-ModelScope/stable-diffusion-v1-5/repo"


def download(url, dst, convert_fp16=False, safetensors_fp16=False):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        print(f"跳过(已存在): {dst.name}")
        return
    print(f"下载 {dst.name} ...", flush=True)
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        if not convert_fp16 and not safetensors_fp16:
            done = 0
            with open(dst, "wb") as f:
                for chunk in r.iter_content(1 << 22):
                    f.write(chunk)
                    done += len(chunk)
                    if total and done % (100 << 22) < (1 << 22):
                        print(f"  {dst.name}: {done/1e9:.2f}/{total/1e9:.2f}GB", flush=True)
        elif safetensors_fp16:
            # safetensors 流入内存 → fp16 → 落盘（磁盘峰值=fp16）
            buf = io.BytesIO()
            done = 0
            for chunk in r.iter_content(1 << 22):
                buf.write(chunk)
                done += len(chunk)
                if total and done % (200 << 22) < (1 << 22):
                    print(f"  {dst.name}: {done/1e9:.2f}/{total/1e9:.2f}GB (内存)", flush=True)
            import torch
            from safetensors.torch import load as st_load, save_file

            sd = st_load(buf.getvalue())
            sd = {k: v.half() if v.is_floating_point() else v for k, v in sd.items()}
            save_file(sd, str(dst))
            del buf, sd
        else:
            # torch ckpt 流入内存 → 转 fp16 → 落盘
            buf = io.BytesIO()
            done = 0
            for chunk in r.iter_content(1 << 22):
                buf.write(chunk)
                done += len(chunk)
                if total and done % (200 << 22) < (1 << 22):
                    print(f"  {dst.name}: {done/1e9:.2f}/{total/1e9:.2f}GB (内存)", flush=True)
            import torch

            sd = torch.load(buf, map_location="cpu", weights_only=True)
            sd = {k: v.half() if v.is_floating_point() else v for k, v in sd.items()}
            torch.save(sd, dst)
            del buf, sd
    print(f"完成: {dst.name} -> {dst.stat().st_size/1e9:.2f}GB", flush=True)


def main():
    # 1) SD1.5：镜像只有 fp32；unet/vae 走「内存转 fp16」落盘为无 variant 名，
    #    加载时 torch_dtype=fp16 即可（denoising_unet.pth 会全量覆盖 unet 权重）
    for fp, conv in [
        ("unet/config.json", False),
        ("unet/diffusion_pytorch_model.safetensors", True),
        ("vae/config.json", False),
        ("vae/diffusion_pytorch_model.safetensors", True),
        ("scheduler/scheduler_config.json", False),
    ]:
        kind = "safetensors_fp16" if conv else False
        download(f"{MS}?FilePath={fp}", CKPT / "StableDiffusion" / fp, safetensors_fp16=kind)

    # 2) CLIP vision+text encoder：safetensors 流入内存转 fp16 落盘（省 0.85G）
    download(f"{HF}/openai/clip-vit-large-patch14/resolve/main/model.safetensors",
             CKPT / "models" / "clip-vit-large-patch14" / "model.safetensors",
             safetensors_fp16=True)
    for small in ["config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
                  "vocab.json", "merges.txt", "preprocessor_config.json"]:
        download(f"{HF}/openai/clip-vit-large-patch14/resolve/main/{small}",
                 CKPT / "models" / "clip-vit-large-patch14" / small)

    # 3) ControlNet lineart fp16
    download(f"{HF}/lllyasviel/control_v11p_sd15_lineart/resolve/main/diffusion_pytorch_model.fp16.safetensors",
             CKPT / "models" / "control_v11p_sd15_lineart" / "diffusion_pytorch_model.fp16.safetensors")
    download(f"{HF}/lllyasviel/control_v11p_sd15_lineart/resolve/main/config.json",
             CKPT / "models" / "control_v11p_sd15_lineart" / "config.json")

    # 4) lineart annotator
    download(f"{HF}/lllyasviel/Annotators/resolve/main/sk_model.pth",
             CKPT / "models" / "Annotators" / "sk_model.pth")

    # 5) MangaNinjia 4 ckpt：fp32 流式 → fp16 落盘（省 4.2G 磁盘）
    for name in ["point_net.pth", "controlnet.pth", "denoising_unet.pth", "reference_unet.pth"]:
        download(f"{HF}/Johanan0528/MangaNinjia/resolve/main/{name}",
                 CKPT / "MangaNinjia" / name, convert_fp16=True)

    print("全部模型就绪 ->", CKPT)


if __name__ == "__main__":
    main()
