# -*- coding: utf-8 -*-
"""MangaNinja 本地批量上色（4G 显存适配版）。

基于 vendor/manga-ninja/infer.py 改造：
- fp16 加载 + enable_model_cpu_offload()（1050 Ti 4G）
- 整页漫画等比 pad 到 512 方形（infer.py 是直接拉伸变形），输出裁回再放大
- 输入黑白页（pipeline 内部 lineart detector 提线稿），参考图=官方彩色封面

用法:
  venv/Scripts/python -I tools/manganinja_colorize.py --pages ch01_p001 ch02_p004
  venv/Scripts/python -I tools/manganinja_colorize.py --all --steps 30
"""
import argparse
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
MN = ROOT / "vendor" / "manga-ninja"
sys.path.insert(0, str(MN))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import torch
from PIL import Image

CKPT = MN / "checkpoints"


def pad_to_square(img: Image.Image, res=512):
    """等比缩放 + 居中 pad 到方形；返回 (pad 图, 裁回参数)。"""
    w, h = img.size
    scale = res / max(w, h)
    nw, nh = round(w * scale), round(h * scale)
    resized = img.resize((nw, nh), Image.LANCZOS).convert("RGB")
    canvas = Image.new("RGB", (res, res), (255, 255, 255))
    left, top = (res - nw) // 2, (res - nh) // 2
    canvas.paste(resized, (left, top))
    return canvas, (left, top, nw, nh)


def crop_pad_region(pil_img: Image.Image, box):
    left, top, nw, nh = box
    return pil_img.crop((left, top, left + nw, top + nh))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", nargs="*", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--input", default=str(ROOT / "input"))
    ap.add_argument("--output", default=str(ROOT / "output" / "manganinja"))
    ap.add_argument("--ref", default=str(ROOT / "ref_cover.jpg"), help="参考彩图")
    ap.add_argument("--steps", type=int, default=50)
    ap.add_argument("--guidance-ref", type=float, default=9.0)
    ap.add_argument("--guidance-point", type=float, default=15.0)
    ap.add_argument("--points-dir", default=None, help="点色 npy 目录（ref_for_<page>.npy + <page>_main.npy）")
    args = ap.parse_args()

    from inference.manganinjia_pipeline import MangaNinjiaPipeline
    from src.annotator.lineart import BatchLineartDetector
    from src.models.mutual_self_attention_multi_scale import ReferenceAttentionControl
    from src.models.refunet_2d_condition import RefUNet2DConditionModel
    from src.models.unet_2d_condition import UNet2DConditionModel
    from src.point_network import PointNet
    from diffusers import AutoencoderKL, ControlNetModel, DDIMScheduler
    from transformers import CLIPTokenizer, CLIPTextModel, CLIPVisionModelWithProjection

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"设备: {device}", flush=True)
    os.chdir(MN)

    preprocessor = BatchLineartDetector(str(CKPT / "models" / "Annotators"))
    preprocessor.to(device, dtype=torch.float32)

    sd_path = str(CKPT / "StableDiffusion")
    noise_scheduler = DDIMScheduler.from_pretrained(sd_path, subfolder="scheduler")
    vae = AutoencoderKL.from_pretrained(
        sd_path, subfolder="vae", torch_dtype=torch.float16
    )
    unet_kw = dict(low_cpu_mem_usage=False, ignore_mismatched_sizes=True)
    denoising_unet = UNet2DConditionModel.from_pretrained(
        sd_path, subfolder="unet", torch_dtype=torch.float16, **unet_kw
    )
    reference_unet = RefUNet2DConditionModel.from_pretrained(
        sd_path, subfolder="unet", torch_dtype=torch.float16, **unet_kw
    )
    clip_path = str(CKPT / "models" / "clip-vit-large-patch14")
    tok = CLIPTokenizer.from_pretrained(clip_path)
    text_enc = CLIPTextModel.from_pretrained(clip_path, torch_dtype=torch.float16)
    img_enc = CLIPVisionModelWithProjection.from_pretrained(clip_path, torch_dtype=torch.float16)
    controlnet = ControlNetModel.from_pretrained(
        CKPT / "models" / "control_v11p_sd15_lineart",
        variant="fp16", torch_dtype=torch.float16, **unet_kw
    )
    controlnet.load_state_dict(
        torch.load(CKPT / "MangaNinjia" / "controlnet.pth", map_location="cpu"),
        strict=False,
    )
    point_net = PointNet()
    point_net.load_state_dict(
        torch.load(CKPT / "MangaNinjia" / "point_net.pth", map_location="cpu"), strict=False
    )
    reference_unet.load_state_dict(
        torch.load(CKPT / "MangaNinjia" / "reference_unet.pth", map_location="cpu"),
        strict=False,
    )
    denoising_unet.load_state_dict(
        torch.load(CKPT / "MangaNinjia" / "denoising_unet.pth", map_location="cpu"),
        strict=False,
    )

    pipe = MangaNinjiaPipeline(
        reference_unet=reference_unet,
        controlnet=controlnet,
        denoising_unet=denoising_unet,
        vae=vae,
        refnet_tokenizer=tok,
        refnet_text_encoder=text_enc,
        refnet_image_encoder=img_enc,
        controlnet_tokenizer=tok,
        controlnet_text_encoder=text_enc,
        controlnet_image_encoder=img_enc,
        scheduler=noise_scheduler,
        point_net=point_net,
    )
    # fp16 + 分时 offload：同一时刻只有一个大组件驻留 4G 显存
    pipe = pipe.to(device=device, dtype=torch.float16)
    try:
        pipe.enable_model_cpu_offload()
        print("已启用 model_cpu_offload", flush=True)
    except Exception as e:
        print(f"offload 不可用({e})，按全驻显存跑", flush=True)

    names = (
        sorted(p.stem for p in pathlib.Path(args.input).glob("*.png"))
        if args.all else args.pages
    )
    out_dir = pathlib.Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    ref_image = Image.open(args.ref).convert("RGB").resize((512, 512), Image.LANCZOS)
    matrix = np.zeros((512, 512), dtype=np.uint8)
    points_dir = pathlib.Path(args.points_dir) if args.points_dir else None

    t0 = time.time()
    for i, name in enumerate(names, 1):
        out_path = out_dir / f"{name}.png"
        if out_path.exists():
            print(f"[{i}/{len(names)}] 跳过(已存在): {name}")
            continue
        src = Image.open(pathlib.Path(args.input) / f"{name}.png").convert("RGB")
        orig_size = src.size
        pad_img, box = pad_to_square(src, 512)

        # 点色：优先读该页的点对 npy，否则传零矩阵（无点引导）
        ref_npy = points_dir / f"ref_for_{name}.npy" if points_dir else None
        main_npy = points_dir / f"{name}_main.npy" if points_dir else None
        if ref_npy and ref_npy.exists() and main_npy and main_npy.exists():
            point_ref = torch.from_numpy(np.load(ref_npy)).unsqueeze(0).unsqueeze(0)
            point_main = torch.from_numpy(np.load(main_npy)).unsqueeze(0).unsqueeze(0)
        else:
            point_ref = torch.from_numpy(matrix).unsqueeze(0).unsqueeze(0)
            point_main = point_ref.clone()

        gen = torch.manual_seed(0)
        with torch.no_grad():
            pipe_out = pipe(
                False, ref_image, pad_img, pad_img,
                denosing_steps=args.steps,
                processing_res=512,
                match_input_res=False,
                batch_size=1,
                show_progress_bar=False,
                guidance_scale_ref=args.guidance_ref,
                guidance_scale_point=args.guidance_point,
                preprocessor=preprocessor,
                generator=gen,
                point_ref=point_ref,
                point_main=point_main,
            )
        colored = pipe_out.img_pil
        # 裁掉 pad 留白 -> 放大回原页尺寸
        result = crop_pad_region(colored, box).resize(orig_size, Image.LANCZOS)
        result.save(out_path)
        print(f"[{i}/{len(names)}] {name} ok | 累计 {time.time()-t0:.0f}s", flush=True)

    print(f"完成 -> {out_dir}", flush=True)


if __name__ == "__main__":
    main()
