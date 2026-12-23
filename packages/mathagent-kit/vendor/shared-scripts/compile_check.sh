#!/bin/bash
# compile_check.sh — Post-compilation quality checks
# Usage: bash _utils/compile_check.sh paper/
# Checks: PDF exists, references, overflow, missing glyphs, directory policy,
# abstracts, bibliography, unused figures, figure stacking

PAPER_DIR="${1:-paper}"
EXIT_CODE=0
CHECKS_UNAVAILABLE=0
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8

# ⛔ 检测可用 Python（Windows 上 python3 常是 Microsoft Store stub：不执行代码、退出码非0）。
#   历史 bug：本脚本裸用 python3 跑内嵌检查，stub 环境下检查没真跑却因退出码非0 触发 EXIT_CODE=1，
#   且 2>/dev/null 吞掉 stub 提示 → AI 看到 "(see above)" 后空无一物 → 死循环。与 compile_utils.sh 对齐。
PYTHON=""
for _py in "$MH_PYTHON" python python3 py; do
    [ -z "$_py" ] && continue
    if command -v "$_py" >/dev/null 2>&1 && "$_py" -c "import sys" >/dev/null 2>&1; then
        PYTHON="$_py"
        break
    fi
done
[ -z "$PYTHON" ] && { echo "[CHECK_UNAVAILABLE] No working Python runtime"; exit 3; }

run_python_check() {
    local output status
    output=$("$PYTHON" "$@" 2>&1)
    status=$?
    printf '%s\n' "$output"
    if [ "$status" -ne 0 ] && { [ "$status" -ne 1 ] || [[ "$output" == *"[CHECK_UNAVAILABLE]"* ]] || [[ "$output" == *"Traceback (most recent call last)"* ]]; }; then
        CHECKS_UNAVAILABLE=1
        echo "[CHECK_UNAVAILABLE] Checker did not complete; restore the tool before changing content"
    fi
    return "$status"
}

echo "=== Post-compile checks ($PAPER_DIR) ==="

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# The host may set MSYS_NO_PATHCONV/MSYS2_ARG_CONV_EXCL. Pass native-compatible
# paths explicitly instead of relying on Git Bash's implicit argument rewriting.
if command -v cygpath >/dev/null 2>&1; then
    SCRIPT_DIR="$(cygpath -m "$SCRIPT_DIR")"
    PAPER_DIR="$(cygpath -m "$PAPER_DIR")"
fi

# 学术论文（工作区有写作档案 .mh/writing_spec.json 的 profile 段）不跑竞赛专用检查：符号说明版式、模型假设版式、
# 摘要 600–800 字/加粗/单页（论证逻辑与文理分型第 5 期，与 writing_check.sh 同一识别）。竞赛工作区没有写作档案，照旧全跑。
ACADEMIC=0
for _spec in ".mh/writing_spec.json" "$PAPER_DIR/../.mh/writing_spec.json"; do
    if [ -f "$_spec" ] && "$PYTHON" -c "import json,sys; d=json.load(open(sys.argv[1],encoding='utf-8')); p=d.get('profile') if isinstance(d,dict) else None; sys.exit(0 if isinstance(p,dict) and p.get('genre') else 1)" "$_spec" 2>/dev/null; then
        ACADEMIC=1
        break
    fi
done

# Validate structure, not byte count; never rewrite a valid small vector PDF.
if [ ! -f "$SCRIPT_DIR/paper_source_scope.py" ] || [ ! -f "$SCRIPT_DIR/compile_source_check.py" ]; then
    echo "[CHECK_UNAVAILABLE] missing active-source/compile checker dependency"
    exit 3
fi
SOURCE_LIST=$(run_python_check "$SCRIPT_DIR/paper_source_scope.py" "$PAPER_DIR") || { printf '%s\n' "$SOURCE_LIST"; echo "[CHECK_UNAVAILABLE] source resolution failed"; exit 3; }
SOURCE_LIST="${SOURCE_LIST//$'\r'/}"
mapfile -t ACTIVE_TEX <<< "$SOURCE_LIST"
run_python_check "$SCRIPT_DIR/compile_source_check.py" "$PAPER_DIR"
SOURCE_STATUS=$?
[ "$SOURCE_STATUS" -eq 3 ] && exit 3
[ "$SOURCE_STATUS" -ne 0 ] && EXIT_CODE=1
export PYTHONPATH="$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}"

# 2. Undefined references
undef_refs=$(grep -Ec '(Reference|Citation).*undefined|There were undefined references' "$PAPER_DIR/main.log" 2>/dev/null || true)
undef_refs=${undef_refs:-0}
echo "  Undefined references: $undef_refs"
[ "$undef_refs" -gt 0 ] && echo "  FAIL: $undef_refs undefined references — PDF shows [?]" && EXIT_CODE=1

# 2.5 LaTeX compilation errors (CRITICAL — must fix before accepting)
echo "--- LaTeX errors ---"
LATEX_ERRORS=0
if [ -f "$PAPER_DIR/main.log" ]; then
    # Bad math environment delimiter
    bad_math=$(grep -c 'Bad math environment delimiter\|Missing \$ inserted\|Display math should end\|begin{document} ended by' "$PAPER_DIR/main.log" 2>/dev/null || true)
    bad_math=${bad_math:-0}
    [ "$bad_math" -gt 0 ] && echo "  CRITICAL: $bad_math math environment errors — fix \$...\$ delimiters in .tex files" && LATEX_ERRORS=$((LATEX_ERRORS + bad_math))

    # Not allowed in LR mode (usually math in wrong context)
    lr_mode=$(grep -c 'Not allowed in LR mode\|Not in outer par mode' "$PAPER_DIR/main.log" 2>/dev/null || true)
    lr_mode=${lr_mode:-0}
    [ "$lr_mode" -gt 0 ] && echo "  CRITICAL: $lr_mode LR mode errors — check math/float placement" && LATEX_ERRORS=$((LATEX_ERRORS + lr_mode))

    # Undefined control sequence (missing package or typo)
    undef_cs=$(grep -c 'Undefined control sequence' "$PAPER_DIR/main.log" 2>/dev/null || true)
    undef_cs=${undef_cs:-0}
    if [ "$undef_cs" -gt 0 ]; then
        echo "  CRITICAL: $undef_cs undefined control sequences — PDF may be stale or missing content"
        LATEX_ERRORS=$((LATEX_ERRORS + undef_cs))
    fi

    # Any remaining TeX error line is fatal.  A stale main.pdf can otherwise
    # survive a failed compile and make the release gate appear green.
    generic_errors=$(grep -c '^!' "$PAPER_DIR/main.log" 2>/dev/null || true)
    generic_errors=${generic_errors:-0}
    if [ "$generic_errors" -gt 0 ] && [ "$LATEX_ERRORS" -eq 0 ]; then
        echo "  CRITICAL: $generic_errors TeX error line(s) found in main.log"
        grep '^!' "$PAPER_DIR/main.log" 2>/dev/null | head -8 | sed 's/^/    /'
        LATEX_ERRORS=$generic_errors
    fi

    # Missing package
    missing_pkg=$(grep -oP 'File .* not found\.|LaTeX Error: File .* not found' "$PAPER_DIR/main.log" 2>/dev/null | head -5)
    [ -n "$missing_pkg" ] && echo "  CRITICAL: missing packages:" && echo "$missing_pkg" | sed 's/^/    /' && LATEX_ERRORS=$((LATEX_ERRORS + 1))

    # Font not found
    font_err=$(grep -c 'Font.*not found\|cannot find font' "$PAPER_DIR/main.log" 2>/dev/null || true)
    font_err=${font_err:-0}
    if [ "$font_err" -gt 0 ]; then
        echo "  FAIL: $font_err missing-font error line(s)"
        EXIT_CODE=1
    fi

    # Extract specific error locations for Claude to fix
    if [ "$LATEX_ERRORS" -gt 0 ]; then
        echo ""
        echo "  ============================================================"
        echo "  CRITICAL: $LATEX_ERRORS LaTeX errors found — MUST FIX"
        echo "  ============================================================"
        echo "  Error locations (from main.log):"
        grep -B1 'Bad math\|Missing \$ inserted\|begin{document} ended\|Not allowed in LR mode' "$PAPER_DIR/main.log" 2>/dev/null | grep -E '^\./|^l\.' | head -20 | sed 's/^/    /'
        echo "  ============================================================"
        echo ""
        EXIT_CODE=1
    fi
fi

# 3. Overfull hbox: visible clipping is a release blocker.
echo "--- Horizontal overflow check ---"
if [ -f "$PAPER_DIR/main.log" ]; then
    HBOX_REPORT=$(PAPER_LOG="$PAPER_DIR/main.log" "$PYTHON" - <<'PYEOF'
import os, re, sys
from pathlib import Path

log = Path(os.environ["PAPER_LOG"]).read_text(encoding="utf-8", errors="ignore")
items = []
for match in re.finditer(r"Overfull \\hbox \(([0-9.]+)pt too wide\)([^\n]*)", log):
    items.append((float(match.group(1)), match.group(2).strip() or "(location unavailable)"))
print(f"  Overfull hbox: {len(items)}")
for amount, context in sorted(items, reverse=True)[:10]:
    level = "FAIL" if amount > 5.0 else "WARN"
    print(f"  {level}: {amount:.2f}pt too wide {context}")
sys.exit(1 if any(amount > 5.0 for amount, _ in items) else 0)
PYEOF
    )
    HBOX_STATUS=$?
    printf '%s\n' "$HBOX_REPORT"
    if [ "$HBOX_STATUS" -ne 0 ]; then
        echo "  FAIL: horizontal overflow exceeds 5pt; split formulas/tables before release"
        EXIT_CODE=1
    fi
fi

# 3.1 Missing glyphs produce blank squares or silently lost characters.
missing_chars=$(grep -c 'Missing character:' "$PAPER_DIR/main.log" 2>/dev/null || true)
missing_chars=${missing_chars:-0}
echo "  Missing characters: $missing_chars"
if [ "$missing_chars" -gt 0 ]; then
    echo "  FAIL: PDF contains missing glyphs; replace unsupported Unicode or fix the font/listing"
    grep 'Missing character:' "$PAPER_DIR/main.log" 2>/dev/null | sort -u | head -12 | sed 's/^/    /'
    EXIT_CODE=1
fi

# 3.2 Accidental underline and Chinese font-shape substitution are advice. The common
# cause is loading ulem without normalem or asking a CJK family for a missing
# bold shape; both can look acceptable in source while rendering visibly wrong.
echo "--- Typography consistency check ---"
if [ -f "$SCRIPT_DIR/latex_typography_check.py" ]; then
    run_python_check "$SCRIPT_DIR/latex_typography_check.py" "$PAPER_DIR" || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
    EXIT_CODE=1
fi

# Tiny TeX rounding overflow is not visible clipping.
"$PYTHON" - "$PAPER_DIR/main.log" <<'PYEOF'
import re, sys
from pathlib import Path
log = Path(sys.argv[1])
if not log.is_file():
    print("[CHECK_UNAVAILABLE] missing final LaTeX log")
    sys.exit(3)
amounts = [float(x) for x in re.findall(r'Overfull \\vbox \(([-+\d.]+)pt too high\)', log.read_text(encoding='utf-8', errors='replace'))]
bad = [x for x in amounts if x > 5.0]
if bad:
    print("FAIL: substantial vertical overflow:", bad)
elif amounts:
    print("WARN: sub-5pt vertical overflow; inspect rendered page, do not truncate tables")
sys.exit(1 if bad else 0)
PYEOF
VBOX_STATUS=$?
[ "$VBOX_STATUS" -eq 3 ] && exit 3
[ "$VBOX_STATUS" -ne 0 ] && EXIT_CODE=1

# 3.5.1 Interior pages with only a stranded line are release blockers. Text
# extraction is combined with a low-resolution render so full-page figures are
# not mistaken for blank pages.
echo "--- Sparse interior page check ---"
if [ -f "$PAPER_DIR/main.pdf" ]; then
    if [ -f "$SCRIPT_DIR/pdf_page_density_check.py" ]; then
        DENSITY_ARGS=("$PAPER_DIR/main.pdf")
        # 学术论文：前置部分（罗马页码）、致谢/附录等短节、双面排版的空白偶数页只提示，不判正文空白页（第 8 期真实样稿）
        if [ "$ACADEMIC" -eq 1 ]; then
            DENSITY_ARGS+=("--academic")
            # 按章排版（学位论文有 \chapter）每章另起一页：上一章末页只剩几行是正常版式，只提示
            if [ "${#ACTIVE_TEX[@]}" -gt 0 ] \
               && grep -hv '^[[:space:]]*%' "${ACTIVE_TEX[@]}" 2>/dev/null </dev/null | grep -q '\\chapter'; then
                DENSITY_ARGS+=("--chapter-layout")
            fi
        fi
        run_python_check "$SCRIPT_DIR/pdf_page_density_check.py" "${DENSITY_ARGS[@]}" || EXIT_CODE=1
    else
        CHECKS_UNAVAILABLE=1
        echo "[CHECK_UNAVAILABLE] Required checker missing"
        EXIT_CODE=1
    fi
else
    echo "  FAIL: main.pdf missing; blank-page layout could not be verified"
    EXIT_CODE=1
fi

# 3.6 Tall table detection (tables with many rows that might overflow)
echo "--- Tall table check ---"
for f in "${ACTIVE_TEX[@]}"; do
    [ -f "$f" ] || continue
    bn=$(basename "$f")
    echo "$bn" | grep -qi 'appendix\|附录\|A_code' && continue
    "$PYTHON" - "$f" "$bn" <<'PYEOF'
import re, sys
with open(sys.argv[1], 'r', encoding='utf-8', errors='ignore') as fh:
    content = fh.read()
for m in re.finditer(r'\\begin\{tabular\}.*?\\end\{tabular\}', content, re.DOTALL):
    block = m.group()
    rows = block.count('\\\\')
    if rows > 20:
        start = max(0, m.start() - 200)
        before = content[start:m.start()]
        cap = re.search(r'\\caption\{([^}]{0,50})', before)
        cap_text = cap.group(1) if cap else '(unknown)'
        print(f'  WARN: {sys.argv[2]} has {rows}-row table "{cap_text}" — inspect rendered height; do not truncate solely by row count')
PYEOF
    [ $? -ne 0 ] && { CHECKS_UNAVAILABLE=1; echo "[CHECK_UNAVAILABLE] table advice could not be evaluated"; }
done

# 4. Modeling-paper structural policies: no directory pages and no unnumbered display math.
# Comments do not count; the Python checker understands escaped percent signs.
echo "--- Modeling structure policy ---"
if [ -f "$SCRIPT_DIR/modeling_tex_policy.py" ]; then
    run_python_check "$SCRIPT_DIR/modeling_tex_policy.py" check "$PAPER_DIR" || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
    EXIT_CODE=1
fi

# 4.1 Notation layout: one short lead sentence, then the complete table, with
# no model prose stranded after a multipage longtable.
echo "--- Symbol layout policy ---"
if [ "$ACADEMIC" -eq 1 ]; then
    echo "  INFO: 学术论文不按竞赛的符号说明版式查"
elif [ -f "$SCRIPT_DIR/symbol_layout_check.py" ]; then
    run_python_check "$SCRIPT_DIR/symbol_layout_check.py" "$PAPER_DIR" || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
    EXIT_CODE=1
fi

# 4.2 Assumption layout: concise numbered real-world simplifications only.
echo "--- Assumption layout policy ---"
if [ "$ACADEMIC" -eq 1 ]; then
    echo "  INFO: 学术论文不按竞赛的模型假设版式查（研究假设是正文论证）"
elif [ -f "$SCRIPT_DIR/assumption_layout_check.py" ]; then
    run_python_check "$SCRIPT_DIR/assumption_layout_check.py" "$PAPER_DIR" || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
    EXIT_CODE=1
fi

# 5. Abstract release gate.  The shared checker auto-detects Chinese/English and
# competition profile, checks restrained emphasis and (for Chinese LaTeX
# papers) verifies that the compiled abstract begins and ends on one page.
echo "--- Abstract length, emphasis and page check ---"
if [ "$ACADEMIC" -eq 1 ]; then
    echo "  INFO: 学术论文不按竞赛摘要口径查（600–800 字、加粗、收在一页）；摘要写法由后台写作检查查（WRITING_CHECK.md）"
elif [ -f "$SCRIPT_DIR/abstract_emphasis_check.py" ]; then
    run_python_check "$SCRIPT_DIR/abstract_emphasis_check.py" --compiled "$PAPER_DIR" || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
    EXIT_CODE=1
fi

# 6. Bibliography
if [ -f "$PAPER_DIR/main.tex" ]; then
    # 5.5 Template integrity check — auto-detect template type and check its specific features
    echo "--- Template integrity (auto-detect) ---"

    # Detect template type from documentclass
    TMPL_TYPE="unknown"
    grep -q 'cumcmthesis' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="cumcm"
    grep -q 'gmcmthesis' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="huawei"
    grep -q 'MathorCupmodeling' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="mathorcup"
    grep -q 'JXUSTmodeling' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="huashubei"
    grep -q 'yrdmcm' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="changsanjiao"
    grep -q 'neepumcm' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="diangongbei"
    grep -q 'nemcmthesis' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="dongsansheng"
    grep -q 'mcmthesis' "$PAPER_DIR/main.tex" 2>/dev/null && [ "$TMPL_TYPE" = "unknown" ] && TMPL_TYPE="mcm"
    grep -q 'apmcmthesis' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="apmcm"
    # 学术论文（有写作档案）不按“统计建模”字样、\listoftables 宽松识别：学位论文模板本来就有表格清单
    # （第 8 期真实样稿：硕士论文被认成统计建模，题目检查误报“题目为空”）。下面的明确标记照旧生效。
    if [ "$ACADEMIC" -ne 1 ]; then
        grep -qi '统计建模\|natbib.*numbers.*square.*super\|listoftables\|ABSTRACT_PROFILE=stats' "$PAPER_DIR/main.tex" 2>/dev/null && TMPL_TYPE="stats"
    fi
    # 统计建模档的硬性检查只认明确标记（模板第 2 行或工作区 CLAUDE.md），
    # 论文里出现“统计建模”字样只沿用旧的宽松识别，不触发下面的新要求。
    # 模板标记 10-16 起不带软件名（ABSTRACT_PROFILE=stats）；旧的 MODEX_ABSTRACT_PROFILE=stats 也含这一段，照认。
    STATS_MODE=0
    if grep -q 'ABSTRACT_PROFILE=stats' "$PAPER_DIR/main.tex" 2>/dev/null \
       || grep -q 'MH_STATS_MODE=1' "$PAPER_DIR/../CLAUDE.md" 2>/dev/null; then
        STATS_MODE=1
        TMPL_TYPE="stats"
    fi
    # 五一杯：cumcmthesis + withoutpreface + 承诺书
    if [ "$TMPL_TYPE" = "cumcm" ] && grep -q 'withoutpreface' "$PAPER_DIR/main.tex" 2>/dev/null && grep -q '五一' "$PAPER_DIR/main.tex" 2>/dev/null; then
        TMPL_TYPE="wuyi"
    fi
    # 华中杯必须有明确赛事标识；普通国赛电子版同样会使用 withoutpreface，不能据此误判。
    if [ "$TMPL_TYPE" = "cumcm" ] && grep -q '华中杯' "$PAPER_DIR/main.tex" 2>/dev/null; then
        TMPL_TYPE="huazhong"
    fi
    echo "  Detected template: $TMPL_TYPE"

    # --- Package conflict check (all templates) ---
    echo "--- Package conflict check ---"
    # ⛔ 先去掉注释再查：国赛、五一杯模板自带一行注释“不要加 \usepackage{cite} — 和 natbib 冲突”，
    #    不去注释时每篇都会报 CRITICAL（误报），模型只好去改模板注释或误删 natbib。
    MAIN_TEX_NOCOMMENT=$(sed -e 's/^%.*$//' -e 's/\([^\\]\)%.*$/\1/' "$PAPER_DIR/main.tex" 2>/dev/null)
    if printf '%s\n' "$MAIN_TEX_NOCOMMENT" | grep -q '\\usepackage{cite}' && printf '%s\n' "$MAIN_TEX_NOCOMMENT" | grep -q '\\usepackage.*{natbib}'; then
        echo "  CRITICAL: cite + natbib both loaded — these packages CONFLICT, remove \\usepackage{cite}"
        EXIT_CODE=1
    fi
    # Check for packages duplicated between main.tex and cls
    for pkg in subcaption float graphicx booktabs caption; do
        if grep -q "\\\\usepackage.*{.*$pkg.*}" "$PAPER_DIR/main.tex" 2>/dev/null; then
            case "$TMPL_TYPE" in
                cumcm|wuyi|huazhong) # cumcmthesis.cls loads subcaption, float, graphicx, booktabs
                    case "$pkg" in subcaption|float|graphicx|booktabs)
                        echo "  WARN: $pkg duplicated (cls already loads it)" ;;
                    esac ;;
                huashubei) # JXUSTmodeling.cls loads subcaption, caption, booktabs, multirow, graphicx, placeins
                    case "$pkg" in subcaption|caption|booktabs|graphicx)
                        echo "  WARN: $pkg duplicated (cls already loads it)" ;;
                    esac ;;
                changsanjiao|diangongbei) # yrdmcm/neepumcm.cls loads graphicx, booktabs, colortbl, xcolor
                    case "$pkg" in graphicx|booktabs)
                        echo "  WARN: $pkg duplicated (cls already loads it)" ;;
                    esac ;;
            esac
        fi
    done

    # --- Per-template specific checks ---
    case "$TMPL_TYPE" in
        wuyi)
            echo "--- 五一杯 specific checks ---"
            grep -q '承诺书' "$PAPER_DIR/main.tex" && echo "  OK: 承诺书页存在" || { echo "  CRITICAL: 五一杯缺少承诺书页"; EXIT_CODE=1; }
            grep -q 'image2' "$PAPER_DIR/main.tex" && echo "  OK: 封面 logo (image2) 存在" || { echo "  CRITICAL: 五一杯缺少封面 logo"; EXIT_CODE=1; }
            grep -q '关键词' "$PAPER_DIR/main.tex" && echo "  OK: 关键词位置存在" || { echo "  CRITICAL: 五一杯缺少关键词"; EXIT_CODE=1; }
            grep -q 'withoutpreface' "$PAPER_DIR/main.tex" && echo "  OK: withoutpreface 选项存在" || { echo "  CRITICAL: 缺少 withoutpreface（会出现国赛承诺书）"; EXIT_CODE=1; }
            grep -q '\\maketitle' "$PAPER_DIR/main.tex" && { echo "  CRITICAL: 五一杯不应有 \\maketitle（会和手写承诺书冲突）"; EXIT_CODE=1; } || echo "  OK: 无 \\maketitle"
            grep -q '五一数学建模竞赛' "$PAPER_DIR/main.tex" && echo "  OK: 五一杯标题存在" || { echo "  CRITICAL: 缺少'五一数学建模竞赛'标题 — main.tex 可能被重写了"; EXIT_CODE=1; }
            # 检查 image2 文件是否存在
            if [ -f "$PAPER_DIR/image2.png" ] || [ -f "$PAPER_DIR/image2.jpg" ] || [ -f "figures/image2.png" ]; then
                echo "  OK: image2 图片文件存在"
            else
                echo "  CRITICAL: image2 图片文件不存在 — 封面 logo 会显示为空"
                EXIT_CODE=1
            fi
            ;;
        huazhong)
            echo "--- 华中杯 specific checks ---"
            grep -q 'cumcmthesis' "$PAPER_DIR/main.tex" && echo "  OK: 使用 cumcmthesis cls" || { echo "  CRITICAL: 华中杯未使用 cumcmthesis"; EXIT_CODE=1; }
            grep -q 'withoutpreface' "$PAPER_DIR/main.tex" && echo "  OK: withoutpreface 选项存在" || { echo "  CRITICAL: 缺少 withoutpreface"; EXIT_CODE=1; }
            grep -q '\\begin{abstract}' "$PAPER_DIR/main.tex" && echo "  OK: 使用 abstract 环境" || echo "  WARN: 华中杯应使用 \\begin{abstract} 环境"
            grep -q 'thebibliography' "$PAPER_DIR/main.tex" && echo "  OK: 使用 thebibliography" || echo "  WARN: 华中杯应使用 thebibliography 环境"
            ;;
        mathorcup)
            echo "--- MathorCup specific checks ---"
            grep -q 'MathorCupmodeling' "$PAPER_DIR/main.tex" && echo "  OK: 使用 MathorCupmodeling cls" || { echo "  CRITICAL: MathorCup 未使用正确 cls"; EXIT_CODE=1; }
            grep -q '\\bianhao\|\\tihao\|\\timu' "$PAPER_DIR/main.tex" && echo "  OK: 队伍信息命令存在" || { echo "  CRITICAL: MathorCup 缺少队伍信息"; EXIT_CODE=1; }
            grep -q '\\maketitle' "$PAPER_DIR/main.tex" && { echo "  CRITICAL: MathorCup 不应有独立封面 \\maketitle"; EXIT_CODE=1; } || echo "  OK: 无独立封面"
            ;;
        stats)
            echo "--- 统计建模 specific checks ---"
            if [ "$STATS_MODE" -ne 1 ]; then
                # 只有“统计建模”字样、没有模板/工作区标记：不套用 2026 统计建模须知的硬性要求。
                grep -q 'cline{2-2}' "$PAPER_DIR/main.tex" && echo "  OK: cover page \\cline present" || echo "  WARN: cover page \\cline missing"
                echo "  WARN: 未见统计建模模板标记（ABSTRACT_PROFILE=stats）或工作区标记（MH_STATS_MODE=1），目录/匿名/英文摘要检查未执行"
            else
                # 2026 参赛须知：章节目录 + 表格和插图清单；官方 PDF 匿名（无封面、无致谢）；
                # 英文摘要只在工作区开关 MH_STATS_EN_ABSTRACT=1 时要求。按最终 PDF 文字核对。
                run_python_check - "$PAPER_DIR" "$SCRIPT_DIR" <<'PYEOF' || EXIT_CODE=1
import re
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[2])
from paper_source_scope import active_sources, strip_comments

paper = Path(sys.argv[1])
pdf = paper / "main.pdf"
claude = paper.parent / "CLAUDE.md"
claude_text = claude.read_text(encoding="utf-8", errors="ignore") if claude.is_file() else ""
source = "\n".join(strip_comments(path.read_text(encoding="utf-8", errors="ignore")) for path in active_sources(paper))
full = bool(re.search(r"\\mhfulltrue(?![A-Za-z@])", source))
want_en = bool(re.search(r"MH_STATS_EN_ABSTRACT\s*=\s*1\b", claude_text))
fails, warns = [], []
for command, label in (("tableofcontents", "目录"), ("listoftables", "表格清单"), ("listoffigures", "插图清单")):
    if not re.search(r"\\" + command + r"(?![A-Za-z@])", source):
        fails.append(f"论文源码缺少 \\{command}（{label}）；按统计建模模板放在 main.tex 的摘要之后、正文之前")
if not pdf.is_file():
    print("  FAIL: main.pdf 不存在，无法核对目录、表格和插图清单与匿名要求")
    sys.exit(1)
try:
    from abstract_emphasis_check import _page_texts
    pages = _page_texts(pdf)
except Exception as exc:  # 没有可用的 PDF 文字提取工具：如实报告没查成
    print(f"[CHECK_UNAVAILABLE] 无法读取 main.pdf 文字：{exc}")
    sys.exit(3)
flat = "".join(re.sub(r"[\s　]+", "", page) for page in pages)
if "目录" not in flat:
    fails.append("PDF 中没有“目　录”页（2026 参赛须知要求章节目录，到三级标题）")
if "表格和插图清单" not in flat:
    fails.append("PDF 中没有“表格和插图清单”（2026 参赛须知要求，先列表格、后列插图）")
heading = lambda pattern: any(re.search(pattern, page) for page in pages)
if full:
    warns.append("main.tex 打开了 \\mhfulltrue（完整版，含封面与致谢）：只能作存档参考，官方提交须用匿名版")
else:
    leaked = [token for token in ("参赛学校", "参赛队员", "指导老师", "[学校名称]") if token in flat]
    if leaked:
        fails.append("匿名版 PDF 出现身份信息字样：" + "、".join(leaked) + "（官方提交 PDF 不得有封面和学校、队员、指导老师信息）")
    if heading(r"(?m)^[ \t　]*致[ \t　]*谢[ \t　]*$"):
        fails.append("匿名版 PDF 含“致谢”（官方提交 PDF 不排致谢；完整版才排）")
has_en = heading(r"(?mi)^[ \t]*abstract[ \t]*$")
if want_en and not has_en:
    fails.append("工作区要求英文摘要（MH_STATS_EN_ABSTRACT=1），但 PDF 中没有英文摘要：取消 main.tex 里 \\mhenabstracttrue 的注释并写英文摘要")
if not want_en and has_en:
    warns.append("未开启英文摘要开关却排了英文摘要（2026 须知不要求，默认不写）")
for item in warns:
    print(f"  WARN: {item}")
for item in fails:
    print(f"  FAIL: {item}")
if not fails:
    english = "已按开关排英文摘要" if want_en else "未要求英文摘要"
    anonymity = "完整版" if full else "匿名版无封面、无致谢"
    print(f"  OK: 统计建模：目录、表格和插图清单齐全；{anonymity}；{english}")
sys.exit(1 if fails else 0)
PYEOF
            fi
            ;;
        dongsansheng)
            echo "--- 东三省 specific checks ---"
            grep -q 'nemcmthesis' "$PAPER_DIR/main.tex" && echo "  OK: 使用 nemcmthesis cls" || { echo "  CRITICAL: 未使用 nemcmthesis"; EXIT_CODE=1; }
            grep -q '\\ttle\|\\title' "$PAPER_DIR/main.tex" && echo "  OK: 标题命令存在" || echo "  WARN: 缺少标题"
            grep -q '\\makecoverpage' "$PAPER_DIR/main.tex" && echo "  OK: 封面生成命令存在" || echo "  WARN: 缺少 \\makecoverpage"
            ;;
        huawei)
            echo "--- 华为杯 specific checks ---"
            grep -q 'gmcmthesis' "$PAPER_DIR/main.tex" && echo "  OK: 使用 gmcmthesis cls" || { echo "  CRITICAL: 华为杯未使用 gmcmthesis"; EXIT_CODE=1; }
            ;;
        *)
            echo "  (no template-specific checks for $TMPL_TYPE)"
            ;;
    esac

    # Bibliography location, custom filenames, optional citation arguments and
    # BibTeX/Biber output were checked by compile_source_check.py.
fi


# 7.5 Citation format check (上标/顺序)
echo "--- Citation format check ---"
# 7.5.1 检查是否有 \cite{} 被标点符号包围但没有上标（GB/T 7714 要求上标）
# 中文论文要求引用用上标，所以 \cite{} 前面应该是 \upcite{} 或 \textsuperscript{\cite{}}
# 检查 main.tex 的 bibliographystyle 和 \cite 用法
# natbib 的 super 选项写在包名前面（\usepackage[numbers,square,super]{natbib}），
# 旧正则只认“natbib…super”的先后顺序，会把上标引用误报成非上标。
if grep -q '\\bibliographystyle{gbt7714\|plainnat.*super\|natbib.*super' "$PAPER_DIR/main.tex" 2>/dev/null \
   || grep -Eq '\\usepackage\[[^]]*super[^]]*\]\{natbib\}|\\setcitestyle\{[^}]*super' "$PAPER_DIR/main.tex" 2>/dev/null; then
    echo "  OK: 使用上标引用样式 (gbt7714-numerical / natbib super)"
elif grep -q '\\bibliographystyle{plainnat}\|\\bibliographystyle{plain}\|\\bibliographystyle{unsrt}' "$PAPER_DIR/main.tex" 2>/dev/null; then
    # 非上标样式 - 检查是否手动用 \upcite 或 \textsuperscript
    upcite_count=$(grep -roh '\\upcite{\|\\textsuperscript{\\cite' "${ACTIVE_TEX[@]}" 2>/dev/null | wc -l)
    plain_cite_count=$(grep -roh '[^t]\\cite{' "${ACTIVE_TEX[@]}" 2>/dev/null | wc -l)
    if [ "$upcite_count" -eq 0 ] && [ "$plain_cite_count" -gt 0 ]; then
        echo "  WARN: $plain_cite_count citations may not use superscript; check the selected competition/template, not a universal style"
        echo "  Fix: 改用 \\bibliographystyle{gbt7714-numerical} 或把 \\cite{x} 改为 \\upcite{x} / \\textsuperscript{\\cite{x}}"
    else
        echo "  OK: citations use superscript ($upcite_count superscript, $plain_cite_count plain)"
    fi
fi

# Citation ordering/merging is a style advisory; the bibliography engine owns
# final numbering. Do not infer citation numbers from alphabetic file order.


# 8. Unused PDF figures
echo "--- Unused figures ---"
unused=0
for pdf in figures/*.pdf; do
    [ -f "$pdf" ] || continue
    bn=$(basename "$pdf")
    grep -rq "$bn" "${ACTIVE_TEX[@]}" 2>/dev/null || { echo "  WARN: $bn not referenced"; unused=$((unused + 1)); }
done
[ "$unused" -eq 0 ] && echo "  OK: all figures referenced"

# Missing graphics (including extensionless includes) and empty floats are
# checked against the active source tree by compile_source_check.py.


# 9. Figure narrative depth (same checker as writing_check.sh)
echo "--- Figure stacking ---"
FIG_NARRATIVE=""
for candidate in "$SCRIPT_DIR/figure_narrative_check.py" _utils/figure_narrative_check.py skills/shared-scripts/figure_narrative_check.py; do
    [ -f "$candidate" ] && { FIG_NARRATIVE="$candidate"; break; }
done
if [ -n "$FIG_NARRATIVE" ]; then
    run_python_check "$FIG_NARRATIVE" "$PAPER_DIR" || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
fi

# 9.1 Reader-facing writing structure.  Keep this in compile_check as well as
# writing_check so a final compile cannot bypass the source-stage gate.
echo "--- Human-authored paper style ---"
HUMAN_STYLE=""
for candidate in "$SCRIPT_DIR/human_paper_style_check.py" _utils/human_paper_style_check.py skills/shared-scripts/human_paper_style_check.py; do
    [ -f "$candidate" ] && { HUMAN_STYLE="$candidate"; break; }
done
if [ -n "$HUMAN_STYLE" ]; then
    run_python_check "$HUMAN_STYLE" "$PAPER_DIR" || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
    EXIT_CODE=1
fi

# A late source edit must not be able to reintroduce internal workflow or
# acceptance language after writing_check.sh has already passed.
echo "--- Reader-facing language leakage ---"
AI_TELL=""
for candidate in "$SCRIPT_DIR/ai_tell_check.py" _utils/ai_tell_check.py skills/shared-scripts/ai_tell_check.py; do
    [ -f "$candidate" ] && { AI_TELL="$candidate"; break; }
done
if [ -n "$AI_TELL" ]; then
    run_python_check "$AI_TELL" || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
    EXIT_CODE=1
fi

echo "--- Final figure PDF quality ---"
FIGURE_PDF_CHECK=""
for candidate in "$SCRIPT_DIR/figure_pdf_quality_check.py" _utils/figure_pdf_quality_check.py skills/shared-scripts/figure_pdf_quality_check.py; do
    [ -f "$candidate" ] && { FIGURE_PDF_CHECK="$candidate"; break; }
done
if [ -n "$FIGURE_PDF_CHECK" ]; then
    run_python_check "$FIGURE_PDF_CHECK" figures --paper "$PAPER_DIR" --referenced-only || EXIT_CODE=1
else
    CHECKS_UNAVAILABLE=1
    echo "[CHECK_UNAVAILABLE] Required checker missing"
    EXIT_CODE=1
fi

# Multi-panel layout and small figures are not defects by themselves.
# Actual printed font size, clipping and contrast are checked above.


# 10. TikZ architecture diagram check (against plan)
tikz_exists=$([ -s figures/tikz_architecture_examples.tex ] && echo "YES" || echo "NO")
echo "  TikZ architecture diagram: $tikz_exists"
if [ "$tikz_exists" = "NO" ]; then
    for plan in PAPER_PLAN.md PROBLEM_ANALYSIS.md TOPIC_PLAN.md; do
        if [ -f "$plan" ] && grep -qi 'tikz\|架构图\|技术路线\|研究框架\|流程图\|关系图\|architecture.*diagram\|roadmap\|framework.*diagram' "$plan" 2>/dev/null; then
            echo "  WARN: plan mentions TikZ diagrams but figures/tikz_architecture_examples.tex not found"
            break
        fi
    done
fi

echo "=== Compile checks done (exit code: $EXIT_CODE) ==="

# 11. Title existence check
echo "--- Title check ---"
if [ -f "$PAPER_DIR/main.tex" ] && { [ "${STATS_MODE:-0}" -eq 1 ] || { [ "${TMPL_TYPE:-unknown}" = "stats" ] && ! grep -q '\\title{' "$PAPER_DIR/main.tex" 2>/dev/null; }; }; then
    # 统计建模模板不用 \title：题目写在 \newcommand{\mhpapertitle}{...}，摘要页和正文首页手排；
    # 旧版模板则是正文前用方正小标宋居中排的一段。
    STATS_TITLE=$("$PYTHON" - "$PAPER_DIR/main.tex" "$SCRIPT_DIR" <<'PYEOF'
import re
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[2])
from paper_source_scope import strip_comments

text = strip_comments(Path(sys.argv[1]).read_text(encoding="utf-8", errors="ignore"))
match = re.search(r"\\(?:re)?newcommand\s*\{?\\mhpapertitle\}?\s*\{((?:[^{}]|\{[^{}]*\})*)\}", text)
candidates = [match.group(1)] if match else []
if not match:
    body = text[text.find("\\begin{document}"):]
    for block in re.findall(r"\\begin\{center\}(.*?)\\end\{center\}", body, re.S):
        if "\\fzxbsong" in block and not re.search(r"统计建模大赛|参\s*赛\s*作\s*品|参赛学校", block):
            candidates.append(block)
            break
title = candidates[0] if candidates else ""
title = re.sub(r"\\(?:zihao|setlength|linespread|fontsize|vspace\*?|hspace\*?)\s*(?:\{[^{}]*\}\s*)*", "", title)
title = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", "", title)
print(re.sub(r"[{}\s\u3000]", "", title).replace("[论文标题]", ""))
PYEOF
)
    STATS_TITLE_STATUS=$?
    STATS_TITLE="${STATS_TITLE//$'\r'/}"
    if [ "$STATS_TITLE_STATUS" -ne 0 ]; then
        CHECKS_UNAVAILABLE=1
        echo "[CHECK_UNAVAILABLE] 统计建模题目检查没有跑成，先修复检查环境"
    elif [ -n "$STATS_TITLE" ]; then
        echo "  OK: 统计建模论文题目已填写（模板手排题目，不使用 \\title）"
    else
        echo "  FAIL: 统计建模论文题目为空或仍是占位符；在 main.tex 的 \\newcommand{\\mhpapertitle}{...} 里填写题目" && EXIT_CODE=1
    fi
elif [ -f "$PAPER_DIR/main.tex" ] && [ "$ACADEMIC" -eq 1 ]; then
    # 学术论文按模板实际写法查题目：中文期刊/本科/硕士模板把题目排在标题区（{\zihao{2}\heiti 题目\par}），
    # 不用 \title；ICML 用 \icmltitle。只有占位符没换掉、\title{} 为空才判失败；用户上传的学校模板
    # 题目命令各不相同，找不到只提醒（第 8 期真实样稿：硕士论文为过这条检查被加了一个不排版的 \title）。
    run_python_check - "$PAPER_DIR" "$SCRIPT_DIR" <<'PYEOF' || EXIT_CODE=1
import re
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[2])
from paper_source_scope import active_sources, strip_comments

paper = Path(sys.argv[1])
text = "\n".join(strip_comments(path.read_text(encoding="utf-8", errors="ignore")) for path in active_sources(paper))
body = text[text.find("\\begin{document}"):] if "\\begin{document}" in text else text
placeholders = ("[论文标题]", "［论文标题］", "[论文题目]", "［论文题目］", "[Paper Title]", "Paper Title Here")
left = [token for token in placeholders if token in text]
if left:
    print("  FAIL: 论文题目仍是模板占位符（" + "、".join(left) + "）；把标题区的占位符换成本文题目")
    sys.exit(1)
command = re.search(r"\\(?:title|icmltitle)\s*(?:\[[^\]]*\])?\s*\{((?:[^{}]|\{[^{}]*\})*)\}", text)
if command:
    if not re.sub(r"\\[A-Za-z@]+\*?|[{}\s~]", "", command.group(1)):
        print("  FAIL: \\title{} 为空，PDF 没有题目")
        sys.exit(1)
    print("  OK: title present")
elif re.search(r"\\zihao\{2\}\s*\\heiti\s*[^\\{}\s][^{}\n]*?\\par", body):
    print("  OK: 论文题目已填写（模板标题区手排，不用 \\title；不要为这条检查另加 \\title）")
else:
    print("  WARN: 没找到 \\title 或模板标题区；学校或期刊模板的题目命令各不相同，请在 PDF 首页确认题目")
PYEOF
elif [ -f "$PAPER_DIR/main.tex" ]; then
    if grep -q '\\title{' "$PAPER_DIR/main.tex" 2>/dev/null; then
        TITLE_CONTENT=$(grep '\\title{' "$PAPER_DIR/main.tex" | head -1 | sed 's/.*\\title{//;s/}.*//')
        TITLE_CLEAN=$(echo "$TITLE_CONTENT" | sed 's/\\[a-zA-Z]*{[^}]*}//g; s/\\[a-zA-Z]*//g; s/[[:space:]]//g')
        if [ -z "$TITLE_CLEAN" ]; then
            echo "  FAIL: \\title{} is empty — PDF has no title" && EXIT_CODE=1
        else
            echo "  OK: title present"
        fi
    elif grep -q '\\timu{\|\\ttle{\|\\biaoti{' "$PAPER_DIR/main.tex" 2>/dev/null; then
        echo "  OK: title present (non-standard command)"
    elif grep -q 'MathorCup\|nemcmthesis\|JXUSTmodeling\|neepumcm' "$PAPER_DIR/main.tex" 2>/dev/null; then
        echo "  OK: special template (title in cls-specific command)"
    else
        echo "  FAIL: no \\title command found — PDF has no title" && EXIT_CODE=1
    fi
fi

# Section-local page-break/notation policy is owned by modeling_tex_policy.py.
# Do not apply a whole-file grep to main.tex (its abstract page break is valid).


# Duplicate labels on active, comment-stripped sources were checked above.


# cref/autoref is valid when the template supplies the corresponding package.
# Undefined control sequences and actual duplicate prefixes are separate checks.


echo "=== All checks done (exit code: $EXIT_CODE) ==="
[ "$CHECKS_UNAVAILABLE" -ne 0 ] && exit 3
exit $EXIT_CODE
