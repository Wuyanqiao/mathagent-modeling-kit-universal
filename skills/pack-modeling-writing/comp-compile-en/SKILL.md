---
name: comp-compile-en
description: "Compile English competition paper (MCM/ICM/APMCM) and run compliance checks. Use when user says \"compile MCM paper\", \"编译美赛论文\"."
argument-hint: [paper-directory]
---

# Competition Paper Compile & Compliance (English)

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.

Compile and validate: **$ARGUMENTS**

**用户上传的 LaTeX 模板**（CLAUDE.md 有“用户上传的 LaTeX 模板”一段）：编译引擎、参考文献程序按那一段；每一遍 xelatex/pdflatex 都加 `-no-shell-escape`（`.env_skill` 的 `MH_TEX_SAFETY_FLAGS`），不加 `-shell-escape`。只在正文区修错，不改导言区和模板自带的 `.cls`/`.sty`/`.bst`（预处理脚本遇到用户模板也只修正文）；缺的宏包 MiKTeX 会联网自动装（和内置模板一样），装不上的如实报告，不绕开。终检里跑一次 `python _utils/template_ingest.py verify .`，有 ❌ 就修正文后重编。

## Constants

- **ENGINE = `pdflatex`**
- **MAX_COMPILE_ATTEMPTS = 3**
- **PAPER_DIR = `paper/`**
- **SUBMISSION_PAGE_REFERENCE** — Final-submission metadata, not a body target or gate (legacy MAX_PAGES is advisory too).
- **COMPETITION** — From Additional Parameters.

## Phase ownership (authoritative final gate)

The preceding `comp-paper-en` step only writes the complete manuscript source. This step owns the
single authoritative closeout on one stable source snapshot: data reconciliation, source fixes,
formal compilation, Summary Sheet physical-page/layout checks, TOC, fonts and overflow, figure
references and sizing, modeling completeness, and the final PDF snapshot report. Batch all source
fixes before compiling; never compile separately for each small finding.

## Workflow

### Step 1: Verify environment

Check pdflatex and bibtex are installed.

### Step 2: Pre-compile cleanup

```bash
if [ -f "_utils/compile_utils.sh" ]; then
    bash _utils/compile_utils.sh paper/
elif [ -f "skills/shared-scripts/compile_utils.sh" ]; then
    bash skills/shared-scripts/compile_utils.sh paper/
else
    echo "compile_utils.sh not found, manual cleanup needed"
fi
```

The script auto-handles: special chars, table fixes, path correction, hidelinks, wide table resizebox, light-color text fixes, TikZ library injection.

When it finishes it prints which source files it changed and writes the full list to `.mh/precompile/<time>/CHANGES.md` (a snapshot of the sources is kept). If an automatic change is wrong, restore that file with `python _utils/precompile_guard.py restore <snapshot> <file>` and fix it by hand. A figure width you adjust after preprocessing (e.g. to pass the 8pt check) is kept on the next run.

Also check ref/label matching and embed missing figures:
```bash
mkdir -p _tmp
grep -oh '\\ref{[^}]*}' paper/sections/*.tex paper/main.tex 2>/dev/null | sort -u > _tmp/_refs.txt
grep -oh '\\label{[^}]*}' paper/sections/*.tex paper/main.tex 2>/dev/null | sort -u > _tmp/_labels.txt
comm -23 <(sed 's/\\ref/\\label/g' _tmp/_refs.txt) _tmp/_labels.txt > _tmp/_missing_labels.txt
cat _tmp/_missing_labels.txt
```
If labels are missing, find corresponding figure/table code in `figures/*.tex` and embed into the correct section file.

Also check compile_utils.sh output for "UNEMBEDDED" warnings — each one means a figure or table from `figures/` is not in any section.

**⛔ Auto-fix Unicode quotes (避免 PDF 出现 ''乱码):**

LaTeX doesn't render Unicode quotes (U+201C `"`, U+201D `"`, U+2018 `'`, U+2019 `'`) correctly — they output as `''`.
ASCII straight quotes `"..."` also render as `''...''` instead of paired curly quotes.

```bash
for f in paper/sections/*.tex; do
    [ -f "$f" ] || continue
    python -c "
import re
content = open('$f', 'r', encoding='utf-8').read()
placeholders = []
def stash(m):
    placeholders.append(m.group(0)); return f'\\x00M{len(placeholders)-1}\\x00'
content = re.sub(r'\\\$[^\\\$]*\\\$', stash, content)
content = re.sub(r'\\\\\\[.*?\\\\\\]', stash, content, flags=re.DOTALL)
content = content.replace('\u201c', '\`\`').replace('\u201d', \"''\")
content = content.replace('\u2018', '\`').replace('\u2019', \"'\")
parts = content.split('\"')
if len(parts) > 2:
    result = parts[0]
    for i, p in enumerate(parts[1:], 1):
        result += ('\`\`' if i % 2 == 1 else \"''\") + p
    content = result
for i, ph in enumerate(placeholders):
    content = content.replace(f'\\x00M{i}\\x00', ph)
open('$f', 'w', encoding='utf-8').write(content)
" 2>/dev/null
done
```

**MANDATORY FIX LOOP — do NOT proceed to compilation until all figures AND tables are embedded:**

```bash
UNEMBED=0
for pdf in figures/*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    grep -rq "$bn" paper/sections/*.tex paper/main.tex 2>/dev/null || { echo "UNEMBEDDED PDF: $bn"; UNEMBED=$((UNEMBED+1)); }
done
for tbl in figures/TABLE_*.tex; do
    [ -f "$tbl" ] || continue
    for lbl in $(grep -oh '\\label{[^}]*}' "$tbl" 2>/dev/null); do
        grep -rq "$lbl" paper/sections/*.tex paper/main.tex 2>/dev/null || { echo "UNEMBEDDED TABLE: $lbl"; UNEMBED=$((UNEMBED+1)); }
    done
done
echo "Total unembedded: $UNEMBED"
```

If UNEMBED > 0, fix ALL before compiling. For each unembedded item, copy the figure/table block into the appropriate section with lead-in text + analysis. Re-run until UNEMBED = 0.

```bash
# Check all figures/*.pdf are referenced in body
for pdf in figures/*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    grep -rq "$bn" paper/sections/*.tex paper/main.tex 2>/dev/null || echo "⚠ $bn not referenced"
done
```

### Step 3: Compile (manual steps, no latexmk)

Before compiling, if `PAPER_DATA_CHECKLIST.md` exists, reconcile every result, comparison, error,
and optimum in the Summary Sheet/body/conclusion against the real JSON/TABLE sources. Fix only the
manuscript; never alter result data to fit the prose. Once reconciled, confirm it only the way
this step's runtime instructions say: write the one-time value they give into the acknowledgment
file they name. Do not put DATA_CHECK_PASSED or any other check note into the `.tex` sources. If no
acknowledgment is given, leave the check unconfirmed rather than inventing a receipt; then compile
this exact source snapshot.

```bash
cd paper/
pdflatex -interaction=nonstopmode main.tex
bibtex main
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode main.tex
```

### Step 4: Error fix loop (MANDATORY)

After each compilation, check `main.log` for CRITICAL errors. **You MUST fix ALL errors before declaring compilation complete.**

```bash
MATH_ERR=$(grep -c 'Bad math environment delimiter\|Missing \$ inserted\|begin{document} ended by' paper/main.log 2>/dev/null || echo 0)
LR_ERR=$(grep -c 'Not allowed in LR mode' paper/main.log 2>/dev/null || echo 0)
echo "Math errors: $MATH_ERR, LR mode errors: $LR_ERR"
[ $((MATH_ERR + LR_ERR)) -gt 0 ] && grep -B2 'Bad math\|Missing \$ inserted\|Not allowed in LR mode' paper/main.log | grep -E '^\./|^l\.' | head -20
```

Iterate up to 5 times. For each error:
- **Math errors**: read the error location from main.log, open the file, fix broken `$...$` delimiters individually. Do NOT use broad sed patterns.
- **LR mode errors**: add `\par` or blank line before float environments.
- **Undefined control sequence**: add missing `\usepackage` or fix typo.
- **BibTeX failures**: fix LaTeX errors first (BibTeX fails when LaTeX errors exist upstream), then recompile.

After each fix, recompile (xelatex → bibtex → xelatex → xelatex) and recheck. **⛔ Do NOT proceed until MATH_ERR = 0 and LR_ERR = 0.**

When fixing errors in main.tex, only fix the specific error. Do not rewrite or restructure main.tex — the template's preamble, page margins, and formatting settings must remain unchanged.

### Step 5: Post-compile checks

```bash
bash _utils/compile_check.sh paper/ 2>/dev/null || bash skills/shared-scripts/compile_check.sh paper/
```

The script checks: PDF existence/size, undefined references, overfull hbox, TOC, bibliography entries, citation count, unused figures, figure stacking, TikZ diagram presence.

### Step 6: Competition compliance

Check items:
1. **Page count**: report actual PDF pages against `MAX_PAGES`, which is only a final-submission reference. Local compile never fails, expands, or compresses solely because the draft is above or below it. MCM/ICM gets an exact count from the block below — still a reference, not a gate.
2. **Summary Sheet exists** (MCM/ICM critical)
3. **Team Control Number** placeholder present
4. **Anonymous** (no school names)
5. **APMCM**: commitment letter not in PDF
6. **Code appendix exists** (MCM/ICM: key algorithm code rather than whole source files)
7. **No undefined references/citations**
8. **MCM/ICM contents page**: page 2 is a one-page Table of Contents (official requirement; it counts toward the 25 pages).

#### MCM/ICM: page count and contents page (only when CLAUDE.md has `- template: comp_mcm`)

The official statement reads "Your PDF solution of no more than 25 total pages should include: One-page
Summary Sheet. Table of Contents. Your complete solution. … References list. AI Use Report (If used does
not count toward the 25-page limit.)" and states there is no minimum length. The page count is a
**reference for the team, not a gate**: report it exactly, never delete content or shrink anything to
reach it. Count from the compiled PDF:

```bash
MCM=0; cat CLAUDE.md 2>/dev/null | tr -d '\r' | grep -qxF -- '- template: comp_mcm' && MCM=1
if [ "$MCM" = 1 ]; then
    source .env_skill 2>/dev/null || true   # SUBMISSION_PAGE_REFERENCE: 25, or a stricter team target
    BUDGET=_utils/mcm_page_budget.py; [ -f "$BUDGET" ] || BUDGET=skills/shared-scripts/mcm_page_budget.py
    python "$BUDGET" paper/main.pdf --limit "${SUBMISSION_PAGE_REFERENCE:-25}"; echo "MCM_PAGES_EXIT=$?"
fi
```

- Exit 0: the contents page is present. Copy the `MCM pages:` and `Largest parts` lines into
  `COMPILE_REPORT.md`. When the script WARNs that the paper is over the reference, report the overflow
  and the largest parts there so the team can decide; do **not** remove figures, tables, answers,
  the memo/letter, appendices or references, and do not shrink figures, fonts, margins or spacing.
- Exit 1 (contents page missing): `compile_utils.sh` normally inserts
  `{\setlength{\parskip}{0pt}\tableofcontents}` after `\maketitle`; restore it if it was removed and
  compile twice. If the script warns that the contents run over one page, add
  `\setcounter{tocdepth}{1}` to the preamble.
- No AI use report: this product does not write a Report on Use of AI. Do not add one, and do not list
  its absence as an open item or a fix; the team writes its own if it needs one. Likewise the paper does
  not say which figures an image model drew: do not add "AI-rendered" notes to captions, an image-model
  reference entry or a citation for it.
- The memo/letter keeps the 12-pt body size and the running header (the template's `memo` environment keeps
  both). If it runs past the length the problem allows, tighten its wording; never add `\small`,
  `\footnotesize`, `\scriptsize`, `\tiny` or `\fontsize`, and never change its page style.

<page_diagnosis>
#### Page count report (information only)

Use this only to inspect section balance; it must not trigger automatic rewriting:
```bash
source .env_skill 2>/dev/null || true  # Load final-submission metadata
echo "=== Body-size report (not a gate) ==="
echo "Final-submission reference: ${SUBMISSION_PAGE_REFERENCE:-${MAX_PAGES:-not specified}} (report only)"
echo ""
echo "=== Section character counts ==="
for f in paper/sections/*.tex; do
    chars=$(wc -c < "$f")
    echo "  $(basename $f): $chars bytes (record only, not a page estimate)"
done
echo ""
echo "=== Three smallest sections (manual content-gap review only) ==="
for f in $(ls -S paper/sections/*.tex | tail -3); do
    chars=$(wc -c < "$f")
    echo "  ⚠ $(basename $f): only $chars chars"
done
```

Add material only when modeling, evidence, result interpretation, or validation has a real gap. Never expand a section merely because its character count is small or the paper is below `MAX_PAGES`.
</page_diagnosis>

<page_overflow>
#### ⛔⛔ Hard rule when pages OVERFLOW (root cause of "figures too small")

**Background**: the compiler once misread `MAX_PAGES` as a hard ceiling and, to fit under it, shrank figure widths to `0.46~0.48\textwidth` and injected a global `\small` on the body — producing tiny, unreadable figures. This is a serious error. This block is a hard constraint.

**`MAX_PAGES` is only a final-submission reference.** Overflowing or remaining below the reference is fine locally; do not proactively cut or pad pages. Never invent a ceiling and then shrink figures to meet it. This includes MCM/ICM: its 25 pages is reported exactly (Step 6) and left to the team.

#### Adaptive figure size; no page-fitting shrink

There is no local page ceiling. Size each figure for its actual content and final
printed legibility, not a fixed width coefficient. A readable compact diagram and
a well-designed multi-panel figure are both valid. Widths such as
`0.48\textwidth`, absolute dimensions, and deliberate height caps are not proof of
a defect. Do not enlarge everything to `0.85\textwidth`, and do not shrink body
fonts or figures to fit a page target. Diagnose actual clipping, final text below
8 pt, overlap and excessive whitespace; reflow dense information when necessary.
</page_overflow>

### Step 7: Final quality gate — evidence before repair

Read `_utils/quality_gate_contract.md`. Select the available checker once; a failed
check is not a reason to fall back to a second copy of the same checker.

```bash
CHECK_DIR=_utils
[ -f "$CHECK_DIR/compile_check.sh" ] || CHECK_DIR=skills/shared-scripts
GATE_FAIL=0
UT_LATEX=0; grep -q '"kind": "latex"' .mh/user_template.json 2>/dev/null && UT_LATEX=1
# 用户上传的 LaTeX 模板：类文件、宏包、导言区没被改，样例文字都换掉了（template_ingest.py verify）
if [ "$UT_LATEX" = 1 ]; then
    UT_PY=_utils/template_ingest.py; [ -f "$UT_PY" ] || UT_PY=tools/template_ingest.py
    python "$UT_PY" verify . || GATE_FAIL=$((GATE_FAIL+1))
fi
GATE_UNAVAILABLE=0
bash "$CHECK_DIR/compile_check.sh" paper/
CC_EXIT=$?
# Supplemental checks: bibliography authenticity and caption/style advisories.
# Compiled typography, abstract, model structure and narrative were already checked.
bash "$CHECK_DIR/writing_check.sh" paper/ --supplemental
WC_EXIT=$?
for status in "$CC_EXIT" "$WC_EXIT"; do
    if [ "$status" -eq 1 ]; then GATE_FAIL=$((GATE_FAIL+1))
    elif [ "$status" -ne 0 ]; then GATE_UNAVAILABLE=$((GATE_UNAVAILABLE+1)); fi
done
if [ -f "$CHECK_DIR/facts_audit.py" ]; then
    python "$CHECK_DIR/facts_audit.py" --stage paper
    FACTS_EXIT=$?
    [ "$FACTS_EXIT" -eq 1 ] && GATE_FAIL=$((GATE_FAIL+1))
    [ "$FACTS_EXIT" -gt 2 ] && GATE_UNAVAILABLE=$((GATE_UNAVAILABLE+1))
else
    GATE_UNAVAILABLE=$((GATE_UNAVAILABLE+1))   # a missing checker is not a pass
fi
if [ -f "$CHECK_DIR/paper_claim_check.py" ]; then
    FAST_MODE=0
    grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
    python "$CHECK_DIR/paper_claim_check.py" --audit CAPABILITY_AUDIT.md --checklist CAPABILITY_CHECKLIST.json --sections paper/sections --fast "$FAST_MODE"
    CLAIM_EXIT=$?
    [ "$CLAIM_EXIT" -eq 1 ] && GATE_FAIL=$((GATE_FAIL+1))
    [ "$CLAIM_EXIT" -gt 2 ] && GATE_UNAVAILABLE=$((GATE_UNAVAILABLE+1))
else
    GATE_UNAVAILABLE=$((GATE_UNAVAILABLE+1))
fi
echo "Content failures: $GATE_FAIL; unavailable checks: $GATE_UNAVAILABLE"
```

- Repair only concrete failures, in a batch, then compile once and recheck the changed
  final snapshot. Never suppress a true failure to make a step pass.
- Tool failures/timeouts/missing dependencies are **not** defective paper content.
  Stop with a recoverable diagnostic; do not spend model calls rewriting unrelated text.
- Advisory warnings are not passed scientific evidence either. Resolve provenance and
  applicability during the already-required semantic review; retain unresolved limitations.
- Do not reimplement these checkers with broad `grep` over every file in `sections/`.
  Only sources included by `main.tex` and the final manuscript's actual figures count.
- Do not use PDF byte count, fixed display-equation count, number of table rows, lists,
  planned figure-name mentions, missing literal algorithm keywords, or a caption's length
  alone as hard failure criteria.
- `fig_size_consistency_check.py` compares draft plans only. A stale
  `latex_includes.tex` is not authority to resize a finished figure. Final insertion
  dimensions, text contrast, clipping and printed font size govern acceptance.
- Keep real capability coverage, source-data consistency, figure overlap/contrast,
  missing glyphs, substantial overflow, abstract pagination, no-TOC (MCM/ICM: contents page required;
  its 25-page count is reported, not enforced), and final PDF snapshot checks. Do not trade them for a
  generic “looks fine” statement.
- Respect the engine's repair budget. If the same evidence is unchanged after one focused
  repair, report it; do not independently start an unbounded retry loop.

### Step 8: Output report

Before writing the compile report, verify the CUMCM AI disclosure supporting file. This runs only when the feature is enabled and makes no model call:

```bash
if grep -q 'MH_AI_DISCLOSURE=\(used\|none\)' CLAUDE.md 2>/dev/null; then
  AI_TOOL=_utils/build_ai_disclosure.py
  [ -f "$AI_TOOL" ] || AI_TOOL=skills/shared-scripts/build_ai_disclosure.py
  python "$AI_TOOL" --manifest .mh/ai_disclosure.json --paper-source paper/main.tex \
    --output "AI工具使用详情.pdf" --check-only || exit 1
fi
```

Generate the report only after the final successful compile and all checks, and
bind it to the exact final PDF bytes:

```bash
python _utils/pdf_snapshot_report.py sync paper/main.pdf --report COMPILE_REPORT.md
python _utils/pdf_snapshot_report.py check paper/main.pdf --report COMPILE_REPORT.md
```

Never copy a page count from an earlier round.  Any later change to
`paper/main.pdf` invalidates the report and requires a fresh snapshot.

## Key Rules

- No latexmk — manual step-by-step compilation
- Do not delete .bbl file after compilation
- Summary Sheet is critical for MCM/ICM
- APMCM: commitment letter must not be in PDF
- `MAX_PAGES` is a submission reference only; local generation has no hard page-count target or cap
- Primary output: `paper/main.pdf`, temp files: `_tmp/`
