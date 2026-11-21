# 配音声线路线决策记录（2026-11-21）

> 中文配音版《マキナさんのママならない日々》视频（zh_robindh_rtl_full.mp4）的声音引擎选型过程。
> 结论先行：**女声=知更鸟 BVITS 2.3（维持现状），男声=GPT-SoVITS v2ProPlus 丹恒重训版（白菜工厂合集）**。
> 所有被否掉的路线和原因都在这里，证据音频保留在 output/video/tts_ab* 目录，避免以后重复踩坑。

## ✅ 现行方案

| 角色 | 引擎 | 模型 | 体积 |
|---|---|---|---|
| F 女声（马基娜/旁白） | Bert-VITS2 2.3 | E:/AIModels/bvits_models/robin（知更鸟 G_5800.pth） | 819MB |
| M 男声（爸爸/快递员/男孩） | GPT-SoVITS v2ProPlus | E:/AIModels/gsv_models/v2ProPlus/丹恒（白菜工厂星铁合集，e10 ckpt + s670 pth + 4 条情绪参考音频） | 291MB |

GSV 运行环境：E:/AIModels/gsv_venv（由 CosyVoice venv 复制 + torch 2.3.1 从 BVITS venv 拷贝）；底模 GPT_SoVITS/pretrained_models（s1v3.ckpt 149M + s2Gv2ProPlus.pth 191M + 声纹 sv ckpt 103M + chinese-hubert 181M，BERT 复用 BVITS 的 chinese-roberta）。

## ❌ 已否路线（按时间序）

### 1. 丹恒 BVITS v2.0 单角色包（原男声）
- **现状**：全片正在用，机械感重，用户否。
- **原因**：v2.0 老架构 + checkpoint 疑似没训透（G_0.pth），参数救不了模型质量。
- 证据：zh_robindh_rtl_full.mp4 男声段落。

### 2. CosyVoice2 零样本克隆男声（参考音频=男角色"原声"）
- **否决**：机器人感 + 完全没情感、"不像动漫"。
- **根因（最重要教训）**：参考音频 m_*.wav 本身是 **SBV2（阿井田茂 AIVM 模型）合成的日语**（tools/gen_zh_refs.py），不是真人声优——等于用合成音克隆合成音，双重失真。CosyVoice 平台本身没问题，是声源的问题。
- 证据：output/video/tts_ab/ab_compare.mp3（ref4/ref34/ref3 三种参考 × 3 句台词）。

### 3. 女声 BVITS 参数微调 A/B/C
- **否决**：三个版本听不出区别（用户实测）。
- **内容**：A=现状参数(sdp 0.2) / B=官方 webui 默认(sdp 0.5, noise_w 0.9) / C=B+情感预设+辅助文本(style_text)+微抖动。
- **原因**：知更鸟模型的韵律天花板由训练数据决定，推理参数改动量级不够。女声本身"有情感"，维持现状。
- 证据：output/video/tts_ab_f/ab_compare_f.mp3（6 句 × A/B/C）。

### 4. 原神 BVITS 2.2 全角色包（CyberWon/bv2-genshin，927MB）
- **否决**：用户明确不要原神声线（角色气质不符）。未试听即否，只有 config.json 残留（已删）。
- 备注：实测其 config 顶层 version=2.4 的 MiHoYo-20240527 分包在我们的 2.3 环境载不进（checkpoint 有 165 个 in_feature_net/bert_pre_proj 等 2.4 特有键）。

### 5. IndexTTS-2.5 大底座（B 站开源，权重约 6GB）
- **否决**：体积超预算（用户："6GB 也太大了，知更鸟 819MB 就能用"）。下载 200M 后停止，已清理。
- 技术备注：仓库在 E:/AIModels/index-tts（74M 代码，权重要从 HF IndexTeam/IndexTTS-2.5 拉）；能力确实对口（音色/情感解耦 + 8 维情感向量 + duration_factor 语速控制），如果以后预算允许可以复活。

### 6. BVITS 2.3 中文男声单角色包（公开渠道）
- **不存在**（两轮调研定论）：HF/ModelScope 上严格的 2.3 角色包只有女声/日语包；中文男声单角色包主要靠 AI Hub 社区网盘流通。
- 知更鸟同源（AI-Hobbyist 红血球 AE3803 训练）的**星铁全角色 BV2 男声包已全灭**：官方网盘 pan.ai-hobbyist.org 被劫持、HF 账号清空、整合包模型加密。唯一渠道=官方 QQ 群 704917458（人工）。

### 7. hoyoTTS（Genius-Society，593MB BV2 格式盲盒）
- **不赌**：单说话人但角色/性别都没标注，来源是红血球原神数据集（大概率原神声线）。有在线试听 studio（modelscope.cn/studios/Genius-Society/hoyoTTS），想赌再去。

### 8. APEX 男声包（MidD1Eye，百度网盘，提取码 apex）
- **备而未用**：15 角色 9 男声（枪战游戏声线），BV2 2.0 代际，需要手动百度网盘下载。专栏 cv27729259。

## 📌 调研副产品（可直接复用）

- **白菜工厂 GSV 合集** `aihobbyist/GPT-SoVITS_Model_Collection`（ModelScope，6186 下载）：星铁角色=v2ProPlus、原神/绝区零/明日方舟=v4，每 zip 含 ckpt+pth+**带情绪标注的中文参考音频**。直链格式：`https://modelscope.cn/api/v1/models/aihobbyist/GPT-SoVITS_Model_Collection/repo?Revision=master&FilePath=<url编码路径>`。男声候选：丹恒/瓦尔特/景元/罗刹/银枝/砂金/加拉赫/刃/男开拓者。
- GSV 各版本底模在 `AI-ModelScope/GPT-SoVITS`（41123 下载）有镜像，v2ProPlus 底模全套仅 620MB。
- BVITS 推理参数语义：sdp_ratio=韵律随机性（官方默认 0.5）、noise_scale=音色起伏、length_scale=语速；2.3 的 style_text 辅助文本要写"我好快乐！！！"这种强情感句，不能写指令词。

## ⚠️ 环境坑（重要）

1. **复制 venv 后 pip.exe 仍硬编码原 venv 的 python 路径**——`gsv_venv/Scripts/pip install` 实际打进了 CosyVoice venv（还把人家的 torch 升到 2.14 又卸了）。**必须用 `python -m pip`**。事后用 BVITS venv 的 torch 2.3.1 目录拷贝恢复（torch + torchgen + functorch 三个目录）。
2. curl -o 中文文件名在 Git Bash 下会写成 `__.zip`，下载一律用 ASCII 文件名再改名。
3. Bert-VITS2 推理必须用 E:/AIModels/Bert-VITS2/venv（train_venv 缺 vector_quantize_pytorch/sentencepiece）。
