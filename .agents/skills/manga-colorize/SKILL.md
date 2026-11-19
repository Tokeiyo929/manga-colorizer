---
name: manga-colorize
description: 黑白漫画 AI 上色流水线：ComicWalker 官方免费源抓取、sharky172 ONNX 引擎 1024 批量推理、白区救援+调色收尾层、子智能体目检 QC。凡用户提到 漫画上色/黑白漫画变彩色/给漫画页加色/漫画彩化/某页颜色不对要修/加新章节新页面，即使用本 skill——只要意图是给线稿或漫画批量上色就用，即使用户没说"漫画"二字。只用于个人学习，不分享不盈利。
---

# 漫画上色流水线

工具路径都相对本仓库根：`input/` 原稿、`output/` 各阶段产物、`vendor/` 引擎与调研源码、`tools/` 脚本。统一用仓库 venv：`venv/Scripts/python -I`（**全局 site-packages 是坏的**，缺依赖，别用）。

## 铁律（先读，血泪换来的）

1. **版权素材只抓官方免费源**（ComicWalker web_trial 等），约定只个人学习、不分享不盈利；盗版站不碰。
2. **识图一律派子智能体**，主会话不 Read 图片。主会话只跑数值断言（cv2 Lab 中位数、掩码覆盖率、像素 diff）。放大图存 `qc_rN/` 目录供子智能体和用户看。
3. **动手前先调研开源**——GitHub 找成熟项目对齐模式，不瞎摸索。本流水线的引擎和收尾层设计全部来自调研结论（vendor/ 里有源码留档）。
4. **生成模型当主画笔，确定性几何只配当调色修正层**。watershed/种子灌色当主画笔 = "数字填色事故图"（修 5 轮每轮修 A 坏 B）；打地鼠式补墙/断言是反模式，发现就停。

## 引擎定案（三方盲评 39.5 > 33.5 > 12.5）

主引擎 **sharky172/manga-light-colorizer**（HF，ONNX ~305MB，CC BY-NC-SA **禁商用**）：

```bash
venv/Scripts/python -I vendor/mlc/inference.py --input input/ --output_dir output/mlc_1024_full --infer-size 1024
```

- 1024 比 768 明显更锐；CPU ~50s/页，**批量放后台跑**（44 页 ~40 分钟）。
- 无空间 hint 输入，只有全局 wd14 文本向量（留空=禁用）。它油画质感好、网点→彩影、黑字白泡全保。
- 落败留档别走回头路：mc-v2+线稿回叠（`tools/colorize_v2_enhanced.py`，输出 `zh_color`）是能打的下限；Levin 色度扩散（`tools/levin_colorize.py`）种子驱动但色带化/文字染色；mc-v2+wedge-hint composite 事故。mc-v2 使用坑：`set_image` 签名是 `apply_denoise`/`denoise_sigma`；权重路径相对 cwd，批量脚本必须 `os.chdir(vendor)`。

## 流水线五步

### 1. 抓源（已有素材跳过）

`tools/fetch_kadocomi.py`。ComicWalker API：`/api/contents/details/work?workCode=KC_XXXXX_S` 拿集数 UUID → `/api/contents/viewer?episodeId=UUID&imageSizeType=width:1284` 拿图片清单；图片是 WebP + drmMode=xor，**drmHash 前 8 字节循环 XOR 全文件**即解。产出 `input/chNN_pMM.png`。

### 2. 判别原稿类型

先看 input 色彩分布：灰度线稿=从零上色；**已上色彩稿=重上色**，预期是"色偏校正"，QC 标准不同（对比的是"漂移"不是"有没有色"）。

### 3. 批量推理

见引擎命令，后台跑，数完文件数再进下一步。

### 4. 收尾层（必跑，不是可选）

`tools/mlc_finish.py`：white_rescue（纸白提纯+白衣冷偏中和）+ 调色修正（box/盆地/掩码拉向官方色板）。spec 格式、门控、三个案例研究见 **references/finish-layer.md**——写 jobs 前必读，尤其是"盲猜坐标必错"和"盆地泄漏就砍 spec"两条。

全量收尾：`venv/Scripts/python -I tools/mlc_finish.py --jobs jobs/paint_jobs_pilot.json --in-dir output/mlc_1024_full --out output/final_mlc_full`（不在 jobs 里的页面自动只跑 white_rescue；jobs 与本项目掩码留档在 `jobs/`，掩码路径用仓库相对路径，别引 D:\Temp——临时目录会丢）。

### 5. QC 抽检 + 报告

- **数值断言（主会话自己跑）**：页边亮像素中位数=纸白是否纯白；指定区域 Lab 中位数 vs 官方色板目标；raw vs finish 的像素 diff 定位收尾层改动量（改动集中在意料外区域=调色层出事）。
- **目检（派子智能体）**：对成品页+原稿+官彩参照（如有）快检五项——①纸白纯白（页内场景色偏可接受）②白衣无蓝染/脏染 ③色块伪影/网点染花 ④肤色自然暖 ⑤日文黑字白底未被染色。每页一行结论，最后 `VERDICT=PASS` 或 `FIX(项)`。
- 抽样覆盖各章节；被点名的页修复后必须复验，且只重跑该页（`--pages` 参数）。

## 官方色板（本项目作品）

色板不是通用规则——**每部作品开工时从官方彩页（封面/彩页）由子智能体采样**。本项目（《マキナさんのママならない日々》）实测：主角头发深蓝紫 `#453F6B`、皮肤 `#F8E9E2`、围裙粉 `#F8DCE6`/格纹深 `#CA9ABB` 浅 `#F6E4EE`、高领 `#3E3D5A`、男主衬衫 `#F5F2EF`、婴儿发 `#55453F`、奶瓶 `#BFE1F0`、墙 `#FAE7EE`。

## 调色两坑

- cv2 图是 **BGR**，色卡 hex 是 RGB，灌色前必须转（反置时 `#BFE1F0`→`#F0E1BF` 极难肉眼察觉）。
- darken 别用 colorsys HLS 提饱和——L 下降时 S 乘法会把粉白顶成艳桃红，**逐通道乘 0.82** 才安全。

## 模型原生弱点（收尾层管不了，如实告知用户）

暗部漩涡的油画涂抹感、白衣蓝绿染过重、头发网点残留点阵、无中生有的背景色块。用户在意某页时：单页换 HF Space `fffiloni/MangaNinja-demo`（gradio_client，本网络需代理）或人工修图。**别试图用收尾层补丁去治模型幻觉**——那是事故来源。

## 产出去向（可选）

成品进微信小程序看图器：页面图按 1.7MB/分包。上传/预览/分包铁律见 **references/weapp-subpackage.md**。
