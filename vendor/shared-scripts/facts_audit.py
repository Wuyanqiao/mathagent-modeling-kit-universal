# -*- coding: utf-8 -*-
"""题面参数保真度审计 — comp-prob-analysis 与 comp-code 阶段共用。

设计目标：
  1. 防 AI 虚构：从 user_data/*_extracted.txt（OCR 原文）自动抽数字 vs PROBLEM_FACTS.json 集合比对
  2. 防 OCR 篡改：_meta.source_files[].sha256 必须与文件实际 sha256 一致
  3. 防漏字段：JSON Schema 必填字段校验
  4. 防派生值错：unit_conversions 段按 factor 自动验算
  5. 防图脚本硬编码：扫 figures/*.py 多元素数字数组
  6. 防跨子问题污染：sub_problems 段 + given_fields 字段隔离
  7. 防代码裸数字：扫 code/*.py 与 facts 数字集合差集

调用方式：
  python _utils/facts_audit.py                 # 默认模式：full audit
  python _utils/facts_audit.py --stage prob    # 只跑 OCR 比对（comp-prob-analysis 阶段）
  python _utils/facts_audit.py --stage code    # 完整审计（comp-code 阶段）

退出码：
  0 = 通过
  1 = 有 ⛔ 拒绝项（致命）
  2 = 只有 ⚠ 警告项（非致命）
"""
from __future__ import annotations
import sys
import ast
import os
import re
import json
import hashlib
import argparse
import math
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_source_scope import active_sources, strip_comments
from claim_code_check import _code_only


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# ----- 通用工具 -----


def _write_report_atomically(path: Path, text: str) -> None:
    """报告落档必须是原子的。

    ⛔ 原来是 path.write_text(...)：先把文件截断再写。用户点「停止」、预算到点或
    客户端退出时整个进程树被杀，就会在磁盘上留下半个字符结尾的 AUDIT_REPORT.md。
    这种字节没人会再覆盖（除非这个技能重跑一遍），下游任何按文本读取它的地方都
    会一直失败。先写同目录临时文件再 os.replace，读者只会看到旧版或新版。
    """
    # 临时文件必须同目录（os.replace 不能跨盘），并且用点开头：万一这一步也被杀
    # 掉，留下的残片对工作区扫描是隐藏文件，不会冒充成一份产出。
    tmp = path.with_name('.' + path.name + f'.tmp{os.getpid()}')
    try:
        with open(tmp, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


# 数字 regex：数字后允许跟字母（单位 km/s/min/kn 等），但禁止跟点或数字（避免抓章节号 1.2.3）
# ⛔ 左边界只排除 ASCII 字母/数字/下划线/点：Python 的 \w 含汉字，旧写法 (?<![\w.]) 让
#    「截止3600s」「以上50米」「载重25kg」这类紧贴汉字的数字一个都抽不出来，
#    正确登记的题设参数因此被判「疑似 AI 虚构」。
#    第二个断言挡掉 utf-8 / float-32 这类"字母-数字"标识里的数字，但保留 10-20 这种区间的 20。
NUM_RE = re.compile(r'(?<![A-Za-z0-9_.])(?<![A-Za-z_][-−])([-+−]?(?:\d+\.\d+|\d+)(?:[eE][-+]?\d+)?)(?![.\d]|[eE][-+]?\d)')
_THOUSANDS_RE = re.compile(r'(?<![A-Za-z0-9_.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?)(?![\d,])')
_PERCENT_RE = re.compile(r'(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?)\s*(?:%|％|\\%)')
# a×10^b 的各种写法：2×10^7、2\times 10^{7}、2 x 10^-3、2*10**7
_SCI_RE = re.compile(
    r'(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?)\s*(?:×|\\times|\*|x|X)\s*10\s*(?:\^|\*\*)\s*\{?\s*([-−+]?\d+)\s*\}?')
_CN_UNIT_RE = re.compile(r'(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?)\s*(万|亿)')
_CN_DIGITS = {'零': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5,
              '六': 6, '七': 7, '八': 8, '九': 9}
_CN_NUM_RE = re.compile(r'[零一二两三四五六七八九十]{1,4}')

# 数字白名单：常用辅助常数，不参与"虚构"判定
WHITELIST = {0, 1, 2, 3, 4, 5, 10, 100, 1000, 60, 24, 0.5, 1.5, -1}


def compute_source_hash(file_path) -> str:
    """计算文件 sha256，作为防篡改证据。"""
    p = Path(file_path)
    if not p.is_file():
        return ''
    with p.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def _cn_numeral(s: str):
    """一 / 十二 / 二十 / 九十九 → int；不是规整的中文数字返回 None。"""
    if '十' not in s:
        return _CN_DIGITS.get(s) if len(s) == 1 else None
    head, _, tail = s.partition('十')
    if len(head) > 1 or len(tail) > 1 or '十' in tail:
        return None
    tens = _CN_DIGITS.get(head, None) if head else 1
    ones = _CN_DIGITS.get(tail, None) if tail else 0
    if tens is None or ones is None:
        return None
    return tens * 10 + ones


def extract_numbers_from_text(text: str) -> set:
    """从纯文本抽数字集合（同一个量的常见写法都记进来，只会减少误判"虚构"）。"""
    nums = set()

    def add(v):
        try:
            nums.add(round(float(v), 4))
        except (TypeError, ValueError, OverflowError):
            pass

    for m in NUM_RE.finditer(text):
        add(m.group(1).replace("−", "-"))
    for m in _THOUSANDS_RE.finditer(text):       # 3,600 → 3600
        add(m.group(1).replace(',', ''))
    for m in _PERCENT_RE.finditer(text):         # 95% → 也记 0.95
        add(float(m.group(1)) / 100)
    for m in _SCI_RE.finditer(text):             # 2×10^7 → 20000000
        try:
            add(float(m.group(1)) * 10 ** int(m.group(2).replace("−", "-")))
        except (ValueError, OverflowError):
            pass
    for m in _CN_UNIT_RE.finditer(text):         # 3.6万 → 36000
        add(float(m.group(1)) * (1e4 if m.group(2) == '万' else 1e8))
    for m in _CN_NUM_RE.finditer(text):          # 三艘 / 十二个 → 3 / 12
        v = _cn_numeral(m.group(0))
        if v is not None:
            add(v)
    return nums


# 只是"像数字"的字符串也要纳入比对：虚构的概率写成 "0.99" 曾完全绕过检查。
_NUMERIC_STRING_RE = re.compile(
    r'\s*([-+−]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*(?:%|％|[A-Za-z/²³°]{0,8}|[一-鿿]{0,2})\s*')


def _is_derived_key(k: str) -> bool:
    # 手册 14.3：换算来的派生值标 *_derived / si_value，由 validate_derivations 验算，
    # 不应拿去和原文比"是否出现过"（原文里本来就没有换算后的数）。
    return k == 'si_value' or k.endswith('_derived') or k == 'derived_formulas'


def extract_numbers_from_facts(facts: dict, *, include_derived: bool = True) -> set:
    """从 facts 嵌套结构里递归抽数值字段。跳过元信息字段如 source/sha256/raw_quote。"""
    SKIP_KEYS = {'source', 'raw_quote', 'machine_check', 'factor', 'sha256', 'path', 'note'}
    nums = set()
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k.startswith('_') or k in SKIP_KEYS:
                    continue
                if not include_derived and isinstance(k, str) and _is_derived_key(k):
                    continue
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, bool):
            return
        elif isinstance(o, (int, float)):
            try:
                nums.add(round(float(o), 4))
            except (TypeError, ValueError):
                pass
        elif isinstance(o, str):
            m = _NUMERIC_STRING_RE.fullmatch(o)
            if m:
                try:
                    v = float(m.group(1).replace('−', '-'))
                    nums.add(round(v, 4))
                    if o.strip().endswith(('%', '％')):
                        nums.add(round(v / 100, 4))
                except ValueError:
                    pass
    walk(facts)
    return nums


def _collect_result_numbers(o, out: set):
    """递归收集结果 JSON 里所有数值：round(4) 原值 +（极小值）科学计数法尾数多精度。
    尾数处理救『正文写 7.01×10^{-8}，源里存 7.0089e-08』这类合法四舍五入——正则从正文抽出的
    是尾数 7.01，而源是全精度科学计数法，普通容差因量级差太大匹配不上，故额外把小值归一到
    [1,10) 记尾数（多精度 round(2/3/4)）。宁可放宽也不误伤真实值（与全套审计同一哲学）。"""
    if isinstance(o, bool):
        return
    if isinstance(o, dict):
        for v in o.values():
            _collect_result_numbers(v, out)
    elif isinstance(o, list):
        for v in o:
            _collect_result_numbers(v, out)
    elif isinstance(o, (int, float)):
        try:
            f = float(o)
        except (TypeError, ValueError):
            return
        out.add(round(f, 4))
        if f != 0 and abs(f) < 1e-2:            # 科学计数法小值：额外记尾数（归一到 [1,10)）
            m = abs(f)
            while m < 1:
                m *= 10
            while m >= 10:
                m /= 10
            for p in (2, 3, 4):
                out.add(round(m, p))


def _result_source_paths(results_path='results.json'):
    """Return existing authoritative result files in stable priority order."""
    candidates = []
    rp = Path(results_path)
    if rp.is_file():
        candidates.append(rp)
    result_dir = rp if rp.is_dir() else rp.parent / 'results'
    candidates.extend(sorted(result_dir.glob('*.json')))
    fig = rp.parent / 'figures'
    candidates.extend([fig / 'all_results.json', fig / 'results.json'])
    if fig.is_dir():
        candidates.extend(sorted(fig.glob('problem_*_results.json')))
    result = []
    seen = set()
    for path in candidates:
        if not path.is_file():
            continue
        try:
            key = path.resolve()
        except Exception:
            key = path
        if key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result


def _load_result_objects(results_path='results.json'):
    """Load authoritative JSON objects without requiring the legacy root name."""
    loaded = []
    for path in _result_source_paths(results_path):
        try:
            loaded.append((path, json.loads(path.read_text(encoding='utf-8-sig'))))
        except Exception:
            continue
    return loaded


def _load_results_sources(results_path='results.json'):
    """统一加载所有权威结果 JSON，返回 (拼接 JSON 字符串, 数字集合)。

    数据源顺序：根 results.json + results/*.json + figures/all_results.json + figures/results.json
    + 所有 figures/problem_*_results.json（逐问题全精度真值）。

    ⛔ 关键：字面匹配(用返回的字符串)与容差匹配(用返回的数字集合)必须共用这同一批数据源——
    否则会出现『全精度值只进了字面匹配、却进不了容差匹配』→ 正文四舍五入值被误判为编造 → HARD FAIL 空转。
    只加载一次并去重（按 resolve 后的真实路径），供调用方在循环外复用，避免逐数字重复读盘。"""
    results_str = ''
    num_set = set()
    for _path, obj in _load_result_objects(results_path):
        results_str += json.dumps(obj, ensure_ascii=False)
        _collect_result_numbers(obj, num_set)
    return results_str, num_set


# ----- 审计模块 -----

def audit_meta(facts: dict) -> list:
    """元信息完整性检查。"""
    fails = []
    meta = facts.get('_meta', {})
    for k in ('problem_id', 'source_files'):
        if k not in meta:
            fails.append(f'⛔ _meta 缺必填字段: {k}')
    # Word 题面没有页码；不要为了过检查照抄模板里的 [1..7]。
    if 'source_pages' not in meta:
        fails.append('⚠ _meta 缺 source_pages（PDF 题面写实际页码；Word/纯文本题面写 [] 即可）')
    if 'source_files' in meta:
        if not isinstance(meta['source_files'], list) or not meta['source_files']:
            fails.append('⛔ _meta.source_files 必须是非空列表（指向 user_data/*_extracted.txt）')
        else:
            for i, s in enumerate(meta['source_files']):
                if not s.get('path'):
                    fails.append(f'⛔ _meta.source_files[{i}] 缺 path')
                if not s.get('sha256'):
                    fails.append(f'⛔ _meta.source_files[{i}] 缺 sha256')
    # rules 段必填
    for r in facts.get('rules', []):
        rid = r.get('id', '?')
        if not r.get('machine_check'):
            fails.append(f'⚠ rule {rid} 缺 machine_check')
        if not r.get('source'):
            fails.append(f'⚠ rule {rid} 缺 source')
    return fails


def validate_schema(facts: dict) -> list:
    """JSON Schema 必填字段强校验。"""
    fails = []
    for i, w in enumerate(facts.get('weapons', [])):
        if not w.get('id'):
            fails.append(f'⚠ weapons[{i}] 缺 id')
        for j, t in enumerate(w.get('targets', [])):
            for pk in ('target_type', 'p_detect', 'p_hit', 'p_damage'):
                if pk not in t:
                    fails.append(f'⚠ weapons[{i}].targets[{j}] 缺 {pk}')
    return fails


_FACTOR_SIDE_RE = re.compile(r'^\s*([-+]?[\d.]+(?:\s*[/*]\s*[\d.]+)*)\s*(.*?)\s*$')


def _eval_arith(expr: str):
    """只算 数字 与 * / 组成的表达式，如 1852/3600、1/3.6；其余返回 None。"""
    parts = re.split(r'\s*([*/])\s*', expr.strip())
    try:
        value = float(parts[0])
        for op, operand in zip(parts[1::2], parts[2::2]):
            value = value * float(operand) if op == '*' else value / float(operand)
        return value
    except (ValueError, ZeroDivisionError, IndexError):
        return None


def _unit_key(u: str) -> str:
    return re.sub(r'[\s()（）]', '', u or '').lower()


def validate_derivations(facts: dict) -> list:
    """按 factor 验算 unit_conversions 派生值。

    factor 写成 "1 kn = 0.5144 m/s" / "1kn=1852/3600 m/s" / "1 m/s = 3.6 km/h" 均可；
    按 raw 的单位判断换算方向，容差随 si_value 的小数位走（写 21.61 就允许 ±0.005）。
    只有 raw 与 factor 都能无歧义解析、两个方向都对不上时才判致命。
    """
    fails = []
    for conv in facts.get('unit_conversions', []):
        raw = conv.get('raw')
        si_value = conv.get('si_value')
        factor = conv.get('factor', '')
        if not (raw and si_value is not None and factor) or '=' not in str(factor):
            continue
        m_raw = re.match(r'\s*([-+]?\d+(?:\.\d+)?)\s*(.*)$', str(raw))
        lhs, rhs = str(factor).split('=', 1)
        m_l, m_r = _FACTOR_SIDE_RE.match(lhs), _FACTOR_SIDE_RE.match(rhs)
        if not (m_raw and m_l and m_r):
            continue
        a, b = _eval_arith(m_l.group(1)), _eval_arith(m_r.group(1))
        try:
            x, target = float(m_raw.group(1)), float(si_value)
        except (TypeError, ValueError):
            continue
        if a in (None, 0) or b in (None, 0):
            continue
        forward, inverse = x * b / a, x * a / b
        decimals = len(str(si_value).split('.')[1]) if '.' in str(si_value) else 0
        # 舍入容差 + 0.05% 相对容差：0.5144 与 1852/3600 这种截断因子的差（约 1e-4）不判错，
        # 真正的错因子/错原值（差几个百分点以上）照样拦下。
        tol = max(0.5 * 10 ** (-decimals), abs(target) * 5e-4) + 1e-12
        raw_unit, u_l, u_r = _unit_key(m_raw.group(2)), _unit_key(m_l.group(2)), _unit_key(m_r.group(2))
        if raw_unit and raw_unit == u_r and raw_unit != u_l:
            candidates = [inverse]
        elif raw_unit and raw_unit == u_l:
            candidates = [forward]
        else:
            candidates = [forward, inverse]
        if not any(abs(c - target) <= tol for c in candidates):
            expected = candidates[0]
            fails.append(f'⛔ unit_conversion 验算失败: {raw} 按 ({factor}) 换算应为 {expected:.6g}, '
                         f'但 si_value={si_value}')
    return fails


_ATTACHMENT_TEXT_SUFFIXES = {'.csv', '.tsv', '.txt', '.md', '.json', '.dat'}
_ATTACHMENT_MAX_BYTES = 60 * 1024 * 1024


_PLACE_ATTACHMENT_SUFFIXES = {'.csv', '.tsv', '.txt', '.md', '.json', '.dat', '.xlsx', '.xlsm', '.xls', '.docx'}
_PLACE_SCAN_LIMIT = 50_000
_PLACE_FILE_CAP = 5_000


def _computer_places() -> list:
    """电脑访问开着时用户电脑上的数据位置（[{path, kind}]）。跑步骤时从环境变量 MH_COMPUTER_ACCESS 读；
    后台另起进程跑检查时读工作区的 .mh/computer_access.json。只用来找附件，不放宽任何写入。"""
    raw = os.environ.get('MH_COMPUTER_ACCESS') or ''
    if not raw:
        try:
            raw = Path('.mh', 'computer_access.json').read_text(encoding='utf-8')
        except OSError:
            return []
    try:
        policy = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(policy, dict) or policy.get('enabled') is not True:
        return []
    return [p for p in policy.get('places') or []
            if isinstance(p, dict) and isinstance(p.get('path'), str) and p.get('kind') in ('dir', 'file')]


def _place_attachment_files() -> list:
    """电脑上数据位置里可能被 source 点名的附件（表格、文本、Word）。几十 G 的图片文件夹只看前 5 万项。"""
    out, seen = [], 0
    for place in _computer_places():
        root = Path(place['path'])
        if place['kind'] == 'file':
            if root.suffix.lower() in _PLACE_ATTACHMENT_SUFFIXES:
                out.append(root)
            continue
        try:
            for cur, dirs, names in os.walk(root):
                dirs[:] = [d for d in dirs if not d.startswith('.')]
                seen += len(names)
                for name in names:
                    if not name.startswith('.') and os.path.splitext(name)[1].lower() in _PLACE_ATTACHMENT_SUFFIXES:
                        out.append(Path(cur) / name)
                        if len(out) >= _PLACE_FILE_CAP:
                            return out
                if seen > _PLACE_SCAN_LIMIT:
                    break
        except OSError:
            continue
    return out


def _user_data_files(root='user_data') -> list:
    roots = [Path('data'), Path('user_data')] if root in (None, 'user_data', 'data') else [Path(root)]
    files = []
    seen = set()
    for base in roots:
        if base.is_dir():
            for p in base.rglob('*'):
                try:
                    rp = str(p.resolve())
                    if p.is_file() and not p.name.startswith('.') and rp not in seen:
                        seen.add(rp)
                        files.append(p)
                except OSError:
                    continue
    if root in (None, 'user_data', 'data'):
        # 电脑访问（用户 2026-10-13）：附件可以留在用户电脑上的数据位置（就地读、不进 data/user_data）
        for p in _place_attachment_files():
            rp = str(p.resolve())
            if rp not in seen:
                seen.add(rp)
                files.append(p)
    return files


def _named_attachments(source, files) -> list:
    """条目 source 字段点名的 user_data 附件（按文件名，或至少 2 个字的主名）。"""
    texts = [source] if isinstance(source, str) else [s for s in source if isinstance(s, str)] \
        if isinstance(source, list) else []
    hits = []
    for text in texts:
        for p in files:
            if '_extracted' in p.stem:
                continue
            if p.name in text or (len(p.stem) >= 2 and p.stem in text):
                if p not in hits:
                    hits.append(p)
    return hits


def _cell_numbers(value, out: set):
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        try:
            f = float(value)
        except (TypeError, ValueError):
            return
        out.add(round(f, 4))
        if 0 < abs(f) <= 1:                 # 表格里的百分比单元格存的是小数（20% → 0.2）
            out.add(round(f * 100, 4))
    elif isinstance(value, str):
        out |= extract_numbers_from_text(value)


def _attachment_numbers(path: Path):
    """附件里出现的数字集合；读不了（格式不支持/缺库/太大）返回 None。"""
    try:
        if path.stat().st_size > _ATTACHMENT_MAX_BYTES:
            return None
        suffix = path.suffix.lower()
        nums = set()
        if suffix in ('.xlsx', '.xlsm'):
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            try:
                for ws in wb.worksheets:
                    for row in ws.iter_rows(values_only=True):
                        for cell in row:
                            _cell_numbers(cell, nums)
            finally:
                wb.close()
            return nums
        if suffix == '.xls':
            import pandas as pd
            for frame in pd.read_excel(path, sheet_name=None, header=None).values():
                for cell in frame.to_numpy().ravel().tolist():
                    _cell_numbers(cell, nums)
            return nums
        if suffix in _ATTACHMENT_TEXT_SUFFIXES:
            # 数字是 ASCII：GBK 等编码按 utf-8 容错读不会破坏数字本身
            return extract_numbers_from_text(path.read_bytes().decode('utf-8', errors='replace'))
        if suffix == '.docx':
            import docx
            document = docx.Document(str(path))
            parts = [para.text for para in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    parts.extend(cell.text for cell in row.cells)
            return extract_numbers_from_text('\n'.join(parts))
    except Exception:
        return None
    return None


def _attachment_support(facts: dict, root='user_data'):
    """数字 → 点名它的附件列表（条目 source 字段指向 user_data 下的文件；子条目继承父条目的 source）。"""
    files = _user_data_files(root)
    for entry in (facts.get('_meta') or {}).get('source_files', []):
        if isinstance(entry, dict) and entry.get('path'):
            path = Path(entry['path'])
            if path.is_file() and path not in files:
                files.append(path)
    claims = {}
    if not files:
        return claims

    def walk(o, named):
        if isinstance(o, dict):
            here = _named_attachments(o.get('source'), files) if 'source' in o else []
            current = here or named
            for k, v in o.items():
                if not isinstance(k, str) or k.startswith('_') or k in (
                        'source', 'raw_quote', 'machine_check', 'factor', 'sha256', 'path', 'note'):
                    continue
                if _is_derived_key(k):
                    continue
                walk(v, current)
        elif isinstance(o, list):
            for v in o:
                walk(v, named)
        elif isinstance(o, bool):
            return
        elif isinstance(o, (int, float)) and named:
            claims.setdefault(round(float(o), 4), set()).update(named)
        elif isinstance(o, str) and named:
            m = _NUMERIC_STRING_RE.fullmatch(o)
            if m:
                try:
                    v = float(m.group(1).replace('−', '-'))
                except ValueError:
                    return
                claims.setdefault(round(v, 4), set()).update(named)

    walk({k: v for k, v in facts.items() if not str(k).startswith('_')}, [])
    return claims


def _source_pdf_for(extracted_path) -> Path | None:
    """user_data/赛题_extracted.txt → user_data/赛题.pdf（存在才返回）。"""
    p = Path(extracted_path)
    if not p.stem.endswith('_extracted'):
        return None
    stem = p.stem[:-len('_extracted')]
    try:
        for cand in p.parent.iterdir():
            if cand.is_file() and cand.suffix.lower() == '.pdf' and cand.stem == stem:
                return cand
    except OSError:
        return None
    return None


def _pdf_text_layer_text(pdf) -> str:
    """原 PDF 文本层全文；没有 PDF、没有文本层或缺 PyMuPDF 时为空串。"""
    if pdf is None:
        return ''
    try:
        import fitz
        with fitz.open(str(pdf)) as doc:
            return '\n'.join(page.get_text() or '' for page in doc)
    except Exception:
        return ''


def _pdf_text_layer_numbers(pdf) -> set:
    """原 PDF 文本层里的数字；没有 PDF、没有文本层或缺 PyMuPDF 时为空集。"""
    return extract_numbers_from_text(_pdf_text_layer_text(pdf))


def _fmt_num(v) -> str:
    v = float(v)
    return str(int(v)) if v.is_integer() else f'{v:g}'


# [2] 判定口径：失败时原样印给模型，不用去读源码猜"比的是哪些数、怎么抽的"
_FACT_META_KEYS = ('source', 'raw_quote', 'machine_check', 'factor', 'sha256', 'path', 'note')
_OCR_RULE_NOTE = (
    '判定口径：取 PROBLEM_FACTS.json 里除 _ 开头的键、' + '/'.join(_FACT_META_KEYS)
    + '、si_value/*_derived/derived_formulas 以外的全部数值（"0.99""95%" 这类数字字符串也算，百分数同时记成小数），'
    '保留 4 位小数后与原文数字集合比较；原文 = _meta.source_files 里哈希一致的识别文本（从第一个「## 第 N 页」起）'
    '+ 同名原 PDF 的文本层，能识别 3,600、95%、2×10^7、3.6万、一～九十九 这些写法；'
    + '、'.join(_fmt_num(v) for v in sorted(WHITELIST)) + ' 不参与比较')


def _source_text(path: Path) -> str:
    """Never decode an attachment container as UTF-8. Spreadsheet cells have their own reader."""
    suffix = path.suffix.lower()
    if suffix == '.pdf':
        return _pdf_text_layer_text(path)
    if suffix not in _ATTACHMENT_TEXT_SUFFIXES | {'.tex', '.rst', '.html', '.xml', '.yaml', '.yml', ''}:
        return ''
    with path.open('rb') as stream:
        header = stream.read(1024)
        if b'\x00' in header or header.startswith((b'%PDF-', b'PK\x03\x04', b'\xd0\xcf\x11\xe0')):
            return ''
        stream.seek(0)
        return stream.read().decode('utf-8-sig')


def _verified_source_texts(facts: dict) -> list:
    """_meta.source_files 里哈希一致的原文（从第一个「## 第 N 页」起）及同名原 PDF 的文本层。"""
    texts = []
    for src in (facts.get('_meta') or {}).get('source_files') or []:
        if not isinstance(src, dict):
            continue
        path = src.get('path', '')
        if not path or not Path(path).exists():
            continue
        declared = src.get('sha256', '')
        if declared and compute_source_hash(path) != declared:
            continue
        try:
            text = _source_text(Path(path))
            if not text:
                continue
        except (OSError, UnicodeError):
            continue
        first_page = re.search(r'(?m)^## 第 \d+ 页\s*$', text)
        texts.append(text[first_page.start():] if first_page else text)
        layer = _pdf_text_layer_text(_source_pdf_for(path))
        if layer:
            texts.append(layer)
    return texts


# 漏登记提醒只数"可能是题设参数"的数：真实识别文本里大量数字来自图片尺寸属性、网址、DOI、文件路径、
# 题目附的参考文献、日期和公式/图表编号，不剔除的话几乎每题都提醒，模型白忙
_REGISTRATION_NOISE = (
    re.compile(r'!\[[^\]]*\]\([^)]*\)(?:\{[^}]*\})?'),
    re.compile(r'\{[^{}]*(?:width|height)\s*=[^{}]*\}'),
    re.compile(r'(?i)(?:https?://|www\.)\S+'),
    re.compile(r'(?i)\bdoi\s*[:：]?\s*\S+|\b10\.\d{4,9}/\S+'),
    re.compile(r'[A-Za-z]:[\\/][^\s)）]*|(?:[\w.-]+[\\/]){2,}[\w.-]*'),
    re.compile(r'(?m)^[ \t]*\\?\[\d{1,3}\\?\][^\n]*$'),
    re.compile(r'(?:19|20)\d{2}\s*年(?:\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?)?'),
    re.compile(r'(?<!\d)(?:19|20)\d{2}[-/.]\d{1,2}(?:[-/.]\d{1,2})?(?!\d)'),
    re.compile(r'(?:公式|式|图|表|问题|附件|第)\s*[（(]?\s*\d+(?:\.\d+)*\s*[)）]?'),
    re.compile(r'\^?\\?\[\d{1,3}(?:\s*[-–,，]\s*\d{1,3})*\\?\]\^?'),                 # 引用角标 [6]、^\[6\]^
    re.compile(r'\^\s*[-−]?\d+\s*\^'),                                                # 单位上标 m^−2^
    re.compile(r'(?m)^[ \t#*]*\d+(?:\.\d+)+(?=\s|\*)'),                              # 章节号 1.2 / **1.3
    re.compile(r'\b\d{1,4}\s*(?:\(\d{1,3}\))?\s*[:：]\s*\d{1,5}\s*[-–]{1,2}\s*\d{1,5}\b'),  # 文献 35:142-161
)


def _registration_text(text: str) -> str:
    for pattern in _REGISTRATION_NOISE:
        text = pattern.sub(' ', text)
    return text


def _number_samples(texts, values, limit=15) -> list:
    """按原文出现顺序列出 values 里的数，各带前后十来个字，方便回原文定位。"""
    out, seen = [], set()
    for text in texts:
        for m in NUM_RE.finditer(text):
            try:
                v = round(float(m.group(1).replace('−', '-')), 4)
            except ValueError:
                continue
            if v not in values or v in seen:
                continue
            seen.add(v)
            ctx = re.sub(r'\s+', ' ', text[max(0, m.start() - 10):m.end() + 10]).strip()
            out.append(f'{_fmt_num(v)}（…{ctx}…）')
            if len(out) >= limit:
                return out
    for v in sorted(set(values) - seen):  # 只以千分位/百分号/中文数字等写法出现的
        if len(out) >= limit:
            break
        out.append(_fmt_num(v))
    return out


def audit_facts_against_ocr(facts: dict, stage: str = 'prob') -> list:
    """终极防虚构：自动从 user_data/*_extracted.txt 抽数字集合，对比 facts 集合。

    - 必须有 source_files 列表 + sha256 与实际文件一致
    - facts 含 OCR 没有的数字 → 拒绝（疑似虚构）
    - OCR 含 facts 没有的数字 > 50 个 → 警告（疑似漏抄）

    ⛔ 只有赛题分析阶段（prob/full）把"原文找不到"判为致命：PROBLEM_FACTS.json 是那一步的
       产物，只有那一步能合法修正。建模/编程/论文阶段重跑时同样的问题只报警告，
       否则当前步骤要么卡死，要么去改上游的事实表来"过闸"。篡改原文（哈希不符）任何阶段都致命。
    """
    fails = []
    upstream_sev = '⛔' if stage in ('prob', 'full') else '⚠'
    meta = facts.get('_meta', {})
    declared = meta.get('source_files', [])
    if not declared:
        fails.append(f'{upstream_sev} _meta.source_files 为空，无法做 OCR 客观比对')
        return fails

    valid_paths = []
    for src in declared:
        path = src.get('path', '')
        declared_hash = src.get('sha256', '')
        if not Path(path).is_file():
            fails.append(f'{upstream_sev} source_files 声明的 {path} 不存在（OCR 文件被删？路径写错？）')
            continue
        actual = compute_source_hash(path)
        if declared_hash and actual != declared_hash:
            fails.append(f'⛔ {path} sha256 不一致：声明 {declared_hash[:16]}... vs 实际 {actual[:16]}... '
                         f'（OCR 原文可能被篡改）')
            continue
        valid_paths.append(path)

    if not valid_paths:
        fails.append('⛔ 没有任何 source_files 通过哈希校验，无法继续 OCR 对比')
        return fails

    # 自动从 OCR 抽数字
    ocr_nums = set()
    source_texts = []
    for fp in valid_paths:
        try:
            path = Path(fp)
            text = _source_text(path)
            if not text:
                if path.suffix.lower() not in {'.xlsx', '.xlsm', '.xls', '.docx'}:
                    fails.append(f'⚠ {fp} 无可读取文本层，请提供已核对的文本或 OCR 结果')
                # Values from named spreadsheets are checked against the actual cells below.
                continue
            # 图像识别结果的开头是系统写的说明（原文页数、识别成功页数、核对计数），不是原文：
            # 只从第一个"## 第 N 页"起抽数字，免得恰好等于这些计数的编造值过闸
            first_page = re.search(r'(?m)^## 第 \d+ 页\s*$', text)
            body = text[first_page.start():] if first_page else text
            source_texts.append(body)
            ocr_nums |= extract_numbers_from_text(body)
        except Exception as e:
            fails.append(f'⚠ 读取 {fp} 失败: {e}')
        # PDF 自带文本层也是原文：图像识别看错的数（识别成 3800、原页 3600），
        # 按原页核对后登记的正确值不能因为识别结果里没有就被判"虚构"。
        ocr_nums |= _pdf_text_layer_numbers(_source_pdf_for(fp))

    # 派生值（si_value / *_derived）由 [3] 按换算因子验算，不拿来和原文比
    facts_nums = extract_numbers_from_facts(facts, include_derived=False)

    facts_only = facts_nums - ocr_nums - WHITELIST
    ocr_only = ocr_nums - facts_nums - WHITELIST

    # 条目 source 点名了 user_data 下的附件（数据表等）→ 这些数字到被点名的附件里核对。
    # ⛔ 旧逻辑只和题面文本比：按规范注明"来自附件 X"的真实参数也被判"疑似虚构"，逼模型删掉
    #    真实参数来过检查。没写 source 的数字仍只认题面原文，不因附件数据量大而放宽；
    #    点名的附件里也找不到，照样判"疑似虚构"。
    unverified_attachments = {}
    if facts_only:
        support = _attachment_support(facts)
        cache = {}
        for value in sorted(facts_only):
            named = support.get(value)
            if not named:
                continue
            readable = False
            for path in sorted(named, key=str):
                if path not in cache:
                    cache[path] = _attachment_numbers(path)
                found = cache[path]
                if found is None:
                    continue
                readable = True
                if value in found:
                    facts_only.discard(value)
                    break
            else:
                if not readable:
                    facts_only.discard(value)
                    for path in named:
                        unverified_attachments.setdefault(str(path), []).append(value)
    # 白名单里的小整数/常数原文里也找不到时，不再静默放过：可能是中文数字、列举计数，
    # 也可能是虚构的"车辆数/班次数"——提示人工确认，但不判致命（宁漏勿误）。
    whitelisted_absent = [int(v) if float(v).is_integer() else v
                          for v in sorted((facts_nums & WHITELIST) - ocr_nums)]

    if facts_only:
        fails.append(f'{upstream_sev} PROBLEM_FACTS.json 含 {len(facts_only)} 个 OCR 原文中找不到的数字（疑似 AI 虚构）: '
                     f'{sorted(facts_only)[:15]}'
                     + ('；逐个回原文核对：来自附件表格的，在该条目写 "source": "<附件文件名>"（会到附件里核对）；'
                        '由原文换算来的（如 1 h→3600 s），键名改成 *_derived 或登记进 unit_conversions 并写 factor；'
                        '确属自行设定的，移到假设/待定参数。不要为了过检查删掉真实参数。' + _OCR_RULE_NOTE
                        if upstream_sev == '⛔' else '；这是赛题分析步骤的问题，本步不要修改 PROBLEM_FACTS.json'))
    for path, values in sorted(unverified_attachments.items()):
        fails.append(f'⚠ 这些数字的 source 点名了附件 {path}，但本脚本读不了该格式，未核对：'
                     f'{sorted(set(values))[:15]}；请回附件原表逐项核对')
    if whitelisted_absent:
        fails.append(f'⚠ PROBLEM_FACTS.json 的这些常见小数值在原文里没有直接出现：{whitelisted_absent}；'
                     '若是中文数字或列举计数属正常，若是自行设定的数量请回原文核对')
    # 漏登记提醒：只看总数会放过小题（原文 30 个数漏了 12 个也不提醒）；
    # 先剔除图片尺寸、网址、DOI、路径、参考文献、日期和编号这些不可能是题设参数的数。
    reg_texts = [_registration_text(text) for text in source_texts]
    reg_nums = set()
    for text in reg_texts:
        reg_nums |= extract_numbers_from_text(text)
    unregistered = reg_nums - facts_nums - WHITELIST
    n_source = len(reg_nums - WHITELIST)
    if len(unregistered) > 50 or (len(unregistered) >= 10 and len(unregistered) > 0.25 * n_source):
        samples = _number_samples(reg_texts, unregistered, 15)
        fails.append(f'⚠ 原文里有 {len(unregistered)} 个数字没有登记进 PROBLEM_FACTS.json（原文共 {n_source} 个，'
                     f'已不计图片尺寸、网址、DOI、文件路径、参考文献、日期和公式/图表编号；提醒线：≥10 个且超过 25%，'
                     f'或超过 50 个）。按出现顺序前 {len(samples)} 个：{"；".join(samples)}。'
                     '题设参数要登记；背景里的人数、年份之类不用登记')

    return fails


# [2b] 原文摘录对号
_ENTRY_LABEL_KEYS = ('id', 'name', 'label', 'title')
# 编号/定位用的键不是题设参数，不要求出现在摘录里
_ENTRY_INDEX_KEYS = {'id', 'idx', 'index', 'no', 'page', 'pages', 'source_pages', 'row', 'rows',
                     'col', 'cols', 'line', 'lines', 'table', 'section', 'seq'}
# 日期类背景信息（"2026 年 7 月"）不是模型参数，不要求出现在摘录里
_ENTRY_DATE_KEYS = {'year', 'month', 'day', 'date'}
_QUOTE_SKIP_TOP = {'rules', 'unit_conversions', 'derived_formulas'}
# 摘录里有 "×10" 这类写法时，识别结果常把上标指数丢掉（2.48×10⁻⁵ → 2.48×10），
# 这时 ≤30 的整数（多半是指数）核不了，不判
_POW10_RE = re.compile(r'(?:×|\\times|\*|x|X)\s*10(?![\d.])')
_TABLE_LIST_MIN = 5   # 数组里 ≥5 个数按表格数据处理：只做 [2] 的原文出现性比对，不要求逐个写进摘录
_QUOTE_SPLIT_RE = re.compile(r'\s*(?:/|／|;|；|…+|\.{3,})\s*')
_CJK_RUN_RE = re.compile(r'[\u4e00-\u9fff]{2,}')
_QUOTE_RULE_NOTE = (
    '判定口径：只核本条（含下层没有自己 raw_quote 的字段，如 when/values）里的数值；'
    + '/'.join(sorted(_ENTRY_INDEX_KEYS)) + ' 这类编号键、' + '/'.join(sorted(_ENTRY_DATE_KEYS)) + ' 日期键、'
    + '/'.join(_FACT_META_KEYS) + '、si_value/*_derived 不核；' + '、'.join(_fmt_num(v) for v in sorted(WHITELIST))
    + ' 不核；≥5 个数的数组按表格数据只做 [2] 的原文出现性比对；source 点名附件的条目由 [2] 到附件里核，这里不核；'
    + '百分数 95% 与 0.95 互认，正负号不区分；摘录里有 ×10 写法时 ≤30 的整数不核（识别常丢上标指数）')


def _quote_text(value) -> str:
    if isinstance(value, list):
        value = ' / '.join(str(v) for v in value if isinstance(v, (str, int, float)) and not isinstance(v, bool))
    return value.strip() if isinstance(value, str) else ''


def _norm_quote_text(s: str) -> str:
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s)).lower()


def _scalar_number(o):
    """一个数值：数字，或 "0.95""95%" 这类数字字符串；其他返回 None。"""
    if isinstance(o, bool) or o is None:
        return None
    if isinstance(o, (int, float)):
        v = float(o)
        return v if math.isfinite(v) else None
    if isinstance(o, str):
        m = _NUMERIC_STRING_RE.fullmatch(o)
        if m:
            try:
                return float(m.group(1).replace('−', '-'))
            except ValueError:
                return None
    return None


def _fact_key_skipped(k) -> bool:
    return (not isinstance(k, str) or k.startswith('_') or k in _FACT_META_KEYS
            or _is_derived_key(k) or k in _ENTRY_INDEX_KEYS or k in _ENTRY_DATE_KEYS)


def _entry_values(entry: dict) -> list:
    """条目自己的数值 [(键路径, 值)]：含下层没有自己 raw_quote 的字典；长数组按表格跳过。"""
    out = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                if _fact_key_skipped(k) or (isinstance(v, dict) and _quote_text(v.get('raw_quote'))):
                    continue
                walk(v, f'{path}.{k}' if path else k)
        elif isinstance(o, list):
            if sum(_scalar_number(x) is not None for x in o) >= _TABLE_LIST_MIN:
                return
            for i, x in enumerate(o):
                if isinstance(x, dict) and _quote_text(x.get('raw_quote')):
                    continue
                walk(x, f'{path}[{i}]')
        else:
            v = _scalar_number(o)
            if v is not None and round(v, 4) not in WHITELIST:
                out.append((path, v))

    walk(entry, '')
    return out


def _direct_values(d: dict) -> list:
    """字典自己这一层的数值（不进下层字典；短数组算这一层）。"""
    out = []
    for k, v in d.items():
        if _fact_key_skipped(k):
            continue
        items = v if isinstance(v, list) and sum(_scalar_number(x) is not None for x in v) < _TABLE_LIST_MIN else [v]
        for x in items:
            n = _scalar_number(x)
            if n is not None and round(n, 4) not in WHITELIST:
                out.append((k, n))
    return out


def audit_quote_alignment(facts: dict) -> list:
    """数值要挂在自己的原文摘录上，摘录要是原文。

    [2] 只核"这个数原文里有没有"：原文写"A 型车载重 25 t、B 型车载重 30 t"，facts 把 30
    记在 A 型车名下照样通过。这里逐条看：本条的数值是否出现在本条 raw_quote 里（对象挂错、
    档位抄串都会露出来）；raw_quote 里的词原文里是否都有（防改写或编造摘录）。
    数值对不上判 ⛔（run_audit 在赛题分析之后的阶段降为 ⚠）；其余只提醒。
    """
    files = _user_data_files()
    source_text = _norm_quote_text('\n'.join(_verified_source_texts(facts)))
    mismatched, no_number, unquoted, not_verbatim = [], [], [], []

    def label(path, d):
        for key in _ENTRY_LABEL_KEYS:
            val = d.get(key)
            if isinstance(val, (str, int)) and not isinstance(val, bool) and str(val).strip():
                return f'{path}（{str(val).strip()[:20]}）'
        return path or '(根)'

    def check_entry(entry, path, quote, attachment):
        # source 点名附件的条目：数值来自附件表格，摘录多半只是附件说明，由 [2] 到附件里核对
        values = [] if attachment else _entry_values(entry)
        if values:
            qnums = extract_numbers_from_text(quote)
            if not qnums:
                no_number.append(label(path, entry))
            else:
                qabs = {round(abs(x), 4) for x in qnums}
                pow10 = bool(_POW10_RE.search(quote))
                missing = [(k, v) for k, v in values
                           if round(abs(v), 4) not in qabs
                           and not (pow10 and float(v).is_integer() and abs(v) <= 30)]
                if missing:
                    mismatched.append((label(path, entry), missing, quote))
        if source_text and not attachment:
            absent = []
            for fragment in _QUOTE_SPLIT_RE.split(quote):
                norm = _norm_quote_text(fragment)
                if len(norm) < 2 or norm in source_text:
                    continue
                # 只看中文词：摘录里的 LaTeX 公式写法与识别结果的空格、命令常不同，拆出的西文串不可靠
                for token in _CJK_RUN_RE.findall(norm):
                    if token not in source_text and token not in absent:
                        absent.append(token)
            if absent:
                not_verbatim.append((label(path, entry), absent[:4]))

    def visit(o, path, covered, attachment):
        if isinstance(o, dict):
            here = attachment or bool('source' in o and _named_attachments(o.get('source'), files))
            quote = _quote_text(o.get('raw_quote'))
            if quote:
                check_entry(o, path, quote, here)
            elif not covered and not here and _direct_values(o):
                unquoted.append(label(path, o) if path
                                else '顶层 ' + '、'.join(k for k, _ in _direct_values(o)[:4]))
            for k, v in o.items():
                if _fact_key_skipped(k) or (not path and k in _QUOTE_SKIP_TOP):
                    continue
                visit(v, f'{path}.{k}' if path else k, covered or bool(quote), here)
        elif isinstance(o, list):
            for i, x in enumerate(o):
                visit(x, f'{path}[{i}]', covered, attachment)

    visit(facts, '', False, False)

    fails = []
    if mismatched:
        shown = []
        for name, missing, quote in mismatched[:8]:
            pairs = '、'.join(f'{k or "值"}={_fmt_num(v)}' for k, v in missing[:4])
            shown.append(f'{name}：{pairs} ← 摘录「{quote[:40]}{"…" if len(quote) > 40 else ""}」')
        fails.append(f'⛔ {len(mismatched)} 条事实的数值不在它自己的 raw_quote 里（原文别处可能有这个数，'
                     f'但不是这条摘录说的，可能挂错了对象或档位）：' + '；'.join(shown)
                     + '。改法：回原文找到这个数所在的句子或表格行，确认它属于这个对象、这一档；属于就把那句原文补进 '
                     'raw_quote（多处用 / 分隔），不属于就挪到正确的条目；由原文换算来的值键名改成 *_derived。'
                     + _QUOTE_RULE_NOTE)
    if no_number:
        fails.append(f'⚠ {len(no_number)} 条事实的 raw_quote 里没有数字，核不了数值归属：{no_number[:8]}；'
                     '摘录要包含数值所在的那句原文（附件表格来源的不要求）')
    if unquoted:
        fails.append(f'⚠ {len(unquoted)} 处登记了数值却没有 raw_quote（source 点名附件的不算）：{unquoted[:8]}；'
                     '每条事实都附原文摘录，数值归属靠它核对')
    if not_verbatim:
        shown = '；'.join(f'{name}：「{"、".join(tokens)}」' for name, tokens in not_verbatim[:8])
        fails.append(f'⚠ {len(not_verbatim)} 条 raw_quote 里有原文中找不到的词（摘录要从原文一字不差地复制，不要改写）：'
                     f'{shown}。若是识别结果有错字，按原页核对后在 _meta.verification_notes 里说明')
    return fails


def _numeric_literals(node):
    """Inspect executable Python values only, keeping signs and excluding calendar arguments."""
    if isinstance(node, ast.Call):
        name = getattr(node.func, 'id', None) or getattr(node.func, 'attr', None)
        if name in {'date', 'datetime', 'Timestamp'}:
            return
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        if isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float):
            yield node.lineno, ast.literal_eval(node)
            return
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        yield node.lineno, node.value
    for child in ast.iter_child_nodes(node):
        yield from _numeric_literals(child)


def audit_code_against_facts(facts: dict, code_dir='code') -> list:
    """扫 code/*.py 的数字字面量，排除注释、日期、字符串与文档示例。"""
    p = Path(code_dir)
    fact_nums = extract_numbers_from_facts(facts)
    susp = []
    for f in sorted(p.rglob('*.py')):
        try:
            source = f.read_text(encoding='utf-8-sig')
            lines = source.splitlines()
            for i, literal in _numeric_literals(ast.parse(source)):
                v = float(literal)
                if v in WHITELIST or round(v, 4) in fact_nums:
                    continue
                susp.append(f'⚠ {f.relative_to(p.parent)}:{i} 值={v} {lines[i - 1].strip()[:80]}')
                if len(susp) >= 20:
                    return susp
        except (SyntaxError, OSError, UnicodeError, OverflowError) as exc:
            susp.append(f'⚠ {f} 无法审计数字字面量: {exc}')
    return susp


def audit_figure_scripts(fig_dir='figures') -> list:
    """扫 figures/*.py，识别 ≥3 元素的数字数组（疑似硬编码数据）。"""
    p = Path(fig_dir)
    if not p.exists():
        return []
    ARR_RE = re.compile(r'\[\s*([-+]?\d+\.?\d*\s*,\s*){2,}[-+]?\d+\.?\d*\s*\]')
    fails = []
    SAFE_KW = ('xticks', 'yticks', 'xlim', 'ylim', 'colors=', 'bbox_to_anchor', 'figsize', 'gridspec')
    for f in p.glob('*.py'):
        try:
            for i, line in enumerate(_code_only(f.read_text(encoding='utf-8-sig')).splitlines(), 1):
                s = line.strip()
                if s.startswith('#'):
                    continue
                if any(k in line for k in SAFE_KW):
                    continue
                if ARR_RE.search(line):
                    fails.append(f'⚠ {f.name}:{i} 含硬编码多元素数字数组（应从 figures/all_results.json 读）: {s[:80]}')
                    if len(fails) >= 20:
                        return fails
        except Exception:
            pass
    return fails


def audit_subproblem_isolation(facts: dict, code_dir='code') -> list:
    """检查每个子问题代码是否引用了非本子问题的字段。需要 facts 含 sub_problems 段。"""
    subs = facts.get('sub_problems', [])
    if not subs:
        return []
    p = Path(code_dir)
    if not p.exists():
        return []
    fails = []
    for sub in subs:
        if not isinstance(sub, dict):
            continue
        sid = str(sub.get('id', '?'))   # id 常写成整数 1/2/3，旧代码对 int 调 .lower() 直接崩溃
        allowed = set(sub.get('given_fields', []) + sub.get('inherited_fields', []))
        if not allowed:
            continue
        # 假设代码按 code/<problem_id>/*.py 或 code/p*<id>.py 组织
        candidates = list(p.glob(f'{sid.lower()}/*.py')) + list(p.glob(f'*{sid.lower()}*.py'))
        for f in candidates:
            try:
                txt = f.read_text(encoding='utf-8')
                for m in re.finditer(r"facts\[['\"](\w+)['\"]", txt):
                    field = m.group(1)
                    if field not in allowed:
                        fails.append(f"⚠ {f.name} ({sid}) 引用非本子问题允许的字段: {field}")
                        if len(fails) >= 20:
                            return fails
            except Exception:
                pass
    return fails




def audit_modeling_report(facts: dict, report_path='MODELING_REPORT.md') -> list:
    """Step 2 末尾审计：MODELING_REPORT.md 里的数字必须能在 facts 里找到，rules 都被引用。"""
    fails = []
    p = Path(report_path)
    if not p.exists():
        return ['⚠ MODELING_REPORT.md 不存在，跳过 modeling 审计']
    text = p.read_text(encoding='utf-8')

    # ① 数字溯源
    fact_nums = extract_numbers_from_facts(facts)
    # 仅抓有 2 位以上小数的浮点（避免误抓章节号 / 列表序号）
    # 左边界只排除 ASCII 字母数字：Python 的 \w 含汉字，「截止3.75小时」会被整个漏掉
    DEC_RE = re.compile(r'(?<![A-Za-z0-9_.])([-+]?\d+\.\d{2,})(?![\.\d])')
    miss = []
    for m in DEC_RE.finditer(text):
        try:
            v = round(float(m.group(1)), 4)
            if v not in fact_nums and v not in WHITELIST:
                # 模糊匹配：容忍 1e-3 量级误差（应对四舍五入）
                if not any(abs(v - fv) < 1e-3 for fv in fact_nums):
                    miss.append(v)
        except ValueError:
            continue
    if miss:
        miss_unique = sorted(set(miss))[:15]
        fails.append(f'⚠ MODELING_REPORT.md 有 {len(set(miss))} 个数值需说明来源或推导: {miss_unique}；派生计算值不要求与题设原值相等，不得仅因此删除或替换结果')

    # Only a directly attributable contradiction is a hard numeric failure.
    # Do not pair arbitrary nearby numbers.  A leaf name registered once per object/tier
    # (e.g. p_detect of every weapon) is checked against the set of its registered values:
    # the quote contradicts the task only when it matches none of them.
    # Derived values (*_derived / si_value) and meta fields are not task values.
    named = {}
    skip_keys = {'source', 'raw_quote', 'machine_check', 'factor', 'sha256', 'path', 'note'}
    def collect(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if not isinstance(key, str) or key.startswith('_') or key in skip_keys or _is_derived_key(key):
                    continue
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    named.setdefault(key, set()).add(float(value))
                elif isinstance(value, (list, dict)):
                    collect(value)
        elif isinstance(obj, list):
            for item in obj:
                collect(item)
    collect(facts)
    # 引语后面出现这些词说明是在说推算量（均值、换算后的值……），不是逐字引用题设（不要用单字「约」：会命中「约束」）
    derivation = re.compile(r'平均|均值|合计|总和|总计|换算|折算|折合|约为|大约|≈|估计|推算|取整|四舍五入'
                            r'|average|mean|total|approx', re.I)
    for key, values in named.items():
        if len(key) < 2:
            continue
        # 左边界只排除 ASCII 标识符字符（\w 含汉字，「取deadline_s=3600」会被漏掉）；
        # 右边界仍不接字母/汉字：「60km/h」「3600秒」这类可能是换算后的写法，宁漏勿误
        pattern = (r'(?<![A-Za-z0-9_])' + re.escape(key)
                   + r'\s*[=:：]\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)(%|％)?(?![\w.])')
        for match in re.finditer(pattern, text):
            # This check applies to a sentence explicitly quoting the task.
            prefix = text[max(0, match.start()-80):match.start()]
            clause = re.split(r'[。；\n]', prefix)[-1]
            quoted = re.search(r'题给|题设|题面|给定|given|according to', clause, re.I)
            if not quoted or derivation.search(clause[quoted.start():]):
                continue
            actual = float(match.group(1))
            candidates = (actual, actual / 100.0) if match.group(2) else (actual,)
            if not any(abs(c - v) <= max(1e-9, abs(v) * 1e-6) for c in candidates for v in values):
                shown = '/'.join(f'{v:g}' for v in sorted(values)[:6]) + ('…' if len(values) > 6 else '')
                fails.append(f'⛔ 题设原值矛盾：{key} 报告引用 {match.group(1)}{match.group(2) or ""}，'
                             f'facts 为 {shown}；请核对原题，不得修改 facts 掩盖差异')

    # ② rules 覆盖：每条 rule 的 natural_language 关键词必须出现在 modeling report 里
    for r in facts.get('rules', []):
        nl = r.get('natural_language', '')
        if not nl:
            continue
        # 提取关键词（取前 6 个汉字 / 单词）作为锚定特征
        keyword = nl[:8] if len(nl) >= 8 else nl
        if keyword not in text:
            fails.append(f'⚠ rule {r.get("id")} ({nl[:30]}...) 未在 MODELING_REPORT.md 中体现')

    # ⛔ 不再检查 MODELING_OK 标记：凭证按设计在本审计通过之后才写，
    #    旧检查让每次首跑都必然出一条警告（退出码恒为 2），反而教人无视警告。

    return fails


def audit_modeling_vs_code(facts: dict, report_path='MODELING_REPORT.md', code_dir='code') -> list:
    """Step 3 中段审计：MODELING_REPORT.md 里的公式 / 变量必须在 code 里有对应实现。

    检测方式：从 modeling report 里抽数学符号（如 P_detect, P_kill 等大写驼峰命名），
    在 code 里 grep 这些符号或常见 Python 变体（小写 / snake_case）。
    """
    fails = []
    rp = Path(report_path)
    cp = Path(code_dir)
    if not rp.exists() or not cp.exists():
        return []
    report = rp.read_text(encoding='utf-8')

    # 抽数学符号：含下划线或驼峰的大写起头变量 P_xxx / W_xxx / R_xxx 等
    SYMBOL_RE = re.compile(r'\b([A-Z][a-zA-Z0-9]*(?:_[A-Za-z0-9]+)+)\b')
    symbols = set()
    for m in SYMBOL_RE.finditer(report):
        sym = m.group(1)
        # 排除明显非公式符号
        if sym in {'README_md', 'RESULTS_md', 'PROBLEM_FACTS_json', 'AUDIT_OK',
                   'MODELING_OK', 'JSON', 'OCR', 'PROBLEM_ANALYSIS', 'MODELING_REPORT'}:
            continue
        symbols.add(sym)

    if not symbols:
        return []

    # 在 code/*.py 里 grep 这些符号
    all_code = ''
    for f in cp.rglob('*.py'):
        try:
            all_code += '\n' + _code_only(f.read_text(encoding='utf-8-sig'))
        except Exception:
            pass

    missing_syms = []
    for sym in sorted(symbols):
        # 试三种命名形式
        variants = [
            sym, sym.lower(),
            sym.replace('_', ''),  # 去下划线
        ]
        if not any(v in all_code for v in variants):
            missing_syms.append(sym)

    if missing_syms:
        fails.append(f'⚠ {len(missing_syms)} 个公式符号未匹配代码命名，需核对变量映射或运行证据，不能仅凭别名判定未实现: {missing_syms[:15]}')

    return fails



def _paper_text(path: Path) -> str:
    if path.name == "main.tex":
        return "\n".join(strip_comments(source.read_text(encoding="utf-8")) for source in active_sources(path.parent))
    return path.read_text(encoding="utf-8")

def audit_paper_numbers_traceability(facts: dict, paper_path=None,
                                       results_path='results.json',
                                       sample_size: int = 1000) -> list:
    """Step 5 末尾审计：正文里的每个浮点数必须能在 results.json / facts 中溯源。

    防"正文写 87.3% 但 results.json / facts 都没这数字"的脑补错误。
    通用版本：所有写稿 skill 都受益（竞赛 / 学术 / 课程 / 人文社科）。

    采样策略：抽正文里"有 2 位以上小数的浮点数"前 sample_size 个，
    每个必须能在 (results.json ∪ facts) 数字集合里 grep 到。

    sample_size: 抽样上限，默认 1000（按显示精度四舍五入比对，不做子串匹配）。

    特殊处理（避免误报）：
    - 百分号容差：正文 87.32%（上下文含 %）则 0.8732 也算溯源命中
    - 整数等价：5.00 / 5.0 / 5 互认
    """
    fails = []
    # ⛔ 字面匹配与容差匹配共用同一批数据源（根 results.json + figures/all_results.json
    #   + figures/problem_*_results.json），一次加载循环外复用。修复历史 bug：容差匹配曾只 walk
    #   根 results.json，导致 all_results/per-problem 里的全精度值救不了正文四舍五入值 → 误报 HARD FAIL。
    results_str, results_num_set = _load_results_sources(results_path)

    # 把 facts 数值字段也作为合法值
    facts_set = extract_numbers_from_facts(facts)
    facts_nums_str = ''
    for v in facts_set:
        facts_nums_str += f' {v} '
    combined_nums = facts_set | results_num_set

    if not results_str and not facts_nums_str:
        # 无任何数据源，无法溯源
        return []

    # 找正文
    if not paper_path:
        for p in ('paper/main.tex', 'paper/main.md', 'RESULTS.md', 'main.tex', 'main.md',
                  'HUMANITIES_PAPER.md', 'COURSE_PAPER.md', 'COURSE_REPORT.md'):
            if Path(p).exists():
                paper_path = p
                break
    if not paper_path:
        return []
    text = _paper_text(Path(paper_path))

    # 抽正文里的浮点数（保留 2 位以上小数，避免抓到章节号 1.2.3 / 页码）
    # 同时记录每个数字的上下文（前后 20 字符），用于百分号容差判断
    # ⛔ 左边界只排除 ASCII 字母/数字：\w 含汉字，旧写法让"成本为2376.83"这类紧贴汉字的数一个都抽不到
    NUM = re.compile(r'(?<![A-Za-z0-9_.])([-+]?\d+\.\d{2,})(?![\.\d])')
    nums = []  # [(value, ctx_str, decimals), ...]
    for m in NUM.finditer(text):
        try:
            v = float(m.group(1))
        except ValueError:
            continue
        # 取前后各 8 字符做上下文
        s, e = m.start(), m.end()
        ctx = text[max(0, s - 8):min(len(text), e + 8)]
        nums.append((v, ctx, len(m.group(1).split('.', 1)[1])))
        if len(nums) >= sample_size:
            break

    if not nums:
        return []

    # 按正文显示的小数位四舍五入到数据里找。
    # ⛔ 旧写法用子串 str(n) in 全部结果文本（"2.3" 能命中 "12.345"）再加 1e-3 绝对容差，
    #    编造的数在长结果里几乎总能"找到出处"。池里数值保留 4 位小数，所以容差不小于 5e-5。
    import bisect
    pool = sorted(combined_nums)

    def _near(x, tol):
        for t in (x, -x):
            i = bisect.bisect_left(pool, t - tol)
            if i < len(pool) and pool[i] <= t + tol:
                return True
        return False

    miss = []
    for n, ctx, decimals in nums:
        half = max(0.5 * 10 ** (-decimals), 5e-5) * (1 + 1e-9)
        if _near(n, half):
            continue
        # 百分号：正文写 87.32%（上下文含 %）则 0.8732 也算命中
        if ('%' in ctx or '％' in ctx) and _near(n / 100, max(half / 100, 5e-5)):
            continue
        miss.append(n)

    if miss:
        fails.append(
            f'⚠ 正文含 {len(miss)} 个数值需核对推导、单位或来源；未逐字匹配不等于虚构：'
            f'{sorted(set(miss))[:10]}'
        )
    return fails


def audit_event_source_attribution(facts: dict, paper_path=None,
                                    results_path='results.json') -> list:
    """Step 5 末尾审计：正文里的「指向性动词」必须对应到 results.json 里独立 source 字段。

    防止"写稿步骤凭变量名脑补"——例如代码里 events 同时记录两种来源的事件，
    AI 写正文时按变量名笼统说"X 来自源 A 共 N 次"，但 N 实际包含其他 source。

    依赖 results.json 必须含：
      - events: list of {source, value_per_event, ...}
      - verb_to_sources: dict 映射 {陈述动词 → 合法 source 集合 tuple/list}
    """
    fails = []
    result_objects = _load_result_objects(results_path)
    if not result_objects:
        return []
    # Event attribution is a self-contained schema.  Use the first
    # authoritative object carrying both halves instead of insisting that it
    # lives in the legacy root ``results.json``.
    events = []
    verb_map = {}
    for _path, candidate in result_objects:
        if not isinstance(candidate, dict):
            continue
        candidate_events = candidate.get('events') or candidate.get('damage_events') or []
        candidate_map = candidate.get('verb_to_sources') or {}
        if candidate_events and candidate_map:
            events, verb_map = candidate_events, candidate_map
            break
    if not events or not verb_map:
        # 不强制（不是所有题都有多事件源），仅在含 events + verb_to_sources 时启用
        return []

    # 找正文
    if not paper_path:
        for p in ('paper/main.tex', 'paper/main.md', 'RESULTS.md', 'main.tex', 'main.md',
                  'HUMANITIES_PAPER.md', 'COURSE_PAPER.md', 'COURSE_REPORT.md'):
            if Path(p).exists():
                paper_path = p
                break
    if not paper_path:
        return []
    text = _paper_text(Path(paper_path))

    # 双语序中文模式：「数字+量词?+动词」 OR 「动词+数字+量词?」
    QUANT = r'(?:艘|个|架|枚|次|条|台|株|人|位|份|起|例|名)?'
    for verb, valid_sources in verb_map.items():
        if isinstance(valid_sources, str):
            valid_sources = (valid_sources,)
        valid_sources = tuple(valid_sources)
        v_esc = re.escape(verb)
        pat_a = re.compile(rf'(\d+)\s*{QUANT}\s*{v_esc}')
        pat_b = re.compile(rf'{v_esc}\s*(\d+)\s*{QUANT}')
        seen = set()
        for m in list(pat_a.finditer(text)) + list(pat_b.finditer(text)):
            key = (m.start(), m.end())
            if key in seen:
                continue
            seen.add(key)
            try:
                claimed = int(m.group(1))
            except (ValueError, IndexError):
                continue
            actual = sum(1 for e in events if e.get('source') in valid_sources)
            if claimed != actual:
                snippet = text[max(0, m.start()-20):m.end()+10].replace('\n', ' ')
                fails.append(
                    f'⛔ 正文陈述 "{verb}…{claimed}" 与事件流不符：'
                    f'verb_to_sources 映射 {valid_sources} 的实际事件数 = {actual}'
                    f'（上下文: ...{snippet}...）'
                )
    return fails


def audit_conclusion_consistency(facts: dict, paper_path=None, results_path='results.json') -> list:
    """Step 5 末尾审计：正文结论性陈述与 results.json 一致。"""
    fails = []
    result_objects = _load_result_objects(results_path)
    if not result_objects:
        return ['⚠ 未找到权威结果 JSON，跳过结论一致性审计']

    # 找正文
    if not paper_path:
        for p in ('paper/main.tex', 'paper/main.md', 'RESULTS.md', 'main.tex', 'main.md'):
            if Path(p).exists():
                paper_path = p
                break
    if not paper_path:
        return ['⚠ 未找到正文（paper/main.* 或 RESULTS.md），跳过结论审计']
    text = _paper_text(Path(paper_path))

    # 收集 results.json 里的"标量结论值"（最优解、最优值、最优方案编号等）
    conclusion_keys = (
        'optimal_solution', 'best_plan', 'min_count', 'max_count',
        'optimal_value', 'final_answer', 'best_score', 'best_n',
        'optimal_x', 'optimal_y', 'optimal_n', 'min_n', 'max_n',
        'n_minimal', 'n_optimal', 'final_score', 'final_value',
        'min_count_for', 'max_count_for', 'best_count', 'best_value',
        '最优方案', '最优解', '最优值', '最少', '最优数', '最少数量',
    )
    conclusion_values = []
    def walk(o, prefix=''):
        if isinstance(o, dict):
            for k, v in o.items():
                if any(ck.lower() in k.lower() for ck in conclusion_keys):
                    if isinstance(v, (int, float, str)) and v not in (None, ''):
                        conclusion_values.append((f'{prefix}.{k}' if prefix else k, v))
                if isinstance(v, (dict, list)):
                    walk(v, f'{prefix}.{k}' if prefix else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f'{prefix}[{i}]')
    for source_path, results in result_objects:
        walk(results, source_path.as_posix())

    # 检查每个"结论值"是否出现在正文里
    miss_conclusions = []
    for key, val in conclusion_values[:50]:
        if isinstance(val, (int, float)):
            fv = float(val)
            patterns = [str(val)]
            if fv.is_integer():
                patterns.append(f'{fv:.0f}')
            else:
                patterns.append(f'{fv:.2f}')
                patterns.append(f'{fv:.3f}')
                # 百分比形式：0.95 → 95% / 95.0% / 95.00%
                if 0 < fv < 1:
                    pct = fv * 100
                    patterns.append(f'{pct:.0f}%')
                    patterns.append(f'{pct:.1f}%')
                    patterns.append(f'{pct:.2f}%')
        else:
            patterns = [str(val)]
        if not any(p in text for p in patterns):
            miss_conclusions.append(f'{key}={val}')
    if miss_conclusions:
        fails.append(f'⚠ {len(miss_conclusions)} 个结果字段未逐字匹配正文，需核对是否为本问必需结论及单位/舍入，不要求抄入所有基线和中间结果: {miss_conclusions[:10]}')

    return fails


def audit_params_py_enforced(code_dir='code') -> list:
    """Step 3 强制检查：code/params.py 必须存在且其他 .py 必须 from params import。"""
    fails = []
    p = Path(code_dir)
    params_py = p / 'params.py'
    if not params_py.is_file():
        fails.append('⛔ code/params.py 不存在（参数密集型题目必须生成，从 PROBLEM_FACTS.json 自动展开）')
        return fails
    # 其他 .py 必须 import params
    other_py = [f for f in p.rglob('*.py') if f.name != 'params.py' and f.name != '__init__.py']
    no_import = []
    for f in other_py:
        try:
            tree = ast.parse(f.read_text(encoding='utf-8-sig'))
            if not any(
                (isinstance(n, ast.ImportFrom) and (n.module or '').split('.')[-1] == 'params')
                or (isinstance(n, (ast.Import, ast.ImportFrom)) and
                    any(alias.name.split('.')[-1] == 'params' for alias in n.names))
                for n in ast.walk(tree)
            ):
                no_import.append(f.name)
        except Exception:
            pass
    if no_import:
        fails.append(f'⚠ {len(no_import)} 个代码文件未 `from params import *`（可能凭印象写裸数字）: {no_import[:5]}')
    return fails


def audit_figure_labels(facts: dict, fig_dir='figures') -> list:
    """Step 4 审计：图脚本 xlabel/ylabel/title 必须含单位且与 facts 一致。"""
    fails = []
    p = Path(fig_dir)
    if not p.exists():
        return []

    # 收集 facts 里的所有合法单位（从 unit_conversions 段、weapons 段字段名等）
    legal_units = set()
    for c in facts.get('unit_conversions', []):
        unit = c.get('si_unit') or ''
        if unit:
            legal_units.add(unit)
        raw = c.get('raw', '')
        # 从 "18kn" 抽 "kn"
        m = re.search(r'\d+(\.\d+)?\s*([a-zA-Z]+)', raw)
        if m:
            legal_units.add(m.group(2))
    # 常见物理/工程单位
    common_units = {'km', 'm', 'cm', 'mm', 's', 'min', 'h', 'kg', 'g', 'kn', 'rad', '°',
                    '%', 'kW', 'W', 'MHz', 'Hz', 'J', 'N'}
    legal_units |= common_units

    # 只检查 xlabel/ylabel（坐标轴标签需单位），title 通常是描述性的，不强制
    LABEL_RE = re.compile(r"(?:xlabel|ylabel|set_xlabel|set_ylabel)\s*\(\s*['\"]([^'\"]+)['\"]")
    for f in p.glob('*.py'):
        try:
            txt = f.read_text(encoding='utf-8')
            for line_no, line in enumerate(txt.splitlines(), 1):
                if line.strip().startswith('#'):
                    continue
                for m in LABEL_RE.finditer(line):
                    label = m.group(1)
                    # 检查是否含单位（圆括号 / 方括号 / 斜杠分隔）
                    has_paren_unit = re.search(r'[(\[]([\w/°%]+)[)\]]', label)
                    has_slash_unit = '/' in label  # 如 "速度/m·s⁻¹"
                    if not (has_paren_unit or has_slash_unit):
                        # 没有单位标注（只 xlabel("时间") 而非 xlabel("时间 (s)")）
                        # 但允许一些明显不需要单位的（如纯类别 / 编号 / 比例）
                        if any(kw in label for kw in ('编号', '索引', 'index', '类型', 'category',
                                                        '比例', 'ratio', '占比', '排名', 'rank')):
                            continue
                        fails.append(f'⚠ {f.name}:{line_no} 标签 "{label}" 缺单位标注')
                        if len(fails) >= 20:
                            return fails
        except Exception:
            pass
    return fails


def audit_figure_legends(facts: dict, fig_dir='figures') -> list:
    """Step 4 审计：图例文字必须能 grep 到 facts 里登记的实体名（entities[].id 或 weapons[].id）。"""
    fails = []
    p = Path(fig_dir)
    if not p.exists():
        return []
    # 收集 facts 中所有"实体名/武器名"作为合法图例词
    legal_terms = set()
    for w in facts.get('weapons', []):
        wid = w.get('id') or ''
        if wid:
            legal_terms.add(wid)
            # 拆下划线后的中英文词
            for part in wid.split('_'):
                if len(part) >= 2:
                    legal_terms.add(part)
    for e in facts.get('entities', []):
        eid = e.get('id') or ''
        if eid:
            legal_terms.add(eid)

    if not legal_terms:
        return []  # facts 没登记实体，跳过

    # 匹配 label='xxx' 关键字参数（必须前面有逗号或空格，不能是 xlabel 的一部分）
    LEGEND_KWARG_RE = re.compile(r"[\s,(]label\s*=\s*['\"]([^'\"]+)['\"]")
    # 匹配 plt.legend([...]) 或 ax.legend(['a','b'])
    LEGEND_CALL_RE = re.compile(r"\.legend\s*\(\s*\[\s*((?:['\"][^'\"]+['\"]\s*,?\s*)+)\]")
    for f in p.glob('*.py'):
        try:
            txt = f.read_text(encoding='utf-8')
            for line_no, line in enumerate(txt.splitlines(), 1):
                if line.strip().startswith('#'):
                    continue
                labels_found = []
                for m in LEGEND_KWARG_RE.finditer(line):
                    labels_found.append(m.group(1))
                for m in LEGEND_CALL_RE.finditer(line):
                    # 抽逗号分隔的多个字符串
                    inner = m.group(1)
                    for s in re.findall(r"['\"]([^'\"]+)['\"]", inner):
                        labels_found.append(s)
                for label in labels_found:
                    # 跳过明显的描述性文字
                    if any(kw in label for kw in ('原始', 'raw', '总计', 'total', '其他', 'other',
                                                    '理论值', '观测值', 'observed', 'predicted')):
                        continue
                    if not any(t in label for t in legal_terms):
                        fails.append(f'⚠ {f.name}:{line_no} 图例 "{label}" 未匹配 facts 登记的任何实体/武器名')
                        if len(fails) >= 20:
                            return fails
        except Exception:
            pass
    return fails


def audit_figure_data_source(fig_dir='figures') -> list:
    """Step 4 审计：图脚本必须从 results.json/all_results.json 读数据，不能 hardcode。
    （与第 8 项 audit_figure_scripts 互补：本项检查"是否真的有 json.load(...)"）"""
    fails = []
    p = Path(fig_dir)
    if not p.exists():
        return []
    for f in p.glob('*.py'):
        try:
            non_comment = _code_only(f.read_text(encoding='utf-8-sig'))
            # 排除明显不需要读 JSON 的脚本（如生成示意图、坐标轴示例）
            if 'plt.plot' not in non_comment and 'plt.scatter' not in non_comment \
                    and 'plt.bar' not in non_comment and 'plt.hist' not in non_comment:
                continue
            # 必须含 json.load( 或 read_json( 或 pd.read_csv(（带括号，是函数调用而非字面文字）
            if 'json.load(' not in non_comment and 'json.loads(' not in non_comment and 'read_json(' not in non_comment \
                    and 'pd.read_csv(' not in non_comment and 'np.load(' not in non_comment:
                fails.append(f'⚠ {f.name} 含绘图代码但未从 JSON/CSV 读数据（疑似硬编码数据）')
                if len(fails) >= 20:
                    return fails
        except Exception:
            pass
    return fails


# ----- 主入口 -----

def _safe(fn, *args):
    """单个子检查自身出错时记一条警告，不让整份审计崩溃（崩溃的退出码 1 会被当成"结果有致命问题"）。"""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 - checker bug, not a result defect
        return [f'⚠ [检查器内部错误] {fn.__name__}: {type(exc).__name__}: {exc}（这不是结果本身的问题，如实报告即可）']


def run_audit(stage='full') -> int:
    """跑审计，返回 exit code（0=通过, 1=拒绝, 2=仅警告）。"""
    facts_path = Path('PROBLEM_FACTS.json')

    # ⛔ paper / figure stage：即使无 PROBLEM_FACTS.json 也能跑（[13]+[14] 独立）
    # 用空 facts 继续，让正文 ↔ results.json 一致性审计 + 事件源归属审计独立可用
    # 适用所有写稿 / 制图 skill（含通用学术 / 课程论文 / 人文社科），无需依赖参数密集型题面
    paper_only_stages = ('paper', 'figure')

    if not facts_path.exists():
        if stage in paper_only_stages:
            facts = {}
            print(f'ℹ PROBLEM_FACTS.json 不存在 — 进入 paper/figure 简化模式：'
                  f'仅跑独立审计（正文结论一致性 + 事件源归属 + 图表标签）')
        else:
            print('⚠ PROBLEM_FACTS.json 不存在，跳过参数保真度审计')
            print('  （如题面参数 ≥ 20 个，请回 comp-prob-analysis 补产 PROBLEM_FACTS.json）')
            return 0
    else:
        try:
            facts = json.loads(facts_path.read_text(encoding='utf-8'))
        except Exception as e:
            print(f'⛔ PROBLEM_FACTS.json JSON 格式错误: {e}')
            return 1

    print(f'=' * 60)
    print(f'facts_audit (stage={stage})  共 {len(extract_numbers_from_facts(facts))} 个数值字段')
    print(f'=' * 60)

    all_fails = []

    def _upstream(items):
        """PROBLEM_FACTS.json 本身的问题只有赛题分析步骤能合法修正；后续步骤只报警告。"""
        if stage in ('prob', 'full'):
            return items
        return [('⚠' + x[1:] + '（赛题分析阶段的事实表问题，本步不要修改 PROBLEM_FACTS.json）')
                if x.startswith('⛔') else x for x in items]

    # 模块 1: 元信息 + schema（仅在有 facts 时跑）
    if facts:
        print('\n[1] 元信息与 Schema 检查')
        fails = _upstream(_safe(audit_meta, facts) + _safe(validate_schema, facts))
        for f in fails:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过')
        all_fails.extend(fails)

        # 模块 2: OCR 客观比对（仅在有 facts 时跑）
        print('\n[2] OCR 客观比对（防虚构）')
        fails = _safe(audit_facts_against_ocr, facts, stage)
        for f in fails:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过')
        all_fails.extend(fails)

        print('\n[2b] 原文摘录对号（数值是否出现在本条 raw_quote 里、摘录是否为原文）')
        fails = _upstream(_safe(audit_quote_alignment, facts))
        for f in fails:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过')
        all_fails.extend(fails)

    # 模块 3: 派生值验算（仅在有 facts 且含 unit_conversions 时跑）
    if facts:
        print('\n[3] 派生值验算')
        fails = _upstream(_safe(validate_derivations, facts))
        for f in fails:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无 unit_conversions 段')
        all_fails.extend(fails)

    # 模块 4: modeling stage 起加入 modeling report 审计
    if facts and stage in ('modeling', 'code', 'full'):
        print('\n[4] MODELING_REPORT.md 数字溯源 + rules 覆盖')
        fails = _safe(audit_modeling_report, facts)
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / MODELING_REPORT.md 暂未生成')
        all_fails.extend(fails)

    if facts and stage == 'modeling' and not Path('code/params.py').is_file():
        notice = '⚠ 编码前请根据 PROBLEM_FACTS.json 生成 code/params.py 并导入求解脚本，编码验收将检查参数来源。'
        print(f'  {notice}')
        all_fails.append(notice)

    # 模块 5-8: code stage 才跑（需要 facts）
    if facts and stage in ('code', 'full'):
        print('\n[5] 代码端审计（裸数字 vs facts）')
        fails = _safe(audit_code_against_facts, facts)
        for f in fails[:10]:
            print(f'  {f}')
        if len(fails) > 10:
            print(f'  ...还有 {len(fails) - 10} 处')
        if not fails:
            print('  ✅ 通过 / 无 code/ 目录')
        all_fails.extend(fails)

        print('\n[6] params.py 强制使用检查')
        fails = _safe(audit_params_py_enforced)
        for f in fails:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无 code/ 目录')
        all_fails.extend(fails)

        print('\n[7] 公式 ↔ 代码实现一致性')
        fails = _safe(audit_modeling_vs_code, facts)
        for f in fails:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无 modeling report 公式符号')
        all_fails.extend(fails)

        print('\n[8] 图脚本数据溯源')
        fails = _safe(audit_figure_scripts, )
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无 figures/ 目录')
        all_fails.extend(fails)

        print('\n[9] 子问题字段隔离')
        fails = _safe(audit_subproblem_isolation, facts)
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无 sub_problems 段')
        all_fails.extend(fails)

    # 模块 10-12: figure stage 才跑
    if stage in ('figure', 'full'):
        print('\n[10] 图表标签单位检查')
        fails = _safe(audit_figure_labels, facts)
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无 figures/ 目录')
        all_fails.extend(fails)

        print('\n[11] 图例与 facts 实体名匹配')
        fails = _safe(audit_figure_legends, facts)
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / facts 无 entities/weapons 段')
        all_fails.extend(fails)

        print('\n[12] 图脚本数据来源（防硬编码）')
        fails = _safe(audit_figure_data_source, )
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无绘图脚本')
        all_fails.extend(fails)

    # 模块 13: paper stage 才跑
    if stage in ('paper', 'full'):
        print('\n[13] 正文结论一致性')
        fails = _safe(audit_conclusion_consistency, facts)
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 暂无正文 / 无明显结论字段')
        all_fails.extend(fails)

        print('\n[14] 事件源归属（防写稿脑补：正文陈述 ↔ events ↔ verb_to_sources）')
        fails = _safe(audit_event_source_attribution, facts)
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无 events + verb_to_sources（不适用本题）')
        all_fails.extend(fails)

        print('\n[15] 正文数字溯源（两位以上小数的数，按显示精度在 results / facts 里找）')
        fails = _safe(audit_paper_numbers_traceability, facts)
        for f in fails[:10]:
            print(f'  {f}')
        if not fails:
            print('  ✅ 通过 / 无正文或无可溯源源（results.json / facts）')
        all_fails.extend(fails)

    # 汇总
    print()
    print('=' * 60)
    fatal = [f for f in all_fails if f.startswith('⛔')]
    warn = [f for f in all_fails if f.startswith('⚠')]
    n_suspicious = len(fatal) + len(warn)
    print(f'汇总: {len(fatal)} 项 ⛔ 拒绝 + {len(warn)} 项 ⚠ 警告  (n_suspicious_numbers={n_suspicious})')

    # 落档 AUDIT_REPORT.md
    report = ['# facts_audit 报告',
              f'\nstage: {stage}',
              f'\nfatal: {len(fatal)}, warn: {len(warn)}',
              '\n## 拒绝项'] + [f'- {x}' for x in fatal] + \
             ['\n## 警告项'] + [f'- {x}' for x in warn]
    _write_report_atomically(Path('AUDIT_REPORT.md'), '\n'.join(report))
    print(f'报告落档: AUDIT_REPORT.md')

    if fatal:
        print('⛔ 存在 fatal 项，不允许进入下一步')
        return 1
    if warn:
        print('⚠ 仅警告项，可继续但建议复查')
        return 2
    print('✅ 全部通过')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', choices=['prob', 'modeling', 'code', 'figure', 'paper', 'full'], default='full',
                        help='prob = Step 1; modeling = Step 2; code = Step 3; figure = Step 4; paper = Step 5; full = 全部')
    args = parser.parse_args()
    sys.exit(run_audit(args.stage))
