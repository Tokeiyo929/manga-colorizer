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
5. **参数改动必须带「不处理」对照臂 + 用户眼终审**。GLM 评审只能探瑕疵，不能判风格——2026-11-20 十臂扫描实证：9 组调参全负优化，唯一胜出的是"什么都不做"那臂。
6. **引擎渲染手感就是 ≤1 分钟/页约束下的风格天花板，别再找第二个引擎**。2026-11-20 四条路全部实测枪毙：①手搓后处理四轮（双边/调色板吸附/区域中值/双色档/直方图锚定/墨线压黑）——平涂结构做对了仍"不像官方"；②Style2Paints V4.5（GPU 13.8s/页，裸跑/掩码点/密集点三连败，密集点死于漫画线稿 trapped-ball 分不出区）；③MangaNinja+官方封面参考——用户判最差且 2-4 分/页违反原则；④现役引擎 wd14_embedding 语义入口——上游 inference.py 也硬编码全零禁用、无编码器权重，死路。调研留档：`output/style_sweep_*`、`output/flat_region_sweep*`、`output/s2p_test*`、`output/manganinja/`。

## 引擎

主引擎 **sharky172/manga-light-colorizer**（= Mobai0z0 的 v6 权重，HF ONNX ~305MB，CC BY-NC-SA **禁商用**；三方盲评 39.5 > zh_color 33.5 > Levin 12.5 后定案）。同引擎同栈的 Mobai0z0 Python 实现（`vendor/manga-colorizer-mobai/tool/colorizer_service/service.py`）是收尾层移植富矿——公式和门控参数全在它的 `docs/architecture.zh.md`。

## 两条生产原则

1. **GLM 视觉是一等公民**：区域识别、掩码生产、QC 判断、调色 spec 全由 GLM 子智能体看图产出（围裙/头发/眼睛掩码都是这么来的）；确定性代码只做数学。
2. **单页生产分钟以内**：descreen 秒级 + 引擎 CPU ~50s + 收尾秒级。违反的方案（本地 6GB 扩散、分钟级重绘式引擎）只配当"单页 HF Space 救火"，不当量产引擎。

## 流水线六步

### 1. 抓源（已有素材跳过）

`tools/fetch_kadocomi.py`。ComicWalker API：`/api/contents/details/work?workCode=KC_XXXXX_S` 拿集数 UUID → `/api/contents/viewer?episodeId=UUID&imageSizeType=width:1284` 拿图片清单；图片是 WebP + drmMode=xor，**drmHash 前 8 字节循环 XOR 全文件**即解。产出 `input/chNN_pMM.png`。

### 2. 判别原稿类型

先看 input 色彩分布：灰度线稿=从零上色；**已上色彩稿=官方原图即成品**——收尾层 preserve 模式直接采用原稿彩图（只做页边纸白清理），引擎输出弃用（重上色必然漂移，官方色就是标准答案）。

### 3. FFDNet 去网点预处理（必跑）

`tools/descreen_input.py`（FFDNet sigma=25，CPU 秒级/页）→ `input_descreen/`。**去噪强度是网点彩影的第一杠杆**；密集半调页（头发暗区点阵）用 sigma75 跑两遍（点阵能量 −25%，墨线只软 −12%，净赚）。引擎吃去网点后的灰度。

### 4. 批量推理

```bash
venv/Scripts/python -I vendor/mlc/inference.py --input input_descreen/ --output_dir output/mlc_1024_descreen --infer-size 1024
```

1024 比 768 明显更锐；CPU ~50s/页，**批量放后台跑**（44 页 ~40 分钟）。引擎输入是灰度+SAM 空间特征+1024 维 wd14 语义向量（现全零=禁用；这是潜在的全局色调条件化入口）。落败留档别走回头路：mc-v2+线稿回叠是能打的下限；Levin 扩散色带化/文字染色；mc-v2+wedge-hint composite 事故。mc-v2 坑：`set_image` 签名是 `apply_denoise`/`denoise_sigma`；权重相对 cwd 必须 `os.chdir(vendor)`。

### 5. 收尾层（必跑，不是可选）

`tools/mlc_finish.py` = white_rescue（WB+纸白+白衣救援）+ **开源移植层**（主色相填充/色度保底/cel 平涂/guided filter 收边/气泡沟槽中性，2026-11-20 调研自 Mobai0z0+ColorComic 移植，全 cv2 秒级）+ palette 调色（box/盆地/**GLM 掩码**拉固有色）。spec 格式、门控、四个案例研究见 **references/finish-layer.md**——写 jobs 前必读。

```bash
venv/Scripts/python -I tools/mlc_finish.py --jobs jobs/paint_jobs_pilot.json \
    --in-dir output/mlc_1024_descreen --gray-dir input_descreen --out output/final_mlc_v6
```

### 6. QC 抽检 + 报告

- **数值断言（主会话自己跑）**：掩码区 Lab 中位数 vs 目标色；页边纸白；高频色度能量（网点点阵残留度量）；raw vs finish 像素 diff 定位改动落点。
- **目检（派子智能体）**：快检八项 rubric——固有色/20 语义/15 结构/15 网点/10 纸白白衣/10 肤色/10 文字/10 观感/10，按"付费读者心态"打绝对分。**读图纪律：每实例 ≤12 张、别读存量图**（历史图片 >32 会拒绝服务）。
- 抽样覆盖各章节；被点名的页修复后必须复验，且只重跑该页。

## 官方色板（本项目作品）

色板不是通用规则——**每部作品开工时从官方彩页（封面/彩页）由子智能体采样**。本项目（《マキナさんのママならない日々》）实测：主角头发深蓝紫 `#453F6B`、皮肤 `#F8E9E2`、围裙粉 `#F8DCE6`/格纹深 `#CA9ABB` 浅 `#F6E4EE`、高领 `#3E3D5A`、男主衬衫 `#F5F2EF`、婴儿发 `#55453F`、奶瓶 `#BFE1F0`、墙 `#FAE7EE`。

## 调色两坑

- cv2 图是 **BGR**，色卡 hex 是 RGB，灌色前必须转（反置时 `#BFE1F0`→`#F0E1BF` 极难肉眼察觉）。
- darken 别用 colorsys HLS 提饱和——L 下降时 S 乘法会把粉白顶成艳桃红，**逐通道乘 0.82** 才安全。

## 模型原生弱点（收尾层管不了，如实告知用户）

暗部漩涡的油画涂抹感、白衣蓝绿染过重、头发网点残留点阵、无中生有的背景色块。用户在意某页时：单页换 HF Space `fffiloni/MangaNinja-demo`（gradio_client，本网络需代理）或人工修图。**别试图用收尾层补丁去治模型幻觉**——那是事故来源。

## 产出去向（可选）

成品进微信小程序看图器：页面图按 1.7MB/分包。上传/预览/分包铁律见 **references/weapp-subpackage.md**。
