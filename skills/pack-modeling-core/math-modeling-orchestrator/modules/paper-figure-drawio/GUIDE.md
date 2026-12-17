# Paper Figure — DrawIO/TikZ Diagrams (Sub-step)

> 逐图计划优先。先核对 `.mh/figure_plan.json` 的 `figures`，按目标使用已确认的类型和总数。没有点名的目标只出一版。下文 `figure_variants` 与 `variant_targets` 只适用于没有逐图计划的旧项目。
> **Startup Confirmation Gate & Cross-Agent Compatibility Note (MathAgent Modeling Kit)**:
> - **Resumed initialized project**: First check `.mh/writing_spec.json`. If it exists with `intake.confirmed == true`, strictly follow the saved plan (`preset`, `diagram_engine`, `figure_palette`, `figure_language`, `figure_variants`, `variant_targets`, `ai_diagram_opt_in`, `fast_mode`, etc.) without re-asking from scratch.
> **开工前展示图库选择**。全新任务按总控的数据图和图示确认步骤执行。用 `mma figure catalog` 展开所有适用目录，主动在对话展示 `browse_figure_gallery(section="styles", include_images=true)` 和 `browse_figure_gallery(section="palettes", include_images=true, limit=54)` 的离线编号样图。版式每排两项，色卡每排三套，从 01 逐行自左向右。按名称、编号或行列把选择映射为条目 ID 并回显。其余目录可用 `query` 检索、`next_offset` 翻页。开工前不联网、不生成赛题结果图。续跑按已确认配置执行。
> - **Single-layout default & on-demand variants**: When there is no per-figure plan and `figure_variants == 1`, produce **1** clear diagram directly to `figures/<name>.drawio` + exported `.pdf`/`.png` (never force dual layouts or produce an extra bonus pool). Generate multiple genuinely distinct diagram topologies under `figures/_variants/<name>/1.*`, `2.*`, … with `meta.json` ONLY when `figure_variants >= 2` and `<name>` is explicitly listed in `variant_targets`, then show the local files directly in chat and promote the user's chosen index via `mma figure pick-variant <name> <index> --workspace .` (MCP `select_figure_variant`). Only invoke external `[image]` generation if configured locally and explicitly authorized via `ai_diagram_opt_in == "external_if_configured"`.
> - **Execution baseline**: Always run Python scripts via `mma python <script.py>` (check the local runtime and dependencies with `mma doctor`); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated); ignore legacy desktop-backend/Modex wording (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or `mathagent-modeling` MCP tools.

Generate DrawIO architecture diagrams and TikZ figures for: **$ARGUMENTS**

**配色边界**：流程/架构图的黑白选择不影响数据图。不要重绘、转灰或校验上一数据图步骤的颜色；数据图只服从 `MH_DATA_FIG_*`。独立几何示意图按其用途和明确要求取色，不能用其黑白外观反推全篇色卡。
按 `diagram_templates` 和 `rendering_plan.resolved_diagram_palette` 选图，并用 `mma figure get <id> --workspace .` 核对 DrawIO 源文件。模板配色 `diagram_palette` 可选 `ink/blue/mist/print`，仅选 `auto` 时跟随 `diagram_style`。无对应 DrawIO 源文件时请用户确认替代模板或切换引擎，不要擅自改色或换图。从 `.mh/writing_spec.json` 读取 `intake.vision_qc_mode`。所有模式执行本地确定性检查。`host_and_deterministic` 另由当前宿主直接看图，`deterministic_only` 跳过模型看图。仅在 `external_if_configured` 且 `mma config list` 显示 `[vision]` 已配置且启用时，才运行下面的外部视觉脚本和最终账本检查。外部模型不可用时回到宿主加本地检查，并如实说明。

This is a **lightweight sub-step** split from paper-figure. It ONLY handles non-data diagrams (DrawIO + TikZ). Data figures (matplotlib/seaborn) were already generated in the previous paper-figure step.

## ⚡ 快速模式检测（开头先跑）

```bash
FAST_MODE=0
grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
echo "FAST_MODE=$FAST_MODE"
```

**若 `FAST_MODE=1`（速度优先）：** 仍必须按图表清单产出所有架构/流程图（一张不漏、能导出成 PNG/PDF）。快速模式会**跳过 vision 视觉自检**以省 API——但⛔**跳过由 Step 5.7 / 7.5 的块内代码自动完成，不是让你整块不执行**：这两个块任何模式都要照常跑（块内会 detect FAST_MODE 决定跳不跳，并在账本里记"按设置关闭"，步骤卡据此显示为关闭而不是未完成）。**若 `FAST_MODE=0`（默认）：** 视觉自检照常执行。

## Constants

- **FIG_DIR = `figures/`**
- **CUSTOM_REQUIREMENTS** — User-specified requirements, highest priority.

## ⛔⛔⛔ Output Contract (highest priority)

**Must produce at least 1 `figures/*.drawio` or `figures/tikz_*.tex` and corresponding PDF, plus updated `figures/latex_includes.tex`**. 只要生成 DrawIO，还必须维护 `figures/diagram_design_ledger.json`，记录可复现的版式决策并避免同项目内机械重复。

⛔ **特殊豁免**：如果 PAPER_PLAN.md 明确无架构图/流程图需求（纯文字论文/数据分析报告），允许跳过此 skill 的产物要求；但仍要保留已有的 `figures/latex_includes.tex` 不破坏。

⛔ **MUST run output verification before ending**:
```bash
PASS=true
mkdir -p figures
PDF_COUNT=$(ls figures/*.pdf 2>/dev/null | wc -l)
DRAWIO_COUNT=$(ls figures/*.drawio 2>/dev/null | wc -l)
TIKZ_COUNT=$(ls figures/tikz_*.tex 2>/dev/null | wc -l)
PLAN_NEEDS_DIAGRAM=$(grep -iE 'drawio|tikz|架构图|流程图|fig_arch|fig_flow|fig_roadmap|fig_er' PAPER_PLAN.md TOPIC_PLAN.md 2>/dev/null | wc -l)

# ⛔ 优先按 FIGURE_MANIFEST 对账: 规划的每张 drawio/tikz 必须产出
PLAN_FILE=""
for f in PROBLEM_ANALYSIS.md PAPER_PLAN.md MODELING_REPORT.md TOPIC_PLAN.md; do
  [ -f "$f" ] && grep -q '<!-- BEGIN FIGURE_MANIFEST -->' "$f" && { PLAN_FILE="$f"; break; }
done

if [ -n "$PLAN_FILE" ]; then
    START=$(grep -n '<!-- BEGIN FIGURE_MANIFEST -->' "$PLAN_FILE" | head -1 | cut -d: -f1)
    END=$(grep -n '<!-- END FIGURE_MANIFEST -->' "$PLAN_FILE" | head -1 | cut -d: -f1)
    MANI=$(sed -n "${START},${END}p" "$PLAN_FILE")
    # ⛔ 按 manifest「流程/架构图章节」标题抓该章节下的全部图名(权威), 不靠文件名前缀白名单。
    #    旧白名单法要求关键词紧跟 fig_(如 fig_pipeline), 会漏掉 fig_data_pipeline/fig_model_arch
    #    这类「关键词在中间」的架构图 → 少画也不报错。按章节抓则一张不漏。
    #    ⛔ 关键词认 html|drawio 双向: 规划文档标题可能写「HTML 流程/架构图」或「DrawIO 流程/架构图」
    #    (取决于用户选的引擎), 与 paper-figure-html 的对账口径对称, 保证任一写法都不漏图。
    EXPECTED_DRAWIO=$(printf '%s\n' "$MANI" | awk '
        /^[[:space:]]*\*\*/ { cap = (tolower($0) ~ /html|drawio/) ? 1 : 0; next }
        cap && match($0, /^[[:space:]]*-[[:space:]]+fig_[a-zA-Z0-9_]+/) {
            s=substr($0, RSTART, RLENGTH); sub(/^[[:space:]]*-[[:space:]]*/, "", s); print s
        }')
    # TikZ 章节(manifest 标注 paper-figure 产出, 但本步骤也兜底对账, 双保险不漏)
    EXPECTED_TIKZ=$(printf '%s\n' "$MANI" | awk '
        /^[[:space:]]*\*\*/ { cap = (tolower($0) ~ /tikz/) ? 1 : 0; next }
        cap && match($0, /^[[:space:]]*-[[:space:]]+tikz_[a-zA-Z0-9_]+/) {
            s=substr($0, RSTART, RLENGTH); sub(/^[[:space:]]*-[[:space:]]*/, "", s); print s
        }')
    drawio_missing=0
    for name in $EXPECTED_DRAWIO; do
        # 对应方法已在建模步降为交叉验证/备选、登记进 FIGURE_SKIPPED.json + UPSTREAM_ISSUES.md 的图不算缺（技术路线图不能登记）
        if [ "${name#fig_roadmap}" = "$name" ] && grep -q "\"$name\"" figures/FIGURE_SKIPPED.json 2>/dev/null && grep -q "$name" UPSTREAM_ISSUES.md 2>/dev/null; then echo "ℹ $name 已登记不画"; continue; fi
        ls figures/${name}.drawio figures/${name}.pdf figures/${name}.png 2>/dev/null | head -1 | grep -q . || { echo "❌ MANIFEST drawio: $name missing"; drawio_missing=$((drawio_missing+1)); }
    done
    tikz_missing=0
    for name in $EXPECTED_TIKZ; do
        if grep -q "\"$name\"" figures/FIGURE_SKIPPED.json 2>/dev/null && grep -q "$name" UPSTREAM_ISSUES.md 2>/dev/null; then echo "ℹ $name 已登记不画"; continue; fi
        ls figures/${name}.pdf figures/${name}.tex 2>/dev/null | head -1 | grep -q . || { echo "❌ MANIFEST tikz: $name missing"; tikz_missing=$((tikz_missing+1)); }
    done
    if [ $drawio_missing -gt 0 ] || [ $tikz_missing -gt 0 ]; then
        echo "⛔ FIGURE_MANIFEST drawio/tikz audit failed (drawio: $drawio_missing, tikz: $tikz_missing missing)"
        PASS=false
    else
        echo "✅ FIGURE_MANIFEST drawio/tikz 全部产出"
    fi
elif [ "$PDF_COUNT" -ge 1 ] || [ "$DRAWIO_COUNT" -ge 1 ] || [ "$TIKZ_COUNT" -ge 1 ]; then
    echo "✅ diagrams: PDF=$PDF_COUNT drawio=$DRAWIO_COUNT tikz=$TIKZ_COUNT"
elif [ "$PLAN_NEEDS_DIAGRAM" -eq 0 ]; then
    echo "✓ 规划无架构图/流程图需求, 跳过"
else
    echo "❌ 规划要求架构图/流程图但未生成"
    PASS=false
fi
[ -f figures/latex_includes.tex ] || touch figures/latex_includes.tex
[ "$PASS" != true ] && echo "⛔ Output verification FAILED — must complete before ending"
```

## Workflow

### Step 0: 恢复检查（断线重跑必读）

⛔ **本步骤可能因为断线/手动重跑被多次启动**。每次启动前**必须**先扫描已有产物：

```bash
echo "=== 工作区扫描 ==="
HAS_DRAWIO=$(ls figures/*.drawio 2>/dev/null | wc -l)
HAS_TIKZ_TEX=$(ls figures/tikz_*.tex 2>/dev/null | wc -l)
HAS_TIKZ_PDF=$(ls figures/tikz_*.pdf 2>/dev/null | wc -l)
HAS_FIG_PDF_FROM_DRAWIO=$(ls figures/fig_*.pdf 2>/dev/null | wc -l)
echo "  *.drawio: $HAS_DRAWIO, tikz_*.tex: $HAS_TIKZ_TEX, tikz_*.pdf: $HAS_TIKZ_PDF"
echo "  fig_*.pdf (含 drawio 导出): $HAS_FIG_PDF_FROM_DRAWIO"
```

**根据扫描结果决定行动**：

| 状态 | 行动 |
|---|---|
| 规划要求的所有 drawio + tikz 都已生成（含 .drawio + 对应 .pdf） | **跳到 Step 8 (latex_includes 核对)**，验证通过即完成 |
| 部分已生成 | **只生成缺失的**（已有的不要重画） |
| 啥都没有 | 从 Step 1 开始 |

⛔ **铁律**：已有 `figures/*.drawio` / `figures/tikz_*.tex` / `figures/tikz_*.pdf` 不要重写。

### Step 1: Read existing state + DrawIO plan

1. Check what already exists from the previous paper-figure step:
```bash
echo "=== Existing figures ==="
ls -la figures/*.pdf 2>/dev/null | head -30
echo ""
echo "=== Existing .drawio files ==="
ls -la figures/*.drawio 2>/dev/null
echo ""
echo "=== latex_includes.tex exists? ==="
[ -f figures/latex_includes.tex ] && echo "YES" || echo "NO"
```

2. Extract the DrawIO/TikZ plan from planning docs:
```bash
# 自动选择规划文档（按存在性优先级）：
#   PROBLEM_ANALYSIS.md（数模竞赛/科研流程） > PROPOSAL.md（开题报告）
#   > PAPER_PLAN.md（论文写作/课程报告） > TOPIC_PLAN.md（统计建模） > LITERATURE_REVIEW.md（文献综述，跳过）
PLAN_DOC=""
for f in PROBLEM_ANALYSIS.md PROPOSAL.md PAPER_PLAN.md TOPIC_PLAN.md; do
    if [ -f "$f" ]; then
        PLAN_DOC="$f"
        break
    fi
done
echo "=== 使用规划文档: $PLAN_DOC ==="

# 文献综述工作流不需要架构图，直接跳过
if [ -f LITERATURE_REVIEW.md ] && [ -z "$PLAN_DOC" ]; then
    echo "✅ 文献综述工作流不需要架构图，已跳过"
    exit 0
fi

# 如果没有任何规划文档，退化为"画 1 张 fig_roadmap 兜底"
if [ -z "$PLAN_DOC" ]; then
    echo "⚠ 无规划文档，将只生成 fig_roadmap.png 兜底"
    PLAN_DOC=""
fi

echo "=== DrawIO plan from $PLAN_DOC ==="
grep -A 50 'DrawIO' "$PLAN_DOC" 2>/dev/null | grep -E 'DrawIO-[0-9]|^\- \[ \] fig_(arch|er|flow|module|roadmap|pipeline|framework|index|gantt|network)' || echo "No DrawIO plan found in $PLAN_DOC"
# 统计建模（TOPIC_PLAN.md）：流程与架构图写在"流程与架构图清单"和 FIGURE_MANIFEST 的 DrawIO 段，以这里列出的为准
[ "$PLAN_DOC" = "TOPIC_PLAN.md" ] && grep -E '^[[:space:]]*-[[:space:]]+(fig_(roadmap|framework|flow_q[0-9]+|pipeline|arch|index)[A-Za-z0-9_]*|tikz_[A-Za-z0-9_]+)([[:space:]]|$)' TOPIC_PLAN.md
echo ""
echo "=== TikZ plan ==="
grep -E 'TikZ-[0-9]|模型架构|变量关系|因果路径|算法流程|几何示意' "$PLAN_DOC" 2>/dev/null || echo "No TikZ plan found"
echo ""
# 只处理已分配给 DrawIO 的清单项，忽略其他引擎历史中间文件。
DRAWIO_LANG=$(mma python -c 'import json; s=json.load(open(".mh/writing_spec.json",encoding="utf-8")); lang=s["intake"]["figure_language"]; print(s["language"] if lang=="follow_preset" else lang)')
echo "DrawIO language: $DRAWIO_LANG"
```

**⛔ 读完规划后，必须输出一个 DRAWIO PLAN CHECKLIST（后续步骤对照用）：**

工作流类型决定数量：
- **数模竞赛 / 科研流程**（有 PROBLEM_ANALYSIS.md）：**严格按 DrawIO 清单生成，一张不多一张不少**。
  仅当工作区标有 `MH_FLOW_PER_PROBLEM=1` 且清单列出时，才绘制逐问流程图 `fig_flow_qN`。
- **开题报告**（有 PROPOSAL.md）：**只生成 fig_roadmap**，其他 fig_flow_q1/q2 不要画
- **课程论文/报告**（有 PAPER_PLAN.md，无 PROBLEM_ANALYSIS.md）：按 PAPER_PLAN.md 中 `## 架构图（drawio）规划` 段落列出的 fig_arch/fig_er/fig_flow_* 生成
- **论文写作**（有 PAPER_PLAN.md，无 PROBLEM_ANALYSIS.md）：按 PAPER_PLAN.md 列出的图生成
- **统计建模**（有 TOPIC_PLAN.md，CLAUDE.md 含 `MH_STATS_MODE=1`）：按 TOPIC_PLAN.md 的 FIGURE_MANIFEST「DrawIO 流程/架构图」段（规划若写成「HTML 流程/架构图」，同样认）**一张不多一张不少**生成，至少有 `fig_roadmap`（技术路线图）和 `fig_framework`（研究框架/变量关系图）；`fig_flow_qN` 对应"研究问题N"（画该研究问题实际的数据→变量→模型→检验步骤，节点不写结果数值），仅在 `MH_FLOW_PER_PROBLEM=1` 且清单列出时才画；图中文字用中文，内容取自 TOPIC_PLAN.md 与 RESULTS.md 的步骤链。

```
DRAWIO PLAN CHECKLIST (from $PLAN_DOC):
[ ] 1. fig_roadmap — 技术路线图 (DrawIO)
[ ] 2. fig_flow_q1 — 问题一求解流程图 (DrawIO)
[ ] 3. fig_flow_q2 — 问题二求解流程图 (DrawIO)
[ ] 4. fig_pipeline — 数据处理 Pipeline (DrawIO)
[ ] 5. tikz_architecture — 模型架构图 (TikZ, if planned)
Total: N DrawIO + M TikZ
```
**每一条都必须在后续步骤中生成。规划清单就是合同。**

**图内文字遵循 `figure_language`，图注跟随论文语言。**

只有已确认的清单将技术路线图分配给 DrawIO 时，才在本步骤生成 `fig_roadmap`。

**⛔ 开题报告 / 文献综述 不画 fig_flow_q1/q2 这些数模专用图。开题只画 fig_roadmap，文献综述不画。**

**⛔ 如果规划清单里有 N 条 DrawIO 图，本步骤结束时必须有 N 个 .drawio 文件和 N 个对应的 .pdf。缺一不可。**

### Step 2: Read DrawIO rules

**MANDATORY**: Read the DrawIO rules before writing ANY .drawio XML:
```bash
cat _utils/drawio_rules.md 2>/dev/null || cat skills/shared-scripts/drawio_rules.md
```

### Step 3: Generate .drawio XML files

**⛔ CRITICAL: DrawIO XML 文件很大（200-500行），必须分段写入，防止输出截断导致空工具调用。**

**正确写法（分 3 段写入：第 1 段 Write 建文件，后两段用 Edit 替换占位）：**

第 1 段——用 **Write** 写 `figures/fig_roadmap.drawio`：文件头 + 前半部分节点，**先把闭合标签一起写上**，中间留一行唯一占位注释：
```xml
<mxfile>
  <diagram name="Page-1">
    <mxGraphModel>
      <root>
        <mxCell id="0"/>
        <mxCell id="1" parent="0"/>
        <!-- 前半部分节点（顶部标题栏 + 左栏 + 前几个阶段） -->
        <!-- 续写 -->
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
```
第 2 段——用 **Edit** 把 `<!-- 续写 -->` 换成"中间部分节点（核心阶段 + 右栏方法）+ 新的一行 `<!-- 续写 -->`"。

第 3 段——用 **Edit** 把 `<!-- 续写 -->` 换成"剩余节点 + 连线和底部"（最后一段不再留占位）。

**每段不超过 150 行。** 一张技术路线图分 3 段，一张流程图分 2-3 段。闭合标签第 1 段就写好，任何一步中断文件都仍是合法 XML。

**⛔ 不要一次用 Write 写完整个大 XML（单次输出过长会被截断），也不要用 Bash heredoc（`cat << 'XMLEOF' >>`）分段追加**：heredoc 写出的文件后续 Edit 会先失败一次，过长的 heredoc 还会整块报 `unexpected EOF`。用上面的 Write + Edit。

按规划清单逐条生成，每张图一个 `.drawio` 文件：

**⛔ 先定信息拓扑，再定版式和配色：**
1. 先把本图压缩成“节点 + 有方向的关系”：哪些步骤串行、哪些子问题并行、哪里真实存在判断、循环、共享内核或跨角色交接。
2. 按拓扑从 `drawio_rules.md` 的版式族中选择：阶段带、分支汇合、泳道、分层架构、控制回路、树/径向、矩阵或横向 pipeline。**不允许先抽模板再硬塞内容。**
3. 先落实指定模板、配色和方向。仅在用户留给自动选择的等价方案中，按工作区路径与图文件名稳定选择方向和卡片形态。保持重跑可复现，用户要求统一版式时可复用。
4. 把每张图的 `layout_family / orientation / palette_family / semantic_shapes` 记录到 `figures/diagram_design_ledger.json`。已有 ledger 时避开已用组合，除非真实拓扑只能使用同一族。
5. 判断、并行、循环、泳道和数据库形状都必须有真实语义才出现。**禁止为了通过检查器伪造判断分支、反馈环或五颜六色的步骤。**

风格约束只保留可读性和语义一致性：低饱和、可灰度辨认；标题可加粗，正文常规字重；同一形状在一张图内只表达一种含义；普通公式、长说明、求解结果与结论性陈述移到正文或结果图表，不把图做成文字墙。输出节点只能写“输出什么量”，不得写该量最终等于多少，也不得写“验证通过、显著优于、结论成立”等研究结论。算法容差、步长和迭代上限属于过程设定，可以保留。

| 图类型 | 文件名示例 | 内容要点 |
|--------|-----------|---------|
| 技术路线图 | `fig_roadmap.drawio` | 表达整篇论文真实依赖：线性阶段、公共内核→子问题分支→汇合、双循环或泳道均可；不得固定三栏 |
| 子问题求解流程图 | `fig_flow_q1.drawio` | 只画该问题真实存在的输入、变换、判断、迭代和输出；没有判断/循环时允许简洁线性或分层流程（统计建模里 `fig_flow_qN` 对应"研究问题N"） |
| 数据处理 Pipeline | `fig_pipeline.drawio` | 横向多阶段、每阶段工具/方法标注 |
| 概念框架图 | `fig_framework.drawio` | 理论模块分层展示，层间大箭头 |
| 指标体系层次图 | `fig_index_hierarchy.drawio` | 目标层→准则层→指标层的树形结构 |
| 模型选择决策树 | `fig_model_decision.drawio` | 从数据特征出发的分支判断 |
| 甘特图/调度方案图 | `fig_gantt.drawio` | 横轴时间+纵轴任务/资源 |
| 网络拓扑/路径图 | `fig_network.drawio` | 节点+边的网络结构 |

⛔ 以下图类型通常不用 DrawIO：需要精密坐标/角度的几何图、含大量 LaTeX 公式的推导图、超过 15 个节点且连边复杂的网络图。简单分层模型架构可以用 DrawIO；跨层密集连线或公式主导时改用 TikZ。

**XML 示例只学习语法，不继承构图：**
- `example_roadmap_hex.drawio`：仅学习已通过结构检查的 mxCell、容器、HTML 换行和导出语法。
- `example_flow.drawio`：学习标准形状、source/target、waypoint 和判断标签。
- 禁止复制任一示例的节点数量、三栏坐标、颜色序列或阶段名称作为新图骨架。示例不是产品模板。

生成前输出一份简短 `DESIGN BRIEF`，至少列出：真实拓扑、所选版式族、选择理由、方向、配色族、可能拥挤点、与本项目已有图的差异。若“选择理由”只写随机或好看，视为未完成设计。

**⛔ 生成求解流程图前必须执行：**
```bash
echo "=== 读取求解流程图示例 ==="
cat _utils/example_flow.drawio 2>/dev/null | head -50
echo "... (参考完整 XML 结构后再生成)"
```

**⛔ 每张图生成后立即验证文件存在：**
```bash
[ -f figures/fig_roadmap.drawio ] && echo "✅ fig_roadmap.drawio created" || echo "❌ MISSING"
```

**⛔ 内容硬门不是人工提醒。** `drawio_check.py` 会扫描所有节点和边标签：出现具体最优值、终止时刻、误差结果、提升比例，或“结论成立/验证通过/显著优于”等宣告式结论时直接 CRITICAL，必须把它们移到正文或数据结果图后才能导出。`精度 1e-6`、`最大迭代 1000` 等明确的算法设定不属于结果泄漏。

### Step 4: Export to PDF + self-check + fix loop (⛔ 最多 3 轮)

**每张 .drawio 文件必须经过：导出 → 自检 → 修复 → 重新导出的循环，最多 3 轮。**

对每张 .drawio 文件，执行以下循环：

```
FOR each figures/*.drawio file:
  FOR round = 1 to 3:
    1. Export: draw.io.exe --export --format pdf --crop
       ⛔ round=1 且 figures/${bn}.pdf 已存在（上面「批量并行导出」已导出）→ 跳过本次导出，直接进第 3 步自检
          （避免把并行导出的成果又重导一遍。仅首轮跳过；自检失败改了 XML 后的后续轮必须重新导出）
    2. If PDF not generated → check XML syntax (ID duplicate, unclosed tags, escaping), fix, CONTINUE to next round
    3. Self-check the XML (Step 5 checklist below):
       - Overlap check (x/y/width/height collision)
       - Edge crossing check (jumpStyle, waypoints)
       - Text overflow check (width vs char count)
       - Spacing consistency
       - Style consistency
       - Size check (within page bounds)
    4. If any check fails → fix the XML, CONTINUE to next round
    5. If all checks pass → BREAK (this file is done)
  END FOR
  If still failing after 3 rounds → fallback to TikZ for this diagram
END FOR
```

**⛔ 首次批量并行导出（省时，可选加速）：** 所有 `.drawio` 相互独立、无依赖，首次导出可并行——draw.io 多实例各自导到不同 `figures/${bn}.pdf`。并发度限 **2**（draw.io 是 Electron 应用，多实例并发偶发抢占用户配置/锁文件，2 是稳妥值）。每张仍挂 60s 超时。跑完后下面逐张循环首轮发现 PDF 已存在即跳过导出、直接自检，**只有自检失败重写 XML 后才对该张重新单独导出**（修复轮内绝不并行）。

> ⚠ **兜底：并行导出是"锦上添花"，不是必须。** 若这段并行导出报错、卡住或某些图没导出成功，**不要纠结**——下面的逐张循环（Step 4 FOR each drawio）会对"缺 PDF 的图"自动补导（单张、可靠）。所以并行块只当"能快就快"，导出失败的交给逐张循环兜底，绝不阻塞。

```bash
_export_one() {
  df="$1"; b=$(basename "$df" .drawio)
  draw.io.exe --export --format pdf --crop --output "figures/${b}.pdf" "$df" >/dev/null 2>&1 &
  _pid=$!
  ( sleep 60 && kill $_pid 2>/dev/null ) & _tmr=$!
  wait $_pid 2>/dev/null; kill $_tmr 2>/dev/null
}
_batch=0
for df in figures/*.drawio; do
  [ -f "$df" ] || continue
  _export_one "$df" &                      # 整个导出函数后台并发
  _batch=$((_batch+1))
  [ $((_batch % 2)) -eq 0 ] && wait        # 每 2 张一批，控并发（draw.io 多实例稳妥值）
done
wait
echo "✅ 首次批量并行导出完成（缺 PDF 的图会在下面逐张循环补导，导出失败不阻塞）"
```

**单张导出命令（修复轮内重导 / 批量遗漏补导用）：**
```bash
draw.io.exe --export --format pdf --crop --output "figures/${bn}.pdf" "$drawio_file" 2>&1 &
DRAWIO_PID=$!
( sleep 60 && kill $DRAWIO_PID 2>/dev/null && echo "⚠ timeout" ) &
TIMER_PID=$!
wait $DRAWIO_PID 2>/dev/null
kill $TIMER_PID 2>/dev/null
```

**自检清单（每轮都过一遍）：**

```
1. [重叠检查] 同行节点：(x1 + width1 + 30) ≤ x2；上下层：(y1 + height1 + 30) ≤ y2
2. [连线遮挡] 所有连线 jumpStyle=arc;jumpSize=6;rounded=1，不穿过节点
3. [文字溢出] 中文 width ≥ 字数×16+40，英文 width ≥ 字符数×8+40，whiteSpace=wrap
4. [间距一致] 同层节点间距差异 ≤ 10px
5. [样式一致] 同类节点 fillColor/strokeColor/fontSize 一致，fontstyle=1
6. [尺寸检查] 总宽度 ≤ pageWidth，总高度 ≤ pageHeight
7. [⛔ 居中检查] 中栏子框和节点必须在虚线框内居中分布，不要左对齐留大片空白。计算：左边距 = (容器宽度 - 内容总宽度) / 2。特别检查：只有 2-3 个节点的行、最后一行（结论阶段）
```

**⛔ 发现问题必须立即修改 XML 并重新导出，不能跳过。3 轮都失败 → 降级到 TikZ 兜底。**

### Step 5: Structure validation loop (⛔ MUST PASS)

对技术路线图和求解流程图运行结构自检脚本。**如果不通过，必须读取示例文件参考后重写，然后重新导出+重新自检，最多 3 轮。**

```bash
# 解析可用 Python：优先用后端注入的 $MH_PYTHON（已排除 Windows 商店占位符 python3），
# 否则在候选里挑一个能真正执行的——占位符跑 -c 会非0退出，自动被淘汰。
PYTHON=""
for _cand in "$MH_PYTHON" python python3 "py -3"; do
    [ -z "$_cand" ] && continue
    if $_cand -c "import sys" >/dev/null 2>&1; then PYTHON="$_cand"; break; fi
done
[ -z "$PYTHON" ] && PYTHON=python

# 技术路线图结构检查 + 强制修复循环
if [ -f figures/fig_roadmap.drawio ]; then
    for ROUND in 1 2 3; do
        echo "=== 技术路线图结构自检 (round $ROUND) ==="
        $PYTHON _utils/drawio_check.py figures/fig_roadmap.drawio roadmap
        if [ $? -eq 0 ]; then
            echo "✅ 技术路线图结构合格"
            break
        fi
        if [ $ROUND -lt 3 ]; then
            echo "⛔ 不合格 — 按 drawio_rules.md 的语义版式族重排..."
            echo ">>> 示例仅用于核对 XML 语法，不得把当前图重新套回三栏模板"
        else
            echo "⛔ 3 轮仍不合格 — 降级到 TikZ"
        fi
    done
fi

# 求解流程图结构检查 + 强制修复循环
for flow in figures/fig_flow_*.drawio; do
    [ -f "$flow" ] || continue
    for ROUND in 1 2 3; do
        echo "=== 求解流程图结构自检: $(basename $flow) (round $ROUND) ==="
        $PYTHON _utils/drawio_check.py "$flow" flow
        if [ $? -eq 0 ]; then
            echo "✅ 流程图结构合格"
            break
        fi
        if [ $ROUND -lt 3 ]; then
            echo "⛔ 不合格 — 按真实流程拓扑重排..."
            echo ">>> example_flow.drawio 只供核对 XML/waypoint 语法，不得补造判断或循环"
        else
            echo "⛔ 3 轮仍不合格 — 降级到 TikZ"
        fi
    done
done

# 其余架构 / pipeline / framework / hierarchy 图也必须过通用 XML、字号和重叠检查。
for diagram in figures/*.drawio; do
    [ -f "$diagram" ] || continue
    case "$(basename "$diagram")" in fig_roadmap.drawio|fig_flow_*.drawio) continue ;; esac
    echo "=== 通用 DrawIO 自检: $(basename "$diagram") ==="
    $PYTHON _utils/drawio_check.py "$diagram" generic
    if [ $? -ne 0 ]; then
        echo "⛔ 通用检查不合格 — 必须按 DESIGN BRIEF 修复并重新导出，不能用模板覆盖真实拓扑"
    fi
done
```

**⛔ 关键：上面的 bash 脚本只是检测框架。Claude 在看到 `⛔ 不合格` 输出后，必须：**
1. **重新读取 `_utils/drawio_rules.md` 的语义版式选择表和本图 DESIGN BRIEF**；需要时只查看示例中的 XML 语法
2. **重写 .drawio XML**（修复结构问题，但不改变真实依赖、不伪造分支）
3. **重新导出 PDF**（`draw.io.exe --export ...`）
4. **重新运行 drawio_check.py** 验证
5. **重复直到通过或 3 轮用完**

**不允许看到 CRITICAL 后跳过不修。**

### Step 5.7: DrawIO 视觉自检（vision LLM，自动修复）

**结构自检（drawio_check.py）只看 XML 结构，看不出导出 PDF 后的真实视觉效果。这一步用 vision LLM 真正"看图"，检查文字溢出/节点重叠/连线穿越/布局松散/配色等结构检查发现不了的问题。**

⛔ **执行原则（避免边缘问题）：**
- **只对 DrawIO 产物跑**：遍历 `figures/*.drawio`，对每个取同名 `.pdf` 跑视觉自检；**不要对数据图 `gen_fig_*` 的 PDF 跑**（那是 matplotlib 图，不归这步管）。
- **每张图每轮只看一次，结论按图片内容记账**（`vision_ledger.py`，账本在 `.mh/vision_ledger.json`）：图没改过就沿用上次结论、不再付费；改过的图才重新看。
- **三种结论**：✅ 通过；⛔ 有问题（列出 ISSUE，必须修，修完重跑本块）；⚠ 没审成（未配置视觉模型、服务不可用、空回复或看不懂的回复）——记为"视觉审查未完成"，不阻塞、会在步骤卡上提示，**不要为此改图或反复重试**。同一轮里视觉服务一报不可用，其余图直接记"没审成"，不再白调。
- **最终质量门（Step 9）读同一份账本**：有问题没修好、或这一版图没有审查记录的，挡住不放。

```bash
# 解析可用 Python：优先用后端注入的 $MH_PYTHON（已排除 Windows 商店占位符 python3），
# 否则在候选里挑一个能真正执行的——占位符跑 -c 会非0退出，自动被淘汰。
PYTHON=""
for _cand in "$MH_PYTHON" python python3 "py -3"; do
    [ -z "$_cand" ] && continue
    if $_cand -c "import sys" >/dev/null 2>&1; then PYTHON="$_cand"; break; fi
done
[ -z "$PYTHON" ] && PYTHON=python
# ⛔ FAST_MODE 代码级门控（与 Step 7.5 一致，不靠散文让 AI 自行判断）：快速模式或用户在高级选项
#   关闭了流程图/TikZ 视觉质检 → 不调 vision，在账本里记"按设置关闭"（步骤卡显示为关闭，不是未完成）。
#   结构自检 drawio_check.py 已在 Step 5.5 执行（纯结构/几何，说重叠就是真重叠）→ 真翻车照样挡。
# ⛔ 块内自检 FAST_MODE（块间不共享变量，须就地 detect）。
FAST_MODE=0; grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
grep -q 'MH_SKIP_DIAGRAM_VISION=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
VL=""
for _cand in "_utils/vision_ledger.py" "${MH_TOOLS_DIR}/vision_ledger.py" "tools/vision_ledger.py"; do
    [ -f "$_cand" ] && { VL="$_cand"; break; }
done
DRAWIO_PDFS=()
for drawio_src in figures/*.drawio; do
    [ -f "$drawio_src" ] || continue
    pdf="figures/$(basename "$drawio_src" .drawio).pdf"
    [ -f "$pdf" ] && DRAWIO_PDFS+=("$pdf")   # 没导出 PDF 的不在这里审（Step 4 负责导出）
done
if [ -z "$VL" ]; then
    echo "🟥 找不到 vision_ledger.py（_utils/、\$MH_TOOLS_DIR 都没有）：本轮 DrawIO 图视觉审查未完成"
elif [ "$FAST_MODE" = "1" ]; then
    echo "⚡ 已按设置跳过 DrawIO 视觉自检（省 API）；结构自检 drawio_check.py 仍照跑。"
    $PYTHON "$VL" disable --kind drawio --reason "快速模式或已在高级选项关闭流程图视觉质检"
elif [ "${#DRAWIO_PDFS[@]}" -gt 0 ]; then
    $PYTHON "$VL" review --kind drawio "${DRAWIO_PDFS[@]}"
fi
```

**⛔ 当某张图返回 `ISSUE` 时，你必须逐步执行修复（不是只跑上面的检测命令）：**
1. 用 **Read 工具**读取该图的 `.drawio` XML（如 `figures/fig_roadmap.drawio`）
2. 根据 vision 反馈的每条 ISSUE 定位问题并修改 XML：
   - "文字溢出/截断" → 加大节点 `width` 或缩短文字、加 `whiteSpace=wrap`
   - "节点重叠/紧贴" → 调整 `x/y` 坐标拉开间距（同行边到边 ≥30px）
   - "连线穿过节点" → 改走向、加 `jumpStyle=arc`、绕行
   - "布局左对齐留白" → 重算居中坐标（左边距=(容器宽-内容宽)/2）
   - "出现 HTML 代码/黑背景" → 检查 `html=1`、去掉 `shadow=1`、`background=none`
   - ⛔ **"连线缺失/不对称/节点孤立/三行结构不一致"** → 先对照规划（TOPIC_PLAN.md 或赛题分析里这张图的说明）和正文的模型设定，确认这条关系在研究里**真实存在**才补线；不存在就别为对称补线——改用分组框把并列项框在一起再整体连一条线、或调整布局让孤立感消失。⛔ 绝不为了视觉对称画出研究里没有的关系（例：三个指标维度本应都汇入综合得分，却为了每行都有箭头而把它们分别连到"控制变量""空间权重"）。看图模型只看版面、不知道每条线的含义，它建议的连线要你核对语义后再采纳。
3. **重新导出 PDF**：`draw.io.exe --export --format pdf --crop --output "figures/${bn}.pdf" "figures/${bn}.drawio"`
4. **重跑上面的代码块**：只有改过的图会重新付费看，没改的沿用结论
5. 一次把这张图的全部 ISSUE 改好再重跑——同一张图一小时内最多看 4 个版本，改一点审一次会很快用完；有问题没修好的图最终质量门会挡住，不能当成合格产物

### Step 6: Plan reconciliation loop (⛔ 缺一不可)

**逐条对照规划清单，缺失的必须补生成。循环直到全部齐全。**

```bash
echo "=== DrawIO plan reconciliation ==="
echo "Planned:"
grep -E 'DrawIO-[0-9]' PROBLEM_ANALYSIS.md 2>/dev/null
# 统计建模：流程/架构图清单在 TOPIC_PLAN.md 的 FIGURE_MANIFEST（DrawIO/TikZ 段）里
[ -f TOPIC_PLAN.md ] && awk '/<!-- BEGIN FIGURE_MANIFEST -->/{m=1;next} /<!-- END FIGURE_MANIFEST -->/{m=0} m && /^[[:space:]]*\*\*/{cap=(tolower($0) ~ /html|drawio|tikz/);next} m && cap && /^[[:space:]]*-[[:space:]]+(fig_|tikz_)/' TOPIC_PLAN.md
echo ""
echo "Generated:"
ls -1 figures/*.drawio 2>/dev/null
echo ""
echo "Exported PDFs:"
ls -1 figures/fig_roadmap.pdf figures/fig_flow_*.pdf figures/fig_pipeline*.pdf figures/fig_framework*.pdf figures/fig_index_*.pdf figures/fig_model_*.pdf figures/fig_network*.pdf 2>/dev/null
```

**⛔ 对照上面的输出：**
1. 规划清单中的每一条，是否都有对应的 `.drawio` 文件？
2. 每个 `.drawio` 文件是否都有对应的 `.pdf`？
3. 如果有缺失 → **立即回到 Step 3 补生成该图的 .drawio XML → 导出 PDF → 自检**
4. **重复本步骤直到所有规划项都有 .drawio + .pdf**
5. 如果某张图反复失败（3 轮），启用跨工具兜底：DrawIO 失败 → TikZ，TikZ 失败 → DrawIO（简化版）

**⛔ 校验完成后，更新 DRAWIO PLAN CHECKLIST 状态：**
```
DRAWIO PLAN CHECKLIST (reconciliation):
[✅] 1. fig_roadmap — figures/fig_roadmap.drawio + figures/fig_roadmap.pdf (exists, XXX bytes)
[✅] 2. fig_flow_q1 — figures/fig_flow_q1.drawio + figures/fig_flow_q1.pdf (exists)
[❌] 3. fig_flow_q2 — MISSING — need to generate
[✅] 4. fig_pipeline — figures/fig_pipeline.drawio + figures/fig_pipeline.pdf (exists)
Result: 3/4 complete, 1 MISSING → go back to Step 3 for fig_flow_q2
```

### Step 7: Generate TikZ diagrams (if planned)

**如果规划清单中有 TikZ 类型的图，在此步骤生成。**

⛔⛔ **TikZ 物理尺寸 vs 字号匹配规则（避免"文字撞主图/标注互叠"陷阱）**：

TikZ 默认 1 单位 = 1cm，常见字号物理尺寸：
- `\small` ≈ 0.35 cm
- `\footnotesize` ≈ 0.30 cm
- `\tiny` ≈ 0.20 cm

⛔ **铁律**：任何标注节点的"可用空间"必须 **≥ 字号 × 2**（留 50% 留白）。

❌ **典型陷阱**（每条都会引发布局错乱）：
1. **画 2.20m × 0.30m 板凳直接写 `(0,0) rectangle (2.20, 0.30)`** → 实际 2.2cm × 0.3cm，字号都 0.35cm 比图还高 → 文字撑爆
2. **多层标注间距 < 0.5cm** → 两个 `\small` 字号文字（各 0.35cm）几乎贴一起
3. **`rotate=90` 长文字 + 短 y 跨度** → 文字溢出图形上下边界，叠到主图上
4. **`\resizebox{\textwidth}{!}{tikzpicture}` 后字号被等比放大** → 标注位置不变但文字变大几倍 → 全叠

✅ **正确做法**：
```latex
% 真实尺寸 < 5cm 的几何示意图，scale 必须 ≥ 2.0
\begin{tikzpicture}[scale=2.5, ... ]   % ← 关键：scale 拉开物理距离，字号不变
  \draw (0,0) rectangle (2.20, 0.30);  % 实际渲染 5.5cm × 0.75cm
  % 多层标注每层间距 ≥ 0.5cm（字号 0.35 × 2.5 scale = 0.875 视觉，留白足够）
  \draw (0,-0.30) -- (2.20,-0.30) ...  % 第 1 层
  \draw (0,-0.70) -- (2.20,-0.70) ...  % 第 2 层（间距 0.40 × 2.5 = 1.0cm 视觉）
\end{tikzpicture}
```

❌ **`\adjustbox{max width=\textwidth}` 用法**：图本身 > textwidth 才用，**绝不用来"放大小图"**——会让字撑爆位置

📐 **快速判断原则**：
- 以插入论文后的最终有效字号、线宽和节点净空为准，不用独立图的原始厘米尺寸机械决定 `scale`
- 小型几何图可自然占较小宽度；密集结构图应先重排、改方向或拆图，不能靠固定 `scale=2.0+` 放大
- 标注净空必须大于文字实际边界；多标签时使用散射定位或引线，并在最终 PDF 复核

1. Read TikZ rules:
```bash
cat _utils/tikz_rules.md 2>/dev/null || cat skills/shared-scripts/tikz_rules.md
cat _utils/tikz_style_families.md 2>/dev/null || cat skills/shared-scripts/tikz_style_families.md
```

2. Write TikZ code to `figures/tikz_diagrams.tex`.

3. **Compile + fix loop (最多 3 轮)：**

```
FOR round = 1 to 3:
  1. Compile: xelatex -interaction=nonstopmode -output-directory=figures figures/tikz_diagrams.tex
  2. If compilation fails:
     - Check: math mode paired? (\usetikzlibrary missing? align= attribute? xelatex for Chinese?)
     - Fix the .tex file
     - CONTINUE to next round
  3. Run tikz_check.sh:
     bash _utils/tikz_check.sh figures/tikz_diagrams.tex
  4. If CRITICAL issues found:
     - Fix the .tex file (semantic styles, overlap, final-size text, edge routing)
     - CONTINUE to next round
  5. If all pass → BREAK
END FOR
If still failing after 3 rounds → fallback to DrawIO (simplified version, no formulas)
```

**编译命令：**
```bash
xelatex -interaction=nonstopmode -output-directory=figures figures/tikz_diagrams.tex 2>&1 | tail -10
```

**tikz_check.sh 自检（编译成功后必须执行）：**
```bash
for texfile in figures/tikz_*.tex figures/tikz_diagrams.tex; do
    [ -f "$texfile" ] || continue
    echo "=== TikZ 自检: $(basename $texfile) ==="
    # ⛔ 用文件存在判断选版本，别用 ||：tikz_check.sh 报 CRITICAL 时退出非0，
    #    会被 || 误当成"_utils 版不可用"而重复跑一遍备用版 + 甩"找不到文件"噪声。
    if [ -f _utils/tikz_check.sh ]; then
        bash _utils/tikz_check.sh "$texfile" 2>/dev/null
    else
        bash skills/shared-scripts/tikz_check.sh "$texfile" 2>/dev/null
    fi
    if [ $? -gt 0 ]; then
        echo "⛔ 有 CRITICAL 问题 — 必须修复后重新编译"
    fi
done
```

**⛔ tikz_check.sh 报告的所有 CRITICAL 必须修复后重新编译。不允许带着 CRITICAL 完成步骤。**

**手动内容自检（编译成功 + tikz_check 通过后过一遍）：**
- [ ] 所有节点文字完整可见，没有被截断
- [ ] 连线没有穿过其他节点或文字
- [ ] 箭头方向正确（因果关系/数据流向）
- [ ] 数学公式渲染正确（变量名/希腊字母/上下标）
- [ ] 视觉语言与论文整体一致；配色可黑白/单色/多类别，但不只靠颜色传义
- [ ] 节点按真实边界留白、同层对齐；非对称布局若忠实表达依赖同样合法
- [ ] 主体文字在论文最终插入尺寸下仍约 8pt 以上，未用整体缩小掩盖拥挤
- [ ] 判断分支、反馈回路、汇聚点和边标签均无歧义

**如果没有 TikZ 图需要生成 → 跳过此步骤。**

### Step 7.5: TikZ 视觉自检（vision LLM，自动修复）

**对每个编译成功的 TikZ PDF，用 vision LLM 检查布局质量。每张图每轮只看一次，结论按图片内容记账（同 Step 5.7）。**

**⛔ 本块任何模式都要执行（含快速模式）**：块内会自行 detect FAST_MODE——快速模式下不调 vision，只在账本里记"按设置关闭"；几何自检仍由最终 gate 执行。

**⛔ 没审成（未配置视觉模型、服务不可用、空回复/看不懂的回复）记为"视觉审查未完成"，不阻塞、不要为此改图或反复重试。**

**⛔ 执行方式：先运行下面的代码块；某张图返回 ISSUE 时，用 Read 工具读取它的 TikZ .tex 源码，按反馈修改（调整坐标/间距/节点宽度/颜色），用 Edit 工具写回，重新编译 xelatex，再重跑本块。没改过的图沿用结论、不会重复付费；一次把同一张图的问题改全再重跑。**

```bash
# 解析可用 Python：优先用后端注入的 $MH_PYTHON（已排除 Windows 商店占位符 python3），
# 否则在候选里挑一个能真正执行的——占位符跑 -c 会非0退出，自动被淘汰。
PYTHON=""
for _cand in "$MH_PYTHON" python python3 "py -3"; do
    [ -z "$_cand" ] && continue
    if $_cand -c "import sys" >/dev/null 2>&1; then PYTHON="$_cand"; break; fi
done
[ -z "$PYTHON" ] && PYTHON=python
mkdir -p _tmp

# ⛔ 关键：扫描所有 figures/*.pdf，找有对应 .tex 且含 \begin{tikzpicture} 的文件
#    不只限 tikz_*.pdf 前缀，因为 AI 可能把 TikZ 图命名成 fig_xxx.pdf（如几何示意）
#    这样无论 AI 怎么命名都能兜底自检
TIKZ_PDFS=()
for pdf in figures/*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf" .pdf)
    # ⛔ 只跳过"真的由 drawio 生成"的图（存在同名 .drawio，已在 Step 5.7 单独查）。
    #    注意：不能仅凭 fig_arch/fig_flow 前缀就跳——AI 也可能用 TikZ 画架构/流程图
    #    （有 fig_arch_xxx.tex + .pdf、没 .drawio）。那种若也被跳过，就 tikz 不查、
    #    drawio 也够不着 → 两头裸奔。所以前缀命中还要叠加"确有 .drawio"才跳。
    if [ -f "figures/${bn}.drawio" ]; then
        continue
    fi
    # 同名 .tex 存在 + 含 tikzpicture → 是 TikZ 图（grep 不写反斜杠：本机 Bash 会把 \\ 吃成 \）
    tex_candidate="figures/${bn}.tex"
    if [ -f "$tex_candidate" ] && grep -q 'begin{tikzpicture}' "$tex_candidate" 2>/dev/null; then
        TIKZ_PDFS+=("$pdf")
    elif [ "${bn#tikz_}" != "$bn" ]; then
        # 备用：以 tikz_ 前缀命名的也算（即使 tex 不在标准位置）
        TIKZ_PDFS+=("$pdf")
    fi
done

# ⛔ FAST_MODE 代码级门控（块间不共享变量，须就地 detect）：快速模式或用户在高级选项关闭了
#   流程图/TikZ 视觉质检 → 不调 vision，账本记"按设置关闭"；几何自检 tikz_check.sh 在最终 gate 仍照跑。
FAST_MODE=0; grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
grep -q 'MH_SKIP_DIAGRAM_VISION=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
VL=""
for _cand in "_utils/vision_ledger.py" "${MH_TOOLS_DIR}/vision_ledger.py" "tools/vision_ledger.py"; do
    [ -f "$_cand" ] && { VL="$_cand"; break; }
done
if [ "${#TIKZ_PDFS[@]}" -eq 0 ]; then
    echo "ℹ 未找到 TikZ 图 PDF（扫描 figures/*.pdf + 同名 .tex 含 tikzpicture），跳过视觉自检"
elif [ -z "$VL" ]; then
    echo "🟥 找不到 vision_ledger.py（_utils/、\$MH_TOOLS_DIR 都没有）：本轮 TikZ 图视觉审查未完成"
elif [ "$FAST_MODE" = "1" ]; then
    echo "⚡ 已按设置跳过 TikZ 视觉自检（省 API）；几何自检(tikz_check.sh)仍在最终 gate 执行。"
    $PYTHON "$VL" disable --kind tikz --reason "快速模式或已在高级选项关闭 TikZ 视觉质检"
else
    # 逐张 PDF→PNG（PyMuPDF 200 DPI）后看一次；按原 PDF 内容记账
    $PYTHON "$VL" review --kind tikz "${TIKZ_PDFS[@]}"
    echo ">>> 有 ISSUE 的图：读取 figures/<图名>.tex（或 tikz_diagrams.tex），按反馈改节点坐标/间距/宽度/颜色，重新编译后再跑本块"
    echo ">>> 常见修复：scale 不够大时加 \"scale=2.0\"；标注间距 < 0.5cm 时拉到 0.8cm+；rotate=90 长文字需要给 y 跨度留 1.5cm+"
fi
```

### Step 8: Update latex_includes.tex

为所有 DrawIO/TikZ 导出的 PDF **追加** LaTeX include 片段到 `figures/latex_includes.tex`。

**⛔ 注意：前一步 paper-figure 已经在 latex_includes.tex 中写入了数据图的 include 片段。本步骤只追加 DrawIO/TikZ 图的片段，不要覆盖已有内容。使用 `>>` 追加而非 `>` 覆盖。**

**⛔ 图片尺寸（width 决定实际大小，height 只是防止极高的图占满整页的上限）：**

> ⚠️ 关键认知：在 `keepaspectratio` 下，最终尺寸取 width / height 两个约束里**更小**的那个。所以 **height 永远只会把图压小，不会放大**。height 设太小（如 `0.38\textheight`）会让竖版/方形的流程图、决策树被压到只有半页宽，看不清。下表的 height 是**宽松的防溢出上限**，正常情况让 width 主导。

| 图类型 | width | height（仅防溢出上限） |
|--------|-------|--------|
| 技术路线图 | `\textwidth` | `0.7\textheight` |
| Pipeline 图 | `\textwidth` | `0.55\textheight` |
| 概念框架图 | `0.9\textwidth` | `0.65\textheight` |
| 求解流程图 | `0.82\textwidth` | `0.55\textheight` |
| 决策树 | `0.82\textwidth` | `0.6\textheight` |
| 指标体系 | `0.9\textwidth` | `0.55\textheight` |
| 网络拓扑 | `0.7\textwidth` | `0.7\textheight` |

⛔ 所有图必须有 `keepaspectratio`。
**⛔⛔ caption 长度铁律（防「流程图名字太长」）**：caption 只写图的类别/主题，≤ 20 个汉字（英文 ≤ 12 词），如「求解流程图」「整体技术路线图」「系统架构图」。禁止把整段方法描述、模型名罗列、步骤枚举塞进 caption。详细说明写进正文。
**⛔⛔ 尺寸铁律（防「流程图占太大」）**：竖向长条流程图按 width 缩放后自然高度常超一页，`keepaspectratio` 下 height 上限会反成实际尺寸→图撑满整页。上表 height 上限已一律压到 ≤ 0.7\textheight，**禁止回调到 0.8/0.85**。更根本的解法在布局：**流程图优先横向（左→右）或泳道/网格布局，不要画成纯竖向长条**；竖向仅在强上下依赖（如迭代循环）时才用，并把并列分支横向摊开压低总高。目标出图宽高比接近 4:3~16:9，不要接近或超过 1:1.5 的瘦高比。

**⛔ Captions must match paper language.**

```latex
% === 技术路线图 ===
\begin{figure}[H]
\centering
\includegraphics[width=\textwidth,height=0.7\textheight,keepaspectratio]{figures/fig_roadmap.pdf}
\caption{整体技术路线图}\label{fig:roadmap}
\end{figure}
```

**⛔⛔⛔ TikZ 图必须也写进 latex_includes.tex（最常被漏！）：**
TikZ 编译产出 `figures/tikz_diagrams.pdf`（如果分多个 .tex 则是 `figures/tikz_*.pdf`，可能多页）。
**每一个 TikZ PDF 都必须像 DrawIO 一样，在 latex_includes.tex 里有一个 `\includegraphics` 图块**，
否则写作步骤读 latex_includes.tex 时看不到 TikZ 图，论文里就会缺图。

```latex
% === TikZ 几何/算法/架构图 ===
\begin{figure}[H]
\centering
\includegraphics[width=0.85\textwidth,height=0.85\textheight,keepaspectratio]{figures/tikz_diagrams.pdf}
\caption{弦长递推几何关系示意}\label{fig:tikz_geom}
\end{figure}
```
- 如果一个 `tikz_diagrams.tex` 里画了多张图（多个 `\begin{tikzpicture}`），编译出的 PDF 是多页。
  必须先用 `pdfseparate figures/tikz_diagrams.pdf figures/tikz_diagrams_%d.pdf` 拆成单页，
  或在 .tex 里每张图单独 `\newpage`，然后为**每一页/每一张** TikZ 图各写一个 `\includegraphics` 块，
  caption 与规划清单里的 TikZ 条目一一对应。
- ⛔ caption 必须与论文语言一致（中文论文用中文 caption）。

```latex
% === 速度传递算法流程图 ===
\begin{figure}[H]
\centering
\includegraphics[width=0.85\textwidth,height=0.85\textheight,keepaspectratio]{figures/tikz_diagrams_2.pdf}
\caption{速度传递与刚体杆约束求解流程}\label{fig:tikz_algo}
\end{figure}
```

**⛔ 追加后自检：**
```bash
echo "=== latex_includes.tex 追加验证 ==="
# 1. 检查每个 DrawIO PDF 是否都有对应的 \includegraphics
for pdf in figures/fig_roadmap.pdf figures/fig_flow_*.pdf figures/fig_pipeline*.pdf figures/fig_framework*.pdf figures/fig_index_*.pdf figures/fig_network*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    if grep -q "$bn" figures/latex_includes.tex 2>/dev/null; then
        echo "✅ $bn has include entry"
    else
        echo "❌ $bn MISSING from latex_includes.tex — must append"
    fi
done
# 1b. ⛔ 检查每个 TikZ PDF（含多页拆分）是否都有 \includegraphics —— 最常被漏
for tpdf in figures/tikz_diagrams.pdf figures/tikz_diagrams_*.pdf figures/tikz_*.pdf; do
    [ -f "$tpdf" ] || continue
    tbn=$(basename "$tpdf")
    if grep -q "$tbn" figures/latex_includes.tex 2>/dev/null; then
        echo "✅ TikZ $tbn has include entry"
    else
        echo "❌ TikZ $tbn MISSING from latex_includes.tex — must append a figure block for it"
    fi
done
# 2. 检查 label 是否有重复
DUPS=$(grep -oh '\\label{[^}]*}' figures/latex_includes.tex 2>/dev/null | sort | uniq -d)
[ -z "$DUPS" ] && echo "✅ No duplicate labels" || echo "❌ Duplicate labels: $DUPS"
```
**如果有 ❌，立即修复（追加缺失的 include 或修复重复 label）。TikZ 的 ❌ 尤其不能放过。**

### Step 9: Final quality gate

```bash
echo "=========================================="
echo "  DRAWIO/TIKZ QUALITY GATE"
echo "=========================================="
GATE_FAIL=0
PYTHON=""
for _cand in "$MH_PYTHON" python python3 "py -3"; do
    [ -z "$_cand" ] && continue
    if $_cand -c "import sys" >/dev/null 2>&1; then PYTHON="$_cand"; break; fi
done
[ -z "$PYTHON" ] && PYTHON=python

# DrawIO diagrams
DRAWIO_COUNT=$(ls figures/*.drawio 2>/dev/null | wc -l)
DRAWIO_PDF=0
for df in figures/*.drawio; do
    [ -f "$df" ] || continue
    bn=$(basename "$df" .drawio)
    [ -f "figures/${bn}.pdf" ] && DRAWIO_PDF=$((DRAWIO_PDF+1))
done
if [ "$DRAWIO_COUNT" -gt 0 ] && [ "$DRAWIO_PDF" -eq "$DRAWIO_COUNT" ]; then
    echo "✅ DrawIO: $DRAWIO_COUNT .drawio files, all exported to PDF"
elif [ "$DRAWIO_COUNT" -gt 0 ]; then
    echo "❌ DrawIO: $DRAWIO_COUNT .drawio but only $DRAWIO_PDF PDFs"; GATE_FAIL=$((GATE_FAIL+1))
else
    echo "❌ No DrawIO diagrams generated"; GATE_FAIL=$((GATE_FAIL+1))
fi

if [ "$DRAWIO_COUNT" -gt 0 ]; then
    if [ ! -s figures/diagram_design_ledger.json ]; then
        echo "❌ 缺少 figures/diagram_design_ledger.json — 无法追溯版式选择或避免同质化"
        GATE_FAIL=$((GATE_FAIL+1))
    elif ! $PYTHON -c "import json; d=json.load(open('figures/diagram_design_ledger.json',encoding='utf-8')); assert isinstance(d.get('diagrams'),list) and d['diagrams']" >/dev/null 2>&1; then
        echo "❌ diagram_design_ledger.json 不是有效的 {'diagrams': [...]} 结构"
        GATE_FAIL=$((GATE_FAIL+1))
    else
        echo "✅ diagram_design_ledger.json 可读取"
    fi
fi

for df in figures/*.drawio; do
    [ -f "$df" ] || continue
    bn=$(basename "$df")
    case "$bn" in
        fig_roadmap.drawio) dtype=roadmap ;;
        fig_flow_*.drawio) dtype=flow ;;
        *) dtype=generic ;;
    esac
    $PYTHON _utils/drawio_check.py "$df" "$dtype"
    [ $? -ne 0 ] && GATE_FAIL=$((GATE_FAIL+1))
done

# 视觉审查结算：读 Step 5.7 / 7.5 记下的账本（与步骤卡同一口径）。
#   ISSUE = 发现问题还没修好 → 挡；MISSING = 这一版图没有审查记录（改了图没重审、或没跑 5.7/7.5）→ 挡；
#   UNREVIEWED = 视觉审查未完成（服务不可用/未配置/看不懂的回复/次数用完）→ 只提示，不挡、不要为此改图。
VISION_INCOMPLETE=0
FAST_MODE=0; grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
grep -q 'MH_SKIP_DIAGRAM_VISION=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
VL=""
for _cand in "_utils/vision_ledger.py" "${MH_TOOLS_DIR}/vision_ledger.py" "tools/vision_ledger.py"; do
    [ -f "$_cand" ] && { VL="$_cand"; break; }
done
_vision_status() {  # $1=kind，其余=应审的图
    local kind="$1"; shift
    local out rc
    out=$($PYTHON "$VL" status --kind "$kind" "$@" 2>&1); rc=$?
    echo "$out"
    if ! echo "$out" | grep -q '^SUMMARY '; then
        echo "⚠ $kind 视觉审查结算没跑成（见上方输出）：记为视觉审查未完成"; VISION_INCOMPLETE=1; return
    fi
    [ "$rc" -ne 0 ] && { echo "❌ $kind 视觉审查：有问题未修好或缺审查记录（见上方 ISSUE/MISSING）"; GATE_FAIL=$((GATE_FAIL+1)); }
    echo "$out" | grep -q '^UNREVIEWED ' && VISION_INCOMPLETE=1
}
DRAWIO_PDFS=()
for drawio_src in figures/*.drawio; do
    [ -f "$drawio_src" ] || continue
    pdf="figures/$(basename "$drawio_src" .drawio).pdf"
    [ -f "$pdf" ] && DRAWIO_PDFS+=("$pdf")
done
if [ "$FAST_MODE" = "1" ]; then
    echo "ℹ DrawIO/TikZ 视觉自检已按设置关闭"
elif [ -z "$VL" ]; then
    echo "⚠ 找不到 vision_ledger.py：视觉审查记为未完成（不挡）"; VISION_INCOMPLETE=1
elif [ "${#DRAWIO_PDFS[@]}" -gt 0 ]; then
    _vision_status drawio "${DRAWIO_PDFS[@]}"
fi

# TikZ (if planned)
# 统计建模的 TOPIC_PLAN.md 只在 FIGURE_MANIFEST 真列了 tikz_ 图名时才算规划了 TikZ（manifest 段标题里的"TikZ"字样不算）
if grep -qi 'tikz\|TikZ\|模型架构\|变量关系' PROBLEM_ANALYSIS.md 2>/dev/null \
   || { [ -f TOPIC_PLAN.md ] && awk '/<!-- BEGIN FIGURE_MANIFEST -->/,/<!-- END FIGURE_MANIFEST -->/' TOPIC_PLAN.md | grep -qE '^[[:space:]]*-[[:space:]]+tikz_'; }; then
    if ls figures/tikz_*.tex 2>/dev/null > /dev/null || [ -f figures/tikz_diagrams.tex ]; then
        echo "✅ TikZ source files exist"
        # Run tikz_check.sh on each TikZ file
        for texfile in figures/tikz_*.tex figures/tikz_diagrams.tex; do
            [ -f "$texfile" ] || continue
            bash _utils/tikz_check.sh "$texfile" 2>/dev/null
            TC_EXIT=$?
            if [ "$TC_EXIT" -gt 0 ]; then
                echo "❌ tikz_check.sh found $TC_EXIT CRITICAL issues in $(basename $texfile)"
                GATE_FAIL=$((GATE_FAIL+1))
            fi
        done
        # Check compiled PDFs exist
        TIKZ_PDF=0
        for tf in figures/tikz_*.tex figures/tikz_diagrams.tex; do
            [ -f "$tf" ] || continue
            bn=$(basename "$tf" .tex)
            [ -f "figures/${bn}.pdf" ] && TIKZ_PDF=$((TIKZ_PDF+1))
        done
        [ "$TIKZ_PDF" -gt 0 ] && echo "✅ TikZ compiled PDFs: $TIKZ_PDF" || { echo "❌ TikZ source exists but no compiled PDF"; GATE_FAIL=$((GATE_FAIL+1)); }
    else
        echo "❌ TikZ planned but no .tex files"; GATE_FAIL=$((GATE_FAIL+1))
    fi
fi

# ⛔ 结算 Step 7.5 的 TikZ 视觉自检（静态几何 tikz_check.sh 抓不到的遮挡靠这里守门），口径同上方 DrawIO。
#   按实际产物收集（与 Step 7.5 同口径），不看规划里有没有写 TikZ。
TIKZ_PDFS=()
for pdf in figures/*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf" .pdf)
    [ -f "figures/${bn}.drawio" ] && continue
    if { [ -f "figures/${bn}.tex" ] && grep -q 'begin{tikzpicture}' "figures/${bn}.tex" 2>/dev/null; } || [ "${bn#tikz_}" != "$bn" ]; then
        TIKZ_PDFS+=("$pdf")
    fi
done
if [ "$FAST_MODE" != "1" ] && [ -n "$VL" ] && [ "${#TIKZ_PDFS[@]}" -gt 0 ]; then
    _vision_status tikz "${TIKZ_PDFS[@]}"
fi

# 最终矢量 PDF：字体嵌入、真实插入后字号和高置信文字压盖
PYTHON="${MH_PYTHON:-python}"
"$PYTHON" _utils/figure_pdf_quality_check.py figures --paper paper
FPDF_RC=$?
[ "$FPDF_RC" -eq 0 ] || { echo "❌ 图 PDF 终检失败（exit=$FPDF_RC）"; GATE_FAIL=$((GATE_FAIL+1)); }

# latex_includes.tex updated with DrawIO/TikZ entries
if [ -s figures/latex_includes.tex ]; then
    echo "✅ latex_includes.tex exists"
    # 检查是否包含 DrawIO 图的 include
    DRAWIO_IN_INCLUDES=$(grep -c 'fig_roadmap\|fig_flow\|fig_framework\|fig_pipeline\|fig_index\|fig_model\|fig_network\|fig_gantt\|tikz_' figures/latex_includes.tex 2>/dev/null); DRAWIO_IN_INCLUDES=${DRAWIO_IN_INCLUDES:-0}
    if [ "$DRAWIO_IN_INCLUDES" -gt 0 ]; then
        echo "✅ latex_includes.tex contains $DRAWIO_IN_INCLUDES DrawIO/TikZ entries"
    else
        echo "❌ latex_includes.tex exists but has NO DrawIO/TikZ entries — paper will miss diagrams"
        GATE_FAIL=$((GATE_FAIL+1))
    fi
else
    echo "❌ latex_includes.tex missing"; GATE_FAIL=$((GATE_FAIL+1))
fi

# No tiny PDFs
for pdf in figures/fig_roadmap.pdf figures/fig_flow_*.pdf figures/fig_pipeline*.pdf figures/fig_framework*.pdf; do
    [ -f "$pdf" ] || continue
    sz=$(wc -c < "$pdf")
    [ "$sz" -lt 5000 ] && { echo "❌ $(basename $pdf) only $sz bytes — likely broken"; GATE_FAIL=$((GATE_FAIL+1)); }
done

echo ""
if [ "$GATE_FAIL" -ne 0 ]; then
    echo "❌ $GATE_FAIL FAILURES — fix and re-run"
elif [ "$VISION_INCOMPLETE" = "1" ]; then
    echo "⚠ DETERMINISTIC CHECKS PASSED · VISION NOT COMPLETED（不得记录为 ALL PASSED）"
else
    echo "✅ ALL PASSED"
fi
```

**⛔ If GATE_FAIL > 0:**
1. **逐个修复每个 ❌ 项**（重新生成 .drawio → 导出 → 自检，或重新编译 TikZ，或追加 latex_includes）
2. **重新运行本质量门脚本**
3. **重复直到 GATE_FAIL = 0**
4. **不允许带着任何 ❌ 结束本步骤。** 如果某张图反复失败，启用跨工具兜底（DrawIO↔TikZ）

**⛔ 质量门全部通过后，输出最终 CHECKLIST 确认：**
```
DRAWIO PLAN CHECKLIST (FINAL):
[✅] 1. fig_roadmap — figures/fig_roadmap.pdf (XX KB) — drawio_check PASS
[✅] 2. fig_flow_q1 — figures/fig_flow_q1.pdf (XX KB) — drawio_check PASS
[✅] 3. fig_flow_q2 — figures/fig_flow_q2.pdf (XX KB) — drawio_check PASS
[✅] 4. fig_pipeline — figures/fig_pipeline.pdf (XX KB)
[✅] latex_includes.tex — contains 4 DrawIO entries
ALL COMPLETE — paper-figure-drawio step finished successfully
```

## Key Rules

- DrawIO .drawio files export to PDF via `draw.io.exe --export --format pdf --crop`
- Headings may be bold; ordinary node text uses regular weight. Body text must remain about 8pt or larger at final paper size.
- Primary edges normally use 1.8-2.2px; secondary/feedback edges use 1.2-1.6px. Do not make every border and arrow 3px.
- Crossing edges use `jumpStyle=arc`; non-crossing orthogonal edges need not add decorative jumps.
- ⛔ Edges must NOT cross nodes or obscure text
- Component spacing follows final text bounds and connector lanes, normally 24-48px; align related nodes, not every unrelated object to one rigid grid.
- Palette is selected from the low-saturation families in `drawio_rules.md`; no universal academic-blue default and no rainbow stage coloring.
- Each mxCell id must be globally unique
- Chinese text in UTF-8, XML special chars must be escaped
- ⛔ No `shadow=1`, no XML comments, no `shape=callout`
- ⛔ All nodes must have `html=1` (including edge labels)
- ⛔ No in-figure title — titles managed by LaTeX `\caption{}`
- ⛔ 3 rounds DrawIO fail → fallback to TikZ; 3 rounds TikZ fail → fallback to DrawIO
