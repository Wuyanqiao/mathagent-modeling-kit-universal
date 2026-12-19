#!/usr/bin/env python3
"""学术文献搜索与 BibTeX 获取工具 — AMiner + Semantic Scholar + CrossRef + DBLP 四级 fallback。

用法：
    python scholar_fetch.py search "attention mechanism" --max 5
    python scholar_fetch.py search "Vaswani attention is all you need" --max 3
    python scholar_fetch.py bibtex "attention is all you need" --max 5
    python scholar_fetch.py bibtex-doi "10.1145/3292500.3330919"
    python scholar_fetch.py bibtex-id "S2:204e3073870fae3d05bcbc2f6a8e263d9b72e776"
    python scholar_fetch.py import user_data      # 作者从知网、万方、维普导出的题录（不联网）
    python scholar_fetch.py renumber COURSE_PAPER.md   # 顺序编码制的 Markdown 稿按正文首次出现重排 [n] 和参考文献表

四个 API：
- AMiner（论文问答搜索）：中文学术场景最佳，支持自然语言查询 + 联合关键词，返回真实论文 ID
- Semantic Scholar：学术搜索，返回标题/作者/年份/DOI/摘要/引用数
- CrossRef：通过 DOI 获取权威 BibTeX
- DBLP：CS 领域最权威的 BibTeX 来源

搜索策略：
1. 配置个人 AMINER_API_KEY 后可用 AMiner 搜索
2. 未配置 AMiner 或无结果时使用公开检索源（覆盖范围可能不同）
3. 对每个结果，优先从 DBLP 获取 BibTeX（最干净）
4. DBLP 失败则用 CrossRef DOI 获取 BibTeX
5. 都失败则从元数据自动生成 BibTeX

中文检索词（search、bibtex 两个命令一样）：先查中文来源——AMiner（有个人密钥时）→ OpenAlex 只要中文 → CrossRef，
中文题名排在前面，凑不满再拿 Semantic Scholar 补；每条结果带 lang（zh / en）。中文条目的 BibTeX 引用标识
统一换成不会撞的英文标识（如 zhou_2026_3f9a1c、cn_2024_d4e5f6）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import ssl as _ssl
from trusted_gateway_config import verified_tls_context
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

_USER_AGENT = "MHAgent-ScholarFetch/1.0 (academic research tool)"
_TIMEOUT = 15  # 单次请求超时秒数
_RATE_DELAY = 0.3  # 请求间隔（秒），避免被限流

# 使用系统信任根，不接受启动环境指定的 CA 或密钥日志路径。
_SSL_CTX = verified_tls_context()


# ============================================================
# 通用 HTTP 工具
# ============================================================

_MAX_RETRIES = 3  # API 调用失败时最多重试次数
_RETRY_DELAY = 1.0  # 重试间隔（秒）


def _has_credentials(req: urllib.request.Request) -> bool:
    return any(name.lower() in {"authorization", "proxy-authorization", "x-api-key"}
               for name, _value in req.header_items())


def _validate_request_url(url: str, *, authenticated: bool = False) -> None:
    """认证凭据只允许发送到 AMiner 官方 HTTPS 入口。"""
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.fragment):
        raise ValueError("HTTPS URL without credentials or fragment required")
    port = parsed.port  # 非法端口也会在联网前拒绝。
    if authenticated and (parsed.hostname != "datacenter.aminer.cn" or port not in (None, 443)):
        raise ValueError("Untrusted authenticated destination")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Authorization 在 urllib 的默认重定向中可能被转发；认证请求一律拒绝跳转。
        if _has_credentials(req):
            raise urllib.error.HTTPError(req.full_url, code, "Redirect blocked", headers, fp)
        # DOI 的无凭据 HTTPS 重定向仍可用，禁止降级到明文 HTTP。
        _validate_request_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _http_request(url: str, *, body: Optional[dict] = None, headers: Optional[dict] = None,
                  timeout: int = _TIMEOUT) -> Optional[str]:
    """统一安全传输；失败日志仅含错误类型，不包含 URL、查询、凭据或响应正文。"""
    method = "GET" if body is None else "POST"
    hdrs = {"User-Agent": _USER_AGENT}
    if body is not None:
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    try:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        _validate_request_url(url, authenticated=_has_credentials(req))
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=_SSL_CTX), _SafeRedirectHandler())
        with opener.open(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        # 记下哪个检索源、什么状态码（不记 URL、查询词、凭据、响应正文）：OpenAlex 改成按网络共用免费额度后，
        # 额度用完一律 429，以前只报 "HTTPError"，模型把"检索源挂了"当成"没有这方面的文献"（小白实测 10-12）
        label = _source_label(url)
        _FAILURES.append((label, exc.code))
        _log(f"HTTP {method} failed (HTTPError {exc.code} · {label}); TLS verification remains enabled")
        return None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        _FAILURES.append((_source_label(url),0))
        _log(f"HTTP {method} failed ({type(exc).__name__}); TLS verification remains enabled")
        return None


# 检索源的称呼（日志里只写这个，不写主机名和 URL）
_SOURCE_LABELS = {"api.openalex.org": "OpenAlex", "api.semanticscholar.org": "Semantic Scholar",
                  "api.crossref.org": "CrossRef", "dblp.org": "DBLP", "datacenter.aminer.cn": "AMiner"}
_FAILURES: list[tuple[str, int]] = []
_STATUS_MEANING = {429: "限流或今天的免费额度用完", 403: "拒绝访问", 401: "需要凭据"}


def _source_label(url: str) -> str:
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        host = ""
    return _SOURCE_LABELS.get(host, "检索源")


def _report_failures(found: int) -> None:
    """命令结束时说清哪些检索源没正常返回：没查到不等于没有文献。"""
    if not _FAILURES:
        return
    seen: dict[str, int] = {}
    for label, code in _FAILURES:
        seen.setdefault(label, code)
    parts = [f"{label} {code}（{_STATUS_MEANING.get(code, '服务端出错' if code >= 500 else '请求被拒')}）"
             for label, code in seen.items()]
    tail = ("这次没查到不等于没有相关文献：隔一段时间再试、换个检索词（中文、英文各试一次），或请作者从知网、万方导出题录"
            if not found else "结果可能不全")
    _log("有检索源没有正常返回：" + "、".join(parts) + "。" + tail)


def _http_get(url: str, headers: Optional[dict] = None, timeout: int = _TIMEOUT) -> Optional[str]:
    """发送 GET 请求，返回响应文本；TLS 错误不会触发不安全重试。"""
    return _http_request(url, headers=headers, timeout=timeout)


def _http_post(url: str, body: dict, headers: Optional[dict] = None, timeout: int = _TIMEOUT) -> Optional[str]:
    """发送 POST JSON 请求，返回响应文本；TLS 错误不会触发不安全重试。"""
    return _http_request(url, body=body, headers=headers, timeout=timeout)


def _log(msg: str):
    """输出日志到 stderr（不干扰 stdout 的 JSON 输出）。"""
    print(f"[scholar_fetch] {msg}", file=sys.stderr)


_CJK = re.compile(r"[一-鿿]")


def _has_cjk(text) -> bool:
    return bool(_CJK.search(text or ""))


def _merge_papers(papers: list[dict], more: list[dict]) -> None:
    """把 more 里还没有的论文接到 papers 后面（按 DOI 或标题前 30 字去重）。"""
    dois = {(p.get("doi") or "").lower() for p in papers if p.get("doi")}
    titles = {(p.get("title") or "").lower()[:30] for p in papers if p.get("title")}
    for paper in more:
        doi = (paper.get("doi") or "").lower()
        title = (paper.get("title") or "").lower()[:30]
        if (doi and doi in dois) or (title and title in titles):
            continue
        papers.append(paper)
        if doi:
            dois.add(doi)
        if title:
            titles.add(title)


# ============================================================
# AMiner 论文问答搜索 API（最高优先级）
# ============================================================

# AMiner 仅接受显式配置的个人凭据；未配置时使用其他公开检索源。
_AMINER_API_KEY = os.environ.get("AMINER_API_KEY", "").strip()
_AMINER_BASE_URL = os.environ.get("AMINER_BASE_URL", "https://datacenter.aminer.cn")


def aminer_search(query: str, max_results: int = 10, sci_only: bool = False,
                  year_range: Optional[list] = None) -> list[dict]:
    """AMiner 搜索入口：使用免费的论文搜索 API（$0/次）。
    
    API: GET /api/paper/search?page=1&size=N&title=QUERY
    返回 first_author、title、venue_name、year、doi、n_citation_bucket。
    
    搜索后用论文信息 API（$0/次）补全前 5 篇的完整作者列表。
    内置 3 次重试机制，网络波动时自动重试。
    """
    if not _AMINER_API_KEY:
        return []
    
    # 带重试的免费搜索（最多 3 次）
    results = []
    for _retry in range(_MAX_RETRIES):
        results = _aminer_free_search(query, max_results)
        if results:
            break
        if _retry < _MAX_RETRIES - 1:
            _log(f"AMiner free search returned 0, retrying ({_retry + 2}/{_MAX_RETRIES})...")
            time.sleep(_RETRY_DELAY)
    
    # A search-only project never implies permission to invoke a paid QA endpoint.
    # 用论文信息 API 补全完整作者列表（$0/次，只补前 5 篇）
    _enrich_count = min(len(results), 5)
    if _enrich_count > 0:
        _log(f"Enriching top {_enrich_count} results via paper detail API...")
        for paper in results[:_enrich_count]:
            aminer_id = paper.get("aminer_id", "")
            if not aminer_id:
                continue
            if len(paper["authors"]) <= 1:
                try:
                    detail = _aminer_paper_detail(aminer_id)
                    if detail:
                        if detail.get("authors"):
                            paper["authors"] = detail["authors"]
                        if not paper["year"] and detail.get("year"):
                            paper["year"] = detail["year"]
                        if not paper["abstract"] and detail.get("abstract"):
                            paper["abstract"] = detail["abstract"]
                        if not paper["doi"] and detail.get("doi"):
                            paper["doi"] = detail["doi"]
                    time.sleep(_RATE_DELAY)
                except Exception:
                    pass
    
    _log(f"AMiner returned {len(results)} results")
    return results


def _aminer_free_search(query: str, max_results: int = 10) -> list[dict]:
    """AMiner 免费论文搜索（$0/次）。用 title 参数搜索，中英文都支持。

    ⛔ 中文 query 选词策略 (修复历史 bug):
    - 之前用 max(words, key=len) 按字节长度选, 让 5 字节英文 "TOPSIS" 输给 12 字节
      "综合评价"; 但用户搜 "TOPSIS 综合评价" 时英文术语反而是核心主题
    - AMiner title 参数实测: 多个空格分隔的实词搜不到, 单实词搜得到
    - 改为: 先用单一最长实词搜, 命中即返回; 命中空时降级试 query[:20]
    """
    if not _AMINER_API_KEY:
        return []
    # 对中文 query 提取核心关键词（去掉"基于""的""与"等虚词）
    _has_chinese = bool(re.search(r'[\u4e00-\u9fff]', query))
    if _has_chinese:
        # 按虚词切分, 提取实词
        parts = re.split(r'[,，\s]+|(?:基于|通过|利用|采用|进行|的|与|和|及|对|在|应用)', query)
        words = [w.strip() for w in parts if w.strip() and len(w.strip()) >= 2]
        # 优先用最长实词 (单词搜索 AMiner 命中率更高)
        if words:
            search_title = max(words, key=len)
        else:
            search_title = query[:20]
    else:
        search_title = query

    def _do_search(title_param: str) -> Optional[list]:
        params = {
            "page": 1,
            "size": min(max_results, 20),
            "title": title_param,
        }
        qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        url = f"{_AMINER_BASE_URL}/gateway/open_platform/api/paper/search?{qs}"
        headers = {"Authorization": _AMINER_API_KEY}

        text = _http_get(url, headers=headers, timeout=15)
        if not text:
            return None
        try:
            resp = json.loads(text)
        except json.JSONDecodeError:
            return None
        if resp.get("code") != 200:
            _log("AMiner free search returned an API error")
            return None
        papers = resp.get("data") or []
        return papers if isinstance(papers, list) else []

    papers = _do_search(search_title)
    # 命中空 + 中文 + 还有其他实词 → 试每个实词一次, 选第一个有结果的
    if (not papers) and _has_chinese and words and len(words) > 1:
        for fallback_word in sorted(set(words) - {search_title}, key=len, reverse=True):
            _log("AMiner free search retry with an alternate keyword")
            papers = _do_search(fallback_word)
            if papers:
                break

    if papers is None or not papers:
        return []

    results = []
    for p in papers:
        title = (p.get("title_zh") or p.get("title") or "").strip()
        if not title:
            continue
        
        first_author = (p.get("first_author") or "").strip()
        authors = [first_author] if first_author else []
        venue = (p.get("venue_name") or "").strip()
        doi = (p.get("doi") or "").strip()
        year = p.get("year")
        citation_count = 0
        bucket = p.get("n_citation_bucket") or ""
        if bucket:
            parts = bucket.replace("+", "").split("-")
            try:
                citation_count = int(parts[0])
            except (ValueError, IndexError):
                pass
        
        results.append({
            "source": "aminer",
            "aminer_id": p.get("id", ""),
            "title": title,
            "authors": authors,
            "year": year,
            "doi": doi,
            "arxiv_id": "",
            "dblp_id": "",
            "venue": venue,
            "citation_count": citation_count,
            "abstract": (p.get("abstract") or "")[:500],
        })
    
    return results


def _aminer_search_pro(query: str, max_results: int = 10) -> list[dict]:
    """AMiner 论文搜索 Pro（$0.002/次）。备用，当免费 API 不够用时。"""
    if not _AMINER_API_KEY:
        return []
    params = {"size": min(max_results, 20), "page": 0, "keyword": query}
    qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    url = f"{_AMINER_BASE_URL}/gateway/open_platform/api/paper/search/pro?{qs}"
    headers = {"Authorization": _AMINER_API_KEY}
    
    text = _http_get(url, headers=headers, timeout=15)
    if not text:
        return []
    
    try:
        resp = json.loads(text)
    except json.JSONDecodeError:
        return []
    
    if resp.get("code") != 200:
        return []
    
    papers = resp.get("data") or []
    if not isinstance(papers, list):
        return []
    
    results = []
    for p in papers:
        title = (p.get("title_zh") or p.get("title") or "").strip()
        if not title:
            continue
        
        first_author = (p.get("first_author") or "").strip()
        authors = [first_author] if first_author else []
        venue = (p.get("venue_name") or "").strip()
        doi = (p.get("doi") or "").strip()
        year = p.get("year")
        citation_count = 0
        bucket = p.get("n_citation_bucket") or ""
        if bucket:
            parts = bucket.replace("+", "").split("-")
            try:
                citation_count = int(parts[0])
            except (ValueError, IndexError):
                pass
        
        results.append({
            "source": "aminer",
            "aminer_id": p.get("id", ""),
            "title": title,
            "authors": authors,
            "year": year,
            "doi": doi,
            "arxiv_id": "",
            "dblp_id": "",
            "venue": venue,
            "citation_count": citation_count,
            "abstract": (p.get("abstract") or "")[:500],
        })
    
    return results


def _aminer_qa_search(query: str, max_results: int = 10) -> list[dict]:
    """AMiner 论文问答搜索（fallback，$0.008/次）。当 search/pro 失败时使用。"""
    if not _AMINER_API_KEY:
        return []
    url = f"{_AMINER_BASE_URL}/gateway/open_platform/api/paper/qa/search"
    
    keywords = [w.strip() for w in re.split(r'[,，\s]+', query) if w.strip()]
    topic_high = json.dumps([keywords[:5]], ensure_ascii=False)
    
    body = {
        "query": query,
        "use_topic": True,
        "topic_high": topic_high,
        "size": min(max_results, 20),
        "offset": 0,
        "n_citation_flag": True,
    }
    headers = {"Authorization": _AMINER_API_KEY}
    
    text = _http_post(url, body, headers=headers, timeout=20)
    if not text:
        return []
    
    try:
        resp = json.loads(text)
    except json.JSONDecodeError:
        return []
    
    if not resp.get("success") or resp.get("code") != 200:
        return []
    
    papers = resp.get("data", [])
    results = []
    for p in papers:
        title = (p.get("title_zh") or p.get("title") or "").strip()
        doi = (p.get("doi") or "").strip()
        if not title and not doi:
            continue
        results.append({
            "source": "aminer",
            "aminer_id": p.get("id", ""),
            "title": title,
            "authors": [],
            "year": p.get("year"),
            "doi": doi,
            "arxiv_id": "",
            "dblp_id": "",
            "venue": (p.get("venue") or "").strip(),
            "citation_count": 0,
            "abstract": "",
        })
    return results


def _aminer_paper_detail(paper_id: str) -> Optional[dict]:
    """通过 AMiner 论文信息 API 获取完整信息（authors/year/abstract/venue）。
    
    POST /api/paper/info  body: {"ids": ["xxx"]}
    费用：$0/次（免费！）
    """
    if not _AMINER_API_KEY:
        return None
    
    url = f"{_AMINER_BASE_URL}/gateway/open_platform/api/paper/info"
    headers = {"Authorization": _AMINER_API_KEY}
    body = {"ids": [paper_id]}
    
    text = _http_post(url, body, headers=headers, timeout=15)
    if not text:
        return None
    
    try:
        resp = json.loads(text)
    except json.JSONDecodeError:
        return None
    
    if resp.get("code") != 200 or not resp.get("data"):
        return None
    
    papers = resp.get("data", [])
    if not papers:
        return None
    
    p = papers[0] if isinstance(papers, list) else papers
    
    # 提取作者（优先中文名）
    authors = []
    for a in (p.get("authors") or []):
        name = a.get("name_zh") or a.get("name") or ""
        if name:
            authors.append(name)
    
    # 提取年份
    year = p.get("year")
    
    # 提取期刊/会议
    venue_raw = p.get("venue") or p.get("venue_name") or ""
    if isinstance(venue_raw, dict):
        venue = (venue_raw.get("name") or venue_raw.get("name_zh") or venue_raw.get("raw") or "").strip()
    else:
        venue = str(venue_raw).strip()
    
    # 提取摘要（优先中文）
    abstract = (p.get("abstract_zh_slice") or p.get("abstract_slice") or p.get("abstract_zh") or p.get("abstract") or "")[:500]
    
    # DOI
    doi = (p.get("doi") or "").strip()
    
    return {
        "authors": authors,
        "year": year,
        "venue": venue,
        "abstract": abstract,
        "doi": doi,
    }


# ============================================================
# Semantic Scholar API
# ============================================================

def semantic_scholar_search(query: str, max_results: int = 5) -> list[dict]:
    """搜索 Semantic Scholar，返回论文列表。
    
    API 文档: https://api.semanticscholar.org/api-docs/graph
    免费限额: 100 次/5分钟（无 key），1000 次/5分钟（有 key）
    """
    fields = "title,authors,year,externalIds,abstract,citationCount,venue,publicationTypes,journal"
    params = urllib.parse.urlencode({
        "query": query,
        "limit": min(max_results, 20),
        "fields": fields,
    })
    url = f"https://api.semanticscholar.org/graph/v1/paper/search?{params}"
    
    text = _http_get(url)
    if not text:
        return []
    
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        _log("S2 JSON parse error")
        return []
    
    papers = data.get("data", [])
    results = []
    for p in papers:
        ext_ids = p.get("externalIds") or {}
        authors_raw = p.get("authors") or []
        authors = [a.get("name", "") for a in authors_raw if a.get("name")]
        
        result = {
            "source": "semantic_scholar",
            "s2_id": p.get("paperId", ""),
            "title": (p.get("title") or "").strip(),
            "authors": authors,
            "year": p.get("year"),
            "doi": ext_ids.get("DOI", ""),
            "arxiv_id": ext_ids.get("ArXiv", ""),
            "dblp_id": ext_ids.get("DBLP", ""),
            "venue": (p.get("venue") or "").strip(),
            "citation_count": p.get("citationCount", 0),
            "abstract": (p.get("abstract") or "")[:500],
        }
        # 从 journal 字段补充 venue
        if not result["venue"] and p.get("journal"):
            result["venue"] = (p["journal"].get("name") or "").strip()
        results.append(result)
    
    return results


def semantic_scholar_by_id(paper_id: str) -> Optional[dict]:
    """通过 Semantic Scholar Paper ID / DOI / ArXiv ID 获取单篇论文详情。
    
    支持的 ID 格式:
    - S2 Paper ID: "204e3073870fae3d05bcbc2f6a8e263d9b72e776"
    - DOI: "DOI:10.1145/xxx" 或 "10.1145/xxx"
    - ArXiv: "ArXiv:2301.07041" 或 "ARXIV:2301.07041"
    - DBLP: "DBLP:conf/nips/VaswaniSPUJGKP17"
    """
    fields = "title,authors,year,externalIds,abstract,citationCount,venue,journal,publicationTypes"
    # 自动加前缀
    if re.match(r"^10\.\d{4,}/", paper_id):
        paper_id = f"DOI:{paper_id}"
    elif re.match(r"^\d{4}\.\d{4,5}", paper_id):
        paper_id = f"ARXIV:{paper_id}"
    
    url = f"https://api.semanticscholar.org/graph/v1/paper/{urllib.parse.quote(paper_id, safe='')}?fields={fields}"
    text = _http_get(url)
    if not text:
        return None
    
    try:
        p = json.loads(text)
    except json.JSONDecodeError:
        return None
    
    if "error" in p or not p.get("paperId"):
        return None
    
    ext_ids = p.get("externalIds") or {}
    authors_raw = p.get("authors") or []
    authors = [a.get("name", "") for a in authors_raw if a.get("name")]
    
    result = {
        "source": "semantic_scholar",
        "s2_id": p.get("paperId", ""),
        "title": (p.get("title") or "").strip(),
        "authors": authors,
        "year": p.get("year"),
        "doi": ext_ids.get("DOI", ""),
        "arxiv_id": ext_ids.get("ArXiv", ""),
        "dblp_id": ext_ids.get("DBLP", ""),
        "venue": (p.get("venue") or "").strip(),
        "citation_count": p.get("citationCount", 0),
        "abstract": (p.get("abstract") or "")[:500],
    }
    if not result["venue"] and p.get("journal"):
        result["venue"] = (p["journal"].get("name") or "").strip()
    return result



# ============================================================
# CrossRef API（通过 DOI 获取 BibTeX）
# ============================================================

def crossref_bibtex_by_doi(doi: str) -> Optional[str]:
    """通过 DOI 从 CrossRef 获取 BibTeX。这是最权威的 BibTeX 来源之一。
    
    使用 content negotiation: Accept: application/x-bibtex
    """
    if not doi:
        return None
    
    url = f"https://doi.org/{urllib.parse.quote(doi, safe='/:')}"
    text = _http_get(url, headers={"Accept": "application/x-bibtex"})
    if text and text.strip().startswith("@"):
        return text.strip()
    return None


def crossref_search(query: str, max_results: int = 5) -> list[dict]:
    """搜索 CrossRef，返回论文列表。
    
    API 文档: https://api.crossref.org/swagger-ui/index.html
    """
    params = urllib.parse.urlencode({
        "query": query,
        "rows": min(max_results, 20),
        "select": "DOI,title,original-title,author,published-print,published-online,container-title,type",
    })
    url = f"https://api.crossref.org/works?{params}"
    
    text = _http_get(url)
    if not text:
        return []
    
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    
    items = data.get("message", {}).get("items", [])
    results = []
    for item in items:
        title_list = item.get("title", [])
        title = title_list[0] if title_list else ""
        # 有的中文刊把英文题名登在 title、中文题名登在 original-title：有中文题名就用中文的
        original = next((t for t in item.get("original-title") or [] if _has_cjk(t)), "")
        if original and not _has_cjk(title):
            title = original

        authors_raw = item.get("author", [])
        authors = []
        for a in authors_raw:
            given = a.get("given", "")
            family = a.get("family", "")
            if family:
                authors.append(f"{given} {family}".strip())
        
        # 提取年份
        year = None
        for date_field in ["published-print", "published-online"]:
            date_parts = item.get(date_field, {}).get("date-parts", [[]])
            if date_parts and date_parts[0] and date_parts[0][0]:
                year = date_parts[0][0]
                break
        
        venue_list = item.get("container-title", [])
        venue = next((v for v in venue_list if _has_cjk(v)), venue_list[0] if venue_list else "")

        results.append({
            "source": "crossref",
            "doi": item.get("DOI", ""),
            "title": title.strip(),
            "authors": authors,
            "year": year,
            "venue": venue.strip(),
            "type": item.get("type", ""),
        })
    
    return results


def openalex_search(query: str, max_results: int = 5, language: str = "") -> list[dict]:
    """搜索 OpenAlex（2.5亿+ 论文，免费无 Key，人文社科/多语种/中文覆盖最广）。

    英文检索词时是 AMiner/S2/DBLP/CrossRef 全部无结果时的兜底源，降低"搜不到→编造文献"的概率；
    中文检索词时带 language="zh" 先查（只要中文文献）。
    API 文档: https://docs.openalex.org/  返回真实 DOI，后续 BibTeX 仍走 CrossRef DOI。
    """
    params = {
        "search": query,
        "per_page": min(max(max_results, 1), 25),
        "sort": "relevance_score:desc",
    }
    if language:
        params["filter"] = f"language:{language}"
    params = urllib.parse.urlencode(params)
    url = f"https://api.openalex.org/works?{params}"
    # mailto 进入 polite pool（更稳定），不暴露真实邮箱
    text = _http_get(url, headers={"User-Agent": "modex-scholar/1.0 (mailto:support@modex.local)"})
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []

    results = []
    for item in (data.get("results") or [])[:max_results]:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        authors = []
        for a in (item.get("authorships") or []):
            name = ((a.get("author") or {}).get("display_name") or "").strip()
            if name:
                authors.append(name)
        year = item.get("publication_year") or None
        doi = item.get("doi") or ""
        if doi.startswith("https://doi.org/"):
            doi = doi[len("https://doi.org/"):]
        venue = ""
        ploc = item.get("primary_location") or {}
        src = ploc.get("source") or {}
        venue = (src.get("display_name") or "").strip()
        # 卷、期、页：中文刊不少没有 CrossRef DOI，BibTeX 只能按元数据生成，GB/T 7714 要这几项
        biblio = item.get("biblio") or {}
        first, last = biblio.get("first_page") or "", biblio.get("last_page") or ""
        results.append({
            "source": "openalex",
            "doi": doi,
            "title": title,
            "authors": authors,
            "year": year,
            "venue": venue,
            "volume": biblio.get("volume") or "",
            "number": biblio.get("issue") or "",
            "pages": f"{first}--{last}" if first and last and first != last else first,
            "citation_count": item.get("cited_by_count") or 0,
            "type": (item.get("type") or ""),
        })
    return results


# ============================================================
# DBLP API（CS 领域最权威的 BibTeX）
# ============================================================

def dblp_search(query: str, max_results: int = 5) -> list[dict]:
    """搜索 DBLP，返回论文列表。
    
    API 文档: https://dblp.org/faq/How+to+use+the+dblp+search+API.html
    """
    params = urllib.parse.urlencode({
        "q": query,
        "format": "json",
        "h": min(max_results, 20),
    })
    url = f"https://dblp.org/search/publ/api?{params}"
    
    text = _http_get(url)
    if not text:
        return []
    
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    
    hits = data.get("result", {}).get("hits", {}).get("hit", [])
    results = []
    for hit in hits:
        info = hit.get("info", {})
        
        # DBLP 的 authors 可能是 dict 或 list
        authors_raw = info.get("authors", {}).get("author", [])
        if isinstance(authors_raw, dict):
            authors_raw = [authors_raw]
        authors = []
        for a in authors_raw:
            if isinstance(a, dict):
                authors.append(a.get("text", ""))
            elif isinstance(a, str):
                authors.append(a)
        
        results.append({
            "source": "dblp",
            "dblp_key": info.get("key", ""),
            "title": (info.get("title") or "").strip().rstrip("."),
            "authors": authors,
            "year": int(info["year"]) if info.get("year", "").isdigit() else None,
            "venue": (info.get("venue") or "").strip(),
            "doi": (info.get("doi") or "").strip(),
            "url": (info.get("url") or "").strip(),
            "type": (info.get("type") or "").strip(),
        })
    
    return results


def dblp_bibtex(dblp_key: str) -> Optional[str]:
    """通过 DBLP key 获取 BibTeX。
    
    例如: dblp_key = "conf/nips/VaswaniSPUJGKP17"
    """
    if not dblp_key:
        return None
    
    # 确保 key 格式正确
    key = dblp_key.strip()
    if key.startswith("DBLP:"):
        key = key[5:]
    
    url = f"https://dblp.org/rec/{key}.bib"
    text = _http_get(url)
    if text and text.strip().startswith("@"):
        return text.strip()
    return None


def dblp_search_bibtex(query: str, original_title: str = "") -> Optional[str]:
    """搜索 DBLP 并返回第一个匹配结果的 BibTeX。

    ⛔ 严格相似度过滤 (修复历史 Bug):
    - DBLP 几乎不索引中文期刊, 中文 query 必然误匹配 EN 论文 → 直接拒绝
    - 即使 EN query, 也要求结果标题与 original_title 有合理相似度 (>= 0.4)
    - 防止 DBLP 模糊匹配命中无关文章 (如中文标题 → 完全不相关的 EN 论文)
    """
    # 中文 query → DBLP 没有中文索引, 直接放弃
    if re.search(r'[\u4e00-\u9fff]', query):
        return None

    results = dblp_search(query, max_results=3)  # 取 3 个候选, 再做相似度筛选
    if not results:
        return None

    # 用 original_title (或 query) 做相似度校验
    target = original_title or query
    best = None
    best_score = 0.0
    for r in results:
        if not r.get("title"):
            continue
        score = _compute_match_score(target, r.get("title", ""), r.get("authors") or [])
        if score > best_score:
            best_score = score
            best = r

    # 严格阈值: ≥ 0.4 (good=0.6, partial=0.3, 这里取中间值平衡召回/精度)
    if best is None or best_score < 0.4:
        return None

    key = best.get("dblp_key", "")
    if key:
        return dblp_bibtex(key)
    return None


# ============================================================
# 智能 BibTeX 获取（三级 fallback）
# ============================================================

def _make_citation_key(authors: list[str], year, title: str, doi: str = "") -> str:
    """生成 BibTeX citation key: firstauthor_year_keyword

    中文题名的关键词一律换成按 DOI（没有就按题名）算的 6 位编号，作者没有英文字母时写 cn：
    中文姓氏重的多，只靠姓和年份（DOI 服务给的 ZHOU_2026、__2024 这类）一篇论文里常撞。
    11-16 内测前排查 B10：以前中文题名里有三个字母以上的英文词就拿它当关键词，“基于LSTM的短期电力负荷预测”和
    “基于改进LSTM的股票价格预测研究”同是 2024 年，都成了 cn_2024_lstm（检索、按 DOI 取、导入三条路都用这里）。
    编号只看 DOI 或题名，同一篇每次生成都一样；取不出英文关键词的外文题名（俄文、日文假名这类）也用编号，不再都叫 _paper。
    """
    # 第一作者姓氏
    first_author = ""
    if authors:
        name = authors[0]
        # 处理 "Last, First" 和 "First Last" 两种格式
        if "," in name:
            first_author = name.split(",")[0].strip()
        else:
            parts = name.split()
            first_author = parts[-1] if parts else "unknown"
    first_author = re.sub(r"[^a-zA-Z]", "", first_author).lower() or ("cn" if _has_cjk(title) else "unknown")

    # 年份
    yr = str(year) if year else "xxxx"

    # 标题关键词（取第一个有意义的词）；中文题名不取，用编号（11-16 内测前排查 B10）
    stop_words = {"a", "an", "the", "of", "for", "and", "in", "on", "to", "with", "is", "are", "by"}
    words = [] if _has_cjk(title) else re.findall(r"[a-zA-Z]+", (title or "").lower())
    keyword = ""
    for w in words:
        if w not in stop_words and len(w) > 2:
            keyword = w
            break
    if not keyword and (doi or title):
        keyword = hashlib.sha1(((doi or "").lower() or title).encode("utf-8")).hexdigest()[:6]
    keyword = keyword or "paper"

    return f"{first_author}_{yr}_{keyword}"


def _bib_field(bibtex: str, name: str) -> str:
    """取 BibTeX 里某个 {…} 字段的值（花括号配对，取不到返回空串）。"""
    m = re.search(rf"\b{name}\s*=\s*\{{", bibtex, re.I)
    if not m:
        return ""
    depth, i = 1, m.end()
    while i < len(bibtex) and depth:
        depth += {"{": 1, "}": -1}.get(bibtex[i], 0)
        i += 1
    return bibtex[m.end():i - 1].strip() if depth == 0 else ""


def _tidy_bibtex(bibtex: str, paper: Optional[dict] = None) -> str:
    """中文条目换成不会撞的英文引用标识（英文条目的标识不动），去掉 CrossRef 作者栏末尾多出来的空 "and"。"""
    if not bibtex:
        return bibtex
    paper = paper or {}
    bibtex = re.sub(r"(\bauthor\s*=\s*\{[^{}]*?)\s+and\s*\}", r"\1}", bibtex, flags=re.I)
    title = paper.get("title") or _bib_field(bibtex, "title")
    head = re.match(r"\s*@\w+\s*\{([^,]*),", bibtex)
    if not head or not _has_cjk(title):
        return bibtex
    authors = paper.get("authors") or [(_bib_field(bibtex, "author").split(" and ") or [""])[0]]
    year = paper.get("year") or _bib_field(bibtex, "year")
    doi = paper.get("doi") or _bib_field(bibtex, "doi")
    key = _make_citation_key(authors, year, title, doi)
    return bibtex[:head.start(1)] + key + bibtex[head.end(1):]


def _unique_bibtex_keys(rows: list[dict]) -> list[dict]:
    """同一批结果里两篇不同的文献撞了引用标识（11-16 内测前排查 B10）：后出现的那篇在标识后面加 6 位编号（按 DOI、题名、
    作者、年份算，同一篇每次一样），先出现的和没撞的照旧。英文标识照“姓_年_首个实词”取，DOI 服务给的是 Smith_2021 这类，
    同姓同年的两篇会撞；技能里引用标识照抄结果，撞了写进 references.bib 就是重复条目，后面那篇引不到。
    BibTeX 比标识不分大小写，这里也不分。"""
    seen: set[str] = set()
    for row in rows:
        bibtex = row.get("bibtex") or ""
        head = re.match(r"\s*@\w+\s*\{\s*([^\s,{}]+)\s*,", bibtex)
        if not head:
            continue
        key = head.group(1)
        if key.lower() in seen:
            basis = json.dumps([(row.get("doi") or "").lower(), row.get("title") or "", row.get("authors") or [],
                                str(row.get("year") or "")], ensure_ascii=False)
            base = f"{key}_{hashlib.sha1(basis.encode('utf-8')).hexdigest()[:6]}"
            key, n = base, 2
            while key.lower() in seen:
                key, n = f"{base}_{n}", n + 1
            row["bibtex"] = bibtex[:head.start(1)] + key + bibtex[head.end(1):]
        seen.add(key.lower())
    return rows


def _compute_match_score(query: str, title: str, authors: list[str] = None) -> float:
    """计算搜索查询和返回结果的匹配度（0.0-1.0）。

    用于检测搜索结果是否真的是用户想要的论文，防止"标题相近但实际不同"的假匹配。

    策略 (修复中文不打分 Bug):
    - 英文: 词级 Jaccard + query 覆盖率
    - 中文: 字符级 2-gram Jaccard (中文按空格 tokenize 不可靠)
    - 中英混合: 取 max(中文 score, 英文 score)
    - 作者姓氏匹配加分
    """
    import re

    if not query or not title:
        return 0.0

    q_has_chinese = bool(re.search(r'[\u4e00-\u9fff]', query))
    t_has_chinese = bool(re.search(r'[\u4e00-\u9fff]', title))

    score = 0.0

    # 英文分数 (永远计算, 中英混合也用得上)
    def tokenize(text: str) -> set[str]:
        text = text.lower().strip()
        tokens = re.split(r'[\s_\-:,;.(){}]+', text)
        return {t for t in tokens if len(t) >= 2 and not t.isdigit()}

    q_tokens = tokenize(query)
    t_tokens = tokenize(title)

    if q_tokens and t_tokens:
        intersection = q_tokens & t_tokens
        union = q_tokens | t_tokens
        jaccard = len(intersection) / len(union) if union else 0.0
        query_coverage = len(intersection) / len(q_tokens) if q_tokens else 0.0
        score = 0.4 * jaccard + 0.6 * query_coverage

    # 中文分数 (中文按 2-gram 字符匹配)
    if q_has_chinese or t_has_chinese:
        def cn_chars(text: str) -> str:
            return ''.join(re.findall(r'[\u4e00-\u9fffA-Za-z0-9]', text.lower()))

        def bigrams(s: str) -> set[str]:
            return {s[i:i+2] for i in range(len(s) - 1)} if len(s) >= 2 else set()

        q_cn = cn_chars(query)
        t_cn = cn_chars(title)
        q_bg = bigrams(q_cn)
        t_bg = bigrams(t_cn)
        if q_bg and t_bg:
            inter_bg = q_bg & t_bg
            union_bg = q_bg | t_bg
            jaccard_cn = len(inter_bg) / len(union_bg) if union_bg else 0.0
            cov_cn = len(inter_bg) / len(q_bg) if q_bg else 0.0
            cn_score = 0.4 * jaccard_cn + 0.6 * cov_cn
            score = max(score, cn_score)

    # 作者匹配加分
    if authors:
        q_lower = query.lower()
        for author in authors:
            surname = author.strip().split()[-1].lower() if author.strip() else ""
            if surname and len(surname) >= 2 and surname in q_lower:
                score = min(1.0, score + 0.15)
                break

    return round(min(1.0, score), 3)


def _match_label(score: float) -> str:
    """根据匹配度分数返回标签。"""
    if score >= 0.6:
        return "good"
    elif score >= 0.3:
        return "partial"
    else:
        return "low"


def _escape_bibtex(text: str) -> str:
    """转义 BibTeX 特殊字符。"""
    # 保留已有的 LaTeX 命令（如 {\"u}）
    text = text.replace("&", r"\&")
    text = text.replace("%", r"\%")
    text = text.replace("#", r"\#")
    return text


def _generate_bibtex_from_metadata(paper: dict) -> str:
    """从元数据自动生成 BibTeX（最后的 fallback）。"""
    authors = paper.get("authors", [])
    title = paper.get("title", "Unknown Title")
    year = paper.get("year", "")
    doi = paper.get("doi", "")
    venue = paper.get("venue", "")
    arxiv_id = paper.get("arxiv_id", "")
    
    key = _make_citation_key(authors, year, title, doi)
    author_str = " and ".join(authors) if authors else "Unknown"
    
    # 判断类型
    if arxiv_id and not venue:
        # arXiv 预印本
        lines = [
            f"@misc{{{key},",
            f"  title = {{{_escape_bibtex(title)}}},",
            f"  author = {{{_escape_bibtex(author_str)}}},",
            f"  year = {{{year}}},",
            f"  eprint = {{{arxiv_id}}},",
            f"  archiveprefix = {{arXiv}},",
        ]
        if doi:
            lines.append(f"  doi = {{{doi}}},")
        lines.append(f"  note = {{[AUTO-GENERATED] Verify before submission}}")
        lines.append("}")
    elif venue:
        # 有 venue，判断是会议还是期刊
        conf_keywords = {"conference", "proceedings", "workshop", "symposium",
                         "ICML", "NeurIPS", "ICLR", "AAAI", "IJCAI", "ACL",
                         "EMNLP", "CVPR", "ICCV", "ECCV", "KDD", "WWW",
                         "SIGIR", "SIGMOD", "VLDB", "ICDE", "CIKM"}
        is_conf = any(kw.lower() in venue.lower() for kw in conf_keywords)
        
        if is_conf:
            lines = [
                f"@inproceedings{{{key},",
                f"  title = {{{_escape_bibtex(title)}}},",
                f"  author = {{{_escape_bibtex(author_str)}}},",
                f"  booktitle = {{{_escape_bibtex(venue)}}},",
                f"  year = {{{year}}},",
            ]
        else:
            lines = [
                f"@article{{{key},",
                f"  title = {{{_escape_bibtex(title)}}},",
                f"  author = {{{_escape_bibtex(author_str)}}},",
                f"  journal = {{{_escape_bibtex(venue)}}},",
                f"  year = {{{year}}},",
            ]
        for field in ("volume", "number", "pages"):
            if paper.get(field):
                lines.append(f"  {field} = {{{_escape_bibtex(str(paper[field]))}}},")
        if doi:
            lines.append(f"  doi = {{{doi}}},")
        lines.append(f"  note = {{[AUTO-GENERATED] Verify before submission}}")
        lines.append("}")
    else:
        # 最简格式
        lines = [
            f"@misc{{{key},",
            f"  title = {{{_escape_bibtex(title)}}},",
            f"  author = {{{_escape_bibtex(author_str)}}},",
            f"  year = {{{year}}},",
        ]
        if doi:
            lines.append(f"  doi = {{{doi}}},")
        lines.append(f"  note = {{[AUTO-GENERATED] Verify before submission}}")
        lines.append("}")
    
    return "\n".join(lines)


def chinese_search(query: str, max_results: int = 10) -> list[dict]:
    """中文检索词：先查中文来源（配了个人密钥的 AMiner → OpenAlex 只要中文 → CrossRef），中文题名的、和检索词更像的
    排在前面（每条带 match_score / match_label），凑不满 max_results 篇再用 Semantic Scholar 补。

    11-13 用户反馈中文文献太少：以前中文词只查 CrossRef、再拿 Semantic Scholar 补英文，OpenAlex 全空才兜底；
    实测 OpenAlex 用中文词“数字经济 空间溢出”只要中文还有 847 篇，Semantic Scholar 对中文词基本没有结果。
    """
    papers: list[dict] = []
    # 多取一些候选再在本地按题名和检索词的相似度重排：OpenAlex 对中文按单字匹配，自带的排序里
    # “冷链物流 车辆路径 时间窗”排前面的是沥青路面、汽车检测这类（11-13 实测）
    candidates = max(max_results * 2, 10)
    if _AMINER_API_KEY:
        _log("[中文] Searching AMiner")
        _merge_papers(papers, aminer_search(query, max_results=max_results))
    _log("[中文] Searching OpenAlex (Chinese only)")
    _merge_papers(papers, openalex_search(query, max_results=candidates, language="zh"))
    _log("[中文] Searching CrossRef")
    _merge_papers(papers, crossref_search(query, max_results=candidates))
    for paper in papers:
        paper["match_score"] = _compute_match_score(query, paper.get("title", ""), paper.get("authors") or [])
        paper["match_label"] = _match_label(paper["match_score"])
    papers.sort(key=lambda p: (_has_cjk(p.get("title")), p["match_score"]), reverse=True)
    papers = papers[:max_results]
    if len(papers) < max_results:
        _log("[补充] Searching Semantic Scholar")
        for _retry in range(_MAX_RETRIES):
            s2_papers = semantic_scholar_search(query, max_results=max_results - len(papers))
            if s2_papers:
                _merge_papers(papers, s2_papers)
                break
            if _retry < _MAX_RETRIES - 1:
                time.sleep(_RETRY_DELAY)
    zh = sum(1 for p in papers if _has_cjk(p.get("title")))
    _log(f"[中文] {len(papers)} results, {zh} with Chinese titles")
    return papers


def fetch_bibtex(query: str, max_results: int = 10) -> list[dict]:
    """智能获取 BibTeX：搜索论文 + 四级 fallback 获取 BibTeX。

    搜索策略：
    - 中文 query → chinese_search：AMiner（有个人密钥时）→ OpenAlex 只要中文 → CrossRef，中文题名在前，不够再拿 Semantic Scholar 补
    - 英文 query → Semantic Scholar 优先（英文覆盖广），AMiner 补充
    - 两者结果合并去重（按 DOI 或标题相似度去重）
    - 内置 3 次重试机制
    
    BibTeX 获取优先级：DBLP → CrossRef DOI → 自动生成
    默认返回 10 篇论文。
    
    返回格式: [{"title": ..., "authors": [...], "year": ..., "bibtex": "...", "source": "dblp/crossref/auto", ...}]
    """
    # 检测 query 是否包含中文
    _has_chinese = bool(re.search(r'[\u4e00-\u9fff]', query))
    
    papers = []
    
    if _has_chinese:
        # 中文 query：中文来源先查、中文题名在前（chinese_search 里已带 Semantic Scholar 补充和重试）
        papers = chinese_search(query, max_results=max_results)
    else:
        # 英文 query：Semantic Scholar 优先（原本就准），带重试
        _log("[英文] Searching Semantic Scholar")
        for _retry in range(_MAX_RETRIES):
            papers = semantic_scholar_search(query, max_results=max_results)
            if papers:
                break
            if _retry < _MAX_RETRIES - 1:
                _log(f"S2 returned 0, retrying ({_retry + 2}/{_MAX_RETRIES})...")
                time.sleep(_RETRY_DELAY)
        # AMiner 补充（可能有中文相关论文）
        if _AMINER_API_KEY and len(papers) < max_results:
            _log("[补充] Searching AMiner")
            aminer_papers = aminer_search(query, max_results=max_results - len(papers))
            existing_dois = {p.get("doi", "").lower() for p in papers if p.get("doi")}
            existing_titles = {p.get("title", "").lower()[:30] for p in papers if p.get("title")}
            for ap in aminer_papers:
                ap_doi = (ap.get("doi") or "").lower()
                ap_title = (ap.get("title") or "").lower()[:30]
                if ap_doi and ap_doi in existing_dois:
                    continue
                if ap_title and ap_title in existing_titles:
                    continue
                papers.append(ap)
    
    # 如果两个都没结果，尝试 DBLP（只收计算机方向、没有中文；中文 query 的 CrossRef 也在 chinese_search 里查过了）
    if not papers and not _has_chinese:
        _log("No results from primary sources, trying DBLP...")
        dblp_results = dblp_search(query, max_results=max_results)
        for dr in dblp_results:
            papers.append({
                "title": dr["title"],
                "authors": dr["authors"],
                "year": dr["year"],
                "doi": dr.get("doi", ""),
                "dblp_id": dr.get("dblp_key", ""),
                "arxiv_id": "",
                "venue": dr.get("venue", ""),
                "citation_count": 0,
                "abstract": "",
                "source": "dblp",
            })
    
    # 如果还没结果，尝试 CrossRef
    if not papers and not _has_chinese:
        _log("DBLP returned no results, trying CrossRef...")
        cr_results = crossref_search(query, max_results=max_results)
        for cr in cr_results:
            papers.append({
                "title": cr["title"],
                "authors": cr["authors"],
                "year": cr["year"],
                "doi": cr.get("doi", ""),
                "dblp_id": "",
                "arxiv_id": "",
                "venue": cr.get("venue", ""),
                "citation_count": 0,
                "abstract": "",
                "source": "crossref",
            })

    # 仍无结果 → OpenAlex 兜底（2.5亿+，人文社科/多语种/中文覆盖最广，防"搜不到→编造"）
    if not papers:
        _log("CrossRef returned no results, trying OpenAlex...")
        oa_results = openalex_search(query, max_results=max_results)
        for oa in oa_results:
            papers.append({
                "title": oa["title"],
                "authors": oa["authors"],
                "year": oa["year"],
                "doi": oa.get("doi", ""),
                "dblp_id": "",
                "arxiv_id": "",
                "venue": oa.get("venue", ""),
                "citation_count": oa.get("citation_count", 0),
                "abstract": "",
                "source": "openalex",
            })

    if not papers:
        _log("No results from any source")
        return []

    # Step 2: 对每篇论文获取 BibTeX（三级 fallback）
    results = []
    for paper in papers:
        bibtex = None
        bib_source = "auto"
        
        # 尝试 1: DBLP（最干净的 BibTeX）
        dblp_id = paper.get("dblp_id", "")
        if dblp_id:
            _log("  Trying DBLP BibTeX")
            bibtex = dblp_bibtex(dblp_id)
            if bibtex:
                bib_source = "dblp"
                _log(f"  ✓ Got BibTeX from DBLP")
            time.sleep(_RATE_DELAY)
        
        # 尝试 1b: DBLP 搜索（如果没有 dblp_id）
        # ⛔ 用 paper["title"] 当 original_title 让 DBLP 兜底做严格相似度校验
        # 防止 DBLP 模糊匹配命中无关论文 (如中文 query 被命中无关 EN 文章)
        if not bibtex and paper.get("title"):
            title = paper["title"]
            first_author = paper["authors"][0].split()[-1] if paper.get("authors") else ""
            dblp_query = f"{title} {first_author}".strip()
            _log("  Trying DBLP search")
            dblp_bib = dblp_search_bibtex(dblp_query, original_title=title)
            if dblp_bib:
                bibtex = dblp_bib
                bib_source = "dblp"
                _log(f"  ✓ Got BibTeX from DBLP search")
            time.sleep(_RATE_DELAY)
        
        # 尝试 2: CrossRef DOI
        if not bibtex and paper.get("doi"):
            _log("  Trying CrossRef DOI")
            bibtex = crossref_bibtex_by_doi(paper["doi"])
            if bibtex:
                bib_source = "crossref"
                _log(f"  ✓ Got BibTeX from CrossRef")
            time.sleep(_RATE_DELAY)
        
        # 尝试 3: 自动生成
        if not bibtex:
            _log(f"  Generating BibTeX from metadata")
            bibtex = _generate_bibtex_from_metadata(paper)
            bib_source = "auto"
        bibtex = _tidy_bibtex(bibtex, paper)

        results.append({
            "title": paper.get("title", ""),
            "authors": paper.get("authors", []),
            "year": paper.get("year"),
            "doi": paper.get("doi", ""),
            "arxiv_id": paper.get("arxiv_id", ""),
            "venue": paper.get("venue", ""),
            "lang": "zh" if _has_cjk(paper.get("title")) else "en",
            "citation_count": paper.get("citation_count", 0),
            "abstract": paper.get("abstract", ""),
            "bibtex": bibtex,
            "bibtex_source": bib_source,
            "match_score": _compute_match_score(query, paper.get("title", ""), paper.get("authors", [])),
            "match_label": _match_label(_compute_match_score(query, paper.get("title", ""), paper.get("authors", []))),
        })

    # ⛔ 按 match_score 倒序排列, 让高匹配度的论文优先返回
    # SKILL 拿到结果后可按 match_label != "low" 过滤掉假匹配
    results.sort(key=lambda r: r.get("match_score", 0.0), reverse=True)
    _unique_bibtex_keys(results)              # 11-16 内测前排查 B10：同一批里撞了引用标识的，后面那篇加编号

    # ⛔ 兜底数据质量警告: 全部 low 时记日志, 让 SKILL 走 WebSearch 兜底
    if results and all(r.get("match_label") == "low" for r in results):
        _log(f"⚠ All {len(results)} results are low-match. "
             + ("SKILL should retry with other Chinese keywords, then WebSearch in Chinese."
                if _has_chinese else "SKILL should fallback to WebSearch on Google Scholar."))

    return results


def fetch_bibtex_by_doi(doi: str) -> Optional[dict]:
    """通过 DOI 获取单篇论文的 BibTeX。"""
    # 先从 CrossRef 获取 BibTeX
    bibtex = crossref_bibtex_by_doi(doi)
    bib_source = "crossref" if bibtex else None
    
    # 获取元数据
    paper = semantic_scholar_by_id(doi)
    
    if not bibtex and paper:
        # 尝试 DBLP
        dblp_id = paper.get("dblp_id", "")
        if dblp_id:
            bibtex = dblp_bibtex(dblp_id)
            if bibtex:
                bib_source = "dblp"
    
    if not bibtex and paper:
        bibtex = _generate_bibtex_from_metadata(paper)
        bib_source = "auto"
    
    if not bibtex:
        return None
    bibtex = _tidy_bibtex(bibtex, paper)
    # 中文 DOI Semantic Scholar 多半没有，题名、年份从 BibTeX 里取
    title = (paper.get("title", "") if paper else "") or _bib_field(bibtex, "title")

    return {
        "title": title,
        "authors": paper.get("authors", []) if paper else [],
        "year": (paper.get("year") if paper else None) or _bib_field(bibtex, "year") or None,
        "doi": doi,
        "lang": "zh" if _has_cjk(title) else "en",
        "bibtex": bibtex,
        "bibtex_source": bib_source,
    }


# ============================================================
# 作者导出的题录（知网、万方、维普）：EndNote、RefWorks、NoteExpress、RIS、BibTeX、GB/T 7714 文本
# ============================================================
# 11-13 用户：“先做知网题录导入”。公开学术库（OpenAlex、CrossRef）没收国内核心期刊，联网搜索也常被搜索引擎拦，
# 核心刊最稳的来源是作者自己在知网检索、导出的题录。只读文件、不联网；作者亲手导出的，当已核实的文献用。

_IMPORT_SUFFIXES = {".txt", ".enw", ".ris", ".net", ".bib", ".ref", ".nxt"}
_IMPORT_MAX_BYTES = 5 * 1024 * 1024
_KIND_MARK = {"journal": "J", "thesis": "D", "book": "M", "conference": "C", "newspaper": "N", "report": "R"}
_MARK_KIND = {v: k for k, v in _KIND_MARK.items()}


def _kind_of(label: str) -> str:
    """各格式的文献类型说法 → journal / thesis / book / conference / newspaper / report / other。"""
    t = (label or "").strip().lower()
    for words, kind in ((("journal", "jour", "article", "期刊"), "journal"),
                        (("thesis", "dissertation", "thes", "学位"), "thesis"),
                        (("conference", "proceedings", "conf", "cpaper", "inproceedings", "会议"), "conference"),
                        (("newspaper", "news", "报纸"), "newspaper"),
                        (("report", "rprt", "techreport", "报告"), "report"),
                        (("book", "图书", "专著"), "book")):
        if any(w in t for w in words):
            return kind
    return "other"


def _split_authors(value: str, *, commas: bool = False) -> list[str]:
    """一个字段里的几位作者。带标签的导出一行一位（西文写“Smith, Ann”），同一行几位用分号隔开，只按分号拆；
    国标文本那一行作者用逗号隔开（commas=True）。"""
    names = [n.strip() for n in re.split(r"[;；,，、]" if commas else r"[;；]", value or "")]
    return [n for n in names if n and n not in ("等", "et al", "et al.")]


def _gbt_name(name: str) -> str:
    """国标著录的西文作者：姓全大写、名缩成首字母（“Smith, Ann”“Ann Smith” → “SMITH A”）；中文名、已是这种写法的照旧。"""
    if _has_cjk(name) or re.fullmatch(r"[A-Z][A-Z' -]+ [A-Z]{1,3}", name):
        return name
    if "," in name:
        last, first = (part.strip() for part in name.split(",", 1))
    else:
        parts = name.split()
        last, first = (parts[-1], " ".join(parts[:-1])) if len(parts) > 1 else (name, "")
    initials = "".join(w[0].upper() for w in re.split(r"[\s.-]+", first) if w)
    return f"{last.upper()} {initials}".strip()


def _bibtex_name(name: str, family_first: bool = False) -> str:
    """作者写进 BibTeX 的样子（11-16 内测前排查 B9）。国标“姓在前、名缩写”的西文作者（SMITH A、SMITH A B、DES MARAIS D J、
    Smith A）原样写进 BibTeX，会被拆成名 SMITH、姓 A，改成 BibTeX 认的“Smith, A.”。family_first（国标文本那一行的作者，
    标准规定姓在前）时，连写的缩写（SMITH AB）、全大写的姓加全名（LI Xiaoming）也按姓在前改。中文名、带逗号的（Smith, Ann）、
    名在前的（Ann Smith、Wei ZHANG）、拿不准的照旧。"""
    text = (name or "").strip()
    if not text or "," in text or "{" in text or _has_cjk(text):
        return name
    words = [w for w in re.split(r"[\s.]+", text) if w]
    if len(words) < 2 or not all(re.fullmatch(r"[^\W\d_](?:[^\W\d_]|['’-])*", w) for w in words):
        return name
    k = len(words)
    while k > 1 and len(words[k - 1]) == 1 and words[k - 1].isupper():
        k -= 1
    family, given = words[:k], words[k:]
    caps = [w.isupper() and len(w) > 1 for w in family]                     # 姓全大写：国标的写法
    if not given and family_first and all(caps) and len(family) > 1 and len(family[-1]) <= 3:
        family, given = family[:-1], list(family[-1])                         # SMITH AB：最后一个词是连写的名缩写
    elif not given and family_first and len(family) > 1 and all(caps[:-1]) and not caps[-1] and family[-1][0].isupper():
        return " ".join(w.title() for w in family[:-1]) + ", " + family[-1]  # LI Xiaoming：姓全大写，名写全
    if given and len(given) <= 3 and all(len(w) > 1 and w[0].isupper() for w in family):
        return " ".join(w.title() if w.isupper() else w for w in family) + ", " + " ".join(g + "." for g in given)
    return name


def _year_of(value) -> str:
    m = re.search(r"(?:19|20)\d{2}", str(value or ""))
    return m.group(0) if m else ""


def _pages_of(value: str) -> str:
    return re.sub(r"\s*[-–—~～]+\s*", "-", (value or "").strip()).strip("-+")


def _issue_of(value: str) -> str:
    value = (value or "").strip()
    return str(int(value)) if value.isdigit() else value


def _tagged_records(text: str, start: str, tag: str) -> list[list[tuple[str, str]]]:
    """按行切带标签的题录：start 开一条新记录，tag 的第一组是字段名、第二组是值；别的行接在上一个字段后面（摘要折行）。"""
    records: list[list[tuple[str, str]]] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if re.match(start, line):
            records.append([])
        m = re.match(tag, line)
        if m:
            if not records:
                records.append([])
            records[-1].append((m.group(1).strip(), m.group(2).strip()))
        elif line.strip() and records and records[-1]:
            name, value = records[-1][-1]
            records[-1][-1] = (name, (value + " " + line.strip()).strip())
    return [r for r in records if r]


def _entry(kind: str, fields: dict) -> dict:
    authors = fields.get("authors") or []
    return {"kind": kind, "title": (fields.get("title") or "").strip(), "authors": authors,
            "venue": (fields.get("venue") or "").strip(), "year": _year_of(fields.get("year")),
            "volume": (fields.get("volume") or "").strip(), "number": _issue_of(fields.get("number") or ""),
            "pages": _pages_of(fields.get("pages") or ""), "doi": (fields.get("doi") or "").strip(),
            "publisher": (fields.get("publisher") or "").strip(), "place": (fields.get("place") or "").strip(),
            "degree": (fields.get("degree") or "").strip(), "abstract": (fields.get("abstract") or "").strip()[:1200],
            "keywords": (fields.get("keywords") or "").strip(), "url": (fields.get("url") or "").strip()}


def _from_pairs(pairs: list[tuple[str, str]], names: dict, kind_field: str) -> dict:
    fields: dict = {"authors": []}
    kind = "other"
    for name, value in pairs:
        if name == kind_field:
            kind = _kind_of(value)
            continue
        key = names.get(name)
        if key == "authors":
            fields["authors"] += _split_authors(value)
        elif key == "pages_end":
            fields["pages"] = f"{fields.get('pages', '')}-{value}" if fields.get("pages") else value
        elif key and value and not fields.get(key):
            fields[key] = value
    return _entry(kind, fields)


_ENDNOTE = {"A": "authors", "T": "title", "J": "venue", "B": "venue", "D": "year", "V": "volume", "N": "number",
            "P": "pages", "X": "abstract", "K": "keywords", "R": "doi", "I": "publisher", "C": "place", "9": "degree",
            "U": "url"}
_REFWORKS = {"A1": "authors", "AU": "authors", "T1": "title", "JF": "venue", "JO": "venue", "T2": "venue", "YR": "year",
             "FD": "year", "VO": "volume", "IS": "number", "OP": "pages", "SP": "pages", "AB": "abstract", "K1": "keywords",
             "DO": "doi", "PB": "publisher", "PP": "place", "LK": "url", "UL": "url"}
_NOTEEXPRESS = {"Author": "authors", "Title": "title", "Journal": "venue", "Secondary Title": "venue", "Year": "year",
                "Volume": "volume", "Issue": "number", "Pages": "pages", "Abstract": "abstract", "Keywords": "keywords",
                "DOI": "doi", "Publisher": "publisher", "Place Published": "place", "Type of Work": "degree", "URL": "url"}
_RIS = {"AU": "authors", "A1": "authors", "TI": "title", "T1": "title", "JO": "venue", "JF": "venue", "T2": "venue",
        "PY": "year", "Y1": "year", "DA": "year", "VL": "volume", "IS": "number", "SP": "pages", "EP": "pages_end",
        "AB": "abstract", "N2": "abstract", "KW": "keywords", "DO": "doi", "PB": "publisher", "CY": "place", "UR": "url"}


def _parse_gbt_line(line: str) -> Optional[dict]:
    """一行国标格式的参考文献（知网“GB/T 7714-2015 格式引文”导出，或作者自己贴的）→ 题录；认不出类型标识的返回 None。"""
    text = re.sub(r"^\s*(?:\[\d+\]|\d+[.、．])\s*", "", line.strip())
    mark = re.search(r"\[([A-Z])(?:/OL)?\]", text)
    if not mark or not re.search(r"(?:19|20)\d{2}", text[mark.end():]):
        return None
    head, tail = text[:mark.start()], text[mark.end():].lstrip(" .．")
    split = re.match(r"^(.*?)[.．。]\s*(.+)$", head)
    authors, title = (split.group(1), split.group(2)) if split else ("", head)
    kind = _MARK_KIND.get(mark.group(1), "other")
    fields: dict = {"authors": _split_authors(authors, commas=True), "title": title.strip(), "year": _year_of(tail)}
    if kind in ("journal", "newspaper"):
        # 卷、期、页：“2018(02):49-64”“2021, 3(1): 35-50”“2021,37(3):35-50”，知网导出还有“2018,(02):49-64”这种年份后面多个逗号的。
        # 11-16 内测前排查 B9：以前卷号是懒惰匹配、后面又全是可有可无的，只取到第一个字（37(3) 成了卷 3、期和页丢掉，590 成了 5）；
        # 现在卷号整段取到括号、冒号、句点为止。刊名取到第一个“, 年份”，刊名里带逗号的（Systems, Man, and Cybernetics）也认
        m = re.match(r"^\s*(.+?)\s*[,，]\s*((?:19|20)\d{2})(?!\d)(?:\s*[,，]\s*([^\s(（:：.,，;；\[]+))?\s*[,，]?\s*"
                     r"(?:[(（]\s*([^)）]+?)\s*[)）])?(?:\s*[:：]\s*([0-9A-Za-z]+(?:\s*[-–—~～+]\s*[0-9A-Za-z]+)*))?", tail)
        if m:
            fields.update(venue=m.group(1), volume=m.group(3) or "", number=m.group(4) or "", pages=m.group(5) or "")
    elif kind in ("thesis", "book", "report"):
        m = re.match(r"^\s*(?:([^:：,，]+)[:：])?\s*([^,，]+)[,，]", tail)
        if m:
            fields.update(place=m.group(1) or "", publisher=m.group(2))
    elif kind == "conference":
        m = re.match(r"^\s*//\s*([^.．]+)", tail)
        if m:
            fields["venue"] = m.group(1)
    # 末尾的 DOI（“DOI:10.xxxx/…”、doi.org 网址）也记下（11-16 内测前排查 B9：以前丢了，BibTeX 里没有 doi）
    doi = re.search(r"(?i)(?:\bdoi\s*[:：]?\s*|doi\.org/)(10\.\d{4,9}/\S+)", tail)
    if doi:
        fields["doi"] = doi.group(1).rstrip(".。,，;；")
    entry = _entry(kind, fields)
    entry["gbt7714"] = re.sub(r"\s+", " ", text).strip()
    return entry if entry["title"] else None


def _parse_import_text(text: str) -> tuple[str, list[dict]]:
    """认出格式再拆成题录；认不出返回 ("", [])。"""
    head = text.lstrip("﻿")[:4000]
    if re.search(r"(?m)^%0\s", head):
        return "EndNote", [_from_pairs(r, _ENDNOTE, "0")
                           for r in _tagged_records(text, r"^%0\s", r"^%(\S)\s+(.*)$")]
    if re.search(r"(?m)^\{Reference Type\}\s*:", head):
        return "NoteExpress", [_from_pairs(r, _NOTEEXPRESS, "Reference Type")
                               for r in _tagged_records(text, r"^\{Reference Type\}\s*:", r"^\{([^}]+)\}\s*:\s*(.*)$")]
    if re.search(r"(?m)^RT\s+\S", head) and re.search(r"(?m)^(?:A1|T1)\s", head):
        return "RefWorks", [_from_pairs(r, _REFWORKS, "RT")
                            for r in _tagged_records(text, r"^RT\s", r"^([A-Z][A-Z0-9])\s+(.*)$")]
    if re.search(r"(?m)^TY\s{1,2}-\s", head):
        return "RIS", [_from_pairs([p for p in r if p[0] != "ER"], _RIS, "TY")
                       for r in _tagged_records(text, r"^TY\s{1,2}-", r"^([A-Z][A-Z0-9])\s{1,2}-\s?(.*)$")]
    if re.search(r"@\w+\s*\{", head):
        out = []
        for m in re.finditer(r"@(\w+)\s*\{", text):
            if m.group(1).lower() in ("comment", "string", "preamble"):
                continue
            depth, i = 0, m.end() - 1
            while i < len(text):
                depth += {"{": 1, "}": -1}.get(text[i], 0)
                if depth == 0:
                    break
                i += 1
            raw = text[m.start():i + 1]
            kind = "thesis" if m.group(1).lower().endswith("thesis") else _kind_of(m.group(1))
            out.append(_entry(kind, {
                "title": _bib_field(raw, "title").strip("{}"),
                "authors": [a.strip() for a in _bib_field(raw, "author").split(" and ") if a.strip()],
                "venue": _bib_field(raw, "journal") or _bib_field(raw, "booktitle"), "year": _bib_field(raw, "year"),
                "volume": _bib_field(raw, "volume"), "number": _bib_field(raw, "number"),
                "pages": _bib_field(raw, "pages"), "doi": _bib_field(raw, "doi"),
                "publisher": _bib_field(raw, "school") or _bib_field(raw, "publisher") or _bib_field(raw, "institution"),
                "place": _bib_field(raw, "address"), "abstract": _bib_field(raw, "abstract"),
                "keywords": _bib_field(raw, "keywords"), "url": _bib_field(raw, "url"),
                "degree": "博士" if m.group(1).lower() == "phdthesis" else ""}))
        return "BibTeX", out
    lines = [e for e in (_parse_gbt_line(line) for line in text.splitlines()) if e]
    return ("GB/T 7714 文本", lines) if lines else ("", [])


def _gbt7714_of(e: dict) -> str:
    """按 GB/T 7714—2015 顺序编码制写一条（作者超过三位写前三位加“等”/“et al”）。"""
    names = [_gbt_name(n) for n in e["authors"][:3]]
    authors = ", ".join(names) + ((", 等" if _has_cjk(" ".join(names)) else ", et al") if len(e["authors"]) > 3 else "")
    mark = _KIND_MARK.get(e["kind"], "Z")
    head = f"{authors}. {e['title']}[{mark}]" if authors else f"{e['title']}[{mark}]"
    if e["kind"] in ("journal", "newspaper"):
        where = e["venue"] + (f", {e['year']}" if e["year"] else "")
        where += (f", {e['volume']}" if e["volume"] else "") + (f"({e['number']})" if e["number"] else "")
        where += f": {e['pages']}" if e["pages"] else ""
    elif e["kind"] in ("thesis", "book", "report"):
        where = (f"{e['place']}: " if e["place"] else "") + e["publisher"] + (f", {e['year']}" if e["year"] else "")
    elif e["kind"] == "conference":
        head = f"{head}//{e['venue']}" if e["venue"] else head
        where = (f"{e['place']}: " if e["place"] else "") + (f"{e['publisher']}, " if e["publisher"] else "") + e["year"]
        where += f": {e['pages']}" if e["pages"] else ""
    else:
        where = e["year"]
    text = f"{head}. {where}".rstrip(". ,") + "."
    return text + (f" DOI:{e['doi']}." if e["doi"] else "")


def _bibtex_of_import(e: dict) -> str:
    # 11-16 内测前排查 B9：作者栏换成 BibTeX 认的写法（国标“SMITH A”→“Smith, A.”），引用标识也照换过的姓取（以前取成 a_2021_…）
    authors = [_bibtex_name(n, family_first="gbt7714" in e) for n in e["authors"]]
    key = _make_citation_key(authors, e["year"], e["title"], e["doi"])
    degree = e["degree"].lower()
    bibtype = {"journal": "article", "newspaper": "article", "book": "book", "conference": "inproceedings",
               "report": "techreport"}.get(e["kind"], "misc")
    if e["kind"] == "thesis":
        bibtype = "phdthesis" if ("博士" in degree or "doctor" in degree or "phd" in degree) else "mastersthesis"
    venue_field = {"inproceedings": "booktitle", "article": "journal"}.get(bibtype)
    owner_field = {"mastersthesis": "school", "phdthesis": "school", "book": "publisher",
                   "techreport": "institution"}.get(bibtype)
    fields = [("title", e["title"]), ("author", " and ".join(authors))]
    if venue_field:
        fields.append((venue_field, e["venue"]))
    if owner_field:
        fields.append((owner_field, e["publisher"]))
    if bibtype in ("book", "mastersthesis", "phdthesis", "techreport"):
        fields.append(("address", e["place"]))
    fields += [("year", e["year"]), ("volume", e["volume"]), ("number", e["number"]),
               ("pages", e["pages"].replace("-", "--")), ("doi", e["doi"])]
    body = ",\n".join(f"  {name} = {{{_escape_bibtex(value)}}}" for name, value in fields if value)
    return f"@{bibtype}{{{key},\n{body}\n}}"


def _import_files(paths: list[str]) -> list[str]:
    files: list[str] = []
    for raw in paths:
        p = os.path.abspath(raw)
        if os.path.isdir(p):
            for root, _dirs, names in os.walk(p):
                if root[len(p):].count(os.sep) > 2:
                    continue
                files += [os.path.join(root, n) for n in sorted(names)
                          if os.path.splitext(n)[1].lower() in _IMPORT_SUFFIXES]
        elif os.path.isfile(p):
            files.append(p)
    return files


def import_references(paths: list[str]) -> list[dict]:
    """读作者导出的题录文件（给文件夹就看里面 .txt .enw .ris .net .bib 这类文件，认不出格式的跳过），
    输出和 bibtex 命令同样的字段，另带 gbt7714（Word 稿的参考文献表用）、source=import、file。同一题名只留一条。"""
    out: list[dict] = []
    seen: set = set()
    for path in _import_files(paths):
        try:
            if os.path.getsize(path) > _IMPORT_MAX_BYTES:
                _log(f"[导入] 跳过（超过 5 MB）：{os.path.basename(path)}")
                continue
            data = open(path, "rb").read()
        except OSError:
            continue
        text = None
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            continue
        fmt, entries = _parse_import_text(text)
        if not fmt:
            continue
        kept = 0
        for e in entries:
            norm = re.sub(r"\W+", "", e["title"]).lower()
            if not norm or norm in seen:
                continue
            seen.add(norm)
            kept += 1
            out.append({
                "title": e["title"], "authors": e["authors"], "year": int(e["year"]) if e["year"] else None,
                "venue": e["venue"] or e["publisher"], "volume": e["volume"], "number": e["number"], "pages": e["pages"],
                "doi": e["doi"], "kind": e["kind"], "abstract": e["abstract"], "keywords": e["keywords"],
                "lang": "zh" if _has_cjk(e["title"]) else "en", "bibtex": _bibtex_of_import(e),
                "bibtex_source": "import", "gbt7714": e.get("gbt7714") or _gbt7714_of(e), "match_label": "good",
                "source": "import", "file": os.path.basename(path)})
        _log(f"[导入] {os.path.basename(path)}：{fmt}，{kept} 条")
    return _unique_bibtex_keys(out)           # 11-16 内测前排查 B10：同一批里撞了引用标识的，后面那篇加编号


# ============================================================
# 顺序编码制重排（11-13）：对话里改稿加、删文献以后，按正文首次出现的先后把 [n] 和参考文献表一起重排
# （实测：编辑助手把三篇新文献追加成 [18]—[20]，正文首次出现成了 1、18、19、2……，回执还说“编号连续”）
# ============================================================

_RENUM_HEAD = re.compile(
    r"(?m)^#+[ \t]*(?:第?[一二三四五六七八九十百\d]+[章节、.．]?|[（(][一二三四五六七八九十\d]+[）)])?[ \t]*"
    r"(?:参考文献|References|REFERENCES)[ \t]*(?:[（(][^）)\n]*[）)])?[ \t]*$")
_RENUM_NEXT = re.compile(r"(?m)^#+[ \t]")
_RENUM_ENTRY = re.compile(r"^([ \t]*(?:[-*+][ \t]+)?)\[(\d+)\]")
# 正文引用 [n]、[n,m]、[n-m]：不认 \[、图片 ![、链接 [1](…)、[1]: 定义；四位数的（[2010-2020]）不是引用；
# 负数、小数（[-1,1]、[0.5,2]）本来就认不上
_RENUM_CITE = re.compile(r"(?<![\\!])\[(\d{1,3}(?:[ \t]*[,，\-–—~～][ \t]*\d{1,3})*)\](?![(:])")
# 行内代码、公式：`…`、$$…$$、$…$；11-16 内测前排查 B11 补上 \(…\)、\[…\]、写在一行里的 \begin{…}…\end{…}（Word 导出也当公式）
_RENUM_SKIP = re.compile(r"`[^`\n]*`|\$\$.*?\$\$|(?<![\\$])\$(?!\$)[^$\n]+?(?<!\\)\$|\\\(.*?\\\)|\\\[.*?\\\]"
                         r"|\\begin\{([A-Za-z]+\*?)\}.*?\\end\{\1\}")
# 单独成行、不写定界符的公式环境（和 md_math_normalize 认的一样），到 \end{同名} 那一行为止
_RENUM_MATH_ENV = re.compile(r"\\begin\{(align|aligned|equation|gather|gathered|multline|eqnarray|alignat|flalign|split"
                             r"|cases|subequations)\*?\}")
# 11-16 内测前排查 B11：方括号里的数是引用还是数值区间，看紧挨着的字（只看同一行，表格只看同一格）。
# 前面是这些词（“取值在[1,3]”“范围为[1, 3]”“置信区间[1,3]”）或后面是这些词（“[1,3]之间”“[1,3]以内”）的 [a,b] 是数值区间
_RENUM_INTERVAL = re.compile(
    r"(?:(?<![A-Za-z])(?i:ci|interval|range)|置信区间|区间|范围|值域|定义域|取值|介于|属于|位于|处于|落在|落入|限定在|限定于|"
    r"限制在|限制于|控制在|映射到|映射至|归一化到|归一化至|缩放到|缩放至|标准化到|标准化至|变换到|变换至|服从|设为|设置为|"
    r"设定为|取为|值为|值是|值在)\s*(?:为|是|在|于|到|至)?\s*$")
_RENUM_INTERVAL_AFTER = re.compile(
    r"\s*(?:之间|之内|以内|范围|区间|内(?![容涵部在])|个(?![别人体性])|次(?![之要])|倍|%|％|分(?![别析类为布开成化])"
    r"|年(?![代份度鉴报])|岁|元(?![素分])|天(?![然气津])|小时|分钟|个月"
    r"|上(?:连续|单调|可导|可微|可积|有界|均匀|服从|取值)|中(?:取值|取整|随机|均匀)"
    r"|的(?:整数|实数|随机数|均匀分布|取值|区间|范围))")
# 公式写法：∈、=、＝ 后面的方括号不是引用（x∈[2,5]、i∈[3]、区间=[1,2]）；区间的并、交、乘（[1,3]∪[5,7]）两边都不是
_RENUM_MATH = re.compile(r"(?:∈|∉|=|＝|∪|∩|×)\s*$")
_RENUM_MATH_AFTER = re.compile(r"\s*(?:∪|∩|×)")
# 只有一个字的线索（“在[1,3]”“[1,3]中”）：前后都有才算数值区间，只有一边的拿不准
_RENUM_NEAR = re.compile(r"(?:在|于|为|取|是|到|至)\s*$")
_RENUM_NEAR_AFTER = re.compile(r"\s*(?:中|上|里)")
# 像引用的：前面是“文献”“研究”“等”这类，后面是“指出”“表明”“的研究”这类
_RENUM_LIKE_CITE = re.compile(r"(?:文献|研究|学者|等人|等|见|参见|详见|参考|参阅|引自|综述|工作|方法|模型|理论|观点|成果|"
                              r"结论|报告|如|例如|比如|诸如|et al\.?)\s*$")
_RENUM_LIKE_CITE_AFTER = re.compile(
    r"\s*(?:等|指出|表明|认为|发现|提出|证明|证实|研究|分析|探讨|讨论|采用|利用|使用|构建|建立|基于|总结|综述|也|均|都|分别|进一步"
    r"|中(?:提出|指出|给出|讨论|研究|分析|采用|使用)|的(?:研究|工作|方法|模型|结论|观点|基础|思路|框架|成果|做法|结果))")
# 表格里整格就是一个方括号的：看这一列的表头和这一行的第一格
_RENUM_HEAD_INTERVAL = re.compile(r"(?i)区间|范围|值|上下限|界限|range|interval|value")
_RENUM_HEAD_CITE = re.compile(r"(?i)文献|来源|出处|引用|研究|reference|source|citation")


def _table_cells(line: str) -> list[str]:
    """Markdown 表格一行的各格（去掉两头的 |，\\| 不算分隔）。"""
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def _bracket_kind(line: str, m: re.Match, header: Optional[list[str]] = None) -> str:
    """一个 [n]、[n,m] 是不是文献引用（11-16 内测前排查 B11）：cite 是；skip 不是（数值区间、公式写法）；unsure 拿不准，
    重排要改到它的数就整篇不动。数学里的区间写 [a,b]；连着引几篇常写 [a-b]、[a~b]，这种碰上区间的词也只算拿不准。
    header：表格的表头各格（这一行在表格里时）。市调编号整理（skills/shared-scripts/survey_numbering.py 的 bracket_kind）、
    Word 导出（tools/docx-cn-engine/md_to_docx.js 的 citeKind）照同一套认，改这里要一起改（对照测试
    web/backend/tests/test_numeric_brackets_precheck_survey_1116.py、test_numeric_brackets_word_1116.py）。"""
    raw = re.findall(r"\d+", m.group(1))
    if any(n.startswith("0") or len(n) > 3 for n in raw):
        return "skip"                                              # [0,1]、[0-9]：文献编号从 1 起；[2010-2020] 是年份
    pair = len(raw) == 2 and not re.search(r"[\-–—~～]", m.group(1))
    lo, hi = 0, len(line)
    if header is not None:                                         # 表格的一行：只看这一格
        bars = [b.start() for b in re.finditer(r"(?<!\\)\|", line)]
        lo = max((b + 1 for b in bars if b < m.start()), default=0)
        hi = min((b for b in bars if b >= m.end()), default=len(line))
        if not line[lo:m.start()].strip() and not line[m.end():hi].strip():
            col = sum(1 for b in bars if b < m.start()) - (1 if line.lstrip().startswith("|") else 0)
            label = (header[col] if 0 <= col < len(header) else "") + " " + _table_cells(line)[0]
            if pair and _RENUM_HEAD_INTERVAL.search(label):
                return "skip"                                      # “取值范围”那一列的 [1,3]
            return "cite" if len(raw) == 1 or _RENUM_HEAD_CITE.search(label) else "unsure"
    # 紧挨着的字：前 12 个、后 8 个，去掉加粗、斜体记号（“**取值在**[1,3]”）
    before = re.sub(r"[*_]", "", line[max(lo, m.start() - 12):m.start()])
    after = re.sub(r"[*_]", "", line[m.end():min(hi, m.end() + 8)])
    if _RENUM_MATH.search(before) or _RENUM_MATH_AFTER.match(after):
        return "skip"
    if len(raw) != 2:
        return "cite"                    # 一个数（“适用范围[3]”也是引用）、三个以上的数（[1,3,5]、[2-4,7]）都不是区间
    like_cite = bool(_RENUM_LIKE_CITE.search(before) or _RENUM_LIKE_CITE_AFTER.match(after))
    near_before, near_after = bool(_RENUM_NEAR.search(before)), bool(_RENUM_NEAR_AFTER.match(after))
    if _RENUM_INTERVAL.search(before) or _RENUM_INTERVAL_AFTER.match(after) or (near_before and near_after):
        return "skip" if pair and not like_cite else "unsure"
    if near_before or near_after:
        return "cite" if like_cite or not pair else "unsure"
    return "cite"


def _cite_spans(text: str, unsure: Optional[list] = None) -> list[tuple[int, int, list[int]]]:
    """正文里的 [n] 引用：[(起点, 终点, 编号)]；跳过代码、公式（$$…$$、$…$、\\(…\\)、\\[…\\]、单独成行的 \\begin{equation}
    这类）和数值区间（认法见 _bracket_kind）。拿不准是不是引用的不算；给了 unsure 就把（起点, 终点, 编号, 原文, 上下文）记进去。"""
    found, fence, display, header, offset = [], False, "", None, 0
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            fence = not fence
        elif fence:
            pass
        elif display == "$$":
            display = "$$" if stripped.count("$$") % 2 == 0 else ""
        elif display:                                              # \[ … \]、\begin{…} … \end{…}
            display = "" if display in stripped else display
        elif stripped.count("$$") % 2:
            display = "$$"
        elif stripped.startswith("\\[") and "\\]" not in stripped:
            display = "\\]"
        elif _RENUM_MATH_ENV.match(stripped) and "\\end{" not in stripped:
            display = "\\end{" + _RENUM_MATH_ENV.match(stripped).group(1)
        else:
            skip = [(m.start(), m.end()) for m in _RENUM_SKIP.finditer(line)]
            for m in _RENUM_CITE.finditer(line):
                if any(a <= m.start() < b for a, b in skip):
                    continue
                kind = _bracket_kind(line, m, header if stripped.startswith("|") else None)
                if kind == "skip":
                    continue
                numbers: list[int] = []
                for part in re.split(r"[ \t]*[,，][ \t]*", m.group(1)):
                    bounds = [int(x) for x in re.split(r"[ \t]*[\-–—~～][ \t]*", part) if x.strip()]
                    numbers += (range(bounds[0], bounds[1] + 1)
                                if len(bounds) == 2 and bounds[0] <= bounds[1] <= bounds[0] + 50 else bounds)
                if kind == "cite":
                    found.append((offset + m.start(), offset + m.end(), numbers))
                elif unsure is not None:                           # 上下文只取到这一句：给人看是哪一处
                    near = (re.split(r"[。！？；;!?]", line[max(0, m.start() - 12):m.start()])[-1] + m.group(0)
                            + re.split(r"[。！？；;!?，,]", line[m.end():m.end() + 8])[0])
                    unsure.append((offset + m.start(), offset + m.end(), numbers, m.group(0), near.strip()))
        # 表格的第一行是表头，下面连着的 | 开头的行按它认列
        header = (header or _table_cells(line)) if stripped.startswith("|") and not fence and not display else None
        offset += len(line) + 1
    return found


def _cite_text(numbers: list[int], original: str) -> str:
    """新编号写回去：从小到大，连着三个以上写成 n-m；逗号、连接号照原来用的。"""
    comma = "，" if "，" in original else ","
    dash = next((c for c in "-–—~～" if c in original), "-")
    ids, out, i = sorted(set(numbers)), [], 0
    while i < len(ids):
        j = i
        while j + 1 < len(ids) and ids[j + 1] == ids[j] + 1:
            j += 1
        out.append(f"{ids[i]}{dash}{ids[j]}" if j - i >= 2 else comma.join(str(x) for x in ids[i:j + 1]))
        i = j + 1
    return "[" + comma.join(out) + "]"


def _reference_section(text: str):
    """（参考文献一节之前、这一节按行、各条目开头的行号、这一节之后）；没有参考文献一节返回 None。"""
    heads = list(_RENUM_HEAD.finditer(text))
    if not heads:
        return None
    head = heads[-1]
    nxt = _RENUM_NEXT.search(text, head.end())
    end = nxt.start() if nxt else len(text)
    lines = text[head.start():end].split("\n")
    return text[:head.start()], lines, [i for i, line in enumerate(lines) if i and _RENUM_ENTRY.match(line)], text[end:]


def reference_entries(text: str) -> list[str]:
    """参考文献表里 [n] 开头的各条（连编号、续行，去掉首尾空白）：后台拿改前改后比，看这次动没动参考文献表。"""
    parts = _reference_section(text.replace("\r\n", "\n"))
    if not parts:
        return []
    _before, lines, starts, _after = parts
    return ["\n".join(lines[a:b]).strip() for a, b in zip(starts, starts[1:] + [len(lines)])]


def renumber_references(text: str) -> dict:
    """按正文首次出现的先后重排顺序编码（只认换行是 \\n 的文本）。

    返回 text（重排后的全文）、changed、entries（表里几条）、mapping（变了的 旧号→新号）、order（正文首次出现的旧号）、
    uncited（表里有、正文没引用的旧号，排到最后）；有 error 时什么都没改：没有参考文献一节、正文引用了表里没有的编号、
    表里同一编号出现两次、拿不准是引用还是数值区间的方括号重排要改到（11-16）。参考文献一节之后的附录里的引用接着正文算。"""
    parts = _reference_section(text)
    if not parts:
        return {"error": "没找到“参考文献”一节（标题写成“## 参考文献”）", "text": text, "changed": False}
    before, lines, starts, after = parts
    result = {"text": text, "changed": False, "entries": len(starts), "mapping": {}, "order": [], "uncited": []}
    if not starts:
        return result
    chunks = [lines[a:b] for a, b in zip(starts, starts[1:] + [len(lines)])]
    bodies, gaps = [], []
    for chunk in chunks:
        k = len(chunk)
        while k > 1 and not chunk[k - 1].strip():
            k -= 1
        bodies.append(chunk[:k])
        gaps.append(chunk[k:])
    old = [int(_RENUM_ENTRY.match(body[0]).group(2)) for body in bodies]
    duplicates = sorted({n for n in old if old.count(n) > 1})
    if duplicates:
        return {**result, "error": "参考文献表里同一编号出现了两次：" + "、".join(f"[{n}]" for n in duplicates)}
    unsure: list = []
    spans = (_cite_spans(before, unsure), _cite_spans(after, unsure))
    order: list[int] = []
    for group in spans:
        for _a, _b, numbers in group:
            order += [n for n in numbers if n not in order]
    dangling = [n for n in order if n not in old]
    if dangling:
        return {**result, "order": order,
                "error": "正文引用了参考文献表里没有的编号：" + "、".join(f"[{n}]" for n in dangling)
                         + "（先补上这条文献或改掉引用，再重排）"}
    uncited = [n for n in old if n not in order]
    mapping = {n: i for i, n in enumerate(order + uncited, start=1)}
    result.update(order=order, uncited=uncited, mapping={str(n): new for n, new in mapping.items() if n != new})
    if [mapping[n] for n in old] == old == list(range(1, len(old) + 1)):
        return result                                        # 顺序对、也不跳号（删了一篇留下的空号要补齐）
    # 11-16 内测前排查 B11：拿不准是引用还是数值区间的方括号（“研究[1,3]之间”“取[2,3]较好”），重排要改到它的数就整篇不动
    moved = [u for u in unsure if any(mapping.get(n, n) != n for n in u[2])]
    if moved:
        cite, near = moved[0][3], moved[0][4]
        return {**result, "mapping": {}, "error": f"拿不准正文“{near}”里的 {cite} 是文献引用还是数值区间：是引用就写成"
                                                  f"“文献{cite}”这样，是数值区间就写进公式 ${cite}$，改好再重排"}

    def rewrite(part: str, cites: list) -> str:
        pieces, last = [], 0
        for a, b, numbers in cites:
            new = [mapping[n] for n in numbers]
            pieces += [part[last:a], part[a:b] if new == numbers else _cite_text(new, part[a + 1:b - 1])]
            last = b
        return "".join(pieces) + part[last:]

    out = list(lines[:starts[0]])
    ranked = sorted(range(len(bodies)), key=lambda k: mapping[old[k]])
    for pos, k in enumerate(ranked):
        body = list(bodies[k])
        m = _RENUM_ENTRY.match(body[0])
        body[0] = f"{m.group(1)}[{mapping[old[k]]}]" + body[0][m.end():]
        out += body + (gaps[-1] if pos == len(ranked) - 1 else gaps[0])
    return {**result, "changed": True,
            "text": rewrite(before, spans[0]) + "\n".join(out) + rewrite(after, spans[1])}


def _renumber_file(path: str, check: bool = False) -> int:
    """renumber 命令：改写文件（换行、BOM 照原样）；--check 只核不改，没按顺序就退出码 1。"""
    if os.path.splitext(path)[1].lower() == ".tex":
        _log("[重排] LaTeX 稿的编号由文献样式按引用先后自动排，不用重排")
        print(json.dumps({"file": path, "changed": False}, ensure_ascii=False))
        return 0
    try:
        raw = open(path, "rb").read()
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        _log(f"[重排] 读不了 {path}：{type(exc).__name__}（要 UTF-8 的 Markdown 稿）")
        return 2
    crlf = text.count("\r\n") * 2 > text.count("\n")
    result = renumber_references(text.replace("\r\n", "\n"))
    report = {"file": path, **{k: v for k, v in result.items() if k != "text"}}
    if result.get("error"):
        _log("[重排] " + result["error"] + "；文件没改")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2 if not result.get("entries") and "没找到" in result["error"] else 1
    if not result["entries"]:
        _log("[重排] “参考文献”一节里没有 [n] 开头的条目：不是顺序编码制，不用重排")
    elif result["changed"] and check:
        _log("[重排] 编号没按正文首次出现的先后：现在首次出现的是 "
             + "、".join(f"[{n}]" for n in result["order"][:15]) + "；去掉 --check 再跑就会重排")
    elif result["changed"]:
        new = result["text"].replace("\n", "\r\n") if crlf else result["text"]
        with open(path, "wb") as stream:
            stream.write((b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"") + new.encode("utf-8"))
        moved = "、".join(f"[{a}]→[{b}]" for a, b in list(result["mapping"].items())[:6])
        _log(f"[重排] 按正文首次出现的先后重排了 {len(result['mapping'])} 个编号（{moved}"
             f"{'……' if len(result['mapping']) > 6 else ''}），参考文献表跟着调了序")
    else:
        _log("[重排] 编号已经按正文首次出现的先后排好，没改")
    if result.get("uncited"):
        _log("[重排] 参考文献表里有、正文没引用：" + "、".join(f"[{result['mapping'].get(str(n), n)}]" for n in result["uncited"])
             + "（排在最后；删掉，或在正文里用上）")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if check and result["changed"] else 0


# ============================================================
# CLI 入口
# ============================================================

_SCOUT = ("crossref","openalex","dblp","semantic_scholar","arxiv","aminer")


def scout_provider(name,query,limit):
    """One public catalogue per isolated process. No paid fallback, no full-text download."""
    _FAILURES.clear()
    if name not in _SCOUT or not query.strip() or not 1<=limit<=20:
        raise ValueError("Invalid catalogue request.")
    if os.environ.get("MATHAGENT_OFFLINE","").strip().lower() in {"1","true","yes","on"}:
        return {"items":[],"status":"offline"}
    if name=="aminer" and not _AMINER_API_KEY:
        return {"items":[],"status":"unconfigured"}
    try:
        if name=="arxiv":
            import arxiv_fetch
            from xml.etree import ElementTree as ET
            xml=_http_get(arxiv_fetch._api_url("all:"+query,limit,0))
            rows=[] if not xml else [arxiv_fetch._parse_entry(e) for e in
                                     ET.fromstring(xml).findall("{http://www.w3.org/2005/Atom}entry")]
            if any(r.get("title","").lower()=="error" for r in rows):
                return {"status":"feed_error","items":[]}
            for row in rows:
                row["year"]=row.get("published","")[:4]
                row["arxiv_id"]=row.get("id","")
                row["source"]="arxiv"
        else:
            fn={"crossref":crossref_search,"openalex":openalex_search,"dblp":dblp_search,
                "semantic_scholar":semantic_scholar_search,"aminer":_aminer_free_search}[name]
            rows=fn(query,limit)
        code=_FAILURES[0][1] if _FAILURES else None
        status=("ok" if rows else "empty" if code is None else
                "unavailable" if code==0 else "http_"+str(code))
        return {"items":[{k:r[k] for k in ("title","authors","year","doi","arxiv_id","venue","source")
                          if k in r} for r in rows[:limit] if r.get("title")],"status":status}
    except Exception as exc:
        return {"items":[],"status":"unavailable","error_type":type(exc).__name__}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="学术文献搜索与 BibTeX 获取工具（Semantic Scholar + CrossRef + DBLP + OpenAlex；中文检索词先查中文来源）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python scholar_fetch.py search "transformer attention mechanism" --max 5
  python scholar_fetch.py bibtex "attention is all you need" --max 3
  python scholar_fetch.py bibtex-doi "10.1145/3292500.3330919"
  python scholar_fetch.py bibtex-id "ARXIV:2301.07041"
        """,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    sp_scout = subparsers.add_parser("scout-source",help="Fetch metadata from one approved catalogue for a dual search.")
    sp_scout.add_argument("provider",choices=_SCOUT)
    sp_scout.add_argument("--term",required=True)
    sp_scout.add_argument("--max",type=int,default=5)

    # search: 搜索论文（返回元数据，不含 BibTeX）
    sp_search = subparsers.add_parser("search", help="搜索论文（返回元数据）")
    sp_search.add_argument("query", help="搜索关键词或论文标题")
    sp_search.add_argument("--max", type=int, default=5, help="最大结果数（默认 5）")
    
    # bibtex: 搜索论文并获取 BibTeX
    sp_bib = subparsers.add_parser("bibtex", help="搜索论文并获取 BibTeX（三级 fallback）")
    sp_bib.add_argument("query", help="搜索关键词或论文标题")
    sp_bib.add_argument("--max", type=int, default=5, help="最大结果数（默认 5）")
    
    # bibtex-doi: 通过 DOI 获取 BibTeX
    sp_doi = subparsers.add_parser("bibtex-doi", help="通过 DOI 获取 BibTeX")
    sp_doi.add_argument("doi", help="DOI 标识符，如 10.1145/3292500.3330919")
    
    # bibtex-id: 通过 Semantic Scholar / ArXiv / DBLP ID 获取 BibTeX
    sp_id = subparsers.add_parser("bibtex-id", help="通过论文 ID 获取 BibTeX")
    sp_id.add_argument("paper_id", help="论文 ID（S2 ID / DOI:xxx / ARXIV:xxx / DBLP:xxx）")

    # import: 作者从知网、万方、维普导出的题录 → 和 bibtex 命令同样的 JSON（另带 gbt7714），不联网
    sp_imp = subparsers.add_parser(
        "import", help="读作者导出的题录（EndNote、RefWorks、NoteExpress、RIS、BibTeX、GB/T 7714 文本；给文件夹就看里面的文件）")
    sp_imp.add_argument("paths", nargs="+", help="题录文件或文件夹，如 user_data")

    # renumber: 顺序编码制的 Markdown 稿，按正文首次出现的先后重排 [n] 和参考文献表（不联网）
    sp_ren = subparsers.add_parser("renumber", help="顺序编码制的 Markdown 稿：按正文首次出现的先后重排 [n] 编号和参考文献表")
    sp_ren.add_argument("file", help="论文主稿，如 COURSE_PAPER.md")
    sp_ren.add_argument("--check", action="store_true", help="只检查、不改文件")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    _FAILURES.clear()
    
    if args.command == "scout-source":
        print(json.dumps(scout_provider(args.provider,args.term,args.max),ensure_ascii=False))
        return 0

    if args.command == "search":
        if _has_cjk(args.query):
            # 中文检索词：和 bibtex 命令一样先查中文来源（11-13 以前这里不分中英文都先问 Semantic Scholar）
            results = chinese_search(args.query, max_results=args.max)
        else:
            results = semantic_scholar_search(args.query, max_results=args.max)
        if not results and not _has_cjk(args.query):
            # fallback to DBLP
            results = dblp_search(args.query, max_results=args.max)
        if not results:
            # 兜底 OpenAlex（人文社科/多语种/中文覆盖最广，防"搜不到→编造"）
            results = openalex_search(args.query, max_results=args.max)
        if not results and not _has_cjk(args.query):
            # 最后再兜底 CrossRef（各学科都收、很少限流；bibtex 命令本来就走它）：10-22 实测课程论文，Semantic Scholar 和
            # OpenAlex 一起 429、DBLP 只收计算机方向，search 全是空结果，AI 换 bibtex 命令才查到
            results = crossref_search(args.query, max_results=args.max)
        for paper in results:
            paper["lang"] = "zh" if _has_cjk(paper.get("title")) else "en"
        print(json.dumps(results, ensure_ascii=False, indent=2))
        _report_failures(len(results))
        return 0
    
    elif args.command == "import":
        results = import_references(args.paths)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        zh = sum(1 for r in results if r["lang"] == "zh")
        _log(f"[导入] 共 {len(results)} 条（中文 {zh} 条）" if results else
             "[导入] 没认出题录：知网检索结果里勾选文献，点“导出与分析 → 导出文献”，选 EndNote 或 NoteExpress（带摘要），"
             "导出的 txt 传进项目再试")
        return 0

    elif args.command == "renumber":
        return _renumber_file(args.file, check=args.check)

    elif args.command == "bibtex":
        results = fetch_bibtex(args.query, max_results=args.max)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        _report_failures(len(results))
        return 0
    
    elif args.command == "bibtex-doi":
        result = fetch_bibtex_by_doi(args.doi)
        if result:
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        else:
            print(json.dumps({"error": "No BibTeX found for the requested DOI"}))
            return 1
    
    elif args.command == "bibtex-id":
        paper = semantic_scholar_by_id(args.paper_id)
        if not paper:
            print(json.dumps({"error": "Requested paper not found"}))
            return 1
        
        # 获取 BibTeX
        bibtex = None
        bib_source = "auto"
        
        if paper.get("dblp_id"):
            bibtex = dblp_bibtex(paper["dblp_id"])
            if bibtex:
                bib_source = "dblp"
        
        if not bibtex and paper.get("doi"):
            bibtex = crossref_bibtex_by_doi(paper["doi"])
            if bibtex:
                bib_source = "crossref"
        
        if not bibtex:
            bibtex = _generate_bibtex_from_metadata(paper)
            bib_source = "auto"
        
        paper["bibtex"] = bibtex
        paper["bibtex_source"] = bib_source
        print(json.dumps(paper, ensure_ascii=False, indent=2))
        return 0
    
    return 1


if __name__ == "__main__":
    sys.exit(main())
