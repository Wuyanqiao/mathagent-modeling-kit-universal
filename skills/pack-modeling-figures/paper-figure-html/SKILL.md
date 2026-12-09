---
name: paper-figure-html
description: "用 HTML+CSS 画流程图/技术路线图/系统架构图/流水线/框架矩阵图，再用 Electron printToPDF 转成矢量 PDF 供论文 \\includegraphics 引用。paper-figure-drawio 的 HTML 平替（默认）。当用户说\"画HTML图\"、\"技术路线图\"、\"流程图\"或需要论文非数据类示意图时使用。"
---

# Paper Figure — HTML/CSS 矢量图（Sub-step）

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, `ab_diagram_mode`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.
>
> **Enhanced Kit Capabilities (v1.2)**:
> - **CNS 顶刊构图与角色配色（离线可用 + 可选 3×2 预览板）**：画复杂跨学科框架/路线图前，可调用 `plan_figure_pack` / `search_cns_references`（`mma cns search --contact-sheet`）参考 *Cell / Nature / Science* 构图笔记与预览拼图，或用 `plot_utils.cns_css_vars('cns:energy-env')` 获取经 WCAG 审计的标准角色 CSS 变量（`--mh-primary`、`--mh-accent`、`--mh-surface`、`--mh-border`、`--mh-neutral`），让流程图与同篇数据图色系高度统一。
> - **核心主图 A/B 双候选选优**：当 `.mh/writing_spec.json` 中 `ab_diagram_mode != "off"` 且正在绘制核心门面图（`fig_roadmap` / `fig_arch_overview` / `fig_framework`）时，可先分别生成两种不同拓扑（如横向阶段流 `A` 与分层矩阵 `B`）至 `figures/_ab/<fig_name>/A.html|pdf|png` 与 `B.html|pdf|png`（均需通过 `html_pdf_check` 与 `--geom-check --norm-check`），由用户在实时预览台或通过 `mma figure pick-ab <fig_name> A|B`（MCP `select_ab_figure`）定稿。
> - **原生可编辑 PowerPoint 导出**：需要答辩或汇报修改架构图时，运行 `mma figure export-pptx figures/fig_roadmap.html`（或 MCP `export_figure_pptx`），即可通过 Playwright DOM 探针直接生成底层背景图、卡片、文字（含化学式 `<sub>`/`<sup>` 真上下标）、SVG 箭头全部原生可编辑的 `.pptx`（复杂多层分式/矩阵公式默认以 3× DPR 透明局部小图精准嵌入）。
>
> ### 可编辑 3D 科研机制图（无字底图 + 矢量标注层）与三协议 AI 生图
> 适用于农田/生态/碳排放/传热/生物/工程剖面等 **2.5D/3D 等轴测科研机理图**，彻底杜绝 AI 错别字/糊字，并一步输出**论文矢量 PDF + 全原生可编辑 `.pptx`**（底图铺底，全部箭头/化学式/中文标签/图例均可在 PowerPoint 中直接改字换色拖拽）：
> 1. **生成无字 3D 底图（或采用用户自有底图）**：`mma figure gen-image --style paper-3d-clean-base --prompt "<纯净 3D 剖面场景>" --output figures/base_mech.png`（硬性零文字/零箭头合同；`[image]` 同时支持 `openai-images` / `gemini` / `openai-chat` 三协议及 `auto` 识别，**严禁用于画定量数据图**，内置分辨率/白板离线质检与重试上限；若用户跳过了 `[image]` 密钥，自动优雅降级为纯 HTML+SVG 等轴测矢量图，零报错）。
> 2. **叠加 0–100% 坐标标尺精确定位**：`mma figure grid-overlay figures/base_mech.png`（或 MCP `prepare_3d_grid_overlay`），在临时网格预览图上准确读出关键部位 `[x%, y%]` 坐标。
> 3. **编写声明式叠加 JSON**：声明 `base_image`（原干净底图）、`arrows`（支持 `solid` 实线、`double` 平行双线、`dashed` 细虚线、`curved` 二阶贝塞尔弧线，带 `via` 控制点）、`labels`（支持化学式 `CH<sub>4</sub>` / `NO<sub>3</sub><sup>-</sup>`、`halo: true` 白描边、`box: true` 卡片标签与 `leader_to` 引线）及 `legend`。
> 4. **一键编译 HTML + 矢量 PDF + 原生 PPTX**：`mma figure build-3d-overlay figures/fig_mech.json --export-pdf --export-pptx`（或 MCP `build_3d_mechanism_overlay`）。
> 5. **备选架构视角图（`figures/_optional/`）**：除核心架构/路线图外，也可将备选概念图放入 `figures/_optional/`（总计 ≤5 张），经用户在展示台挑选确认后再用 `mma figure adopt-optional` 编入论文。

用 HTML+CSS 生成论文非数据类示意图：**$ARGUMENTS**

**配色边界**：`diagram_style` / `MH_DIAGRAM_STYLE` 仅适用于本步骤的流程图和架构图。不得为统一风格而改动上一阶段的数据图、其配色脚本或 PNG/PDF；数据图由独立的 `MH_DATA_FIG_*` 配置管理。黑白流程图与彩色数据图可以并存。

这是从 paper-figure 拆出的**轻量子步骤**，是 `paper-figure-drawio` 的 **HTML 平替**（用户可二选一，HTML 为默认）。只处理架构/流程/路线类示意图，数据图（matplotlib/seaborn）已在前一步 paper-figure 生成。

**HTML 相对 DrawIO 的核心优势**：用 flex/grid 自动布局，不写绝对坐标 → 天然免疫节点重叠/坐标错位/连线穿越。因此本 skill **不需要** drawio 的坐标结构自检（drawio_check.py），改用 HTML/PDF 专属质检。

## ⚡ 快速模式检测（开头先跑）

```bash
FAST_MODE=0
grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
echo "FAST_MODE=$FAST_MODE"
```

**若 `FAST_MODE=1`（速度优先）：** 仍按图表清单产出所有图（一张不漏、能出 PDF、过 html_pdf_check、**过 Step 4.5 元素级几何自检**），但**跳过** vision 视觉自检（账本记"按设置关闭"）——生成即用，仅当 html_pdf_check FAIL 或明显空图时才补。**若 `FAST_MODE=0`（默认）：** 视觉自检照常执行（每张图看一次，有问题修完再看改过的那张）。⛔ **几何自检（Step 4.5）任何模式都跑**：它快（纯几何、几十毫秒）、且能挡"文字被裁/越界/重叠"这类真翻车，不算 vision 加分项。

## Constants

- **FIG_DIR = `figures/`**
- **CUSTOM_REQUIREMENTS** — 用户自定义要求，最高优先级。

## ⛔ 工具路径解析（每次开头先跑，后续步骤都用这些变量）

本 skill 的模板、主题、质检脚本运行时由后端注入到工作区。位置可能在 `_templates/`（模板目录，一定会注入）或 `_utils/`（脚本目录）。用防御式解析，找不到不报错、优雅降级：

```bash
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
# ⛔ 这台机器必须用 python，不能用 python3（python3 触发 Microsoft Store 存根，exit 49）

# 模板目录：优先 _templates/，回退到 skill 源目录
TPL_DIR=""
for d in _templates skills/paper-figure-html/templates _utils; do
  if [ -f "$d/tpl_roadmap.html" ]; then TPL_DIR="$d"; break; fi
done
echo "模板目录 TPL_DIR=$TPL_DIR"

# 出图工具（screenshot_capture.py，后端复制进 _utils/）
CAPTURE=""
for f in _utils/screenshot_capture.py tools/screenshot_capture.py; do
  [ -f "$f" ] && { CAPTURE="$f"; break; }
done
echo "出图工具 CAPTURE=$CAPTURE"

# HTML/PDF 质检脚本（优先 _utils/，回退 _templates/、skill 源目录）
HTMLCHECK=""
for f in _utils/html_pdf_check.py _templates/html_pdf_check.py skills/paper-figure-html/tools/html_pdf_check.py; do
  [ -f "$f" ] && { HTMLCHECK="$f"; break; }
done
echo "质检脚本 HTMLCHECK=$HTMLCHECK"

# 视觉自检账本（vision_ledger.py：统一调用 drawio_vision_check.py / tikz_vision_check.py 并按图片内容记账）
# ⛔ 三处查找：_utils/（运行器正常复制的位置）→ $MH_TOOLS_DIR（发布包工具目录，复制失败时兜底）
#    → tools/（开发态相对路径）。Step 5 / 5.6 / 7 的代码块各自就地再查一次（块间不共享变量）。
VL=""
for f in _utils/vision_ledger.py "${MH_TOOLS_DIR}/vision_ledger.py" tools/vision_ledger.py; do
  [ -f "$f" ] && { VL="$f"; break; }
done
echo "视觉自检账本 VL=${VL:-（不可用：视觉审查将记为未完成）}"

# ===== TikZ 依赖（仅当规划有精密几何图才用；公式本身走 HTML+KaTeX，几何示意才靠 xelatex 编译 TikZ）=====
# 规则文档（物理尺寸/字号/scale 匹配规则）
TIKZ_RULES=""
for f in _utils/tikz_rules.md skills/shared-scripts/tikz_rules.md; do
  [ -f "$f" ] && { TIKZ_RULES="$f"; break; }
done
echo "TikZ 规则 TIKZ_RULES=${TIKZ_RULES:-（无，将用内置规则）}"

# tikz_check.sh 结构自检脚本
TIKZ_CHECK=""
for f in _utils/tikz_check.sh skills/shared-scripts/tikz_check.sh; do
  [ -f "$f" ] && { TIKZ_CHECK="$f"; break; }
done
echo "TikZ 自检 TIKZ_CHECK=${TIKZ_CHECK:-（不可用，将跳过结构自检）}"

# xelatex（TikZ 编译器；不存在则本机无 TikZ 能力，跳过 TikZ 只出 HTML 图）
XELATEX=$(command -v xelatex 2>/dev/null)
echo "TikZ 编译器 XELATEX=${XELATEX:-（不可用，将跳过 TikZ 图）}"
```

## ⛔⛔⛔ Output Contract（最高优先级）

**必须产出至少 1 张 `figures/fig_*.pdf`，并更新 `figures/latex_includes.tex`**。产物契约与 paper-figure-drawio **完全一致**（后端按同一口径对账，两个 skill 可互换）：

- 图名前缀固定：`fig_arch`（架构）/ `fig_flow`（流程，如 `fig_flow_q1`）/ `fig_roadmap`（技术路线）/ `fig_pipeline`（流水线）/ `fig_framework`（框架）。
- 中间产物是 `figures/fig_*.html`，最终产物是同名 `figures/fig_*.pdf`。
- ⛔ **图内绝不放标题**：标题一律由 LaTeX `\caption{}` 管理（避免标题重复、字体不一致）。
- ✅ **流程/算法/架构图里的公式可直接写在 HTML 里**：节点文字内用 `\( ... \)`（行内）或 `\[ ... \]`（独立行）写 LaTeX，出图时命令带 `--render-math`（见 Step 3），截图管线会注入 KaTeX 把它们渲染成真公式（矢量、可放大不糊）。不再需要为了几个公式就整张图退回 TikZ。
- ⛔ **只有"精密几何示意图"才走 TikZ**：需要按真实坐标画点/线/角度/向量场的几何图（如绳系摆几何、光路、受力分解），HTML 的 flex 相对布局摆不准，才用 TikZ 编译（见 Step 5.5）。产物 `figures/tikz_*.pdf` + 同名 `.tex`，写进 `latex_includes.tex`。⛔ 仅当规划清单明确要求这类几何图时才生成，无则跳过。

- ⛔ **美赛（CLAUDE.md 有精确一行 `- template: comp_mcm`）另有一项必交产出**：`_mcm_ai/STATUS.json` 对总览图、清单里的每张流程/原理图、标 `[AI]` 的背景图都有合规登记（Step 0.5：先用 GPT Image 画，采用；或按原因代码退回），`_mcm_ai/status.py --verify` 打印 `MCM_AI_STATUS_OK`。后台完成检查按同一口径核对，缺登记这一步不算完成。

⛔ **特殊豁免**：若 PAPER_PLAN.md 明确无架构图/流程图需求（纯文字论文/数据分析报告），允许跳过本 skill 的产物要求；但仍要保留已有 `figures/latex_includes.tex` 不破坏。

⛔ **结束前必须跑产物校验**：

```bash
PASS=true
mkdir -p figures
PDF_COUNT=$(ls figures/fig_*.pdf 2>/dev/null | wc -l)
PLAN_NEEDS_DIAGRAM=$(grep -iE 'html|架构图|流程图|技术路线|fig_arch|fig_flow|fig_roadmap|fig_pipeline|fig_framework' PAPER_PLAN.md PROBLEM_ANALYSIS.md TOPIC_PLAN.md 2>/dev/null | wc -l)

# ⛔ 优先按 FIGURE_MANIFEST 对账：规划的每张图必须产出
PLAN_FILE=""
for f in PROBLEM_ANALYSIS.md PAPER_PLAN.md MODELING_REPORT.md TOPIC_PLAN.md; do
  [ -f "$f" ] && grep -q '<!-- BEGIN FIGURE_MANIFEST -->' "$f" && { PLAN_FILE="$f"; break; }
done

if [ -n "$PLAN_FILE" ]; then
    START=$(grep -n '<!-- BEGIN FIGURE_MANIFEST -->' "$PLAN_FILE" | head -1 | cut -d: -f1)
    END=$(grep -n '<!-- END FIGURE_MANIFEST -->' "$PLAN_FILE" | head -1 | cut -d: -f1)
    MANI=$(sed -n "${START},${END}p" "$PLAN_FILE")
    # ⛔ 按 manifest「HTML/DrawIO 章节」标题抓该章节下的全部图名（权威），不靠文件名前缀白名单
    EXPECTED=$(printf '%s\n' "$MANI" | awk '
        /^[[:space:]]*\*\*/ { cap = (tolower($0) ~ /html|drawio|tikz/) ? 1 : 0; next }
        cap && match($0, /^[[:space:]]*-[[:space:]]+(fig_|tikz_)[a-zA-Z0-9_]+/) {
            s=substr($0, RSTART, RLENGTH); sub(/^[[:space:]]*-[[:space:]]*/, "", s); print s
        }')
    missing=0
    for name in $EXPECTED; do
        # 对应方法已在建模步降为交叉验证/备选、按 Step 5.5「唯一例外」登记不画的图不算缺（技术路线图不能登记）
        if [ "${name#fig_roadmap}" = "$name" ] && grep -q "\"$name\"" figures/FIGURE_SKIPPED.json 2>/dev/null && grep -q "$name" UPSTREAM_ISSUES.md 2>/dev/null; then echo "ℹ $name 已登记不画"; continue; fi
        # ⛔ 认 .pdf/.html/.png 三种：.pdf(PDF模式或本步未转)、.html(HTML中间产物)、
        #    .png(Word/docx 模式下 tikz_*.pdf/fig_*.pdf 被转 PNG 删 PDF 后的产物)。
        #    只认 pdf/html 会把 docx 模式下已转 png 的 TikZ 图误判成 missing。
        ls figures/${name}.pdf figures/${name}.html figures/${name}.png 2>/dev/null | head -1 | grep -q . || { echo "❌ MANIFEST: $name missing"; missing=$((missing+1)); }
    done
    if [ $missing -gt 0 ]; then
        echo "⛔ FIGURE_MANIFEST 对账失败（缺 $missing 张）"; PASS=false
    else
        echo "✅ FIGURE_MANIFEST 全部产出"
    fi
elif [ "$PDF_COUNT" -ge 1 ]; then
    echo "✅ figures/fig_*.pdf = $PDF_COUNT"
elif [ "$PLAN_NEEDS_DIAGRAM" -eq 0 ]; then
    echo "✓ 规划无架构图/流程图需求，跳过"
else
    echo "❌ 规划要求架构图/流程图但未生成"; PASS=false
fi
[ -f figures/latex_includes.tex ] || touch figures/latex_includes.tex
[ "$PASS" != true ] && echo "⛔ Output verification FAILED — must complete before ending"
```

## Workflow

### Step 0: 恢复检查（断线重跑必读）

⛔ 本步骤可能因断线/手动重跑被多次启动。每次启动前**必须**先扫描已有产物：

```bash
echo "=== 工作区扫描 ==="
HAS_HTML=$(ls figures/fig_*.html 2>/dev/null | wc -l)
HAS_PDF=$(ls figures/fig_*.pdf 2>/dev/null | wc -l)
HAS_TIKZ=$(ls figures/tikz_*.pdf 2>/dev/null | wc -l)
echo "  fig_*.html: $HAS_HTML, fig_*.pdf: $HAS_PDF, tikz_*.pdf: $HAS_TIKZ"
ls -la figures/fig_*.pdf figures/tikz_*.pdf 2>/dev/null | head -30
```

| 状态 | 行动 |
|---|---|
| 规划要求的图都已生成（含 .html + 对应 .pdf 且过 html_pdf_check；有公式图的 tikz_*.pdf 也在） | **跳到 Step 6（latex_includes 核对）**，验证通过即完成 |
| 部分已生成 | **只生成缺失的**（已有的不重画） |
| 啥都没有 | 从 Step 1 开始 |

⛔ **美赛先看 Step 0.5**：Step 0.5 判出 `MCM_AI_FIRST=1` 时，不管上表是哪种状态，都先做 Step 0.5（已登记的图它会自动跳过，只补没登记的），`_mcm_ai/status.py --verify` 打印 `MCM_AI_STATUS_OK` 后再按上表处理 HTML 图。

⛔ **铁律**：已有的 `figures/fig_*.html` / `figures/fig_*.pdf` / `figures/tikz_*.pdf` 不要重写。唯一例外：美赛 Step 0.5 里没登记过的旧版候选图（规程打印 `REDO_LEGACY`）先试 AI，采用时覆盖同名 PDF、删掉同名 .html。

### Step 0.5: 美赛 AI 出图（⛔ 最先做：画任何 HTML 之前）

```bash
if cat CLAUDE.md 2>/dev/null | tr -d '\r' | grep -qxF -- '- template: comp_mcm'; then echo "MCM_AI_FIRST=1"; else echo "MCM_AI_FIRST=0"; fi
grep -q '流程图/架构图引擎 = HTML' CLAUDE.md 2>/dev/null && echo "ENGINE=HTML" || echo "ENGINE=DrawIO"
```

- `MCM_AI_FIRST=0`：跳过本节，直接 Step 1。
- `MCM_AI_FIRST=1`：完整读取 `_utils/mcm_ai_figures.md`，按**流程图步骤那几节**逐节照做：0 节（登记脚本、原因代码）→ 1 节（总览图 `fig_roadmap`）→ 2 节（清单"HTML 流程/架构图"一节里的每张流程图、原理图）→ 3.1 节（清单标 `[AI]` 的背景图）→ 4 节（收尾），做完再进 Step 1。
  - ⛔ **美赛的总览图、流程图、原理图一律先用 GPT Image 画**：文字与关系核对通过就采用；不通过或不可用才退回，退回的图在本步后面照常画 HTML 版。
  - ⛔ 不许因为时间紧、步骤多、觉得"可选"而跳过本节或提前退回。退回只能写规程 0 节表里的原因代码（`NO_KEY` / `DRAWIO` / `LIMIT` / `GEN_FAIL` / `CHECK_FAIL` / `NO_VISION`），`_mcm_ai/status.py` 不收别的原因。
  - ⛔ 本节结束时 `$PYTHON _mcm_ai/status.py --verify` 必须打印 `MCM_AI_STATUS_OK`，否则回去把缺登记的图做完再往下走。Step 7 质量门和后台完成检查都按同一口径核对：缺登记，这一步不算完成。
  - 中间文件（规格、候选图、核对报告、账本）全部放 `_mcm_ai/`，绝不放进 `figures/`。
  - 采用的图有 `figures/<图名>.pdf` 和 `_mcm_ai/adopted/<图名>`，本步不再画它的 HTML（见 Step 1 的美赛说明）；它的 include 在 Step 6 用合并块并入。

### Step 1: 读规划 + 确定要画哪些图 + 算风格种子

1. 选规划文档（按存在性优先级）并确定语言：

```bash
PLAN_DOC=""
for f in PROBLEM_ANALYSIS.md PROPOSAL.md PAPER_PLAN.md TOPIC_PLAN.md; do
    [ -f "$f" ] && { PLAN_DOC="$f"; break; }
done
echo "=== 使用规划文档: ${PLAN_DOC:-（无，将只画 1 张 fig_roadmap 兜底）} ==="

# 文献综述工作流不需要架构图，直接跳过
if [ -f LITERATURE_REVIEW.md ] && [ -z "$PLAN_DOC" ]; then
    echo "✅ 文献综述工作流不需要架构图，已跳过"; exit 0
fi

# 语言判定（comp_apmcm_zh 是中文赛项，先排除）
if grep -qi 'comp_apmcm_zh' "$PLAN_DOC" CLAUDE.md 2>/dev/null; then
    FIG_LANG="zh"
elif grep -qi 'MCM\|ICM\|APMCM\|comp_mcm\|comp_apmcm\|Language.*English\|语言.*English' "$PLAN_DOC" CLAUDE.md 2>/dev/null; then
    FIG_LANG="en"
else
    FIG_LANG="zh"
fi
echo "图内文字语言: $FIG_LANG"

echo "=== 规划中的架构/流程图清单 ==="
grep -A 60 -iE 'HTML|DrawIO|架构图|流程图|技术路线' "$PLAN_DOC" 2>/dev/null | grep -E '^\- \[ \]? *fig_(arch|flow|roadmap|pipeline|framework)' || echo "（未找到显式清单，按工作流类型决定）"

# ⛔ 判断规划里有没有「精密几何示意图」需求（只有它才走 TikZ）
# 注意：含公式的流程/算法/架构图不再走 TikZ —— 公式直接写进 HTML 节点，出图加
#       --render-math 由 KaTeX 渲染（见 Step 3、产物契约）。TikZ 只留给需要按真实
#       坐标画点/线/角度/向量的几何图（绳系摆、光路、受力分解等）。
NEED_TIKZ=0
if grep -qiE 'tikz|几何示意|几何图|受力分解|坐标.*示意|光路' "$PLAN_DOC" 2>/dev/null; then NEED_TIKZ=1; fi
# manifest 里出现 tikz_ 图名也算
grep -qE '^[[:space:]]*-[[:space:]]+tikz_' "$PLAN_DOC" 2>/dev/null && NEED_TIKZ=1
# 统计建模（TOPIC_PLAN.md）：manifest 段标题里的"TikZ"字样不算，只认 manifest 里真列出的 tikz_ 图名
if [ "$PLAN_DOC" = "TOPIC_PLAN.md" ]; then
    NEED_TIKZ=0
    awk '/<!-- BEGIN FIGURE_MANIFEST -->/,/<!-- END FIGURE_MANIFEST -->/' TOPIC_PLAN.md | grep -qE '^[[:space:]]*-[[:space:]]+tikz_' && NEED_TIKZ=1
fi
echo "需要 TikZ 几何图: $NEED_TIKZ（1=是，见 Step 5.5；0=否，跳过 TikZ）"
echo "（提示：含公式的流程/算法/架构图走 HTML+KaTeX，不计入 NEED_TIKZ）"
```

2. **⛔ 输出 HTML PLAN CHECKLIST（后续步骤对照用，规划清单就是合同）：**

工作流类型决定数量：
- **数模竞赛 / 科研流程**（有 PROBLEM_ANALYSIS.md）：**严格按规划清单生成，一张不多一张不少**，**至少 1 张 fig_roadmap 技术路线图**。
  - ⛔ **美赛 AI 图**：`_mcm_ai/adopted/<图名>` 存在时，说明本步 Step 0.5 已按图规格生成并核对了这张图（`figures/<图名>.pdf` + `_mcm_ai/includes.tex` 里的 include 块）。总览图 `fig_roadmap` 和清单里的流程图、原理图（`fig_flow_q*`、`fig_arch_*`、`fig_framework_*` 等）都可能这样。对每张这样的图，本步：
    - 不画它的 HTML，不对它跑 Step 2–4.6；
    - Step 5 视觉自检和 Step 7 最终门都不把它列入看图清单（Step 0.5 已核对文字与关系）；Step 6 不手写它的 include，用合并块并入；
    - Step 7 若出现"无 HTML 图"提示，属正常。
  - 标记不存在的图（Step 0.5 登记了退回），照常画 HTML 版。
  ⛔ **清单里没有 `fig_flow_q1/q2/…` 就一张都不要画，也不要"补齐每个问题"**——子问题流程图默认关闭
  （用户可在前端开启，开启时规划清单里自然会有），清单没列即用户不要，自作主张补齐属于违规超产。
- **开题报告**（有 PROPOSAL.md）：**只生成 fig_roadmap**，不画 fig_flow_q1/q2。
- **课程/论文写作**（有 PAPER_PLAN.md）：按 PAPER_PLAN.md 列出的 fig_arch/fig_flow_*/fig_pipeline 生成。
- **统计建模**（有 TOPIC_PLAN.md，CLAUDE.md 含 `MH_STATS_MODE=1`）：按 TOPIC_PLAN.md 的 FIGURE_MANIFEST「HTML 流程/架构图」段（旧规划可能写成「DrawIO 流程/架构图」，同样认）**一张不多一张不少**生成，至少有 `fig_roadmap`（技术路线图）和 `fig_framework`（研究框架/变量关系图）；`fig_flow_qN` 对应"研究问题N"（画该研究问题实际的数据→变量→模型→检验步骤，节点不写结果数值），只在清单列出时才画。
- **精密几何图**（`NEED_TIKZ=1`）：另在 Step 5.5 生成 `tikz_*`（按坐标画点/线/角度/向量的几何示意，如绳系摆、光路、受力分解），HTML 图与 TikZ 图**互补不重复**——同一张图只归其中一种引擎。含公式的流程/架构图归 HTML（公式靠 KaTeX 渲染），不进 TikZ。

```
HTML PLAN CHECKLIST (from $PLAN_DOC):
[ ] 1. fig_roadmap   — 技术路线图 (HTML；逻辑=阶段推进)
[ ] 2. fig_flow_q1   — 问题一求解流程图 (HTML；公式写 \(...\)，出图加 --render-math)
[ ] 3. fig_flow_q2   — 问题二求解流程图 (HTML)
[ ] 4. fig_pipeline  — 数据处理流水线 (HTML；逻辑=线性/并行)
[ ] 5. tikz_geom     — 精密几何示意图 (TikZ, 仅 NEED_TIKZ=1 时)
Total: N 张（HTML M 张 + TikZ K 张）
```

3. **⛔ 计算「确定性结构种子」**。种子由**工作区目录名**（=工作流 ID）确定性哈希得来，只用于在语义等价的骨架、方向、标签位置和留白节奏中选择，保证不同项目不总套同一骨架且断线重跑可复现。**它不能覆盖用户选择的配色族**：用户选黑白就全篇黑白，选朴素/现代就保持对应色系，禁止跨色系随机。

```bash
# 风格种子 = 工作流ID(工作区目录名)的确定性哈希
# 对话里的局部任务在工作副本里跑：副本的 CLAUDE.md 里有 MH_FIGURE_SEED_NAME=原项目名，照它取，和论文里别的图同一套样子
WFID=$(grep -oE 'MH_FIGURE_SEED_NAME=[^[:space:]<>]+' CLAUDE.md 2>/dev/null | head -1 | cut -d= -f2)
[ -n "$WFID" ] || WFID=$(basename "$PWD")
if command -v cksum >/dev/null 2>&1; then
    SEED=$(printf '%s' "$WFID" | cksum | cut -d' ' -f1)
else
    # 降级：无 cksum 时用 python 算哈希（仍确定性）
    SEED=$("$PYTHON" -c "import sys,zlib;print(zlib.crc32(sys.argv[1].encode()))" "$WFID")
fi
# H0 不再由种子随机。用户选择的是可预期的配色契约，不是“允许系统换一种颜色”。
# A=固定暖棕，B=固定靛蓝，C=零彩色（H0 仅保留占位，绝不进入 CSS）。
H0=28
TONE=$(( SEED % 3 ))   # 造型档: 0=纯线稿 1=彩边白卡 2=分区+单焦点 ⛔底色一律纯白,分区靠边框/底纹(见0.2)
# ⛔ 结构旋钮：从 SEED 不同位段派生(互相独立、不跟 H0/TONE 绑死)，全是"黑白造型"变化、不加颜色。
#    这是"每篇长相都不同"的关键——只靠 H0/TONE 会撞脸(TONE 仅 3 档)，结构维度才拉开差异。
RADIUS=$(( (SEED / 7) % 4 ))     # 圆角: 0=直角 1=微圆(4px) 2=圆角(10px) 3=胶囊(999px)
ARROW=$(( (SEED / 11) % 4 ))     # 连线: 0=细实箭头 1=粗实箭头 2=点线箭头 3=chevron(›)分隔
NODEACC=$(( (SEED / 13) % 3 ))   # 焦点/类型节点的强调方式: 0=纯描边 1=左竖条 2=顶横条
SECT=$(( (SEED / 17) % 3 ))      # 分区/分组框法: 0=无框(留白分组) 1=细虚线框 2=左侧竖标签条
# ⛔ 以下 4 个是本次新增（治 mono 族撞脸：C 族禁彩色+强制直角后，老旋钮只剩约 540 种组合，
#    同题型用户一多必撞。这 4 个全是纯黑白造型，mono 也能用，补上后约 5.8 万种）。见 F 节。
LABELPOS=$(( (SEED / 37) % 3 ))  # 阶段标签位置: 0=左列竖线 1=上方横线 2=行首内联签 ⛔最影响宏观观感
NUMBER=$(( (SEED / 41) % 4 ))    # 阶段编号: 0=01/02 1=1/2 2=Ⅰ/Ⅱ 3=不编号
SUPPORT=$(( (SEED / 43) % 3 ))   # 支撑节点画法: 0=白底虚线边 1=白底极细实线 2=白底双线边 ⛔禁灰底(0.2)、⛔禁底纹(0.4:支撑节点有文字,底纹会切碎笔画)
SPACING=$(( (SEED / 47) % 3 ))   # 间距节奏: 0=紧凑 1=标准 2=疏朗 ⛔带间gap必须≈带内2倍(邻近原则)
# ⛔⛔ 结构生成轴（比造型旋钮高一级——旋钮只改皮肤，这 5 条改【骨架】）。
#    这是治"像一个模子刻出来的"的关键：不再从有限骨架池里挑，而是按轴自己生成结构。
#    详见文末《结构生成语法》，含轴间依赖的消解规则。
SPINE=$((    (SEED / 53) % 6 ))  # 主脉载体: 0竖箭头链 1中央轴线 2编号序列(无连线) 3分区边框 4左泳道条 5阶梯缩进
STGPOS=$((   (SEED / 59) % 4 ))  # 阶段标签: 0左列竖线 1上方横线 2行首内联签 3大编号作背景层
TIERBY=$((   (SEED / 61) % 4 ))  # 层次载体: 0线型 1浅底 2左竖条 3字号+留白；⛔ 禁靠成片粗黑边分层
FOCUSBY=$((  (SEED / 67) % 4 ))  # 焦点标记: 0细强调边 1顶横条 2左竖条 3编号徽标；⛔ 禁双线/黑底/粗边叠加
SYMM=$((     (SEED / 71) % 3 ))  # 对称性: 0全左对齐 1全居中 2左右交替(仅 SPINE=1 可用)
# ⛔⛔⛔ 拓扑轴（比上面 5 条结构轴【更高一级】）：上面那 5 条只改装饰，拓扑恒定不变——
#    实测只用它们生成 6 张路线图，6 张全是"竖着排的若干行"，被指认"完全不像技术路线图"。
#    这 5 条改【骨架】：分层 / 分叉 / 汇聚 / 反馈 / 展开粒度。详见《拓扑轴》与 0.4~0.6 节。
TOPO=$((   (SEED / 73) % 5 ))    # 0层带 1泳道 2分组框 3树状递进 4中轴双侧；矩阵只能由真实行×列语义触发
LAYERS=$(( (SEED / 79) % 3 ))    # 0三层 1四层 2五层
CONV=$((   (SEED / 83) % 3 ))    # 0全汇聚 1逐级归并 2各自出口 ⛔画错=逻辑错,不是风格选择
FB=$((     (SEED / 89) % 3 ))    # 0无 1单条回基座 2分层多回边
DETAIL=$(( (SEED / 97) % 2 ))    # 0方法+产出 1框内并列；路线总览禁止随机展开成“方法+步骤+产出”
# ⛔⛔ 画【流程图】时另用一套轴（路线图那 6 种拓扑对流程图全不适用，见 0.5 节 FCTOPO）：
FCTOPO=$(( (SEED / 131) % 4 ))   # 0竖排+回边轨道 1蛇形+旁路fork 2嵌套层分列 3竖排+中段双列并行
FCDIR=$((   (SEED / 101) % 2 ))  # 0上→下 1左→右
FCFB=$((    (SEED / 107) % 3 ))  # 回边落点: 0回上一步 1回起点 2回中途步
# ⛔⛔ INK：墨色方案。六档【全部零中间灰】——见 0.2 节。这是"一眼认出同一套系统"的最大破绽：
#    实测 12 张结构/形态/排版全不同的图，仍因共用同一套灰(11种/106次)被当场指认。
#    ⛔ 第 2/5 档(斜线/点阵底纹)只许铺在【无文字】的窄条上——底纹垫在小字后面是"图丑"的
#      第一位真因(0.4 节)，--norm-check 会硬拦。文字层次改用线宽/双线/虚线/留白。
#    0细线留白 1虚线弱化 2无字窄条纹 3单侧强调线 4双线分组 5无字点阵窄条
INK=$((      (SEED / 113) % 6 ))
# ⛔ 图种：比结构轴更高一级——不同图种的【节点是不同东西】(方法/数据对象/式子/层/判据)，
#    这才是骨架级差异。⛔ 图种由【内容逻辑】主导、种子仅在等价候选间选，见《图种池》。
GENRE_SEED=$(( SEED / 127 ))
# ⛔ LAYOUT：布局拓扑选择种子（本次新增，"千人千面"从"换皮肤"升到"换骨架"的关键）。
#    它不指定某个具体拓扑，而是当 A 节某逻辑类型列了【多个等价范式】时(如线性=纵向主干/横向流水线)，
#    用它确定性选一个：选编号 = (LAYOUT % 候选数)。这样同类题的不同用户宏观骨架朝向(竖/横)也不同。
#    ⛔ 铁律：只在【逻辑等价】的范式间选——迭代题必画循环、并行题必画分叉，绝不为套 LAYOUT 而选不贴合逻辑的范式(见 A 节)。
LAYOUT=$(( (SEED / 19) % 6 ))    # 0-5 的选择种子；A 节按"LAYOUT % 该逻辑的等价范式数"落地
# ⛔ SKELETON：技术路线图/求解流程图的【骨架选择种子】(独立位段 /29，实测 5000 样本分布均匀)。
#    ⛔⛔ 它不直接指定骨架，而是在【可行集】内选：先按内容形状(阶段数 S × 每阶段节点数 N)
#       查《骨架池》可行性矩阵得可行集，再取 SKELETON % 可行集大小。可行集大小随内容变(0~3)，
#       所以这里不做 %N —— 到用的时候再对可行集取模。
#    ⛔ 与 LAYOUT 的分工(原先两者都管流程图、没有仲裁规则，是真冲突)：
#       LAYOUT 管【A 节逻辑等价范式】的选择(所有图类通用)；
#       SKELETON 只管【技术路线图/求解流程图】这两类的骨架变体。
#       两者作用对象不重叠 —— 路线图/流程图认 SKELETON，其余图类认 LAYOUT。
SKELETON=$(( SEED / 29 ))
# ⛔ STYLE_FAMILY：风格族（最顶层维度）。它比 H0/TONE/旋钮更高一级，先定"三大类观感"，
#    配色由用户选择锁定；族内只允许 LAYOUT/ARROW 等结构轴在语义等价时确定性变化。
#    取和其它旋钮独立的位段(SEED/23)，不跟 H0/TONE 绑死，保证族的分配与族内细分互不相关。
#    0 = A 朴素竞赛风（衬线印刷体、纯白底、直角细黑边、无阴影、无副标题；焦点/连线用 H0 少量彩色——国赛/数模黑白框图带一点色）
#    1 = B 现代精致风（无衬线、纯白底、微圆、无阴影、关键节点留一行副标题；H0 克制点缀。⛔ 原「极淡灰底」已废,见 0.2）
#    2 = C 纯黑白线稿（⛔ 零彩色：连 H0 都不用；靠细线/虚线/留白/编号和有限字重分层，是/否/回边用黑色线+文字标签；禁止黑底白字、满屏粗边和双重焦点）
#    ⛔ 三族的硬约束见文末《G 风格族》；族只管"字体/底色/圆角/阴影/副标题/分组框/是否用彩色"这几项，
#       A/B 使用各自固定强调色；C 强制零彩色。LAYOUT/ARROW 不改变配色（见 G 节）。
STYLE_FAMILY=2   # 当前产品默认纯黑白 C；若用户手选其它族，必须严格服从，不得跨色系随机。
#    ⛔ 关键："每个人每道题不一样"只由【语义骨架 + 黑白造型旋钮】承担，绝不靠随机换色。
#       (骨架见文末《骨架池》，由 SKELETON 在可行集内选；旋钮见 F 节)。配色收敛到黑白更稳、更不像 AI。
#    三族都锁定配色；可复现的结构空间来自语义骨架、方向、标签位置和留白节奏。
# ⛔ 用户手选覆盖（可选，照 FAST_MODE 的 grep 先例）：前端选了 现代/朴素 时，后端会往 CLAUDE.md 注入
#    `MH_DIAGRAM_STYLE=N`（0=A朴素 1=B现代 2=C纯黑白）。读得到就用它并锁定整篇；不得在族间随机。
_FORCED_FAM=$(grep -oE 'MH_DIAGRAM_STYLE=[0-2R]' CLAUDE.md 2>/dev/null | head -1 | cut -d= -f2)
_ACC_HUE=""
if [ "$_FORCED_FAM" = "R" ]; then
  # 随机模式：A/B 的字体与造型按种子选，强调色色相取本篇数据图主色（取不到就回落黑白 C）
  _ACC_HUE=$("$PYTHON" _utils/plot_utils.py --paper-accent 2>/dev/null | tail -1 | "$PYTHON" -c "import json,sys; d=json.loads(sys.stdin.read()); print('' if d.get('hue') is None else d['hue'])" 2>/dev/null)
  if [ -n "$_ACC_HUE" ]; then STYLE_FAMILY=$(( (SEED / 23) % 2 )); else STYLE_FAMILY=2; fi
elif [ -n "$_FORCED_FAM" ]; then STYLE_FAMILY=$_FORCED_FAM; fi
case $STYLE_FAMILY in
  0) H0=28;  _FAM_NAME="A 朴素竞赛风（固定暖棕）";;
  1) H0=224; _FAM_NAME="B 现代精致风（固定靛蓝）";;
  2) H0=0;   _FAM_NAME="C 纯黑白线稿（零彩色）";;
esac
if [ -n "$_ACC_HUE" ] && [ "$STYLE_FAMILY" != 2 ]; then H0=$_ACC_HUE; _FAM_NAME="${_FAM_NAME%%（*}（随机：H0 取本篇数据图主色 ${H0}°）"; fi
echo "🎨 风格种子 SEED=$SEED  STYLE_FAMILY=$STYLE_FAMILY（$_FAM_NAME）  H0=$H0°  TONE=$TONE"
echo "   造型旋钮 RADIUS=$RADIUS  ARROW=$ARROW  NODEACC=$NODEACC  SECT=$SECT  LABELPOS=$LABELPOS  NUMBER=$NUMBER  SUPPORT=$SUPPORT  SPACING=$SPACING"
echo "   🖋 墨色 INK=$INK（⛔ 六档全零中间灰，见 0.2 节；禁用 chroma≤18 且 12<lum<243 的颜色）"
echo "   🧭 拓扑轴 TOPO=$TOPO  LAYERS=$LAYERS  CONV=$CONV  FB=$FB  DETAIL=$DETAIL（⛔⛔ 先定这 5 条——它们决定骨架；见《拓扑轴》与 0.4~0.6 节）"
echo "   🔀 流程图轴 FCTOPO=$FCTOPO  FCDIR=$FCDIR  FCFB=$FCFB（⛔ 只在画流程图时用，见 0.5 节；⛔ 回边条数与判断个数一律由内容定，不由种子定）"
echo "   🏗 结构轴 SPINE=$SPINE  STGPOS=$STGPOS  TIERBY=$TIERBY  FOCUSBY=$FOCUSBY  SYMM=$SYMM（⛔ 只改装饰，在拓扑之内起作用，注意轴间依赖消解）"
echo "   骨架/拓扑 LAYOUT=$LAYOUT  SKELETON=$SKELETON（⛔ 仅当结构轴连续两轮过不了闸才退回《骨架池》）"
echo "   ⛔ 全篇只统一视觉 token；每张图的拓扑由语义分类决定，禁用随机数/时间戳强行换骨架"
```

**随机模式（CLAUDE.md 有 `MH_DIAGRAM_STYLE=R`，美赛默认）**：
- 上面已把 H0 换成本篇数据图主色的色相。`STYLE_FAMILY` 只决定 A/B 的字体、圆角、边框等造型。
- 本文后面凡是"A 固定暖棕 / B 固定靛蓝 / 不得按种子换色"的说法，在随机模式下一律改读"用 Step 1 打印的 H0"。
- 强调色仍是 `hsl(H0,42%,45%)`，浅底 `hsl(H0,40%,95%)`，彩色占比上限不变。
- 同一篇所有图用同一个 H0，和本篇数据图同色系；不同论文自然不同色。

- **H0（强调色相）** 是用户所选风格族的固定 token：A=28° 暖棕，B=224° 靛蓝，C 不使用颜色。它不参与异篇随机；结构差异由真实语义与等价布局承担。
- **TONE（造型基调）** 决定全篇统一的造型档次（见《设计规范 D 节》）。
- **RADIUS/ARROW/NODEACC/SECT（造型旋钮）** 决定圆角、连线样式、节点强调条、分区框法——**全是黑白造型变化、不加任何颜色**，按《设计规范 F 节》落到 CSS。它们把**皮肤**拉开差异。**全篇所有图共用同一组值。**
- **LAYOUT 不再作为全篇统一的拓扑模板。** 先将每张图判为路线 DAG、分层架构、分支循环、数据流水线、因果机理、状态时序、泳道或矩阵，再由内容决定方向、层数、分支、汇合与反馈边。只有在**同一语义类型内部确有多个等价表达**时，才允许用确定性种子选择等价变体。路线图与架构图即使属于同一篇论文，也禁止因为共用 `LAYOUT` 而画成同一套编号卡片。
- **STYLE_FAMILY（风格族）** 只统一字体、节点表面、圆角、阴影、边框和配色等视觉语言；它不决定拓扑。三族完整约束见文末《G 风格族》。同篇共用 `STYLE_FAMILY`/H0/TONE/ARROW 可以保持一致，但路线、架构、算法、机理等图仍必须按各自语义采用不同骨架。
- **不做学科换色**：能源、经济、计算机等题型都不得覆盖用户选择。学科差异体现在术语、节点角色和依赖结构，不体现在擅自改色。

⛔ 记下 `STYLE_FAMILY`/`H0`/`TONE`/`RADIUS`/`ARROW`/`NODEACC`/`SECT` 作为全篇统一视觉 token；
`LAYOUT` 只在单张图完成语义分类后用于选择等价变体，不能跨图锁死骨架。禁止随机数/时间戳，也禁止为了“看起来不同”歪曲真实依赖关系。若同篇两张图的方向、层级数、分支数、反馈环和节点角色分布高度一致，必须先判断它们是否表达了重复信息；不重复则至少一张选错了语义骨架。

### Step 2: 逐张自主设计并生成 HTML（读设计规范 → 按逻辑与种子设计 → 直接 Write）

⛔ **一次只画一张 → 转 PDF → 质检 → 过了再画下一张**（和 drawio 版"逐张画逐张检"一致，避免批量出错难定位）。

⛔ **不再"选模板填字"。** 每张图**由你按下方《AI 自主生成 HTML 流程图设计规范》从零设计** HTML/CSS：结构服从该图的真实逻辑，配色严格服从 Step 1 的锁定选择。这样同篇视觉统一、异篇因题目结构而不同、同篇内每张图也因逻辑不同而不雷同。

**产物文件名仍是固定契约**（后端对账依赖，名字不能改；只是内部结构你自由设计）：

| 图的用途 | 产物文件名 |
|---|---|
| 技术路线图（阶段推进/时间轴） | `fig_roadmap.html` |
| 求解流程图（**仅当规划清单里有**，默认没有） | `fig_flow_q1.html` / `fig_flow_q2.html` … |
| 系统架构图（分层/模块） | `fig_arch.html` |
| 数据流水线（横向数据流） | `fig_pipeline.html` |
| 框架矩阵图（方法对比/多维） | `fig_framework.html` |

**对清单里每一张图，按顺序：**

1. **先读规范再动手**：通读本 SKILL 末尾《AI 自主生成 HTML 流程图设计规范》A–E 节。用一句话说清这张图的**逻辑流向**（如"q1 是线性四步预处理"、"q3 是带收敛判断的迭代循环"、"q5 是三模块并行汇合"），再按 A 节的「逻辑类型→等价范式」表定骨架：**先锁定逻辑贴合的那一类，若该类列了多个等价范式就按 `LAYOUT % 候选数` 确定性选一个**（同类题不同用户骨架也不同）——**不同子问题逻辑不同，就该长得不同**。⛔ 同时守 **A.1**：节点填这道题**特有的**方法/模型/判据实体（不写"数据预处理/建立模型"这类通用空词），并把方法**真实存在**的非平凡结构（校验回调/假设分支/收敛回环/多方法比选）挖出来画上——这是"有内核 vs 通用空壳"的分水岭。⛔ 复杂范式（分层架构/放射中心/贯穿侧栏/多分区）照 **A.2 骨架库**搭 flex/grid，别退化成一根线；出图前对照 **D.1 高级感五条**（字重层次/语义连线/副标题密度/唯一焦点/低饱和）逐条过。

   **若文件名或职责是技术路线总览，必须额外完整读取** `references/roadmap_quality.md`（工作区有部署副本时读 `_references/roadmap_quality.md`）。路线图遵守 8–16 个语义节点、硬上限 18、全图最多一个焦点、禁止大面积黑底和满矩阵默认展开。⛔ 禁止固定“阶段 + 方法/工具”旁栏，但不得因此退化成“输入→问题标题→输出”的空提纲：关键方法、判据和递推关系应写进它实际服务的节点。复杂题优先形成“信息充分的路线总览 + 真实求解架构”两图配套。配色严格服从用户选择；差异只来自真实依赖结构和等价骨架，禁止随机换色。

2. **先定风格族，再应用锁定配色/造型**：⛔ **第一步先读文末《G 风格族》，按 `STYLE_FAMILY` 落定基线**——字体族、节点底色、圆角上限、阴影、副标题、分组框（直接照抄 G.1 或 G.2 的 `:root`+节点骨架）。A 固定暖棕、B 固定靛蓝、C 只能黑白；不得根据种子、题型或单张图更换颜色。按 D 节 `TONE` 只能调整非颜色造型。⛔ 族与旋钮冲突时**以族为准**。**全篇所有图共用同一 `STYLE_FAMILY`/H0/TONE。**

3. **直接 Write 出 `figures/fig_xxx.html`**（自包含单文件），务必满足：
   - ⛔ **满足规范 0 节全部硬约束**（根容器+html+body 全 `width:fit-content`；flex/grid 自动布局禁 absolute；单文件禁外链；图内无标题；单页；公式用 `\(...\)`/`\[...\]` 写进节点、出图加 `--render-math` 渲染，只有精密几何图才走 TikZ）。
   - ⛔⛔ **同时满足 0.1 节物理可读性**：`设计宽 ÷ 最小字号 ≤ 49`（缩进论文后字 ≥8pt）且 `高/宽 ≤ 1.05`（占页 ≤60%）。**边画边估**：节点 12px 时总宽别超 588px、14px 时别超 686px；高度按阶段数控制。⛔ 图内**禁写整段说明文字**（属 caption，且会撑宽）。这两条由 Step 4.6 硬拦，事后返工很贵，设计时就要守。
   - ⛔ **逻辑完美嵌入**：填规划文档里的**真实**方法名/步骤/模块/子问题，不留占位文字（"核心模型""方法A"要换成论文实际模型名、算法名）。
   - ⛔⛔ **同时满足 0.3 节文字选材**：从工作区 `.md` 抽文字时**先读懂再用自己的话写**，⛔ 别复制粘贴。六类禁止内容——**元内容**（「修正项 F1」「符号表」「HC-01」）、**截断**（末尾带 `…`）、**公式留空**（剥 `$...$` 没补符号）、**路径/标识符**（`comp-paper-zh`）、**Markdown 残留**（反引号/星号）、**工程语汇**（口径/闭环/链路/落地）。判断标准：**答辩评委没读过你的中间文件，这句话他能懂吗**？装不下就删内容或拆图，⛔ 别切成半句话。这条由 Step 4.6 硬拦。
   - ⛔ **图内文字语言 = `$FIG_LANG`**（中文论文全中文，英文论文全英文）。
   - ⛔ **给所有 HTML 图加配色标记**：根 `.fig` 按选择加 `data-mh-palette="mono|plain|modern"`；路线图再加 `data-mh-quality="roadmap-v2"`。每个路线图语义节点加 `data-mh-node="true"`，唯一焦点再加 `data-mh-focus="true"`，阶段/输入/输出/验证可用 `data-mh-role` 标注。mono 下渲染后发现任何有色文字、填充、边线或图案都直接失败。

4. **模板仅作极端兜底参考**：`$TPL_DIR` 下 5 个 `.html` **不是必抄骨架**。仅当连续多轮自检失败、实在设计不出结构时，才 `cat "$TPL_DIR/tpl_flow.html"` 瞄一眼找灵感——正常流程**不读模板、不复制模板**。

5. **每张生成后立即验证文件存在**：
```bash
[ -f figures/fig_roadmap.html ] && echo "✅ fig_roadmap.html created" || echo "❌ MISSING"
```

### Step 3: 转 PDF（Electron printToPDF，矢量单页无白边）

对刚生成的 HTML 转 PDF：

```bash
# 无公式的图：
$PYTHON "$CAPTURE" --file figures/fig_roadmap.html --out figures/fig_roadmap.pdf --format pdf 2>&1 | tail -8
[ -f figures/fig_roadmap.pdf ] && echo "✅ fig_roadmap.pdf 已生成" || echo "❌ PDF 生成失败"

# 含公式的图（节点里写了 \(...\)/\[...\]）：必须加 --render-math，KaTeX 才会渲染公式
$PYTHON "$CAPTURE" --file figures/fig_flow_q1.html --out figures/fig_flow_q1.pdf --format pdf --render-math 2>&1 | tail -8
[ -f figures/fig_flow_q1.pdf ] && echo "✅ fig_flow_q1.pdf 已生成" || echo "❌ PDF 生成失败"
```

- `--format pdf`（或 out 以 .pdf 结尾）→ 量内容真实像素、页面设成刚好等于内容 → **单页、无白边、真矢量**（文字可选可搜、无限放大不糊），等效 drawio `--crop`。
- `--render-math` → 截图前注入 KaTeX 渲染 HTML 里的 `\(...\)`/`\[...\]`/`$$`。**图里有公式就必须加**；没公式不用加（无害但多一步）。素材缺失时自动降级（图仍出、公式不渲染），不阻断。
- 若 `$CAPTURE` 为空或退出码 2 → Electron 不可用。这是硬依赖，应报告用户"HTML 出图需要 Electron 运行时"，本 skill 无法降级出图。

### Step 4: html_pdf_check 质检（⛔ 每张必跑，FAIL 必修）

**每出一张 PDF 就跑一次**。4 项检查：①单页（最关键，多页=FAIL，LaTeX 只显示第一页会截断）②矢量（有字体对象，非整页位图）③裁切（页面尺寸异常）④宽高比（>8:1 给 WARN）。

```bash
$PYTHON "$HTMLCHECK" figures/fig_roadmap.pdf
# 退出码：0=通过(可能带WARN，不阻塞) 1=FAIL(必修) 2=无法检查(跳过)
```

**⛔ 若退出码 1（FAIL）**，按明细修复后**重新出 PDF 再检**，直到过：
- **多页** → 内容太多/太高：精简节点文字、减少条目、或调窄 `.fig` 的 width 让内容更紧凑；实在放不下就拆成两张图。改完回 Step 3 重出。
- **无字体/整页位图** → 检查 HTML 是否误用了 `<img>`/`canvas`/背景图代替文字，改回纯文本+CSS。
- **尺寸异常小/裁切** → 检查 `.fig` 是否 `display:inline-block` 且有内容、`body{margin:0}`。
- **宽高比过宽（WARN）** → 不阻塞，但建议：pipeline 让阶段换行、roadmap 改窄卡片。

退出码 2（如缺 PDF 解析条件）→ 跳过，不阻塞。

### Step 4.5: 元素级几何自检 + 自修复循环（⛔ 每张必跑，有问题就改到干净）

html_pdf_check 只看 PDF 结构（单页/矢量/尺寸），**看不出图里文字有没有被裁、有没有越界、两块文字有没有压在一起**——这些是"截图一看就丑、但结构检查过得了"的翻车。这一步用 `$CAPTURE --geom-check` **纯几何测量**（不调大模型、几十毫秒）把它们精确抓出来，然后**你亲自读 HTML 改 CSS 修好**。这是本 skill 的"截图识别→发现问题→自修复"闭环。

**几何自检测四类问题（都在 `.fig` 内、渲染公式之后测，所以准）：**
| 类型 | 含义 | 常见成因 |
|---|---|---|
| **文字溢出被裁** | 元素实际内容宽/高 > 盒子宽/高 | 节点 `width`/`min-width` 太窄、文字太长、`overflow:hidden` 切掉 |
| **越出 .fig 边界** | 元素跑到画布外（会被论文页面裁掉） | 误用 `position:absolute` 定坐标、`margin`/`transform` 把元素推出去 |
| **文字块重叠** | 两个同级文字块几何相交、内容互相压盖 | absolute 定位撞车、负 margin、回边/侧栏占位算错（q3 回环最易犯） |
| **对齐偏差**（声明式） | 打了 `data-mh-col`/`data-mh-row` 的同组元素中轴没对齐（极差 >4px） | 手写不同 `width`、`margin` 挪位、没用 grid 锁列/行、竖箭头没接节点中轴 |

> ⛔ **对齐偏差只对打了 `data-mh-col="k"`/`data-mh-row="k"` 标记的元素生效**（见 G.5 第 4 条）：主干/纵列的节点+竖箭头打 `data-mh-col`、同行节点打 `data-mh-row`，工具就会验证它们中轴是否成一条线。没打标记的图不触发这项（与旧行为一致）。**所以画主干/多列/多行结构时务必打标记**，让"差几像素的错位"这种 vision 抓不住、肉眼却嫌丑的偏差被确定性揪出。

**每出一张 PDF（Step 3）、过了 html_pdf_check（Step 4）后，立即跑几何自检：**

```bash
# 无公式的图：
$PYTHON "$CAPTURE" --geom-check figures/fig_roadmap.html
# 含公式的图：必须加 --render-math（公式渲染会改变盒尺寸，不加会误报/漏报）
$PYTHON "$CAPTURE" --geom-check figures/fig_flow_q1.html --render-math
# 退出码：0=干净（无溢出/越界/重叠） 1=有几何问题（必修） 2=无法检查（Electron 不可用，跳过不阻塞）
```

**⛔ 若退出码 1（有问题），进入自修复循环（最多 3 轮，每轮"检→读→改→重出→重检"）：**

1. **读报告**：工具会逐条列出「哪块文字溢出/越界/重叠、越了多少 px / 交叠多大面积」。**照着定位问题元素**（报告里印了每块前 20 字，对得上 HTML 里的节点）。
2. **用 Read 读这张 `figures/fig_xxx.html`**，按问题类型针对性改 CSS：
   - **文字溢出被裁** → 加大该节点 `min-width`/`width`，或缩短文字/移一部分到副标题 `.sub`，或调小 `font-size`（12px→11px），或去掉不该有的 `overflow:hidden`+`white-space:nowrap`（让文字正常换行）。
   - **越出 .fig 边界** → ⛔ 十有八九是**误用了 `position:absolute` 定坐标**（违反 0 节硬约束第 3 条）。改回 **flex/grid 自动布局**，让元素待在文档流里；留白靠 `padding`/`gap` 不靠绝对偏移。回边/侧栏这类确需叠加的，用相对定位并给父容器留足空间。
   - **文字块重叠** → 同上，绝大多数是 absolute 或负 margin 造成。改成 flex/grid 顺排；两块本就该错开的（如循环回边标签），给它独立的 flex 轨道或加 `gap`，别让它压到主链。**（这正是 q3 循环回环反复踩的坑——回边占了主链宽度就会重叠/错位。）**
   - **对齐偏差** → 报告会印「哪个 `data-mh-col`/`row` 组、错开多少 px、成员是谁」。⛔ **十有八九是没把这一列/行放进同一个 grid**，或给节点写了不同 `width`、用 `margin` 手动挪位。改法：把这组元素装进 `display:grid`（列用 `grid-template-columns:<定宽或1fr>` + `justify-items:center`，行用 `grid-auto-flow:column`+`align-items:center`），节点 `width:auto;min-width:0` 交给 grid 拉齐，竖箭头放进同列容器居中——**别靠手写 width/margin 对齐**（见 G.5）。
3. **改完重出 PDF**（Step 3 命令）→ 重跑 html_pdf_check（Step 4）→ 再跑本步几何自检。
4. 循环直到退出码 0。3 轮用完仍有溢出、越界、重叠或对齐问题时必须失败并报告，不能带问题继续，更不能只“在心里记下”。

**⛔ 与 vision 自检（Step 5）的分工**：几何与规范自检是精确硬门；vision 看主观审美。先过硬门再走 vision。vision 未审成可以明确降级，但不得伪报 PASS；vision 真报 ISSUE 且修复后仍未通过则硬拦。

- 若 `$CAPTURE` 为空或退出码 2 → Electron 不可用，几何自检跳过（和出 PDF 同一依赖，出得了 PDF 就查得了几何）。

### Step 4.6: 科研规范自检（⛔ 每张必跑，FAIL 必修——抓"缩进论文就糊"）

Step 4.5 的几何自检只量**图内部**的相对关系，**量不到"这张图缩进论文之后字还看不看得清"**。这是它的结构性盲区，也是"图糊成一坨、没重点"的第一性原因。⛔ **真实工作区实测：6 张几何自检全 PASS 的图，5 张栽在这一步**（最糟一张字只剩 4.5pt）。所以本步必须单独跑。

```bash
# 所有新版 HTML 图必须声明用户配色；路线图还必须声明质量版本与语义节点。
for diagram_html in figures/fig_*.html; do
  [ -f "$diagram_html" ] || continue
  grep -qE 'data-mh-palette="(mono|plain|modern)"' "$diagram_html" || {
    echo "❌ $diagram_html 缺少 data-mh-palette 配色契约"; exit 1; }
  case "$(basename "$diagram_html")" in
    *roadmap*|*technical_route*|*tech_route*)
      grep -q 'data-mh-quality="roadmap-v2"' "$diagram_html" &&
      grep -q 'data-mh-node="true"' "$diagram_html" || {
        echo "❌ $diagram_html 缺少 roadmap-v2 / data-mh-node 标记"; exit 1; };;
  esac
done
# 无公式的图：
$PYTHON "$CAPTURE" --norm-check figures/fig_roadmap.html
# 含公式的图：同样必须加 --render-math（公式会改变盒尺寸与字号测量）
$PYTHON "$CAPTURE" --norm-check figures/fig_flow_q1.html --render-math
# 退出码：0=达标 1=不达标(必修) 2=无法检查(Electron 不可用，跳过不阻塞)
```

**它查以下项目**（路线图额外读取 `references/roadmap_quality.md`）：

| 项 | 判据 | 硬拦？ | 规范 |
|---|---|---|---|
| **字号** | `设计宽 ÷ 最小字号 ≤ 49`（缩后 ≥8pt） | ✅ 硬拦 | 0.1 |
| **占页** | `高/宽 ≤ 1.05`（占正文区高 ≤60%） | ✅ 硬拦 | 0.1 |
| **普通图模块数** | ≤ 22 个 | ⚠ 只警告 | 0.1 |
| **文字对比度** | 普通文字对背景 ≥4.5:1 | ✅ 硬拦 | WCAG 2.2 |
| **路线图认知密度** | 语义节点 ≤18、文字模块 ≤26、全图字符 ≤560、单节点 ≤64；同时必须看得出共享内核和每问关键变换 | ✅ 硬拦 | roadmap_quality |
| **路线图视觉重量** | 焦点 ≤1、无黑底节点、深色面积 ≤8%、粗边节点 ≤20% | ✅ 硬拦 | roadmap_quality |
| **无斜体** | 无 `font-style:italic`／`<i>`／`<em>` | ✅ 硬拦 | 0 节 8.1 |
| **可读性** | 文字盒无底纹（`background-image`）、无描边光晕 | ✅ 硬拦 | **0.4** |
| **内容** | 无截断／元内容／工程语汇／残留符号／公式留空 | ✅ 硬拦 | 0.3 |

⛔ 允许用户所选风格族使用合规中性色，但渲染后的普通文字必须达到 4.5:1 对比度。黑白族仍严格零彩色；它也不得用大面积黑底、反色节点和粗边制造层级。

报告会直接印出「插入论文后 5.5×N in，占正文区高 N%，最小字 N pt」和**最小字来自哪个元素**，照着改即可。

**⛔ 修的时候按这个优先级（顺序反了会来回打架）：**

1. **字号不过** → ①删模块（首选，同时降密度）②把长公式/参数从主标题移到副标题 ③提字号 ④缩窄节点 `min-width`。⛔ **别把图改成竖排**——那会撞穿占页上限。
2. **占页不过** → **压行数**：把编号标签并进名称行、副标题合并、缩 `padding`/`gap`。⛔ **别改朝向**，竖排只会更高。也可**适度加宽**节点（宽度有余量时，加宽能直接压低比例）——但要回头复查第 1 项。
3. **两项同时不过** → 说明内容量超出单图容量，**拆成两张图**或删到 5~8 个模块。
4. **内容不过** → 报告会逐条印出「哪条文字 + 属哪类 + 为什么」，按 0.3 节改法逐条重写。⛔ **别用缩短文字的办法糊过去**——截断本身就是被拦的那一项。
5. **可读性不过**（底纹压字/描边光晕）→ 把 `background-image` 从**有文字的盒子**上整条删掉，层次改用线宽（1.3/2.2/2.4double）+ 虚线 + 字号差 + 留白；同时删掉配套的 `-webkit-text-stroke` 白描边。⛔ 别改成浅一点的底纹——只要文字盒有 `background-image` 就拦。

改完回 Step 3 重出 PDF → 重跑 Step 4 / 4.5 / 4.6，直到三项都过。

> ⛔ **与 Step 4/4.5 的分工**：Step 4 看 PDF 结构（单页/矢量）、Step 4.5 看图内几何（溢出/重叠/对齐）、**本步看图与论文页面的相对尺寸**。三者互不覆盖，都得过。**FAST_MODE=1 时本步照跑**（纯测量、几十毫秒、不花 API），只跳 vision。

### Step 5: 视觉自检（vision LLM；不可用时明确记“未审成”，不得伪报 PASS）

html_pdf_check 只看 PDF 结构，看不出渲染后的视觉效果（文字挤、配色刺眼等）。这一步用 vision LLM 真正"看图"。**复用** `drawio_vision_check.py`（它接受 PDF/PNG，与画图引擎无关），由 `vision_ledger.py review` 统一调用。**FAST_MODE=1 时跳过本步（账本记"按设置关闭"）。**

⛔ **执行原则**：确定性结构/几何/密度门始终硬拦。每张图每轮只看一次，结论按图片内容记账（`.mh/vision_ledger.json`）：图没改就沿用结论、不再付费。三种结论：✅ 通过；⛔ 有问题（必须修，修完重跑本块）；⚠ 没审成（未配置视觉模型、服务不可用、空回复或看不懂的回复）——不阻塞，最终状态必须显示“确定性检查通过，视觉审查未完成”，绝不能写成 ALL PASSED，也不要为此改图或反复重试。

```bash
# ⛔ 块内自检 FAST_MODE（本 skill bash 块间不共享变量，须就地 detect，否则快速模式跳不掉 vision）。
FAST_MODE=0; grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
# ⛔ 用户在高级选项【关闭】了流程图/TikZ 视觉质检 → 跳过 vision（免费的 html_pdf_check/几何自检照常跑）。
grep -q 'MH_SKIP_DIAGRAM_VISION=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
PYTHON="${MH_PYTHON:-python}"
VL=""
for _cand in "_utils/vision_ledger.py" "${MH_TOOLS_DIR}/vision_ledger.py" "tools/vision_ledger.py"; do
  [ -f "$_cand" ] && { VL="$_cand"; break; }
done
# ⛔ 只检本 skill 画的图：流程/架构图前缀（fig_arch/fig_flow_/fig_roadmap/fig_pipeline/fig_framework），
#    以及其余有同名 .html 的 PDF（如 fig_network_comm）；数据图（fig_q1_* 等）由上一步 paper-figure 自检，不在此扫。
HTML_FIGS=()
for pdf in figures/fig_*.pdf; do
  [ -f "$pdf" ] || continue
  bn=$(basename "$pdf" .pdf)
  [ -f "_mcm_ai/adopted/$bn" ] && continue   # 美赛 AI 图：Step 0.5 已按图规格核对文字与关系，没有 HTML 源，不在这里看图
  case "$bn" in fig_arch*|fig_flow_*|fig_roadmap*|fig_pipeline*|fig_framework*) HTML_FIGS+=("$pdf"); continue ;; esac
  [ -f "figures/${bn}.html" ] && HTML_FIGS+=("$pdf")
done
if [ -z "$VL" ]; then
  echo "🟥 找不到 vision_ledger.py（_utils/、\$MH_TOOLS_DIR 都没有）：HTML 流程/架构图视觉审查未完成（环境限制，不硬拦）"
elif [ "$FAST_MODE" = "1" ]; then
  echo "⚡ 已按设置跳过 HTML 视觉自检（省 API）"
  $PYTHON "$VL" disable --kind drawio --reason "快速模式或已在高级选项关闭流程图视觉质检"
elif [ "${#HTML_FIGS[@]}" -gt 0 ]; then
  $PYTHON "$VL" review --kind drawio "${HTML_FIGS[@]}"
fi
```

**⛔ 当某张图返回 ISSUE 时，你必须逐步修复（不是只跑检测命令）：**
1. 用 **Read** 读该图的 `figures/fig_xxx.html`。
2. 按 vision 反馈改（HTML 是相对布局，改法比 drawio 简单）：
   - "文字溢出/截断" → 加大对应节点 `min-width` 或缩短文字（CSS 已 wrap，一般是 width 太窄）。
   - "配色刺眼/杂乱" → 按《设计规范 B 节》从 `H0` 重新推导色板，饱和度 ≤55%、有意义色 ≤4，别自造高饱和色。
   - "布局松散/大片留白" → 内容居中的类已处理；检查是否漏填内容或容器过宽。
   - ⛔ **"节点不对齐/大小参差/边缘不齐/箭头歪接/间距忽大忽小"（最常见的"丑"）** → 按 D.1 ④ 硬纪律改：并列节点改用 `grid`+`1fr`（或 flex `flex:1`+`align-items:stretch`）强制等宽等高；多行多列用 `display:grid` 让行列自动对齐；箭头 `align-items:center` 接中轴；`gap`/`padding`/`border-radius` 全篇统一。**别手写不同 width、别用 margin 挪位置**——那正是参差的根源。
   - ⛔ **"连线缺失/不对称/节点孤立/三行结构不一致"** → 先对照规划（TOPIC_PLAN.md 或赛题分析里这张图的说明）和正文的模型设定，确认这条关系在研究里**真实存在**才补线；不存在就别为对称补线——改用分组框把并列项框在一起再整体连一条线、或调整布局让孤立感消失。⛔ 绝不为了视觉对称画出研究里没有的关系（例：三个指标维度本应都汇入综合得分，却为了每行都有箭头而把它们分别连到"控制变量""空间权重"）。看图模型只看版面、不知道每条线的含义，它建议的连线要你核对语义后再采纳。
   - "出现 HTML 源码/黑背景" → 检查标签是否闭合、`body{margin:0}`。
3. **重新出 PDF**（Step 3 命令），再跑 html_pdf_check（Step 4），再重跑本块：只有改过的图会重新付费看。
4. 一次把这张图的全部 ISSUE 改好再重跑——同一张图一小时内最多看 4 个版本；有问题没修好的图 Step 7 最终门会挡住。

### Step 5.5: 生成 TikZ 几何示意图（⛔ 仅当 Step 1 判定 NEED_TIKZ=1；否则整步跳过）

⚠ **公式本身不用 TikZ**：流程/算法/架构图里的公式直接写进 HTML 节点，出图加 `--render-math` 由 KaTeX 渲染即可（见 Step 3）。本步只画 HTML 摆不准的**精密几何示意图**——需要按真实坐标画点/线/角度/向量场的图（绳系摆几何、光路、受力分解、坐标标注等），用 TikZ 编译成矢量 PDF。**无这类几何图需求（`NEED_TIKZ=0`）直接跳过本步。**

```bash
# ⛔⛔ 就地重算 NEED_TIKZ（关键修复）：本 skill bash 块间不共享变量，Step 1 算的 NEED_TIKZ
#     在本块为空 → 老逻辑 `[ "$NEED_TIKZ" != "1" ]` 会因空值恒真而误跳过整步（TikZ 静默丢失）。
#     这里重定位 PLAN_DOC 并重新判定，与 Step 1 同口径。
PLAN_DOC=""
for f in PROBLEM_ANALYSIS.md PROPOSAL.md PAPER_PLAN.md TOPIC_PLAN.md; do [ -f "$f" ] && { PLAN_DOC="$f"; break; }; done
NEED_TIKZ=0
# ⛔ 判据①：manifest/规划里出现 tikz_ 图名 = 硬需求（与 Step 6 对账、drawio 侧同口径）
if grep -qE '^[[:space:]]*-[[:space:]]+tikz_' "$PLAN_DOC" 2>/dev/null || grep -qE 'tikz_[a-zA-Z0-9_]+' "$PLAN_DOC" 2>/dev/null; then NEED_TIKZ=1; fi
# ⛔ 判据②：规划提到精密几何图关键词
if grep -qiE 'tikz|几何示意|几何图|受力分解|坐标.*示意|光路' "$PLAN_DOC" 2>/dev/null; then NEED_TIKZ=1; fi
# 统计建模（TOPIC_PLAN.md）：只认 manifest 里真列出的 tikz_ 图名（与 Step 1 同口径）
if [ "$PLAN_DOC" = "TOPIC_PLAN.md" ]; then
    NEED_TIKZ=0
    awk '/<!-- BEGIN FIGURE_MANIFEST -->/,/<!-- END FIGURE_MANIFEST -->/' TOPIC_PLAN.md | grep -qE '^[[:space:]]*-[[:space:]]+tikz_' && NEED_TIKZ=1
fi
# ⛔ XELATEX 也可能跨块丢失，就地重取
[ -z "$XELATEX" ] && XELATEX=$(command -v xelatex 2>/dev/null)
echo "重算 NEED_TIKZ=$NEED_TIKZ, XELATEX=${XELATEX:-（无）}, PLAN_DOC=${PLAN_DOC:-（无）}"

if [ "$NEED_TIKZ" != "1" ]; then
  echo "ℹ 规划无精密几何图需求，跳过 TikZ（Step 5.5）"
elif [ -z "$XELATEX" ]; then
  # ⛔ 硬需求但无编译器：这是必须暴露的失败，不能静默跳过（Word 侧历史 bug 根因之一）
  echo "❌❌ 规划要求 TikZ 几何图但本机无 xelatex，无法编译 → 论文将缺规划的几何图！"
  echo "    请在设置页安装 LaTeX(MiKTeX) 后重跑本步；严禁用 matplotlib/HTML 顶替 TikZ 几何图。"
else
  echo "=== 开始生成 TikZ 几何图（manifest 硬合同，逐个必产）==="
fi
```

**⛔ 若 `NEED_TIKZ=1` 且 `XELATEX` 可用，按下面做（否则按上面的失败提示处理，绝不用 matplotlib 顶替）：**

⛔⛔ **硬合同：FIGURE_MANIFEST 的 TIKZ 清单必须逐个产出同名 TikZ PDF，不许换、不许跳。**
**唯一例外**：`MODELING_REPORT.md` 写明某张规划图对应的方法已降为交叉验证/备选、正文不展开（见其「图表调整」），这张图不画——在 `figures/FIGURE_SKIPPED.json` 登记 `{"skipped": [{"name": "<图名>", "reason": "对应方法已降为交叉验证/备选", "missing": "MODELING_REPORT.md <章节>：正文不展开"}]}`，并在 `UPSTREAM_ISSUES.md` 写一行这张图不画的原因。后台认这份登记（最多跳过规划的一半）；技术路线图 `fig_roadmap` 不能跳。
规划阶段列进 TIKZ 类的每个 `tikz_<name>` 都是对本步的硬合同：**必须产出 `figures/<name>.pdf`（真 TikZ 编译产物），严禁用 matplotlib 数据图或 HTML 替代、严禁因"觉得不够精密/函数曲线用数据图更好"而跳过或改名**。规划端已保证只有真几何图（可行域/相平面/受力/几何示意/光路/架构）才会进 TIKZ 类，函数曲线等已归 DATA 类——所以这里列出的就该老老实实用 TikZ 画。先提取清单：

```bash
# ⛔ 就地重解析 PLAN_DOC（本 skill bash 块间不共享变量，Step 1 的 PLAN_DOC 在此块为空，必须重定位）
PLAN_DOC=""
for f in PROBLEM_ANALYSIS.md PROPOSAL.md PAPER_PLAN.md TOPIC_PLAN.md; do [ -f "$f" ] && { PLAN_DOC="$f"; break; }; done
# ⛔ 从 manifest 提取所有 tikz_ 名（这就是必须逐个产出的硬合同清单）
TIKZ_NAMES=$(awk '/BEGIN FIGURE_MANIFEST/,/END FIGURE_MANIFEST/' "$PLAN_DOC" 2>/dev/null | grep -oE 'tikz_[a-zA-Z0-9_]+' | sort -u)
[ -z "$TIKZ_NAMES" ] && TIKZ_NAMES=$(grep -oE 'tikz_[a-zA-Z0-9_]+' "$PLAN_DOC" 2>/dev/null | sort -u)
# 已按「唯一例外」登记不画的从清单里去掉
_KEEP=""
for name in $TIKZ_NAMES; do
  if grep -q "\"$name\"" figures/FIGURE_SKIPPED.json 2>/dev/null && grep -q "$name" UPSTREAM_ISSUES.md 2>/dev/null; then echo "ℹ $name 已登记不画，跳过"; else _KEEP="$_KEEP $name"; fi
done
TIKZ_NAMES=$(echo $_KEEP)
echo "规划要求的 TikZ 图（必须逐个产出同名 .pdf）：$TIKZ_NAMES"
```

⛔⛔ **TikZ 最终尺寸与净空规则（避免文字撞图/标注互叠）**：不要用“原始画布小于 3cm 就固定放大”这类机械公式。以论文最终插入宽度下的有效字号、线宽和真实文字边界为准。

- 主要语义文字与辅助标签最终均不得低于约 8pt；密图应重排或拆图，不能继续缩字。
- 节点净空按文字实际边界和边标签计算；多标签场景用相对定位、散射或引线。
- 图过密时先删冗余、调顺序、改方向、使用 matrix/手动分层或拆成总览+局部，最后才小幅整体缩放；默认 XeLaTeX 不直接调用依赖 LuaTeX 的自动 graph drawing。
- `\resizebox`/`\adjustbox` 只能作为最大尺寸兜底，使用后必须重查有效字号、箭头和线宽，不能用来掩盖错误布局。

1. **读规则**（用变量，优雅降级）：
```bash
[ -n "$TIKZ_RULES" ] && cat "$TIKZ_RULES" || echo "（无 tikz_rules.md，按上面内置规则画）"
cat _utils/tikz_style_families.md 2>/dev/null || cat skills/shared-scripts/tikz_style_families.md 2>/dev/null || true
```

2. **为 `$TIKZ_NAMES` 里的每个 `tikz_<name>` 写一个独立的 `figures/<name>.tex`**（产物名=规划名，天然对齐硬合同；不要再用合集 `tikz_diagrams.tex`，否则拆页后名字 `tikz_diagrams_1` 对不上 manifest 的 `tikz_<name>`）。
   - 每个 .tex 是可独立编译的完整文档（`\documentclass{standalone}` 或 `article`+`\pagestyle{empty}` 均可），内含**一个** `\begin{tikzpicture}`。
   - ⛔ 中文用 xelatex + `\usepackage{ctex}`（或 `fontspec` 指定中文字体），否则中文丢失。
   - ⛔ **图内不写标题**（交给 LaTeX `\caption{}`）。
   - ⛔ 图内文字语言 = `$FIG_LANG`。

3. **逐个编译 + 修复循环（每张最多 3 轮）**：
```bash
# ⛔⛔ 就地重取 XELATEX（关键修复）：bash 块间不共享变量，前面块取的 XELATEX 在本块为空 →
#     `"$XELATEX" ...` 会退化成执行空命令、编译必失败、TikZ 静默产不出。必须在本块重取。
[ -z "$XELATEX" ] && XELATEX=$(command -v xelatex 2>/dev/null)
if [ -z "$XELATEX" ]; then
  echo "❌❌ 本块无 xelatex，无法编译 TikZ。请装 LaTeX(MiKTeX) 后重跑；严禁用 matplotlib/HTML 顶替。"
fi
# 结构自检脚本也可能跨块丢，就地重定位（空则跳过自检，不致命）
[ -z "$TIKZ_CHECK" ] && for f in _utils/tikz_check.sh skills/shared-scripts/tikz_check.sh; do [ -f "$f" ] && { TIKZ_CHECK="$f"; break; }; done
for tname in $TIKZ_NAMES; do
  tex="figures/${tname}.tex"
  if [ ! -f "$tex" ]; then
    echo "⛔ 硬合同缺口：manifest 要求 $tname 但没写 $tex —— 必须先写出该 TikZ 源码再编译（不许用数据图替代/跳过）"
    continue
  fi
  [ -z "$XELATEX" ] && { echo "⛔ 跳过编译 $tname（无 xelatex），但这是失败不是完成"; continue; }
  for TROUND in 1 2 3; do
    echo "=== TikZ 编译 $tname round $TROUND ==="
    "$XELATEX" -interaction=nonstopmode -output-directory=figures "$tex" 2>&1 | tail -12
    if [ ! -f "figures/${tname}.pdf" ]; then
      echo "⛔ $tname 编译失败：检查数学模式配对/缺 \\usetikzlibrary/中文需 ctex。读 $tex 修复后进入下一轮"
      continue
    fi
    # 结构自检（有脚本才跑）
    if [ -n "$TIKZ_CHECK" ]; then
      bash "$TIKZ_CHECK" "$tex"; TC=$?
      if [ "$TC" -gt 0 ]; then echo "⛔ $tname tikz_check 有 $TC 个 CRITICAL，读 $tex 修复后重编"; continue; fi
    fi
    echo "✅ $tname 编译通过 + 结构自检通过"; break
  done
  [ -f "figures/${tname}.pdf" ] || echo "⚠ $tname 三轮仍未出 PDF：尽量简化公式/减少标注层后再试；实在编不过在 latex_includes.tex 该图位置留 '% TODO: $tname 编译失败，需人工补' 注释，不阻塞其余产物"
done
```

⛔ **失败兜底**：HTML 引擎**没有 drawio 可退**。若某公式图 3 轮编不出，**大幅精简**（去掉次要标注、拆成两张更简单的图、公式改行内文字描述）再试；仍不行则**保留其余已成功产物**，在 latex_includes.tex 该图位置写一行 `% TODO: tikz_xxx 编译失败，需人工补` 注释，**不阻塞整步结束**。

### Step 5.6: TikZ 视觉自检（vision LLM；没审成不阻塞；FAST_MODE=1 跳过）

结构自检看不出渲染后的视觉挤叠。这一步由 `vision_ledger.py review --kind tikz` 把每张 PDF 转成 PNG（PyMuPDF 200 DPI）后交给 `tikz_vision_check.py` 看一次，按原 PDF 的内容记账。**只检 TikZ 图**（同名 .tex 含 tikzpicture 的 PDF，或 `tikz_` 前缀），HTML 流程图前缀（`fig_arch/fig_flow_/fig_roadmap/fig_pipeline/fig_framework`）已在 Step 5 检过，这里排除。

```bash
# ⛔ 块内自检 FAST_MODE（本 skill bash 块间不共享变量，须就地 detect，否则快速模式跳不掉 vision）。
FAST_MODE=0; grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
# ⛔ 用户在高级选项【关闭】了流程图/TikZ 视觉质检 → 跳过 vision（免费的 html_pdf_check/几何自检/tikz_check 照常跑）。
grep -q 'MH_SKIP_DIAGRAM_VISION=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
PYTHON="${MH_PYTHON:-python}"
VL=""
for _cand in "_utils/vision_ledger.py" "${MH_TOOLS_DIR}/vision_ledger.py" "tools/vision_ledger.py"; do
  [ -f "$_cand" ] && { VL="$_cand"; break; }
done
# 多页 tikz_diagrams.pdf 先拆单页便于逐张检
command -v pdfseparate >/dev/null 2>&1 && [ -f figures/tikz_diagrams.pdf ] && \
  pdfseparate figures/tikz_diagrams.pdf figures/tikz_diagrams_%d.pdf 2>/dev/null
# ⛔ 以实际产物为准（不看规划标志 NEED_TIKZ）：tikz_ 前缀，或同名 .tex 含 tikzpicture；排除 HTML 流程图前缀。
#    只认同名 .tex，绝不回退到合集 tikz_diagrams.tex——否则无同名 .tex 的数据图会被误判成 TikZ 图。
#    grep 不写反斜杠：本机 Bash 会把成对的反斜杠吃成一个。
TIKZ_PDFS=()
for pdf in figures/*.pdf; do
  [ -f "$pdf" ] || continue
  bn=$(basename "$pdf" .pdf)
  case "$bn" in fig_arch*|fig_flow_*|fig_roadmap*|fig_pipeline*|fig_framework*) continue ;; esac
  # 合集 tikz_diagrams.pdf 已拆成单页时只看单页（合集第一页就是 _1，重复看要多付一次钱）
  [ "$bn" = "tikz_diagrams" ] && [ -f figures/tikz_diagrams_1.pdf ] && continue
  if [ "${bn#tikz_}" != "$bn" ] || { [ -f "figures/${bn}.tex" ] && grep -q 'begin{tikzpicture}' "figures/${bn}.tex" 2>/dev/null; }; then
    TIKZ_PDFS+=("$pdf")
  fi
done
if [ "${#TIKZ_PDFS[@]}" -eq 0 ]; then
  echo "ℹ 未发现 TikZ 图产物，无需 TikZ 视觉自检"
elif [ -z "$VL" ]; then
  echo "🟥 找不到 vision_ledger.py（_utils/、\$MH_TOOLS_DIR 都没有）：TikZ 图视觉审查未完成（环境限制，不硬拦）"
elif [ "$FAST_MODE" = "1" ]; then
  echo "⚡ 已按设置跳过 TikZ 视觉自检（省 API）；结构/几何自检仍由最终门把关。"
  $PYTHON "$VL" disable --kind tikz --reason "快速模式或已在高级选项关闭 TikZ 视觉质检"
else
  $PYTHON "$VL" review --kind tikz "${TIKZ_PDFS[@]}"
fi
```

**⛔ 当某张返回 ISSUE 时，逐步修复**：用 Read 读对应 `.tex`（没有同名 .tex 的拆页图读 `tikz_diagrams.tex`），按反馈调坐标/间距/节点宽度/scale/颜色，用 Edit 写回，重编 xelatex（`"$XELATEX" -interaction=nonstopmode -output-directory=figures <tex>`），再重跑本块——只有改过的图会重新付费看。常见修法：scale 不够加 `scale=2.0`；标注间距 < 0.5cm 拉到 0.8cm+；rotate=90 长文字留 y 跨度 1.5cm+。**只修【客观硬伤】**（文字截断/节点重叠/公式撕断/内容越界），不要为「四角空白/浮空标签/贴线」这类主观意见反复挪标签——同一张图一小时内最多看 4 个版本，有问题没修好的图 Step 7 最终门会挡住。

### Step 6: 更新 latex_includes.tex（⛔ 每张都要有 include 块）

为每张 PDF **追加**（`>>`，不覆盖）一个 figure 块到 `figures/latex_includes.tex`。⛔ 前一步 paper-figure 已写入数据图的 include，本步只追加本 skill 的图，不破坏已有内容。⛔ `_mcm_ai/adopted/<图名>` 存在的图（美赛 AI 图：Step 0.5 采用的总览图和清单里的流程/原理图）不要手写 include：追加完本步自己的 include 后，跑下面"美赛合并块"把它们从 `_mcm_ai/includes.tex` 原样并入。

**⛔ 美赛合并块**（不是美赛、或没有 `_mcm_ai/includes.tex` 时什么都不做）：把 `_mcm_ai/includes.tex` 里 latex_includes.tex 还没有的 figure 块原样追加（不改宽度、不改图注，按 `\label` 去重；数据图步骤已并入的机制示意图不会重复）：

```bash
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
[ -f _mcm_ai/includes.tex ] && "$PYTHON" - <<'PY'
import pathlib, re
B = chr(92)   # 反斜杠用 chr(92) 拼：这段正文里不能有成对的反斜杠（Bash 工具会吃掉一个）
src, dst = pathlib.Path('_mcm_ai/includes.tex'), pathlib.Path('figures/latex_includes.tex')
have = dst.read_text(encoding='utf-8') if dst.exists() else ''
begin, end = re.escape(B + 'begin{figure}'), re.escape(B + 'end{figure}')
blocks = re.findall('(?:%[^\n]*\n)?' + begin + '.*?' + end, src.read_text(encoding='utf-8'), re.S)
add = []
for b in blocks:
    m = re.search(re.escape(B + 'label{') + '([^}]*)}', b)
    if m and B + 'label{' + m.group(1) + '}' not in have and b not in add:
        add.append(b)
if add:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(have.rstrip('\n') + '\n\n' + '\n\n'.join(add) + '\n', encoding='utf-8')
print(f'MCM_AI_INCLUDES merged={len(add)} total={len(blocks)}')
PY
```

**尺寸规则**（下表仅是追加 include 块时的占位初值；真正宽度由后面的密度感知脚本重写。`height` 只是防溢出上限）：

| 图类型 | width | height（防溢出上限） |
|---|---|---|
| 技术路线图 | `0.90\textwidth`（占位） | `0.8\textheight` |
| Pipeline | `0.90\textwidth`（占位） | `0.8\textheight` |
| 架构图 | `0.90\textwidth`（占位） | `0.8\textheight` |
| 求解流程图 | `0.9\textwidth` | `0.8\textheight` |
| 框架矩阵 | `0.90\textwidth`（占位） | `0.8\textheight` |

⛔ 所有图必须有 `keepaspectratio`。⛔ caption 必须与论文语言一致，由你按图意写。

**⛔⛔ 追加完所有 include 块后，必须跑 `fig_include_size.py`**。数据图按真实长宽比分档；流程图/架构图/路线图还会读取 PDF 内有效字号、文字量和文本块数，自动决定简单图是否需要铺满、密图是否需要放大。`--strict` 会阻止“通栏后仍看不清”或竖长逻辑图继续进入论文：
```bash
$PYTHON _utils/fig_include_size.py --figdir figures --latex figures/latex_includes.tex --strict 2>&1 | tail -30
# 横向/近方逻辑框图(fig_arch/roadmap/flow/pipeline/framework 且 r≤1.05)
# → 按 p10 有效字号 + 文字/文本块密度自适应到 0.80~0.98\textwidth，并保证估算字号≥8pt；
# 其它图按高/宽分档: ≤0.8→0.90 / ≤1.2→0.80 / ≤1.6→0.60 / >1.6→0.46；height 一律≤0.8\textheight
# strict 失败: 不要手改更大 width；回到 HTML 缩短节点、阶段内横排，或把一张密图拆成两张
```
> 这是确定性兜底：同一张 PDF 每次会得到同一宽度；不是让模型凭感觉猜。**脚本退出 0 后，latex_includes.tex 里的尺寸才是最终值**，下游 comp-paper 直接复制引用。退出 1 代表物理上已经没有放大空间，必须回源调整结构。

随后按刚写入的真实插入尺寸执行 PDF 终检；这一步不调用模型、不消耗额度：

```bash
$PYTHON _utils/figure_pdf_quality_check.py figures --paper paper
```

字体未嵌入、最终 10% 分位字号低于 8pt 或高置信文字压盖均必须回源修复并重出 PDF。

**⛔⛔ caption 长度铁律（问题「流程图名字太长」的根因）**：caption 只写**图的类别/主题**，≤ 20 个汉字（英文 ≤ 12 词），例如「求解流程图」「问题一求解流程」「整体技术路线图」「系统架构图」。**禁止把整段方法描述、模型名称罗列、步骤枚举塞进 caption**（如「基于XGBoost与模拟退火的滤后水浊度预测多站点再平衡求解总体流程与验证框架」这种一长串是错的）。详细说明写进正文，不写进标题。

**⛔⛔ 尺寸铁律（同时防「简单图过大」「密图太小」「竖图占满页」）**：不要手改脚本算出的宽度。简单图可能只需 `0.80~0.86`，一般图约 `0.88~0.94`，密图才接近 `0.96~0.98`；竖长或通栏后仍不足 8pt 时必须回源重排。`height=0.8\textheight` 只是防溢出上限。更根本的解法在**图本身的布局**：
- ⛔ **别画成纯竖向长条**，但**也别横向铺开**——两个方向都有硬上限（0.1 节）：横过头字被缩糊（`宽/字号 ≤49`），竖过头占满整页（`高/宽 ≤1.05`）。**正解是「阶段竖排 + 每阶段内部横排 2~3 个节点」**，这样高度按阶段数走、宽度按每阶段节点数走，两个方向都可控。⛔ 一个阶段内的节点**一律横排**：竖排会让高度随节点数累加，实测 5 阶段 × 2 节点竖摞 = 比例 1.4+、占页 83%，必违规。
- ⛔ 竖向布局仅在逻辑上确有强上下依赖（如迭代循环）时才用，且尽量把并列分支横向摊开，压低总高度。
- 目标：出的 PDF 宽高比接近 4:3 ~ 16:9，**不要接近或超过 1:1.5 的瘦高比**（瘦高图一放进论文就占满页）。

**⛔⛔⛔ 结构生成语法（PRIMARY PATH——不是选模板，是按轴自己生成）**

⛔ **为什么不用"选一个骨架"**：骨架池是**有限的命名结构**，池子多大、长相就只有多少种；配色/圆角这些旋钮只改皮肤，结构被池子钉死 → **换皮不换骨，怎么随机都"像一个模子刻出来的"**（这是真实反馈）。

⛔ **正确做法**：把"结构"拆成 **5 条互相正交的决策轴**，各自从种子取值，**再由你自己写 CSS 去实现这个组合**。轴只规定"要达到什么效果"，**不规定怎么写** —— 所以同一组合下不同题目仍会长得不同，而不同组合则是**骨架级**的差异。

```bash
# ⛔ 5 条结构轴（与造型旋钮取独立位段，互不相关）
SPINE=$((    (SEED / 53) % 6 ))   # 主脉靠什么承载
STGPOS=$((   (SEED / 59) % 4 ))   # 阶段标签怎么摆
TIERBY=$((   (SEED / 61) % 4 ))   # 三级重量靠线型/浅底/侧条/留白表达，禁成片粗边
FOCUSBY=$((  (SEED / 67) % 4 ))   # 焦点怎么标；全图最多一个，禁双线/反色/粗边叠加
SYMM=$((     (SEED / 71) % 3 ))   # 对称性
echo "🏗 结构轴 SPINE=$SPINE STGPOS=$STGPOS TIERBY=$TIERBY FOCUSBY=$FOCUSBY SYMM=$SYMM"
```

| 轴 | 值 | 含义（⛔ 只说效果，CSS 你自己写） |
|---|---|---|
| **SPINE**<br>主脉载体 | 0 | **竖箭头链**：节点间竖箭头串起流向 |
| | 1 | **中央轴线**：一条贯穿竖线，阶段挂在轴两侧，轴上打圆点作刻度 |
| | 2 | **编号序列**：⛔ 不画任何连线，靠编号顺序表达流向（最简，也最不 AI） |
| | 3 | **分区边框**：每阶段一个框，框的上下堆叠即顺序 |
| | 4 | **左侧泳道条**：左侧一条竖灰带贯穿全图，阶段名写在带上 |
| | 5 | **阶梯缩进**：每阶段递进缩进，靠位置落差表达推进 |
| **STGPOS**<br>标签位置 | 0 | 左列右对齐 + 竖分隔线 |
| | 1 | 上方 + 横分隔线 |
| | 2 | 行首内联小签（细边小方块） |
| | 3 | **大编号作背景层**：编号放大到 30px+、用**空心字**（`color:transparent;-webkit-text-stroke:0.8px #000`），名称压在旁边。⛔ 不用浅灰、⛔ 也不用 `opacity`（合成后落禁灰区间，见 0.2 节） |
| **TIERBY**<br>层次载体 | 0 | **边框线型**为主（细实 / 虚线），线宽保持 0.8–1.4px |
| | 1 | **浅底与白底**分组；黑白族仍保持全白，只用分组留白 |
| | 2 | **单侧细条**为主（无 / 1px / 2px），其余极简 |
| | 3 | **字号 + 留白**为主（500/600/700 + padding 递增），边框统一细线 |
| **FOCUSBY**<br>焦点标记 | 0 | 1.4px 细强调边；黑白族仍为黑线 |
| | 1 | 顶横条 2px |
| | 2 | 左竖条 2px |
| | 3 | 编号徽标或编号放大，不加黑底 |
| **SYMM**<br>对称性 | 0 | 全左对齐 |
| | 1 | 全居中 |
| | 2 | **左右交替**（⛔ 仅当 `SPINE=1` 时可用；否则回落 0） |

**⛔ 硬性依赖与冲突消解（照此判，别自由发挥）**：
1. `SYMM=2` 要求 `SPINE=1`（没有中央轴，"左右交替"无处可挂）→ 不满足则 `SYMM=0`。
2. `FOCUSBY=3` 优先配合编号；若该图无阶段编号则回落 `FOCUSBY=1`。
3. `SPINE=4`（左侧泳道条）与 `STGPOS=0`（左列标签）**抢同一块空间** → 此时 `STGPOS` 强制改 1。
4. `SPINE=2`（无连线）时，**流向必须靠编号显式表达** → `NUMBER` 强制非 3（不能"不编号"）。
5. ⛔ 以上消解**不算"违反种子"**，而是"轴之间本就有语义依赖"。消解后仍不过闸，才走下面骨架池的降级路径。

**⛔ 组合空间**：6×4×4×4×3 = 1152 种结构；真正差异还来自每题不同的阶段数、分支数、汇合方式、反馈关系和节点角色。颜色不参与跨项目随机。

---

**⛔⛔⛔ 拓扑轴（比上面 5 条结构轴更高一级 —— 上面那 5 条只改装饰，这 5 条改骨架）**

⛔ **为什么必须加这一层**（真实翻车）：只用上面 5 条轴生成 6 张技术路线图，**6 张全是"竖着排的若干行"**，被用户当场指认"非常单调、完全不像技术路线图"。根因是 `SPINE/STGPOS/TIERBY/FOCUSBY/SYMM` **没有一条管分层、分叉、汇聚、反馈** —— 不管取什么值，拓扑恒定。

```bash
# ⛔ 5 条拓扑轴（取独立位段，与上面的结构轴/造型旋钮互不相关）
TOPO=$((   (SEED / 73) % 5 ))   # 等价骨架选择种子；矩阵只由真实比较语义触发
LAYERS=$(( (SEED / 79) % 3 ))   # 层数：0三层 1四层 2五层
CONV=$((   (SEED / 83) % 3 ))   # 汇聚：0全汇聚 1逐级归并 2各自出口
FB=$((     (SEED / 89) % 3 ))   # 反馈：0无 1单条回基座 2分层多回边
DETAIL=$(( (SEED / 97) % 2 ))   # 总览粒度：0方法+产出 1框内并列；禁止随机展开全部步骤
echo "🧭 拓扑 TOPO=$TOPO LAYERS=$LAYERS CONV=$CONV FB=$FB DETAIL=$DETAIL"
```

| `TOPO` | 骨架 | 什么内容适合 | 实测尺寸 |
|---|---|---|---|
| 0 | **层带**：行=层、列=子问题 | 各问步骤高度同构（横看同层对比、纵看单问链路） | 609×304 |
| 1 | **泳道**：行=子问题、列=阶段 | 各问步骤差异大、需要写详细方法名（列宽可到 150px） | 597×389 |
| 2 | **分组框**：每组一个虚线框 | 子问题能按机制分成 2~3 组 | — |
| 3 | **树状递进**：根→分叉→各支挂问题 | 有共用内核 + 逻辑上的真实分支 | 556×372 |
| 4 | **中轴双侧**：竖轴承载推进，两侧挂内容 | **物理过程链**（左=模型、右=该段关键量） | 604×405 |
| M | **矩阵（非种子选项）**：真实比较维度构成行×列 | 只有矩阵本身承载必要比较关系且总格数不超过 16 时 | — |

**⛔ 拓扑轴的硬性依赖（照此判）**：
1. `TOPO=3`（树状）要求内容**真的能分支** —— 找不到逻辑分组就回落 `TOPO=0`。⛔ 不许为了套树状硬凑分支。
2. `TOPO=4`（中轴双侧）要求内容是**过程链**（前一步的输出是后一步的输入）；并列型内容回落 `TOPO=1`。
3. `TOPO=1` + `DETAIL=1`（框内并列）时每行最多 3 个语义节点，否则改为分层或拆图。
4. `CONV=2`（各自出口）要求各子问题**确实独立交付**；若最后有联合问题，必须用 `CONV=0/1`。⛔ 汇聚方式画错就是逻辑错误，不是风格选择。
5. `FB=2` 不得直接照种子画多回边：路线图只保留最关键的一条真实反馈；没有真实反馈时强制 `FB=0`。
6. ⛔ **内容逻辑永远压过种子**：以上回落不算"违反种子"。

**⛔ 差异化判据**：稳定种子只在语义等价的候选骨架之间选择；题目自身的阶段数、扇出、汇合、反馈和角色分布才是主因。用户选定的配色族必须保持不变，绝不靠随机换色制造差异。

**⛔ 三条不随轴变的铁律**（任何组合都必须满足，`--norm-check` 会拦）：
- 焦点**最多 1 个**；路线图节点硬上限 18、全图可见文字硬上限 560；`宽/字号 ≤49` 且 `高/宽 ≤1.05`。
- 阶段内节点**一律横排**（竖排会让高度随节点数累加，必撞占页上限）。
- 对齐用 `grid`，并给同行/同列打 `data-mh-row`/`data-mh-col`。

**⛔ 下面的骨架池是 FALLBACK**：仅当上面按轴生成的图**连续两轮过不了闸**时，退回骨架池选一个已验证安全的结构。⛔ **正常流程走结构生成语法，不查骨架池。**

**⛔ 技术路线图 / 求解流程图 骨架池（FALLBACK 兜底，非首选）**：**禁止**画成「A→B→C→D」一条线。从下表选一个——⛔ **必须先按内容形状筛出「可行集」，再在可行集内选**（见下方可行性矩阵）。

**所有骨架都是「阶段竖排 + 阶段内横排」的变体**。⛔ **这不是保守，是实跑淘汰的结果**：曾放过一个「阶段横排」骨架（`wide`），12 种内容形状**全部超宽**（748~1523px，字缩到 3.7pt），一次都没过闸。**教训：骨架变化必须留在竖排范式内部，任何"把阶段横向铺开"的设计都会撞穿 `宽/字号 ≤49` 预算。**

| 骨架 | 结构 | 何时可用 |
|---|---|---|
| **`col1` 单列** | 阶段竖排单列，带内节点横排，左/上/签三种标签位 | **恒可用**（保底选项） |
| **`railed` 贯穿侧栏** | 主栈同 `col1`，右侧加一条虚线框侧栏写横切关注点（全程校验/量纲核对/约束回溯） | 阶段 ≤5 且模块不吃紧 |
| **`grouped` 分组节奏** | 同 `col1`，但阶段分 2 组、组间加一条细分隔线（靠留白节奏制造层次） | 阶段 ≥4 |
| **`col2` 两列蛇形** | 阶段分两列走蛇形，矮胖 | **仅当每阶段 1 个节点** |

**⛔ 可行性矩阵（实跑得来，直接查表，别自己猜）**——`S` = 阶段数，`N` = 每阶段节点数：

| S×N | `col1` | `railed` | `grouped` | `col2` | 可行集大小 |
|---|---|---|---|---|---|
| 3×2 | ✅ 431px | ✅ 527px | ✅ 431px | ❌ 834px 超宽 | 3 |
| 4×2 | ✅ 431px | ✅ 527px | ✅ 431px | ❌ 超宽 | 3 |
| 5×2 | ✅ 431px | ✅ 527px | ✅ 431px | ❌ 超宽 | 3 |
| 5×1 | ✅ 274px | ✅ 370px | ❌ 比例 1.12 | ✅ 520px | 3 |
| 6×2 | ✅ 431px | ❌ 模块超 | ✅ 431px | ❌ 超宽 | 2 |
| 6×3 | ❌ 模块超 | ❌ | ❌ | ❌ | **0 → 必须减内容** |

**⛔ 选法（三步，顺序不能反）**：① 按内容定 `S`/`N` → ② 查表得可行集 → ③ 用 `SKELETON % 可行集大小` 在**可行集内**选。⛔ **若选中的骨架实测仍不过 `--norm-check`，按上表顺序（`col1` → `railed` → `grouped` → `col2`）降级重试**——**规范永远压过随机多样性**。实跑验证：8 个真实工作区经此流程 **8/8 双闸全过**，其中 2 个发生了降级。

- ⛔ **配色默认纯黑白 mono**（见 Step1）；用户可在前端手选朴素暖棕/现代靛蓝。三族均锁定颜色，多样性只由真实语义骨架与非颜色造型旋钮承担。
- ⛔ **连线可靠铁律(k4 双栏真实翻过车)**：固定宽度的并排结构(双栏/主干列)**必须用 `display:grid;grid-template-columns:<定宽> ...`**，⛔ **禁用 `flex:0 0 <固定px>` + 外层 `fit-content` 混搭**——那样 fit-content 算不对总宽、节点会越出右边界(geom-check 会 FAIL)。竖箭头放与主干**同宽的容器**里居中(保证接主干中轴)；横挂线从节点边缘起、接对侧节点。
- ⛔ **对齐标记(每个骨架都要打)**：主干列/纵向节点+其间竖箭头打 `data-mh-col="1"`(第二列 `"2"`)，同一行并列节点打 `data-mh-row="1"`（每个阶段带用自己的行号）——`--geom-check` 会验证同组中轴是否成一条线，把手写 width/margin 造成的"差几像素错位"抓成 FAIL(见 G.5 第 4 条)。
- ⛔ 每张出图后**必过 `--geom-check`（Step 4.5）和 `--norm-check`（Step 4.6）两道闸**，退出码 1 都必修。前者抓图内重叠/越界/错位，后者抓缩进论文后字糊/占页——**两者互不覆盖**。选中哪个骨架，都要守 D.1 ④ 对齐纪律(grid+1fr/stretch)。
- ⛔ 骨架只是脚手架，**节点必须填本题真实实体**(守 A.1，不写"数据预处理/建立模型"空词)。

```latex
% === 技术路线图 ===
\begin{figure}[H]
\centering
\includegraphics[width=\textwidth,height=0.7\textheight,keepaspectratio]{figures/fig_roadmap.pdf}
\caption{整体技术路线图}\label{fig:roadmap}
\end{figure}
```

**⛔⛔ TikZ 公式图也必须写进 latex_includes.tex（最常被漏！）**：Step 5.5 已把每个 manifest 的 `tikz_<name>` 编译成**独立同名** `figures/<name>.pdf`。**每一个 `tikz_<name>.pdf` 都要有独立 `\includegraphics` 块**，否则写作步骤读不到、论文缺图。

- 为 `$TIKZ_NAMES`（Step 5.5 提取的清单）里的**每个** `tikz_<name>` 各写一个 figure 块，`\includegraphics` 指向 `figures/<name>.pdf`，caption 与规划的该 TikZ 条目一一对应。
- ⛔ caption 与论文语言一致。
- （历史兼容：若工作区仍有旧的合集 `tikz_diagrams.pdf` 多页产物，用 `pdfseparate` 拆成 `tikz_diagrams_%d.pdf` 后逐页各写一块——但新流程一律走上面的独立命名，不再产合集。）

```latex
% === TikZ 几何/算法/架构图（每个 tikz_<name> 一块，文件名=manifest 规划名）===
\begin{figure}[H]
\centering
\includegraphics[width=0.85\textwidth,height=0.85\textheight,keepaspectratio]{figures/tikz_risk_function.pdf}
\caption{分段风险函数示意}\label{fig:tikz_risk_function}
\end{figure}
```

**追加后自检**：
```bash
echo "=== latex_includes.tex 追加验证 ==="
for pdf in figures/fig_*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    grep -q "$bn" figures/latex_includes.tex 2>/dev/null && echo "✅ $bn 有 include" || echo "❌ $bn MISSING — 需追加"
done
# ⛔ TikZ PDF（含多页拆分）也逐个核对 —— 最常被漏
for tpdf in figures/tikz_diagrams.pdf figures/tikz_diagrams_*.pdf figures/tikz_*.pdf; do
    [ -f "$tpdf" ] || continue
    tbn=$(basename "$tpdf")
    grep -q "$tbn" figures/latex_includes.tex 2>/dev/null && echo "✅ TikZ $tbn 有 include" || echo "❌ TikZ $tbn MISSING — 需追加"
done
DUPS=$(grep -oh '\\label{[^}]*}' figures/latex_includes.tex 2>/dev/null | sort | uniq -d)
[ -z "$DUPS" ] && echo "✅ 无重复 label" || echo "❌ 重复 label: $DUPS"
```
有 ❌ 立即修复（追加缺失 include / 改重复 label）。TikZ 的 ❌ 尤其不能放过。

### Step 7: 最终质量门（⛔ MUST PASS，不允许带 ❌ 结束）

```bash
echo "=========================================="
echo "  HTML FIGURE QUALITY GATE"
echo "=========================================="
# ⛔ 本 skill bash 块间不共享变量：门禁要用的工具路径就地重取（取不到时如实说没检，不能空跑当通过）
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
HTMLCHECK=""; for f in _utils/html_pdf_check.py _templates/html_pdf_check.py skills/paper-figure-html/tools/html_pdf_check.py; do [ -f "$f" ] && { HTMLCHECK="$f"; break; }; done
CAPTURE=""; for f in _utils/screenshot_capture.py tools/screenshot_capture.py; do [ -f "$f" ] && { CAPTURE="$f"; break; }; done
TIKZ_CHECK=""; for f in _utils/tikz_check.sh skills/shared-scripts/tikz_check.sh; do [ -f "$f" ] && { TIKZ_CHECK="$f"; break; }; done
XELATEX=$(command -v xelatex 2>/dev/null)
PLAN_DOC=""; for f in PROBLEM_ANALYSIS.md PROPOSAL.md PAPER_PLAN.md; do [ -f "$f" ] && { PLAN_DOC="$f"; break; }; done
NEED_TIKZ=0
grep -qE 'tikz_[a-zA-Z0-9_]+' "$PLAN_DOC" 2>/dev/null && NEED_TIKZ=1
grep -qiE 'tikz|几何示意|几何图|受力分解|坐标.*示意|光路' "$PLAN_DOC" 2>/dev/null && NEED_TIKZ=1
GATE_FAIL=0
HTML_COUNT=$(ls figures/fig_*.html 2>/dev/null | wc -l)
PDF_OK=0
[ -z "$HTMLCHECK" ] && echo "⚠ 找不到 html_pdf_check.py：本次 PDF 结构检查没有执行（不算通过）"
[ -z "$CAPTURE" ] && echo "⚠ 找不到 screenshot_capture.py：本次几何/规范自检没有执行（不算通过）"
for hf in figures/fig_*.html; do
    [ -f "$hf" ] || continue
    bn=$(basename "$hf" .html)
    if [ -f "figures/${bn}.pdf" ]; then
        # 每张 PDF 过一遍 html_pdf_check（FAIL 计入门禁）
        if [ -n "$HTMLCHECK" ]; then
            $PYTHON "$HTMLCHECK" "figures/${bn}.pdf" >/tmp/_hc.txt 2>&1
            [ $? -eq 1 ] && { echo "❌ ${bn}.pdf html_pdf_check FAIL"; cat /tmp/_hc.txt | grep FAIL; GATE_FAIL=$((GATE_FAIL+1)); } || PDF_OK=$((PDF_OK+1))
        fi
        # 元素级几何自检（溢出/越界/重叠；--render-math 无公式时无害）。退出码1=有问题计入门禁，2=无法检查跳过
        if [ -n "$CAPTURE" ]; then
            $PYTHON "$CAPTURE" --geom-check "figures/${bn}.html" --render-math >/tmp/_gc.txt 2>&1
            GC=$?
            [ "$GC" -eq 1 ] && { echo "❌ ${bn} 几何自检有问题（溢出/越界/重叠）"; grep -E '溢出|越出|重叠|共 ' /tmp/_gc.txt; GATE_FAIL=$((GATE_FAIL+1)); }
            # ⛔ 科研规范自检（缩进论文后字糊/占页）——与几何自检互不覆盖，必须单独结算。
            #    实测：6 张几何全 PASS 的真实图，5 张栽在这一项。漏了它等于放行"糊成一坨"。
            $PYTHON "$CAPTURE" --norm-check "figures/${bn}.html" --render-math >/tmp/_nc.txt 2>&1
            NC=$?
            [ "$NC" -eq 1 ] && { echo "❌ ${bn} 规范自检不达标（字号/占页）"; grep -E '^插入|^❌' /tmp/_nc.txt; GATE_FAIL=$((GATE_FAIL+1)); }
        fi
    else
        echo "❌ ${bn}.html 无对应 PDF"; GATE_FAIL=$((GATE_FAIL+1))
    fi
done
rm -f /tmp/_hc.txt /tmp/_gc.txt /tmp/_nc.txt
[ "$HTML_COUNT" -gt 0 ] && echo "✅ HTML=$HTML_COUNT, PDF 过检=$PDF_OK" || echo "⚠ 无 HTML 图（若规划要求则为 FAIL）"

# TikZ 公式图（仅当规划要求；NEED_TIKZ=1）——⛔ 逐个核对 manifest 每个 tikz_<name> 都有同名 PDF
if [ "${NEED_TIKZ:-0}" = "1" ]; then
    # ⛔ 就地重解析 PLAN_DOC（块间变量不共享，此块 Step 1 的 PLAN_DOC 为空，必须重定位）
    _PLAN_DOC=""
    for f in PROBLEM_ANALYSIS.md PROPOSAL.md PAPER_PLAN.md TOPIC_PLAN.md; do [ -f "$f" ] && { _PLAN_DOC="$f"; break; }; done
    # 重新提取 manifest 的 TIKZ 硬合同清单（与 Step 5.5 同口径）
    _TIKZ_NAMES=$(awk '/BEGIN FIGURE_MANIFEST/,/END FIGURE_MANIFEST/' "$_PLAN_DOC" 2>/dev/null | grep -oE 'tikz_[a-zA-Z0-9_]+' | sort -u)
    [ -z "$_TIKZ_NAMES" ] && _TIKZ_NAMES=$(grep -oE 'tikz_[a-zA-Z0-9_]+' "$_PLAN_DOC" 2>/dev/null | sort -u)
    if [ -z "$XELATEX" ]; then
        echo "⚠ 规划需 TikZ 图但本机无 xelatex — 已在 latex_includes 留 TODO，不计 FAIL（环境限制）"
    elif [ -z "$_TIKZ_NAMES" ]; then
        echo "  (NEED_TIKZ=1 但 manifest 未列出具体 tikz_ 名，跳过逐项核对)"
    else
        # ⛔ 逐个硬核对：manifest 列了 tikz_<name> 就必须有 figures/<name>.pdf，缺一个 FAIL 一个
        _tikz_miss=0
        for tname in $_TIKZ_NAMES; do
            if grep -q "\"$tname\"" figures/FIGURE_SKIPPED.json 2>/dev/null && grep -q "$tname" UPSTREAM_ISSUES.md 2>/dev/null; then
                echo "ℹ ${tname} 已登记不画"; continue
            fi
            if [ -f "figures/${tname}.pdf" ]; then
                echo "✅ TikZ 产物: ${tname}.pdf"
                # 有源码则结构自检 CRITICAL 计入门禁
                if [ -n "$TIKZ_CHECK" ] && [ -f "figures/${tname}.tex" ]; then
                    bash "$TIKZ_CHECK" "figures/${tname}.tex" >/dev/null 2>&1
                    [ $? -gt 0 ] && { echo "❌ ${tname} tikz_check CRITICAL"; GATE_FAIL=$((GATE_FAIL+1)); }
                fi
            else
                echo "❌ 硬合同缺口: manifest 规划了 $tname 但无 figures/${tname}.pdf（不许用数据图替代/跳过，必须用 TikZ 产出）"
                _tikz_miss=$((_tikz_miss+1))
            fi
        done
        [ "$_tikz_miss" -gt 0 ] && GATE_FAIL=$((GATE_FAIL+_tikz_miss))
    fi
fi

# ⛔ 视觉审查结算：读 Step 5 / 5.6 记下的账本（.mh/vision_ledger.json，与步骤卡同一口径，按图片内容对账）。
#   ISSUE = 有问题还没修好 → 挡；MISSING = 这一版图没有审查记录（改了图没重审、或根本没跑 Step 5/5.6）→ 挡，
#   回去跑对应的视觉自检块即可（没改过的图沿用结论、不重复付费）；
#   UNREVIEWED = 视觉审查未完成（服务不可用/未配置/看不懂的回复/次数用完）→ 只提示，不挡，也不要为此改图。
VISION_INCOMPLETE=0
_FM=0; grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && _FM=1
grep -q 'MH_SKIP_DIAGRAM_VISION=1' CLAUDE.md 2>/dev/null && _FM=1
VL=""; for _cand in "_utils/vision_ledger.py" "${MH_TOOLS_DIR}/vision_ledger.py" "tools/vision_ledger.py"; do [ -f "$_cand" ] && { VL="$_cand"; break; }; done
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
HTML_FIGS=()   # 与 Step 5 同口径
for pdf in figures/fig_*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf" .pdf)
    [ -f "_mcm_ai/adopted/$bn" ] && continue   # 美赛 AI 图：Step 0.5 已按图规格核对文字与关系，没有 HTML 源，不在这里看图
    case "$bn" in fig_arch*|fig_flow_*|fig_roadmap*|fig_pipeline*|fig_framework*) HTML_FIGS+=("$pdf"); continue ;; esac
    [ -f "figures/${bn}.html" ] && HTML_FIGS+=("$pdf")
done
TIKZ_PDFS=()   # 与 Step 5.6 同口径
for pdf in figures/*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf" .pdf)
    case "$bn" in fig_arch*|fig_flow_*|fig_roadmap*|fig_pipeline*|fig_framework*) continue ;; esac
    [ "$bn" = "tikz_diagrams" ] && [ -f figures/tikz_diagrams_1.pdf ] && continue
    if [ "${bn#tikz_}" != "$bn" ] || { [ -f "figures/${bn}.tex" ] && grep -q 'begin{tikzpicture}' "figures/${bn}.tex" 2>/dev/null; }; then
        TIKZ_PDFS+=("$pdf")
    fi
done
if [ "$_FM" = "1" ]; then
    echo "ℹ HTML/TikZ 视觉自检已按设置关闭"
elif [ -z "$VL" ]; then
    echo "⚠ 找不到 vision_ledger.py：视觉审查记为未完成（不挡）"; VISION_INCOMPLETE=1
else
    [ "${#HTML_FIGS[@]}" -gt 0 ] && _vision_status drawio "${HTML_FIGS[@]}"
    [ "${#TIKZ_PDFS[@]}" -gt 0 ] && _vision_status tikz "${TIKZ_PDFS[@]}"
fi

# latex_includes.tex 含本 skill 图的 include（HTML + TikZ）
if [ -s figures/latex_includes.tex ]; then
    N=$(grep -c 'fig_roadmap\|fig_flow\|fig_arch\|fig_pipeline\|fig_framework\|tikz_' figures/latex_includes.tex 2>/dev/null || echo 0)
    [ "$N" -gt 0 ] && echo "✅ latex_includes.tex 含 $N 条本 skill 图" || { echo "❌ latex_includes.tex 无本 skill 图 include"; GATE_FAIL=$((GATE_FAIL+1)); }
    # 有 TikZ PDF 时逐个核对 include（防漏）
    for tpdf in figures/tikz_diagrams.pdf figures/tikz_diagrams_*.pdf figures/tikz_*.pdf; do
        [ -f "$tpdf" ] || continue
        grep -q "$(basename $tpdf)" figures/latex_includes.tex 2>/dev/null || { echo "❌ TikZ $(basename $tpdf) 无 include"; GATE_FAIL=$((GATE_FAIL+1)); }
    done
else
    echo "❌ latex_includes.tex 缺失"; GATE_FAIL=$((GATE_FAIL+1))
fi

# 无损坏小 PDF（HTML + TikZ）
for pdf in figures/fig_*.pdf figures/tikz_*.pdf; do
    [ -f "$pdf" ] || continue
    sz=$(wc -c < "$pdf")
    [ "$sz" -lt 3000 ] && { echo "❌ $(basename $pdf) 仅 $sz 字节，疑损坏"; GATE_FAIL=$((GATE_FAIL+1)); }
done

# ⛔ 美赛：Step 0.5 的逐图登记是本步必交产出（总览图、清单里的每张流程/原理图、标 [AI] 的背景图：采用，或按原因代码退回）
if cat CLAUDE.md 2>/dev/null | tr -d '\r' | grep -qxF -- '- template: comp_mcm' && grep -q '流程图/架构图引擎 = HTML' CLAUDE.md 2>/dev/null; then
    if [ -f _mcm_ai/status.py ]; then
        $PYTHON _mcm_ai/status.py --verify || { echo "❌ 美赛 AI 出图登记不全：回到 Step 0.5，把缺登记的图先用 GPT Image 画（退回只能写原因代码）"; GATE_FAIL=$((GATE_FAIL+1)); }
    else
        echo "❌ 美赛：没跑 Step 0.5（没有 _mcm_ai/status.py）——先按 _utils/mcm_ai_figures.md 用 GPT Image 画总览图和流程/原理图"; GATE_FAIL=$((GATE_FAIL+1))
    fi
fi

echo ""
if [ "$GATE_FAIL" -ne 0 ]; then
  echo "❌ $GATE_FAIL FAILURES — 逐个修复后重跑本门禁"
elif [ "$VISION_INCOMPLETE" = "1" ]; then
  echo "⚠ DETERMINISTIC CHECKS PASSED · VISION NOT COMPLETED（不得记录为 ALL PASSED）"
else
  echo "✅ ALL PASSED"
fi
```

⛔ **报告口径也由这段最终门禁决定**：门禁输出 `VISION NOT COMPLETED` 时，
`FIGURE_REPORT.md`（若生成）必须写“确定性检查通过，视觉审查未完成”，不得写“视觉全通过”、
“三项检查全通过”或 `ALL PASSED`。模型的自然语言总结不能覆盖门禁输出；步骤卡上的“视觉审查未完成 k/n 张”
由后台直接读账本显示，与这里同一口径。

**⛔ 若 GATE_FAIL > 0**：逐个修复每个 ❌（重生成 HTML→重出 PDF→重检，或重编 TikZ，或追加 latex_includes），重跑门禁，直到 GATE_FAIL=0。若某张 HTML 图 html_pdf_check 反复多页，最后手段是拆图或大幅精简内容；若某张 TikZ 3 轮编不出，大幅精简后仍不行才留 TODO（环境限制不计 FAIL）。

**⛔ 全通过后输出最终 CHECKLIST 确认：**
```
HTML PLAN CHECKLIST (FINAL):
[✅] 1. fig_roadmap  — figures/fig_roadmap.pdf (XX KB) — html_pdf_check PASS
[✅] 2. fig_flow_q1  — figures/fig_flow_q1.pdf (XX KB) — html_pdf_check PASS
[✅] 3. tikz_model   — figures/tikz_diagrams.pdf (XX KB) — 编译+自检 PASS（仅 NEED_TIKZ=1）
[✅] latex_includes.tex — 含 N 条本 skill 图 include
ALL COMPLETE — paper-figure-html step finished successfully
```

## FIGURE_MANIFEST（后端按此对账图数量）

规划步骤（paper-plan 等）在规划文档里维护 `<!-- BEGIN FIGURE_MANIFEST -->` 区块，本 skill 据此对账。章节标题格式与 drawio 版保持一致，只把 "DrawIO" 字样改成 "HTML"。后端按**粗体章节标题里的关键词**归类（`html` 或 `drawio` 都归到本 skill/-drawio 这一类，两者互换），不看文件名前缀，所以 `fig_data_pipeline` 这类"关键词在中间"的名字也不会漏。

⛔ **几何图（TikZ）的 manifest 归属**：HTML 引擎下 TikZ 也由**本 skill** 产出，所以 TikZ 图名要放进**含 "HTML" 字样的章节**（或单独写一个标题里带 "HTML/TikZ" 的章节），这样后端才把它归到本 skill 的对账通道（后端第一优先匹配标题里的 `html`/`drawio` 关键词）。⛔ **不要**沿用 drawio 版把 TikZ 单列成 `**TikZ 图（paper-figure 产出）：**`——那个标题会被后端归到 `paper-figure`（数据图）通道，导致本 skill 产出的 tikz 图对不上账。

示例 manifest 区块（供规划步骤参考）：
```
<!-- BEGIN FIGURE_MANIFEST -->
**数据图（matplotlib gen_fig_*.py，paper-figure 产出 .png/.pdf）：**
- fig_data_dist
- fig_result_compare

**HTML 流程/架构图 + TikZ 公式图（paper-figure-html 产出 .html/.pdf + tikz_*.pdf）：**
- fig_roadmap
- fig_flow_q1
- fig_pipeline
- tikz_model
<!-- END FIGURE_MANIFEST -->
```

## Key Rules（速查）

- HTML 用 flex/grid 自动布局，**不写绝对坐标** → 免疫重叠/错位/连线穿越（相对 drawio 的核心优势）。
- 单文件自包含：CSS 变量内联在 `<style>`，**不引 CDN/网络资源**（离线环境）；字体用高端系统栈（西文优先）`"Segoe UI","Helvetica Neue",Helvetica,Arial,"Microsoft YaHei","Noto Sans SC",sans-serif` + `font-variant-numeric:tabular-nums`（见 0 节硬约束 4）。
- ⛔ 画布透明：`html`/`body`/`.fig` 背景一律 `transparent`，**整图不铺底色块**（融入论文页面），只有节点自身可浅填充。
- 出图：`$PYTHON "$CAPTURE" --file figures/fig_x.html --out figures/fig_x.pdf --format pdf` → 单页矢量无白边。
- ⛔ 用 `python` 不用 `python3`（本机 python3 触发 Store 存根，exit 49）。
- ⛔ **图内不写标题**，标题交给 LaTeX `\caption{}`。
- ⛔ 图内文字语言与论文一致。
- ⛔ 配色严格服从用户选择：A 固定暖棕、B 固定靛蓝、C 只许纯黑白；每张根 `.fig` 标记 `data-mh-palette`，不得按种子、题型或单图换色。
- ⛔ 逐张画 → 转 PDF → html_pdf_check（FAIL 必修）→ **几何自检 `--geom-check`（必修，最多3轮）**→ **规范自检 `--norm-check`（必修）**→ vision 自检（有问题必修；没审成不阻塞）→ 过了再画下一张。
- ⛔ **元素级几何自检**：`$CAPTURE --geom-check figures/fig_x.html`（含公式加 `--render-math`）精确抓「文字溢出被裁 / 越出画布 / 文字块重叠 / 声明式对齐偏差」。退出码 1 必修——读 HTML 改 CSS（多为误用 absolute→改回 flex/grid）后重出重检。任何模式都跑（比 vision 快且必修）。
- ⛔ **技术路线图 ≠ 流程图/项目清单**：路线图呈现研究对象、共享数学内核、各问继承/扩展/分支/汇合和综合输出；流程图呈现一次算法或操作的控制流。路线图先完整读 `references/roadmap_quality.md`，禁止固定“方法/工具”栏与多层矩阵；流程图只在真实判断时画分支、真实迭代时画回边。
- ⛔ **底纹只许铺在无文字的窄条上**（0.4 节）。文字层次用细实线/虚线、字号差和留白；路线图禁止 2px 以上粗边、双线、黑底白字同时充当层级工具。
- ⛔ **科研规范自检**：`$CAPTURE --norm-check figures/fig_x.html`（同样加 `--render-math`）检查字号、占页、文字对比度、视觉重量、无斜体、可读性与内容；对技术路线图还会硬查语义节点、文字预算、焦点数、黑底节点、深色面积和粗边比例。退出码 1 必修。字号不过先删模块/提字号，路线图认知密度不过必须提炼或拆图，不能靠缩字放行。
- ⛔ **文字弱化不许用 `opacity`**（0.2 节）：黑字 `opacity:.78` 合成明度 56，字面量骗过源码扫描但**肉眼是深灰**。改用**字号差 2px + 字距 `.04em` + 引导符**；`opacity` 只留给线、边框、底纹。
- ⛔ 每张 PDF（含 TikZ）都要在 latex_includes.tex 有一个 `\includegraphics` 块。
- html_pdf_check 退出码：0=通过 / 1=FAIL 必修 / 2=无法检查跳过。多页 PDF 是最常见 FAIL（LaTeX 只显示第一页）。
- ✅ **公式直接写 HTML + `--render-math`**：流程/算法/架构图里的公式用 `\(...\)`/`\[...\]` 写进节点，出图命令加 `--render-math`（Step 3），KaTeX 渲染成矢量公式。**只有精密几何示意图**（按坐标画点线角度）才走 TikZ（Step 5.5，`NEED_TIKZ=1`，用 `xelatex` 编译，产物 `tikz_*.pdf`；编不出就精简重试，实在不行留 TODO 不阻塞其余产物）。
- ⛔ TikZ 图的 manifest 章节标题要带 "HTML" 字样（归本 skill 对账通道），别用 drawio 版的独立 "TikZ 图" 标题。
- ⛔ TikZ 视觉自检（Step 5.6）排除 HTML 流程图前缀（fig_arch/fig_flow_/fig_roadmap/fig_pipeline/fig_framework），只检同名 .tex 含 tikzpicture 的图。

---

## AI 自主生成 HTML 流程图设计规范

> Step 2 逐张设计时的唯一准绳。目标：**每张图的结构忠实于它自己的逻辑，配色严格锁定用户选择**，从而同篇统一、异篇结构各异、单张之间因逻辑不同而不雷同，同时始终高级、克制、符合科研/竞赛审美。

### 0 硬约束（⛔ 违反即出图失败，无例外）

1. **一路 `fit-content` 收缩到内容**：`html, body` 与最外层根容器都必须
   ```css
   html, body { margin:0; padding:0; width:fit-content; height:fit-content; background:transparent; }
   .fig { width:fit-content; height:fit-content; background:transparent; }
   ```
   根容器**不允许**出现固定像素宽（如 `width:640px`）或 `100%/100vw`——否则 Electron 会量到视口宽 1280px，PDF 右侧留大白边。留白靠内部 `padding`/`gap`，不靠外层撑宽。
2. **⛔ 整图不设背景色块**：`html`/`body`/`.fig` 背景一律 `transparent`，**不给整张画布铺任何底色**（哪怕近白 `#fff`/`#fafafa` 也不行）。图要能无缝融入论文页面，插进白底/浅灰底文档都不露出"这是一块带底色的图"的边界。⛔ **含文字的节点一律纯白底**（`#fff`），层次靠边框线型与线宽（见 0.4 节）；⛔ **不许铺底纹、更不许铺灰**。底纹只能用在**无文字**的窄条/色条上。画布本身透明。
3. **flex/grid 自动布局，禁 `position:absolute` 定坐标**：节点、连线、分区一律用 flex/grid 排布。自动布局是"永不重叠/错位/连线穿越"的根本。
4. **单文件自包含，禁外链**：CSS 内联在 `<style>`；不引 CDN、不引网络字体、不引外部图片。⛔ **字体走系统栈（离线安全，全是 Win/Mac 自带字体），且按 `STYLE_FAMILY` 选字体族**（见文末《G 风格族》）：
   ```css
   /* STYLE_FAMILY=1（B 现代精致风）：无衬线现代体 —— 西文优先，中文 fallback 雅黑/思源 */
   .fig,.fig *{
     font-family:"Segoe UI","Helvetica Neue",Helvetica,Arial,"Microsoft YaHei","Noto Sans SC",sans-serif;
     font-variant-numeric:tabular-nums;   /* 等宽数字：参数/指标竖直对齐 */
     -webkit-font-smoothing:antialiased;
   }
   /* STYLE_FAMILY=0（A 朴素竞赛风）或 2（C 纯黑白线稿）：衬线印刷体 —— 贴近论文正文/黑白框图观感 */
   .fig,.fig *{
     font-family:"Times New Roman","SimSun","Songti SC","Microsoft YaHei",serif;
     -webkit-font-smoothing:antialiased;
   }
   ```
   ⛔ **只保留 `STYLE_FAMILY` 对应的那一套 `.fig,.fig *` 字体规则，删掉其它**（别多条都写进同一文件，后写的会覆盖）：`FAMILY=1` 用无衬线；`FAMILY=0` 和 `FAMILY=2` 都用衬线。西文字体族排在中文前 → 英文/数字用西文字形（更精致），中文自动 fallback。**别把中文字体排第一**（否则英文也用中文字体的西文字形，显廉价）。
5. **图内不写标题**：标题交给 LaTeX `\caption{}`，图里只有流程/结构本身。
6. **单页**；⛔ **尺寸另受 0.1 节两条硬约束**：`设计宽 ÷ 最小字号 ≤ 49` 且 `高/宽 ≤ 1.05`。（旧的"宽高比 ≤8:1"太松、形同虚设：实测 968×246 = 3.9:1 完全没超，但字缩到 4.5pt 已经糊了。**以 0.1 节为准**。）内容多时**先删模块**，别靠增高硬塞——增高会撞穿占页上限。
7. **公式写 `\(...\)`/`\[...\]`**：节点里的数学公式用 KaTeX 定界符包裹，出图加 `--render-math` 渲染；只有精密几何示意图（按坐标画点线角度）才走 TikZ（Step 5.5）。
8. **禁 emoji、禁装饰性图标字体**。
8.1 ⛔ **禁斜体**：图内任何位置不得出现 `font-style:italic`/`oblique`，也不得用 `<i>`/`<em>` 产生斜体。**理由**：中文没有真斜体字形，浏览器只能做「伪斜」——把正体强行倾斜，笔画粗细和字面都变形，学术排版从不这么用；而且它是**一眼可辨的系统特征**。想表达"次要/补充"改用**字距收放**（`letter-spacing`）、**字号差**或**引导符**（`—`／括号）。⛔ **不许用 `opacity`**——它合成后落禁灰区间，见 0.2 节。⛔ 建议在样式表里加一条兜底：
   ```css
   .fig, .fig * { font-style:normal !important; }   /* 防任何一处漏写引入斜体 */
   ```
   （`<i>` 标签本身可用作纯语义容器，但必须显式 `font-style:normal`，如把编号并进名称行时用 `<i>` 装小字。）
9. **⛔ 节点文字禁出现 LaTeX 排版命令**：这是 HTML 不是 LaTeX。节点/副标题/标签里**严禁**写 `\scriptsize`、`\small`、`\footnotesize`、`\bfseries`、`\textbf`、`\centering`、`\node`、`\hline` 等任何 LaTeX 排版/绘图命令——它们不会被渲染，会原样显示成 "scriptsize" 之类的乱字（这是真实翻车过的 bug）。字号一律用 CSS `font-size`、字重用 `font-weight`、对齐用 `text-align`。**唯一例外**：`\(...\)`/`\[...\]` 里的数学内容（第 7 条），那是 KaTeX 公式，不是排版命令。若参考了 `shared-scripts` 下的 TikZ 示范（`.tex`），只借鉴其"画什么内容"，⛔ 绝不照抄任何以反斜杠开头的记号进 HTML。

10. **⛔ 节点文字禁出现「只有作者看得懂」的内容**：不得出现**元内容**（「修正项 F1」「硬约束清单 HC-01」「符号表」「METHOD_CLAIMS」——那是中间产物的自述）、**截断**（末尾 `…`）、**公式留空**（剥 `$...$` 没补符号）、**路径/变量名**（`comp-paper-zh`、`md_to_docx.py`）、**Markdown 残留**（反引号/星号/列表符）、**工程语汇**（口径/闭环/链路/落地/抓手）。⛔ 从工作区 `.md` 抽文字**先读懂再用自己的话写**，别复制粘贴。判据与改法见 **0.3 节**，由 `--norm-check` 硬拦。

### 0.1 物理可读性（⛔ 硬约束，三族同守；`--norm-check` 会硬拦）

**这是"图糊成一坨、没重点"的第一性原因，比布局审美更底层。** 上面 0 节和后面 B~G 节管的都是**图内部**的相对关系（层次、配色、对齐）；本节管**图缩进论文之后**的绝对尺寸——`--geom-check` 量不到这一维（它只看图内部），所以必须单独设闸。

**实测依据**（真实工作区 6 张已生成图，最小字号全是 11px）：**5 张不达标**。最糟一张设计宽 968px，插进 Word 缩到 0.48 倍，`11px` 的字只剩 **4.5pt**——低于印刷可读下限，眼睛分辨不出字形，只看到一片灰块。这就是"一坨"的字面成因。

**两条硬约束（缺一不可，会互相打架）：**

**① 可读性**：`设计宽度(px) ÷ 最小字号(px) ≤ 49`

推导：`--norm-check` 按论文插图显示宽 5.5in 估算（= `md_to_docx.py` 的 `_DEFAULT_IMAGE_MAX_W_IN`，也是 `screenshot_capture.py --page-width-in` 的默认值；LaTeX 版心 6.30in × 0.85 ≈ 5.36in，两条路径几乎一致，所以这条通用）。于是 `字磅值 = 396 × 最小字号px ÷ 设计宽px`，要 ≥ **8pt**（代码里的 `MIN_FONT_PT = 8.0`），即 `设计宽 ÷ 最小字号 ≤ 49.5`，报错信息按 49 取整。查表即可（按 49 倍取的安全值）：

| 最小字号 | 设计宽上限 | 适用 |
|---|---|---|
| 11px | **539px** | modern 族副标题（绝对下限，不许更小） |
| 12px | **588px** | 通用安全值 |
| 13px | **637px** | modern 族节点正文 |
| 14px | **686px** | mono / plain 族节点正文（禁副标题，字大词少） |

**② 占页**：`高/宽 ≤ 1.05`（即占正文区高 ≤ 60%）。超了会挤走正文、figure 浮动错位、前页留大片空白。

⛔⛔ **两条会互相打架，只治一条必翻车（实跑坐实）**：把 968px 宽图改成竖排，宽度问题解决了（字 14.8pt），但比例从 0.25 拉到 **1.45 → 占页 82%**，几乎占满一整页。**正解是压行数**（如把"M1 · 问题 1"这种编号标签并进名称行，三行制→两行制），改完 348×323、比例 0.93、字 13.7pt，两项同时过。**绝不是换朝向**——换竖排只会更高。

**③ 模块数与认知密度**：普通结构图建议 ≤22 个；**技术路线图硬上限 18 个语义节点**，并同时限制全图可见文字 ≤560、单节点 ≤64 个字符。紧凑总览通常 180–320 字，解释型总览通常 260–480 字；不能为了过密度检查删成只有问题标题的空提纲。字号合格只说明“能辨认”，信息充分才说明“能读懂”；超预算时拆成路线总览+真实求解架构图。

**⛔ 常见的三个撑宽元凶**（都真实翻车过）：
1. **阶段/模块横向铺开**：4 模块 × 158px + 3 箭头 × 92px = 968px。骨架变化必须留在**竖排范式内部**（见《骨架池》）。
2. **图内写说明段落**：`.note{max-width:900px}` 这种——它本身就在撑宽度，而且那段话属于 `\caption`，不该进图。⛔ **图内禁出现整段说明文字**。
3. **副标题字号压太小**：旧版本曾建议 `.sub` 用 `10-11px`，配宽图必糊。现在 `.sub` **不得低于 11px，且不低于正文 2px 以内**（见 D.1 ③）。

### 0.2 零灰墨色（⛔ 硬约束：禁用中间灰。这是"一眼看出同一套系统"的最大破绽）

**⛔⛔ 铁律：`.fig` 内禁止出现任何「中间灰」。** 判据（含近灰，别只看 `r==g==b`）：

> 某颜色的 `chroma = max(R,G,B) − min(R,G,B) ≤ 18` **且** 明度 `lum = (299R+587G+114B)/1000` 落在 `(12, 243)` 之间 → **判为中间灰，禁用**。

只允许：**纯黑**（lum ≤ 12）、**纯白**（lum ≥ 243）、以及 B 节 `H0` 派生的**有明确色度**的强调色（chroma > 18，且用量 ≤15%）。

**⛔ 实测依据（这条不是审美偏好，是被用户当场认出来的签名）**：12 张结构、形态、排版轴全都不同的图，仍被一眼指出"老是弄灰色，很明显"。审计发现**它们共用同一套灰**——`#141414 / #8f8f8f / #c4c4c4 / #fafafa / #9a9a9a / #2b2b2b`，**11 种灰、106 次出现、每张 5~8 种**。根因不是"喜欢灰"，而是**灰成了唯一的层次工具**：底色灰、边框灰、副标题灰、箭头灰，五档"层次手法"最后全落到"深灰 vs 浅灰"的明度差。

**⛔ 那么"弱"怎么表达？** 用下面这些**非颜色**手段（`INK` 轴六档，由种子选一档，全篇统一）：

| `INK` | 名称 | 「弱」靠什么 | 「强」靠什么 |
|---|---|---|---|
| 0 | **零灰纯线稿** | 线宽 `0.5px` | 线宽 `2.4px` |
| 1 | **虚线弱化** | `0.9px dashed`（虚线读作轻） | 硬投影 `box-shadow:3px 3px 0 #000` |
| 2 | **斜线底纹** | 45° 纯黑细斜线，⛔ **只铺在无文字的窄条/色条**上（0.4 节）；文字盒改用  | 粗实线 |
| 3 | **单侧强调线** | 普通节点统一细线 | 唯一焦点用 2px 顶线或左线，禁止黑底白字 |
| 4 | **双线弱化** | `3px double`（双细线视觉更轻） | 单粗线 `2.6px` |
| 5 | **点阵底纹** | 纯黑点阵，⛔ **只铺在无文字的窄条/色条**上（0.4 节）；文字盒改用  | 粗实线 |

```bash
INK=$(( (SEED / 113) % 6 ))   # ⛔ 全篇统一；六档都零中间灰
```

**⛔⛔ 底纹的写法与唯一合法位置：铺在【没有文字】的窄条/色块上。**

⛔ **这里推翻了旧版**。旧版写的是「底纹只加在**支撑节点**、主/焦点节点清掉」—— 但支撑节点**也是有文字的**，照做的结果就是 45° 斜线垫在 11px 中文后面、笔画被网格切碎，再加白描边补救 → 一圈光晕。**这是"图丑"的第一位真因**，详见 0.4 节。`--norm-check` 的「可读性」项现在会硬拦。

```css
/* ✅ 合法：底纹铺在无文字的窄条（泳道带、分区色条、图例小方块）
   ⛔ 斜纹用 background-size 平铺，不用 repeating-linear-gradient：后者转 PDF 会断成一段段，
      高的泳道条只剩每段一小截（10-12 实测；--norm-check 会拦） */
.rail{ width:7px;
  background-image:linear-gradient(45deg,transparent 45%,#000 45%,#000 55%,transparent 55%); background-size:5px 5px; }
.swatch{ width:14px;height:10px;
  background-image:radial-gradient(#000 0.5px,transparent 0.5px); background-size:4px 4px; }

/* ❌ 违规：任何【含文字】的盒子都不许有 background-image */
.n     { background-image:repeating-linear-gradient(45deg,#000 0 .6px,transparent .6px 5px) }  /* ❌ */
.n.sup { background-image:radial-gradient(#000 .5px,transparent .5px) }                        /* ❌ */
.n>*   { -webkit-text-stroke:2.6px #fff }   /* ❌ 上面两行的补救手段，一并禁 */
```

**⛔ 那么"填充感"怎么办**：不要填充感。文字盒一律纯白底，三级重量改用**边框**（`0.9px dashed` / `1.3px solid` / `2.2px solid` / `2.4px double`）+ **字号差 2px** + **`letter-spacing:.04em`** + **`padding` 递增**。实测这四样叠加足够拉开层次，且印刷更干净。

**⛔⛔ 副标题/次要文字的"弱"：只用「字号差 + 字距 + 引导符」，⛔ 不许调灰、⛔ 也不许用 `opacity`。**

⛔ **这条推翻了旧建议**（旧版推荐 `opacity:.78`）。理由：黑字 `opacity:.78` 在白底上**合成明度 56**——落在禁灰区间、**肉眼就是深灰**，只是字面量写着 `#000` 骗过了源码扫描。`--norm-check` 的「零灰（合成）」项现在会硬拦它。分界线约在 `.82`，更淡即被拦。

```css
/* ✅ 三个手段叠加，全程纯黑 */
.n  .ttl { color:var(--tx); font-size:13px; }
.n  .sub { color:var(--tx-sub); font-size:11px;      /* ① 字号差 2px（0.1 节的上限） */
           letter-spacing:.04em; }                    /* ② 字距松开 = 视觉更轻 */
/* ③ 引导符：<span class="sub">— 参数标定</span>，破折号/括号本身就在说"这是附注" */

/* ❌ .n .sub{ color:#8b8b85 }        近灰：chroma=6、lum=138 → 违反本节 */
/* ❌ .n .sub{ color:#000;opacity:.78 } 合成 lum=56 → 违反本节（旧版曾推荐，已作废） */
```

⛔ **字重（`font-weight`）慎用**：加粗是"一眼看出同一套系统"的特征之一，只在**单张图内最多一处**焦点上用，别当常规层次手段。

⛔ **需要"极轻"的大字装饰**（如背景层大编号）：用**空心字**，⛔ 不用 `opacity` 也不用浅灰。
```css
.bignum{ font-size:34px; color:transparent;
         -webkit-text-stroke:0.8px #000; }   /* ✅ 纯黑描边、内部不填充 */
/* ❌ .bignum{ color:#000; opacity:.18 } —— 合成 lum=209，落禁灰区间 */
```

**⛔⛔ 颜色必须走 CSS 变量，源码里不写死任何十六进制**：

```css
:root{ --bg-sup:#fff; --bd-sup:0.9px dashed #000; --tx-sup:#000;
       --bg-key:#fff; --bd-key:1.6px solid #000; --tx-key:#000;
       --bg-foc:#fff; --bd-foc:1.6px solid #000; --tx-foc:#000;
       --rule:#000;   --tx-tag:#000; --tx-mk:#000; --tx-sub:#000; }
```
理由（真踩过）：若把墨色规则**追加在样式表后面靠层叠覆盖**，被覆盖的旧灰声明**仍留在源码里**，自查时会误判"灰还在"甚至"灰变多了"（实测 106→114）。变量制让**全文件只有 `:root` 一处定义颜色**，改一处即全改。⛔ `:root` 必须放样式表**最前面**（变量先定义后引用）。

**⛔ 用户手选了彩色方案时**：仍守本节 —— **纯黑白骨架 + 单一强调色**，强调色只染**焦点边框与连线**（`hsl(H0,72%,38%)` 一类，chroma 足够大），其余全纯黑白。⛔ **不许把"强调色"稀释成浅灰调**。

**⛔ 自查（每张必做，比对照清单更硬）**：把 HTML 里所有 `#rrggbb`/`#rgb` 取出来逐个按上面公式算 chroma 与 lum，**任何一个落进"中间灰"区间即为违规**（如 `#777`：chroma=0、lum=119 → 违规），改用本节手段替代。⛔ **三位写法 `#777`/`#fff` 也要展开成六位再算**（只匹配六位会漏，真漏过）。⛔ **还要算 `opacity` 的合成值**：白底上 `color:#000;opacity:a` 的合成明度 = `255×(1−a)`，`a<0.82` 即落禁灰区间。

### 0.3 文字选材（⛔ 硬约束：图里的每句话都要能被论文读者独立读懂）

**病根**：图上的文字是从工作区中间产物（`MODELING_REPORT.md` 等）里抽出来的，**抽的时候把"给自己看的话"一起搬进了正式插图**。⛔ 实测 12 张真实图：**截断 39 处、元内容 18 处、公式剥离留空 4 处**。论文读者看不到中间产物，这些文字对他们就是天书。

**六类禁止内容**（`--norm-check` 的「内容」项逐条硬拦，会印出「哪条文字 + 属哪类 + 为什么」）：

| 类 | 长什么样 | 为什么不行 | 改法 |
|---|---|---|---|
| **元内容** | 「修正项 F1」「硬约束清单 HC-01..HC-08」「符号表」「参数口径表」「METHOD_CLAIMS」 | 讲的是**报告自身的修订记录/编号台账**，不是模型方法。「F1」「HC-01」只在中间产物里有定义 | ⛔ **整条换掉**，写它背后的**模型方法本身**（如「功率平衡约束」而非「修正项 F1」） |
| **截断** | 「问题 3 模型：满足 的最…」「姿态 → 阻力面积的映射与其…」 | 正式论文里读不通，读者卡在半句话上 | ⛔ **别硬切加省略号**。换**短标题**（自己重写一个 ≤14 字的），或**语义改写**保住完整意思 |
| **公式留空** | 「两种受限机制与 的非单调性」「体积分数　时的导通概率」 | 剥 `$...$` 时把符号删了没补，句子缺主语 | **保留符号**：要么留 LaTeX 走 KaTeX 渲染，要么写成纯文本符号（`v_p` → 「速度 v_p」） |
| **路径/标识符** | 「comp-paper-zh」「md_to_docx.py」 | 目录名/变量名不是论文内容（实测真被当成「本文重点」画进图） | 换成**中文术语**。⛔ 全大写公认缩写（MILP／NSGA-II／GCRS）不在此列，可以用 |
| **Markdown 残留** | 「结果约束清单\`）」「\*\*关键步骤\*\*」「- 参数标定」 | 抄文字时把源码符号一起搬来了 | 清掉反引号／星号／列表符／井号，只留正文 |
| **工程语汇** | 「口径」「闭环」「链路」「落地」「抓手」「颗粒度」 | 工程口语，学术图不用；**这是"一看就是 AI 写的"的主要来源** | 查《写作规范·工程/质检语汇泄漏》替代表（口径→定义／取法、闭环→反馈校正、链路→传递路径） |

**完整拦截词表**（与 `tools/screenshot_capture.py` 的 `_META_WORDS`、`_JARGON_WORDS` 一致，图中任何文字包含其一即判失败）：
- 元内容：METHOD_CLAIMS、MODELING_REPORT、PARAMS_RAW、RESULTS.md、修正项、硬约束清单、结果约束清单、约束清单、符号表、参数口径表、输入口径、台账、对账、自检、兜底、回填、书写口径、版本记录、修订记录、变更记录
- 工程语汇：口径、闭环、链路、落地、打通、拉齐、颗粒度、抓手、赋能、上游、下游、复用、维度上

**⛔ 抽文字时的正确姿势**（预防比返工便宜）：

1. **先读懂再写**，别复制粘贴。看完 `MODELING_REPORT.md` 的某节，用**自己的话**写一个 ≤14 字的标题。
2. **判断标准是"给答辩评委看"**：这句话他没读过你的中间文件，能不能懂？不能就重写。
3. **长度不够就删内容，不是切文字**。一个节点装不下就说明它该拆成两个，或者这个细节根本不该进图（移到 caption 或正文）。
4. **符号跟着公式走**：决定不渲染 LaTeX 时，把符号改写成纯文本（`$\phi$` → `φ` 或「体积分数」），⛔ 别只把 `$...$` 删掉。

> ⛔ **这一项和 0.1/0.2 是并列的硬约束，不是"文字润色建议"**。图能看清、颜色也对，但文字读不通，图照样交不出去。
>
> 判据本身可自测：`$PYTHON "$CAPTURE" --self-test`（跑内置对抗用例，不起 Electron，几十毫秒）。⛔ 改动词表后必跑，防判据退化。

### 0.4 可读性：底纹与描边（⛔ 硬约束，这是"图丑"的第一位真因）

**⛔⛔ 底纹（斜线/点阵/任何 `background-image`）只许铺在【无文字】的窄条或色块上。文字所在的盒子一律纯白底。**

⛔ **实测翻车过程**（必须记住这条因果链）：0.2 节禁灰之后，"表示重点"看似只剩黑底纹一条路 → 把 45° 斜线垫在 11px 中文后面 → **笔画被网格切碎、糊成一团** → 为救可读性再加 `-webkit-text-stroke:2.6px #fff` 白描边 → **每个字一圈白光晕，一眼就是机器生成**。用户原话：「为啥会出现那么丑的图啊」。

```css
/* ❌ 绝对禁止：底纹垫在文字后面 */
.n.key{ background-image:repeating-linear-gradient(45deg,#000 0 .6px,transparent .6px 5px) }
.n.key>*{ paint-order:stroke; -webkit-text-stroke:2.6px #fff }   /* ❌ 这是上一行的补救，一并禁 */

/* ✅ 文字层次只用这四样（全部零灰、无底纹） */
.n.sup { border:0.9px dashed #000 }      /* 弱：虚线边 */
.n     { border:1.3px solid  #000 }      /* 常规：细实线 */
.n.key { border:2.2px solid  #000 }      /* 重：粗实线 */
.n.base{ border:2.4px double #000 }      /* 基座/全局支撑：双线 */
/* 再叠：字号差 2px + letter-spacing .04em + padding 递增（留白本身就是层次） */

/* ✅ 底纹的正当用法：铺在没有文字的窄条上（平铺写法，见上；repeating-* 渐变转 PDF 会断开） */
.rail{ width:7px; background-image:linear-gradient(45deg,transparent 45%,#000 45%,#000 55%,transparent 55%); background-size:5px 5px }
```

**唯一例外 —— 空心字**：`color:transparent` + `-webkit-text-stroke` 没有填充、不产生光晕，放行（用于背景层大编号）。`--norm-check` 的「可读性」项按此豁免。

`--norm-check` 会**渲染后**逐个文字元素读 `backgroundImage` 与 `webkitTextStrokeWidth`，命中即硬拦并印出是哪条文字。

### 0.5 流程图另有一套标准（⛔ 别拿路线图的多层格式套流程图）

路线图与流程图是**两种图，两套规范**，混用是常见错误：

| | 技术路线图 | 求解流程图 |
|---|---|---|
| 依据 | Phaal / EIRMA **多层格式** | **ISO 5807** + 可读性通则 |
| 本质 | 多个层沿推进轴对齐，层间连线表示"下层支撑上层" | 单一控制流，按执行顺序推进 |
| 形状 | 层带/泳道/矩阵，形状不承载语义 | **形状即语义**（见下表），不许乱用 |
| 判断 | 无 | 菱形，**每条出边必须标是/否** |
| 起止 | 无需显式 | **必须有明确起点与终点**（胶囊形） |

**⛔ ISO 5807 形状语义（流程图专用，不许自创）**：

| 形状 | 含义 | CSS 实现 |
|---|---|---|
| 胶囊（圆端矩形） | 起点 / 终点 | `border-radius:999px` |
| 矩形 | 处理步骤 | 直角矩形 |
| 菱形 | 判断 | `transform:rotate(45deg)` 的方块 + 反向旋转的内层文字；⛔ 或用「矩形 + 左右尖角伪元素」避开旋转（旋转会让中文字面歪，且与禁斜体的观感冲突） |
| 平行四边形 | 输入 / 输出数据 | `clip-path` |
| 波浪底矩形 | 文档 / 报表 | — |
| 圆圈 | 断点连接符（图内跳转） | `border-radius:50%` + 内写编号 |

**⛔ 流程图硬规则**（`--norm-check` 的几何/内容项能兜住一部分，其余靠自查）：
1. **主流向单一且一致**：整图统一「上→下」或「左→右」，⛔ 不许一半向下一半向右。
2. **箭头单向、方向即语义**：箭头**尖端指向后继**。⛔ 不许出现无箭头的裸线（读者无法判断方向）。
3. **判断出边必须标注**：菱形每条出边写「是 / 否」（英文图 `Y / N`）。⛔ 只画两条线不标注 = 读者猜。
4. **⛔ 不许出现交叉线**：交叉即布局失败，用 flex/grid 重排或改走断点连接符（圆圈 + 同编号）。
5. **迭代必须画回边**：有收敛判断就必须有一条**回到上游**的箭头。⛔ "循环"只在正文写、图上不画，是最常见的失真。
6. **框内只写短动作短语**（≤10 字，如「校验输入」「更新权重」），⛔ 不写整句；长说明移交 `\caption`。
7. **必须有起点与终点**，且每条分支都要走到终点，⛔ 不许有断头路。
8. **⛔ 不靠颜色传达含义**：本 SKILL 默认纯黑白，恰好满足无障碍要求；分支靠**文字标签**区分，不靠色。
9. **异常/拒绝路径要画**：只画理想通路是常见遗漏（如"不收敛则回退"这一支）。

**⛔ 菱形的中文陷阱**：`rotate(45deg)` 的菱形里若不给内层文字反向旋转，中文会歪成斜体观感，与 0 节 8.1 条禁斜体冲突。**优先用"矩形 + 左右尖角"** 代替真菱形 —— 语义一样、中文不歪、CSS 更稳。

---

**⛔⛔ 流程图的拓扑轴 `FCTOPO`（与路线图的 `TOPO` 平行，⛔ 两者不通用）**

⛔ **为什么必须单列一条**：路线图的 6 种拓扑（层带/泳道/矩阵…）**没有一种适合流程图** —— 流程图是单一控制流，讲的是执行顺序与分支回环，不是"层与层的支撑关系"。若不给流程图自己的骨架轴，AI 会把每张都画成"竖着排的一串框"。

```bash
FCTOPO=$(( (SEED / 131) % 4 ))   # 流程图骨架
FCDIR=$((  (SEED / 101) % 2 ))   # 主流向: 0上→下 1左→右
FCFB=$((   (SEED / 107) % 3 ))   # 回边落点: 0回上一步 1回起点 2回中途步
echo "🔀 流程图 FCTOPO=$FCTOPO FCDIR=$FCDIR FCFB=$FCFB"
```

| `FCTOPO` | 骨架 | 适用内容 | 实测尺寸 / 占页 |
|---|---|---|---|
| 0 | **竖排 + 右侧独立回边轨道** | 顺序算法带 1~2 处迭代收敛 | 548×573 · 59% |
| 1 | **蛇形折行 + 旁路 fork-join** | 步骤多（≥5）且有交叉验证支路 | 582×261 · 25% |
| 2 | **嵌套层分列**（每层一列，列内闭环） | **多层嵌套迭代**（内层积分/中层步长/外层寻优） | 591×366 · 35% |
| 3 | **竖排 + 中段双列真并行** | 主干顺序但中段有**双链并行**再汇合比对 | 568×591 · 59% |

**⛔ FCTOPO 的硬性依赖**：
1. `FCTOPO=1`（蛇形）**必需**：横排节点数 ≥5。⛔ 实测左→右横排 7 个节点需 950px，远超 616 上限，不折行必翻车。
2. `FCTOPO=2`（嵌套分列）**必需**：内容真有 ≥2 层嵌套迭代。**这个骨架的额外好处是"多条回边天然不交叉"** —— 每层回边只在本列内闭合，不必排轨道。
3. `FCTOPO=3`（双列并行）**必需**：真有两条并行链（如"解析播种 + 全局搜索"互为交叉验证）。⛔ 只有一条链时回落 0。
4. `FCTOPO=0` 是**唯一无前置条件**的骨架 → 所有回落都落到它。
5. ⛔ **回边条数由内容定，不由种子定**：算法无迭代就**不画回边**（实测一份报告明确"搜索半径保证零漏检"，该图回边数为 0，种子给的"回边回起点"作废）。

**⛔ 判断节点数同样由内容定 —— 且要先分清"判断"与"计算"**：
> 实测踩过：报告里 `Y = 𝟙[...]` 是**指示函数求值**（算一个布尔量），我为了凑"种子要求 1 个判断"把它画成菱形 + 两条出边 + 两个结论盒，属内容失真；连带还漏画了汇合线。
> ✅ **判据**：只有"**后续走哪条路取决于此结果**"才是判断（菱形）；算出一个值供下游使用的，一律是处理（矩形）。

### 0.6 CSS 实测坑清单（⛔ 每条都真翻车过，照抄避坑）

**① 多列 grid 必须显式 `grid-column`，不能靠自动流式排布**
每行只供「标签 + 内容」2 个元素，而网格有 3 列以上 → **第 3 格会被下一行的元素填进去**，全体错位并多生成行。实测：高度 338→578px、节点右越 33px，而 `--geom-check` 只报"越界"、不会告诉你根因是排布错位。
```css
.ly,.sp{grid-column:1}                      /* ✅ 显式钉住 */
.data,.base,.solve,.out,.chk{grid-column:2}
.fb{grid-column:3;grid-row:3/10}            /* 跨行的侧栏用 grid-row span */
```

**② 扇出/汇聚的横母线端点要按列宽精确算**
母线 `margin` 必须等于**半个列宽**，否则支线戳出小凸头。内容宽 430、4 列 `gap:8` → 列宽 `(430-3×8)/4=101.5` → `margin:0 50.75px`。我写成 53.75 就两端各短 3px。
> ⛔ **验证方法**：给母线支线与目标列打**同一个 `data-mh-col`**，`--geom-check` 的声明式对齐检测会直接报中轴偏差（实测 12 个标记全部同轴才算过）。这是唯一能机械验证"分叉真的对齐"的手段。

**③ `1fr` 在 `width:fit-content` 的父容器里塌成 min-content**
中央轴布局用 `grid-template-columns:1fr 26px 1fr` 会塌到 256px、比例 3.1、占页 85%。**侧列一律给定宽**。

**④ 层标签的竖分隔线要连续**
连接件行的占位格也得带 `border-right`，否则那条线每隔一行断一截，看着像虚线。
```css
.sp{align-self:stretch;border-right:1px solid #000}   /* 占位格也要有线 */
```

**⑤ `min-width` 是压「高/宽」的关键旋钮**
竖向链的行数固定，加宽即直接降比例。实测：不设时 319×368、比例 1.15、占页 65% 不达标；设 `min-width:468px` 后比例 0.79、占页 45%，最小字仍 `468/11=42.5 ≤49` → 两闸皆过。

**⑥ 路线图禁止详细展开到认知过载**
子问题若固定展开成“方法+步骤+产出”三列表，模块常会达到 23~29，而且所有题都会长得一样。`fig_roadmap*` 超过 18 个语义节点、560 个可见字符或单节点超过 64 个字符必须失败；但每个核心节点仍应保留 1～3 条题目特有的关键变换。求解器内部关系另画真实架构图，不能靠删成空提纲过关。

**⑦ 绝对定位的伪元素【计入 scrollWidth】—— 报"文字溢出"却怎么加宽都没用**
判断节点的左右尖角若用 `left:-9px`/`right:-9px` 伸出盒子，`--geom-check` 就报溢出 9px，
**且加宽盒子完全无效**（实测盒宽 250→304，溢出恒定 9px）。这是"加宽治不好的假溢出"的唯一根因。

```css
/* ❌ 尖角伸出盒子：溢出 9px，永远报错 */
.gt{position:relative}
.gt::after{position:absolute;right:-9px;border-left:9px solid #000}
/* ✅ 尖角挂外层 wrapper 的 padding 区内，文字盒本身干净 */
.gtw{position:relative;padding:0 9px}
.gtw::after{position:absolute;right:0;border-left:9px solid #000}
.gt{border:1.3px solid #000}
```

**⑧ 连线端点必须按【列边界】算，不能按"节点边缘"猜**
`right:100%` 的参照系是**轨道列自己**，不是节点。按"从节点边缘往外量"定宽度会错：
实测回边横段落在 386..400 而节点右边界在 353 → **33px 缺口、两头都不接**；
另一条更错成 312..416 → **横段穿进节点内部 41px**（视觉上就是线戳进框里）。

> ✅ **根治办法：让判断/处理节点 `width:100%` 撑满主干列**，右边界恒等于列宽，
> 所有出边端点都变成确定值。横段统一 `left:0; width:<列宽/2>px`，左端贴节点、右端贴竖线。
> ⛔ **`--geom-check` 查不出连线断头**（它只量文字盒），只能出图后按像素核对，或用
> `data-mh-col` 给"支线与目标节点"打同一标记，让声明式对齐检测去验中轴。
> Step 5 的看图审查会先逐条写出每条连线连着哪两个节点（EDGE 行），写了“悬空”的直接判有问题
> （输出里是 `ISSUE（按逐条描述判定）`）：照那一行把线的两端接到节点上再审，不要只改措辞或删线。
> ⛔ 看图说"汇合线/展开线的竖脚没接在节点中央"时，只挪竖脚：竖脚位置用和节点同一组列宽算，汇合、分支关系原样保留。
> 不要为了对齐把汇合改成"每列一条直链"——那等于给每对上下相邻的框画了一对一的关系，研究里未必有，
> 原来"几项结果汇合后一起用"的意思也丢了（10-12 实测：本科论文路线图重跑后变成三列直链，多出"投入因子数 → Bootstrap 中介"这类关系）。
> ⛔ 像素核对时注意：**汉字长横与框线会被误判成"断头连线"**，别据此乱改。

**⑨ 分支标签只写「是 / 否」，⛔ 不许加说明 —— 长标签会越出本列压住相邻轨道**
✅ **已补闸**：`--geom-check` 现在有「标签越位」项 —— 判据是**绝对定位的文字是否跑出自己的定位父**
（越出 >12px 即报）。⛔ 为什么不能直接查"文字压连线"：连线是 `::before/::after` 画的伪元素，
**伪元素拿不到 `getBoundingClientRect`**，DOM 层面无法参与重叠检测，只能用这个替代判据。
> 阈值取 12px（≈一个汉字宽）：小幅偏移（如 `left:-6px` 让标签贴近竖线）是正常美观微调，
> 实测不压到任何东西；只有整个标签跑进隔壁列才是真问题。
两次实测（现在都会被闸拦下，分别报越出 34px / 71px）：
- 「否，换种子重解」8 字横跨 88px，直接盖住相邻回边轨道的竖线；
- 「否，继续积分」6 字占 66px，右端落在 x=212.5 而相邻列从 213 起 —— **只差 0.5px 没压穿**。

> ✅ 说明性文字一律并入**上游处理节点的副标题**或图注。ISO 只要求标注分支走向，「否」已足够。
> ⛔ 自查办法：出图后量**列间空隙**的墨行段 —— 正常应只剩横箭头那几行（如 y=179..184），
> 若出现第二段墨（10 行左右的汉字笔画），就是标签越界了。

**⑩ `html,body{width:fit-content}` + 无 grid/flex 撑开 → 出图全白**
实测：只有 `.fig{width:fit-content;padding}` 而内部无 grid/flex 时，capturePage 得到空白图
（报 `image too small (likely blank)`）。模板都有 grid 兜着所以没暴露，改布局时要留意。

**⑪ 最小字号留余量**
下限是 8pt（`--norm-check` 按 `396 × 最小字号px ÷ 设计宽px` 算）。旧下限 7pt 时实测的 7.2~7.8pt 现在都过不了：**设计宽按 49 倍最小字号封顶**（11px → 539px、12px → 588px）。**层标签别用 10.5px**，统一 11px 起。

### A 结构忠实于逻辑（⛔ 废除"强制三件套"）

**旧规则已作废**：不再要求每张流程图都塞"判断分支+循环/分叉+双行节点"。**结构服务逻辑，不为花样而花样。** 线性的问题就画线性，迭代的问题才画循环，并行的问题才画分叉。

**设计前先用一句话说清这张图的逻辑流向**，再从下表按逻辑选范式。⛔ **多数逻辑列了【多个等价范式】（编号从 `⓪` 起：`⓪①②`）——它们描述同一逻辑、只是骨架朝向不同。此时不再"随便挑一个"，而是按 Step 1 的 `LAYOUT` 种子确定性选：选编号 `= (LAYOUT % 该逻辑的候选数)` 的那个**（例：线性有 2 个候选，`LAYOUT=4 → 4%2=0 → 选 ⓪纵向主干`；`LAYOUT=3 → 3%2=1 → 选 ①横向流水线`）。这让同类题的不同用户宏观骨架也不同——"千人千面"从换皮肤升到换骨架的落点。

⛔⛔ **横向范式有元素数上限（0.1 节宽度预算所致，实跑坐实）**：下表标 🔸 的范式是**横向铺开**的，宽度随元素数线性增长，很容易撞穿 `宽/字号 ≤49`（12px 字 → 588px 上限）。**横排元素 ≤4 个才可用**；≥5 个必须换用同逻辑的纵向范式，或折成两行 `grid` 蛇形。实测：5 个阶段横排 = 1222px，字缩到 3.7pt，必失败。

| 逻辑类型 | 等价范式（选编号 `= LAYOUT % 候选数`，⓪ 表示第 0 个） |
|---|---|
| 线性顺序（A→B→C→D） | ⓪纵向主干 / ①🔸横向流水线（≤4 步） |
| 阶段推进 / 时间演进 | ⓪🔸时间轴（横向刻度，≤4 刻度） / ①分层堆叠（自上而下阶段） |
| 有条件分支 | ⓪上下分叉树 / ①左右对照分叉（均圆角矩形判定节点→是/否两路，⛔ 不用旋转菱形，见 A.2 骨架 3） |
| 迭代 / 收敛 | ⓪纵向循环回流 / ①🔸横向循环回流（≤4 步；均带回边箭头 + 收敛判断出口） |
| 多任务并行后汇总 | ⓪竖向并行列→底部汇合 / ①🔸横向并行行→右侧汇合（≤4 路） |
| 输入/处理/输出三段 | ⓪🔸横向泳道（三段本就 ≤4，安全） / ①左右对照 |
| 模块化系统 | ⓪分层堆叠 / ①🔸矩阵网格（≤4 列） |
| 以核心方法为中心辐射 | ⓪放射中心（3×3，见 A.2 骨架 2）——语义唯一，不参与 LAYOUT 选择 |
| 方法/维度对比 | ⓪矩阵网格 / ①左右对照 |

⛔ **放射中心不进"模块化系统"候选**：放射中心要求有一个**真正统领全局的核心引擎**（数据从四周汇向中心再产出）。模块化系统若无这种中心语义，硬选放射中心会**编造假中心、违反 A.1 反空壳**。所以放射中心只作为"以核心方法为中心辐射"这一逻辑的唯一范式，不参与 LAYOUT 轮选。

⛔⛔ **LAYOUT 铁律（违反即失真、返工）**：`LAYOUT` **只在上表【逻辑等价】的编号范式间选**——迭代题的两个候选都是循环（只是朝向不同），并行题的两个候选都是分叉。**绝不允许**为了套 `LAYOUT` 把迭代题选成线性、把分支题选成流水线。逻辑只有唯一贴合范式的（如"放射中心"），`LAYOUT` 不介入，直接用那一个。**先保证逻辑忠实（A 节铁律），再在等价范式内用 LAYOUT 拉开骨架差异**——顺序不能反。

**⛔ 换骨架不等于降对齐**：选了横向/放射/分层骨架后，仍须满足 D.1 ④ 对齐硬纪律（`grid`+`1fr`/`stretch` 等大对齐）。放射中心用 A.2 骨架 2 的 3×3 grid、分层用骨架 1、分区用骨架 3——**这些骨架本身就是对齐的**，照搭即可，别手写坐标破坏它。

**⛔⛔ 规模兜底（种子绝不凌驾于规范——这是三层仲裁的核心）**：`LAYOUT`/`SKELETON` 都只是**偏好**，不是硬指令。三层优先级，**顺序不能反**：

1. **逻辑忠实**（A 节铁律）：迭代题必画循环、分支题必画分叉。⛔ 种子绝不能把迭代题改成线性。
2. **规范达标**（0.1 节两条硬约束）：`宽/字号 ≤49` 且 `高/宽 ≤1.05`，由 `--norm-check` 硬拦。
3. **多样性**：在①②都允许的前提下，才由种子拉开骨架/造型差异。

⛔ **落地就是"选中 → 实测 → 不过则降级"**：若种子选出的范式/骨架实测过不了 `--norm-check`，**按骨架池表的顺序降级重试**（`col1` 是保底选项，恒可用）。宁可与别人撞骨架，也不出一张字糊/占满页的图。

⛔ **实跑坐实这一步不能省**：第一版没有降级机制时，6 个变体里 **3 个不达标**（全栽在占页，全是"阶段内节点竖排"的骨架）；加上降级后 8 个真实工作区 **8/8 全过**，其中 2 个发生了降级。**没有降级 = 随机必然撞穿规范。**

**自检问题**：如果把某个判断/循环去掉后，这张图描述的逻辑依然成立——那这个判断/循环就是硬凑的，删掉。宁可结构简单而**准确**，不要为了"看起来复杂"而失真。

**不同子问题必须看得出差异**：q1/q2/q3 若算法逻辑不同（如线性预处理 vs 二分搜索 vs 迭代优化），它们的布局范式就应当不同——这正是本次改造的核心诉求。

**⛔ A.1 反"通用空壳"——图必须有这篇论文特有的内核（违反即返工）**

"结构服从逻辑"不是"允许偷懒画泛泛流程"。⛔ **严禁**画出换任何论文都成立的通用空壳，典型反例：

- 节点全是万能词：`数据采集 → 数据预处理 → 建立模型 → 模型求解 → 结果分析 → 结论建议`。这种图信息量≈0，谁都能套，**一律返工**。

**每张图必须做到两点：**

1. **节点承载实体，不写空词**：节点里填**这个子问题特有的**方法名/模型名/算法/判据/关键变量/关键约束，让内行一眼认出"这是在解这道题、用的是这个方法"。
   - ❌ `建立模型` → ✅ `多目标遗传算法 NSGA-II`、`时变需求下的库存 (s,S) 策略`、`基于 LCA 的碳足迹核算模型`
   - ❌ `数据预处理` → ✅ `3σ 剔除异常 + 样条插补缺失`、`滑动窗口去趋势`
   - ❌ `模型求解` → ✅ `Gurobi 求解 MILP（分支定界）`、`四阶 Runge-Kutta 数值积分`

2. **挖出方法真实的非平凡结构**：很多流程"看起来线性"，是因为没往深挖。建模过程通常**真实存在**结构特征——参数标定回调、假设检验分支、收敛判断回环、多方法并行对比后择优、灵敏度/稳健性反馈。**把真实存在的结构挖出来画上**（这不是硬凑，是忠实），图立刻有内核。
   - ⛔ 但仍守 A 节铁律：只画**真实存在**的结构，不为了"显得深"而编造一个原逻辑里没有的分支/循环。
   - 判据：问自己"这道题的方法，除了顺序执行，还有没有回头校验、条件切换、并行比选？"——有就画出来，别把它拉直成一根线。

**⛔ A.2 节点写“方法与步骤”，不写“具体结果或结论”（技术路线图/流程图不是结果展示区）**

技术路线图/求解流程图画的是**做什么、用什么方法、得到什么量**的框架；**具体求解结果数值属于结果图表和正文，绝不塞进流程图节点**。技术路线图更是放在论文最前面（结果还没出），塞结果数值既喧宾夺主、又常与正文精度对不上（如图写 `412.473838` 正文写 `412.47`），还会连带触发数字溯源审计。
- ✅ 正确：`求解得到临界时刻 t*`、`输出最优螺距 p_min`、`时间二分求根至 1e-6 s`（算法收敛精度/迭代设定属**方法参数**，可保留）
- ❌ 错误：`输出：t*=412.473838 s`、`p_min=45.033745 cm`、`交叉验证误差 7.01e-8`、`链长 2.86/1.65 m`（这些是**求解产出的结果值**，只能出现在结果图表/正文，不进流程节点）
- 判据：某个数字如果来自 `RESULTS.md`/`all_results.json`（是"算出来的结果"），就不该进流程图节点；如果是算法本身的固定设定（精度阈值、迭代上限），可以留。
- `验证通过`、`结论成立`、`显著优于基线`、`效果最佳` 等即使没有数字，也是在提前宣告研究结论，必须移到正文；节点只写 `检验方案稳健性`、`比较基线方案`、`输出性能指标` 等动作或待输出量。
- `--norm-check` 会对所有 HTML 流程图/路线图执行结果泄漏检查；命中后必须改内容，不能靠改变 class、拆 span 或隐藏文字绕过。

**⛔ 内核自检（每张图出图前必过）**：把所有节点文字抄下来，遮住题目，问"光看这些节点，能认出这是哪类课题、哪个方法吗？"——认不出 = 太泛，回去填实体、挖结构，重画。

### A.2 复杂范式 CSS 骨架库（⛔ 复杂结构照此搭，别退化成一根线）

菜单里"分层架构""放射中心""贯穿侧栏"这类**高级范式**光有名字画不出档次。下面给**可直接照抄的 flex/grid 骨架**。⛔⛔ **注意：下方骨架里的旧变量名是历史示例，务必按 0.2 节改成纯黑白**——`--node-bg/-2/-3`→`#fff` + 纯黑底纹（⛔ 不用 `#f4f4f4/#ececec` 灰阶），`--line`→纯黑 `--rule`，`--primary-dark`→纯黑 `--text`；**尤其 `background:var(--primary);color:#fff` 这种实心彩底+白字一律禁用**（违反新原则），核心/焦点节点改用 `--accent-bg` 浅底 + `--text` 深字 + `--accent` 粗边。彩色只落焦点/语义连线/(TONE1)类型边框。用哪种骨架取决于 A 节的逻辑，不是每张都套。

**骨架 1 · 分层系统架构 + 贯穿侧栏**（多层堆叠，每层多模块，右侧横切关注点贯穿全层）——适合系统/平台/数字孪生类：

```css
.fig{display:flex;flex-direction:row;align-items:stretch;gap:14px}  /* 主栈 + 侧栏并排 */
.stack{display:flex;flex-direction:column;gap:0}                     /* 各层竖向堆叠 */
.layer{background:#fff;border:1.1px solid #000;border-radius:8px;   /* ⛔ 原灰底#ececec 已废(0.2) */
  padding:11px 14px;display:flex;align-items:center;gap:14px}        /* 一层=白底描边分区 */
.layer .lname{writing-mode:vertical-rl;font-size:11px;font-weight:700;
  color:var(--text);letter-spacing:2px;white-space:nowrap}          /* 竖排层名(近黑) */
.mods{display:flex;gap:11px}                                         /* 层内模块横排 */
.flow{text-align:center;color:#000;font-size:15px;margin:3px 0}      /* 层间数据流箭头(纯黑) */
.side{background:var(--accent-bg);border:1.1px solid var(--accent);  /* 侧栏=唯一可带H0色处(横切关注点) */
  border-radius:8px;padding:12px;display:flex;flex-direction:column;
  align-items:center;justify-content:center;gap:11px;align-self:stretch}
```
- 层间流写"↑ 决策下发　状态上报 ↓"这类**双向语义**，别只画单箭头。
- 侧栏放"横切关注点"（安全/监控/反馈闭环），用 `--accent` 虚线框区别于主栈——这是流程图做不到的架构感。

**骨架 2 · 放射中心（3×3 网格，核心引擎四周辐射）**——适合以某方法/引擎为中心统领子模块：

```css
.grid{display:grid;grid-template-columns:repeat(3,150px);grid-template-rows:repeat(3,auto);
  gap:20px 26px;align-items:center;justify-items:center}
.core{grid-column:2;grid-row:2;background:var(--accent-bg);color:var(--text);
  border:2px solid var(--accent);border-radius:10px;padding:16px 14px;font-weight:700}
  /* 正中核心=全图唯一焦点：H0 浅底+深字+粗彩边，不用实心彩底+白字 */
.node{background:#fff;border:1px solid #000;color:var(--text)}       /* 四周节点白底描边,不填彩色也不填灰 */
/* 输入/输出等角色差异靠"位置+副标题文字"区分，不靠给每类填不同颜色 */
```
- 中心 `core` 放主引擎，八格按"输入类/支撑类/输出类"分色，一眼看出数据从四周汇向中心再产出。

**骨架 3 · 多分区块面（泳道/阶段分区，区内放节点）**——适合分阶段、分主体的对照/推进：

```css
.zone{background:#fff;border:1.1px solid #000;border-radius:8px;     /* ⛔ 原灰底已废(0.2) */
  padding:13px 16px;display:flex;flex-direction:column;align-items:center;gap:9px}/* 白底描边分区 */
.zone .zt{font-size:11px;font-weight:700;color:var(--text);letter-spacing:1px}/* 区标题(近黑) */
.row{display:flex;gap:14px}                          /* 区内节点横排 */
.branch{display:flex;gap:52px;align-items:flex-start} /* 条件分支：多路并列 */
```
- 分支范式：**判定节点下接 `.branch`**，每路一个 `.path`（含 `.lbl` 标"是/否""成立/违背"），再 `.merge` 汇合——用于假设检验、策略切换、二分收敛这类**真实条件分叉**。
- ⛔⛔ **判定节点一律用圆角矩形，禁用旋转菱形（`transform:rotate(45deg)` / clip-path 菱形）**：CSS 菱形靠旋转正方形做，**旋转后布局盒仍是正方形、四个尖角戳出到外接圆之外**，为塞下判定文字（如"区间 t₊−t₋>10⁻³?"）撑大后尖角/盒子会**压住左右相邻节点和分区框**（真实翻车）。判定语义靠**下方两条带"是/否"标签的分支箭头**表达，不靠形状是不是菱形。判定节点写法：`border-radius:var(--r)` 的普通节点 + 稍粗边或 `--accent` 边框以示"这是判定"，文字精简成一行（`区间>ε?`），细节移副标题。菱形一时半会看着"像流程图"，但它是本 skill 里遮挡问题的头号来源，一律不用。

**⛔ 骨架只是脚手架**：结构照搭，**节点文字必须换成本题真实实体**（守 A.1）；配色变量必须按 B 节从 `H0` 推导。骨架帮你达到复杂度下限，内核靠你填。

### B 配色配方（⛔ 用户选择锁定，不随种子或题型改变）

Step 1 已算出主色相 `H0`（0–359 的整数）。**按下表用 HSL 推导整套色板**，每张图开头写成 `:root` CSS 变量。同一篇论文所有图共用同一 `H0`，所以色板自动统一。

⛔⛔ **核心原则（去"全彩 AI 感"）**：**节点主体不填彩色**，`H0` 推导的彩色**只用于三处**——①全图唯一焦点 ②语义连线/判断分支（是/否、回流）③描边档(TONE 1)的类型边框。**绝不给每个节点填不同颜色**（那正是"太像 AI/PPT 模板"的根源）。一张图里彩色占比目测 ≤15%。

⛔⛔ **本节已被 0.2 节《零灰墨色》覆盖的部分（以 0.2 为准）**：本节旧版把"其余全是灰阶"当作默认答案，**那条已废除**。节点主体走**纯黑白**（`#fff` 底 + `#000` 线/字），层次靠 `INK` 轴的线宽/线型/底纹/反色，**不靠灰阶明度差**。下面 B.1 表里的 `--n-bg`/`--n-bg2` 灰阶值**仅在用户显式要求灰阶风格时才用**，默认一律不用。

| 角色 | 变量 | 推导规则（H=色相 S=饱和 L=亮度） | 用途 |
|---|---|---|---|
| ~~灰阶·节点底~~ | `--n-bg` | ⛔ **已废**（违反 0.2 禁灰） | 改用 `#fff` + 纯黑底纹 |
| ~~灰阶·分区底~~ | `--n-bg2` | ⛔ **已废**（违反 0.2 禁灰） | 改用 `#fff` + 边框/底纹区分 |
| **线** | `--rule` | `#000`（⛔ 唯一值，不设浅档） | 节点边框/连线；粗细分层不靠明度分层 |
| **灰阶·正文字** | `--text` | `#1a1a1a`（近黑，无色相） | 节点内文字 |
| **弱文字** | `--tx-sub` | `#000` + 小 2px + `letter-spacing:.04em`（⛔ 原 `#6b6b6b` 违反 0.2；⛔ 原 `opacity:.78` 合成 lum=56 同样违反，已作废） | 副标题/注释 |
| 强调色 | `--accent` | `hsl(H0, 42%, 38%)` | ⛔ **只用于唯一焦点的边+字、语义分支标签、回流箭头**——不填普通节点。亮度取 38%：A 风格 28° 的焦点字在 `--accent-bg` 上 5.05:1；旧值 45% 只有 3.81:1，会被 `--norm-check` 的对比度项拦 |
| 焦点浅底 | `--accent-bg` | `hsl(H0, 40%, 95%)` | 唯一焦点节点的柔和浅底（仅此一个节点可有色底） |
| 类型边框 | `--type-a/-b` | `hsl(H0,38%,48%)` / `hsl(H0,28%,62%)` | **仅 TONE 1(描边档)** 用：同一锁定色相的深浅变化，不引入第二色相 |
| 画布底 | —（无变量） | `transparent` | ⛔ 整图不铺底色 |

**⛔ 配色约束（违反即返工）：**
- **节点主体黑白灰，彩色只做强调**：普通节点用 `--n-bg`/白底 + 灰边 + 深字；`H0` 彩色仅进焦点、语义连线、(TONE 1)类型边框。⛔ **禁止用 H0 彩色填充多个普通节点**（旧的"每类一个彩色块"是本次要消除的丑点）。
- `--accent` 饱和度 **≤ 45%**（低饱和才高级），且**全图彩色占比 ≤15%**。
- **画布背景必须 `transparent`**；文字用近黑 `--text`（非纯黑 #000 也可，别带明显色相）。
- 主文字对比度 **≥ 7:1**（深字浅底/白底自然达标）。
- ⛔ 强调色文字、副标题、箭头字符（`▶ ⇅ →` 也算文字）对所在底色 **≥ 4.5:1**，`--norm-check` 逐个硬拦；浅色只能用在边框、底纹上。
- **强调色只 1 种色相（H0 派生），语义连线复用它**；不引入第二种彩色色相（黑白灰不算色相）。
- **B.1 H0 由用户选择固定**：A 恒为 28° 暖棕，B 恒为 224° 靛蓝，C 不使用 H0。不得按学科吸附，不得按工作区换色。H0 只染 ≤15% 的强调部分，不染普通节点主体。

### C 同篇统一 + 异篇不同（确定性，非随机）

- **种子 = 工作流 ID（工作区目录名）的哈希**（Step 1 已算），只选择语义等价的布局、连线与间距变体；它不参与配色。
- **不同论文/不同用户目录名不同 → 结构变体可不同；用户选择相同 → 配色必须完全相同。**
- **断线重跑同目录 → SEED 不变 → 风格可复现。**
- **单张图之间的差异只允许来自"逻辑不同"**（A 节的范式选择），不允许来自配色/造型漂移。
- ⛔ **绝对禁止**用随机数、时间戳、`$RANDOM`、当前时间等非确定性来源决定任何视觉参数。

### D 造型档次（由 TONE 选一种，全篇统一）——三档都是"黑白基调 + H0 强调"

Step 1 的 `TONE`（0/1/2）只决定全篇统一的非颜色造型档，区别在“用什么手段分层次”。它不能覆盖风格族配色：C 始终纯黑白，A/B 也始终使用各自固定色相。

| TONE | 档名 | 节点主体 | H0 彩色只用在 | 层次靠 |
|---|---|---|---|---|
| **0** | **纯线稿** | 全白底、细边、零填充 | A/B 使用各自固定单色；C 的全部连线与标签都是黑色 | 边框粗细 + 字重 + 留白，**完全不靠填色** |
| **1** | **彩边白卡**（对应 demo A：border_only） | 白底、**彩色边框**按节点类型分（`--type-a`/`--type-b`）、圆角卡片 | **节点边框**（类型区分）+ 焦点粗边 | 边框颜色/粗细 + 极淡阴影 |
| **2** | **灰阶分区 + 单焦点**（对应 demo B：grayscale_oneaccent） | `--n-bg`/`--n-bg2` 灰阶填充分层 | **仅唯一焦点**（`--accent-bg`浅底+`--accent`边字），其余全灰 | 灰阶深浅 + 唯一彩色焦点 |

⛔ **三档共同铁律**：节点主体永远黑白灰；`H0` 彩色占全图 ≤15%，只落在上表"H0 彩色只用在"那一列。**任何档都不许把多个普通节点填成不同彩色**（那就退回全彩 AI 感了）。

**通用造型规则（三档都遵守）：**
- **圆角统一**：全图同一圆角值，⛔ **具体值以《G 风格族》为准**——A 族直角~2px、B 族 5px（`RADIUS` 旋钮在各族封顶内微调），别混用。
- **边框 1–2.2px**：TONE 0 用近黑 `#2b2b2b`(1.2px)、焦点 2.2px 纯黑；TONE 1/2 用灰边或类型彩边(1–1.4px)、焦点 2px。
- **阴影克制**：最多 `0 1px 3px rgba(0,0,0,0.06)`；TONE 0 纯线稿**完全不用阴影**。
- **留白呼吸**：节点内 `padding` ≥ 10–16px，节点间 `gap` ≥ 14–20px。
- **字号层级**：主节点 14–16px、说明文字 12–13px、注释 11px；同层级字号一致。
- **字重梯度（高端细节）**：焦点/核心 `700`、主节点 `600`、普通节点 `500`、副标题/注释 `400`——**用字重拉层次而非字号跳变**（字号只分 3 档，字重补细分）。别全篇一个字重（扁平、廉价）。
- **字间距（高端细节）**：全大写英文标签/分区名加 `letter-spacing:.5–1px`（透气、显精致）；正文中文不加字间距（中文加间距反而松散）；数字统一 `font-variant-numeric:tabular-nums`（0 节已全局设，表格/参数天然对齐）。
- **箭头造型**：细箭头（用 CSS 三角或 `border` 画），颜色 `--line`；线宽与节点边框协调。
- **反面清单（出现即返工）**：高饱和原色（纯红/纯绿/纯蓝）、粗黑边、大面积渐变、多种圆角混用、彩虹配色、emoji、装饰性图标。

### D.1 高级科研审美细节（⛔ 这些细节决定"看起来高级"还是"像 PPT 草稿"）

造型基调对了只是及格，真正拉开档次的是下面这些**克制而精确**的细节。顶刊/顶会配图的共性是"信息密度高、视觉噪声低"：

**① 层次靠"轻重"而非"多色"**：同一张图里区分主次，优先用**字重 + 留白 + 深浅灰**，不是加新颜色。
- 主节点 `font-weight:700` + 略深灰底/白底；次节点 `font-weight:400` + 无填充；层次全靠灰阶明度和字重拉开。
- ⛔ 别靠"每类一个颜色"区分——节点主体黑白灰是硬线（B 节），彩色只留给焦点/语义连线。

**② 连线是"信息"不是"装饰"**：
- 箭头细、短、语义化。多源汇入用倾斜箭头 `↘ ↓ ↙` 收拢到一点；回流/反馈用**虚线 + `--accent`** 与主流区分；双向流写清"上行/下行"语义。这里是 H0 彩色**允许出现**的地方之一。
- ⛔ 禁纯直角折线堆叠、禁多条线交叉穿越（flex/grid 天然避免，别手动 absolute 破坏它）。

**③ 副标题制造信息密度（⛔ 仅 modern 族可用，且字号有硬下限）**：关键节点主标题下加一行 `.sub` 写方法细节/参数/数据源（如 `Gurobi 分支定界`、`SCADA 秒级`）。这一行是"内行感"的来源，也直接支撑 A.1 内核。

⛔ **两条修正（旧版本这里写"`font-size:10-11px`"，是真实的 bug 来源）**：
- **字号下限**：`.sub` **不得低于 11px**，且与正文差距**不超过 2px**（如正文 13px → `.sub` 11~13px）。旧建议的 10px 配上宽图，缩进论文后只剩 4~5pt，直接糊掉（见 0.1 节实测）。字号差不够就靠**字距**（`letter-spacing:.04em`）与**引导符**（`—`／括号）拉层次，⛔ 别靠调灰、⛔ 别靠 `opacity`（合成后落禁灰区间）、也别靠缩号。
- **族限制**：⛔ **A 朴素族 / C 纯黑白族禁用 `.sub`**（G 节 1219 行"副标题完全不用"）。这两族的正确做法是**词更少、字更大**（节点正文 14px，宽度预算放宽到 686px），细节移交 `\caption` 或正文——**不是偷偷加副标题**（那就拉成 modern 了）。

**④ ⛔⛔ 对齐与整齐（硬性纪律，不是建议——"不对齐/参差/大小不一"是最直接的"丑"，一票否决）**：
- **同一行/同一列的并列节点必须等宽等高**：用 `grid` + `grid-auto-columns:1fr`（或 flex 子项 `flex:1` + 父 `align-items:stretch`）让它们**自动等尺寸**，绝不靠手写不同 `width` 凑；文字多少不同也要靠统一 `min-width` + 内部换行拉齐，**禁止一个宽一个窄参差不齐**。
- **网格严格对齐**：多行多列节点一律用 `display:grid` 而非多个手排 flex——grid 天然行列对齐，行与行的节点竖直方向对得上、列与列水平对得上，**不会错位**。禁止用 `margin`/负偏移手动"挪"节点位置。
- **箭头/连线接在节点中轴**：横排流水线的箭头竖直居中对齐（`align-items:center`），竖排的箭头水平居中——别让箭头歪着接在节点角上。
- **每条连线两端都接在节点上**：不相邻的两个节点之间的线（中介模型里自变量 → 因变量的直接路径、跨层汇合线）也要从一个节点的边框出发、进到另一个节点的边框。⛔ 不要用一条按百分比定宽、两头不碰任何节点的横线或虚线代表“直接路径”（10-12 实测本科论文框架图就是这样，旧的看图审查还判了通过）。三个节点横排（自变量 → 中介 → 因变量）时，直接路径画成节点行下面的 U 形框，两条竖边就是两端节点下沿中点引下来的线：
  ```css
  .model{--nw:150px;display:grid;grid-template-columns:var(--nw) 64px var(--nw) 64px var(--nw);row-gap:0}
  .direct{grid-column:1 / -1;margin:0 calc(var(--nw) / 2);height:24px;border:1px dashed #000;border-top:0;position:relative}
  .direct::after{content:"";position:absolute;right:-5px;top:0;width:0;height:0;   /* 朝上的箭头进因变量 */
    border-left:4.5px solid transparent;border-right:4.5px solid transparent;border-bottom:7px solid #000}
  ```
  `.direct` 放在三个节点和两个横箭头之后、同一个 grid 里；竖边位置由 `--nw` 算出，不要手写像素偏移。
- **每个标注贴在它说的那条线旁边**：一条线一个标注，几条路径的假设编号不要写成一行挤在同一条线下。中介（间接）效应不是单独一条线：它的假设编号写在图下一行（如“H4：经自我控制的间接效应”）或图注里，不要写在直接路径上。
- **统一节奏**：全图同层 `gap` 一个值、节点 `padding` 一个节奏、所有块同一 `border-radius`（=本篇 `RADIUS` 档）；区与区间距 > 区内节点间距（制造分组感）。
- **边缘对齐**：整张图各分区/各行左右边缘尽量对齐成一条线（父容器统一，不要东一块宽西一块窄）；避免某一块莫名突出或缩进。
- 一句话：**看上去像用尺子摆过的——横平竖直、等大等距、边缘成线**。做不到就是没用 grid/stretch 在硬凑，回去改结构。

**⑤ 强调唯一焦点（H0 彩色的主战场）**：全图**只留一个**最强视觉锚点（核心引擎/最终结论）。⛔ **不用实心深块+白字**；改用 **`--accent-bg` 柔和浅底（H0 派生，饱和≤40%）+ `--text` 近黑深字（保证 ≥7:1 可读）+ `--accent` 稍粗边框(2px) + `font-weight:700`**——这是全图**唯一**允许带彩色底的节点，靠"比灰阶节点多一点色 + 更粗边 + 更重字"自然跳出。⛔ 焦点字别用 `--accent`（浅底上对比度不够），必须用近黑 `--text`。其余节点一律灰阶/白底、零彩色。多个焦点 = 没有焦点。（TONE 0 纯线稿档：焦点不加彩底，改用更粗纯黑边 2.2px + 字重 800 突出。）

**⑥ 单位与符号规范**：数学符号用真 Unicode（`≤ ≥ σ ε ×` 而非 `<= >= sigma`），下标用 `f₁ f₂`；术语中英一致（首次出全称+缩写，如 `双重差分 DID`）。

**⑦ 密度平衡**：节点文字控制在 4–10 字 + 一行副标题；超长拆两行或移到 `.sub`。宁可多一个节点，不要一个节点塞两行长句。

> 一句话：**低饱和配色 + 字重层次 + 语义化连线 + 副标题密度 + 唯一焦点**——这五条齐了，图就有科研高级感。

### E 自检清单（设计前 + 出图后各过一遍）

**设计前自问：**
1. 这张图的逻辑流向能用一句话说清吗？
2. 按 A 节，我选的布局范式贴合这个逻辑吗？有没有硬凑判断/循环？
3. 它和本篇其它图的逻辑不同吗？（不同就该长得不同）
4. （A.1）节点里填的是这道题**特有的**方法/模型/判据，还是"数据预处理/建立模型"这种谁都能套的空词？后者立即改。
5. （A.1）这个方法**真实存在**的非平凡结构（校验回调/假设检验分支/收敛回环/多方法比选）挖出来了吗？还是被我拉直成一根线了？

**出图后自检：**
1. 结构是否真实反映论文逻辑（方法名/步骤都是真的，无占位文字）？
2. 配色是否全部由 `H0` 按 B 节推导、协调低饱和、有意义色 ≤ 4？造型是否符合 `TONE`？
3. 是否满足 0 节**全部**硬约束（`fit-content` 收缩、**画布 `transparent` 无底色块**、无 absolute、无外链、无标题、单页）？
3.1 ⛔ **是否满足 0.1 节物理可读性**：`设计宽 ÷ 最小字号 ≤ 49`（缩进论文后字 ≥8pt）且 `高/宽 ≤ 1.05`（占页 ≤60%）？图内有没有混进整段说明文字（那属于 caption，且会撑宽）？`.sub` 有没有低于 11px？——⛔ 这三条最容易被忽略，且是"图糊成一坨"的直接成因，跑 `--norm-check` 确认。
4. **（A.1 内核自检）遮住题目只看节点文字，能认出这是哪类课题、哪个方法吗？** 认不出 = 通用空壳，回去填实体、挖真实结构，重画。
5. `html`/`body`/`.fig` 有没有残留 `background:#fff`/`#fafafa`/带色底？有就改 `transparent`（融入论文页面）。
6. **（D.1 高级感）**字重层次拉开了吗？连线语义化了吗？每个节点有副标题吗？全图有且只有一个焦点吗？——五条齐了才算高级。
7. 与本篇已生成的图相比：配色/造型统一，但结构因逻辑而不同？
8. **（造型旋钮 + LAYOUT 拓扑）** 圆角/连线/强调条/分区框是否按本篇 `RADIUS`/`ARROW`/`NODEACC`/`SECT` 落实、全篇一致？**且：这张图逻辑若有多个等价范式，我是否按 `LAYOUT % 候选数` 选的骨架、而非随手挑？**（若逻辑只有唯一贴合范式则不适用。）没套上等于又回到"千篇一律的默认长相"。
10. **（风格族 G 节）** 字体族对不对（A/C 衬线 / B 无衬线）？A 族有没有混进灰底/圆角>2px/副标题/阴影（有就拉成 B 了）？B 族有没有残留柔和阴影或满屏副标题？**C 族有没有残留任何彩色（`hsl`/`--ac` 都不该有，焦点靠粗黑边+字重）**？A/B 族的 `--ac`/`--acbg` 是否由本篇 `H0` 代入、没写死示例色？——全篇所有图必须同一 `STYLE_FAMILY`。
9. ⛔ **（D.1 ④ 对齐硬纪律）眯眼看整张图：并列节点等大吗？行列对齐成线吗？边缘齐吗？箭头接在中轴吗？间距均匀吗？** 只要有一处参差/错位/大小不一 = 丑，回去用 `grid`+`1fr`/`stretch` 强制对齐，别靠手写 width 或 margin 硬凑。**"像用尺子摆过"才算过。**

### F 造型旋钮落 CSS（⛔ 按 Step 1 种子值选一档，全篇统一；全是黑白造型、不加颜色）

这四个**造型旋钮**（RADIUS/ARROW/NODEACC/SECT）把**皮肤**拉开差异；**宏观骨架**的差异则由 `LAYOUT` 在 A 节等价范式间选（那是"换骨架"，比皮肤更管用）。两者配合 → 每个人长相都不同。按 Step 1 算出的值各选一档，写进 `:root`/对应类，**全篇所有图用同一组**：

**RADIUS（圆角，定 `--r`）**——节点/框统一用 `border-radius:var(--r)`：
| 值 | `--r` | 观感 |
|---|---|---|
| 0 | `0` | 直角，硬朗工程感 |
| 1 | `4px` | 微圆，克制 |
| 2 | `10px` | 明显圆角，柔和 |
| 3 | `999px`（仅小节点/标签）+ 大块 `14px` | 胶囊感 |

**ARROW（连线样式）**——所有流向连线统一：
| 值 | 画法 |
|---|---|
| 0 | 细实线 1px + 小实心箭头 `▶`（`border`+CSS 三角或 `→`） |
| 1 | 粗实线 2.5px + 大箭头，流向感强 |
| 2 | 点线 `border-style:dashed`/`dotted` + 箭头，轻盈 |
| 3 | 不画线，用 `›`/`▸` chevron 字符做节点间分隔（横排流水线尤佳） |

**NODEACC（焦点/类型节点的强调方式）**——**替代**"实心彩底"，仍是黑白+H0细节：
| 值 | 画法 |
|---|---|
| 0 | 纯描边：焦点节点 `border:2px solid var(--accent)` + 白/浅灰底 |
| 1 | 左竖条：`border-left:4px solid var(--accent)`，其余细灰边 |
| 2 | 顶横条：`border-top:3px solid var(--accent)`，其余细灰边 |

**SECT（分区/分组框法）**——含你截图那种"分区标签条"，现在会变：
| 值 | 画法 |
|---|---|
| 0 | 无框：纯靠 `gap`/留白 + 一个小节标题分组，最简洁 |
| 1 | 细虚线框：`border:1px dashed var(--n-line)` 圈住一组 |
| 2 | 左侧竖标签条：组左侧一条竖 `--n-bg2` 窄条写分区名（旋转或竖排），即你截图那种，但仅在 SECT=2 时出现 |

**⛔⛔ 以下 4 个旋钮是本次新增（治 mono 族撞脸）**。原因：C 纯黑白族把 `RADIUS` 强制直角、`H0` 彩色全禁，随机空间只剩约 **540 种**——同题型用户一多必然撞脸。这 4 个都是**纯黑白造型**、mono 族照样能用，补上后空间约 **5.8 万种**（提升 ~108 倍）。⛔ 同样从 SEED 独立位段派生，同篇统一：

**LABELPOS（阶段标签位置，定 `.stg` 摆法）**——⛔ 最影响宏观观感的一个，优先保证它随机：
| 值 | 画法 |
|---|---|
| 0 | **左列竖线**：标签右对齐 + 一条竖分隔线，主脉贯穿其中（最像传统路线图） |
| 1 | **上方横线**：标签在带上方一行 + 一条横分隔线，节点在下（更像分层文档） |
| 2 | **行首内联签**：标签装进一个细边小方块，与节点同行居左（紧凑、现代） |

```bash
LABELPOS=$(( (SEED / 37) % 3 ))
```

**NUMBER（阶段编号样式）**：
| 值 | 样式 |
|---|---|
| 0 | `01` `02`（补零，工程感） |
| 1 | `1` `2`（朴素） |
| 2 | `Ⅰ` `Ⅱ`（罗马数字，学术） |
| 3 | 不编号（只写阶段名，最简） |

```bash
NUMBER=$(( (SEED / 41) % 4 ))
```

**SUPPORT（支撑节点的底/边画法）**——⛔ 这是三级重量里"最轻那一级"的表达手法：
| 值 | 画法 |
|---|---|
| 0 | 白底 + **纯黑斜线底纹** + 细黑边 `0.9px solid #000`（⛔ 原为浅灰填充，违反 0.2 已改） |
| 1 | 白底 + 虚线边 `1px dashed #000`（虚线本身读作轻，不必调浅） |
| 2 | 白底 + 极细实线 `0.5px solid #000`（最轻，靠线宽不靠明度） |

```bash
SUPPORT=$(( (SEED / 43) % 3 ))
```

⛔⛔ **本条已作废（原写"mono 族可用浅灰填充"，与 0.2 节禁灰直接冲突）**：`#f7f7f7`/`#ececec` 虽是零彩度，但正是被用户当场指认的那种灰。Nature 讲的 "background elements in a more neutral tone" 在纯黑白体系下**不该翻译成任何填充** —— ⛔ 上一版把它改成"纯黑底纹"同样是错的：底纹垫在文字后面会把笔画切碎（0.4 节，"图丑"的第一位真因）。**正确实现是"弱边框 + 小字号 + 松字距"**：含文字的盒子一律 `#fff` 纯白底，`0.9px dashed` 表示次要。底纹只能铺在无文字的窄条上。

**SPACING（间距节奏）**——⛔ 顺带影响"高/宽"，调它可微调占页：
| 值 | 带内 gap / 带间 gap / 节点 padding |
|---|---|
| 0 | 紧凑 `6px / 12px / 6px 11px` |
| 1 | 标准 `8px / 17px / 8px 13px` |
| 2 | 疏朗 `11px / 23px / 10px 15px` |

```bash
SPACING=$(( (SEED / 47) % 3 ))
```

⛔ **铁律：带间 gap 必须 ≈ 带内 gap 的 2 倍**（三档都满足）。这是 Caltech 讲的邻近原则——靠留白就能把"一坨"切成清晰的阶段组，不需要额外画框。

> ⛔ **所有旋钮只改"造型结构"，一律不加颜色**（颜色只由 H0 按 B 节染那 ≤15%，mono 族连 H0 都不用）。所以扩这些不会破坏"黑白不像 AI"的基调，只让长相多样。⛔ 同篇统一：一篇里所有图同一组旋钮值，别逐图变。
>
> ⛔ 三族的颜色空间都只有用户所选的一套；多样性只统计结构与造型组合，不能把色相数量算进“千人千面”。

### G 风格族（⛔ 最顶层维度，由 Step 1 的 `STYLE_FAMILY` 定，凌驾于同名旋钮，全篇统一）

`STYLE_FAMILY` 先锁定**三大类观感和配色契约**；族内只由 `TONE`/`LAYOUT`/`ARROW` 细分非颜色造型。⛔ 字体、节点底色、圆角上限、阴影、副标题、分组框、边框与是否用彩色都由风格族说了算；`H0` 不随机，C 族强制零彩色。

| 维度 | **A 朴素竞赛风**（`=0`） | **B 现代精致风**（`=1`） | **C 纯黑白线稿**（`=2`） |
|---|---|---|---|
| 字体族 | 衬线 `Times`/`SimSun` | 无衬线 `Segoe UI`/`雅黑` | 衬线 `Times`/`SimSun` |
| 节点底 | 纯白 `#fff` | 极淡灰 `#f6f7f9` | 纯白 `#fff` |
| 圆角 | 直角~2px（`RADIUS` 封顶 2px） | 微圆 5px（`RADIUS` 封顶 6px） | 直角 0px（⛔ 强制直角，`RADIUS` 忽略） |
| 阴影 | **无** | **无**（砍掉柔和阴影） | **无** |
| 副标题 `.sub` | **完全不用** | **仅关键节点**留一行 | **完全不用** |
| 分组框 | 黑 `dashed` 虚线框 | 浅灰 `solid` 圆角框 | 黑 `solid`/`dashed` 直角框 |
| 边框 | 纯黑 `#000` 1px | 纯黑 `#000` 1px（⛔ 原 `#c4c9d0` 灰边违反 0.2） | 纯黑 `#000` 1–1.4px |
| 彩色 | 焦点+是/否/回边用用户所选族的 `H0`（`--ac`/`--no`） | 焦点+语义连线，保持用户所选色系 | ⛔ **零彩色**：焦点只用一条 1.4px 黑边/2px 单侧线或编号，不用黑底和满屏粗边；是/否/回边用黑线+文字标签 |

⛔ **A/C 族"做减法"是刻意的**：高级感来自朴素、清晰和留白，不是来自装饰。别给 C 族偷偷加彩色；也别为了黑白层次把所有节点加粗。A 保留用户所选族的一种克制强调色；C 一点彩色都没有，靠细实/虚线、编号、空间分组和有限字重分层。两族都禁止黑色横幅、黑底白字节点和多重粗边。

**G.1 A 朴素竞赛风 · `:root` 与基础节点骨架**（照抄，`H0` 派生的 `--ac`/`--acbg` 用本篇实际强调色代入）：

```css
html,body{margin:0;padding:0;width:fit-content;height:fit-content;background:transparent}
.fig,.fig *{font-family:"Times New Roman","SimSun","Songti SC","Microsoft YaHei",serif;
  -webkit-font-smoothing:antialiased;box-sizing:border-box}
.fig{width:fit-content;padding:26px 30px;background:transparent;
  --edge:#000; --txt:#000; --line:#000;   /* ⛔ 原 --line:#444 是中间灰，违反 0.2 */
  --ac:hsl(28,42%,38%); --acbg:hsl(28,40%,95%); --no:var(--ac)} /* 固定暖棕，同色相用线型/标签区分；⛔ 亮度别回 45%：焦点字对浅底只有 3.81:1，过不了对比度闸 */
.n{border:1px solid var(--edge);background:#fff;color:var(--txt);
  padding:9px 14px;font-size:14px;font-weight:500;text-align:center;
  border-radius:2px;line-height:1.4}                            /* 直角、白底、无阴影、无副标题 */
.n.focus{border:1.6px solid var(--ac);background:var(--acbg);color:var(--ac);font-weight:700}
.grp{border:1.3px dashed var(--edge);border-radius:3px;padding:11px 13px;
  display:flex;flex-direction:column;gap:9px;align-items:center}  /* 黑虚线分组框 */
```

**G.2 B 现代精致风 · `:root` 与基础节点骨架**（照抄）：

```css
html,body{margin:0;padding:0;width:fit-content;height:fit-content;background:transparent}
.fig,.fig *{font-family:"Segoe UI","Helvetica Neue",Arial,"Microsoft YaHei","Noto Sans SC",sans-serif;
  font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;box-sizing:border-box}
.fig{width:fit-content;padding:26px 30px;background:transparent;
  --line:#000; --txt:#000; --nb:#fff;   /* ⛔ 原 --line/--muted/--nb 全是中间灰，违反 0.2 已改 */
  /* 现代族的"轻"改用【字号差 + 字距 + 线型】，⛔ 不用灰、⛔ 也不用 opacity（合成后落禁灰区间，0.2 节） */
  --ac:hsl(224,45%,42%); --acbg:hsl(224,40%,95%); --no:var(--ac)} /* 固定靛蓝，同色相用线型/标签区分 */
.n{background:#fff;border:1px solid var(--line);color:var(--txt);
  padding:9px 14px;font-size:14px;font-weight:600;text-align:center;
  border-radius:5px;line-height:1.35}                            /* 淡灰底、5px微圆、无阴影 */
.n .sub{display:block;font-size:11px;font-weight:400;color:#000;letter-spacing:.04em;margin-top:2px}
/* ⛔ 仅关键节点用；11px 是硬下限(0.1 节)——用 11px 时设计宽不得超 539px。旧版写 10.5px 会糊，已改。 */
.n.focus{background:var(--acbg);border:1.6px solid var(--ac);color:var(--ac)}
.grp{background:#fff;border:1px solid #000;border-radius:7px;padding:11px 13px;  /* ⛔ 原灰边已改 */
  display:flex;flex-direction:column;gap:9px}                     /* 浅灰实线圆角分组框 */
```

**G.4 C 纯黑白线稿 · `:root` 与基础节点骨架**（照抄，⛔ 全程零彩色、无 `--ac`）：

```css
html,body{margin:0;padding:0;width:fit-content;height:fit-content;background:transparent}
.fig,.fig *{font-family:"Times New Roman","SimSun","Songti SC","Microsoft YaHei",serif;
  -webkit-font-smoothing:antialiased;box-sizing:border-box}
.fig{width:fit-content;padding:26px 30px;background:transparent;
  --edge:#000; --txt:#000; --line:#000}   /* ⛔ 无 --ac/--acbg；原 #333 中间灰已改纯黑 */
.n{border:1px solid var(--edge);background:#fff;color:var(--txt);
  padding:9px 14px;font-size:14px;font-weight:500;text-align:center;
  border-radius:0;line-height:1.4}                               /* 直角、白底、纯黑边、无阴影 */
.n.focus{border:1.4px solid #000;font-weight:700}                /* 唯一焦点：有限加强，⛔ 不加黑底/双线 */
.grp{border:1px dashed var(--edge);border-radius:0;padding:11px 13px;
  display:flex;flex-direction:column;gap:9px;align-items:center} /* 黑虚线直角分组框 */
```

⛔ **C 族判定/分支/回边也全用黑**：把 G.3 的强调色换成 `#000`，但判定节点边框不超过 1.4px；是/否用文字与线型区分，回边用细虚线。层次靠线型、编号、留白和有限字重，不靠大面积黑填充或成片粗边。

**G.3 三族共用的连线 / 判定 / 循环回边**（不分族，都照 A 节铁律：判定用圆角矩形不用菱形、回边用虚线示意）：

```css
/* 竖直箭头：细线 + CSS 三角 */
.dn{display:flex;flex-direction:column;align-items:center}
.dn .ln{width:1px;height:19px;background:var(--line)}
.dn .tp{width:0;height:0;border-top:6px solid var(--line);
  border-left:4px solid transparent;border-right:4px solid transparent}
/* 判定节点：圆角矩形 + --ac 边（⛔ 禁旋转菱形，见 A.2 骨架3）；下接是/否分支 */
.n.dec{border:1.6px solid var(--ac);border-radius:6px;font-weight:600}
.branch{display:flex;align-items:flex-start;gap:44px}
.path{display:flex;flex-direction:column;align-items:center}
.lbl{font-size:12px;margin:2px 0}.lbl.no{color:var(--no)}
/* 循环回边：左侧虚线包边 + 竖排文字示意"回到上游"（flex/grid 画不出精确大回环，用此妥协画法） */
.loopwrap{display:flex;align-items:stretch}
.loopback{display:flex;align-items:center;border-left:1.4px dashed var(--no);
  border-top:1.4px dashed var(--no);border-bottom:1.4px dashed var(--no);
  border-radius:3px 0 0 3px;padding:0 7px;margin-right:8px}
.loopback .txt{writing-mode:vertical-rl;font-size:11px;color:var(--no);letter-spacing:1px}
```

⛔ **G.3 竖排回边文字禁塞公式**（`\(P_{t+1}\)` 之类）：KaTeX 渲染后会撑高被裁（真实翻车过）。回边文字用纯中文短语（如"↑ 产生下一代种群"），公式留给横排节点。

**G.5 对齐骨架（⛔ 三族通用，防"参差/错位/大小不一"——照抄，别手写 width）**

⛔⛔ **对齐要"治本(grid) + 兜底(标记自检)"双保险**：①**治本**——对齐必须在写 HTML 时用下面的骨架从结构上保证(grid+1fr/stretch)，不靠出图后补救；②**兜底**——给"本应对齐成一列/一行"的元素打 `data-mh-col="k"` / `data-mh-row="k"` 标记后，`--geom-check` 会**测量它们中轴坐标是否真对齐**(极差 >4px 判 FAIL、退出码1)，把手写 width/margin 造成的"差几像素错位"精确抓出来——这是 geom-check 新增的第 4 类检测（前 3 类：溢出/越界/重叠）。

```css
/* ① 一组并列节点(同一行或同一列)：必须放进同一个 grid 容器，自动等宽等高 */
.rowgrid{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:14px;align-items:stretch}
.colgrid{display:grid;grid-auto-flow:row;gap:12px;justify-items:stretch}
/* ② 多行多列矩阵：用 grid 显式列数，行列天然对齐(禁多个 flex 手排) */
.matrix{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;align-items:stretch;justify-items:stretch}
/* ③ 节点在 stretch 下自动等尺寸；文字多的靠内部换行，禁写不同 width 硬凑 */
.n{width:auto;min-width:0}          /* ⛔ 禁 width:120px 之类固定值；等宽交给 grid 的 1fr */
```

**三条硬规则（对应 D.1 ④，出图后眯眼再核一遍）**：
1. **并列必等尺寸**：任何"横排/竖排的一组同级节点"一律进 `grid` + `1fr`/`stretch`，绝不靠手写不同 `width`；文字多少不同就靠 `min-width:0` + 内部换行拉齐。
2. **行列必对齐**：多行多列一律 `display:grid`（`grid-template-columns:repeat(N,1fr)`），禁止多个 `flex` 行手排（行与行会错位）。
3. **边缘必成线**：各分区/各行左右边缘对齐成一条线；箭头接节点中轴（横排 `align-items:center`、竖排 `justify-items:center`）。做不到 = 没用 grid/stretch 在硬凑，回去改结构。
4. ⛔ **给对齐意图打标记（让 geom-check 兜底验证）**：主干/纵列上**每个应竖直对齐的节点 + 中间的竖箭头/连线**都加 `data-mh-col="1"`（同一列用同一个值，第二列用 `"2"`…）；**每个应水平对齐的同行节点**加 `data-mh-row="1"`。⛔ **只给"确实该对齐成一条线"的元素打**——错落设计、不同列的节点别打同一个值（否则会被误判错位）。竖箭头是无文字的 `div` 也照打，正好验证"箭头接在节点中轴"。打了标记后 `--geom-check` 会量它们中轴坐标：grid 锁死的组极差≈0-1px 直接过；手写 width/margin 挪出的错位会被抓成 FAIL。**标记不影响渲染观感**（`data-*` 是纯语义属性），只为让确定性自检生效。

<!-- data-mh 对齐标记示例：主干三节点+两箭头声明同一列，geom-check 验证中轴一致 -->
```html
<div class="colgrid">
  <div class="n" data-mh-col="1">① 数据预处理</div>
  <div class="v-arrow" data-mh-col="1"></div>   <!-- 竖箭头无文字也打，验证接中轴 -->
  <div class="n" data-mh-col="1">② 特征建模</div>
  <div class="v-arrow" data-mh-col="1"></div>
  <div class="n" data-mh-col="1">③ 求解验证</div>
</div>
```

⛔ **G 节收尾自检**：出图前确认——① 字体族对不对（A/C 衬线 / B 无衬线）② A 族有没有混进灰底/圆角>2px/副标题/阴影 ③ B 族有没有残留柔和阴影或满屏副标题 ④ **C 族有没有残留任何彩色**（`hsl(...)`/`--ac`/`--acbg` 都不该出现，焦点靠黑边+字重而非彩底；判定/分支/回边全黑）⑤ A/B 族的 `--ac`/`--acbg` 都由本篇 `H0` 代入、没写死示例色。有一条不符 = 风格族没落实，改。
