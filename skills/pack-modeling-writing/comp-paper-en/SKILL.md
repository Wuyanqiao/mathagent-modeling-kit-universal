---
name: comp-paper-en
description: "Mathematical modeling competition paper writing in English (MCM/ICM/APMCM). Generate complete LaTeX paper following COMAP format. Use when user says \"write MCM paper\", \"美赛论文\", \"English competition paper\"."
argument-hint: [competition-type]
---

# Competition Paper Writing (English)

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.
>
> **Change-Impact Sync & Optional Figures Rule**: (1) Whenever you modify any formula, parameter, result, figure, or section of an existing draft, immediately run `mma impact check --workspace .` (MCP `check_change_impact`) and synchronize Summary Sheet, nomenclature, tables, figure references, sensitivity analysis, and conclusions; (2) Only insert optional figures from `figures/_optional/` after the user previews and approves adopting them (`mma figure adopt-optional`).
>
> **Claim Traceability & Modeling Justification Protocol (Phase M2 / M4)**: (1) Cite `DECISION_LOG.md` when explaining why the chosen model outperformed rejected candidates, and cite `figures/problem_*_arena.json` + `EXPERIMENT_LEDGER.jsonl` for Baseline-vs-Improved quantitative tables; (2) Generate `CLAIM_TRACE.md` (table with `claim_id | section | claimed_value | run_id | result_key | note`) anchoring every key quantitative claim in the Summary Sheet and body to its exact experiment `run_id` and result JSON key, and ensure all `L2` citations and `L4` sensitivity tests in `PARAMETER_SOURCES.json` are verified; (3) Run `mma verify claims --workspace .` (hard blocking in regular mode, WARN in `fast_mode`) and `mma eval run --workspace .` (100-point ModelingJudge) before final delivery.

Write a competition paper: **$ARGUMENTS**

**Deepen the solver narrative, not the formulation by default**: after the mathematical model is fixed, read `_utils/solver_procedure_writing.md` and write the actual method choice, update/recurrence or scoring relation, execution order, stopping/rollback rule, result provenance, and independent verification. Do not replace this with generic algorithm exposition, a fixed word count, or invented numerical evidence.

## ⚡ Fast-mode detection (run first)

```bash
FAST_MODE=0
grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
echo "FAST_MODE=$FAST_MODE"
```

**If `FAST_MODE=1` (speed priority):** still MUST produce a complete paper (all chapters present, every sub-problem covered, figures embedded per manifest, report actual pages against the contest submission reference, cite real data — no fabrication, pass output verification), but **SKIP**: line-by-line figure-text number consistency re-checks, source-traceback audits, and repeated polish/rewrite for minor issues. Write it once, complete in structure and content. **If `FAST_MODE=0` (default):** run all consistency checks as usual.

## Constants

- **COMPETITION** — Default `mcm`. From Additional Parameters.
- **SUBMISSION_PAGE_REFERENCE** — Only for the final rendered delivery report; never a body length target or gate. Legacy MAX_PAGES metadata is not a writing target. MCM/ICM writes tight toward its 25-page reference (see *MCM/ICM length*); it is still not a gate.
- **CUSTOM_REQUIREMENTS**

## Inputs

1. PROBLEM_ANALYSIS.md, MODELING_REPORT.md, RESULTS.md
2. figures/, code/
3. Optional FIGURE_REPORT.md / FIGURE_HTML_REPORT.md as an index only; verify directions and numbers against JSON/tables

## Load shared rules

Read `_utils/quality_gate_contract.md` first. Its evidence-based severity and stage ownership override legacy hard word/count quotas; retain writing guidance without running final export checks early.

```bash
cat _utils/writing_rules.md 2>/dev/null || cat skills/shared-scripts/writing_rules.md
cat _utils/competition_paper_rules.md 2>/dev/null || cat skills/shared-scripts/competition_paper_rules.md
cat _utils/modeling_paper_contract.md 2>/dev/null || cat skills/shared-scripts/modeling_paper_contract.md
cat _utils/abstract_writing_contract.md 2>/dev/null || cat skills/shared-scripts/abstract_writing_contract.md
```

## MCM/ICM Paper Structure

Competition papers do **not** generate a Table of Contents in this product — **except MCM/ICM**
(`- template: comp_mcm` in CLAUDE.md), whose official statement lists "One-page Summary Sheet. Table of
Contents. Your complete solution. … References list. AI Use Report" inside "no more than 25 total pages".
The MCM template therefore keeps `{\setlength{\parskip}{0pt}\tableofcontents}` right after `\maketitle`:
one page, counted toward the 25. Do not remove it. Build an adaptive
section sequence from the problem dependency chain: summary → concise problem framing → necessary
assumptions/notation → content-named model chapters → model-specific or cross-model validation →
conclusions/evaluation → references → appendix. These are semantic slots, not mandatory chapter names.

## MCM/ICM length (only when CLAUDE.md has `- template: comp_mcm`)

```bash
MCM=0; cat CLAUDE.md 2>/dev/null | tr -d '\r' | grep -qxF -- '- template: comp_mcm' && MCM=1; echo "MCM=$MCM"
```

When `MCM=1`, the official statement allows "no more than 25 total pages" before the AI Use Report
(Summary Sheet, contents, body, the memo/letter/guide the problem asks for, references and appendices
all count; there is no minimum). Treat 25 pages as the **reference to write toward, not a gate**: keep
everything the paper needs, and keep it tight. Nothing is deleted to reach the number; the compile step
reports the exact count (`_utils/mcm_page_budget.py`) for the team.

- Everything that belongs stays: every planned figure and table embedded with its lead-in and
  interpretation, every sub-problem answered, the memo/letter complete, references and appendix present.
- The memo/letter/guide the problem asks for keeps the 12-pt body size and the running header (COMAP asks for
  12-pt type and the team number and page number on every page; the template's `memo` environment keeps both).
  Fit it into the length the problem allows by tightening the wording, never with `\small`, `\footnotesize`,
  `\scriptsize`, `\tiny` or `\fontsize`: the source check below fails on them.
- No AI use report: this product does not write a "Report on Use of AI" / "AI Use Report" section. Do not add
  one anywhere in the paper; the team writes its own if it needs one.
- Write tight: one interpretation paragraph per figure instead of restating its caption; literature
  review only as far as it motivates the model; state each assumption and method once; no padding or
  repeated summaries between chapters.
- Code appendix: the key algorithm code (core model and solver routines), not whole source files,
  solver logs or data dumps; the complete code stays in `code/`.
- Never shrink figures (keep the `fig_include_size.py` widths), fonts, margins or line spacing.
- Rough planning guide: summary 1 page, contents 1 page, body about 19–20 pages, memo/letter as asked,
  references about 1 page, appendix a few pages.

## ⛔⛔⛔ Output Contract (highest priority)

**Mandatory output depends on `params.output_format`**:

- **PDF mode**: `paper/main.tex` (≥ 5KB) + `paper/sections/*.tex` + `paper/references.bib`
- **docx mode**: `paper/main.md` (single file, ≥ 5KB). Do NOT create `paper/main.tex`

⛔ **MUST run output verification before ending the step**:
```bash
MODE=$(grep -q "Word（.docx）\|docx mode" CLAUDE.md 2>/dev/null && echo docx || echo pdf)
PASS=true
if [ "$MODE" = "docx" ]; then
    [ -f paper/main.md ] && SZ=$(wc -c < paper/main.md) || SZ=0
    [ "$SZ" -ge 5120 ] && echo "✅ paper/main.md ($SZ)" || { echo "❌ paper/main.md missing"; PASS=false; }
else
    [ -f paper/main.tex ] && SZ=$(wc -c < paper/main.tex) || SZ=0
    [ "$SZ" -ge 5120 ] && echo "✅ paper/main.tex ($SZ)" || { echo "❌ paper/main.tex missing"; PASS=false; }
    SECT_COUNT=$(ls paper/sections/*.tex 2>/dev/null | wc -l)
    [ "$SECT_COUNT" -ge 3 ] && echo "✅ sections ($SECT_COUNT)" || { echo "❌ too few sections"; PASS=false; }
fi
[ "$PASS" != true ] && echo "⛔ Output verification FAILED — must complete before ending"
```

## Workflow

### Step 0: Backup + resume check

Back up existing `paper/`. Check for incomplete sections:
```bash
echo "=== Resume check ==="
if [ -d "paper/sections" ]; then
    for f in paper/sections/*.tex; do
        [ -f "$f" ] || continue
        chars=$(wc -c < "$f")
        [ "$chars" -lt 500 ] && echo "⚠ Placeholder: $(basename $f) ($chars chars)" || echo "✅ Complete: $(basename $f) ($chars chars)"
    done
fi
```
Resume: only write placeholder sections, skip completed ones (>2000 chars). Save each section immediately. If approaching output limit, create `% [PLACEHOLDER]` files.

### Step 1: Select template

```bash
mkdir -p paper/sections
TMPL_BASE="_templates"
[ -d "$TMPL_BASE" ] || TMPL_BASE="templates"

# Decide by the exact workspace template line first: a loose "mcm" match also hits comp_apmcm
# (and comp_cumcm), which then inherited the MCM-only contents page and length rules.
TPL=$(cat CLAUDE.md 2>/dev/null | tr -d '\r' | sed -n 's/^- template: *\([A-Za-z0-9_]*\) *$/\1/p' | head -1)
if [ "$TPL" = "comp_mcm" ] || { [ -z "$TPL" ] && echo "$ARGUMENTS" | grep -qiE "(^|[^a-z])(mcm|icm)([^a-z]|$)" && ! echo "$ARGUMENTS" | grep -qi "apmcm"; }; then
    echo "Using MCM template"
    cp "$TMPL_BASE/mcm/"* paper/ 2>/dev/null
    # Summary Sheet 的 Problem Chosen 跟本题题号走（模板默认 A）
    PID=$(tr -d '\r' < CLAUDE.md | sed -n 's/^- problem_id: *\([A-Fa-f]\) *$/\1/p' | head -1 | tr 'a-f' 'A-F')
    [ -n "$PID" ] && [ -f paper/main.tex ] && sed -i "s/problem = [A-F]/problem = $PID/" paper/main.tex && echo "Problem Chosen = $PID"
elif [ "$TPL" = "comp_apmcm" ] || echo "$ARGUMENTS" | grep -qi "apmcm\|APMCM\|亚太" || grep -qi "apmcm" CLAUDE.md 2>/dev/null; then
    echo "Using APMCM template"
    cp "$TMPL_BASE/apmcm/"* paper/ 2>/dev/null
else
    echo "Using default English template"
    cp "$TMPL_BASE/default/"* paper/ 2>/dev/null
fi
[ -f paper/main.tex ] && echo "Template copied: $(wc -l < paper/main.tex) lines" || echo "ERROR: template not found!"
```

MCM/ICM uses `mcmthesis.cls` (included in template folder). APMCM uses article class.

**⛔ Do not write main.tex from scratch** — copy the template and only replace placeholders. The template handles fonts, margins, headers, and formatting.

### Step 2: Figure inventory

Before writing any section, build a complete inventory of available figures:

```bash
echo "=== Available PDF figures ==="
ls -la figures/*.pdf 2>/dev/null || echo "No PDF figures found"
echo ""
echo "=== Available table files (PDF mode: .tex / Word mode: .md) ==="
ls -la figures/TABLE_*.tex figures/TABLE_*.md 2>/dev/null || echo "No TABLE files found"
echo ""
echo "=== latex_includes.tex content (figure→PDF mapping) ==="
cat figures/latex_includes.tex 2>/dev/null || echo "No latex_includes.tex"
echo ""
echo "=== TikZ geometry/algorithm/architecture diagrams ==="
# TikZ generated by paper-figure-drawio as figures/tikz_diagrams.tex → compiled to figures/tikz_diagrams.pdf
# (legacy name tikz_architecture_examples.tex also accepted). Their \includegraphics blocks are in latex_includes.tex.
ls figures/tikz_*.pdf 2>/dev/null && echo "→ TikZ present, must embed" || echo "No TikZ diagrams"
```

**⛔ MANDATORY: Build a FIGURE EMBEDDING PLAN before writing any section:**
```
FIGURE EMBEDDING PLAN:
1. fig_p1_result.pdf → Problem 1 section → caption: "Figure X: ..."
2. fig_p2_result.pdf → Problem 2 section → caption: "Figure X: ..."
3. TABLE_comparison.tex → Results section → caption: "Table X: ..."
4. tikz_diagrams.pdf (geometry/algorithm/architecture TikZ, from latex_includes.tex) → Introduction/Model section
```

**Rules:**
- **⛔ Must use figure blocks from `latex_includes.tex`**, not write `\includegraphics` from scratch
- **⛔⛔ NEVER change the `width`/`height` in `\includegraphics`**: they are computed by `fig_include_size.py` from each figure's **real aspect ratio** (wide figures widened, tall ones narrowed). Copy verbatim. If you rewrite a tall flow-chart to `width=0.85\textwidth,height=0.9\textheight`, it will be stretched to **fill the whole page** (the root cause of past "flowchart too big" issues). Change only the caption; leave the size untouched.
- **⛔ TikZ diagrams must be embedded**: every `\begin{figure}` block in `latex_includes.tex` that references `tikz_diagrams.pdf` / `tikz_*.pdf` must be copied into a section — do not miss any
- **⛔ Image paths must be `../figures/xxx.pdf`**
- Only embed figures whose PDF files actually exist
- **⛔ MCM AI-rendered figures** (CLAUDE.md has the exact line `- template: comp_mcm` and `_mcm_ai/adopted/<name>` exists)：
  - Keep the caption from `latex_includes.tex` verbatim: it says what the figure shows, nothing about how it was drawn.
  - Do not mention AI rendering or the image model anywhere in the paper: no "AI-rendered" note in captions, no sentence saying an image model drew a figure, no reference entry or citation for the image model. Introduce these figures like any other figure.
  - `_mcm_ai/AI_USE_IMAGES.md` holds the verbatim prompts for the team, in case it writes its own AI use report. Do not paste it into the paper and do not write a Report on Use of AI from it.

**⛔⛔⛔ DrawIO figure embedding (most commonly missed — check each one):**

DrawIO figures (roadmap, flow charts, pipeline diagrams) are appended at the **end** of `latex_includes.tex` by the paper-figure-drawio step. You MUST embed them:

| DrawIO figure type | Embed location | Section file |
|-------------------|---------------|-------------|
| Technical roadmap (fig_roadmap) | Where the overall modeling route is first explained | The actual content section (template filename may change) |
| Sub-problem flow chart (fig_flow_q1/q2/q3)<br>⛔ **OFF by default** — if it is not in `latex_includes.tex`, skip it; never reference it out of thin air | Where the corresponding model is first built, preceded by 2-3 sentences introducing the solving approach and main steps | The actual model section; no `problem1.tex` requirement |
| Data pipeline (fig_pipeline) | Data preprocessing section | Data/method section |
| TikZ geometry/algorithm (tikz_diagrams.pdf) | Geometry → relevant sub-problem section; algorithm flow → Model Construction subsection | Sub-problem/Model section |

**⛔⛔ HARD RULE: each sub-problem flow chart must stay beside the model it explains — never pile all of them into one overview section.**
Filenames do not matter. Each flow chart needs nearby model-specific lead-in and interpretation, and one file must not stack several large flow charts without substantive text between them.

**After writing all sections, verify DrawIO/TikZ figures are embedded:**
```bash
echo "=== DrawIO/TikZ embedding check ==="
for pdf in figures/fig_roadmap.pdf figures/fig_flow_*.pdf figures/fig_pipeline*.pdf figures/fig_framework*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    grep -rq "$bn" paper/sections/*.tex paper/main.tex 2>/dev/null && echo "✅ $bn embedded" || echo "❌ $bn NOT embedded — fix now!"
done
# ⛔ TikZ check by PDF filename (most reliable)
for tpdf in figures/tikz_diagrams.pdf figures/tikz_diagrams_*.pdf figures/tikz_*.pdf; do
    [ -f "$tpdf" ] || continue
    tbn=$(basename "$tpdf")
    grep -rq "$tbn" paper/sections/*.tex paper/main.tex 2>/dev/null && echo "✅ TikZ $tbn embedded" || echo "❌ TikZ $tbn NOT embedded — fix now!"
done
# ⛔ Filename-independent stacking check.
for _section_tex in paper/sections/*.tex; do
    [ -f "$_section_tex" ] || continue
    _flow_count=$(grep -oE 'fig_flow_q[0-9]+' "$_section_tex" 2>/dev/null | sort -u | wc -l)
    [ "$_flow_count" -lt 2 ] || echo "❌ $_section_tex contains $_flow_count sub-problem flow charts; move each beside its model"
done
```

Also scan `figures/*.tex` for all `\begin{figure}` / `\begin{table}` blocks with their `\label{}`. After writing, verify all embedded:
```bash
grep -oh '\\label{[^}]*}' figures/*.tex 2>/dev/null | sort -u > _tmp/all_fig_labels.txt
grep -oh '\\label{[^}]*}' paper/sections/*.tex paper/main.tex 2>/dev/null | sort -u > _tmp/embedded_labels.txt
comm -23 _tmp/all_fig_labels.txt _tmp/embedded_labels.txt  # should be empty
```

Follow interleaving and embedding rules from `_utils/writing_rules.md`.

**⛔ Figure-text interleaving hard rules (every section must follow):**
- **Float specifiers (pin figures in place)**: figures use `\begin{figure}[H]`; tables use `\begin{table}[H]` (both in place). `[H]` pins each figure directly under the paragraph that introduces it, so figures never float away and — crucially — **multiple figures can never stack together on one page** (the stacking problem `[htbp]` used to cause). The template still loads `\usepackage[section]{placeins}` (`\FloatBarrier` at each section end) as a safety net for any residual floating body. Trade-off: on the rare occasion a figure is nearly full-page-tall and lands near the page bottom, `[H]` leaves whitespace above it — but figures are already height-capped at `0.9\textheight` and the writing rules force text before and after every figure, so this is rare and far less harmful than illegible stacked figures. ⛔ Do NOT give tables `[htbp]`: floating pushes them to the section end, leaving half a blank page above the table (symbol/notation tables are the usual victims); short tables use `[H]`, long tables use `\begin{longtable}`. Pseudocode keeps `\begin{algorithm}[H]`.
- **⛔⛔ Figures must be drawn out by the argument, not stamped with a template sentence (hard rule)**: embed every figure in the prose so the argument itself leads into it — the reader reaches this point and naturally needs to see this figure. The one test that matters: **it reads as a smooth narrative, not as one label slapped on each figure in turn.**
  - **✅ Three goals to reach (goals, NOT a sentence template, and NOT a fixed structure to copy for every figure)**: make the reader understand (1) what this figure shows, (2) what earlier point it follows from, (3) what conclusion it supports. How you weave these into the paragraph — in what order, in what sentence structure — is up to you as the prose dictates: state the conclusion then show the figure as evidence, or describe the phenomenon then bring in the figure to explain it. **What varies is HOW you write (structure, entry angle, order); what does NOT vary is HOW DEEP you go.**
  - **⛔⛔ Depth floor for post-figure analysis (hard rule, the second core problem being fixed here)**: the discussion around each figure must **never be dispatched in a single sentence** (e.g. "See Fig. 24: the inbound spiral, two arcs, and outbound spiral join smoothly at the tangent points" — a lone sentence like this is a failure). Each figure's prose (lead-in + follow-up combined) **must land all three of the following, none omissible**: (1) **concrete numbers** — the key figures read off the plot (max radius 4.229 m, 7.59% shorter, peak 1.72 m/s), not a vague "clear trend"; (2) **comparison or trend** — against a baseline / other scheme / the previous sub-problem, or how a quantity varies along some axis; (3) **inference or linkage** — what this figure proves, what bottleneck it exposes, which next step it leads into. If you cannot do all three, the figure adds nothing to the argument and should not be included.
    - **❌ Perfunctory anti-example (the current failure mode, forbidden)**: "The arc-length optimization and comparison are shown in Fig. 25: multiple starts converge to the same optimal neighborhood, and the optimum stays below the baseline." — one sentence, no numbers, no quantified comparison, cut off abruptly.
    - **✅ Benchmark example (the fullness to emulate)**: "Fig. 15 shows the collision radius decreasing strictly monotonically as the pitch grows: as the pitch rises from 0.4 m to 0.55 m, the collision radius falls from 7.04 m to 2.289 m; the intersection of the data points with the R_t = 4.5 m threshold line lands exactly at the critical pitch p_min = 0.448 m, with the left side unable to spiral in and the right side able to. The moderate slope near the intersection indicates that the critical-pitch inversion is stable and the bisection is well-conditioned." — numbers, monotonic trend, threshold crossing, and a stability inference all present, in natural non-formulaic prose.
  - **⛔⛔ No formulaic sentence patterns (the core problem being fixed here)**: never write every figure with the same skeleton, especially the "[figure type] (Fig. N) + verb + one-line conclusion" opener (e.g. "The waterfall chart (Fig. 33) decomposes…", "The radar chart (Fig. 34) compares…", "The heatmap (Fig. 35) shows…" — several figures in a row opening this way is a failure). **For adjacent figures and figures in the same section, vary the entry angle and sentence structure**: lead from the prior conclusion, from the question being answered, from an anomaly visible in the figure, or fold the figure into an argument already in flow without a dedicated opening sentence. Write like a good paper, not like issuing an identically-formatted caption card for each figure.
  - **✅ Figure numbers MUST be cited explicitly (academic norm, fully compatible with "no formulaic patterns")**: every figure must be named in the prose ("Fig. N") so the reader can map the paragraph to the exact figure — this is a hard requirement; do not drop figure numbers just to avoid templating. **What varies is the citation's sentence structure and position, not whether you cite.** Rotate among these entry styles, and don't use the same one for two adjacent figures: sentence-start ("In the pipeline of Fig. 3, the third stage…"), mid-sentence parenthetical ("…this premise holds (see Fig. 2): propagation and text intensity…"), verb-led ("Observing the three curves in Fig. 4, the difference concentrates in…"), figure-as-subject ("Fig. 5 compares the proposed method against the baseline…", **used at most once per section, never as the default opener; two adjacent figures both opening with "Fig. N…" is an outright violation**), or post-hoc confirmation ("…this conclusion is confirmed in Fig. 6."). The number must always appear — just don't open every figure with the one "Fig. N + verb + one-line conclusion" pattern.
  - **⛔ No boilerplate placeholders**: sentences like "as shown in Fig. X", "the figure below shows the results", "Fig. X is the flowchart" carry no real information and would hold true for any figure — they count as nothing. If you cannot say what is unique about this figure and why it matters to the argument, the figure adds nothing and should not be included ("if it's not useful, better not to include it").
  - **⛔ Define jargon and internal codes in plain words at first use**: any specialized term, pipeline code, or variable shorthand (e.g. C4, blend, ridge distribution, weakly-supervised self-consistency upper bound) must first be explained in one plain sentence — what it is / what it measures — before being used. Never drop raw internal pipeline codes or working names into the prose; the paper is written for reviewers, not for the pipeline.
  - **⛔ Keep captions SHORT — a label (body ≤14 words, excluding the "Figure N" number)**: `\caption{}` holds only a short noun phrase naming what the figure is; criteria, parameters, axis meanings, and conclusions go into the prose, not the caption (long ones wrap to ugly multi-line blocks). Anti-example `\caption{Coverage-radius geometry: station as center, R=3km coverage circle, dispatch distance and response-time criterion}` → short form `\caption{Station coverage-radius geometry}`. See the caption-length rule in `_utils/writing_rules.md`; the compile step scans caption length and flags overruns.
- Every figure/table must also be followed by ≥5 lines of analysis text (data interpretation + comparison + conclusion) before the next figure
- Absolutely no consecutive `\begin{figure}...\end{figure}` environments with no prose paragraph between them; if two figures must appear back-to-back, write a transition paragraph explaining their logical relationship
- **⛔ Logic diagrams (flowchart / architecture / roadmap / pipeline / framework / TikZ geometry·algorithm·architecture sketches) must occupy their own `figure` — never place two side-by-side.** They rely on legible node text and connectors; shrinking to half text-width makes them illegible, and they are not same-axes trend comparisons so side-by-side yields no information gain. Even two related flowcharts go in separate figures with a transition paragraph between. (Data-result figures may still be combined via a single matplotlib-composed PDF, per the width rule below.)
- **🟡 Not every data figure should be paired — single-column by default, whitespace is the trigger**: data-result figures default to one-per-row; only pair two into a 2-panel when they are **same-kind/comparable** (e.g. two variables' distributions, same-kind curves for two scenarios) **and** each alone would fill only half a page, leaving over half a page of whitespace after its text. Unrelated figures stay single-column even if sparse — never pair just to fill the page (see `_utils/writing_rules.md` rule 4, decision step 3.5).
- Use `\includegraphics[width=0.85\textwidth,keepaspectratio]` (width-driven, let height auto-scale). ⛔ Do NOT add a small `height=0.38\textheight` cap — with `keepaspectratio`, a height cap can only **shrink** the figure: near-square or tall figures (heatmaps, radar charts, forest plots, confusion matrices, stacked subplots, flowcharts) get clamped to ~half text-width and look tiny. Only add `height=0.9\textheight` as an overflow guard when a single figure is genuinely near a full page tall

### Step 2.5: Pre-fetch verified reference pool

**⛔ MUST complete before writing any \citep{} in Step 3.**

```bash
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
mkdir -p _tmp
# Search for real papers in your topic areas (adapt queries to your paper)
# Example:
#   $PYTHON "$SCHOLAR_SCRIPT" bibtex "your core method keywords" --max 5
#   $PYTHON "$SCHOLAR_SCRIPT" bibtex "your research domain keywords" --max 5
```

Create `_tmp/_verified_refs.txt` with verified papers. Only cite papers from this pool when writing. Search and verify before adding new citations.

**Fallback**: If `scholar_fetch.py` returns no results or `match_label="low"` for a topic, use WebSearch to find the paper on Google Scholar / Semantic Scholar website, then manually verify title + authors + year before adding to the pool.

### Step 3: Write each section

**⛔ CRITICAL: Do NOT write the Summary Sheet now.** Skip Section 0 entirely. Write a placeholder `[Summary Sheet — fill in Step 4.6 after all chapters are complete]` in the Summary Sheet position. The Summary Sheet MUST be written LAST (after Step 4.5) because it needs specific numerical results from all chapters. Writing it first = making up numbers.

Come back to fill the Summary Sheet in Step 4.6, after all body chapters are complete. At that point, read `RESULTS.md` and all section .tex files to extract the actual numbers.

**⛔ The template section files are a safe starter skeleton, not a mandatory chapter order.**
Rename/add `paper/sections/*.tex` around the actual models and update `paper/main.tex` `\input{}` lines
accordingly. Keep the document class, contest cover/summary, anonymity and page settings unchanged;
do not leave an empty section referenced by `main.tex`.

**⛔ Before writing each section, read MODELING_REPORT.md and RESULTS.md** for exact numbers and formulas.
**Which number wins:** the per-problem `figures/problem_*_results.json` (and the summary `figures/all_results.json`). The `RESULTS_KEYS` block at the end of RESULTS.md is generated from those JSON files and can be quoted directly. If RESULTS.md prose disagrees with the JSON, write the JSON value and record the conflict in `UPSTREAM_ISSUES.md`; this step does not edit RESULTS.md or the JSON. `python _utils/results_consistency_check.py` exiting 1 means the upstream results already disagree with each other.

**⛔ Cross-chapter context + figure-data binding (prevents the "two-layers" disconnect):**
- **After finishing each section**, append a 3-5 line card to `_writing_context.md` in the workspace root (core claim / key numbers / newly defined symbols & terms / figures discussed); **`cat _writing_context.md` before writing the next section** to carry forward prior conclusions, reuse defined terms (don't redefine), and keep every metric's number consistent — see `<chapter_context_card>` in `_utils/writing_rules.md`.
- **Before writing the analysis for any figure/table**, follow `<figure_data_binding>`: identify *what quantity the figure plots* from FIGURE_MANIFEST/latex_includes → locate its real values in `RESULTS.md`/`figures/all_results.json` → use only those real numbers. **Never guess numbers from the plot's shape/position, never fabricate coordinates.**

**⛔ No `\begin{itemize}` or `\begin{enumerate}` in body text** — use flowing prose. Inline numbering "(1)...(2)..." is acceptable.

<exemplar_depth>
#### Writing depth reference

**Content-driven paper (no body page or word allocation; MCM/ICM additionally writes tight toward its 25-page reference, see above)**:
- Summary Sheet (1p): 300-400 words, aim for 330-380 before rendering, self-contained with specific numerical results, naturally full but never spilling. Structure: problem statement (1-2 sentences) → method (2-3 sentences) → key results (3-4 sentences with numbers) → conclusion (1-2 sentences)
- Introduction: relevant problem context, literature and approach overview
- Assumptions: normally 4-5 necessary real-world simplifications (never more than 6), each with one concise justification. Use short numeric labels. Parameter ranges, solver/Pareto choices, results, and internal switches/audit language belong in their respective sections, not here.
- Notations: heading, one short lead-in sentence and a non-floating core-symbol table. No closing summary or constraint explanation.
- Each sub-problem: theory, variables, essential equations, actual solution, results and evidence-based interpretation. Display core mathematics or reference a real shared equation; upstream inline relations count too. Recover omitted definitions from the actual implementation, never invented models.
- Sensitivity: relevant parameters supported by actual experiments and interpretation
- Model evaluation: concrete strengths, honest limitations and applicability
- References and appendix: only relevant cited sources and supporting detail

Apply `_utils/modeling_paper_contract.md` before placing figures; figure count and prose length cannot replace a mathematical model. The one-page summary requirement is separate.
</exemplar_depth>

After each chapter, check chars:
```bash
chars=$(wc -c < "paper/sections/current_chapter.tex")
echo "Current chapter: $chars chars"
# English LaTeX ≈ 2000-2500 chars/page
# If sub-problem chapter expected 4 pages but only 4000 chars (~2 pages), expand immediately
# MCM/ICM: expand with substance only (derivation, evidence, interpretation), never with repetition
```

**Expansion strategies** (not padding — substantive content):
- Formula without derivation → add step-by-step derivation with physical meaning
- Result with only "as shown in Table X" → add 2-3 paragraphs (what numbers mean, comparison with expectations, why this result makes sense)
- Algorithm shown only as pseudocode → replace body padding with method-choice rationale, key implementation decisions, and evidence that the solution is credible; move line-by-line steps, complexity, and full parameters to the appendix

**Summary Sheet** is the most important page — invest the most effort here. Must be self-contained, one page, ≥300 words, with quantitative results.

**Each core model chapter must close the loop** from formulation to solution, real results, and validation; these may be merged or split according to the problem's dependency chain.

#### ⛔⛔ Optimization / programming models: state decision variables, objective, and constraints in separate blocks

**When this applies**: the model contains `\min` / `\max`, or the problem asks for something optimal
(minimum cost, maximum coverage, siting, assignment, scheduling, routing, blending). **Does not apply**
to statistical modeling (index systems / DEA / PCA / regression / forecasting) — those follow the
"theoretical basis → formulas → parameters" order above.

> The three elements of an optimization problem are **decision variables, objective function, and
> constraints**. Strong papers usually expose them in that recognition order; the hard requirement is
> that each element is clearly distinguishable. Melting them into one blob of formulas is the fastest
> way for a judge to conclude you never worked out what you were deciding.

**Decision variables → objective → constraints → domains is the preferred reading order, not a mandatory set of subsections.** Complex models need separate blocks; a small model may use one paragraph and one aligned display.

**⛔ Subsection titles inside a sub-problem chapter must name the model.** Optimization chapters
slide into placeholder titles that tell a judge nothing while skimming:

| ❌ Placeholder | ✅ Informative |
|---|---|
| Model Formulation | A 0-1 Integer Programming Model for Service-Station Siting |
| Model Solution | Branch-and-Cut Solution and the Optimal Siting Plan |
| Sensitivity Analysis (as a subsection inside a sub-problem) | Effect of the Budget Cap on the Number of Stations Opened |

⛔ The table only says that titles must carry information; it does not prescribe chapter numbers.
Restatement, sensitivity, and evaluation are available semantic roles, not mandatory verbatim chapter
names. Keep them separate only when the content and dependency chain justify a separate chapter.

**① Decision variables** — state five things: **symbol, meaning, type, index range, and why that type**.
Binary variables must be written as a piecewise definition spelling out what each value means in the
real problem; never just `$y_j \in \{0,1\}$`:

```latex
Let $x_{ij}$ indicate whether demand point $i$ is assigned to station $j$. Assignment either holds
or it does not — there is no partial assignment — so $x_{ij}$ is binary:
\begin{equation}
x_{ij}=\begin{cases}
1, & \text{demand point } i \text{ is served by station } j,\\
0, & \text{otherwise},
\end{cases}\qquad i=1,\dots,m;\ j=1,\dots,n
\end{equation}
```

⛔ **Never skip the type justification**: why integer (people/vehicles are indivisible), why binary
(open or not, no middle state), why continuous (an arbitrarily divisible flow or ratio). Writing
"$x_j$ is an integer" with no reason reads as not having thought it through.

**② Objective function** — its own display equation, immediately followed by one sentence on where
the objective comes from (quote the problem statement; keep it consistent with the objective-traceability
table in `MODELING_REPORT.md`):

```latex
The problem requires "minimizing total construction and operating cost while covering every demand
point", so total cost is minimized:
\begin{equation}
\min\ Z=\sum_{j=1}^{n} f_j y_j+\sum_{i=1}^{m}\sum_{j=1}^{n} c_{ij} d_i x_{ij}
\end{equation}
where the first term is the fixed construction cost of the stations and the second is transport cost.
```

For multi-objective models, state how the objectives are combined (weighting / lexicographic / Pareto),
how the weights were set, and how units were normalized.

**③ Constraints** — introduce with `s.t.`, list them vertically, **number each one, and give every
constraint its real-world meaning**:

```latex
\begin{equation}
\begin{aligned}
\text{s.t.}\quad
& \sum_{j=1}^{n} x_{ij}=1, && i=1,\dots,m\\
& \sum_{i=1}^{m} d_i x_{ij}\le Q_j y_j, && j=1,\dots,n\\
& x_{ij}\le y_j, && \forall i,j
\end{aligned}
\end{equation}
```
Then explain: the first line forces every demand point to be served by exactly one station
(the problem forbids split deliveries); the second caps the demand assigned to station $j$ at its
capacity $Q_j$; the third prevents assigning demand to a station that was never opened.

⛔ Formulas with no accompanying meaning leave the judge unable to tell whether you missed a
constraint — this is the single most common deduction.

**Constraint-type checklist (for finding gaps, not a requirement to have all of them)**: demand
coverage / budget or resource cap / per-site capacity / fixed total / at-most-or-at-least-k /
mutual exclusion / logical linking (big-M) / time windows / flow balance / degree constraints and
subtour elimination.

⛔ **Linearization tricks must be explained.** For big-M, piecewise linearization, absolute-value
conversion, or turning a `max` into constraints, say what the nonlinear form was and why the
rewrite is equivalent. Example: $x_j\le My_j$ forces $y_j=1$ whenever $x_j>0$, which turns the
fixed cost $f_jy_j$ — incurred only when the station opens — into a linear term. Justify the
magnitude of $M$ (derive it from a data upper bound; do not write 99999).

**④ Variable domains + model classification** — list non-negativity / integrality / bounds on their
own line, then add a paragraph stating the problem class (LP / ILP / MILP / NLP / multi-objective /
dynamic programming), **the size** (number of variables and constraints, computed from the index
ranges), and **why this solution method** (exact solver vs. heuristic; if heuristic, why an exact
solve is not viable — NP-hardness, size blow-up).

**⛔ Anti-pattern** (the judge cannot tell what you are deciding):

```latex
We build the optimization model $\min\sum c_{ij}x_{ij}+\sum f_jy_j$ subject to
$\sum_j x_{ij}=1$, $\sum_i d_ix_{ij}\le Q_j$, $x_{ij},y_j\in\{0,1\}$, and solve it with Gurobi.
```
Problems: none of $x_{ij}$, $y_j$, $c_{ij}$, $f_j$, $Q_j$ is defined; no reason given for binary;
neither constraint is tied to a sentence in the problem statement; no model class or size;
"solve it with Gurobi" never says why an exact solve is possible.

**⛔ Consistency with upstream**: the three elements must match `MODELING_REPORT.md` — the objective
must appear in its objective/constraint traceability table, and the number of constraints must not
fall below the key constraints registered during modeling. Do not invent a constraint that modeling
never had, and do not quietly drop one that it did.

#### ⛔⛔ Solution section: argue why the solution is credible, do not recount how the algorithm works

A modeling-contest paper is judged on the **model** and the **solution**, not on algorithm exposition.
Judges care whether the model is right and whether the solution can be trusted — not whether you can
explain the textbook history of a genetic algorithm. Keep generic background short, but preserve
the actual problem's discretization, initialization, coupling, event conditions and stopping rule.
For mechanism/geometry models follow `_utils/mechanism_derivation_writing.md`; pure optimization
needs variables, objective, constraints and solution evidence, not an unrelated mechanics proof.

| Write this (the bulk of the section) | Not this (textbook material, one clause at most) |
|---|---|
| Why this solution method (size / NP-hardness / whether an exact solve is viable) | How GA selection, crossover, and mutation operate |
| Evidence the solution is credible: cross-validation across methods, comparison against a bound, constraint checks | Derivation of the Metropolis criterion in SA |
| Key implementation choices and their rationale (decomposition, linearization, seeding) | Line-by-line pseudocode, $O(n^2)$ derivations |
| How tight the constraints are at the solution (which is near-active, how much slack) | History and literature of the algorithm family |

**What must come across — how you arrange it, and whether it needs a section of its own, is
determined by the problem:**

- why this solution method (size, NP-hardness, whether an exact solve is viable)
- key implementation choices and their basis (decomposition, linearization, multi-start seeding)
- **evidence the solution is credible**: whether independently-motivated methods agree (and the
  relative spread), comparison against a bound or a no-action baseline, constraint-by-constraint
  verification, which constraint is nearest to active and how much slack remains

⛔ **Do not impose a fixed section name or a fixed number of points.** Some problems need a single
paragraph (small model, stock solver returns the answer); others warrant a section of their own
(cross-validation, bound arguments, and constraint checks all carrying real content). The only test
is whether a reader ends up convinced the solution is right. A modeling paper is judged on being
concise and substantive — an empty section heading is worse than no heading.

Do not use a word-count ratio to remove essential derivation or problem-specific solution steps.

⛔ **Do not add pseudocode or complexity analysis to pad length** — that is a CS-paper convention.
Full code and parameter inventories can go in the appendix. The body must still explain the actual
numerical update, relevant step size/tolerance, event handling and termination condition; a generic
"parameters in Appendix X" sentence does not replace them.

⛔ **Honesty boundary**: an analytic or relaxation bound **is not a feasible solution**. The gap
between it and the optimum only confirms the optimum is not anomalously low — it **must not** be
presented as remaining room for improvement.

⛔ **Fill genuine gaps in formulation, problem-specific solution and credibility, not textbook padding.**
When a section is thin, add: justification of each assumption, refinement of definitions, comparison
against baselines and expectations, sensitivity and robustness, constraint-tightness analysis, and
the operational meaning of the conclusions. Keep the complete logical chain rather than a fixed
balance of word counts.

**Sensitivity Analysis**: parameter sensitivity + robustness + error analysis

**Model Evaluation**: Strengths 3-5 points + Weaknesses 2-3 points (honest) — do not write token weaknesses like "limited by time" — **+ an explicit Innovations subsection**

⛔⛔ **The Innovations subsection is required, not optional.** Real runs routinely ship only strengths
and weaknesses, leaving judges to hunt for what was actually new. Write 2-4 items, each as
"conventional approach → what this paper does → what difference it makes", kept at the **modeling**
level (not the tooling level).

- ✅ Real: redefining the satisfaction rate against a stock-out floor, avoiding the degenerate case
  where the naive definition makes every station fully satisfied; injecting the Sub-problem 1 score
  into the Sub-problem 2 objective so the two sub-problems are genuinely coupled rather than adjacent
- ❌ Filler: implemented in Python; compared three algorithms; clean figures; "the model accounts for
  many factors"
- ⛔ Test: if the claim would hold for any other problem ("we used machine learning", "we ran a
  sensitivity analysis"), it is not an innovation for this problem — cut it. Two substantive items
  beat five hollow ones.

### Step 4: Build bibliography

Follow the `<references_workflow>` in `_utils/writing_rules.md`.
Search DBLP/CrossRef for real BibTeX. `\usepackage[hidelinks]{hyperref}`.

**⛔ Use scholar_fetch.py for ALL reference retrieval. NEVER fabricate BibTeX from memory.**

**⛔ Citation key rule: when writing body text, citation keys MUST contain descriptive keywords, format: `author_year_topic_keywords`.**
Example: `\citep{wang_2023_supply_chain_resilience}` not `\citep{wang2023supply}`.
If unsure about author/year, use `TODO__` prefix: `\citep{TODO__digital_economy_spatial_spillover}`.

```bash
# Step 4a: Collect all cited keys
grep -roh '\\cite[tp]*{[^}]*}' paper/sections/*.tex paper/main.tex 2>/dev/null \
  | grep -oP '\{[^}]+\}' | tr -d '{}' | tr ',' '\n' | sed 's/^ *//;s/ *$//' | sort -u > _tmp/_cited_keys.txt
echo "Cited keys: $(wc -l < _tmp/_cited_keys.txt)"

# Step 4b: Fetch BibTeX using descriptive keywords from citation keys
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
while IFS= read -r key; do
    query=$(echo "$key" | sed 's/^TODO__//; s/_/ /g')
    echo "--- Fetching: $key (query: $query) ---"
    $PYTHON "$SCHOLAR_SCRIPT" bibtex "$query" --max 3
    sleep 0.5
done < _tmp/_cited_keys.txt
```

For each result:
1. Check `match_label`: `"good"` → use directly. `"partial"` → verify title. `"low"` → likely wrong paper, re-search or use WebSearch.
2. `match_score` < 0.3 means the result probably doesn't match your citation intent. Do NOT blindly use it.
3. Replace citation keys in .tex files with actual keys from BibTeX entries.
4. Mark `bibtex_source=auto` with `% [VERIFY]`. Mark `match_label="low"` with `% [LOW_MATCH]`.

### Step 4.5: De-AI polish

See `<de_ai_polish>` in `_utils/writing_rules.md`.

### Step 4.6: Write Summary Sheet LAST

⛔ **MANDATORY: NOW write the Summary Sheet** (replace the placeholder from Step 3).

> `_utils/abstract_writing_contract.md` is the single source of truth for Summary content. This PDF
> version only maps emphasis and layout to LaTeX; it must stay semantically identical to the Word version.

Read `RESULTS.md` and all section .tex files first to extract actual numerical results. Then write the Summary Sheet using only those verified numbers — do not invent any value.

Write 300-400 words, aiming for 330-380 before rendering. The final Summary must fill the page naturally without spilling: its opening, closing sentence and keywords stay on one physical page, and the rendered content should use at least 80% of the safe printable height. Use an opening of 1-3 sentences, one self-contained paragraph per sub-problem carrying problem + named method + verified numerical result, and an optional concrete sensitivity/robustness/limitation paragraph. Expand only with substantive conditions, results or evidence; remove repetition if it spills. Readers should grasp the entire paper from this page alone.

Each sub-problem paragraph must begin directly with “For Problem 1”, “For Problem 2”, and so on. Do not bold that navigation phrase; reserve emphasis for the named method and verified result.

⛔⛔ **Bold the key content in the Summary Sheet (Summary Sheet only, LaTeX `\textbf{}`)**: judges skim the summary; bolding the core method and result is a plus. **Bold ONLY these three "conclusion anchors":**
1. **Key result numbers** (final answers): e.g. `\textbf{2376.8}`, `\textbf{98.7\%}`, `\textbf{12.4 km}` (note `%` must be `\%` in LaTeX)
2. **Core method/model names**: e.g. `\textbf{NSGA-II}`, `\textbf{XGBoost}` — bold each name only at its first/conclusion appearance, not every mention
3. **The single most critical noun** in a conclusion sentence

⛔ **Bold discipline (avoid over-bolding — less is more):** 1~3 bolds per sub-problem paragraph, 0~1 in the opening/closing paragraph, ≤ 12 total; never bold “Problem 1” navigation labels, whole sentences, background, connectives, or a repeated method name; use `\textbf{}` only (NOT markdown `**`); do not touch the `\textbf{Keywords:}` label; `\textbf{}` only wraps text — numbers must still be pulled truthfully from the body, never invented for emphasis. Example: `We build an \textbf{NSGA-II} model whose best-found solution costs \textbf{2376.8}, a \textbf{12.3\%} reduction.` (a heuristic result is near-optimal / satisfactory / best found, never "optimal"; see `_utils/modeling_paper_contract.md` §6)

⛔⛔ **Break the Summary Sheet into per-problem paragraphs — never cram every problem into one block.**
**Separate paragraphs with a blank line.** A judge must be able to locate each problem's answer at a glance.

**What goes in each paragraph — hard criteria below. This is what separates an award-level summary
from a generic one.**

**[Opening paragraph] 1-3 sentences, no more:**

| Sentence | Content | Optional? |
|---|---|---|
| 1st | The problem's background, in one sentence — do not elaborate | Required |
| **2nd** | **What this paper did** — what process was analyzed, which factors were jointly considered, what model was built | **Most important; never omit** |
| 3rd | Real-world significance / where the model is applied | Optional |

⛔ The 2nd sentence is the face of the whole summary — a judge reads it to decide whether the team
actually thought the problem through. It must convey the **analysis and the scope considered**, not
just a model name. Pattern: `This paper studies …, analyzes the … process, jointly considers …,
builds a … model, and applies it to …`

```text
(✅ all three sentences present; the 2nd conveys what was analyzed and considered)
High-temperature protective clothing prevents burn injuries and is widely used in practice. This
paper studies the optimal design of such clothing, analyzes its heat-transfer process, jointly
considers the modes of heat transfer together with the boundary and initial conditions, builds a
\textbf{transient one-dimensional heat-transfer model}, and applies it to optimizing layer thickness.

(❌ background plus a model name — never says what was analyzed or considered)
High-temperature protective clothing prevents burn injuries. This paper builds a heat-transfer
model and solves it.
```

**[Middle paragraphs] one per sub-problem, each carrying all three elements:**

1. **Which problem** — open by naming the sub-problem this paragraph handles
2. **What method** — the governing law/principle relied on, how the data was processed, how it was
   discretized, how it was solved. Chain it with *first … then … finally …* so the judge sees the path
3. **What result** — specific numbers, plus what analysis was run on them (error, verification, comparison)

⛔ **Name the methods down to the level of theorems and conditions** — not "a model was built".
What should appear: the governing laws (Fourier's law, conservation of energy, Newton's law of
cooling), the boundary-condition types (Dirichlet / Robin, coupling conditions), the discretization
and solver (implicit backward difference, Thomas algorithm, enumeration to fix a coefficient), and
parameter values (initial temperature 37 °C). These specifics are the evidence that the work was
actually done; "built a model and solved it" is something any team can write.
⛔ You may point to a table number in the body, but never list workbooks, script paths or internal
output file names in the Summary: the evidence that the work was done is the concrete mathematics,
solution steps and checkable results, not a file list (the Summary check flags file names).

```text
(✅ three elements present, process-chained, methods named down to laws and boundary conditions)
For Problem 1, the temperature-distribution model is solved as follows. First, from Fourier's law
and conservation of energy, a temperature-distribution model based on the heat-conduction equation
is established; from Newton's law of cooling, enumeration fixes the air-to-skin transfer
coefficient, with initial temperature 37 °C, a Dirichlet condition on the left boundary, a Robin
condition on the right, and a coupling condition equating heat flux and temperature at the
interface. Then the continuous domain is meshed and the system is discretized by an implicit
backward-difference scheme into a tridiagonal linear system solved by the Thomas algorithm,
yielding the temperature field over time and space. Finally, an error analysis
defines a deviation index $f$, obtaining \textbf{0.4593} with a maximum error of \textbf{1.99}.
```

⛔ **Be economical** — carrying all three elements is not licence to ramble. The example above
covers the problem, the full method chain, and the result with its error analysis in roughly
150 words; deleting any clause loses information. That is the standard.

**[Final paragraph] optional, but write it whenever there is sensitivity analysis, verification,
or a generalization worth stating:**

```text
(✅ says what it is sensitive to, what it is not, and why that matters)
Finally, a sensitivity analysis shows the one-dimensional composite heat-conduction equation is
sensitive to layer thickness — distinguishing the roles different layers play in insulation — while
being insensitive to the ambient convective coefficient $h_I$, so fitting error in $h_I$ does not
materially affect the solution.

(❌ "The model has good practical value and generalizability." — filler, says nothing)
```

⛔ **Hard rule: a single paragraph must NOT contain two or more "For Problem" openers.** Examples:

```text
(correct ✅ — each "For Problem X" is its own paragraph, blank line between)
This paper addresses ... by building ... models.

For Problem 1, we first ... and adopt ...; the best solution found is ..., with fitness 0.917 (a heuristic result is not called "optimal").

For Problem 2, we construct ...; MAPE drops from 29.48% to 14.93%.

For Problem 3, ...; predicted values are 952.8, 1570.5, 11030.9.

Sensitivity analysis shows ...; the model evaluation indicates ....
```

```text
(wrong ❌ — Problems 2 and 3 crammed into one paragraph)
For Problem 2, MAPE 14.93%. For Problem 3, predicted values are 952.8, 1570.5.
```

After writing, grep the body chapters for every number you used to verify it actually appears:

```bash
for n in $(grep -oE '[0-9]+\.[0-9]+' paper/sections/0_summary.tex | sort -u); do
  grep -q "$n" paper/sections/*.tex RESULTS.md || echo "⛔ Summary number $n not in body: invented?"
done
```

**Run the shared source checker, including paragraph advice; do not add a duplicate regex gate:**
```bash
EMPH=_utils/abstract_emphasis_check.py
[ -f "$EMPH" ] || EMPH=skills/shared-scripts/abstract_emphasis_check.py
python "$EMPH" paper/ || exit 1

POLICY=_utils/modeling_tex_policy.py
[ -f "$POLICY" ] || POLICY=skills/shared-scripts/modeling_tex_policy.py
python "$POLICY" check paper/ || exit 1
```
⛔ **Writer-stage loop rule: fix and rerun either source check when it exits 1.** Split every “For Problem X” into its own paragraph; keep 1--3 genuine method/model/result anchors in each sub-problem paragraph, remove bold from navigation labels or whole sentences, and keep the Summary Sheet at no more than 12 bold spans. When it reports a row end left with a single backslash, restore `\\` at the reported line with Edit. Do not run `pdflatex`, `bibtex`, `compile_check.sh`, `writing_check.sh`, or a `--compiled` abstract check in this writing step. The following `comp-compile-en` step authoritatively checks the physical page, fullness, overflow, fonts, and final PDF and repairs the final source snapshot when needed.

Retain method/result emphasis. WARN-only count, fullness or prose advice may proceed without a separate paid retry. The shared contract overrides legacy hard quotas above.

### Step 4.7: AI tool usage statement (only when the user enabled it)

```bash
AI_DISC=off
grep -q 'MH_AI_DISCLOSURE=used' CLAUDE.md 2>/dev/null && AI_DISC=used
grep -q 'MH_AI_DISCLOSURE=none' CLAUDE.md 2>/dev/null && AI_DISC=none
echo "AI_DISC=$AI_DISC"
```

- `AI_DISC=off` (default) → **skip this step entirely**; produce no disclosure content (byte-identical to current output).
- `AI_DISC=used` / `none` → read and **strictly follow** `_utils/ai_disclosure_rules.md`. This is a **LaTeX** project: read only the user-confirmed `.mh/ai_disclosure.json`, call `_utils/build_ai_disclosure.py` to insert the short statement before references, and generate the standalone supporting file `AI工具使用详情.pdf` in the workspace root:
  ```bash
  cat _utils/ai_disclosure_rules.md 2>/dev/null || cat skills/shared-scripts/ai_disclosure_rules.md
  ```
  ⛔ The official CUMCM statement and standalone detail PDF remain in Chinese even when the paper body is English. Never randomize or infer tools, dates, purposes, or interaction records. Do not put details in the paper appendix or list AI tools as academic references. Invalid records or a failed PDF check must fail this step.

### Step 5: Close the manuscript source and hand off to final compilation

This step ends when all chapters, the Summary Sheet, figure references, and appendix sources are
fully written to disk. Do not compile the PDF or run final layout/font/figure/data audits here.
The next `comp-compile-en` step owns those checks against one stable final source snapshot, so a
temporary draft is not compiled and audited repeatedly.

Before handoff, confirm writing facts without launching another audit: `paper/main.tex` still assembles
the selected template; each real sub-problem has a non-empty chapter; the Summary Sheet, keywords,
references, necessary appendix sources, and intended figure references are written to disk. Report
only capabilities and results already produced by earlier computation. Character/page estimates,
constraint consistency, capability claims, figure inventory, template integrity, and rendered layout
are all checked once by the next step.

## ⛔ Close the data audit in the final compilation step

While writing, read numerical claims from the real JSON/TABLE sources and never change result data to make prose agree. Do not create a data-check marker or launch another audit session here. The following `comp-compile-en` step generates and reads `PAPER_DATA_CHECKLIST.md`, reconciles the final source snapshot, and writes `% DATA_CHECK_PASSED` only after it passes. Audit coverage is preserved while duplicate work on temporary drafts is removed.
Never expand merely to approach `MAX_PAGES`, and never compress merely to fall below it. Add or remove material only for a real modeling, evidence, clarity, or final-submission need explicitly requested by the user. MCM/ICM writes tight toward its 25-page reference (see *MCM/ICM length*) without cutting needed content or shrinking anything.

⛔ **Body vs Appendix file convention**:
- `paper/sections/` — body chapters only (intro / methods / results / discussion / conclusion)
- `paper/appendix/` — code listings / long data tables / solver logs / supplementary derivations / pseudocode
- Putting code in `sections/` inflates est_pages but body is actually thin

Figure inventory, inter-figure prose, template structure, floats, page counts, and rendered visual
results are not audited by scripts in this writer step. While writing, each selected figure must
still appear inside its actual formulation, solution, or results narrative rather than in a gallery.
The final compiler blocks delivery and performs one concentrated repair if any figure is missing or
the template has been damaged.

### Step 6: Source handoff

Finish writing and return the source tree. Competition compliance is the next step's responsibility.

## Key Rules

- Summary Sheet is everything — invest the most effort here
- Specific numbers — never say "good results", give exact values
- Figure paths: `../figures/xxx.pdf`
- ⛔⛔ **Tables**: `[H]` float specifier **ONLY** (not `[!ht]` / `[ht]` / `[htbp]` / `[tb]` / `[b]` / `[p]`). (Figures use `[H]` too — pinned in place right under their lead-in text to prevent multi-figure stacking; see the interleaving rules above.)
  All competition templates load `\usepackage[section]{placeins}` which forces `\FloatBarrier` at end of each `\section`, blocking float migration across sections. With `[!ht]` and a tall table + lead-in text, LaTeX is forced to leave the section heading + lead-in text at top of page and dump the table at section bottom → **half a blank page above the table**. Symbol tables / notation tables are the most common victims. Solution: use `\begin{longtable}` (non-floating) for symbol tables; use `\begin{table}[H]` (forces in-place) for short result tables.
- The final compiler audits table float specifiers and repairs them in one batch before compiling.
- Wide tables (≥6 cols): wrap with `\resizebox{\textwidth}{!}{...}`
- Narrow tables (≤4 cols): do not use `\resizebox`
- Code appendix: complete runnable code (MCM/ICM: the key algorithm code rather than whole source files; the full code stays in `code/`)
- No team info — use placeholders
- `\usepackage[hidelinks]{hyperref}`
- Primary output: `paper/` directory, temp files: `_tmp/`
- ⛔ **This step only writes paper .tex files. Do NOT regenerate figure PDFs, modify code/*.py, or re-run analysis scripts.** Figures and data are already produced by prior steps (paper-figure / comp-code) — just reference them
- Large files: Write a skeleton first (section headings + one unique placeholder line at the end), then fill it section by section with Edit (≤150 lines each). ⛔ Never write files with Bash heredocs (`cat << 'EOF'`): this machine collapses `\\` into `\` even when the tag is quoted

## ⛔ Final-audit handoff

Do not run `facts_audit.py`, `fig_size_consistency_check.py`, or the compiler in this writer step.
The final compilation step runs conclusion consistency, event-source attribution, numerical
traceability, figure-size consistency, stale-result detection, and PDF layout checks on the same
source snapshot. If a check fails, it batches source fixes and recompiles once.
