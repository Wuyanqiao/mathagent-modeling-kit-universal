"""Read-only checks on the active manuscript and its exported pages.

Only directly observed document defects are errors. Scientific language,
declarations and verification scope require human review.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile, BadZipFile

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_APPENDIX = re.compile(r"^(?:附\s*录(?:\s*[A-ZＡ-Ｚ0-9]+)?|appendix|appendices)(?=$|[\s:：.、—])", re.I)
_DISCLOSURE = re.compile(r"(?:人工智能|生成式\s*AI|AI)\s*(?:工具|辅助)?\s*(?:的)?使用(?:情况|记录|声明|说明|报告)|"
                         r"(?:report on )?use of (?:generative )?AI\b|AI use (?:report|declaration)", re.I)
_INTERNAL = re.compile(r"(?<![A-Za-z0-9])L[1-4](?:[/–~-]L?[1-4])?\s*(?:级待定|参数|假设|敏感性)|"
                       r"(?<![A-Za-z0-9])(?:fig_q\d+_[A-Za-z0-9_]+|FIGURE_MANIFEST|CAPABILITY_CHECKLIST|PROBLEM_FACTS|CLAIM_TRACE|"
                       r"CROSS_PROBLEM_LEDGER|EXPERIMENT_LEDGER|PARAMETER_SOURCES|DECISION_LOG|DATA_PROFILE)"
                       r"(?![A-Za-z0-9_])|"
                       r"(?:视觉评审|备选图型|候选图型).{0,20}(?:定稿|择优)|(?:定稿|择优).{0,20}备选图型")
_STRONG = re.compile(r"完美因果|完全可靠|绝对自洽|零盲区|完全无偏|充分证实|全球首创|彻底消除|"
                     r"无过拟合|绝对鲁棒|完美解决|百分之百可靠|guaranteed optimal|perfectly causal", re.I)
_NEGATED = re.compile(
    r"(?:不(?:足以|能|会|曾|是|意味着)|并非|未(?:能|必|经|证实)|无法|没有|尚难|不能据此|避免|"
    r"\b(?:not|cannot|never|no)\b)[^，。！？；,;.!?\n]{0,16}$", re.I)
_TRIALS = re.compile(
    r"(?<![\d.])([1-9]\d{0,8})\s*(?:次|组|个)\s*(?:独立|重复|随机|蒙特卡洛|仿真|模拟|测试|试验|实验|样本|场景){1,6}"
    r"(?:中|均|，|内|观察到|记录到|\s){0,8}(?:(?:零|0\s*次|无)(?:失效|失败|违约)|全部成功|成功率(?:为|达)?\s*100(?:\.0+)?\s*[%％])")
_RAW = re.compile(r"\\(?:begin|end)\{(?:aligned|equation|cases|[bp]?matrix)\}|\\(?:frac|sqrt|mathrm)\s*\{")
_BAD_FENCE = re.compile(r"^\x60(?:python|py|matlab|julia|r|java|cpp|c\+\+|sql|json|bash)$", re.I)
_VALUE = re.compile(r"^([+-]?\d+\.\d{2,})\(([+-]?\d+(?:\.\d+)?)%\)$")
_INPUT = re.compile(r"\\(input|include)(?![A-Za-z@])\s*(?:\{([^{}]+)\}|([^\s{}%]+))")
_END = re.compile(r"\\(?:appendix\b|begin\{appendices\}|end\{document\}|section\*?\{附录)")


def _compact(text):
    return re.sub(r"[\s\u200b]+", "", text).replace("−", "-").replace("％", "%").replace("（", "(").replace("）", ")")


def _source(ws, main, emit, checked, citation_hints=None):
    """Expand local TeX input in reading order. Never use shell escapes or read code listings."""
    from .execution_checks import local
    from .manuscript import _CITE

    visited = set()
    lines = []
    md = main.suffix == ".md"
    ended = False

    def read(path, allowed=None):
        nonlocal ended
        if path in visited or ended:
            return
        visited.add(path)
        rel = path.relative_to(ws).as_posix()
        if not path.is_file() or path.stat().st_size > 16_000_000 or len(visited) > 256:
            emit("unreadable_paper_part", "warning", "未核对该章节，请检查文件和大小。", rel)
            return
        source = path.read_text(encoding="utf-8-sig", errors="replace")
        checked.append(rel)
        if md:
            source = re.sub(r"<!--.*?-->", lambda m: "\n" * m[0].count("\n"), source, flags=re.S)
        else:
            source = re.sub(r"(?<!\\)%[^\n]*", "", source)
            source = re.sub(r"\\begin\{(verbatim\*?|lstlisting|minted|comment)\}.*?\\end\{\1\}|"
                            r"\\iffalse\b.*?\\fi\b", lambda m: "\n" * m[0].count("\n"), source, flags=re.S)
            if path == main and (only := re.search(r"\\includeonly\s*\{([^{}]*)\}", source)):
                allowed = {name.strip().removesuffix(".tex") for name in only[1].split(",")}
        fence = ""
        in_body = md or path != main or r"\begin{document}" not in source
        for n, raw in enumerate(source.splitlines(), 1):
            if ended:
                break
            s = raw.strip()
            if md:
                if fence:
                    if s.startswith(fence) and not s.strip(fence[0]):
                        fence = ""
                    continue
                if _BAD_FENCE.fullmatch(s):
                    fence = chr(96)
                    emit("malformed_code_fence", "warning",
                         "单反引号不能可靠保留源码。改用三反引号，并核对缩进和运算符。", rel, n)
                    continue
                if start := re.match(r"^(?:\x60{3,}|~{3,})", s):
                    fence = start[0]
                    continue
                if s.startswith("#") and _APPENDIX.match(s.lstrip("# ")):
                    ended = True
                    break
                # Inline code is rendered in prose. Preserve visible internal
                # identifiers, but do not classify example formulas as results.
                s = re.sub(r"\x60([^\x60]*)\x60",
                           lambda m: m[1] if _INTERNAL.search(m[1]) else "", s)
            else:
                if not in_body:
                    if r"\begin{document}" not in s:
                        continue
                    in_body = True
                    s = s.split(r"\begin{document}", 1)[1]
                boundary = _END.search(s)
                if boundary:
                    s = s[:boundary.start()]
                if citation_hints is not None and _CITE.search(s):
                    citation_hints.add(rel)
                s = re.sub(r"\\(?:label|ref|eqref|includegraphics|cite|upcite)(?:\[[^\]]*\])?\{[^{}]*\}", "", s)
                offset = 0
                for match in _INPUT.finditer(s):
                    if s[offset:match.start()].strip():
                        lines.append((rel, n, s[offset:match.start()].strip()))
                    offset = match.end()
                    inc = (match[2] or match[3]).strip().removeprefix("./")
                    if match[1] == "include" and allowed is not None and inc.removesuffix(".tex") not in allowed:
                        continue
                    if not inc.endswith(".tex"):
                        inc += ".tex"
                    try:
                        child = local(ws, "paper/" + inc)
                        if not child.is_file() and path.parent != main.parent:
                            child = local(ws, path.parent.relative_to(ws).as_posix() + "/" + inc)
                    except ValueError:
                        emit("paper_include_path", "warning", "章节超出可核查目录或包含链接，需人工核查。", rel, n)
                        continue
                    read(child, allowed)
                    if ended:
                        return
                s = s[offset:].strip()
                if boundary:
                    ended = True
            if s:
                lines.append((rel, n, s))
    read(main)
    return lines


def _review_source(lines, emit):
    from .scholarship import numbers, prose
    from . import paths
    import importlib.util
    spec = importlib.util.spec_from_file_location("_academic_language",paths.VENDOR_SCRIPTS_DIR / "academic_language.py")
    register = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(register)
    previous = {}
    seen = set()
    refs = set()
    cites = {}
    keywords = ""
    for path, n, s in lines:
        if re.match(r"^#{1,6}\s*(?:\d+[.、 ]*)?(?:参考文献|references)\s*$", s, re.I):
            seen.add("bibliography")
        if "bibliography" in seen:
            if entry := re.match(r"^(?:(?:[-*+]\s+)?[\[［](\d+)[\]］]|(\d+)[.)、]\s+)", s):
                number = entry[1] or entry[2]
                if number in refs:
                    emit("duplicate_inline_reference", "warning", f"文献编号 [{number}] 重复。", path, n)
                refs.add(number)
            continue
        if path.endswith(".md"):
            for number in numbers(prose(s, True)):
                cites.setdefault(number, (path, n))
        for issue in register.review(s, previous.get(path,"")):
            emit("academic_register", "warning", issue["suggestion"], path,n,term=issue["term"], count=issue["count"])
        previous[path] = s
        if trial := _TRIALS.search(s.replace(r"\%", "%")):
            # If X ~ Binomial(n,p), P(X=0)=(1-p)^n. This is an upper
            # confidence limit conditional on independent, same-risk trials.
            count = int(trial[1])
            upper = -math.expm1(math.log(.05) / count)
            if not re.search(r"置信|失效.{0,5}上界|失败.{0,5}上限", s):
                emit("zero_failure_uncertainty", "warning",
                     f"请说明抽样与重复方式。仅在独立且失效概率相同时，{count} 次零失效的单侧 95% "
                     f"失效概率上限为 {upper:.3%}。网格枚举和相关时点不适用该区间。", path, n,
                     n_trials=count, upper95=upper)
        for code, pattern, message in (
            ("production_language", _INTERNAL, "解释参数来源与选择依据。制作流程移入工作记录，保留必要复现信息和真实披露。"),
            ("claim_scope_review", _STRONG, "核对结论的适用条件、反例和独立验证。如仅有有限样本，请限定结论范围。"),
        ):
            # Surface separate locations. A denial of an absolute assertion
            # should not be reported as advocating that assertion.
            for match in pattern.finditer(s.replace(r"\_", "_")):
                if code == "claim_scope_review" and _NEGATED.search(s[:match.start()]):
                    continue
                emit(code, "warning", message, path, n, term=match[0])
                break
        if not keywords and re.match(r"^(?:\*{0,2}(?:关键[词字]|key\s*words?)\*{0,2}[：:]|"
                                     r"\\keywords\s*\{|(?:\\noindent\s*)?\\textbf\{\s*关键[词字])", s, re.I):
            keywords = s
    if refs or "bibliography" in seen:
        for number, location in list((k, v) for k, v in cites.items() if k not in refs)[:4]:
            emit("inline_reference_missing", "warning", f"数字引用 [{number}] 未找到对应条目，请核对编号。", *location)
    return keywords


def _docx(path, emit):
    rel = "paper/main.docx"
    with ZipFile(path) as zf:
        if zf.getinfo("word/document.xml").file_size > 80_000_000:
            raise ValueError("Word 文档正文过大，无法在本次审计中展开。")
        root = ET.fromstring(zf.read("word/document.xml"))
    body = root.find(_W+"body")
    if body is None:
        raise ValueError("Word 文件没有正文。")
    sec = body.find(_W+"sectPr")
    width = 0
    if sec is not None:
        size, margin = sec.find(_W+"pgSz"), sec.find(_W+"pgMar")
        if size is not None and margin is not None:
            width = int(size.get(_W+"w",0)) - sum(int(margin.get(_W+k,0)) for k in ("left","right","gutter"))
    table = 0
    single_section = len(root.findall(".//"+_W+"sectPr")) == 1
    equations = []
    stars = 0
    body_text = []
    for node in body:
        if node.tag == _W+"p":
            plain = "".join(t.text or "" for t in node.iter(_W+"t"))
            if _APPENDIX.match(plain.strip()):
                break
        if node.tag == _W+"tbl":
            table += 1
            cols = node.findall(_W+"tblGrid/"+_W+"gridCol")
            grid = sum(int(c.get(_W+"w",0)) for c in cols)
            if width > 0 and grid > width + 40 and single_section:
                emit("table_outside_margin", "error", "表格网格超过正文栏宽，请拆分表格或移入附录。", rel,
                     table=table, width_twips=grid, available_twips=width)
            for eq in node.iter(_M+"oMath"):
                text = _compact("".join(t.text or "" for t in eq.iter(_M+"t")))
                if matched := _VALUE.fullmatch(text):
                    equations.append((table, text, matched[1]))
        for paragraph in node.iter(_W+"p"):
            style = paragraph.find(_W+"pPr/"+_W+"pStyle")
            if style is not None and re.search("code|listing|源码",style.get(_W+"val",""),re.I):
                continue
            # Both bundled exporters use shaded monospace paragraphs for code
            # listings, without assigning a named paragraph style.
            if paragraph.find(_W+"pPr/"+_W+"shd") is not None and any(
                re.search("consolas|courier|mono", font.get(_W+"ascii", ""), re.I)
                for font in paragraph.iter(_W+"rFonts")
            ):
                continue
            text = "".join(t.text or "" for t in paragraph.iter() if t.tag in (_W+"t",_M+"t"))
            body_text.append(text)
            stars += len(re.findall(r"(?<!\*)\*\*(?![\s*]).+?(?<![\s*])\*\*(?!\*)", text))
            if _RAW.search(text):
                emit("unrendered_equation", "error", "正文仍含公式源码，请核对原生公式转换。", rel)
    if stars:
        emit("docx_markdown_emphasis", "error", f"发现 {stars} 处未渲染的 Markdown 粗体标记。请重新导出。", rel, count=stars)
    return equations, "\n".join(body_text)


def _render_check(page, number, emit):
    """Probe the visible crop rectangle, including image-only and rotated pages."""
    import fitz
    rel = "paper/main.pdf"
    scale = min(1.0, 960 / max(1, page.rect.width, page.rect.height))
    try:
        pixels = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False)
        samples, w, h = pixels.samples, pixels.width, pixels.height
    except (ValueError, RuntimeError, OSError) as exc:
        emit("pdf_render_unavailable", "warning", f"此页无法渲染，请人工检查。{exc}", rel, page=number)
        return
    if not samples or samples.count(samples[0]) == len(samples):
        emit("pdf_blank_page", "warning", "渲染后全页为单一灰度。请检查空白页、遮盖或不可见的文字层。",
             rel, page=number)
        return
    # Detect strokes that reach the actual raster boundary. Ignore uniform
    # coloured margins and edge noise consisting of just one antialiased pixel.
    edges = {"left": samples[::w], "right": samples[w-1::w],
             "top": samples[:w], "bottom": samples[(h-1)*w:]}
    touched = [name for name, edge in edges.items()
               if max(edge) - min(edge) >= 48 and sum(x < 200 for x in edge) >= 2]
    if touched:
        emit("pdf_edge_content", "warning", "渲染后边缘仍有笔画或图像。放大核对表格、图例与公式是否被裁切，"
             "满版插图需人工确认。", rel, page=number, edges=touched)


def _pdf(path, keywords, equations, emit, check_summary):
    import fitz
    rel = "paper/main.pdf"
    pages = []
    with fitz.open(str(path)) as doc:
        if not len(doc):
            raise ValueError("PDF 无有效页。")
        appendix = False
        for i, page in enumerate(doc, 1):
            _render_check(page, i, emit)
            if appendix:
                continue
            text = page.get_text()
            pages.append(text)
            if i > 1 and any(_APPENDIX.match(line.strip()) for line in text.splitlines()[:4]):
                appendix = True
                continue
            # Review visible text in the exported file, including a PDF made
            # outside this kit. Code in appendices is intentionally excluded.
            for line in text.splitlines():
                if re.search(r"(?<!\*)\*\*[^*\n]{1,100}\*\*(?!\*)", line):
                    emit("pdf_markdown_emphasis", "warning",
                         "PDF 出现成对双星号，请核对粗体与公式排版。", rel, page=i, excerpt=line[:100])
                    break
            if "\ufffd" in text:
                emit("pdf_unmapped_text", "warning", "PDF 文本层含替代字符，请核对实际字形和字体嵌入。", rel, page=i)
            if re.search(r"[\[［]\s*\?+\s*[\]］]|(?:式|图|表|Figure|Table)\s*\?\?", text):
                emit("pdf_unresolved_reference", "warning",
                     "PDF 疑有未解析的引用，请核对交叉引用及文献编号。", rel, page=i)
            # Geometric overflow is useful as a review signal, not proof of
            # unreadability (crop boxes and watermarks are legitimate).
            box = page.rect
            if not page.rotation and any(
                x0 < -2 or x1 > box.width + 2 or y0 < -2 or y1 > box.height + 2
                for x0,y0,x1,y1,*_ in page.get_text("words",clip=fitz.INFINITE_RECT())
            ):
                emit("pdf_page_overflow", "warning", "有文字越过页面边界，需核对该页渲染。", rel,page=i)
    compact = [_compact(s) for s in pages]
    if check_summary and keywords and len(compact)>1:
        from .eval_judge import _import_shared_script
        if _import_shared_script("abstract_emphasis_check").keywords_spill(keywords, pages, 0):
            emit("summary_keyword_spill", "error", "关键词流入第二页，请缩短摘要并重排。", rel, page=2)
    for table, equation, anchor in equations:
        # Matching the first numeric value and the missing suffix separately
        # catches clipping even if another cell's number is glued to the first.
        if any(equation in text for text in compact):
            continue
        for i,text in enumerate(compact,1):
            if anchor in text:
                emit("table_formula_truncated","error",
                     "DOCX 表格中的“"+equation+"”在 PDF 中只找到了前半项，请拆分过宽公式并重新生成。",
                     rel, page=i, table=table)
                break
    return "\n".join(pages)


def audit(ws: Path, *, compiled: bool = True) -> dict:
    """Check active content. A writing-stage call must not inspect old exports."""
    from .execution_checks import local
    ws = Path(ws).resolve()
    findings = []
    def emit(code, severity, message, path, line=None, **details):
        # Keep repeated diagnostics bounded in the compact MCP response.
        if sum(r["code"] == code and r["severity"] == severity for r in findings) < 4:
            findings.append(dict(code=code, severity=severity, message=message, path=path, line=line, **details))

    checked = []
    citation_review = {}
    publication = {}
    outline = {}
    try:
        spec_path = local(ws, ".mh/writing_spec.json", internal=True)
        spec = json.loads(spec_path.read_text(encoding="utf-8-sig")) if spec_path.is_file() else {}
        rules = dict(spec.get("official_rules") or {})
        if spec.get("preset") in ("cumcm", "cumcm-docx", "mcm", "mcm-docx"):
            rules.setdefault("summary_max_pages", 1)
        md, tex = (local(ws,"paper/main."+ext) for ext in ("md","tex"))
        main = md if md.is_file() and (not tex.is_file() or spec.get("output_mode")=="docx") else tex
        citation_hints = set()
        lines = _source(ws, main, emit, checked, citation_hints) if main.is_file() else []
        keywords = _review_source(lines, emit)
        if lines:
            from .academic_review import examine
            examine(ws, main.relative_to(ws).as_posix(), lines, emit)
            from .academic_review import plan
            outline = plan(spec, lines, emit)
            from . import writing_reference
            outline["writing"] = writing_reference.review(ws,spec.get("intake") or {},lines,emit)
        from . import evidence, manuscript, scholarship
        files = evidence._Files(ws)
        provided = files.path(scholarship.PATH).is_file() or files.path(scholarship.PRIOR).is_file()
        if (provided or citation_hints) and main.is_file():
            name = main.relative_to(ws).as_posix()
            try:
                sources = manuscript._sources(files, name, skip_generated=True)
                errors, warnings, _, _, citation_review = manuscript._bibliography(files, sources, None, name)
            except (OSError, ValueError, RuntimeError, TypeError) as exc:
                errors, warnings = [], []
                emit("citation_review_unavailable", "error" if provided else "warning",
                     f"无法核对本地引文，请检查文献表与登记文件。{exc}", scholarship.PATH if provided else name)
            for severity, issues in (("error", errors), ("warning", warnings)):
                for row in issues:
                    code = row["code"]
                    message = row.get("message", f"请检查引用 {row.get('key', '')} 与本地文献表。")
                    # External TeX bibliography styles can generate keys outside
                    # the workspace. The compiler checks what really resolved.
                    emit(code, severity if provided else "warning", message, row.get("path", name),
                         **{k: v for k, v in row.items() if k not in {"code", "message", "path"}})
            citation_review["files"] = files.hashes
        text = "\n".join(s for _,_,s in lines)
        if compiled:
            docx, pdf = (local(ws,"paper/main."+ext) for ext in ("docx","pdf"))
            from .publication import review_outputs
            equations = []
            output = docx if main == md else pdf
            if output.is_file():
                newer = [name for name in checked if (ws / name).stat().st_mtime_ns > output.stat().st_mtime_ns]
                if newer:
                    emit("export_predates_source", "warning",
                         "论文源文件晚于成稿。请确认是否需要重新编译或导出。", output.relative_to(ws).as_posix(),
                         newer_sources=newer[:8])
            if docx.is_file() and (main == md or not tex.is_file() or spec.get("output_mode")=="docx"):
                checked.append("paper/main.docx")
                equations, exported = _docx(docx,emit)
                text += "\n"+exported
            if pdf.is_file() and "paper/main.docx" in checked and pdf.stat().st_mtime_ns < docx.stat().st_mtime_ns:
                emit("pagination_unknown", "warning", "PDF 早于当前 DOCX，请重新渲染后核对分页和表格。", "paper/main.pdf")
            elif pdf.is_file():
                if "paper/main.pdf" not in checked:
                    checked.append("paper/main.pdf")
                try:
                    text += "\n"+_pdf(pdf,keywords,equations,emit,rules.get("summary_max_pages")==1)
                except ImportError:
                    emit("pdf_review_unavailable","warning","缺少 PyMuPDF，需人工核对分页和表格。","paper/main.pdf")
            elif "paper/main.docx" in checked:
                emit("pagination_unknown","warning","只有 DOCX，无法确认实际分页和表格是否完整。请另行核对渲染版本。","paper/main.docx")
            # A PDF made solely to measure an unconfigured Word draft is not
            # itself a deliverable. Keep its full font census in the report.
            publication = review_outputs(ws, spec, emit, checked,
                                         pagination_only=not spec and main==md and docx.is_file())
        if text.strip() and rules.get("ai_disclosure") in ("recommended","required","required_exempt_from_page_limit"):
            if not _DISCLOSURE.search(text):
                emit("disclosure_review","warning","需核对本届赛制的 AI 披露要求和实际使用记录。单凭论文正文无法判断是否合规。",
                     checked[0] if checked else "paper")
    except (ValueError, OSError, RuntimeError, TypeError, AttributeError, KeyError, BadZipFile, ET.ParseError) as exc:
        emit("paper_read_error","error",f"论文核对失败，请检查输入文件。{exc}", "paper")
    return {"ok":not any(f["severity"]=="error" for f in findings), "findings":findings,"checked":checked,
            "scholarship":citation_review,"publication":publication,"outline":outline}
