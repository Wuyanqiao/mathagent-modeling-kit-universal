# 数学建模竞赛 专用图表代码范例

适用于数学建模竞赛（国赛/美赛/MathorCup/统计建模等）。包含收敛曲线、灵敏度分析、Pareto 前沿、雷达图、甘特图、网络路径等竞赛高频图表。
所有范例假设已执行 `from _utils.plot_utils import setup_style, save_fig, auto_legend, PALETTE, COLORS, _lighten; setup_style()`。

⚠ **图例位置规则**：使用 `auto_legend(ax)` 按真实数据、填充带和标注占用选择位置。安全的原位置优先保留，图内其他位置也放不下才移到测量后的紧凑顶部/右侧区域；不随机选位置、不默认固定顶部栏或横向撑满。不要把 `loc='best'` 当作已经完成遮挡验证，也不因图例面积大但实际不遮挡而强制移动。
⚠ **标注边界规则**：`ax.annotate` 的 `xytext` 不要超出 `ax.get_xlim()/get_ylim()` 范围。`plot_utils._clamp_texts_to_axes` 会在 savefig 时自动裁剪超出的标注，但最好从源头避免。

**配方默认使用新出版接口**：多面板共享系列用 `consolidate_shared_legends`，随机试验用 `uncertainty_band`，新图用 `set_paper_placement` 声明最终宽度，带字热力图用 `draw_vector_heatmap`，数据范围和轴线分别用 `dynamic_limits` / `declutter_axes`。这些是布局与可读性约定，不改变用户选定的色系。

**旧片段现代化覆盖规则（复制任何下方配方时强制执行）**：本文件保留了部分早期 `ax.legend(loc='best')`、
`fig.tight_layout()` 和 `inset_axes` 示例用于展示图型语法，它们不是成品版式。落地脚本必须把单轴图例换成
`auto_legend`，把多面板重复图例换成 `consolidate_shared_legends`；多面板/边际分布/inset/colorbar 使用
`layout='constrained'` + GridSpec 专用区域，不再调用 `tight_layout()`。同一 panel 若已有 inset、统计框、
图例中的任意一个，第二个覆盖层必须移到专用区域。对数轴跨多个 decade 时只保留每 decade 的 2、5
次刻度。白色 `bbox` 只能改善对比度，不能盖住曲线或数据点。配方里的旧调用与本段冲突时，以本段为准。

⛔⛔ **图内标注只准「数值」或「短锚点标签」—— 不许写说明与结论**（`figure_check.sh` 的「图内标注体检」闸**进退出码**，违规必须改）

**分界线：给东西【起名】放行，【下判断】拦掉。** 阐述、口径、结论写进图前后的正文；caption 只留简短图名。

| ✅ 放行 | ❌ 违规 |
|---|---|
| `8188.06`、`45%`、`-0.5 pp` | `全区间贴死下限 → ROI 始终绑定`（结论+箭头） |
| `1007 张`、`3271 元`、`30 人` | `因此最优解取 8 个点`（含「因此」） |
| `n=30`、`ROI=3.0`、`p<0.001` | `题给 $B$=500000 元 → 在图右`（导读） |
| `45%\n(9/20)`（多行数值） | 任何成句的话（有句号/分号） |
| 公式 `$\eta_{\rm struct}$`、`$q^*$=0.47` | `样本仅 530 条，说明高估`（含「说明」） |
| panel 标号 `a` `b` `c`（不加框不加句点） | 数据来源、口径备注、结论陈述 |
| **短锚点标签**：`最优解`、`预算绑定区`、`ROI 下限 3.0`、`肘部拐点 $k$=8`、`膝点 $B^\ast\approx$3.2 万元`、`Youden: J=0.42, θ*=0.31`、`加权 R²=0.87 / RMSE=1.2` | `最优解 · 收敛区间 · 预算上限 3271 元`（**单个虽短，堆在一起仍是文字块**；只留能定位对象的一个，其余移入正文） |
| `边际 GMV/人\n0.12 → 0.03 元`（箭头在行中=数值区间） | `末两检查点 差 0.001\n→ 200k 时隙已收敛`（箭头在行首=推导） |

**短锚点标签的放行判据**（`figure_text_budget.py` 里 `is_short_anchor`）：

- ≤45 显示宽 & ≤3 行 & 汉字总数 ≤12
- 每行「有数字」**或**「汉字 ≤5」（无数字的长中文行 = 叙述句的签名）
- 无结论/因果词（`始终 / 因此 / 可见 / 表明 / 须 / 劣 / 全落在 / 不可行` 等）
- 无中文逗号、分号、冒号、句号、问叹号；括号内不得藏完整中文解释
- 箭头不在行首、后面不紧跟中文
- 同一行最多一段「有中文但无数字」的片段（防多标签堆叠）
- `cn(...)`、`panel(...)` 等包装调用仍按最终显示文字检查，不能绕过

⛔ **为什么留这一档**：阈值线不说明是什么线、最优点不标是最优点，图就没法读了 ——
Nature 正刊也这么标。实测 17 个真实工作区 523 处违规里 **335 处（64%）是这类合法标签**，
一律拦掉会逼 AI 把图删成残图（那是另一种违规，anti-broken 检查会抓）。

⛔ **改判据前先跑自测**：`python _utils/figure_text_budget.py --selftest`（56 项，全过才算对）。

**第二档：轴标签 / 标题 / 图例系列名 / 刻度标签 —— 允许有文字，但 ≤18 汉字且不许有句号分号**

`set_xlabel` / `set_ylabel` / `set_title` / `suptitle` / `legend(title=)` / `label=` / `set_xticklabels`
这些是图的必备构件（**图例尤其不能省**，少了它读者分不清哪条线是哪条），但不能拿来塞说明：

```python
# ❌ 违规：把口径说明塞进轴标签（宽 70）
ax.set_xlabel('相对 baseline 的改进百分比 (%，右为更优；误差棒为两端 95% CI 的保守组合)')

# ✅ 合规：轴标签只写「量名（单位）」，口径写进论文正文
ax.set_xlabel('相对改进（%）')
```

✅ 放行样例：`迭代次数`、`峰值冲击力 $F_{peak}$ (体重倍数 BW)`、`假阳性率 FPR (1 - 特异度)`

⛔ **18 汉字这个上限是量出来的，不是拍的**：25 个真实工作区 `set_xlabel` n=491 中位 15、
P95=36 显示宽；`label=` n=476 中位 12、P95=24。定在 36 显示宽只抓尾部 5%，
正常的"轴名 + 单位 + 口径括注"全部放行。

⛔ **换 API 绕不过去**：闸同时扫 `plt.text` / `plt.figtext` / `AnchoredText` /
`bar_label(labels=)`，以及"先赋值给变量再传"「列表 + 循环取值」这类间接写法
（实测 13 条规避路径已全部堵住）。

**想说明"这条线是什么"→ 用图例，不要在线旁边写字：**

```python
# ❌ 违规：判据线旁边写说明
ax.axhline(3.0, ls='--'); ax.text(x, 3.0, 'ROI 阈值线', fontsize=7)

# ✅ 合规：线的语义进图例，图上只留数值
ax.axhline(3.0, ls='--', lw=0.8, color=COLORS['grid'], label='ROI 阈值 3.0')
ax.text(x_right, 3.0, '3.0', fontsize=7, va='bottom', ha='right')
auto_legend(ax, frameon=False)
```

⛔ **`fig.text` 只用于 panel 编号**（`fig.text(0.012, 0.965, 'a', fontweight='bold')`）。
实测 25 个工作区的 `fig.text` 中位显示宽 **69**（≈35 汉字）、64% 是成句长文 ——
它画在画布底部，正好压住 x 轴标签（实测 44 处）。

⛔ **别靠引擎兜底。** `plot_utils` 会检测文字与曲线/点/箭头/柱边界，以及图例与数据/文字的
渲染后冲突，但密集场景仍可能没有合法空位；保存失败时必须减字或重构 GridSpec，不能反复缩字号。
**源头不写字，比任何算法都有效。**

★ 砍掉图内文字**不会掉分**：对 94 张真实竞赛图逐图核对的结论是
「高分图与平庸图的差距在多 panel / 判据线 / 不确定性 / 图型丰富度，**不在图内文字多少**」。
要提信息量就加 panel、加判据线、加置信带，不要加字。

## ⛔⛔ 抄本文件代码前必读：`figsize` 按「长宽比档位」收窄（不是一刀切）

**下面各配方里写的 `figsize=(9,5)` / `(10,8)` / `(12,5)` 等值只是排版占位，照抄会翻车。**
竞赛论文单栏正文宽仅约 **6.5in**：原生画到 10in，插进论文被缩到 **0.53** →
刻度 8.5pt 变 **4.5pt**、数据线 lw0.6 变 **0.32pt** → 肉眼就是"坐标轴糊成一团、线条发虚"
（实测翻车案例：国赛 A 题 `fig_q4_snapshots`，同篇 13 张图有 7 张犯此病）。

**⛔ 不是"一律 ≤7.2"** —— `fig_include_size.py` 按长宽比 `r=高/宽` 分档给上页宽度，
**原生宽要贴着该档的上页显示宽写**，抄配方时按下表换：

| 图型（长宽比档位） | 上页只显示 | 照这个写 |
|---|---|---|
| 单 panel 折线/柱/散点（横图 r≤0.8） | 5.53in | `figsize=(6.0, 3.8)` |
| 1×2 横排（横图 r≤0.8） | 5.53in | `figsize=(6.0, 2.8)` |
| **2×2 多 panel（近方图 0.8<r≤1.2）** | **4.55in** | **`figsize=(5.0, 4.9)`** |
| **等比例几何图 `set_aspect('equal')`（近方）** | **4.55in** | **`figsize=(5.0, 4.8)`** |
| 横向长条 barh/甘特（多为偏竖 r>1.2） | 3.25in | `figsize=(3.6, 高度按条数算)` |

⛔ **最容易踩：2×2 和等比例几何图是「近方图」，只能给 5.0in 左右。** 写 7.2in 看着不大，
实际仍被缩到 **0.63** → 刻度 8.5pt 变 5.4pt，白改（`figure_check.sh` 的分档闸会抓）。
矢量图**略放大无害**，怕的只有"原生远大于上页显示宽"。

配套下限（缩放后才不糊）：**数据线 `lw≥0.9`、刻度字号 ≥8pt、轴标签 ≥9pt**。
**多 panel 共用 colorbar ⛔ 必须用 gridspec 的 `cax=`，不能用 `ax=axes`** ——
`save_fig` 内部无条件跑 `tight_layout`，会把 `ax=axes` 预留的空间算掉、面板压到 colorbar 上
（调 `fraction`/`pad` 治不了，实测过）。写法见 `figure_style_guide.md` 的「多 panel 共用 colorbar」节。
单 panel 用 `fig.colorbar(sm, ax=ax, fraction=0.046, pad=0.03)` 没问题。

⛔ **要更多信息量就"加 panel 密度"，绝不要"把画布摊大"** —— 画布越大缩得越狠，字反而越小。
（`figure_check.sh` 有「原生画布尺寸体检」闸会抓 >7.5in 并算出上页字号，别等它报。）

---

## 1. 收敛曲线对比图

**场景**：多算法迭代优化过程对比，展示收敛速度和最终目标值。优化类问题必备。
**要点**：本文方法用粗线+填充区域突出、其他方法用细线+低透明度、终点数值标注用 smart_labels 防重叠、收敛点箭头标注。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()

np.random.seed(42)
iters = np.arange(0, 501, 5)
methods = {
    '遗传算法 (GA)': 100*np.exp(-0.008*iters) + 5 + np.random.normal(0,0.5,len(iters))*0.5,
    '粒子群 (PSO)': 100*np.exp(-0.012*iters) + 3 + np.random.normal(0,0.4,len(iters))*0.5,
    '模拟退火 (SA)': 100*np.exp(-0.006*iters) + 8 + np.random.normal(0,0.6,len(iters))*0.5,
    '本文算法': 100*np.exp(-0.018*iters) + 1.5 + np.random.normal(0,0.2,len(iters))*0.3,
}

fig, ax = plt.subplots(figsize=(7, 4.5))
ax.grid(True, linestyle='--', alpha=0.15, color=COLORS['grid']); ax.set_axisbelow(True)

_end_xs, _end_ys, _end_texts, _end_colors = [], [], [], []
for i, (name, vals) in enumerate(methods.items()):
    lw = 2.5 if '本文' in name else 1.5
    alpha = 1.0 if '本文' in name else 0.55
    ax.plot(iters, vals, color=PALETTE[i], linewidth=lw, label=name, alpha=alpha, zorder=3)
    _end_xs.append(iters[-1]); _end_ys.append(vals[-1])
    _end_texts.append(f'{vals[-1]:.1f}'); _end_colors.append(PALETTE[i])
# ★ 终点标注用 smart_labels 防重叠
from _utils.plot_utils import save_fig, smart_labels
smart_labels(ax, _end_xs, _end_ys, _end_texts, colors=_end_colors, fontsize=8, offset=(8, 0))

# 本文算法的下方填充区域（强调单独）
ours = methods['本文算法']
ax.fill_between(iters, ours, alpha=0.10, color=PALETTE[3], linewidth=0, zorder=1)

# 收敛点标注：best-so-far 的相对变化 |Δf| / max(|f|, eps) 连续 PATIENCE 个记录点都低于 REL_TOL 才算收敛。
# ⛔ 不用绝对阈值（目标值在 1e6 量级时 |Δ|<0.15 永远不成立）；找不到就不标，不能用 argmax 兜底。
#    按 best-so-far 判：带噪声的原曲线本身一直在抖；最大化问题改用 np.maximum.accumulate。
REL_TOL, PATIENCE = 1e-3, 5
best_so_far = np.minimum.accumulate(ours)
rel = np.abs(np.diff(best_so_far)) / np.maximum(np.abs(best_so_far[1:]), np.finfo(float).eps)
calm = rel < REL_TOL
conv_idx = None
for k in range(len(calm) - PATIENCE + 1):
    if calm[k:k + PATIENCE].all():
        conv_idx = k              # 从第 k 个记录点起，之后连续 PATIENCE 步相对变化都 < REL_TOL
        break
if conv_idx is not None:
    ax.annotate('收敛点', xy=(iters[conv_idx], ours[conv_idx]),
                xytext=(iters[conv_idx]+60, ours[conv_idx]+12),
                fontsize=10, color=COLORS['down'], fontweight='bold',
                arrowprops=dict(arrowstyle='->', color=COLORS['down'], lw=1.5), zorder=5)
    ax.scatter([iters[conv_idx]], [ours[conv_idx]], color=COLORS['down'], s=50, zorder=5, edgecolors='white')

ax.set_xlabel('迭代次数', fontsize=11); ax.set_ylabel('目标函数值', fontsize=11)
# ★ 同时测量图例与数据、注释的实际边界；无安全角落时自动建立图外区域
from _utils.plot_utils import auto_legend
auto_legend(ax, frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9)
ax.set_xlim(0, 550)   # 右侧给终点数值标签留位：只留 20 个单位时，放大到印刷字号后标签被拉回压线
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
save_fig(fig, 'figures/fig_convergence.pdf')
```

**⚠ 收敛曲线定制生成注意事项：**
```python
# 1. 终点数值标注用 smart_labels()，多条曲线终点值接近时自动推开防重叠
# 2. 收敛点标注箭头要指向曲线的拐点区域，方向朝空白处
# 3. 本文算法的填充区域 alpha 用 0.10（太深会遮挡其他曲线）
# 4. 不根据“曲线大概往哪走”猜图例位置；统一交给 auto_legend 实测数据与文字占用。
# 5. 曲线数 >4 条时，考虑本文方法用粗线 alpha=1.0 突出，其他用细线 alpha=0.55 降低视觉权重
# 6. 标注文字不要和图例重叠（标注放在曲线空白处，图例在另一侧）
# 7. 收敛点用相对阈值（|Δf|/|f|）+ 连续 PATIENCE 代判定；判不出来就不标"收敛点"，不能拿第 1 代兜底
```

**图例位置选择辅助函数：**
```python
# 根据数据分布选择图例位置（不要硬编码 'upper right'）
# 对于收敛曲线等场景的图表：
def smart_legend_loc(ax):
    """根据数据分布自动选择图例位置"""
    # 简单方案：直接用 matplotlib 的 best
    ax.legend(loc='best', frameon=False, edgecolor='#DDD', fontsize=9)
    # 如果 best 不够好的话可以把图例移到图外
    # ax.legend(bbox_to_anchor=(1.02, 1), loc='upper left', frameon=False, fontsize=9)
```

---

## 2. 灵敏度图（Tornado / Sensitivity）

**场景**：参数灵敏度分析，展示各参数对目标函数的正负影响幅度。优化/决策类问题必备。
**要点**：双向水平条形图、淡色填充+原色边框、按影响幅度排序、数值标签左右分列、基准线标注。

```python
import numpy as np, matplotlib.pyplot as plt
import matplotlib.colors as mc
import colorsys
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

params = ['学习率 η', '批量 B', '种群大小 N', '交叉概率 Pc', '变异概率 Pm', '初始温度 T₀']
# 【示例数据】参数取低值 / 高值时目标函数的相对变化（%）。符号按实际结果填：
#   反向影响的参数（取高值反而让目标下降，如下面的 Pm）low 为正、high 为负，同样要画出来。
low_impact = np.array([-12.1, -8.5, -6.4, -5.2, 3.8, -2.1])
high_impact = np.array([15.3, 7.2, 5.9, 4.8, -3.1, 1.8])

# 按影响幅度（两端之差的绝对值）排序
total_range = np.abs(high_impact - low_impact)
sort_idx = np.argsort(total_range)
params = [params[i] for i in sort_idx]
low_impact, high_impact = low_impact[sort_idx], high_impact[sort_idx]
total_range = total_range[sort_idx]
max_range = total_range.max() if total_range.max() > 0 else 1

# ★ 两种情景用不同色系（颜色表示"参数取高/低值"，条的方向由变化量的实际符号决定）
color_pos = '#5B8DB8'   # 蓝色系（参数取高值）
color_neg = '#D4896A'   # 橙色系（参数取低值）

n = len(params)
_fig_h = max(3, n * 0.7 + 1.2)
fig, ax = plt.subplots(figsize=(8, _fig_h))
y = np.arange(n)

ax.grid(axis='x', alpha=0.12, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

# ★ 交替行背景
for i in range(n):
    if i % 2 == 0:
        ax.axhspan(y[i] - 0.4, y[i] + 0.4, alpha=0.03, color=PALETTE[0], zorder=0)

# ★ 条形（淡色填充 + 原色边框，颜色深浅映射影响幅度比例）
max_abs = max(abs(low_impact).max(), abs(high_impact).max())
for i in range(n):
    intensity = total_range[i] / max_range if max_range > 0 else 0.5
    lighten_amt = 0.5 * (1 - intensity)

    # ⛔ 两端都画、按实际符号定方向：反向影响（高值→负、低值→正）的参数也必须整行画出；
    #    两端同号（非单调影响）时上下各占半行，避免长条把短条盖住
    same_side = low_impact[i] * high_impact[i] > 0
    margin = max_abs * 0.05
    for val, base_c, dy in ((high_impact[i], color_pos, 0.13), (low_impact[i], color_neg, -0.13)):
        if val == 0:
            continue
        c = _lighten(base_c, lighten_amt)
        yy, hh = (y[i] + dy, 0.26) if same_side else (y[i], 0.52)
        ax.barh(yy, val, height=hh,
                color=_lighten(c, 0.3), edgecolor=c, linewidth=1.3, zorder=3)
        # 数值标签：贴条末端外侧，正值在右、负值在左
        ax.text(val + (margin if val > 0 else -margin), yy, f'{val:+.1f}%',
                va='center', ha='left' if val > 0 else 'right', fontsize=8.5, fontweight='bold',
                color=_lighten(base_c, lighten_amt * 0.5))

    # 连接线（两端分居基准线两侧时）
    if low_impact[i] * high_impact[i] < 0:
        ax.plot([low_impact[i], high_impact[i]], [y[i], y[i]],
                color=COLORS['ref_line'], linewidth=0.5, zorder=1, alpha=0.4)

# 基准线 + 标注
ax.axvline(0, color=COLORS['text'], linewidth=1.0, zorder=2)
ax.text(max_abs * 0.02, n - 0.4, '基准值', ha='left', va='bottom', fontsize=8,   # 贴在基准线右侧，居中会被 x=0 线穿过
        color=COLORS['ref_line'],
        bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                  edgecolor=COLORS['grid'], alpha=0.85))

ax.set_yticks(y); ax.set_yticklabels(params, fontsize=10)
ax.set_xlabel('目标函数变化 (%)', fontsize=11)
xlim_max = max_abs * 1.35
ax.set_xlim(-xlim_max, xlim_max)
ax.set_ylim(-1.0, n + 0.2)   # 顶部给"基准值"留位置（画在轴外会被拉回轴内、压到基准线上）
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)

# 情景图例（不要写"右=参数增大/左=参数减小"：反向影响的参数正好相反）
from matplotlib.patches import Patch
from _utils.plot_utils import auto_legend
auto_legend(ax, frameon=False, fontsize=8.5, handles=[
    Patch(facecolor=_lighten(color_pos, 0.3), edgecolor=color_pos, label='参数取高值'),
    Patch(facecolor=_lighten(color_neg, 0.3), edgecolor=color_neg, label='参数取低值')])
fig.tight_layout()
save_fig(fig, 'figures/fig_tornado.pdf')
```

**⚠ 灵敏度图定制生成注意事项：**
```python
# 1. xlim 对称留出 35% 空间（max_abs * 1.35），给数值标签留够空间
# 2. 数值标签紧贴数值条末端（max_abs * 0.05），不要用固定像素偏移
# 3. 正负值标签分别左右对齐：正值 ha='left'，负值 ha='right'
# 4. 参数名过长（>8字）时缩小字号 fontsize=8.5 或用缩写
# 5. 参数数量 >8 时自适应高度 _fig_h = max(3, n * 0.7 + 1.2)
# 6. 高值/低值两端都要画、方向按实际符号：反向影响（高值→目标下降）和两端同号的参数不能整行漏掉；
#    颜色区分"取高值/取低值"情景，排序用 |high - low|
```

---

## 3. Pareto 前沿图

**场景**：多目标优化的非支配解集展示，标注极端点、膝点解；可行域与非可行解。多目标优化问题必备。
**要点**：可行域浅色填充、Pareto 前沿粗实线、极端解用不同 marker、方向箭头+"优化方向"标识。

```python
import numpy as np, matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
np.random.seed(42)

# Pareto 前沿数据
t = np.linspace(0, 1, 80)
pareto_f1 = 0.8 + 4.8 * t          # 目标1：农业产量（标准化）
pareto_f2 = 4.5 - 4.0 * t**0.7     # 目标2：缺水缺口

fig, ax = plt.subplots(figsize=(7, 6))

# 可行域填充（Pareto 前沿上方）
ax.fill_between(pareto_f1, pareto_f2, 5.5, alpha=0.12, color=PALETTE[0], zorder=0)
ax.text(3.2, 3.5, '可行域', fontsize=13, color=PALETTE[0], fontweight='bold', alpha=0.5)
ax.text(1.5, 1.2, '非可行域', fontsize=11, color=COLORS['ref_line'], alpha=0.5)

# Pareto 前沿线（粗实线）
ax.plot(pareto_f1, pareto_f2, '-', color=COLORS['text'], linewidth=3, zorder=5, label='Pareto 最优前沿')

# 极端解标注 — 不同 marker + 颜色标注框
# 缺水最小极端解（左上）
ax.scatter(pareto_f1[0], pareto_f2[0], marker='s', s=150, color=COLORS['up'],
           edgecolor='white', linewidth=1.5, zorder=6)
ax.annotate('缺水最小极端解\n(min$G_t$，$Z_1$ 最小)',
            xy=(pareto_f1[0], pareto_f2[0]),
            xytext=(pareto_f1[0] + 0.3, pareto_f2[0] + 0.3),
            fontsize=8.5, color=COLORS['up'], fontweight='bold',
            arrowprops=dict(arrowstyle='->', color=COLORS['up'], lw=1.2),
            bbox=dict(boxstyle='round,pad=0.4', facecolor='white',
                      edgecolor=COLORS['up'], alpha=0.9))

# 均衡折中解（膝点，五角星）：两目标各自 min-max 归一化后，取到两端极端解连线距离最大的前沿点。
# ⛔ 膝点必须从前沿数据算（前沿先按 f1 排序），不能写死下标；前沿少于 3 个点时没有膝点，不标。
_F = np.column_stack([pareto_f1, pareto_f2])
_Fn = (_F - _F.min(axis=0)) / np.where(np.ptp(_F, axis=0) > 0, np.ptp(_F, axis=0), 1.0)
_a, _b = _Fn[0], _Fn[-1]                       # 两个极端解
_ab = _b - _a
_dist = np.abs(_ab[0] * (_Fn[:, 1] - _a[1]) - _ab[1] * (_Fn[:, 0] - _a[0])) / np.hypot(*_ab)
knee_idx = int(np.argmax(_dist)) if len(_F) >= 3 else None
if knee_idx is not None:
    ax.scatter(pareto_f1[knee_idx], pareto_f2[knee_idx], marker='*', s=300,
               color=COLORS['highlight'], edgecolor='white', linewidth=1.5, zorder=6)
    ax.annotate('均衡折中解（膝点）',
                xy=(pareto_f1[knee_idx], pareto_f2[knee_idx]),
                xytext=(pareto_f1[knee_idx] + 0.5, pareto_f2[knee_idx] + 0.6),
                fontsize=8.5, color=COLORS['highlight'], fontweight='bold',
                arrowprops=dict(arrowstyle='->', color=COLORS['highlight'], lw=1.2),
                bbox=dict(boxstyle='round,pad=0.4', facecolor='white',
                          edgecolor=COLORS['highlight'], alpha=0.9))

# 产量最大化极端解（右下，菱形）
ax.scatter(pareto_f1[-1], pareto_f2[-1], marker='D', s=120, color=COLORS['down'],
           edgecolor='white', linewidth=1.5, zorder=6)
ax.annotate('产量最大化极端解\n(max$Z_1$，$G_t$ 较大)',
            xy=(pareto_f1[-1], pareto_f2[-1]),
            xytext=(pareto_f1[-1] - 1.5, pareto_f2[-1] - 0.5),
            fontsize=8.5, color=COLORS['down'], fontweight='bold',
            arrowprops=dict(arrowstyle='->', color=COLORS['down'], lw=1.2),
            bbox=dict(boxstyle='round,pad=0.4', facecolor='white',
                      edgecolor=COLORS['down'], alpha=0.9))

# 方向箭头
ax.annotate('', xy=(2.0, 0.15), xytext=(0.5, 0.15),
            arrowprops=dict(arrowstyle='->', color=COLORS['ref_line'], lw=1.2, linestyle='--'))
ax.text(1.25, 0.0, '$Z_1$ 增大方向', fontsize=8, color=COLORS['ref_line'], ha='center')
ax.annotate('', xy=(0.3, 1.8), xytext=(0.3, 0.5),
            arrowprops=dict(arrowstyle='->', color=COLORS['ref_line'], lw=1.2, linestyle='--'))
ax.text(0.15, 1.15, '$G_t$ 减小方向', fontsize=8, color=COLORS['ref_line'],
        ha='center', rotation=90)

ax.set_xlabel('农业产量 $Z_1$（标准化值）', fontsize=11)
ax.set_ylabel('缺水缺口 $G_t$（标准化值）', fontsize=11)
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9, loc='best')
ax.set_xlim(0, 6.2)
ax.set_ylim(0, 5.5)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
# save_fig 先处理中文公式混排，再按画布类型布局。
save_fig(fig, 'figures/fig_pareto.pdf')
```

**⚠ Pareto 前沿图定制生成注意事项：**
```python
# 1. 极端解标注不要互相重叠（3 个标注分别在不同方向：左上/右上/右下）
# 2. 方向标注箭头放在图边缘空白处，不要和 Pareto 前沿线或数据重叠
# 3. 方向箭头放在图边缘空白处，不要让标注超出图表边界
# 4. 非支配解用小圆点（s=20），支配解用更小的点（s=8, alpha=0.3）
# 5. xytext 偏移必须确保标注框在 xlim/ylim 范围内，plot_utils 会自动裁剪超出的标注
```

---

## 4. 预测值 vs 实际值（上下放大 + 残差分布图）

**场景**：回归/预测模型的拟合效果展示。上方散点图为预测 vs 实际+对角线，下方为残差分布。
**要点**：45° 对角线参考线、KDE 密度等高线背景、残差直方图+正态拟合、R²/RMSE 标注框。

```python
import numpy as np, matplotlib.pyplot as plt
from scipy.stats import gaussian_kde, norm
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
np.random.seed(42)
n = 200
actual = np.random.uniform(10, 100, n)
predicted = actual + np.random.normal(0, 5, n)
residuals = predicted - actual
r2 = 1 - np.sum(residuals**2)/np.sum((actual-actual.mean())**2)
rmse = np.sqrt(np.mean(residuals**2))

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6, 7), height_ratios=[3, 1], sharex=False)
# 上方：预测 vs 实际
ax1.grid(True, linestyle='--', alpha=0.15); ax1.set_axisbelow(True)
kde = gaussian_kde(np.vstack([actual, predicted]))
xg = np.linspace(5, 105, 100); yg = np.linspace(5, 105, 100)
Xg, Yg = np.meshgrid(xg, yg)
Zg = kde(np.vstack([Xg.ravel(), Yg.ravel()])).reshape(Xg.shape)
ax1.contourf(Xg, Yg, Zg, levels=8, cmap='Blues', alpha=0.2, zorder=0)
ax1.scatter(actual, predicted, s=18, alpha=0.5, color=PALETTE[0], edgecolor='white', linewidth=0.3, zorder=2)
ax1.plot([5,105],[5,105], '--', color=COLORS['down'], linewidth=1.2, label='完美拟合线', zorder=3)
ax1.fill_between([5,105],[0,100],[10,110], alpha=0.06, color=PALETTE[0])
ax1.text(0.05, 0.92, f'R² = {r2:.4f}\nRMSE = {rmse:.2f}', transform=ax1.transAxes, fontsize=10,
         verticalalignment='top', bbox=dict(boxstyle='round,pad=0.4', facecolor='white', edgecolor=COLORS['grid'], alpha=0.9))
ax1.set_xlabel('实际值', fontsize=11); ax1.set_ylabel('预测值', fontsize=11)
ax1.spines['top'].set_visible(False); ax1.spines['right'].set_visible(False)
ax1.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9)
# 下方：残差分布
ax2.grid(True, linestyle='--', alpha=0.15); ax2.set_axisbelow(True)
ax2.hist(residuals, bins=25, density=True, color=_lighten(PALETTE[0], 0.4), alpha=0.5, edgecolor=PALETTE[0], linewidth=0.8)
xr = np.linspace(residuals.min()-2, residuals.max()+2, 100)
ax2.plot(xr, norm.pdf(xr, residuals.mean(), residuals.std()), color=PALETTE[1], linewidth=2, label='正态拟合')
ax2.axvline(x=0, color=COLORS['ref_line'], linewidth=0.8, linestyle='--')
ax2.set_xlabel('残差', fontsize=11); ax2.set_ylabel('密度', fontsize=11)
ax2.spines['top'].set_visible(False); ax2.spines['right'].set_visible(False)
ax2.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9)
fig.tight_layout()
save_fig(fig, 'figures/fig_pred_vs_actual.pdf')
```

---

## 5. 雷达图（多方案对比 + 渐变背景 + 多维度覆盖 + 外圈数值标注）

**场景**：多方案在多维度指标上的综合对比，如成本/效率/可靠性/安全性等。
**要点**：渐变同心圆背景、本文方法用粗线+填充突出、数值标注在最外圈网格之外（各维度方向上）、图例在图顶一行。

```python
import numpy as np, matplotlib.pyplot as plt, matplotlib.colors as mc
import colorsys
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

categories = ['成本', '效率', '可靠性', '安全性', '灵活性', '可扩展性']
N = len(categories)
angles = np.linspace(0, 2*np.pi, N, endpoint=False).tolist() + [0]

methods = {
    '本文方法': [0.95, 0.88, 0.92, 0.90, 0.85, 0.91],
    '方案A':   [0.80, 0.82, 0.78, 0.85, 0.70, 0.75],
    '方案B':   [0.85, 0.75, 0.88, 0.72, 0.90, 0.68],
    '方案C':   [0.70, 0.90, 0.65, 0.80, 0.60, 0.82],
}

fig, ax = plt.subplots(figsize=(6.5, 6.5), subplot_kw=dict(polar=True))
ax.set_facecolor('white')
ax.set_ylim(0, 1.3)  # 最外圈网格 1.0 与边框之间留一圈，专放数值标注

# ★ 渐变环色背景 + 自定义同心圆网格
ring_levels = [0.2, 0.4, 0.6, 0.8, 1.0]
theta_fill = np.linspace(0, 2*np.pi, 100)
for k, r in enumerate(ring_levels):
    r_prev = ring_levels[k-1] if k > 0 else 0
    if k % 2 == 0:
        ax.fill_between(theta_fill, r_prev, r, alpha=0.025, color=PALETTE[0], zorder=0)
    ax.plot(theta_fill, [r]*len(theta_fill), color='#E5E5E5', linewidth=0.5, zorder=1)
ax.set_yticks(ring_levels)
ax.set_yticklabels(['0.2','0.4','0.6','0.8','1.0'], fontsize=7, color='#C0C0C0')

ax.set_xticks(angles[:-1])
ax.set_xticklabels(categories, fontsize=10.5, color=COLORS['text'])
ax.tick_params(axis='x', pad=18)

for i, (name, vals) in enumerate(methods.items()):
    values = vals + [vals[0]]
    is_ours = '本文' in name
    lw = 2.5 if is_ours else 1.2
    alpha_line = 1.0 if is_ours else 0.5
    alpha_fill = 0.15 if is_ours else 0.04
    ax.plot(angles, values, color=PALETTE[i], linewidth=lw, label=name, alpha=alpha_line, zorder=3)
    ax.fill(angles, values, color=PALETTE[i], alpha=alpha_fill, zorder=1)
    # 本文方法数值标注：统一放在最外圈网格(1.0)之外的固定半径 r=1.03，按角度选对齐，
    # 让文字框整体朝外伸展——圈线和各方案折线都在 1.0 以内，不会穿过文字
    #（r = v + 0.08 会正好落在 0.8/1.0 圈线或别的方案折线上）
    if is_ours:
        for j, (a, v) in enumerate(zip(angles[:-1], vals)):
            c, s = np.cos(a), np.sin(a)
            ax.text(a, 1.03, f'{v:.2f}',
                    ha='left' if c > 0.01 else 'right' if c < -0.01 else 'center',
                    va='bottom' if s > 0.01 else 'top' if s < -0.01 else 'center',
                    fontsize=7.5, fontweight='bold', color=PALETTE[i],
                    bbox=dict(facecolor='white', alpha=0.9, edgecolor='none', pad=1))

# 图例放在图顶一行：极坐标方框的四个角被维度标签和外圈占着，塞进角落会压到边框圆
ax.legend(loc='lower center', bbox_to_anchor=(0.5, 1.08), ncol=len(methods),
          frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9)
fig.tight_layout()
save_fig(fig, 'figures/fig_radar_alternatives.pdf')
```

**⚠ 雷达图定制生成注意事项：**
```python
# 1. ylim 留出标注圈：ax.set_ylim(0, 1.3)，最外圈网格 1.0 与边框之间专放数值标注
# 2. 标注位置统一：固定半径 r=1.03（不随数值变），右半 ha='left'、左半 ha='right'，
#    上半 va='bottom'、下半 va='top'，文字框整体朝外；⛔ 不要用 r = v + 0.08，会压在圈线/折线上
# 3. 标注加白底 bbox 只为可读性：白底盖住圈线照样算"曲线穿字"，保存时会被拒
# 4. 维度数 >6 时减小字号 fontsize=9，维度名过长时用缩写
# 5. 方案数 >4 时只给本文方法加数值标注，其他方案只画线
```

---

## 6. 3D 曲面图（目标函数地形）

**场景**：展示目标函数在二维参数空间上的地形，用于说明优化问题的复杂性（多峰、鞍点等）。
**要点**：曲面+等高线投影、最优点标注、视角选择、色条。

```python
import numpy as np, matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()

x = np.linspace(-3, 3, 100); y = np.linspace(-3, 3, 100)
X, Y = np.meshgrid(x, y)
Z = np.sin(X)*np.cos(Y) + 0.5*np.sin(2*X)*np.cos(2*Y) + np.random.normal(0, 0.02, X.shape)

fig = plt.figure(figsize=(8, 6))
ax = fig.add_subplot(111, projection='3d')
surf = ax.plot_surface(X, Y, Z, cmap='coolwarm', alpha=0.85, edgecolor='none', antialiased=True)
ax.contour(X, Y, Z, zdir='z', offset=Z.min()-0.3, cmap='coolwarm', alpha=0.3, levels=15)

# 最优点标注
min_idx = np.unravel_index(Z.argmin(), Z.shape)
ax.scatter([X[min_idx]], [Y[min_idx]], [Z[min_idx]], color=COLORS['down'], s=80,
           edgecolor='white', linewidth=1.5, zorder=10, label=f'最优点 ({X[min_idx]:.1f}, {Y[min_idx]:.1f})')

ax.set_xlabel('参数 $x_1$', fontsize=10, labelpad=6)
ax.set_ylabel('参数 $x_2$', fontsize=10, labelpad=6)
ax.set_zlabel('目标函数值', fontsize=10, labelpad=6)
ax.view_init(elev=30, azim=135); ax.tick_params(labelsize=8)
fig.colorbar(surf, shrink=0.45, aspect=15, pad=0.12)
# save_fig 先处理中文公式混排，再按画布类型布局。
# 3D 轴的整个投影框都算数据区，轴内放图例必然压数据：挂到画布右上角（色条上方的空白）
fig.legend(fontsize=9, loc='upper right', bbox_to_anchor=(0.995, 0.995), frameon=False)
save_fig(fig, 'figures/fig_3d_surface.pdf')
```

---

## 7. 中国省份地图（Choropleth Map）

**场景**：省级指标空间分布可视化，如数字经济指数、GDP、增长率、污染指标等。空间分析/区域经济类的必备图；统计建模用省级面板时规划闸要求必须有地图。
**要点**：纯 matplotlib（不依赖 geopandas）+ 阿里云 DataV 省界 GeoJSON；Albers 等积圆锥投影；**南海诸岛小图必画**；无数据的省级单元（西藏、台湾、港澳等）画斜线浅灰，不留空；分级色条（BoundaryNorm），多年份对比时各面板共用同一套分级。
**⛔ 合规**：中国地图必须完整——主图取景到北纬约 17.5°，南海诸岛与断续线按同一投影缩小放在右下角小框里；任何省级单元都不能漏画。正式投稿建议换用自然资源部标准地图服务网站的底图并在图下注明审图号；用 DataV 边界时**不要编造审图号**。

```python
import os, sys, shutil, json
import numpy as np, matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap, LinearSegmentedColormap
from matplotlib.collections import PolyCollection
from matplotlib.patches import Patch, Rectangle
from matplotlib.cm import ScalarMappable

# 初始化 _utils
os.makedirs('_utils', exist_ok=True)
for src in ['plot_utils.py', 'china_provinces.geojson']:
    for search in ['skills/shared-scripts', '../skills/shared-scripts']:
        p = os.path.join(search, src)
        if os.path.isfile(p):
            shutil.copy2(p, f'_utils/{src}'); break
sys.path.insert(0, '.')
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

with open('_utils/china_provinces.geojson', encoding='utf-8') as f:
    GEO = json.load(f)

# ★ 数据（实际使用时从结果 JSON 读取；键用省份简称或全称都行，下面统一按前缀匹配到 GeoJSON 全称）
values = {'北京': 0.89, '天津': 0.65, '河北': 0.58, '山西': 0.32, '内蒙古': 0.30, '辽宁': 0.53,
          '吉林': 0.44, '黑龙江': 0.48, '上海': 0.93, '江苏': 0.78, '浙江': 0.73, '安徽': 0.40,
          '福建': 0.63, '江西': 0.41, '山东': 0.65, '河南': 0.26, '湖北': 0.48, '湖南': 0.31,
          '广东': 0.86, '广西': 0.35, '海南': 0.61, '重庆': 0.36, '四川': 0.37, '贵州': 0.42,
          '云南': 0.28, '陕西': 0.29, '甘肃': 0.36, '青海': 0.29, '宁夏': 0.34, '新疆': 0.28}
names = [ft['properties'].get('name', '') for ft in GEO['features']]
vals = {}
for key, v in values.items():
    hits = [n for n in names if n and n.startswith(key)]
    assert len(hits) == 1, f'{key} 匹配到 {hits}'      # ⛔ 不要 name[:2] 截取：'黑龙江省' 会变成 '黑龙'
    vals[hits[0]] = v

# ★ Albers 等积圆锥投影（中央经线 105°E，标准纬线 25°N/47°N，中国全图常用）
P1, P2, L0 = np.radians(25.0), np.radians(47.0), np.radians(105.0)
N_ = (np.sin(P1) + np.sin(P2)) / 2
C_ = np.cos(P1) ** 2 + 2 * N_ * np.sin(P1)
R0 = np.sqrt(C_) / N_
def albers(lon, lat):
    rho = np.sqrt(C_ - 2 * N_ * np.sin(np.radians(lat))) / N_
    th = N_ * (np.radians(lon) - L0)
    return np.column_stack([rho * np.sin(th), R0 - rho * np.cos(th)])

def rings(geom):
    if geom['type'] == 'Polygon':
        return [np.asarray(r)[:, :2] for r in geom['coordinates']]
    return [np.asarray(r)[:, :2] for poly in geom['coordinates'] for r in poly]

# ★ 主图 / 南海诸岛小图分开：断续线要素（无名称）和纬度整体低于 17.5° 的岛礁环进小图
main_polys, sea_polys = [], []
for ft in GEO['features']:
    name = ft['properties'].get('name', '') or None
    for r in rings(ft['geometry']):
        if len(r) < 3:
            continue
        xy = albers(r[:, 0], r[:, 1])
        (sea_polys if (name is None or r[:, 1].max() < 17.5) else main_polys).append((xy, name))
    if name in ('广东省', '广西壮族自治区', '海南省', '台湾省', '福建省'):   # 小图里给出周边海岸作参照
        sea_polys += [(albers(r[:, 0], r[:, 1]), name) for r in rings(ft['geometry'])
                      if len(r) >= 3 and r[:, 1].max() >= 17.5]
allm = np.vstack([xy for xy, _ in main_polys])
(mx0, my0), (mx1, my1) = allm.min(axis=0), allm.max(axis=0)
box = albers(np.array([106.0, 123.0, 106.0, 123.0, 114.5]), np.array([3.0, 3.0, 24.6, 24.6, 24.6]))
(sx0, sy0), (sx1, sy1) = box.min(axis=0), box.max(axis=0)
W = mx1 - mx0
INSET_W = 0.17 * W                                  # 小图宽约为主图的 1/6
scale = INSET_W / (sx1 - sx0)
ix0, iy0 = mx1 + 0.12 * W - INSET_W, my0            # 主图右侧加宽一点海面放小图
INSET_H = (sy1 - sy0) * scale
def to_inset(xy):
    return np.column_stack([ix0 + (xy[:, 0] - sx0) * scale, iy0 + (xy[:, 1] - sy0) * scale])

# ★ 分级色阶：取本篇配色里最鲜明的一色，由很浅到加深做单色相色阶（明度单调，各档在灰度下也分得开）；
#   ⛔ 别用两种调色板颜色拼色阶：两色明度相近时（如两种深色），高几档会糊成一片
#   多年份对比时各面板共用这一套 BOUNDS
BOUNDS = np.linspace(0.0, 1.0, 6)
from matplotlib.colors import to_rgb
base = max(PALETTE[:6], key=lambda c: max(to_rgb(c)) - min(to_rgb(c)))
seq = LinearSegmentedColormap.from_list('seq', [_lighten(base, 0.9), base, tuple(0.55 * x for x in to_rgb(base))])
CMAP = ListedColormap([seq(v) for v in np.linspace(0.08, 1.0, len(BOUNDS) - 1)])
NORM = BoundaryNorm(BOUNDS, CMAP.N)
EDGE = _lighten(COLORS['text'], 0.45)               # 省界：中性墨色调浅，最浅一级也能看清边界
NODATA = _lighten(COLORS['gray'], 0.55)

def draw_china(ax, vals):
    face = [CMAP(NORM(vals[n])) if n in vals else NODATA for _, n in main_polys]
    ax.add_collection(PolyCollection([xy for xy, _ in main_polys], facecolors=face,
                                     edgecolors=EDGE, linewidths=0.25, zorder=2))
    nod = [xy for xy, n in main_polys if n not in vals]          # 无数据单元加斜线，灰度打印也能区分
    ax.add_collection(PolyCollection(nod, facecolors='none', edgecolors=EDGE, hatch='//////',
                                     linewidths=0.0, zorder=3))
    ax.add_patch(Rectangle((ix0, iy0), INSET_W, INSET_H, facecolor='white',
                           edgecolor=COLORS['text'], linewidth=0.6, zorder=3.5))
    clip = Rectangle((ix0, iy0), INSET_W, INSET_H, transform=ax.transData)
    isl = [(to_inset(xy), n) for xy, n in sea_polys if n is not None]
    dash = [to_inset(xy) for xy, n in sea_polys if n is None]
    c1 = PolyCollection([xy for xy, _ in isl], edgecolors=EDGE, linewidths=0.2, zorder=4,
                        facecolors=[CMAP(NORM(vals[n])) if n in vals else NODATA for _, n in isl])
    c2 = PolyCollection(dash, facecolors=COLORS['text'], edgecolors=COLORS['text'], linewidths=0.4, zorder=5)
    for c in (c1, c2):
        ax.add_collection(c)
        c.set_clip_path(clip)      # ⛔ 必须在 add_collection 之后：先设的裁剪框会被 add_collection 重置成整个子图
    pad = 0.012 * W
    ax.set_xlim(mx0 - pad, ix0 + INSET_W + pad)
    ax.set_ylim(my0 - pad, my1 + pad)
    ax.set_aspect('equal')
    ax.set_axis_off()

fig = plt.figure(figsize=(5.2, 4.6), layout='constrained')
gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 0.07], width_ratios=[0.6, 0.4])
ax = fig.add_subplot(gs[0, :])
draw_china(ax, vals)
cax = fig.add_subplot(gs[1, 0])                     # ⛔ 底行直接放进主网格，别再套 subgridspec（矮行嵌套会让布局塌缩）
cb = fig.colorbar(ScalarMappable(norm=NORM, cmap=CMAP), cax=cax, orientation='horizontal', ticks=BOUNDS)
cb.set_label('指标值（分级）', fontsize=9.5)
cb.ax.tick_params(labelsize=8.5, length=2)
lax = fig.add_subplot(gs[1, 1]); lax.set_axis_off()
lax.legend(handles=[Patch(facecolor=NODATA, edgecolor=EDGE, hatch='//////', linewidth=0.4)],
           labels=['无数据'], loc='center left', frameon=False, fontsize=8.5, borderaxespad=0.0)
save_fig(fig, 'figures/fig_china_map.pdf')
```

**⚠ 地图定制生成注意事项：**
```python
# 1. ⛔ 南海诸岛小图不能省，主图也不能把取景框收到北纬 17.5° 以内只画陆地；断续线是 GeoJSON 里没有名称的那个要素
# 2. ⛔ 无数据的省级单元（研究样本常不含西藏、港澳台）也要画出，用斜线浅灰并在图例或图注说明，不能留白或删掉
# 3. 多年份对比：2×2 分面，每个面板都调 draw_china；共用 BOUNDS/NORM 与一条色条，面板标号写“(a) 2013 年”
# 4. 分面小图不标省名；单张大图最多标 8–10 个大省（质心处、白底框），北京/上海等小省份标在海上并用箭头指回，
#    小省份直接写在质心必压省界，保存时会按遮挡被拒
# 5. 色条与“无数据”图例放在图下方专用一行；色条标签用中文
# 6. ⛔ 不要用散点代替地图；不要依赖 geopandas（客户端运行时未必有），上面的纯 matplotlib 写法已含完整省界
# 7. 合规：正式投稿建议换用自然资源部标准地图服务网站的底图并注明审图号；DataV 边界没有审图号，不要编造
```

---

## 8. 残差诊断四合一图

**场景**：回归模型的残差诊断，包含残差散点、Q-Q 图、残差直方图、残差自相关。
**要点**：2×2 子图布局、参考线、置信区间带。

```python
import numpy as np, matplotlib.pyplot as plt
from scipy import stats
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)
n = 200
y_true = np.random.uniform(10, 100, n)
y_pred = y_true + np.random.normal(0, 5, n)
residuals = y_pred - y_true
std_resid = (residuals - residuals.mean()) / residuals.std()

fig, axes = plt.subplots(2, 2, figsize=(5.0, 4.9))   # ⛔ 2×2 是近方图，上页只显示 4.55in → 原生 5.0in（写 10 会缩到 0.46）
# (1) 残差 vs 拟合值
ax = axes[0, 0]
ax.scatter(y_pred, std_resid, s=15, alpha=0.5, color=PALETTE[0], edgecolor='white', linewidth=0.3)
ax.axhline(0, color=COLORS['ref_line'], linewidth=0.8, linestyle='--')
ax.axhline(2, color=COLORS['down'], linewidth=0.5, linestyle=':', alpha=0.5)
ax.axhline(-2, color=COLORS['down'], linewidth=0.5, linestyle=':', alpha=0.5)
ax.set_xlabel('拟合值', fontsize=10); ax.set_ylabel('标准化残差', fontsize=10)
ax.set_title('残差 vs 拟合值', fontsize=11)
# (2) Q-Q 图
ax = axes[0, 1]
(osm, osr), (slope, intercept, r) = stats.probplot(std_resid, dist='norm')
ax.scatter(osm, osr, s=15, alpha=0.5, color=PALETTE[1], edgecolor='white', linewidth=0.3)
ax.plot(osm, slope*np.array(osm)+intercept, '--', color=COLORS['down'], linewidth=1.2)
ax.set_xlabel('理论分位数', fontsize=10); ax.set_ylabel('样本分位数', fontsize=10)
ax.set_title('Q-Q 图', fontsize=11)
# (3) 残差直方图
ax = axes[1, 0]
ax.hist(std_resid, bins=25, density=True, color=PALETTE[0], alpha=0.4, edgecolor=PALETTE[0], linewidth=0.8)
xr = np.linspace(-4, 4, 100)
ax.plot(xr, stats.norm.pdf(xr), color=PALETTE[1], linewidth=2, label='正态分布')
ax.set_xlabel('标准化残差', fontsize=10); ax.set_ylabel('密度', fontsize=10)
ax.set_title('残差分布', fontsize=11); ax.legend(fontsize=8)
# (4) 残差自相关
ax = axes[1, 1]
lags = range(1, min(30, n//5))
acf = [np.corrcoef(std_resid[:-l], std_resid[l:])[0,1] for l in lags]
ax.bar(list(lags), acf, color=PALETTE[2], alpha=0.6, edgecolor=PALETTE[2], linewidth=0.8)
ci = 1.96 / np.sqrt(n)
ax.axhline(ci, color=COLORS['down'], linewidth=0.5, linestyle='--', alpha=0.5)
ax.axhline(-ci, color=COLORS['down'], linewidth=0.5, linestyle='--', alpha=0.5)
ax.axhline(0, color=COLORS['ref_line'], linewidth=0.5)
ax.set_xlabel('滞后阶数', fontsize=10); ax.set_ylabel('自相关系数', fontsize=10)
ax.set_title('残差自相关', fontsize=11)
for a in axes.flat:
    a.spines['top'].set_visible(False); a.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_residual_diag.pdf')
```

---

## 9. 特征重要性排序图（棒棒糖 + 留出集置换区间）

**场景**：机器学习模型的特征重要性排序展示，如随机森林、XGBoost 的 feature importance。
**要点**：在相同留出集上逐列重复置换，显示误差增量的中位数和经验范围。负值保留。该范围只反映给定样本下的置换波动，不能当成总体置信区间或因果效应。

```python
import numpy as np, matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

from sklearn.datasets import load_diabetes
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.model_selection import train_test_split
# 离线示例。套用时替换为实际特征、模型及预先确定的独立划分。
X,y = load_diabetes(as_frame=True, scaled=False, return_X_y=True)
train, test, y_train, y_test = train_test_split(X, y, test_size=.3, random_state=35)
estimator = Ridge().fit(train, y_train)
delta = permutation_importance(estimator, test, y_test, scoring='neg_mean_absolute_error',
                               n_repeats=80, random_state=35).importances
lo, med, hi = np.quantile(delta, [.05,.5,.95], axis=1)
order = np.argsort(med)
yy = np.arange(len(order))
fig, ax = plt.subplots(figsize=(6, 4.1))
ax.axvline(0, ls='--', color=COLORS['text'], lw=1)
ax.hlines(yy, 0, med[order], lw=2, color=PALETTE[0], alpha=.33)
ax.errorbar(med[order], yy, xerr=[(med-lo)[order],(hi-med)[order]], fmt='o',
            capsize=3, color=PALETTE[0], label='中位数及 5% 至 95% 分位数')
ax.set_yticks(yy, X.columns[order], fontsize=10)
ax.set_xlabel('留出集置换后的 MAE 增量', fontsize=11)
ax.legend(loc='lower right', frameon=False)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
ax.grid(axis='x', alpha=0.12, linestyle='--')
fig.tight_layout()
save_fig(fig, 'figures/fig_feature_importance.pdf')
```

**⚠ 特征重要性图定制生成注意事项：**
```python
# 1. 数据存在分组或时间结构时，按组或沿时间划分，并采用对应的受限置换。
# 2. 强共线时同时报告成组置换，不能据此删去单列。
# 3. 特征名如果过长（>6 字），用 fontsize=8.5 或缩写
# 4. 特征数 >15 时自适应高度 _fig_h = max(4, n * 0.45)
```

---

## 10. 混淆矩阵热力图

**场景**：分类模型的混淆矩阵可视化；按真实类别（行）归一化时，对角线就是各类召回率。
**要点**：热力图+数值标注、颜色深浅自适应文字颜色、归一化百分比（写清按行还是按列归一化）。

```python
import numpy as np, matplotlib.pyplot as plt
import seaborn as sns
from _utils.plot_utils import setup_style, save_fig, PALETTE
setup_style()

classes = ['类别A', '类别B', '类别C', '类别D']
cm = np.array([[85, 5, 7, 3], [4, 90, 3, 3], [6, 4, 82, 8], [2, 3, 5, 90]])
# 按行（真实类别）归一化：每行和为 100%，对角线 = 召回率。⛔ 这不是"预测准确率"；
# 要看精确率（查准率）就按列归一化：cm / cm.sum(axis=0, keepdims=True)，并相应改色条标签。
cm_norm = cm / cm.sum(axis=1, keepdims=True) * 100

fig, ax = plt.subplots(figsize=(6, 5))
sns.heatmap(cm_norm, annot=True, fmt='.1f', cmap='Blues', xticklabels=classes,
            yticklabels=classes, linewidths=0.5, linecolor='white',
            cbar_kws={'label': '按真实类归一化 (%)'}, ax=ax)
ax.set_xlabel('预测类别', fontsize=11); ax.set_ylabel('真实类别', fontsize=11)
ax.set_xticklabels(classes, fontsize=10); ax.set_yticklabels(classes, fontsize=10, rotation=0)
fig.tight_layout()
save_fig(fig, 'figures/fig_confusion_matrix.pdf')
```

**⚠ 混淆矩阵定制生成注意事项：**
```python
# 1. 数值标注颜色自适应底色深浅：深色格子用白色文字，浅色格子用深色文字
#    color = 'white' if val > threshold else COLORS['text']（threshold 取 colormap 中间值）
# 2. 类别名过长时：rotation=45, ha='right'（x 轴），fontsize=8
# 3. 类别数 >6 时减小字号，>10 时考虑只标注对角线数值
```

---

## 11. ROC 曲线 + AUC 对比

**场景**：多分类模型的 ROC 曲线对比，展示各模型的判别能力。
**要点**：多条 ROC 曲线、对角线参考线、AUC 值在图例中标注、最优模型用粗线突出。

```python
import numpy as np, matplotlib.pyplot as plt
from sklearn.metrics import roc_curve, auc
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
rng = np.random.default_rng(42)

# ⛔ ROC 必须由【逐样本真实标签 y_true + 模型得分/概率】用 roc_curve 算出来；
#    手上只有 AUC 标量（或只有混淆矩阵/准确率）时【不要画 ROC】—— 用标量"造"出的曲线，
#    面积与图例 AUC 对不上。改用 AUC 点图/柱图，或直接写进表格。
# 下面 y_true / 各模型得分是【示例数据】（二分类，正类得分整体偏高），换成真实的留出集预测结果。
n = 400
y_true = rng.integers(0, 2, n)
def _demo_scores(sep):
    return rng.normal(0.0, 1.0, n) + sep * y_true
models = {                     # 名称: (对同一批样本的得分, 线宽)
    '本文模型': (_demo_scores(2.4), 2.5),
    '随机森林': (_demo_scores(2.0), 1.5),
    'SVM': (_demo_scores(1.7), 1.5),
    '逻辑回归': (_demo_scores(1.4), 1.5),
}

fig, ax = plt.subplots(figsize=(6, 5.5))
ax.grid(True, linestyle='--', alpha=0.15); ax.set_axisbelow(True)
ax.plot([0,1],[0,1], '--', color=COLORS['ref_line'], linewidth=0.8, label='随机猜测')

for i, (name, (score, lw)) in enumerate(models.items()):
    fpr, tpr, _ = roc_curve(y_true, score)
    roc_auc = auc(fpr, tpr)    # 图例里的 AUC 由同一条曲线（梯形积分）算出，与画出的面积一致
    alpha = 1.0 if '本文' in name else 0.6
    ax.plot(fpr, tpr, color=PALETTE[i], linewidth=lw, label=f'{name} (AUC={roc_auc:.3f})',
            alpha=alpha, zorder=3)

ax.set_xlabel('假阳性率 (FPR)', fontsize=11); ax.set_ylabel('真阳性率 (TPR)', fontsize=11)
ax.set_xlim(-0.02, 1.02); ax.set_ylim(-0.02, 1.02)
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9, loc='lower right')
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_roc.pdf')
```

**⚠ ROC 曲线定制生成注意事项：**
```python
# 1. 终点数值标注不要和曲线重叠，xytext 偏移到曲线下方空白处
# 2. 多条 ROC 曲线接近时，本文模型用粗线（lw=2.5），其他用细线（lw=1.5, alpha=0.6）
# 3. 图例放 lower right（ROC 曲线从左下到右上，右下角通常空）
# 4. 多分类：label_binarize 后逐类 roc_curve（one-vs-rest）；图例 AUC 必须用画出来的那组 fpr/tpr 计算
# 5. 没有逐样本得分就不画 ROC（见代码开头注释），不要用 AUC 反推/随机生成曲线
```

---

## 12. 相关性矩阵图（下三角 + 数值标注）

**场景**：变量间相关性分析，展示 Pearson/Spearman 相关系数矩阵。
**要点**：只显示下三角、数值标注、颜色映射 -1 到 1、对角线标注变量名。

```python
import numpy as np, matplotlib.pyplot as plt
import seaborn as sns
from _utils.plot_utils import setup_style, save_fig, PALETTE
setup_style()

np.random.seed(42)
n_vars = 6
var_names = ['人均GDP', '城镇化率', '教育支出', '医疗投入', '交通密度', '产业结构']
data = np.random.randn(100, n_vars)
data[:, 1] = data[:, 0] * 0.8 + np.random.randn(100) * 0.3
data[:, 2] = data[:, 0] * 0.5 + np.random.randn(100) * 0.5
corr = np.corrcoef(data.T)
mask = np.triu(np.ones_like(corr, dtype=bool), k=1)

fig, ax = plt.subplots(figsize=(7, 6))
sns.heatmap(corr, mask=mask, annot=True, fmt='.2f', cmap='RdBu_r', center=0,
            vmin=-1, vmax=1, xticklabels=var_names, yticklabels=var_names,
            linewidths=0.5, linecolor='white', square=True,
            cbar_kws={'shrink': 0.8, 'label': '相关系数'}, ax=ax)
ax.set_xticklabels(var_names, fontsize=9, rotation=45, ha='right')
ax.set_yticklabels(var_names, fontsize=9, rotation=0)
fig.tight_layout()
save_fig(fig, 'figures/fig_correlation.pdf')
```

---

## 13. 重心迁移轨迹图

**场景**：时空分析中展示某指标重心随时间的迁移轨迹，如经济重心、人口重心。
**要点**：轨迹线+时间标注、起止点不同标记、KDE 热力背景、方向箭头。

```python
import numpy as np, matplotlib.pyplot as plt
from scipy.stats import gaussian_kde
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

years = np.arange(2010, 2024)
cx = np.cumsum(np.random.normal(0.1, 0.3, len(years))) + 116.4
cy = np.cumsum(np.random.normal(-0.05, 0.2, len(years))) + 39.9

fig, ax = plt.subplots(figsize=(7, 6))
ax.grid(True, linestyle='--', alpha=0.15); ax.set_axisbelow(True)

# KDE 热力背景
kde = gaussian_kde(np.vstack([cx, cy]))
xg = np.linspace(cx.min()-0.5, cx.max()+0.5, 80)
yg = np.linspace(cy.min()-0.5, cy.max()+0.5, 80)
Xg, Yg = np.meshgrid(xg, yg)
Zg = kde(np.vstack([Xg.ravel(), Yg.ravel()])).reshape(Xg.shape)
ax.contourf(Xg, Yg, Zg, levels=8, cmap='Blues', alpha=0.15, zorder=0)

# 轨迹线（带箭头）
for i in range(len(years)-1):
    alpha = 0.3 + 0.7 * i / (len(years)-1)
    ax.annotate('', xy=(cx[i+1], cy[i+1]), xytext=(cx[i], cy[i]),
                arrowprops=dict(arrowstyle='->', color=PALETTE[0], lw=1.5, alpha=alpha))

# 起止点
ax.scatter(cx[0], cy[0], s=120, color=COLORS['up'], edgecolor='white', linewidth=2, zorder=5, label=f'起点 ({years[0]})')
ax.scatter(cx[-1], cy[-1], s=120, color=COLORS['down'], edgecolor='white', linewidth=2, zorder=5, marker='*', label=f'终点 ({years[-1]})')

# 时间标注（只标注首尾和中间几个）
for i in [0, len(years)//3, 2*len(years)//3, len(years)-1]:
    ax.text(cx[i]+0.05, cy[i]+0.05, str(years[i]), fontsize=8, fontweight='bold',
            bbox=dict(facecolor='white', alpha=0.7, edgecolor='none', pad=1))

ax.set_xlabel('经度 (°E)', fontsize=11); ax.set_ylabel('纬度 (°N)', fontsize=11)
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9, loc='best')
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_centroid_migration.pdf')
```

**⚠ 重心迁移图定制生成注意事项：**
```python
# 1. 时间标签只标注起始和终止位置，中间轨迹点不标
# 2. 轨迹箭头用递增 alpha（0.4→1.0），不要让早期轨迹太突出
# 3. KDE 热力背景用浅色（alpha=0.1），不要让轨迹被遮挡
```

---

## 14. 等高线图（双变量参数搜索）

**场景**：展示两个参数对目标函数的联合影响，用于参数搜索可视化。
**要点**：填充等高线+等高线标签、最优点标注、参数搜索路径。

```python
import numpy as np, matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()

x = np.linspace(-3, 3, 100); y = np.linspace(-3, 3, 100)
X, Y = np.meshgrid(x, y)
Z = (1-X)**2 + 100*(Y-X**2)**2  # Rosenbrock 函数
Z = np.log10(Z + 1)

fig, ax = plt.subplots(figsize=(5.6, 4.6))
cf = ax.contourf(X, Y, Z, levels=20, cmap='YlOrRd', alpha=0.8)
cs = ax.contour(X, Y, Z, levels=10, colors='white', linewidths=0.5, alpha=0.6)


# 最优点
ax.scatter([1], [1], s=100, color=COLORS['down'], edgecolor='white', linewidth=2, zorder=5, marker='*')
# 标注框放在最优点右下方的空白处：右上方 (1.8, 2.2) 正是谷底等高线标签最密的地方，
# 引线会穿过 clabel 数字（引线对其他文字也算遮挡）
ax.annotate('全局最优\n(1.0, 1.0)', xy=(1, 1), xytext=(1.6, -0.6), ha='center', va='center',
            fontsize=10, fontweight='bold', color='#17304A',
            arrowprops=dict(arrowstyle='->', color=COLORS['down'], lw=1.2),
            bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor=COLORS['down'], alpha=0.9))

fig.colorbar(cf, ax=ax, shrink=0.8, label='log₁₀(f + 1)')
ax.set_xlabel('参数 $x_1$', fontsize=11); ax.set_ylabel('参数 $x_2$', fontsize=11)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
fig._mh_manual_layout = True
fig.subplots_adjust(left=.17, bottom=.19, right=.93, top=.94)
save_fig(fig, 'figures/fig_contour.pdf')
```

---

## 15. 甘特图（彩色条形 + 原色边框 + 里程碑/排斥标记）

**场景**：项目调度/排程问题的时间线展示，如车间调度、任务分配。
**要点**：彩色条形按资源/机器分组、里程碑菱形标记、Makespan 标注线。

```python
import numpy as np, matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

tasks = ['任务A', '任务B', '任务C', '任务D', '任务E', '任务F', '任务G', '任务H']
starts = [0, 2, 1, 5, 3, 7, 6, 9]
durations = [3, 4, 2, 3, 5, 2, 4, 3]
machines = [0, 1, 0, 2, 1, 0, 2, 1]
machine_names = ['机器M1', '机器M2', '机器M3']

n = len(tasks)
_fig_h = max(5, n * 0.35 + 1)
fig, ax = plt.subplots(figsize=(10, _fig_h))
ax.grid(axis='x', alpha=0.12, linestyle='--', color=COLORS['grid']); ax.set_axisbelow(True)

for i in range(n):
    c = PALETTE[machines[i] % len(PALETTE)]
    ax.barh(i, durations[i], left=starts[i], height=0.6,
            color=_lighten(c, 0.3), edgecolor=c, linewidth=1.3, zorder=3)
    ax.text(starts[i] + durations[i]/2, i, f'J{i+1}', ha='center', va='center',
            fontsize=8, fontweight='bold', color=c)

# Makespan 标注（放在 axes 内部顶端，避免 tight_layout 压缩导致标注飘远）
makespan = max(s+d for s, d in zip(starts, durations))
ax.axvline(makespan, color=COLORS['down'], linewidth=1.5, linestyle='--', zorder=4)
# ⛔ 不要用 y=1.02 + transform=ax.get_xaxis_transform()（会被 tight_layout 压缩导致标注飘远）
# 改用 axes 内部坐标：放在第一个任务条上方单独留出的一行（下面 set_ylim 留出 y=-0.8 这一行），
# 右对齐贴在 makespan 线左侧——居中放会被竖线从中间穿过
ax.text(makespan - 0.25, -0.8, f'Makespan={makespan}h',
        ha='right', va='center', fontsize=9, fontweight='bold', color=COLORS['down'],
        bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor=COLORS['down'], alpha=0.9))

# 图例
legend_elements = [plt.Rectangle((0,0), 1, 1, facecolor=_lighten(PALETTE[j], 0.3), edgecolor=PALETTE[j], linewidth=1.3)
                   for j, name in enumerate(machine_names)]
ax.legend(handles=legend_elements, labels=machine_names, frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8, ncol=len(machine_names), loc='best')
ax.set_yticks(range(n)); ax.set_yticklabels(tasks, fontsize=10)
ax.set_xlabel('时间 (h)', fontsize=11)
ax.set_ylim(n - 0.5, -1.4)   # 反向 y 轴（任务A 在最上），并在顶部多留一行放 Makespan 标注
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_gantt.pdf')
```

**⚠ 甘特图定制生成注意事项：**
```python
# 1. 任务标签在条形内部居中（y 轴标签位置），不要放在条形外部导致重叠
# 2. 里程碑用菱形标记（marker='D'），不要用圆点（容易和任务条位置混淆）
# 3. 任务数 >15 时自适应高度 _fig_h = max(5, n_tasks * 0.35 + 1)
# 4. ⛔ Makespan 标注不要用 y=1.02 + transform=ax.get_xaxis_transform()
#    tight_layout() 会为轴外文本压缩绘图区域，导致标注"飘"在图表上方很远
#    正确做法：放在 axes 内部（如 y=-0.8，第一个任务条上方），用数据坐标；
#    用 set_ylim(n - 0.5, -1.4) 给这一行留位置，文字 ha='right' 贴在 makespan 线左侧（居中会被竖线穿过）
# 5. ⛔ 离群任务检测：如果某个任务的结束时间远大于其他任务（如 10 倍以上），
#    说明调度结果可能有问题。此时应该：
#    a) 先检查数据是否合理（打印最大/最小任务时间，看是否有异常值）
#    b) 如果数据确实如此（如某个任务等待时间很长），用断轴（broken axis）展示
#    c) 或者只展示主要任务区间，离群任务单独标注
#    d) 绝对不要让一个离群任务把整个图压缩到角落
# 6. 生成甘特图前先做数据摘要：
#    max_end = max(end times); p90_end = np.percentile(end times, 90)
#    if max_end > p90_end * 3: print("⚠ 离群任务检测：最大结束时间远大于 P90")
```

---

## 16. 网络路径/路线规划图（彩色边 + 原色边框节点）

**场景**：物流配送、TSP 路径、网络流等问题的路径可视化。
**要点**：节点标签+白底框、最优路径用粗线+高 zorder、边权标签只标注最优路径上的边。

```python
import numpy as np, matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
np.random.seed(42)

n_nodes = 10
pos = np.random.rand(n_nodes, 2) * 8
labels = [f'N{i}' for i in range(n_nodes)]

# 随机生成边
edges = []
for i in range(n_nodes):
    for j in range(i+1, n_nodes):
        if np.random.rand() < 0.3:
            w = np.sqrt(np.sum((pos[i]-pos[j])**2))
            edges.append((i, j, w))

# 最优路径（模拟）
path = [0, 3, 7, 5, 9, 2, 6, 1, 8, 4, 0]

# 画布按落版尺寸画（近方图在 LaTeX 里落版 5.2in 宽）：字号就是印刷字号，保存时不会再被整体放大，
# 下面"实测挑位置"的标签避让才准（8in 原生画布保存时字号会被放大约 1.6 倍，事先量好的位置全部作废）
fig, ax = plt.subplots(figsize=(5.2, 4.6))
ax.grid(True, linestyle='--', alpha=0.1); ax.set_axisbelow(True)
ax.set_aspect('equal')                    # 坐标是平面位置：等比例
center = pos.mean(axis=0)
segs = [(i, j) for i, j, _ in edges] + list(zip(path[:-1], path[1:]))   # 全部边（避让用）

# 普通边（浅色）
for i, j, w in edges:
    ax.plot([pos[i,0], pos[j,0]], [pos[i,1], pos[j,1]],
            color=COLORS['grid'], linewidth=0.8, alpha=0.3, zorder=1)

# 最优路径（粗线）+ 边权标签（位置在最后统一挑）
edge_labels = []
for k in range(len(path)-1):
    i, j = path[k], path[k+1]
    ax.plot([pos[i,0], pos[j,0]], [pos[i,1], pos[j,1]],
            color=PALETTE[0], linewidth=3, alpha=0.8, zorder=3)
    w = np.sqrt(np.sum((pos[i]-pos[j])**2))
    t = ax.annotate(f'{w:.1f}', xy=((pos[i,0]+pos[j,0])/2, (pos[i,1]+pos[j,1])/2), xytext=(0, 0),
                    textcoords='offset points', fontsize=8.5,
                    bbox=dict(facecolor='white', alpha=0.8, edgecolor='none', pad=1))
    edge_labels.append((t, i, j))

# 节点 + 节点标签（位置在最后统一挑）
node_labels = []
for i in range(n_nodes):
    is_depot = (i == 0)
    c = COLORS['down'] if is_depot else PALETTE[0]
    s = 200 if is_depot else 120
    marker = 's' if is_depot else 'o'
    ax.scatter(pos[i,0], pos[i,1], s=s, color=_lighten(c, 0.3), edgecolor=c,
              linewidth=1.5, zorder=5, marker=marker)
    t = ax.annotate(labels[i], xy=(pos[i,0], pos[i,1]), xytext=(0, 14), textcoords='offset points',
                    fontsize=9, fontweight='bold',
                    bbox=dict(facecolor='white', alpha=0.8, edgecolor=COLORS['grid'], pad=1.5))
    node_labels.append((t, i))

ax.margins(0.12)                          # 四周留白，靠边节点的标签有地方放
ax.set_xlabel('坐标 X', fontsize=11); ax.set_ylabel('坐标 Y', fontsize=11)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
fig.tight_layout()

# ── 标签避让：每个标签按候选顺序试，取第一个不压任何边、节点、已放标签的位置（显示坐标实测）──
# ⛔ 边权不要放在边中点正中、节点名不要一律放正上方：边会从字中间穿过（白底挡住也算遮挡）
from matplotlib.path import Path
from matplotlib.transforms import Bbox
fig.canvas.draw()
rend, T = fig.canvas.get_renderer(), ax.transData.transform
seg_paths = [Path(T([pos[i], pos[j]])) for i, j in segs]
rad = 9 * fig.dpi / 72                    # 节点标记半径（含描边），像素
node_boxes = [Bbox.from_extents(*(T(p) - rad), *(T(p) + rad)) for p in pos]
placed = []

def place(t, cands):
    best = None
    for xy, off in cands:                 # 按偏移方向对齐：文字框整体朝外伸展，不会回头压住锚点
        t.xy, t.xyann = xy, off
        t.set_ha('left' if off[0] > 1 else 'right' if off[0] < -1 else 'center')
        t.set_va('bottom' if off[1] > 1 else 'top' if off[1] < -1 else 'center')
        bb = t.get_window_extent(rend).expanded(1.1, 1.2)
        n = sum(p.intersects_bbox(bb, filled=False) for p in seg_paths) + sum(bb.overlaps(b) for b in node_boxes + placed)
        if best is None or n < best[0]:
            best = (n, xy, off, t.get_ha(), t.get_va(), bb)
        if n == 0:
            break
    _, t.xy, t.xyann, ha, va, bb = best
    t.set_ha(ha); t.set_va(va); placed.append(bb)

angs = np.arange(16) * np.pi / 8          # 节点名：16 个方向，离本节点连边越远的越先试
for t, i in node_labels:
    inc = [np.arctan2(pos[b,1] - pos[a,1], pos[b,0] - pos[a,0]) for a, b in
           [(i, j) for u, j in segs if u == i] + [(i, u) for u, j in segs if j == i]]
    clear = [min([abs((a - e + np.pi) % (2 * np.pi) - np.pi) for e in inc] or [np.pi]) for a in angs]
    place(t, [((pos[i,0], pos[i,1]), (14 * np.cos(angs[k]), 14 * np.sin(angs[k]))) for k in np.argsort(clear)[::-1]])
for t, i, j in edge_labels:               # 边权：沿边 5 个位置 × 两侧（先外侧），从边上偏出 3pt
    nx, ny = pos[i,1] - pos[j,1], pos[j,0] - pos[i,0]
    out = 1 if nx * ((pos[i,0] + pos[j,0]) / 2 - center[0]) + ny * ((pos[i,1] + pos[j,1]) / 2 - center[1]) >= 0 else -1
    place(t, [(tuple(pos[i] + f * (pos[j] - pos[i])), (np.copysign(3, sd * nx), np.copysign(3, sd * ny)))
              for f in (0.5, 0.38, 0.62, 0.26, 0.74) for sd in (out, -out)])
save_fig(fig, 'figures/fig_network_path.pdf')
```

**⚠ 网络路径图定制生成注意事项：**
```python
# 1. 节点标签加 bbox 白底，防止和边线混在一起
# 2. 最优路径用粗线（linewidth=3）+ 高 zorder，确保在普通边上层
# 3. 边权标签只标注最优路径上的边，不要每条边都标
```

---

## 17. 多步预测衰减图

**场景**：时间序列多步预测精度随预测步长的衰减趋势。
**要点**：多模型对比、置信区间带、终点数值标注、阈值参考线。

```python
import numpy as np, matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
rng = np.random.default_rng(42)

steps = np.arange(1, 13)
# 【示例数据】每个模型 N_RUNS 次独立重复（不同随机种子）在各步长上的 R²。
# 误差带必须由重复结果算出；只跑了一次就不要画带（没有可估计的波动）。
N_RUNS = 5
def _runs(curve, noise_sd):
    return curve[None, :] + rng.normal(0, noise_sd, (N_RUNS, len(steps)))
models = {
    '本文模型': _runs(0.95 * np.exp(-0.08 * steps), 0.02),
    'LSTM': _runs(0.90 * np.exp(-0.10 * steps), 0.03),
    'ARIMA': _runs(0.85 * np.exp(-0.15 * steps), 0.04),
}

fig, ax = plt.subplots(figsize=(7, 4.5))
ax.grid(True, linestyle='--', alpha=0.15); ax.set_axisbelow(True)

for i, (name, runs) in enumerate(models.items()):
    is_ours = '本文' in name
    lw = 2.5 if is_ours else 1.5
    alpha = 1.0 if is_ours else 0.6
    vals = runs.mean(axis=0)                     # 画的是 N_RUNS 次重复的均值
    ax.plot(steps, vals, color=PALETTE[i], linewidth=lw, marker='o', markersize=5,
            markeredgecolor='white', markeredgewidth=1, label=name, alpha=alpha, zorder=3)
    if is_ours:
        # ⛔ 不要写 std = 常数 * sqrt(steps) 这类"看起来像误差"的公式：带宽必须来自数据
        sd = runs.std(axis=0, ddof=1)            # 重复之间的样本标准差（ddof=1）
        ax.fill_between(steps, vals - sd, vals + sd, alpha=0.12, color=PALETTE[i],
                        label=f'{name} ±1 SD（{N_RUNS} 次重复）')
print(f'[图注] 折线为 {N_RUNS} 次独立重复的均值；阴影为本文模型的 ±1 SD（按 {N_RUNS} 次重复计算）。')

# 阈值线
ax.axhline(0.5, color=COLORS['ref_line'], linewidth=0.8, linestyle='--', alpha=0.5)
ax.text(steps[-1]+0.3, 0.5, '可用阈值', fontsize=8, color=COLORS['ref_line'], va='center')

ax.set_xlabel('预测步长', fontsize=11); ax.set_ylabel('R² 分数', fontsize=11)
ax.set_xticks(steps)
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9, loc='best')
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_multistep_decay_models.pdf')
```

**⚠ 多步预测衰减图定制生成注意事项：**
```python
# 1. 终点数值标注用 smart_labels()，多条曲线终点值接近时自动推开防重叠
# 2. 衰减率标注放在曲线末端下方，不要和曲线交叉重叠
# 3. 阈值线标签放在图右边缘：ax.text(x_max+0.3, threshold, ...)
# 4. 误差带只能由多次重复（不同随机种子/不同数据划分）算出：均值 ± SD 或均值的 t 置信区间，
#    图例/图注写明是哪一种、几次重复；只有一次运行时不画带
```

---

## 18. 时空经济热力图

**场景**：展示多个区域在时间维度上的指标变化，如各省份 GDP 增长率随年份变化。
**要点**：热力图+时间轴+区域轴、颜色映射数值、关键值标注。

```python
import numpy as np, matplotlib.pyplot as plt
import seaborn as sns
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

regions = ['北京', '上海', '广东', '浙江', '江苏', '四川', '湖北', '山东']
years = [str(y) for y in range(2015, 2024)]
data = np.random.uniform(3, 12, (len(regions), len(years)))
data = np.round(data, 1)

fig, ax = plt.subplots(figsize=(9, 5))
sns.heatmap(data, annot=True, fmt='.1f', cmap='YlOrRd',
            xticklabels=years, yticklabels=regions,
            linewidths=0.3, linecolor='white',
            cbar_kws={'label': 'GDP增长率 (%)', 'shrink': 0.8}, ax=ax)
ax.set_xlabel('年份', fontsize=11); ax.set_ylabel('地区', fontsize=11)
ax.set_yticklabels(regions, rotation=0, fontsize=9)
fig.tight_layout()
save_fig(fig, 'figures/fig_spatiotemporal.pdf')
```

---

## 19. 3D Pareto 曲面（三目标优化）

**场景**：三目标优化的 Pareto 前沿曲面展示，比 2D Pareto 图多一个目标维度。三目标优化问题使用。
**要点**：散点+颜色映射、非支配解突出、视角旋转选择。

```python
import numpy as np, matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

# 【示例数据】候选解集（换成优化器输出的全部解）：三目标均为越小越好
n = 200
t1 = np.random.uniform(0, 1, n)
t2 = np.random.uniform(0, 1-t1, n)
f1 = t1 + 0.05*np.random.randn(n)
f2 = t2 + 0.05*np.random.randn(n)
f3 = 1 - t1 - t2 + 0.05*np.random.randn(n)
f1, f2, f3 = np.clip(f1, 0, 1), np.clip(f2, 0, 1), np.clip(f3, 0, 1)
other_f1 = np.random.uniform(0.2, 1.0, 100)
other_f2 = np.random.uniform(0.2, 1.0, 100)
other_f3 = np.random.uniform(0.2, 1.0, 100)
F = np.vstack([np.column_stack([f1, f2, f3]),
               np.column_stack([other_f1, other_f2, other_f3])])

def non_dominated(F):
    """非支配筛选（各目标越小越好；最大化目标先取负）：True = 没有任何解在所有目标上不差且至少一项更好。"""
    F = np.asarray(F, float)
    return np.array([not np.any(np.all(F <= row, axis=1) & np.any(F < row, axis=1)) for row in F])

# ⛔ "前沿"必须是真正筛出来的非支配解，不能把带噪声采样的点直接当前沿画
front = non_dominated(F)
PF, DF = F[front], F[~front]

fig = plt.figure(figsize=(8, 6))
ax = fig.add_subplot(111, projection='3d')
# 被支配解
ax.scatter(DF[:, 0], DF[:, 1], DF[:, 2], s=8, alpha=0.15, color=COLORS['neutral'],
           label=f'被支配解（{len(DF)}）')
# Pareto 前沿（非支配解）
sc = ax.scatter(PF[:, 0], PF[:, 1], PF[:, 2], c=PF[:, 2], cmap='coolwarm', s=25, alpha=0.7,
                edgecolor='white', linewidth=0.3, zorder=3, label=f'非支配解（{len(PF)}）')

ax.set_xlabel('目标 f₁', fontsize=10, labelpad=6)
ax.set_ylabel('目标 f₂', fontsize=10, labelpad=6)
ax.set_zlabel('目标 f₃', fontsize=10, labelpad=8)
ax.view_init(elev=25, azim=135); ax.tick_params(labelsize=8)
fig.legend(fontsize=9, loc='upper left', frameon=False)   # 3D 轴内没有空角落，图例挂到画布上
fig.colorbar(sc, shrink=0.5, aspect=15, pad=0.1, label='f₃ 值')
fig.tight_layout()
save_fig(fig, 'figures/fig_pareto_3d.pdf')
```

---

## 20. 瀑布图（彩色渐变柱图 + 连接线 + 顶部数值标注）

**场景**：展示各因素对总量的累积贡献，如成本分解、误差分解。
**要点**：正负贡献用不同颜色、连接线、起止点标注、累积值标注。

```python
import numpy as np, matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

categories = ['初始值', '原材料', '人工', '运输', '税费', '折旧', '管理费', '利润', '最终值']
values = [100, -15, -20, -8, -12, -5, -3, 0, 0]
# 计算累积值
cumulative = [100]
for v in values[1:-1]:
    cumulative.append(cumulative[-1] + v)
cumulative.append(cumulative[-1])
values[-1] = cumulative[-1]

fig, ax = plt.subplots(figsize=(10, 5))
ax.grid(axis='y', alpha=0.12, linestyle='--'); ax.set_axisbelow(True)

bottoms = []
for i in range(len(categories)):
    if i == 0 or i == len(categories)-1:
        bottoms.append(0)
    else:
        bottoms.append(min(cumulative[i-1], cumulative[i]))

for i in range(len(categories)):
    if i == 0 or i == len(categories)-1:
        c = PALETTE[0]
        h = cumulative[i]
    elif values[i] >= 0:
        c = COLORS['up']
        h = values[i]
    else:
        c = COLORS['down']
        h = abs(values[i])

    ax.bar(i, h, bottom=bottoms[i], width=0.6,
           color=_lighten(c, 0.3), edgecolor=c, linewidth=1.3, zorder=3)

    # 数值标注
    val_y = bottoms[i] + h + 1
    sign = '+' if values[i] > 0 and i > 0 else ''
    ax.text(i, val_y, f'{sign}{values[i] if i < len(categories)-1 else cumulative[i]}',
            ha='center', va='bottom', fontsize=8.5, fontweight='bold', color=c)

    # 连接线
    if i < len(categories) - 1:
        ax.plot([i+0.3, i+0.7], [cumulative[i], cumulative[i]],
                color=COLORS['ref_line'], linewidth=0.8, linestyle='--', alpha=0.5)

ax.set_xticks(range(len(categories)))
ax.set_xticklabels(categories, fontsize=10, rotation=15, ha='right')
ax.set_ylabel('金额（万元）', fontsize=11)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_waterfall.pdf')
```

**⚠ 瀑布图定制生成注意事项：**
```python
# 1. 数值标注统一在柱形上方（va='bottom'），不要放在柱形下方（色块遮挡下方的节点）
# 2. 起止点有边框和 bbox，中间步骤无边框白底（视觉层次分明）
# 3. 连接信息在图例或图注标明：用颜色区分正向贡献和负向贡献
```

---

## 21. 气泡图 + KDE 联合分布（Jointplot 风格）

**场景**：展示两个变量的联合分布，气泡大小映射第三变量，边际分布用 KDE。
**要点**：中心散点/气泡图、上方和右方边际 KDE、颜色映射分组。

```python
import numpy as np, matplotlib.pyplot as plt
from scipy.stats import gaussian_kde
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

n = 150
x = np.random.normal(5, 2, n)
y = 0.6*x + np.random.normal(0, 1.5, n)
z = np.random.uniform(10, 80, n)

fig = plt.figure(figsize=(7, 7))
gs = fig.add_gridspec(2, 2, width_ratios=[4, 1], height_ratios=[1, 4],
                      hspace=0.05, wspace=0.05)
ax_main = fig.add_subplot(gs[1, 0])
ax_top = fig.add_subplot(gs[0, 0], sharex=ax_main)
ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)

# 主图：气泡
sc = ax_main.scatter(x, y, s=z*3, c=z, cmap='YlOrRd', alpha=0.6,
                     edgecolor='white', linewidth=0.5)
ax_main.set_xlabel('变量 X', fontsize=11); ax_main.set_ylabel('变量 Y', fontsize=11)

# 上方 KDE
kde_x = gaussian_kde(x)
xx = np.linspace(x.min()-1, x.max()+1, 200)
ax_top.fill_between(xx, kde_x(xx), alpha=0.3, color=PALETTE[0])
ax_top.plot(xx, kde_x(xx), color=PALETTE[0], linewidth=1.5)
ax_top.set_ylabel('密度', fontsize=9)
plt.setp(ax_top.get_xticklabels(), visible=False)

# 右方 KDE
kde_y = gaussian_kde(y)
yy = np.linspace(y.min()-1, y.max()+1, 200)
ax_right.fill_betweenx(yy, kde_y(yy), alpha=0.3, color=PALETTE[1])
ax_right.plot(kde_y(yy), yy, color=PALETTE[1], linewidth=1.5)
ax_right.set_xlabel('密度', fontsize=9)
plt.setp(ax_right.get_yticklabels(), visible=False)

for a in [ax_main, ax_top, ax_right]:
    a.spines['top'].set_visible(False); a.spines['right'].set_visible(False)

fig.colorbar(sc, ax=ax_right, shrink=0.6, label='气泡大小 Z')
fig.tight_layout()
save_fig(fig, 'figures/fig_bubble_joint.pdf')
```

---

## 22. 气泡图 + KDE 叠加

**场景**：展示散点分布密度，用 KDE 等高线叠加在散点上。
**要点**：散点+KDE 等高线、颜色映射密度、边际直方图。

```python
import numpy as np, matplotlib.pyplot as plt
from scipy.stats import gaussian_kde
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

n = 300
x = np.concatenate([np.random.normal(3, 1, n//2), np.random.normal(7, 1.5, n//2)])
y = np.concatenate([np.random.normal(5, 1.2, n//2), np.random.normal(3, 1, n//2)])

fig, ax = plt.subplots(figsize=(7, 6))
# KDE 等高线
kde = gaussian_kde(np.vstack([x, y]))
xg = np.linspace(x.min()-1, x.max()+1, 100)
yg = np.linspace(y.min()-1, y.max()+1, 100)
Xg, Yg = np.meshgrid(xg, yg)
Zg = kde(np.vstack([Xg.ravel(), Yg.ravel()])).reshape(Xg.shape)
ax.contourf(Xg, Yg, Zg, levels=10, cmap='Blues', alpha=0.3)
ax.contour(Xg, Yg, Zg, levels=6, colors=PALETTE[0], linewidths=0.8, alpha=0.5)

# 散点
ax.scatter(x, y, s=12, alpha=0.4, color=PALETTE[0], edgecolor='white', linewidth=0.3)

ax.set_xlabel('变量 X', fontsize=11); ax.set_ylabel('变量 Y', fontsize=11)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_bubble_kde.pdf')
```

---

## 23. K-means 聚类双面板图（外部轮廓 + 内部散点）

**场景**：聚类分析结果展示，上图为聚类散点与质心，下图为轮廓系数。
**要点**：不同聚类用不同颜色、质心标注、轮廓系数柱状图。

```python
import numpy as np, matplotlib.pyplot as plt
from scipy.stats import gaussian_kde
from sklearn.datasets import make_blobs
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

X, y_true = make_blobs(n_samples=300, centers=4, cluster_std=1.0)
from sklearn.cluster import KMeans
km = KMeans(n_clusters=4, random_state=42, n_init=10).fit(X)
labels = km.labels_
centers = km.cluster_centers_

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(5.0, 6.6), layout="constrained")

# 上图展示聚类散点
for k in range(4):
    mask = labels == k
    ax1.scatter(X[mask, 0], X[mask, 1], s=20, alpha=0.5, color=PALETTE[k],
               edgecolor='white', linewidth=0.3, label=f'簇 {k+1}')
ax1.scatter(centers[:, 0], centers[:, 1], s=200, color=COLORS['text'], marker='X',
           edgecolor='white', linewidth=2, zorder=5, label='质心')
ax1.set_xlabel('特征维度 1', fontsize=11); ax1.set_ylabel('特征维度 2', fontsize=11)
ax1.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8, loc='best')
ax1.spines['top'].set_visible(False); ax1.spines['right'].set_visible(False)

# 下图展示轮廓系数
from sklearn.metrics import silhouette_samples
sil = silhouette_samples(X, labels)
y_lower = 0
for k in range(4):
    cluster_sil = np.sort(sil[labels == k])
    y_upper = y_lower + len(cluster_sil)
    ax2.fill_betweenx(np.arange(y_lower, y_upper), 0, cluster_sil,
                       alpha=0.5, color=PALETTE[k])
    y_lower = y_upper + 5
avg_sil = np.mean(sil)
ax2.axvline(avg_sil, color=COLORS['down'], linewidth=1.5, linestyle='--',
           label=f'平均轮廓系数={avg_sil:.3f}')
ax2.set_xlabel('轮廓系数', fontsize=11)
sizes = np.bincount(labels)
ax2.set_yticks(np.cumsum(sizes) - sizes/2 + 5*np.arange(4), [f'簇 {i+1}' for i in range(4)])
ax2.set_ylim(0, y_lower + 72)
ax2.legend(fontsize=10, loc='upper left')
ax2.spines['top'].set_visible(False); ax2.spines['right'].set_visible(False)

save_fig(fig, 'figures/fig_kmeans_dual.pdf')
```

---

## 24. Hexbin 联合分布图（六边形分箱 + 边际直方图）

**场景**：大样本量的二维分布展示，hexbin 比散点更清晰。
**要点**：六边形分箱+颜色映射密度、边际直方图、回归线。

```python
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

n = 2000
x = np.random.normal(0, 2, n)
y = 0.5*x + np.random.normal(0, 1.5, n)

fig = plt.figure(figsize=(7, 7))
gs = gridspec.GridSpec(2, 2, width_ratios=[4, 1], height_ratios=[1, 4],
                       hspace=0.05, wspace=0.05)
ax_main = fig.add_subplot(gs[1, 0])
ax_top = fig.add_subplot(gs[0, 0], sharex=ax_main)
ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)

# 主图：hexbin
hb = ax_main.hexbin(x, y, gridsize=25, cmap='YlOrRd', mincnt=1, edgecolors='white', linewidths=0.3)
# 回归线
z = np.polyfit(x, y, 1)
p = np.poly1d(z)
x_line = np.linspace(x.min(), x.max(), 100)
ax_main.plot(x_line, p(x_line), '--', color=PALETTE[1], linewidth=1.8,
            label=f'$\\hat{{Y}}={z[0]:.3f}X{z[1]:+.1f}$')
ax_main.legend(loc='lower right', fontsize=9, framealpha=0.9)
ax_main.set_xlabel('X 变量', fontsize=11); ax_main.set_ylabel('Y 变量', fontsize=11)

# 上方直方图
ax_top.hist(x, bins=40, color=PALETTE[0], alpha=0.5, edgecolor='white', linewidth=0.5)
plt.setp(ax_top.get_xticklabels(), visible=False)
ax_top.set_ylabel('频数', fontsize=9)

# 右方直方图
ax_right.hist(y, bins=40, orientation='horizontal', color=PALETTE[1], alpha=0.5,
             edgecolor='white', linewidth=0.5)
plt.setp(ax_right.get_yticklabels(), visible=False)
ax_right.set_xlabel('频数', fontsize=9)

for a in [ax_main, ax_top, ax_right]:
    a.spines['top'].set_visible(False); a.spines['right'].set_visible(False)

fig.colorbar(hb, ax=ax_right, shrink=0.6, label='样本数')
fig.tight_layout()
save_fig(fig, 'figures/fig_hexbin_joint.pdf')
```

---

## 25. KDE 热力联合分布图（散点 + 热力图 + 边际密度）

**场景**：展示两个变量的联合密度分布，适合中等样本量。
**要点**：KDE 填充等高线+散点叠加、边际 KDE 曲线。

```python
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from scipy.stats import gaussian_kde
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

n = 500
x = np.concatenate([np.random.normal(2, 1, n//2), np.random.normal(6, 1.5, n//2)])
y = np.concatenate([np.random.normal(4, 1, n//2), np.random.normal(7, 1.2, n//2)])

fig = plt.figure(figsize=(7, 7))
gs = gridspec.GridSpec(2, 2, width_ratios=[4, 1], height_ratios=[1, 4],
                       hspace=0.05, wspace=0.05)
ax_main = fig.add_subplot(gs[1, 0])
ax_top = fig.add_subplot(gs[0, 0], sharex=ax_main)
ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)

# KDE 热力
kde = gaussian_kde(np.vstack([x, y]))
xg = np.linspace(x.min()-1, x.max()+1, 100)
yg = np.linspace(y.min()-1, y.max()+1, 100)
Xg, Yg = np.meshgrid(xg, yg)
Zg = kde(np.vstack([Xg.ravel(), Yg.ravel()])).reshape(Xg.shape)
ax_main.contourf(Xg, Yg, Zg, levels=12, cmap='Blues', alpha=0.5)
ax_main.scatter(x, y, s=8, alpha=0.3, color=PALETTE[0], edgecolor='none')

# 回归线 + 回归均值的 95% 置信带（不是预测区间）
z = np.polyfit(x, y, 1)
p = np.poly1d(z)
x_line = np.linspace(x.min(), x.max(), 100)
n_obs = len(x)
dof = n_obs - 2                                       # 一元线性回归估计了 2 个参数
s_resid = np.sqrt(np.sum((y - p(x))**2) / dof)        # 残差标准差（无偏，不能用 np.std 的 ddof=0）
se_line = s_resid * np.sqrt(1/n_obs + (x_line - x.mean())**2 / np.sum((x - x.mean())**2))
try:
    from scipy.stats import t as _t
    t_crit = _t.ppf(0.975, dof)                       # 小样本必须用 t 分位
except ImportError:
    t_crit = 1.96                                     # 缺 scipy 时退回正态近似：n 小时区间偏窄（覆盖率低于 95%）
ax_main.plot(x_line, p(x_line), '--', color=PALETTE[1], linewidth=2, label='回归线')
ax_main.fill_between(x_line, p(x_line) - t_crit*se_line, p(x_line) + t_crit*se_line,
                     alpha=0.15, color=PALETTE[1])
ax_main.legend(loc='upper left', fontsize=10, framealpha=0.9)
ax_main.set_xlabel('X 变量', fontsize=11); ax_main.set_ylabel('Y 变量', fontsize=11)

# 边际 KDE
kde_x = gaussian_kde(x)
xx = np.linspace(x.min()-1, x.max()+1, 200)
ax_top.fill_between(xx, kde_x(xx), alpha=0.3, color=PALETTE[0])
ax_top.plot(xx, kde_x(xx), color=PALETTE[0], linewidth=1.5)
plt.setp(ax_top.get_xticklabels(), visible=False)

kde_y = gaussian_kde(y)
yy = np.linspace(y.min()-1, y.max()+1, 200)
ax_right.fill_betweenx(yy, kde_y(yy), alpha=0.3, color=PALETTE[1])
ax_right.plot(kde_y(yy), yy, color=PALETTE[1], linewidth=1.5)
plt.setp(ax_right.get_yticklabels(), visible=False)

for a in [ax_main, ax_top, ax_right]:
    a.spines['top'].set_visible(False); a.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_kde_joint.pdf')
```

---

## 26. 散点 + 回归 + 边际密度图（通用版）

**场景**：通用的散点+回归+边际分布组合图，适合任何双变量分析。
**要点**：中心散点+回归线+置信区间、上方和右方边际 KDE。

```python
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from scipy.stats import gaussian_kde
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

n = 300
x = np.random.uniform(1, 10, n)
y = 2.5*x + np.random.normal(0, 3, n)

fig = plt.figure(figsize=(7, 7))
gs = gridspec.GridSpec(2, 2, width_ratios=[4, 1], height_ratios=[1, 4],
                       hspace=0.05, wspace=0.05)
ax_main = fig.add_subplot(gs[1, 0])
ax_top = fig.add_subplot(gs[0, 0], sharex=ax_main)
ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)

ax_main.scatter(x, y, s=15, alpha=0.4, color=PALETTE[0], edgecolor='white', linewidth=0.3)
z = np.polyfit(x, y, 1); p = np.poly1d(z)
x_line = np.linspace(x.min(), x.max(), 100)
ax_main.plot(x_line, p(x_line), '--', color=PALETTE[1], linewidth=2, label=f'y={z[0]:.2f}x{z[1]:+.1f}')
ax_main.legend(loc='upper left', fontsize=9)
ax_main.set_xlabel('X 变量', fontsize=11); ax_main.set_ylabel('Y 变量', fontsize=11)

kde_x = gaussian_kde(x)
xx = np.linspace(x.min()-0.5, x.max()+0.5, 200)
ax_top.fill_between(xx, kde_x(xx), alpha=0.3, color=PALETTE[0])
ax_top.plot(xx, kde_x(xx), color=PALETTE[0], linewidth=1.5)
plt.setp(ax_top.get_xticklabels(), visible=False)

kde_y = gaussian_kde(y)
yy = np.linspace(y.min()-1, y.max()+1, 200)
ax_right.fill_betweenx(yy, kde_y(yy), alpha=0.3, color=PALETTE[1])
ax_right.plot(kde_y(yy), yy, color=PALETTE[1], linewidth=1.5)
plt.setp(ax_right.get_yticklabels(), visible=False)

for a in [ax_main, ax_top, ax_right]:
    a.spines['top'].set_visible(False); a.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_scatter_marginal.pdf')
```

---

## 27. 3D 聚类散点图（彩色分组 + 原色边框点 + 文本标注）

**场景**：高维数据降维后的 3D 聚类可视化，如 PCA/t-SNE 降维到 3D。
**要点**：不同聚类用不同颜色、质心标注、视角选择。

```python
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
np.random.seed(42)

# 生成 3D 聚类数据
centers = np.array([[2,3,4], [6,2,7], [4,7,2], [8,6,5]])
n_per = 60
X = np.vstack([c + np.random.randn(n_per, 3)*0.8 for c in centers])
labels = np.repeat(range(4), n_per)

fig = plt.figure(figsize=(8, 6))
ax = fig.add_subplot(111, projection='3d')

for k in range(4):
    mask = labels == k
    ax.scatter(X[mask,0], X[mask,1], X[mask,2], s=20, alpha=0.5,
              color=PALETTE[k], edgecolor='white', linewidth=0.3, label=f'簇 {k+1}')
    ax.scatter(*centers[k], s=150, color=PALETTE[k], marker='X',
              edgecolor='white', linewidth=2, zorder=5)

ax.set_xlabel('维度 1', fontsize=11, labelpad=6)
ax.set_ylabel('维度 2', fontsize=11, labelpad=6)
ax.set_zlabel('维度 3', fontsize=11, labelpad=8)
ax.view_init(elev=20, azim=45)
fig.tight_layout()
# 3D 轴的整个投影框都算数据区：图例挂到画布左上角（方形 3D 框左侧的空白），不放进轴内
fig.legend(loc='upper left', bbox_to_anchor=(0.005, 0.995), fontsize=10, framealpha=0.9)
save_fig(fig, 'figures/fig_3d_cluster.pdf')
```

**⚠ 3D 聚类图定制生成注意事项：**
```python
# 1. 约束标签放在约束线的端点附近，不要放在空间中间
# 2. 膝点标注的 arrowprops 用虚线，标注文字远离约束线的空白处
# 3. 等高线标签用 clabel 自动放置，不要手动排（容易和约束线重叠）
```

## 28. 可行域图（约束满足分区 + 边界 + 最优点）

**场景**：约束优化 / 参数搜索里，在**两个决策变量**的平面上画出"哪些组合可行、哪些违反约束"，
并标出可行域边界与最优解。适用：线性规划可行域、参数扫描的达标区、
碰撞/干涉判定的安全区（如"(螺距, 盘入圈数) 平面上是否碰撞"）、多约束交集区。
**要点**：可行域是**离散的可行/不可行二分区**（不是连续目标值——那是等高线 #14）。
用 `contourf` 的两档色 或 `pcolormesh` 掩膜画可行/违反两片，叠约束边界线，标最优点。
⛔ 不要把可行域画成一堆散点或条形——那读不出"区域"和"边界"。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

# ── 数据：两个决策变量网格 + 每点是否可行（真实项目从求解结果读；此处可复现演示）
# 例：x=螺距 pitch∈[0.35,0.55]m, y=盘入圈数 turns∈[1,16]，可行=不碰撞
px = np.linspace(0.35, 0.55, 120)
ty = np.linspace(1.0, 16.0, 120)
X, Y = np.meshgrid(px, ty)
# feasible[i,j]=1 表示该(pitch,turns)组合满足约束（真实项目用求解器逐点判定）
margin = (X - 0.44) * 40 - (Y - 8.0) * 0.6            # 演示用的约束裕度函数
feasible = (margin >= 0).astype(float)

fig, ax = plt.subplots(figsize=(6.6, 5.2))
# 两档填充：可行=主色浅版、违反=灰浅版（语义清晰，不用花哨渐变）
cmap2 = ListedColormap([_lighten(COLORS['down'], 0.72), _lighten(PALETTE[0], 0.55)])
ax.contourf(X, Y, feasible, levels=[-0.5, 0.5, 1.5], cmap=cmap2, zorder=2)
# 可行域边界线（margin=0 那条）
ax.contour(X, Y, margin, levels=[0], colors=[PALETTE[0]], linewidths=2.0, zorder=4)

# 关键阈值参考线（如题给的临界螺距）+ 线旁短标签（不写文字框）
p_crit = 0.44
ax.axvline(p_crit, ls='--', lw=1.4, color=PALETTE[1], zorder=5)
ax.text(p_crit + 0.003, ty.max(), f'临界螺距 {p_crit}', rotation=90, fontsize=8.4,
        ha='left', va='top', color=PALETTE[1], fontweight='bold')

# 最优点：白描边让它从填充里跳出来 + 一个短标签
opt_x, opt_y = 0.45, 11.5
ax.scatter([opt_x], [opt_y], s=150, marker='*', color=PALETTE[4], zorder=8,
           edgecolors='white', linewidths=1.2)
ax.text(opt_x + 0.004, opt_y, ' 最优', fontsize=8.6, va='center',
        color=PALETTE[4], fontweight='bold')

# 可行/违反用图例说明（不在图内写整句），图例去框
legend_items = [
    Line2D([], [], marker='s', ls='', markersize=10, markerfacecolor=_lighten(PALETTE[0], 0.55),
           markeredgecolor=PALETTE[0], label='可行域'),
    Line2D([], [], marker='s', ls='', markersize=10, markerfacecolor=_lighten(COLORS['down'], 0.72),
           markeredgecolor=COLORS['down'], label='违反约束'),
    Line2D([], [], color=PALETTE[0], lw=2.0, label='可行边界'),
]
ax.legend(handles=legend_items, frameon=False, fontsize=8.6, loc='lower left',
          handlelength=1.6, labelspacing=0.3, borderpad=0.25)

ax.set_xlabel('螺距 $p$ (m)', fontsize=10.4)
ax.set_ylabel('盘入圈数', fontsize=10.4)
ax.set_xticks([0.35, 0.40, 0.44, 0.50, 0.55])        # 临界值 0.44 进刻度
ax.set_yticks([1, 4, 8, 12, 16])
ax.tick_params(labelsize=9.0)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.set_title('(a) 参数平面可行域与最优解', fontsize=11.4, fontweight='bold', loc='left', pad=6)

fig.subplots_adjust(left=0.10, right=0.97, bottom=0.10, top=0.93)
save_fig(fig, 'figures/fig_feasible_region.pdf')
```

**注意事项**：
```python
# 1. ⛔ 可行域是"分区"不是"目标值"：用 contourf 两档色 或 pcolormesh 掩膜画可行/违反两片，
#    不要用连续 colormap（那读者分不清哪片可行）；更不要退化成散点/条形（读不出区域和边界）。
# 2. 结论（可行域面积占比、最优解坐标与目标值、临界约束是哪条）写进 LaTeX \caption{}，
#    图内只留：边界线 + 阈值线旁短标签 + 最优点一个短标签。不要在图内写多行结论框。
# 3. 边界线用 contour(margin, levels=[0]) 从裕度函数精确画，不要手描一条近似线。
# 4. 多条约束时：每条约束画一条边界线（不同线型），可行域是它们的交集；
#    约束多于 4 条时考虑只画"起决定作用"的活跃约束，其余进 caption 说明。
# 5. 真实项目的 feasible 矩阵必须来自求解器逐点判定（碰撞检测/约束校验），不要用演示裕度函数编造。
```

## 29. 离散状态栅格图（仿真逐帧/逐时隙状态热图）

**场景**：把离散事件仿真、排队/调度、重传轮次、设备状态机的**逐帧逐单元状态**铺成栅格，
一眼看出"什么时候谁在什么状态"。适用：CSMA/CA 时隙占用、机器加工甘特栅格、
病床/车位占用、重传轮次分布、元胞自动机时空快照。
**要点**：状态是**离散类别**（不是连续值），所以必须用 `ListedColormap` + `BoundaryNorm`
配离散色带，`colorbar` 的刻度标签写成人话（"首传成功/1轮重传/..."）；格子间加白描边分隔。
⛔ 不要用连续 colormap（viridis 之类）画离散状态 —— 读者无法判断色深对应哪一档。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

# ── 数据：n_unit 行(单元/槽位) × n_frame 列(帧/时隙)，值 = 离散状态编码
#    真实项目里从仿真结果 JSON 读；此处用可复现的随机演示
rng = np.random.default_rng(7)
n_unit, n_frame = 16, 40
Z = rng.choice([0, 1, 2, 3], size=(n_unit, n_frame), p=[0.70, 0.18, 0.09, 0.03])
Z = Z.astype(float)
Z[rng.random(Z.shape) < 0.05] = np.nan          # 空缺单元用 nan，画成空白不画死0

STATE_NAMES = ['0（首传成功）', '1 轮重传', '2 轮', '3 轮']
# 离散色带：低档用浅色、高档用醒目色（语义递进），一律走 PALETTE 派生
CMAP = ListedColormap([_lighten(PALETTE[2], 0.42), _lighten(PALETTE[5], 0.20),
                       PALETTE[1], PALETTE[4]])
BOUNDS = [-0.5, 0.5, 1.5, 2.5, 3.5]            # 每档一个区间，边界卡在半整数
NORM = BoundaryNorm(BOUNDS, CMAP.N)

fig, ax = plt.subplots(figsize=(7.2, 4.4))
pc = ax.pcolormesh(np.arange(n_frame + 1) - 0.5, np.arange(n_unit + 1) - 0.5,
                   np.ma.masked_invalid(Z), cmap=CMAP, norm=NORM,
                   edgecolors='white', linewidth=0.30, zorder=3)

cb = fig.colorbar(pc, ax=ax, shrink=0.82, aspect=16, pad=0.03, ticks=[0, 1, 2, 3])
cb.set_ticklabels(STATE_NAMES)                  # ★ 离散标签写人话，不写 0/1/2/3
cb.set_label('该单元的状态档位', fontsize=10)
cb.ax.tick_params(labelsize=8.4)

ax.set_xlabel('帧 / 时隙序号 $k$', fontsize=10)
ax.set_ylabel('单元 / 槽位序号', fontsize=10)
ax.set_xticks([0, 9, 19, 29, 39]); ax.set_xticklabels(['1', '10', '20', '30', '40'])
ax.set_yticks([0, 3, 7, 11, 15]);  ax.set_yticklabels(['1', '4', '8', '12', '16'])
ax.tick_params(labelsize=9)
ax.set_title('(a) 仿真逐帧状态栅格', fontsize=11, fontweight='bold', loc='left', pad=6)

# save_fig 先处理中文公式混排，再按画布类型布局。
save_fig(fig, 'figures/fig_state_grid.pdf')
```

**注意事项**：
```python
# 1. ⛔ 栅格铺满坐标区，图内没有空白可放文字 —— 统计结论（首传成功率/最大重传轮次/丢包数/
#    仿真总帧数）一律写进 LaTeX \caption{}，不要用 ax.text 压在格子上（会盖住首行数据）。
# 2. 展示帧数控制在 30-60 列：真实仿真跑几千帧时取前 N 帧展示，并在 caption 说明
#    "取前 40 帧展示，共运行 1200 帧"，不要把几千列硬塞进一张图（格子细成条纹看不清）。
# 3. 空缺/未定义单元用 np.nan + masked_invalid 画成空白，不要填 0 —— 填 0 会被误读成"状态0"。
# 4. 状态超过 5 档时考虑合并语义相近的档（如"3轮及以上"归一档），离散色带超过 5 色难分辨。
# 5. 若要同时看"状态"和"数值"（如重传轮次+时长），拆成上下两个 panel 共享 x 轴，
#    不要在一个格子里塞两种编码。
```
