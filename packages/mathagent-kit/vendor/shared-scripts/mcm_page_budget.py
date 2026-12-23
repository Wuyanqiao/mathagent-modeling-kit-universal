#!/usr/bin/env python3
"""MCM/ICM final-PDF layout report: pages against the 25-page reference (AI Use Report excluded) and
the Table of Contents.

Official wording (2025 MCM Problems A and B; ICM uses the same list):

    Your PDF solution of no more than 25 total pages should include:
    One-page Summary Sheet. Table of Contents. Your complete solution. [memo/letter if asked]
    References list. AI Use Report (If used does not count toward the 25-page limit.)
    Note: There is no specific required minimum page length ...

So everything before the AI Use Report counts (summary, contents, body, memo/letter, references,
appendices, code listings) and there is no minimum.  Only workspaces whose CLAUDE.md declares
``- template: comp_mcm`` are checked; every other paper prints SKIP.

The counted range is located from the PDF outline (hyperref bookmarks), with a text fallback, so the
result is an exact page count rather than a character estimate.  The page count is a reference for the
team (user decision 2026-10-09: no hard cap, never delete content to fit); only a missing contents
page, which the official list requires, fails.

Usage:  python _utils/mcm_page_budget.py paper/main.pdf [--workspace .] [--limit 25]
Exit:   0 = contents page present (pages over the reference only WARN) or not MCM;
        1 = contents page missing; 2 = PDF unreadable.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MCM_TEMPLATE_LINE = "- template: comp_mcm"
OFFICIAL_LIMIT = 25   # a team may aim lower, never higher
AI_REPORT_RE = re.compile(
    r"report\s+on\s+(?:the\s+)?use\s+of\s+(?:generative\s+)?ai|ai\s+use\s+report|"
    r"use\s+of\s+(?:generative\s+)?ai\s+report",
    re.IGNORECASE,
)
# A heading line on its own ("Report on Use of AI", "Appendix C: Report on Use of AI"), not a contents
# entry with dot leaders and not a sentence that mentions the report. Word-exported PDFs have no
# bookmarks and the heading often starts mid-page, so the outline and top-of-page lookups miss it.
STANDALONE_AI_RE = re.compile(
    r"^\s*(?:appendix\s+[a-z0-9]+\s*[:.\-–]?\s*|[a-z0-9]{1,3}[.)]?\s+)?(?:" + AI_REPORT_RE.pattern
    + r")(?:\s+tools?)?\s*$",
    re.IGNORECASE,
)
CONTENTS_RE = re.compile(r"^\s*(?:table\s+of\s+)?contents\s*$", re.IGNORECASE)
# Page-count notes are for the team to decide; the release gate shows them but never asks a model to "fix" them.
REPORT_ONLY = "[report only]"
HEADER_RE = re.compile(r"^\s*(?:team\s*#|page\s+\d+\s+of\s+\d+)", re.IGNORECASE)
NOT_BODY_RE = re.compile(r"^\s*(?:(?:table\s+of\s+)?contents|summary(?:\s+sheet)?|abstract)\s*$", re.IGNORECASE)
TOP_FRACTION = 0.35   # a heading this close to the top starts a fresh page
TOP_LINES = 8         # text fallback: heading within the first non-header lines


def is_mcm_workspace(workspace: Path) -> bool:
    claude = workspace / "CLAUDE.md"
    try:
        lines = claude.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return False
    return any(line.strip("\r").strip() == MCM_TEMPLATE_LINE for line in lines)


@dataclass
class PdfInfo:
    pages: list[str]
    outline: list[tuple[int, str, int]]          # (level, title, 1-based page)
    heading_top: dict[int, bool] = field(default_factory=dict)  # page -> AI heading near the top


def _top_lines(text: str) -> list[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return [line for line in lines if not HEADER_RE.match(line)][:TOP_LINES]


def _read_with_fitz(pdf: Path) -> PdfInfo:
    import fitz  # PyMuPDF

    doc = fitz.open(pdf)
    pages = [page.get_text() for page in doc]
    outline = [(int(level), str(title), int(page)) for level, title, page in doc.get_toc(simple=True)]
    heading_top: dict[int, bool] = {}
    for number, page in enumerate(doc, start=1):
        if not AI_REPORT_RE.search(pages[number - 1]):
            continue
        height = float(page.rect.height) or 1.0
        # Position of the heading line itself; a sentence that only mentions the report must not count.
        tops = [line["bbox"][1] for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                if STANDALONE_AI_RE.match("".join(span["text"] for span in line["spans"]))]
        if not tops:
            for needle in ("Use of AI", "AI Use Report", "USE OF AI"):
                tops.extend(rect.y0 for rect in page.search_for(needle))
        if tops:
            heading_top[number] = min(tops) / height <= TOP_FRACTION
    return PdfInfo(pages, outline, heading_top)


def _read_with_pypdf(pdf: Path) -> PdfInfo:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf))
    pages = [(page.extract_text() or "") for page in reader.pages]
    outline: list[tuple[int, str, int]] = []

    def walk(items, level: int) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
                continue
            try:
                outline.append((level, str(item.title), reader.get_destination_page_number(item) + 1))
            except Exception:
                continue

    try:
        walk(reader.outline, 1)
    except Exception:
        outline = []
    return PdfInfo(pages, outline)


def read_pdf(pdf: Path) -> PdfInfo:
    errors = []
    for reader in (_read_with_fitz, _read_with_pypdf):
        try:
            return reader(pdf)
        except Exception as exc:  # missing library or unreadable file: try the next reader
            errors.append(f"{reader.__name__}: {exc}")
    raise RuntimeError("; ".join(errors))


@dataclass
class Budget:
    total: int
    counted: int
    ai_start: int | None
    toc_found: bool
    body_start: int | None
    sections: list[tuple[str, int, int]]         # (title, first page, pages)


def analyse(info: PdfInfo) -> Budget:
    total = len(info.pages)
    ai_start = None
    for _level, title, page in info.outline:
        if page > 1 and AI_REPORT_RE.search(title):
            ai_start = page
            break
    if ai_start is None:
        # No bookmark (Word export, or a LaTeX build without hyperref): the heading line anywhere on the page.
        for number in range(2, total + 1):
            if any(STANDALONE_AI_RE.match(line) for line in info.pages[number - 1].splitlines()):
                ai_start = number
                break
    if ai_start is None:
        counted = total
    else:
        at_top = info.heading_top.get(ai_start)
        if at_top is None:
            at_top = any(STANDALONE_AI_RE.match(line) for line in _top_lines(info.pages[ai_start - 1]))
        counted = ai_start - 1 if at_top else ai_start

    toc_found = total >= 2 and any(CONTENTS_RE.match(line) for line in _top_lines(info.pages[1]))
    level_one = [(title, page) for level, title, page in info.outline if level == 1]
    body_start = next((page for title, page in level_one if not NOT_BODY_RE.match(title)), None)
    sections = []
    for index, (title, page) in enumerate(level_one):
        nxt = level_one[index + 1][1] if index + 1 < len(level_one) else (ai_start or total + 1)
        if ai_start is not None and page >= ai_start:
            continue
        sections.append((title, page, max(nxt - page, 0)))
    return Budget(total, counted, ai_start, toc_found, body_start, sections)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--workspace", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--word", action="store_true",
                        help="the PDF was rendered from the Word export: give Word-side advice instead of LaTeX")
    args = parser.parse_args()

    pdf = args.pdf.resolve()
    workspace = (args.workspace or pdf.parent.parent).resolve()
    args.limit = min(args.limit, OFFICIAL_LIMIT) if args.limit > 0 else OFFICIAL_LIMIT
    if not is_mcm_workspace(workspace):
        print("SKIP: not an MCM/ICM workflow (CLAUDE.md has no '- template: comp_mcm')")
        return 0
    if not pdf.is_file():
        print(f"UNAVAILABLE: final PDF missing: {pdf}")
        return 2
    try:
        budget = analyse(read_pdf(pdf))
    except Exception as exc:
        print(f"UNAVAILABLE: cannot read PDF pages/outline: {exc}")
        return 2

    if not budget.ai_start:
        ai_note = "no AI Use Report found (every page counts)"
    elif budget.counted >= budget.ai_start:
        ai_note = (f"AI Use Report starts mid-page on PDF page {budget.ai_start} (that page still counts, "
                   "the pages after it do not)")
    else:
        ai_note = f"AI Use Report starts on PDF page {budget.ai_start} (not counted)"
    info = [f"MCM pages: {budget.counted}/{args.limit} counted (summary + contents + solution + memo/letter + "
            f"references + appendices); {ai_note}; PDF total {budget.total}."]
    if budget.sections:
        largest = sorted(budget.sections, key=lambda item: item[2], reverse=True)[:6]
        info.append("Largest parts before the AI report: " + "; ".join(
            f"{title[:60]} = {pages} p (from p.{page})" for title, page, pages in largest))

    # FAIL lines first: the release gate forwards only the lines from the first FAIL onward.
    fails, warns = [], []
    if budget.counted > args.limit:
        over = budget.counted - args.limit
        # Reference only: report it so the team can decide; nothing is removed or shrunk automatically.
        warns.append(
            f"WARN: {REPORT_ONLY} {budget.counted} pages before the AI Use Report, {over} over the MCM {args.limit}-page "
            "submission reference. Reported for the team to decide; no content is removed and no figure or "
            "font is shrunk automatically." + ("" if args.word else " See the largest parts above.")
        )
    if not budget.toc_found:
        fails.append("FAIL: Table of Contents missing on page 2. The official MCM/ICM statement lists it right after "
                     "the one-page Summary Sheet; " + (
                         "keep the <!-- toc --> line between two <!-- pagebreak --> lines right after the Summary "
                         "Sheet keywords in paper/main.md." if args.word else
                         "restore {\\setlength{\\parskip}{0pt}\\tableofcontents} after \\maketitle."))
    elif budget.body_start and budget.body_start > 3:
        warns.append(f"WARN: {REPORT_ONLY} the Table of Contents runs over one page (body starts on PDF page "
                     f"{budget.body_start}); " + ("shorten subsection titles." if args.word else
                                                  "add \\setcounter{tocdepth}{1} to the preamble or shorten "
                                                  "subsection titles."))
    for line in fails + info + warns:
        print(line)
    if not fails:
        within = "within" if budget.counted <= args.limit else "over"
        print(f"OK: contents page present; {within} the MCM {args.limit}-page reference.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
