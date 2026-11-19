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

## 数值验证模板

```python
out = cv2.imread('output/final_mlc_full/<页>.png')
lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB).astype(np.float64)
m = cv2.imread('<掩码>.png', cv2.IMREAD_GRAYSCALE) > 0
L, a, b = lab[...,0][m], lab[...,1][m], lab[...,2][m]
print(np.median(L), np.median(a), np.median(b))  # 对比目标色 Lab
```

hex→cv2 Lab 换算：L_cv2 = L*2.55、a_cv2 = a*0.5+128、b_cv2 = b*0.5+128（L∈[0,100]，a/b∈[-127,127]）。例：`#CA9ABB` ≈ cv2 L176 a140 b123。
