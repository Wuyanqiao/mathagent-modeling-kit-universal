# Nature Figure: Publication-Quality Figures for Nature/High-Impact Journals

先读[科研制图实操](../../references/figure-studio.md)和[选图与分析价值核验](../../references/figure-selection.md)。用 menu 和 sample 先看合成样图，按用户指定的版式、色板、目标和逐图总数执行。真实结果表就绪后 consult，比较反例、适用性和替代方案。优先使用可直接回答问题的分析设计，或以机制和数据约束为依据原创建图。按[原创图实绘](../../references/original-figures.md)核对 support_checks 和 inventions。独立绘图加 standalone，原创建图调用 author.draw，内置图用 render。仅已有项目的外部成图使用 proof。完成校样后，逐幅打开彩色和灰阶实图，修正后 accept，再用 figure review 登记。论文编译后用 page 核查落版。下文 gen_fig、配方脚本、预热和脚本检查仅适用于选用相应旧绘图脚本的情形。

> 逐图计划优先。先核对 `.mh/figure_plan.json` 的 `figures`，按目标使用已确认的类型和总数。没有点名的目标只出一版。下文 `figure_variants` 与 `variant_targets` 只适用于没有逐图计划的旧项目。
> **Startup Confirmation Gate & Cross-Agent Compatibility Note (MathAgent Modeling Kit)**:
> - **Resumed initialized project**: First check `.mh/writing_spec.json`. If it exists with `intake.confirmed == true`, strictly follow the saved plan (`preset`, `figure_style`, `figure_palette`, `figure_language`, `figure_layout`, `figure_format`, `figure_types`, `figure_variants`, `variant_targets`, `vision_qc_mode`, `fast_mode`, etc.) without re-asking from scratch.
> **开工前展示图库选择**。全新任务按总控的数据图和图示确认步骤执行。用 `mma figure catalog` 展开所有适用目录，主动在对话展示 `browse_figure_gallery(section="styles", include_images=true)` 和 `browse_figure_gallery(section="palettes", include_images=true, limit=54)` 的离线编号样图。版式每排两项，色卡每排三套，从 01 逐行自左向右。按名称、编号或行列把选择映射为条目 ID 并回显。其余目录可用 `query` 检索、`next_offset` 翻页。开工前不联网、不生成赛题结果图。续跑按已确认配置执行。
> - **Deterministic single figure vs on-demand multi-type variants**: When there is no per-figure plan and `figure_variants == 1`, produce **1** publication-ready figure per planned target directly to `figures/<figure_name>.*` respecting confirmed `figure_types` (no arbitrary extra/bonus pool). ONLY when `figure_variants >= 2` and `<figure_name>` is explicitly listed in `variant_targets`, render `figure_variants` genuinely distinct chart types from identical data under `figures/_variants/<figure_name>/1.*`, `2.*`, … with distinct labels in `meta.json`, show those local files directly in chat, and promote only the user's chosen index via `mma figure pick-variant <figure_name> <index> --workspace .` (MCP `select_figure_variant`).
> - **Execution baseline**: Always run Python scripts via `mma python <script.py>` (check the local runtime and dependencies with `mma doctor`); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated); ignore legacy desktop-backend/Modex wording (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or `mathagent-modeling` MCP tools.

Generate Nature-style figures from: **$ARGUMENTS**

**版式与配色**。在 `figure_style=nature` 时使用本技能。用户选定了标准学术版式时用 `paper-figure`，不要擅自改为 Nature。先核对 `plan_figure_pack(workspace=...)` 里的已选图型组和配方。Nature 的 `figure_style_family` 为 `auto`，`figure_style_custom` 仅可覆盖网格 `grid` 和线宽 `lw`。通过 `set_paper_placement` 落实 `journal_profile`。所有 54 套色板和自定义 HEX 色值均可选。遵守 `figure_palette` 和 `figure_colors`，勿用范例颜色或流程图的 `MH_DIAGRAM_STYLE` 覆盖。

## Constants

- **FIG_DIR = `figures/`**
- **PRIMARY_FORMAT = `pdf`** (LaTeX embedding, vector)
- **DPI = 300**
- **CUSTOM_REQUIREMENTS** — User-specified requirements, highest priority.

## 📊 Recipe Library Reference (for layout inspiration only — colors stay Nature)

If `PAPER_PLAN.md`'s FIGURE_MANIFEST contains recipe annotations like `fig_q1 // empirical#8`,
you **may** read the corresponding recipe's *layout / annotation style* as a starting point.
However, **colors, fonts, font sizes, line widths, and figure dimensions must strictly follow
the shared style contract** below — do **not** copy recipe colors/styles. Explicit user palette choices override Nature's default hues; Nature controls layout, not permission to replace black-and-white with color.

```bash
# Read a recipe for layout reference (NOT for colors)
python _utils/get_recipe.py empirical 8 2>/dev/null \
  || cat skills/shared-scripts/figure_recipes_empirical.md
```

**Recipe libraries available** (browse for layout inspiration only):
- `basic` / `advanced` / `empirical` / `academic` — generally suitable for Nature-style charts
- `competition` — use when the task needs Pareto fronts, convergence, sensitivity or scheduling. Style must not remove required scientific evidence.

**Override checklist when using a recipe as starting point:**
- Use `PALETTE` / `nature_palette()` after setup; preserve an explicit project palette
- 字号／线宽**不要自己设**，交给 `setup_style(palette='nature')` 按 `figsize` 反解
  （本项目最终印刷下限 8 pt，默认目标 8.25 pt）。按最终 PDF/Word 栏宽规划，不限定所有图同一画布。
- Remove decorative effects that do not encode data. Use valid heatmaps, violin/raincloud plots or other types when the actual analysis requires them; Nature style does not ban a scientific chart type.
- Remove `plt.title()` (Nature figures use external captions)

---

## ⛔⛔⛔ Figure Completeness (HIGHEST PRIORITY — prevents "broken / partial" figures)

Nature style is minimal, but **minimal ≠ broken**. Users reported figures that came out as **floating colored blocks with no axes, no ticks, no curves** (e.g. a lone green shaded area, or scattered rectangles). Every figure MUST stay fully readable. Hard rules:

1. **Numeric axes retain a readable scale.** Categorical axes use category labels; geometric/image plates use a scale bar or coordinates as appropriate. Sparse ticks are fine.
2. Identify each data axis and its unit where applicable. Shared axes may share labels; a legend-only cell does not need meaningless axis labels.
3. If categorical tick labels are omitted, identify every series with a clear legend or direct labels. Do not duplicate a complete legend by forcing text onto every bar.
4. **Every `fill_between` / confidence band MUST be drawn together with its main line** (`ax.plot(...)`). A standalone shaded area with no curve and no axis is meaningless — this is exactly the "green blob" users complained about.
5. **`ax.set_frame_on(False)` is allowed ONLY for heatmaps / image plates**, never for line / bar / scatter plots — those keep left + bottom spines.
6. Multi-panel data axes need identifiable scales and meanings; shared labels are valid. Dedicated legend/colorbar cells and schematics are not data axes.

⛔ **竞赛 / 中文论文场景**：评委需要完整可读的图（坐标轴 + 刻度 + 单位 + 图例或直接标注齐全）。Nature 的"省略图例 / 隐藏刻度 / 直接标注"只在仍能保证可读时才用，**绝不能产出只剩色块的残图**。每画完一张图，肉眼自检：去掉 caption 后，单看这张图能不能读懂坐标含义？不能就是残图，必须补全。

⛔⛔ **防标注遮挡（硬性，多点/轨迹/3D 图必守——"一堆文字糊成一团"是最常见的丑）：** 只要一张图上有 ≥2 个文字标注（点名/事件名/坐标注记等），就必须保证**标注之间、标注与数据点之间不重叠**：
- **2D 图**：`smart_labels` / 预装的 `adjustText` 或手动 `xytext` 偏移 + `arrowprops` 引线仅提供候选位置。坐标范围、布局和最终字号确定后，检查文字、数据、误差棒、相邻 panel 与边界；调用成功不是无重叠证明。缺少可选库时手动安排少量标签，不在绘图中联网安装。
- **3D 图（`adjustText` 对 3D 无效，必须手动）**：多个点挤在视觉中心时（正是本反馈的翻车——"M1初始/FY1初始/遮蔽/爆炸"糊成一团），**不要在每个点旁硬塞长文字**。改用以下任一：① 点旁只放**短代号**（`M1`/`F1`/`E`），代号与全称的对照放进**图例**；② 给标注加**明显 `xytext` 偏移 + 引线**，各标注朝不同方向拉开；③ 点极密时干脆**只标图例、点上不标字**。关键是"**看得清每个字属于哪个点、字不互相压**"。
- **出图后自检**：放大看标注区——有没有两段文字叠在一起、字压在数据点上看不清？有就按上面改，别交付"糊成一团"的图。这条对 nature 风格和竞赛风格**一律适用**。

⛔⛔ **治遮挡的根本手段是"图里字少"，不是"把字排开"。** 上面那些排布技巧治的是
"已经有很多字之后怎么摆"，但**说明性文字本来就不该进图** —— 每砍掉一段说明，就少
一个撞的对象。所以出图前先问："这段话是给东西起名，还是在讲道理？"讲道理的一律
移进 caption 与正文。具体两档规则见 **Step 3.45**，机器闸见 **Step 3.4**。

**Quality floor**：矢量 PDF（栅格图层 ≥300 DPI）、无 `plt.title` 整图标题、落地字号 ≥8pt（默认目标 8.25pt）、
灰度可辨、**`figure_check.sh` 退出码 0**（只算 CRITICAL；INFO/WARNING 不阻塞）。

### 最终版面优先（数据图必须）

- 新建 figure 后调用 `set_paper_placement`，按最终栏宽反算字号；不靠超大画布整体缩小。
- 单图用 `auto_legend` 保留安全原位置，先尝试图内净空，放不下才测量顶部/右侧区域；多面板共同系列用 `consolidate_shared_legends` 生成紧凑公共区域。不固定顶部栏高度、不为短图例横向撑满，也不按随机种子选择位置。不可通过缩字、删数据或取消误差带来腾位置。
- 图例不仅不得压数据，也不得压 panel 编号、直接标签或统计框；`loc='best'` 不是通过证明。
- 重复/随机实验用 `uncertainty_band` 表示波动，图中不逐点标数。
- 带单元格数字的热力图使用 `draw_vector_heatmap`，由真实背景对比选取黑/白字；密集矩阵不标每格数值。
- 连续轴用 `dynamic_limits`，框线与网格用 `declutter_axes`。只保留必要的读数参照，不把“极简”做成缺失量纲或刻度。
- 同一 panel 的 inset、统计框、图例最多一个留在绘图区；需要两个及以上时用 GridSpec 建专用区域。
- 对数轴跨多个 decade 时次刻度只保留 2、5 两档；白色文字底板只改善对比度，不得遮住曲线。

## Mandatory style and layout contract

Call `setup_style(palette='nature')` before creating figures; call `set_paper_placement` immediately after creation (supports SCI publisher column widths from `publisher_profiles.json` via `journal_profile='nature_single'|'nature_1.5'|'nature_full'|'science_single'|'science_full'|'cell_single'|'cell_full'`, e.g. Nature single = 89mm, full = 183mm). This project's final-print minimum is **8 pt**, default target **8.25 pt**. These are Chinese-paper product defaults, not a claim that all Nature journals require this exact size.

### 学术统计诚实性红线 & 高阶精修饰件（统计诚实性规范 + CNS 审计 + 证据链三件套）
1. **柱状图/面积图必须含 0 基线**：禁止截断 y 轴放大微小差异；若确需展示窄区间，改用点图+CI/哑铃图/斜率图，或显式断轴并在脚本标注 `# allow_nonzero_bar_baseline`（受 `honesty_code_check.py` 静态扫描监督）。
2. **缺失值（`NaN`）严禁静默插值连线或填 `0`**：须显式留空隙或用独立虚线标明插补来源。
3. **误差棒/置信带必须交代口径与样本量**：标注 `SD` / `SE` / `95% CI` / `IQR` 及重复次数 `n`。
4. **气泡/散点按面积缩放**（`s ∝ value` 而非半径），**严禁装饰性伪 3D 饼图/柱图**。
5. **对数坐标轴显式标注底数**（如 `log10` / `symlog` `linthresh`）并说明非正值处理策略。
6. **色彩无障碍与黑白打印区分度**：当用户选择 CNS 色板时可使用 `use_cns_palette('cns:<discipline>')` / `mma cns palettes` 获取离线 WCAG + CIE $\Delta L^*$ 审计色卡，并用 `palette_audit.py` / `audit_active_palette()` 自检，多曲线务必搭配不同线型/点型做冗余编码。
7. 规划时先用 `plan_figure_pack`（`mma figure recommend`）核对表达目的。仅已确认三角色方案时检查 [RESULT]、[COMPARE]、[VALIDATE]，按版心和可读性决定分面。需要展示局部差异时用 `plot_utils.add_zoom_inset` 并标出放大区域和新刻度。可按需要使用 `direct_line_labels`、`outlined_text`、`contour_dropshadow` 或 `dedicated_legend_axis`，确认不遮挡数据。

Plan the actual insertion width, not a fixed 5.5-inch minimum or an oversized source canvas. Reserve separate GridSpec rows/columns for shared legends, colorbars and dense numeric labels. Increase height or split related panels when necessary; never shrink essential labels below the final-print minimum. Keep only short names and necessary values inside plots; explanations belong in the caption/body according to the project format.

Use the shared font tiers. Small local overrides are allowed only if final print size remains valid. Keep Chinese fallback fonts; do not overwrite them with an Arial-only list.

### 推荐：把样板抽进 `figures/_figcommon.py`（一次写好，21 个脚本共用）

图多了以后每个 `gen_fig_*.py` 顶部都要 `sys.path` + `setup_style` + 配色字典 +
存图收尾，抄 20 遍必然抄歪（漏一处 `setup_style` 就是一张默认蓝的图）。
**建议在 `figures/` 下建一个公用模块**，各脚本 `from _figcommon import *`：

```python
# figures/_figcommon.py — Nature 风格公用设施
import os, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import matplotlib
matplotlib.use('Agg')
from _utils.plot_utils import setup_style, save_fig, nature_palette, nature_markers
setup_style(palette='nature')          # ← 全局只调一次（含版式随机）
import matplotlib.pyplot as plt
import numpy as np

FIG_DIR = os.path.join(ROOT, 'figures')
OUT_DIR = os.path.join(ROOT, 'output')
# ⛔ 取色调函数，不要抄 hex 字面量 —— 抄了就绕过去指纹微调（见 Nature Color Palette 一节）
C = nature_palette()        # 15 键语义字典（blue_main / red_strong / green_3 / …）
M = nature_markers()        # marker 顺序（按工作区轮转）

def load(name):
    """读工作区 JSON（figures/ 或 output/）。⛔ 找不到就 raise，不许兜底成空值 ——
    数据缺失必须当场崩，静默返回 {} 会让图上印出 0 而没人发现。"""
    for d in (FIG_DIR, OUT_DIR):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return json.load(open(p, encoding='utf-8'))
    raise FileNotFoundError(name)

def finish(fig, path):
    """统一收尾：存 PDF（save_fig 自动 close）。"""
    save_fig(fig, path)
```

⛔ **只放在 `figures/` 目录下、只放"样板"**（样式初始化、配色、读数据、存图）。
`figure_check.sh` 会展开**同目录**的本地 import 来做存在性检查，所以
`setup_style` / `save_fig` 写在这里**不会**被误判成"缺失"。放到别处（如 `_utils/`）
则不在展开范围内，闸会报 CRITICAL。

⛔⛔ **文件名不能以 `gen_fig` 开头** —— 必须叫 `_figcommon.py`（或任何不以 `gen_fig`
起头的名字）。原因：闸和"出图数量对账"都用 `figures/gen_fig*.py` 这个 glob 找出图
脚本，若样板模块叫 `gen_fig_common.py`，它会被当成一张图的脚本：脚本数比 PDF 数多
一个，"所有脚本都产出了 PDF"这条检查**恒定失败**且无法修复。前导下划线还有个额外
好处 —— 一眼看出它是内部模块不是出图脚本。

⛔ **展开只做一层、只认同目录**：`_figcommon.py` 自己再 `from _base import *`
的第二层不会被展开（那层里的 `setup_style` 闸看不见 → 报 CRITICAL）。
样板就一层，别套娃。

⛔ `load()` 里那句 `raise FileNotFoundError` 必须留着。若改成
`return {}` 或 `.get(name, {})`，键写错时不会报错，图会照画、数值全是 0 或空 —— 而
`figure_check.sh` 只查语法与文字规范、查不出"数值是不是真算出来的"，这种错会一路
流进论文。**数据缺失当场崩，比静默出错好得多。**

### Integration with plot_utils.py

Use the prepared shared runtime, including its save-time checks:

```python
from _utils.plot_utils import setup_style, save_fig, set_paper_placement
setup_style(palette='nature')
```

If the runtime is missing, report the dependency failure; do not replace it with inline rcParams or catch a quality failure and retry via an unguarded exporter.

## Nature Color Palette

### ⛔⛔⛔ 取色必须调 `nature_palette()`，不要把 hex 抄成字面量

```python
from _utils.plot_utils import nature_palette, nature_markers
C = nature_palette()        # 15 键语义字典；尊重用户色系，未固定色系时同族微调
M = nature_markers()        # marker 顺序，也按工作区轮转

ax.plot(x, y, color=C['blue_main'], marker=M[0], label='本文方法')
ax.plot(x, y2, color=C['red_strong'], marker=M[1], label='基线')
ax.fill_between(x, lo, hi, color=C['green_1'], alpha=0.6)
```

**用户指定优先**：黑白或自定义色系会覆盖默认 Nature 色值；下面的同族微调和蓝/绿/红角色只适用于未固定色系的 Nature 默认色板。文字墨色可为对比度同色相加深，不能引入色系外强调色。

**为什么不能抄字面量**：`nature_palette()` 会按工作区名的种子对配色做
**同族微调**（色相/饱和/明度小幅偏移，蓝还是蓝、红还是红，语义不变），
这是**去指纹**机制 —— 不同论文的图配色略有差异，不会一眼看出同一个工具产出。
把 hex 抄成 `C = {"blue_main": "#0F4D92", ...}` 就绕过了微调，两篇论文的图
**一模一样**。实测跨工作区色差 ΔE=11.1（肉眼可辨阈值 2.3 的 4.8 倍），
而抄字面量则恒为 0。

**微调不会破坏可读性**（`plot_utils` 里有不变量兜底，300 种子验证）：
- 墨色（画线/文字用）对白底对比恒 ≥3.2（WCAG 图形元素线是 3.0）
- 填充色恒保持"浅"（对比 ≤2.6），不会窜进墨色区间
- 同族相邻色（如 `blue_main` vs `blue_secondary`）色差恒 ≥9.3，画两条线分得开
- 中性灰只动明度不动色相（动了会把灰染上颜色）
- 色相锁在族内区间（如蓝锁 195–235°），不会漂成青或紫

**语义角色不变**（微调只改色值，不改角色分配）：
蓝 = 主方法/本文 · 绿 = 正向/达标 · 红 = 基线/对照/负向 · 灰 = 辅助/参考线

⛔ 装饰风格（网格有无 / 线宽档）由 `setup_style(palette='nature')` 按工作区种子处理，
脚本不要无理由覆盖 `axes.grid` / `lines.linewidth`。图例位置不参与随机，
由实际净空和标签宽高决定；可给 `auto_legend` 一个优先位置，但仍需验证实际遮挡。
Nature 的身份项（左下两边框 / 刻度朝外 / 图例无框 / 白底 / 字号）恒定不变。

### 语义键与原始色值（仅供理解语义，⛔ 不要抄进脚本）

```python
# 这张表是【参考】：实际取色一律 C = nature_palette()
PALETTE_NATURE = {
    "blue_main":      "#0F4D92",   # deep blue — hero method
    "blue_secondary": "#3775BA",   # medium blue
    "green_1": "#DDF3DE",          # light positive
    "green_2": "#AADCA9",          # mid positive
    "green_3": "#8BCF8B",          # strong positive
    "red_1":   "#F6CFCB",          # light baseline
    "red_2":   "#E9A6A1",          # mid baseline
    "red_strong": "#B64342",       # strong baseline/negative
    "neutral_light": "#CFCECE",
    "neutral_mid":   "#767676",
    "neutral_dark":  "#4D4D4D",
    "neutral_black": "#272727",
    "gold":   "#FFD700",
    "teal":   "#42949E",
    "violet": "#9A4D8E",
}

# For unified-family figures (NMI-style dense pages)
PALETTE_NMI_PASTEL = {
    "baseline_dark": "#484878",
    "baseline_mid":  "#7884B4",
    "baseline_soft": "#B4C0E4",
    "ours_tiny":  "#E4E4F0",
    "ours_base":  "#E4CCD8",
    "ours_large": "#F0C0CC",
    "delta_up":   "#2E9E44",
    "delta_down": "#E53935",
}
```

Semantic rules:
- Blue = proposed/hero method
- Green = positive variants/improvements
- Red/pink = baselines/contrast
- Neutral grays = reference/background
- Use NMI pastel when comparing method families on dense pages

## Default Operating Stance

1. **Classify** the figure into one of 5 Nature page archetypes (see below)
2. **Hero panel** concept: one dominant panel + subordinate evidence panels
3. **Direct labels** over legends when categories are spatially fixed
4. **White background** for plots; black only for microscopy/imaging plates
5. **One restrained palette** per figure: neutral + signal + accent families
6. **Panel labels**: small bold lowercase (a, b, c) near top-left edge

## 5 Nature Page Archetypes

| Archetype | Layout | When to use |
|-----------|--------|-------------|
| Schematic-led composite | Wide story panel + smaller quant panels below | Method explanation + validation |
| Dark image plate | Black tiles with fluorescent channels | Microscopy, imaging, volume rendering |
| Clinical triptych | Top longitudinal, middle forest, bottom summary | Clinical/longitudinal studies |
| Dense categorical | Grid of equal panels, unified palette | Multi-metric comparisons |
| Asymmetric hero | One dominant panel spanning grid cells + small supports | Single key result + context |

## Layout Rules

- Hero panel gets visual hierarchy; support panels validate, not compete
- Panel labels: `ax.set_title('a', loc='left', pad=3, fontsize=14, fontweight='bold')`
- Tight gutters; increase spacing when dark/light modalities touch
- Prefer shared legend strip above a row over per-panel legends
- Dynamic y-axis: tighten to data range, never fixed 0–100 for narrow bands
- Choose canvas size from the final insertion width. Single panels, grids, asymmetric panels and separate figures are all allowed; combine panels only when scientifically related.
- Use `layout='constrained'` plus GridSpec. Do not mix it with `tight_layout` or manual `subplots_adjust`; for intentional manual layouts use `fig._mh_manual_layout=True` and verify every margin.

## Export Policy

**先读取 `intake.figure_format`、`figure_language` 与 `figure_layout`，图内文字、版式与导出格式都沿用开工确认的选择。**

```python
import os
os.makedirs('./figures/', exist_ok=True)
# 简单单轴由 save_fig 收尾；多面板在创建时使用 layout='constrained' + GridSpec。

# LaTeX 主图示例
save_fig(fig, './figures/name.pdf')

# Word 嵌图示例
# save_fig(fig, './figures/name.png')
```

- `preset_auto` 下，LaTeX 使用矢量 PDF 并保留高清 PNG，Word 使用至少 350 DPI 的 PNG。其他格式遵循 `figure_format`，同一张图的不同格式仅计一个版本。
- `save_fig()` 自动 `plt.close(fig)`，无需手写。
  ⛔ **它刻意不用 `bbox_inches='tight'`**（旧版本这里写成"自动加 tight"，是错的）：
  tight 会把 `ax.text(transAxes, y>1)` 这类 axes 外标注算进包围盒，实测出过
  1496×23966 px 的超长条 PNG。改用等大输出 + 自动让边距，既不截标签也不爆 mediabox。
- 多图型对比时仅对已确认的多图型目标使用编号路径，用户选定后再嵌入定稿。

## Workflow

### Step 1: Read data + classify figure type

Read PAPER_PLAN.md and data files. For each figure, classify into archetype and choose palette.

### Step 2: Read references + Generate scripts

**⛔ 必须在写任何绑图脚本之前，先读取以下参考文件：**

```bash
# 必读：配色方案和 helper 函数
cat _references/api.md

# 必读：根据图表类型选择对应教程
cat _references/tutorials.md

# 按需读取（多面板/复杂布局时）
cat _references/common-patterns.md

# 按需读取（需要了解 Nature 真实页面风格时）
cat _references/nature-2026-observations.md

# 按需读取（雷达图/3D/特殊图表时）
cat _references/chart-types.md
```

One script per figure. Each starts with Nature rcParams setup (`setup_style(palette='nature')`, directly or through a same-directory common module). Follow the patterns from `_references/tutorials.md` as starting point.

### Step 3: Execute and validate

Run each script. Verify PDF output exists in `figures/`. Check:
- No `plt.title()` (captions in LaTeX only)
- Font ≥ 8pt final size (default target 8.25pt)
- Grayscale-distinguishable
- Panel labels present for multi-panel figures
- Colors from Nature palette, not matplotlib defaults
- ⛔ **Completeness (anti-broken图)**: y-axis has numeric ticks (NOT empty); both `set_xlabel` & `set_ylabel` present with units; if x-ticks are hidden then data is directly labeled; every `fill_between` has an accompanying `plot` line; `set_frame_on(False)` only on heatmaps; no subplot is a bare colored rectangle. **Open each PNG/PDF and confirm it is not just floating color blocks — if it is, fix and re-run before continuing.**

### Step 3.4: ⛔⛔⛔ 脚本闸（必跑，退出码 0 才算过）

上面 Step 3 全是**肉眼自检**。肉眼会漏，也会累 —— 本步骤是机器闸，**不跑不算完成**。

⛔ **本步骤曾经完全缺失，代价是真实事故**：2026-08 天府杯 C 题（Nature 配色）
那次，`figure_check.sh` 从未在本 SKILL 里被调用过，图内躺着 30 处整段说明文字
（最长一条 118 显示宽、四行、含"（全池均值口径，最优解按人选档）"这种口径注解），
用户一眼看出"图表里还是有文字"。而同期 `paper-figure`（默认配色路径）有三道
闸，所以**只有选 Nature 配色的用户会中招**。

```bash
# checker-selection:start
if [ -f _utils/figure_check.sh ]; then
    bash _utils/figure_check.sh
elif [ -f skills/shared-scripts/figure_check.sh ]; then
    bash skills/shared-scripts/figure_check.sh
else
    echo "❌ Figure checker missing — restore the current runtime tools" >&2
    false
fi
FIGURE_CHECK_RC=$?
# checker-selection:end
RC=$FIGURE_CHECK_RC
if [ "$RC" -ne 0 ]; then
    echo "⛔ figure_check.sh 退出码 $RC — 有 $RC 处 CRITICAL 违规必须修完"
else
    echo "✅ figure_check.sh 通过"
fi
```

**通过标准是退出码 0，不是"跑过了"。**

⛔⛔ **报告存档 ≠ 通过。** 上面那次事故里，AI 自己跑过体检、把输出存进了
`_tmp/qc2/`，然后**没有去改**就往下走了。存档只是留痕，闸的意义在于**改到零**。
看到违规必须：① 打开报告指出的文件与行号 ② 逐条改 ③ **重跑** ④ 循环到退出码 0。

本闸包含的检查里，Nature 配色最容易踩的两条：

| 报告标签 | 含义 | 怎么改 |
|---|---|---|
| `图内文字超标` | 把说明/结论画进了图 | 见下面 Step 3.45 的两档规则 |
| `多行文字框压在绘图区` | 文字框盖住数据 | 先按上一条精简文字；仍需要就移到轴外 |

### Step 3.45: ⛔⛔ 图内文字两档规则（Nature 语境）

Nature 的图**信息密度靠图形承载，不靠图内文字**。正刊图里出现的中文/英文短语
几乎只有两类：给线/点/区域起名，和标数值。**成段的说明、口径、结论一律在
caption 与正文里** —— 这既是期刊规范，也是防遮挡的根本手段（文字越少越不会撞）。

**放行**（`figure_check.sh` 不会拦）：

- 纯数值：`8188.06`、`45%`、`n=30`、`1007 张`、`$q^*$=0.47`
- **短锚点标签**（给东西起名，≤45 显示宽 / ≤3 行 / 汉字 ≤12，每行"有数字"或"汉字 ≤5"）：
  `预算绑定区`、`肘部拐点 $k$=8`、`ROI 下限 3.0`、`膝点 $B^\ast\approx$3.2 万元`、
  `Youden: J=0.42, θ*=0.31`、`加权 R²=0.87 / RMSE=1.2`
- 纯公式：`$\tau(d)=p(d)-p_0$`
- panel 标号：`a` / `(b)`

**违规**（必须移出图外）：

- 结论/因果：`全区间贴死下限 → ROI 始终绑定`、`因此最优解取 8 个点`、`加预算无用`
- 导读：`题给 $B$=500000 元 → 在图右`（行首箭头、或箭头后紧跟中文）
- 成段说明：`面额 5→50 涨 10 倍⏎人均增量 GMV 仅涨 2.3 倍⏎预算占用却涨 18.3 倍⏎（全池均值口径）`
- 多标签堆叠：`最优解 · 收敛区间 · 预算上限 3271 元`（拆成多个 annotate 或移进正文）

**三条改法**（按优先级）：

1. **结论换成能推出结论的数值** —— 别写"始终贴死下限"，写 `ROI 3.000–3.016`，
   让读者自己看出来，结论进 caption。这是最好的改法：图更硬，字更少。
2. **解释图上元素 → 走图例** —— "双箭头 = 净提升"这种话的正确出口是 `label=`
   进 legend，不是 `ax.text`。图内只留纯公式。
3. **口径/条件 → 进 caption** —— "全池均值口径"、"该档实验样本仅 530 条"
   这类限定语，全部写在 LaTeX caption 里。

⛔ **不要因为闸报违规就把标签删光** —— 阈值线不说明是什么线、最优点不标是最优点，
图就没法读了（这也是违规，Step 3 的 anti-broken 检查会抓）。删的是**说明和结论**，
留的是**名字和数值**。

### Final file check (same as default style, no model call)

After generating each PDF, run `$PYTHON _utils/figure_pdf_quality_check.py figures --paper paper --only fig_xxx.pdf`. Repair only the identified figure. Warnings about complex backgrounds mean visual review is needed, not automatic failure or a free pass. The workflow also checks the final PDF; do not publish a malformed image just because its script exited zero.

### Step 3.5 数据图视觉质检

<!-- MH-ONLY:data-fig-vision -->
从 `.mh/writing_spec.json` 读取 `intake.vision_qc_mode`。所有模式执行本地确定性检查。`host_and_deterministic` 另由当前宿主直接看图，`deterministic_only` 跳过模型看图。仅在 `external_if_configured` 且 `mma config list` 显示 `[vision]` 已配置且启用时，才运行下面的外部视觉脚本和最终账本检查。外部模型不可用时回到宿主加本地检查，并如实说明。

仅在用户已启用附加视觉服务时运行下列检测。服务不可用时保留未审状态。各图仍须在本地逐幅查看真实校样，无法查看时不得登记通过。

```bash
# ⛔ 门 1：默认关。CLAUDE.md 无 MH_DATA_FIG_VISION=1 标记就整段跳过（一个字不打，静默）
if ! grep -q 'MH_DATA_FIG_VISION=1' CLAUDE.md 2>/dev/null; then
  :  # 用户没开数据图视觉质检 → 跳过（默认行为，省额度）
else
  PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if "$_c" -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
  # 看图账本：_utils/ 优先，兜底 $MH_TOOLS_DIR，再兜底 tools/
  VL=""
  for _p in "_utils/vision_ledger.py" "$MH_TOOLS_DIR/vision_ledger.py" "tools/vision_ledger.py"; do
    [ -n "$_p" ] && [ -f "$_p" ] && { VL="$_p"; break; }
  done
  # ⛔ 门 2：快速模式让位。省额度优先，即使开了数据图 vision 也跳过（账本记"按设置关闭"）
  if grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null; then
    echo "⚡ 快速模式：跳过数据图视觉质检（省额度）"
    [ -n "$VL" ] && "$PYTHON" "$VL" disable --kind datafig --reason "快速模式（省额度）"
  else
    # ⛔ 收集数据图：靠【产物来源】判定，不靠前缀猜（前缀既会误伤真数据图 fig_error_dist，
    #    又会误收流程图 → 用数据图 PROMPT 检流程图/插画会得到牛头不对马嘴的反馈、误导修图）。
    #    数据图 = matplotlib gen_fig 脚本产的；流程/架构图有同名 .drawio（归 paper-figure-drawio 的
    #    vision，已单独质检，本步不重复检）；TikZ 有同名 .tex 含 tikzpicture；GPT Image 插画是
    #    fig_scene*/fig_gptimg*（AI 生成的场景图，非数据图）。判据：
    #      正向铁证：存在同名 gen_fig 脚本（规范 one gen_fig script per figure）→ 一定是数据图
    #      负向兜底：无 .drawio、无 tikz .tex、非 GPT 前缀 → 可能是「一脚本产多图」的数据图，也检
    #    grep 不写反斜杠：本机 Bash 会把成对的反斜杠吃成一个。
    DF_LIST=()
    for pdf in figures/fig_*.pdf; do
      [ -f "$pdf" ] || continue
      bn=$(basename "$pdf" .pdf)
      is_data=0
      if [ -f "figures/gen_${bn}.py" ]; then
        is_data=1                                   # 正向：有同名 gen_fig 脚本 = 铁定数据图
      else
        # 兜底：排除 drawio 流程图 / TikZ / GPT Image 插画，其余当数据图（覆盖一脚本多图）
        _skip=0
        [ -f "figures/${bn}.drawio" ] && _skip=1
        [ -f "figures/${bn}.html" ] && _skip=1        # HTML 引擎画的流程/架构图（同名 .html），由 paper-figure-html 看
        [ -f "figures/${bn}.tex" ] && grep -q 'begin{tikzpicture}' "figures/${bn}.tex" 2>/dev/null && _skip=1
        case "$bn" in fig_scene*|fig_gptimg*) _skip=1 ;; esac
        [ "$_skip" = "0" ] && is_data=1
      fi
      [ "$is_data" = "1" ] && DF_LIST+=("$pdf")
    done
    if [ "${#DF_LIST[@]}" -eq 0 ]; then
      echo "ℹ 数据图视觉质检：没有数据图"
    elif [ -z "$VL" ]; then
      echo "🟥 开了数据图视觉质检但找不到 vision_ledger.py（_utils/、\$MH_TOOLS_DIR 都没有）——视觉审查未完成，不阻断"
    else
      # 逐张 PDF→PNG（PyMuPDF 200 DPI）后看一次；没改过的图沿用结论、不重复付费
      "$PYTHON" "$VL" review --kind datafig "${DF_LIST[@]}"
      echo "=== 数据图视觉质检小结（按图片内容对账）==="
      "$PYTHON" "$VL" status --kind datafig "${DF_LIST[@]}"
      echo "   （ISSUE 的图改完 gen_fig 脚本、重跑出图后，重新执行本检测块复核；UNREVIEWED = 视觉审查未完成，不阻断）"
    fi
  fi
fi
```

**⛔ 修复循环（有问题的图必须修；没审成的不修）**：
上面脚本若打印出某张图的 `ISSUE ...`，你必须逐张修复——数据图的修复是**改 `gen_fig_xxx.py` 的绘图代码**（不是改 LaTeX）：
1. 用 Read 读 vision 反馈里点名的那张图对应的 `figures/gen_fig_xxx.py`
2. 按反馈用 Edit 改：标签被截断 → 重新分配 GridSpec 或按最终栏宽调整画布；
   图例压数据/文字 → 使用 `auto_legend`，共同系列的多面板按测量结果建立共享区域，不强制顶部行；inset/统计框争抢空间 →
   拆成独立 panel；刻度重叠 → 减少刻度或旋转。⛔ 不要手写缩小字号，不用
   `bbox_inches='tight'` 或反复 `tight_layout()` 掩盖结构问题，也不用白底文字框覆盖数据。
3. 重跑该脚本：`$PYTHON figures/gen_fig_xxx.py`，确认新 PDF 生成
4. **重新执行上面的检测脚本复核**（只有改过的图会重新付费看）
5. 一次把这张图的全部 ISSUE 改好再复核——同一张图一小时内最多看 4 个版本。仍存在经渲染确认的文字遮挡、裁切或图例覆盖关键数据时，必须重构版式（Step 5 对账会挡住有 ISSUE 或改了没复核的图）。配色偏好、留白偏好等主观意见只作 warning。
<!-- MH-ONLY-END:data-fig-vision -->

⛔ 没审成（视觉服务不可用、转图失败等）不消耗额度无限重试，也不能声称视觉通过：步骤卡会显示"视觉审查未完成 k/n 张"。默认与 Nature 使用同一确定性质检；视觉模型的不确定意见先用实际渲染核实，不能直接当作硬失败。

### Step 4: Generate latex_includes.tex

Include each planned, approved figure once. Use `[H]` for LaTeX and write captions in the paper language. Figure labels follow `figure_language`.

### Step 5: ⛔ FIGURE_MANIFEST 对账（按规划数量逐张核对，必跑）

**PAPER_PLAN.md 里规划了几张数据图，本步骤就必须产出几张。** 防止 context 中途爆掉只画了 1-2 张就退出的死循环 bug。

```bash
echo "=== FIGURE_MANIFEST 对账 ==="
PLAN_FILE=""
for f in PAPER_PLAN.md PROBLEM_ANALYSIS.md TOPIC_PLAN.md; do
  [ -f "$f" ] && grep -q "<!-- BEGIN FIGURE_MANIFEST -->" "$f" && { PLAN_FILE="$f"; break; }
done
PASS=true
if [ -n "$PLAN_FILE" ]; then
    START=$(grep -n "<!-- BEGIN FIGURE_MANIFEST -->" "$PLAN_FILE" | head -1 | cut -d: -f1)
    END=$(grep -n "<!-- END FIGURE_MANIFEST -->" "$PLAN_FILE" | head -1 | cut -d: -f1)
    # ⛔ 只对账「数据图」章节: 按 manifest 的粗体章节标题归类(权威), 不靠文件名前缀。
    #    这样 fig_data_pipeline/fig_model_arch 这类「关键词在中间」的架构图不会被误纳入
    #    数据图对账(它们归 DrawIO 章节, 由 paper-figure-drawio 负责); TikZ 章节也跳过。
    EXPECTED=$(sed -n "${START},${END}p" "$PLAN_FILE" \
        | awk '
            /^[[:space:]]*\*\*/ {
                if ($0 ~ /数据图/ || tolower($0) ~ /matplotlib|gen_fig/) cap=1; else cap=0;
                next
            }
            cap && match($0, /^[[:space:]]*-[[:space:]]+fig_[a-zA-Z0-9_]+/) {
                s=substr($0, RSTART, RLENGTH); sub(/^[[:space:]]*-[[:space:]]*/, "", s); print s
            }')
    miss=0
    for name in $EXPECTED; do
        if ! ls figures/${name}.pdf figures/${name}.png 2>/dev/null | head -1 | grep -q .; then
            echo "❌ 缺失数据图: $name"
            miss=$((miss + 1))
        fi
    done
    if [ "$miss" -gt 0 ]; then
        echo "⛔ FIGURE_MANIFEST 对账失败: 缺 $miss 张数据图，必须全部画出来再结束本步骤"
        PASS=false
    else
        echo "✅ 数据图全部产出"
    fi
else
    echo "(规划文档无 FIGURE_MANIFEST, 跳过对账)"
fi
[ "$PASS" != true ] && echo "⛔ 验证未通过 — 必须补齐缺失图表后再结束"

# ⛔ 收尾复查脚本闸：Step 3.4 跑过之后，脚本可能又被改动（补图/改标注/调字号），
#   所以这里【再跑一次】作为最终关。数量齐了但闸没过，同样不算完成。
echo "=== 收尾复查 figure_check.sh ==="
# checker-selection:start
if [ -f _utils/figure_check.sh ]; then
    bash _utils/figure_check.sh
elif [ -f skills/shared-scripts/figure_check.sh ]; then
    bash skills/shared-scripts/figure_check.sh
else
    echo "❌ Figure checker missing — restore the current runtime tools" >&2
    false
fi
FIGURE_CHECK_RC=$?
# checker-selection:end
FC_RC=$FIGURE_CHECK_RC
if [ "$FC_RC" -ne 0 ]; then
    echo "⛔ figure_check.sh 退出码 $FC_RC — 图已齐但仍有 CRITICAL 违规，必须改完再结束"
    PASS=false
else
    echo "✅ figure_check.sh 通过"
fi

# ⛔ 数据图视觉审查结算（仅当用户开启了数据图视觉质检、且不是快速模式；读 Step 3.5 的账本）
#   ISSUE = 有问题还没修好 → 挡；MISSING = 这一版图没有审查记录（改了图没复核）→ 挡，回去重跑 Step 3.5 检测块；
#   UNREVIEWED = 视觉审查未完成 → 只提示，不挡，也不要为此改图。
if grep -q 'MH_DATA_FIG_VISION=1' CLAUDE.md 2>/dev/null && ! grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null; then
    PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if "$_c" -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
    VL=""; for _p in "_utils/vision_ledger.py" "$MH_TOOLS_DIR/vision_ledger.py" "tools/vision_ledger.py"; do [ -n "$_p" ] && [ -f "$_p" ] && { VL="$_p"; break; }; done
    DF_LIST=()
    for pdf in figures/fig_*.pdf; do
        [ -f "$pdf" ] || continue
        bn=$(basename "$pdf" .pdf)
        if [ ! -f "figures/gen_${bn}.py" ]; then
            [ -f "figures/${bn}.drawio" ] && continue
            [ -f "figures/${bn}.html" ] && continue
            [ -f "figures/${bn}.tex" ] && grep -q 'begin{tikzpicture}' "figures/${bn}.tex" 2>/dev/null && continue
            case "$bn" in fig_scene*|fig_gptimg*) continue ;; esac
        fi
        DF_LIST+=("$pdf")
    done
    if [ -z "$VL" ]; then
        echo "⚠ 找不到 vision_ledger.py：数据图视觉审查记为未完成（不挡）"
    elif [ "${#DF_LIST[@]}" -gt 0 ]; then
        _out=$("$PYTHON" "$VL" status --kind datafig "${DF_LIST[@]}" 2>&1); _rc=$?
        echo "$_out"
        if ! echo "$_out" | grep -q '^SUMMARY '; then
            echo "⚠ 数据图视觉审查结算没跑成（见上方输出）：记为视觉审查未完成"
        elif [ "$_rc" -ne 0 ]; then
            echo "⛔ 数据图视觉审查：有问题未修好或缺审查记录（见上方 ISSUE/MISSING）"; PASS=false
        elif echo "$_out" | grep -q '^UNREVIEWED '; then
            echo "⚠ 数据图视觉审查未完成（见上方 UNREVIEWED），不得声称视觉通过"
        fi
    fi
fi
[ "$PASS" != true ] && echo "⛔ 本步骤未通过 — 不要标记完成"
```

## Key Rules

- ⛔ Never use `svg.fonttype = 'path'` — breaks text editability
- ⛔ No `plt.title()` — captions belong in LaTeX
- ⛔ No matplotlib default colors — always use Nature palette
- ⛔ No grid lines by default — sparse y-ticks guide the eye
- Active voice in axis labels; concise legend entries
- For ablation: single color with varying alpha (0.2–1.0)
- Error bars: `elinewidth=2, capthick=2, capsize=10`
- Heatmap text contrast: white on dark cells, black on light cells

## Related Files

| File | Open when |
|------|-----------|
| [references/api.md](references/api.md) | Palette constants, helper function signatures, validation rules |
| [references/design-theory.md](references/design-theory.md) | Typography, color theory, layout rationale |
| [references/chart-types.md](references/chart-types.md) | Radar, 3D sphere, fill_between, scatter patterns |
| [references/common-patterns.md](references/common-patterns.md) | Ultra-wide panels, legend-only axes, print-safe bars |
| [references/nature-2026-observations.md](references/nature-2026-observations.md) | Real Nature page archetypes from 2026 issues |
| [references/tutorials.md](references/tutorials.md) | End-to-end walkthroughs: bars, trends, heatmaps |
| `_utils/plot_utils.py` | Shared plotting infrastructure |
