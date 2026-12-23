# -*- coding: utf-8 -*-
"""核对活动论文中的 BibTeX、Markdown 和手写 thebibliography 条目。

未找到检索留档、缺少 DOI 等情况只提示复核。网络核对需要已确认的项目
授权或独立使用时显式 --online 1，且始终服从离线模式。仅 DOI 解析器本身
返回明确的 404/410 才阻止当前引用进入交付。

退出码 0 为检查完成，1 为 DOI 未解析，2 为无可查条目，--warn-exit 时 3 为待复核。
"""
from __future__ import annotations
import os
import sys
import re
import json
import argparse
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_TIMEOUT = 8


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _norm_title(s: str) -> str:
    """标题归一化：去 LaTeX 花括号/命令、小写、压空白、去标点，供模糊匹配。"""
    s = re.sub(r"\\[a-zA-Z]+", " ", s)          # 去 \command
    s = re.sub(r"[{}\\$]", "", s)                # 去 { } \ $
    s = s.lower()
    s = re.sub(r"[^a-z0-9一-鿿]+", " ", s)  # 只留字母数字汉字
    return re.sub(r"\s+", " ", s).strip()


def _title_tokens(s: str) -> set:
    n = _norm_title(s)
    # 英文按词、中文按 2-gram
    toks = {t for t in n.split() if len(t) >= 2 and not t.isdigit()}
    han = re.findall(r"[一-鿿]", n)
    toks |= {"".join(han[i:i+2]) for i in range(len(han) - 1)}
    return toks


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


# ---- BibTeX 解析（够用即可，不引外部库）----
def parse_bib(text: str) -> list:
    """解析 @type{key, field=..., ...} 为 [{type,key,raw,title,doi,arxiv,url,has_verify}]。"""
    entries = []
    i = 0
    n = len(text)
    while i < n:
        at = text.find("@", i)
        if at == -1:
            break
        m = re.match(r"@(\w+)\s*\{", text[at:])
        if not m:
            i = at + 1
            continue
        etype = m.group(1).lower()
        if etype in ("comment", "string", "preamble"):
            i = at + 1
            continue
        # 括号配平取整条；若条目括号坏了（缺 }），碰到下一条 @type{ 就截断，绝不吞掉后续正常条目
        brace_start = at + m.end() - 1
        depth = 0
        j = brace_start
        entry_end = -1        # 命中配平的右括号下标
        recovered = False     # 括号未配平但撞到下一条，提前收尾
        while j < n:
            c = text[j]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    entry_end = j
                    break
            elif c == "@" and depth > 0 and (j == 0 or text[j - 1] in "\r\n") \
                    and re.match(r"@\w+\s*\{", text[j:]):
                recovered = True
                break
            j += 1
        if recovered:
            raw = text[at:j]      # 到下一条 @ 之前
            i = j                 # 下一轮从这条新 @ 继续
        elif entry_end != -1:
            raw = text[at:entry_end + 1]
            i = entry_end + 1
        else:
            raw = text[at:n]      # 到文末仍未配平：吃到文末即止
            i = n
        inner = raw[m.end():]  # key, fields...
        key = inner.split(",", 1)[0].strip() if "," in inner else inner.strip().rstrip("}")

        def field(name):
            fm = re.search(rf"\b{name}\s*=\s*[{{\"]", raw, re.IGNORECASE)
            if not fm:
                return ""
            st = fm.end() - 1
            open_ch = raw[st]
            close_ch = "}" if open_ch == "{" else '"'
            if open_ch == "{":
                d = 0
                k = st
                while k < len(raw):
                    if raw[k] == "{":
                        d += 1
                    elif raw[k] == "}":
                        d -= 1
                        if d == 0:
                            return raw[st + 1:k].strip()
                    k += 1
                return ""
            else:
                # 引号界定：跳过转义 \" 与花括号内被保护的引号（BibTeX 里 {...} 内的 " 不算收尾）
                k = st + 1
                d = 0
                while k < len(raw):
                    ch = raw[k]
                    if ch == "\\":
                        k += 2
                        continue
                    if ch == "{":
                        d += 1
                    elif ch == "}":
                        d = max(0, d - 1)
                    elif ch == '"' and d == 0:
                        return raw[st + 1:k].strip()
                    k += 1
                return ""

        title = field("title")
        doi = field("doi")
        url = field("url")
        eprint = field("eprint")
        archive = field("archiveprefix") or field("archivePrefix")
        note = field("note")
        journal = (field("journal") + " " + field("booktitle")).lower()
        arxiv = ""
        if eprint and ("arxiv" in archive.lower() or re.match(r"\d{4}\.\d{4,5}", eprint)):
            arxiv = eprint
        elif "arxiv" in (doi + url + journal).lower():
            am = re.search(r"(\d{4}\.\d{4,5})", doi + " " + url + " " + eprint)
            arxiv = am.group(1) if am else ""
        has_verify = "[verify]" in note.lower() or "待补充出处" in note or "待核实" in note
        entries.append({
            "type": etype, "key": key, "title": title, "doi": doi.strip(),
            "arxiv": arxiv, "url": url.strip(), "has_verify": has_verify,
        })
    return entries


def load_retrieval_log(paths: list) -> list:
    """读检索留档（scholar_fetch 输出），收集所有真实检索到的标题 token 集合。
    支持 .jsonl（每行一个 JSON 对象）与 .json（数组）；容错解析，取每条的 title 字段。"""
    titles = []
    for p in paths:
        fp = Path(p)
        if not fp.is_file():
            continue
        txt = _read(fp)
        # 逐行 JSON
        for line in txt.splitlines():
            line = line.strip().rstrip(",")
            if not line or line in ("[", "]"):
                continue
            try:
                obj = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                continue
            objs = obj if isinstance(obj, list) else [obj]
            for o in objs:
                if isinstance(o, dict) and o.get("title"):
                    titles.append(str(o["title"]))
        # 整体数组兜底
        try:
            data = json.loads(txt)
            if isinstance(data, list):
                for o in data:
                    if isinstance(o, dict) and o.get("title"):
                        titles.append(str(o["title"]))
        except (json.JSONDecodeError, ValueError):
            pass
        # ⛔ 正则兜底（最鲁棒）：不管留档是 jsonl / 多次 append 的拼接数组 / bibtex title= 字段，
        #    直接扫所有 "title": "..." 与 title = {...}，保证多次调用追加的留档也能被读出标题。
        for m in re.finditer(r'"title"\s*:\s*"((?:[^"\\]|\\.)*)"', txt):
            titles.append(m.group(1).replace('\\"', '"'))
        for m in re.finditer(r'\btitle\s*=\s*[{"]([^}"]{4,})[}"]', txt, re.IGNORECASE):
            titles.append(m.group(1))
    # 去重后转 token 集
    seen = set()
    out = []
    for t in titles:
        k = _norm_title(t)
        if k and k not in seen:
            seen.add(k)
            out.append(_title_tokens(t))
    return out


def _doi(raw):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", raw.strip(), flags=re.I)


def _online_allowed(mode, choices):
    if mode == "0" or os.environ.get("MATHAGENT_OFFLINE", "0").strip().lower() not in {"0", "no", "false", "off"}:
        return False
    if choices is None:
        return mode == "1"
    return choices.get("literature_mode") in {"free_public", "aminer_if_configured"}


def _active_entries(args):
    """Use the same active manuscript and bibliography graph as evidence review."""
    src = Path(__file__).resolve().parent.parent.parent / "src"
    if (src / "mathagent_kit").is_dir():
        sys.path.insert(0, str(src))
    try:
        from mathagent_kit import config, evidence, manuscript
    except ImportError:
        # Standalone copies can still verify an explicit BibTeX file offline.
        return parse_bib(_read(Path(args.bib or "paper/references.bib"))), {}
    choices = config.project_choices()
    if args.bib:
        return parse_bib(_read(Path(args.bib))), choices
    md = args.source_format == "markdown" or (
        args.source_format == "auto" and Path("paper/main.md").is_file()
        and not Path("paper/main.tex").is_file())
    main = "paper/main.md" if md else "paper/main.tex"
    if not Path(main).is_file():
        return parse_bib(_read(Path("paper/references.bib"))), choices
    files = evidence._Files(Path.cwd())
    text = "\n".join(manuscript._sources(files, main).values())
    entries = []
    for key, raw in manuscript.inline_references(text, markdown=md):
        doi = re.search(r"\b10\.\d{4,9}/[^\s，。；、<>\]}]+", raw)
        value = doi[0].rstrip(".,;") if doi else ""
        while value.endswith(")") and value.count(")") > value.count("("):
            value = value[:-1]
        arxiv = re.search(r"arxiv(?:\.org/abs/|:\s*)(\d{4}\.\d{4,5})", raw, re.I)
        url = re.search(r"https?://\S+", raw)
        entries.append({
            "type": "inline", "key": key, "title": " ".join(raw.split()),
            "doi": value, "arxiv": arxiv[1] if arxiv else "",
            "url": url[0] if url else "", "has_verify": "[verify]" in raw.lower() or "待核实" in raw,
        })
    if entries:
        print(f"[bib_authenticity] {main} 行内条目 {len(entries)} 条")
    if not md or not entries or "[@" in text:
        for bib in manuscript._bib_sources(files, text, main):
            if not bib.is_file():
                raise ValueError(f"缺少声明的文献库 {bib.name}")
            entries.extend(parse_bib(_read(bib)))
    return entries, choices


def _doi_status(doi: str):
    """返回 ('ok'|'notfound'|'unknown')。只有明确 404/410 才算 notfound（确证不存在）。"""
    try:
        import urllib.request
        import urllib.error
        req = urllib.request.Request(
            f"https://doi.org/{doi}", method="HEAD",
            headers={"User-Agent": "bib-auth-check/1.0"})
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
            return "ok" if r.status < 400 else "unknown"
    except Exception as e:
        code = getattr(e, "code", None)
        from urllib.parse import urlparse
        # A publisher page can disappear while the DOI remains registered.
        # Only a direct DOI-resolver not-found response is hard evidence.
        failed_url = getattr(e, "url", "") or ""
        if code in (404, 410) and urlparse(failed_url).hostname in {"doi.org", "dx.doi.org"}:
            return "notfound"
        return "unknown"      # 超时/403/网络错 → 不确证，不硬拦


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bib", default="")
    ap.add_argument("--source-format", default="auto", choices=("auto", "markdown", "latex"))
    ap.add_argument("--warn-exit", action="store_true")
    ap.add_argument("--log", default="")
    ap.add_argument("--online", default="auto", choices=["auto", "0", "1"])
    ap.add_argument("--sample", type=int, default=12, help="DOI 抽查上限")
    args = ap.parse_args()

    try:
        entries, choices = _active_entries(args)
    except (ValueError, OSError, KeyError) as exc:
        print(f"[WARN] 无法核对活动文献源，请检查论文引用和章节。{exc}")
        return 3 if args.warn_exit else 2
    if not entries:
        print("[bib_authenticity] 未找到可解析的参考文献条目。")
        return 2

    print(f"[bib_authenticity] 共 {len(entries)} 条文献")

    # 检索留档路径（显式 --log 优先，否则扫常见位置）
    log_paths = [args.log] if args.log else [
        "_tmp/refs_raw.jsonl", "_tmp/refs_raw.json", "_tmp/scholar_raw.jsonl",
        "figures/refs_raw.jsonl", "refs_raw.jsonl",
    ]
    log_titles = load_retrieval_log(log_paths)
    has_log = len(log_titles) > 0

    hard, warn = [], []
    for e in entries:
        e["doi"] = _doi(e["doi"])
        if e["has_verify"] or (not e["title"] and not e["doi"]):
            warn.append(f"[{e['key']}] 文献条目仍需补齐或核实。")
        if e["doi"] and not re.fullmatch(r"10\.\d{4,9}/\S+", e["doi"]):
            warn.append(f"[{e['key']}] DOI 格式异常，请核对原文。")
            e["doi"] = ""

    # ---- A) 检索留档交叉核对（最有力，仅当留档存在）----
    if has_log:
        print(f"  ✓ 找到检索留档：{len(log_titles)} 条本地检索记录，启用交叉核对")
        for e in entries:
            if e["has_verify"] or e["doi"] or e["arxiv"]:
                continue  # 已标 [VERIFY] 或有可解析标识 → 不算编造
            if not e["title"]:
                continue
            et = _title_tokens(e["title"])
            if len(et) < 2:
                continue  # 标题信息太少（1 个词/纯数字），交叉核对不可靠 → 不做硬判（宁漏报不误报）
            # 匹配用 max(Jaccard, 覆盖率)：Jaccard 是对称 IoU，当 .bib 标题带副标题/更详细时会被稀释；
            # 覆盖率 = 交集/较短标题词数，能救"副标题差异 / 缩写扩展 / 中文虚词多寡"这类合法差异，避免误杀真文献。
            best = 0.0
            for lt in log_titles:
                inter = len(et & lt)
                if not inter:
                    continue
                s = max(inter / len(et | lt), inter / min(len(et), len(lt)))
                if s > best:
                    best = s
                    if best >= 0.6:
                        break
            if best < 0.6:
                warn.append(f"[{e['key']}] 当前检索留档未覆盖且无 DOI/arXiv，需补来源核实，不能据此判定编造：{e['title'][:60]}")
    else:
        print("  ℹ 未找到检索留档（_tmp/refs_raw.jsonl 等）→ 跳过交叉核对（不误伤未留档工作流）")

    # ---- B) 只在授权范围内核对可用标识，无需访问无关的测试 DOI。----
    do_online = _online_allowed(args.online, choices)
    doi_entries = [e for e in entries if e["doi"]][:max(0, args.sample)] if do_online else []
    if doi_entries:
        print(f"  联网核验 {len(doi_entries)} 个 DOI")
        for e in doi_entries:
            st = _doi_status(e["doi"])
            if st == "notfound":
                hard.append(f"[{e['key']}] DOI 解析器返回 404/410，请核对标识与来源 {e['doi']}")
            elif st == "unknown":
                warn.append(f"[{e['key']}] DOI 未能核实（超时或网络问题） {e['doi']}")
    else:
        print("  未进行 DOI 在线核验。")

    # ---- C) 结构核验（离线，始终跑，只 WARN）----
    naked = [e for e in entries
             if not e["doi"] and not e["arxiv"] and not e["url"] and not e["has_verify"]]
    if naked:
        warn.append(f"{len(naked)} 条文献缺少 DOI、arXiv 或 URL { [e['key'] for e in naked][:8] }。"
                    "书籍等来源可能没有 DOI，请核对作者、书名和版本。")

    # ---- 汇总 ----
    print("=" * 56)
    for w in warn:
        print(f"  [WARN] {w}")
    if hard:
        for h in hard:
            print(f"  [ERROR] {h}")
        return 1
    print("检查结束。离线结构和检索记录比对不能证明文献真实或引文准确。")
    return 3 if warn and args.warn_exit else 0


if __name__ == "__main__":
    sys.exit(main())
