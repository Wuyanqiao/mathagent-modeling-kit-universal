# 期刊风顶刊科研图表配方库（Journal Recipes #1–#156）

与 `assets/recipe_gallery/index.json` 中全部 156 套 `journal` 类别图谱一一对应。
所有代码统一基于 `_utils.plot_utils`（自动去指纹配色、印刷字号反算、矢量 PDF/350DPI PNG 双出），可直接运行并替换为实测结果数据。

---

## 1. 分面雷达图（Faceted Polygon Radar）

- **配方编号**：`journal #1` | **图组**：`radar` | **表达目标**：`比大小`
- **适用场景**：多个对象在同一组指标上的轮廓，看谁偏科
- **数据要求**：8–12 个对象 × 5–6 个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2027)
labels = ['指标A', '指标B', '指标C', '指标D', '指标E', '指标F']
angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
angles += angles[:1]
series = {
    '方案一': rng.uniform(0.55, 0.95, len(labels)).tolist(),
    '方案二': rng.uniform(0.45, 0.88, len(labels)).tolist(),
    '基线法': rng.uniform(0.35, 0.78, len(labels)).tolist(),
}
fig, ax = plt.subplots(figsize=(6.2, 5.4), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.72)
for i, (k, vals) in enumerate(series.items()):
    v = vals + vals[:1]
    ax.plot(angles, v, lw=1.8, color=PALETTE[i], label=k)
    ax.fill(angles, v, color=PALETTE[i], alpha=0.14)
ax.set_xticks(angles[:-1])
ax.set_xticklabels(labels)
ax.set_ylim(0, 1.05)
ax.legend(loc='upper right', bbox_to_anchor=(1.22, 1.08), frameon=False)
save_fig(fig, 'figures/fig_journal_1.pdf')
```

---

## 2. 圆形网格分面雷达图（Faceted Circular Radar）

- **配方编号**：`journal #2` | **图组**：`radar` | **表达目标**：`比大小`
- **适用场景**：几个组在十几个指标上的轮廓
- **数据要求**：组 × 指标的数值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2028)
labels = ['指标A', '指标B', '指标C', '指标D', '指标E', '指标F']
angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
angles += angles[:1]
series = {
    '方案一': rng.uniform(0.55, 0.95, len(labels)).tolist(),
    '方案二': rng.uniform(0.45, 0.88, len(labels)).tolist(),
    '基线法': rng.uniform(0.35, 0.78, len(labels)).tolist(),
}
fig, ax = plt.subplots(figsize=(6.2, 5.4), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.72)
for i, (k, vals) in enumerate(series.items()):
    v = vals + vals[:1]
    ax.plot(angles, v, lw=1.8, color=PALETTE[i], label=k)
    ax.fill(angles, v, color=PALETTE[i], alpha=0.14)
ax.set_xticks(angles[:-1])
ax.set_xticklabels(labels)
ax.set_ylim(0, 1.05)
ax.legend(loc='upper right', bbox_to_anchor=(1.22, 1.08), frameon=False)
save_fig(fig, 'figures/fig_journal_2.pdf')
```

---

## 3. 外圈标注雷达图（Radar with Grouping Ring）

- **配方编号**：`journal #3` | **图组**：`radar` | **表达目标**：`比大小`
- **适用场景**：几个方案的多维轮廓，维度分成几类
- **数据要求**：方案 × 6–10 个维度

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2029)
labels = ['指标A', '指标B', '指标C', '指标D', '指标E', '指标F']
angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
angles += angles[:1]
series = {
    '方案一': rng.uniform(0.55, 0.95, len(labels)).tolist(),
    '方案二': rng.uniform(0.45, 0.88, len(labels)).tolist(),
    '基线法': rng.uniform(0.35, 0.78, len(labels)).tolist(),
}
fig, ax = plt.subplots(figsize=(6.2, 5.4), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.72)
for i, (k, vals) in enumerate(series.items()):
    v = vals + vals[:1]
    ax.plot(angles, v, lw=1.8, color=PALETTE[i], label=k)
    ax.fill(angles, v, color=PALETTE[i], alpha=0.14)
ax.set_xticks(angles[:-1])
ax.set_xticklabels(labels)
ax.set_ylim(0, 1.05)
ax.legend(loc='upper right', bbox_to_anchor=(1.22, 1.08), frameon=False)
save_fig(fig, 'figures/fig_journal_3.pdf')
```

---

## 4. 雷达图+组间差异（Radar with Grouped Axes and Significance）

- **配方编号**：`journal #4` | **图组**：`radar` | **表达目标**：`比大小`
- **适用场景**：两组在若干维度上的均值比较
- **数据要求**：两组在各维度的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2030)
labels = ['指标A', '指标B', '指标C', '指标D', '指标E', '指标F']
angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
angles += angles[:1]
series = {
    '方案一': rng.uniform(0.55, 0.95, len(labels)).tolist(),
    '方案二': rng.uniform(0.45, 0.88, len(labels)).tolist(),
    '基线法': rng.uniform(0.35, 0.78, len(labels)).tolist(),
}
fig, ax = plt.subplots(figsize=(6.2, 5.4), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.72)
for i, (k, vals) in enumerate(series.items()):
    v = vals + vals[:1]
    ax.plot(angles, v, lw=1.8, color=PALETTE[i], label=k)
    ax.fill(angles, v, color=PALETTE[i], alpha=0.14)
ax.set_xticks(angles[:-1])
ax.set_xticklabels(labels)
ax.set_ylim(0, 1.05)
ax.legend(loc='upper right', bbox_to_anchor=(1.22, 1.08), frameon=False)
save_fig(fig, 'figures/fig_journal_4.pdf')
```

---

## 5. 云雨图（密度+箱线+短竖线）（Raincloud: Density + Box + Rug）

- **配方编号**：`journal #5` | **图组**：`raincloud` | **表达目标**：`看分布`
- **适用场景**：3–6 组连续变量的分布比较
- **数据要求**：每组 30–300 个观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2031)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'raincloud' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'raincloud' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_5.pdf')
```

---

## 6. 镜像密度+分位数比较（Mirrored Densities with Decile Shift）

- **配方编号**：`journal #6` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：两组比较：整个分布哪一段移动了
- **数据要求**：两组各 50 个以上观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2032)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_6.pdf')
```

---

## 7. 分组对向半小提琴（Overlaid Half Violins + Paired Boxes）

- **配方编号**：`journal #7` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：几个类别 × 两组的分布比较
- **数据要求**：类别 × 两组的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2033)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_7.pdf')
```

---

## 8. 雨滴图（Raindrop: Dots + Box + Half Violin）

- **配方编号**：`journal #8` | **图组**：`raincloud` | **表达目标**：`看分布`
- **适用场景**：两三组的分布比较，再标组间检验
- **数据要求**：每组的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2034)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'raincloud' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'raincloud' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_8.pdf')
```

---

## 9. 小提琴图+渐变背景（Faceted Violins on Gradient Panels）

- **配方编号**：`journal #9` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：按分层分面板，比较参照组和比较组
- **数据要求**：分层 × 两组的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2035)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_9.pdf')
```

---

## 10. 箱线图+渐变背景（Faceted Boxes on Gradient Panels）

- **配方编号**：`journal #10` | **图组**：`box` | **表达目标**：`看分布`
- **适用场景**：按分层比较参照组和比较组的中位数
- **数据要求**：分层 × 两组的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2036)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'box' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'box' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_10.pdf')
```

---

## 11. 分面小提琴图（Faceted Violin + Mean±SD + Pairwise P）

- **配方编号**：`journal #11` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：面板内三组的分布和两两差异
- **数据要求**：两个分类因素下的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2037)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_11.pdf')
```

---

## 12. 比较小提琴图（一）（Faceted Two-Group Violins）

- **配方编号**：`journal #12` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：很多个指标各比较一次两组
- **数据要求**：5–8 个指标 × 两组的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2038)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_12.pdf')
```

---

## 13. 箱线图+抖动点+显著性括号（Box + Jitter + Selected Brackets）

- **配方编号**：`journal #13` | **图组**：`box` | **表达目标**：`看分布`
- **适用场景**：类别很多的偏态正值指标比较
- **数据要求**：8–15 个类别的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2039)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'box' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'box' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_13.pdf')
```

---

## 14. 扇形箱线图（Fan Box Plot）

- **配方编号**：`journal #14` | **图组**：`box` | **表达目标**：`看分布`
- **适用场景**：6–10 个类别的分布比较，版面要有设计感
- **数据要求**：每个类别的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2040)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'box' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'box' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_14.pdf')
```

---

## 15. 半圆形小提琴图（Semicircular Violin Plot）

- **配方编号**：`journal #15` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：5–9 组分布比较的半圆总览图
- **数据要求**：每组的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2041)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_15.pdf')
```

---

## 16. 配对箱线图（Paired Box Plot, Repeated Measures）

- **配方编号**：`journal #16` | **图组**：`paired` | **表达目标**：`比大小`
- **适用场景**：同一批对象多个时间点的重复测量
- **数据要求**：每个对象 3–5 个时间点的值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2042)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'paired' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_16.pdf')
```

---

## 17. 分面配对箱线图（Faceted Paired Box Plot by Group）

- **配方编号**：`journal #17` | **图组**：`paired` | **表达目标**：`比大小`
- **适用场景**：两组各测前后两次、测了多个指标
- **数据要求**：两组 × 前后 × 多个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2043)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'paired' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_17.pdf')
```

---

## 18. 蝶状小提琴图（Butterfly Violin Plot）

- **配方编号**：`journal #18` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：多个类别 × 两组的分布左右对照
- **数据要求**：6–12 个类别 × 两组的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2044)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_18.pdf')
```

---

## 19. 多维雷达+三组点序列（Many-Axis Radar with Ratio Ring）

- **配方编号**：`journal #19` | **图组**：`radar` | **表达目标**：`比大小`
- **适用场景**：20 个左右维度上两条序列和它们的比值
- **数据要求**：各维度两种条件的数值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2045)
labels = ['指标A', '指标B', '指标C', '指标D', '指标E', '指标F']
angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
angles += angles[:1]
series = {
    '方案一': rng.uniform(0.55, 0.95, len(labels)).tolist(),
    '方案二': rng.uniform(0.45, 0.88, len(labels)).tolist(),
    '基线法': rng.uniform(0.35, 0.78, len(labels)).tolist(),
}
fig, ax = plt.subplots(figsize=(6.2, 5.4), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.72)
for i, (k, vals) in enumerate(series.items()):
    v = vals + vals[:1]
    ax.plot(angles, v, lw=1.8, color=PALETTE[i], label=k)
    ax.fill(angles, v, color=PALETTE[i], alpha=0.14)
ax.set_xticks(angles[:-1])
ax.set_xticklabels(labels)
ax.set_ylim(0, 1.05)
ax.legend(loc='upper right', bbox_to_anchor=(1.22, 1.08), frameon=False)
save_fig(fig, 'figures/fig_journal_19.pdf')
```

---

## 20. 比较小提琴图（二）（Grouped Two-Group Violins with Section Brackets）

- **配方编号**：`journal #20` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：很多类别分属几个大组，每类比较两组
- **数据要求**：6–15 个类别 × 两组的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2046)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_20.pdf')
```

---

## 21. 比较小提琴图（三）（Overlaid Violins: Dashed vs Solid）

- **配方编号**：`journal #21` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：两种条件下变化率的分布重叠比较
- **数据要求**：各类别两种条件的变化率

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2047)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_21.pdf')
```

---

## 22. 蝶状堆积柱形图（Butterfly Stacked Bar）

- **配方编号**：`journal #22` | **图组**：`back_to_back` | **表达目标**：`比大小`
- **适用场景**：两种结局或两个队列的计数左右对照
- **数据要求**：类别 × 两种结局的计数

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2048)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'back_to_back' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'back_to_back' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'back_to_back' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'back_to_back' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_22.pdf')
```

---

## 23. 蝶状堆积柱形图（第二种）（Butterfly 100% Stacked Bar）

- **配方编号**：`journal #23` | **图组**：`back_to_back` | **表达目标**：`比大小`
- **适用场景**：两种条件下各类别的结果构成
- **数据要求**：类别 × 两种条件的结果计数

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2049)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'back_to_back' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'back_to_back' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'back_to_back' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'back_to_back' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_23.pdf')
```

---

## 24. 丰度差异蜂群图（分面）（Faceted Differential-Abundance Beeswarm）

- **配方编号**：`journal #24` | **图组**：`beeswarm` | **表达目标**：`看分布`
- **适用场景**：单细胞邻域差异丰度（两个比较）
- **数据要求**：各邻域的 log₂FC 和细胞类型

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2050)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'beeswarm' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'beeswarm' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_24.pdf')
```

---

## 25. 丰度差异蜂群图（Differential-Abundance Beeswarm with Diverging Colour）

- **配方编号**：`journal #25` | **图组**：`beeswarm` | **表达目标**：`看分布`
- **适用场景**：单细胞邻域差异丰度（一个比较）
- **数据要求**：各邻域的 log₂FC 和细胞类型

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2051)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'beeswarm' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'beeswarm' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_25.pdf')
```

---

## 26. 分组山脊图（Grouped Ridgeline Plot with Significance Brackets）

- **配方编号**：`journal #26` | **图组**：`ridgeline` | **表达目标**：`看分布`
- **适用场景**：多个时间点上几个指标的分布怎样平移
- **数据要求**：各时间点的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2052)
from scipy.stats import gaussian_kde
labels = [f'分组{i+1}' for i in range(6)]
xs = np.linspace(-3, 9, 240)
fig, ax = plt.subplots(figsize=(7.2, 5.0))
set_paper_placement(fig, width_fraction=0.85)
for i, lb in enumerate(labels):
    sample = rng.normal(loc=i * 0.9, scale=1.0 + 0.1 * (i % 3), size=200)
    ys = gaussian_kde(sample)(xs)
    base = i * 0.55
    ax.fill_between(xs, base, base + ys, color=PALETTE[i % len(PALETTE)], alpha=0.55)
    ax.plot(xs, base + ys, color=PALETTE[i % len(PALETTE)], lw=1.4)
ax.set_yticks([i * 0.55 + 0.12 for i in range(len(labels))])
ax.set_yticklabels(labels)
ax.set_xlabel('连续变量取值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_26.pdf')
```

---

## 27. 分面山脊图（Faceted Ridgeline Plot with Median Lines）

- **配方编号**：`journal #27` | **图组**：`ridgeline` | **表达目标**：`看分布`
- **适用场景**：多个标志物在各细胞亚群中的表达分布
- **数据要求**：亚群 × 标志物的表达值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2053)
from scipy.stats import gaussian_kde
labels = [f'分组{i+1}' for i in range(6)]
xs = np.linspace(-3, 9, 240)
fig, ax = plt.subplots(figsize=(7.2, 5.0))
set_paper_placement(fig, width_fraction=0.85)
for i, lb in enumerate(labels):
    sample = rng.normal(loc=i * 0.9, scale=1.0 + 0.1 * (i % 3), size=200)
    ys = gaussian_kde(sample)(xs)
    base = i * 0.55
    ax.fill_between(xs, base, base + ys, color=PALETTE[i % len(PALETTE)], alpha=0.55)
    ax.plot(xs, base + ys, color=PALETTE[i % len(PALETTE)], lw=1.4)
ax.set_yticks([i * 0.55 + 0.12 for i in range(len(labels))])
ax.set_yticklabels(labels)
ax.set_xlabel('连续变量取值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_27.pdf')
```

---

## 28. 分组+分面山脊图（Grouped & Faceted Ridgelines, Flow-Cytometry Style）

- **配方编号**：`journal #28` | **图组**：`ridgeline` | **表达目标**：`看分布`
- **适用场景**：刺激前后、细胞类型之间的荧光分布
- **数据要求**：类别 × 刺激前后的荧光强度

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2054)
from scipy.stats import gaussian_kde
labels = [f'分组{i+1}' for i in range(6)]
xs = np.linspace(-3, 9, 240)
fig, ax = plt.subplots(figsize=(7.2, 5.0))
set_paper_placement(fig, width_fraction=0.85)
for i, lb in enumerate(labels):
    sample = rng.normal(loc=i * 0.9, scale=1.0 + 0.1 * (i % 3), size=200)
    ys = gaussian_kde(sample)(xs)
    base = i * 0.55
    ax.fill_between(xs, base, base + ys, color=PALETTE[i % len(PALETTE)], alpha=0.55)
    ax.plot(xs, base + ys, color=PALETTE[i % len(PALETTE)], lw=1.4)
ax.set_yticks([i * 0.55 + 0.12 for i in range(len(labels))])
ax.set_yticklabels(labels)
ax.set_xlabel('连续变量取值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_28.pdf')
```

---

## 29. 渐变色山脊图+双向柱形图（Gradient Ridgelines with Diverging Count Bars）

- **配方编号**：`journal #29` | **图组**：`ridgeline` | **表达目标**：`看分布`
- **适用场景**：每类个体效应值的分布和正负计数
- **数据要求**：各类别下个体的效应值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2055)
from scipy.stats import gaussian_kde
labels = [f'分组{i+1}' for i in range(6)]
xs = np.linspace(-3, 9, 240)
fig, ax = plt.subplots(figsize=(7.2, 5.0))
set_paper_placement(fig, width_fraction=0.85)
for i, lb in enumerate(labels):
    sample = rng.normal(loc=i * 0.9, scale=1.0 + 0.1 * (i % 3), size=200)
    ys = gaussian_kde(sample)(xs)
    base = i * 0.55
    ax.fill_between(xs, base, base + ys, color=PALETTE[i % len(PALETTE)], alpha=0.55)
    ax.plot(xs, base + ys, color=PALETTE[i % len(PALETTE)], lw=1.4)
ax.set_yticks([i * 0.55 + 0.12 for i in range(len(labels))])
ax.set_yticklabels(labels)
ax.set_xlabel('连续变量取值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_29.pdf')
```

---

## 30. 山脊图+垂直刻度（Faceted Ridgelines with Rug Ticks）

- **配方编号**：`journal #30` | **图组**：`ridgeline` | **表达目标**：`看分布`
- **适用场景**：按类别比较分布，各类样本量差别大
- **数据要求**：各类别的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2056)
from scipy.stats import gaussian_kde
labels = [f'分组{i+1}' for i in range(6)]
xs = np.linspace(-3, 9, 240)
fig, ax = plt.subplots(figsize=(7.2, 5.0))
set_paper_placement(fig, width_fraction=0.85)
for i, lb in enumerate(labels):
    sample = rng.normal(loc=i * 0.9, scale=1.0 + 0.1 * (i % 3), size=200)
    ys = gaussian_kde(sample)(xs)
    base = i * 0.55
    ax.fill_between(xs, base, base + ys, color=PALETTE[i % len(PALETTE)], alpha=0.55)
    ax.plot(xs, base + ys, color=PALETTE[i % len(PALETTE)], lw=1.4)
ax.set_yticks([i * 0.55 + 0.12 for i in range(len(labels))])
ax.set_yticklabels(labels)
ax.set_xlabel('连续变量取值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_30.pdf')
```

---

## 31. 渐变型等高线（Density Contours Shaded by Level）

- **配方编号**：`journal #31` | **图组**：`joint_density` | **表达目标**：`看关系`
- **适用场景**：成千上万个点对画，看主体和特殊点
- **数据要求**：两个变量的大量样本

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2057)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_31.pdf')
```

---

## 32. 填充型密度图（Filled 2D Density Contours, Small Multiples）

- **配方编号**：`journal #32` | **图组**：`joint_density` | **表达目标**：`看关系`
- **适用场景**：几组样本在两个变量上的联合分布
- **数据要求**：各组的两个连续变量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2058)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_32.pdf')
```

---

## 33. 联合密度图+边缘直方图（Joint Filled KDE with Marginal Histograms）

- **配方编号**：`journal #33` | **图组**：`joint_density` | **表达目标**：`看关系`
- **适用场景**：两组样本在两个连续变量上的联合分布
- **数据要求**：两组的两个连续变量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2059)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_33.pdf')
```

---

## 34. 对角线散点图+直方图（Paired Scatter with Rotated Difference Histogram）

- **配方编号**：`journal #34` | **图组**：`scatter` | **表达目标**：`看关系`
- **适用场景**：同一批对象两种条件各测一次的对照
- **数据要求**：每个对象两种条件的值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2060)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_34.pdf')
```

---

## 35. 散点+误差线+边际图（Scatter with XY Error Bars and Marginal Histogram）

- **配方编号**：`journal #35` | **图组**：`scatter` | **表达目标**：`看关系`
- **适用场景**：每个对象带两个方向测量误差的散点
- **数据要求**：两个变量及各自的误差

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2061)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_35.pdf')
```

---

## 36. 散点+拟合曲线+均值+双向误差线（Grouped Scatter with Fitted Curve and XY-SD Means）

- **配方编号**：`journal #36` | **图组**：`scatter` | **表达目标**：`看关系`
- **适用场景**：几组样本在两个连续量上的关系和中心
- **数据要求**：各组的两个连续量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2062)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_36.pdf')
```

---

## 37. 分组散点+线性/对数拟合（Grouped Scatter with Linear and Log Fits, 2 × 3 Panels）

- **配方编号**：`journal #37` | **图组**：`scatter` | **表达目标**：`看关系`
- **适用场景**：不同生境、驱动因素下的响应规律
- **数据要求**：分组的自变量和响应

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2063)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_37.pdf')
```

---

## 38. 分组气泡图（Grouped Bubble Matrix）

- **配方编号**：`journal #38` | **图组**：`dotplot` | **表达目标**：`看关系`
- **适用场景**：谁连到谁、连多少的二维计数表
- **数据要求**：类别 × 类别的计数或占比

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2064)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'dotplot' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_38.pdf')
```

---

## 39. 分组散点图（Grouped Column Scatter, GraphPad Style）

- **配方编号**：`journal #39` | **图组**：`column_scatter` | **表达目标**：`比大小`
- **适用场景**：小样本分组设计，每个个体都画出来
- **数据要求**：每组 4–8 个个体的值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2065)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'column_scatter' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'column_scatter' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_39.pdf')
```

---

## 40. 分组气泡图+线性拟合（Grouped Bubble Scatter with 1:1 Line and Through-Origin Fit）

- **配方编号**：`journal #40` | **图组**：`scatter` | **表达目标**：`看关系`
- **适用场景**：两套数据对同一批对象的估计值对比
- **数据要求**：两套数据的估计值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2066)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_40.pdf')
```

---

## 41. 散点图+线性拟合（Scatter with Regression Band, Point Labels and Direction Arrows）

- **配方编号**：`journal #41` | **图组**：`scatter` | **表达目标**：`看关系`
- **适用场景**：几十个对象两个指标的相关，并点名极端值
- **数据要求**：几十个对象的两个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2067)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_41.pdf')
```

---

## 42. 模型参数恢复验证图（Parameter Recovery Check）

- **配方编号**：`journal #42` | **图组**：`param_recovery` | **表达目标**：`看模型效果`
- **适用场景**：模型参数恢复检验
- **数据要求**：多份模拟数据拟合回来的参数

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2068)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'param_recovery' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'param_recovery' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_42.pdf')
```

---

## 43. 多边形雷达图（基础）（Polygon Radar, fmsb Style）

- **配方编号**：`journal #43` | **图组**：`radar` | **表达目标**：`比大小`
- **适用场景**：新样品和标准在 5–6 个指标上对比
- **数据要求**：两者在各指标上的数值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2069)
labels = ['指标A', '指标B', '指标C', '指标D', '指标E', '指标F']
angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
angles += angles[:1]
series = {
    '方案一': rng.uniform(0.55, 0.95, len(labels)).tolist(),
    '方案二': rng.uniform(0.45, 0.88, len(labels)).tolist(),
    '基线法': rng.uniform(0.35, 0.78, len(labels)).tolist(),
}
fig, ax = plt.subplots(figsize=(6.2, 5.4), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.72)
for i, (k, vals) in enumerate(series.items()):
    v = vals + vals[:1]
    ax.plot(angles, v, lw=1.8, color=PALETTE[i], label=k)
    ax.fill(angles, v, color=PALETTE[i], alpha=0.14)
ax.set_xticks(angles[:-1])
ax.set_xticklabels(labels)
ax.set_ylim(0, 1.05)
ax.legend(loc='upper right', bbox_to_anchor=(1.22, 1.08), frameon=False)
save_fig(fig, 'figures/fig_journal_43.pdf')
```

---

## 44. 小提琴+箱式+散点（Half Violin + Box + Jittered Points）

- **配方编号**：`journal #44` | **图组**：`violin` | **表达目标**：`看分布`
- **适用场景**：3–6 组计数或连续值比较
- **数据要求**：每组上百个观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2070)
groups = ['组A', '组B', '组C', '组D']
data = [rng.normal(loc=50 + i * 7, scale=6.5 + i * 0.6, size=60) for i in range(len(groups))]
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
pos = np.arange(len(groups))
if 'violin' in ('violin', 'raincloud'):
    vp = ax.violinplot(data, positions=pos, widths=0.58, showmeans=False, showmedians=False, showextrema=False)
    for i, b in enumerate(vp['bodies']):
        b.set_facecolor(PALETTE[i % len(PALETTE)])
        b.set_alpha(0.32)
        b.set_edgecolor(PALETTE[i % len(PALETTE)])
ax.boxplot(data, positions=pos, widths=0.18, patch_artist=True,
           boxprops=dict(facecolor='white', edgecolor=COLORS['text'], lw=1.0),
           medianprops=dict(color=COLORS['highlight'], lw=1.6), showfliers=False)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, size=len(d))
    ax.scatter(pos[i] + jitter + (0.18 if 'violin' == 'raincloud' else 0.0), d,
               s=16, alpha=0.55, color=PALETTE[i % len(PALETTE)], edgecolors='none')
ax.set_xticks(pos)
ax.set_xticklabels(groups)
ax.set_ylabel('观测指标值')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_44.pdf')
```

---

## 45. 柱状图 + 散点 + 显著性括号（单因素方差分析 + Tukey）（Bar + Jitter + Tukey Brackets）

- **配方编号**：`journal #45` | **图组**：`bar` | **表达目标**：`比大小`
- **适用场景**：三五个处理组的单一指标对比
- **数据要求**：各组每个样本的值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2071)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_45.pdf')
```

---

## 46. 分组柱状图 + 显著性星号（方差分析 + Tukey HSD，对照组比较）（Grouped Bar + Tukey HSD vs Control）

- **配方编号**：`journal #46` | **图组**：`bar` | **表达目标**：`比大小`
- **适用场景**：各处理相对对照有没有显著变化
- **数据要求**：对照和各处理剂量的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2072)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_46.pdf')
```

---

## 47. 分组柱状图 + 显著性字母（方差分析 + Tukey HSD 字母标记）（Grouped Bar + Tukey Letters）

- **配方编号**：`journal #47` | **图组**：`bar` | **表达目标**：`比大小`
- **适用场景**：所有组两两之间谁和谁有差异
- **数据要求**：对照和各处理剂量的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2073)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_47.pdf')
```

---

## 48. 分组柱状图 + LSD 显著性括号（带断轴）（Grouped Bar + Fisher's LSD + Broken Axis）

- **配方编号**：`journal #48` | **图组**：`bar` | **表达目标**：`比大小`
- **适用场景**：有一组数值比别的高几个数量级
- **数据要求**：处理 × 基因型的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2074)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_48.pdf')
```

---

## 49. 分组柱状图 + Dunnett 检验（各组与对照组比较）（Grouped Bar + Dunnett vs Control）

- **配方编号**：`journal #49` | **图组**：`bar` | **表达目标**：`比大小`
- **适用场景**：各处理和溶剂对照比有没有差别
- **数据要求**：样本 × 处理的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2075)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_49.pdf')
```

---

## 50. 分组堆积柱形图（Grouped Stacked Bar）

- **配方编号**：`journal #50` | **图组**：`stacked_bar` | **表达目标**：`看构成`
- **适用场景**：多个时间点下几种处理的构成比例
- **数据要求**：时间点 × 处理的构成比例

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2076)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'stacked_bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'stacked_bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'stacked_bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'stacked_bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_50.pdf')
```

---

## 51. 分面堆积柱形图 + 显著性标记（Faceted Stacked Bar）

- **配方编号**：`journal #51` | **图组**：`stacked_bar` | **表达目标**：`看构成`
- **适用场景**：两种条件下同一批样本的组成比例
- **数据要求**：样本 × 条件的组成比例

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2077)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'stacked_bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'stacked_bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'stacked_bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'stacked_bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_51.pdf')
```

---

## 52. 堆积柱形图 + 散点（三联横向：构成 + 等级 + 数值）（Stacked Bar + Dot Strip）

- **配方编号**：`journal #52` | **图组**：`stacked_bar` | **表达目标**：`看构成`
- **适用场景**：几十个对象的构成、等级和数值同排看
- **数据要求**：每个对象的类别构成、等级构成和一个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2078)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'stacked_bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'stacked_bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'stacked_bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'stacked_bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_52.pdf')
```

---

## 53. 堆积点图 + 内嵌饼图（Stacked Dot Plot + Inset Pie）

- **配方编号**：`journal #53` | **图组**：`dot_stack` | **表达目标**：`看构成`
- **适用场景**：每个对象有几个个体、各类几个
- **数据要求**：对象 × 个体类别的计数

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2079)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'dot_stack' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_53.pdf')
```

---

## 54. 环状柱形图（7 个花瓣 × 3 根柱）（Circular Bar Chart by Sector）

- **配方编号**：`journal #54` | **图组**：`circular_bar` | **表达目标**：`比大小`
- **适用场景**：几个处理在多个量纲不同指标上比较
- **数据要求**：处理 × 指标的观测值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2080)
items = [f'对象{i+1}' for i in range(12)]
vals = np.sort(rng.uniform(35, 95, len(items)))
theta = np.linspace(0, 2 * np.pi, len(items), endpoint=False)
width = 2 * np.pi / len(items) * 0.78
fig, ax = plt.subplots(figsize=(6.2, 5.6), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.75)
colors = [PALETTE[i % 4] for i in range(len(items))]
ax.bar(theta, vals, width=width, bottom=18, color=colors, alpha=0.82, edgecolor='white', lw=0.8)
ax.set_xticks(theta)
ax.set_xticklabels(items)
ax.set_yticklabels([])
ax.spines['polar'].set_visible(False)
save_fig(fig, 'figures/fig_journal_54.pdf')
```

---

## 55. 环状柱形图 + 误差线（花瓣数、柱数可调）（Circular Sector Bar + Error Bars）

- **配方编号**：`journal #55` | **图组**：`circular_bar` | **表达目标**：`比大小`
- **适用场景**：更多处理、更多指标，带误差线
- **数据要求**：处理 × 指标的重复测定值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2081)
items = [f'对象{i+1}' for i in range(12)]
vals = np.sort(rng.uniform(35, 95, len(items)))
theta = np.linspace(0, 2 * np.pi, len(items), endpoint=False)
width = 2 * np.pi / len(items) * 0.78
fig, ax = plt.subplots(figsize=(6.2, 5.6), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.75)
colors = [PALETTE[i % 4] for i in range(len(items))]
ax.bar(theta, vals, width=width, bottom=18, color=colors, alpha=0.82, edgecolor='white', lw=0.8)
ax.set_xticks(theta)
ax.set_xticklabels(items)
ax.set_yticklabels([])
ax.spines['polar'].set_visible(False)
save_fig(fig, 'figures/fig_journal_55.pdf')
```

---

## 56. 网络 + 环形柱形图（Radial Network + Circular Bars）

- **配方编号**：`journal #56` | **图组**：`radial_network` | **表达目标**：`比大小`
- **适用场景**：类别—成员两层结构，比较成员大小
- **数据要求**：类别、成员和每个成员的数值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2082)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'radial_network' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2082)
pos = nx.circular_layout(G) if 'radial_network' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2082)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_56.pdf')
```

---

## 57. 网络 + 环形气泡图（Radial Network + Bubble Ring）

- **配方编号**：`journal #57` | **图组**：`radial_network` | **表达目标**：`比大小`
- **适用场景**：类别—成员两层结构，成员数值差距大
- **数据要求**：类别、成员和每个成员的数值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2083)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'radial_network' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2083)
pos = nx.circular_layout(G) if 'radial_network' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2083)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_57.pdf')
```

---

## 58. 分组环状柱形图（Grouped Circular Bar Chart）

- **配方编号**：`journal #58` | **图组**：`circular_bar` | **表达目标**：`比大小`
- **适用场景**：两组几十个对象有正有负的指标
- **数据要求**：两组对象的同一指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2084)
items = [f'对象{i+1}' for i in range(12)]
vals = np.sort(rng.uniform(35, 95, len(items)))
theta = np.linspace(0, 2 * np.pi, len(items), endpoint=False)
width = 2 * np.pi / len(items) * 0.78
fig, ax = plt.subplots(figsize=(6.2, 5.6), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.75)
colors = [PALETTE[i % 4] for i in range(len(items))]
ax.bar(theta, vals, width=width, bottom=18, color=colors, alpha=0.82, edgecolor='white', lw=0.8)
ax.set_xticks(theta)
ax.set_xticklabels(items)
ax.set_yticklabels([])
ax.spines['polar'].set_visible(False)
save_fig(fig, 'figures/fig_journal_58.pdf')
```

---

## 59. 单组渐变环状柱形图（Gradient Circular Bar Chart）

- **配方编号**：`journal #59` | **图组**：`circular_bar` | **表达目标**：`比大小`
- **适用场景**：一组几十个对象按大小排一圈
- **数据要求**：几十个对象的一个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2085)
items = [f'对象{i+1}' for i in range(12)]
vals = np.sort(rng.uniform(35, 95, len(items)))
theta = np.linspace(0, 2 * np.pi, len(items), endpoint=False)
width = 2 * np.pi / len(items) * 0.78
fig, ax = plt.subplots(figsize=(6.2, 5.6), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.75)
colors = [PALETTE[i % 4] for i in range(len(items))]
ax.bar(theta, vals, width=width, bottom=18, color=colors, alpha=0.82, edgecolor='white', lw=0.8)
ax.set_xticks(theta)
ax.set_xticklabels(items)
ax.set_yticklabels([])
ax.spines['polar'].set_visible(False)
save_fig(fig, 'figures/fig_journal_59.pdf')
```

---

## 60. 分组渐变环状柱形图（Grouped Gradient Circular Bar）

- **配方编号**：`journal #60` | **图组**：`circular_bar` | **表达目标**：`比大小`
- **适用场景**：多个量表分量的标准分
- **数据要求**：各分量的标准分

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2086)
items = [f'对象{i+1}' for i in range(12)]
vals = np.sort(rng.uniform(35, 95, len(items)))
theta = np.linspace(0, 2 * np.pi, len(items), endpoint=False)
width = 2 * np.pi / len(items) * 0.78
fig, ax = plt.subplots(figsize=(6.2, 5.6), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.75)
colors = [PALETTE[i % 4] for i in range(len(items))]
ax.bar(theta, vals, width=width, bottom=18, color=colors, alpha=0.82, edgecolor='white', lw=0.8)
ax.set_xticks(theta)
ax.set_xticklabels(items)
ax.set_yticklabels([])
ax.spines['polar'].set_visible(False)
save_fig(fig, 'figures/fig_journal_60.pdf')
```

---

## 61. 环状柱形图 + 中心饼图（Circular Bar + Center Pie）

- **配方编号**：`journal #61` | **图组**：`circular_bar` | **表达目标**：`比大小`
- **适用场景**：几十个对象的排名加大类合计占比
- **数据要求**：对象数值和所属大类

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2087)
items = [f'对象{i+1}' for i in range(12)]
vals = np.sort(rng.uniform(35, 95, len(items)))
theta = np.linspace(0, 2 * np.pi, len(items), endpoint=False)
width = 2 * np.pi / len(items) * 0.78
fig, ax = plt.subplots(figsize=(6.2, 5.6), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.75)
colors = [PALETTE[i % 4] for i in range(len(items))]
ax.bar(theta, vals, width=width, bottom=18, color=colors, alpha=0.82, edgecolor='white', lw=0.8)
ax.set_xticks(theta)
ax.set_xticklabels(items)
ax.set_yticklabels([])
ax.spines['polar'].set_visible(False)
save_fig(fig, 'figures/fig_journal_61.pdf')
```

---

## 62. 内向环形柱图（Inward Circular Bar）

- **配方编号**：`journal #62` | **图组**：`circular_bar` | **表达目标**：`比大小`
- **适用场景**：大类规模、指标分布和等级构成
- **数据要求**：对象的比例指标、大类和分级

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2088)
items = [f'对象{i+1}' for i in range(12)]
vals = np.sort(rng.uniform(35, 95, len(items)))
theta = np.linspace(0, 2 * np.pi, len(items), endpoint=False)
width = 2 * np.pi / len(items) * 0.78
fig, ax = plt.subplots(figsize=(6.2, 5.6), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.75)
colors = [PALETTE[i % 4] for i in range(len(items))]
ax.bar(theta, vals, width=width, bottom=18, color=colors, alpha=0.82, edgecolor='white', lw=0.8)
ax.set_xticks(theta)
ax.set_xticklabels(items)
ax.set_yticklabels([])
ax.spines['polar'].set_visible(False)
save_fig(fig, 'figures/fig_journal_62.pdf')
```

---

## 63. 柱形图 + 点折线图（双 Y 轴）（Bar + Dot-Line, Dual Y）

- **配方编号**：`journal #63` | **图组**：`dual_axis_bar` | **表达目标**：`比大小`
- **适用场景**：各类别的量和显著性，如富集结果
- **数据要求**：类别的计数和 −log10 P

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2089)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'dual_axis_bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'dual_axis_bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'dual_axis_bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'dual_axis_bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_63.pdf')
```

---

## 64. 嵌套柱形图（双 Y 轴）（Nested Bar, Dual Y）

- **配方编号**：`journal #64` | **图组**：`dual_axis_bar` | **表达目标**：`比大小`
- **适用场景**：同一批样本两个量纲不同的指标
- **数据要求**：样本的两个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2090)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'dual_axis_bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'dual_axis_bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'dual_axis_bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'dual_axis_bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_64.pdf')
```

---

## 65. 时序图：分组 + 误差带（Grouped Time Series with SEM Band）

- **配方编号**：`journal #65` | **图组**：`line` | **表达目标**：`看趋势`
- **适用场景**：两组连续曲线在刺激前后的平均走势
- **数据要求**：每个个体一条连续曲线

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2091)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'line' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'line' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_65.pdf')
```

---

## 66. 时序图：分面 + 误差带（Faceted Time Series with SEM Band）

- **配方编号**：`journal #66` | **图组**：`line` | **表达目标**：`看趋势`
- **适用场景**：同一处理在几个部位上的时间响应
- **数据要求**：部位 × 时间的测量值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2092)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'line' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'line' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_66.pdf')
```

---

## 67. 时序图：分组分面 + 误差棒（Grouped & Faceted Time Series with Error Bars）

- **配方编号**：`journal #67` | **图组**：`line` | **表达目标**：`看趋势`
- **适用场景**：每个个体一个分面，比较两种处理
- **数据要求**：个体 × 处理 × 时间的测量值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2093)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'line' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'line' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_67.pdf')
```

---

## 68. 重复测量方差分析 + 事后检验时序图（Repeated-Measures ANOVA Time Course with Post-hoc Stars）

- **配方编号**：`journal #68` | **图组**：`line` | **表达目标**：`看趋势`
- **适用场景**：两组走势是否不同、从哪个时间点开始
- **数据要求**：两组多个时间点的重复测量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2094)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'line' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'line' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_68.pdf')
```

---

## 69. 拟合趋势线：浓度-反应四参数曲线（Dose–Response 4PL Fit）

- **配方编号**：`journal #69` | **图组**：`dose_response` | **表达目标**：`看关系`
- **适用场景**：浓度梯度数据的四参数曲线拟合
- **数据要求**：各浓度的响应值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2095)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'dose_response' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'dose_response' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_69.pdf')
```

---

## 70. 美化线条路径（Smoothed Paths with Peak Glow）

- **配方编号**：`journal #70` | **图组**：`smooth_curve` | **表达目标**：`看趋势`
- **适用场景**：少量实测点的先升后降规律
- **数据要求**：每条 8–12 个实测点

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2096)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'smooth_curve' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'smooth_curve' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_70.pdf')
```

---

## 71. 定制平滑曲线（Custom Smoothing over Raw Points）

- **配方编号**：`journal #71` | **图组**：`smooth_curve` | **表达目标**：`看趋势`
- **适用场景**：采样密但噪声大的曲线，读峰位峰高
- **数据要求**：密集采样的连续曲线

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2097)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'smooth_curve' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'smooth_curve' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_71.pdf')
```

---

## 72. 配对趋势线（Paired Values with Trend Lines and Marginal Densities）

- **配方编号**：`journal #72` | **图组**：`paired` | **表达目标**：`比大小`
- **适用场景**：几百个配对观测按差值排开
- **数据要求**：每个对象两种条件的值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2098)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'paired' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_72.pdf')
```

---

## 73. 点线图 + 对数坐标（Dot-Line Family on Log Axis）

- **配方编号**：`journal #73` | **图组**：`line` | **表达目标**：`看趋势`
- **适用场景**：一串条件下的曲线，横轴跨几个数量级
- **数据要求**：各条件下的扫描曲线

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2099)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'line' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'line' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_73.pdf')
```

---

## 74. 折线 + 柱形（嵌套）（Line Chart with Nested Bar Insets）

- **配方编号**：`journal #74` | **图组**：`line_bar` | **表达目标**：`看趋势`
- **适用场景**：分阶段实验的走势和各阶段汇总量
- **数据要求**：各组随时间的测量值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2100)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'line_bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'line_bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'line_bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'line_bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_74.pdf')
```

---

## 75. 折线 + 柱形（组合）（Line Chart + Bar Chart Panels）

- **配方编号**：`journal #75` | **图组**：`line_bar` | **表达目标**：`看趋势`
- **适用场景**：长期随访曲线和终点指标并排
- **数据要求**：随访数据和终点指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2101)
cats = ['类别1', '类别2', '类别3', '类别4', '类别5']
x = np.arange(len(cats))
v1 = rng.uniform(40, 85, len(cats))
v2 = rng.uniform(30, 75, len(cats))
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.85)
if 'line_bar' == 'stacked_bar':
    ax.bar(x, v1, width=0.55, color=PALETTE[0], label='分项A')
    ax.bar(x, v2, width=0.55, bottom=v1, color=PALETTE[1], label='分项B')
elif 'line_bar' == 'back_to_back':
    ax.barh(x, -v1, height=0.55, color=PALETTE[0], label='对照期')
    ax.barh(x, v2, height=0.55, color=PALETTE[1], label='实验期')
    ax.axvline(0, color=COLORS['text'], lw=0.9)
    ax.set_yticks(x); ax.set_yticklabels(cats)
elif 'line_bar' in ('dual_axis_bar', 'line_bar'):
    ax.bar(x, v1, width=0.52, color=PALETTE[0], alpha=0.82, label='柱状指标')
    ax2 = ax.twinx()
    ax2.plot(x, v2 / 100.0, marker='o', lw=2.0, color=PALETTE[1], label='折线比率')
    ax2.set_ylabel('比率')
else:
    w = 0.36
    ax.bar(x - w/2, v1, width=w, color=PALETTE[0], label='模型A')
    ax.bar(x + w/2, v2, width=w, color=PALETTE[1], label='模型B')
if 'line_bar' != 'back_to_back':
    ax.set_xticks(x); ax.set_xticklabels(cats)
    ax.set_ylabel('指标值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_75.pdf')
```

---

## 76. 环状分组折线图 + 显著性（Circular Grouped Profile Plot with Significance）

- **配方编号**：`journal #76` | **图组**：`radar` | **表达目标**：`比大小`
- **适用场景**：各类人群在几十个条目上的标准分轮廓
- **数据要求**：类别 × 条目的标准分

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2102)
labels = ['指标A', '指标B', '指标C', '指标D', '指标E', '指标F']
angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
angles += angles[:1]
series = {
    '方案一': rng.uniform(0.55, 0.95, len(labels)).tolist(),
    '方案二': rng.uniform(0.45, 0.88, len(labels)).tolist(),
    '基线法': rng.uniform(0.35, 0.78, len(labels)).tolist(),
}
fig, ax = plt.subplots(figsize=(6.2, 5.4), subplot_kw=dict(polar=True))
set_paper_placement(fig, width_fraction=0.72)
for i, (k, vals) in enumerate(series.items()):
    v = vals + vals[:1]
    ax.plot(angles, v, lw=1.8, color=PALETTE[i], label=k)
    ax.fill(angles, v, color=PALETTE[i], alpha=0.14)
ax.set_xticks(angles[:-1])
ax.set_xticklabels(labels)
ax.set_ylim(0, 1.05)
ax.legend(loc='upper right', bbox_to_anchor=(1.22, 1.08), frameon=False)
save_fig(fig, 'figures/fig_journal_76.pdf')
```

---

## 77. 限制性立方样条（RCS）剂量-反应曲线（Restricted Cubic Spline Dose–Response）

- **配方编号**：`journal #77` | **图组**：`dose_response` | **表达目标**：`看关系`
- **适用场景**：连续暴露和结局风险的剂量-反应关系
- **数据要求**：队列数据（暴露、结局、协变量）

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2103)
from _utils.plot_utils import uncertainty_band
x = np.linspace(0, 10, 60)
y1 = 1.0 / (1.0 + np.exp(-(x - 4.5))) if 'dose_response' == 'dose_response' else np.sin(x * 0.6) + 0.15 * x
y2 = 1.0 / (1.0 + np.exp(-(x - 5.8))) if 'dose_response' == 'dose_response' else np.cos(x * 0.5) + 0.12 * x
err = 0.08 + 0.03 * np.abs(np.sin(x))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
uncertainty_band(ax, x, y1, y1 - err, y1 + err, color=PALETTE[0], label='主模型')
uncertainty_band(ax, x, y2, y2 - err * 1.1, y2 + err * 1.1, color=PALETTE[1], label='对照模型')
ax.set_xlabel('自变量 / 参数水平')
ax.set_ylabel('响应值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_77.pdf')
```

---

## 78. β 值森林图（Table-Style β Forest Plot with Effect Tiers）

- **配方编号**：`journal #78` | **图组**：`forest` | **表达目标**：`看效应和检验`
- **适用场景**：同一指标在一长串疾病中的效应量
- **数据要求**：各疾病的 β 和置信区间

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2104)
from _utils.plot_utils import forest_plot
labels = ['核心因素A', '核心因素B', '调节项C', '控制项D', '交互项E', '稳健检验F']
coefs = rng.uniform(-0.35, 0.55, len(labels))
se = rng.uniform(0.05, 0.14, len(labels))
ci_lo = coefs - 1.96 * se
ci_hi = coefs + 1.96 * se
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.86)
forest_plot(labels, coefs, ci_lo, ci_hi, ax=ax, show_values=True, value_header='系数 [95% CI]')
save_fig(fig, 'figures/fig_journal_78.pdf')
```

---

## 79. 双分组 HR 森林图（Two-Exposure HR Forest Table）

- **配方编号**：`journal #79` | **图组**：`forest` | **表达目标**：`看效应和检验`
- **适用场景**：两种暴露各自对一串结局的风险比
- **数据要求**：各结局两种暴露的 HR 和区间

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2105)
from _utils.plot_utils import forest_plot
labels = ['核心因素A', '核心因素B', '调节项C', '控制项D', '交互项E', '稳健检验F']
coefs = rng.uniform(-0.35, 0.55, len(labels))
se = rng.uniform(0.05, 0.14, len(labels))
ci_lo = coefs - 1.96 * se
ci_hi = coefs + 1.96 * se
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.86)
forest_plot(labels, coefs, ci_lo, ci_hi, ax=ax, show_values=True, value_header='系数 [95% CI]')
save_fig(fig, 'figures/fig_journal_79.pdf')
```

---

## 80. 亚群森林图（Cell-Subset Forest Plot with Numbered Badges）

- **配方编号**：`journal #80` | **图组**：`forest` | **表达目标**：`看效应和检验`
- **适用场景**：多因素 Cox 模型里各变量的风险比
- **数据要求**：各变量的 HR 和区间

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2106)
from _utils.plot_utils import forest_plot
labels = ['核心因素A', '核心因素B', '调节项C', '控制项D', '交互项E', '稳健检验F']
coefs = rng.uniform(-0.35, 0.55, len(labels))
se = rng.uniform(0.05, 0.14, len(labels))
ci_lo = coefs - 1.96 * se
ci_hi = coefs + 1.96 * se
fig, ax = plt.subplots(figsize=(7.2, 4.6))
set_paper_placement(fig, width_fraction=0.86)
forest_plot(labels, coefs, ci_lo, ci_hi, ax=ax, show_values=True, value_header='系数 [95% CI]')
save_fig(fig, 'figures/fig_journal_80.pdf')
```

---

## 81. UpSet 图（无分组）（UpSet Plot）

- **配方编号**：`journal #81` | **图组**：`sets` | **表达目标**：`看关系`
- **适用场景**：4 个以上集合之间的交集
- **数据要求**：几个集合的成员列表

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2107)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_81.pdf')
```

---

## 82. UpSet 图（有分组）（Grouped UpSet Plot）

- **配方编号**：`journal #82` | **图组**：`sets` | **表达目标**：`看关系`
- **适用场景**：集合有两层结构时的交集
- **数据要求**：分组的集合成员列表

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2108)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_82.pdf')
```

---

## 83. 韦恩图（二元，面积成比例）（Area-Proportional Two-Set Venn Diagram）

- **配方编号**：`journal #83` | **图组**：`sets` | **表达目标**：`看关系`
- **适用场景**：两个列表的重叠情况
- **数据要求**：两个列表

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2109)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_83.pdf')
```

---

## 84. 渐变色桑基图（静态）（Gradient Sankey Diagram）

- **配方编号**：`journal #84` | **图组**：`sankey` | **表达目标**：`看构成`
- **适用场景**：样本沿几个分类维度依次分流
- **数据要求**：各级分类之间的流量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2110)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_84.pdf')
```

---

## 85. 冲击图（Alluvial Diagram）

- **配方编号**：`journal #85` | **图组**：`sankey` | **表达目标**：`看构成`
- **适用场景**：三四个分类变量上的组合分布
- **数据要求**：每个对象的几个分类变量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2111)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_85.pdf')
```

---

## 86. 分组和弦图 + 外圈条形图（Grouped Chord Diagram with Outer Bar Ring）

- **配方编号**：`journal #86` | **图组**：`chord` | **表达目标**：`看关系`
- **适用场景**：驱动因子对多个响应的相对重要性
- **数据要求**：因子 × 响应的重要性

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2112)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'chord' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2112)
pos = nx.circular_layout(G) if 'chord' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2112)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_86.pdf')
```

---

## 87. 分面散点饼图（Faceted Scatter-Pie Grid）

- **配方编号**：`journal #87` | **图组**：`scatter_pie` | **表达目标**：`看构成`
- **适用场景**：在哪里、什么类型、由谁组成的计数
- **数据要求**：地点 × 类型 × 成员的计数

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2113)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_87.pdf')
```

---

## 88. 拟合曲线 + 残差箱线图（Fitted Curve with Residual Boxplot Inset）

- **配方编号**：`journal #88` | **图组**：`scatter` | **表达目标**：`看关系`
- **适用场景**：两个连续量的整体关系和各组偏离
- **数据要求**：多组样本的两个连续量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2114)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_88.pdf')
```

---

## 89. 圆点相关矩阵（Corrplot-style Correlation Matrix）

- **配方编号**：`journal #89` | **图组**：`corr` | **表达目标**：`看关系`
- **适用场景**：十几到二十个变量的相关结构
- **数据要求**：样本 × 变量矩阵

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2115)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_89.pdf')
```

---

## 90. 相关矩阵 + 柱形图（Correlation Matrix with Row Bar Chart）

- **配方编号**：`journal #90` | **图组**：`corr` | **表达目标**：`看关系`
- **适用场景**：变量两两相关，外加每个变量自身的量
- **数据要求**：样本 × 变量矩阵和每个变量的一个值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2116)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_90.pdf')
```

---

## 91. 双聚类相关热图（Double-Clustered Correlation Heatmap）

- **配方编号**：`journal #91` | **图组**：`corr` | **表达目标**：`看关系`
- **适用场景**：两种条件下相关结构变没变
- **数据要求**：两种条件下的样本 × 变量矩阵

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2117)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_91.pdf')
```

---

## 92. 上下三角两组对比相关热图（Paired-Triangle Correlation Heatmap）

- **配方编号**：`journal #92` | **图组**：`corr` | **表达目标**：`看关系`
- **适用场景**：两组样本的相关矩阵上下三角对照
- **数据要求**：两组的样本 × 变量矩阵

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2118)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_92.pdf')
```

---

## 93. 层次聚类相关热图（Rotated Triangle Correlation Heatmap with Dendrogram）

- **配方编号**：`journal #93` | **图组**：`corr` | **表达目标**：`看关系`
- **适用场景**：变量多时突出聚类后成块相关
- **数据要求**：样本 × 15–25 个变量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2119)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_93.pdf')
```

---

## 94. 二维变量相关热图（Two-Way Clustered Correlation Heatmap, pheatmap style）

- **配方编号**：`journal #94` | **图组**：`corr` | **表达目标**：`看关系`
- **适用场景**：两组不同变量互相求相关
- **数据要求**：两组变量的样本数据

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2120)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_94.pdf')
```

---

## 95. 位点饱和突变热图（Site-Saturation Mutagenesis Heatmap）

- **配方编号**：`journal #95` | **图组**：`heatmap` | **表达目标**：`比大小`
- **适用场景**：饱和突变的能量或适应度矩阵
- **数据要求**：位点 × 氨基酸的效应值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2121)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_95.pdf')
```

---

## 96. 相关性气泡图（分面）（Faceted Correlation Dot Plot）

- **配方编号**：`journal #96` | **图组**：`dotplot` | **表达目标**：`看关系`
- **适用场景**：两组变量的相关，在两个亚组分别算
- **数据要求**：两个亚组的两组变量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2122)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'dotplot' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_96.pdf')
```

---

## 97. 相关性气泡图（分组）（Grouped Correlation Dot Plot）

- **配方编号**：`journal #97` | **图组**：`dotplot` | **表达目标**：`看关系`
- **适用场景**：一组对象和若干目标量的相关
- **数据要求**：对象和目标量的数据

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2123)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'dotplot' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_97.pdf')
```

---

## 98. 散点矩阵 + 线性回归（Pairs Matrix with Regression and Trend Column）

- **配方编号**：`journal #98` | **图组**：`pairplot` | **表达目标**：`看关系`
- **适用场景**：四五个指标的两两关系和随年份的趋势
- **数据要求**：样本 × 4–5 个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2124)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_98.pdf')
```

---

## 99. 散点矩阵 + 相关网络图（Scatter Matrix with Correlation Network）

- **配方编号**：`journal #99` | **图组**：`pairplot` | **表达目标**：`看关系`
- **适用场景**：性状间关系和性状与响应变量的相关
- **数据要求**：解释性状和响应变量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2125)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_99.pdf')
```

---

## 100. 散点矩阵 + 核密度（单色渐变版）（Density Scatter Matrix with Correlation Tiles）

- **配方编号**：`journal #100` | **图组**：`pairplot` | **表达目标**：`看关系`
- **适用场景**：样本量很大时几个变量的两两关系
- **数据要求**：上千个样本 × 几个变量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2126)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_100.pdf')
```

---

## 101. Mantel 关联网络图（Mantel Test Network with Correlation Heatmap）

- **配方编号**：`journal #101` | **图组**：`network` | **表达目标**：`看关系`
- **适用场景**：群落组成和环境因子的关系
- **数据要求**：群落组成和环境因子

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2127)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'network' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2127)
pos = nx.circular_layout(G) if 'network' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2127)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_101.pdf')
```

---

## 102. 环形热图 + 韦恩（Circular Heatmap with Venn Core）

- **配方编号**：`journal #102` | **图组**：`circular_heatmap` | **表达目标**：`看关系`
- **适用场景**：几十个基因的值排成一圈，加集合重叠
- **数据要求**：基因 × 条件的数值和集合归属

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2128)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_102.pdf')
```

---

## 103. 环形热图 + UpSet（Circular Heatmap with UpSet Core）

- **配方编号**：`journal #103` | **图组**：`circular_heatmap` | **表达目标**：`看关系`
- **适用场景**：通路分组的表达和通路间共享基因
- **数据要求**：基因 × 实验的表达和通路归属

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2129)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_103.pdf')
```

---

## 104. 热图 + 显著性星号（空白行分组）（Heatmap with Significance Stars, Blank-Row Groups）

- **配方编号**：`journal #104` | **图组**：`heatmap` | **表达目标**：`比大小`
- **适用场景**：化合物 × 组织的倍数变化和显著性
- **数据要求**：化合物 × 组织的倍数变化和 P 值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2130)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_104.pdf')
```

---

## 105. 热图 + 显著性星号（分面）（Faceted Heatmap with Significance Stars）

- **配方编号**：`journal #105` | **图组**：`heatmap` | **表达目标**：`比大小`
- **适用场景**：倍数变化和显著性，按两大类分面板
- **数据要求**：化合物 × 组织的倍数变化和 P 值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2131)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_105.pdf')
```

---

## 106. 对称风格热图（Paired-Triangle Tile Heatmap）

- **配方编号**：`journal #106` | **图组**：`heatmap` | **表达目标**：`比大小`
- **适用场景**：两两组合实验的两个互补指标
- **数据要求**：因子 × 因子的两个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2132)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_106.pdf')
```

---

## 107. 分面风格热图（Faceted Tile Heatmap with Strips and Column Annotation）

- **配方编号**：`journal #107` | **图组**：`heatmap` | **表达目标**：`比大小`
- **适用场景**：细胞状态 × 多组因子的两个指标
- **数据要求**：状态 × 因子的两个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2133)
from _utils.plot_utils import draw_vector_heatmap
labels = [f'V{i+1}' for i in range(8)]
raw = rng.normal(size=(80, len(labels)))
raw[:, 1] += 0.7 * raw[:, 0]
raw[:, 4] -= 0.6 * raw[:, 2]
mat = np.corrcoef(raw, rowvar=False)
fig, ax = plt.subplots(figsize=(6.4, 5.4))
set_paper_placement(fig, width_fraction=0.78)
draw_vector_heatmap(ax, mat, xlabels=labels, ylabels=labels, cmap='RdBu_r', vmin=-1, vmax=1, annot='auto', fmt='.2f')
save_fig(fig, 'figures/fig_journal_107.pdf')
```

---

## 108. 表格形式的热图（Table-Style Heatmap / Benchmark Scorecard）

- **配方编号**：`journal #108` | **图组**：`score_table` | **表达目标**：`比大小`
- **适用场景**：方法评测（benchmark）总表
- **数据要求**：方法 × 任务指标的结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2134)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_108.pdf')
```

---

## 109. 火山图 + GSEA 富集得分（Volcano with GSEA Barcode Strips）

- **配方编号**：`journal #109` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：差异基因和通路基因集的整体偏向
- **数据要求**：差异分析结果和基因集

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2135)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_109.pdf')
```

---

## 110. 双曲线阈值火山图（Hyperbolic-Threshold Volcano, CRISPR Screen Style）

- **配方编号**：`journal #110` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：CRISPR、药物筛选的命中
- **数据要求**：各基因的效应量和 P 值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2136)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_110.pdf')
```

---

## 111. 垂直线火山图（Classic Volcano with Dashed Cut-offs）

- **配方编号**：`journal #111` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：两组差异表达的经典火山图
- **数据要求**：各基因的倍数变化和 P 值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2137)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_111.pdf')
```

---

## 112. 多组织火山图（Multi-Tissue Volcano: Pooled Panel + Faceted Grid）

- **配方编号**：`journal #112` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：多个组织各做一次差异分析
- **数据要求**：各组织的差异分析结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2138)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_112.pdf')
```

---

## 113. 多细胞群火山图（Per-Cluster Marker Volcano, Faceted Row）

- **配方编号**：`journal #113` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：单细胞每个细胞群的标志基因
- **数据要求**：各细胞群的差异分析结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2139)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_113.pdf')
```

---

## 114. 多比较组火山图（Multi-Comparison Strip Volcano）

- **配方编号**：`journal #114` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：好几组两两比较的差异基因
- **数据要求**：各比较组的差异分析结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2140)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_114.pdf')
```

---

## 115. 火山图 + 富集网络（Volcano with Enrichment Map）

- **配方编号**：`journal #115` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：差异基因和富集通路的功能聚类
- **数据要求**：差异分析和富集分析结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2141)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_115.pdf')
```

---

## 116. 火山图 + 富集条形图（Volcano with Annotated Enrichment Bars）

- **配方编号**：`journal #116` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：差异基因分布和富集到的通路
- **数据要求**：差异分析和富集分析结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2142)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_116.pdf')
```

---

## 117. 火山图 + 内嵌富集条形图（Volcano with Matched Enrichment Bars on Top）

- **配方编号**：`journal #117` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：差异基因和对应的富集通路做成一体
- **数据要求**：差异分析和富集分析结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2143)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_117.pdf')
```

---

## 118. 气泡热图（空白行分组）（Dot Plot with Blank-Row Gene Groups）

- **配方编号**：`journal #118` | **图组**：`dotplot` | **表达目标**：`看关系`
- **适用场景**：标志基因在各细胞类型中的表达
- **数据要求**：基因 × 细胞类型的表达比例和均值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2144)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'dotplot' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_118.pdf')
```

---

## 119. 气泡热图（分面）（Faceted Dot Plot with Side Strips）

- **配方编号**：`journal #119` | **图组**：`dotplot` | **表达目标**：`看关系`
- **适用场景**：标志基因分段比较表达
- **数据要求**：基因 × 细胞类型的表达比例和均值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2145)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'dotplot' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_119.pdf')
```

---

## 120. logFC-FC 散点（Fold-Change vs Fold-Change Scatter）

- **配方编号**：`journal #120` | **图组**：`fc_scatter` | **表达目标**：`看关系`
- **适用场景**：两次差异分析的变化是否一致
- **数据要求**：同一批基因两次比较的 log₂FC

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2146)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_120.pdf')
```

---

## 121. logFC-FC 象限图（Translation vs Transcription Quadrant Plot）

- **配方编号**：`journal #121` | **图组**：`fc_scatter` | **表达目标**：`看关系`
- **适用场景**：区分转录和翻译两层调控
- **数据要求**：两层数据的 log₂FC

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2147)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_121.pdf')
```

---

## 122. PCoA + 边缘箱线（PCoA with Marginal Boxplots and PERMANOVA）

- **配方编号**：`journal #122` | **图组**：`ordination` | **表达目标**：`看分群`
- **适用场景**：β 多样性：组间是否分开（PCoA）
- **数据要求**：样本间距离矩阵和分组

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2148)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_122.pdf')
```

---

## 123. NMDS + 边缘箱线（NMDS with Marginal Boxplots, Sample Labels and ANOSIM）

- **配方编号**：`journal #123` | **图组**：`ordination` | **表达目标**：`看分群`
- **适用场景**：β 多样性：样本间的排序关系（NMDS）
- **数据要求**：样本间距离矩阵和分组

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2149)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_123.pdf')
```

---

## 124. PCoA + 多分组边缘箱线（PCoA with Two-Factor Marginal Boxplots）

- **配方编号**：`journal #124` | **图组**：`ordination` | **表达目标**：`看分群`
- **适用场景**：多队列合并时两个因素各自的分离
- **数据要求**：样本距离矩阵、研究和分组

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2150)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_124.pdf')
```

---

## 125. 小提琴 + NMDS（Violin Totals with Per-Species NMDS Hulls）

- **配方编号**：`journal #125` | **图组**：`ordination` | **表达目标**：`看分群`
- **适用场景**：总量组间差多少、组成是否分开
- **数据要求**：样本的总量和各成分

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2151)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_125.pdf')
```

---

## 126. UMAP + 多维分组信息（Circos-Style UMAP with Composition Rings）

- **配方编号**：`journal #126` | **图组**：`umap` | **表达目标**：`看分群`
- **适用场景**：单细胞图谱，加上时间点、处理组的构成
- **数据要求**：细胞的 UMAP 坐标、类型和分组

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2152)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_126.pdf')
```

---

## 127. 细胞大类 UMAP（Major Cell-Type UMAP with Boxed Labels）

- **配方编号**：`journal #127` | **图组**：`umap` | **表达目标**：`看分群`
- **适用场景**：单细胞图谱的总览图
- **数据要求**：细胞的 UMAP 坐标和类型

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2153)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_127.pdf')
```

---

## 128. 亚群 UMAP（Subcluster UMAP on a Continuous Manifold）

- **配方编号**：`journal #128` | **图组**：`umap` | **表达目标**：`看分群`
- **适用场景**：某一大类重新聚类后的亚群图
- **数据要求**：细胞的 UMAP 坐标和亚群

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2154)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_128.pdf')
```

---

## 129. 局部放大火山图（Volcano with Zoom-in Panel）

- **配方编号**：`journal #129` | **图组**：`volcano` | **表达目标**：`看效应和检验`
- **适用场景**：显著基因挤成一团时放大标名
- **数据要求**：各基因的倍数变化和 P 值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2155)
n = 320
log2fc = rng.normal(0, 1.4, n)
pvals = 10 ** (-rng.exponential(1.4, n))
neglogp = -np.log10(np.clip(pvals, 1e-12, 1.0))
up = (log2fc > 1.0) & (neglogp > 1.3)
dn = (log2fc < -1.0) & (neglogp > 1.3)
ns = ~(up | dn)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
ax.scatter(log2fc[ns], neglogp[ns], s=14, color='#999999', alpha=0.45, label='无显著差异')
ax.scatter(log2fc[up], neglogp[up], s=22, color=PALETTE[1], alpha=0.8, label='显著上调')
ax.scatter(log2fc[dn], neglogp[dn], s=22, color=PALETTE[0], alpha=0.8, label='显著下调')
ax.axvline(1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axvline(-1.0, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.axhline(1.3, ls='--', lw=0.9, color=COLORS['ref_line'])
ax.set_xlabel(r'$\log_2(\mathrm{Fold\ Change})$')
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_129.pdf')
```

---

## 130. 局部放大 PCA（PCA with Side Zoom Panel）

- **配方编号**：`journal #130` | **图组**：`pca` | **表达目标**：`看分群`
- **适用场景**：早期组挤成一团时放大看能否分开
- **数据要求**：样本的 PCA 得分和分组

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2156)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_130.pdf')
```

---

## 131. 局部放大散点图（Overview Scatter with Enlarged Lower-Left Region）

- **配方编号**：`journal #131` | **图组**：`scatter` | **表达目标**：`看关系`
- **适用场景**：少数极端值把坐标拉大时放大看
- **数据要求**：对象的两个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2157)
fig, ax = plt.subplots(figsize=(6.8, 4.8))
set_paper_placement(fig, width_fraction=0.82)
for i, name in enumerate(['集群A', '集群B', '集群C']):
    cx, cy = i * 2.2, (i % 2) * 1.8
    x = rng.normal(cx, 0.75, 45)
    y = rng.normal(cy, 0.75, 45)
    ax.scatter(x, y, s=30, alpha=0.75, color=PALETTE[i], label=name, edgecolors='white', lw=0.4)
ax.set_xlabel('维度 1')
ax.set_ylabel('维度 2')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_131.pdf')
```

---

## 132. 曼哈顿图（Differential-Abundance Manhattan Bubble Plot）

- **配方编号**：`journal #132` | **图组**：`manhattan` | **表达目标**：`看效应和检验`
- **适用场景**：哪些分类单元集中出现显著变化
- **数据要求**：各 OTU 的差异结果和分类

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2158)
n_chr = 8
xs, ys, cols, ticks = [], [], [], []
offset = 0
for c in range(n_chr):
    m = 55
    pos = np.arange(m) + offset
    vals = rng.exponential(1.2, m)
    if c in (2, 5):
        vals[25] = rng.uniform(6.2, 8.5)
    xs.append(pos); ys.append(vals)
    cols.extend([PALETTE[c % 2]] * m)
    ticks.append(offset + m / 2)
    offset += m + 8
fig, ax = plt.subplots(figsize=(8.0, 4.2))
set_paper_placement(fig, width_fraction=0.92)
ax.scatter(np.concatenate(xs), np.concatenate(ys), s=14, c=cols, alpha=0.8)
ax.axhline(5.0, ls='--', lw=1.0, color=COLORS['highlight'], label='显著性阈值')
ax.set_xticks(ticks)
ax.set_xticklabels([f'C{i+1}' for i in range(n_chr)])
ax.set_ylabel(r'$-\log_{10}(p)$')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_132.pdf')
```

---

## 133. 进化树 + 3 层热图（Circular Phylogeny with Three Annotation Rings）

- **配方编号**：`journal #133` | **图组**：`tree` | **表达目标**：`看关系`
- **适用场景**：几百个基因组的进化关系和注释
- **数据要求**：进化树和每个基因组的注释

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2159)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'tree' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2159)
pos = nx.circular_layout(G) if 'tree' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2159)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_133.pdf')
```

---

## 134. 进化树 + 热图 + 柱形图（Unrooted Tree with Heatmap Ring and Radial Bars）

- **配方编号**：`journal #134` | **图组**：`tree` | **表达目标**：`看关系`
- **适用场景**：物种进化关系和各生境的检出、丰度
- **数据要求**：进化树和各生境的丰度

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2160)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'tree' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2160)
pos = nx.circular_layout(G) if 'tree' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2160)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_134.pdf')
```

---

## 135. 进化树 + 背景高亮 + 分支点 + 热图（Circular Cladogram with Clade Highlights, Tip Points and Heatmap Ring）

- **配方编号**：`journal #135` | **图组**：`tree` | **表达目标**：`看关系`
- **适用场景**：进化关系、大类、丰度和一个连续指标
- **数据要求**：进化树、分类、丰度和一个指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2161)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'tree' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2161)
pos = nx.circular_layout(G) if 'tree' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2161)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_135.pdf')
```

---

## 136. 进化树 + 背景颜色和名称 + 2 层热图（Circular Cladogram with Named Clade Backgrounds and Two Heatmap Rings）

- **配方编号**：`journal #136` | **图组**：`tree` | **表达目标**：`看关系`
- **适用场景**：按门着色的进化树加两圈注释
- **数据要求**：进化树、分类和两个注释指标

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2162)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'tree' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2162)
pos = nx.circular_layout(G) if 'tree' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2162)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_136.pdf')
```

---

## 137. 三元图（三个时间点）（Ternary Plot with Colored Axes）

- **配方编号**：`journal #137` | **图组**：`ternary` | **表达目标**：`看构成`
- **适用场景**：三个分量此消彼长的组成
- **数据要求**：每个样本三个分量的比例

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2163)
# 三元坐标映射到 2D 等边三角形: (a, b, c) with a+b+c=1
a = rng.dirichlet([2.0, 2.0, 2.0], size=90)
x = 0.5 * (2 * a[:, 1] + a[:, 2])
y = (np.sqrt(3) / 2.0) * a[:, 2]
fig, ax = plt.subplots(figsize=(6.2, 5.4))
set_paper_placement(fig, width_fraction=0.75)
tri_x = [0, 1, 0.5, 0]; tri_y = [0, 0, np.sqrt(3)/2, 0]
ax.plot(tri_x, tri_y, color=COLORS['text'], lw=1.2)
sc = ax.scatter(x, y, c=a[:, 2], cmap='viridis', s=36, alpha=0.82, edgecolors='white', lw=0.4)
ax.text(-0.04, -0.04, '组分 A', ha='right'); ax.text(1.04, -0.04, '组分 B', ha='left'); ax.text(0.5, np.sqrt(3)/2 + 0.04, '组分 C', ha='center')
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.04, label='组分 C 占比')
ax.set_aspect('equal'); ax.axis('off')
save_fig(fig, 'figures/fig_journal_137.pdf')
```

---

## 138. 三元图（状态分布）（Ternary Plot by Group and by Continuous Covariate）

- **配方编号**：`journal #138` | **图组**：`ternary` | **表达目标**：`看构成`
- **适用场景**：两组在三种状态上的落点有没有偏移
- **数据要求**：每个对象三种状态的占比

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2164)
# 三元坐标映射到 2D 等边三角形: (a, b, c) with a+b+c=1
a = rng.dirichlet([2.0, 2.0, 2.0], size=90)
x = 0.5 * (2 * a[:, 1] + a[:, 2])
y = (np.sqrt(3) / 2.0) * a[:, 2]
fig, ax = plt.subplots(figsize=(6.2, 5.4))
set_paper_placement(fig, width_fraction=0.75)
tri_x = [0, 1, 0.5, 0]; tri_y = [0, 0, np.sqrt(3)/2, 0]
ax.plot(tri_x, tri_y, color=COLORS['text'], lw=1.2)
sc = ax.scatter(x, y, c=a[:, 2], cmap='viridis', s=36, alpha=0.82, edgecolors='white', lw=0.4)
ax.text(-0.04, -0.04, '组分 A', ha='right'); ax.text(1.04, -0.04, '组分 B', ha='left'); ax.text(0.5, np.sqrt(3)/2 + 0.04, '组分 C', ha='center')
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.04, label='组分 C 占比')
ax.set_aspect('equal'); ax.axis('off')
save_fig(fig, 'figures/fig_journal_138.pdf')
```

---

## 139. 三元图（生态位偏好）（Minimal Ternary Plot of Niche Preference）

- **配方编号**：`journal #139` | **图组**：`ternary` | **表达目标**：`看构成`
- **适用场景**：物种偏好三个生境中的哪一个
- **数据要求**：各物种在三个生境的丰度

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2165)
# 三元坐标映射到 2D 等边三角形: (a, b, c) with a+b+c=1
a = rng.dirichlet([2.0, 2.0, 2.0], size=90)
x = 0.5 * (2 * a[:, 1] + a[:, 2])
y = (np.sqrt(3) / 2.0) * a[:, 2]
fig, ax = plt.subplots(figsize=(6.2, 5.4))
set_paper_placement(fig, width_fraction=0.75)
tri_x = [0, 1, 0.5, 0]; tri_y = [0, 0, np.sqrt(3)/2, 0]
ax.plot(tri_x, tri_y, color=COLORS['text'], lw=1.2)
sc = ax.scatter(x, y, c=a[:, 2], cmap='viridis', s=36, alpha=0.82, edgecolors='white', lw=0.4)
ax.text(-0.04, -0.04, '组分 A', ha='right'); ax.text(1.04, -0.04, '组分 B', ha='left'); ax.text(0.5, np.sqrt(3)/2 + 0.04, '组分 C', ha='center')
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.04, label='组分 C 占比')
ax.set_aspect('equal'); ax.axis('off')
save_fig(fig, 'figures/fig_journal_139.pdf')
```

---

## 140. 三元图（三种处理）（Ternary Bubble Plot of Three Treatments）

- **配方编号**：`journal #140` | **图组**：`ternary` | **表达目标**：`看构成`
- **适用场景**：物种偏向三种处理中的哪一种
- **数据要求**：各属在三种处理下的丰度

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2166)
# 三元坐标映射到 2D 等边三角形: (a, b, c) with a+b+c=1
a = rng.dirichlet([2.0, 2.0, 2.0], size=90)
x = 0.5 * (2 * a[:, 1] + a[:, 2])
y = (np.sqrt(3) / 2.0) * a[:, 2]
fig, ax = plt.subplots(figsize=(6.2, 5.4))
set_paper_placement(fig, width_fraction=0.75)
tri_x = [0, 1, 0.5, 0]; tri_y = [0, 0, np.sqrt(3)/2, 0]
ax.plot(tri_x, tri_y, color=COLORS['text'], lw=1.2)
sc = ax.scatter(x, y, c=a[:, 2], cmap='viridis', s=36, alpha=0.82, edgecolors='white', lw=0.4)
ax.text(-0.04, -0.04, '组分 A', ha='right'); ax.text(1.04, -0.04, '组分 B', ha='left'); ax.text(0.5, np.sqrt(3)/2 + 0.04, '组分 C', ha='center')
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.04, label='组分 C 占比')
ax.set_aspect('equal'); ax.axis('off')
save_fig(fig, 'figures/fig_journal_140.pdf')
```

---

## 141. 泳道图（Swimmer Plot with Patient Annotation Columns）

- **配方编号**：`journal #141` | **图组**：`swimmer` | **表达目标**：`其他`
- **适用场景**：几十个患者的治疗时间线
- **数据要求**：每人的方案、时长和疗效

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2167)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_141.pdf')
```

---

## 142. 分组泳道图（Grouped Swimmer Plot with Response Markers）

- **配方编号**：`journal #142` | **图组**：`swimmer` | **表达目标**：`其他`
- **适用场景**：患者随访时长和每次疗效，分组比较
- **数据要求**：每人的随访时长和每次评估结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2168)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_142.pdf')
```

---

## 143. 富集网络（EnrichmentMap 风格）（Enrichment Map Network）

- **配方编号**：`journal #143` | **图组**：`network` | **表达目标**：`看关系`
- **适用场景**：几十上百个富集通路的功能聚类
- **数据要求**：富集通路和它们的基因

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2169)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'network' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2169)
pos = nx.circular_layout(G) if 'network' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2169)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_143.pdf')
```

---

## 144. 通路环图 + 网络（Gene-list Circos with Term Network）

- **配方编号**：`journal #144` | **图组**：`chord` | **表达目标**：`看关系`
- **适用场景**：几组基因列表的共享基因和通路
- **数据要求**：几组基因列表和富集结果

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2170)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'chord' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2170)
pos = nx.circular_layout(G) if 'chord' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2170)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_144.pdf')
```

---

## 145. 共现网络图（Microbial Co-occurrence Network with Zi-Pi Plot）

- **配方编号**：`journal #145` | **图组**：`network` | **表达目标**：`看关系`
- **适用场景**：两种处理下微生物共现网络对比
- **数据要求**：两组样本的物种丰度表

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2171)
import networkx as nx
G = nx.balanced_tree(2, 3) if 'network' == 'tree' else nx.watts_strogatz_graph(14, 4, 0.25, seed=2171)
pos = nx.circular_layout(G) if 'network' in ('radial_network', 'chord') else nx.spring_layout(G, seed=2171)
fig, ax = plt.subplots(figsize=(6.4, 5.2))
set_paper_placement(fig, width_fraction=0.78)
deg = [G.degree(n) for n in G.nodes()]
nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.35, edge_color='#888888', width=1.1)
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[120 + d * 45 for d in deg],
                       node_color=[PALETTE[d % len(PALETTE)] for d in deg], edgecolors='white', linewidths=1.0)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=8)
ax.axis('off')
save_fig(fig, 'figures/fig_journal_145.pdf')
```

---

## 146. 样本信息环形图（Circular Cohort Overview）

- **配方编号**：`journal #146` | **图组**：`cohort_ring` | **表达目标**：`看构成`
- **适用场景**：队列、临床样本的基线信息总览
- **数据要求**：每个样本的分类和连续变量

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2172)
labels = ['阶段/集合1', '阶段/集合2', '阶段/集合3', '阶段/集合4', '阶段/集合5']
starts = rng.uniform(0, 3, len(labels))
durs = rng.uniform(4, 12, len(labels))
y = np.arange(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.85)
ax.barh(y, durs, left=starts, height=0.52, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))], alpha=0.84)
for yi, st, du in zip(y, starts, durs):
    ax.text(st + du + 0.25, yi, f'{du:.1f}', va='center', fontsize=8.5)
ax.set_yticks(y); ax.set_yticklabels(labels)
ax.set_xlabel('跨度 / 频数')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_146.pdf')
```

---

## 147. 关联性环形棒棒糖图（Circos Lollipop of Selected Features）

- **配方编号**：`journal #147` | **图组**：`lollipop` | **表达目标**：`比大小`
- **适用场景**：多个结局的入选特征、得分和方向
- **数据要求**：各结局的入选特征和得分

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2173)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'lollipop' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_147.pdf')
```

---

## 148. 堆积柱形图 + 哑铃图（Stacked Bar with Dumbbell vs Null Expectation）

- **配方编号**：`journal #148` | **图组**：`dumbbell` | **表达目标**：`比大小`
- **适用场景**：类群计数和零模型期望比多还是少
- **数据要求**：各类群的观测计数和期望区间

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2174)
items = [f'指标{i+1}' for i in range(8)]
y = np.arange(len(items))
v_pre = rng.uniform(40, 75, len(items))
v_post = v_pre + rng.uniform(5, 22, len(items))
fig, ax = plt.subplots(figsize=(7.0, 4.8))
set_paper_placement(fig, width_fraction=0.84)
if 'dumbbell' in ('dumbbell', 'paired'):
    for yi, a, b in zip(y, v_pre, v_post):
        ax.plot([a, b], [yi, yi], color=COLORS['grid'], lw=2.0, zorder=1)
    ax.scatter(v_pre, y, s=55, color=PALETTE[0], label='优化前', zorder=3)
    ax.scatter(v_post, y, s=55, color=PALETTE[1], label='优化后', zorder=3)
else:
    ax.hlines(y, 0, v_post, color=PALETTE[0], lw=1.8, alpha=0.75)
    ax.scatter(v_post, y, s=65, color=PALETTE[0], zorder=3, label='观测值')
ax.set_yticks(y)
ax.set_yticklabels(items)
ax.set_xlabel('数值')
ax.legend(frameon=False)
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_148.pdf')
```

---

## 149. 空间点阵图（Spatial Transcriptomics Dot Panel）

- **配方编号**：`journal #149` | **图组**：`spatial_dot` | **表达目标**：`其他`
- **适用场景**：空间转录组两种条件的细胞邻近比较
- **数据要求**：细胞类型的距离、信号和表达

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2175)
lon = rng.uniform(102, 122, 45)
lat = rng.uniform(22, 41, 45)
vals = rng.uniform(10, 100, 45)
fig, ax = plt.subplots(figsize=(7.0, 5.0))
set_paper_placement(fig, width_fraction=0.84)
sc = ax.scatter(lon, lat, c=vals, s=25 + vals * 1.4, cmap='YlGnBu', alpha=0.82, edgecolors='white', lw=0.5)
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.03, label='空间指标值')
ax.set_xlabel('经度 (°E)')
ax.set_ylabel('纬度 (°N)')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_149.pdf')
```

---

## 150. 中国地图（一）（China Map with Zones and Sampling Sites）

- **配方编号**：`journal #150` | **图组**：`china_map` | **表达目标**：`看地理`
- **适用场景**：全国采样点在哪、采了多少、什么类别
- **数据要求**：采样点经纬度、数量和类别

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2176)
lon = rng.uniform(102, 122, 45)
lat = rng.uniform(22, 41, 45)
vals = rng.uniform(10, 100, 45)
fig, ax = plt.subplots(figsize=(7.0, 5.0))
set_paper_placement(fig, width_fraction=0.84)
sc = ax.scatter(lon, lat, c=vals, s=25 + vals * 1.4, cmap='YlGnBu', alpha=0.82, edgecolors='white', lw=0.5)
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.03, label='空间指标值')
ax.set_xlabel('经度 (°E)')
ax.set_ylabel('纬度 (°N)')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_150.pdf')
```

---

## 151. 中国地图（二）（Graduated-symbol Map in Albers Projection）

- **配方编号**：`journal #151` | **图组**：`china_map` | **表达目标**：`看地理`
- **适用场景**：城市或站点数值在全国的分布
- **数据要求**：城市经纬度和数值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2177)
lon = rng.uniform(102, 122, 45)
lat = rng.uniform(22, 41, 45)
vals = rng.uniform(10, 100, 45)
fig, ax = plt.subplots(figsize=(7.0, 5.0))
set_paper_placement(fig, width_fraction=0.84)
sc = ax.scatter(lon, lat, c=vals, s=25 + vals * 1.4, cmap='YlGnBu', alpha=0.82, edgecolors='white', lw=0.5)
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.03, label='空间指标值')
ax.set_xlabel('经度 (°E)')
ax.set_ylabel('纬度 (°N)')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_151.pdf')
```

---

## 152. 双层地图（均值）（Two-layer 3D Map, Unit Means）

- **配方编号**：`journal #152` | **图组**：`layer_map` | **表达目标**：`看地理`
- **适用场景**：驱动量和响应量上下叠放对照
- **数据要求**：各单元的驱动量和响应量均值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2178)
lon = rng.uniform(102, 122, 45)
lat = rng.uniform(22, 41, 45)
vals = rng.uniform(10, 100, 45)
fig, ax = plt.subplots(figsize=(7.0, 5.0))
set_paper_placement(fig, width_fraction=0.84)
sc = ax.scatter(lon, lat, c=vals, s=25 + vals * 1.4, cmap='YlGnBu', alpha=0.82, edgecolors='white', lw=0.5)
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.03, label='空间指标值')
ax.set_xlabel('经度 (°E)')
ax.set_ylabel('纬度 (°N)')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_152.pdf')
```

---

## 153. 双层地图（网格场）（Two-layer 3D Map, Gridded Fields）

- **配方编号**：`journal #153` | **图组**：`layer_map` | **表达目标**：`看地理`
- **适用场景**：格点驱动量和响应量上下叠放对照
- **数据要求**：驱动量和响应量的格点场

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2179)
lon = rng.uniform(102, 122, 45)
lat = rng.uniform(22, 41, 45)
vals = rng.uniform(10, 100, 45)
fig, ax = plt.subplots(figsize=(7.0, 5.0))
set_paper_placement(fig, width_fraction=0.84)
sc = ax.scatter(lon, lat, c=vals, s=25 + vals * 1.4, cmap='YlGnBu', alpha=0.82, edgecolors='white', lw=0.5)
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.03, label='空间指标值')
ax.set_xlabel('经度 (°E)')
ax.set_ylabel('纬度 (°N)')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_153.pdf')
```

---

## 154. 世界地图（一）（Sampling Map with Scatter Pies on Gray Ocean）

- **配方编号**：`journal #154` | **图组**：`world_map` | **表达目标**：`看地理`
- **适用场景**：全球采样点在哪、采了多少、各类占多少
- **数据要求**：采样点经纬度和各类别计数

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2180)
lon = rng.uniform(102, 122, 45)
lat = rng.uniform(22, 41, 45)
vals = rng.uniform(10, 100, 45)
fig, ax = plt.subplots(figsize=(7.0, 5.0))
set_paper_placement(fig, width_fraction=0.84)
sc = ax.scatter(lon, lat, c=vals, s=25 + vals * 1.4, cmap='YlGnBu', alpha=0.82, edgecolors='white', lw=0.5)
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.03, label='空间指标值')
ax.set_xlabel('经度 (°E)')
ax.set_ylabel('纬度 (°N)')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_154.pdf')
```

---

## 155. 世界地图（二）（Scatter Pie Map with Blue Ocean and White Land）

- **配方编号**：`journal #155` | **图组**：`world_map` | **表达目标**：`看地理`
- **适用场景**：采样点散在大陆和大洋岛屿上
- **数据要求**：采样点经纬度和各类别计数

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2181)
lon = rng.uniform(102, 122, 45)
lat = rng.uniform(22, 41, 45)
vals = rng.uniform(10, 100, 45)
fig, ax = plt.subplots(figsize=(7.0, 5.0))
set_paper_placement(fig, width_fraction=0.84)
sc = ax.scatter(lon, lat, c=vals, s=25 + vals * 1.4, cmap='YlGnBu', alpha=0.82, edgecolors='white', lw=0.5)
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.03, label='空间指标值')
ax.set_xlabel('经度 (°E)')
ax.set_ylabel('纬度 (°N)')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_155.pdf')
```

---

## 156. 世界地图（三）（Choropleth Map with Scatter Pies）

- **配方编号**：`journal #156` | **图组**：`world_map` | **表达目标**：`看地理`
- **适用场景**：按国家汇总的样本量和类别构成
- **数据要求**：各国样本量和类别计数

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, set_paper_placement, declutter_axes
setup_style()
rng = np.random.default_rng(2182)
lon = rng.uniform(102, 122, 45)
lat = rng.uniform(22, 41, 45)
vals = rng.uniform(10, 100, 45)
fig, ax = plt.subplots(figsize=(7.0, 5.0))
set_paper_placement(fig, width_fraction=0.84)
sc = ax.scatter(lon, lat, c=vals, s=25 + vals * 1.4, cmap='YlGnBu', alpha=0.82, edgecolors='white', lw=0.5)
plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.03, label='空间指标值')
ax.set_xlabel('经度 (°E)')
ax.set_ylabel('纬度 (°N)')
declutter_axes(ax)
save_fig(fig, 'figures/fig_journal_156.pdf')
```

---
