"""Read-only comparison of citation sites, archived metadata and source passages.

The checks never fetch data, trust a DOI merely because it resolves, or infer
semantic entailment. An archived response is still a user-provided file.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

from .manuscript import _CITE, _doi, _norm

PATH = "paper/reference_records.json"
PRIOR = "paper/prior_art.json"
_BIB = re.compile(r"(?im)^[ \t]*#{1,6}\s*(?:\d+[.、 ]*)?(?:参考文献|references|bibliography)[ \t]*$")
_NUMBER = re.compile(r"(?<![A-Za-z0-9_\\!])[\[［](\d+(?:\s*[,，、–—-]\s*\d+)*)[\]］](?!\()")
_DOI = re.compile(r"10\.\d{4,9}/[^\s{}，。；、：”】]+", re.I)


def guide():
    return {
        "file": PATH,
        "prior_art": {"path": PRIOR, "example": [
            {"question":"q1", "search_date":"2026-01-01", "database":"本地文献索引", "query":"负荷 门限",
             "results":"data/search.json", "closest":[{"key":"1", "shared":"同样从滞后负荷构造状态",
                 "difference":"只在越过门限时更新修正量", "test":"在门限附近关闭更新，比较两侧误差"}]}],
             "scope":"使用真实检索日期及导出。逐篇定位最近先例，记录相同机制、差异及可区分的实验。仅限检索范围。"},
        "example": [{"key": "1", "title": "示例研究", "year": 2024, "author": "作者甲",
                     "metadata_path": "data/sources/metadata.json",
                     "supports": [{"path": "paper/main.md", "line": 3,
                                   "claim": "前人只研究了单一负荷场景 [1]。",
                                   "source": "data/sources/article.pdf", "page": 4,
                                   "quote": "实验仅考虑单一负荷场景。"}]}],
        "instructions": [
            "用真实材料替换示例。每条记录对应一个引用键，数字编号用字符串。有 DOI 时填 doi。",
            "metadata_path 可指向本地 Crossref 单篇响应或检索 JSON。有多条结果时按 DOI 或篇名唯一定位。",
            "将关键假设、公式来源、比较对象及先例逐条登记到 supports。claim 是含引用标记的正文原句，"
            "quote 是原文连续摘录。行号、PDF 文件页都从 1 起，TXT 或 Markdown 原文用 source_line 代替 page。"
            "可用 sha256 锁定来源文件版本。",
            "写作和交付自动核对默认文件。review 可传 references 指定其他文件。"
            "复核原件来源、上下文、样本及假设，特别关注作者没有证明什么。禁止由摘录匹配推断首创或因果。",
        ],
    }


def prose(text, markdown):
    """Exclude bibliography content and math while preserving citation offsets."""
    def mask(match):
        return re.sub(r"[^\n]", " ", match[0])
    if markdown:
        text = _without_md_references(text)
        return re.sub(r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$[^\n$]*?(?<!\\)\$|\\\(.+?\\\)|\\\[.+?\\\]",
                      mask, text, flags=re.S)
    return re.sub(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", mask, text, flags=re.S)


def numbers(text):
    """Resolve numbered Markdown references including short consecutive ranges."""
    for key, _ in _numbered_sites(text):
        yield key


def _numbered_sites(text):
    for item in _NUMBER.finditer(text):
        if re.search(r"(?:区间|范围|定义域|阈值|∈|=|interval)\s*(?:为|是|内)?\s*$",
                     text[max(0, item.start()-30):item.start()], re.I):
            continue
        for group in re.split(r"[,，、]", item[1]):
            span = re.split(r"[-–—]", group.strip())
            if len(span) == 1:
                yield span[0], item.start()
            elif len(span) == 2 and all(len(k.strip()) <= 4 for k in span):
                a, b = map(int, span)
                if a < b <= a + 50:
                    for value in range(a, b+1):
                        yield str(value), item.start()


def _sites(text, markdown):
    for match in _CITE.finditer(text):
        for key in match[1].split(","):
            yield key.strip(), match.start()
    if markdown:
        visible = prose(text, True)
        yield from _numbered_sites(visible)
        for group in re.finditer(r"\[([^\]\n]*?@[\w.:-]+[^\]\n]*)\]", visible):
            for key in re.findall(r"@([\w.:-]+)", group[1]):
                yield key, group.start()


def compare_fields(key, fields, row, findings, warnings, *, archive=False):
    """Incomplete metadata and name variants need a reader. A different DOI is explicit."""
    missing, mismatch = [], []
    for k, value in fields.items():
        norm = _doi if k == "doi" else _norm
        if not value or not row.get(k):
            if k != "doi" or value or row.get(k):
                missing.append(k)
        elif norm(value) != norm(row[k]):
            mismatch.append(k)
    if mismatch:
        # Only the paper's own field-for-field manifest promises identical
        # author/year fields. Retrievals can use initials and online-first dates.
        severe = "doi" in mismatch or (not archive and "year" in mismatch and "author" in mismatch)
        (findings if severe else warnings).append({
            "code": "reference_mismatch", "key": key, "fields": mismatch,
            "message": f"文献 {key} 与本地登记信息不同。请核对版本、作者顺序及印刷年份。"})
    elif missing:
        warnings.append({"code": "reference_fields_missing", "key": key, "fields": missing,
                         "message": f"文献 {key} 部分字段未能双向核对，请检查本地记录。"})
    return not missing and not mismatch


def compare_inline(key, text, row, findings, warnings):
    """Do not guess the field boundaries of formatted bibliographies."""
    compact = _norm(text)
    unknown = [field for field in ("title", "author", "year")
               if not row.get(field) or _norm(row[field]) not in compact]
    values = {_doi(d.rstrip(".,;")) for d in _DOI.findall(text)}
    doi = _doi(row.get("doi") or "")
    if doi and values and doi not in values:
        # Surrounding punctuation and links can be part of a DOI.
        ambiguous = len(values) > 1 or any(v.startswith(doi) or doi.startswith(v) or v.endswith((")", "]"))
                                           for v in values)
        (warnings if ambiguous else findings).append({
            "code": "reference_mismatch", "key": key, "fields": ["doi"],
            "message": f"文献 {key} 的正文文献表与留档 DOI 不同，请核对条目。"})
        return False
    if bool(values) != bool(doi):
        unknown.append("doi")
    if unknown:
        warnings.append({"code": "reference_fields_missing", "key": key, "fields": unknown,
                         "message": f"文献 {key} 的格式化条目未直接匹配，核实译名、缩写与版本。"})
    return not unknown


def _metadata(data, row):
    if isinstance(data, dict):
        data = data.get("message", data)
    if isinstance(data, dict):
        data = data.get("items", [data])
    if not isinstance(data, list) or not data or not all(isinstance(r, dict) for r in data):
        raise ValueError("需要真实检索结果数组或单篇 JSON 记录。")
    records = []
    for r in data:
        titles = r.get("title") or ""
        names = r.get("authors") or r.get("author") or ""
        if isinstance(names, list):
            names = " and ".join(
                (a.get("name") or f"{a.get('given', '')} {a.get('family', '')}".strip())
                if isinstance(a, dict) else str(a) for a in names)
        year = r.get("year")
        for field in ("issued", "published-print", "published", "published-online"):
            if not year and isinstance(r.get(field), dict):
                parts = r[field].get("date-parts")
                if parts and isinstance(parts, list) and isinstance(parts[0], list) and parts[0]:
                    year = parts[0][0]
        records.append(dict(doi=r.get("DOI") or r.get("doi"), title=titles[0] if isinstance(titles, list)
                            else titles, author=names, year=year))
    if len(records) == 1:
        return records[0]
    for k, norm in (("doi", _doi), ("title", _norm)):
        matches = [r for r in records if row.get(k) and r[k] and norm(row[k]) == norm(r[k])]
        if len(matches) == 1:
            return matches[0]
    return None


def _pdf_text(value):
    return re.sub(r"[\s\u00ad\u200b]", "", unicodedata.normalize("NFKC", value))


def _source(files, rec, used, doi, warnings, where):
    source = files.path(rec.get("source"))
    name = source.relative_to(files.ws).as_posix()
    if source in used or name.casefold() == "paper/main.pdf" or source.suffix.lower() not in {".txt", ".md", ".pdf"}:
        raise ValueError("提供独立的 TXT、Markdown 或 PDF 原件，不能以本稿为自身作证。")
    if not source.is_file() or not source.stat().st_size:
        raise ValueError("未找到登记的本地文献或原件为空。")
    if source.stat().st_size > 128_000_000:
        return None, "原文超过 128 MB，需人工核对。"
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if files.hashes.setdefault(name, digest) != digest or ("sha256" in rec and
            str(rec["sha256"]).casefold() != digest):
        raise ValueError("原件摘要与登记版本不符，需重新核对。")
    quote = rec.get("quote")
    if not isinstance(quote, str) or not _pdf_text(quote):
        raise ValueError("需提供连续的原文摘录。")
    pdf = source.suffix.lower() == ".pdf"
    index = rec.get("page" if pdf else "source_line")
    if type(index) is not int or index < 1:
        raise ValueError("PDF 的 page 或文本的 source_line 需为从 1 开始的整数。")
    if pdf:
        try:
            import fitz
            with fitz.open(stream=data, filetype="pdf") as doc:
                if doc.needs_pass:
                    return None, "加密文献需要人工核对。"
                if index > len(doc):
                    return False, "指定的 PDF 文件页不存在，请区分文件页与印刷页码。"
                page = doc[index - 1].get_text()
                first = page if index == 1 else doc[0].get_text()
        except (ImportError, RuntimeError, ValueError, OSError):
            return None, "无法提取 PDF 文本，需打开原件检查。"
        if _pdf_text(quote) not in _pdf_text(page):
            return None, "该页文本层未找到摘录。核对扫描件、断词、页码及原句。"
    else:
        try:
            lines = data.decode("utf-8-sig").splitlines()
        except UnicodeDecodeError:
            return None, "文本编码不明确，需核对原件或提供 UTF-8 副本。"
        first = "\n".join(lines[:20])
        quote = quote.replace("\r\n", "\n")
        start = index - 1
        part = "\n".join(lines[start:start + quote.count("\n") + 1])
        if quote not in part:
            return False, "文本原件指定行找不到登记的连续摘录。"
    # A DOI on the first page could also be a related paper or a correction.
    ids = {_doi(d.rstrip(".,;")) for d in _DOI.findall(first[:4000])}
    if doi and ids and _doi(doi) not in ids:
        warnings.append(dict(code="source_identifier_review", message="原件首页可见的 DOI 与登记值不同，"
                             "请确认是否选错文献、版本或原文附件。", identifiers=sorted(ids)[:3], **where))
    return True, digest


def _site(sources, key, rec):
    if not isinstance(rec, dict):
        raise ValueError("每一处引文需独立登记正文位置与原文。")
    name, claim, line = rec.get("path"), rec.get("claim"), rec.get("line")
    if name not in sources or type(line) is not int or line < 1 or not isinstance(claim, str) or not claim.strip():
        raise ValueError("引用需指向活动稿件，填写 path、line、claim。")
    md = name.endswith(".md")
    segments = sources[name].splitlines(keepends=True)
    position = "".join(segments[line-1:line + claim.count("\n")]).find(claim)
    if position == -1:
        raise ValueError("稿件指定行缺少登记原句，检查引用位置或改写后的陈述。")
    offset = sum(map(len, segments[:line-1])) + position
    matches = [offset + start for k, start in _sites(claim, md) if k == key]
    content = _CITE.sub("", claim)
    if md:
        content = _NUMBER.sub("", re.sub(r"\[[^\]]*?@[\w.:-]+[^\]]*\]", "", content))
    if not matches or not _norm(content):
        raise ValueError("登记原句应同时包含实际论断和相应的文献引用标记。")
    return name, line, claim, matches[0]


def _scope(claim, quote):
    from .academic_review import _measures, _plain
    for metric, unit, (a, b), _ in _measures(_plain(claim)):
        values = [(x, y) for k, u, (x, y), _ in _measures(_plain(quote)) if k == metric and u == unit]
        if values and all(b < x or a > y for x, y in values):
            yield f"文中 {metric} 的数值与原文摘录不符，核对样本、单位和适用条件。"
    caveat = r"不(?:能|足以|构成)|无法|尚未|并非|未能|\b(?:not|cannot|inconclusive)\b"
    if re.search(caveat, quote, re.I) and not re.search(caveat, claim, re.I) and re.search(
            r"证明|保证|因果|必然|一定|显著|proves?|causes?|guarantee|significant", claim, re.I):
        yield "原文带有限定或否定，核对正文是否遗漏前提或反转了结论。"


def check(files, sources, reference_file, refs, cited, findings, warnings):
    """Locate documented passages. A match is not certification of the claim."""
    report = dict(records=reference_file, matched_metadata=[], located=[], unlocated=sorted(cited),
                  scope="只核对本地原件和位置。须独立确认来源真实性、语境和论证范围。")
    if files.path(PRIOR).is_file():
        report["prior_art"] = _prior_art(files, refs, cited, findings)
    if not refs:
        return report
    active = {name: prose(s, False) if not name.endswith(".md") else
              _without_md_references(s) for name, s in sources.items()}
    used = {files.path(name) for name in (*sources, reference_file)}
    located = set()
    for key, row in refs.items():
        location = dict(key=key, path=reference_file)
        if key not in cited:
            warnings.append(dict(code="unused_reference_record", message=f"活动稿件未识别文献 {key}。", **location))
            if not row.get("supports"):
                continue
        if "metadata_path" in row:
            try:
                if files.path(row["metadata_path"]) in used:
                    raise ValueError("请提供独立的检索记录，禁止循环比对。")
                actual = _metadata(files.json(row["metadata_path"]), row)
                if actual is None:
                    warnings.append(dict(code="reference_ambiguous", message="无法唯一定位检索结果。", **location))
                elif compare_fields(key, actual, row, findings, warnings, archive=True):
                    report["matched_metadata"].append(key)
            except (ValueError, TypeError, OSError) as exc:
                findings.append(dict(code="invalid_reference_metadata", message=str(exc), **location))
        supports = row.get("supports", [])
        if not isinstance(supports, list):
            findings.append(dict(code="invalid_citation_support", message="supports 应是逐条引文的数组。", **location))
            continue
        for i, rec in enumerate(supports):
            where = dict(location, support_index=i)
            try:
                name, line, claim, start = _site(active, key, rec)
                where.update(path=name, line=line, source=rec.get("source"), page=rec.get("page"),
                             source_line=rec.get("source_line"))
                if key not in cited:
                    raise ValueError("该论文引文未关联到当前文献表。")
                ok, detail = _source(files, rec, used, row.get("doi"), warnings, where)
                if ok is None:
                    warnings.append(dict(code="citation_needs_original", message=detail, **where))
                    continue
                if not ok:
                    raise ValueError(detail)
                located.add((key, name, start))
                report["located"].append(dict(where, sha256=detail))
                for message in _scope(claim, rec["quote"]):
                    warnings.append(dict(code="citation_scope_review", message=message, **where))
            except (ValueError, OSError, TypeError) as exc:
                findings.append(dict(code="invalid_citation_support", message=str(exc), **where))
    found = {key for key, _, _ in located}
    report["unlocated"] = sorted(cited - found)
    for row in report.get("prior_art", []):
        if row["key"] not in found:
            findings.append(dict(code="prior_art_unlocated", path=PRIOR, key=row["key"],
                                 message="最近先例须能定位到完整正文中的引文和本地原文对应段落。"))
    for name, text in active.items():
        for key, start in _sites(text, name.endswith(".md")):
            if key in cited and key in refs and (key, name, start) not in located:
                warnings.append(dict(code="citation_without_passage", path=name,
                                     line=text.count("\n", 0, start) + 1, key=key,
                                     message=f"此处引用 {key} 尚未定位到原文。核实这项陈述的依据与边界。"))
    return report


def _prior_art(files, refs, cited, findings):
    from datetime import date
    out, seen = [], set()
    try:
        searches = files.json(PRIOR)
        if not isinstance(searches, list) or not searches:
            raise ValueError("需要非空检索记录数组。")
        if any(isinstance(r,dict) and "channel" in r for r in searches):
            from .precedents import _validate
            _validate(files.ws,searches)
        for item in searches:
            if not isinstance(item, dict) or not re.fullmatch(r"q[1-9]\d*", str(item.get("question"))):
                raise ValueError("先例检索须按问题标注 question。")
            when = date.fromisoformat(item["search_date"])
            if when > date.today():
                raise ValueError("检索日期在未来。")
            for field in ("database","query","results"):
                if not isinstance(item.get(field),str) or not item[field].strip():
                    raise ValueError(f"缺少检索信息 {field}。")
            if (files.path(item["results"]) in (files.path(PRIOR), files.path(PATH))
                    or not isinstance(item.get("closest"),list) or not item["closest"]):
                raise ValueError("需要独立检索导出和最近先例清单。")
            exported = files.json(item["results"])
            for neighbor in item["closest"]:
                key = neighbor["key"]
                if key not in refs or key not in cited:
                    raise ValueError(f"最近先例 {key} 尚未对应稿件引用。")
                ref = refs[key]
                meta = _metadata(exported, ref)
                if (not meta or not meta["title"] or _norm(meta["title"]) != _norm(ref["title"])
                        or not compare_fields(key,meta,ref,findings,[])):
                    raise ValueError(f"最近先例 {key} 与检索记录不匹配或资料不足。")
                identity = (item["question"],item["query"],_norm(meta["title"]))
                if identity in seen:
                    raise ValueError("同一先例在同一检索中重复。")
                seen.add(identity)
                rationale = [neighbor.get(field) for field in ("shared","difference","test")]
                if (any(not isinstance(t,str) or t.strip().lower() in ("","无","略","同上","tbd","待定")
                        for t in rationale) or len({t.strip() for t in rationale}) != 3):
                    raise ValueError("需要分别说明共同机制、可检查的改动、能区分两者的实验。")
                out.append(dict(key=key,question=item["question"],query=item["query"],
                                search_date=item["search_date"],database=item["database"],
                                title=meta["title"],difference=rationale[1],test=rationale[2]))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError) as exc:
        findings.append(dict(code="invalid_prior_art", path=PRIOR, message=str(exc)))
    return out


def _without_md_references(text):
    # The claim itself may include an equation, which must remain exact.
    if h := _BIB.search(text):
        end = re.search(r"(?m)^[ \t]*#{1,6}\s+", text[h.end():])
        stop = h.end() + end.start() if end else len(text)
        return text[:h.start()] + re.sub(r"[^\n]", " ", text[h.start():stop]) + text[stop:]
    return text
