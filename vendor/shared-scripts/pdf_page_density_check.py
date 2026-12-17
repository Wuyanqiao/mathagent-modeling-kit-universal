#!/usr/bin/env python3
"""Reject interior PDF pages that are visually almost empty.

The check combines extracted text with a low-resolution grayscale render.  A
page with very little text is allowed when a figure or other visual actually
occupies the page; a page containing only a stranded line and page number is
not.  Cover and final pages are excluded because their sparse layouts can be
intentional.

With ``--academic`` (passed by compile_check.sh when the workspace has a
writing profile) front matter with roman page numbers, short front/back matter
sections (acknowledgements, appendix openings, lists) and blank even pages of a
two-sided layout are reported as INFO instead of failing.  With
``--chapter-layout`` as well (the source uses ``\\chapter``), the last page of a
chapter is INFO too when the next page starts a top-level PDF bookmark.
Competition papers do not pass the flags and keep the full check.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


PAGE_NUMBER_RE = re.compile(r"^\s*(?:第\s*)?\d+(?:\s*页)?\s*$", re.IGNORECASE)
TOKEN_RE = re.compile(r"[\u3400-\u9fff]|[A-Za-z]+(?:[-'][A-Za-z]+)*|\d+(?:\.\d+)?")


@dataclass(frozen=True)
class SparsePage:
    page_number: int
    visible_units: int
    ink_coverage: float | None
    preview: str


def visible_units(text: str) -> int:
    lines = [line for line in text.splitlines() if not PAGE_NUMBER_RE.fullmatch(line)]
    return len(TOKEN_RE.findall("\n".join(lines)))


def _preview(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    body = " ".join(line for line in lines if line and not PAGE_NUMBER_RE.fullmatch(line))
    return body[:80] or "(无正文文本)"


# ── 学术论文（--academic）──────────────────────────────────────────────────────────────
# 学位论文、期刊论文的前置部分（罗马页码）、前后置短节（致谢、攻读学位期间成果、附录开头等）和双面排版的
# 空白偶数页本来就可能很空，不是“正文内部被遗留的一行”（论证逻辑第 8 期真实样稿：硕士论文的目录后空白页、
# “攻读学位期间发表的学术论文［待作者填写］”页被判失败，模型为此去改文档类选项）。
_ROMAN_RE = re.compile(r"(?=[ivxl]+$)(?:xl|l?x{0,3})(?:ix|iv|v?i{0,3})")
_ARABIC_MARK_RE = re.compile(r"(?:第)?(\d+)(?:页)?|[-—–](\d+)[-—–]")
_MATTER_HEADING_RE = re.compile(
    r"(?:致谢|谢辞|后记|攻读.{0,24}(?:成果|论文)|在学期间.{0,24}成果|作者简[介历]|个人简历|参考文献|"
    r"独创性声明|原创性声明|学位论文.{0,16}(?:授权|版权|使用).{0,8}|摘要|目录|插图(?:清单|目录)|"
    r"表格(?:清单|目录)|表格和插图清单|(?:主要)?符号(?:说明|表)|acknowledg(?:e)?ments?|references|"
    r"bibliography|abstract|contents|listof(?:figures|tables)|declaration|publications?)"
    r"|(?:附录|appendix|appendices).{0,30}",
    re.IGNORECASE)


def _norm(line: str) -> str:
    return re.sub(r"[\s\u3000]+", "", line)


def _roman_value(token: str) -> int | None:
    token = token.lower()
    if not token or not _ROMAN_RE.fullmatch(token):
        return None
    values = {"i": 1, "v": 5, "x": 10, "l": 50}
    total = 0
    for current, following in zip(token, token[1:] + " "):
        value = values[current]
        total += -value if values.get(following, 0) > value else value
    return total


def page_mark(line: str) -> tuple[str, int] | None:
    """一行（或一个 PDF 页码标签）是页码时返回 ("arabic" 或 "roman", 数值)，否则返回 None。"""
    token = _norm(line or "")
    match = _ARABIC_MARK_RE.fullmatch(token)
    if match:
        return "arabic", int(match.group(1) or match.group(2))
    value = _roman_value(token)
    return ("roman", value) if value else None


def running_lines(pages: list[str], minimum_pages: int = 3) -> set[str]:
    """页眉页脚：在至少 3 页里作为首行或末行出现的同一行（页码行不算）。"""
    counts: dict[str, int] = {}
    for text in pages:
        lines = [line for line in (_norm(raw) for raw in text.splitlines()) if line and page_mark(line) is None]
        for line in ({lines[0], lines[-1]} if lines else set()):
            counts[line] = counts.get(line, 0) + 1
    return {line for line, count in counts.items() if count >= minimum_pages}


def academic_exemption(text: str, label: str | None, running: set[str], next_starts_chapter: bool = False) -> str | None:
    """学术论文里这一页本来就可以很空时返回原因，否则返回 None（仍按正文空白页判）。"""
    lines = [line for line in (_norm(raw) for raw in text.splitlines()) if line]
    body = [line for line in lines if page_mark(line) is None and line not in running]
    number = page_mark(label) if label else None
    if number is None and lines:
        number = page_mark(lines[-1]) or page_mark(lines[0])
    if number and number[0] == "roman":
        return "前置部分（罗马页码）"
    if body and _MATTER_HEADING_RE.fullmatch(body[0]):
        return f"前后置部分的短节（{body[0][:16]}）"
    if not body and number and number[1] % 2 == 0:
        return "双面排版的空白偶数页"
    if body and next_starts_chapter:
        # 按章排版每章另起一页，上一章最后一页只剩几行是正常版式；不为它删改正文（页数只作参考）。
        return "章末页（下一页另起新的一章）"
    return None


def extract_chapter_starts(pdf_path: Path) -> set[int] | None:
    """PDF 书签里最高一级（学位论文是章）各自的起始页码（从 1 起）；没有书签返回 None。"""
    try:
        import fitz
        with fitz.open(pdf_path) as doc:
            if doc.needs_pass:
                return None
            toc = doc.get_toc(simple=True)
    except Exception:
        return None
    if not toc:
        return None
    top = min(level for level, _title, _page in toc)
    return {page for level, _title, page in toc if level == top and page >= 1}


def extract_labels(pdf_path: Path, count: int) -> list[str] | None:
    """PDF 页码标签（hyperref 默认写入：前置部分 i、ii…，正文 1、2…）；读不到返回 None。"""
    try:
        import fitz
        with fitz.open(pdf_path) as doc:
            if not doc.needs_pass and doc.page_count == count:
                labels = [page.get_label() for page in doc]
                if any(labels):
                    return labels
    except Exception:
        pass
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf_path))
        if "/PageLabels" in reader.trailer["/Root"]:
            labels = list(reader.page_labels)
            if len(labels) == count:
                return labels
    except Exception:
        pass
    return None


def apply_academic_exemptions(
    sparse: list[SparsePage], pages: list[str], labels: list[str] | None,
    chapter_starts: set[int] | None = None,
) -> tuple[list[SparsePage], list[tuple[SparsePage, str]]]:
    running = running_lines(pages)
    kept: list[SparsePage] = []
    exempt: list[tuple[SparsePage, str]] = []
    for item in sparse:
        label = labels[item.page_number - 1] if labels and len(labels) == len(pages) else None
        reason = academic_exemption(pages[item.page_number - 1], label, running,
                                    bool(chapter_starts) and item.page_number + 1 in chapter_starts)
        if reason:
            exempt.append((item, reason))
        else:
            kept.append(item)
    return kept, exempt


def _extract_pages_with_pdftotext(pdf_path: Path) -> list[str] | None:
    candidates: list[str] = []
    # Prefer the Poppler binary on PATH.  Some MiKTeX distributions ship a
    # pdftotext wrapper that writes UTF-16 on Windows; older code decoded that
    # as UTF-8 and mistook low bytes for dozens of phantom page breaks.
    executable = shutil.which("pdftotext")
    if executable:
        candidates.append(executable)
    xelatex = shutil.which("xelatex")
    if xelatex:
        sibling = Path(xelatex).with_name("pdftotext.exe")
        if sibling.is_file() and str(sibling) not in candidates:
            candidates.append(str(sibling))
    for executable in candidates:
        result = subprocess.run(
            [executable, "-layout", "-enc", "UTF-8", str(pdf_path), "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if result.returncode != 0:
            continue
        raw = result.stdout
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16", errors="replace")
        elif raw and raw.count(b"\x00") / len(raw) > 0.08:
            # Defensive fallback for wrappers that ignore ``-enc UTF-8``.
            text = raw.decode("utf-16-le", errors="replace")
        else:
            text = raw.decode("utf-8", errors="replace")
        pages = text.split("\f")
        while pages and not pages[-1].strip():
            pages.pop()
        if pages and any(TOKEN_RE.search(page) for page in pages):
            return pages
    return None


def _extract_pages_with_pypdf(pdf_path: Path) -> list[str] | None:
    try:
        from pypdf import PdfReader

        return [page.extract_text() or "" for page in PdfReader(str(pdf_path)).pages]
    except Exception:
        return None


def extract_pages(pdf_path: Path) -> list[str]:
    poppler_pages = _extract_pages_with_pdftotext(pdf_path)
    pypdf_pages = _extract_pages_with_pypdf(pdf_path)
    # A decoder/wrapper bug must never invent physical pages.  pypdf reads the
    # PDF page tree directly, so prefer its count whenever the two disagree.
    pages = (pypdf_pages if poppler_pages and pypdf_pages
             and len(poppler_pages) != len(pypdf_pages)
             else poppler_pages or pypdf_pages)
    if not pages:
        try:
            import fitz
            with fitz.open(pdf_path) as doc:
                if not doc.needs_pass and doc.page_count:
                    pages = [page.get_text() for page in doc]
        except Exception:
            pass
    if not pages:
        raise RuntimeError("无法提取 PDF 分页文本（内置 PDF 库和外部检查均未取得结果）")
    return pages


def _pgm_ink_coverage(path: Path) -> float:
    data = path.read_bytes()
    position = 0

    def token() -> bytes:
        nonlocal position
        while position < len(data):
            if data[position:position + 1] == b"#":
                position = data.find(b"\n", position)
                if position < 0:
                    raise ValueError("invalid PGM comment")
            elif data[position] in b" \t\r\n":
                position += 1
            else:
                break
        start = position
        while position < len(data) and data[position] not in b" \t\r\n#":
            position += 1
        return data[start:position]

    magic = token()
    width, height, max_value = int(token()), int(token()), int(token())
    while position < len(data) and data[position] in b" \t\r\n":
        position += 1
    if magic == b"P5":
        pixels = data[position:position + width * height]
        if max_value > 255:
            raise ValueError("16-bit PGM is unsupported")
        dark = sum(value < 245 for value in pixels)
        return dark / max(1, len(pixels))
    if magic == b"P2":
        values = [int(value) for value in data[position:].split()]
        dark = sum(value < max_value * 0.96 for value in values)
        return dark / max(1, len(values))
    raise ValueError(f"unsupported PGM format: {magic!r}")


def render_ink_coverage(pdf_path: Path, page_number: int) -> float | None:
    # Installed clients already include PyMuPDF. Do not treat a full-page
    # graphic as blank just because the external pdftoppm executable is absent.
    try:
        import fitz
        with fitz.open(pdf_path) as doc:
            if not doc.needs_pass and 1 <= page_number <= doc.page_count:
                page = doc[page_number - 1]
                scale = min(1 / 3, 1000 / max(page.rect.width, page.rect.height))
                pixels = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False).samples
                if pixels:
                    return sum(value < 245 for value in pixels) / len(pixels)
    except Exception:
        pass
    executable = shutil.which("pdftoppm")
    if not executable:
        return None
    with tempfile.TemporaryDirectory(prefix="modex-page-density-") as tmp:
        prefix = Path(tmp) / "page"
        result = subprocess.run(
            [
                executable, "-f", str(page_number), "-l", str(page_number),
                "-r", "24", "-gray", "-singlefile", str(pdf_path), str(prefix),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        pgm = prefix.with_suffix(".pgm")
        if result.returncode != 0 or not pgm.is_file():
            return None
        try:
            return _pgm_ink_coverage(pgm)
        except (OSError, ValueError):
            return None


def find_sparse_pages(
    pages: list[str],
    coverage_for_page: Callable[[int], float | None],
    *,
    minimum_units: int = 35,
    maximum_sparse_ink: float = 0.008,
) -> list[SparsePage]:
    sparse: list[SparsePage] = []
    # The first page may be a cover.  The final page may legitimately contain
    # only the tail of an appendix/reference list.  All interior pages are gated.
    for index, text in enumerate(pages, start=1):
        if index == 1 or index == len(pages):
            continue
        units = visible_units(text)
        if units >= minimum_units:
            continue
        coverage = coverage_for_page(index)
        if coverage is None:
            # Without rendering, do not mistake a full-page graphic for a blank
            # page.  Only the strongest text-only signal remains a hard failure.
            is_sparse = units <= 5
        else:
            is_sparse = coverage < maximum_sparse_ink
        if is_sparse:
            sparse.append(SparsePage(index, units, coverage, _preview(text)))
    return sparse


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path, nargs="?", help="PDF 文件，或含 main.pdf 的论文目录、工作区根目录")
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--academic", action="store_true",
                        help="学术论文：前置部分、前后置短节、双面排版空白偶数页只提示不判失败")
    parser.add_argument("--chapter-layout", action="store_true",
                        help="和 --academic 一起用：按章排版（有 \\chapter），章末页只提示不判失败")
    args = parser.parse_args(argv[1:])
    if args.workspace and args.pdf:
        parser.error("只能指定 PDF 路径或 --workspace 之一")
    pdf_path = (args.pdf or args.workspace or Path.cwd()).resolve()
    if pdf_path.is_dir():
        pdf_path = pdf_path / ("main.pdf" if pdf_path.name=="paper" or (pdf_path/"main.pdf").is_file() else "paper/main.pdf")
    if not pdf_path.is_file():
        print(f"FAIL: PDF 不存在: {pdf_path}")
        return 1
    try:
        pages = extract_pages(pdf_path)
    except RuntimeError as exc:
        print(f"FAIL: {exc}")
        return 1
    sparse = find_sparse_pages(
        pages,
        lambda page_number: render_ink_coverage(pdf_path, page_number),
    )
    if not pages or not any(visible_units(page) for page in pages):
        print("FAIL: 未找到可核对的论文正文内容")
        return 1
    if args.academic and sparse:
        sparse, exempt = apply_academic_exemptions(
            sparse, pages, extract_labels(pdf_path, len(pages)),
            extract_chapter_starts(pdf_path) if args.chapter_layout else None)
        for item, reason in exempt:
            print(f"  INFO: 第 {item.page_number} 页是{reason}，学术论文版式允许，不算正文内部空白页，不要为它改模板或文档类选项"
                  f"（内容: {item.preview}）")
    if sparse:
        print("FAIL: 检测到正文内部大面积空白页")
        for item in sparse:
            coverage = "不可用" if item.ink_coverage is None else f"{item.ink_coverage:.3%}"
            print(
                f"  - 第 {item.page_number} 页: 文本单位 {item.visible_units}, "
                f"页面墨迹覆盖 {coverage}, 内容: {item.preview}"
            )
        print("  请移除正文章节间的 \\clearpage/\\newpage，或修复被单独遗留的表后尾段。")
        return 1
    print(f"OK: {len(pages)} 页中未发现正文内部大面积空白页")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
