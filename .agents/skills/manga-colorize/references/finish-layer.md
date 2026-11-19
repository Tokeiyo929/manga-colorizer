# 收尾层 mlc_finish.py 详解

`tools/mlc_finish.py` = `white_rescue` + `palette_enforce` 两个纯函数，jobs 文件驱动。跑法：

```bash
venv/Scripts/python -I tools/mlc_finish.py --jobs <jobs.json> [--pages ch01_p001 ...] \
    --in-dir output/mlc_1024_full --out output/final_mlc_full
```

不在 jobs 里的页面自动只跑 white_rescue（`--rescue-only` 强制全部如此）。**jobs 里没有的页 job=None，取 palette 前要判空**（修过一次 NoneType 崩溃）。

## white_rescue（每页自动跑）

依据 vendor/manga-colorizer-mobai 的 white_rescue.dart（Apache-2.0）：

1. **纸白**：原稿灰度近白（L≥234）且连通页边 → 强制纯白（治模型暖偏/冷偏）。
2. **封闭近白（白衣）**：色度弱则拉回中性 + 冷偏支（只杀 b<128 蓝方向，b_cold≥8 全杀；总色度 C≥18 的强彩不碰，保留有意的浅彩）。门限来自 qc 实测（衬衫蓝染 b_cold 21-29），不是拍脑袋。

## jobs 文件格式

一行一条页任务；**种子坐标是 `[y, x]` 不是 [x, y]**（pbw 全链约定，写错位置种子就落到奇怪区域）：

```json
[{"page": "ch02_p004",
  "walls":  [{"box": "orig", "line": [x1,y1,x2,y2], "w": 9}],
  "grids":  [{"box": [x1,y1,x2,y2], "color": "#453F6B", "label": "发网", "step": 55}],
  "seeds":  [{"point": [y, x], "box": "orig", "color": "#453F6B", "label": "发-顶左"}],
  "palette": [ ...spec 见下... ]}]
```

- `walls`：人工补墙段。人物跨格压穿分格框/出血页导致分格不闭合时才补，**能不补就不补**。
- `seeds`/`grids`：供 pbw watershed 灌色出盆地（basin 掩码用）。标签含「肤」的种子会触发肤色扇区约束（仅 levin 引擎用）。

## palette spec 字段

区域四选一（可组合，掩码相加）+ 强度与门控：

| 字段 | 说明 |
|---|---|
| `box` / `boxes` | `[x1,y1,x2,y2]` 单框/多框 |
| `basins` | pbw 盆地标签列表（`basin_masks()` 现算） |
| `mask` | **预生成掩码 PNG 路径**（255=命中，原稿分辨率） |
| `color` / `strength` | 目标色 hex / 拉色强度 0-1 |
| `dilate` | 盆地膨胀 px（半调阴影格常在灌色可达区外，dilate 6-10 伸进去） |
| `keep_l` | true=纯拉色相不动亮度（防线条被提灰） |
| `hue_window` | `[lo,hi]` Lab 色相带（chroma>6 才动），防误伤皮肤/头发 |
| `min_l`/`max_l` | 输出 Lab L 门控 |
| `min_c`/`max_c` | 输出色度门控 |

实现细节：掩码 GaussianBlur σ6 羽化 → `m2=mask*strength` → Lab a/b 向目标插值；`keep_l` 为假时 L 再向目标 L 混 0.35。

## 三个案例研究（改 jobs 前必读）

### 案例 1：盲猜坐标必错 → 子智能体产掩码

p001 围裙主会话盲猜 box 三轮全偏（真位置 (476,755)-(819,925) 胸前弧形布，猜的 [560,620,1010,880] 落在皮肤/头发/背景上）。正确流程：

1. 派子智能体 Read 原稿+成品，肉眼看图定位区域 bbox、采样灰度带、找皮肤/杂物的排除 bbox。
2. 子智能体按「灰度带 + 多边形限制 + open/close 去碎片 + 剔除皮肤 bbox（宁少勿误染）」生成掩码 PNG，自检=轮廓叠加图逐张目检。
3. finish 用 `"mask": "D:/.../xxx.png"` 加载，数值断言验证（掩码内 Lab 中位数 → 目标色）。

**区域结构不是棋盘时单一灰度带必漏**：p001 围裙真实结构=浅底布+深色菱形+波浪阴影带三层，受光带菱形灰度 198-213 与阴影带 140-181 分居两带——最终按波浪分界线 y_step(x) 分区阈值（受光 T=213.5 / 过渡 T=205 / 阴影 T=181.5）才盖全。掩码与生成脚本留档 `jobs/ch01_p001_masks/`。

### 案例 2：盆地泄漏就砍 spec，别补墙

ch05_p002 头发盆地占页 13.8%、bbox 纵贯全页（种子落在连通区，跨分格框泄漏），把啤酒罐面板染成紫雾+气泡蓝渍。诊断方法：`basin_masks()` 后打印各盆地占页比 + 分带占比，>5% 的非背景盆地就可疑。**处置=直接砍掉该页这个 spec**（模型直出发色反而自然），不是加墙打补丁。

### 案例 3：门控阈值必须实测

拍脑袋 `max_l=150` 正好把 cv2 L≈150 的深格全杀掉（目标拉色完全没生效）。**对模型输出猜 Lab 会翻车**（输出 L 会漂移）。正确做法：先采样真实分布（p5/50/95），阈值卡在两类分布的间隙；能用**原稿灰度带**门控就更稳（原稿不会漂）。注意二值门控在 L 等值线上是硬边——如果硬边不贴合物体自然边界，改用掩码而不是门控。

### 案例 4：开源移植层 + GLM 固有色掩码（2026-11-20，四页盲评 68.75 → 82.8）

**移植来源**（调研报告结论，全 cv2/numpy 零训练）：Mobai0z0 `service.py`（同引擎同栈）→ 全局白平衡（纸白测偏置×0.65，clamp ±3.5）、主色相填充（`_DH_*` 常量逐参数移植：L 带窗口截尾均值收敛主色相簇，**不旋转自信像素**——实证旋转会把脸带黄绿）、色度保底（`_FLOOR_*`，孤立灰区不发明颜色）、留色白衣 L 压低 16；ColorComic `postprocessor.py`/`masks.py`（MIT）→ cel_flatten（墨线包围区 a/b 拉区域均值，渐变涂抹坍缩成平涂）、guided filter 收边（guide=原稿，ximgproc 缺失时双边兜底）、气泡/沟槽/墨线中性掩码。顺序：填充→保底→cel→guided→中性。

**三个回归与门控**（A/B 目检抓出来的，都是"宁少勿误染"）：
1. 气泡掩码把"被墨线围住的浅色皮肤"当气泡中和 → 白面具。门控：**输出块色度均值 ≥4 判为有意浅色，整块跳过**。
2. cel_flatten 区域均值被眼白/高光拖向中性 → 脸发灰。门控：**输出 L<235 的像素才进均值、才被拉**。
3. WB 在彩稿页把皮肤混进纸白采样 → 全局灰化。门控：偏置 clamp ±3.5 且 |偏置|≤0.2 不动；**彩稿输入（HSV 饱和度均值 ≥8）整体跳过 WB+enhance**——彩稿缺陷是色相漂移，归 palette 管。
4. 羽化 σ6 会吃光小掩码（虹膜 1.5k px）的强度 → **σ = clip(sqrt(area/π)/6, 1.5, 6)** 自适应。

**GLM 固有色掩码工作流**（治"发色漂移/银白发/发顶高光变橄榄块"，评分 +11~+17 的主贡献）：GLM 子智能体看原稿+输出 → 产 hair/eyes 掩码 PNG（原稿灰度带+输出 Lab 色相带联合定位+皮肤 bbox 剔除+组件审计，宁少勿误染）→ palette spec `{"mask": ..., "color": "#453F6B", "keep_l": true, "strength": 0.85}`。**keep_l=true 是关键**：高光保留亮度只拉色相，白色高光块自动变成"浅发色高光"，符合赛璐璐上色惯例。分角色拆 spec（女主蓝紫 vs 少年暖棕黑，从官彩封面采样定 hex）。

**网点点阵**：收尾层治不了（模型已把点画进彩图），必须 descreen 预处理+重推理。`tools/descreen_input.py`（FFDNet sigma25 默认）；密集暗部点阵（头发里）sigma25 无效，**sigma75 跑两遍**（点阵高频能量 −25%，墨线 −12%，净赚）。度量：发区掩码内高频亮度/色度能量 p50/p90。

**盲评 rubric**（绝对分，付费读者心态）：固有色/20 语义/15 结构/15 网点/10 纸白白衣/10 肤色/10 文字/10 观感/10。基线四页 68.75 → v4 82.8（descreen+掩码），系统性残留=模型原生（白高光→金发块、玻璃珠眼），收尾层别去碰。

## 数值验证模板

```python
out = cv2.imread('output/final_mlc_full/<页>.png')
lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB).astype(np.float64)
m = cv2.imread('<掩码>.png', cv2.IMREAD_GRAYSCALE) > 0
L, a, b = lab[...,0][m], lab[...,1][m], lab[...,2][m]
print(np.median(L), np.median(a), np.median(b))  # 对比目标色 Lab
```

hex→cv2 Lab 换算：L_cv2 = L*2.55、a_cv2 = a*0.5+128、b_cv2 = b*0.5+128（L∈[0,100]，a/b∈[-127,127]）。例：`#CA9ABB` ≈ cv2 L176 a140 b123。
