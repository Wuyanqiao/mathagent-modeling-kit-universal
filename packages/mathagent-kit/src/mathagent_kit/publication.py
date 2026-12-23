"""Inspect the material a judge can actually open, including companion PDF files."""
from pathlib import Path
import re
import zipfile

from .evidence import _path
from . import hygiene

_CJK = re.compile(r"[\u3400-\u9fff]")
_MISSING_REF = re.compile(r"\?\?|\[\?+\]")


def _ink(image, width, height, bounds, scale):
    x, y, w, h = (round(n*scale) for n in bounds)
    x, w = max(x, 0), min(w, width)
    y, h = max(y, 0), min(h, height)
    if x >= w or y >= h:
        return None
    return any(min(image[row*width+x:row*width+w]) < 200 for row in range(y, h))


def _probe_glyphs(page, pix, secondary):
    """Sample mapped CJK cells in the same crop in two renderers."""
    if page.rotation:
        return None
    cells = []
    for block in page.get_text("rawdict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for char in span["chars"]:
                    if _CJK.search(char["c"]):
                        cells.append(char["bbox"])
    if not cells:
        return None
    subset = cells[::max(1, len(cells)//48)][:48]
    primary = pix.samples
    a = [_ink(primary, pix.width, pix.height, cell, pix.width/page.rect.width) for cell in subset]
    b = []
    if secondary is not None:
        raster = secondary.convert("L")
        data = raster.tobytes()
        b = [_ink(data, raster.width, raster.height, cell, raster.width/page.rect.width) for cell in subset]
    return {"sample": len(a), "mupdf_ink": sum(bool(x) for x in a),
            "pdfium_ink": sum(bool(x) for x in b) if b else None}


def inspect_pdf(source, rel, emit, *, rules=None, main=False, anonymous=True, pagination_only=False):
    import fitz
    from .submission import _PRIVATE, _PROCESS
    rules = rules or {}
    strict = (rules.get("context") or {}).get("mode") == "official"
    risk = "error" if strict else "warning"
    stats = {"pages": 0, "mupdf_pages": 0, "pdfium_pages": 0, "cjk": {}, "unembedded": set()}
    path = str(source) if isinstance(source, Path) else source
    doc = fitz.open(path) if isinstance(path, str) else fitz.open(stream=path, filetype="pdf")
    other = None
    try:
        if doc.needs_pass or not len(doc):
            raise ValueError("PDF 加密或没有页面。")
        stats["pages"] = len(doc)
        anonymous = anonymous and rules.get("forbid_identity", True)
        hygiene.pdf_metadata(doc, rel, emit, anonymous=anonymous)
        try:
            import pypdfium2 as pdfium
            other = pdfium.PdfDocument(path)
        except Exception as exc:
            emit("pdf_second_reader_unavailable", risk, f"无法用第二种阅读器核验。{exc}", rel)
        for i, page in enumerate(doc, 1):
            text = page.get_text()
            for xref, ext, kind, name, *_ in page.get_fonts():
                if ext == "n/a" and kind != "Type3":
                    stats["unembedded"].add(name)
            if _PRIVATE.search(text.encode()) or _PROCESS.search(text.replace("’","'").encode()):
                emit("visible_internal_record", risk, "检测到本机路径、凭据或内部流程调用。核实范围并保留必要工具披露。", rel, page=i)
            if not main and _MISSING_REF.search(text):
                emit("pdf_unresolved_reference", "warning", "附件疑有未解析的交叉引用。", rel, page=i)
            hygiene.pdf_links(page, i, rel, emit, anonymous=anonymous)
            hygiene.pdf_layout(page, i, rel, emit, rules=rules, main=main)
            scale = min(1.2, 1300/max(1, page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=fitz.Matrix(scale,scale), colorspace=fitz.csGRAY, alpha=False)
            stats["mupdf_pages"] += 1
            if not main and len(set(pix.samples)) <= 1:
                emit("attachment_blank_page", risk, "附件渲染为空白。", rel, page=i)
            second = None
            if other is not None:
                try:
                    alt = other[i-1]
                    try:
                        bmp = alt.render(scale=scale, grayscale=True)
                        try:
                            second = bmp.to_pil().copy()
                        finally:
                            bmp.close()
                    finally:
                        alt.close()
                    stats["pdfium_pages"] += 1
                    if second.getextrema()[0] == second.getextrema()[1]:
                        emit("pdfium_blank", risk, "PDFium 渲染为空白，请核对页面。", rel, page=i)
                except Exception as exc:
                    emit("pdfium_render_failed", risk, f"第二种阅读器无法打开此页。{exc}", rel, page=i)
            if _CJK.search(text):
                counts = _probe_glyphs(page, pix, second)
                if counts:
                    stats["cjk"][str(i)] = counts
                    if any(x is not None and x < .8*counts["sample"] for x in (counts["mupdf_ink"], counts["pdfium_ink"])):
                        emit("cjk_ink_missing", risk, "中文文本层有字，但渲染时多处缺笔画，请嵌入中文字体并复核。", rel, page=i, sample=counts)
            if main:
                _layout(page, i, rules, emit, rel, risk)
        if stats["unembedded"] and not pagination_only:
            emit("font_not_embedded", risk, "存在未嵌入字体，需嵌入并核对跨阅读器显示。", rel,
                 fonts=sorted(stats["unembedded"]))
    finally:
        doc.close()
        if other is not None:
            other.close()
    stats["unembedded"] = sorted(stats["unembedded"])
    return stats


def _layout(page, number, rules, emit, rel, risk):
    formats = {"A4": (595,842), "Letter": (612,792)}
    w,h = sorted((page.rect.width,page.rect.height))
    allowed = [formats[x] for x in rules.get("paper_size", []) if x in formats]
    if allowed and not any(abs(w-a)<4 and abs(h-b)<4 for a,b in allowed):
        emit("paper_size", risk, "纸张规格与规则不符。",rel,page=number)
    margin = rules.get("margin_mm", 0)*72/25.4
    text = []
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                x0,y0,x1,y1 = span["bbox"]
                word = span["text"].strip()
                if rules.get("footer")=="center_page" and y0 > h*.9 and word == str(number):
                    if abs((x1+x0)/2-w/2)>10:
                        emit("page_number_position", "warning", "页脚页码可能未居中。",rel,page=number)
                    continue
                if len(word) >= 20 and .1*h < y0 < .9*h:
                    text.append(span["size"])
                if margin and word and (x0<margin-3 or x1>w-margin+3) and not page.rotation:
                    emit("page_margin", "warning", "发现可能进入页边距的文字，核对实际边界。", rel,page=number)
                    margin = 0
    if text:
        nominal = sorted(text)[len(text)//2]
        if nominal+.2 < rules.get("min_font_pt",0) or (rules.get("font_pt") and
                all(abs(nominal-p)>.3 for p in rules["font_pt"])):
            emit("body_font_size", "warning", "正文片段字号需复核，附录和图注须分开判断。",rel,page=number,pt=round(nominal,2))


def review_outputs(ws, spec, emit, checked, *, pagination_only=False):
    rules = dict(spec.get("official_rules") or {})
    if spec.get("preset") in ("cumcm", "cumcm-docx", "mcm", "mcm-docx"):
        rules.setdefault("summary_max_pages", 1)
    intake = spec.get("intake") or {}
    files = {"paper/main.pdf", "paper/main.docx"}
    files.update("submission/"+s for s in intake.get("submission_files", []) if s.lower().endswith((".pdf", ".docx")))
    for folder in ("submission", "output", "paper"):
        for p in _path(ws, folder).glob("*"):
            if p.suffix.lower() in (".pdf", ".docx") and not p.name.startswith("~$"):
                files.add(p.relative_to(ws).as_posix())
    details = {}
    def one(source, rel, **kwargs):
        try:
            if rel.lower().endswith(".docx"):
                details[rel] = hygiene.inspect_docx(source, rel, emit, rules=rules,
                                                    main=rel == "paper/main.docx")
            else:
                details[rel] = inspect_pdf(source, rel, emit, rules=rules, **kwargs)
        except ImportError as exc:
            emit("pdf_review_unavailable", "error", f"无法执行跨阅读器检查。{exc}", rel)
        except Exception as exc:
            emit("attachment_unreadable", "error", f"无法完整读取或渲染。{exc}", rel)
    for name in sorted(files):
        p = _path(ws,name)
        if not p.is_file():
            continue
        if name not in checked:
            checked.append(name)
        one(p,name,main=name=="paper/main.pdf",anonymous=not name.lower().endswith("cns.pdf"),
            pagination_only=pagination_only and name=="paper/main.pdf")
    for folder in (ws, _path(ws,"submission"), _path(ws,"output"), _path(ws,"support")):
        for zpath in folder.glob("*.zip"):
            rel = zpath.relative_to(ws).as_posix()
            if not zipfile.is_zipfile(_path(ws,rel)):
                continue
            from .submission import _safe_members
            with zipfile.ZipFile(zpath) as zipped:
                _safe_members(zipped)
                for item in zipped.infolist():
                    if item.filename.lower().endswith((".pdf", ".docx")):
                        if item.file_size > 100*1024**2:
                            emit("attachment_review_required","error","附件过大，无法在内存核验。",rel)
                            continue
                        name = rel+"!"+item.filename
                        checked.append(name)
                        one(zipped.read(item),name)
    return details
