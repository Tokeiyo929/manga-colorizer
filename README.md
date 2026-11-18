# manga-colorizer

黑白漫画 AI 上色流水线（个人学习用，不做分享、不盈利）。

## 流水线

```
input/  （你自行准备的漫画页图，不入库）
   │
   ├─ tools/preprocess.py        统一尺寸/命名排序
   │
   ├─ tools/colorize_batch.py    manga-colorization-v2 批量上色（本地 GPU/CPU）
   │
   ├─ tools/hf_refine.py         重点页走 HF Space (MangaNinja) 精修
   │
   ├─ tools/package_weapp.py     产物打包进小程序资源目录
   │
   └─ ci/upload-miniprogram.js   miniprogram-ci 上传体验版（复用 outfit-scorer 密钥）
```

## 素材来源约定

- `input/` 里的页面图由使用者自行合法获取（正版书扫描/截图），本仓库不包含、不抓取任何盗版资源。
- 上色结果仅存本地 / 仅上传体验版供本人查看，**不公开传播**。

## 硬件

- GTX 1050 Ti 4GB：manga-colorization-v2 轻量模型可跑；MangaNinja 本地需 6GB+，走 HF Space API。

## 用法

（搭建中，随进度补充）
