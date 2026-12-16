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
_CITE = re.compile(r"\\(?:cite[pt]?|autocite|parencite|textcite)\*?(?:\[[^\]]*\]){0,2}\{([^{}]+)\}")
_DOI = re.compile(r"10\.\d{4,9}/\S+", re.I)


def _source(files, path: str) -> str:
    source = files.path(path)
    if not source.is_relative_to(files.ws / "paper") or source.suffix.lower() not in (".md", ".tex"):
        raise ValueError("Use a Markdown or TeX source under paper/")
    text = files.read(path, text=True)
    if source.suffix.lower() == ".tex":
        text = re.sub(r"(?<!\\)%[^\n]*", "", text)
        # Retain line numbers while excluding the TeX preamble and trailing comments.
        start = text.find(r"\begin{document}")
        if start >= 0:
            text = "\n" * text[:start].count("\n") + text[start:]
        return text.split(r"\end{document}", 1)[0]
    return re.sub(r"<!--.*?-->|^~~~.*?^~~~.*?$|^\x60{3}.*?^\x60{3}.*?$",
                  lambda m: "\n" * m[0].count("\n"), text, flags=re.M | re.S)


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


def _sources(files, main):
    """Follow only local TeX input files under the paper folder."""
    seen = {}
    pending = [main]
    while pending:
        path = pending.pop()
        name = files.path(path).relative_to(files.ws).as_posix()
        if name in seen:
            continue
        text = _source(files, name)
        seen[name] = text
        if name.endswith(".tex"):
            refs = re.findall(r"\\(?:input|include)\s*\{([^{}]+)\}", text)
            for target in reversed(refs):
                include = Path(target) if target.endswith(".tex") else Path(target + ".tex")
                pending.append((Path(main).parent / include).as_posix())
    return seen


def _norm(value):
    return re.sub(r"[^\w]+", "", str(value).casefold())


def _bibliography(files, text, reference_file):
    """Check citation links and compare fields with a supplied local retrieval export."""
    findings, warnings = [], []
    refs = {}
    if reference_file:
        data = files.json(reference_file)
        if not isinstance(data, list):
            raise ValueError("references must point to a JSON array")
        for row in data:
            if not isinstance(row, dict) or not row.get("key") or row["key"] in refs:
                raise ValueError("Every reference needs a distinct key")
            refs[row["key"]] = row

    keys = re.findall(r"\\bibitem(?:\[[^\]]*\])?\{([^{}]+)\}", text)
    cited = {key.strip() for group in _CITE.findall(text) for key in group.split(",")}
    for bracket in re.findall(r"\[([^\]\n]*?@[\w.:-]+[^\]\n]*)\]", text):
        cited.update(re.findall(r"@([\w.:-]+)", bracket))
    local_matches = []
    for fp in files.path("paper").glob("*.bib"):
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
            if fields["doi"] and not _DOI.fullmatch(fields["doi"]):
                findings.append({"code": "malformed_doi", "key": key})
            if key in refs:
                mismatch = [k for k in fields if not fields[k] or not refs[key].get(k)
                            or (fields[k].casefold() != str(refs[key][k]).strip().casefold() if k == "doi"
                                else _norm(fields[k]) != _norm(refs[key][k]))]
                if mismatch:
                    findings.append({"code": "reference_mismatch", "key": key, "fields": mismatch})
                else:
                    local_matches.append(key)
    for key in sorted(cited - set(keys)):
        findings.append({"code": "unresolved_citation", "key": key})
    for key, count in Counter(keys).items():
        if count > 1 and key in cited:
            findings.append({"code": "duplicate_bibliography_key", "key": key})
    for key in sorted(cited - set(local_matches)):
        warnings.append({"code": "unverified_reference", "key": key})
    return findings, warnings, sorted(cited), sorted(local_matches)


def review(files, spec: dict, payload: dict, records: dict) -> dict:
    ext = "md" if spec.get("output_mode") == "docx" else "tex"
    main = payload.get("paper", f"paper/main.{ext}")
    intake = spec["intake"]
    rules = spec.get("official_rules") or {}
    if not isinstance(rules, dict):
        raise ValueError("Expected a rules object")
    sources = _sources(files, main)
    text = "\n".join(sources.values())
    findings, warnings, cited, local_matches = _bibliography(files, text, payload.get("references"))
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
    if rules.get("ai_disclosure") == "required" and not re.search(
            r"Report on Use of AI|AI Use Report|(?:人工智能|AI)(?:工具)?使用(?:声明|说明)", text, re.I):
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
                    traceable.add((path, loc["line"]))
        elif record["kind"] in ("figure", "table"):
            entry = record["payload"]
            if entry["paper_location"] not in text:
                findings.append({"code": "unresolved_location", "id": key, "location": entry["paper_location"]})
            if record["kind"] == "figure" and Path(entry["path"]).stem not in text:
                findings.append({"code": "figure_not_linked", "id": key})
    for path, source in sources.items():
        for section, start, end in _sections(source):
            if section not in ("abstract", "conclusion"):
                continue
            for m in re.finditer(r"\d+(?:\.\d+)?\s*\\?[%％]", source[start:end]):
                line = source.count("\n", 0, start + m.start()) + 1
                if (path, line) not in traceable:
                    warnings.append({"code": "check_unregistered_percentage", "path": path, "line": line})
    return {
        "ok": not findings, "findings": findings, "warnings": warnings,
        "files": files.hashes, "sections": [s for s in titles if s], "citations": cited,
        "matched_local_records": local_matches, "writing_style": intake.get("writing_style", "preset"),
        "citation_style": intake.get("citation_style", "preset"),
        "manual_review": ["检查推导、假设、符号、单位和因果解释。", "核对原文、文献真实性及 AI 使用记录。",
                          "运行编译门禁核对页数、匿名、公式和图表排版。"],
    }
