"""Deterministic, offline source checks for the evidence graph.

These checks establish where a registered number appears. They do not infer
causality, certify publications online, or replace the compiled-paper gates.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import re

_HEADINGS = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]+([^\n]+)|\\(?:chapter|(?:sub)*section)\*?\{([^}\n]+)\}"
    r"|\\(begin|end)\{abstract\})", re.M,
)
_CITE = re.compile(r"\\(?:cite[pt]?|upcite|autocite|parencite|textcite)\*?(?:\[[^\]]*\]){0,2}\{([^{}]+)\}")
_DOI = re.compile(r"10\.\d{4,9}/\S+", re.I)


_INPUT = re.compile(r"\\(input|include)(?![A-Za-z@])\s*(?:\{([^{}]+)\}|([^\s{}%]+))")
_INCLUDE_ONLY = re.compile(r"\\includeonly\s*\{([^{}]*)\}")
_TEX_COMMENTS = re.compile(
    r"(?<!\\)%[^\n]*|\\begin\{(verbatim\*?|lstlisting|minted|comment)\}.*?\\end\{\1\}"
    r"|\\iffalse\b.*?\\fi\b|\\verb\*?([^\s\w]).*?\2", re.S,
)
_MD_CODE = re.compile(
    r"<!--.*?-->|^[ \t]{0,3}(\x60{3,}|~{3,})[^\n]*\n.*?(?:^[ \t]{0,3}\1[ \t]*$|\Z)"
    r"|(?<!\x60)(\x60+)[^\n]*?\2(?!\x60)", re.M | re.S,
)


def _visible(text, *, tex):
    """Mask code and comments without shifting lines or offsets."""
    return (_TEX_COMMENTS if tex else _MD_CODE).sub(
        lambda m: re.sub(r"[^\n]", " ", m[0]), text)


def _source(files, path: str, *, full=False) -> str:
    source = files.path(path)
    if not source.is_relative_to(files.ws / "paper") or source.suffix.lower() not in (".md", ".tex"):
        raise ValueError("Use a Markdown or TeX source under paper/")
    tex = source.suffix.lower() == ".tex"
    text = _visible(files.read(path, text=True).replace("\r\n", "\n"), tex=tex)
    if tex:
        start = text.find(r"\begin{document}")
        if start >= 0 and not full:
            text = "\n" * text[:start].count("\n") + text[start:]
        text = text.split(r"\end{document}", 1)[0]
    return text


def _sections(text):
    section = "body"
    offset = 0
    for match in _HEADINGS.finditer(text):
        yield section, offset, match.start()
        offset = match.end()
        title = match[1] or match[2] or ""
        if match[3] == "begin" or re.search(r"摘要|abstract|summary", title, re.I):
            section = "abstract"
        elif re.search(r"结论|总结|conclusions?", title, re.I):
            section = "conclusion"
        else:
            section = "body"
    yield section, offset, len(text)


def locate(files, loc, literal: str) -> dict:
    path, quote, section = loc["path"], loc["quote"], loc["section"]
    if section not in ("abstract", "body", "conclusion") or not isinstance(quote, str) or not quote.strip():
        raise ValueError("Expected section abstract/body/conclusion and a nonempty quote")
    if "line" in loc and (type(loc["line"]) is not int or loc["line"] < 1):
        raise ValueError("Line numbers start at 1")
    text = _source(files, path)
    normalized = quote.replace(r"\%", "%").replace("％", "%").replace("−", "-")
    token = re.escape(literal).replace("%", r"\s*%")
    # Never match 12.68 as a substring of -12.68, 112.68 or 12.689.
    if not re.search(r"(?<![.\d+-])" + token + r"(?!\d|\.\d|\s*%)", normalized):
        raise ValueError(f"Quote does not contain the calculated value {literal}")
    places = []
    for name, start, end in _sections(text):
        if name != section:
            continue
        for match in re.finditer(re.escape(quote), text[start:end]):
            line = text.count("\n", 0, start + match.start()) + 1
            if "line" not in loc or line == loc["line"]:
                places.append(line)
    if len(places) != 1:
        raise ValueError(f"Expected one exact quote in {path} {section}, found {len(places)}")
    return {**loc, "line": places[0]}


def _sources(files, main, *, skip_generated=False, figure_slots=None):
    """Walk active local chapters only. Exclude archived files and excluded includes."""
    seen = {}
    pending = [main]
    allowed = None
    while pending:
        path = pending.pop()
        name = files.path(path).relative_to(files.ws).as_posix()
        if name in seen:
            continue
        if len(seen) >= 256:
            raise ValueError("Too many included files to check safely")
        if name == main and name.endswith(".tex"):
            raw = _source(files, name, full=True)
            if header := _INCLUDE_ONLY.search(raw):
                allowed = {k.strip().removeprefix("./").removesuffix(".tex") for k in header[1].split(",")}
            start = raw.find(r"\begin{document}")
            text = "\n" * raw[:start].count("\n") + raw[start:] if start >= 0 else raw
        else:
            text = _source(files, name)
        seen[name] = text
        if name.endswith(".tex"):
            for m in reversed(list(_INPUT.finditer(text))):
                inc = (m[2] or m[3]).strip().removeprefix("./")
                if m[1] == "include" and allowed is not None and inc.removesuffix(".tex") not in allowed:
                    continue
                inc = inc if inc.endswith(".tex") else inc + ".tex"
                child = (Path(main).parent / inc).as_posix()
                if figure_slots is not None and (match:=re.fullmatch(
                        r"paper/_generated/maFigure_([A-Za-z0-9][A-Za-z0-9_-]{0,79})\.tex",child)):
                    figure_slots.add(match[1])
                    continue
                if skip_generated and child == "paper/_generated/vars.tex":
                    continue
                if not files.path(child).is_file() and name != main:
                    child = (Path(name).parent / inc).as_posix()
                pending.append(child)
    return seen


def _norm(value):
    return re.sub(r"[^\w]+", "", str(value).casefold())


def _bib_sources(files, text, main):
    """Respect explicit bibliography declarations, including those in the preamble."""
    if main.endswith(".tex"):
        raw = _source(files, main, full=True)
        preamble, _, _ = raw.partition(r"\begin{document}")
        if preamble != raw:
            text = preamble + "\n" + text
    declarations = re.findall(r"\\(?:bibliography|addbibresource)(?:\[[^\]]*\])?\s*\{([^{}]+)\}", text)
    if declarations:
        seen = set()
        for item in declarations:
            for name in item.split(","):
                name = name.strip()
                if not name.endswith(".bib"):
                    name += ".bib"
                path = files.path((Path(main).parent / name).as_posix())
                if not path.is_relative_to(files.ws / "paper"):
                    raise ValueError("Use a local bibliography under paper/")
                if path not in seen:
                    seen.add(path)
                    yield path
    elif r"\bibitem" not in text:
        yield from sorted(files.path("paper").glob("*.bib"))


def _doi(value):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", str(value).strip(), flags=re.I).casefold()


def _bibliography(files, sources, reference_file, main):
    """Check citation links and compare fields with a supplied local retrieval export."""
    from . import scholarship
    text = "\n".join(sources.values())
    findings, warnings = [], []
    refs = {}
    if reference_file is None and files.path(scholarship.PATH).is_file():
        reference_file = scholarship.PATH
    if reference_file:
        data = files.json(reference_file)
        if not isinstance(data, list):
            raise ValueError("references must point to a JSON array")
        for row in data:
            if (not isinstance(row, dict) or not isinstance(row.get("key"), str)
                    or not row["key"].strip() or row["key"] in refs):
                raise ValueError("Every reference needs a distinct key")
            refs[row["key"]] = row

    inline = dict(inline_references(text, markdown=main.endswith(".md")))
    keys = re.findall(r"\\bibitem(?:\[[^\]]*\])?\{([^{}]+)\}", text)
    cited = {key.strip() for group in _CITE.findall(text) for key in group.split(",")}
    bibs = _bib_sources(files, text, main)
    if main.endswith(".md"):
        visible = scholarship.prose(text, True)
        for bracket in re.findall(r"\[([^\]\n]*?@[\w.:-]+[^\]\n]*)\]", visible):
            cited.update(re.findall(r"@([\w.:-]+)", bracket))
        if inline:
            if not cited:
                # A numbered, self-contained Word manuscript does not use a
                # leftover bibliography from an earlier TeX export.
                bibs = ()
            numbered = {key for key in scholarship.numbers(visible) if key in inline}
            cited.update(numbered)
            keys.extend(numbered)
    local_matches = []
    for fp in bibs:
        if not fp.is_file():
            findings.append({"code":"missing_bibliography", "path":fp.relative_to(files.ws).as_posix()})
            continue
        bib = files.read(fp.relative_to(files.ws).as_posix(), text=True)
        entries = list(re.finditer(r"^\s*@(\w+)\s*[{(]\s*([^,]+),", bib, re.M))
        for i, entry in enumerate(entries):
            if entry[1].lower() in ("string", "comment", "preamble"):
                continue
            key = entry[2].strip()
            keys.append(key)
            raw = bib[entry.end():entries[i + 1].start() if i + 1 < len(entries) else len(bib)]
            fields = {}
            for field in ("author", "title", "year", "doi"):
                match = re.search(r"(?i)\b" + field + r'\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|"([^"]*)"|(\d+))', raw)
                fields[field] = next((g.strip() for g in match.groups() if g), "") if match else ""
            if key not in cited:
                continue
            if fields["doi"] and not _DOI.fullmatch(_doi(fields["doi"])):
                findings.append({"code": "malformed_doi", "key": key})
            if key in refs and scholarship.compare_fields(key, fields, refs[key], findings, warnings):
                local_matches.append(key)
    for key in sorted(cited & inline.keys() & refs.keys()):
        if scholarship.compare_inline(key, inline[key], refs[key], findings, warnings):
            local_matches.append(key)
    for key in sorted(cited - set(keys)):
        findings.append({"code": "unresolved_citation", "key": key})
    for key, count in Counter(keys).items():
        if count > 1 and key in cited:
            findings.append({"code": "duplicate_bibliography_key", "key": key})
    for key in sorted(cited - set(local_matches)):
        warnings.append({"code": "unverified_reference", "key": key})
    review = scholarship.check(files, sources, reference_file, refs, cited, findings, warnings)
    return findings, warnings, sorted(cited), sorted(local_matches), review


def inline_references(text, *, markdown):
    """Read a numbered reference list or thebibliography in active, code-masked text."""
    if not markdown:
        for block in re.findall(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", text, re.S):
            for key, raw in re.findall(
                    r"\\bibitem(?:\[[^\]]*\])?\{([^{}]+)\}(.*?)(?=\\bibitem|\\end\{thebibliography\})",
                    block, re.S):
                yield key.strip(), raw.strip()
        return
    heading = re.search(r"(?im)^[ \t]*#{1,6}\s*(?:\d+[.、 ]*)?(?:参考文献|references|bibliography)[ \t]*$", text)
    if not heading:
        return
    section = re.split(r"(?m)^[ \t]*#{1,6}\s+", text[heading.end():], maxsplit=1)[0]
    markers = list(re.finditer(
        r"(?m)^[ \t]*(?:(?:[-*+]\s+)?[\[［](\d+)[\]］]|(\d+)[.)、][ \t]+|[-*+][ \t]+)", section))
    if not markers:
        for i, block in enumerate(re.split(r"\n\s*\n", section.strip()), 1):
            if block.strip():
                yield str(i), block.strip()
    for i, m in enumerate(markers):
        end = markers[i+1].start() if i+1 < len(markers) else len(section)
        yield m[1] or m[2] or str(i+1), section[m.end():end].strip()


def _figure_targets(text):
    """Collect explicit image references. A filename in prose or a label is insufficient."""
    paths = re.findall(r"\\includegraphics\*?\s*(?:\[[^\]]*\]\s*)?\{([^{}]+)\}", text)
    for match in re.finditer(r"!\[[^\]\n]*\]\(\s*(?:<([^>]+)>|([^\s)]+))", text):
        paths.append(match[1] or match[2])
    paths.extend(re.findall(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", text, re.I))
    links = dict(re.findall(r"(?m)^\s*\[([^\]\n]+)\]:\s*<?([^\s>]+)>?", text))
    for alt, ref in re.findall(r"!\[([^\]\n]*)\]\[([^\]\n]*)\]", text):
        if ref or alt:
            paths.append(links.get(ref or alt, ""))
    return {p.strip().replace("\\", "/").removeprefix("./") for p in paths if p.strip()}


def _uses_figure(path, targets):
    path = Path(path.replace("\\", "/"))
    for name in targets:
        partner = Path(name.removeprefix("../"))
        if partner.parent not in (Path("."), path.parent):
            continue
        if partner.name == path.name or partner.name == path.stem:
            return True
    return False


def review(files, spec: dict, payload: dict, records: dict) -> dict:
    ext = "md" if spec.get("output_mode") == "docx" else "tex"
    main = payload.get("paper", f"paper/main.{ext}")
    intake = spec["intake"]
    rules = spec.get("official_rules") or {}
    if not isinstance(rules, dict):
        raise ValueError("Expected a rules object")
    sources = _sources(files, main)
    text = "\n".join(sources.values())
    findings, warnings, cited, local_matches, scholarship = _bibliography(files, sources, payload.get("references"), main)
    from .academic_review import compare_claims, examine
    from .paper_audit import _source as active_body

    def flag(code, severity, message, path, line=None, **details):
        target = findings if severity=="error" else warnings
        if sum(row["code"]==code for row in target)<4:
            target.append(dict(code=code, severity=severity, message=message, path=path, line=line, **details))

    # Direct review must reach the same arithmetic checks as the writing gate.
    body = active_body(files.ws, files.path(main), flag, [])
    if body:
        examine(files.ws, main, body, flag)
    from . import writing_reference
    style_review=writing_reference.review(files.ws,intake,body,flag)
    for row in compare_claims(records):
        (findings if row["severity"] == "error" else warnings).append(row)
    graphic_source = text
    if ext == "tex":
        from .eval_judge import _import_shared_script
        scope = _import_shared_script("paper_source_scope")
        graphic_source = _import_shared_script("tex_graphics").expand_graphics(
            text, scope.strip_comments(files.read(main, text=True)))
    links = _figure_targets(graphic_source)
    if spec.get("output_mode") and files.path(main).suffix.lower() != "." + ext:
        findings.append({"code": "wrong_template_format", "expected": ext})
    titles = [m[1] or m[2] or ("abstract" if m[3] == "begin" else "") for m in _HEADINGS.finditer(text)]
    start = 0
    for title in intake.get("paper_sections") or []:
        match = next((i for i in range(start, len(titles)) if _norm(title) in _norm(titles[i])), None)
        if match is None:
            findings.append({"code": "missing_or_out_of_order_section", "title": title})
        else:
            start = match + 1
    if not any(n == "abstract" and text[a:b].strip() for n, a, b in _sections(text)):
        findings.append({"code": "missing_abstract"})
    if re.search(r"\[论文标题\]|\[Paper Title\]|\bTODO\b|To be written|待补充|待撰写|\[verify\]", text, re.I):
        findings.append({"code": "unresolved_placeholder"})
    from .paper_audit import _DISCLOSURE
    if rules.get("ai_disclosure") in ("required", "required_exempt_from_page_limit") and not _DISCLOSURE.search(text):
        findings.append({"code": "missing_ai_disclosure"})
    if rules.get("forbid_identity") and re.search(r"(?:学校|队员\s*\d*|指导教师|学号)\s*[:：]\s*\S+", text):
        findings.append({"code": "possible_identity_leak"})
    labels = re.findall(r"\\label\{([^{}]+)\}", text)
    for label, count in Counter(labels).items():
        if count > 1:
            findings.append({"code": "duplicate_label", "label": label})
    for target in set(re.findall(r"\\(?:eqref|ref|autoref|pageref)\{([^{}]+)\}", text)) - set(labels):
        findings.append({"code": "unresolved_label", "label": target})

    traceable = set()
    for key, record in records.items():
        if record["kind"] == "claim":
            for loc in record["details"]["locations"]:
                path = files.path(loc["path"]).relative_to(files.ws).as_posix()
                if path not in sources:
                    findings.append({"code": "unreferenced_source", "id": key, "path": path})
                else:
                    # Register the particular number, not every claim in its paragraph.
                    traceable.add((path, loc["line"], record["details"].get("displayed")))
        elif record["kind"] in ("figure", "table"):
            entry = record["payload"]
            location = entry["paper_location"]
            if record["kind"] == "figure":
                if not _uses_figure(entry["path"], links):
                    findings.append({"code": "figure_not_linked", "id": key, "expected": entry["path"]})
                elif location not in text:
                    # User descriptions such as “第二问的结果” are not literal headings.
                    # Numbered figures may also be generated by TeX. Do not require hard-coding them.
                    if re.fullmatch(r"(?:fig(?:ure)?\.?|图)\s*\d+[a-z]?", location, re.I):
                        warnings.append({"code": "check_figure_number", "id": key, "location": location})
            elif location not in text:
                findings.append({"code": "unresolved_location", "id": key, "location": location})
    for path, source in sources.items():
        for section, start, end in _sections(source):
            if section not in ("abstract", "conclusion"):
                continue
            for m in re.finditer(r"[+−-]?\d+(?:\.\d+)?\s*\\?[%％]", source[start:end]):
                line = source.count("\n", 0, start + m.start()) + 1
                value = re.sub(r"[\s\\]", "", m[0]).replace("％", "%").replace("−", "-")
                if (path, line, value) not in traceable:
                    warnings.append({"code": "check_unregistered_percentage", "path": path,
                                     "line": line, "value": value})
    return {
        "ok": not findings, "findings": findings, "warnings": warnings,
        "files": files.hashes, "sections": [s for s in titles if s], "citations": cited,
        "scholarship": scholarship, "writing_review": style_review,
        "matched_local_records": local_matches, "writing_style": intake.get("writing_style", "preset"),
        "citation_style": intake.get("citation_style", "preset"),
        "manual_review": ["检查推导、假设、符号、单位和因果解释。", "核对原文、文献真实性及 AI 使用记录。",
                          "运行编译门禁核对页数、匿名、公式和图表排版。"],
    }
