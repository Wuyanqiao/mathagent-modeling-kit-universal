"""Read-only anonymity and layout checks on the deliverable, including invisible content.

Issue records name the file, page, part or field, never the private value.
"""
from __future__ import annotations

from io import BytesIO
import os
from pathlib import Path
import re
from statistics import median
from urllib.parse import unquote, urlsplit
import unicodedata
import xml.etree.ElementTree as ET
from zipfile import ZipFile

_CONTACT = re.compile(
    r"(?:https?://)?(?:[^/\s]*\.)?(?:qq\.com|weixin\.qq\.com|weibo\.com|t\.me)(?:[/#?:]|$)"
    r"|(?:姓名|参赛学校|所在院校|指导老师|学号|作者姓名|QQ(?:号|群)?|邮箱|微信号|student\s*id)"
    r"\s*[:：=]?\s*(?:\d{5,}|[\w.-]{2,})"
    r"|[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:(?<![a-z0-9])[a-z]:[\\/]|/(?:home|Users)/)[^\r\n]+", re.I)
_ORG = re.compile(r"大学|学院|高等专科|附属学校|\b(?:university|college|institute of technology)\b", re.I)
_TOOL = re.compile(
    r"(?:anonymous|匿名|none|unknown|un-named|python-docx|docx|pandoc|TeX|LaTeX(?: with hyperref)?"
    r"|(?:Xe|pdf|Lua)?(?:La)?TeX(?: output [0-9.: +-]+)?|Microsoft(?:®| \(R\))? (?:Office )?Word(?: [\d.]+)?"
    r"|WPS (?:Office|Writer|文字)(?: [\d.]+)?|LibreOffice(?: [\d.]+)?(?: Writer)?|Writer|Typst(?: [\d.]+)?"
    r"|Matplotlib v?[\d.]+(?:, https?://matplotlib\.org[ /]*)?|ReportLab PDF Library - www.reportlab.com"
    r"|Adobe (?:Acrobat|InDesign|Illustrator)(?: [\w. ()-]+)?|Quartz PDFContext|Chromium|Skia/PDF.*)", re.I)
_PERSONAL = re.compile(
    r"(^|[./])(?:me|my|personal|homepage|profiles?|people|faculty|users?|authors?|about-me)(?:[./?#]|$)"
    r"|(?:^|[./])(?:qq\.com|qzone\.qq\.com|t\.me|weibo\.com|linkedin\.com/in|orcid\.org)(?:[/?#]|$)"
    r"|/~|/@|[\w.-]+\.github\.io/?$|[?&](?:uin|qq|user(?:name|id)?|mail|email|token|auth|key)=",
    re.I)
_CODE = re.compile(r"\\(?:frac|sqrt|mathrm|textbf|begin|end|label|eqref|cite)\s*\{")
_HEADING = re.compile(r"^\s*(?:第.{1,6}[章节]|[一二三四五六七八九十]+[、.．]|\d+(?:\.\d+){0,4}[、.\s]+)\S")
_ABSTRACT = re.compile(r"^(?:摘\s*要|abstract|summary(?:\s+sheet)?)\s*(?::|：|$)", re.I)
_KEYWORDS = re.compile(r"^(?:关\s*键\s*[词字]|key\s*words?)\s*[:：]?", re.I)
_MATH = re.compile(r"[=±≤≥∑∫∞∏∂√≈∈⋮∇∥⇔]|[𝔸-𝟿]")


def _clean(value):
    s = unicodedata.normalize("NFKC", str(value or ""))
    for _ in range(3):
        s = unquote(s)
    return re.sub(r"[\u0000-\u001f\u007f\u200b-\u200f\u2060\ufeff]+", "", s).strip()


def _identity(key, raw):
    value = _clean(raw)
    if not value or _TOOL.fullmatch(value):
        return False
    # An author or editor is identifying even without a contact address.
    if key in ("author", "creator", "lastmodifiedby", "creatortool", "company", "manager"):
        return True
    if _CONTACT.search(value) or _ORG.search(value) or re.search(r"(?<!\d)\d{7,14}(?!\d)", value):
        return True
    login = os.getenv("USERNAME") or os.getenv("USER")
    if login and len(login) >= 3 and re.search(r"(?<!\w)" + re.escape(login) + r"(?!\w)", value, re.I):
        return True
    # Do not interpret every technical two-word title or keyword as a person.
    return bool(re.search(r"(?:作者|姓名|name|student|author|by)\s*[:：=]\s*\S+", value, re.I) or
                re.search(r"(?:^|[,;，； ])(?:赵|钱|孙|李|周|吴|郑|王|陈|张|刘|黄|杨|徐|许|林|胡|郭|曹|马|何|蒋|冯|潘|袁)"
                          r"[\u4e00-\u9fff]{1,2}(?=$|[,;，； ])", value))


def _xml(data):
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", data, re.I):
        raise ValueError("不支持带外部声明的文档部件。")
    return ET.fromstring(data)


def _tag(node):
    return node.tag.rsplit("}", 1)[-1]


def _metadata(items, emit, rel, kind):
    for key, value in items:
        key = key.casefold()
        if key in {"author", "creator", "creatortool", "lastmodifiedby", "subject", "keywords", "company",
                   "manager", "description", "title"} and _identity(key, value):
            emit(kind + "_identity_metadata", "error", "属性可能含姓名、组织或个人标识，请清除后再导出。",
                 rel, field=key)


def _link_risk(value):
    s = _clean(value).replace("\\", "/")
    if not s or s.startswith("#"):
        return None
    try:
        parts = urlsplit(s)
        host = (parts.hostname or "").casefold().rstrip(".")
    except ValueError:
        return "malformed"
    if parts.scheme not in ("http", "https") or not host or parts.username is not None:
        return "local_or_action"
    if _PERSONAL.search(host + parts.path + "?" + parts.query) or _CONTACT.search(s):
        return "contact"
    if re.fullmatch(r"(?:dx\.)?doi\.org", host):
        return None if re.fullmatch(r"/10\.\d{4,9}/\S+", parts.path, re.I) else "review"
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        return "local_or_action"
    if (host.endswith((".gov", ".gov.cn", ".gov.uk", ".gov.au", ".int", ".gov.in")) or
            host in {"un.org", "data.un.org", "data.worldbank.org", "ourworldindata.org", "www.comap.com",
                     "www.mcm.edu.cn", "data.stats.gov.cn", "archive.ics.uci.edu", "zenodo.org"}):
        return None
    if re.fullmatch(r"(?:www\.)?(?:github.com|gitlab.com|gitee.com)", host) and len(parts.path.strip("/").split("/")) == 1:
        return "contact"
    if host.endswith(".github.io") or (not parts.path.strip("/") and parts.netloc.count(".") == 1):
        return "homepage"
    return "review"


def _check_link(value, emit, rel, **location):
    reason = _link_risk(value)
    if reason:
        emit("hidden_link_review" if reason == "review" else "unsafe_hyperlink",
             "warning" if reason == "review" else "error",
             "逐项确认该外部链接属于公开来源。" if reason == "review"
             else "发现联系人、个人主页、本机路径或可启动的对象。清除隐藏链接后重新导出。",
             rel, category=reason, **location)


def pdf_metadata(doc, rel, emit, *, anonymous):
    if not anonymous:
        return
    _metadata(doc.metadata.items(), emit, rel, "pdf")
    xmp = doc.get_xml_metadata()
    if xmp:
        try:
            root = _xml(xmp.encode())
            for n in root.iter():
                if _tag(n).lower() in {"creator", "creatortool", "author", "subject", "keywords", "title"}:
                    _metadata([(_tag(n), " ".join(n.itertext()))], emit, rel, "pdf")
                _metadata(((k.split("}")[-1], v) for k, v in n.attrib.items()), emit, rel, "pdf")
        except (ET.ParseError, ValueError):
            emit("unreadable_metadata", "error", "PDF 的 XMP 属性无法核对，请清除后导出。", rel)


def pdf_links(page, number, rel, emit, *, anonymous):
    import fitz
    seen = set()
    for link in page.get_links():
        xref = link.get("xref", 0)
        seen.add(xref)
        if link.get("kind") in (fitz.LINK_LAUNCH, fitz.LINK_GOTOR) or link.get("file"):
            emit("unsafe_hyperlink", "error", "页面含文件跳转或启动动作。", rel, page=number)
        elif link.get("uri"):
            _check_link(link["uri"], emit, rel, page=number)
    # Some unrecognized schemes / launch actions are omitted or reclassified by MuPDF.
    for xref, _, *_ in page.annot_xrefs():
        if xref <= 0:
            continue
        typ, action = page.parent.xref_get_key(xref, "A/S")
        if action in ("/Launch", "/GoToR", "/JavaScript", "/SubmitForm", "/ImportData"):
            emit("unsafe_hyperlink", "error", "批注带文件、脚本或外发动作。", rel, page=number)
        elif action == "/URI" and xref not in seen:
            _check_link(page.parent.xref_get_key(xref, "A/URI")[1], emit, rel, page=number)
        if anonymous:
            label = page.parent.xref_get_key(xref, "T")
            if label[0] == "string" and label[1] and _identity("author", label[1]):
                emit("pdf_annotation_author", "error", "批注作者可能暴露身份。", rel, page=number)


def _summary_table(page, start, end, emit, rel, number, summary):
    """Require aligned rules and text in the cells. Avoid counting paragraph underlines."""
    width = page.rect.width
    lines, borders = [], []
    for obj in page.get_drawings():
        if obj["rect"].y1 < start or obj["rect"].y0 > end:
            continue
        for op in obj["items"]:
            if op[0] == "l":
                x0, x1 = sorted((op[1].x, op[2].x))
                y0, y1 = sorted((op[1].y, op[2].y))
            elif op[0] == "re":
                x0, y0, x1, y1 = op[1]
            else:
                continue
            if y1 - y0 < 2.5 and x1 - x0 >= .20 * width and start <= y0 <= end:
                lines.append((x0, x1, y0))
            if x1 - x0 < 2.5 and y1 - y0 >= 10:
                borders.append((x0, y0, y1))
    if len(lines) < 3:
        return
    groups = {}
    for x0,x1,y in lines:
        groups.setdefault((round(x0/4), round(x1/4)), set()).add(round(y))
    for (a,b), ys in groups.items():
        if len(ys) < 3 or max(ys) - min(ys) < 20:
            continue
        words = [w for w in page.get_text("words") if a*4-4 < w[0] < b*4+4
                 and min(ys) < (w[1]+w[3])/2 < max(ys)]
        if len(words) < 4 or len({round(w[0]/18) for w in words}) < 2:
            continue
        if summary:
            emit("summary_table", "error", "摘要页出现数据表。将数值结论用一两句说明并把表移入正文。",
                 rel, page=number)
        if any(a*4-4 <= x <= b*4+4 and min(ys)+3 < (l+h)/2 < max(ys) for x,l,h in borders):
            emit("table_vertical_rules", "warning", "表格含竖向框线，请核对三线表要求。", rel, page=number)
        break


def pdf_layout(page, number, rel, emit, *, rules, main):
    # Fields such as competition and team ID above an MCM summary are not part of its abstract.
    if not main or page.rotation:
        return
    w, h = page.rect.width, page.rect.height
    blocks = page.get_text("dict", flags=0)["blocks"]
    lines = []
    sizes, steps = [], []
    for block in blocks:
        last = None
        for line in block.get("lines", []):
            txt = "".join(x["text"] for x in line["spans"]).strip()
            if not txt:
                continue
            y0, y1 = line["bbox"][1::2]
            size = max(s["size"] for s in line["spans"])
            lines.append((y0, y1, size, txt))
            if len(txt) >= 22 and .08*h < y0 < .92*h and not _MATH.search(txt):
                sizes.append(size)
                if last is not None and .85*size < y0-last < 2.6*size:
                    steps.append(y0-last)
                last = y0
    if len(sizes) >= 5 and max(sizes) > 1.4 * min(sizes):
        emit("body_size_change", "warning", "长段落字号跳变，请区分图注、正文和代码。", rel, page=number)
    if len(steps) >= 5 and max(steps) > 1.45 * median(steps):
        emit("line_spacing_change", "warning", "同一段内基线间距明显变化，请检查行距。", rel, page=number)
    end_lines = sorted(t for t in lines if .1*h < t[0] < .94*h)
    if end_lines and end_lines[-1][0] > .73*h and number < page.parent.page_count:
        y0,y1,size,txt = end_lines[-1]
        if len(txt) < 60 and _HEADING.search(txt) and size > 1.08*median(sizes or [10]):
            emit("orphan_heading", "warning", "章标题在本页末尾且下方没有正文。", rel, page=number)
    if any(_CODE.search(t[-1]) for t in lines):
        emit("pdf_raw_latex", "warning", "页面疑有未渲染的公式命令。", rel, page=number)
    summary = number == 1 and rules.get("summary_max_pages") == 1
    start = max([t[1] for t in lines if _ABSTRACT.search(t[3])] or [0]) if summary else 0
    end = min([t[0] for t in lines if t[0] > start and _KEYWORDS.search(t[3])] or [h]) if summary else h
    if summary:
        base = median(sizes or [11])
        too_tall = any(start <= y0 < end and _MATH.search(txt) and (size > 2.4*base or y1-y0 > .07*h)
                       for y0,y1,size,txt in lines)
        for block in blocks:
            eq = block.get("lines", [])
            text = "".join(s["text"] for line in eq for s in line["spans"])
            x0,y0,x1,y1 = block["bbox"]
            if (y0 >= start and y1 <= end and y1-y0 >= max(.10*h, 5.5*base) and len(_MATH.findall(text)) >= 3
                    and not re.search(r"[\u3400-\u9fff]{5}|[a-z]{12}", text, re.I)):
                too_tall = True
        if too_tall:
            emit("summary_tall_equation", "error", "摘要内有占据多行的超高公式，请把推导移入正文。", rel, page=number)
    if summary or any(re.match(r"^(表\s*\d|Table\s+\d)", line[3], re.I) for line in lines):
        _summary_table(page, start, end, emit, rel, number, summary)


def inspect_docx(source, rel, emit, *, rules=None, main=False):
    from .submission import _safe_members
    rules = rules or {}
    anonymous = rules.get("forbid_identity", True)
    revisions, comments, links = 0, 0, 0
    with ZipFile(source if isinstance(source, Path) else BytesIO(source)) as z:
        _safe_members(z)
        total = 0
        if "word/document.xml" not in z.namelist():
            raise ValueError("没有 Word 主文档。")
        for item in z.infolist():
            path = item.filename
            if (not path.lower().endswith((".xml", ".rels")) or
                    not path.lower().startswith(("docprops/", "word/", "_rels/"))):
                continue
            total += item.file_size
            if item.file_size > 80_000_000 or total > 160_000_000:
                raise ValueError("Word 审阅部件过大，无法确认。")
            root = _xml(z.read(item))
            if path.startswith("docProps/") and anonymous:
                _metadata(((_tag(n), n.text) for n in root), emit, rel, "docx")
            if path.endswith(".rels"):
                for n in root:
                    if n.get("TargetMode", "").casefold() == "external":
                        _check_link(n.get("Target"), emit, rel, part=path)
                        links += 1
                continue
            if not path.startswith("word/"):
                continue
            in_summary = False
            if path == "word/document.xml" and main:
                body = next((n for n in root if _tag(n) == "body"), ())
                for block in body:
                    tag = _tag(block)
                    if tag == "p":
                        text = "".join(n.text or "" for n in block.iter() if _tag(n) == "t").strip()
                        if _ABSTRACT.fullmatch(text):
                            in_summary = rules.get("summary_max_pages") == 1
                        elif (_KEYWORDS.search(text) or re.match(r"^(?:一、|1\s+|1\.\s*)", text)):
                            in_summary = False
                        if in_summary and any(_tag(e) == "m" and sum(_tag(k) == "mr" for k in e) >= 5
                                              for e in block.iter()):
                            emit("summary_tall_equation", "error", "摘要内含大型矩阵，请放到正文。", rel)
                    elif tag == "tbl":
                        if in_summary:
                            emit("summary_table", "error", "摘要内含数据表，需移至正文。", rel)
                        if rules and any(_tag(el) in ("left","right","insideV") and
                                         any(k.endswith("}val") and v not in ("nil","none","0") for k,v in el.attrib.items())
                                         for node in block.iter() if _tag(node) in ("tblBorders","tcBorders")
                                         for el in node):
                            emit("table_vertical_rules", "warning", "存在实线竖向边框，检查三线表样式。", rel)
            for node in root.iter():
                tag = _tag(node)
                if "wordprocessingml" not in node.tag:
                    continue
                if tag in {"ins", "del", "moveFrom", "moveTo", "delText", "cellIns", "cellDel",
                           "rPrChange", "pPrChange", "tblPrChange", "trPrChange", "tcPrChange", "sectPrChange"}:
                    revisions += 1
                if tag in {"comment", "commentReference", "commentRangeStart", "commentRangeEnd"}:
                    comments += 1
                if tag == "instrText" and node.text:
                    for m in re.finditer(r'\b(?:HYPERLINK|INCLUDEPICTURE)\s+"([^"]+)"', node.text, re.I):
                        _check_link(m[1], emit, rel, part=path)
                        links += 1
    if revisions:
        emit("docx_revisions", "error", "存在未处理的修订。逐条接受或拒绝后重新提交。", rel, count=revisions)
    if comments:
        emit("docx_comments", "error", "存在批注或批注锚点。请在副本中清理。", rel, count=comments)
    return {"revision_elements": revisions, "comment_elements": comments, "links": links}
