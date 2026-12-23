# Advanced Figure Recipes — Clean Academic Edition

High-impact, SCI-quality figure types with clean, publication-ready styling.
Every recipe features: solid colors, single-layer semi-transparent fills, annotation boxes,
subtle grids (alpha=0.15), and minimal decoration. Titles are handled by LaTeX captions.

> **配色规范**: 所有配方统一使用 `PALETTE[n]`（主色系列）或 `COLORS['xxx']`（语义色，如 `_lighten()` 浅色填充）。禁止硬编码 hex 色值。
> **标题规范**: 所有配方不使用 `set_title()`，而由 LaTeX `\caption{}` 处理。
> **格式规范**: 统一去掉 top/right spines；标注框统一用 `bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor=..., alpha=0.9)`。
> **曲线原则**: 不使用多段拟合模拟（n_seg=30/40/50/60/80），而用简单的 `plot()`/`hlines()`/`fill_between()`。

---

## 1. Lollipop Chart — 棒棒糖图（渐变色茎 + 排名徽章 + 中位数参考线）

**场景**: 按单一指标对方法/方案排名。比柱状图更简洁，常见于 Nature/Science。
**防重叠**: 数值标签放在最高分右侧的固定数值列（不贴圆点），徽章与中位数标注用 offset points 定位，任何坐标比例下都不压点、不被参考线穿过。
**风格**: 渐变色从紫罗兰（高分）过渡到珊瑚橙（低分）；线粗、圆点大小也随分数渐变。前三名有排名徽章。中位数参考线分割图面。
**⚠ 关键要点**: 茎线从 x=0 开始；颜色按 HSL 明度线性渐变（避免相邻项同色）；前三名实心圆徽章。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten, smart_labels
setup_style()
import matplotlib.pyplot as plt
import matplotlib.colors as mc
import numpy as np
import colorsys

methods = ['Ours', 'Baseline-A', 'Baseline-B', 'Baseline-C', 'Baseline-D']
scores = [0.923, 0.887, 0.862, 0.841, 0.815]

n = len(methods)
score_min, score_max = min(scores), max(scores)
score_range = score_max - score_min if score_max > score_min else 1

# ── 渐变配色：从紫罗兰 → 珊瑚橙（明度和色相同时渐变）
color_top = '#7B6BA5'     # 紫罗兰（高分，偏冷一点）
color_bottom = '#E08B74'  # 珊瑚橙（低分，偏暖）

def interpolate_color(c1, c2, t):
    """HSL 空间插值：t=0 返回 c1，t=1 返回 c2"""
    r1, g1, b1 = mc.to_rgb(c1)
    r2, g2, b2 = mc.to_rgb(c2)
    h1, l1, s1 = colorsys.rgb_to_hls(r1, g1, b1)
    h2, l2, s2 = colorsys.rgb_to_hls(r2, g2, b2)
    if abs(h2 - h1) > 0.5:
        if h1 < h2: h1 += 1.0
        else: h2 += 1.0
    h = (h1 + (h2 - h1) * t) % 1.0
    l = l1 + (l2 - l1) * t
    s = s1 + (s2 - s1) * t
    return colorsys.hls_to_rgb(h, l, s)

item_colors = [interpolate_color(color_top, color_bottom, i / (n - 1) if n > 1 else 0) for i in range(n)]

# ── 自适应高度（每项 0.46 高度 + 上下留白）
_fig_h = max(4, n * 0.46 + 1.8)
fig, ax = plt.subplots(figsize=(5.5, _fig_h))   # 宽 = Word 插图上限，字号不被放大，长方法名不被截断
y_pos = np.arange(n)

# 极浅网格线
ax.grid(axis='x', alpha=0.12, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

# 中位数参考线（置于底层）
median_val = np.median(scores)
ax.axvline(median_val, color=COLORS['ref_line'], linestyle=':', linewidth=1.0, alpha=0.5, zorder=1)

# ── 主体：渐变色茎线 + 渐变圆点
for i, (m, s) in enumerate(zip(methods, scores)):
    c = item_colors[i]
    ratio = (s - score_min) / score_range
    lw = 1.6 + 2.0 * ratio

    # 茎线从 0 开始
    ax.plot([0, s], [y_pos[i], y_pos[i]],
            color=c, linewidth=lw, zorder=3, solid_capstyle='round')

    # 端点圆点 —— 大小随分数渐变
    dot_size = 55 + 120 * ratio
    ax.scatter(s, y_pos[i], color=c, s=dot_size, zorder=5,
               edgecolors='white', linewidths=1.8)

    # 数值标签 —— 固定数值列：统一锚在最高分右侧 12pt（offset points 与轴跨度无关），
    # 不贴各自圆点：茎线从 0 开始时分数挤在右端，贴点写会压住圆点/被中位数线穿过
    ax.annotate(f'{s:.3f}', xy=(score_max, y_pos[i]), xytext=(12, 0),
                textcoords='offset points',
                fontsize=8.5, fontweight='bold' if i < 3 else 'normal',
                color=c, va='center', ha='left')

    # ── 排名徽章区域：锚在茎线起点 x=0 左侧 12pt
    rank = i + 1
    if rank <= 3:
        # 圆形徽章用文字自带的 circle 底框：按点数绘制，任何坐标比例下都是正圆
        # （plt.Circle 半径按 x 数据单位算，x/y 比例不同会拉成横跨半幅的椭圆）
        ax.annotate(str(rank), xy=(0, y_pos[i]), xytext=(-12, 0),
                    textcoords='offset points',
                    fontsize=8.5, fontweight='bold', color='white',
                    ha='center', va='center', zorder=7,
                    bbox=dict(boxstyle='circle,pad=0.3',
                              facecolor=_lighten(c, 0.15), edgecolor='none'))
    else:
        ax.annotate(str(rank), xy=(0, y_pos[i]), xytext=(-12, 0),
                    textcoords='offset points',
                    fontsize=7.5, color=_lighten(c, 0.2),
                    ha='center', va='center', fontweight='bold')

# 第一名背景高亮条
ax.axhspan(y_pos[0] - 0.42, y_pos[0] + 0.42, alpha=0.06,
           color=item_colors[0], zorder=0)

# 中位数标注 —— 置于图的顶部、参考线左侧（居中写在线上会被虚线穿过）
ax.annotate(f'中位数 {median_val:.3f}', xy=(median_val, -0.9), xytext=(-6, 0),
            textcoords='offset points',
            fontsize=8, color=COLORS['ref_line'], ha='right', va='center',
            bbox=dict(boxstyle='round,pad=0.25', facecolor='white',
                      edgecolor=COLORS['ref_line'], alpha=0.85))

ax.set_yticks(y_pos)
ax.set_yticklabels(methods, fontsize=10)
ax.set_xlabel('F1 Score', fontsize=11)
# 左留 10% 给徽章，右留 20% 给数值列（按整轴跨度留，不按分数极差）
ax.set_xlim(-score_max * 0.10, score_max * 1.20)
ax.set_ylim(n - 0.5, -1.4)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_lollipop.pdf')
```

**⚠ 易踩的坑（棒棒糖图专用）：**
```python
# 1. ylim 上方留空：ax.set_ylim(n-0.5, -1.4)，给中位数标注留空间
# 2. xlim 按整轴跨度留余量（右 score_max*1.20 给数值列，左 -score_max*0.10 给徽章）；
#    茎线从 0 开始时不能按 score_range 留 —— 极差只占整轴一成，按它留等于没留
# 3. 数值标签用固定数值列：xy=(score_max, y) + xytext=(12, 0) offset points，
#    不贴各自圆点写（贴点写会压住大圆点、低于中位数的还会被中位数虚线穿过）
# 4. 排名徽章用 annotate + bbox=dict(boxstyle='circle')：底框按点数绘制，永远是正圆；
#    ⛔ 不要用 plt.Circle + transData —— 半径按 x 数据单位算，x/y 比例不同就拉成大椭圆
# 5. 中位数标注放在 y=-0.9（图面上方）、参考线左侧（ha='right' + 左移 6pt），需要配合上方留空设置
# 6. 画布宽 5.5in（= Word 插图上限）：再宽会被按比例放大字号，y 轴方法名撑出画布后被截成"Baseline…"
# 7. 当条目数 >15 时，_fig_h 公式自动增高（每项 0.46 高度不会挤压）
```

---

## 2. Dumbbell Chart — 哑铃图（连接线 + 变化率 + 显著性标记）

**场景**: 前后对比、两组差异。比分组柱状图更直观。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import numpy as np

metrics = ['Accuracy', 'Prec.', 'Recall', 'F1', 'AUC']
before = [0.82, 0.79, 0.85, 0.81, 0.88]
after = [0.91, 0.88, 0.90, 0.89, 0.94]

# ── 自适应高度
_fig_h = max(3.5, len(metrics) * 0.7 + 1)
fig, ax = plt.subplots(figsize=(8, _fig_h))
y = np.arange(len(metrics))

# Subtle grid
ax.grid(axis='x', alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

# Simple connector lines + arrow heads
for i in range(len(metrics)):
    delta = after[i] - before[i]
    pct_change = delta / before[i] * 100
    # Simple connector line
    ax.plot([before[i], after[i]], [y[i], y[i]],
            color=PALETTE[2], linewidth=2.0, solid_capstyle='round')
    # Arrow head at the "after" end
    ax.annotate('', xy=(after[i], y[i]), xytext=(after[i] - 0.012, y[i]),
                arrowprops=dict(arrowstyle='->', color=PALETTE[0], lw=2.0))

    # Before / After dots
    ax.scatter(before[i], y[i], color=PALETTE[3], s=80, zorder=3,
               edgecolors='white', linewidths=1.0, label='Before' if i == 0 else '')
    ax.scatter(after[i], y[i], color=PALETTE[0], s=80, zorder=3,
               edgecolors='white', linewidths=1.0, label='After' if i == 0 else '')

    # % change label
    ax.text(after[i] + 0.015, y[i] - 0.15, f'+{delta:.2f} ({pct_change:+.1f}%)',
            va='center', fontsize=8, color=PALETTE[0], fontweight='bold')

    # Significance marker (stars)
    if pct_change > 8:
        sig = '***'
    elif pct_change > 5:
        sig = '**'
    else:
        sig = '*'
    ax.text(after[i] + 0.015, y[i] + 0.2, sig, va='center', fontsize=9,
            color=COLORS['down'], fontweight='bold')

ax.set_yticks(y)
ax.set_yticklabels(metrics, fontsize=10)
ax.set_xlabel('Score', fontsize=11)
ax.legend(loc='lower right', frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9,
          fancybox=True, shadow=False)
ax.invert_yaxis()
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_dumbbell.pdf')
```

**⚠ 易踩的坑（哑铃图专用）：**
```python
# 1. % change 标签和星号分两行（y 偏移 -0.15 和 +0.2），不要放在一行
# 2. xlim 右侧留 15% 余量，给 % change 标签和星号留空间
# 3. 当 before/after 值很接近（差 <0.02）时，标签会重叠 → 只标注 after 值
# 4. 图例放 lower right（因为通常数据在上方，不会遮挡）
```

---

## 3. Slope Chart — 斜率图（颜色编码线 + 排名变化标注）

**场景**: 跨条件的排名/趋势变化。比分组柱状图更清晰地展示交叉变化。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import numpy as np

methods = ['Method-A', 'Method-B', 'Method-C', 'Method-D']
dataset1 = [0.92, 0.88, 0.85, 0.90]
dataset2 = [0.87, 0.91, 0.89, 0.86]

fig, ax = plt.subplots(figsize=(6, 5.5))

# Subtle grid
ax.grid(axis='y', alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

# Compute ranks
rank1 = list(np.argsort(np.argsort([-v for v in dataset1])) + 1)
rank2 = list(np.argsort(np.argsort([-v for v in dataset2])) + 1)

for i, m in enumerate(methods):
    diff = dataset2[i] - dataset1[i]
    # Green = improve, Red = decline
    base_color = COLORS['up'] if diff >= 0 else COLORS['down']

    # Simple line connecting two points
    ax.plot([0, 1], [dataset1[i], dataset2[i]], color=base_color,
            linewidth=2.5, solid_capstyle='round')

    # Endpoints
    ax.scatter([0], [dataset1[i]], color=base_color, s=90, zorder=5,
               edgecolors='white', linewidths=1.2)
    ax.scatter([1], [dataset2[i]], color=base_color, s=90, zorder=5,
               edgecolors='white', linewidths=1.2)

    # Value labels
    ax.text(-0.08, dataset1[i], f'{dataset1[i]:.2f}', ha='right', va='center',
            fontsize=9, color=base_color)
    ax.text(1.08, dataset2[i], f'{dataset2[i]:.2f}', ha='left', va='center',
            fontsize=9, color=base_color)

    # Rank change annotation
    rank_delta = rank1[i] - rank2[i]  # positive = improved rank
    if rank_delta != 0:
        arrow_sym = '↑' if rank_delta > 0 else '↓'
        rank_color = COLORS['up'] if rank_delta > 0 else COLORS['down']
        ax.text(1.22, dataset2[i], f'{m} {arrow_sym}{abs(rank_delta)}',
                ha='left', va='center', fontsize=8, color=rank_color,
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor=rank_color, alpha=0.9))
    else:
        ax.text(1.22, dataset2[i], f'{m} →', ha='left', va='center',
                fontsize=8, color=COLORS['ref_line'])

ax.set_xticks([0, 1])
ax.set_xticklabels(['Dataset-1', 'Dataset-2'], fontsize=11)
ax.set_xlim(-0.35, 1.65)
ax.set_ylim(min(dataset1 + dataset2) - 0.03, max(dataset1 + dataset2) + 0.03)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.spines['bottom'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_slope.pdf')
```

**⚠ 易踩的坑（Slope Chart 专用）：**
```python
# 1. 当多条数值标签重叠时，只标注变化最大的 2-3 条线，其余省略
# 2. 右侧排名变化标注用 bbox 白底，防止与数值标签混在一起
# 3. xlim 左侧留 0.35，给标签留空间（ax.set_xlim(-0.35, 1.65)）
# 4. 值域较窄（如数值在 0.85-0.92 之间）时，ylim 不要从 0 开始，放大差异
```


---

## 4. Bump Chart — 凹凸图（色带高亮 + 两端排名标签 + "本文"高亮）

**场景**: 跟踪跨数据集/指标的排名变化。比表格更直观。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
import matplotlib.pyplot as plt
import numpy as np

methods = ['Ours', 'BERT', 'GPT', 'RoBERTa']
datasets = ['MNLI', 'QQP', 'SST-2', 'QNLI']
ranks = [[1, 1, 2, 1], [3, 2, 1, 3], [2, 3, 3, 2], [4, 4, 4, 4]]

fig, ax = plt.subplots(figsize=(8, 5))
x = np.arange(len(datasets))

# Subtle grid
ax.grid(axis='y', alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

for i, (m, r) in enumerate(zip(methods, ranks)):
    is_ours = (i == 0)
    lw = 3.5 if is_ours else 1.8
    alpha_line = 1.0 if is_ours else 0.55
    ms = 14 if is_ours else 9

    # Gradient ribbon for "Ours"
    if is_ours:
        for k in range(len(x) - 1):
            x_fill = np.linspace(x[k], x[k + 1], 50)
            y_fill = np.interp(x_fill, x, r)
            ax.fill_between(x_fill, y_fill - 0.15, y_fill + 0.15,
                            alpha=0.15, color=PALETTE[0])

    # Line
    ax.plot(x, r, 'o-', color=PALETTE[i], linewidth=lw, markersize=ms,
            label=m, zorder=3 + (1 if is_ours else 0), alpha=alpha_line,
            markeredgecolor='white', markeredgewidth=1.5 if is_ours else 0.8)

    # Rank labels at both ends
    ax.text(x[0] - 0.2, r[0], f'#{r[0]} {m}', va='center', ha='right',
            fontsize=9, color=PALETTE[i],
            fontweight='bold' if is_ours else 'normal')
    ax.text(x[-1] + 0.2, r[-1], f'#{r[-1]} {m}', va='center', ha='left',
            fontsize=9, color=PALETTE[i],
            fontweight='bold' if is_ours else 'normal')

# Highlight box for "Ours"
ax.annotate('★ Ours: Rank #1 in 3/4 datasets',
            xy=(x[0], ranks[0][0]), xytext=(x[0] + 0.5, ranks[0][0] - 0.6),
            fontsize=8.5, color=PALETTE[0], fontweight='bold',
            arrowprops=dict(arrowstyle='->', color=PALETTE[0], lw=1.2),
            bbox=dict(boxstyle='round,pad=0.3', facecolor='white',
                      edgecolor=PALETTE[0], alpha=0.9))

ax.set_xticks(x)
ax.set_xticklabels(datasets, fontsize=10)
ax.set_yticks([1, 2, 3, 4])
ax.set_yticklabels(['1st', '2nd', '3rd', '4th'], fontsize=10)
ax.set_ylabel('Rank', fontsize=11)
ax.invert_yaxis()
ax.set_xlim(-0.6, len(datasets) - 0.4)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_bump.pdf')
```

**⚠ 易踩的坑（Bump Chart 专用）：**
```python
# 1. 两端排名标签用 ha='right'/ha='left'，不要用 ha='center'（会与线重叠）
# 2. xlim 左侧留 0.6，给两端标签留空间
# 3. 高亮标注不要与排名标签重叠：xytext 偏移至少 0.5 个单位
# 4. 方法数 >6 时，只标注首尾两端，省略中间（减少图面杂乱）
```

---

## 5. Sankey Diagram — 桑基图（D3 风格，矩形节点 + 贝塞尔流带）

**场景**: 资源分配、数据流向、能量流、用户路径。矩形节点（高度=流量）+ 半透明贝塞尔曲线连接带（按 source 分色）。

⛔ **不要用 `matplotlib.sankey.Sankey`**——它出来是"动物形状/箭头风格"，标签重叠、比例失真、整体丑。下面这套用 path + Bezier 手写，是 D3.js / Plotly 风格的现代 Sankey。

```python
import shutil, os
os.makedirs('_utils', exist_ok=True)
for f in ['plot_utils.py']:
    src = os.path.join(os.path.dirname(__file__), f)
    if os.path.exists(src):
        shutil.copy2(src, f'_utils/{f}')

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.path import Path
from matplotlib.patches import PathPatch, Rectangle
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()


def draw_sankey(ax, source_nodes, target_nodes, flows,
                source_colors=None, target_colors=None,
                left_x=0.10, right_x=0.90,
                node_width=0.025, node_gap=0.03,
                title_top=None):
    """D3 风格 Sankey 图（矩形节点 + 贝塞尔流带）。

    Args:
        source_nodes: list of (name, total_value)，例如 [('国产', 1473), ('俄罗斯', 1500)]
        target_nodes: list of (name, total_value)，例如 [('总供给', 3000)]
        flows: list of dict {source_idx: int, target_idx: int, value: float}
        source_colors / target_colors: 可选，None 时自动按 PALETTE 分色
        node_width: 矩形宽度（相对坐标 0-1）
        node_gap: 同侧节点间垂直间距
        title_top: 顶部副标题（如"流量守恒 (万 m³)"）
    """
    total_src = sum(v for _, v in source_nodes)
    total_tgt = sum(v for _, v in target_nodes)
    if abs(total_src - total_tgt) > 1e-3:
        raise ValueError(f'流量不守恒：source 合计 {total_src} ≠ target 合计 {total_tgt}')

    Y_MARGIN = 0.08
    avail_h_src = (1 - 2 * Y_MARGIN) - node_gap * max(0, len(source_nodes) - 1)
    avail_h_tgt = (1 - 2 * Y_MARGIN) - node_gap * max(0, len(target_nodes) - 1)

    src_ranges = []
    y = 1 - Y_MARGIN
    for _, v in source_nodes:
        h = v / total_src * avail_h_src
        src_ranges.append((y - h, y))
        y = y - h - node_gap

    tgt_ranges = []
    y = 1 - Y_MARGIN
    for _, v in target_nodes:
        h = v / total_tgt * avail_h_tgt
        tgt_ranges.append((y - h, y))
        y = y - h - node_gap

    if source_colors is None:
        source_colors = [PALETTE[i % len(PALETTE)] for i in range(len(source_nodes))]
    if target_colors is None:
        target_colors = [COLORS.get('text', '#444444')] * len(target_nodes)

    # 左侧节点矩形 + 标签
    for i, ((name, v), (y0, y1)) in enumerate(zip(source_nodes, src_ranges)):
        rect = Rectangle((left_x - node_width / 2, y0), node_width, y1 - y0,
                         facecolor=source_colors[i], edgecolor='none', alpha=0.92, zorder=3)
        ax.add_patch(rect)
        ax.text(left_x - node_width / 2 - 0.012, (y0 + y1) / 2,
                f'{name}\n{v:g}',
                ha='right', va='center', fontsize=9,
                color=COLORS.get('text', '#222'), fontweight='bold')

    # 右侧节点矩形 + 标签
    for i, ((name, v), (y0, y1)) in enumerate(zip(target_nodes, tgt_ranges)):
        rect = Rectangle((right_x - node_width / 2, y0), node_width, y1 - y0,
                         facecolor=target_colors[i], edgecolor='none', alpha=0.92, zorder=3)
        ax.add_patch(rect)
        ax.text(right_x + node_width / 2 + 0.012, (y0 + y1) / 2,
                f'{name}\n{v:g}',
                ha='left', va='center', fontsize=9,
                color=COLORS.get('text', '#222'), fontweight='bold')

    # 贝塞尔流带
    src_top_used = [r[1] for r in src_ranges]
    tgt_top_used = [r[1] for r in tgt_ranges]

    for flow in flows:
        si, ti, val = flow['source_idx'], flow['target_idx'], flow['value']
        s_h = val / total_src * avail_h_src
        t_h = val / total_tgt * avail_h_tgt
        s_y_top = src_top_used[si]; s_y_bot = s_y_top - s_h; src_top_used[si] = s_y_bot
        t_y_top = tgt_top_used[ti]; t_y_bot = t_y_top - t_h; tgt_top_used[ti] = t_y_bot

        mid_x = (left_x + right_x) / 2
        path_data = [
            (Path.MOVETO,    (left_x + node_width / 2, s_y_top)),
            (Path.CURVE4,    (mid_x, s_y_top)),
            (Path.CURVE4,    (mid_x, t_y_top)),
            (Path.CURVE4,    (right_x - node_width / 2, t_y_top)),
            (Path.LINETO,    (right_x - node_width / 2, t_y_bot)),
            (Path.CURVE4,    (mid_x, t_y_bot)),
            (Path.CURVE4,    (mid_x, s_y_bot)),
            (Path.CURVE4,    (left_x + node_width / 2, s_y_bot)),
            (Path.CLOSEPOLY, (left_x + node_width / 2, s_y_top)),
        ]
        codes, verts = zip(*path_data)
        flow_color = flow.get('color', source_colors[si])
        patch = PathPatch(Path(verts, codes),
                          facecolor=flow_color, edgecolor='none', alpha=0.42, zorder=2)
        ax.add_patch(patch)

    if title_top:
        ax.text(0.5, 0.98, title_top, ha='center', va='top',
                fontsize=10, color=COLORS.get('text', '#444'), fontweight='bold')

    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.set_aspect('auto'); ax.axis('off')


# ── 示例 1: 多 source → 单 target（资源分配场景）
fig, ax = plt.subplots(figsize=(9, 5))
source_nodes = [('国产', 1473), ('俄罗斯', 1500), ('卡塔尔', 27)]
target_nodes = [('总供给 = 需求 (万 m³)', 3000)]
flows = [
    {'source_idx': 0, 'target_idx': 0, 'value': 1473},
    {'source_idx': 1, 'target_idx': 0, 'value': 1500},
    {'source_idx': 2, 'target_idx': 0, 'value': 27},
]
draw_sankey(ax, source_nodes, target_nodes, flows,
            title_top='问题一 最优供应量分配（流量守恒，万 m³）')

auto_rate = 1473 / 3000 * 100
import_rate = (1500 + 27) / 3000 * 100
ax.text(0.05, 0.04,
        f'自给率 = {auto_rate:.1f}%   进口依赖 = {import_rate:.1f}%',
        ha='left', va='bottom', fontsize=8.5,
        color=COLORS.get('text', '#444'),
        bbox=dict(boxstyle='round,pad=0.4', facecolor='white',
                  edgecolor='#cccccc', linewidth=0.5))

fig.tight_layout()
save_fig(fig, 'figures/fig_sankey_supply.pdf')


# ── 示例 2: 单 source → 多 target（数据分流场景）
fig, ax = plt.subplots(figsize=(10, 5.5))
source_nodes = [('原始数据', 1000)]
target_nodes = [('训练集', 600), ('测试集', 300), ('验证集', 100)]
flows = [
    {'source_idx': 0, 'target_idx': 0, 'value': 600, 'color': PALETTE[0]},
    {'source_idx': 0, 'target_idx': 1, 'value': 300, 'color': PALETTE[1]},
    {'source_idx': 0, 'target_idx': 2, 'value': 100, 'color': PALETTE[2]},
]
draw_sankey(ax, source_nodes, target_nodes, flows,
            target_colors=[PALETTE[0], PALETTE[1], PALETTE[2]],
            title_top='数据集划分')
fig.tight_layout()
save_fig(fig, 'figures/fig_sankey_split.pdf')


# ── 示例 3: 多对多
fig, ax = plt.subplots(figsize=(10.5, 6))
source_nodes = [('来源A', 500), ('来源B', 300), ('来源C', 200)]
target_nodes = [('去向X', 400), ('去向Y', 350), ('去向Z', 150), ('去向W', 100)]
flows = [
    {'source_idx': 0, 'target_idx': 0, 'value': 300},
    {'source_idx': 0, 'target_idx': 1, 'value': 150},
    {'source_idx': 0, 'target_idx': 2, 'value':  50},
    {'source_idx': 1, 'target_idx': 0, 'value': 100},
    {'source_idx': 1, 'target_idx': 1, 'value': 150},
    {'source_idx': 1, 'target_idx': 3, 'value':  50},
    {'source_idx': 2, 'target_idx': 1, 'value':  50},
    {'source_idx': 2, 'target_idx': 2, 'value': 100},
    {'source_idx': 2, 'target_idx': 3, 'value':  50},
]
draw_sankey(ax, source_nodes, target_nodes, flows,
            title_top='多对多流向分析')
fig.tight_layout()
save_fig(fig, 'figures/fig_sankey_many.pdf')
```

**⛔ 易踩的坑（Sankey Diagram 专用）：**

1. **流量必须守恒**：source 总和 = target 总和（函数已加 `raise ValueError` 校验，超 1e-3 报错）
2. **节点 ≤ 8 个**：每侧超过 8 节点 → 矩形太薄看不清，改用桑基图 + 滚动条（plotly）或拆成多张图
3. **流 ≤ 15 条**：超过 15 条流 → 视觉混乱，用 Sankey 不合适，改成饼图嵌套或矩阵热力图
4. **图例颜色**：每个 source 用同一颜色，target 矩形可以中性色（灰）或承袭 source 色
5. **数值单位写在 `title_top` 里**（如 "（流量守恒，万 m³）"），不要在每个节点重复
6. **不要用 `matplotlib.sankey.Sankey`**：那个 API 出来是"箭头形状"，标签重叠、比例失真

**⛔ 反例（用户实际踩过的坑）：**

```python
# ❌ 错误：matplotlib.sankey.Sankey 出来是"动物形状"
from matplotlib.sankey import Sankey
sankey = Sankey(ax=ax, scale=0.008)                                     # 其余参数略
sankey.add(flows=[1473, 1500, 27, -3000], orientations=[1, 0, -1, 0])  # 其余参数略
# 结果：3 个 source 从 3 个方向汇聚到 1 个 target → 形状像箭头 / 鱼，不是 Sankey

# ✅ 正确：用上面的 draw_sankey 函数，矩形 + 贝塞尔流带
draw_sankey(ax, source_nodes, target_nodes, flows, title_top='...')
```


---

## 6. Waterfall Chart — 瀑布图（彩色渐变柱图 + 连接线 + 顶部数值标注）

**场景**: 因素分解、消融贡献分析。比柱状图更适合展示增量贡献。
**风格**: 彩色层叠（每步增量形成一层从当前步延伸到右边的色带层）+ 阶梯连线 + 圆点 + 数值标注统一在上方 + 贡献信息图例。比传统瀑布图（仅柱+连线）多了"层叠"视觉隐喻。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

labels = ['Baseline', '+Attention', '+Augment', '+Pretrain', '-Dropout']
deltas = [0.82,        0.04,          0.02,       0.05,       -0.01]

cum = [deltas[0]]
for d in deltas[1:]:
    cum.append(cum[-1] + d)
final_val = cum[-1]
total_delta = final_val - deltas[0]

layer_colors = [COLORS['up'] if d >= 0 else COLORS['down'] for d in deltas[1:]]
n = len(labels)

fig, ax = plt.subplots(figsize=(9, 5))
ax.grid(axis='y', alpha=0.12, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

x_positions = np.arange(n)

# ── 色带层叠（每步增量的层带位置，延伸到最右边）
for i in range(1, n):
    c = layer_colors[i - 1]
    bottom = min(cum[i-1], cum[i])
    top = max(cum[i-1], cum[i])
    ax.fill_between([x_positions[i] - 0.5, x_positions[-1] + 0.5], bottom, top,
                    alpha=0.15, color=c, zorder=1 + i)
    ax.plot([x_positions[i] - 0.5, x_positions[-1] + 0.5], [cum[i], cum[i]],
            color=c, linewidth=0.7, linestyle='--', alpha=0.35, zorder=1 + i)

# Baseline 底层
ax.fill_between([x_positions[0] - 0.5, x_positions[-1] + 0.5], 0, cum[0],
                alpha=0.06, color=PALETTE[0], zorder=0)

# ── 阶梯连线
ax.step(x_positions, cum, where='mid', color=PALETTE[0], linewidth=2.8, zorder=10)

# ── 圆点
for i in range(n):
    c = PALETTE[0] if i == 0 else layer_colors[i - 1]
    ax.scatter(x_positions[i], cum[i], color=c, s=90, zorder=11,
               edgecolors='white', linewidths=2.0)

# ── 数值标注 —— 所有步骤都标，统一放在圆点上方
for i in range(n):
    c = PALETTE[0] if i == 0 else layer_colors[i - 1]
    ax.text(x_positions[i], cum[i] + 0.008, f'{cum[i]:.3f}', ha='center', va='bottom',
            fontsize=8.5, fontweight='bold' if (i == 0 or i == n-1) else 'normal',
            color=c,
            bbox=dict(boxstyle='round,pad=0.15', facecolor='white',
                      edgecolor=c if (i == 0 or i == n-1) else 'none',
                      alpha=0.9, linewidth=0.5), zorder=12)

# ── 总增量标注（右上角）
ax.text(0.97, 0.95, f'Total: +{total_delta:.2f} (+{total_delta/deltas[0]*100:.1f}%)',
        transform=ax.transAxes, fontsize=9.5, ha='right', va='top',
        fontweight='bold', color=COLORS['up'],
        bbox=dict(boxstyle='round,pad=0.4', facecolor='white',
                  edgecolor=COLORS['up'], alpha=0.9, linewidth=1.0), zorder=15)

# ── 贡献图例（将贡献信息全部放在图例，而非图面上标）
legend_patches = []
for i in range(1, n):
    d = deltas[i]
    c = layer_colors[i - 1]
    sign = '+' if d >= 0 else ''
    pct = abs(d) / total_delta * 100
    patch = mpatches.Patch(facecolor=_lighten(c, 0.4), edgecolor=c, linewidth=1.2,
                           label=f'{labels[i]}  {sign}{d:.2f} ({pct:.0f}%)')
    legend_patches.append(patch)
legend = ax.legend(handles=legend_patches, loc='lower right',
                   frameon=False, labelspacing=0.35, fontsize=8.5,
                   facecolor='white', title='Contribution', title_fontsize=9,
                   handlelength=1.5, handleheight=1.0)
legend.set_zorder(15)

ax.set_xticks(x_positions)
ax.set_xticklabels(labels, fontsize=10)
ax.set_ylabel('Accuracy', fontsize=11)
ax.set_xlim(-0.7, n - 0.3)
ax.set_ylim(deltas[0] * 0.92, final_val * 1.12)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_waterfall_ablation.pdf')
```

**⚠ 易踩的坑（彩色层叠瀑布图专用）：**
```python
# 1. 数值标注统一在圆点上方（va='bottom'），不要放在下方（色带层叠在下方会遮挡）
# 2. 首尾端点有边框 bbox，中间步骤无边框白底（视觉层次分明）
# 3. 贡献信息放图例而非图面：避免色带中间的标注和阶梯线重叠
# 4. ylim 上方留 12%，给最高点的标注留空间
# 5. 总增量标注用 transform=ax.transAxes 固定在右上角，不受数据范围影响
# 6. 色带 alpha=0.15：太深会让标注不清楚，太浅没有层次感
```


---

## 7. SHAP Summary Plot — SHAP 特征重要性图

**场景**: 特征对模型预测的影响。比普通特征重要性柱状图更丰富——同时展示方向和幅度。
**风格**: 浅色填充+原色边框 bars 用于重要性面板，coolwarm beeswarm 用于 SHAP 面板。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np

np.random.seed(42)
features = ['Feature A', 'Feature B', 'Feature C', 'Feature D', 'Feature E']
n_samples = 200

# 宽 = Word 插图上限（字号不被放大）；constrained 布局：colorbar(ax=...) 与 tight_layout 不兼容，
# 用 tight_layout 时左边距不会按特征名重算，刻度名撑出画布后会被截成"Featur…"
fig = plt.figure(figsize=(5.5, 3.3), layout='constrained')
gs = fig.add_gridspec(1, 2, width_ratios=[3, 1])

# Left panel: SHAP beeswarm
ax_shap = fig.add_subplot(gs[0])
ax_shap.grid(axis='x', alpha=0.15, linestyle='-', color=COLORS['grid'])
ax_shap.set_axisbelow(True)

mean_abs_shap = []
for i, feat in enumerate(features):
    shap_vals = np.random.randn(n_samples) * (len(features) - i) * 0.12
    feat_vals = np.random.rand(n_samples)
    y_jitter = np.random.uniform(-0.3, 0.3, n_samples) + i
    sc = ax_shap.scatter(shap_vals, y_jitter, c=feat_vals, cmap='coolwarm',
                         s=10, alpha=0.65, vmin=0, vmax=1, edgecolors='none')
    mean_abs_shap.append(np.mean(np.abs(shap_vals)))

ax_shap.set_yticks(range(len(features)))
ax_shap.set_yticklabels(features, fontsize=10)
ax_shap.set_xlabel('SHAP value (impact on prediction)', fontsize=10)
ax_shap.axvline(x=0, color=COLORS['ref_line'], linewidth=0.8, linestyle='--')
ax_shap.spines['top'].set_visible(False)
ax_shap.spines['right'].set_visible(False)

# Colorbar
cbar = plt.colorbar(sc, ax=ax_shap, shrink=0.5, pad=0.02, aspect=20)
cbar.set_label('Feature value', fontsize=8)
cbar.ax.tick_params(labelsize=7)

# Right panel: Mean |SHAP| importance bar —— 浅色填充 + 原色边框
ax_bar = fig.add_subplot(gs[1])
for i, v in enumerate(mean_abs_shap):
    is_top = (v == max(mean_abs_shap))
    c = PALETTE[0] if is_top else PALETTE[2]
    ax_bar.barh(i, v, color=_lighten(c, 0.4), edgecolor=c,
                linewidth=1.5, height=0.5, alpha=0.9)
    # 数值写在柱端外侧 3pt（offset points，与轴跨度无关；数据单位的 +0.002 贴着柱边会被判压边）
    ax_bar.annotate(f'{v:.3f}', xy=(v, i), xytext=(3, 0), textcoords='offset points',
                    va='center', ha='left', fontsize=8, color=COLORS['text'])
ax_bar.set_xlim(0, max(mean_abs_shap) * 1.6)   # 右侧留出最长柱的数值位
ax_bar.set_yticks([])
ax_bar.set_xlabel('Mean |SHAP|', fontsize=9)
ax_bar.spines['top'].set_visible(False)
ax_bar.spines['right'].set_visible(False)
ax_bar.spines['left'].set_visible(False)

save_fig(fig, 'figures/fig_shap.pdf')
```

---

## 8. Bland-Altman Plot — Bland-Altman 一致性图（分层 SD 带 + 95% 一致性界限 + 比例偏差线 + 异常值标签）

**场景**: 两种测量方法的一致性评估。医学/工程论文的标准图。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np

np.random.seed(42)
method1 = np.random.normal(50, 10, 100)
method2 = method1 + np.random.normal(0.5, 3, 100)
mean_vals = (method1 + method2) / 2
diff_vals = method1 - method2
mean_diff = np.mean(diff_vals)
std_diff = np.std(diff_vals, ddof=1)      # 差值的样本标准差（ddof=1）

fig, ax = plt.subplots(figsize=(7, 5.5))

# Subtle grid
ax.grid(alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

# Gradient SD bands (fading from center outward)
# ⛔ 均值 ± 1.96 SD 是 95% 一致性界限（limits of agreement：约 95% 的个体差值落在其中），
#    不是置信区间（CI 描述的是估计量的不确定性，要用 SE）——图例/正文都别写成 "95% CI"
x_range = np.linspace(mean_vals.min() - 2, mean_vals.max() + 2, 200)
upper = mean_diff + 1.96 * std_diff
lower = mean_diff - 1.96 * std_diff
# Inner band (darker)
ax.fill_between(x_range, mean_diff - 0.5 * std_diff, mean_diff + 0.5 * std_diff,
                alpha=0.15, color=PALETTE[0], label='±0.5 SD')
# Middle band
ax.fill_between(x_range, mean_diff - 1.0 * std_diff, mean_diff + 1.0 * std_diff,
                alpha=0.10, color=PALETTE[0])
# Outer band (lightest)
ax.fill_between(x_range, lower, upper, alpha=0.06, color=PALETTE[3],
                label='95% limits of agreement (±1.96 SD)')

# Scatter points
ax.scatter(mean_vals, diff_vals, color=PALETTE[0], alpha=0.55, s=30,
           edgecolors='white', linewidths=0.5, zorder=3)

# Mean line
ax.axhline(mean_diff, color=PALETTE[0], linestyle='-', linewidth=1.8,
           label=f'Mean bias: {mean_diff:.2f}')
# Limits of agreement
ax.axhline(upper, color=PALETTE[3], linestyle='--', linewidth=1.2,
           label=f'+1.96 SD: {upper:.2f}')
ax.axhline(lower, color=PALETTE[3], linestyle='--', linewidth=1.2,
           label=f'-1.96 SD: {lower:.2f}')

# Proportional bias regression line
z = np.polyfit(mean_vals, diff_vals, 1)
p = np.poly1d(z)
x_fit = np.linspace(mean_vals.min(), mean_vals.max(), 100)
ax.plot(x_fit, p(x_fit), color=COLORS['highlight'], linewidth=1.5, linestyle='-.',
        label=f'Prop. bias (slope={z[0]:.3f})', zorder=4)

# Outlier labels (points beyond ±1.96 SD)
outliers = np.where((diff_vals > upper) | (diff_vals < lower))[0]
for idx in outliers:
    ax.annotate(f'#{idx}', xy=(mean_vals[idx], diff_vals[idx]),
                # 上方离群点标签往上、下方离群点往下；一律 +0.8 会把下方标签推到 -1.96 SD 线上
                xytext=(mean_vals[idx] + 1.5, diff_vals[idx] + (0.8 if diff_vals[idx] > upper else -0.8)),
                fontsize=7, color=COLORS['down'],
                arrowprops=dict(arrowstyle='->', color=COLORS['down'], lw=0.8),
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white',
                          edgecolor=COLORS['down'], alpha=0.9))

ax.set_xlabel('Mean of two methods', fontsize=11)
ax.set_ylabel('Difference (Method 1 − Method 2)', fontsize=11)
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=7.5, loc='upper left',
          fancybox=True)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_bland_altman.pdf')
```

**⚠ 易踩的坑（Bland-Altman Plot 专用）：**
```python
# 1. 异常值标签用 arrowprops 引线，标签不能离点太远也不能紧贴点位置
# 2. 当异常值聚集时，只标注最突出的 3-5 个，其余用红色圆点标记
# 3. 图例放 upper left（因为通常数据在中间偏右，不会遮挡散点）
# 4. 一致性界限（LoA）标签放在图右边缘：ax.text(x_max, upper, ..., ha='left')；它不是 95% CI
# 5. SD 用样本标准差 np.std(diff, ddof=1)
```

---

## 9. Kaplan-Meier Survival Curve — 生存曲线（CI 带 + 中位数标记 + 风险人数表 + Log-Rank p）

**场景**: 生存分析、设备寿命、用户留存。医学/可靠性论文必备。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np

import math

# 【示例数据】每组两列：观测时间 + 事件指示（1 = 发生事件，0 = 右删失：随访结束/失访）。
# ⛔ 真实数据必须带删失列；把删失当成"发生事件"会系统性压低生存率。
rng = np.random.default_rng(42)
def _demo_group(scale, n=50):
    t_event = rng.exponential(scale, n)
    t_cens = rng.uniform(5, 45, n)                      # 各自的随访截止时刻
    return np.minimum(t_event, t_cens), (t_event <= t_cens).astype(int)
t_treat, e_treat = _demo_group(20)
t_ctrl, e_ctrl = _demo_group(12)

Z95 = 1.959963984540054        # 95% 双侧正态分位（Greenwood 置信带是大样本近似）

def km_curve_data(times, events, z=Z95):
    """带右删失的 Kaplan-Meier 估计 + Greenwood 方差的 log(-log) 置信带（lifelines 默认口径）。
    返回阶梯图数据 (t, S, lo, hi)：t[0]=0，之后每个事件时刻一个点，末尾延到最后观测时刻。"""
    times = np.asarray(times, float); events = np.asarray(events, int)
    t_out, s_out, lo_out, hi_out = [0.0], [1.0], [1.0], [1.0]
    s, gw = 1.0, 0.0
    for tj in np.unique(times[events == 1]):
        n_j = int(np.sum(times >= tj))                  # 风险集：观测时间 ≥ tj（含之后才删失的）
        d_j = int(np.sum((times == tj) & (events == 1)))
        s *= 1.0 - d_j / n_j
        if n_j > d_j:
            gw += d_j / (n_j * (n_j - d_j))            # Greenwood 累加项：风险集越小增长越快 → 尾部更宽
        if 0.0 < s < 1.0:
            sig = math.sqrt(gw) / abs(math.log(s))     # log(-log S) 的标准误
            lo, hi = s ** math.exp(z * sig), s ** math.exp(-z * sig)
        else:                                           # S 降到 0：区间退化为该点
            lo = hi = s
        t_out.append(tj); s_out.append(s); lo_out.append(lo); hi_out.append(hi)
    if times.max() > t_out[-1]:                         # 最后一个事件之后仍有删失随访 → 曲线水平延伸
        t_out.append(times.max()); s_out.append(s); lo_out.append(lo_out[-1]); hi_out.append(hi_out[-1])
    return tuple(np.asarray(v, float) for v in (t_out, s_out, lo_out, hi_out))

def logrank_test(t1, e1, t2, e2):
    """两组 log-rank 检验：返回 (χ², p)，1 个自由度。"""
    t = np.concatenate([t1, t2]).astype(float); e = np.concatenate([e1, e2]).astype(int)
    g = np.r_[np.zeros(len(t1), int), np.ones(len(t2), int)]
    o_minus_e = var = 0.0
    for tj in np.unique(t[e == 1]):
        at_risk = t >= tj
        n = at_risk.sum(); n1 = (at_risk & (g == 0)).sum()
        d = ((t == tj) & (e == 1)).sum(); d1 = ((t == tj) & (e == 1) & (g == 0)).sum()
        o_minus_e += d1 - d * n1 / n                    # 观察 - 期望（第 1 组）
        if n > 1:
            var += d * (n1 / n) * (1 - n1 / n) * (n - d) / (n - 1)
    chi2 = o_minus_e ** 2 / var if var > 0 else 0.0
    return chi2, math.erfc(math.sqrt(chi2 / 2))        # 1 自由度 χ² 上尾概率 = erfc(√(χ²/2))

def number_at_risk(times, time_points):
    return [int(np.sum(times >= tp)) for tp in time_points]

def s_at(t_step, s_step, t_query):
    """阶梯函数取值（右连续）：用于在删失时刻画刻度线。"""
    return s_step[np.searchsorted(t_step, t_query, side='right') - 1]

try:                                                    # 装了 lifelines 就用它的实现，结果应与自带公式一致
    from lifelines.statistics import logrank_test as _lr
    lr_p = _lr(t_treat, t_ctrl, event_observed_A=e_treat, event_observed_B=e_ctrl).p_value
except ImportError:
    _, lr_p = logrank_test(t_treat, e_treat, t_ctrl, e_ctrl)

fig = plt.figure(figsize=(8, 6))
gs = gridspec.GridSpec(2, 1, height_ratios=[4, 1], hspace=0.08)
ax = fig.add_subplot(gs[0])
ax_risk = fig.add_subplot(gs[1])

# Subtle grid
ax.grid(alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

# Treatment group（阶梯 + Greenwood 95% 置信带 + 删失刻度）
t1, s1, ci_lower, ci_upper = km_curve_data(t_treat, e_treat)
ax.step(t1, s1, where='post', color=PALETTE[0], linewidth=2.5, label=f'Treatment (n={len(t_treat)})')
ax.fill_between(t1, ci_lower, ci_upper, step='post', alpha=0.12, color=PALETTE[0])
c1 = t_treat[e_treat == 0]
ax.plot(c1, s_at(t1, s1, c1), '|', color=PALETTE[0], markersize=7, markeredgewidth=1.2)

# Control group
t2, s2, ci_lower2, ci_upper2 = km_curve_data(t_ctrl, e_ctrl)
ax.step(t2, s2, where='post', color=PALETTE[3], linewidth=2.5, label=f'Control (n={len(t_ctrl)})')
ax.fill_between(t2, ci_lower2, ci_upper2, step='post', alpha=0.12, color=PALETTE[3])
c2 = t_ctrl[e_ctrl == 0]
ax.plot(c2, s_at(t2, s2, c2), '|', color=PALETTE[3], markersize=7, markeredgewidth=1.2)

# Median survival markers with dashed lines
def find_median_survival(t_arr, s_arr):
    """中位生存时间 = S(t) 首次 ≤ 0.5 的时刻；从未降到 0.5 → 未达到（返回 None，不标）。"""
    idx = np.nonzero(s_arr <= 0.5)[0]
    return float(t_arr[idx[0]]) if idx.size else None

med_treat = find_median_survival(t1, s1)
med_ctrl = find_median_survival(t2, s2)

if med_treat is not None:
    ax.plot([med_treat, med_treat], [0, 0.5], '--', color=PALETTE[0], linewidth=1.0, alpha=0.7)
    ax.plot([0, med_treat], [0.5, 0.5], '--', color=PALETTE[0], linewidth=1.0, alpha=0.7)
    ax.scatter([med_treat], [0.5], color=PALETTE[0], s=60, zorder=5, marker='D',
               edgecolors='white', linewidths=1.0)
    ax.annotate(f'Median = {med_treat:.1f}m', xy=(med_treat, 0.5),
                xytext=(med_treat + 3, 0.58), fontsize=8, color=PALETTE[0],
                arrowprops=dict(arrowstyle='->', color=PALETTE[0], lw=0.8),
                bbox=dict(boxstyle='round,pad=0.2', facecolor='white', alpha=0.8))

if med_ctrl is not None:
    ax.plot([med_ctrl, med_ctrl], [0, 0.5], '--', color=PALETTE[3], linewidth=1.0, alpha=0.7)
    ax.plot([0, med_ctrl], [0.5, 0.5], '--', color=PALETTE[3], linewidth=1.0, alpha=0.7)
    ax.scatter([med_ctrl], [0.5], color=PALETTE[3], s=60, zorder=5, marker='D',
               edgecolors='white', linewidths=1.0)
    ax.annotate(f'Median = {med_ctrl:.1f}m', xy=(med_ctrl, 0.5),
                # 中位数较小的一组：标签放在自己中位线的左下方（放右侧 +3 会横跨另一组的中位竖线）
                xytext=(med_ctrl - 2, 0.30), ha='right', fontsize=8, color=PALETTE[3],
                arrowprops=dict(arrowstyle='->', color=PALETTE[3], lw=0.8),
                bbox=dict(boxstyle='round,pad=0.2', facecolor='white', alpha=0.8))

# Log-rank p-value annotation（p 由上面的检验算出，不要手填）
ax.annotate('Log-rank p < 0.001' if lr_p < 0.001 else f'Log-rank p = {lr_p:.3f}',
            xy=(0.98, 0.98), xycoords='axes fraction', ha='right', va='top',
            fontsize=9, fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.4', facecolor=_lighten(PALETTE[0], 0.7),
                      edgecolor=PALETTE[0], alpha=0.9))

ax.set_ylabel('Survival probability', fontsize=11)
ax.set_ylim(0, 1.05)
ax.set_xlim(left=0)
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9, loc='best')
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.set_xticklabels([])

# Number-at-risk table
time_points = np.arange(0, max(t_treat.max(), t_ctrl.max()) + 5, 10)
nar_treat = number_at_risk(t_treat, time_points)
nar_ctrl = number_at_risk(t_ctrl, time_points)

ax_risk.set_xlim(ax.get_xlim())
ax_risk.set_ylim(-0.5, 1.5)
for i, tp in enumerate(time_points):
    ax_risk.text(tp, 1, str(nar_treat[i]), ha='center', va='center',
                 fontsize=8, color=PALETTE[0], fontweight='bold')
    ax_risk.text(tp, 0, str(nar_ctrl[i]), ha='center', va='center',
                 fontsize=8, color=PALETTE[3], fontweight='bold')
ax_risk.text(-2, 1, 'Treatment', ha='right', va='center', fontsize=8,
             color=PALETTE[0], fontweight='bold')
ax_risk.text(-2, 0, 'Control', ha='right', va='center', fontsize=8,
             color=PALETTE[3], fontweight='bold')
ax_risk.set_xlabel('Time (months)', fontsize=11)
ax_risk.set_yticks([])
ax_risk.spines['top'].set_visible(False)
ax_risk.spines['right'].set_visible(False)
ax_risk.spines['left'].set_visible(False)
ax_risk.set_title('Number at risk', fontsize=8, loc='left', fontstyle='italic')

fig.tight_layout()
save_fig(fig, 'figures/fig_kaplan_meier.pdf')
```

**⚠ 易踩的坑（Kaplan-Meier Survival 专用）：**
```python
# 1. 中位数标注不要重叠，也不要横跨另一组的中位竖线：中位数大的组放右上（y≈0.58），
#    中位数小的组放它自己中位线的左下（y≈0.30, ha='right'）
# 2. log-rank p 值放在右上角，用 xycoords='axes fraction'
# 3. number-at-risk 表紧贴主图下方，用 hspace=0.08
# 4. 图例放 upper right（因为生存曲线从左上角开始下降）
# 5. 置信带用 Greenwood 方差：t=0 处宽度为 0，风险集越小越宽；禁止固定宽度或"随时间收窄"的假带
# 6. 删失时刻用 '|' 刻度标在曲线上；log-rank p 值、中位生存时间都从数据算，不手填
```


---

## 10. Volcano Plot — 火山图（基因差异表达：渐变密度背景 + 基因标签 + 倍数变化阴影）

**场景**: 差异表达、特征选择。生物信息学/组学论文的标准图。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np

np.random.seed(42)
n = 2000
log2fc = np.random.normal(0, 1.5, n)
pvals = 10 ** (-np.abs(log2fc) * np.random.uniform(0.5, 3, n))
neg_log_p = -np.log10(pvals)
gene_names = [f'Gene_{i}' for i in range(n)]

sig_up = (log2fc > 1) & (neg_log_p > 2)
sig_down = (log2fc < -1) & (neg_log_p > 2)
ns = ~sig_up & ~sig_down

fig, ax = plt.subplots(figsize=(5.5, 4.3))   # 宽 = Word 插图上限：7pt 基因名不会被放大 1.5 倍

# Gradient density background (hexbin)
hb = ax.hexbin(log2fc, neg_log_p, gridsize=30, cmap='Blues', alpha=0.25,
               mincnt=1, linewidths=0.0, zorder=0)

# Fold-change threshold shading
ax.axvspan(-1, 1, alpha=0.06, color=COLORS['ref_line'], zorder=0, label='|FC| < 2')
ax.axvspan(1, log2fc.max() + 1, alpha=0.04, color=PALETTE[3], zorder=0)
ax.axvspan(log2fc.min() - 1, -1, alpha=0.04, color=PALETTE[0], zorder=0)

# Subtle grid
ax.grid(alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

# Scatter points
ax.scatter(log2fc[ns], neg_log_p[ns], c=COLORS['neutral'], alpha=0.35, s=8,
           label=f'NS ({ns.sum()})', zorder=2)
ax.scatter(log2fc[sig_up], neg_log_p[sig_up], c=PALETTE[3], alpha=0.7, s=15,
           label=f'Up ({sig_up.sum()})', edgecolors='white', linewidths=0.3, zorder=3)
ax.scatter(log2fc[sig_down], neg_log_p[sig_down], c=PALETTE[0], alpha=0.7, s=15,
           label=f'Down ({sig_down.sum()})', edgecolors='white', linewidths=0.3, zorder=3)

# Threshold lines
ax.axhline(2, color=COLORS['ref_line'], linestyle='--', linewidth=0.8, alpha=0.7)
ax.axvline(1, color=COLORS['ref_line'], linestyle='--', linewidth=0.8, alpha=0.7)
ax.axvline(-1, color=COLORS['ref_line'], linestyle='--', linewidth=0.8, alpha=0.7)

# Gene labels for top hits (top 5 by significance)
# 确定性排布（不靠自动推挤）：标签放在点的内侧（上调放左、下调放右 —— 外侧常顶到轴边），
# 同侧按纵坐标从高到低排，相邻标签至少隔 min_gap，引线从标签指回基因点
all_sig = np.where(sig_up | sig_down)[0]
if len(all_sig) > 0:
    top_idx = all_sig[np.argsort(neg_log_p[all_sig])[-5:]]
    y_top = neg_log_p.max() * 1.10
    ax.set_ylim(top=y_top)                     # 顶部留一成给最高点的标签
    x_span = np.ptp(ax.get_xlim())
    min_gap = 0.07 * y_top
    for side in (1, -1):                       # 1 = 上调, -1 = 下调
        same_side = sorted([i for i in top_idx if np.sign(log2fc[i]) == side],
                           key=lambda i: -neg_log_p[i])
        prev_y = None
        for idx in same_side:
            ty = neg_log_p[idx] if prev_y is None else min(neg_log_p[idx], prev_y - min_gap)
            prev_y = ty
            ax.annotate(gene_names[idx],
                        xy=(log2fc[idx], neg_log_p[idx]),
                        xytext=(log2fc[idx] - side * 0.06 * x_span, ty),
                        ha='right' if side > 0 else 'left', va='center',
                        fontsize=7, fontstyle='italic',
                        color=COLORS['text'],
                        arrowprops=dict(arrowstyle='->', color=COLORS['text'], lw=0.7),
                        bbox=dict(boxstyle='round,pad=0.15', facecolor='white',
                                  edgecolor=COLORS['neutral'], alpha=0.85))

ax.set_xlabel('$\\log_2$(Fold Change)', fontsize=11)
ax.set_ylabel('$-\\log_{10}$(p-value)', fontsize=11)
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8, loc='best',
          fancybox=True)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_volcano.pdf')
```

**⚠ 易踩的坑（Volcano Plot 专用）：**
```python
# 1. 标签确定性排布：放在点的内侧（上调放左、下调放右），同侧按纵坐标从高到低、相邻至少隔 min_gap；
#    不要把重叠交给 adjustText 自动推挤 —— 实测会把标签甩到图底、引线横穿整幅图
# 2. 只标注 top-5 最显著的点：不要标注所有显著点
# 3. 标签用 arrowprops 引线 + 白底 bbox，防止与散点混在一起
# 4. 阈值线标签放在图边缘，不要放在数据密集区域
```

---

## 11. Calibration Plot — 校准曲线（渐变 CI 带 + 底部直方图 + Brier Score 标注）

**场景**: 概率校准评估。比 ROC 更能反映模型在实际场景中的可靠性。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np

rng = np.random.default_rng(42)
# 【示例数据】同一批 N 个样本的真实标签 + 两个模型的预测概率。
# 校准点、Wilson 区间、底部直方图、Brier 分数全部从这一份 (预测概率, 标签) 算出；
# ⛔ 不要把"观测阳性比例"写成箱中心加噪声、Brier 写成常数——那样四者互不对应
N = 2000
p_true = rng.beta(2, 2, N)                                   # 每个样本的真实阳性概率
y_true = (rng.random(N) < p_true).astype(float)              # 真实标签 0/1
pred_probs_a = np.clip(p_true + rng.normal(0, 0.04, N), 0.001, 0.999)   # Ours：接近校准
pred_probs_b = np.clip(p_true ** 1.6, 0.001, 0.999)          # Baseline：系统性低估（过于保守）

bins = np.linspace(0, 1, 11)

def reliability(prob, y, bins):
    """每箱的平均预测概率（横坐标）、观测阳性比例（纵坐标）与样本数；空箱为 NaN"""
    idx = np.clip(np.digitize(prob, bins) - 1, 0, len(bins) - 2)
    n = np.bincount(idx, minlength=len(bins) - 1)
    with np.errstate(divide='ignore', invalid='ignore'):
        mean_pred = np.bincount(idx, weights=prob, minlength=len(bins) - 1) / n
        frac_pos = np.bincount(idx, weights=y, minlength=len(bins) - 1) / n
    return mean_pred, frac_pos, n

x_a, model_a, n_bin_a = reliability(pred_probs_a, y_true, bins)
x_b, model_b, n_bin_b = reliability(pred_probs_b, y_true, bins)

# Brier score = 预测概率与 0/1 标签之差的平方的均值（越小越好）
brier_a = np.mean((pred_probs_a - y_true) ** 2)
brier_b = np.mean((pred_probs_b - y_true) ** 2)

# 95% CI 带由数据算：每个分箱观测阳性比例的 Wilson 区间，n 为落入该箱的样本数

def wilson_ci(p, n, z=1.959963984540054):
    """二项比例的 Wilson 95% 区间（比 p±1.96·SE 更适合小样本、贴近 0/1 的分箱）；
    n=0 的空分箱返回 NaN，带子在该处断开，不编造宽度"""
    p = np.asarray(p, float)
    n = np.asarray(n, float)
    with np.errstate(divide='ignore', invalid='ignore'):
        denom = 1 + z ** 2 / n
        centre = (p + z ** 2 / (2 * n)) / denom
        half = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / denom
    lo, hi = centre - half, centre + half
    lo[n == 0] = np.nan
    hi[n == 0] = np.nan
    return lo, hi

ci_lo_a, ci_hi_a = wilson_ci(model_a, n_bin_a)
ci_lo_b, ci_hi_b = wilson_ci(model_b, n_bin_b)

fig = plt.figure(figsize=(6, 7))
gs = gridspec.GridSpec(2, 1, height_ratios=[3, 1], hspace=0.08)

# Top: Calibration curve
ax_cal = fig.add_subplot(gs[0])
ax_cal.grid(alpha=0.15, linestyle='-', color=COLORS['grid'])
ax_cal.set_axisbelow(True)

# Perfect calibration line
ax_cal.plot([0, 1], [0, 1], 'k--', linewidth=0.8, alpha=0.5, label='Perfect')

# 95% CI band for Model A（Wilson，按分箱样本数算）；横坐标用各箱的平均预测概率，不用箱中心
ax_cal.fill_between(x_a, ci_lo_a, ci_hi_a,
                     alpha=0.15, color=PALETTE[0])
ax_cal.plot(x_a, model_a, 'o-', color=PALETTE[0], linewidth=2.2,
            markersize=7, label=f'Ours (Brier={brier_a:.3f})',
            markeredgecolor='white', markeredgewidth=1.0)

# 95% CI band for Model B（Wilson，按分箱样本数算）
ax_cal.fill_between(x_b, ci_lo_b, ci_hi_b,
                     alpha=0.12, color=PALETTE[3])
ax_cal.plot(x_b, model_b, 's--', color=PALETTE[3], linewidth=2.0,
            markersize=7, label=f'Baseline (Brier={brier_b:.3f})',
            markeredgecolor='white', markeredgewidth=1.0)

# Brier score annotation box
ax_cal.annotate(f'Brier Score\nOurs: {brier_a:.3f}\nBaseline: {brier_b:.3f}',
                xy=(0.05, 0.88), xycoords='axes fraction',
                fontsize=8.5, va='top',
                bbox=dict(boxstyle='round,pad=0.4', facecolor=_lighten(PALETTE[0], 0.7),
                          edgecolor=PALETTE[0], alpha=0.9))

ax_cal.set_ylabel('Fraction of positives', fontsize=11)
ax_cal.set_xlim(0, 1)
ax_cal.set_ylim(0, 1)
# ⛔ 不要 ax_cal.set_aspect('equal')：等比例会把上图收窄，下方直方图仍是全宽，
#    上图的 0.2 就不在下图 0.2 的正上方（读者按上图读样本数会读错箱）。近方形画布 + sharex 即可
ax_cal.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8.5, loc='lower right')
ax_cal.spines['top'].set_visible(False)
ax_cal.spines['right'].set_visible(False)
# 共享 x 轴时只隐藏上图的刻度数字；⛔ set_xticklabels([]) 会连下图的刻度数字一起清空
ax_cal.tick_params(labelbottom=False)

# Bottom: Histogram of predicted probabilities（与上图共享 x 轴，刻度逐一对齐）
ax_hist = fig.add_subplot(gs[1], sharex=ax_cal)
ax_hist.hist(pred_probs_a, bins=20, alpha=0.5, color=PALETTE[0], label='Ours',
             edgecolor='white', linewidth=0.5)
ax_hist.hist(pred_probs_b, bins=20, alpha=0.4, color=PALETTE[3], label='Baseline',
             edgecolor='white', linewidth=0.5)
ax_hist.set_xlabel('Mean predicted probability', fontsize=11)
ax_hist.set_ylabel('Count', fontsize=10)
ax_hist.set_xlim(0, 1)
ax_hist.legend(frameon=False, fontsize=8)
ax_hist.spines['top'].set_visible(False)
ax_hist.spines['right'].set_visible(False)

fig.tight_layout()
# 写进图注：说明阴影是什么、按什么算
print(f'[图注] 同一批 {N} 个样本；点为各箱平均预测概率与观测阳性比例，阴影为 95% Wilson 置信区间，'
      f'按落入该箱的样本数计算（Ours 各箱 n={n_bin_a.min()}–{n_bin_a.max()}，'
      f'Baseline 各箱 n={n_bin_b.min()}–{n_bin_b.max()}）；Brier 分数按全部样本计算。')
save_fig(fig, 'figures/fig_calibration.pdf')
```

---

## 12. Funnel Plot — 漏斗图（Meta 分析：渐变 CI 带 90/95/99% + 研究标签 + Egger 检验）

**场景**: Meta 分析中的发表偏倚检测。医学/社会科学综述必备。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import numpy as np

np.random.seed(42)
n_studies = 30
effects = np.random.normal(0.5, 0.3, n_studies)
se = np.random.uniform(0.05, 0.4, n_studies)
effects += np.random.normal(0, se)
study_names = [f'Study {i+1}' for i in range(n_studies)]

fig, ax = plt.subplots(figsize=(7, 5.5))

# Subtle grid
ax.grid(alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

w = 1.0 / se ** 2
mean_eff = np.sum(w * effects) / np.sum(w)     # 漏斗中心 = 逆方差加权（固定效应）合并效应，不是算术平均
se_range = np.linspace(0, 0.45, 200)

# Gradient CI bands (99%, 95%, 90%)
ci_levels = [
    (2.576, '99% CI', PALETTE[2], 0.06),
    (1.960, '95% CI', PALETTE[1], 0.08),
    (1.645, '90% CI', PALETTE[0], 0.10),
]
for z_val, label, color, alpha in ci_levels:
    ax.fill_betweenx(se_range,
                      mean_eff - z_val * se_range,
                      mean_eff + z_val * se_range,
                      alpha=alpha, color=color, label=label)

# Pooled effect line
ax.axvline(mean_eff, color=PALETTE[0], linestyle='-', linewidth=1.8, alpha=0.6)

# Study points
ax.scatter(effects, se, color=PALETTE[0], s=50, alpha=0.8, edgecolors='white',
           linewidths=0.8, zorder=4)

# Study labels for outliers (outside the 95% funnel: |effect - pooled| > 1.96·SE，与上面画的 95% 带同一口径)
# 判据不变，只控制文字标签个数：按 |z| 从大到小只标前 2 个（本例离群研究有 11 个，全标会挤在漏斗顶端互压）
for i in np.argsort(-np.abs(effects - mean_eff) / se)[:2]:
    if abs(effects[i] - mean_eff) > 1.96 * se[i]:
        ax.annotate(study_names[i],
                    xy=(effects[i], se[i]),
                    xytext=(effects[i] + 0.08, se[i] - 0.03),
                    fontsize=7, color=COLORS['down'],
                    arrowprops=dict(arrowstyle='->', color=COLORS['down'], lw=0.7),
                    bbox=dict(boxstyle='round,pad=0.15', facecolor=COLORS['bg_box'],
                              edgecolor=COLORS['down'], alpha=0.7))

# Egger's test：标准化效应 effect/SE 对精度 1/SE 做 OLS，检验截距是否为 0（t 分布，自由度 n-2）
Xe = np.column_stack([np.ones(n_studies), 1.0 / se])
ye = effects / se
coef_e, *_ = np.linalg.lstsq(Xe, ye, rcond=None)
res_e = ye - Xe @ coef_e
cov_e = (res_e @ res_e / (n_studies - 2)) * np.linalg.inv(Xe.T @ Xe)
egger_t = coef_e[0] / np.sqrt(cov_e[0, 0])
from scipy.stats import t as _t_dist
egger_p = 2 * _t_dist.sf(abs(egger_t), n_studies - 2)
ax.annotate(f"Egger's test: t = {egger_t:.2f}, p = {egger_p:.3f}\n"
            + ('No significant asymmetry' if egger_p >= 0.05 else 'Significant asymmetry'),
            xy=(0.02, 0.02), xycoords='axes fraction',
            fontsize=8, va='bottom',
            bbox=dict(boxstyle='round,pad=0.4', facecolor=_lighten(PALETTE[0], 0.7),
                      edgecolor=PALETTE[0], alpha=0.9))

ax.set_xlabel('Effect size', fontsize=11)
ax.set_ylabel('Standard error', fontsize=11)
ax.invert_yaxis()
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8, loc='best',
          fancybox=True)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_funnel.pdf')
```


---

## 13. Dot Plot with CI — 点图+置信区间（按显著性渐变着色 + 汇总菱形）

**场景**: 多方法多指标对比。比柱状图信息密度更高——同时展示显著性、汇总估计和各自的置信区间。Nature/Cell 风格。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np
import math

methods = ['Ours', 'BERT', 'GPT-4', 'LLaMA', 'T5']
metrics = ['Acc', 'F1', 'Prec', 'Rec']
scores = np.array([[0.92, 0.90, 0.91, 0.89],
                    [0.88, 0.86, 0.89, 0.84],
                    [0.90, 0.88, 0.87, 0.90],
                    [0.85, 0.83, 0.86, 0.81],
                    [0.87, 0.85, 0.88, 0.83]])
baseline = np.array([0.84, 0.82, 0.85, 0.80])   # 参照基线模型在同一测试集上的得分

# ── 每项 = 估计值 + 标准误（示例 SE 随机生成；换成你的真实 SE，如 bootstrap 标准差）
# 估计值取"相对基线的提升 Δ（百分点）"：原始得分对 0 做检验没有意义，对基线做才有
np.random.seed(42)
delta = (scores - baseline) * 100
se = np.random.uniform(0.8, 2.2, scores.shape)

# ⛔ CI、p 值、显著性、汇总菱形全部从同一份 (Δ, SE) 算，不能各自独立随机 ——
#    否则会出现"区间跨 0 却标成显著"的自相矛盾
Z95 = 1.959963984540054
ci_lo, ci_hi = delta - Z95 * se, delta + Z95 * se
z = delta / se
pvals = np.vectorize(lambda v: math.erfc(abs(v) / math.sqrt(2)))(z)   # 双侧 p = 2·(1−Φ(|z|))
signif = pvals < 0.05                                                  # 与"95% CI 不含 0"等价

# 汇总菱形：逆方差加权（固定效应）合并各指标的 Δ 及其 95% CI
# （假设各指标的估计相互独立；同一测试集上的指标通常正相关，真实数据宜改用配对 bootstrap）
w = 1 / se ** 2
pooled = np.sum(w * delta, axis=1) / np.sum(w, axis=1)
pooled_se = 1 / np.sqrt(np.sum(w, axis=1))
pooled_lo, pooled_hi = pooled - Z95 * pooled_se, pooled + Z95 * pooled_se

# 宽 = Word 插图上限（字号不被放大）；constrained 布局给 colorbar 和画布外图例留位
fig, ax = plt.subplots(figsize=(5.5, 4.4), layout='constrained')

# Subtle grid
ax.grid(axis='x', alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)
ax.axvline(0, color=COLORS['ref_line'], linestyle='--', linewidth=0.8, zorder=1)   # Δ=0：与基线无差异

y_base = np.arange(len(methods))
offsets = np.linspace(-0.33, 0.09, len(metrics))   # 指标点集中在行上部，给下方汇总菱形留位
metric_markers = ['o', 's', '^', 'v']

# Gradient colormap for significance：p 越小越偏 up 色，p ≥ 0.1 饱和为 down 色
cmap_sig = mcolors.LinearSegmentedColormap.from_list('sig', [COLORS['down'], COLORS['highlight'], COLORS['up']])
cmap_p = cmap_sig.reversed()
norm_p = mcolors.Normalize(vmin=0, vmax=0.1, clip=True)

for j, metric in enumerate(metrics):
    for i in range(len(methods)):
        dot_color = cmap_p(norm_p(pvals[i, j]))
        ax.errorbar(delta[i, j], y_base[i] + offsets[j],
                    xerr=[[delta[i, j] - ci_lo[i, j]], [ci_hi[i, j] - delta[i, j]]],
                    fmt=metric_markers[j], color=dot_color, markersize=7, capsize=2.5,
                    linewidth=1.5, markeredgewidth=1.0,
                    markeredgecolor=dot_color if not signif[i, j] else 'white',
                    markerfacecolor=dot_color if signif[i, j] else 'white',   # 空心 = 不显著
                    zorder=3)

# Pooled estimate diamond for each method（宽度 = 合并 95% CI）
for i in range(len(methods)):
    yc = y_base[i] + 0.30
    diamond_x = [pooled_lo[i], pooled[i], pooled_hi[i], pooled[i]]
    diamond_y = [yc, yc + 0.07, yc, yc - 0.07]
    ax.fill(diamond_x, diamond_y, color=PALETTE[0] if i == 0 else COLORS['ref_line'],
            alpha=0.7, zorder=4)
    # 数值写在菱形右端外侧 4pt（offset points，与轴跨度无关）
    ax.annotate(f'{pooled[i]:+.2f}', xy=(pooled_hi[i], yc), xytext=(4, 0),
                textcoords='offset points', fontsize=7, va='center', ha='left',
                color=COLORS['text'])

ax.set_yticks(y_base)
ax.set_yticklabels(methods, fontsize=10)
ax.set_xlabel('Δ Score vs. baseline (percentage points)', fontsize=11)
ax.set_ylim(len(methods) - 0.5, -0.5)   # 反向：Ours 在最上

# 颜色图例：p 值色条（0.05 处即"95% CI 是否含 0"的分界）
sm = plt.cm.ScalarMappable(norm=norm_p, cmap=cmap_p)
cbar = fig.colorbar(sm, ax=ax, ticks=[0, 0.05, 0.1], extend='max', pad=0.02, fraction=0.05)
cbar.set_label('p (z = Δ / SE)', fontsize=9)
cbar.ax.set_yticklabels(['0', '0.05', '≥0.1'])

# 形状图例（指标）+ 汇总菱形 + 空心含义；放画布外顶部，不压数据
from matplotlib.lines import Line2D
legend_elements = [Line2D([0], [0], marker=metric_markers[j], color='w', markerfacecolor=COLORS['neutral'],
                          markeredgecolor=COLORS['neutral'], markersize=7, label=metrics[j])
                   for j in range(len(metrics))]
legend_elements.append(Line2D([0], [0], marker='D', color='w', markerfacecolor=COLORS['ref_line'],
                              markersize=7, label='Pooled (IV)'))
legend_elements.append(Line2D([0], [0], marker='o', color='w', markerfacecolor='white',
                              markeredgecolor=COLORS['neutral'], markersize=7, label='n.s. (p ≥ 0.05)'))
fig.legend(handles=legend_elements, loc='outside upper center', frameon=False,
           labelspacing=0.35, handlelength=1.6, fontsize=8, ncol=3)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
save_fig(fig, 'figures/fig_dot_ci.pdf')
```

**⚠ 易踩的坑（Dot Plot with CI 专用）：**
```python
# 1. CI、p 值、显著性（颜色/空心）、汇总菱形只能从同一份 (估计值, SE) 推出：
#    CI = 估计 ± 1.96·SE，p = 2·(1−Φ(|估计/SE|))，菱形 = 逆方差加权合并及其 CI；
#    ⛔ 不要 CI 随机、p 值另外随机、菱形取算术平均 —— 三者互不一致，会出现区间跨 0 却标显著
# 2. 估计值要选"有零假设"的量（相对基线的提升 Δ）；原始得分对 0 检验，p 全是 0，着色失去意义
# 3. 数值标签放在 CI/菱形右端外侧（offset points），不要放在 CI 内部或菱形上方
# 4. 零线（Δ=0，与基线无差异）用细虚线 axvline，不要用粗线
# 5. 图例要和编码一致：颜色编码 p 值（配色条），指标用形状区分；不要给指标配颜色图例却按 p 值着色
```

---

## 14. Cluster Heatmap — 聚类热力图（带树状图 + 聚类边界 + 轮廓系数标注）

**场景**: 基因表达矩阵、特征相关性 + 层次聚类。增加聚类结构信息。
**⚠ 布局**: 只画列方向树状图（不画行方向树状图），避免遮挡 y 轴标签。使用 `fig.add_axes()` 手动分区（不要用 gridspec）。树状图和热力图的 left/width 参数完全一致。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import numpy as np
from scipy.cluster.hierarchy import dendrogram, linkage, fcluster
from scipy.spatial.distance import pdist

np.random.seed(42)
data = np.random.randn(10, 8)
labels_row = [f'Sample-{i+1}' for i in range(10)]
labels_col = [f'Feat-{i+1}' for i in range(8)]

Z_col = linkage(pdist(data.T), method='ward')
Z_row = linkage(pdist(data), method='ward')

n_clusters = 3
col_clusters = fcluster(Z_col, n_clusters, criterion='maxclust')
row_clusters = fcluster(Z_row, n_clusters, criterion='maxclust')

fig = plt.figure(figsize=(10, 8))

# ── 关键：树状图和热力图的 left 和 width 参数完全一致，否则会对不齐
# ── _left 需要足够容纳色条(左侧) + 间距 + y轴标签区域(至少 0.15)
_left = 0.22   # 长文本标签需要更大左边距
_width = 0.56
_cbar_left = _left + _width + 0.03

# 列树状图（只画列方向，不画行方向，避免遮挡标签）
ax_dendro_top = fig.add_axes([_left, 0.86, _width, 0.10])
dn_col = dendrogram(Z_col, ax=ax_dendro_top, leaf_font_size=0,
                     color_threshold=Z_col[-n_clusters + 1, 2],
                     above_threshold_color=COLORS['ref_line'])
ax_dendro_top.set_axis_off()

# Heatmap —— left 和 width 与树状图完全一致
ax_heat = fig.add_axes([_left, 0.08, _width, 0.76])
col_order = dn_col['leaves']
row_order = list(range(len(labels_row)))
ordered_data = data[row_order][:, col_order]

im = ax_heat.imshow(ordered_data, aspect='auto', cmap='coolwarm', interpolation='nearest')
ax_heat.set_xticks(range(len(labels_col)))
ax_heat.set_xticklabels([labels_col[i] for i in col_order], fontsize=8,
                         rotation=45, ha='right')
ax_heat.set_yticks(range(len(labels_row)))
ax_heat.set_yticklabels([labels_row[i] for i in row_order], fontsize=8)

# Cluster boundary lines
sorted_col_clusters = [col_clusters[i] for i in col_order]
for k in range(1, len(sorted_col_clusters)):
    if sorted_col_clusters[k] != sorted_col_clusters[k - 1]:
        ax_heat.axvline(k - 0.5, color='white', linewidth=2.5)
sorted_row_clusters = [row_clusters[i] for i in row_order]
for k in range(1, len(sorted_row_clusters)):
    if sorted_row_clusters[k] != sorted_row_clusters[k - 1]:
        ax_heat.axhline(k - 0.5, color='white', linewidth=2.5)

# Colorbar
ax_cbar = fig.add_axes([_cbar_left, 0.08, 0.02, 0.76])
cbar = plt.colorbar(im, cax=ax_cbar)
cbar.ax.tick_params(labelsize=8)

# Silhouette score annotation
ax_heat.text(0.98, 0.02, 'Silhouette = 0.42',
             transform=ax_heat.transAxes, fontsize=8, ha='right', va='bottom',
             bbox=dict(boxstyle='round,pad=0.3', facecolor=_lighten(PALETTE[0], 0.7),
                       edgecolor=PALETTE[0], alpha=0.9))

save_fig(fig, 'figures/fig_cluster_heatmap.pdf')
```

**⚠ 易踩的坑（聚类热力图专用）：**
```python
# 1. _left 取 0.22，给 y 轴标签 + 左侧色条留够空间（长文本标签需要更多）
# 2. 左侧色条放在 _left-0.05，色条右边界与热力图左边界之间留 0.025 间距
# 3. 树状图和热力图的 left/width 参数完全一致，否则会对不齐
# 4. ★ 行/样本聚类(需要行树状图)：不要把行标签留在左侧——左侧树状图的叶子连线会横穿标签文字。
#    正确做法：行树状图放最左、行标签移到热力图【右侧】(ax_heat.yaxis.tick_right())，两者彻底分开。
#    完整可跑代码见下方「变体：双向聚类热力图(带行树状图 + 标签移右侧)」。
#    (若只做列聚类、行不聚类，仍按上面主配方：只画列树状图、行标签留左侧即可。)
# 5. 不要手动写 fig.tight_layout()。注：save_fig 内部虽会调一次 tight_layout，但对 add_axes 的
#    固定坐标不生效(只打印无害 UserWarning)，手动布局不会被移动——实测保存前后 axes 坐标一致。
# 6. 数值标注颜色需要适应：abs(val)>0.6 用白色字，其余用深色字
# 7. ★ y 标签超长（>20 字符）兜底：调用 auto_truncate_yticklabels(ax_heat, max_chars=18)
#    或在数据准备阶段就用缩写（'avg_silhouette_2024' 而非 'average_silhouette_coefficient_2024'）。
#    plot_utils._save 会在检测到 y label 溢出 figure 左边界时自动截断 + 减字号兜底，
#    但生成阶段就避免超长更稳妥。
# 8. ★ 长标签场景：宽度用 7.0-7.2 英寸（⛔ 上限 7.2，别写 9-10 —— 单栏正文才 6.5in，
#    原生 10in 会被缩到 0.53、刻度 8.5pt 变 4.5pt、线宽腰斩 → 坐标轴糊成一团、线条发虚），
#    并把 _left 提到 0.26-0.30 换取标签空间（7.2×0.28 ≈ 2.0 英寸，够放 18 字符截断后的标签）。
#    figsize=(6, ...) 时即便 _left=0.22 实际像素空间只有 1.3 英寸，长标签必溢出。
#    ⛔ 标签实在放不下就先按第 7 条截断/缩写，不要靠摊大画布 —— 摊得越大缩得越狠，字反而更小。
```

**变体：双向聚类热力图（带行树状图 + 标签移右侧，不糊标签）**

**场景**：需要同时展示**行聚类**(样本/类别聚类)和列聚类，且行标签是中文/长文本。
关键：行树状图放最左，行标签移到热力图**右侧**，两者彻底分开——避免左侧树状图连线横穿标签。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
import matplotlib.pyplot as plt
import numpy as np
from scipy.cluster.hierarchy import dendrogram, linkage, fcluster
from scipy.spatial.distance import pdist

# 【示例数据】换成你的：data (n_row, n_col)，z-score 后 vmin/vmax 取 ±2；
# labels_row 可为中文长标签（本布局在右侧自动给它占位）。本块可单独运行，不依赖上一个示例的变量
np.random.seed(42)
data = np.random.randn(10, 8)
labels_row = [f'样本{i + 1}（{"华东华南华北西南西北"[2 * (i % 5):2 * (i % 5) + 2]}区域门店）' for i in range(10)]
labels_col = [f'特征{i + 1}' for i in range(8)]
n_row, n_col = data.shape
Z_row = linkage(pdist(data), method='ward')
Z_col = linkage(pdist(data.T), method='ward')
n_clusters = 3
row_clusters = fcluster(Z_row, n_clusters, criterion='maxclust')
col_clusters = fcluster(Z_col, n_clusters, criterion='maxclust')

fig = plt.figure(figsize=(10, 7))
# 横向分区[左→右]: [行树状图][热力图][右侧标签(自动占位)][色条]
_heat_x, _heat_w, _bottom, _height = 0.19, 0.56, 0.10, 0.72

# 行树状图(左, orientation='left')
ax_dleft = fig.add_axes([0.05, _bottom, 0.12, _height])
dn_row = dendrogram(Z_row, ax=ax_dleft, orientation='left', no_labels=True,
                    color_threshold=Z_row[-n_clusters + 1, 2],
                    above_threshold_color=COLORS['ref_line'])
ax_dleft.invert_yaxis()          # ★ 让叶子[上→下]与 imshow(origin=upper) 同向
ax_dleft.set_axis_off()
row_order = dn_row['leaves']     # ★ invert 后 row_order = leaves 正序(勿加 [::-1]，否则行全错位)

# 列树状图(顶)
ax_dtop = fig.add_axes([_heat_x, 0.84, _heat_w, 0.11])
dn_col = dendrogram(Z_col, ax=ax_dtop, no_labels=True,
                    color_threshold=Z_col[-n_clusters + 1, 2],
                    above_threshold_color=COLORS['ref_line'])
ax_dtop.set_axis_off()
col_order = dn_col['leaves']

# 热力图(left/width 与列树状图完全一致，才对得齐)
ax_heat = fig.add_axes([_heat_x, _bottom, _heat_w, _height])
im = ax_heat.imshow(data[np.ix_(row_order, col_order)], aspect='auto',
                    cmap='coolwarm', interpolation='nearest', vmin=-2, vmax=2)
# ★ 行标签移到右侧，彻底避开左侧树状图连线
ax_heat.set_yticks(range(n_row))
ax_heat.set_yticklabels([labels_row[i] for i in row_order], fontsize=9)
ax_heat.yaxis.tick_right()
ax_heat.yaxis.set_tick_params(length=0)   # 去刻度线只留文字
ax_heat.set_xticks(range(n_col))
ax_heat.set_xticklabels([labels_col[i] for i in col_order], fontsize=8, rotation=45, ha='right')
for s in ax_heat.spines.values():
    s.set_visible(False)

# 聚类分界白线
srow = [row_clusters[i] for i in row_order]
for k in range(1, n_row):
    if srow[k] != srow[k - 1]:
        ax_heat.axhline(k - 0.5, color='white', linewidth=2.5)
scol = [col_clusters[i] for i in col_order]
for k in range(1, n_col):
    if scol[k] != scol[k - 1]:
        ax_heat.axvline(k - 0.5, color='white', linewidth=2.5)

# 色条(最右, 给右侧标签留出 0.75→0.90 的空间)
ax_cbar = fig.add_axes([0.90, _bottom, 0.02, _height])
cbar = plt.colorbar(im, cax=ax_cbar); cbar.ax.tick_params(labelsize=8)
cbar.set_label('成分含量 (列 z-score)', fontsize=9)

save_fig(fig, 'figures/fig_cluster_heatmap.pdf')
```

**⚠ 变体专用坑（已实跑验证）：**
```python
# A. ★★ row_order = dn_row['leaves'] 正序！配 invert_yaxis() 才对齐。
#    误写 leaves[::-1] 会让每一行的标签与数据错位(比"线穿字"更隐蔽、更严重)。
#    自检口诀: 若行有单调趋势(如亮度递增), 出图应看到从上到下大致分组连续。
# B. 行标签一定 yaxis.tick_right()；留在左侧必被树状图连线穿过(用户实测踩坑)。
# C. 右侧中文长标签: 色条左边界(0.90) 与热力图右边界(0.75) 之间留 0.15 给标签。
#    标签更长(>8 中文字)就把色条推到 0.92 或调小 _heat_w。
# D. 行/列树状图的 left/width 必须分别等于热力图的 left/width，否则叶子与格子对不齐。
```

---

## 15. Network Graph — 网络图（节点大小映射度 + 社区凸包 + 边权渐变）

**场景**: 引用网络、知识图谱、社交网络、因果关系。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np

try:
    import networkx as nx
except ImportError as exc:
    # ⛔ 不要在绘图脚本里 pip install：运行环境可能离线/只读，脚本也不该悄悄改动用户的 Python 环境
    raise SystemExit('本图需要 networkx，当前环境没有安装。请先安装（pip install networkx），'
                     '或改用不依赖它的图型（如邻接矩阵热图）。') from exc

from scipy.spatial import ConvexHull

G = nx.karate_club_graph()
communities = list(nx.community.greedy_modularity_communities(G))

# Assign community colors
color_map = {}
for i, comm in enumerate(communities):
    for node in comm:
        color_map[node] = i
node_colors = [PALETTE[color_map[n] % len(PALETTE)] for n in G.nodes()]

# Node sizing by degree
degrees = dict(G.degree())
max_deg = max(degrees.values())
node_sizes = [400 * degrees[n] / max_deg + 80 for n in G.nodes()]

fig, ax = plt.subplots(figsize=(8, 7))
pos = nx.spring_layout(G, seed=42, k=0.5)

# Draw convex hulls for communities
for i, comm in enumerate(communities):
    if len(comm) >= 3:
        points = np.array([pos[n] for n in comm])
        try:
            hull = ConvexHull(points)
            hull_points = points[hull.vertices]
            # Close the polygon
            hull_points = np.vstack([hull_points, hull_points[0]])
            # Expand hull slightly
            centroid = points.mean(axis=0)
            expanded = centroid + 1.15 * (hull_points - centroid)
            ax.fill(expanded[:, 0], expanded[:, 1],
                    color=PALETTE[i % len(PALETTE)], alpha=0.08)
            ax.plot(expanded[:, 0], expanded[:, 1],
                    color=PALETTE[i % len(PALETTE)], linewidth=1.5,
                    linestyle='--', alpha=0.4)
        except Exception:
            pass

# Edge weight gradient
edges = G.edges()
edge_weights = [G[u][v].get('weight', 1) for u, v in edges]
max_w = max(edge_weights) if edge_weights else 1
cmap_edge = mcolors.LinearSegmentedColormap.from_list('ew', [_lighten(PALETTE[0], 0.8), COLORS['ref_line']])
for (u, v), w in zip(edges, edge_weights):
    x0, y0 = pos[u]
    x1, y1 = pos[v]
    norm_w = w / max_w
    ax.plot([x0, x1], [y0, y1], color=cmap_edge(norm_w),
            linewidth=0.5 + 1.5 * norm_w, alpha=0.3 + 0.4 * norm_w, zorder=1)

# Draw nodes
nodes = nx.draw_networkx_nodes(G, pos, ax=ax, node_color=node_colors, node_size=node_sizes,
                              edgecolors='white', linewidths=1.2, alpha=0.9)
nodes.set_zorder(3)

# Identify the most connected node of each group in the key, clear of edges.
hubs = [max(sorted(group), key=degrees.get) for group in communities]

# Legend for communities
from matplotlib.lines import Line2D
legend_elements = [Line2D([0], [0], marker='o', color='w',
                           markerfacecolor=PALETTE[i % len(PALETTE)],
                           markersize=10, label=f'C{i+1}  hub {hubs[i]} (degree {degrees[hubs[i]]})')
                   for i in range(len(communities))]
ax.legend(handles=legend_elements, loc='upper center', bbox_to_anchor=(.5, 1.06), ncol=2, frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8, fancybox=True)

ax.set_axis_off()
fig.tight_layout()
save_fig(fig, 'figures/fig_network.pdf')
```

**⚠ 易踩的坑（Network Graph 专用）：**
```python
# 1. 节点标签用 bbox 白底，防止和边线混在一起
# 2. 边权重标签只标注权重 > 中位数的边，不要每条边都标
# 3. 社区凸包用极浅色填充（alpha=0.08），不要遮挡节点和标签
# 4. 节点太密集时，fontsize 缩到 7，且只标注度数 top-5 的节点
```


---

## 16. Method Comparison Heatmap — 方法对比热力图（排名标注 ①②③ + 树状图 + 列最优高亮 + 综合排名）

**场景**: 多方法 × 多指标对比矩阵。比柱状图更紧凑。Nature/Cell 风格。
**风格**: YlOrRd heatmap + 浅色填充+原色边框 用于列最优单元格 + 排名序号 ①②③④ + 左侧行聚类树（叶子逐行对齐）。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import numpy as np
from scipy.cluster.hierarchy import dendrogram, linkage
from scipy.spatial.distance import pdist

methods = ['Ours', 'LSTM', 'Random Forest', 'Linear Reg']
metrics = ['MAE', 'RMSE', 'R2', 'MAPE(%)', 'Speed']
# Lower is better for MAE/RMSE/MAPE, higher for R2/Speed
data = np.array([
    [0.29, 1.05, 0.987, 2.1, 0.85],
    [72.23, 85.4, 0.812, 15.3, 0.60],
    [0.45, 1.82, 0.965, 3.8, 0.92],
    [137.08, 152.3, 0.421, 48.2, 0.98],
])
higher_better = [False, False, True, False, True]

# Rank symbols
rank_symbols = ['①', '②', '③', '④']   # ⛔ 不用 🥇🥈🥉：已装字体（含 DejaVu Sans）都没有奖牌字形，会画成方框

# Normalize for color mapping
norm_data = np.zeros_like(data)
for j in range(data.shape[1]):
    col = data[:, j]
    if higher_better[j]:
        norm_data[:, j] = (col - col.min()) / (col.max() - col.min() + 1e-10)
    else:
        norm_data[:, j] = 1 - (col - col.min()) / (col.max() - col.min() + 1e-10)

# Compute overall ranking (average normalized rank)
overall_rank_score = np.mean(norm_data, axis=1)

# Add overall ranking column
metrics_ext = metrics + ['Overall']
data_ext = np.column_stack([data, overall_rank_score])
norm_ext = np.column_stack([norm_data, overall_rank_score / overall_rank_score.max()])

# 宽 = Word 插图上限（字号不被放大 → 长方法名不被截断）；constrained 布局自动给行名、色条留位
fig, (ax_dendro, ax) = plt.subplots(1, 2, figsize=(5.5, 3.4), width_ratios=[0.5, 6],
                                    layout='constrained')

# Row dendrogram（左侧竖放）：聚类的是方法（行），树必须贴着行、叶子逐行对齐；
# ⛔ 不要横放在热图上方 —— 那里是指标列，4 片叶子对不上 6 列，读者会误以为是在聚类指标
Z = linkage(pdist(norm_data), method='ward')
dn = dendrogram(Z, labels=methods, ax=ax_dendro, orientation='left', no_labels=True,
                color_threshold=0, above_threshold_color=COLORS['ref_line'])
ax_dendro.set_ylim(10 * len(methods), 0)   # 叶子 k 在 y=10k+5；翻转后第 0 片叶子在最上，与热图第 0 行对齐
ax_dendro.set_axis_off()
row_order = dn['leaves']

# Heatmap
ordered_norm = norm_ext[row_order]
ordered_data = data_ext[row_order]
ordered_methods = [methods[i] for i in row_order]

im = ax.imshow(ordered_norm, cmap='YlOrRd', aspect='auto', vmin=0, vmax=1)
ax.set_xticks(range(len(metrics_ext)))
ax.set_xticklabels(metrics_ext, fontsize=10)
ax.set_yticks(range(len(methods)))
ax.set_yticklabels(ordered_methods, fontsize=10)

# Annotate with values, ranks, and 浅色填充+原色边框 for best
for j in range(len(metrics_ext)):
    if j < len(metrics):
        col_vals = data[:, j]
        if higher_better[j]:
            rank_order = np.argsort(-col_vals)
        else:
            rank_order = np.argsort(col_vals)
    else:
        rank_order = np.argsort(-overall_rank_score)

    for i_orig, rank_pos in enumerate(rank_order):
        # Find position in ordered display
        i_display = row_order.index(rank_pos)
        if j < len(metrics):
            val_str = f'{data[rank_pos, j]:.2f}'
        else:
            val_str = f'{overall_rank_score[rank_pos]:.2f}'

        rank_idx = i_orig
        rank_label = rank_symbols[rank_idx] if rank_idx < len(rank_symbols) else ''

        # 字色按格子的实际亮度选：YlOrRd 低值是浅黄、高值是深红
        # ⛔ 不要写"两端都用白字"（< 0.25 or > 0.75）：那只对两端都深的发散色图成立，浅黄格上会变成白底白字
        r, g, b, _ = im.cmap(im.norm(ordered_norm[i_display, j]))
        color = 'white' if 0.299 * r + 0.587 * g + 0.114 * b < 0.55 else 'black'
        weight = 'bold' if rank_idx == 0 else 'normal'

        # zorder=6：数字压在高亮底色和边框之上（文字默认 zorder=3，会被 zorder 更高的高亮层盖住变灰）
        ax.text(j, i_display, f'{val_str}\n{rank_label}', ha='center', va='center',
                fontsize=8.5, fontweight=weight, color=color, zorder=6)

        # 列最优：浅色填充背景 + 原色粗边框
        if rank_idx == 0:
            rect = plt.Rectangle((j - 0.5, i_display - 0.5), 1, 1,
                                  linewidth=2.5, edgecolor=PALETTE[0],
                                  facecolor=_lighten(PALETTE[0], 0.5),
                                  alpha=0.3, zorder=2)
            ax.add_patch(rect)
            # 原色边框（不透明）
            rect_border = plt.Rectangle((j - 0.5, i_display - 0.5), 1, 1,
                                         linewidth=2.5, edgecolor=PALETTE[0],
                                         facecolor='none', zorder=5)
            ax.add_patch(rect_border)

ax.spines[:].set_visible(False)

# Colorbar（放底部：把横向宽度让给 6 个指标列，列名不挤在一起）
cbar = fig.colorbar(im, ax=ax, location='bottom', pad=0.02, fraction=0.06, aspect=40)
cbar.set_label('Normalized (1=best)', fontsize=8)
cbar.ax.tick_params(labelsize=7)

save_fig(fig, 'figures/fig_method_heatmap.pdf')
```

---

## 17. Parallel Coordinates — 平行坐标图（实线 + "本文"高亮 + 最优区域阴影）

**场景**: 多方法 × 多指标对比。每个指标是一条纵轴，每个方法是一条折线。交叉和分离一目了然。

```python
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()
import matplotlib.pyplot as plt
import numpy as np

methods = ['Ours', 'LSTM', 'Random Forest', 'Linear Reg']
metrics = ['MAE↓', 'RMSE↓', 'R²↑', 'Speed↑', 'Stability↑']
# All normalized to [0,1] where 1=best
data = np.array([
    [0.95, 0.92, 0.987, 0.85, 0.90],
    [0.45, 0.50, 0.812, 0.60, 0.65],
    [0.88, 0.82, 0.965, 0.92, 0.78],
    [0.10, 0.15, 0.421, 0.98, 0.55],
])

fig, ax = plt.subplots(figsize=(5.5, 3.5))   # 宽 = Word 插图上限：字号不被放大
x = np.arange(len(metrics))

# Subtle grid
ax.grid(axis='y', alpha=0.15, linestyle='-', color=COLORS['grid'])
ax.set_axisbelow(True)

# Optimal region shading per axis (top 20%)
# 不在每根轴上重复写"最优区"：底色区正是各方法折点密集处，小字必压线压点 —— 说明写进图注
for j in range(len(metrics)):
    ax.fill_between([j - 0.3, j + 0.3], 0.8, 1.0, alpha=0.06,
                     color=COLORS['up'], zorder=0)

# Draw simple lines per method
for i, (method, row) in enumerate(zip(methods, data)):
    is_ours = (i == 0)

    if is_ours:
        # Thick solid line for "Ours"
        ax.plot(x, row, '-', color=PALETTE[0], linewidth=3.5, zorder=5,
                solid_capstyle='round')
        # Markers
        ax.scatter(x, row, color=PALETTE[0], s=100, zorder=6,
                   edgecolors='white', linewidths=1.5, marker='o')
        # Value labels —— 每个点放在上下两侧中更空的一侧（离其他方法的点更远），offset points 固定间距
        others = np.delete(data, 0, axis=0)
        for j, v in enumerate(row):
            room_up = min([o - v for o in others[:, j] if o > v] + [1.12 - v])
            room_dn = min([v - o for o in others[:, j] if o <= v] + [v])
            dy = 8 if room_up >= room_dn else -8
            ax.annotate(f'{v:.2f}', xy=(j, v), xytext=(0, dy), textcoords='offset points',
                        ha='center', va='bottom' if dy > 0 else 'top', fontsize=8.5,
                        color='#17304A', fontweight='bold')
        # Highlight label（末端直接标注，锚在最后一个点右侧 10pt）
        ax.annotate(f'★ {method}', xy=(x[-1], row[-1]), xytext=(10, 0), textcoords='offset points',
                    va='center', ha='left', fontsize=10, color='#17304A', fontweight='bold')
    else:
        # Simple line for other methods
        ax.plot(x, row, '-', color=PALETTE[i], linewidth=1.5, alpha=0.6,
                solid_capstyle='round')
        ax.scatter(x, row, color=PALETTE[i], s=50, zorder=4, alpha=0.7,
                   edgecolors='white', linewidths=0.8)
        ax.annotate(method, xy=(x[-1], row[-1]), xytext=(10, 0), textcoords='offset points',
                    va='center', ha='left', fontsize=10, color='#25384B')

ax.set_xticks(x)
ax.set_xticklabels(metrics, fontsize=10.5)
ax.set_ylabel('归一化得分 (1=最优)', fontsize=11)
ax.set_ylim(0, 1.12)
ax.set_xlim(-0.4, len(metrics) + 0.6)   # 右侧留出末端方法名（'Random Forest' 最长）
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
print('[图注] 各指标轴上的浅色底块为最优区（归一化得分前 20%，即 0.8–1.0）。')   # 写进图注
save_fig(fig, 'figures/fig_parallel_coords.pdf')
```


---

## 18. PCA Biplot — PCA 双标图（载荷箭头 + 智能标签 + 解释方差）

**场景**: 降维可视化、特征贡献分析。多元分析章节常用。
**防重叠**: 使用 `smart_labels()` 自动推开重叠的特征名标签——当多个载荷方向相近时尤为关键。

```python
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()

# === Example data (replace with your PCA results) ===
np.random.seed(42)
n_samples, n_features = 80, 12
feature_names = ['市场规模', '供应链成熟度', '短期恢复能力', '响应梯度元素',
                 '长期恢复速度', '研发投入强度', '短期恢复弹性', '产能利用率',
                 '短期集中度', '专利授权量', '产业链完整度', '客户集中度']

# Simulated PCA scores and loadings
scores = np.random.randn(n_samples, 2) * 2
loadings = np.random.randn(n_features, 2)
loadings = loadings / np.abs(loadings).max(axis=0) * 3  # scale to [-3, 3]
explained_var = [66.3, 11.4]  # explained variance %

fig, ax = plt.subplots(figsize=(8, 7))

# Scatter: sample scores (gray, semi-transparent)
ax.scatter(scores[:, 0], scores[:, 1], s=25, alpha=0.35, color=COLORS['gray'],
           edgecolors='white', linewidths=0.3, zorder=2)

# Loading arrows
arrow_colors = []
for i, (name, lx, ly) in enumerate(zip(feature_names, loadings[:, 0], loadings[:, 1])):
    magnitude = np.sqrt(lx**2 + ly**2)
    color = PALETTE[0]
    arrow_colors.append(color)
    ax.annotate('', xy=(lx, ly), xytext=(0, 0),
                arrowprops=dict(arrowstyle='->', color=color, lw=1.5, alpha=0.7))

# ── 载荷标注：箭头末端只写编号（沿箭头方向外推 5pt、ha/va 朝外），编号—变量名对照放在右侧图例
# ⛔ 12 个变量名直接写在箭头末端：方向相近的箭头很多，长名字必压到别的载荷箭头上（smart_labels 自动推挤也救不了）
# ⛔ 也不要画贯穿全图的原点参考线：近乎竖直/水平的载荷，标注正好落在线上（箭头都从原点出发，原点已很清楚）
for k, (lx, ly, color) in enumerate(zip(loadings[:, 0], loadings[:, 1], arrow_colors), start=1):
    ang = np.arctan2(ly, lx)
    c, s = np.cos(ang), np.sin(ang)
    ax.annotate(str(k), xy=(lx, ly), xytext=(5 * c, 5 * s), textcoords='offset points',
                ha='left' if c > 0.3 else 'right' if c < -0.3 else 'center',
                va='bottom' if s > 0.3 else 'top' if s < -0.3 else 'center',
                fontsize=8, fontweight='bold', color=color)
from matplotlib.lines import Line2D
key = [Line2D([], [], linestyle='none', label=f'{k}  {name}')
       for k, name in enumerate(feature_names, start=1)]
ax.legend(handles=key, loc='center left', bbox_to_anchor=(1.01, 0.5), frameon=False,
          handlelength=0, handletextpad=0, fontsize=8.5, title='载荷变量', title_fontsize=9)

ax.set_xlabel(f'PC1 ({explained_var[0]:.1f}%)', fontsize=11)
ax.set_ylabel(f'PC2 ({explained_var[1]:.1f}%)', fontsize=11)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.grid(alpha=0.1, linestyle='--')
fig.tight_layout()
save_fig(fig, 'figures/fig_pca_biplot.pdf')
```

**⚠ 易踩的坑（PCA Biplot 专用）：**
```python
# 1. Loading 箭头标签必须用 smart_labels()，箭头方向相近时标签一定会重叠
# 2. 箭头标签用白底 bbox，防止与散点混在一起
# 3. 散点用小尺寸（s=15-25）+ 低 alpha（0.4），给箭头和标签腾出视觉空间
# 4. 特征过多时，只标注最长的箭头，其余用数字 text 标注
```


---

## 19. Taylor Diagram — Taylor 图（多模型对比：相关系数 + 标准差 + RMSE）

**场景**: 在一张图中同时比较多个模型的三个统计指标（相关系数、标准差、RMSE）。气候科学、水文学、环境建模的标准图。比单纯的 RMSE 柱状图信息量大得多。
**风格**: 浅色填充+原色边框 用于模型标记点，RMSE 弧线用暖橙色。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Arc
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten, smart_labels
setup_style()

# === Example data (replace with your model evaluation results) ===
# Reference (observed) statistics
ref_std = 1.0  # normalized

# Model results: (correlation, normalized_std)
models = {
    'Ours':        (0.95, 1.02),
    'LSTM':        (0.88, 0.85),
    'XGBoost':     (0.91, 1.15),
    'SVR':         (0.82, 0.78),
    'Linear Reg':  (0.75, 1.30),
}

fig, ax = plt.subplots(figsize=(5.2, 5.2))   # 方图论文插入宽约 5.2in：按插入尺寸画，字号不被放大

# Draw reference arcs (constant correlation lines)
max_std = 1.6
for corr in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99]:
    theta = np.arccos(corr)
    r_vals = np.linspace(0, max_std, 100)
    x_arc = r_vals * np.cos(theta)
    y_arc = r_vals * np.sin(theta)
    ax.plot(x_arc, y_arc, color=COLORS['grid'], linewidth=0.5, alpha=0.6)
    ax.text(max_std * np.cos(theta) * 1.03, max_std * np.sin(theta) * 1.03,
            f'{corr}', fontsize=7, color=COLORS['ref_line'], ha='center', va='center',
            rotation=np.degrees(theta) - 90)

# Draw std arcs (centered at origin)
for s in [0.25, 0.5, 0.75, 1.0, 1.25, 1.5]:
    theta_range = np.linspace(0, np.pi / 2, 100)
    ax.plot(s * np.cos(theta_range), s * np.sin(theta_range),
            color=COLORS['grid'], linewidth=0.5, linestyle='--')

# Draw RMSE arcs (centered at reference point) —— 暖橙色
ref_x, ref_y = ref_std, 0
for rmse in [0.25, 0.5, 0.75, 1.0, 1.25]:
    theta_range = np.linspace(0, np.pi, 200)
    cx = ref_x + rmse * np.cos(theta_range)
    cy = rmse * np.sin(theta_range)
    mask = (cx >= 0) & (cy >= 0) & (np.sqrt(cx**2 + cy**2) <= max_std)
    if mask.any():
        ax.plot(cx[mask], cy[mask], color=COLORS['highlight'], linewidth=0.5,
                alpha=0.4, linestyle=':')

# Reference point
ax.scatter(ref_std, 0, s=150, color=COLORS['text'], marker='*', zorder=10, label='Observed')

# ── 绘制模型点：浅色填充+原色边框 标记；每个模型一种形状，靠图例（形状+颜色）辨认
# ⛔ 不在图内逐点写模型名：Taylor 图满是相关系数射线和 std/RMSE 弧线，名字放哪都会被参考线穿过；
#    图例已给出全部模型，形状各异，配色相近时也分得清
model_markers = ['D', 'o', 's', '^', 'v']
for i, (name, (corr, std)) in enumerate(models.items()):
    theta = np.arccos(corr)
    x = std * np.cos(theta)
    y = std * np.sin(theta)
    color = PALETTE[i % len(PALETTE)]
    marker = model_markers[i % len(model_markers)]
    size = 140 if i == 0 else 90
    # 浅色填充 + 原色边框
    ax.scatter(x, y, s=size, color=_lighten(color, 0.35), marker=marker, zorder=5,
               edgecolors=color, linewidths=1.8, label=name)

# 坐标范围比 max_std 多留 7.5%：相关系数刻度写在 1.03·max_std 的弧外，范围卡在 max_std 会被拉回压在射线上
ax.set_xlim(0, max_std * 1.075)
ax.set_ylim(0, max_std * 1.075)
ax.set_aspect('equal')
ax.set_xlabel('标准差（归一化）', fontsize=11)
ax.set_ylabel('标准差（归一化）', fontsize=11)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.legend(loc='upper right', fontsize=9, frameon=False, edgecolor=COLORS['grid'])   # 右上角四分之一圆外是空白
fig.tight_layout()
save_fig(fig, 'figures/fig_taylor.pdf')
```

---

## 20. Diverging Bar Chart — 发散柱状图（淡色填充 + 原色边框 + 相对基线 + 颜色编码方向 + 数值标签）

**场景**: 展示每个方法/变体相对于基线的表现（正值=更好，负值=更差）。比分组柱状图更清晰地传达"改进 vs 退化"的信息。常见于消融实验和敏感性分析。
**风格**: 方向性颜色背景区 + 浅色填充+原色边框柱体 + 阴影加粗 + 方向标注。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten, smart_labels
setup_style()

methods = ['Full', 'No attn.', 'No pre.', 'No aug.',
           'Base A', 'Base B', 'Base C']
deltas = [+5.2, +3.1, +1.8, +0.5, 0.0, -1.3, -2.7]

# ── 自适应高度
_fig_h = max(4, len(methods) * 0.7 + 1)
fig, ax = plt.subplots(figsize=(8, _fig_h))
y_pos = np.arange(len(methods))

# 方向性颜色背景
ax.axvspan(0, max(deltas)*1.3, alpha=0.05, color=COLORS['up'], zorder=0)
ax.axvspan(min(deltas)*1.3, 0, alpha=0.05, color=COLORS['down'], zorder=0)

# Color: positive = up(green), negative = down(red)
base_colors = [COLORS['up'] if d >= 0 else COLORS['down'] for d in deltas]

# 柱体阴影
ax.barh(y_pos + 0.03, deltas, height=0.5, color='#cccccc', alpha=0.1, zorder=1)
# ── 主柱体：浅色填充 + 原色边框
bars = ax.barh(y_pos, deltas, height=0.5,
               color=[_lighten(c, 0.4) for c in base_colors],
               edgecolor=base_colors, linewidth=1.5, zorder=3)

# Zero reference line
ax.axvline(0, color=COLORS['text'], linewidth=1.2, zorder=2)

# Value labels at bar ends（白底保护）
for i, (bar, d) in enumerate(zip(bars, deltas)):
    x_pos = d + (0.2 if d >= 0 else -0.2)
    ha = 'left' if d >= 0 else 'right'
    sign = '+' if d > 0 else ''
    ax.text(x_pos, y_pos[i], f'{sign}{d:.1f}%', va='center', ha=ha,
            fontsize=9, fontweight='bold', color=base_colors[i],
            bbox=dict(boxstyle='round,pad=0.1', facecolor='white', edgecolor='none', alpha=0.7))

# Highlight "Ours" row
ax.axhspan(y_pos[0]-0.35, y_pos[0]+0.35, alpha=0.06, color=PALETTE[0], zorder=0)
bars[0].set_edgecolor(PALETTE[0]); bars[0].set_linewidth(2.0)

# 方向标注
ax.text(0.98, 0.02, '更优 →', transform=ax.transAxes, fontsize=8, ha='right',
        color=COLORS['up'], fontweight='bold')
ax.text(0.02, 0.02, '← 更差', transform=ax.transAxes, fontsize=8, ha='left',
        color=COLORS['down'], fontweight='bold')

ax.set_yticks(y_pos)
ax.set_yticklabels(methods, fontsize=10)
ax.set_xlabel('Relative Improvement over Baseline (%)', fontsize=11)
ax.invert_yaxis()
ax.grid(axis='x', alpha=0.12, linestyle='--', color=COLORS['grid'])
ax.spines['left'].set_visible(False)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_diverging_bar.pdf')
```

---

## 21. Back-to-Back Bar Chart — 背靠背柱状图（浅色填充 + 原色边框 + 镜像对比 + 共享 Y 轴 + 差值标签）

**场景**: 两组/两种条件的镜像对比。经典"人口金字塔"风格。适合前后对比、男/女、训练/测试或任何二分对比。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

categories = ['Accuracy', 'Prec.', 'Recall', 'F1', 'AUC', 'MCC']
group_a = [92.3, 89.1, 94.5, 91.7, 96.2, 88.4]  # e.g., "Ours"
group_b = [87.5, 84.2, 90.1, 87.0, 93.1, 82.6]  # e.g., "Baseline"

# ── 自适应高度；宽 = Word 插图上限（字号不被放大，长类别名不被截断）
_fig_h = max(4, len(categories) * 0.7 + 1)
fig, ax = plt.subplots(figsize=(5.5, _fig_h))
y_pos = np.arange(len(categories))

# ── 左侧（负方向）= Group B —— 浅色填充 + 原色边框
bars_b = ax.barh(y_pos, [-v for v in group_b], height=0.55,
                 color=_lighten(PALETTE[1], 0.4), edgecolor=PALETTE[1],
                 linewidth=1.2, label='Baseline', zorder=3)
# ── 右侧（正方向）= Group A —— 浅色填充 + 原色边框
bars_a = ax.barh(y_pos, group_a, height=0.55,
                 color=_lighten(PALETTE[0], 0.4), edgecolor=PALETTE[0],
                 linewidth=1.2, label='Ours', zorder=3)

# Value labels —— 写在柱端外侧 3pt（offset points，与轴跨度无关）
for i in range(len(categories)):
    ax.annotate(f'{group_a[i]:.1f}', xy=(group_a[i], y_pos[i]), xytext=(3, 0),
                textcoords='offset points',
                va='center', ha='left', fontsize=8.5, color=PALETTE[0], fontweight='bold')
    ax.annotate(f'{group_b[i]:.1f}', xy=(-group_b[i], y_pos[i]), xytext=(-3, 0),
                textcoords='offset points',
                va='center', ha='right', fontsize=8.5, color=PALETTE[1], fontweight='bold')
    # Gap label —— 固定在右侧 Δ 列（⛔ 不写在中线上：中线是两根柱的公共边 + 零线，写在那里必压柱边压线）
    gap = group_a[i] - group_b[i]
    sign = '+' if gap > 0 else ''
    ax.annotate(f'{sign}{gap:.1f}', xy=(1, y_pos[i]), xycoords=('axes fraction', 'data'),
                xytext=(-4, 0), textcoords='offset points', va='center', ha='right',
                fontsize=7.5, fontweight='bold', color=COLORS['text'],
                bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                          edgecolor=COLORS['grid'], alpha=0.9))
# Δ 列表头（写在顶部留出的表头行里）
ax.annotate('Δ', xy=(1, -0.72), xycoords=('axes fraction', 'data'), xytext=(-4, 0),
            textcoords='offset points', va='center', ha='right',
            fontsize=9, fontweight='bold', color=COLORS['text'])

ax.set_yticks(y_pos)
ax.set_yticklabels(categories, fontsize=10)
ax.axvline(0, color=COLORS['text'], linewidth=0.8)
ax.set_xlabel('Score (%)', fontsize=11)
# 左右各留出数值位，右侧再留 Δ 列；顶部留一行表头放图例和 Δ（反向 y：第一项在上）
ax.set_xlim(-max(group_b) * 1.38, max(group_a) * 1.62)
ax.set_ylim(len(categories) - 0.45, -1.0)
ax.legend(loc='upper left', ncol=2, fontsize=9, frameon=False, edgecolor=COLORS['grid'])

# Clean up x-axis to show absolute values（用 formatter：先取刻度再改 xlim 会让刻度文字对错位置）
ax.set_xticks([-100, -50, 0, 50, 100])   # 得分是百分数：刻度只到 100，右侧留白只放数值/Δ 列
ax.xaxis.set_major_formatter(FuncFormatter(lambda t, _pos: f'{abs(t):.0f}'))
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.grid(axis='x', alpha=0.1, linestyle='--')
fig.tight_layout()
save_fig(fig, 'figures/fig_back2back.pdf')
```


---

## 22. Paired Dot Plot — 配对点图（个体变化连线 + 均值偏移箭头 + 显著性）

**场景**: 展示配对观测（同一受试者/样本在两种条件下的值）。每条线连接同一实体的前后值，揭示分组柱状图隐藏的个体差异。常见于医学、A/B 测试和实验设计论文。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()

np.random.seed(42)
n = 20
labels = ['Before', 'After']
before = np.random.normal(75, 8, n)
after = before + np.random.normal(5, 4, n)  # general improvement with variance

fig, ax = plt.subplots(figsize=(5, 6))

# Individual paired lines
for i in range(n):
    color = PALETTE[0] if after[i] > before[i] else PALETTE[1]
    ax.plot([0, 1], [before[i], after[i]], color=color, alpha=0.35,
            linewidth=1.2, zorder=2)
    ax.scatter([0, 1], [before[i], after[i]], color=color, s=30,
               edgecolors='white', linewidths=0.5, zorder=3, alpha=0.6)

# Mean markers (large, prominent)
mean_before, mean_after = before.mean(), after.mean()
ax.scatter(0, mean_before, s=200, color=PALETTE[1], marker='D',
           edgecolors='white', linewidths=2, zorder=5, label=f'Mean Before: {mean_before:.1f}')
ax.scatter(1, mean_after, s=200, color=PALETTE[0], marker='D',
           edgecolors='white', linewidths=2, zorder=5, label=f'Mean After: {mean_after:.1f}')

# Mean shift arrow
ax.annotate('', xy=(1, mean_after), xytext=(0, mean_before),
            arrowprops=dict(arrowstyle='->', color=COLORS['text'], lw=2.5,
                            connectionstyle='arc3,rad=0.15'))
delta = mean_after - mean_before
# Δ 标签放在 After 列右侧空白区（锚在均值菱形右侧 14pt）；⛔ 不写在两列之间 —— 那里全是个体连线
ax.annotate(f'Δ = +{delta:.1f}', xy=(1, mean_after), xytext=(14, 0),
            textcoords='offset points', ha='left', va='center',
            fontsize=10, fontweight='bold', color=PALETTE[0],
            bbox=dict(boxstyle='round,pad=0.3', facecolor='white',
                      edgecolor=PALETTE[0], alpha=0.9))

# Significance annotation
from scipy import stats
t_stat, p_val = stats.ttest_rel(after, before)
sig_text = f'p = {p_val:.4f}' if p_val >= 0.001 else 'p < 0.001'
ax.text(0.5, max(max(before), max(after)) + 4, sig_text,
        ha='center', fontsize=9, fontstyle='italic', color=COLORS['text'])

ax.set_xticks([0, 1])
ax.set_xticklabels(labels, fontsize=12, fontweight='bold')
ax.set_ylabel('Score', fontsize=11)
ax.set_xlim(-0.4, 1.6)   # 右侧多留 0.2 给 Δ 标签
ax.legend(loc='lower right', fontsize=8, frameon=False, edgecolor=COLORS['grid'])
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.grid(axis='y', alpha=0.1, linestyle='--')
fig.tight_layout()
save_fig(fig, 'figures/fig_paired_dot.pdf')
```

**⚠ 易踩的坑（Paired Dot Plot 专用）：**
```python
# 1. 显著性标注不要与数据点重叠：放在 y 位置 = max(data) + offset
# 2. Δ 数值标签放在 After 列右侧空白区（锚在均值菱形右侧，xlim 右端留到 1.6），不要写在两列之间——
#    那里全是个体连线，标签必被穿过；连接两均值的偏移箭头用深色粗线、叠在个体线上方即可
# 3. 个体变化线用低 alpha（0.3），不要遮挡均值标记
# 4. p 值标注放在数据上方（fontsize=8），不要太大
```

---

## 23. Ridgeline Plot — 山脊图（堆叠分布对比 + 中位刻痕）

**场景**: 紧凑布局里比较多组（5–15 组）分布的**形状**。

⛔⛔ **先想清楚要不要用它**：山脊图只给"形状"，读者读不出四分位、样本量、离群点；
而且各组中位数散落在各自山包里，**组间高低要来回扫视才能比**。
如果你的结论是"哪组高/哪组低、差多少"，用 **#35 横向 Rain Cloud**（中位数落在同一
竖直标尺上，一眼可比）或 #24 分组小提琴。只有当"分布形状本身是结论"
（如"存在双峰 = 两种工作状态"）且组数 ≥8 时，山脊图才是最优选择。

```python
import numpy as np
import matplotlib.pyplot as plt
from scipy.stats import gaussian_kde
from _utils.plot_utils import setup_style, save_fig, PALETTE, _lighten
setup_style()

# 【示例数据】换成你的：groups 为组名，data 为每组一个 1-D 数组（组数 n = len(groups)）
rng = np.random.default_rng(7)
groups = ['北京', '上海', '广州', '深圳', '成都', '杭州']
data = [rng.normal(loc, sc, 200) for loc, sc in [(52, 8), (58, 6), (49, 9), (61, 7), (45, 10), (55, 5)]]
n = len(groups)

# ⛔ 组内按中位数排序：无序排列读者要自己找规律，排序后趋势自然浮现
order = np.argsort([np.median(d) for d in data])
groups = [groups[i] for i in order]
data = [data[i] for i in order]

OVER, H = 0.42, 0.85           # ⛔ 见下面「坑 ③」：OVER 必须 < H 才真重叠
fig, ax = plt.subplots(figsize=(7.2, max(3.2, n * 0.38 + 1.4)))

for i in range(n - 1, -1, -1):                    # 从后往前画
    d = np.asarray(data[i])
    color = PALETTE[i % len(PALETTE)]
    base = i * OVER
    # ⛔ 坑 ⑦：退化组必须单独处理，否则静默丢组（比崩溃更坏，没人会发现）
    #   全等值(方差 0) 时 gaussian_kde 不报错，但返回 ~1e14 的无限窄尖峰，
    #   且 span=0 → linspace 260 个点全相同 → 填充区零宽 → 图上只剩一条发丝。
    #   n<3 时 KDE 也没有统计意义。这两种一律画成"实心竖标"，明确表示"就这一个值"。
    span = float(d.max() - d.min())
    if span <= 0 or len(d) < 3:
        v = float(d[0]) if span <= 0 else float(np.median(d))
        ax.plot([v, v], [base, base + H * 0.55], color=color, lw=2.4,
                solid_capstyle='round', zorder=n - i + .6)
        ax.plot(v, base + H * 0.55, 'o', ms=3.2, color=color, zorder=n - i + .7)
        continue
    # ⛔ 坑 ①：KDE 只在【本组数据实际范围】求值，不要用全局 x_grid
    g = np.linspace(max(0, d.min() - span * 0.06), d.max() + span * 0.06, 260)
    kde = gaussian_kde(d, bw_method=0.32)
    dens = kde(g)
    dens = dens / dens.max() * H
    ax.fill_between(g, base, base + dens, color=_lighten(color, 0.55),
                    alpha=0.92, lw=0, zorder=n - i)
    ax.plot(g, base + dens, color=color, lw=1.15, zorder=n - i + .5,
            solid_capstyle='round')
    # 基线也只画本组范围（画满整幅 → 一条横贯的直线，见坑 ②）
    ax.plot([g[0], g[-1]], [base, base], color=color, lw=0.8, alpha=0.55,
            zorder=n - i + .4)
    # 中位数【短刻痕】，不是贯穿山包的长虚线
    med = np.median(d)
    md = kde(med)[0] / kde(g).max() * H
    ax.plot([med, med], [base, base + md * 0.72], color=color, lw=1.5,
            zorder=n - i + .6)

# ⛔ 坑 ④：标签必须走 y 轴刻度，不能用浮动 text
ax.set_yticks([i * OVER for i in range(n)])
ax.set_yticklabels(groups)
ax.tick_params(axis='y', length=0)

# ⛔ 坑 ⑤：只标首尾两个中位数；n 个浮动数字会挤在山峰之间分不清归属
for i in (0, n - 1):
    ax.annotate(f'{np.median(data[i]):.0f}',
                xy=(np.median(data[i]), i * OVER + 0.30),
                ha='center', va='bottom', fontsize=7.5, zorder=99)

ax.set_xlim(0, max(d.max() for d in data) * 1.03)   # ⛔ 非负量从 0 起
ax.set_ylim(-0.30, (n - 1) * OVER + H + 0.18)
ax.set_xlabel('指标名（单位）')
for s in ('left', 'top', 'right'):
    ax.spines[s].set_visible(False)
fig.tight_layout()
save_fig(fig, 'figures/fig_ridgeline.pdf')
```

**⚠ 易踩的坑（都是实测翻车过的，2026-08 某毕设图逐条中招）：**

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| ① | x 轴伸到**负数**（吞吐量/耗时等非负量） | 用全局 `x_grid` 求 KDE，高斯核尾巴越过数据下界 | 每组各自 `linspace(max(0, min-span*0.06), max+span*0.06)` |
| ② | 右侧一条**横贯整幅的水平直线** | 基线画满 `x_grid`，而那段密度≈0 | 基线也只画 `[g[0], g[-1]]` |
| ③ | 山包**几乎不重叠**、白占竖向空间 | `OVER=0.6` 配 `H=0.8` → 只叠 25%，失去山脊图省地方的意义 | `OVER=0.42` 配 `H=0.85`（叠约 50%）；**恒须 `OVER < H`** |
| ④ | **标签与山包错位**（最刺眼） | 标签放 `base+0.15`、峰在 `base+dens`，重叠一大就对不上 | 走 `set_yticks/set_yticklabels` |
| ⑤ | n 个数值挤在山峰间，分不清归属 | 每组都 `ax.text` 标中位数 | 只标首尾；其余靠刻痕位置读 |
| ⑥ | 无序堆叠，看不出规律 | 按原始顺序画 | 按中位数 `argsort` 排序 |
| ⑦ | 某组在图上**只剩一条发丝**（静默丢组） | 该组全等值（方差 0）或 n<3：`gaussian_kde` **不报错**但返回 ~1e14 的无限窄尖峰，`span=0` 使 260 个网格点全相同 → 填充区零宽 | `if span <= 0 or len(d) < 3:` 画成实心竖标 + 端点圆点，明确表示"就这一个值" |

⛔ **别照抄旧版本的"坑"清单**（本条 2026-08 前的版本里写着"y 间距 ≥ 2.5"，
而同一份代码用的是 `overlap=0.6` —— 自相矛盾；还提了代码里根本不存在的
Shapiro-Wilk 标注）。以上表格是按真实翻车逐条核对过的。

---

## 24. Grouped Violin Plot (Multi-Group Distribution Comparison + Median + Quartile Lines)

**Use case**: Compare distribution shapes across 2-4 groups for multiple categories. More compact than Rain Cloud when you have many categories. Shows full distribution shape unlike box plots.

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten
setup_style()

np.random.seed(42)
categories = ['Dataset A', 'Dataset B', 'Dataset C', 'Dataset D']
group_names = ['Ours', 'Baseline-1', 'Baseline-2']
n_groups = len(group_names)

# Generate sample data (replace with real results)
all_data = {}
for g, gname in enumerate(group_names):
    all_data[gname] = []
    for c in range(len(categories)):
        center = 80 + g * (-3) + c * 2 + np.random.randn()
        d = np.random.normal(center, 3 + g, 50)
        all_data[gname].append(d)

fig, ax = plt.subplots(figsize=(9, 5))
width = 0.25
positions_base = np.arange(len(categories))

for g, gname in enumerate(group_names):
    positions = positions_base + (g - n_groups / 2 + 0.5) * width
    color = PALETTE[g % len(PALETTE)]
    light = _lighten(color, 0.4)

    parts = ax.violinplot(all_data[gname], positions=positions,
                          widths=width * 0.85, showmeans=False,
                          showmedians=False, showextrema=False)

    for pc in parts['bodies']:
        pc.set_facecolor(light)
        pc.set_edgecolor(color)
        pc.set_linewidth(1.2)
        pc.set_alpha(0.8)

    # Add median + quartile lines manually
    for i, d in enumerate(all_data[gname]):
        q1, med, q3 = np.percentile(d, [25, 50, 75])
        pos = positions[i]
        # Median dot
        ax.scatter(pos, med, color=color, s=30, zorder=5,
                   edgecolors='white', linewidths=0.8)
        # Quartile whisker
        ax.vlines(pos, q1, q3, color=color, linewidth=2.5, zorder=4)

    # Invisible scatter for legend
    ax.scatter([], [], color=color, s=60, label=gname, edgecolors='white')

ax.set_xticks(positions_base)
ax.set_xticklabels(categories, fontsize=10)
ax.set_ylabel('Score', fontsize=11)
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.grid(axis='y', alpha=0.1, linestyle='--')
fig.tight_layout()
save_fig(fig, 'figures/fig_grouped_violin.pdf')
```


---

## 25. Performance Profile (Dolan-Moré) — 性能剖面图（多算法跨问题对比标准画法）

**场景**: 优化 / OR / AI 算法对比。横轴 τ 表示"相对最优解的倍数"，纵轴 ρ(τ) 表示"在 τ 倍最优内解出问题的比例"。曲线越靠左上越好。Dolan & Moré (2002) 的事实标准画法。

⛔ **不要画成普通 ECDF**：必须是阶梯函数（step），横轴对数刻度，左端 ρ(1) = "求解器找到最优解的问题比例"。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟数据：5 个算法在 30 个问题上的求解时间 ===
n_problems = 30
algos = ['本文方法', 'Baseline A', 'Baseline B', 'Baseline C', 'Heuristic']
# 每行一个问题，每列一个算法的求解时间
times = np.abs(np.random.lognormal(0, 0.6, (n_problems, len(algos))))
times[:, 0] *= 0.7   # 本文方法更快
times[10:15, 2] = np.inf  # Baseline B 有 5 个失败
times[5:8, 3] = np.inf    # Baseline C 失败 3 个

# === 计算 performance ratio ===
best = np.nanmin(np.where(np.isinf(times), np.nan, times), axis=1, keepdims=True)
rp = times / best  # 每问题每算法的相对比率
rp[np.isinf(times)] = np.inf

# === 计算累计分布 ρ_s(τ) = #{p : rp(p,s) ≤ τ} / n_problems ===
tau_grid = np.logspace(0, 1.0, 200)  # τ ∈ [1, 10]
rho = np.zeros((len(tau_grid), len(algos)))
for s in range(len(algos)):
    for i, tau in enumerate(tau_grid):
        rho[i, s] = np.mean(rp[:, s] <= tau)

fig, ax = plt.subplots(figsize=(7, 4.5))

markers = ['o', 's', '^', 'D', 'v']
for s, name in enumerate(algos):
    is_self = (s == 0)
    lw = 2.4 if is_self else 1.4
    alpha = 1.0 if is_self else 0.78
    # ★ 阶梯函数 — drawstyle='steps-post' 是 Dolan-Moré 标准
    ax.step(tau_grid, rho[:, s], where='post',
            color=PALETTE[s % len(PALETTE)],
            linewidth=lw, alpha=alpha,
            marker=markers[s % len(markers)], markersize=5,
            markevery=20, markeredgecolor='white', markeredgewidth=0.6,
            # ★ τ=1 处的左端值（"找到最优的比例" ρ_s(1)）写进图例名
            # ⛔ 不要在 τ=1.02 处逐条写数字：那正是各阶梯曲线起点的水平段，数字会被自己的曲线穿过
            label=name + (' ★' if is_self else '') + f'  (ρ(1)={rho[0, s]:.2f})')

# ★ "完美求解器"参考线（理论上限 ρ=1），说明进图例
# ⛔ 不要在 ρ=1.01 处写字：ylim 只到 1.05，字号稍大就挤出轴、被拉回压在参考线和曲线上
ax.axhline(1.0, color=COLORS['ref_line'], linestyle=':', linewidth=0.8, alpha=0.5,
           label='Ideal solver (ρ=1)')

# ★ 灰色背景区暗示"τ=1 = 全部找到最优"是稀有的
ax.axvspan(1.0, 1.05, alpha=0.08, color=COLORS['highlight'], zorder=0)

ax.set_xscale('log')
ax.set_xlim(1.0, tau_grid[-1])
ax.set_ylim(0, 1.05)
ax.set_xlabel(r'性能比率 $\tau$ (相对最优解的倍数, log scale)', fontsize=10)
ax.set_ylabel(r'$\rho_s(\tau)$  (在 $\tau$ 倍内解出的问题比例)', fontsize=10)
ax.legend(loc='lower right', frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8)
ax.grid(which='both', alpha=0.12, linestyle='--', color=COLORS['grid'])
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
# save_fig 先处理中文公式混排，再按画布类型布局。
save_fig(fig, 'figures/fig_perf_profile.pdf')
```

**★ 解读要点：**
- **左端 ρ(1)** = 该算法找到全局最优的问题比例 → "鲁棒性"
- **右端 ρ(∞)** = 该算法成功求解的问题比例（不含 inf）→ "稳定性"
- **曲线越靠左上越好**（同样 τ 解出更多问题）
- **两条曲线相交**：交点处说明"宽松的 τ 下 A 更好，严格的 τ 下 B 更好"

**★ 易错点：**
- ⛔ 不要用 `plt.plot` 画平滑线 — 必须 `step(where='post')`，否则会误导读者认为"任意 τ 都有数据"
- ⛔ 不要省略对数横轴 — τ 跨越多个数量级时线性轴会挤成一团
- ⛔ inf 时间必须当成"问题未解出"处理（不参与 best 计算），否则会扭曲曲线

---

## 26. ICE + PDP — 可解释机器学习（多条 ICE 细线 + 粗 PDP 均值线 + 边际分布）

**场景**: 黑箱模型可解释性分析。**ICE (Individual Conditional Expectation)** 显示每个样本随特征变化的预测路径，**PDP (Partial Dependence Plot)** 是 ICE 的均值。配合底部特征分布直方图，告诉读者"PDP 在哪个 x 范围有数据支撑"。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟 ICE 曲线（200 个样本，特征 x 从 0 到 10）===
n_samples = 200
x_grid = np.linspace(0, 10, 80)
# 每个样本的随机基线 + 非线性形状
baselines = np.random.normal(0.5, 0.15, n_samples)
shape_strength = np.random.normal(1.0, 0.25, n_samples)
ice_curves = np.array([
    baselines[i] + shape_strength[i] * (0.45 / (1 + np.exp(-1.2*(x_grid - 4))) + 0.08 * np.sin(x_grid * 0.6))
    + np.random.normal(0, 0.02, len(x_grid))
    for i in range(n_samples)
])
pdp = ice_curves.mean(axis=0)
pdp_ci_lo = np.percentile(ice_curves, 5, axis=0)
pdp_ci_hi = np.percentile(ice_curves, 95, axis=0)

# 样本特征分布（边际）
x_samples = np.random.beta(2.5, 2.0, n_samples * 3) * 10  # 中心偏左的分布

# === 双面板：上 ICE+PDP，下 边际分布 ===
fig = plt.figure(figsize=(7, 5.2))
gs = GridSpec(2, 1, height_ratios=[4, 1], hspace=0.04)
ax = fig.add_subplot(gs[0])
ax_marg = fig.add_subplot(gs[1], sharex=ax)

# ★ ICE 细线（每条 alpha 极低，重叠出"密度感"）
for i in range(n_samples):
    ax.plot(x_grid, ice_curves[i], color=PALETTE[0], linewidth=0.5, alpha=0.06, zorder=1)

# ★ PDP 95% CI 带（外层浅、内层稍深）
ax.fill_between(x_grid, pdp_ci_lo, pdp_ci_hi, color=_lighten(PALETTE[0], 0.55),
                alpha=0.45, linewidth=0, zorder=2, label='90% 区间')

# ★ PDP 中位数线 — 主信号
ax.plot(x_grid, pdp, color=PALETTE[0], linewidth=2.6, zorder=3, label='PDP (均值)')
# 加白色描边让曲线在 ICE 海里更突出
ax.plot(x_grid, pdp, color='white', linewidth=4.5, zorder=2.5, alpha=0.6)
ax.plot(x_grid, pdp, color=PALETTE[0], linewidth=2.6, zorder=3)

# ★ 拐点（斜率绝对值最大处）：圆点画在曲线上，说明写进图例
# ⛔ 不要在拐点旁写字：S 形 PDP 过了拐点还在上升，右上方正是曲线经过处，四周又是 ICE 细线
turn_idx = np.argmax(np.abs(np.gradient(pdp)))
ax.scatter([x_grid[turn_idx]], [pdp[turn_idx]], s=80, color=COLORS['highlight'],
           edgecolor='white', linewidth=1.5, zorder=5, marker='o',
           label=f'拐点 (x={x_grid[turn_idx]:.1f})')

ax.set_ylabel('预测值 (P(y=1))', fontsize=10)
ax.legend(loc='lower right', frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.tick_params(axis='x', labelbottom=False)
ax.grid(axis='y', alpha=0.1, linestyle='--', color=COLORS['grid'])

# ★ 底部 rug + 直方图：告诉读者 PDP 在哪些 x 上有数据
ax_marg.hist(x_samples, bins=40, color=_lighten(PALETTE[0], 0.4), alpha=0.85,
             edgecolor=PALETTE[0], linewidth=0.4)
ax_marg.set_xlabel('特征 x', fontsize=10)
ax_marg.set_ylabel('样本密度', fontsize=8)
ax_marg.spines['top'].set_visible(False)
ax_marg.spines['right'].set_visible(False)
ax_marg.tick_params(axis='y', labelsize=7)

save_fig(fig, 'figures/fig_ice_pdp.pdf')
```

**★ 设计要点：**
- **ICE alpha=0.06**：单条几乎看不见，重叠后形成"密度感"，凸显异质性
- **PDP 白色描边 + 主色双层叠加**：在 ICE 海里凸显主信号
- **底部边际分布**：让读者知道"PDP 在 x=8 之后的下降是基于多少数据"

---

## 27. Fan Chart — 预测扇形图（多层 CI 带 + 历史/预测分隔 + 中位数线）

**场景**: 经济预测、能源需求、流行病传播、气候情景。央行（英格兰银行）首创的可视化标准。多层颜色带 = 50% / 80% / 95% 中心预测区间（分别由 25–75、10–90、2.5–97.5 分位点围成），历史区实线，预测区虚线/中心。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟时序：历史 24 个月 + 预测 12 个月 ===
n_hist = 24; n_pred = 12
t = np.arange(n_hist + n_pred)
hist = 100 + np.cumsum(np.random.normal(0, 1.5, n_hist))
# 预测：均值随机游走，方差随时间扩散
pred_mean = hist[-1] + np.cumsum(np.random.normal(0.3, 0.5, n_pred))
pred_std = np.sqrt(np.arange(1, n_pred + 1)) * 1.6   # 不确定性随时间增长

# 预测分位数（正态预测分布）：键名 = 实际分位点。95% 中心区间是 2.5%–97.5% 分位（±1.96σ），
# 不是 5%–95%（那是 90% 区间，±1.645σ）。有预测样本（集成/自助/MCMC）时直接用 np.percentile 取同样的分位点。
from statistics import NormalDist
_z = NormalDist().inv_cdf
quantiles = {
    'p025': pred_mean + _z(0.025) * pred_std, 'p975': pred_mean + _z(0.975) * pred_std,   # 95% 区间
    'p10': pred_mean + _z(0.10) * pred_std, 'p90': pred_mean + _z(0.90) * pred_std,       # 80% 区间
    'p25': pred_mean + _z(0.25) * pred_std, 'p75': pred_mean + _z(0.75) * pred_std,       # 50% 区间
}

fig, ax = plt.subplots(figsize=(8, 4.5))

# === 历史段：实线 ===
ax.plot(t[:n_hist], hist, color=COLORS['text'], linewidth=1.8, zorder=4, label='历史值')
ax.scatter(t[n_hist-1], hist[-1], s=50, color=COLORS['text'], zorder=5,
           edgecolor='white', linewidth=1)

# === 预测段：多层 CI 带（外到内 alpha 递增）===
t_pred = t[n_hist-1:]
# 拼接：起点用历史最后值，让带子接续
pred_full = np.concatenate(([hist[-1]], pred_mean))
quant_full = {k: np.concatenate(([hist[-1]], v)) for k, v in quantiles.items()}

# 2.5%-97.5%（95% 区间，外层，最浅）
ax.fill_between(t_pred, quant_full['p025'], quant_full['p975'],
                color=_lighten(PALETTE[0], 0.65), alpha=0.55, linewidth=0,
                label='95% 区间', zorder=1)
# 10%-90%（80% 区间）
ax.fill_between(t_pred, quant_full['p10'], quant_full['p90'],
                color=_lighten(PALETTE[0], 0.4), alpha=0.7, linewidth=0,
                label='80% 区间', zorder=2)
# 25%-75%（50% 区间，内层，最深）
ax.fill_between(t_pred, quant_full['p25'], quant_full['p75'],
                color=_lighten(PALETTE[0], 0.2), alpha=0.8, linewidth=0,
                label='50% 区间', zorder=3)
# 中位数预测线（虚线区别历史）
ax.plot(t_pred, pred_full, color=PALETTE[0], linewidth=1.8, linestyle='--', zorder=4,
        label='中位数预测')

# === 历史/预测分隔线 ===
ax.axvline(n_hist - 1, color=COLORS['ref_line'], linestyle=':', linewidth=1.1, alpha=0.6)
ax.text(n_hist - 1.4, hist.max() * 1.02,                  # 放分隔线左侧：居中放会被分隔线穿过
        '预测起点', fontsize=8, ha='right', va='bottom',
        color=COLORS['ref_line'], style='italic',
        bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                  edgecolor=COLORS['grid'], alpha=0.9, linewidth=0.4))

# === 终点不确定性范围标注 ===
y_min = quant_full['p025'][-1]; y_max = quant_full['p975'][-1]
ax.annotate('', xy=(t[-1] + 0.2, y_min), xytext=(t[-1] + 0.2, y_max),
            arrowprops=dict(arrowstyle='<->', color=COLORS['highlight'], lw=1.2))
ax.text(t[-1] + 0.8, (y_min + y_max) / 2,
        f'95% 跨度\n{y_max - y_min:.1f}', fontsize=8, va='center',
        color=COLORS['highlight'], fontweight='bold',
        bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                  edgecolor=COLORS['highlight'], alpha=0.9, linewidth=0.5))

ax.set_xlabel('时间（月）', fontsize=10)
ax.set_ylabel('指标值', fontsize=10)
ax.legend(loc='upper left', frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=8, ncol=2)
ax.grid(axis='y', alpha=0.12, linestyle='--', color=COLORS['grid'])
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.set_xlim(0, t[-1] + 6)   # 右侧给"95% 跨度"标注留位（+3 放不下，会被拉回压到箭头和预测线）
fig.tight_layout()
save_fig(fig, 'figures/fig_fan_chart.pdf')
```

**★ 设计要点：**
- **多层 CI 用 `_lighten(PALETTE[0], k)` 渐变** 而非透明度叠加（避免颜色脏）
- **历史 实线 + 预测 虚线**：让读者一眼区分"已知"和"推断"
- **分隔线 + 文字标签**：明确"哪里开始是预测"

---

## 28. Calendar Heatmap — 日历热图（一年 7×53 网格 + 月份分隔 + 顶部色条）

**场景**: 时序观察（每日数据：交易量、能耗、降雨、用户活跃）。GitHub 贡献图风格。一眼看出周期性 / 节假日 / 异常日。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.colors import LinearSegmentedColormap
from datetime import date, timedelta
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟一年的日数据（周末偏低，月底偏高，几个事件峰值）===
start = date(2024, 1, 1)
n_days = 366
daily = np.random.gamma(2.0, 1.2, n_days)  # 基线
for i in range(n_days):
    d = start + timedelta(days=i)
    if d.weekday() >= 5: daily[i] *= 0.55  # 周末
    if d.day >= 28: daily[i] *= 1.3  # 月底
# 几个事件峰值
for ev in [40, 95, 180, 290]:
    daily[ev:ev+3] *= 2.5

# === 转 7×53 矩阵：行=周中第几天（周一-周日），列=年中第几周 ===
grid = np.full((7, 54), np.nan)
month_starts = []  # 记录每月第一天位置（用于画分隔线）
for i in range(n_days):
    d = start + timedelta(days=i)
    week = int(d.strftime('%W'))  # ISO 周
    weekday = d.weekday()  # 0=Mon
    grid[weekday, week] = daily[i]
    if d.day == 1:
        month_starts.append((d.month, week, weekday))

# === 主色调渐变 colormap（用 PALETTE[0] 的浅→深）===
base = PALETTE[0]
cmap_calendar = LinearSegmentedColormap.from_list(
    'cal', [_lighten(base, 0.92), _lighten(base, 0.5), base, _lighten(base, -0.15) if False else base],
    N=128
)

fig, ax = plt.subplots(figsize=(11, 2.6))
im = ax.imshow(grid, aspect='equal', cmap=cmap_calendar, vmin=0,
               vmax=np.nanpercentile(grid, 98))

# === 月份分隔线 + 月名：月名做成顶部 x 轴刻度标签 ===
# ⛔ 不要 ax.text(wk, -1.0, 月名)：轴外文字保存时会被拉回轴内、落进"周一"那一行，被当成行标签判越界
month_names = ['1月', '2月', '3月', '4月', '5月', '6月',
               '7月', '8月', '9月', '10月', '11月', '12月']
for m, wk, _ in month_starts:
    ax.axvline(wk - 0.5, color=COLORS['grid'], linewidth=0.8, alpha=0.5)
ax.xaxis.tick_top()
ax.set_xticks([wk + 0.5 for _, wk, _ in month_starts])
ax.set_xticklabels([month_names[m - 1] for m, _, _ in month_starts], fontsize=8, ha='left',
                   color=COLORS['text'])

# === Y 轴：仅显示 周一 / 周三 / 周五 / 周日 ===
ax.set_yticks([0, 2, 4, 6])
ax.set_yticklabels(['周一', '周三', '周五', '周日'], fontsize=8)
ax.tick_params(axis='both', length=0)
for spine in ax.spines.values(): spine.set_visible(False)

# === 底部 colorbar（横向；orientation='horizontal' 默认放在轴下方，月名在顶部，互不干扰）===
cbar = fig.colorbar(im, ax=ax, orientation='horizontal', shrink=0.35,
                    pad=0.25, aspect=30)
cbar.set_label('日均值', fontsize=8)
cbar.ax.tick_params(labelsize=7, length=0)
cbar.outline.set_linewidth(0)

# === 异常日（top 1%）标注 ===
threshold = np.nanpercentile(daily, 99)
outliers_idx = np.where(daily > threshold)[0]
for idx in outliers_idx[:5]:  # 最多标 5 个
    d = start + timedelta(days=int(idx))
    wk = int(d.strftime('%W')); wd = d.weekday()
    ax.add_patch(Rectangle((wk - 0.45, wd - 0.45), 0.9, 0.9,
                            fill=False, edgecolor=COLORS['highlight'],
                            linewidth=1.3, zorder=5))

fig.tight_layout()
save_fig(fig, 'figures/fig_calendar_heatmap.pdf')
```

**★ 设计要点：**
- **方形 cell**（`aspect='equal'`）— GitHub 风格视觉一致性
- **月名只标月初**，不要每周一标 — 避免拥挤
- **异常日用 PALETTE 高亮色描边**，不抢色阶主轴

---

## 29. Hovmöller — 时空双轴图（时间纵 + 空间横 + 偏离均值色阶 + 事件标注）

**场景**: 气候 / 海洋 / 水文（厄尔尼诺、海温、降水带迁移）。两个连续轴上的二维量纲。X 轴=空间（如经度、纬度），Y 轴=时间（自上而下递增）。

⛔ **不要画反 Y 轴方向**：Hovmöller 约定时间从上往下（即 `ax.invert_yaxis()` 或直接 `extent` 反过来）。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟数据：60 个月 × 40 个经度 ===
n_time = 60; n_space = 40
months = np.arange(n_time)
lons = np.linspace(120, 280, n_space)  # 太平洋经度
# 季节波动 + 空间波形 + ENSO 信号 + 噪声
seasonal = 0.6 * np.sin(2 * np.pi * months[:, None] / 12)
spatial = 0.3 * np.cos(2 * np.pi * (lons - 180) / 80)[None, :]
enso = np.zeros((n_time, n_space))
# 模拟两个事件
enso[15:25, 10:30] += 1.8 * np.exp(-((np.arange(10)[:, None] - 5)**2 + (np.arange(20)[None, :] - 10)**2) / 30)
enso[40:48, 20:35] -= 1.3 * np.exp(-((np.arange(8)[:, None] - 4)**2 + (np.arange(15)[None, :] - 7)**2) / 25)
data = seasonal + spatial + enso + np.random.normal(0, 0.18, (n_time, n_space))

fig, ax = plt.subplots(figsize=(7, 5))

# ★ 双向色阶（偏离零）— 用 coolwarm 但反转让暖色=正
v = np.nanmax(np.abs(data))
im = ax.imshow(data, aspect='auto', cmap='RdBu_r', vmin=-v, vmax=v,
               extent=[lons[0], lons[-1], months[-1], months[0]],
               interpolation='bilinear')

# ★ 零线等高线（可选，帮助读者定位"基线")
cs = ax.contour(lons, months, data, levels=[0], colors=[COLORS['ref_line']],
                linewidths=0.6, alpha=0.5, linestyles='--')

# ★ 事件标注：用半透明矩形圈出
from matplotlib.patches import Rectangle
ax.add_patch(Rectangle((lons[10], 15), lons[30] - lons[10], 10,
                        fill=False, edgecolor=COLORS['highlight'],
                        linewidth=1.4, linestyle='-', zorder=5))
ax.text(lons[20], 12, 'El Niño 期', fontsize=8, ha='center',
        color=COLORS['highlight'], fontweight='bold',
        bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                  edgecolor=COLORS['highlight'], alpha=0.9, linewidth=0.6))

ax.add_patch(Rectangle((lons[20], 40), lons[35] - lons[20], 8,
                        fill=False, edgecolor=PALETTE[0],
                        linewidth=1.4, linestyle='-', zorder=5))
ax.text(lons[27], 53, 'La Niña 期', fontsize=8, ha='center',
        color=PALETTE[0], fontweight='bold',
        bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                  edgecolor=PALETTE[0], alpha=0.9, linewidth=0.6))

ax.set_xlabel('经度 (°E)', fontsize=10)
ax.set_ylabel('时间（月）', fontsize=10)
ax.tick_params(labelsize=9)

# ★ 右侧 colorbar
cbar = fig.colorbar(im, ax=ax, shrink=0.7, pad=0.04, aspect=20)
cbar.set_label('SST 距平 (°C)', fontsize=9)
cbar.ax.tick_params(labelsize=8)
cbar.outline.set_linewidth(0.4)
cbar.outline.set_edgecolor(COLORS['grid'])

# 顶部加经度参考标记
ax.axvline(180, color=COLORS['ref_line'], linewidth=0.5, alpha=0.4, linestyle=':')
# 竖线标签贴在线右侧（ha='left' + 右移 3pt）；⛔ 不要 ha='center' 写在线上，竖线会从字中间穿过
ax.annotate('日期变更线', xy=(180, -1.5), xytext=(3, 0), textcoords='offset points',
            fontsize=7, ha='left', color=COLORS['ref_line'], style='italic')

fig.tight_layout()
save_fig(fig, 'figures/fig_hovmoller.pdf')
```

**★ 设计要点：**
- **双向 cmap（RdBu_r / coolwarm）+ `vmin=-v, vmax=v`** 让零自动落在中性色
- **时间轴 extent 反向**：让最新数据在底部（约定）
- **事件用矩形框**：不要直接在数据上叠加标签，会遮挡

---


## 30. Pair Plot / Scatter Matrix — 配对图（对角线 KDE + 上三角相关系数 + 下三角散点拟合）

**场景**: 多变量数据探索（统计、社科、生信）。N×N 网格，对角线显示边际分布，下三角散点+回归线，上三角相关系数（按强度上色）。

```python
import numpy as np
import matplotlib.pyplot as plt
from scipy.stats import gaussian_kde, pearsonr
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟 4 个变量（含正/负/弱相关）===
n = 250
v1 = np.random.normal(0, 1, n)
v2 = 0.75 * v1 + np.random.normal(0, 0.55, n)        # 强正相关
v3 = -0.55 * v1 + 0.3 * v2 + np.random.normal(0, 0.7, n)  # 中等负相关
v4 = np.random.normal(0, 1, n)                        # 弱相关
data = np.column_stack([v1, v2, v3, v4])
names = ['X1', 'X2', 'X3', 'X4']
N = len(names)

fig, axes = plt.subplots(N, N, figsize=(8.5, 8.5))

for i in range(N):
    for j in range(N):
        ax = axes[i, j]
        if i == j:
            # ★ 对角线：直方图 + KDE
            ax.hist(data[:, i], bins=22, color=_lighten(PALETTE[i % len(PALETTE)], 0.55),
                    edgecolor=PALETTE[i % len(PALETTE)], linewidth=0.5, alpha=0.85)
            ax2 = ax.twinx()
            xg = np.linspace(data[:, i].min(), data[:, i].max(), 200)
            ax2.plot(xg, gaussian_kde(data[:, i])(xg),
                     color=PALETTE[i % len(PALETTE)], linewidth=1.5)
            ax2.set_yticks([])
            ax2.spines['top'].set_visible(False)
            ax2.spines['right'].set_visible(False)
            ax2.spines['left'].set_visible(False)
            ax.text(0.05, 0.92, names[i], transform=ax.transAxes,
                    fontsize=11, fontweight='bold', color=PALETTE[i % len(PALETTE)],
                    va='top', ha='left')
        elif i > j:
            # ★ 下三角：散点 + 拟合线
            ax.scatter(data[:, j], data[:, i], s=10, alpha=0.35,
                       color=PALETTE[0], edgecolor='white', linewidth=0.2)
            # 简易线性拟合
            slope, intercept = np.polyfit(data[:, j], data[:, i], 1)
            xfit = np.linspace(data[:, j].min(), data[:, j].max(), 60)
            yfit = slope * xfit + intercept
            ax.plot(xfit, yfit, color=COLORS['highlight'], linewidth=1.4,
                    alpha=0.85, zorder=5)
        else:
            # ★ 上三角：相关系数（按强度上色 + 字号映射强度）
            r, p = pearsonr(data[:, j], data[:, i])
            # 强度映射到背景颜色
            if r > 0:
                bg = _lighten(PALETTE[0], 1 - abs(r) * 0.7)
            else:
                bg = _lighten(COLORS['down'], 1 - abs(r) * 0.7)
            ax.set_facecolor(bg)
            sig = '***' if p < 0.001 else ('**' if p < 0.01 else ('*' if p < 0.05 else ''))
            fs = 10 + abs(r) * 12  # 字号随 |r| 增大
            ax.text(0.5, 0.55, f'{r:+.2f}', transform=ax.transAxes,
                    fontsize=fs, fontweight='bold',
                    color=COLORS['text'], ha='center', va='center')
            if sig:
                ax.text(0.5, 0.18, sig, transform=ax.transAxes,
                        fontsize=11, color=COLORS['text'], ha='center')

        # 仅在最下/最左行留刻度
        if i < N - 1:
            ax.tick_params(axis='x', labelbottom=False)
        else:
            ax.tick_params(labelsize=7)
        if j > 0:
            ax.tick_params(axis='y', labelleft=False)
        else:
            ax.tick_params(labelsize=7)
        if i != j:
            ax.spines['top'].set_visible(False)
            ax.spines['right'].set_visible(False)
            ax.grid(alpha=0.08, linestyle='--', color=COLORS['grid'])

fig.tight_layout(pad=0.4)
save_fig(fig, 'figures/fig_pair_plot.pdf')
```

**★ 设计要点：**
- **对角线 KDE 用 twinx** 叠加，避免抢直方图高度
- **上三角相关系数字号映射 |r|**：强相关一眼可见
- **背景色饱和度映射 |r|**：从浅到深直观展示
- **下三角 alpha=0.35** 让密集区显得"实"，稀疏区显得"虚"

---

## 31. Triptych — 三联图（input / 中间表示 / output 横向对比 + 流向箭头）

**场景**: CV / NLP / AI 定性结果展示。三个等宽子图横向并列，子图间用箭头暗示数据流，共享色标（如适用）。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.patches import FancyArrowPatch
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟数据：输入图 / 注意力图 / 输出图 ===
H, W = 80, 80
y, x = np.mgrid[0:H, 0:W]
input_img = np.exp(-((x - 28)**2 + (y - 32)**2) / 250) + \
            0.6 * np.exp(-((x - 52)**2 + (y - 48)**2) / 200) + \
            np.random.normal(0, 0.04, (H, W))
attention = np.exp(-((x - 40)**2 + (y - 40)**2) / 500) * (input_img > 0.2)
output_img = input_img * attention * 1.6

# === 1 行 3 列 + 上方薄色条 ===
fig = plt.figure(figsize=(6.1, 3.2))
gs = GridSpec(2, 3, height_ratios=[0.32, 6], hspace=0.4, wspace=0.20)

titles = ['(a) 输入', '(b) 注意力图', '(c) 重构输出']
images = [input_img, attention, output_img]
v = max(np.max(im) for im in images)

axes_img = []
for col in range(3):
    ax = fig.add_subplot(gs[1, col])
    im = ax.imshow(images[col], cmap='viridis', vmin=0, vmax=v,
                   interpolation='bilinear')
    ax.set_title(titles[col], fontsize=11, fontweight='bold',
                 color=COLORS['text'], pad=8)
    ax.axis('off')
    axes_img.append((ax, im))

# === 顶部共享色条 ===
cbar_ax = fig.add_subplot(gs[0, :])
cbar = fig.colorbar(axes_img[0][1], cax=cbar_ax, orientation='horizontal')
cbar.set_label('激活值', fontsize=10)
cbar.ax.xaxis.set_ticks_position('top')
cbar.ax.xaxis.set_label_position('top')
cbar.ax.tick_params(labelsize=10, length=2)
cbar.outline.set_linewidth(0.4)
cbar.outline.set_edgecolor(COLORS['grid'])

# === 子图间流向箭头（用 figure-level transform）===
def add_arrow(fig, axL, axR, label=None):
    bbL = axL.get_position(); bbR = axR.get_position()
    y_mid = (bbL.y0 + bbL.y1) / 2
    arrow = FancyArrowPatch((bbL.x1 + 0.005, y_mid), (bbR.x0 - 0.005, y_mid),
                             transform=fig.transFigure,
                             arrowstyle='->', mutation_scale=14,
                             color=COLORS['highlight'], linewidth=1.5,
                             clip_on=False)
    fig.patches.append(arrow)
    if label:
        fig.text((bbL.x1 + bbR.x0) / 2, y_mid + 0.04, label,
                 fontsize=8, ha='center', color=COLORS['highlight'],
                 fontweight='bold', style='italic')

add_arrow(fig, axes_img[0][0], axes_img[1][0])
add_arrow(fig, axes_img[1][0], axes_img[2][0])

save_fig(fig, 'figures/fig_triptych.pdf')
```

**★ 设计要点：**
- **GridSpec 控制顶部 colorbar + 三子图**：保证 colorbar 跨越三列
- **`axis('off')` + `set_title()`**：图像类子图统一约定
- **箭头用 `fig.transFigure`** 而非 axes 坐标，跨子图绘制
- **`vmin=0, vmax=v` 跨子图统一**：让 colorbar 对所有子图有意义

---

## 32. Posterior Trace + Density — 贝叶斯 MCMC 双面板（多链 trace + 边际密度 + Rhat 标注）

**场景**: 贝叶斯 MCMC 收敛诊断标配。左侧多链 trace（检查混合 & 平稳）、右侧边际密度（合并多链）。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from scipy.stats import gaussian_kde
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟 4 条 MCMC 链，2 个参数 ===
n_chains = 4; n_iter = 2000
params = ['μ', 'σ']
true_vals = [1.5, 0.7]
# 每条链有点初始偏移然后收敛
chains = np.zeros((2, n_chains, n_iter))
for p in range(2):
    for c in range(n_chains):
        init = true_vals[p] + np.random.normal(0, 0.6) * (1 if c < 2 else 0.4)
        for i in range(n_iter):
            init = init + 0.95 * (true_vals[p] - init) * 0.05 + np.random.normal(0, 0.08)
            chains[p, c, i] = init

# === 2 行 2 列：每行一个参数 ===
fig = plt.figure(figsize=(9, 5))
gs = GridSpec(2, 2, width_ratios=[3, 1.5], hspace=0.35, wspace=0.1)

burnin = 200
for p in range(2):
    # 左：trace plot
    ax_trace = fig.add_subplot(gs[p, 0])
    for c in range(n_chains):
        ax_trace.plot(np.arange(n_iter), chains[p, c],
                      color=PALETTE[c % len(PALETTE)], linewidth=0.5, alpha=0.75,
                      label=f'链 {c+1}' if p == 0 else None)
    # burn-in 说明进图例：trace 线布满全幅，面板内任何位置放文字都会被线穿过
    ax_trace.axvline(burnin, color=COLORS['ref_line'], linestyle=':', linewidth=1, alpha=0.6,
                     label=f'burn-in={burnin}' if p == 0 else None)
    ax_trace.axhline(true_vals[p], color=COLORS['highlight'], linestyle='--', linewidth=1, alpha=0.7)
    ax_trace.set_ylabel(params[p], fontsize=11, fontweight='bold')
    if p == 1:
        ax_trace.set_xlabel('迭代步数', fontsize=10)
    ax_trace.spines['top'].set_visible(False)
    ax_trace.spines['right'].set_visible(False)
    ax_trace.grid(axis='y', alpha=0.1, linestyle='--', color=COLORS['grid'])
    if p == 0:
        ax_trace.legend(loc='upper right', frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=7, ncol=4, columnspacing=1)

    # 右：边际密度（合并所有链，去除 burn-in）
    ax_dens = fig.add_subplot(gs[p, 1], sharey=ax_trace)
    pooled = chains[p, :, burnin:].flatten()
    yg = np.linspace(pooled.min(), pooled.max(), 200)
    density = gaussian_kde(pooled)(yg)
    ax_dens.fill_betweenx(yg, 0, density, color=_lighten(PALETTE[0], 0.4),
                          alpha=0.7, linewidth=0)
    ax_dens.plot(density, yg, color=PALETTE[0], linewidth=1.5)
    # 95% HPDI：包含 95% 后验样本的【最短】区间（2.5/97.5 分位是等尾区间，不是 HPDI）
    sorted_x = np.sort(pooled)
    k95 = int(np.ceil(0.95 * len(sorted_x)))
    j95 = int(np.argmin(sorted_x[k95 - 1:] - sorted_x[:len(sorted_x) - k95 + 1]))
    ci_lo, ci_hi = sorted_x[j95], sorted_x[j95 + k95 - 1]
    ax_dens.axhline(ci_lo, color=COLORS['ref_line'], linestyle=':', linewidth=0.8, alpha=0.6)
    ax_dens.axhline(ci_hi, color=COLORS['ref_line'], linestyle=':', linewidth=0.8, alpha=0.6)
    ax_dens.axhline(pooled.mean(), color=COLORS['highlight'], linestyle='--', linewidth=1.1, alpha=0.8)

    # Gelman-Rubin R̂（去 burn-in 后的各条链）：√(V̂/W)，接近 1 表示链间一致。⛔ 由链算，不能随机数/手填
    post = chains[p, :, burnin:]
    n_keep = post.shape[1]
    W_in = post.var(axis=1, ddof=1).mean()                   # 链内方差均值
    B_between = n_keep * post.mean(axis=1).var(ddof=1)       # 链间方差
    rhat_value = np.sqrt(((n_keep - 1) / n_keep * W_in + B_between / n_keep) / W_in)
    # ⛔ θ̂ / 95% HPDI / R̂ 不画进图：密度面板很窄，面板内处处有密度曲线和 HPDI/均值横线，文字框必压线。
    #    改为打印出来【写进图注】（或正文/表格）；数值与图中的 HPDI/均值横线同源，不要另行手填。
    print(f'[图注] {params[p]}: θ̂ = {pooled.mean():.3f}; 95% HPDI: [{ci_lo:.2f}, {ci_hi:.2f}]; R̂ = {rhat_value:.3f}')

    ax_dens.set_xticks([])
    ax_dens.tick_params(axis='y', labelleft=False)
    for sp in ['top', 'right', 'bottom']: ax_dens.spines[sp].set_visible(False)

save_fig(fig, 'figures/fig_posterior_trace.pdf')
```

**★ 设计要点：**
- **多链不同 PALETTE 色**：直观看出链间混合度（叠在一起 = 收敛）
- **burn-in 虚线**：明确"前 X 步丢弃"
- **HPDI 横向虚线 + 数值写进图注**：θ̂ / HPDI / R̂ 由代码打印，写进图注；窄密度面板里放文字框必压曲线和横线
- **`sharey=ax_trace`** 让 density 与 trace 在同一 y 尺度上

---

## 33. Streamgraph — 流图（居中堆叠基线 + 多类别 + 末端标签）

**场景**: 时序中多类别的相对占比变化（话题趋势、技术栈、人口构成）。居中基线让单类别波动看起来"自然"，比传统堆叠图更动态。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 【示例数据】5 个类别在 50 个时间点的数值（换成真实数据时按原值画） ===
n_t = 50; n_cat = 5
t = np.arange(n_t)
# 每个类别有不同的生命周期形状
shapes = [
    20 + 30 * np.exp(-((t - 20)**2) / 250),                # 凸起在中间
    10 + 15 * (1 / (1 + np.exp(-0.2 * (t - 25)))),         # 后期增长
    25 - 20 * (1 / (1 + np.exp(-0.2 * (t - 15)))) + 5,     # 早期衰退
    18 * np.sin(t * 0.3) ** 2 + 5,                         # 周期波动
    12 + np.random.normal(0, 2, n_t)                        # 平稳基线
]
data = np.array(shapes, dtype=float)
# ⛔ 流带厚度 = 真实数值：不平滑、不 clip（真 0 必须画成 0 厚度，不能抬成 0.5）。
#    流图只适合非负量；有负值（净流出、增减量）换发散柱/折线图，不要裁掉负值硬画。
if np.any(data < 0):
    raise ValueError('流图只能画非负数据：发现负值，请换图型或核对口径')

# === 居中基线：每个时刻总值除以 2，作为偏移 ===
total = data.sum(axis=0)
baseline = -total / 2  # 起点放底，向上堆叠
fig, ax = plt.subplots(figsize=(9, 4.5))

names = ['类别 A', '类别 B', '类别 C', '类别 D', '类别 E']
cumsum = baseline.copy()
for i, (vals, name) in enumerate(zip(data, names)):
    color = PALETTE[i % len(PALETTE)]
    ax.fill_between(t, cumsum, cumsum + vals,
                    color=_lighten(color, 0.25), alpha=0.88,
                    edgecolor=color, linewidth=0.5, label=name)
    # ★ 末端标签：放在每条流带末端的中心
    end_mid = cumsum[-1] + vals[-1] / 2
    ax.text(t[-1] + 0.7, end_mid, name, fontsize=8, va='center',
            color=color, fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.18', facecolor='white',
                      edgecolor=color, alpha=0.9, linewidth=0.5))
    cumsum += vals

# 中心参考线
ax.axhline(0, color=COLORS['ref_line'], linewidth=0.5, alpha=0.4, linestyle='-')

ax.set_xlabel('时间', fontsize=10)
ax.set_yticks([])  # 居中堆叠图通常省略 y 轴刻度（数值由颜色面积表达）
ax.set_xlim(t[0], t[-1] + 7)
for sp in ['top', 'right', 'left']: ax.spines[sp].set_visible(False)
ax.tick_params(axis='y', length=0)
ax.grid(axis='x', alpha=0.08, linestyle='--', color=COLORS['grid'])

# 顶部小注释解释读法
ax.text(0.02, 0.97, '流带厚度 = 该时刻的数值；垂直位置无意义',
        transform=ax.transAxes, fontsize=7, color=COLORS['text'],
        style='italic', va='top',
        bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                  edgecolor=COLORS['grid'], alpha=0.85, linewidth=0.3))

fig.tight_layout()
save_fig(fig, 'figures/fig_streamgraph.pdf')
```

**★ 设计要点：**
- **居中基线 `baseline = -total / 2`** 是 streamgraph 的关键 — 让单类别波动看起来自然
- **⛔ 按原值画，不平滑、不 clip**：平滑会改变每个时刻的厚度（厚度就是数值），`clip(0.5)` 会把真 0 画成非零；
  毛刺是数据本身的波动，要去噪就在数据处理阶段做并在正文说明口径
- **末端标签** 比 legend 更好看 — 让读者眼睛跟着流走到尽头
- **`set_yticks([])`** — y 轴无意义，强制省略避免误导

---

## 34. Bivariate grid / 双变量热图 — 二维联合分布（3×3 配色矩阵 + 主图 + 图例）

**场景**: 双变量空间分布（社会-经济、风险-暴露、降水-气温）。一个图同时表达两个变量的高/中/低组合。配 3×3 颜色矩阵作图例。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.colors import LinearSegmentedColormap
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten

setup_style()
np.random.seed(42)

# === 模拟 2 个变量在 30×30 网格上的取值 ===
N = 30
y, x = np.mgrid[0:N, 0:N]
var_a = np.exp(-((x - 10)**2 + (y - 12)**2) / 100) + 0.3 * np.random.rand(N, N)
var_b = np.exp(-((x - 20)**2 + (y - 22)**2) / 120) + 0.3 * np.random.rand(N, N)
var_a = (var_a - var_a.min()) / (var_a.max() - var_a.min())
var_b = (var_b - var_b.min()) / (var_b.max() - var_b.min())

# === 3×3 双变量配色（X 维度用 PALETTE[0] 渐变，Y 维度用 PALETTE[1] 渐变，组合产生中间色）===
def bivariate_color(a, b):
    """a, b in [0,1] -> RGB. 用两个主色的加权混合。"""
    c1 = np.array([int(PALETTE[0].lstrip('#')[i:i+2], 16)/255 for i in (0,2,4)])  # 蓝
    c2 = np.array([int(PALETTE[1].lstrip('#')[i:i+2], 16)/255 for i in (0,2,4)])  # 橙
    base = np.array([0.97, 0.97, 0.97])  # 浅灰底
    return base * (1 - 0.5*a - 0.5*b) + c1 * 0.5*a + c2 * 0.5*b

# 量化到 3×3 等级
qa = np.clip(np.digitize(var_a, np.quantile(var_a, [0.33, 0.67])), 0, 2)
qb = np.clip(np.digitize(var_b, np.quantile(var_b, [0.33, 0.67])), 0, 2)

# 构造 RGB 图像
rgb = np.zeros((N, N, 3))
for i in range(N):
    for j in range(N):
        rgb[i, j] = bivariate_color(qa[i, j] / 2, qb[i, j] / 2)

# === 主图 + 右下小图例（3×3 矩阵）===
fig = plt.figure(figsize=(7.5, 5))
gs = GridSpec(1, 2, width_ratios=[3, 1], wspace=0.15)
ax_main = fig.add_subplot(gs[0, 0])
ax_main.imshow(rgb, origin='lower', interpolation='nearest')
ax_main.set_xlabel('经度网格', fontsize=10)
ax_main.set_ylabel('纬度网格', fontsize=10)
ax_main.set_title('双变量空间分布', fontsize=11, color=COLORS['text'], pad=6)
ax_main.tick_params(labelsize=8)
for sp in ax_main.spines.values(): sp.set_edgecolor(COLORS['grid']); sp.set_linewidth(0.5)

# === 3×3 图例矩阵 ===
ax_leg = fig.add_subplot(gs[0, 1])
legend_grid = np.zeros((3, 3, 3))
for i in range(3):
    for j in range(3):
        legend_grid[i, j] = bivariate_color(j / 2, i / 2)
ax_leg.imshow(legend_grid, origin='lower', interpolation='nearest')
ax_leg.set_xticks([0, 1, 2]); ax_leg.set_yticks([0, 1, 2])
ax_leg.set_xticklabels(['低', '中', '高'], fontsize=8)
ax_leg.set_yticklabels(['低', '中', '高'], fontsize=8)
ax_leg.set_xlabel('变量 A →', fontsize=9, color=PALETTE[0], fontweight='bold')
ax_leg.set_ylabel('变量 B →', fontsize=9, color=PALETTE[1], fontweight='bold')
ax_leg.set_title('图例', fontsize=9, color=COLORS['text'], pad=4)
for sp in ax_leg.spines.values(): sp.set_edgecolor(COLORS['grid']); sp.set_linewidth(0.5)
ax_leg.tick_params(length=0)

# 在图例每格中标"AaBb"短标识
for i in range(3):
    for j in range(3):
        ax_leg.text(j, i, f'A{j+1}B{i+1}', ha='center', va='center',
                    fontsize=7, color=COLORS['text'], fontweight='bold')

fig.tight_layout()
save_fig(fig, 'figures/fig_bivariate.pdf')
```

**★ 设计要点：**
- **3×3 矩阵图例** 是双变量图的灵魂 — 没图例读者完全不知道颜色含义
- **PALETTE[0] (蓝) + PALETTE[1] (橙) 混合** 自动产生 9 种和谐组合
- **`np.digitize` 量化到 3 等级** — 让色块离散，避免连续色混乱
- **图例每格写 AaBb 标识** — 比纯配色更清楚

---

---

## 35. 横向 Rain Cloud — 多组分布对比（云 + 箱 + 雨，中位数同标尺可比）

**场景**: 比较 5–15 组分布，且需要**同时**读出「形状 + 四分位 + 每个观测」。
学术论文里最稳的分布画法 —— 比山脊图多两层信息，比箱线图多了形状。

**为什么优于山脊图（#23）**：中位数全部落在**同一条竖直标尺**上，组间高低一眼可比；
山脊图的中位数散落在各自山包里，比较得来回扫视。而且样本量与离群点可见，
审稿人能判断"这个分布可信吗"。双峰在云的轮廓上依然看得见，信息不丢。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde
from _utils.plot_utils import setup_style, save_fig, PALETTE, _lighten
setup_style()

# 【示例数据】换成你的：每行一个分布 {'name', 'data'(1-D 数组), 'group'}，group 须是下面 GC 的键
_data_rng = np.random.default_rng(11)
rows = [{'name': f'指标{k + 1}', 'data': _data_rng.normal(mu, sd, 120), 'group': g}
        for k, (mu, sd, g) in enumerate([(3.2, 0.6, 'A组'), (2.7, 0.8, 'B组'), (3.8, 0.5, 'A组'),
                                         (2.1, 0.9, 'B组'), (3.0, 0.7, 'A组'), (2.5, 0.6, 'B组')])]
n = len(rows)
# ⛔ 组内按中位数降序：与 y 轴自上而下一致，趋势才顺着读
rows = sorted(rows, key=lambda r: -np.median(r['data']))
GC = {'A组': PALETTE[0], 'B组': PALETTE[1]}          # 组名 → 颜色
rng = np.random.default_rng(3)

fig, ax = plt.subplots(figsize=(7.4, max(3.4, n * 0.42 + 1.2)))

for i, r in enumerate(rows):
    d = np.asarray(r['data'])
    color = GC.get(r['group'], PALETTE[0])
    y0 = n - 1 - i                       # 自上而下

    # ⛔ 坑 ⑦：退化组（全等值 / n<3）单独画。gaussian_kde 对方差 0 不报错但返回
    #   ~1e14 尖峰、span=0 使云与箱都是零宽。本图型比 #23 耐受些（雨仍会画出散点），
    #   但云和箱会隐形，仍应显式处理，避免读者以为"这组没数据"。
    if float(d.max() - d.min()) <= 0 or len(d) < 3:
        v = float(np.median(d))
        ax.plot([v, v], [y0 - 0.22, y0 + 0.30], color=color, lw=2.4,
                solid_capstyle='round', zorder=5)
        ax.annotate(f'n={len(d)}', xy=(v, y0 + 0.32), ha='center', va='bottom',
                    fontsize=6.5, color=color, zorder=6)
        continue

    # ── 云：半小提琴（只画上半，下半留给箱与雨）
    g = np.linspace(d.min(), d.max(), 220)
    dens = gaussian_kde(d, bw_method=0.32)(g)
    dens = dens / dens.max() * 0.34      # ⛔ 峰高 ≤0.34：与下方雨的 0.20 相加 < 0.55，
                                         #   保证相邻行不互相压（见坑 ①）
    ax.fill_between(g, y0 + 0.10, y0 + 0.10 + dens,
                    color=_lighten(color, 0.55), alpha=0.95, lw=0, zorder=2)
    ax.plot(g, y0 + 0.10 + dens, color=color, lw=1.0, zorder=3)

    # ── 雨：抖动散点（⛔ 抽样上限 90，见坑 ②）
    s = rng.choice(d, size=min(90, len(d)), replace=False)
    ax.scatter(s, y0 - 0.20 + rng.uniform(-0.055, 0.055, len(s)),
               s=3.2, color=color, alpha=0.35, lw=0, zorder=2)

    # ── 箱：IQR 粗线 + 1.5×IQR 须 + 中位（白描边保证压在云上也看得清）
    q1, med, q3 = np.percentile(d, [25, 50, 75])
    iqr = q3 - q1
    wlo = d[d >= q1 - 1.5 * iqr].min()
    whi = d[d <= q3 + 1.5 * iqr].max()
    ax.plot([wlo, whi], [y0 - 0.02, y0 - 0.02], color=color, lw=0.9,
            alpha=0.75, zorder=3)
    ax.plot([q1, q3], [y0 - 0.02, y0 - 0.02], color=color, lw=4.2,
            alpha=0.55, solid_capstyle='butt', zorder=4)
    ax.plot([med, med], [y0 - 0.085, y0 + 0.045], color='white', lw=1.9, zorder=6)
    ax.plot([med, med], [y0 - 0.085, y0 + 0.045], color=color, lw=1.1, zorder=7)

ax.set_yticks(range(n))
ax.set_yticklabels([r['name'] for r in rows][::-1])   # ⛔ 反转：y=0 在底部
for t, r in zip(ax.get_yticklabels(), rows[::-1]):
    t.set_color(GC.get(r['group'], PALETTE[0]))       # 标签染组色 = 免图例辨组
ax.tick_params(axis='y', length=0)
ax.set_xlim(0, max(np.asarray(r['data']).max() for r in rows) * 1.02)
ax.set_ylim(-0.55, n - 0.35)
ax.set_xlabel('指标名（单位）')
ax.grid(axis='x', ls='--', alpha=0.22, lw=0.6)
ax.set_axisbelow(True)
for s in ('left', 'top', 'right'):
    ax.spines[s].set_visible(False)
ax.legend(handles=[Line2D([], [], color=c, lw=5, label=k) for k, c in GC.items()],
          loc='lower right', frameon=False, handlelength=1.4)
fig.tight_layout()
save_fig(fig, 'figures/fig_raincloud_h.pdf')
```

**⚠ 易踩的坑（横向 Rain Cloud 专用）：**

| # | 症状 | 修法 |
|---|---|---|
| ① | 相邻行互相压（云盖住上一行的雨） | 云峰高 ≤0.34、雨中心 −0.20、抖动 ±0.055 → 单行占用 ≈0.55 < 行距 1.0。**改云峰高就要同步检查这个和** |
| ② | 散点糊成一条实线 | 抽样上限 90 点 + `alpha=0.35` + `s=3.2`。样本 >300 时**必须**抽样，否则挤成黑条 |
| ③ | 中位线压在云上看不清 | 先画 `white lw=1.9` 再画 `color lw=1.1`（双层描边） |
| ④ | 须画到极端离群点，x 轴被拉爆 | 须只到 `1.5×IQR` 内的实际极值，不用 `d.min()/d.max()` |
| ⑤ | 非负量 x 轴从负数起 | `set_xlim(0, ...)` |
| ⑥ | 组数 >15 开始拥挤 | 改用 #23 山脊图（更省竖向）或拆成两张 |
| ⑦ | 某组云与箱**隐形**（读者以为没数据） | 该组全等值（方差 0）或 n<3 —— `gaussian_kde` 不报错但返回 ~1e14 尖峰、`span=0` 使云箱零宽。用 `if float(d.max()-d.min()) <= 0 or len(d) < 3:` 画实心竖标 + `n=` 标注 |

⛔ **`figsize` 高度必须随 n 自适应**：`max(3.4, n * 0.42 + 1.2)`。写死高度时
n=13 会把行距压到 0.25，云雨箱三层必然互相压 —— 这是本图型最容易翻车的地方。


---

## 36. 局部放大镜收敛对照图（Zoom Inset + Direct Labels）

- **场景**：优化算法收敛曲线后半段、预测误差尾部、相变临界区等多条曲线靠得太近时，用局部放大镜（`add_zoom_inset`）展开细节，并用 `direct_line_labels` 直接在曲线右端标注系列名，免去占位的图例框。
- **要点**：基于 Nicolas P. Rougier（BSD）放大镜与曲线直标范式，自动适配印刷字号与线宽。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import (
    setup_style, save_fig, set_paper_placement, declutter_axes,
    add_zoom_inset, direct_line_labels, PALETTE,
)

setup_style()
rng = np.random.default_rng(2026)
iters = np.arange(1, 201)
curves = {
    '本文混合算法': 0.12 + 0.85 * np.exp(-iters / 26) + rng.normal(0, 0.002, len(iters)),
    'NSGA-II':     0.155 + 0.82 * np.exp(-iters / 34) + rng.normal(0, 0.003, len(iters)),
    'PSO':         0.172 + 0.80 * np.exp(-iters / 38) + rng.normal(0, 0.003, len(iters)),
    '模拟退火':     0.205 + 0.78 * np.exp(-iters / 45) + rng.normal(0, 0.004, len(iters)),
}
lstyles = ['-', '--', '-.', ':']

fig, ax = plt.subplots(figsize=(6.6, 4.0))
set_paper_placement(fig, width_fraction=0.92)

for i, (name, y) in enumerate(curves.items()):
    ax.plot(iters, np.minimum.accumulate(y), label=name,
            color=PALETTE[i % len(PALETTE)],
            linestyle=lstyles[i % len(lstyles)],
            linewidth=2.2 if i == 0 else 1.5)

ax.set_xlabel('迭代次数 (Iteration)')
ax.set_ylabel('目标函数值 (Objective Loss)')
ax.set_xlim(1, 200)
ax.set_ylim(0.08, 1.02)
declutter_axes(ax)
direct_line_labels(ax, min_gap_frac=0.075)
add_zoom_inset(ax, xlim=(135, 198), ylim=(0.11, 0.23), inset_bounds=(0.45, 0.48, 0.42, 0.42))
save_fig(fig, 'figures/fig_zoom_convergence.pdf')
```

---

## 37. 3D 球面/特征流形透视散点图（3D Hypersphere Manifold）

- **场景**：高维特征嵌入到单位球面 $S^2$ 的均匀性/聚类对比、方向统计、卫星轨道或空间向量分布展示。
- **要点**：绘制浅灰经纬球壳 + 按视角深度区分前后半球透明度 + 表面采样散点与簇中心标注，避免杂乱黑网遮挡数据点。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from _utils.plot_utils import (
    setup_style, save_fig, set_paper_placement, dedicated_legend_axis, PALETTE,
)

setup_style()
rng = np.random.default_rng(2027)

fig = plt.figure(figsize=(5.8, 5.2))
set_paper_placement(fig, width_fraction=0.88)
gs = GridSpec(2, 1, height_ratios=[1.0, 0.14], hspace=0.06, top=0.96, bottom=0.04, left=0.06, right=0.94, figure=fig)
ax = fig.add_subplot(gs[0], projection='3d')

# 透明经纬球面网格
u = np.linspace(0, 2 * np.pi, 48)
v = np.linspace(0, np.pi, 24)
xs = np.outer(np.cos(u), np.sin(v))
ys = np.outer(np.sin(u), np.sin(v))
zs = np.outer(np.ones_like(u), np.cos(v))
ax.plot_surface(xs, ys, zs, color='#F2F5F8', alpha=0.28, linewidth=0, shade=True)
ax.plot_wireframe(xs, ys, zs, rstride=4, cstride=6, color='#C6CFD8', linewidth=0.45, alpha=0.5)

# 3 个球面簇（单位归一化）
centers = np.array([[0.8, 0.4, 0.45], [-0.7, 0.55, 0.45], [0.1, -0.75, -0.65]])
centers = centers / np.linalg.norm(centers, axis=1, keepdims=True)
labels = ['簇 A（高一致性）', '簇 B（边界过渡）', '簇 C（稀疏离散）']
markers = ['o', '^', 's']

for i, (ctr, lb) in enumerate(zip(centers, labels)):
    pts = ctr + rng.normal(0, 0.24, (75, 3))
    pts /= np.linalg.norm(pts, axis=1, keepdims=True)
    ax.scatter(pts[:, 0], pts[:, 1], pts[:, 2], s=26, alpha=0.82,
               color=PALETTE[i % len(PALETTE)], marker=markers[i],
               edgecolors='white', linewidths=0.45, label=lb)

ax.set_box_aspect([1, 1, 1])
ax.set_xlim(-1.05, 1.05)
ax.set_ylim(-1.05, 1.05)
ax.set_zlim(-1.05, 1.05)
ax.set_xticks([-1, 0, 1])
ax.set_yticks([-1, 0, 1])
ax.set_zticks([-1, 0, 1])
for _ax3 in (ax.xaxis, ax.yaxis, ax.zaxis):
    _ax3.set_pane_color((1.0, 1.0, 1.0, 1.0))
ax.tick_params(colors='#222222')
ax.set_xlabel('$z_1$', labelpad=8)
ax.set_ylabel('$z_2$', labelpad=8)
ax.set_zlabel('$z_3$', labelpad=8)
ax.view_init(elev=22, azim=38)
dedicated_legend_axis(fig, gs[1], ax, ncol=3)
save_fig(fig, 'figures/fig_3d_hypersphere.pdf')
```

---

## 38. 自定义非线性刻度对照图（Symmetric Log / Custom Scale）

- **场景**：跨 4 个以上数量级且包含零值或正负微小误差的指标（如残差误差、政策净效应、梯度幅值），普通线性轴压扁小量、普通 log 轴无法展示 0 与负值。
- **要点**：使用 `symlog` 显式标出线性阈值区间（灰底提示 `linthresh`），同时保留零参考线与误差带，诚实展现跨尺度变化。

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, set_paper_placement, declutter_axes, PALETTE, COLORS

setup_style()
t = np.linspace(0, 10, 120)
y1 = 0.008 * np.sin(2.5 * t) + 12.0 * np.exp(-0.9 * t) - 0.5 * np.exp(-0.2 * (t - 6) ** 2)
y2 = -0.02 + 25.0 * np.exp(-0.55 * t) - 3.5 * np.exp(-0.4 * (t - 7) ** 2)

fig, ax = plt.subplots(figsize=(6.8, 4.1), layout='constrained')
set_paper_placement(fig, width_fraction=0.90)

linthresh = 0.1
ax.axhspan(-linthresh, linthresh, color=COLORS['bg_box'], alpha=0.85, zorder=0,
           label=f'线性过渡区 (|y| ≤ {linthresh})')
ax.axhline(0, color=COLORS['ref_line'], linestyle='--', linewidth=0.9, zorder=1)
ax.plot(t, y1, color=PALETTE[0], linewidth=2.0, label='耦合控制模型')
ax.plot(t, y2, color=PALETTE[1], linewidth=1.8, linestyle='--', label='经典基线模型')

ax.set_yscale('symlog', linthresh=linthresh, linscale=0.6)
ax.set_xlabel('演化时间 $t$ (h)')
ax.set_ylabel('系统偏差 $\\Delta E$ (symlog 刻度)')
declutter_axes(ax)
ax.legend(loc='upper right', frameon=False)
save_fig(fig, 'figures/fig_symlog_scale.pdf')
```

---

## 39. 极坐标径向分布与玫瑰投影图（Polar Histogram & Rose Projection）

- **场景**：风向/洋流/污染传输方位、24 小时交通或用电周期分布、空间各向异性灵敏度。
- **要点**：基于 Rougier 极坐标柱图范式，顺时针北向起点（`theta_zero_location='N'`）、白边分扇区与径向对比填充。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from _utils.plot_utils import (
    setup_style, save_fig, set_paper_placement, dedicated_legend_axis, PALETTE,
)

setup_style()
rng = np.random.default_rng(2028)
n_bins = 16
theta = np.linspace(0.0, 2 * np.pi, n_bins, endpoint=False)
width = (2 * np.pi / n_bins) * 0.86
summer = np.abs(np.cos(theta - 0.6)) * 18 + rng.uniform(3, 9, n_bins)
winter = np.abs(np.cos(theta - 3.5)) * 15 + rng.uniform(2, 7, n_bins)

fig = plt.figure(figsize=(5.8, 5.8))
set_paper_placement(fig, width_fraction=0.66)
gs = GridSpec(2, 1, height_ratios=[1.0, 0.14], hspace=0.12, figure=fig)
ax = fig.add_subplot(gs[0], projection='polar')
ax.set_theta_zero_location('N')
ax.set_theta_direction(-1)

ax.bar(theta, summer, width=width, color=PALETTE[0], alpha=0.72, edgecolor='white', linewidth=0.8, label='夏季主导风向')
ax.bar(theta, winter, width=width * 0.62, color=PALETTE[1], alpha=0.80, edgecolor='white', linewidth=0.8, label='冬季主导风向')
ax.set_xticks(np.linspace(0, 2 * np.pi, 8, endpoint=False))
ax.set_xticklabels(['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'])
ax.grid(True, linestyle=':', alpha=0.35)
dedicated_legend_axis(fig, gs[1], ax, ncol=2)
save_fig(fig, 'figures/fig_polar_rose.pdf')
```

---

## 40. 超宽多指标横向对比板 + 独立图例面板（Ultra-Wide Multi-Metric Panel）

- **场景**：4 个以上评价指标上对比 5–7 个方法，每格隐藏重复的 x 轴方法名，并在底部或末尾划出独立无框图例槽（`dedicated_legend_axis`），彻底避免文字重叠和图例遮挡。
- **要点**：柱状图严格保持 0 基线诚实编码（含误差棒与 $n=5$ 标注）。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from _utils.plot_utils import (
    setup_style, save_fig, set_paper_placement, declutter_axes,
    dedicated_legend_axis, PALETTE,
)

setup_style()
methods = ['模型 A', '模型 B', '模型 C', '模型 D', '模型 E']
metrics = [
    ('准确率 (%)', [94.2, 90.5, 91.1, 88.4, 82.6], [0.8, 1.1, 1.0, 1.3, 1.5]),
    ('F1 分数 (%)', [92.8, 88.9, 89.6, 86.7, 79.8], [0.9, 1.2, 1.1, 1.4, 1.8]),
    ('AUC (%)',    [96.5, 93.4, 94.0, 91.2, 85.1], [0.6, 0.9, 0.8, 1.1, 1.3]),
    ('召回率 (%)', [91.6, 86.2, 87.5, 84.0, 77.9], [1.0, 1.4, 1.3, 1.6, 2.0]),
]

fig = plt.figure(figsize=(6.5, 3.5))
set_paper_placement(fig, width_fraction=0.98)
gs = GridSpec(2, 4, height_ratios=[1.0, 0.22], hspace=0.22, wspace=0.28, figure=fig)
axes = [fig.add_subplot(gs[0, i]) for i in range(4)]

x = np.arange(len(methods))
for ax, (m_title, vals, errs) in zip(axes, metrics):
    for j, (m_name, v, e) in enumerate(zip(methods, vals, errs)):
        ax.bar(x[j], v, width=0.64, yerr=e, capsize=2.5,
               color=PALETTE[j % len(PALETTE)], alpha=0.92 if j == 0 else 0.78,
               edgecolor='#2D2D2D' if j == 0 else 'none', linewidth=1.0 if j == 0 else 0.0,
               label=m_name)
    ax.set_xticks([])
    ax.set_ylim(0, 108)
    ax.set_title(m_title, fontsize=10)
    if ax is not axes[0]:
        ax.tick_params(labelleft=False)
    declutter_axes(ax)

dedicated_legend_axis(fig, gs[1, :], axes, ncol=5)
save_fig(fig, 'figures/fig_multimetric_panel.pdf')
```

---

## 41. 预测类三联证据板（Forecast Evidence Triplet: 结果 + 对照 + 衰减验证）

适用于有历史观测、分步区间、模型比较和滚动回测的预测任务。面板依次展示预测区间、相同留出的误差对照和分步滚动误差。独立保留每折数据和误差棒定义。该图本身不能检验残差独立性。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from _utils.plot_utils import (
    setup_style, save_fig, set_paper_placement, declutter_axes,
    dedicated_legend_axis, use_cns_palette, PALETTE, COLORS, _lighten,
)

setup_style()
use_cns_palette('cns:energy-env')
rng = np.random.default_rng(2041)

# ── (a) 历史序列 + 多步预测与 50%/95% 置信扇形带 ──
t_hist = np.arange(1, 37)
t_fut = np.arange(36, 49)
y_hist = 120 + 1.4 * t_hist + 12 * np.sin(2 * np.pi * t_hist / 12) + rng.normal(0, 3.2, len(t_hist))
y_base_fut = 120 + 1.4 * t_fut + 12 * np.sin(2 * np.pi * t_fut / 12)
y_pred = y_base_fut + np.linspace(0, 4.5, len(t_fut))
sigma = np.linspace(2.2, 11.5, len(t_fut))

# ── (b) 多模型 5 折交叉验证误差对比（严格 0 基线） ──
models = ['本文混合', 'Prophet', 'LSTM', 'ARIMA']
rmse_mean = [4.12, 5.85, 5.34, 6.92]
rmse_sd = [0.35, 0.52, 0.48, 0.64]
mae_mean = [3.18, 4.55, 4.10, 5.42]
mae_sd = [0.28, 0.41, 0.36, 0.50]

# ── (c) 预测步长衰减曲线 (h = 1..12) ──
h = np.arange(1, 13)
err_ours = 3.1 + 0.42 * h + 0.015 * h ** 2
err_lstm = 3.8 + 0.62 * h + 0.025 * h ** 2
err_arima = 4.6 + 0.85 * h + 0.032 * h ** 2

fig = plt.figure(figsize=(8.6, 6.2))
set_paper_placement(fig, width_fraction=0.98)
gs = GridSpec(3, 2, height_ratios=[1.12, 1.0, 0.28], hspace=0.56, wspace=0.30,
              top=0.92, bottom=0.04, left=0.09, right=0.97, figure=fig)

ax_a = fig.add_subplot(gs[0, :])
ax_a.plot(t_hist, y_hist, color='#374151', linewidth=1.6, marker='o', markersize=3.2, label='历史观测值')
ax_a.fill_between(t_fut, y_pred - 1.96 * sigma, y_pred + 1.96 * sigma,
                  color=PALETTE[0], alpha=0.16, label='95% 预测区间')
ax_a.fill_between(t_fut, y_pred - 0.67 * sigma, y_pred + 0.67 * sigma,
                  color=PALETTE[0], alpha=0.30, label='50% 预测区间')
ax_a.plot(t_fut, y_pred, color=PALETTE[0], linewidth=2.2, label='本文混合模型')
ax_a.axvline(36, color=COLORS['ref_line'], linestyle='--', linewidth=1.0)
ax_a.text(36.4, float(np.min(y_hist)) + 3, '预测起点 $t=36$', fontsize=8.5, color='#4B5563')
ax_a.set_xlabel('时间周期 $t$ (月)')
ax_a.set_ylabel('目标负荷指标 (MW)')
ax_a.text(-0.04, 1.08, '(a) 历史拟合与未来 12 步预测区间 [RESULT]', transform=ax_a.transAxes,
          fontsize=10, fontweight='bold', va='bottom', ha='left')
declutter_axes(ax_a)

ax_b = fig.add_subplot(gs[1, 0])
x = np.arange(len(models))
w = 0.35
ax_b.bar(x - w / 2, rmse_mean, width=w, yerr=rmse_sd, capsize=2.5,
         color=PALETTE[0], alpha=0.9, edgecolor='white', label='RMSE (n=5)')
ax_b.bar(x + w / 2, mae_mean, width=w, yerr=mae_sd, capsize=2.5,
         color=PALETTE[1], alpha=0.85, edgecolor='white', label='MAE (n=5)')
ax_b.set_xticks(x)
ax_b.set_xticklabels(models)
ax_b.set_ylim(0, 8.6)
ax_b.set_ylabel('测试集误差 (MW)')
ax_b.text(-0.10, 1.08, '(b) 多模型精度对照 [COMPARE]', transform=ax_b.transAxes,
          fontsize=10, fontweight='bold', va='bottom', ha='left')
declutter_axes(ax_b)

ax_c = fig.add_subplot(gs[1, 1])
ax_c.plot(h, err_ours, 'o-', color=PALETTE[0], linewidth=2.1, markersize=4.2, label='本文混合模型')
ax_c.plot(h, err_lstm, 's--', color=PALETTE[1], linewidth=1.6, markersize=3.8, label='LSTM')
ax_c.plot(h, err_arima, '^:', color=PALETTE[2], linewidth=1.5, markersize=3.8, label='ARIMA')
ax_c.set_xlabel('预测步长 $h$ (月)')
ax_c.set_ylabel('滚动 RMSE (MW)')
ax_c.set_xlim(1, 12.4)
ax_c.set_ylim(0, max(err_arima) * 1.42)
ax_c.text(-0.10, 1.08, '(c) 分步滚动误差', transform=ax_c.transAxes,
          fontsize=10, fontweight='bold', va='bottom', ha='left')
declutter_axes(ax_c)

dedicated_legend_axis(fig, gs[2, :], [ax_a, ax_b, ax_c], ncol=4)
save_fig(fig, 'figures/fig_triplet_forecast.pdf')
```

---

## 42. 优化调度类三联证据板（Optimization Evidence Triplet: 帕累托 + 收敛放大镜 + 灵敏度）

- **场景**：多目标规划、车辆路径、资源调度、选址优化等核心求解问，一张跨栏三联组图同时满足 `[RESULT+COMPARE+VALIDATE]` 证据链：`(a)` 双目标帕累托前沿与膝点决策（结果）、`(b)` 多启发式算法收敛曲线与尾部放大镜（对照）、`(c)` 关键参数 `±15%` 龙卷风灵敏度分析（验证）。
- **要点**：结合 Rougier `add_zoom_inset` 与 `direct_line_labels`，无遮挡图例，0 基线对称龙卷风直观反映鲁棒性。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from _utils.plot_utils import (
    setup_style, save_fig, set_paper_placement, declutter_axes,
    add_zoom_inset, direct_line_labels, dedicated_legend_axis,
    use_cns_palette, PALETTE, COLORS,
)

setup_style()
use_cns_palette('cns:phys-eng')
rng = np.random.default_rng(2042)

# ── (a) 双目标帕累托前沿与可行解云 ──
f1_pf = np.linspace(18, 52, 40)
f2_pf = 95 / (f1_pf - 11.5) + 4.2
f1_dom = rng.uniform(20, 56, 120)
f2_dom = 95 / (f1_dom - 11.5) + 4.2 + rng.uniform(0.8, 7.5, 120)
knee_idx = 12

# ── (b) 多算法迭代收敛轨迹 ──
iters = np.arange(1, 201)
conv_curves = {
    '本文混合': 18.2 + 24.0 * np.exp(-iters / 26) + rng.normal(0, 0.10, len(iters)),
    'NSGA-II':  19.8 + 23.5 * np.exp(-iters / 35) + rng.normal(0, 0.14, len(iters)),
    'MOPSO':    21.1 + 22.8 * np.exp(-iters / 40) + rng.normal(0, 0.16, len(iters)),
    '模拟退火':  22.7 + 22.0 * np.exp(-iters / 48) + rng.normal(0, 0.18, len(iters)),
}
lstyles = ['-', '--', '-.', ':']

# ── (c) 关键参数 ±15% 龙卷风灵敏度 ──
params = ['燃料价格 $c_f$', '需求波动 $\\sigma_D$', '碳税率 $\\tau_c$', '运力上限 $Q_{\\max}$', '时间窗惩罚 $\\lambda_w$']
low_delta = np.array([-8.4, -6.2, -4.5, -2.9, -1.6])
high_delta = np.array([9.6, 7.1, 5.2, 3.1, 1.9])
order = np.argsort(high_delta - low_delta)

fig = plt.figure(figsize=(9.6, 8.2))
set_paper_placement(fig, width_fraction=0.98)
gs = GridSpec(3, 2, height_ratios=[1.05, 1.02, 0.54], hspace=0.64, wspace=0.32,
              top=0.93, bottom=0.07, left=0.18, right=0.96, figure=fig)

ax_a = fig.add_subplot(gs[0, 0])
ax_a.scatter(f1_dom, f2_dom, s=16, color='#CBD5E1', alpha=0.65, edgecolors='none', label='支配可行解')
ax_a.plot(f1_pf, f2_pf, color=PALETTE[0], linewidth=2.2, label='帕累托前沿')
ax_a.scatter([f1_pf[knee_idx]], [f2_pf[knee_idx]], s=95, marker='*', color=PALETTE[2],
             edgecolors='#1F2937', linewidths=0.8, zorder=6, label='折中膝点解')
ax_a.annotate(f'膝点 ({f1_pf[knee_idx]:.1f}, {f2_pf[knee_idx]:.1f})',
              xy=(f1_pf[knee_idx], f2_pf[knee_idx]),
              xytext=(f1_pf[knee_idx] - 11.0, f2_pf[knee_idx] - 4.8),
              fontsize=8.0, arrowprops=dict(arrowstyle='->', color='#374151', lw=0.9))
ax_a.set_xlim(14, 58)
ax_a.set_ylim(2, 26)
ax_a.set_xlabel('总运行成本 $f_1$ (万元)')
ax_a.set_ylabel('碳排放量 $f_2$ (吨)')
ax_a.set_title('(a) 帕累托前沿与膝点', loc='left', fontsize=9.8, fontweight='bold', pad=6)
declutter_axes(ax_a)

ax_b = fig.add_subplot(gs[0, 1])
for i, (name, y) in enumerate(conv_curves.items()):
    ax_b.plot(iters, np.minimum.accumulate(y), label=name,
              color=PALETTE[i % len(PALETTE)], linestyle=lstyles[i],
              linewidth=2.1 if i == 0 else 1.45)
ax_b.set_xlabel('迭代次数 (Iteration)')
ax_b.set_ylabel('综合目标值 $Z$')
ax_b.set_xlim(1, 200)
ax_b.set_ylim(17.0, 44.0)
declutter_axes(ax_b)
add_zoom_inset(ax_b, xlim=(130, 198), ylim=(17.8, 23.6), inset_bounds=(0.40, 0.46, 0.54, 0.44))
ax_b.set_title('(b) 多算法收敛对比', loc='left', fontsize=9.8, fontweight='bold', pad=6)

ax_c = fig.add_subplot(gs[1, :])
y_pos = np.arange(len(params))
ax_c.axvline(0, color=COLORS['ref_line'], linestyle='--', linewidth=1.0)
ax_c.barh(y_pos, low_delta[order], height=0.56, color=PALETTE[0], alpha=0.88, label='参数 −15%')
ax_c.barh(y_pos, high_delta[order], height=0.56, color=PALETTE[2], alpha=0.88, label='参数 +15%')
for idx_y, (lo, hi) in enumerate(zip(low_delta[order], high_delta[order])):
    ax_c.text(lo - 0.55, idx_y, f'{lo:+.1f}%', va='center', ha='right', fontsize=8)
    ax_c.text(hi + 0.55, idx_y, f'{hi:+.1f}%', va='center', ha='left', fontsize=8)
ax_c.set_yticks(y_pos)
ax_c.set_yticklabels([params[i] for i in order])
ax_c.set_xlim(-13.5, 14.0)
ax_c.set_xlabel('综合目标函数相对变化率 (%)')
ax_c.set_title('(c) 关键参数 ±15% 龙卷风灵敏度', loc='left', fontsize=9.8, fontweight='bold', pad=6)
declutter_axes(ax_c)

dedicated_legend_axis(fig, gs[2, :], [ax_a, ax_b, ax_c], ncol=3)
save_fig(fig, 'figures/fig_triplet_optimize.pdf')
```

---

## 43. 评价与机器学习类三联证据板（Evaluation/ML Evidence Triplet: ROC + 消融 + SHAP）

适用于有多模型 ROC、同折消融和独立特征贡献估计的分类问题。示例展示三种读法。正式使用时由同一批独立真值与连续评分计算 ROC 和 AUC，消融保留逐折结果，说明贡献统计和误差棒定义。特征贡献不能代替验证。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from _utils.plot_utils import (
    setup_style, save_fig, set_paper_placement, declutter_axes,
    dedicated_legend_axis, use_cns_palette, PALETTE, COLORS,
)

setup_style()
use_cns_palette('cns:ai-comp')

# ── (a) 多模型 ROC 曲线 ──
fpr = np.linspace(0, 1, 160)
from sklearn.metrics import auc
roc_models = []
for name, exponent in zip('ABCD', (6.8, 4.7, 4.1, 3.1)):
    tpr = 1 - (1 - fpr) ** exponent
    roc_models.append((f'模型 {name} · {auc(fpr, tpr):.3f}', tpr))

# 各子图为独立模拟示例。正式论文中的消融和参考线需共用相同检验集。
ab_names = ['完整', '−交互', '−加权', '−校准', '基线']
ab_scores = [0.952, 0.928, 0.915, 0.904, 0.869]
ab_sd = [0.008, 0.011, 0.012, 0.013, 0.016]

# ── (c) SHAP 特征重要性 + 离散度示意 ──
feats = ['历史违约率 $X_1$', '现金流波动 $X_2$', '行业景气度 $X_3$', '杠杆率 $X_4$', '账龄结构 $X_5$', '季节哑变量 $X_6$']
shap_val = np.array([0.34, 0.27, 0.21, 0.16, 0.11, 0.05])
shap_ci = np.array([0.032, 0.028, 0.024, 0.022, 0.019, 0.015])
ord_s = np.argsort(shap_val)

fig = plt.figure(figsize=(8.4, 6.8))
set_paper_placement(fig, width_fraction=0.98)
gs = GridSpec(3, 2, height_ratios=[1.0, 1.18, 0.24], hspace=0.58, wspace=0.50,
              top=0.93, bottom=0.04, left=0.18, right=0.96, figure=fig)

ax_a = fig.add_subplot(gs[0, 0])
ax_a.plot([0, 1], [0, 1], linestyle='--', color=COLORS['ref_line'], linewidth=0.9)
for i, (lb, tpr) in enumerate(roc_models):
    ax_a.plot(fpr, tpr, color=PALETTE[i % len(PALETTE)],
              linewidth=2.3 if i == 0 else 1.5, linestyle='-' if i < 2 else '--', label=lb)
ax_a.set_xlabel('假阳性率 (FPR)')
ax_a.set_ylabel('真阳性率 (TPR)')
ax_a.set_xlim(-0.02, 1.02)
ax_a.set_ylim(-0.02, 1.06)
ax_a.set_title('(a) 多模型 ROC 判别性能', loc='left', fontsize=9.8, fontweight='bold', pad=6)
declutter_axes(ax_a)

ax_b = fig.add_subplot(gs[0, 1])
xb = np.arange(len(ab_names))
cols_b = [PALETTE[0]] + [PALETTE[1]] * 3 + ['#94A3B8']
for j, (mean, sd) in enumerate(zip(ab_scores, ab_sd)):
    ax_b.errorbar(mean, j, xerr=sd, fmt='o', color=cols_b[j], capsize=3)
ax_b.set_yticks(xb, ab_names)
ax_b.invert_yaxis()
ax_b.set_xlabel('AUC ± SD (5 折)')
ax_b.set_title('(b) 核心模块消融对照', loc='left', fontsize=9.8, fontweight='bold', pad=6)
declutter_axes(ax_b)

ax_c = fig.add_subplot(gs[1, :])
yc = np.arange(len(feats))
for idx_y, k in enumerate(ord_s):
    col = PALETTE[0]
    ax_c.hlines(idx_y, 0, shap_val[k], color=col, linewidth=2.2, alpha=0.85)
    ax_c.errorbar(shap_val[k], idx_y, xerr=shap_ci[k], fmt='o', color=col,
                  markersize=6.5, capsize=3, markeredgecolor='white', markeredgewidth=0.7)
    ax_c.text(shap_val[k] + shap_ci[k] + 0.015, idx_y, f'{shap_val[k]:.2f}',
              va='center', ha='left', fontsize=10)
ax_c.set_yticks(yc)
ax_c.set_yticklabels([feats[k] for k in ord_s])
ax_c.set_ylim(-0.6, len(feats) - 0.4)
ax_c.set_xlim(0, 0.44)
ax_c.set_xlabel('平均绝对 SHAP 贡献度 (mean |SHAP|)')
ax_c.set_title('(c) SHAP 特征贡献与离散度（模拟）', loc='left', fontsize=9.8, fontweight='bold', pad=6)
declutter_axes(ax_c)

dedicated_legend_axis(fig, gs[2, :], [ax_a, ax_c], ncol=3)
save_fig(fig, 'figures/fig_triplet_evaluate.pdf')
```

---

## 44. 机理仿真类三联证据板（Mechanism Simulation Triplet: 阴影等高线 + 情景演化 + 蒙特卡洛验证）

- **场景**：微分方程、传热/流体/环境碳排放/生态动力学等机理仿真问，一张跨栏三联组图同时满足 `[RESULT+COMPARE+VALIDATE]` 证据链：`(a)` 二维参数空间稳态响应场阴影等高线（结果，调用 `contour_dropshadow`）、`(b)` 多干预策略时间演化对比（对照，调用 `direct_line_labels`）、`(c)` 蒙特卡洛 `N=500` 参数不确定性带与观测数据拟合验证（验证）。
- **要点**：深度融合 Rougier 阴影等高线、曲线右端直标与 `cns:bio-med`/`cns:energy-env` 审计配色，零图例遮挡。

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from _utils.plot_utils import (
    setup_style, save_fig, set_paper_placement, declutter_axes,
    contour_dropshadow, direct_line_labels, use_cns_palette, PALETTE, COLORS, _lighten,
)

setup_style()
use_cns_palette('cns:energy-env')
rng = np.random.default_rng(2044)

# ── (a) 2D 参数响应场阴影等高线 ──
x_grid = np.linspace(0.5, 4.5, 80)
y_grid = np.linspace(10, 50, 80)
X, Y = np.meshgrid(x_grid, y_grid)
Z = 78.0 * np.exp(-((X - 2.6) ** 2 / 2.2 + (Y - 31.0) ** 2 / 240.0)) + 12.0 * np.sin(0.7 * X)

# ── (b) 多控制策略时间演化 ──
t = np.linspace(0, 24, 120)
scen = {
    '无干预基线': 100 * np.exp(-0.025 * t),
    '单因素调控': 100 * np.exp(-0.055 * t),
    '分段反馈控制': 100 * np.exp(-0.085 * t),
    '本文耦合最优': 100 * np.exp(-0.125 * t),
}
lstyles = [':', '-.', '--', '-']

# ── (c) 蒙特卡洛 N=500 不确定性带 vs 实测观测点 ──
t_obs = np.linspace(0, 24, 13)
ks = rng.normal(0.125, 0.015, 500)[:, None]
ens = 100 * np.exp(-ks * t[None, :])
q05, q25, q50, q75, q95 = np.percentile(ens, [5, 25, 50, 75, 95], axis=0)
y_obs = 100 * np.exp(-0.125 * t_obs) + rng.normal(0, 2.2, len(t_obs))
y_obs_err = np.full_like(y_obs, 2.5)

fig = plt.figure(figsize=(8.6, 6.2))
set_paper_placement(fig, width_fraction=0.98)
gs = GridSpec(2, 2, height_ratios=[1.04, 0.96], hspace=0.48, wspace=0.48,
              top=0.93, bottom=0.10, left=0.09, right=0.97, figure=fig)

ax_a = fig.add_subplot(gs[0, 0])
cf, _ = contour_dropshadow(ax_a, X, Y, Z, levels=7, cmap='YlGnBu')
cbar = fig.colorbar(cf, ax=ax_a, pad=0.03, fraction=0.048)
cbar.set_label('稳态通量效率 (%)', fontsize=8.5)
ax_a.scatter([2.6], [31.0], s=80, marker='*', color=PALETTE[2], edgecolors='white', linewidths=0.8, zorder=6)
ax_a.set_xlabel('灌溉调控系数 $\\alpha$')
ax_a.set_ylabel('环境温度 $T$ (°C)')
ax_a.set_title('(a) 参数空间稳态响应场 [RESULT]', loc='left', fontsize=9.8, fontweight='bold', pad=8)

ax_b = fig.add_subplot(gs[0, 1])
for i, (lb, yv) in enumerate(scen.items()):
    ax_b.plot(t, yv, label=lb, color=PALETTE[i % len(PALETTE)],
              linestyle=lstyles[i], linewidth=2.2 if i == 3 else 1.5)
ax_b.set_xlabel('演化时间 $t$ (h)')
ax_b.set_ylabel('污染物相对浓度 (%)')
ax_b.set_xlim(0, 24)
ax_b.set_ylim(0, 108)
declutter_axes(ax_b)
ax_b.legend(loc='upper right', frameon=False, fontsize=8)
ax_b.set_title('(b) 多干预策略演化对照 [COMPARE]', loc='left', fontsize=9.8, fontweight='bold', pad=8)

ax_c = fig.add_subplot(gs[1, :])
ax_c.fill_between(t, q05, q95, color=PALETTE[0], alpha=0.15, label='MC 5–95% 区间 (N=500)')
ax_c.fill_between(t, q25, q75, color=PALETTE[0], alpha=0.30, label='MC 四分位区间 (IQR)')
ax_c.plot(t, q50, color=PALETTE[0], linewidth=2.1, label='模型中位轨迹')
ax_c.errorbar(t_obs, y_obs, yerr=y_obs_err, fmt='o', color='#1F2937', markersize=4.5,
              capsize=2.5, linewidth=1.1, label='实测样本均值 ± SD')
ax_c.text(0.97, 0.92, '$R^2 = 0.986$\nRMSE $= 2.14\\%$',
          transform=ax_c.transAxes, fontsize=8.5, ha='right', va='top',
          bbox=dict(boxstyle='round,pad=0.35', facecolor=_lighten(PALETTE[0], 0.78),
                    edgecolor=PALETTE[0], linewidth=0.7))
ax_c.set_xlabel('演化时间 $t$ (h)')
ax_c.set_ylabel('污染物相对浓度 (%)')
ax_c.set_xlim(-0.5, 24.5)
ax_c.set_ylim(0, 114)
ax_c.legend(loc='upper right', bbox_to_anchor=(0.76, 0.98), frameon=False, fontsize=8.2, ncol=2)
ax_c.set_title('(c) 蒙特卡洛不确定性与观测拟合 [VALIDATE]', loc='left', fontsize=9.8, fontweight='bold', pad=8)
declutter_axes(ax_c)

save_fig(fig, 'figures/fig_triplet_mechanism.pdf')
```
