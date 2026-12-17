# Paper Figure: Publication-Quality Figure Generation

> 逐图计划优先。先核对 `.mh/figure_plan.json` 的 `figures`，按目标使用已确认的类型和总数。没有点名的目标只出一版。下文 `figure_variants` 与 `variant_targets` 只适用于没有逐图计划的旧项目。
> **Startup Confirmation Gate & Cross-Agent Compatibility Note (MathAgent Modeling Kit)**:
> - **Resumed initialized project**: First check `.mh/writing_spec.json`. If it exists with `intake.confirmed == true`, strictly follow the saved plan (`preset`, `figure_style`, `figure_palette`, `figure_language`, `figure_layout`, `figure_format`, `figure_types`, `figure_variants`, `variant_targets`, `ai_diagram_opt_in`, `vision_qc_mode`, `fast_mode`, etc.) without re-asking from scratch.
> **开工前展示图库选择**。全新任务按总控的数据图和图示确认步骤执行。用 `mma figure catalog` 展开所有适用目录，主动在对话展示 `browse_figure_gallery(section="styles", include_images=true)` 和 `browse_figure_gallery(section="palettes", include_images=true, limit=54)` 的离线编号样图。版式每排两项，色卡每排三套，从 01 逐行自左向右。按名称、编号或行列把选择映射为条目 ID 并回显。其余目录可用 `query` 检索、`next_offset` 翻页。开工前不联网、不生成赛题结果图。续跑按已确认配置执行。
> - **Execution baseline**: Always run Python scripts via `mma python <script.py>` (check the local runtime and dependencies with `mma doctor`); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated); ignore legacy desktop-backend/Modex wording (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or `mathagent-modeling` MCP tools.

Generate figures and tables from data: **$ARGUMENTS**

### Evidence provenance

For each actual figure, record in `FIGURE_REPORT.md` its question/scenario, generating script, data file and field, parameter conditions, sample count (when relevant), statistic and uncertainty definition. Also write the machine-readable binding `figures/FIGURE_SOURCES.json` — `{"fig_cost": ["problem_1_results.json::cost_curve"], ...}` (file name, optionally `::field.path`); the engine checks every listed file and field really exists, so list only what the script actually reads. Reuse actual results; do not add a paid review round just to fill this record. Unknown provenance must be marked unknown, never guessed. A convergence trace for one parameter/scenario cannot establish another candidate's reliability; cross-question comparisons need explicit comparable conditions. Keep this metadata in the report, not as dense prose inside the figure.

## Constants

- **FIG_DIR = `figures/`**
- **FORMAT = `pdf`** (vector, suitable for LaTeX)
- **DPI = 300**
- **CUSTOM_REQUIREMENTS** — User-specified requirements, highest priority.

<tools_and_style>
## Tools and Style

**配色作用域**：`diagram_style` / `MH_DIAGRAM_STYLE` 只约束流程图、架构图，不约束本步骤的数据图。数据图按 `.mh/writing_spec.json` 的 `intake.figure_palette` 和相应工作区标记取色。未指定数据色卡时保持工作区稳定默认配色；不得把“黑白流程图”或“灰度打印可辨认”解释成全部数据图灰阶。只有明确的数据图灰阶配置才允许统一灰度输出；中性文字、参考线、几何轮廓仍可合理使用黑灰色，不要求每张图必须彩色。不得自己添加“所有 RGB 通道必须相等”的验收项。

`shared-scripts/plot_utils.py` is the **MANDATORY** style baseline. Every `gen_fig_*.py` script **MUST** begin with `from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS; setup_style()`.

通过 `setup_style()` 读取开工确认的配色，使用 `PALETTE[n]` 或 `COLORS[...]` 引用颜色，避免硬编码覆盖用户选择。图内文字按 `figure_language` 生成，只有 `follow_preset` 跟随论文语言。

**After `setup_style()`, keep the confirmed style, palette, layout and chart type throughout rendering.**
- ✅ Use plot_utils helper functions (`heatmap`, `bar_compare`, `forest_plot`, ...) for common chart types
- ✅ OR use **raw matplotlib / seaborn** for any chart type not in plot_utils (Sankey, Treemap, 3D, Bivariate Choropleth, custom layouts ...)
- ✅ Use `PALETTE[n]` / `COLORS['up'/'down'/'highlight'/'ref_line'/'grid'/'text']` as the primary color source
- ✅ Only when the user leaves colors on automatic, allow up to two coordinated accent colors for special highlights or reference lines.
- ❌ Never use matplotlib's `tab10` defaults — bright blue `#1f77b4`, orange `#ff7f0e`, green `#2ca02c` are the unmistakable "default style" reviewers spot in 1 second
- ❌ Never use CSS bright color names (`'blue'`, `'red'`, `'green'`, `'orange'`) — same `tab10` aesthetic
- ❌ Never use ugly colormaps (`RdYlGn` traffic-light, `RdBu_r` too dark, `dark_background` theme)

**颜色一致性**。在已确认的色板范围内选择辨识度高的颜色，并保持同一系列在各图中颜色一致。

**Quality floor**: vector PDF (raster layers ≥300 DPI), no in-figure title (`plt.title`), normal text ≥8pt at final paper size (runtime target 8.25pt), grayscale-distinguishable, **`figure_check.sh` exit code 0** (CRITICAL only — INFO/WARNING don't block).

**配方与版式**。按已确认的 `figure_purposes`、`figure_groups`、`figure_recipes` 核对配方。通过 `mma recipe get <category> <number>` 取完整代码，替换演示数据。配方中的默认样式不得覆盖 `figure_style_family`、`figure_style_custom`、`figure_palette` 和 `figure_colors`。用 `setup_style()`、`set_paper_placement`、`save_fig` 落实版式、`journal_profile` 栏宽和导出格式。若 `rendering_plan` 的选项有冲突，先清楚说明并请用户确认。

plot_utils functions: `setup_style`, `save_fig`, `set_paper_placement` (supports `journal_profile='nature_single'|'nature_full'|'science_double'|'cell_full'|'ieee_single'`), `use_cns_palette`, `cns_css_vars`, `audit_active_palette`, `add_zoom_inset`, `direct_line_labels`, `outlined_text`, `contour_dropshadow`, `dedicated_legend_axis`, `shared_legend`, `consolidate_shared_legends`, `uncertainty_band`, `dynamic_limits`, `declutter_axes`, `draw_vector_heatmap`, `vector_heatmap`, `heatmap`, `forest_plot`, `trend_plot`, `bar_compare`, `distribution_plot`, `scatter_plot`, `residual_diagnostic`, `multi_line_plot`, `box_plot`, `radar_plot`, `subplot_grid`

**Figure references**
- Read the confirmed plan with `mma figure recommend "<subject>" --workspace .` or `plan_figure_pack(workspace=...)`. Keep `figure_types`, `figure_layout`, `figure_roles` and the specified variant count.
- Select views by purpose. Only triplet_required and triplet_plus_eda require [RESULT], [COMPARE] and [VALIDATE]. Respect the confirmed figure_layout and per-figure totals.
- Follow `reference_domain` and `reference_ids` in the confirmed plan. With `figure_reference=none`, skip reference retrieval and use only the requested recipes or templates. With `offline_gallery`, keep all lookups local. Fetch online CNS references only for an explicit request with `cns_contact_sheet` enabled.
- Use the selected data palette. A reference image never overrides an explicit palette or the diagram style.

Stats tables: `stats_utils.py` provides `regression_table`, `descriptive_table`, `correlation_table`.
</tools_and_style>

## 最终插入尺寸与数据可读性合同（必须）

1. **按实际净空放图例**：单图用 `auto_legend(ax)`，已有位置不遮挡就保留；先尝试图内其他安全位置，确实放不下再测量顶部/右侧区域。多面板系列语义相同时用 `consolidate_shared_legends(fig, axes)`，默认测量紧凑公共区域；系列不同时不强行合并。不按随机种子选图例位置，不把所有图套成固定顶部栏，不为少数字段横向撑满。不要通过缩字、删数据或取消误差带来腾位置；最后检查全图，而不只检查图例所属的轴。
2. **随机实验用区间表达**：多次运行画中心统计量和 `uncertainty_band(...)`，在正文/附表交代区间定义与重复次数。禁止在曲线每个点标数值；仅保留必要的阈值或拐点。
3. **先声明论文落地尺寸**：新建 figure 后调用 `set_paper_placement(fig, width_fraction=...)`。不确定宽度时省略 `width_fraction`，由 PDF/Word 中更保守的布局分档反算字号。不得用超大画布画小字后整体缩小；信息过密时优先增加高度、缩短标签或拆图。保存钩子会按最终插入尺寸恢复最小印刷字号，修复后仍冲突则直接失败。
   - 声明的宽度会写进 PDF 元数据（上限 0.98）：`fig_include_size.py` 生成 `latex_includes.tex` 时沿用它，不再按长宽比改成别的宽度；终检 `figure_pdf_quality_check.py` 取插入宽度的顺序是 论文源码 → `latex_includes.tex` 登记 → 出图脚本声明 → 长宽比分档。版心宽按本工作区的论文模板取（国赛/MathorCup 等 6.30in、华为杯 6.50in、美赛 6.27in、华数杯 6.17in、亚太杯 5.76in；认不出模板时 6.30in），`plot_utils` 与终检用同一张表，编译后按 `main.log` 实测复检。
   - 公式上下标的印刷下限是正文下限的 0.7 倍（5.6pt）：上下标本来就是主字号的 0.7 倍，主字号达标就不用单独放大上下标。
4. **带数值的热力图必须用矢量单元格**：调用 `draw_vector_heatmap` / `vector_heatmap`；不用 `imshow` 或 `sns.heatmap` 生成带字栅格。`annot='auto'` 会在密集时取消单元格数值，字色按真实背景对比度自适应；精确数值放表格。
5. **坐标和网格保持克制**：连续数据用 `dynamic_limits(...)` 根据有限数据留白，柱图才默认 `include_zero=True`，对数轴不得包含非正值。用 `declutter_axes(...)` 隐去上/右边框，只保留辅助读数所需的低对比网格；热力图不叠加坐标网格。
6. **学术统计诚实性红线（受 `honesty_code_check.py` 与 `palette_audit.py` 质检）**：
   - **柱状图/面积图必须保留 0 基线**（不得截断 y 轴放大微小差异；若确需展示窄区间，请改用哑铃图、点图+CI、斜率图或显式断轴并在脚本标注 `# allow_nonzero_bar_baseline`）。
   - **严禁静默把缺失值 `NaN` 填 0 或硬连折线**：缺失观测应保留空隙或用独立虚线标明插补来源。
   - **不确定性必须写明统计口径与样本量**：凡画误差棒/置信带，必须在图例或正文交代 `SD` / `SE` / `95% CI` / `IQR` 及重复次数 `n`。
   - **气泡/散点按面积缩放**（`s ∝ value` 而非半径），禁止装饰性伪 3D 饼图/柱图；黑白打印区分度由 `palette_audit.py`（WCAG + CIE $\Delta L^*$）抽检，多曲线务必搭配不同线型/点型做冗余编码。
   - **对数坐标轴显式标注底数与非正值处理策略**（如 $\log_{10}$、`symlog` 的线性阈值 `linthresh`，不可静默丢弃或平移负值/零值）。
   - 自己建的每个子图都要过一遍 `declutter_axes(...)`：只写 `ax.spines[...].set_visible(False)` 只藏了边框，期刊四边刻度版式（xtick.top / ytick.right）下刻度还在，会浮在数据和数字上。
   - 系数森林图要在右侧列“系数 [95% CI]”时，直接用 `forest_plot(..., show_values=True, value_header='系数 [95% CI]')`，数值和变量名逐行对齐、不画边框刻度。⛔ 不要另开一个只放 `ax.text` 的文字子图：它的左边框会穿过负号、镜像刻度会压在数字上（2026-10-12 实测本科论文图就是这样）；实在要文字面板，对它调 `ax_num.axis('off')`。

用户选定的色系仍是最高优先级；上述合同只管布局、可读性与表达逻辑，不随机替换用户颜色。

## ⛔⛔⛔ Output Contract (highest priority)

**Must produce all planned figures (per PAPER_PLAN.md or skill-specific plan)** as `figures/fig_*.png/pdf` plus `figures/latex_includes.tex` (or, in docx mode, the same PNGs without latex_includes.tex requirement).

> **没有逐图计划时的兼容协议（`figure_types` / `figure_variants` / `variant_targets`，默认仅 1 张）**：
> - `FIGURE_MANIFEST` 规划的核心图表按确认的 `figure_types`（默认 `["auto"]`）与 `figure_style` 落盘于 `figures/<figure_name>.*`；**不设额外备选图池，不自动产出额外加分图**。
> - **无逐图计划且 `figure_variants == 1`**：每张规划图直接产出 **1 个**最清晰匹配数据语义的定稿图至 `figures/<figure_name>.*`（不创建 `figures/_variants/`）。
> - **仅当用户在 `.mh/writing_spec.json` 中显式设置 `figure_variants >= 2` 且在 `variant_targets` 指定了无后缀目标图名（如 `["fig_q1_result"]`）时**：
>   1. **仅针对 `variant_targets` 中列出的目标图**（严禁为未列出的其他图额外生成变体），基于**完全相同的真实计算数据**，产出 `figure_variants` 种**真正不同的图表类型**（如 `1` 折线图、`2` 热力图、`3` 箱线图；不是同图型微调配色），落盘至 `figures/_variants/<figure_name>/1.<ext>`、`2.<ext>`、…（同一编号允许多格式如 `1.png` + `1.pdf`）。
>   2. 在 `figures/_variants/<figure_name>/meta.json` 中为每个编号登记互异的图型标签，例如：`{"1": {"label": "折线图"}, "2": {"label": "热力图"}}`。
>   3. **在对话中直接向用户展示这些本地变体图文件**（可配合 `mma figure list-variants --workspace .` 或 MCP `select_figure_variant(workspace=...)` 清单），请用户选定唯一编号。
>   4. 用户选定后立即执行 `mma figure pick-variant <figure_name> <index> --workspace .`（或 MCP `select_figure_variant(workspace=..., figure_name=..., choice=...)`）原子晋升所选编号至 `figures/<figure_name>.*` 并落盘选型记录。**最终论文只允许嵌入晋升后的 `figures/<figure_name>.*`，严禁引用 `figures/_variants/` 中的未选中候选项。**

⛔ **数据图命名规范**：本步骤画的是**数据图**（柱状/折线/热力/散点等），命名 `fig_<语义>`，但**避开架构/流程图专用前缀**：`fig_arch` / `fig_flow` / `fig_roadmap` / `fig_pipeline` / `fig_framework` / `fig_network` / `fig_state` / `fig_decision` / `fig_overview` 等（这些归 paper-figure-drawio）。例如流速图用 `fig_velocity` 而非 `fig_flow_rate`、状态分布用 `fig_status_dist` 而非 `fig_state_traj`。否则本步骤的产出对账会把它当架构图跳过，导致漏画不报错。

⛔ **特殊豁免**：如果 PAPER_PLAN.md 明确写"无图表"或图表清单为空（纯文字综述/思辨论文），允许 figures/ 为空，但**必须**写一个空的 `figures/latex_includes.tex` (`touch figures/latex_includes.tex; mkdir -p figures`) 让下游知道这步跑过了。

⛔ **MUST run output verification before ending**:
```bash
PASS=true
mkdir -p figures
FIG_PNG=$(ls figures/fig_*.png 2>/dev/null | wc -l)
FIG_PDF=$(ls figures/fig_*.pdf 2>/dev/null | wc -l)
TOTAL=$(find figures -maxdepth 1 -type f -size +0c \( -name 'fig_*.png' -o -name 'fig_*.pdf' -o -name 'fig_*.svg' \) | sed -E 's/\.[^.]+$//' | sort -u | wc -l)

# ⛔⛔⛔ 优先按 FIGURE_MANIFEST 对账 (规划了几张就必须画几张, 少一张都报错)
# 规划的数据图名一律用 _utils/figure_manifest.py 取：与后台对账同一口径（按 manifest 章节标题归类，
# 没有规范章节时按图名前缀兜底）。流程/架构/路线图和 tikz_ 由 paper-figure-drawio 负责，不在本步对账。
EXPECTED_FIGS=$(python _utils/figure_manifest.py 2>/dev/null); MANIFEST_RC=$?; EXPECTED_FIGS=${EXPECTED_FIGS//$'\r'/}
[ -f _utils/figure_manifest.py ] || MANIFEST_RC=127
case "$MANIFEST_RC" in 0|2) ;; *) echo "❌ 规划图名读取没跑成（_utils/figure_manifest.py 缺失或出错，退出码 $MANIFEST_RC）：停止并报告"; PASS=false ;; esac

if [ "$MANIFEST_RC" = "0" ]; then
  TOTAL_EXPECTED=$(echo "$EXPECTED_FIGS" | grep -c . )
  MISSING_FIGS=""; SKIPPED_FIGS=""
  for name in $EXPECTED_FIGS; do
    if [ -s "figures/$name.png" ] || [ -s "figures/$name.pdf" ] || [ -s "figures/$name.svg" ]; then continue; fi
    # 上游缺数据、已在 FIGURE_SKIPPED.json 与 UPSTREAM_ISSUES.md 登记的图不算缺（后台另核 reason/missing 与数量上限）
    if grep -q "\"$name\"" figures/FIGURE_SKIPPED.json 2>/dev/null && grep -q "$name" UPSTREAM_ISSUES.md 2>/dev/null; then SKIPPED_FIGS="$SKIPPED_FIGS $name"; else MISSING_FIGS="$MISSING_FIGS $name"; fi
  done
  [ -n "$SKIPPED_FIGS" ] && echo "⏭ 登记为上游缺数据、画不出:$SKIPPED_FIGS"
  MISSING_COUNT=$(echo "$MISSING_FIGS" | wc -w)
  if [ "$MISSING_COUNT" -gt 0 ]; then
    echo "❌ FIGURE_MANIFEST 对账失败(仅数据图): 规划 $TOTAL_EXPECTED 张, 缺失 $MISSING_COUNT 张:"
    for m in $MISSING_FIGS; do echo "    - $m"; done
    echo "⛔ 必须把这些数据图全部产出才能结束 paper-figure 步骤(流程/架构/路线图由 paper-figure-drawio 负责, 不在此列)"
    PASS=false
  else
    echo "✅ FIGURE_MANIFEST 数据图全部产出: $TOTAL_EXPECTED 张(流程/架构图归 paper-figure-drawio)"
  fi
elif [ "$MANIFEST_RC" = "2" ]; then
  # 没有 MANIFEST 时退回旧的宽松检查
  PLAN_HAS_FIG=$(grep -E '^\s*-?\s*fig_|图表清单|figures/fig_' PAPER_PLAN.md PROBLEM_ANALYSIS.md TOPIC_PLAN.md 2>/dev/null | wc -l)
  if [ "$TOTAL" -ge 1 ]; then
    echo "✅ figures/fig_*.png/pdf ($TOTAL) [no FIGURE_MANIFEST, weak check]"
  elif [ "$PLAN_HAS_FIG" -eq 0 ]; then
    echo "✓ 规划无图表, 创建占位 latex_includes.tex"
    touch figures/latex_includes.tex
  else
    echo "❌ 规划要求图表但未生成"
    PASS=false
  fi
fi

# 半完成状态检测: 数据备好但没画图
HAS_PLOT_DATA=$([ -f figures/_plot_data.json ] && echo 1 || echo 0)
HAS_GEN_FIG=$(ls figures/gen_fig_*.py 2>/dev/null | wc -l)
HAS_PREP_DATA=$(ls figures/prep_plot_data.py figures/prep_*.py 2>/dev/null | wc -l)
if [ "$HAS_PLOT_DATA" -eq 1 ] && [ "$HAS_GEN_FIG" -eq 0 ]; then
  echo "❌ 半完成: _plot_data.json 存在但 gen_fig_*.py 全无 (备好食材没下锅)"
  PASS=false
fi
if [ "$HAS_PREP_DATA" -ge 1 ] && [ "$HAS_GEN_FIG" -eq 0 ]; then
  echo "❌ 半完成: prep_plot_data.py 存在但 gen_fig_*.py 全无 (数据准备完没画图)"
  PASS=false
fi

MODE=$(grep -q "Word（.docx）\|docx mode" CLAUDE.md 2>/dev/null && echo docx || echo pdf)
if [ "$MODE" = "pdf" ] && [ ! -f figures/latex_includes.tex ]; then
    touch figures/latex_includes.tex
fi
[ "$PASS" != true ] && echo "⛔ Output verification FAILED — must complete before ending"
```

## Workflow

### Step 0: 恢复检查（断线重跑必读）

⛔ **本步骤可能因为断线/手动重跑被多次启动**。每次启动前**必须**先扫描已有产物 + **按 FIGURE_MANIFEST 对账**：

```bash
echo "=== 工作区扫描 ==="
HAS_PNG=$(ls figures/fig_*.png 2>/dev/null | wc -l)
HAS_PDF=$(ls figures/fig_*.pdf 2>/dev/null | wc -l)
HAS_TIKZ=$(ls figures/tikz_*.pdf 2>/dev/null | wc -l)
HAS_DRAWIO=$(ls figures/fig_*.drawio 2>/dev/null | wc -l)
HAS_GEN_FIG=$(ls figures/gen_fig_*.py 2>/dev/null | wc -l)
HAS_PLOT_DATA=$([ -f figures/_plot_data.json ] && echo 1 || echo 0)
HAS_PREP_DATA=$(ls figures/prep_plot_data.py figures/prep_*.py 2>/dev/null | wc -l)
HAS_INCLUDES=$([ -f figures/latex_includes.tex ] && wc -c < figures/latex_includes.tex || echo 0)
TOTAL_FIG=$(find figures -maxdepth 1 -type f -size +0c \( -name 'fig_*.png' -o -name 'fig_*.pdf' -o -name 'fig_*.svg' \) | sed -E 's/\.[^.]+$//' | sort -u | wc -l)
echo "  fig_*.png: $HAS_PNG, fig_*.pdf: $HAS_PDF, tikz_*.pdf: $HAS_TIKZ, fig_*.drawio: $HAS_DRAWIO"
echo "  gen_fig_*.py: $HAS_GEN_FIG, prep_*.py: $HAS_PREP_DATA, _plot_data.json: $HAS_PLOT_DATA"
echo "  latex_includes.tex: $HAS_INCLUDES bytes"
```

#### ⛔ FIGURE_MANIFEST 对账（必须跑）

```bash
echo ""
echo "=== FIGURE_MANIFEST 对账 ==="
# 规划图名一律用 _utils/figure_manifest.py 取，与后台对账同一口径（按 manifest 章节标题归类，
# 没有规范章节时按图名前缀兜底）；不要再用 grep 数"含 fig_ 的行"估算张数。
EXPECTED_FIGS=$(python _utils/figure_manifest.py 2>/dev/null); MANIFEST_RC=$?; EXPECTED_FIGS=${EXPECTED_FIGS//$'\r'/}
DRAWIO_FIGS=$(python _utils/figure_manifest.py --drawio 2>/dev/null); DRAWIO_FIGS=${DRAWIO_FIGS//$'\r'/}
[ -f _utils/figure_manifest.py ] || MANIFEST_RC=127

if [ "$MANIFEST_RC" = "2" ]; then
  echo "⚠ 没找到 FIGURE_MANIFEST 区块 (PROBLEM_ANALYSIS.md / PAPER_PLAN.md / MODELING_REPORT.md / TOPIC_PLAN.md 都不含)"
  echo "  上游没产出图表清单：按规划文档里点名的图逐个画，后台只做宽松检查"
elif [ "$MANIFEST_RC" != "0" ]; then
  echo "❌ 规划图名读取没跑成（_utils/figure_manifest.py 缺失或出错，退出码 $MANIFEST_RC）：停止并报告"
else
  echo "✅ 找到 FIGURE_MANIFEST（与后台对账同一口径）"
  echo "  规划数据图(本步骤负责)："
  echo "$EXPECTED_FIGS" | grep . | sed 's/^/    /'
  [ -n "$(echo "$DRAWIO_FIGS" | grep .)" ] && { echo "  流程/架构图(由 paper-figure-drawio 负责, 本步骤不检查)："; echo "$DRAWIO_FIGS" | grep . | sed 's/^/    /'; }

  # 按图名核对非空渲染文件。同一图的多种扩展名只算一次。
  MISSING_FIGS=""; SKIPPED_FIGS=""
  for name in $EXPECTED_FIGS; do
    if [ -s "figures/$name.png" ] || [ -s "figures/$name.pdf" ] || [ -s "figures/$name.svg" ]; then
      :
    elif grep -q "\"$name\"" figures/FIGURE_SKIPPED.json 2>/dev/null && grep -q "$name" UPSTREAM_ISSUES.md 2>/dev/null; then
      SKIPPED_FIGS="$SKIPPED_FIGS $name"   # 已登记上游缺数据（后台另核 reason/missing 与数量上限）
    else
      MISSING_FIGS="$MISSING_FIGS $name"
    fi
  done
  [ -n "$SKIPPED_FIGS" ] && echo "  ⏭ 登记为上游缺数据、画不出:$SKIPPED_FIGS"
  MISSING_COUNT=$(echo "$MISSING_FIGS" | wc -w)
  TOTAL_EXPECTED=$(echo "$EXPECTED_FIGS" | grep -c . )
  echo ""
  echo "  数据图规划: $TOTAL_EXPECTED 张, 已产出: $((TOTAL_EXPECTED - MISSING_COUNT)) 张, 缺失: $MISSING_COUNT 张"
  if [ "$MISSING_COUNT" -gt 0 ]; then
    echo "  ❌ 缺失的数据图:"
    for m in $MISSING_FIGS; do echo "    - $m"; done
    echo ""
    echo "  ⛔ 必须把上面所有缺失的数据图都生成出来才能结束本步骤(流程/架构图不在此列)."
  else
    echo "  ✅ 数据图全部产出(流程/架构图归 paper-figure-drawio)"
  fi
fi
```

**根据扫描结果决定行动**：

| 状态 | 行动 |
|---|---|
| FIGURE_MANIFEST 对账显示 **MISSING_COUNT > 0** | ⛔⛔⛔ **逐张补齐**：每个缺失的 `fig_xxx` 必须按其在规划文档里的描述去生成。`fig_flow_q*` / `fig_roadmap` / `fig_pipeline` 等 drawio 类的 → 调 paper-figure-drawio；`tikz_*` → 调 TikZ 子流程；其余数据图 → Step 3 写 `gen_fig_xxx.py` 执行画图 |
| **`_plot_data.json` 存在 + `gen_fig_*.py` 计数为 0** | ⛔ **半完成状态！数据备好了但没画图！** 必须从 Step 3 开始为每组数据生成 `gen_fig_*.py` 真正画出 PNG/PDF。**禁止跳到 Step 9 自我安慰** |
| `gen_fig_*.py` 数 < `_plot_data.json` 里的数据组数 | **数据有 N 组但只画了 M 张**，必须补齐缺失的 gen_fig 脚本 |
| `TOTAL_FIG < PLAN_FIG_COUNT` 且 `gen_fig_*.py == 0` | **图全是 drawio 流程图，缺核心数据图**。检查 `figures/*.json` 数据，写 gen_fig 脚本补齐 |
| MANIFEST 全部产出 + latex_includes.tex 存在 | **跳到 Step 9 验证**，验证通过即完成 |
| latex_includes.tex 缺失但图都在 | **只生成 Step 6 的 latex_includes.tex** |
| 啥都没有 | 从 Step 1 开始 |

⛔⛔⛔ **半完成自检（最容易跳过）**：

如果你看到工作区有以下任一组合，**绝对不允许结束**：

1. FIGURE_MANIFEST 规划了 N 张但实际产出 < N → **少一张都不行**
2. `figures/_plot_data.json` 存在 但 `figures/gen_fig_*.py` 不存在 → 「备好食材没下锅」
3. `figures/*_results.json` ≥ 1 个 但 `figures/fig_*.png/pdf` 全是 drawio 流程图 → 「核心数据图没生成」
4. `prep_plot_data.py` 存在但 `gen_fig_*.py` 不存在 → 「数据准备完没真正画图」

碰到上述任意一种 → **跳到 Step 3 强制为每组数据生成 gen_fig 脚本，逐个执行产出 PNG/PDF**。
不允许靠"我已经有图了"来糊弄过去 — 数据图和流程图是两种东西，缺一不可。

**⛔ 参数密集型题目必跑（题面参数 ≥ 20 时）：图脚本审计**

```bash
# Step 4 末尾：检查图标签单位 / 图例与 facts 实体名匹配 / 图脚本数据来源
# ⛔ 先判文件存在再跑：不能写成 `[ -f ... ] && python|tee` 后取 $?——
#   ①有 `| tee` 时 $? 取的是 tee 的码(恒0)，会吞掉 facts_audit 的 FAIL；
#   ②文件不存在时 `&&` 短路，$? 会取到 `[ -f ]` 的 1 → 误判"审计失败"。
if [ -f PROBLEM_FACTS.json ]; then
    python _utils/facts_audit.py --stage figure
    FIG_RC=$?   # 报告由脚本自己写进 AUDIT_REPORT.md；不要 tee（会把输出混进报告）
else
    FIG_RC=0                  # 无 PROBLEM_FACTS.json(非参数密集题) → 跳过图脚本审计,不误判失败
fi
if [ "$FIG_RC" = "1" ]; then
    echo "⛔ 图脚本审计失败：xlabel/ylabel 缺单位、图例与 facts 实体名不匹配、或脚本未从 JSON 读数据。请修正后重新跑。"
elif [ "$FIG_RC" != "0" ] && [ "$FIG_RC" != "2" ]; then
    echo "⛔ facts_audit 没有正常运行（退出码 $FIG_RC）：先排查（脚本缺失/解释器不可用），不能当作通过"
fi
```

**为什么 Step 4 也要审**：
- xlabel `"时间(s)"` 实际是分钟 → AI 长上下文里很容易蒙混过去
- 图例 `"无人机A"` 但 facts.weapons 里只有 `red_drone_1` → 实体名错位
- `plt.plot([0,5,10], [1.2,3.4,5.6])` 硬编码数据而不是读 JSON

⛔ **铁律**：
- **已有 `figures/fig_*.png/pdf` 不要重画**（覆盖会让审稿人看到的图变了）
- **已有的 `figures/TABLE_*.md/tex` 不要重写**（数据已固化）
- 只补缺失的图 / 表
- **架构/流程图不能替代数据结果图**：技术路线图（按已确认的 `diagram_engine`，如 HTML/DrawIO/TikZ）与**数据结果图（matplotlib `gen_fig`）**职责不同；是否额外画子问题求解流程图以 `FIGURE_MANIFEST` 规划为准，不强制每问必画流程图
- **规划了几张就必须画几张**：FIGURE_MANIFEST 是合同，少一张就是违约。唯一例外是下面"上游缺数据确实画不出"的登记，**不能为了凑数编造数据或画示意图冒充**
- ⛔⛔ **本步只画图，不改上游、不重算结果**：`code/`、`figures/*_results.json`、`figures/all_results.json`、`output/`、`RESULTS.md`、`MODELING_REPORT.md`、`PROBLEM_ANALYSIS.md` 对本步只读，不重跑 `code/*.py` 求解（后台守卫会拒绝写入，漏网的改动在每次运行结束时被还原）。
  - 画某张图缺数据：写新的补充脚本（如 `figures/supp_*.py`）只读现有结果/原始数据做派生计算，输出到新文件（如 `figures/supp_*.json`），并在 FIGURE_REPORT.md 写明来源；派生计算不能替代上游求解（不重新优化、不重新标定）。
  - 发现上游结果本身有问题（数值矛盾、违反约束、RESULTS.md 与 JSON 对不上）：写进 `UPSTREAM_ISSUES.md`（问题、证据、影响哪一问、哪些图受影响），然后**按现有 JSON 画完本步的图**，不要自行修正上游。这属于合同的正当例外：确实画不出的图，写进 `figures/FIGURE_SKIPPED.json`——`{"skipped": [{"name": "fig_xxx", "reason": "<为什么画不出>", "missing": "<缺哪个文件/字段/哪一问的结果>"}]}`——并在 `UPSTREAM_ISSUES.md` 里写明这张图缺什么（同时在 FIGURE_REPORT.md 标"缺数据"）。后台对账认这份登记，但最多只能跳过规划数据图的一半（至少可跳 1 张）；缺得更多说明上游结果有大缺口，要先回上游补齐。不要为了凑图去重算。`MODELING_REPORT.md` 的「图表调整」写明对应方法已降为交叉验证/备选、正文不展开的规划图，也按这个格式登记后不画（reason 写"对应方法已降为交叉验证/备选"，missing 写报告里的章节）。

### Step 1: Read paper structure + data discovery

1. Read the full style guide (color schemes + figure selection decision table + anti-patterns + DrawIO/TikZ color schemes — all in one file):
```bash
# ⛔ 直接 cat 整个 figure_style_guide.md (~50KB) 容易把 context 顶到上限触发 thrashing
# 改用 head 取前 1500 行的核心规则部分; 需要更细规则时再 grep 或 Read 工具按需读
(cat _utils/figure_style_guide.md 2>/dev/null || cat skills/shared-scripts/figure_style_guide.md) | head -1500
```
2. Scan recipe file headings to know what templates are available:
```bash
echo "=== Advanced ==="
(cat _utils/figure_recipes_advanced.md 2>/dev/null || cat skills/shared-scripts/figure_recipes_advanced.md 2>/dev/null) | grep '^## '
echo "=== Basic ==="
(cat _utils/figure_recipes_basic.md 2>/dev/null || cat skills/shared-scripts/figure_recipes_basic.md 2>/dev/null) | grep '^## '
echo "=== Academic ==="
(cat _utils/figure_recipes_academic.md 2>/dev/null || cat skills/shared-scripts/figure_recipes_academic.md 2>/dev/null) | grep '^## '
echo "=== Competition ==="
(cat _utils/figure_recipes_competition.md 2>/dev/null || cat skills/shared-scripts/figure_recipes_competition.md 2>/dev/null) | grep '^## '
echo "=== Empirical ==="
(cat _utils/figure_recipes_empirical.md 2>/dev/null || cat skills/shared-scripts/figure_recipes_empirical.md 2>/dev/null) | grep '^## '
echo "=== Basic (fallback only) ==="
(cat _utils/figure_recipes_basic.md 2>/dev/null || cat skills/shared-scripts/figure_recipes_basic.md 2>/dev/null) | grep '^## '
```
3. **⛔ MANDATORY: Extract the COMPLETE figure plan from planning docs.** Read ALL planning docs and extract every planned figure/table into a numbered checklist:
```bash
echo "=== Extracting figure plan (head -800 each, 防 thrashing) ==="
for plan in PAPER_PLAN.md PROBLEM_ANALYSIS.md TOPIC_PLAN.md MODELING_REPORT.md; do
    [ -f "$plan" ] || continue
    echo "--- $plan ---"
    head -800 "$plan"
done
# ⛔ 对完整规划用 Read 工具按需读, 不要 cat 全文.
# FIGURE_MANIFEST 区块的图列表可以用这个精确提取:
for plan in PROBLEM_ANALYSIS.md PAPER_PLAN.md MODELING_REPORT.md TOPIC_PLAN.md; do
    [ -f "$plan" ] || continue
    awk '/<!-- BEGIN FIGURE_MANIFEST -->/,/<!-- END FIGURE_MANIFEST -->/' "$plan" 2>/dev/null
done
```
After reading, output a **FIGURE PLAN CHECKLIST** like this (you MUST produce this before proceeding):
```
FIGURE PLAN CHECKLIST (from planning docs):
[ ] 1. fig_xxx — Descriptive stats distribution (Rain Cloud) — data: results.json
[ ] 2. fig_yyy — Model comparison radar (Radar) — data: results.json
[ ] 3. fig_zzz — Regression coefficient forest plot (Forest Plot) — data: results.json
[ ] 4. TABLE_desc — Descriptive statistics table — data: results.json
[ ] 5. TABLE_reg — Regression results table — data: results.json
[ ] 6. drawio_roadmap — Technical roadmap (DrawIO)
Total planned: 6 figures + 2 tables + 1 DrawIO
```
**Every item in the plan MUST appear in this checklist. If the plan says "12 figures", the checklist must have 12 entries.**

统计建模（规划文档是 TOPIC_PLAN.md）：先读 `RESULTS.md` 的"## 图表数据对照"，每张规划数据图的数据来源（文件::字段）都登记在那里——描述统计/相关性图用 `figures/descriptive_stats.json`，结果图用 `figures/problem_N_results.json` 的 `plot_data` 或结果字段（第 N 个研究问题对应 problem_N）。用了模拟数据的，图里不另加说明文字，由正文交代。

3.5. **⛔ JSON 数据完整性检查（确保数据能支撑所有图表）：**
```bash
echo "=== JSON 数据完整性检查 ==="
if [ -f figures/all_results.json ]; then
    python -c "
import json
with open('figures/all_results.json', 'r', encoding='utf-8') as f:
    data = json.load(f)
# 列出所有顶层 key
keys = list(data.keys()) if isinstance(data, dict) else [f'[{i}]' for i in range(min(len(data), 10))]
print(f'JSON 顶层 key ({len(keys)} 个): {keys}')
# 检查是否有空值
def check_empty(obj, path=''):
    issues = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if v is None or v == '' or v == []:
                issues.append(f'{path}.{k} 为空')
            else:
                issues.extend(check_empty(v, f'{path}.{k}'))
    elif isinstance(obj, list) and len(obj) == 0:
        issues.append(f'{path} 为空列表')
    return issues
issues = check_empty(data)
if issues:
    print(f'⚠ 发现 {len(issues)} 个空值:')
    for i in issues[:5]:
        print(f'  - {i}')
else:
    print('✅ JSON 数据无空值')
" 2>/dev/null
else
    echo "⚠ figures/all_results.json 不存在，图表将缺少数据支撑"
fi
# 检查各子问题的结果文件
for f in figures/problem_*_results.json; do
    [ -f "$f" ] && echo "✅ $(basename $f) 存在" || true
done
```

4. Scan data files (`user_data/` > `figures/` > root). **⛔ 不要 `cat` 或 `print()` 整个 JSON 文件——大 JSON 会撑爆上下文。** 只用以下方式扫描：
```bash
ls -la figures/*.json 2>/dev/null
python -c "
import json, os
def summarize(v, depth=0):
    if isinstance(v, list):
        n = len(v)
        nulls = sum(1 for x in v if x is None)
        nums = [x for x in v if isinstance(x, (int,float)) and x is not None]
        if nums:
            return f'list[{n}] nulls={nulls} range=[{min(nums):.4g}, {max(nums):.4g}] sample={v[:3]}'
        elif v and isinstance(v[0], dict):
            return f'list[{n}] of dict, keys={list(v[0].keys())[:8]}'
        return f'list[{n}] sample={str(v[:3])[:100]}'
    elif isinstance(v, dict) and depth < 2:
        items = []
        for k2, v2 in list(v.items())[:6]:
            items.append(f'{k2}: {summarize(v2, depth+1)}')
        return 'dict{' + ', '.join(items) + '}'
    return f'{type(v).__name__}={str(v)[:60]}'

for f in sorted(os.listdir('figures')):
    if not f.endswith('.json'): continue
    sz = os.path.getsize(f'figures/{f}')
    with open(f'figures/{f}', encoding='utf-8') as fh: d = json.load(fh)
    print(f'\n=== {f} ({sz//1024}KB) ===')
    if isinstance(d, dict):
        for k, v in list(d.items())[:10]:
            print(f'  {k}: {summarize(v)}')
    elif isinstance(d, list):
        print(f'  {summarize(d)}')
"
```

Every figure in the confirmed plan must be generated without falling short; do NOT generate arbitrary extra figures outside the plan (generate multi-type variants under `figures/_variants/<name>/` only for stems whose effective variant count exceeds one).

<supplement_mode>
For resumed projects, compare the confirmed manifest with the actual rendering and selection records. Reuse valid final files. Resolve any missing data and redraw only the affected items. Handle structure diagrams with the approved engine. When producing LaTeX, update `latex_includes.tex` once per planned final figure, excluding alternatives, superseded files and duplicate formats.

For new projects, draw only the planned figures from verified results.
</supplement_mode>

### Step 1.5 处理计划内的概念图和场景图

所有赛制均按已确认的清单制作。结构图由选定的 `diagram_engine` 负责，精确几何与数据由本地程序绘制。没有计划内的概念图或场景图时直接进入 Step 2。

**1. 严格遵循授权与本地配置（绝不索要密钥、未授权绝不调用外部生图 API）：**

- 先核对 `.mh/writing_spec.json` 中的 `intake.ai_diagram_opt_in` 与 `mma config list`（MCP `get_credential_guide`）中 `[image]` 配置状态。
- **仅当** `ai_diagram_opt_in == "external_if_configured"` **且**本机 `~/.mathagent/config.toml` 已配置 `[image]` 凭据时，才允许为**概念/场景/3D 无字底图**调用 `mma figure gen-image`（`gpt_image.py`）；**严禁用于画任何定量数据图，也绝不要求用户在聊天中粘贴 API Key**。
- 用户选择离线或 `[image]` 未配置时，直接使用本地矢量方案绘制清单内的概念图，跳过以下外部生图步骤。

```bash
# Python 路径：优先使用 mma python（内置科学计算运行库）
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
echo "GPT_IMAGE check: inspect .mh/writing_spec.json (ai_diagram_opt_in) and mma config list before calling"
```

**2. Determine language:**
```bash
GPTIMG_LANG=$(mma python -c 'import json; s=json.load(open(".mh/writing_spec.json",encoding="utf-8")); lang=s["intake"]["figure_language"]; print(s["language"] if lang=="follow_preset" else lang)')
echo "GPT Image language: $GPTIMG_LANG"
```

**3. Read ALL upstream documents to understand the FINAL methods and results:**
```bash
echo "=== Reading upstream docs for GPT Image prompt construction ==="
cat PROBLEM_ANALYSIS.md 2>/dev/null | head -500
cat MODELING_REPORT.md 2>/dev/null | head -500
cat RESULTS.md 2>/dev/null | head -200
```

**4. Read the GPT Image plan from PROBLEM_ANALYSIS.md:**
```bash
grep -A 30 'GPT Image' PROBLEM_ANALYSIS.md 2>/dev/null
```

**5. For each planned conceptual/scene diagram (ONLY when `ai_diagram_opt_in == "external_if_configured"` and `[image]` is configured), construct a prompt and call the tool:**

执行规则：
1. 若 `ai_diagram_opt_in == "offline_vector"` 或 `[image]` 未配置：直接走离线矢量替代方案（HTML/DrawIO/TikZ/Matplotlib），不调用外部 API。
2. 已授权且已配置时，每张确认过的概念图按计划发起一次生图调用。服务不可用时记录失败原因，使用本地矢量工具完成同一张图。

Claude must construct the prompt BASED ON THE FINAL methods/results from MODELING_REPORT.md (not the initial plan — methods may have changed during modeling/coding). Only write the core scene/layout/content description — language adaptation, style guidelines, and safety rules are automatically injected by the tool.

**⛔ 提示词越简洁，GPT Image 发挥越好。只描述场景和元素，不要写死颜色和布局细节。**

本节仅处理计划内的场景图与概念图。分层 3D 底图保持无字，箭头和图例在本地叠加。

<gpt_image_prompt_templates>

#### 场景示意图 (fig_scene.png)

仅适用于有具体物理/工程空间场景的赛题（光学、无人机、传感器、交通、热传导等）。
纯数据/统计类赛题不需要。

Claude 根据赛题自由构造 prompt，参考格式：

```
生成一张学术论文插图风格的{场景名}示意图。
{俯视/侧视/3D等距}视角。
画面包含：{元素1}、{元素2}、{元素3}。
用虚线箭头表示{某种关系/流向}，用不同颜色区分{不同类别}。
包含图例说明各颜色含义。
```

⛔ 约束：
- 不超过 6 个视觉元素
- 不生成真人面孔/肖像——需要人物时用抽象图标
- 必须包含图例框解释颜色含义
- 尺寸标注用数学变量（R, H, L）不用具体数字

</gpt_image_prompt_templates>

**6. 仅在以上条件满足时执行**

```bash
# 示例仅适用于已规划并获授权的场景图。替换提示词和图名，避免上传原始数据。
mma figure gen-image --workspace . --prompt "学术场景示意图，展示题目对象之间的空间关系" \
  --output figures/fig_scene.png --lang "$GPTIMG_LANG" --aspect-ratio 16:9
```

**7. 复核输出**

- 核对返回状态、图像内容、清晰度、图中文字与图表清单。仅保留符合要求的定稿，按用户选定的格式交付。
- 生成失败时，为该清单项使用本地矢量方案。不得以失败为由重发付费请求、生成多套备选图或更改其他图的引擎。

### Step 2: Figure type decisions

For each approved figure, review its evidence role. If reference materials are enabled, consult `mma recipe search` or `search_figure_recipes` for implementation examples.

1. Identify the data characteristic (e.g., "3 methods × 4 metrics comparison")
2. Use only the approved chart types and layouts. Consult local recipes for implementation details when the user allows references.
3. With `figure_types=["auto"]`, pick the representation that best explains the comparison. For a named target with several explicit types, render exactly those types, one per numbered variant.
4. Comparable experiments may reuse the same chart type and visual encoding. Vary structure only when the scientific relationship changes; do not impose a chart-type quota.
5. Read the full code example from the matched recipe file.
6. Preserve the user-selected project palette; otherwise use the workspace-stable default palette.

Use the recipe library to find a suitable representation, not to maximize novelty. A clear line or bar chart is valid; more complex types are appropriate only when they reveal a relationship the simpler view misses.

Reference `_utils/figure_exemplars.md` for figure distribution examples by paper type. Decide count and placement autonomously.

### Step 2.5: Detailed figure type planning (variety check)

For each planned figure, create a Figure Type Audit Table. The "Chosen Type" should be your autonomous choice from the full recipe library — the examples below are just illustrations, not fixed recommendations:

```
| # | Data Description | Chosen Type | Why | Recipe Ref |
|---|-----------------|-------------|-----|------------|
| 1 | 4 methods × 3 metrics | (your choice from library) | (your reasoning) | (recipe #) |
| 2 | ablation results | (your choice) | | |
| 3 | feature importance | (your choice) | | |
| ... | ... | ... | ... | ... |
```

**Communication check**: every planned figure must answer a distinct question or support a necessary comparison. Merge redundant evidence where appropriate, but retain consistent chart types for comparable experiments. Do not replace a scientifically suitable chart solely to reach a variety quota.

### Step 3: Generate figure scripts

One `gen_fig_xxx.py` script per figure, executed from workspace root. Each script starts with `_utils` initialization and `setup_style()` call.

**MANDATORY**: Before writing each script, you MUST extract the matched recipe code using `get_recipe.py`. Copy its **structural chart grammar** as the starting point, then adapt it to the actual data. Do NOT write figure scripts from scratch. A recipe is a layout/type reference, not a decoration quota: gradient fills, KDE backgrounds, annotation boxes and layered effects are kept only when they encode data or materially improve comparison. Delete decorative layers that do not change what the reader can infer.

**⛔ Subfigure 组合图实现（当 FIGURE_MANIFEST 标了 `[2-panel]` / `[4-panel]`）**：

读 MANIFEST 时识别 panel 标注，生成的 PDF 内部已包含多 panel：

```python
# 例：fig_q2_residual_diag [4-panel]  → 用 plt.subplots(2, 2)
from _utils.plot_utils import set_paper_placement
fig, axes = plt.subplots(2, 2, figsize=(5.7, 5.6), layout='constrained')
set_paper_placement(fig)  # 示例尺寸，不是固定模板；最终宽度未知时沿用插图分档
# 每个 subplot 加 (a)(b)(c)(d) 标签（短标签紧贴左上角）
for i, ax in enumerate(axes.flat):
    ax.set_title(f'({chr(97+i)})', fontsize=11, fontweight='bold', loc='left', pad=3)
# (a) Q-Q 图
axes[0,0].scatter(theoretical, sample, ...); axes[0,0].set_xlabel('理论分位数')
# (b) 残差-拟合
axes[0,1].scatter(fitted, resid, ...)
# (c) 直方图
axes[1,0].hist(resid, bins=30)
# (d) 残差-时间
axes[1,1].plot(time, resid)
save_fig(fig, 'figures/fig_q2_residual_diag.pdf')

# 例：fig_q3_method_cmp [2-panel]  → 用 plt.subplots(1, 2)
fig, axes = plt.subplots(1, 2, figsize=(6.4, 3.0), layout='constrained')
set_paper_placement(fig)  # 若已知最终插入尺寸，传入真实 width_fraction/textwidth_in
axes[0].plot(iters, ga_obj, label='GA'); axes[0].set_title('(a)', loc='left')
axes[1].bar(method_names, measured_objectives); axes[1].set_title('(b)', loc='left')
# measured_objectives 必须读取真实结果；不要复制示例数值作为论文结果
save_fig(fig, 'figures/fig_q3_method_cmp.pdf')
```

**关键点**：
- multi-panel 在**单个 PDF 内**实现（不是写两张 PDF），下游 LaTeX 用一个 `\includegraphics` 引用即可
- 通常将相关内容组织为 2–4 个 panel，但不把数量或上述 `figsize` 当硬模板。按真实插入宽度反算字号；
  图例、色条和必要数值列在 GridSpec 中预留独立区域。布局与字号确定后，按最终 PDF/Word 尺寸检查。
- panel 拥挤时先移动解释性文字、调整行列或拆图；类别行过密可增加高度并检查页面高度上限。
  不得仅放大原生宽度后让论文再缩回去，也不得删除真实数据、误差范围或必要的比较。
- 只有各 panel 的坐标含义、单位与范围一致时才共享标签/刻度，允许只在外侧标注；
  含义不同的面板必须分别标明，不能为了省空间把残差、时间、分位数等不同轴混成一个标签。
- 每 panel 内部小标题 `(a) (b)` 短标签，用 `loc='left'` 紧贴左上
- panel 标题只写 `(a)` / `(b)` 或极短名称；检验目的、口径和结论留给论文中图前后的正文，caption 只写简短图名
- save_fig 文件名仍按 MANIFEST 名（`fig_xxx.pdf` 单文件），LaTeX 引用时整张图作为 `\includegraphics`

**★★ 第一步就把本题用到的配方【一次全预取】到一个文件**（强烈建议，别逐张取）。
实测教训：逐张取要跑十几次命令，嫌麻烦就容易跳过，然后凭印象硬写——规划写着"等高线图
(competition #14)"，凭印象写出来成了横向条形图，进阶图型全退化成 plot/bar/scatter。
下面一条命令解决，之后写每张图只要翻这一个文件：

```bash
# 从规划里自动抓出所有配方号，一次全取到 _utils/RECIPES_FOR_THIS_PAPER.md
PLAN=""; for pf in PROBLEM_ANALYSIS.md TOPIC_PLAN.md PAPER_PLAN.md; do
    [ -f "$pf" ] && PLAN="$PLAN $pf"
done
PYTHON=""; for _c in "$MH_PYTHON" python python3; do
    [ -z "$_c" ] && continue; command -v "$_c" >/dev/null 2>&1 && PYTHON="$_c" && break
done
grep -ohE '\((basic|advanced|empirical|competition|academic)[[:space:]]*#[[:space:]]*[0-9]+\)' $PLAN 2>/dev/null \
  | tr -d '()' | sed 's/#[[:space:]]*/ /' | tr -s ' ' | sort -u \
  | while read -r cat num; do
        echo "########## $cat #$num ##########"
        "$PYTHON" _utils/get_recipe.py "$cat" "$num" 2>/dev/null \
            || "$PYTHON" skills/shared-scripts/get_recipe.py "$cat" "$num" 2>/dev/null
        echo
    done > _utils/RECIPES_FOR_THIS_PAPER.md
echo "已预取 $(grep -c '^##########' _utils/RECIPES_FOR_THIS_PAPER.md 2>/dev/null || echo 0) 个配方 → _utils/RECIPES_FOR_THIS_PAPER.md"
wc -c _utils/RECIPES_FOR_THIS_PAPER.md 2>/dev/null
```

单独补取某个配方（预取漏了或临时改图型时）：

```bash
python _utils/get_recipe.py competition 14   # 等高线图
python _utils/get_recipe.py advanced 1       # 棒棒糖图
```

**⛔ For EVERY figure script you write, the workflow is:**
1. Read the plan entry: `fig_xxx — 图表类型 (category #N)`
2. **翻 `_utils/RECIPES_FOR_THIS_PAPER.md` 找到 `category #N` 那一段**（已预取好；漏了才单独 `get_recipe.py`）
3. Copy the recipe code as starting point
4. Replace demo data with actual data from `figures/*.json`
5. Save as `figures/gen_fig_xxx.py`

⛔⛔ **规划写了什么图型，就必须画出那个图型**——这是对规划的硬合同。规划写"等高线/响应面"
就必须出现 `contourf`/`contour`，写"棒棒糖"就必须是 `hlines`+`scatter` 或 `barh`，写"热力图"
就必须有对应的矩阵色彩编码（`draw_vector_heatmap` / `imshow` / `pcolormesh` 均可）。**凭印象退化成 plot/bar/scatter 是最常见的质量塌方**，
Step 4 自检会逐图对账并报出不一致。图型确实不适合本题数据时，**先改规划再改图**，不要闷头画别的。

**Skip this = ugly figures with wrong colors and no styling. The quality gate WILL reject them.**

If you skip this step and generate a figure with an unsuitable chart type, default styling, unreadable labels or unverified layout, the figure will be rejected in Step 4 self-check. A clean figure with no free annotation is fully acceptable when axes and legend identify the data and the paper body explains the finding.

<script_template>
**Script template**. Read `intake.figure_format` before plotting. Use `save_fig` with the workspace format policy. For a selected variant target, save under the numbered candidate path until the user picks one.

```python
import os, sys, shutil
os.makedirs('_utils', exist_ok=True)
for src in ['plot_utils.py']:
    for search in ['skills/shared-scripts', '../skills/shared-scripts']:
        p = os.path.join(search, src)
        if os.path.isfile(p):
            shutil.copy2(p, f'_utils/{src}')  # copies the Python source file
            break
sys.path.insert(0, '.')  # plain dot only (workspace root), no file suffix
from _utils.plot_utils import setup_style, save_fig, PALETTE
setup_style()  # 遵守工作区显式配色；未指定时使用工作区稳定的默认色板
# 几张图共用的代码（读数据、配色）写成 figures/ 里的模块时：软件自带的 Python 不会把脚本所在目录放进 sys.path，
# 先 sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))) 再 import（10-22 实测：四张图全报 No module named）

# ... figure generation code ...
# Read data from JSON/CSV, never hardcode numbers
# NEVER use cmap='RdYlGn' — use 'coolwarm' or 'YlOrRd' instead. Do NOT use 'RdBu_r' (too dark)
# No plt.title() — captions go in LaTeX only
# ⛔⛔ 图内标注只准「数值」或「短锚点标签」【进退出码，会被拦】：ax.text / ax.annotate。
#    ✅ 纯数值   8188.06 / 45% / 1007 张 / n=30 / $q^*$=0.47 / 45%\n(9/20) / panel 标号 a b c
#    ✅ 短锚点标签（给线/点/区域起名，学术图常规做法）：
#       最优解 / 预算绑定区 / ROI 下限 3.0 / 肘部拐点 $k$=8 / 膝点 $B^\ast\approx$3.2 万元
#       Youden: J=0.42, θ*=0.31 / 加权 R²=0.87 / RMSE=1.2
#       判据：只承担点名/线名/阈值/必要数值，不承担解释。含中文逗号、分号、冒号、
#             句号、问叹号，或括号中藏完整中文解释，直接判为正文句并拦截；
#             cn(...)、panel(...) 等包装函数同样检查，不能绕过。
#    ❌ 结论/因果  全区间贴死下限 → ROI 始终绑定 / 因此最优解取 8 个点 / 加预算无用
#    ❌ 导读       题给 $B$=500000 元 → 在图右
#    ❌ 成段说明   面额 5→50 涨 10 倍\n人均增量 GMV 仅涨 2.3 倍\n…\n（全池均值口径）
#    ❌ 多标签堆叠 最优解 · 收敛区间 · 预算上限 3271 元   ← 单个都放行，堆一起就是文字块
#    分界线：给东西【起名】放行，【下判断】拦掉。阐述与口径写进图前后正文，caption 只留短图名。
#    ⓘ 为什么留放行档：阈值线不说明是什么线、最优点不标是最优点，图就没法读了。
#      实测 17 个工作区 523 处里 335 处（64%）是这类合法标签，一律拦掉会逼 AI 删成残图。
#    figure_check.sh 用 AST 扫描，换 API 绕不过去（fig.text / annotate 一样被扫）。
#    ⛔ 改判据前先跑 `python _utils/figure_text_budget.py --selftest`（56 项）。
#    ⓘ 第二档【限长】：set_xlabel/set_ylabel/set_title/suptitle/legend(title=)/label=/
#      set_xticklabels 允许有文字，但 ≤36 显示宽(≈18 汉字) 且不许有句号分号。
#      ⛔ 图例不能省 —— 少了它读者分不清哪条线是哪条；但也别拿轴标签塞口径说明：
#        ❌ set_xlabel('相对改进百分比 (%，右为更优；误差棒为两端 95% CI 的保守组合)')
#        ✅ set_xlabel('相对改进（%）')   口径写进正文
#      36 是量出来的：真实工作区 set_xlabel n=491 P95=36、label= n=476 P95=24。
#    ⛔ 换 API 绕不过去：plt.text/plt.figtext/AnchoredText/bar_label(labels=)、
#      以及"先赋值给变量再传""列表+循环取值"都在扫描范围内（13 条规避路径已堵）。
#    想说明"这条线是什么"→ 写进图例 label=，图上只留数值：
#      ax.axhline(3.0, ls='--', label='ROI 阈值 3.0')  # 已有图例，无需在线上重复塞字
#    ⛔ fig.text 只用于 panel 编号 —— 实测 25 个工作区 fig.text 中位宽 69（≈35 汉字）、
#      64% 成句，画在画布底部正好压 x 轴标签（实测 44 处）。
#    必要柱顶数值可用 ax.bar_label(bars, fmt='%.2f', padding=2) 生成初始位置；它不检查相邻标签。
#    smart_labels / adjustText 也只是候选避让，不能保证不压线、误差棒或相邻 panel。
#    在坐标范围、布局和最终字号确定后核对真实边界；无净空就改用独立值列、增高或拆图。
#    ⛔ 渲染后的文字框不得压住散点/星号/箭头，也不得骑在柱边界上。柱内标签只有在
#      完整落入柱体且满足对比度时才允许；一半在柱内、一半在柱外必须改为柱外值列或重排。
#    ⛔ 类别轴标签归属于原始行，自动避让不得越过相邻类别的中线。放不下时按顺序：
#      删除正文可解释的次要标注 → 缩成数值/短代号 → 固定数值列 → 增加画布高度；禁止把标签
#      推到上一行或下一行，也禁止用低于印刷线的字号换空间。
#    ⛔ 填充色与文字色必须分工：PALETTE/PALETTE_LIGHT 用于线、柱、区域；
#      普通数字和注释默认用 COLORS['text']。不得因为标签属于某条浅色系列，就把该
#      系列的粉彩色直接给文字；真要保留类别色，先保证它在实际背景上达到 4.5:1。
#      深色块内可用白字，但必须以文字中心所在的真实块为背景判断，不能只按整张图白底判断。
#    ⛔ 别只指望引擎兜底：保存钩子会处理明显的文字/曲线穿越与低对比度，但密集场景
#      仍必须从源头减字、留白并用专用区域；自动避让不得成为把说明段落塞进图内的理由。
#    ★ 砍字不掉分：94 张真实竞赛图核对结论是"差距在多 panel/判据线/不确定性/图型丰富度，
#      不在图内文字多少"。要信息量就加 panel、加判据线、加置信带，不要加字。
#    详见 figure_style_guide「图内文字最小化」三层闸 + 替代路径对照表。
# 默认 LaTeX 模式：save_fig(fig, 'figures/fig_xxx.pdf')
# Word/docx 模式：save_fig(fig, 'figures/fig_xxx.png')  # 自动 350 DPI 防中文糊
```

**★ 图多于 5 张时，先建一个 `figures/_figbase.py` 共用引导模块**（实测这是高分图集的共同做法：把样板收敛到一处，几十份脚本不再各写各的，也避免各图指标口径不一致导致论文数字打架）：

```python
# figures/_figbase.py — 各 gen_fig_*.py 统一 from _figbase import ... 
"""数据图公共引导：路径注入 + JSON 载入 + 口径函数。数据一律来自真实产物，不硬编码。"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from _utils.plot_utils import setup_style, save_fig, PALETTE, COLORS, _lighten, smart_labels
setup_style()

def load(name):
    """按 figures/ → output/ 顺序找结果 JSON。"""
    for base in (HERE, os.path.join(ROOT, 'output')):
        p = os.path.join(base, name)
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f: return json.load(f)
    raise FileNotFoundError(name)

P1 = load('problem_1_results.json')      # 按本题实际结果文件调整

def panel(ax, tag):
    """子图角标 (a)(b)(c) — 贴左上，不是整图标题。"""
    ax.set_title(tag, fontsize=11, fontweight='bold', loc='left', pad=3)

# ⛔ 对数轴零值地板：真值为 0 时用它占位并单独标注，禁止静默丢点（log 轴会把 0 悄悄扔掉）。
#    ⛔ 地板必须【按各图真实数据下界现算】，不要写死一个极小常量！写死 1e-18 会把对数轴
#    撑到 6+ 个数量级 → 图左边(或下边)一大片纯空白，曲线在那段只是一条平线（实测翻车过）。
#    ⛔ 也不要用写死的 EPS 把"很小的正值"当 0：1e-7 这类真实正值必须按原值画。
#       只有 == 0 的点画到地板上，并在图例/图注写明"值为 0，画在 LOG_FLOOR 处"及个数。
def log_floor(vals):
    """数据驱动的地板：最小正值的 1/10（低一个数量级，和真实数据分得开、又不撑大轴跨）。"""
    import numpy as np
    real = np.asarray(vals, float)
    real = real[np.isfinite(real) & (real > 0)]
    if real.size == 0:
        raise ValueError('没有正值，不适合对数轴（改用线性轴）')
    return real.min() / 10
# 用法：floor = log_floor(v); is_zero = (v == 0); plot_v = np.where(is_zero, floor, v)
#   —— 只有真正的 0 进地板；负值不能上对数轴，先核对口径，不要一并塞到地板

# ⛔ 中文字体缺字兜底：雅黑缺 ⛔✔⚠ 及组合附加符（ν̈ ν̇），PDF 里会渲染成空白方框。
#    凡是来自 JSON 的中文/符号标签，一律过一遍 cn()。
_GLYPH_FIX = (('⇒', '→'), ('≫', r'$\gg$'), ('⛔', '【校核】'), ('✔', '√'), ('⚠', '【注】'))
def cn(s):
    for bad, good in _GLYPH_FIX: s = s.replace(bad, good)
    return s
```

**★ 每个 `gen_fig_*.py` 开头写文件级 docstring**（三引号），注明：本图讲什么 → 每个 panel 是什么 → 数据来源哪个 JSON → 关键数值。这不是形式主义：写的过程会迫使先想清楚"这张图要让读者看到什么"，是"先想再画"和"边画边凑"的分界。有余力时把版式也算一下（如"原生宽 8.2in，正文按 0.98\textwidth 引用 → 缩放约 0.75，最小常规字号上页 ≥8pt"），可提前避免"缩到页面上字看不清"。
</script_template>

**⛔ 地图类图表（中国省级分布图）：**
- 照 `figure_recipes_competition.md` #7 画（`python _utils/get_recipe.py competition 7`）：纯 matplotlib 画省份多边形，不依赖 geopandas；GeoJSON 在 `_utils/china_provinces.geojson`
- **⛔ 中国地图必须完整**：南海诸岛与断续线按同一投影缩小放在右下角小框里，主图不能只取陆地范围把它们裁掉；研究样本外的省级单元（常见为西藏、台湾、港澳）也要画出，用斜线浅灰并在图例说明，不能留白。用 DataV 边界时不要编造审图号
- **⛔ 绝对不要用散点图代替地图！**
- 多年份对比用分面，各面板共用同一套分级与一条色条

**最终插入尺寸驱动布局（默认与 Nature 共用）：**
- 先按论文模板的实际插入宽、高调用 `set_paper_placement`，再设计画布。
  普通数据图可从 6.0 × 3.8in 开始，多面板按信息量调整；这些是起点，不是强制模板。
- 所有常规文字最终印刷不低于 8pt，运行时以 8.25pt 留余量。数学上下标保持正常比例。
  不能靠字号降到 6–7pt 或巨大画布整体缩小来容纳更多文字。
- 信息密集时优先移出图例、缩短非必要标注、加高或重排画布；如必须拆图，保留完整数据与对应关系。
  数据、误差范围、系列顺序和统计含义不得为通过检查而改变。
  ⛔ **多 panel 默认在创建 Figure 时启用 `layout='constrained'`**，并用 GridSpec 给 colorbar、
  公共 legend、长说明各自分配专用行/列；colorbar 必须使用独立 `cax=`，公共 legend 不得用负数
  `bbox_to_anchor` 悬挂在坐标轴外。启用 constrained/compressed layout 后禁止再调用 `tight_layout`
  或 `subplots_adjust`。确需完全手工 GridSpec 时设置 `fig._mh_manual_layout=True`，由调用方承担全部边距。
  **inset 也必须提前预留区域**：仅当主图存在持续空白区时可用 inset；否则用 GridSpec 拆成独立 panel。
  禁止把 inset 直接压在曲线峰值、柱顶数字、图例或坐标轴标签上。
  **覆盖层预算**：同一 panel 的 inset、统计框、图例最多一个留在绘图区内；需要两个及以上时，
  至少一个迁入 GridSpec 专用行/列。边际分布必须是独立 axes，不得作为浮层盖住主图。
  **对数轴防“黑梳子”**：跨多个数量级时次刻度只保留每 decade 的 2、5 两档并隐藏次刻度标签；
  `twinx()` 两侧刻度或注释都密集时拆成上下共享 x 的 panel。不得改变主刻度、范围或数据。
- 类别多时保留完整数据，使用更高的横向布局或语义清晰的小多图。只有研究目的明确要求排名时才用 Top-N，并说明筛选标准、提供完整结果。
- 热力图密集时减少单元格数字标注，保留色条、单位和完整数据；不能以 7pt 小字硬塞所有数字。
- 校验最终 PDF 的真实字号与遮挡，不能仅根据源画布超过某一尺寸判失败。

### Step 4: Self-check + execute

⛔⛔ **MANDATORY: run figure_check.sh BEFORE executing any gen_fig script.** Exit code 0 is required to proceed. Non-zero means CRITICAL violations exist (missing `setup_style`, hardcoded colors, `#1f77b4` matplotlib-default blue, etc.) — fix them and re-run until exit code is 0.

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
    echo "❌ figure_check.sh failed (RC=$RC) — $RC CRITICAL violations must be fixed BEFORE running gen_fig scripts"
    echo "   Common fixes listed below; apply with Edit tool, then re-run figure_check.sh"
    # 不要 exit — 让 AI 继续读后续 fix_patterns 并修复
fi
```

<fix_patterns>
If violations found (especially CRITICAL), fix and re-check before executing:
- CRITICAL missing `setup_style` → add initialization code from script_template above
- Hardcoded color (`color='#XXXXXX'` not from PALETTE/COLORS) → `PALETTE[n]` or `COLORS['up'/'down'/'grid'/'text']`
- Named CSS color (`color='blue'`, `'red'`, `'green'`) → `PALETTE[n]`
- matplotlib default blue `#1f77b4` (and the rest of tab10) → use `PALETTE` (just calling `setup_style()` auto-applies it to all subsequent `ax.bar/plot/scatter` without `color=` arg)
- `plt.title()` → remove (caption in LaTeX only)
- `ax.grid()` → remove (setup_style handles grid)
- `RdYlGn` or `RdYlGn_r` colormap → use `coolwarm` (for diverging) or `YlOrRd` (for sequential). Do NOT use `RdBu_r` (too dark)
- Empty value placeholders → read from data files
- ⛔ **「N 张图的代码没画出规划要求的图型」**（规划写等高线却画成条形图这类）→ 翻
  `_utils/RECIPES_FOR_THIS_PAPER.md` 里对应的 `category #N` 配方，按配方代码重写该图；
  若该图型确实不适合本题数据，**先改规划文档里的图型再改图**，别让规划与产物不一致。
  这是实测中图表质量塌方的首要原因，务必逐条处理完。
</fix_patterns>

**After fixing, re-run figure_check.sh until RC=0. Only then execute the figure scripts.**

**Execute scripts in PARALLEL for speed, then fix any failures serially. 各 `gen_fig_*.py` 相互独立（one script per figure），可并行跑成功路径提速；失败的再逐个串行诊断修复。**

⛔ **并行前必须预热两处竞态源**（否则多进程首次并发会翻车，产出内容不受影响，只防崩）：
1. **预复制 `plot_utils.py`**：每个脚本头都 `shutil.copy2` 复制它到 `_utils/`，多进程同时写同一文件在 Windows 会 `PermissionError`。并行前先复制好一次，把并发写窗口降到最小。
2. **预热 matplotlib 字体缓存**：首次 `import matplotlib.pyplot` 会构建字体缓存，多进程同时首次构建可能损坏缓存。并行前先单进程 import 一次，后续并发只读缓存。

```bash
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python

# ── 预热1：预复制 plot_utils.py（消除并发 copy2 竞态）──
mkdir -p _utils
for _s in skills/shared-scripts ../skills/shared-scripts; do
    [ -f "$_s/plot_utils.py" ] && cp "$_s/plot_utils.py" _utils/plot_utils.py && break
done
# ── 预热2：单进程触发字体缓存构建（后续并发只读不重建）──
$PYTHON -c "import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot" >/dev/null 2>&1

# ── 并行执行（并发限 4，各自 log 到 _tmp/figlogs/，用 exit code 判定最可靠）──
mkdir -p _tmp/figlogs
_n=0
for script in figures/gen_fig*.py; do
    [ -f "$script" ] || continue
    bn=$(basename "$script" .py)
    ( $PYTHON "$script" > "_tmp/figlogs/${bn}.log" 2>&1; echo $? > "_tmp/figlogs/${bn}.rc" ) &
    _n=$((_n+1))
    [ $((_n % 4)) -eq 0 ] && wait     # 每 4 个一批，控并发不拖垮机器
done
wait
[ -d "figures/figures" ] && mv figures/figures/*.pdf figures/ 2>/dev/null

# ── 判定：只认 rc=0 且该脚本自己的 fig 产出（expected_pdf）──
# ⛔ 并行下不能用 `find -newer $script` 兜底：并发跑完后所有图 mtime 都比脚本新，
#    任何 rc=0 脚本都会命中 → 一个 rc=0 却没画出图的脚本会被别人的新 PDF 误判成功。
#    故判定收紧为 rc=0 且 expected_pdf 存在；命名不规范/一脚本多图（expected_pdf 对不上）
#    会被列入待核对，交给下面串行阶段人工核对（不重跑、不误杀）。
FAILED=0; FAILED_LIST=""
for script in figures/gen_fig*.py; do
    [ -f "$script" ] || continue
    bn=$(basename "$script" .py)
    rc=$(cat "_tmp/figlogs/${bn}.rc" 2>/dev/null || echo 1)
    if [ "$rc" = "0" ]; then
        echo "✅ 脚本执行成功，正式产物在清单对账时逐项核验：$script"
    else
        echo "❌ FAILED: $script (exit=$rc) — 见下方日志"
        cat "_tmp/figlogs/${bn}.log"
        FAILED=$((FAILED+1)); FAILED_LIST="$FAILED_LIST $script"
    fi
done
echo ""
echo "=== Summary: $FAILED scripts failed ==="
[ "$FAILED" -gt 0 ] && echo "待处理清单（逐个核对/修复）:$FAILED_LIST"
```

**If FAILED > 0, you MUST 逐个核对处理（先分清是"真失败"还是"一脚本多图命名对不上"）：**
0. 先看执行日志。脚本可以一次生成多张图，输出名也可与脚本名不同。按清单图名与确认格式核对，勿因脚本与图名不同而重复绘图。
1. 若确有报错：Read the error output (ImportError? FileNotFoundError? data issue?)
2. Fix the script (add missing import, fix data path, etc.)
3. Re-run ONLY the failed script: `$PYTHON figures/gen_fig_xxx.py`
4. Verify the PDF exists: `ls -la figures/fig_xxx.pdf`
5. Repeat until all scripts produce PDFs

**Do NOT proceed to Step 5 until every gen_fig_*.py has produced its PDF.**

### Step 4.4: 单图即时检查 + 最终矢量图硬检查（默认执行，不调用模型）

这一步只读取已经生成的 PDF，不消耗模型额度。它按论文中的实际插入宽度反算最终印刷字号，
检查字体嵌入、最终字号、文字互相压盖、文字出界、低对比度及主体被异常大空白带挤开的情况。
**每生成一张就立即检查这一张**，失败则只修这一张，不能让坏图继续出现在工作区或拖到最后一起返工：

```bash
$PYTHON _utils/figure_pdf_quality_check.py figures --paper paper --only fig_xxx.pdf
```

全部图片完成后，再运行一次整批复核：

```bash
$PYTHON _utils/figure_pdf_quality_check.py figures --paper paper
```

先按 `_utils/quality_gate_contract.md` 区分检查结果。退出码 1 且诊断包含确定的图表缺陷时，才回到对应 `gen_fig_*.py` 调整原生画布、字号、GridSpec、图例专用区或标注，
只重跑失败图，再重复本检查。不得通过降低到 8 pt 以下来消除碰撞。

### Step 4.5 数据图视觉质检

<!-- MH-ONLY:data-fig-vision -->
从 `.mh/writing_spec.json` 读取 `intake.vision_qc_mode`。所有模式执行本地确定性检查。`host_and_deterministic` 另由当前宿主直接看图，`deterministic_only` 跳过模型看图。仅在 `external_if_configured` 且 `mma config list` 显示 `[vision]` 已配置且启用时，才运行下面的外部视觉脚本和最终账本检查。外部模型不可用时回到宿主加本地检查，并如实说明。

先跑下面这段**检测脚本**：每张数据图看一次，三种结论——✅ 通过；⛔ ISSUE（必须修）；⚠ 没审成（未配置视觉模型、服务不可用、空回复或看不懂的回复，记为"视觉审查未完成"，不阻断、不要为此改图或反复重试）：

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
2. 按反馈用 Edit 改：标签被截断 → 调整 GridSpec/figsize；图例压数据 → 建立专用 legend 行/列；
   inset 压数据 → 改成独立子图；colorbar/ylabel 相撞 → 建立专用 `cax`；刻度重叠 → 减少刻度或旋转。
   ⛔ 多面板不得用 `tight_layout()` 反复碰运气，也不得用负 bbox 把图例推出画布。
3. 重跑该脚本：`$PYTHON figures/gen_fig_xxx.py`，确认新 PDF 生成
4. **重新执行上面的检测脚本复核**（只有改过的图会重新付费看）
5. 一次把这张图的全部 ISSUE 改好再复核——同一张图一小时内最多看 4 个版本。仍是文字/图例/色条遮挡、裁切、
   关键数据被 inset 覆盖等**客观硬伤，必须重构版式**（Step 10 最终门会挡住有 ISSUE 或改了没复核的图）；
   仅配色偏好、留白多少等主观意见可记 warning 后继续。
<!-- MH-ONLY-END:data-fig-vision -->

⛔ 没审成（视觉服务不可用、转图失败等）不消耗额度无限重试，也不等于版面自动合格：步骤卡会显示"视觉审查未完成 k/n 张"。
最终编译前仍须对所有新增/变化图片按论文实际插入宽度渲染检查。若发现裁切、文字重叠、图例/插图遮挡关键数据，必须阻断修复。

### Step 5: Generate tables (LaTeX OR Markdown — pick by output mode)

**⛔ FIRST: detect output format mode**

```bash
echo "=== 检测输出格式 ==="
OUTPUT_FORMAT=$(mma python -c 'import json; print(json.load(open(".mh/writing_spec.json",encoding="utf-8"))["output_mode"])')
echo "Output format: $OUTPUT_FORMAT"

if [ "$OUTPUT_FORMAT" = "docx" ]; then
    TABLE_EXT="md"
    echo "⛔ Word/DOCX 模式：表格输出 .md（Markdown 三线表）"
else
    TABLE_EXT="tex"
    echo "PDF 模式：表格输出 .tex（booktabs 三线表）"
fi
echo "TABLE_EXT=$TABLE_EXT (将用于 figures/TABLE_*.${TABLE_EXT})"
```

**⛔ At minimum: main results comparison table + descriptive statistics table.**
- PDF 模式 → Save as `figures/TABLE_xxx.tex`（booktabs 三线表）
- Word/DOCX 模式 → Save as `figures/TABLE_xxx.md`（Markdown 三线表）

**⛔ For Chinese papers: table captions and column headers MUST be in Chinese.** Check TOPIC_PLAN.md or PROBLEM_ANALYSIS.md to determine paper language. If Chinese (stats modeling / math modeling competition), all `\caption{}` and column headers must use Chinese.

**⛔⛔ 表注只写短标题（中文 ≤20 字 / 英文 ≤14 词）**：`\caption{}` 只写"这张表是什么"的名词短语，**统计口径（重复次数/置信区间/随机数种子）、结论、数据来源全部进正文**，一个字都别塞进表注。正例 `\caption{各体积分数下的导通概率}`；反例 `\caption{问题二四个题给体积分数下的导通概率（$T$=1000 次独立重复……数据来源：\texttt{results/xxx.json}。}`。详见本步末尾 `<table_sizing>` 的表注铁律与「为什么表注更容易写超」。

**⛔ DOCX 模式下 Markdown 三线表的标准格式（必须遵守）：**

```markdown
**表 1：模型性能对比**

| 模型 | RMSE | MAE | R² |
|---|---|---|---|
| LSTM | 0.023 | 0.018 | 0.94 |
| Transformer | 0.019 | 0.015 | 0.96 |
| XGBoost | 0.021 | 0.017 | 0.95 |

> 注：所有指标基于测试集；最优值已加粗。

<!-- label: tab:model_perf -->
```

铁律：
- 表标题：`**表 X：标题**`（不是 `\caption{}`）
- 表头单独一行 `| h1 | h2 |`，**接下来必须有分隔行** `|---|---|`
- 每行 `|` 数量必须一致（列数对齐）
- 单元格里的 `|` 必须转义为 `\|`
- 表注：`> 注：xxx`（引用块）
- ⛔ **不要**在 .md 里写 `\begin{table}` / `\begin{tabular}` / `\toprule` / `\midrule` / `\bottomrule`
- ⛔ **不要**输出 .tex 文件（Word 模式根本不读）

**调用 stats_utils 时按后缀输出对应格式：**

```python
from _utils.stats_utils import regression_table, descriptive_table

# 自动按后缀选格式（推荐）
import json
from pathlib import Path
output_format = json.loads(Path(".mh/writing_spec.json").read_text(encoding="utf-8"))["output_mode"]
ext = "md" if output_format == "docx" else "tex"
regression_table(results, ['OLS', 'Logit'],
                 output=f'figures/TABLE_regression.{ext}',
                 caption='回归结果')
descriptive_table(df, output=f'figures/TABLE_descriptive.{ext}')
```

<table_sizing>
**⛔⛔ 表注（`\caption`）只写短标题：中文 ≤20 字 / 英文 ≤14 词，与图注同一口径。**
表格本身就是数字载体，**不存在**「图内文字遮挡数据」那个刚需，所以**统计口径、结论、数据来源一律进正文**，不要塞进表注。

- ✅ `\caption{各体积分数下的导通概率}`（11 字）
- ❌ `\caption{问题二四个题给体积分数下的导通概率（$T$=1000 次独立重复，公共随机数）。$P$ 随 $f_A$ 严格单调上升，八点扫描的反序数为 0……数据来源：\texttt{results/problem\_2\_results.json}。}`（292 字）

**★ 为什么表注比图注更容易写超（必读）**：正文引**图**时是「复制 `figure` 块 → 改 caption」，caption 会被过一遍手、顺带精简；而**表**是 `\input{figures/TABLE_*.tex}` **直通 PDF**——你在这里写多长，论文里就是多长，**没有任何中间精简环节**。实测某工作区 6 张表因此平均 391 字、最长 546 字，表头下方糊成一整段。编译期 `writing_check.sh` 会递归跟随 `\input` 扫表注长度，超限判违规。

**LaTeX 模式（.tex）：**
- Narrow tables (≤4 columns): do not use `\resizebox` — it stretches text to full width, font becomes huge
- Wide tables (≥6 columns): wrap with `\resizebox{\textwidth}{!}{...}` to prevent overflow
- Use three-line style (booktabs): `\toprule`, `\midrule`, `\bottomrule`
- **⛔ Tall tables (>30 rows or multirow causing >35 visual rows)**: use `longtable` environment or split into multiple smaller tables. A single `tabular` that exceeds one page will be silently truncated.
- **⛔ Hyperparameter/config tables**: if models have very different parameter counts (e.g., Linear Reg 2 params vs LSTM 9 params), split into separate small tables per model or use `longtable`. Do not cram all models into one huge tabular.

**Markdown 模式（.md）：**
- 列数 ≤ 8（Word 渲染列数过多会挤压）；超过 8 列必须横向拆分
- 数据行 ≤ 25（超过 25 行的表格在 Word 里跨页效果差）；超过的拆为「正文摘要表 + 附录完整表」
- 单元格内不要换行（`<br>` Word 不一定渲染）
- 不要嵌套表格（Markdown 不支持）
- 数值精度统一：百分比保留 2 位小数（94.72%），系数保留 3-4 位（0.0234）
</table_sizing>

### Step 6: Generate LaTeX include snippets

Save to `figures/latex_includes.tex`. Figures use `[H]` float specifier (pinned in place to prevent multi-figure stacking); tables use `[H]` (requires `\usepackage{float}`).

只嵌入清单中的已确认定稿，按 `\label` 去重。图注跟随正文语言，图内标注按 `figure_language`。

**⛔ Captions must match paper language.** Check TOPIC_PLAN.md or PROBLEM_ANALYSIS.md:
- Chinese papers (stats modeling / math competition): `\caption{模型性能对比雷达图}` — Chinese caption
- English papers (MCM/ICM/APMCM): `\caption{Model Performance Comparison}` — English caption

**★★ 图注只做短标题，结论进入论文正文。** 中文 caption 主体 ≤20 字、英文 ≤14 词，只回答“这张图是什么”；多 panel 的目的、数据口径、关键数值和结论由下游论文在图前后完整解释。这样既避免图内文字遮挡，也避免图下注堆成小字号段落。

```latex
% ✅ 图注只命名；正文另写各 panel 的证据与结论
\caption{相对论钟速率沿轨道相位的变化}

% ❌ 不把结果段、数据源和计算口径塞进 caption
\caption{相对论钟速率沿轨道相位的变化。(a) 速度项……数据源……}
```

⛔ 图内被搬走的结论必须进入论文图前后的正文解读；如果正文尚未撰写，在图表规划/清单中记录应解释的关键证据，不能删除信息。

**⛔ Axis labels in gen_fig_*.py must also match paper language:**
- Chinese: `ax.set_xlabel('迭代次数')`, `ax.set_ylabel('目标函数值')`, `label='本文算法'`
- English: `ax.set_xlabel('Iterations')`, `ax.set_ylabel('Objective Value')`, `label='Ours'`

### Step 8: Quality check

<quality_checklist>
- No in-figure title (captions in LaTeX only)
- Final printed font ≥8pt（优先 8.5–10pt；不得靠压小字号消除遮挡）
- Grayscale-distinguishable
- Legend does not obscure data
- Legend does not obscure panel labels, annotations or statistics boxes
- Axes have units
- PDF vector output
- All values populated (no empty placeholders)
- Text does not obscure data points
- Numbers consistent with paper body / RESULTS.md
- ⛔ **完整性（防残图）**：数值轴保留可读尺度，类别轴有类别名称；同含义坐标可共享标签。图例已完整标明系列时，不强迫每根柱再加文字。测量结果与不确定性带须有明确中心值和区间含义；阈值带、可行域等不强制添加虚构主曲线。图例专用单元格、色条、示意图不套数值轴规则，不能因为没有坐标而误判。
- ⛔⛔ **防标注遮挡（多点/轨迹/3D 图必守，"一堆文字糊成一团"是最常见的丑）**：一图有 ≥2 个文字标注就必须互不重叠、不压数据点。**2D** 用 `smart_labels` / `adjustText` 或手动 `xytext` 异向偏移+`arrowprops` 引线提供候选位置，再检查最终真实边界与指向关系；**3D**（adjustText 无效，手动）点挤在视觉中心时**不要每点硬塞长中文**——改成"点旁短代号（M1/F1/E）+ 全称进图例"，或"偏移+引线各朝不同方向拉开"，或"只标图例、点上不标字"。出图后放大标注区自检：有没有两段字叠一起、字压在点上看不清？有就改，别交付糊成一团的图。
</quality_checklist>

**⛔ MANDATORY: Figure intelligent self-review (review each figure after all are generated):**

Review each generated figure against its script code. Answer the following for each. If any ❌, regenerate that figure.

```
=== Per-figure review ===
For each fig_xxx.pdf, answer:

1. [Type match] Is this chart type the best choice for this data?
   - Method comparison (≤4 methods) → Grouped bar, not lollipop
   - Single-dim ranking/count → Horizontal bar (sorted, one semantic color family) or Pareto. Do NOT use vertical multi-color bars (random color per bar without grouping = visual noise)
   - Method ranking (≥5 methods) → Horizontal bar preferred; Lollipop is acceptable when its stems and dots make ranking clearer than bars
   - Lollipop: reference line or highlight only when it represents a real baseline, threshold or selected solution; never add it solely as decoration
   - Time series trend → Line chart, not bar chart
   - Distribution comparison → Rain Cloud or box plot, not bar chart
   - Correlation matrix → Heatmap, not scatter matrix
   - Composition/proportion → Stacked bar or donut chart
   - If unsure, refer to _utils/figure_style_guide.md decision table

2. [Visual quality] Does the figure look professional and clear?
   - Enough spacing between data points/bars? (not crammed together)
   - Uses PALETTE colors, not matplotlib default blue?
   - Fill, border and hierarchy support comparison without visual noise?
   - Annotation text readable? (no overlap, not too small)
   - Heatmap: text color auto-adapts to background? (white on dark cells, black on light cells)

3. [Occlusion check] Are there any overlap/clipping issues?
   - Labels overlapping each other? → use smart_labels() or adjust offset/fontsize
   - Labels overlapping data elements (bars/lines/dots/stars/arrows)? → move labels above/below, shorten them or remove them; an opaque/white bbox is contrast treatment, never permission to cover data
   - Labels straddling a bar boundary? → put the label fully inside with verified contrast, or move all values to a fixed outside column
   - Horizontal bar/lollipop/Gantt labels moved into a neighbouring category row? → restore row ownership, shorten the label, use a fixed value column, or increase figure height
   - Legend covering data points, panel labels or annotations? → use `auto_legend`; for multi-panel repeated series use a dedicated shared-legend row/column
   - Axis tick labels cut off or overlapping? → rotate labels, reduce fontsize, or increase figure margins
   - Data points clipped at plot edges? → expand xlim/ylim by 5-10%
   - Colorbar overlapping the plot area? → adjust pad/shrink parameters
   - For multi-panel figures: subplot titles overlapping adjacent subplot content? → increase hspace/wspace
   - Log minor ticks merging into a dark comb? → keep only 2 and 5 within each decade and hide minor tick labels
   - Main panel simultaneously carrying inset + statistics box + legend? → move at least one into a dedicated GridSpec lane or split the figure

3. [Recipe usage] Is each figure based on recipe code?
   - Does the script call setup_style() + PALETTE?
   - Does it retain the recipe's useful chart grammar while removing non-data-bearing decoration?
   - If it falls back to Matplotlib defaults or ignores the planned chart type, rewrite from the recipe

4. [Information value] Does the figure convey meaningful information?
   - Are reference lines / significance markers present only when the data and argument require them?
   - Could any free annotation be removed without losing identification of a point, threshold or necessary value? If yes, remove it and put the explanation in the paper body.
   - Are data differences visible? (if all bars are nearly the same height, the figure has no information value)
   - Is there a "so what" — what conclusion can the reader draw?

5. [Diversity] Are chart types diverse across the paper?
   - Repeated chart types? Keep them for comparable experiments; vary only when the data relationship benefits
   - Avoid defaulting every plot to bar charts when another chart type fits the data semantics better, while honoring confirmed `figure_types` and keeping comparable experiments visually consistent (no arbitrary chart-type quota)
   - Lollipop: if used, its ranking must remain clear in grayscale; optional baseline/highlight must have a factual meaning
```

If any figure has wrong type or poor visual quality, delete and regenerate.

### Step 9: Count verification (MUST match plan — checklist reconciliation)

**⛔ 先重新读规划文档，提取图表清单（上下文可能已截断，必须重新读）：**
```bash
echo "=== 重新读取规划文档中的图表清单 ==="
for plan in PROBLEM_ANALYSIS.md TOPIC_PLAN.md PAPER_PLAN.md MODELING_REPORT.md; do
    [ -f "$plan" ] || continue
    echo "--- $plan 中的图表规划 ---"
    grep -E 'fig_|TABLE_|DrawIO|TikZ|GPTIMG|数据图|图表' "$plan" | head -30
done
echo ""
echo "=== 已生成的 PDF 文件 ==="
ls -la figures/fig_*.pdf 2>/dev/null
echo ""
echo "=== 已生成的 TABLE 文件 ==="
ls -la figures/TABLE_*.tex figures/TABLE_*.md 2>/dev/null
```

Go back to the FIGURE PLAN CHECKLIST from Step 1. For each item, check if the corresponding file exists:

```bash
echo "=== FIGURE PLAN CHECKLIST RECONCILIATION ==="
echo ""
echo "PDF figures generated:"
ls -1 figures/*.pdf 2>/dev/null
echo ""
echo "Tables generated:"
ls -1 figures/TABLE_*.tex figures/TABLE_*.md 2>/dev/null
echo ""
echo "DrawIO diagrams:"
ls -1 figures/*.drawio 2>/dev/null && echo "YES" || echo "NO"
echo ""
echo "=== Planned figures (from planning docs) ==="
for plan in PAPER_PLAN.md PROBLEM_ANALYSIS.md TOPIC_PLAN.md MODELING_REPORT.md; do
    [ -f "$plan" ] && echo "--- $plan ---" && grep -i 'fig\|图\|table\|表\|chart\|plot\|heatmap\|radar\|DrawIO\|drawio\|TikZ\|tikz' "$plan" | head -30
done
```

**⛔ MANDATORY: Update the checklist with actual status:**
```
FIGURE PLAN CHECKLIST (reconciliation):
[✅] 1. fig_desc_stats — 描述性统计分布图 → figures/fig_desc_stats.pdf (exists, 45KB)
[✅] 2. fig_radar — 模型对比雷达图 → figures/fig_radar.pdf (exists, 38KB)
[❌] 3. fig_forest — 回归系数森林图 → MISSING — need to generate
[✅] 4. TABLE_desc — 描述性统计表 → figures/TABLE_desc.{tex|md}（按 OUTPUT_FORMAT 决定）(exists)
[❌] 5. TABLE_reg — 回归结果表 → MISSING — need to generate
[✅] 6. drawio_roadmap — 技术路线图 → figures/fig_roadmap.drawio + figures/fig_roadmap.pdf (exists)
Result: 4/6 complete, 2 MISSING
```

**If ANY item is marked ❌:**
1. Go back to Step 3 and generate scripts for the missing figures
2. Execute them (Step 4)
3. Re-run this Step 9 reconciliation
4. 修复后复核。外部生图失败时用已确认的本地方案处理，禁止隐式重试付费请求。更换指定的图型或引擎前需取得用户同意。
5. 缺数据、等用户选图或受外部条件阻塞时，列出具体缺项并保留进展，不能报告已完成。

**Do NOT finish until every planned item exists as a file. The plan is the contract.**

### Step 10: ⛔ FINAL QUALITY GATE

```bash
echo "=========================================="
echo "  FIGURE GENERATION QUALITY GATE"
echo "=========================================="
GATE_FAIL=0
# 本 skill bash 块间不共享变量：就地重取 Python
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if "$_c" -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python

# 同一张图多种格式不重复计数，脚本与图的数量无需相等。第 5 项逐个核对清单。
PDFS=$(ls figures/fig_*.pdf 2>/dev/null | wc -l)
RENDERED=$(find figures -maxdepth 1 -type f -size +0c \( -name 'fig_*.png' -o -name 'fig_*.pdf' -o -name 'fig_*.svg' \) | sed -E 's/\.[^.]+$//' | sort -u | wc -l)
echo "渲染文件按图名合并后共 $RENDERED 个，待核对清单"
OUTPUT_FORMAT=$(mma python -c 'import json; print(json.load(open(".mh/writing_spec.json",encoding="utf-8"))["output_mode"])')
if [ "$OUTPUT_FORMAT" = "latex" ] && [ ! -s figures/latex_includes.tex ]; then
    echo "❌ latex_includes.tex missing or empty"
    GATE_FAIL=$((GATE_FAIL+1))
fi

# 4. Figure check script passes — 只按文件存在性选择一次，不用旧副本覆盖失败结果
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
FC_EXIT=$FIGURE_CHECK_RC
[ "$FC_EXIT" -eq 0 ] && echo "✅ Figure code check passed" || { echo "❌ Figure check failed (exit=$FC_EXIT) — inspect the specific findings"; GATE_FAIL=$((GATE_FAIL+1)); }

# 4.1 图例/标注：代码写法不构成渲染通过证明
echo "INFO: loc/bbox_to_anchor/bar_label/adjustText 都不是防遮挡通过凭据。"
echo "INFO: 使用共享保存钩子，在最终布局和字号下检查图例、文字、数据与边界；公共 PDF 检查及最终渲染复核仍须通过。"
echo "INFO: 若有已确认冲突，先为图例/色条留专用区域，再重排或拆图；不要靠缩小字号、负 bbox 或改成 best 掩盖问题。"

# 4.2 数据图视觉审查结算（仅当用户开启了数据图视觉质检、且不是快速模式；读 Step 4.5 的账本）
#   ISSUE = 有问题还没修好 → 挡；MISSING = 这一版图没有审查记录（改了图没复核）→ 挡，回去重跑 Step 4.5 检测块；
#   UNREVIEWED = 视觉审查未完成 → 只提示，不挡，也不要为此改图。
VISION_INCOMPLETE=0
if grep -q 'MH_DATA_FIG_VISION=1' CLAUDE.md 2>/dev/null && ! grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null; then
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
        echo "⚠ 找不到 vision_ledger.py：数据图视觉审查记为未完成（不挡）"; VISION_INCOMPLETE=1
    elif [ "${#DF_LIST[@]}" -gt 0 ]; then
        _out=$("$PYTHON" "$VL" status --kind datafig "${DF_LIST[@]}" 2>&1); _rc=$?
        echo "$_out"
        if ! echo "$_out" | grep -q '^SUMMARY '; then
            echo "⚠ 数据图视觉审查结算没跑成（见上方输出）：记为视觉审查未完成"; VISION_INCOMPLETE=1
        else
            [ "$_rc" -ne 0 ] && { echo "❌ 数据图视觉审查：有问题未修好或缺审查记录（见上方 ISSUE/MISSING）"; GATE_FAIL=$((GATE_FAIL+1)); }
            echo "$_out" | grep -q '^UNREVIEWED ' && VISION_INCOMPLETE=1
        fi
    fi
fi

# 结构图按确认的引擎执行相应检查，不从计划中的关键词推断外部生图任务。

# 5. Plan reconciliation — 只数 FIGURE_MANIFEST 区块里「数据图」章节的条目行
#    口径与本文件开头的完成检查、Step 0 及引擎对账一致：按 ** 粗体章节标题归类（含 数据图/matplotlib/gen_fig、
#    且不是 drawio/html/tikz/总数 的章节才算数据图），每条 `- fig_xxx` 条目行算一张（去重），
#    逐名查 figures/<名>.png|.pdf|.svg（非空）。manifest 没有章节标题时退回按图名前缀排除流程/架构/TikZ/场景图。
#    ⛔ 不要再数规划文档里"任意含 fig_ / 图…： / TABLE_ 的行"：正文引用、表格、说明都会被算进去，
#       真实工作区估算 42~110 张而 manifest 只规划 12~26 张数据图 → 这一项永远 ❌，又不许带 ❌ 结束。
#    图名由 _utils/figure_manifest.py 给出（与开头的完成检查、Step 0 和后台对账是同一份实现）。
PLAN_FILE="FIGURE_MANIFEST"
PLAN_DATA_FIGS=$(python _utils/figure_manifest.py 2>/dev/null); PLAN_DATA_FIGS=${PLAN_DATA_FIGS//$'\r'/}
[ -f _utils/figure_manifest.py ] || { echo "❌ 缺 _utils/figure_manifest.py：规划对账没跑成，停止并报告"; GATE_FAIL=$((GATE_FAIL+1)); }
TABLE_N=$(ls figures/TABLE_*.tex figures/TABLE_*.md 2>/dev/null | wc -l)
if [ -n "$PLAN_DATA_FIGS" ]; then
    PLAN_FIGS=0; FOUND_FIGS=0; MISSING_FIGS=""
    for name in $PLAN_DATA_FIGS; do
        PLAN_FIGS=$((PLAN_FIGS + 1))
        if [ -s "figures/$name.png" ] || [ -s "figures/$name.pdf" ] || [ -s "figures/$name.svg" ]; then
            FOUND_FIGS=$((FOUND_FIGS + 1))
        elif grep -q "\"$name\"" figures/FIGURE_SKIPPED.json 2>/dev/null && grep -q "$name" UPSTREAM_ISSUES.md 2>/dev/null; then
            FOUND_FIGS=$((FOUND_FIGS + 1)); echo "  ⏭ $name：已登记上游缺数据（后台另核 reason/missing 与数量上限）"
        else
            MISSING_FIGS="$MISSING_FIGS $name"
        fi
    done
    if [ "$FOUND_FIGS" -eq "$PLAN_FIGS" ]; then
        echo "✅ Output count: manifest 数据图 $FOUND_FIGS/$PLAN_FIGS 张已产出（$PLAN_FILE；另有 fig_*.pdf $PDFS 个、TABLE $TABLE_N 个）"
    else
        echo "❌ Output count: manifest 数据图只产出 $FOUND_FIGS/$PLAN_FIGS 张，缺:$MISSING_FIGS"
        GATE_FAIL=$((GATE_FAIL+1))
    fi
else
    echo "⚠ 无法从 FIGURE_MANIFEST 解析数据图清单，核实是否需要数据图后再报告完成。"
fi

# 6. No empty/tiny PDFs
TINY=0
HUGE=0
for pdf in figures/fig_*.pdf; do
    [ -f "$pdf" ] || continue
    sz=$(wc -c < "$pdf")
    [ "$sz" -lt 5000 ] && { echo "  ❌ $(basename $pdf) is only $sz bytes — likely broken"; TINY=$((TINY+1)); }
done
# Check for oversized PDFs (DrawIO/TikZ/GPT Image figures that might be too tall)
for pdf in figures/fig_roadmap.pdf figures/fig_framework.pdf figures/fig_flow_*.pdf figures/fig_model_*.pdf figures/fig_pipeline.pdf figures/fig_index_*.pdf figures/fig_network.pdf figures/fig_scene*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    # Use Python to check PDF page dimensions if possible
    dims=$($PYTHON -c "
try:
    from PyPDF2 import PdfReader
    r = PdfReader('$pdf')
    p = r.pages[0]
    w = float(p.mediabox.width) * 0.3528  # points to mm
    h = float(p.mediabox.height) * 0.3528
    ratio = h / w if w > 0 else 0
    print(f'{w:.0f}x{h:.0f}mm ratio={ratio:.2f}')
    if h > 250: print('TOO_TALL')
    if ratio > 1.8: print('TOO_NARROW')
except: pass
" 2>/dev/null)
    if echo "$dims" | grep -q 'TOO_TALL'; then
        echo "  ⚠ $bn 高度超过 250mm — 编译后可能占满整页，建议压缩"
        HUGE=$((HUGE+1))
    fi
    if echo "$dims" | grep -q 'TOO_NARROW'; then
        echo "  ⚠ $bn 宽高比过窄 — 用 width=0.6\\textwidth 而非 \\textwidth"
        HUGE=$((HUGE+1))
    fi
done
[ "$TINY" -eq 0 ] && echo "✅ All PDFs non-trivial" || { echo "❌ $TINY tiny/broken PDFs"; GATE_FAIL=$((GATE_FAIL+1)); }
[ "$HUGE" -eq 0 ] && echo "✅ All PDFs reasonable size" || echo "⚠ $HUGE oversized PDFs — adjust width in latex_includes.tex"

echo ""
if [ "$GATE_FAIL" -ne 0 ]; then
    echo "❌ $GATE_FAIL FAILURES — fix and re-run"
elif [ "$VISION_INCOMPLETE" = "1" ]; then
    echo "⚠ DETERMINISTIC CHECKS PASSED · VISION NOT COMPLETED（数据图视觉审查未完成，不得记录为 ALL PASSED）"
else
    echo "✅ ALL PASSED — figures ready for paper writing"
fi
```

**⛔ If GATE_FAIL > 0, fix every ❌ and re-run. Do NOT finish with any ❌.**

### Step 10.5: 在本次出图会话内闭环 TABLE 数据核对

如果同时生成了 `figures/TABLE_*.tex|md` 和结果 JSON，结束前逐表确认所有数据单元格均可追溯到 JSON（允许显示精度截断，禁止凭空补数，也禁止修改 JSON 来迁就表格）。确认后创建空标记文件 `figures/TABLE_DATA_CHECK_PASSED.txt`。该文件只表示本次会话已完成核对，不进入论文。引擎仍会独立生成清单并复查；缺少标记时才会启动一次聚焦核对，因此不要把这项留给第二次完整模型会话。

## Key Rules

- Data figures use PDF for LaTeX; when the project requests Word-only output, use the required high-resolution PNG. Do not use pgfplots to draw from CSV (path/column/encoding issues).
- DrawIO .drawio files export to PDF via `draw.io.exe --export --format pdf --crop`
- Primary output: `figures/` directory
- Temp files: `_tmp/`
- One script per figure, independently re-runnable
- Read data from JSON/CSV, do not hardcode values
