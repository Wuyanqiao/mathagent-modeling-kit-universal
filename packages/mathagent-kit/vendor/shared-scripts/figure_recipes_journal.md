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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, polygons, radar, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2027)
fig,axes=panels(2,4,10,5.5,polar=True)
for i,ax in enumerate(axes.flat):
    t=ring(ax,list("ABCDEF"))
    polygons(ax,t)
    radar(ax,t,rng.uniform(.2,1,6),i)
    ax.set_title(f"Sample {i+1}",pad=12)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import names, panels, radar, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2028)
fig,axes=panels(2,3,9,6,polar=True)
for i,ax in enumerate(axes.flat):
    t=ring(ax,names(5,"V"))
    ax.set_yticks([.25,.5,.75,1])
    radar(ax,t,rng.uniform(.15,.95,5),i)
    ax.set_title(f"Group {i+1}",pad=10)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels, radar, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2029)
fig,ax=panels(polar=True,height=5.5)
t=ring(ax,names(12,"X"))
for j in range(3):
    ax.bar(t[j*4:j*4+4],.11,bottom=1,width=np.pi/6,color=color(j),alpha=.7,label=f"Block {j+1}")
ax.legend(ncol=3,loc="upper center",bbox_to_anchor=(.5,-.06))
radar(ax,t,rng.uniform(.2,.83,12),3)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels, radar, ring, stars
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2030)
fig,ax=panels(polar=True,height=5.3)
a=rng.normal(.54,.13,(24,9))
b=rng.normal(np.tile([.59,.76,.46],3),.12,(24,9))
t=ring(ax,[f"X{i+1} "+stars(p) for i,p in enumerate(np.minimum(stats.ttest_ind(a,b).pvalue*9,1))])
for j,v in enumerate([a,b]):
    radar(ax,t,v.mean(0),j,f"G{j+1}")
for j in range(3):
    ax.bar(t[3*j+1],.93,width=2*np.pi/3,alpha=.07,color=color(j))
ax.legend(loc="upper left",bbox_to_anchor=(1.08,1))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, color, half, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2031)
fig,ax=panels()
for i in range(4):
    v=rng.gamma(2+i,.8,90)
    half(ax,v,i,c=i,horizontal=True)
    box(ax,[v],[i-.08],w=.13,horizontal=True)
    ax.plot(v,np.full(len(v),i-.24),"|",color=color(i),alpha=.55)
ax.set_yticks(range(4),names(4))
ax.set_xlabel("Response")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import half, paired, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2032)
fig,axes=panels(2,1,7,5.3)
a,b=paired(rng,130)
for i,v in enumerate((a,b)):
    half(axes[0],v,0,(-1)**i,i,1,True)
q=np.arange(.1,1,.1)
axes[1].plot(q,np.quantile(b,q)-np.quantile(a,q),"o-")
axes[1].axhline(0,color=".5",ls="--")
axes[1].set(xlabel="Decile",ylabel="Quantile shift B − A")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, half, names, paired, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2033)
fig,ax=panels()
for i in range(4):
    ab=paired(rng,55)
    for j,v in enumerate(ab):
        half(ax,v,i,2*j-1,j)
    box(ax,ab,[i-.08,i+.08],.095)
ax.set_xticks(range(4),names(4))
ax.set_ylabel("Paired measurements")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, cloud, color, half, names, panels, swarm
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2034)
fig,ax=panels()
for i in range(4):
    v=cloud(rng,48,i*.52)
    half(ax,v,i,c=i)
    box(ax,[v],[i],.10)
    ax.scatter(i-.12-np.abs(swarm(v,.12)),v,color=color(i),s=9)
ax.set_xticks(range(4),names(4))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, gradient, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2035)
fig,axes=panels(1,3)
for i,ax in enumerate(axes):
    gradient(ax,i,i+1)
    ax.violinplot([cloud(rng,70,j-i) for j in range(3)],showmedians=True)
    ax.set(xticks=[1,2,3],title=f"Site {i+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, gradient, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2036)
fig,axes=panels(1,2)
for i,ax in enumerate(axes):
    gradient(ax,2-i,i)
    box(ax,[rng.lognormal(.18*k,.36,45) for k in range(5)],w=.52)
    ax.set_xticks(range(5),names(5))
    ax.set_title(f"Condition {i+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import compare_groups, mark, panels, ptext
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2037)
fig,axes=panels(1,3,9,4)
for i,ax in enumerate(axes):
    rows=compare_groups(rng,i)[:3]
    ax.violinplot(rows,showextrema=False)
    ax.errorbar([1,2,3],np.mean(rows,1),yerr=np.std(rows,1,ddof=1),fmt="o",capsize=4)
    for k in [1,2]:
        mark(ax,k,k+1,max(map(max,rows))+k*.6,ptext(stats.ttest_ind(*rows[k-1:k+1]).pvalue))
    ax.set_xticks([1,2,3],list("ABC"))
    ax.set_title(f"Panel {i+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2038)
fig,axes=panels(1,4,9,4,sharey=True)
for i,ax in enumerate(axes):
    rows=[cloud(rng,40,0),cloud(rng,35,i*.55)]
    parts=ax.violinplot(rows,showmedians=True)
    for k,body in enumerate(parts["bodies"]):
        body.set_facecolor(color(k))
    ax.set_xticks([1,2],["Ref","Test"])
    ax.set_title(f"Day {i+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, color, compare_groups, mark, names, panels, stars
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2039)
fig,ax=panels()
rows=compare_groups(rng)
box(ax,rows,w=.5)
for i,v in enumerate(rows):
    ax.scatter(rng.uniform(i-.15,i+.15,len(v)),v,s=13,color=color(i),alpha=.72)
for i,j in [(0,1),(2,3),(0,3)]:
    mark(ax,i,j,max(map(max,rows))+.4+.36*(j-i),stars(3*stats.ttest_ind(rows[i],rows[j]).pvalue))
ax.set_xticks(range(4),names(4))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2040)
fig,ax=panels(polar=True)
ax.set_thetamin(0)
ax.set_thetamax(180)
t=np.linspace(.23,np.pi-.23,8)
for j,a in enumerate(t):
    low,q1,mid,q3,hi=np.percentile(rng.gamma(3+j*.3,1,65),[5,25,50,75,95])
    ax.plot([a,a],[low,hi],color=color(j))
    ax.bar(a,q3-q1,bottom=q1,width=.21,color=color(j),alpha=.82)
    ax.plot([a-.105,a+.105],[mid]*2,color="white",lw=2)
ax.set_xticks(t,names(8))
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
rng = np.random.default_rng(2041)
groups = list("ABCDEF")
data = [rng.normal(mu, sigma, 95) for mu, sigma in
        [(46, 8), (60, 10), (71, 7), (55, 9), (62, 6), (43, 7)]]
fig, ax = plt.subplots(figsize=(7.5, 4.5))
ax.set_aspect("equal")
ax.set_axis_off()
angles = np.linspace(0, np.pi, 181)
for radius in (20, 40, 60, 80, 100):
    ax.plot(radius * np.cos(angles), radius * np.sin(angles),
            color="#CAD4DB", lw=0.8, ls="--", zorder=0)
    for sign in (-1, 1):
        ax.text(sign*radius, -4, str(radius), ha="center", va="top", fontsize=10)
ax.text(0, -14, "观测值", ha="center", va="top")

# Place each violin on its own radial axis. The half-width encodes density.
for i, (name, values) in enumerate(zip(groups, data)):
    angle = np.pi * (1 - (i + 0.5) / len(groups))
    c, s = np.cos(angle), np.sin(angle)
    color = PALETTE[i % len(PALETTE)]
    bandwidth = 1.06 * values.std(ddof=1) * len(values)**(-0.2)
    radius = np.linspace(values.min(), values.max(), 120)
    kernel = np.exp(-0.5*((radius[:, None] - values)/bandwidth)**2)
    density = kernel.mean(axis=1) / (bandwidth * np.sqrt(2*np.pi))
    half = 9 * density / density.max()
    r = np.r_[radius, radius[::-1]]
    w = np.r_[half, -half[::-1]]
    ax.fill(r*c-w*s, r*s+w*c, color=color, alpha=0.68, edgecolor=COLORS["text"], lw=0.85)
    q1, median, q3 = np.percentile(values, [25, 50, 75])
    ax.plot([q1*c, q3*c], [q1*s, q3*s], lw=3, color=COLORS["text"])
    ax.scatter(median*c, median*s, s=29, c="white", edgecolors=COLORS["text"], zorder=4)
    ax.text(108*c, 108*s, name, weight="bold", ha="center", va="center")
ax.set_xlim(-115, 115)
ax.set_ylim(-25, 117)
save_fig(fig, "figures/fig_journal_15.pdf")
```

---

## 16. 配对箱线图（Paired Box Plot, Repeated Measures）

- **配方编号**：`journal #16` | **图组**：`paired` | **表达目标**：`比大小`
- **适用场景**：同一批对象多个时间点的重复测量
- **数据要求**：每个对象 3–5 个时间点的值

```python
import numpy as np
import matplotlib.pyplot as plt
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, color, paired, panels, ptext
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2042)
fig,ax=panels()
a,b=paired(rng,24)
for x,y in zip(a,b):
    ax.plot([0,1],[x,y],"o-",ms=3,color=color(int(y<x)),alpha=.55)
box(ax,[a,b],w=.32)
ax.set_xticks([0,1],["Before","After"])
ax.set_title("Paired t · "+ptext(stats.ttest_rel(a,b).pvalue))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, cloud, color, paired, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2043)
fig,axes=panels(1,3,9,4,sharey=True)
for j,ax in enumerate(axes):
    a,b=paired(rng,20)
    y=np.vstack([a,b,b+cloud(rng,20,.25*j,.45)])
    ax.plot(range(3),y,alpha=.29,color=color(j))
    box(ax,y,w=.35)
    ax.set_xticks(range(3),["T0","T1","T2"])
    ax.set_title(f"Cohort {j+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, color, density, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2044)
fig,ax=panels()
for j in range(5):
    left=cloud(rng,60,j*.4-1)
    right=cloud(rng,60,1-j*.3,.7)
    for v,sign in [(left,-1),(right,1)]:
        x,d=density(v)
        ax.fill_betweenx(x,j,j+sign*d*.44,color=color(int(sign>0)),alpha=.69)
        ax.scatter(j+.19*sign,np.median(v),c="white",s=13)
ax.set_xticks(range(5),names(5))
ax.axhline(0,lw=.7,color=".5")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2045)
fig,ax=panels(polar=True,height=6)
t=ring(ax,names(24,"V"))
values=rng.uniform(.14,.88,(3,len(t)))
for j,v in enumerate(values):
    ax.scatter(t,v,color=color(j),s=20,marker=["o","s","^"][j])
for a,r in zip(t,values[1]/values[0]):
    ax.text(a,1.07,f"{r:.1f}",ha="center",va="center",fontsize=7)
ax.set_ylim(0,1.2)
ax.set_title("Outer ring · G2 / G1",pad=22)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, mark, paired, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2046)
fig,ax=panels(width=9)
for k in range(3):
    for j in range(2):
        pos=3*k+j
        artists=ax.violinplot(list(paired(rng,38)),[pos-.19,pos+.19],widths=.34,showmedians=True)
        for h,body in enumerate(artists["bodies"]):
            body.set_facecolor(color(h))
    mark(ax,3*k-.42,3*k+1.42,9.7,f"Section {k+1}")
ax.set_xticks([0,1,3,4,6,7],["A","B"]*3)
ax.set_ylim(top=11)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, density, names, paired, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2047)
fig,ax=panels()
for i in range(5):
    for j,v in enumerate(paired(rng,80)):
        x,d=density(v)
        ax.plot(np.r_[i+d*.36,i-d[::-1]*.36],np.r_[x,x[::-1]],ls=["-","--"][j],color=color(j),lw=1.5)
ax.set_xticks(range(5),names(5))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2048)
fig,ax=panels()
for j,sign in enumerate([-1,1]):
    counts=rng.integers(8,55,(3,7))
    left=np.zeros(7)
    for k,v in enumerate(counts):
        ax.barh(range(7),sign*v,left=left,color=color(k),alpha=.65+.32*j)
        left+=sign*v
ax.axvline(0,color=".15")
ax.xaxis.set_major_formatter(lambda v,_:f"{abs(v):.0f}")
ax.set_yticks(range(7),names(7))
ax.set_xlabel("Before      |      After  ·  counts")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2049)
fig,ax=panels()
for j,sign in enumerate([-1,1]):
    counts=rng.dirichlet([2,3,4,1],6)*100
    for k in range(4):
        ax.barh(np.arange(6),sign*counts[:,k],left=sign*counts[:,:k].sum(1),color=color(k),ec="white")
ax.set_xticks([-100,-50,0,50,100],["100%","50%","0","50%","100%"])
ax.set_yticks(range(6),names(6))
ax.set_xlabel("Control composition      |      Test composition")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, color, names, panels, swarm
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2050)
fig,axes=panels(1,3,width=9,sharey=True)
for j,ax in enumerate(axes):
    for i in range(5):
        v=cloud(rng,35,.35*i-.75,.45+.1*j)
        ax.scatter(v,i+swarm(v,.13),c=np.where(v>0,color(0),color(1)),s=15)
    ax.set_yticks(range(5),names(5))
    ax.axvline(0,color=".4",ls=":")
    ax.set(xlabel="log2 ratio",title=f"Panel {j+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, names, panels, swarm
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2051)
fig,ax=panels()
for k in range(10):
    v=cloud(rng,45,k*.15-.75,.44)
    points=ax.scatter(k+swarm(v,.12),v,c=v,cmap="RdBu_r",s=20,vmin=-1.6,vmax=1.6)
ax.axhline(0,color=".4",ls="--")
ax.set_xticks(range(10),names(10))
fig.colorbar(points,ax=ax,label="Abundance change")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import half, names, paired, panels, ptext
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2052)
fig,ax=panels()
for i in range(5):
    a,b=paired(rng,80)
    for j,v in enumerate((a,b)):
        half(ax,v,i,c=j,width=.86,horizontal=True)
    ax.plot([9,9.25,9.25,9],[i+.2,i+.2,i+.7,i+.7],color=".3")
    ax.text(9.4,i+.43,ptext(stats.ttest_rel(a,b).pvalue),fontsize=8)
ax.set(xlim=(1,11.6),yticks=range(5),yticklabels=names(5))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import half, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2053)
fig,axes=panels(1,3,width=9,sharex=True,sharey=True)
for i,ax in enumerate(axes):
    for j in range(5):
        v=rng.gamma(2+.4*j,.6+.1*i,80)
        half(ax,v,j,c=j,width=1.05,horizontal=True)
        ax.vlines(np.median(v),j,j+.87,color=".18")
    ax.set(yticks=range(5),title=f"Site {i+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, density, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2054)
fig,axes=panels(1,3,9,4,sharey=True)
for k,ax in enumerate(axes):
    for i in range(4):
        for j in (0,1):
            x,d=density(rng.lognormal(i*.26+.35*j,.22+.05*k,200))
            pos=x>0
            ax.plot(x[pos],i+.97*d[pos],c=color(j))
    ax.set(xscale="log",xlabel="Intensity",title=f"Channel {k+1}",yticks=range(4))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, color, density, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2055)
fig,axes=panels(1,2,9,5,sharey=True,width_ratios=[3,1])
for j in range(7):
    v=cloud(rng,75+j*5,.3*j-.9)
    x,d=density(v)
    axes[0].fill_between(x,j,j+d*1.1,color=plt.cm.viridis(j/7),alpha=.8)
    axes[1].barh(j,-sum(v<0),color=color(0))
    axes[1].barh(j,sum(v>=0),color=color(1))
axes[0].set_yticks(range(7),names(7))
axes[1].set_xlabel("Negative / positive")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, half, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2056)
fig,axes=panels(2,1,8,6,sharex=True)
for i,ax in enumerate(axes):
    for j in range(3):
        v=cloud(rng,60,j*.5,.6+i*.2)
        half(ax,v,j,c=i,width=.78,horizontal=True)
        ax.plot(v,np.full(len(v),j),"|",ms=6,color=".2",alpha=.6)
    ax.set_yticks(range(3),names(3))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import bivariate, panels, surface
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2057)
fig,ax=panels()
x,y=bivariate(rng)
a=ax.contour(*surface(x,y),levels=10,cmap="plasma",linewidths=2)
fig.colorbar(a,ax=ax,label="Density")
ax.scatter(x,y,s=5,c=".5",alpha=.32)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import bivariate, panels, surface
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2058)
fig,axes=panels(2,2,7,6,sharex=True,sharey=True)
for k,ax in enumerate(axes.flat):
    x,y=bivariate(rng,slope=k*.64-1)
    ax.contourf(*surface(x,y),levels=9,cmap="Blues")
    ax.set_title(f"r = {np.corrcoef(x,y)[0,1]:.2f}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import bivariate, color, grid, section, surface
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2059)
fig,g=grid(2,2,height_ratios=[1,4],width_ratios=[4,1])
x,y=bivariate(rng,250)
ax=section(fig,g[1,0])
ax.contourf(*surface(x,y),levels=14,cmap="viridis")
section(fig,g[0,0],sharex=ax).hist(x,18,color=color(0))
section(fig,g[1,1],sharey=ax).hist(y,18,orientation="horizontal",color=color(1))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, paired, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2060)
fig,ax=panels(height=6)
x,y=paired(rng,120)
ax.scatter(x,y,s=14,color=color(1),alpha=.62)
ax.plot([1,10],[1,10],"--",c=".4")
ax.set(xlim=(1,10),ylim=(1,10),aspect="equal",xlabel="Before",ylabel="After")
cnt,edges=np.histogram((y-x)/np.sqrt(2),bins=14)
for c,l,r in zip(cnt,edges,edges[1:]):
    u=np.array([l,r,r,l])/np.sqrt(2)
    t=np.array([0,0,c,c])*.065+2.8
    ax.fill(t-u,t+u,color=color(0),ec="white",lw=.5)
ax.text(1.4,4.9,"Paired difference",rotation=-45,fontsize=8)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import bivariate, color, grid, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2061)
fig,g=grid(2,1,height_ratios=[1,4])
x,y=bivariate(rng,26)
ax=section(fig,g[1])
ax.errorbar(x,y,xerr=rng.uniform(.08,.26,26),yerr=rng.uniform(.06,.31,26),fmt="o",capsize=2)
section(fig,g[0],sharex=ax).hist(x,10,color=color(2),alpha=.72)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2062)
fig,ax=panels()
for j in range(3):
    x=rng.uniform(0,5,50)
    y=(j+1)*np.sqrt(x)+cloud(rng,50,scale=.4)
    ax.scatter(x,y,color=color(j),s=12,alpha=.42)
    u=np.linspace(0,5)
    ax.plot(u,np.polyval(np.polyfit(x,y,2),u),color=color(j))
    ax.errorbar(x.mean(),y.mean(),xerr=x.std(ddof=1),yerr=y.std(ddof=1),fmt="D",color=color(j),capsize=4)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2063)
fig,axes=panels(2,3,10,6)
for i,ax in enumerate(axes.flat):
    x=np.linspace(.5,10)
    y=(i+1)*np.log(x)+cloud(rng,50)
    ax.scatter(x,y,s=9,color=".5")
    for k,v in enumerate([x,np.log(x)]):
        ax.plot(x,np.polyval(np.polyfit(v,y,1),v),color=color(k),label=["linear","log"][k])
    ax.set_title(f"Group {i+1}")
axes[0,0].legend(fontsize=8)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import dots, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2064)
fig,ax=panels()
v=rng.uniform(-1,1,(9,9))
dots(ax,v,rng.uniform(.1,1,v.shape))
for k in [2.5,5.5]:
    ax.axvline(k,color=".65",ls="--")
for k in range(3):
    ax.text(3*k+1,-1.1,f"Group {k+1}",ha="center")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2065)
fig,ax=panels(width=6)
for j,n in enumerate([5,8,6,7]):
    y=rng.normal(4+j*.7,.65,n)
    offsets=np.linspace(-.17,.17,n)
    ax.scatter(j+offsets,y,marker=["o","s","D","^"][j],s=44,edgecolors=color(j),facecolors="none",lw=1.5)
    ax.errorbar(j,y.mean(),y.std(ddof=1),fmt="_",ms=22,capsize=6,c=".2")
ax.set_xticks(range(4),["Control","Low","Mid","High"])
ax.set(ylabel="Response",title="Individual observations and mean ± SD",xlim=(-.5,3.5))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import cloud, color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2066)
fig,ax=panels()
ax.plot([0,6],[0,6],"--",color=".4",label="1:1")
for k in range(3):
    x=rng.uniform(.1,5,28)
    y=(.7+.23*k)*x+cloud(rng,28,scale=.5)
    ax.scatter(x,y,s=rng.integers(12,160,28),color=color(k),alpha=.47)
    slope=x@y/(x@x)
    ax.plot([0,5],[0,5*slope],c=color(k),label=f"y={slope:.2f}x")
ax.legend()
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import bivariate, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2067)
fig,ax=panels()
x,y=bivariate(rng,44)
u=np.linspace(x.min(),x.max())
slope,intercept=np.polyfit(x,y,1)
res=y-intercept-slope*x
band=stats.t.ppf(.975,len(x)-2)*np.sqrt(res@res/(len(x)-2)*(1/len(x)+(u-x.mean())**2/sum((x-x.mean())**2)))
line=intercept+slope*u
ax.fill_between(u,line-band,line+band,alpha=.24)
ax.scatter(x,y,s=22)
ax.plot(u,line)
for i in np.argsort(abs(res))[-3:]:
    ax.annotate(f"S{i}",(x[i],y[i]),xytext=(12,11),textcoords="offset points",arrowprops=dict(arrowstyle="->"))
ax.margins(.18)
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from scipy.stats import linregress, t

setup_style()
rng = np.random.default_rng(2068)
# 模拟 36 次独立实验，设计值不同，逐次重新拟合截距与斜率。
truth = np.linspace(-1.5, 1.5, 36)
x = np.linspace(-1, 1, 48)
fits = [linregress(x, 0.5 + b*x + rng.normal(0, 0.42, x.size)) for b in truth]
estimate = np.array([fit.slope for fit in fits])
margin = t.ppf(0.975, x.size - 2) * np.array([fit.stderr for fit in fits])
covered = np.abs(estimate - truth) <= margin
rmse = np.sqrt(np.mean((estimate - truth)**2))

fig, ax = plt.subplots(figsize=(5.5, 5.1))
set_paper_placement(fig, width_fraction=0.78)
limits = (-1.95, 1.95)
ax.plot(limits, limits, '--', color='0.4', lw=1, label='理想恢复')
ax.errorbar(truth, estimate, yerr=margin, fmt='o', ms=4, capsize=2,
            color=PALETTE[0], lw=1, label='估计值与 95% CI')
ax.set(xlim=limits, ylim=limits, xlabel='模拟斜率真值', ylabel='重新拟合的斜率')
ax.set_aspect('equal')
ax.text(0.96, 0.06, f'RMSE = {rmse:.3f}\n区间覆盖 {covered.sum()}/{truth.size}',
        transform=ax.transAxes, ha='right', va='bottom')
ax.legend(frameon=False, loc='upper left')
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, polygons, radar, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2069)
fig,ax=panels(polar=True)
t=ring(ax,list("ABCDEF"))
polygons(ax,t)
for i in range(2):
    radar(ax,t,rng.beta(4,2,6),i,f"Plan {i+1}")
ax.legend(loc="upper left",bbox_to_anchor=(1.1,1))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, color, compare_groups, half, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2070)
fig,ax=panels()
for i,v in enumerate(compare_groups(rng)):
    half(ax,v,i,-1,i)
    box(ax,[v],[i],w=.17)
    ax.scatter(i+rng.uniform(.14,.32,len(v)),v,s=14,color=color(i))
ax.set_xticks(range(4),names(4))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import compare_groups, group_bars, mark, panels, ptext, stars
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2071)
fig,ax=panels()
rows=compare_groups(rng)
group_bars(ax,rows)
for j,v in enumerate(rows):
    ax.scatter(j+rng.uniform(-.19,.19,len(v)),v,s=9,c=".17",alpha=.65)
f=stats.f_oneway(*rows)
test=stats.tukey_hsd(*rows)
for j in [1,2,3]:
    mark(ax,0,j,max(map(max,rows))+j*.72,stars(test.pvalue[0,j]))
ax.set_title("ANOVA · "+ptext(f.pvalue))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import compare_groups, group_bars, panels, ptext, stars
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2072)
fig,ax=panels(width=9)
for k in range(3):
    rows=compare_groups(rng,k*.35)
    group_bars(ax,rows,5*k)
    tukey=stats.tukey_hsd(*rows)
    for j in range(1,4):
        ax.text(5*k+j,np.mean(rows[j])+.5,stars(tukey.pvalue[0,j]),ha="center")
    ax.text(5*k+1.5,7.1,"F-test "+ptext(stats.f_oneway(*rows).pvalue),ha="center",fontsize=8)
ax.set(ylim=(0,8))
ax.set_xticks(range(1,15,5),["Visit 1","Visit 2","Visit 3"])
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import compare_groups, group_bars, letters, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2073)
fig,ax=panels()
for k in range(2):
    rows=compare_groups(rng,k)
    group_bars(ax,rows,k*5)
    if stats.f_oneway(*rows).pvalue<.05:
        tags=letters(stats.tukey_hsd(*rows).pvalue)
    else:
        tags=["a"]*len(rows)
    for j,tag in enumerate(tags):
        ax.text(k*5+j,np.mean(rows[j])+.55,tag,ha="center")
ax.set_xticks([0,1,2,3,5,6,7,8],list("ABCD")*2)
ax.set_ylim(0,7.6)
ax.set_title("Tukey HSD · shared letters indicate no significant difference")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import compare_groups, group_bars, mark, panels, ptext
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2074)
fig,axes=panels(2,1,height_ratios=[3,1],sharex=True)
rows=compare_groups(rng,20)
df=sum(len(v)-1 for v in rows)
mse=sum(((v-v.mean())**2).sum() for v in rows)/df
for ax in axes:
    group_bars(ax,rows)
    ax.set_ylabel("")
axes[0].set_ylim(21,28)
axes[1].set_ylim(0,2)
axes[0].spines["bottom"].set_visible(False)
axes[1].spines["top"].set_visible(False)
for ax,y in zip(axes,[0,1]):
    ax.plot([0,1],[y,y],marker=[(-1,-.55),(1,.55)],markersize=11,ls="none",c=".15",transform=ax.transAxes,clip_on=False)
if stats.f_oneway(*rows).pvalue<.05:
    for k in [1,3]:
        a,b=rows[k-1:k+1]
        t=abs(a.mean()-b.mean())/np.sqrt(mse*(1/len(a)+1/len(b)))
        mark(axes[0],k-1,k,26.5,ptext(2*stats.t.sf(t,df)))
fig.supylabel("Mean ± SEM · Fisher LSD")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import compare_groups, group_bars, mark, panels, ptext
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2075)
fig,ax=panels(width=8)
rows=compare_groups(rng)
test=stats.dunnett(*rows[1:],control=rows[0],random_state=7)
group_bars(ax,rows)
for j,p in enumerate(test.pvalue,1):
    mark(ax,0,j,5.6+j*.7,ptext(p))
ax.set_xticks(range(4),["Control","Low","Mid","High"])
ax.set_title("Dunnett comparisons against control")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2076)
fig,ax=panels()
for j in range(3):
    counts=rng.integers(5,30,(4,5))
    for k,row in enumerate(counts):
        ax.bar(np.arange(5)+(j-1)*.25,row,width=.235,bottom=counts[:k].sum(0),color=color(k),hatch=["","/",".."][j])
ax.set_xticks(range(5),names(5,"Visit "))
ax.set_ylabel("Total count")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, mark, panels, ptext
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2077)
fig,axes=panels(1,3,9,4,sharey=True)
for j,ax in enumerate(axes):
    counts=rng.integers(8,90,(3,2))
    for k,row in enumerate(counts):
        ax.bar([0,1],row,bottom=counts[:k].sum(0),color=color(k))
    mark(ax,0,1,max(counts.sum(0))+15,ptext(stats.chi2_contingency(counts)[1]))
    ax.set_xticks([0,1],["A","B"])
    ax.set_title(f"Site {j+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, grid, names, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2078)
fig,g=grid(2,1,height_ratios=[3,1])
ax=section(fig,g[0])
low=section(fig,g[1],sharex=ax)
values=rng.dirichlet([2,4,1],16)
for j,row in enumerate(values.T):
    ax.bar(range(16),row,bottom=values[:,:j].sum(1),color=color(j))
low.scatter(range(16),[1]*16,c=values[:,1],s=values[:,0]*430+14,cmap="viridis")
low.set_xticks(range(16),names(16,"S"),fontsize=7)
low.set_yticks([])
ax.set_ylabel("Fraction")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2079)
fig,ax=panels(width=8,height=5.5)
counts=rng.integers(2,10,(6,3))
for j,row in enumerate(counts):
    top=0
    for k,num in enumerate(row):
        ax.scatter(np.full(num,j),top+np.arange(num),c=color(k),s=42,label=f"Class {k+1}" if not j else None)
        top+=num
    pie=ax.inset_axes([j-.32,top+.15,.64,4.4],transform=ax.transData)
    pie.pie(row,colors=[color(i) for i in range(3)],wedgeprops={"edgecolor":"white"})
ax.set(xticks=np.arange(6),xticklabels=names(6),ylabel="Individuals",xlim=(-.6,5.6),ylim=(-1,counts.sum(1).max()+7))
ax.legend(ncol=3,loc="lower center",bbox_to_anchor=(.5,1))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2080)
fig,ax=panels(polar=True,height=5.6)
t=ring(ax,[f"{g}{i+1}" for g in "ABC" for i in range(5)])
for k in range(3):
    a=t[k*5:k*5+5]
    ax.bar(a,rng.uniform(.4,1,5),width=.32,bottom=.32,color=color(k))
    ax.bar(a[2],.13,bottom=.14,width=1.96,color=color(k))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2081)
fig,ax=panels(polar=True,height=5)
v=rng.gamma(2,.5,(12,25))
t=ring(ax,names(12))
ax.bar(t,v.mean(1),bottom=.52,width=.41,color=[color(i//4) for i in range(12)])
ax.errorbar(t,v.mean(1)+.52,yerr=stats.sem(v,axis=1),fmt="none",capsize=2,ecolor=".12")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2082)
fig,ax=panels(polar=True,height=6)
size=np.array([6,8,5,7])
val=rng.uniform(.1,1,size.sum())
theta=np.arange(len(val))*2*np.pi/len(val)
for j,indices in enumerate(np.split(np.arange(len(val)),size.cumsum()[:-1])):
    root=theta[indices].mean()
    ax.plot([root,root],[0,.44],c=color(j),lw=2)
    for i in indices:
        ax.plot([root,theta[i]],[.44,1],c=color(j),alpha=.65)
    ax.scatter([root],[.44],s=130,c=color(j))
    ax.bar(theta[indices],val[indices]*.6,width=.19,bottom=1.03,color=color(j),label=f"Group {j+1}")
ax.set_axis_off()
ax.legend(ncol=4,loc="upper center",bbox_to_anchor=(.5,.02))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2083)
fig,ax=panels(polar=True,height=6)
theta=np.linspace(0,2*np.pi,28,endpoint=False)
value=rng.lognormal(1,.85,len(theta))
for k,ix in enumerate(np.array_split(np.arange(len(theta)),4)):
    branch=theta[ix].mean()
    ax.plot([branch,branch],[0,.52],lw=3,c=color(k))
    for t in theta[ix]:
        ax.plot([branch,t,t],[.52,.85,1.12],c=color(k),alpha=.65)
    ax.scatter(theta[ix],np.full(len(ix),1.15),s=36+700*value[ix]/value.max(),c=color(k),ec="white",alpha=.86)
ax.set(ylim=(0,1.35),title="Bubble area encodes member abundance")
ax.set_axis_off()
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2084)
fig,ax=panels(polar=True)
t=ring(ax,names(8))
for j in range(3):
    ax.bar(t+.2*(j-1),rng.random(8)+.27,width=.17,bottom=.42,color=color(j),label=f"Series {j+1}")
ax.legend(loc="upper left",bbox_to_anchor=(1,1))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import names, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2085)
fig,ax=panels(polar=True)
v=np.sort(rng.uniform(.3,1.5,22))
t=ring(ax,names(len(v)))
for j,h in enumerate(v):
    for i in range(18):
        ax.bar(t[j],h/18+.004,width=.24,bottom=.45+i*h/18,color=plt.cm.viridis(i/18),lw=0)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import names, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2086)
fig,ax=panels(polar=True,height=5)
t=ring(ax,names(9))
for k,cmap in enumerate([plt.cm.Blues,plt.cm.Oranges]):
    v=rng.uniform(.2,1,9)
    for j in range(14):
        ax.bar(t+(.13 if k else -.13),v/14+.003,width=.24,bottom=.3+j*v/14,color=cmap(.28+j*.05),lw=0)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2087)
fig,ax=panels(polar=True)
t=ring(ax,names(12))
a=rng.uniform(.3,1,12)
ax.bar(t,a,bottom=1.1,width=.42,color=[color(i//4) for i in range(12)])
inner=ax.inset_axes([.29,.29,.42,.42],projection="rectilinear")
inner.pie(a.reshape(3,4).sum(1),colors=[color(i) for i in range(3)],autopct="%.0f%%",textprops={"fontsize":7})
ax.set_yticks([])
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import names, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2088)
fig,ax=panels(polar=True)
t=ring(ax,names(16))
h=rng.uniform(.16,.8,16)
ax.bar(t,-h,width=.32,bottom=1,color=plt.cm.magma(.25+.6*h))
ax.set_ylim(0,1)
ax.set_yticks([.25,.5,.75,1],[".75",".50",".25","0"])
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2089)
fig,ax=panels()
v=rng.integers(200,500,10)
ax.bar(range(10),v,color=color(0),alpha=.65)
right=ax.twinx()
right.plot(rng.binomial(v,.4)/v,"D-",color=color(1))
right.set_ylabel("Completion fraction",color=color(1))
ax.set(xlabel="Period",ylabel="Volume")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2090)
fig,ax=panels()
v=rng.integers(120,340,8)
ax.bar(range(8),v,color=color(0),alpha=.48,width=.8)
right=ax.twinx()
right.bar(range(8),rng.uniform(4,12,8),color=color(1),width=.36)
ax.set(ylim=(0,360),ylabel="Count")
right.set(ylim=(0,24),ylabel="Cost per unit")
ax.set_xticks(range(8),names(8))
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from _utils.plot_utils import uncertainty_band

setup_style()
rng = np.random.default_rng(2091)
# 每行是一名受试者的模拟曲线，误差带按受试者数计算，非时间点数。
time = np.linspace(-2, 10, 121)
elapsed = np.clip(time, 0, None)
pulse = (1 - np.exp(-elapsed / 0.6)) * np.exp(-elapsed / 4)
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.85)
ax.axvline(0, color='0.45', ls=':', label='刺激开始')
for i, (label, amplitude) in enumerate([('处理组', 1.6), ('对照组', 0.75)]):
    curves = rng.normal(0, 0.16, (24, 1)) + rng.normal(amplitude, 0.25, (24, 1)) * pulse
    curves += rng.normal(0, 0.08, curves.shape)
    mean = curves.mean(axis=0)
    sem = curves.std(axis=0, ddof=1) / np.sqrt(len(curves))
    color = PALETTE[i % len(PALETTE)]
    uncertainty_band(ax, time, mean - sem, mean + sem, color=color, alpha=0.23)
    ax.plot(time, mean, ['-', '--'][i], color=color, label=label)
ax.set(xlabel='相对刺激时间 (s)', ylabel='模拟响应（均值 ± SEM）')
ax.legend(frameon=False)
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from _utils.plot_utils import uncertainty_band

setup_style()
rng = np.random.default_rng(2092)
time = np.linspace(0, 24, 73)
fig, axes = plt.subplots(1, 3, figsize=(9.0, 3.6), sharex=True, sharey=True,
                         layout='constrained')
set_paper_placement(fig, width_fraction=1.0)
# 同一批个体在三个部位的模拟响应。共享纵轴，保留组间幅度差异。
amplitude = rng.normal(1.0, 0.20, (16, 1))
for i, (ax, peak) in enumerate(zip(axes, [4, 8, 12])):
    u = time / peak
    curves = amplitude * (1 - 0.16*i) * u * np.exp(1 - u)
    curves += rng.normal(0, 0.07, curves.shape)
    mean = curves.mean(axis=0)
    sem = curves.std(axis=0, ddof=1) / np.sqrt(len(curves))
    color = PALETTE[i % len(PALETTE)]
    uncertainty_band(ax, time, mean - sem, mean + sem, color=color, alpha=0.25)
    ax.plot(time, mean, color=color)
    ax.set(title=f"部位 {'ABC'[i]}", xlabel='时间 (h)', xticks=[0, 6, 12, 18, 24])
axes[0].set_ylabel('模拟响应（均值 ± SEM）')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement

setup_style()
rng = np.random.default_rng(2093)
time = np.arange(0, 13, 2)
fig, axes = plt.subplots(2, 2, figsize=(8, 6), sharex=True, sharey=True,
                         layout='constrained')
set_paper_placement(fig, width_fraction=0.98)
for i, ax in enumerate(axes.flat):
    for j, label in enumerate(['处理 A', '处理 B']):
        signal = (1 + 0.15*i + 0.5*j) * (1 - np.exp(-time / (2 + i)))
        # 每个个体、每种处理、每个时间点均有 6 次技术重复，误差棒为重复间 SD。
        repeats = signal + rng.normal(0, 0.12, (6, time.size))
        ax.errorbar(time, repeats.mean(axis=0), yerr=repeats.std(axis=0, ddof=1),
                    fmt=['o-', 's--'][j], ms=4, capsize=3, elinewidth=1,
                    color=PALETTE[j % len(PALETTE)], label=label)
    ax.set(title=f'模拟个体 {i+1}', xticks=time)
    if i >= 2:
        ax.set_xlabel('时间 (h)')
    if i % 2 == 0:
        ax.set_ylabel('响应（均值 ± SD）')
axes[0, 0].legend(frameon=False, loc='upper left')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from scipy.stats import f, ttest_ind
from statsmodels.stats.multitest import multipletests

setup_style()
rng = np.random.default_rng(2094)
# 平衡混合设计，组间独立，个体内为随机截距与独立等方差噪声，满足球形性。
groups, n, k = 2, 24, 6
time = np.arange(k)
y = rng.normal(0, 0.45, (groups, n, 1)) + rng.normal(0, 0.35, (groups, n, k))
y += 0.08*time
y[1] += 0.25 * np.clip(time - 1, 0, None)
# 去除个体均值，分别计算组别×时间交互项和个体×时间残差平方和。
centered = y - y.mean(axis=2, keepdims=True)
profile = centered.mean(axis=1, keepdims=True)
ss_interaction = n * np.sum((profile - profile.mean(axis=0))**2)
ss_error = np.sum((centered - profile)**2)
df1, df2 = (groups - 1)*(k - 1), groups*(n - 1)*(k - 1)
F = (ss_interaction / df1) / (ss_error / df2)
p = f.sf(F, df1, df2)
# 事后对每个时间点比较两组，Holm 校正全部 k 次 Welch 检验。
p_raw = ttest_ind(y[0], y[1], axis=0, equal_var=False).pvalue
p_adj = multipletests(p_raw, method='holm')[1]
mean, sem = y.mean(axis=1), y.std(axis=1, ddof=1) / np.sqrt(n)
fig, ax = plt.subplots(figsize=(7.4, 4.7))
set_paper_placement(fig, width_fraction=0.95)
for i, label in enumerate(['对照组', '处理组']):
    ax.errorbar(time, mean[i], yerr=sem[i], fmt=['o-', 's--'][i],
                capsize=3, color=PALETTE[i % len(PALETTE)], label=label)
if p < 0.05:
    for j, q in enumerate(p_adj):
        if q < 0.05:
            ax.text(j, (mean + sem)[:, j].max() + 0.06, '*' * (1 + int(q < .01) + int(q < .001)),
                    ha='center', va='bottom')
ax.margins(y=0.2)
ax.set(xticks=time, xlabel='测量轮次（Holm 校正后 * < .05，** < .01，*** < .001）',
       ylabel='模拟响应（均值 ± SEM）',
       title=f'组别与时间交互效应  F({df1}, {df2}) = {F:.2f}, p = {p:.2g}')
ax.legend(frameon=False, loc='upper left')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from scipy.optimize import curve_fit
from scipy.stats import t
from _utils.plot_utils import uncertainty_band

setup_style()
rng = np.random.default_rng(2095)
def four_pl(x, low, high, ec50, hill):
    return low + (high - low) / (1 + (ec50 / x)**hill)

# 正浓度，独立重复；示例使用同方差误差。置信带针对拟合均值。
dose = np.repeat(np.geomspace(0.01, 100, 12), 5)
response = four_pl(dose, 5, 94, 1.6, 1.3) + rng.normal(0, 4, dose.size)
params, cov = curve_fit(four_pl, dose, response, p0=[0, 100, 1, 1],
                        bounds=([-np.inf, 0, 1e-6, 0.01], [100, np.inf, np.inf, 8]))
grid = np.geomspace(dose.min(), dose.max(), 256)
fit = four_pl(grid, *params)
low, high, ec50, hill = params
s = 1 / (1 + (ec50 / grid)**hill)
d = (high - low) * s * (1 - s)
jac = np.column_stack([1 - s, s, -hill*d / ec50, d*np.log(grid / ec50)])
se = np.sqrt(np.einsum('ij,jk,ik->i', jac, cov, jac).clip(min=0))
margin = t.ppf(0.975, dose.size - len(params)) * se
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.87)
ax.set_xscale('log')
ax.scatter(dose, response, color=PALETTE[0], alpha=0.48, s=17, label='模拟重复测量')
uncertainty_band(ax, grid, fit - margin, fit + margin, color=PALETTE[0], alpha=0.24)
ax.plot(grid, fit, color=PALETTE[0], label='4PL 拟合与逐点 95% CI')
ax.axvline(ec50, color='0.4', ls='--', lw=1, label=f'EC50 = {ec50:.2f}')
ax.set(xlabel='浓度 (μmol/L)', ylabel='响应 (%)')
ax.legend(frameon=False, loc='upper left')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from scipy.interpolate import PchipInterpolator

setup_style()
rng = np.random.default_rng(2096)
# 保形分段三次插值，不在两个相邻采样点间另造极值。
x = np.arange(10)
grid = np.linspace(x.min(), x.max(), 361)
fig, ax = plt.subplots(figsize=(7.1, 4.4))
set_paper_placement(fig, width_fraction=0.86)
for i, (peak, height) in enumerate([(3.2, 1.0), (6.1, 0.78)]):
    y = height * np.exp(-0.5*((x - peak) / 1.65)**2) + rng.normal(0, 0.013, len(x))
    smooth = PchipInterpolator(x, y)(grid)
    color = PALETTE[i % len(PALETTE)]
    ax.plot(grid, smooth, ['-', '--'][i], color=color, label=f'模拟序列 {i+1}')
    ax.scatter(x, y, s=24, color=color, zorder=3)
    j = np.argmax(y)
    for size, alpha in [(650, 0.09), (300, 0.16), (135, 0.25)]:
        ax.scatter(x[j], y[j], s=size, alpha=alpha, color=color, edgecolors='none')
    ax.annotate(f'{y[j]:.2f}', (x[j], y[j]), xytext=(0, 14),
                textcoords='offset points', ha='center')
ax.margins(y=0.18)
ax.set(xticks=x, xlabel='采样时刻 (s)', ylabel='响应幅度')
ax.legend(frameon=False, loc='upper right')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from scipy.signal import find_peaks, savgol_filter

setup_style()
rng = np.random.default_rng(2097)
# 等间距采样。按峰宽调节奇数窗口和多项式阶数，不能把平滑点当作新增观测。
x = np.linspace(0, 50, 501)
raw = 1.1*np.exp(-((x - 14) / 3.6)**2) + 0.83*np.exp(-((x - 35) / 5.4)**2)
raw += rng.normal(0, 0.12, x.size)
window, order = 55, 3
smooth = savgol_filter(raw, window_length=window, polyorder=order)
peaks, _ = find_peaks(smooth, prominence=0.4, distance=window)
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.88)
ax.scatter(x, raw, s=9, alpha=0.36, color='0.45', edgecolors='none', label='模拟采样点')
ax.plot(x, smooth, color=PALETTE[0], lw=2, label=f'SG 平滑（窗口 {window}，{order} 阶）')
for j in peaks:
    ax.vlines(x[j], 0, smooth[j], ls=':', color='0.35', lw=1)
    ax.plot(x[j], smooth[j], 'o', color=PALETTE[0])
ax.set_title("峰值 (时间, 幅度)   " + "   ".join(f"({x[j]:.1f}, {smooth[j]:.2f})" for j in peaks))
ax.margins(y=0.17)
ax.set(xlabel='时间 (s)', ylabel='信号幅度')
ax.legend(frameon=False, loc='upper right')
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, half, paired, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2098)
fig,ax=panels()
a,b=paired(rng,40)
for v in zip(a,b):
    ax.plot([0,1],v,"o-",color=color(int(v[1]<v[0])),ms=3,alpha=.45)
half(ax,a,0,-1,0)
half(ax,b,1,1,1)
ax.plot([0,1],[a.mean(),b.mean()],"kD-",lw=2)
ax.set_xticks([0,1],["Initial","Follow-up"])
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement

setup_style()
rng = np.random.default_rng(2099)
# 正值频率横跨五个数量级，折点对应实际模拟采样位置。
freq = np.geomspace(0.1, 1e4, 21)
fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, width_fraction=0.86)
for i, fc in enumerate([2, 20, 200, 2000]):
    gain = 1 / np.sqrt(1 + (freq / fc)**2)
    response = 20 * np.log10(gain) + rng.normal(0, 0.5, len(freq))
    ax.semilogx(freq, response, marker='os^D'[i], ms=4, ls=['-', '--', '-.', ':'][i],
                color=PALETTE[i % len(PALETTE)], label=f'{fc} Hz')
ax.set(xlabel='频率 (Hz)', ylabel='模拟增益 (dB)', xlim=(freq.min(), freq.max()))
ax.legend(title='截止频率', frameon=False, loc='lower left', ncol=2)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2100)
fig,ax=panels(width=9)
a=rng.poisson(9,(12,3))
ax.plot(a.sum(1),"o-")
ax.set_ylim(0,75)
for j,pos in enumerate([1,5,9]):
    small=ax.inset_axes([.07+.31*j,.64,.23,.28])
    small.set_xticks(range(3),list("ABC"))
    small.bar(range(3),a[pos],color=[color(i) for i in range(3)])
    small.set_title(f"t = {pos}",fontsize=8)
ax.set(xlabel="Period",ylabel="Total")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2101)
fig,axes=panels(2,2,8,6,height_ratios=[2,1])
for k in range(2):
    y=rng.poisson(9+k*4,(3,12))
    for j,v in enumerate(y):
        axes[0,k].plot(v,"o-",ms=3,color=color(j))
    axes[1,k].bar(list("ABC"),y.sum(1),color=[color(j) for j in range(3)])
    axes[0,k].set_title(f"Monthly series · Site {k+1}")
    axes[1,k].set_ylabel("Year total")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels, radar, ring, stars
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2102)
fig,ax=panels(polar=True,height=5)
u=np.linspace(0,2*np.pi,12,endpoint=False)
a=rng.normal(.54+.22*np.cos(u),.13,(30,12))
b=rng.normal(.52+.18*np.sin(u),.15,(28,12))
t=ring(ax,names(12,"T"))
for j,v in enumerate([a,b]):
    radar(ax,t,v.mean(0),j,fill=False)
    ax.errorbar(t,v.mean(0),yerr=stats.sem(v),fmt="none",color=color(j))
for angle,p in zip(t,stats.ttest_ind(a,b,equal_var=False).pvalue):
    ax.text(angle,.93,stars(p*len(t)),ha="center")
ax.set_ylim(0,1.04)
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
import statsmodels.api as sm
from patsy import dmatrix, build_design_matrices
from scipy.special import expit
from _utils.plot_utils import uncertainty_band

setup_style()
rng = np.random.default_rng(2103)
# 模拟队列：二元结局，调整年龄。自然立方样条在边界结点外线性延伸。
dose = rng.uniform(0, 100, 850)
age = rng.normal(50, 10, dose.size)
logit = -1.2 + 0.0007*(dose - 38)**2 + 0.025*(age - 50)
outcome = rng.binomial(1, expit(logit))
X = dmatrix("cr(dose, df=4, constraints='center') + age", {'dose': dose, 'age': age})
fit = sm.GLM(outcome, X, family=sm.families.Binomial()).fit()
grid = np.linspace(1, 99, 197)
# 使用原拟合结点与中心化约束，直接构造对比，保留基准估计的不确定性。
pred = build_design_matrices([X.design_info], {'dose': grid, 'age': np.full_like(grid, 50)})[0]
delta = np.asarray(pred) - pred[grid == 50]
log_or = delta @ fit.params
se = np.sqrt(np.einsum('ij,jk,ik->i', delta, fit.cov_params(), delta).clip(min=0))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
set_paper_placement(fig, width_fraction=0.9)
color = PALETTE[0]
uncertainty_band(ax, grid, np.exp(log_or - 1.96*se), np.exp(log_or + 1.96*se),
                 color=color, alpha=0.24, label='逐点 95% CI')
ax.plot(grid, np.exp(log_or), color=color, label='限制性立方样条')
ax.axhline(1, lw=1, color='0.45', ls='--')
ax.scatter([50], [1], s=32, color=color, zorder=3, label='参照暴露量 50')
ax.set(xlabel='模拟暴露量', ylabel='年龄调整后比值比 (OR)')
ax.legend(frameon=False, loc='upper left')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from scipy.stats import linregress, t

setup_style()
rng = np.random.default_rng(2104)
# 独立模拟单位上的标准化暴露与十个连续结局。按逐项区间分层，不作多重检验断言。
x = rng.normal(size=120)
fits = [linregress(x, b*x + rng.normal(size=len(x))) for b in np.linspace(-0.45, 0.45, 10)]
beta = np.array([m.slope for m in fits])
margin = t.ppf(0.975, len(x) - 2) * np.array([m.stderr for m in fits])
low, high = beta - margin, beta + margin
tiers = np.where(low > 0, 0, np.where(high < 0, 2, 1))
order = np.lexsort((-beta, tiers))
fig, (ax, table) = plt.subplots(1, 2, figsize=(8.3, 5.6), sharey=True,
                                gridspec_kw={'width_ratios': [1.25, 1]}, layout='constrained')
set_paper_placement(fig, width_fraction=1.0)
ax.axvline(0, color='0.45', ls='--', lw=1)
for row, j in enumerate(order):
    tier = tiers[j]
    if row % 2 == 0:
        for panel in (ax, table):
            panel.axhspan(row - 0.5, row + 0.5, color='0.5', alpha=0.07)
    ax.errorbar(beta[j], row, xerr=margin[j], fmt='^ov'[tier], capsize=3,
                color=PALETTE[tier % len(PALETTE)])
    table.text(0.03, row, f'{beta[j]:.2f} [{low[j]:.2f}, {high[j]:.2f}]', va='center')
    table.text(0.84, row, ['正向', '含零', '负向'][tier], ha='center', va='center')
ax.set_yticks(np.arange(len(order)), [f'模拟结局 {j+1:02}' for j in order])
ax.set(ylim=(len(order)-0.5, -0.5), xlabel='回归系数 β')
table.set_title('β [95% CI]              区间分层')
table.axis('off')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from statsmodels.duration.hazard_regression import PHReg

setup_style()
rng = np.random.default_rng(2105)
# 两项标准化暴露同时进入每个结局的 Cox 模型。事件时间与删失时间独立模拟。
n = 460
exposure = rng.normal(size=(n, 2))
effects = [(-.35, .18), (.10, -.22), (.0, .3), (.18, -.1), (.38, .05), (-.22, -.3)]
fig, (ax, col_a, col_b) = plt.subplots(1, 3, figsize=(9.5, 4.9), sharey=True,
                                      gridspec_kw={'width_ratios': [1.45, 1, 1]},
                                      layout='constrained')
set_paper_placement(fig, width_fraction=1.0)
ax.axvline(1, color='0.4', ls='--', lw=1)
for row, b in enumerate(effects):
    event = rng.exponential(10 * np.exp(-(exposure @ b)))
    censor = rng.exponential(16, n)
    fit = PHReg(np.minimum(event, censor), exposure, status=(event <= censor).astype(int)).fit()
    hr = np.exp(fit.params)
    bounds = np.exp(fit.conf_int())
    for j, panel in enumerate([col_a, col_b]):
        lo, hi = bounds[j]
        ax.errorbar(hr[j], row + (2*j - 1)*0.15, xerr=[[hr[j] - lo], [hi - hr[j]]],
                    fmt='os'[j], ms=5, capsize=3, color=PALETTE[j % len(PALETTE)])
        panel.text(0.5, row, f'{hr[j]:.2f} [{lo:.2f}, {hi:.2f}]', ha='center', va='center')
ax.set_yticks(np.arange(len(effects)), [f'模拟结局 {i+1}' for i in range(len(effects))])
ax.set(xscale='log', xlabel='每增加 1 SD 的 HR', ylim=(len(effects)-0.45, -0.55))
ax.set_xticks([0.5, 1, 2], ['0.5', '1', '2'])
ax.minorticks_off()
for j, panel in enumerate([col_a, col_b]):
    panel.set_title(['● A', '■ B'][j] + '   HR [95% CI]', color=PALETTE[j % len(PALETTE)])
    panel.axis('off')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
from statsmodels.duration.hazard_regression import PHReg

setup_style()
rng = np.random.default_rng(2106)
# 六个模拟亚群评分同时进入 Cox 模型。编号固定，按调整后 HR 从高到低排序。
labels = ['亚群 A', '亚群 B', '亚群 C', '亚群 D', '亚群 E', '亚群 F']
scores = rng.normal(size=(550, len(labels)))
z = (scores - scores.mean(axis=0)) / scores.std(axis=0, ddof=1)
event = rng.exponential(8 * np.exp(-(z @ np.array([.31, -.16, .02, -.32, .16, .03]))))
censor = rng.exponential(12, len(z))
fit = PHReg(np.minimum(event, censor), z, status=(event <= censor).astype(int)).fit()
hr, limits = np.exp(fit.params), np.exp(fit.conf_int())
order = np.argsort(hr)[::-1]
fig, (names, ax, table) = plt.subplots(1, 3, figsize=(8.2, 4.5), sharey=True,
                                        gridspec_kw={'width_ratios': [0.72, 1.6, 1]},
                                        layout='constrained')
set_paper_placement(fig, width_fraction=1.0)
ax.axvline(1, color='0.45', ls=':', lw=1.2)
for row, j in enumerate(order):
    color = PALETTE[j % len(PALETTE)]
    lo, hi = limits[j]
    names.text(0.16, row, str(j+1), ha='center', va='center',
               bbox=dict(boxstyle='circle,pad=0.3', edgecolor=color, facecolor='white', lw=1.6))
    names.text(0.38, row, labels[j], va='center')
    ax.errorbar(hr[j], row, xerr=[[hr[j] - lo], [hi - hr[j]]],
                fmt='D', capsize=3, color=color)
    table.text(0.5, row, f'{hr[j]:.2f} [{lo:.2f}, {hi:.2f}]', ha='center', va='center')
names.set_title('模拟亚群')
names.axis('off')
table.set_title('HR [95% CI]')
table.axis('off')
ax.set(xscale='log', xlabel='评分每增加 1 SD 的调整 HR', ylim=(len(order)-0.5, -0.5), yticks=[])
ax.set_xticks([0.5, 0.75, 1, 1.5, 2], ['0.5', '0.75', '1', '1.5', '2'])
ax.minorticks_off()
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import count_sets, panels, upset
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2107)
fig,axes=panels(2,1,height_ratios=[3,1])
mask=count_sets(rng)
upset(*axes,mask)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import count_sets, grid, section, upset
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2108)
fig,g=grid(2,2,width_ratios=[1,4],height_ratios=[3,1])
mask=count_sets(rng)
groups=rng.integers(0,2,len(mask))
top=section(fig,g[0,1])
low=section(fig,g[1,1])
upset(top,low,mask,groups)
top.legend()
side=section(fig,g[1,0])
side.barh(range(4),mask.sum(0),color=".45")
side.invert_xaxis()
side.set_yticks([])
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, venn
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2109)
fig,ax=panels()
a=set(rng.choice(100,55,replace=False))
b=set(rng.choice(100,38,replace=False))
venn(ax,a,b)
ax.set_title("A and B · area proportional to count")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, ribbons
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2110)
fig,ax=panels()
v=rng.integers(0,4,190)
w=(v+rng.choice([0,1,2],len(v),p=[.6,.2,.2]))%4
ribbons(ax,[v,w],gradient=True)
ax.set_xticklabels(["Source","Destination"])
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, ribbons
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2111)
fig,ax=panels(width=9)
cols=[rng.integers(0,3,130)]
for k in range(3):
    cols.append((cols[-1]+rng.binomial(1,.23,len(cols[0])))%3)
ribbons(ax,cols)
ax.set_title("Cohort transitions across four visits")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import chord_link, color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2112)
from matplotlib.patches import Wedge
fig,ax=panels(width=7,height=6)
importance=rng.gamma(2,1,(6,4))
theta=np.arange(10)*2*np.pi/10
for i,j in np.ndindex(importance.shape):
    chord_link(ax,theta[i],theta[6+j],.4+importance[i,j],color(i//2))
totals=np.r_[importance.sum(axis=1),importance.sum(axis=0)]
for k,(t,v) in enumerate(zip(np.degrees(theta),totals)):
    shade=color(k//2 if k<6 else 3)
    ax.add_patch(Wedge((0,0),1.08,t-16,t+16,width=.08,fc=shade))
    h=.5*v/totals.max()
    ax.add_patch(Wedge((0,0),1.11+h,t-13,t+13,width=h,fc=shade,alpha=.74))
    ax.text(1.79*np.cos(theta[k]),1.79*np.sin(theta[k]),f"F{k+1}" if k<6 else f"R{k-5}",ha="center",va="center")
ax.set(xlim=(-2,2),ylim=(-2,2),aspect="equal",title="Factor importance → response totals")
ax.axis("off")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, pie_at
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2113)
fig,axes=panels(1,3,10,4)
for k,ax in enumerate(axes):
    for i in range(4):
        for j in range(5):
            pie_at(ax,i,j,rng.dirichlet([1,1+k,2]),rng.uniform(.21,.46))
    ax.set(xlim=(-.6,3.6),ylim=(-.6,4.6),aspect="equal",title=f"Composition {k+1}",xticks=range(4),yticks=range(5))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import box, cloud, color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2114)
fig,ax=panels()
inset=ax.inset_axes([.1,.54,.33,.4])
errors=[]
for i in range(2):
    x=np.linspace(0,4)
    y=x**2+2*i+cloud(rng,50,scale=i+.55)
    pred=np.polyval(np.polyfit(x,y,2),x)
    ax.scatter(x,y,s=10,color=color(i))
    ax.plot(x,pred,color=color(i))
    errors.append(y-pred)
box(inset,errors,w=.6)
inset.set_xticks([0,1],["A","B"])
inset.set_title("Residual",fontsize=8)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import correlations, dots, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2115)
fig,ax=panels()
r=correlations(rng,10)
d=dots(ax,r)
fig.colorbar(d,ax=ax,label="Pearson r")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, correlations, grid, heat, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2116)
fig,g=grid(1,2,width_ratios=[4,1])
r=correlations(rng,8)
ax=section(fig,g[0])
heat(ax,r)
side=section(fig,g[1],sharey=ax)
side.barh(range(8),(abs(r).sum(1)-1)/7,color=color(2))
side.tick_params(labelleft=False)
side.set_xlabel("Mean |r|")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import correlations, grid, heat, names, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2117)
from scipy.cluster.hierarchy import dendrogram,linkage
fig,g=grid(2,2,height_ratios=[1,4],width_ratios=[1,4])
r=correlations(rng,11)
u=linkage(r,method="ward")
a=dendrogram(u,ax=section(fig,g[0,1]),no_labels=True)["leaves"]
b=dendrogram(u,ax=section(fig,g[1,0]),orientation="left",no_labels=True)["leaves"]
ax=section(fig,g[1,1])
heat(ax,r[np.ix_(b[::-1],a)])
ax.set_xticklabels(np.array(names(11))[a])
ax.set_yticklabels(np.array(names(11))[b[::-1]])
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import correlations, heat, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2118)
fig,ax=panels()
a,b=correlations(rng,9),correlations(rng,9)
r=np.triu(a,1)+np.tril(b,-1)
heat(ax,r)
for i in range(9):
    ax.text(i,i,str(i+1),ha="center",va="center")
ax.set_title("Above · cohort A     Below · cohort B")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import correlations, grid, names, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2119)
from scipy.cluster.hierarchy import linkage,dendrogram
fig,g=grid(2,1,height_ratios=[1,2])
r=correlations(rng,12)
top=section(fig,g[0])
ids=dendrogram(linkage(r,method="average"),ax=top,no_labels=True)["leaves"]
ax=section(fig,g[1])
x,y=np.meshgrid(np.arange(13),np.arange(13))
ax.pcolormesh((x+y)/2,x-y,np.ma.array(r[np.ix_(ids,ids)],mask=np.tril(np.ones_like(r),-1)),vmin=-1,vmax=1,cmap="RdBu_r")
ax.set(xlim=(0,12),ylim=(0,12),yticks=[])
ax.set_xticks(np.arange(12)+.5,np.array(names(12))[ids],fontsize=8)
ax.invert_yaxis()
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import grid, heat, names, order, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2120)
fig,g=grid(2,2,width_ratios=[.2,6],height_ratios=[.25,5])
x=rng.normal(size=(60,16))
x[:,10:]+=x[:,:6]
r=np.corrcoef(x.T)[:10,10:]
rows,cols=order(r),order(r.T)
ax=section(fig,g[1,1])
heat(ax,r[np.ix_(rows,cols)])
ax.set_xticklabels(np.array(names(6,"B"))[cols])
ax.set_yticklabels(np.array(names(10,"A"))[rows])
for v,slot in [(rows[:,None],g[1,0]),(cols[None,:],g[0,1])]:
    bar=section(fig,slot)
    bar.imshow(v%3,cmap="Set2",aspect="auto")
    bar.axis("off")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2121)
fig,ax=panels(width=9,height=6)
# Simulated categorical matrix, no biological sequences or measurements.
z=rng.normal(0,.5,(20,15))
mask=rng.integers(0,20,z.shape[1])
z[mask,np.arange(15)]=np.nan
im=ax.imshow(z,cmap="PuOr",vmin=-1,vmax=1,aspect="auto")
ax.scatter(np.arange(15),mask,marker="x",color=".3")
ax.set_yticks(range(20),names(20,"Class "),fontsize=7)
ax.set(xticks=range(15),xlabel="Position index",title="Simulated effect matrix · × reference")
fig.colorbar(im,ax=ax)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import correlations, dots, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2122)
fig,axes=panels(1,3,width=10)
for j,ax in enumerate(axes):
    r=correlations(rng,5)
    dots(ax,r,np.tril(abs(r)))
    ax.set_title(f"Cohort {j+1}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import correlations, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2123)
fig,ax=panels()
i,j=np.indices((6,5))
for k in range(2):
    r=correlations(rng,11)[:6,6:]
    ax.scatter(j+.28*k,i,s=220*abs(r),c=r,cmap="RdBu_r",vmin=-1,vmax=1,marker=["s","o"][k])
ax.set_xticks(np.arange(5)+.14,names(5))
ax.set_yticks(range(6),names(6,"Score "))
ax.set_title("Cohort A · squares      Cohort B · dots")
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS
setup_style()
rng = np.random.default_rng(2124)
year = np.arange(1986, 2026)
a = (year - year.mean()) / 10 + rng.normal(0, 0.7, len(year))
b = 0.8*a + rng.normal(0, 0.6, len(year))
c = rng.normal(0, 1, len(year)) - 0.4*a
samples = np.column_stack([a, b, c, 0.5*b - c + rng.normal(0, 0.7, len(year))])
names = ["A", "B", "C", "D"]
n = len(names)
fig, axes = plt.subplots(n, n+1, figsize=(8.2, 6.2), layout="constrained")
for i in range(n):
    y = samples[:, i]
    for j in range(n+1):
        ax = axes[i, j]
        x = year if j == n else samples[:, j]
        if i == j:
            ax.hist(x, bins=9, color=PALETTE[0], alpha=0.82, edgecolor="white")
        elif i < j < n:
            r = np.corrcoef(x, y)[0, 1]
            ax.set_facecolor(plt.cm.RdBu(0.5 + 0.3*r))
            ax.text(0.5, 0.5, f"r = {r:.2f}", transform=ax.transAxes,
                    ha="center", va="center", color=COLORS["text"])
        else:
            ax.scatter(x, y, color=PALETTE[0], alpha=0.63, s=13, edgecolor="none")
            slope, intercept = np.polyfit(x, y, 1)
            limits = np.array([x.min(), x.max()])
            ax.plot(limits, slope*limits + intercept, color=PALETTE[1], lw=2)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        if i == 0:
            ax.set_title("年份" if j == n else names[j], fontsize=12)
        if j == 0:
            ax.set_ylabel(names[i], rotation=0, labelpad=13, va="center")
        if i == n-1:
            ticks = [x.min(), x.max()]
            tick_labels = [str(int(v)) if j == n else f"{v:.1f}" for v in ticks]
            ax.set_xticks(ticks, tick_labels, fontsize=9)
save_fig(fig, "figures/fig_journal_98.pdf")
```

---

## 99. 散点矩阵 + 相关网络图（Scatter Matrix with Correlation Network）

- **配方编号**：`journal #99` | **图组**：`pairplot` | **表达目标**：`看关系`
- **适用场景**：性状间关系和性状与响应变量的相关
- **数据要求**：解释性状和响应变量

```python
import numpy as np
import matplotlib.pyplot as plt
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, color, grid, names, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2125)
import networkx as nx
x,_=clusters(rng,16)
x=x[:,:4]
fig,g=grid(4,7,width=10,height=6)
for i,j in np.ndindex(4,4):
    ax=section(fig,g[i,j])
    if i==j:
        ax.hist(x[:,i],8)
    elif i>j:
        ax.scatter(x[:,j],x[:,i],s=7)
    else:
        ax.text(.5,.5,f"{np.corrcoef(x[:,j],x[:,i])[0,1]:.2f}",ha="center")
    ax.set(xticks=[],yticks=[])
net=nx.Graph()
net.add_nodes_from(names(4))
for i,j in zip(*np.triu_indices(4,1)):
    r=np.corrcoef(x[:,j],x[:,i])[0,1]
    if abs(r)>.25:
        net.add_edge(f"G{i+1}",f"G{j+1}",weight=abs(r))
panel=section(fig,g[:,4:])
pos=nx.circular_layout(net)
nx.draw_networkx(net,pos,ax=panel,with_labels=False,width=[5*d["weight"] for *_,d in net.edges(data=True)],node_color=color(0),node_size=380)
for label,(u,v) in pos.items():
    panel.text(1.32*u,1.32*v,label,ha="center",va="center")
panel.set(xlim=(-1.55,1.55),ylim=(-1.55,1.55),aspect="equal")
panel.axis("off")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, density, panels, surface
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2126)
fig,axes=panels(4,4,height=7)
x,_=clusters(rng,50)
for (i,j),ax in np.ndenumerate(axes):
    if i>j:
        ax.contourf(*surface(x[:,j],x[:,i]),levels=7,cmap="Blues")
    elif i==j:
        u,d=density(x[:,i])
        ax.fill_between(u,d,alpha=.55)
    else:
        r=np.corrcoef(x[:,i],x[:,j])[0,1]
        ax.set_facecolor(plt.cm.Blues(.12+.7*abs(r)))
        ax.text(.5,.5,f"{r:.2f}",ha="center")
    ax.set(xticks=[],yticks=[])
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, heat, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2127)
from scipy.spatial.distance import pdist, squareform
fig,ax=panels(width=8,height=6)
env=rng.normal(size=(35,6))
abundance=rng.poisson(np.exp(.5*env[:,[0,2,3,5]]+.65))
d=squareform(pdist(abundance,metric="braycurtis"))
tri=np.triu_indices(len(env),1)
permutations=[rng.permutation(len(env)) for _ in range(499)]
null=np.array([d[np.ix_(p,p)][tri] for p in permutations])
heat=ax.imshow(np.ma.masked_array(np.corrcoef(env.T),np.tril(np.ones((6,6)),k=-1)),vmin=-1,vmax=1,cmap="RdBu_r")
for j in range(6):
    x=pdist(env[:,j,None])
    r=stats.pearsonr(d[tri],x).statistic
    centered=null-null.mean(1,keepdims=True)
    simulated=(centered@(x-x.mean()))/(np.linalg.norm(centered,axis=1)*np.linalg.norm(x-x.mean()))
    p=(1+np.sum(abs(simulated)>=abs(r)))/500
    ax.plot([-1.8,j-.48],[4,j],lw=.7+6*abs(r),color=color(0) if p<.05 else ".73",zorder=2)
ax.scatter([-1.8],[4],s=95,color=color(1))
ax.set(xticks=range(6),xticklabels=names(6,"E"),yticks=[],xlim=(-2.4,5.6),
       title="Community Mantel links · width = |r| · color = p < 0.05")
fig.colorbar(heat,ax=ax,label="Environmental correlation",shrink=.8)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, count_sets, names, panels, ring, venn
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2128)
fig,ax=panels(polar=True,height=6)
m=count_sets(rng)
v=m[:24].reshape(24,4)
t=ring(ax,names(24,"S"))
for j in range(4):
    ax.bar(t,.1,bottom=.53+j*.11,width=.24,color=[color(j) if item else ".9" for item in v[:,j]])
ax.set_yticks([])
core=ax.inset_axes([.26,.26,.48,.48],projection="rectilinear")
venn(core,set(np.flatnonzero(m[:24,0])),set(np.flatnonzero(m[:24,1])))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import count_sets, panels, upset
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2129)
fig,ax=panels(polar=True,height=7)
m=count_sets(rng)[:28]
theta=np.linspace(0,2*np.pi,len(m)+1)
ax.pcolormesh(theta,np.linspace(.68,1,5),m.T,cmap="BuGn",edgecolors="white",lw=.8)
ax.set(xticks=[],yticks=[],ylim=(0,1))
top=ax.inset_axes([.24,.49,.52,.20],projection="rectilinear")
bottom=ax.inset_axes([.24,.33,.52,.14],projection="rectilinear")
upset(top,bottom,m)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import heat, names, panels, stars
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2130)
fig,ax=panels()
v=rng.normal(rng.uniform(-.7,.7,(12,6,1)),1,(12,6,22))
p=stats.ttest_1samp(v,0,axis=2).pvalue
a=np.insert(v.mean(2),[4,8],np.nan,axis=0)
heat(ax,a)
for i,j in np.ndindex(p.shape):
    if p[i,j]<.05:
        ax.text(j,i+i//4,stars(p[i,j]),ha="center",va="center")
ax.set_yticks([i+i//4 for i in range(12)],names(12))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import heat, panels, stars
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2131)
fig,axes=panels(1,3,width=10)
for k,ax in enumerate(axes):
    a=rng.normal(size=(7,4,22))
    b=rng.normal(rng.uniform(-1,1,(7,4,1)),1,a.shape)
    p=stats.ttest_ind(a,b,axis=2,equal_var=False).pvalue
    heat(ax,(a-b).mean(2),norm=1.6)
    for i,j in np.ndindex(p.shape):
        ax.text(j,i,stars(p[i,j]),ha="center",va="center",fontsize=8)
    ax.set_title(f"Contrast {k+1}")
save_fig(fig, 'figures/fig_journal_105.pdf')
```

---

## 106. 对称风格热图（Paired-Triangle Tile Heatmap）

- **配方编号**：`journal #106` | **图组**：`heatmap` | **表达目标**：`比大小`
- **适用场景**：核对矩阵结构或两个条件下同一指标的反转
- **数据要求**：有标签的数值矩阵。比较模式需要第二个对齐且同尺度的矩阵

```python
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.patches import Polygon
from matplotlib.cm import ScalarMappable
from _utils.plot_utils import setup_style, save_fig
setup_style()
# 合成演示。单条件令 second = None。替换实测数据时同步核对色标范围、行列顺序和单位。
rng = np.random.default_rng(2132)
obs = rng.normal(size=(2, 90, 7))
obs[:, :, 1] += 1.8 * obs[:, :, 0]
obs[0, :, 4] -= 1.3 * obs[0, :, 3]
obs[1, :, 4] += 1.3 * obs[1, :, 3]
first, second = (np.corrcoef(x, rowvar=False) for x in obs)
fig, ax = plt.subplots(figsize=(5.1, 4.0), layout='constrained')
scale = ScalarMappable(norm=Normalize(-1, 1), cmap='RdBu_r')
if second is not None and second.shape != first.shape:
    raise ValueError('两组矩阵未对齐')
rows, cols = first.shape
for i, j in np.ndindex(first.shape):
    corners = [(j,i),(j+1,i),(j+1,i+1),(j,i+1)]
    parts = [(first,corners)] if second is None else [
        (first,[corners[k] for k in (0,1,3)]), (second,[corners[k] for k in (1,2,3)])]
    for values, vertices in parts:
        value = values[i,j]
        if np.isfinite(value) and abs(value) > 1:
            raise ValueError('观测超出色标，核对尺度')
        ax.add_patch(Polygon(vertices, facecolor=scale.to_rgba(value), ec='white', lw=.75))
        if not np.isfinite(value):
            ax.text(*np.mean(vertices,axis=0), '×', ha='center', va='center')
ax.set(xlim=(0,cols), ylim=(rows,0), aspect='equal')
ax.set_xticks(np.arange(cols)+.5,[f'V{j+1}' for j in range(cols)])
ax.set_yticks(np.arange(rows)+.5,[f'V{i+1}' for i in range(rows)])
ax.set_title('条件 A（左上）与 B（右下）' if second is not None else '条件 A')
fig.colorbar(scale, ax=ax, label='相关系数', shrink=.9)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import grid, heat, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2133)
fig,g=grid(2,3,height_ratios=[.23,4],width=10)
for k in range(3):
    v=rng.uniform(-1,1,(8,5))
    top=section(fig,g[0,k])
    top.imshow((v.mean(0)>0)[None,:],aspect="auto",cmap="Set2")
    top.set(title=f"Panel {k+1}",xticks=[],yticks=[])
    ax=section(fig,g[1,k])
    heat(ax,v)
    ax.set_ylabel(["Early","Middle","Late"][k],backgroundcolor="#dfebf4")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2134)
fig,ax=panels()
v=rng.uniform(.55,.98,(6,5))
im=ax.imshow(v,vmin=.5,vmax=1,cmap="Blues",aspect="auto")
for i,j in np.ndindex(v.shape):
    ax.text(j,i,f"{v[i,j]:.3f}",ha="center",va="center",weight="bold" if i==v[:,j].argmax() else "normal",color="white" if v[i,j]>.8 else ".1")
ax.set_xticks(range(5),names(5,"Task "))
ax.set_yticks(range(6),names(6,"Method "))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, grid, sample_effects, section, volcano
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2135)
fig,g=grid(3,1,height_ratios=[5,1,.52])
x,y=sample_effects(rng)
volcano(section(fig,g[0]),x,y)
rank=np.argsort(-x)
hit=(np.arange(len(x))%7==0)[rank]
w=abs(x[rank])*hit
rs=np.cumsum(w/w.sum()-(~hit)/(~hit).sum())
ax=section(fig,g[1])
ax.plot(rs)
ax.set_ylabel("ES")
strip=section(fig,g[2],sharex=ax)
strip.vlines(np.where(hit)[0],0,1,color=color(1))
strip.set(yticks=[],xlabel="Rank by effect")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels, sample_effects
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2136)
fig,ax=panels()
x,y=sample_effects(rng,460)
cut=.42+1.1/np.maximum(abs(x)-.45,.05)
ax.scatter(x,y,c=np.where(y>cut,color(1),".7"),s=12)
for s in (-1,1):
    u=np.linspace(.62,max(abs(x)),130)
    ax.plot(s*u,.42+1.1/(u-.45),ls="--",color=color(0))
ax.set(xlabel="Effect",ylabel="−log10(q)",ylim=(-.1,y.max()+.5))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, sample_effects, volcano
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2137)
fig,ax=panels()
x,y=sample_effects(rng,510)
volcano(ax,x,y)
for v in [-1,1]:
    ax.axvline(v,ls="--",c=".35")
for i in np.argsort(y)[-4:]:
    ax.annotate(f"V{i}",(x[i],y[i]),xytext=(6,3),textcoords="offset points",fontsize=8)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, grid, sample_effects, section, volcano
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2138)
fig,g=grid(2,4,width=11)
all_data=[]
for i in range(4):
    x,y=sample_effects(rng,145)
    all_data.append((x,y))
    ax=section(fig,g[i//2,2+i%2])
    volcano(ax,x,y)
    ax.set_title(f"Tissue {i+1}")
ax=section(fig,g[:,:2])
for k,(x,y) in enumerate(all_data):
    ax.scatter(x,y,s=9,alpha=.76,label=f"T{k+1}",color=color(k))
ax.set(title="Pooled effects",xlabel="log2 ratio",ylabel="−log10(q)")
ax.legend()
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, sample_effects, volcano
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2139)
fig,axes=panels(1,4,width=11,sharey=True)
for k,ax in enumerate(axes):
    x,y=sample_effects(rng,175)
    volcano(ax,x,y,.75)
    ax.set_title(f"Cluster {k+1}")
    ax.axvspan(-.75,.75,color=".7",alpha=.15)
    ax.set_xlim(-3.2,3.2)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import names, panels, sample_effects
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2140)
fig,ax=panels(width=9)
for i in range(5):
    x,y=sample_effects(rng,120)
    m=ax.scatter(i+.11*x,y,c=x,cmap="coolwarm",vmin=-2.5,vmax=2.5,s=12)
ax.axhline(-np.log10(.05),ls=":",color=".35")
ax.set_xticks(range(5),names(5,"Contrast "))
ax.set_ylabel("−log10(q)")
fig.colorbar(m,ax=ax,label="log2 ratio")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import enriched, panels, sample_effects, volcano
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2141)
import networkx as nx
fig,axes=panels(1,2,width=9)
x,y=sample_effects(rng)
volcano(axes[0],x,y)
sets,score=enriched(x,y,rng)
net=nx.Graph()
net.add_nodes_from(range(len(sets)))
for i,j in zip(*np.triu_indices(len(sets),1)):
    w=len(sets[i]&sets[j])/len(sets[i]|sets[j])
    if w>.04:
        net.add_edge(i,j,weight=w)
nx.draw_networkx(net,pos=nx.spring_layout(net,seed=7),ax=axes[1],with_labels=False,node_size=380+95*score,node_color=score,cmap=plt.cm.Oranges,width=[20*d["weight"] for *_,d in net.edges(data=True)])
axes[1].set_title("Set overlap · Jaccard")
fig.colorbar(axes[1].collections[0],ax=axes[1],label="−log10(p)",shrink=.6)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, enriched, names, panels, sample_effects, volcano
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2142)
fig,axes=panels(1,2,9,4,width_ratios=[3,2])
x,y=sample_effects(rng)
volcano(axes[0],x,y)
sets,score=enriched(x,y,rng)
bars=axes[1].barh(names(6,"Set "),score,color=color(1))
axes[1].bar_label(bars,fmt="%.2f",padding=3)
axes[1].set(xlabel="−log10(enrichment p)",xlim=(0,score.max()*1.35+.04))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, enriched, names, panels, sample_effects, volcano
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2143)
fig,ax=panels()
x,y=sample_effects(rng,450)
volcano(ax,x,y)
sets,score=enriched(x,y,rng)
ax.set_ylim(top=1.85*y.max())
mini=ax.inset_axes([.16,.64,.68,.3])
mini.set_xticks(range(6),names(6,"S"))
mini.bar(range(6),score,color=[color(k) for k in range(6)])
mini.set_ylabel("−log10(p)",fontsize=8)
for k,s in enumerate(sets):
    j=max(s,key=lambda i:y[i])
    ax.scatter(x[j],y[j],s=80,facecolor="none",edgecolor=color(k))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2144)
fig,ax=panels()
val=rng.uniform(-1,1,(12,7))
size=rng.random(val.shape)
y,x=np.indices(val.shape)
a=ax.scatter(x,y+y//4,c=val,s=size*240,cmap="PuOr")
ax.set_yticks(np.arange(12)+np.arange(12)//4,names(12,"Feature "))
ax.set_xlim(-.65,6.65)
ax.set_yticks(np.arange(12)+np.arange(12)//4,[f"{chr(65+i//4)} · F{i%4+1}" for i in range(12)])
fig.colorbar(a,ax=ax,label="Mean")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import dots, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2145)
fig,axes=panels(1,3,width=10)
for k,ax in enumerate(axes):
    dots(ax,rng.uniform(-1,1,(7,4)),rng.uniform(.12,1,(7,4)))
    ax.set_ylabel(f"Stratum {k+1}",rotation=-90,labelpad=18,backgroundcolor="#d7e6f5")
    ax.yaxis.set_label_position("right")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import paired, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2146)
fig,ax=panels()
a,b=paired(rng,130)
ratio=np.exp2(b-a)
ax.scatter(b-a,ratio,c=abs(b-a),cmap="viridis",s=21)
ax.axhline(1,ls="--",color=".4")
ax.set(xlabel="log2 fold change",ylabel="Fold change")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import bivariate, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2147)
fig,ax=panels()
x,y=bivariate(rng,320,.58,1)
ids=2*(x>0)+(y>0)
for k in range(4):
    ax.scatter(x[ids==k],y[ids==k],s=13,label=f"Q{k+1} (n={sum(ids==k)})")
ax.axvline(0,c=".4")
ax.axhline(0,c=".4")
ax.set(xlabel="Transcription log2 ratio",ylabel="Translation log2 ratio")
ax.legend(fontsize=8)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, distance, ordination, pcoa, perm_test, ptext, scatter_groups
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2148)
data,g=clusters(rng)
d=distance(data)
xy=pcoa(d)
f,p=perm_test(d,g,rng,"permanova")
fig,ax=ordination(xy,g)
scatter_groups(ax,xy,g)
ax.set(xlabel="PCoA 1",ylabel="PCoA 2")
fig.suptitle(f"PERMANOVA · pseudo-F={f:.2f}, {ptext(p)}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, color, distance, nmds, ordination, perm_test, ptext
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2149)
data,g=clusters(rng,7)
d=distance(data)
xy=nmds(d)
r,p=perm_test(d,g,rng,"anosim")
fig,ax=ordination(xy,g)
ax.update_datalim(xy)
ax.autoscale_view()
for j,v in enumerate(xy):
    ax.text(*v,f"S{j+1}",ha="center",va="center",color=color(g[j]),fontsize=8,fontweight="bold")
ax.margins(.15)
ax.set(xlabel="NMDS 1",ylabel="NMDS 2")
fig.suptitle(f"ANOSIM · R={r:.2f}, {ptext(p)}")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, color, distance, ordination, pcoa
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2150)
data,g=clusters(rng,24)
b=np.arange(len(data))%2
data[:,1]+=b*2
xy=pcoa(distance(data))
fig,ax=ordination(xy,g,b)
for k in range(3):
    for j in (0,1):
        subset=(g==k)&(b==j)
        ax.scatter(*xy[subset].T,c=color(k),marker=["o","^"][j],s=18)
ax.set(xlabel="PCoA 1 · color by group",ylabel="PCoA 2 · shape by batch")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, color, distance, nmds, panels, scatter_groups
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2151)
from scipy.spatial import ConvexHull
data,g=clusters(rng,17)
counts=rng.poisson(np.exp(data*.45)*17)
xy=nmds(distance(counts/counts.sum(1,keepdims=True)))
fig,axes=panels(1,2,9,4,width_ratios=[1,2])
axes[0].violinplot([counts[g==i].sum(1) for i in range(3)],showmedians=True)
axes[0].set(ylabel="Total observations",xticks=[1,2,3])
scatter_groups(axes[1],xy,g)
for i in range(3):
    a=xy[g==i]
    axes[1].fill(*a[ConvexHull(a).vertices].T,color=color(i),alpha=.15)
axes[1].set(xlabel="NMDS 1",ylabel="NMDS 2")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, color, panels, scatter_groups, umap_small
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2152)
fig,ax=panels(height=6)
data,g=clusters(rng,32)
xy=umap_small(data)
xy=(xy-xy.mean(0))/np.linalg.norm(xy-xy.mean(0),axis=1).max()
scatter_groups(ax,xy,g)
for k,group in enumerate([g,(data[:,1]>0).astype(int),np.arange(len(g))%4]):
    ax.pie(np.bincount(group),radius=1.12+.13*k,colors=[color(j+k) for j in np.unique(group)],wedgeprops=dict(width=.105,edgecolor="white"))
ax.set(xlim=(-1.5,1.5),ylim=(-1.5,1.5),aspect="equal",title="UMAP · group, score sign, batch composition")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, color, panels, scatter_groups, umap_small
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2153)
fig,ax=panels(height=5)
data,g=clusters(rng,34,4)
xy=umap_small(data)
scatter_groups(ax,xy,g)
for k in range(4):
    pos=np.median(xy[g==k],axis=0)
    ax.annotate(f"Class {k+1}",pos,ha="center",bbox=dict(boxstyle="round,pad=.35",fc="white",ec=color(k)))
ax.set(xlabel="UMAP 1",ylabel="UMAP 2")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, umap_small
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2154)
fig,ax=panels(height=5)
t=np.linspace(0,1,135)
data=np.stack([t,np.sin(5*t),np.cos(5*t),t*t,np.sin(9*t)],1)+rng.normal(0,.045,(len(t),5))
xy=umap_small(data,12)
for j,idx in enumerate(np.array_split(np.arange(len(t)),4)):
    pts=ax.scatter(*xy[idx].T,c=t[idx],cmap="viridis",vmin=0,vmax=1,s=27,marker=["o","s","^","D"][j],label=f"S{j+1}")
ax.legend(ncol=4,loc="lower center",bbox_to_anchor=(.5,1))
fig.colorbar(pts,ax=ax,label="Continuous score")
ax.set(xlabel="UMAP 1",ylabel="UMAP 2")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels, sample_effects, volcano
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2155)
from mpl_toolkits.axes_grid1.inset_locator import mark_inset
fig,ax=panels(width=9)
x,y=sample_effects(rng,850)
volcano(ax,x,y)
mini=ax.inset_axes([.05,.54,.37,.39])
mini.scatter(x,y,c=y,cmap="plasma",s=12)
mini.set(xlim=(1.25,2.15),ylim=(1.4,3.8))
mark_inset(ax,mini,loc1=1,loc2=4,fc="none",ec=".45")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import clusters, panels, scatter_groups
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2156)
from sklearn.decomposition import PCA
from matplotlib.patches import Rectangle
fig,axes=panels(1,2,9,4)
data,g=clusters(rng,55)
model=PCA(n_components=2)
xy=model.fit_transform(data)
scatter_groups(axes[0],xy,g)
pos=xy[g==0]
lo,hi=np.quantile(pos,[.04,.96],axis=0)
axes[0].add_patch(Rectangle(lo,*(hi-lo),fc="none",ec=".2",ls="--"))
scatter_groups(axes[1],xy,g)
axes[1].set(xlim=(lo[0],hi[0]),ylim=(lo[1],hi[1]),title="Detail · G1")
axes[0].set(xlabel=f"PC1 ({model.explained_variance_ratio_[0]:.0%})",ylabel=f"PC2 ({model.explained_variance_ratio_[1]:.0%})")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2157)
from matplotlib.patches import Rectangle,ConnectionPatch
fig,axes=panels(1,2,9,4,width_ratios=[4,3])
x,y=rng.lognormal(0,1,(2,450))
for ax in axes:
    ax.scatter(x,y,s=10,c=x+y,cmap="plasma",alpha=.72)
axes[0].set(xlim=(0,None),ylim=(0,None),title="Overview")
axes[0].add_patch(Rectangle((0,0),1,1,fill=False,ec=color(1)))
axes[1].set(xlim=(0,1),ylim=(0,1),title="Lower-left detail")
for j in (0,1):
    fig.add_artist(ConnectionPatch(xyA=(1,j),xyB=(0,j),coordsA=axes[0].transData,coordsB=axes[1].transData,lw=.7,color=color(1)))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import heat_ring, panels, radial_tree
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2159)
fig,ax=panels(polar=True,height=6)
theta,clade=radial_tree(ax,rng,n=64)
for k,cmap in enumerate(["Blues","Oranges","Purples"]):
    annotation=rng.beta(1+2*(clade==k),2)
    heat_ring(ax,theta,annotation,1.02+.145*k,cmap=cmap)
ax.set_title("Genome annotations · prevalence / coverage / expression")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, heat_ring, panels, radial_tree
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2160)
fig,ax=panels(polar=True,height=6)
theta,clade=radial_tree(ax,rng,n=48,unrooted=True)
counts=rng.poisson(1+clade[:,None]*rng.uniform(.4,2,(1,5)))
heat_ring(ax,theta,(counts>0).mean(1),1.02,cmap="YlGnBu")
ax.bar(theta,.46*counts.sum(1)/counts.sum(1).max(),bottom=1.18,width=.105,color=color(1))
ax.set_title("Habitat detection · total abundance")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, heat_ring, panels, radial_tree
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2161)
fig,ax=panels(polar=True,height=6)
theta,clade=radial_tree(ax,rng,n=40)
for k in np.unique(clade):
    mask=clade==k
    a,b=theta[mask][[0,-1]]
    ax.bar((a+b)/2,1.05,width=b-a+.14,color=color(k),alpha=.13,zorder=-1)
abundance=rng.poisson(clade+1)
ax.scatter(theta,np.ones(len(theta)),s=12+abundance*13,c=[color(i) for i in clade],ec="white",zorder=5)
heat_ring(ax,theta,rng.uniform(size=len(theta)),1.14,.18,"coolwarm")
ax.set_title("Clades · tip abundance · continuous trait")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, heat_ring, panels, radial_tree
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2162)
fig,ax=panels(polar=True,height=6)
theta,clade=radial_tree(ax,rng)
for k,label in enumerate(["Bacillota","Actinomycetota","Bacteroidota","Pseudomonadota"]):
    center=theta[clade==k].mean()
    ax.bar(center,1.45,width=np.pi/2-.035,color=color(k),alpha=.13,zorder=-2)
    ax.text(center,1.63,label,ha="center",va="center",fontsize=8,color=color(k))
heat_ring(ax,theta,rng.random(len(theta)),1.04,.15,"Greens")
heat_ring(ax,theta,rng.random(len(theta)),1.22,.15,"Purples")
ax.set_ylim(0,2)
ax.set_title("Phyla with site A and B measurements")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels, ternary
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2163)
fig,ax=panels(height=5)
for i in range(3):
    a=rng.dirichlet(np.roll([7,2,2],i),42)
    xy=ternary(ax,a)
    ax.scatter(*xy.T,s=16,color=color(i),label=f"Time {i+1}")
vertices=np.array([[0,0],[1,0],[.5,np.sqrt(3)/2]])
for i in range(3):
    ax.plot(*vertices[[i,(i+1)%3]].T,lw=2,c=color(i))
ax.legend(loc="upper right")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels, ternary
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2164)
fig,axes=panels(1,2,width=10)
parts=rng.dirichlet([3,2,3],180)
xy=ternary(axes[0],parts)
axes[0].scatter(*xy.T,c=[color(k) for k in parts.argmax(1)],s=13)
axes[0].set_title("Dominant state")
p=axes[1].scatter(*ternary(axes[1],parts).T,c=parts.std(1),cmap="magma",s=18)
fig.colorbar(p,ax=axes[1],label="Dispersion")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels, ternary
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2165)
fig,ax=panels()
a=rng.dirichlet([2,1,5],200)
xy=ternary(ax,a)
ax.scatter(*xy.T,s=11,color=color(0),alpha=.26)
ax.scatter(*xy.mean(0),s=110,marker="*",color=color(1),label="Mean preference")
ax.legend(loc="upper left")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels, ternary
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2166)
fig,ax=panels(height=5)
counts=[rng.poisson(np.roll([26,13,5],k),size=(18,3)) for k in range(3)]
points=ternary(ax,np.vstack(counts))
for k,count in enumerate(counts):
    xy=points[k*18:k*18+18]
    ax.scatter(*xy.T,s=count.sum(1)*2.2,color=color(k),alpha=.6,ec="white",label=f"Treatment {k+1}")
ax.legend(fontsize=8,loc="upper left",bbox_to_anchor=(1,1))
ax.set_title("Bubble area proportional to sample total")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, grid, section
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2167)
fig,g=grid(1,2,width_ratios=[1,5])
v=np.sort(rng.integers(4,55,21))
side=section(fig,g[0])
ax=section(fig,g[1],sharey=side)
side.imshow(rng.integers(0,3,(len(v),3)),aspect="auto",origin="lower",cmap="Set2")
side.set_xticks(range(3),["Arm","Type","Age"],rotation=40)
ax.barh(range(len(v)),v,color=color(0),height=.62)
ax.scatter(v,np.arange(len(v)),marker=">",c=color(1))
ax.set_xlabel("Weeks on study")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2168)
fig,ax=panels(height=6)
for k in range(3):
    duration=np.sort(rng.uniform(5,38,7))
    ids=np.arange(7)+k*8
    ax.barh(ids,duration,color=color(k),label=f"Group {k+1}",alpha=.52)
    ax.scatter(duration*rng.uniform(.2,.8,7),ids,marker="D",s=21,c=".18")
ax.set(xlabel="Weeks · diamond marks response",ylabel="Participant")
ax.legend(loc="lower right")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2169)
import networkx as nx
fig,ax=panels(height=5.8)
population=np.arange(500)
hits=set(rng.choice(population,80,replace=False))
modules=[rng.choice(population,62,replace=False) for _ in range(3)]
terms=[set(rng.choice(modules[k//5],23,replace=False))|set(rng.choice(sorted(hits),k%5+1,replace=False)) for k in range(15)]
p=np.array([stats.hypergeom.sf(len(hits&t)-1,len(population),len(hits),len(t)) for t in terms])
net=nx.Graph()
net.add_nodes_from(range(len(terms)))
for i,j in zip(*np.triu_indices(len(terms),1)):
    jac=len(terms[i]&terms[j])/len(terms[i]|terms[j])
    if jac>.085:
        net.add_edge(i,j,weight=jac)
# Disconnected sets otherwise collapse into piles. Component spacing is schematic.
components = sorted(nx.connected_components(net), key=lambda part: min(part))
cols = int(np.ceil(np.sqrt(len(components))))
pos = {}
for idx, part in enumerate(components):
    center = (3*(idx%cols), -3*(idx//cols))
    pos.update(nx.circular_layout(sorted(part), center=center))
ax.set_aspect('equal')
nx.draw_networkx_edges(net,pos,ax=ax,width=[8*d["weight"] for *_,d in net.edges(data=True)],alpha=.33)
nodes=nx.draw_networkx_nodes(net,pos,ax=ax,node_size=[80+36*len(hits&t) for t in terms],node_color=-np.log10(p),cmap=plt.cm.YlOrRd,edgecolors=".45")
fig.colorbar(nodes,ax=ax,label="−log10(enrichment p)",shrink=.75)
for i, (x,y) in pos.items():
    center = np.mean([pos[j] for j in nx.node_connected_component(net,i)], axis=0)
    delta = np.array([x,y]) - center
    offset = delta / np.linalg.norm(delta) if np.linalg.norm(delta) > 0 else np.array([0, 1])
    ax.text(x+.36*offset[0], y+.36*offset[1], str(i+1), ha='center', va='center', fontsize=10)
ax.margins(.3)
ax.set_title("Set overlap · width = Jaccard similarity · size = hits")
ax.axis("off")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import chord_link, color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2170)
import networkx as nx
from matplotlib.patches import Wedge
fig,axes=panels(1,2,width=10,height=5)
ax,bx=axes
membership=rng.random((5,24))<.32
theta=np.linspace(0,2*np.pi,29,endpoint=False)
for k,t in enumerate(theta):
    c=color(k) if k<5 else ".65"
    ax.add_patch(Wedge((0,0),1.16,np.degrees(t)-5,np.degrees(t)+5,width=.16,fc=c))
for i,j in zip(*np.where(membership)):
    chord_link(ax,theta[i],theta[5+j],1.25,color(i),alpha=.53)
ax.set(aspect="equal",xlim=(-1.25,1.25),ylim=(-1.25,1.25),title="Term to gene membership")
net=nx.from_numpy_array((membership.astype(int)@membership.T)*(1-np.eye(5)))
nx.draw_circular(net,ax=bx,node_color=[color(i) for i in range(5)],node_size=500,edge_color=".7",width=[.65*d["weight"] for *_,d in net.edges(data=True)],with_labels=False)
bx.set_title("Term network · shared genes")
for panel in axes:
    panel.set_axis_off()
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2171)
import networkx as nx
fig,axes=panels(1,2,width=10,height=5)
latent=rng.normal(size=(64,3))
abundance=np.exp(latent[:,np.arange(30)%3]+rng.normal(0,.72,(64,30)))
rho=stats.spearmanr(abundance,axis=0).statistic
net=nx.from_numpy_array(((abs(rho)>.43)&(~np.eye(30,dtype=bool))).astype(int))
blocks=list(nx.community.greedy_modularity_communities(net))
z=np.zeros(len(net))
pi=np.zeros(len(net))
groups=np.zeros(len(net),int)
for j,block in enumerate(blocks):
    ids=sorted(block)
    deg=np.array([len(set(net[i])&block) for i in ids])
    z[ids]=(deg-deg.mean())/(deg.std() or 1.)
    groups[ids]=j
    for i in ids:
        if net.degree[i]:
            pi[i]=1-sum((len(set(net[i])&b)/net.degree[i])**2 for b in blocks)
colors=[color(j) for j in groups]
pos = {}
cols = int(np.ceil(np.sqrt(len(blocks))))
for j, block in enumerate(blocks):
    pos.update(nx.circular_layout(sorted(block), center=(2.5*(j%cols), -2.5*(j//cols))))
axes[0].set_aspect('equal')
nx.draw_networkx(net,pos=pos,ax=axes[0],node_color=colors,node_size=65,edge_color=".65",with_labels=False)
axes[0].set_title("Co-occurrence · |Spearman ρ| > 0.43")
# Collapsed points are pooled across modules. Preserve exact coordinates.
points, count = np.unique(np.column_stack((pi,z)), axis=0, return_counts=True)
axes[1].scatter(*points.T, color=color(0), s=28*count, alpha=.7, edgecolor=".25")
axes[1].set_title("Area = number of nodes")
axes[1].axhline(2.5,ls=":",c=".45")
axes[1].axvline(.62,ls=":",c=".45")
axes[1].set(xlim=(-.12,1.02),xlabel="Participation Pi",ylabel="Within-module degree Zi")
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels, ring
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2172)
fig,ax=panels(polar=True,height=5.6)
t=ring(ax,names(20,"S"))
for j,v in enumerate([rng.integers(0,3,20),rng.uniform(0,1,20),rng.integers(0,2,20)]):
    ax.bar(t,.27,bottom=.33+j*.32,width=.3,color=[plt.cm.viridis(x) if j==1 else color(int(x)+j) for x in v])
ax.set_yticks([])
ax.set_title("From center · cohort, score, response",pad=22)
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2173)
fig,ax=panels(polar=True,height=6)
t=np.linspace(0,2*np.pi,24,endpoint=False)
score=rng.uniform(-1,1,len(t))
zero=1.25
angles=np.linspace(0,np.pi*2,200)
ax.plot(angles,np.full(200,zero),c=".5",ls="--",lw=.85)
for k,indices in enumerate(np.array_split(np.arange(len(t)),3)):
    ends=zero+score[indices]
    ax.vlines(t[indices],zero,ends,color=color(k),lw=2)
    ax.scatter(t[indices],ends,s=40,c=color(k),label=f"Outcome {k+1}")
ax.set(ylim=(0,2.35),yticks=[.25,1.25,2.25],yticklabels=["−1","0","+1"])
ax.set_xticks(t,names(24,"F"),fontsize=8)
ax.legend(ncol=3,loc="upper center",bbox_to_anchor=(.5,-.065))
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
from scipy import stats
from _utils.plot_utils import setup_style, save_fig
setup_style()
from _utils.journal_tools import color, names, panels
# 演示数据，正式分析时替换为经核对的观测值。
rng = np.random.default_rng(2174)
fig,(ax,bx)=panels(1,2,width=9,height=5,sharey=True)
counts=rng.poisson([10,21,14],size=(7,3))
total=counts.sum(1)
y=np.arange(len(total))
start=np.zeros(len(total))
for k,col in enumerate(counts.T):
    ax.barh(y,col,left=start,color=color(k),label=f"Class {k+1}")
    start+=col
null=rng.multinomial(total.sum(),np.full(len(y),1/len(y)),size=1500)
expected=null.mean(0)
lo,hi=np.percentile(null,[2.5,97.5],axis=0)
bx.hlines(y,lo,hi,lw=7,color=".9",label="95% null interval")
bx.hlines(y,expected,total,color=".45",lw=2)
bx.scatter(expected,y,c=color(3),marker="D",label="Expected",zorder=3)
bx.scatter(total,y,c=color(1),label="Observed",zorder=3)
ax.set_yticks(y,names(7,"Taxon "))
ax.set_xlabel("Observed composition")
bx.set_xlabel("Observed vs null")
for panel in (ax,bx):
    panel.legend(ncol=2,loc="lower center",bbox_to_anchor=(.5,1),fontsize=8)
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
setup_style()
# 合成示例。三维数组按条件、类别对、距离分组，颜色表示信号，面积表示表达比例。
rng = np.random.default_rng(2175)
pairs = ['A / B', 'A / C', 'A / D', 'B / C', 'B / D', 'C / D']
distance = np.arange(10, 111, 20)
row, col = np.indices((len(pairs), len(distance)))
peaks = np.array([[0, 1, 1, 2, 4, 4], [1, 0, 3, 1, 3, 5]])
signal = np.exp(-0.3 * (col - peaks[:, :, None]) ** 2)
fraction = np.clip(0.55 * signal + rng.uniform(0.05, 0.46, signal.shape), 0, 1)
fig, axes = plt.subplots(1, 2, figsize=(8, 4.4), sharey=True)
set_paper_placement(fig, width_fraction=0.95)
fig._mh_manual_layout = True
fig.subplots_adjust(left=0.1, right=0.8, bottom=0.27, top=0.88, wspace=0.1)
for k, ax in enumerate(axes):
    dots = ax.scatter(col, row, c=signal[k], s=380 * fraction[k], vmin=0, vmax=1,
                      cmap='viridis', edgecolors='white', linewidths=0.4)
    ax.set_xticks(range(len(distance)), distance)
    ax.set_yticks(range(len(pairs)), pairs)
    ax.set(xlim=(-0.6, 5.6), ylim=(5.6, -0.6), xlabel='距离分组中心 (μm)')
    ax.set_title(['条件 A', '条件 B'][k] + ' · 示例')
    ax.set_axisbelow(True)
    ax.grid(True, alpha=0.22)
fig.colorbar(dots, cax=fig.add_axes([0.84, 0.28, 0.022, 0.6]), label='归一化信号')
from matplotlib.lines import Line2D
sizes = [Line2D([], [], ls='none', marker='o', markersize=np.sqrt(380*p), color='0.46',
                label=f'{p:.0%}') for p in (0.1, 0.5, 0.9)]
fig.legend(handles=sizes, title='表达比例', loc='lower center', ncol=3, frameon=False)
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
setup_style()
from pathlib import Path
import json
# 工作区自带经纬度边界。正式使用前核验边界版本、坐标系与制图要求。
source = Path('_utils/china_provinces.geojson')
if not source.is_file():
    raise FileNotFoundError('缺少省级边界，请将套件中的 china_provinces.geojson 放入 _utils。')
units = json.loads(source.read_text(encoding='utf-8'))['features']

def outlines(unit):
    geo = unit['geometry']
    polygons = [geo['coordinates']] if geo['type'] == 'Polygon' else geo['coordinates']
    for polygon in polygons:
        yield np.asarray(polygon[0], dtype=float)[:, :2]
# 站点位置为城市附近经纬度，数量和类别为演示值。
lon, lat, counts, kind = np.array([
    [87.6, 43.8, 18, 0], [91.1, 29.7, 34, 1], [101.8, 36.6, 44, 2],
    [104.1, 30.7, 75, 0], [102.7, 25.0, 22, 1], [113.3, 23.1, 80, 2],
    [121.5, 31.2, 95, 0], [114.3, 30.6, 55, 1], [108.9, 34.3, 36, 0],
    [116.4, 39.9, 84, 1], [126.6, 45.8, 42, 2], [111.7, 40.8, 21, 0],
    [123.4, 41.8, 60, 1], [110.3, 20.0, 40, 2], [118.1, 24.5, 25, 0]
]).T

from matplotlib.patches import Patch
fig, ax = plt.subplots(figsize=(7.4, 5.3))
set_paper_placement(fig, width_fraction=0.95)
# 分区按省级中心经度划分，仅演示着色方法。
zones = ['#F8E4CE', '#DAE8D8', '#D8E8F5']
for unit in units:
    center = unit['properties'].get('center')
    fill = zones[np.digitize(center[0], [100, 115])] if center else '#52687D'
    for ring in outlines(unit):
        ax.fill(*ring.T, facecolor=fill, edgecolor='#78899A', linewidth=0.35)
for i, marker in enumerate(['o', 's', '^']):
    subset = kind == i
    ax.scatter(lon[subset], lat[subset], s=counts[subset]*2.5, marker=marker,
               color=PALETTE[i], edgecolor='white', linewidth=0.65, zorder=3, label=f'类别 {i+1}')
from matplotlib.lines import Line2D
sizes = [Line2D([], [], ls='none', marker='o', markersize=np.sqrt(2.5*n), color='0.5',
                label=f'{n} 个样本') for n in (20, 80)]
handles = [Patch(facecolor=c, label=t) for c, t in zip(zones, ['< 100°E', '100–115°E', '≥ 115°E'])]
legend = ax.legend(handles=handles, title='分区示例', loc='upper left', bbox_to_anchor=(1, 1), frameon=False)
ax.add_artist(legend)
ax.legend(handles=ax.get_legend_handles_labels()[0] + sizes, title='采样站点', loc='lower left', bbox_to_anchor=(1, 0), frameon=False)
ax.set_aspect(1 / np.cos(np.deg2rad(32)))
ax.set(xlabel='经度 (°E)', ylabel='纬度 (°N)')
ax.grid(False)
save_fig(fig, 'figures/fig_journal_150.pdf')
```

---

## 151. 中国地图（二）（Graduated-symbol Map in Albers Projection）

- **配方编号**：`journal #151` | **图组**：`spatial_dot` | **表达目标**：`看地理`
- **适用场景**：城市或站点数值在全国的分布
- **数据要求**：城市经纬度和数值

```python
import numpy as np
import matplotlib.pyplot as plt
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
setup_style()
from pathlib import Path
import json
# 工作区自带经纬度边界。正式使用前核验边界版本、坐标系与制图要求。
source = Path('_utils/china_provinces.geojson')
if not source.is_file():
    raise FileNotFoundError('缺少省级边界，请将套件中的 china_provinces.geojson 放入 _utils。')
units = json.loads(source.read_text(encoding='utf-8'))['features']

def outlines(unit):
    geo = unit['geometry']
    polygons = [geo['coordinates']] if geo['type'] == 'Polygon' else geo['coordinates']
    for polygon in polygons:
        yield np.asarray(polygon[0], dtype=float)[:, :2]
# 站点位置为城市附近经纬度，数量和类别为演示值。
lon, lat, counts, kind = np.array([
    [87.6, 43.8, 18, 0], [91.1, 29.7, 34, 1], [101.8, 36.6, 44, 2],
    [104.1, 30.7, 75, 0], [102.7, 25.0, 22, 1], [113.3, 23.1, 80, 2],
    [121.5, 31.2, 95, 0], [114.3, 30.6, 55, 1], [108.9, 34.3, 36, 0],
    [116.4, 39.9, 84, 1], [126.6, 45.8, 42, 2], [111.7, 40.8, 21, 0],
    [123.4, 41.8, 60, 1], [110.3, 20.0, 40, 2], [118.1, 24.5, 25, 0]
]).T

def albers(lon, lat):
    # 球面 Albers 等积投影。标准纬线 25°N 和 47°N，原点 105°E、35°N。
    p, q, origin = np.deg2rad([25, 47, 35])
    n = (np.sin(p) + np.sin(q)) / 2
    c = np.cos(p)**2 + 2*n*np.sin(p)
    rho = lambda phi: 6371 * np.sqrt(c - 2*n*np.sin(phi)) / n
    theta = n * np.deg2rad(lon - 105)
    radius = rho(np.deg2rad(lat))
    return radius*np.sin(theta), rho(origin) - radius*np.cos(theta)

fig, ax = plt.subplots(figsize=(7.1, 5.7))
set_paper_placement(fig, width_fraction=0.9)
for unit in units:
    for ring in outlines(unit):
        ax.fill(*albers(*ring.T), facecolor='#ECF0F3', edgecolor='#75889C', linewidth=0.4)
for meridian in np.arange(75, 136, 15):
    ax.plot(*albers(meridian, np.linspace(4, 54, 80)), '--', color='0.75', lw=0.45)
for latitude in range(10, 51, 10):
    ax.plot(*albers(np.linspace(73, 135, 90), latitude), '--', color='0.75', lw=0.45)
points = ax.scatter(*albers(lon, lat), c=counts, s=counts*4.5, vmin=0, vmax=100, cmap='viridis',
                    edgecolor='white', linewidth=0.75, zorder=4)
fig.colorbar(points, ax=ax, shrink=0.7, pad=0.01, label='站点指标（示例）')
ax.set_aspect('equal')
ax.set(xlabel='投影东向距离 (km)', ylabel='投影北向距离 (km)')
ax.grid(False)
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
setup_style()
from pathlib import Path
import json
# 工作区自带经纬度边界。正式使用前核验边界版本、坐标系与制图要求。
source = Path('_utils/china_provinces.geojson')
if not source.is_file():
    raise FileNotFoundError('缺少省级边界，请将套件中的 china_provinces.geojson 放入 _utils。')
units = json.loads(source.read_text(encoding='utf-8'))['features']

def outlines(unit):
    geo = unit['geometry']
    polygons = [geo['coordinates']] if geo['type'] == 'Polygon' else geo['coordinates']
    for polygon in polygons:
        yield np.asarray(polygon[0], dtype=float)[:, :2]
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from matplotlib.colors import Normalize
fig = plt.figure(figsize=(6.2, 6.3))
set_paper_placement(fig, width_fraction=0.84)
fig._mh_manual_layout = True
ax = fig.add_axes([0.01, 0.03, 0.84, 0.94], projection='3d', computed_zorder=False)
ax.view_init(elev=36, azim=-80)
ax.set_proj_type('ortho')
ax.set_box_aspect((57, 50, 44), zoom=1.13)
ax.set(xlim=(73, 135), ylim=(3, 54), zlim=(0, 1))
ax.set_axis_off()
cmap, norm = plt.get_cmap('viridis'), Normalize(0, 1)

# 每个省级单元各有 8 对演示观测。真实数据应按 adcode 关联，缺失单元保留灰色。
rng = np.random.default_rng(2178)
means = {}
for unit in units:
    props = unit['properties']
    if props.get('name'):
        samples = rng.beta(rng.uniform(0.5, 5), 2, size=8)
        response = np.clip(0.65*samples + rng.normal(0.12, 0.2, 8), 0, 1)
        means[props['adcode']] = (samples.mean(), response.mean())
for layer in (0, 1):
    polygons, faces = [], []
    for unit in units:
        values = means.get(unit['properties']['adcode'])
        for ring in outlines(unit):
            polygons.append(np.column_stack((ring, np.full(len(ring), layer))))
            faces.append(cmap(norm(values[layer])) if values is not None else '0.65')
    ax.add_collection3d(Poly3DCollection(polygons, facecolors=faces, edgecolors='white',
                                        linewidths=0.22, zorder=layer+1))
ax.text2D(0.02, 0.86, '响应量', transform=ax.transAxes)
ax.text2D(0.02, 0.43, '驱动量', transform=ax.transAxes)
fig.colorbar(plt.cm.ScalarMappable(norm, cmap), cax=fig.add_axes([0.84, 0.22, 0.03, 0.56]),
             label='归一化指标（示例）')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
setup_style()
from pathlib import Path
import json
# 工作区自带经纬度边界。正式使用前核验边界版本、坐标系与制图要求。
source = Path('_utils/china_provinces.geojson')
if not source.is_file():
    raise FileNotFoundError('缺少省级边界，请将套件中的 china_provinces.geojson 放入 _utils。')
units = json.loads(source.read_text(encoding='utf-8'))['features']

def outlines(unit):
    geo = unit['geometry']
    polygons = [geo['coordinates']] if geo['type'] == 'Polygon' else geo['coordinates']
    for polygon in polygons:
        yield np.asarray(polygon[0], dtype=float)[:, :2]
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from matplotlib.colors import Normalize
fig = plt.figure(figsize=(6.2, 6.3))
set_paper_placement(fig, width_fraction=0.84)
fig._mh_manual_layout = True
ax = fig.add_axes([0.01, 0.03, 0.84, 0.94], projection='3d', computed_zorder=False)
ax.view_init(elev=36, azim=-80)
ax.set_proj_type('ortho')
ax.set_box_aspect((57, 50, 44), zoom=1.13)
ax.set(xlim=(73, 135), ylim=(3, 54), zlim=(0, 1))
ax.set_axis_off()
cmap, norm = plt.get_cmap('viridis'), Normalize(0, 1)

from matplotlib.path import Path as PolygonPath
# 格点为 1° 单元中心，按边界多边形筛选中心，不用格点面积代替行政单元面积。
x, y = np.meshgrid(np.arange(73.5, 135), np.arange(3.5, 54))
xy = np.column_stack([x.ravel(), y.ravel()])
mask = np.zeros(len(xy), dtype=bool)
rings = [ring for unit in units for ring in outlines(unit)]
for ring in rings:
    mask |= PolygonPath(ring).contains_points(xy)
centers = xy[mask]
x, y = centers.T
driver = np.exp(-((x-102)**2 + (y-36)**2)/170)
response = np.clip(0.5*driver + 0.55*np.exp(-((x-117)**2 + (y-29)**2)/92), 0, 1)
offset = np.array([[-0.5,-0.5], [0.5,-0.5], [0.5,0.5], [-0.5,0.5]])
for layer, field in enumerate([driver, response]):
    cells = np.empty((len(centers), 4, 3))
    cells[:, :, :2] = centers[:, None, :] + offset
    cells[:, :, 2] = layer
    ax.add_collection3d(Poly3DCollection(cells, facecolors=cmap(norm(field)), edgecolors='white',
                                        linewidths=0.07, zorder=2*layer+1))
    from mpl_toolkits.mplot3d.art3d import Line3DCollection
    edges = [np.column_stack((ring, np.full(len(ring), layer))) for ring in rings]
    ax.add_collection3d(Line3DCollection(edges, colors='#64758A', linewidths=0.18, zorder=2*layer+2), autolim=False)
ax.text2D(0.02, 0.86, '响应量', transform=ax.transAxes)
ax.text2D(0.02, 0.43, '驱动量', transform=ax.transAxes)
fig.colorbar(plt.cm.ScalarMappable(norm, cmap), cax=fig.add_axes([0.84, 0.22, 0.03, 0.56]),
             label='归一化指标（示例）')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
setup_style()
from pathlib import Path
import json
from matplotlib.patches import Wedge, Patch
# 支持自备 WGS84 GeoJSON。跨日期变更线的面请先拆分。未给边界时明确保留经纬网。
countries = Path('data/world_countries.geojson')
land = Path('data/world_land.geojson')
source = countries if countries.is_file() else land
features = json.loads(source.read_text(encoding='utf-8'))['features'] if source.is_file() else []
fig, ax = plt.subplots(figsize=(8.5, 5))
set_paper_placement(fig, width_fraction=0.97)
fig._mh_manual_layout = True
fig.subplots_adjust(left=0.08, right=0.97, bottom=0.16, top=0.9)
ax.set(xlim=(-180, 180), ylim=(-90, 90), xticks=np.arange(-180,181,60), yticks=np.arange(-60,61,30))
ax.set_aspect('equal')
ax.set_axisbelow(True)
ax.grid(True, color='#8EABBD', alpha=0.4, lw=0.5)

def base_map(ocean, color_for):
    ax.set_facecolor(ocean)
    for feature in features:
        geo = feature.get('geometry') or {}
        if geo.get('type') not in ('Polygon', 'MultiPolygon'):
            continue
        groups = [geo['coordinates']] if geo['type'] == 'Polygon' else geo['coordinates']
        for polygon in groups:
            for k, ring in enumerate(polygon):
                ax.fill(*np.asarray(ring)[:, :2].T, facecolor=color_for(feature) if k == 0 else ocean,
                        edgecolor='#778C9E', lw=0.22, zorder=1)

def pie(lon, lat, counts, radius):
    if sum(counts) <= 0:
        return
    bounds = np.r_[0, np.cumsum(counts)] * (360 / sum(counts)) + 90
    for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
        ax.add_patch(Wedge((lon, lat), radius, a, b, facecolor=PALETTE[i],
                           edgecolor='white', linewidth=0.55, zorder=4))

keys = [Patch(facecolor=PALETTE[i], label=f'类别 {i+1}') for i in range(3)]
fig.legend(handles=keys, loc='upper center', frameon=False, ncol=3)

base_map('#E1E5E9', lambda feature: '#F8F5E9')
# 示例站点经纬度和三类计数。扇区角度代表构成，饼面积与总量成正比。
stations = [
    (-123, 49, [12, 20, 34]), (-99, 19, [32, 4, 21]), (-47, -23, [44, 36, 41]),
    (-70, -33, [16, 11, 7]), (2, 49, [22, 22, 18]), (37, -1, [32, 44, 14]),
    (18, -34, [10, 34, 6]), (77, 29, [45, 20, 15]), (116, 40, [32, 12, 60]),
    (104, 1, [23, 16, 4]), (139, 36, [18, 8, 14]), (151, -34, [30, 9, 37]),
]
for lon, lat, counts in stations:
    pie(lon, lat, counts, np.sqrt(sum(counts)))
note = '示例站点 · 饼面积对应样本总量，扇区对应类别占比'
if not features:
    note += ' · 经纬网示意，未提供陆地边界'
fig.text(0.52, 0.04, note, ha='center')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
setup_style()
from pathlib import Path
import json
from matplotlib.patches import Wedge, Patch
# 支持自备 WGS84 GeoJSON。跨日期变更线的面请先拆分。未给边界时明确保留经纬网。
countries = Path('data/world_countries.geojson')
land = Path('data/world_land.geojson')
source = countries if countries.is_file() else land
features = json.loads(source.read_text(encoding='utf-8'))['features'] if source.is_file() else []
fig, ax = plt.subplots(figsize=(8.5, 5))
set_paper_placement(fig, width_fraction=0.97)
fig._mh_manual_layout = True
fig.subplots_adjust(left=0.08, right=0.97, bottom=0.16, top=0.9)
ax.set(xlim=(-180, 180), ylim=(-90, 90), xticks=np.arange(-180,181,60), yticks=np.arange(-60,61,30))
ax.set_aspect('equal')
ax.set_axisbelow(True)
ax.grid(True, color='#8EABBD', alpha=0.4, lw=0.5)

def base_map(ocean, color_for):
    ax.set_facecolor(ocean)
    for feature in features:
        geo = feature.get('geometry') or {}
        if geo.get('type') not in ('Polygon', 'MultiPolygon'):
            continue
        groups = [geo['coordinates']] if geo['type'] == 'Polygon' else geo['coordinates']
        for polygon in groups:
            for k, ring in enumerate(polygon):
                ax.fill(*np.asarray(ring)[:, :2].T, facecolor=color_for(feature) if k == 0 else ocean,
                        edgecolor='#778C9E', lw=0.22, zorder=1)

def pie(lon, lat, counts, radius):
    if sum(counts) <= 0:
        return
    bounds = np.r_[0, np.cumsum(counts)] * (360 / sum(counts)) + 90
    for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
        ax.add_patch(Wedge((lon, lat), radius, a, b, facecolor=PALETTE[i],
                           edgecolor='white', linewidth=0.55, zorder=4))

keys = [Patch(facecolor=PALETTE[i], label=f'类别 {i+1}') for i in range(3)]
fig.legend(handles=keys, loc='upper center', frameon=False, ncol=3)

base_map('#BBDDF2', lambda feature: 'white')
# 示例海岛和沿海站点。固定饼半径便于比较比例，旁注表示样本总量。
stations = [
    (-158, 21, [23, 10, 21]), (-90, 0, [10, 12, 6]), (-22, 64, [22, 5, 11]),
    (-16, 28, [24, 5, 7]), (57, -20, [16, 17, 8]), (80, 7, [10, 18, 23]),
    (121, 14, [26, 9, 15]), (142, 43, [4, 18, 9]), (167, -22, [17, 17, 14]),
    (147, -43, [7, 14, 12]), (-65, 18, [12, 21, 8]),
]
for lon, lat, counts in stations:
    pie(lon, lat, counts, 7.7)
    ax.text(lon, lat+10, str(sum(counts)), ha='center', va='bottom', zorder=5)
note = '海岛与沿海示例 · 等大饼比较构成，数字标注样本量'
if not features:
    note += ' · 经纬网示意，未提供陆地边界'
fig.text(0.52, 0.04, note, ha='center')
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
from _utils.plot_utils import setup_style, save_fig, PALETTE, set_paper_placement
setup_style()
from pathlib import Path
import json
from matplotlib.patches import Wedge, Patch
# 支持自备 WGS84 GeoJSON。跨日期变更线的面请先拆分。未给边界时明确保留经纬网。
countries = Path('data/world_countries.geojson')
land = Path('data/world_land.geojson')
source = countries if countries.is_file() else land
features = json.loads(source.read_text(encoding='utf-8'))['features'] if source.is_file() else []
fig, ax = plt.subplots(figsize=(8.5, 5))
set_paper_placement(fig, width_fraction=0.97)
fig._mh_manual_layout = True
fig.subplots_adjust(left=0.08, right=0.97, bottom=0.16, top=0.9)
ax.set(xlim=(-180, 180), ylim=(-90, 90), xticks=np.arange(-180,181,60), yticks=np.arange(-60,61,30))
ax.set_aspect('equal')
ax.set_axisbelow(True)
ax.grid(True, color='#8EABBD', alpha=0.4, lw=0.5)

def base_map(ocean, color_for):
    ax.set_facecolor(ocean)
    for feature in features:
        geo = feature.get('geometry') or {}
        if geo.get('type') not in ('Polygon', 'MultiPolygon'):
            continue
        groups = [geo['coordinates']] if geo['type'] == 'Polygon' else geo['coordinates']
        for polygon in groups:
            for k, ring in enumerate(polygon):
                ax.fill(*np.asarray(ring)[:, :2].T, facecolor=color_for(feature) if k == 0 else ocean,
                        edgecolor='#778C9E', lw=0.22, zorder=1)

def pie(lon, lat, counts, radius):
    if sum(counts) <= 0:
        return
    bounds = np.r_[0, np.cumsum(counts)] * (360 / sum(counts)) + 90
    for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
        ax.add_patch(Wedge((lon, lat), radius, a, b, facecolor=PALETTE[i],
                           edgecolor='white', linewidth=0.55, zorder=4))

keys = [Patch(facecolor=PALETTE[i], label=f'类别 {i+1}') for i in range(3)]
fig.legend(handles=keys, loc='upper center', frameon=False, ncol=3)

# ISO_A3 对应示意锚点和各类样本数，实际分析须以同一统计口径按国家求和。
samples = {
    'CAN': (-104, 58, [34, 25, 13]), 'USA': (-99, 37, [44, 32, 49]),
    'BRA': (-52, -11, [23, 30, 7]), 'ARG': (-65, -36, [10, 9, 20]),
    'ESP': (-4, 40, [21, 18, 4]), 'ZAF': (25, -29, [8, 12, 6]),
    'KEN': (38, 0, [16, 40, 29]), 'IND': (79, 22, [40, 14, 47]),
    'CHN': (104, 36, [45, 36, 66]), 'AUS': (134, -25, [25, 44, 18]),
}
totals = {key: sum(item[2]) for key, item in samples.items()}
scale = plt.cm.ScalarMappable(norm=plt.Normalize(0, max(totals.values())), cmap='Blues')
def code(feature):
    props = feature.get('properties') or {}
    return props.get('ISO_A3') or props.get('iso_a3') or props.get('ADM0_A3')
def shade(feature):
    value = totals.get(code(feature))
    return scale.to_rgba(value) if value is not None else '#D6DADD'

base_map('#F1F4F7', shade)
matched = {code(f) for f in features} & totals.keys()
for key, (lon, lat, counts) in samples.items():
    if key not in matched:
        ax.scatter(lon, lat, marker='s', s=395, color=scale.to_rgba(totals[key]), zorder=2)
    pie(lon, lat, counts, 5.7)
fig.subplots_adjust(right=0.87)
fig.colorbar(scale, cax=fig.add_axes([0.9, 0.26, 0.019, 0.54]), label='样本总量')
note = '示例 · 底色表示样本总量，饼图表示类别构成'
if matched != totals.keys():
    note += ' · 缺少匹配的 ISO_A3 国界时用方块标记'
fig.text(0.5, 0.04, note, ha='center')
save_fig(fig, 'figures/fig_journal_156.pdf')
```

---
