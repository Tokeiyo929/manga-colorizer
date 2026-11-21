# 死路全记录（每一版都试过什么、为什么不选）

> 2026-11-20 整理。**定版 = raw 引擎底 + AnimeGANv3 Hayao 2D 化 → `output/final_v1_animegan/`（44 页，用户拍板）**。
> 每条死路写清：做法 → 结果（数值/盲评/用户原话）→ 否决原因 → 留档位置。图在 `docs/dead_ends_imgs/`。
> 配套证据：`.agents/skills/manga-colorize/SKILL.md`（选型定案）、`references/finish-layer.md`（收尾层定稿与案例）、`tools/`、`jobs/` 全部脚本保留可复跑。

---

## 一、上色引擎选型期（2026-11-19 ~ 11-20，定案前）

三方盲评（同一批页，同评分规则）：**mlc 引擎 39.5 > zh_color 33.5 > Levin 12.5**，就此定案主引擎 = sharky172/manga-light-colorizer（Mobai0z0 v6 权重的 ONNX 版）。

### 1. Levin 色度扩散上色 —— 12.5 分，垫底
- 做法：`tools/levin_colorize.py`，经典「Colorization using Optimization」的 Python 移植（Mobai0z0 Dart 引擎同源），肤色扇区约束、种子驱动。
- 结果：扩散解在无种子区出**色带（banding）**；文字/小元素被扩散染色；盲评 12.5。
- 否决原因：色带化不可接受；封闭区依赖人工种子，量产不可行。
- 留档：`tools/levin_colorize.py`。

### 2. zh_color 引擎 —— 33.5 分，次优
- 做法：另一套开源上色引擎同批对比。
- 结果：整体可用但手感不如 mlc（细节发灰、色彩命中不稳），33.5 vs 39.5。
- 否决原因：盲评直接分胜负。
- 留档：skill references 定案记录。

### 3. MangaNinja + 官方封面参考 —— 用户判最差
- 做法：`tools/manganinja_colorize.py`（4G 显存适配版），官方彩页作参考图驱动角色色。
- 结果：用户盲评**最差，2-4 分/页**；且推理速度违反「单页分钟以内」铁律。
- 否决原因：参考图驱动在该引擎下色彩命中漂移大；速度不达标。
- 留档：`tools/manganinja_colorize.py`、`output/manganinja_run2.log`。

### 4. mc-v2 生成器 + wedge-hint composite —— 事故弃用
- 做法：qweasdd mc-v2 Generator 直出上色；后试 wedge（楔形）hint 提示、与线稿回叠合成。
- 结果：mc-v2+线稿回叠是**能打的下限**（保底方案）；但 `mc-v2+wedge-hint composite` 出合成事故（画面结构错乱）弃用。mc-v2 坑：`set_image` 签名是 `apply_denoise`/`denoise_sigma`；权重相对 cwd 必须 `os.chdir(vendor)`。
- 否决原因：上限不如 mlc 引擎，只留作 fallback 思路。
- 留档：`tools/mc_finetune.py`（微调尝试，45 对监督，中止）、`tools/wedge_hint_colorize.py`。

### 5. wd14 语义入口 —— 上游死代码
- 做法：想用引擎的 1024 维 wd14 语义向量做全局色调条件化。
- 结果：上游 `inference.py` **硬编码全零禁用**、无编码器权重可下——入口是死的。
- 否决原因：无权重，工程不可达。
- 留档：SKILL.md「引擎渲染手感」节。

### 6. Style2Paints V4.5 直跑 —— 三连败
- 做法：`tools/s2p_pointed_run.py`（掩码点驱动）、`tools/s2p_dense_points.py`（密集点）跑 V4.5；GPU 13.8s/页。
- 结果：裸跑、掩码点、密集点**三连败**。密集点死于漫画线稿 trapped-ball 分不出区域（网点线稿拓扑乱）。
- 否决原因：质量不行 + GPU 依赖超预算（量产走 CPU）。
- 留档：`tools/s2p_*.py`。

### 7. ColorMNet —— 调研试跑
- 做法：`tools/test_colormnet.py` + `colormnet_prefetch.py`（权重预取）。
- 结果：试跑后未采用（对比现役引擎无优势）。
- 留档：脚本在，试跑产物已清理。

### 8. 其他单点尝试
- `tools/paint_by_watershed.py`：数字油画式分水岭灌色（Krita Colorize Mask 同源）——盆地掩码工具化保留（供 finish 层用），没当主引擎。
- `tools/l_preserve.py`：L 通道保留实验——思路并入引擎用法（引擎只管 ab）。
- `tools/hf_refine.py`：HF Space 单页救火路线——只当应急，不进量产。

---

## 二、后处理「净化/cel 化」家族 —— 四轮全部否决（本项目最大死路）

**核心教训：这漫画的味道在网点/扫描质感里，任何往「纯净 cel 块」方向收的处理都毁味道。**

### 9. cel_v2 双边平涂 + 双阶硬量化
- 做法：`tools/cel_v2_test.py`，双边滤波平涂基底 + 墨线包围区双阶硬量化（2D 赛璐璐化）。
- 图：处理后（右）vs 现役（左）——色块「干净」了但质感没了：
![cel_v2](dead_ends_imgs/cel_v2_vs_final.png)
- 否决原因：盲评输 no-op。

### 10. flat_region 区域中值平涂（V4 式）5 档 sweep
- 做法：`tools/flat_region_test.py`，墨线围区 + 区域中值填充，5 档参数 sweep（01-05）。
- 图：五档 sweep（每档都比原版「平」但都不像官方）：
![flat_region](dead_ends_imgs/flat_region_sweep.png)
- 否决原因：四轮迭代用户始终判原版最好。

### 11. 配对 3D LUT + RGF 压平两件套
- 做法：`tools/lut_rgf_test.py`，引擎↔官方页像素对拟合配对 3D LUT + 手写 RGF（guided 迭代）压平。
- 结果：LUT 拟合对官方页有改善，但 RGF 压平 again 毁质感。
- 否决原因：与全家同罪。图未留档（依赖的中间目录已清理，脚本可复跑）。

### 12. 手搓后处理四轮（终版收尾层的前身）
- 做法：双边/调色板吸附/区域中值/双色档/直方图锚定/墨线压黑的组合拳四轮迭代。
- 结果：平涂结构做对了，仍「不像官方」。
- 否决原因：盲评不过 → 这条线的可用部分被吸收进 `tools/mlc_finish.py`（white_rescue + 开源移植层），纯净化部分枪毙。

### 13. S2P V4.5 refine 链移植（三次否决中的第三次实证）
- 做法：`tools/s2p_refine_test.py` 四臂——base / guided filter×4 / 5-tap 草图感知各向异性平滑×64（sparse）/ l0Smooth 半程+直方图锚定（flat）。
- 图：四臂对比（ch02_p005）：
![s2p_refine](dead_ends_imgs/s2p_refine_arms.png)
- 结果：sparse 臂数值弥散 -20~25%（纸面最优），**用户看图判 base 最好**。
- 否决原因：数值指标赢≠用户赢（第三次独立验证）。
- 事故注脚：首版实现把邻域值拼接而非差值，3,716,220 个权重全负 → NaN → 全黑图，修后方有上述结果。

---

## 三、EBMC 参考上色（2026-11-20，本次终审否决）

- 做法：Keiser41/Example_Based_Manga_Colorization，`tools/ebmc_colorize.py`；参考图提 color_vector → ColorUNet 出 ab；LAB 精确色卡（`jobs/ebmc_color_card2.png`，围裙粉回读 a/b=141/121 与官方一致）。
- **事故 A：权重用错**。`074000_gray.pt` 吃灰度照片，喂线稿输出全灰（围裙 ab=[130,130] 零色度）——当时没验数值直接给用户出图，浪费一轮审图。换 `116000_sketch.pt` 才正常：
![EBMC gray 事故](dead_ends_imgs/ebmc_gray_weight_grayout.png)
- **事故 B：色卡三坑**。BGR/RGB 手抄反色（第一版色卡「粉」块实为薰衣草紫）；cv2 浮点 LAB a/b 用 ±127 而 uint8 用 +128；skimage 对 int 输入 img_as_float 重标度（L=95 被压到 0.37 全黑）。最终 skimage 显式 float64 中转解决。
- **终审对比**（sketch 权重 + 正确色卡，左 v10 右 EBMC）：
![EBMC vs v10](dead_ends_imgs/ebmc_sketch_vs_v10.png)
- 数值：全页颜色覆盖 27.6% 反超 v10（15%），但围裙色相失控（a/b=[135,136] vs 官方 [141,121]，ΔE≈16）——ColorUNet 是端到端网络，参考图只给色彩倾向，不能逐块指挥。
- 否决原因：用户一字「比 v10 差多了」。端到端重上色引擎整体否决。

---

## 四、v8 → v10 盲评迭代线（每步都赢，终审整体输）

时间线：v6 盲评 90.2 达标 → v8/v9/v10 继续打磨 → 用户终审「最初版最好」，全弃。

### 14. v8：enhance 移植层门控修复
- 做法：修「finish 层 gate 读错判据」（引擎输出恒彩色→灰页误判→enhance 层自 v2 起静默失效）后，ablation 发现 enhance port 层在非 palette 页反而加脏（chroma 3.65→1.31，-64%），改为只在 palette 引导页启用（盲评 10:0 胜 v7）；`--no-cold2` 消融开关；raw 引擎底恢复生产（盲评+像素 diff 确认 raw base == 最初版观感）。
- 结局：作为 v6.5 改进保留，后被终审一并弃（原理上无害，但「最初版」即 raw base）。

### 15. v9：AnimeGAN 风格整形 + 自适应重钉
- 做法：`tools/v9_batch.py` + `tools/animegan_pass_test.py`，AnimeGANv3 Hayao 当「风格整形滤镜」套在上色成品上；huehist/pinkmap（`jobs/huehist_v9.py`、`pinkmap_v9.py`）自适应重钉。
- 结局：**AnimeGAN 2D 化被用户接受并进定版**（这是唯一从迭代线幸存的部分）；重钉部分弃。

### 16. v10：发色重钉 + 围裙残差重上色 —— 主弃件
- 做法 A：夜班子智能体补 ch02-05 共 23 页发色掩码，`tools/v10_hair_gap.py` 以 ΔE>12 门控重钉（ROLE_COLOR hero=#453F6B / boy=#55453F，REPIN strength 0.6 / l_mix 0.55 / feather 2.5）。
- 做法 B：围裙 5 臂盲评定残差映射 k0.8（a/b = 目标中位 + 0.8×残差，L 不动），16 页重上色（`tools/v10_batch.py`、`jobs/apron_calib_v10*.py`）。
- 图：三联演进（v9 → v10 初版 → v10 终版）：
![v10 演进](dead_ends_imgs/v10_evolution.png)
- 5 臂盲评（围裙重上色法选型）：残差 k0.8 胜；硬拉 keep_l 次之；分位数映射出**粉色横纹**弃；LAB 全量化最差；共同缺陷是灰白兜头染不上。图未留档（`jobs/apron_calib_v10.py` 可复跑）。
- 空掩码验证：ch03_p002/ch05_p011 掩码为空=验证「围裙该页不可见」的合法占位（扫描曾把「母亲出现」误计「围裙页」19 页）。
- **终审**（左最初版+2D化 右 v10+2D化，用户判左胜）：
![定版依据](dead_ends_imgs/final_v1_vs_v10.png)
- 否决原因：单步盲评全赢，用户整体终审判最初版。**单步优化叠加 ≠ 整体更好**。

---

## 五、诊断与修复线（工具留档，主线暂停非死路）

### 17. 色彩纯度诊断 → 定位「脏在墨线邻带」
- `tools/color_purity_diag.py`：块内部不脏（a/b std 2.0-3.3 vs 官方 3.1/3.3），脏在**墨线邻带**（dispersion 5.8/6.1 vs 官方 2.2/3.2）。修复途中踩坑：lab 裁剪错位、陈旧变量覆盖、anchor 越界。

### 18. 渗色/串色热点定位 —— 主线暂停
- `tools/bleed_diag.py`（指标被纸白主导 23%，弃）→ `tools/bleed_hotspots.py`（自动热点+放大 3 倍 QC 条，可复启）：
![渗色热点](dead_ends_imgs/bleed_hotspots_unfinished.png)
- 状态：v10 定版后此线暂停；热点坐标与脚本留档。

### 19. 发缝/gapfix 修复族
- `jobs/apply_gapfix_v2.py` + probe 族（flood/ring/zoom/diag）：ch03_p002 婴儿发缝填补、掩码缺口修复迭代数轮。属 v10 内部迭代，随 v10 弃但探针脚本留档。

### 20. ch04 特殊管线（descreen 三级 + 气泡合成 + 字形恢复）
- 密集网点页 sigma75 两遍 descreen（点阵能量 -25%，墨线只软 -12%）+ 气泡内墨迹从原始原稿恢复 + 字形修复——**这条是成功线**，进 v6 收尾层定案，见 finish-layer.md。

---

## 六、工程踩坑速查（不是死路，是坑位表）

| 坑 | 现象 | 正解 |
|---|---|---|
| skimage LAB int 输入 | L=95 输出全黑 | 显式 `np.float64` |
| cv2 浮点 LAB 标度 | a/b 全乱 | 浮点用 ±127，uint8 用 +128 偏移 |
| BGR/RGB 手抄 | 色卡「粉」变薰衣草 | 一律 LAB 中转，不手抄 RGB |
| EBMC 权重命名 | 线稿喂 gray 版全灰 | 074000_gray=灰度照片，116000_sketch=线稿 |
| 新引擎先出图 | 全灰图浪费用户审图轮 | 先验数值（掩码区 LAB 中位、色度占比）再出图 |
| finish gate 判据 | 灰页误判彩页，enhance 静默失效 v2-v5 | 判据必须取自原稿 sat |
| floodFill 哨兵 255 | 外域本就 255，填充不可见 | 用 128 |
| Lab↔BGR 往返 ±1 | 全页 50% 误报 | diff 用 Δ>3 起步 |
| kumiko + numpy2 | LSD shape 变化 scalar index 炸 | reshape(-1,1,4)（vendor 已 patch） |
| AnimeGAN 池化 | 非 16 倍数崩 | H,W 先截到 16 倍数 |
| 数值指标 | 盲评赢但用户输（×4） | 终审以用户为准 |

---

## 七、2026-11-20 已删产物（约 1.1G，含重出方法）

- `output/final_mlc_v8|v9|v10|v10_base`（迭代成品 372M）——管线脚本在，可重出
- `output/mlc_1024_raw`（raw 引擎底 99M）——`tools/mlc_finish.py --no-enhance --no-preserve --no-cold2` 路径重出
- `output/_abl_v8raw`、`output/v1_animegan`、`output/animegan_pass_*`、`output/apron_recolor_*`、`output/soft_recolor_*`、`output/s2p_refine_*`、`output/colormnet_test`、`output/ebmc_*`（中间/死路产物）
- `jobs/_preview`（审图 156M，代表图已提取 `docs/dead_ends_imgs/`）、`jobs/mc_finetune_out|_data`（268M）、`jobs/qc_batch`、`jobs/ch*_p*_masks`（GLM 掩码 ~100M，恢复需重跑掩码任务）
- `vendor/` 死路权重与克隆 4.7G：`ebmc-weights|ebmc-code`（EBMC）、`colormnet-comfy`、`manga-image-translator`（选了 mokuro）、`manga-colorization-v2`（zh_color）、`manga-ninja`、`mc-v2-weights|mc-v2-code`（权重/仓库可重新克隆，mc_finetune.py 复跑前需先克隆回）
- **保留**：`input*`（源素材）、`output/final_v1_animegan`（定版 44 页）、`output/panels`（分镜裁切 137 个）、`output/ocr_texts`（对话 OCR/翻译，动画工程素材）、全部脚本；`vendor/` 在用件 = mlc 引擎、animeganv3、kumiko、manga-colorizer-mobai、ColorComic、exp-manga-colorization、mc-v1-train
