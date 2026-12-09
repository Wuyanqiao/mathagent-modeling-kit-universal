---
name: comp-compile-zh
description: "数学建模竞赛中文论文编译与合规检查。编译 PDF 并检查页数、匿名、格式等竞赛要求。Use when user says \"编译竞赛论文\", \"compile competition paper\"."
argument-hint: [paper-directory]
---

# Competition Paper Compile & Compliance (Chinese)

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.

Compile and validate: **$ARGUMENTS**

**用户上传的 LaTeX 模板**（CLAUDE.md 有“用户上传的 LaTeX 模板”一段）：编译引擎、参考文献程序按那一段；每一遍 xelatex/pdflatex 都加 `-no-shell-escape`（`.env_skill` 的 `MH_TEX_SAFETY_FLAGS`），不加 `-shell-escape`。只在正文区修错，不改导言区和模板自带的 `.cls`/`.sty`/`.bst`（预处理脚本遇到用户模板也只修正文）；缺的宏包 MiKTeX 会联网自动装（和内置模板一样），装不上的如实报告，不绕开。终检里跑一次 `python _utils/template_ingest.py verify .`，有 ❌ 就修正文后重编。

## Constants

- **ENGINE = `xelatex`**
- **MAX_COMPILE_ATTEMPTS = 5**（与 Step 4 错误修复循环的 "iterate up to 5 times" 一致）
- **PAPER_DIR = `paper/`**
- **SUBMISSION_PAGE_REFERENCE** / **COMPETITION** — 最终提交参考与赛事类型。历史 MAX_PAGES 也只供提示，不是正文篇幅目标。

## 阶段职责（最终权威门）

上一步 `comp-paper-zh` 只负责把章节源码完整落盘。本步骤必须针对同一份最终源码快照
完成：数据核对、源码规则修复、正式编译、摘要物理单页、目录、字体与溢出、图表引用
与尺寸、建模完整性以及最终 PDF 快照报告。检查没有从流水线删除，只允许在这里运行
一次权威闭环。先批量修完所有源码类问题，再统一编译；不得为每个小问题分别重编。

## Workflow

### Step 1: Verify environment

```bash
if ! which xelatex 2>/dev/null; then
    echo "xelatex not found, attempting install..."
    if which miktex 2>/dev/null; then
        miktex packages install xetex ctex xecjk gbt7714 fontspec
        miktex fndb refresh
    elif which initexmf 2>/dev/null; then
        initexmf --set-config-value=[MPM]AutoInstall=1
    fi
fi
which xelatex && which bibtex && echo "ready" || echo "xelatex/bibtex not found"
fc-list :lang=zh | head -5
kpsewhich gbt7714.sty 2>/dev/null || echo "gbt7714.sty not found (will auto-install on first compile)"
```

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

The script auto-handles: special chars cleanup, table format fixes, includegraphics path correction (`figures/` → `../figures/`), hidelinks, figures/figures/ nesting, math_commands conflicts, wide table resizebox wrapping, narrow table resizebox removal, light-color text fixes, TikZ library injection.

结束时它会打印"预处理改了哪些文件"，完整清单在 `.mh/precompile/<时间>/CHANGES.md`（预处理前的原样文件留有快照）。某处自动修改不对时，用 `python _utils/precompile_guard.py restore <快照目录> <文件>` 恢复该文件再手工改；预处理之后你为过 8pt 检查手调的图宽，下次预处理不会再被改回去。

**统计建模（CLAUDE.md 含 `MH_STATS_MODE=1`）默认出匿名版**：模板封面与致谢包在 `\ifmhfull … \fi` 里不排版，脚本若提示"stats 封面占位符未替换"（[学校名称]/[队员]/[指导老师]/[竞赛年份]），匿名版**忽略、不要填**；保持 `% \mhfulltrue` 为注释。

If script not found, perform these steps manually.

**⛔ 表格行结束符修复（Misplaced \noalign 的根因）：** 用 Bash heredoc 写 .tex 时，本机会把成对的 `\\` 吃成一个 `\`——`<< 'EOF'` 加了引号也一样。补回和检查都交给共享检查器：只在能确定的位置补回（下一行是新的一行或表线），每一处都会打印出来；确定不了的只报告，由你判断。
```bash
POLICY=_utils/modeling_tex_policy.py
[ -f "$POLICY" ] || POLICY=skills/shared-scripts/modeling_tex_policy.py
python "$POLICY" restore-rows paper/
python "$POLICY" check paper/   # 仍报 FAIL 的文件和行号，用 Edit 补成 \\
```

Also check ref/label matching and embed missing figures:
```bash
mkdir -p _tmp
# 标签也会定义在附录和 \input 进来的表格文件（figures/TABLE_*.tex）里：一起扫，免得把它们误报成"缺标签"
grep -oh '\\ref{[^}]*}' paper/sections/*.tex paper/appendix/*.tex paper/main.tex 2>/dev/null | sort -u > _tmp/_refs.txt
grep -oh '\\label{[^}]*}' paper/sections/*.tex paper/appendix/*.tex paper/main.tex figures/TABLE_*.tex 2>/dev/null | sort -u > _tmp/_labels.txt
comm -23 <(sed 's/\\ref/\\label/g' _tmp/_refs.txt) _tmp/_labels.txt > _tmp/_missing_labels.txt
cat _tmp/_missing_labels.txt
```

**⛔ 中文引号统一为全角引号（避免 PDF 出现 ''乱码或两个堆叠反引号）：**

中文论文用 xeCJK，全角引号 `"..."` 会自动渲染为漂亮的对称弯引号。
LaTeX 风格 `` ``...'' `` 在中文字体下会显示成两个堆叠的反引号，很丑。
ASCII 直引号 `"..."` 在 LaTeX 中渲染为右右引号 `''...''`。
统一替换为全角引号。

```bash
# 把所有错误引号统一为全角引号
for f in paper/sections/*.tex; do
    [ -f "$f" ] || continue
    python -c "
import re
content = open('$f', 'r', encoding='utf-8').read()
# 保护数学环境
placeholders = []
def stash(m):
    placeholders.append(m.group(0)); return f'\\x00M{len(placeholders)-1}\\x00'
content = re.sub(r'\\\$[^\\\$]*\\\$', stash, content)
content = re.sub(r'\\\\\\[.*?\\\\\\]', stash, content, flags=re.DOTALL)
# 保护 \begin{verbatim}/lstlisting 等代码环境
content = re.sub(r'\\\\begin\{(verbatim|lstlisting|minted)\}.*?\\\\end\{\\1\}', stash, content, flags=re.DOTALL)

# 1. LaTeX 风格 ``...'' → 全角双引号
content = re.sub(r\"\`\`([^\`'\\\\n]+?)''\", '\u201c\\\\g<1>\u201d', content)
# 2. ASCII 直引号 \"...\" → 全角双引号（成对处理）
parts = content.split('\"')
if len(parts) > 2:
    result = parts[0]
    for i, p in enumerate(parts[1:], 1):
        result += ('\u201c' if i % 2 == 1 else '\u201d') + p
    content = result

# 还原
for i, ph in enumerate(placeholders):
    content = content.replace(f'\\x00M{i}\\x00', ph)
open('$f', 'w', encoding='utf-8').write(content)
" 2>/dev/null
done
```

If labels are missing, find corresponding figure/table code in `figures/*.tex` and embed into the correct section file.

Also check compile_utils.sh output for "UNEMBEDDED" warnings. Every figure generated for this workflow must appear in the
paper at the point where its modeling, solving, result, or validation process is explained.

**MANDATORY FIGURE-EVIDENCE LOOP — all generated figures/tables must be embedded:**

```bash
UNEMBED=0
if [ -s _tmp/figure_use_plan.tsv ]; then
    while IFS=$'\t' read -r name role chapter evidence; do
        [ -f "figures/$name" ] || { echo "MISSING FIGURE FILE: $name"; UNEMBED=$((UNEMBED+1)); continue; }
        grep -rq "$name" paper/sections/*.tex paper/main.tex 2>/dev/null || {
            echo "UNEMBEDDED: $name → $chapter ($role; $evidence)"
            UNEMBED=$((UNEMBED+1))
        }
    done < _tmp/figure_use_plan.tsv
elif ls figures/*.pdf >/dev/null 2>&1; then
    # 用图计划是写论文那步的必交产出；没有它，下面“每张图都要说明论证角色”那层核对会整段跳过。
    # 不管是漏写还是被别的步骤删了，都按正文里每张图实际所在的章节补写，补完重跑本段。
    echo "NO FIGURE PLAN: _tmp/figure_use_plan.tsv 不存在"
    UNEMBED=$((UNEMBED+1))
fi

# 不能只信 use plan：若规划阶段把某张图漏出清单，它仍然必须被发现。
# figures/ 是正式成图目录；调试截图/中间帧应留在 _tmp/，不得靠漏写清单来规避正文嵌入。
for pdf in figures/*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    if [ -s _tmp/figure_use_plan.tsv ] \
       && ! awk -F '\t' -v n="$bn" '$1 == n { found=1 } END { exit !found }' _tmp/figure_use_plan.tsv; then
        echo "UNPLANNED FIGURE: $bn（必须补入 figure_use_plan 并说明过程角色）"
        UNEMBED=$((UNEMBED+1))
    fi
    if ! grep -rq "$bn" paper/sections/*.tex paper/main.tex 2>/dev/null; then
        echo "UNEMBEDDED: $bn"
        UNEMBED=$((UNEMBED+1))
    fi
done
echo "Total unembedded items: $UNEMBED"
```

If `UNEMBED > 0`, fix every item before compiling. For each missing item:
- **NO FIGURE PLAN**: 按正文里每张图实际所在的章节写 `_tmp/figure_use_plan.tsv`，每行四列（同写论文那步的规定）：
  `文件名<TAB>角色<TAB>目标章节<TAB>它独有的证据`，角色只能是 model-process / solve-process / result-evidence /
  validation-evidence；`figures/` 里每张 PDF 都要有一行。写完重跑上面的核对。
- **PDF figure**: copy the `\begin{figure}...\end{figure}` block from `figures/latex_includes.tex` into the target section
- **TABLE_*.tex**: copy the `\begin{table}...\end{table}` block from `figures/TABLE_*.tex` into the target section (use `\input{../figures/TABLE_xxx.tex}` or paste the tabular code directly)
- Add 1-2 sentences of lead-in text before and 3-5 sentences of analysis after each embedded item
- Re-run the count check above — repeat until `UNEMBED = 0`

Do not turn the paper into a figure gallery: each inserted item needs a figure-specific lead-in and a full follow-up paragraph,
and adjacent figures must be separated by substantive modeling/result interpretation.

```bash
# Final hard check: all figures/*.pdf are referenced in body
figure_reference_fail=0
for pdf in figures/*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    grep -rq "$bn" paper/sections/*.tex paper/main.tex 2>/dev/null \
        || { echo "❌ $bn not referenced"; figure_reference_fail=1; }
done
[ "$figure_reference_fail" -eq 0 ] || { echo "❌ 有正式成图未进入正文，禁止定稿"; exit 1; }
```

### Step 3: Compile (manual steps, no latexmk)

编译前若存在 `PAPER_DATA_CHECKLIST.md`，逐项把摘要、正文和结论中的结果、比较、误差与
最优值对照真实 JSON/TABLE。只能修论文，禁止修改结果文件来迎合文字。确认完成后，
只按本步运行说明登记：把说明给出的一次性确认值写进它指定的回执文件；不要在 `.tex`
源文件里写 DATA_CHECK_PASSED 或其他检查说明。说明里没有给回执方式时，保留待核对状态，
不伪造凭证。随后再开始正式编译；这样数据核对和 PDF 检查共享同一个最终源码版本。

```bash
cd paper/
xelatex -interaction=nonstopmode main.tex
rm -f main.bbl   # 先删上一轮的 .bbl：bibtex 若在写出前就崩溃，下面的兜底才不会被旧文件骗过
bibtex main
# 部分 MiKTeX 版本的 bibtex 遇到含中文条目的 .bib 会随机崩溃：失败或 main.bbl 没有条目时改用 bibtexu 重跑
grep -q 'bibitem' main.bbl 2>/dev/null || { command -v bibtexu >/dev/null 2>&1 && echo "bibtex 未生成参考文献条目，改用 bibtexu 重跑" && bibtexu main; }
xelatex -interaction=nonstopmode main.tex
xelatex -interaction=nonstopmode main.tex
```

### Step 4: Error fix loop (MANDATORY — do NOT skip)

After each compilation, check `main.log` for CRITICAL errors. **You MUST fix ALL errors before declaring compilation complete.**

```bash
# Count critical errors
# ⛔ 不写 `$(grep -c … || echo 0)`：没有匹配时 grep -c 已输出 0 又返回 1，再补一个 0 就成了"0 换行 0"，
#    下面的算术会报语法错误、整段判断失效。改为取输出、空了再补 0。
MATH_ERR=$(grep -c 'Bad math environment delimiter\|Missing \$ inserted\|begin{document} ended by' paper/main.log 2>/dev/null); MATH_ERR=${MATH_ERR:-0}
LR_ERR=$(grep -c 'Not allowed in LR mode' paper/main.log 2>/dev/null); LR_ERR=${LR_ERR:-0}
UNDEF_CS=$(grep -c 'Undefined control sequence' paper/main.log 2>/dev/null); UNDEF_CS=${UNDEF_CS:-0}
TOTAL_ERR=$((MATH_ERR + LR_ERR))
echo "Math errors: $MATH_ERR, LR mode errors: $LR_ERR, Undefined CS: $UNDEF_CS"
if [ "$TOTAL_ERR" -gt 0 ]; then
    echo "CRITICAL: $TOTAL_ERR errors — MUST FIX before proceeding"
    # Show error locations
    grep -B2 'Bad math\|Missing \$ inserted\|begin{document} ended\|Not allowed in LR mode' paper/main.log | grep -E '^\./|^l\.' | head -20
fi
```

**Error fix rules (iterate up to 5 times, not 3):**

1. **Math environment errors** (`Bad math environment delimiter`, `Missing $ inserted`, `\begin{document} ended by \end{equation}`):
   - Read the error location from main.log (e.g., `./sections/3_model_theory.tex:42`)
   - Open the file and find the broken math: usually `\X(t)$` should be `$X(t)$`, or `\mu$` should be `$\mu$`
   - Common cause: a sed/cleanup script stripped the opening `$` but left the closing `$`
   - Fix: ensure every math expression has matching `$...$` or `\[...\]` delimiters
   - **Do NOT use broad sed patterns to fix math** — read each error location and fix individually

2. **LR mode errors** (`Not allowed in LR mode`):
   - Usually caused by `\begin{figure}` or `\begin{table}` inside a paragraph without proper separation
   - Fix: add `\par` or blank line before the float environment

3. **Undefined control sequence**:
   - Missing package → add `\usepackage{xxx}` to main.tex preamble
   - Typo in command → fix the command name

4. **BibTeX failures**:
   - If BibTeX fails because of earlier LaTeX errors, fix the LaTeX errors first, then recompile
   - Check that `\bibliography{references}` and `\bibliographystyle{plainnat}` exist in main.tex（统计建模模板用 `\bibliographystyle{gbt7714-numerical}`，保持模板原样）
   - Check that references.bib has no syntax errors (unmatched braces, missing commas)

**After each fix, recompile and recheck:**
```bash
cd paper/
xelatex -interaction=nonstopmode main.tex
rm -f main.bbl   # 同上：防止 bibtex 崩溃后沿用旧 .bbl
bibtex main 2>&1 | tail -5
grep -q 'bibitem' main.bbl 2>/dev/null || { command -v bibtexu >/dev/null 2>&1 && echo "bibtex 未生成参考文献条目，改用 bibtexu 重跑" && bibtexu main 2>&1 | tail -5; }
xelatex -interaction=nonstopmode main.tex
xelatex -interaction=nonstopmode main.tex
cd ..
# Recheck
MATH_ERR=$(grep -c 'Bad math environment delimiter\|Missing \$ inserted' paper/main.log 2>/dev/null || echo 0)
echo "Remaining math errors: $MATH_ERR"
```

**⛔ Do NOT proceed to Step 5 until MATH_ERR = 0 and LR_ERR = 0.** BibTeX will also fail if there are LaTeX errors upstream — fix LaTeX first.

When fixing errors in main.tex, only fix the specific error (e.g., add a missing package, fix a typo). Do not rewrite or restructure main.tex — the template's preamble, cover page, page margins, section numbering format, and header/footer settings must remain unchanged.

### Step 5: Post-compile checks

```bash
bash _utils/compile_check.sh paper/ 2>/dev/null || bash skills/shared-scripts/compile_check.sh paper/
```

The script checks: PDF existence/size, undefined references, overfull hbox, TOC, abstracts, bibliography entries, citation count, citation format (上标/顺序/合并), unused figures, figure stacking, TikZ diagram presence.

**⛔ MANDATORY: 引用格式问题必须修复（不可忽略）：**

compile_check.sh 会检查 3 类引用格式问题，任何一类 FAIL/WARN 都必须修复：

1. **上标格式 FAIL** → 如果 bibliographystyle 是 `plain/plainnat/unsrt` 但 `\cite{}` 没有上标
   - 修复方法A：改 bibliographystyle 为 `gbt7714-numerical` 或 `plainnat` + `\usepackage[numbers,square,super]{natbib}`
   - 修复方法B：把正文里所有 `\cite{x}` 改为 `\upcite{x}` 或 `\textsuperscript{\cite{x}}`

2. **多引用顺序 WARN** → `\cite{c,a,b}` 但全文 a 先出现
   - 修复方法：改成 `\cite{a,b,c}`（按全文首次出现顺序）
   - 用以下 bash 找出所有需修复的位置：
     ```bash
     grep -rnP '\\(up)?cite\{[^}]+\}' paper/sections/*.tex paper/main.tex
     ```

3. **连续引用未合并 WARN** → `\cite{a}\cite{b}` 或 `\cite{a} \cite{b}`
   - 修复方法：合并为 `\cite{a,b}`
   - 批量修复：
     ```bash
     # 找出所有需合并的位置
     grep -rnoP '\\(up)?cite\{[^}]+\}\s*\\(up)?cite\{[^}]+\}' paper/sections/*.tex paper/main.tex
     ```

**⛔ 修复后必须重新编译验证：** `xelatex → bibtex → xelatex → xelatex`，然后重新运行 compile_check.sh 确认无 FAIL。

Additionally check:
```bash
# List of figures / list of tables (stats competition requirement)
[ -s paper/main.lof ] && echo "✅ 插图清单已生成" || echo "⚠ 插图清单为空"
[ -s paper/main.lot ] && echo "✅ 表格清单已生成" || echo "⚠ 表格清单为空"
```

**Template format verification (stats competition，按 2026 年统计建模大赛参赛须知)**:
```bash
echo "=== 模板格式验证 ==="
if grep -q 'stats\|统计建模' paper/main.tex 2>/dev/null || [ "$COMPETITION" = "stats" ] || grep -q 'MH_STATS_MODE=1' CLAUDE.md 2>/dev/null; then
    # Check page margins (should be 2.54cm top/bottom, 3.17cm left/right)
    grep -q '2.54cm' paper/main.tex && echo "✅ 页边距正确" || echo "⚠ 页边距可能不对（应为上下2.54cm，左右3.17cm）"
    # Check Chinese section numbering
    grep -q 'chinese{section}' paper/main.tex && echo "✅ 中文章节编号" || echo "⚠ 缺少中文章节编号（一、二、三...）"
    # Check abstract format (should be \section*{摘要}, not \begin{abstract})
    grep -q 'section\*.*摘要' paper/main.tex && echo "✅ 摘要格式正确" || echo "⚠ 摘要格式可能不对"
    # Check natbib (stats: natbib 上标数字 + gbt7714-numerical)
    grep -q 'natbib' paper/main.tex && echo "✅ natbib 引用格式" || echo "⚠ 缺少 natbib（统计建模应用 natbib 上标数字）"
    # Check no header line
    grep -q 'headrulewidth.*0pt' paper/main.tex && echo "✅ 无页眉线" || echo "⚠ 可能有页眉线"
    # 官方须知：必须有目录（到三级）和表格和插图清单——统计建模是"不生成目录"规则的例外之一（另一个是 MathorCup，只要第二页的正文目录）
    # ⛔ 下面的匹配式不写反斜杠：命令经工具执行时成对的反斜杠会被吞掉，检查就会漏报或误报。
    #    用 . 匹配命令前的反斜杠；注释掉的写法（% \xxx）因 . 后面紧跟空格或反斜杠而不会命中。
    for cmd in tableofcontents listoftables listoffigures; do
        grep -qE "^[[:space:]]*.$cmd[[:space:]]*$" paper/main.tex && echo "✅ $cmd" || echo "❌ 缺 $cmd 命令：按模板恢复（官方要求目录与表格和插图清单）"
    done
    [ -s paper/main.toc ] && echo "✅ 目录已生成" || echo "❌ 目录为空：编译两遍后仍为空就检查章节命令"
    [ -s paper/main.lot ] && echo "✅ 表格清单已生成" || echo "❌ 表格清单为空：正文表格要放在带 caption 的 table/longtable 里"
    [ -s paper/main.lof ] && echo "✅ 插图清单已生成" || echo "❌ 插图清单为空：正文图片要放在带 caption 的 figure 里"
    # 默认匿名版：封面与致谢不排版
    grep -qE '^[[:space:]]*.mhfulltrue' paper/main.tex && echo "❌ 匿名版不能打开 mhfulltrue 开关（会排出封面和致谢）：恢复成注释" || echo "✅ 匿名版（不排封面、致谢）"
    # 英文摘要只在用户打开开关时写
    if grep -q 'MH_STATS_EN_ABSTRACT=1' CLAUDE.md 2>/dev/null; then
        grep -qE '^[[:space:]]*.mhenabstracttrue' paper/main.tex && echo "✅ 英文摘要已打开" || echo "❌ 用户要求英文摘要：取消 mhenabstracttrue 那行的注释并写英文摘要"
    else
        grep -qE '^[[:space:]]*.mhenabstracttrue' paper/main.tex && echo "❌ 用户没要求英文摘要：把 mhenabstracttrue 那行恢复成注释" || echo "✅ 不写英文摘要（默认）"
    fi
fi
```
If any format checks fail, Claude should fix main.tex to match the template format before recompiling.

### Step 6: Competition compliance

Check items:
1. **Page count**: `MAX_PAGES` 统一只作最终提交参考；报告 PDF 实际页数与参考值，本地编译不因高于或低于参考值失败，也不自动扩写或压缩。
2. **Anonymous**: no team info (队号, 队员, 指导老师)（统计建模：PDF 里不得出现学校、队员、指导老师等身份信息，封面与致谢默认不排）
3. **Abstract exists** (数模竞赛: at least Chinese; 统计建模: 中文摘要必需，英文摘要只在 CLAUDE.md 含 `MH_STATS_EN_ABSTRACT=1` 时要求、没打开时不得出现)
4. **No TOC/list pages for any mathematical-modeling paper** — 例外两个：`stats`：官方要求目录（到三级）与表格和插图清单，必须有；**MathorCup 春季挑战赛与大数据竞赛（CLAUDE.md 里 `- template: comp_mathorcup` 或 `- template: comp_mathorcup_bigdata`）官方要求第二页为目录页、正文第一页页码为 1，`compile_utils.sh` 会自动保留或补上这一页，不要删**（图/表目录仍然不要）；亚太中文赛项等其他赛事照旧不出目录
5. **Code appendix exists**
6. **No undefined references/citations**

<page_diagnosis>
#### Page count report（仅供最终提交规划）

只统计各章节规模，帮助用户定位内容分布；不得根据页数比例自动改稿：
```bash
echo "=== 正文规模报告（不作为门禁）==="
source .env_skill 2>/dev/null || true
echo "最终提交参考: ${SUBMISSION_PAGE_REFERENCE:-${MAX_PAGES:-未指定}}（仅报告）"
echo ""
echo "=== 各章节文件规模（仅记录，不据此扩写）==="
for f in paper/sections/*.tex; do
    chars=$(wc -c < "$f")
    echo "  $(basename $f): $chars 字节（不是页数估算）"
done
echo ""
echo "=== 字符数最少的 3 个章节（仅供人工检查内容缺口）==="
for f in $(ls -S paper/sections/*.tex | tail -3); do
    chars=$(wc -c < "$f")
    echo "  ⚠ $(basename $f): 仅 $chars 字符"
done
```

只有在建模、证据、结果解释或检验确有缺口时，才从 MODELING_REPORT.md / RESULTS.md 补充真实内容；
不得因为章节字符少或未接近 `MAX_PAGES` 而自动扩写。
</page_diagnosis>

<page_overflow>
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
if grep -q 'MH_STATS_MODE=1' CLAUDE.md 2>/dev/null; then
    # 统计建模：只查"前后对得上"（研究问题覆盖、模拟数据标注）与正文字符数（计空格）上限
    # （大赛通知不得超过 16000，以 CLAUDE.md 的 MH_STATS_BODY_CHAR_LIMIT 为准；超了把次要表格与推导移到附录）；
    # 数模的参数保真与能力验收不适用，既不算通过也不算"没跑成"，单独列出。编译报告里写明估算的正文字符数。
    python "$CHECK_DIR/stats_coherence_check.py" --stage paper
    SC_EXIT=$?
    [ -f "$CHECK_DIR/stats_coherence_check.py" ] || SC_EXIT=127
    if [ "$SC_EXIT" -eq 1 ]; then GATE_FAIL=$((GATE_FAIL+1))
    elif [ "$SC_EXIT" -ne 0 ]; then GATE_UNAVAILABLE=$((GATE_UNAVAILABLE+1)); fi
    echo "不适用（统计建模）：facts_audit（题面参数保真/结论溯源）、paper_claim_check（能力验收）、建模深度对照——未运行，不计入通过，也不计入没跑成"
else
if [ -f "$CHECK_DIR/facts_audit.py" ]; then
    python "$CHECK_DIR/facts_audit.py" --stage paper
    FACTS_EXIT=$?
    [ "$FACTS_EXIT" -eq 1 ] && GATE_FAIL=$((GATE_FAIL+1))
    [ "$FACTS_EXIT" -gt 2 ] && GATE_UNAVAILABLE=$((GATE_UNAVAILABLE+1))
else
    GATE_UNAVAILABLE=$((GATE_UNAVAILABLE+1))   # 检查器缺失不能当作通过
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
fi
echo "Content failures: $GATE_FAIL; unavailable checks: $GATE_UNAVAILABLE"
```

- 统计建模（`MH_STATS_MODE=1`）：上面用 `_utils/stats_coherence_check.py --stage paper` 代替数模的参数保真与能力验收；它退出码 1 表示论文漏写了某个研究问题或没写明"模拟数据"，按 FAIL 行修正文。汇总与最终说明里把"不适用（统计建模）"单独列出，不要写成"通过"，也不要算进"没跑成"。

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
  missing glyphs, substantial overflow, abstract pagination, no-TOC, and final PDF
  snapshot checks. Do not trade them for a generic “looks fine” statement.
  （统计建模：能力覆盖不适用；"no-TOC"反过来——目录与表格和插图清单必须有；其余照常。）
- Respect the engine's repair budget. If the same evidence is unchanged after one focused
  repair, report it; do not independently start an unbounded retry loop.

### Step 8: Output report

**统计建模：打包官方"数据及其他材料"**（2026 年参赛须知第（七）项，非必传）。论文编译通过后执行；失败只提示，不阻断出稿：

```bash
if grep -q 'MH_STATS_MODE=1' CLAUDE.md 2>/dev/null && [ -s paper/main.pdf ]; then
    python _utils/stats_package.py --root . --out paper/数据及其他材料.zip
    SP_EXIT=$?
    [ -f _utils/stats_package.py ] || SP_EXIT=127
    case "$SP_EXIT" in
        0) echo "✅ 已生成 paper/数据及其他材料.zip（数据、数据说明、分析代码；非必传，提交时按需上传）" ;;
        *) echo "⚠ 数据及其他材料压缩包没生成（退出码 $SP_EXIT）：只提示、不影响论文；在编译报告里如实写明原因" ;;
    esac
fi
```

在写编译报告前复核 AI 声明支撑材料。只有 `MH_AI_DISCLOSURE=used/none` 时执行；未开启时零额外开销：

```bash
if grep -q 'MH_AI_DISCLOSURE=\(used\|none\)' CLAUDE.md 2>/dev/null; then
  AI_TOOL=_utils/build_ai_disclosure.py
  [ -f "$AI_TOOL" ] || AI_TOOL=skills/shared-scripts/build_ai_disclosure.py
  python "$AI_TOOL" --manifest .mh/ai_disclosure.json --paper-source paper/main.tex \
    --output "AI工具使用详情.pdf" --check-only || exit 1
fi
```

The report must be generated **after the final successful compile and after all
source/PDF checks**, from the exact bytes of `paper/main.pdf`:

```bash
python _utils/pdf_snapshot_report.py sync paper/main.pdf --report COMPILE_REPORT.md
python _utils/pdf_snapshot_report.py check paper/main.pdf --report COMPILE_REPORT.md
```

Do not manually type or reuse a page count.  If `main.pdf` changes after the
report is written, regenerate the report.  The embedded SHA-256, byte count and
page count must all match the same final PDF snapshot.

### Step 9: 大数据竞赛提交包（CLAUDE.md 含 `MH_BIGDATA=1` 时必做，否则跳过）

最终 PDF 与编译报告都完成之后：

```bash
if grep -q 'MH_BIGDATA=1' CLAUDE.md 2>/dev/null; then
  python _utils/bigdata_package.py
  PK=$?   # 0=已生成 1=缺论文或代码 2=不是大数据竞赛工作区
  [ -f _utils/bigdata_package.py ] || PK=127
  case "$PK" in 0) cat "提交包/提交说明.md" ;; *) echo "❌ 提交包没生成（退出码 $PK），按上面的提示处理" ;; esac
fi
```

- 在 `COMPILE_REPORT.md` 末尾加"提交包"一节：官方要分别上传的四项（论文 PDF、承诺书、支撑材料压缩包、按题目要求单独上传的计算结果）、支撑材料大小、结果文件/代码/附录/论文格式的核对结论、还要队员做的事（承诺书签字、补参赛编号等）。
- `提交说明.md` 里“论文格式”一项没通过（第二页不是目录、页码不从正文第一页的 1 开始、有页眉、编译日志有报错等）时，这是官方规定会取消评奖资格的问题：回到 `paper/main.tex` 修好（大数据模板 `\end{abstract}` 之后那一行目录不能删），重新编译后再跑一次本步。
- 本步只读 `code/` 和 `submission/`，不改它们；核对没通过的项如实写进报告，交给用户决定是否回到编程步骤修。承诺书由队员签字，不生成、不代签。

## Key Rules

- No latexmk — manual step-by-step compilation
- Do not delete .bbl file after compilation (bibliography data)
- Figure paths auto-corrected by compile_utils.sh: `figures/` → `../figures/`
- CUMCM 2026 官方提交参考为正文 ≤30 页；本地生成超页只提醒，不阻断、不自动压缩
- Anonymous: no team info in body（统计建模默认匿名版：不排封面与致谢，PDF 不含学校、队员、指导老师）
- 统计建模另产出 `paper/数据及其他材料.zip`（非必传，打包失败只提示）
- Primary output: `paper/main.pdf`, temp files: `_tmp/`

结束前确认 Step 7 无明确错误、无未完成的工具检查，且 `pdf_snapshot_report.py check` 与最终 PDF 一致。小文件不等于坏文件，不以字节数判定编译成功。
