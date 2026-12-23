#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""正文超宽/超长表瘦身：超宽省列、超长省行，完整表按形态放附录。

策略（对齐用户决策）：
- 正文不缩字号：超宽表（数据列 > WIDE_COLS）省略中间列（首列+前几列+⋯+末几列）；
  超长表（数据行 > LONG_ROWS）省略中间行（前 5 + ⋮ + 末 3）。
- 完整表存附录，按形态选环境：
  * 又宽又长 → landscape + longtable + \\footnotesize（横排跨页，仅附录内缩字）
  * 仅超长   → longtable（跨页，默认字号，修「长表被页底挡」）
  * 仅超宽   → table[H] + resizebox（缩到页宽，仅附录内缩放）

⛔⛔ 免瘦身白名单（NO_SLIM_PAT）：符号说明表等「索引型」表整表跳过，一行不删。
   它们由 compile_utils.sh 6.6 段转成 longtable 跨页（那里有配套的同款判据，改一处要同步）。
   理由：符号表是全文符号的唯一索引，截断即让中间那些符号在全文再无解释。

用法：python table_slim.py <PAPER_DIR>
"""
import os
import re
import sys

WIDE_COLS = 8    # 数据列 > 8 → 超宽
LONG_ROWS = 20   # 数据行 > 20 → 超长
KEEP_FRONT_COLS, KEEP_BACK_COLS = 3, 2   # 省列：前 3 + ⋯ + 末 2
KEEP_HEAD_ROWS, KEEP_TAIL_ROWS = 5, 3    # 省行：前 5 + ⋮ + 末 3

# 省了哪些行列要说出来（第一档 A5）：以前正文表悄悄少了中间的行列，正文却写"见表 X 中方案 K"，
# 读者在正文表里找不到。现在逐表列出省略的行列和附录位置，并检查正文是否提到了被省掉的行列。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from precompile_guard import note as _note
except Exception:  # 旧运行包没有它：只少一份清单，不影响瘦身本身
    def _note(kind, payload):
        return None

# ⛔⛔ 免瘦身白名单（按 caption 匹配）：这些表的价值就在「完整」，截断即交付缺陷。
#    实测事故：符号说明表 26 行被截成「前 5 行 + ⋮ + 后 3 行」，中间 18 个符号
#    在全文再无解释 —— 读者看到 x_age 只能自己猜。
#    ⛔ 只放「索引/字典型」表；结果数据表不在此列（它们截断后完整版进附录，可接受）。
# ⛔ 判据设计（两轮对抗测试的产物，别退回逐条枚举）：
#   ① 必须加边界，否则误伤结果表 —— 实测「符号表示的求解结果对比」被 `符号\s*表` 命中、
#      「Symbolic Regression Results」被 `[Ss]ymbol` 命中，两张 26 行结果表都被误放行。
#      故中文用负向断言挡掉"表示/表征/表达"，英文用 \b 挡掉 Symbolic（l 与 i 间无词边界）。
#   ② ⛔ 不要逐条枚举完整表名 —— 第一版枚举了 13 条，实测 18 个常见变体里漏 11 个
#      （缩略词表/缩写表/常用符号/符号列表/符号含义/参数含义/变量含义/变量注释/记号表/
#        Glossary/Variable Definitions）。改成【索引词 + 紧邻释义词】的组合式判据。
#   ③ 靠「相邻」把结果表排除掉：「参数取值表」是 参数+取值，不是 参数+表 → 不命中；
#      「不同参数下的目标函数值」同理。这比加一堆负向断言更稳。
#   ④ ⛔ 代价不对称，判据要【偏向保留整表】：
#      误判结果表不截 → 表偏长，但数据齐全，读者不受损；
#      漏判符号表被截 → 中间符号全文再无解释，是交付缺陷。
#      所以宁可多认几张，不许漏认一张。
_NS_IDX = r"符号|变量|参数|记号|术语|缩略[语词]?|缩写"
_NS_EXP = r"说明|定义|一览|列表|含义|注释|对照|注解|表(?!示|征|达)"
NO_SLIM_RE = re.compile(
    r"(?:%s)\s*(?:[与和及]\s*(?:%s)\s*)?(?:%s)" % (_NS_IDX, _NS_IDX, _NS_EXP)
    + r"|常用符号|主要符号|缩略[语词]|缩写"
    + r"|[Nn]omenclature|[Ss]ymbols?\b|[Nn]otations?\b|[Aa]bbreviations?\b"
    + r"|[Gg]lossar(?:y|ies)"
    + r"|(?:[Vv]ariable|[Pp]arameter|[Ss]ymbol)s?\s+[Dd]efinitions?"
)

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass


def parse_colspec(spec):
    """把 tabular 列格式解析成单列符号列表（忽略 | @{} >{} <{} 等装饰）。"""
    cols = []
    i, n = 0, len(spec)
    while i < n:
        ch = spec[i]
        if ch in '| \t':
            i += 1
            continue
        if ch in '@><!':
            i += 1
            if i < n and spec[i] == '{':
                depth = 0
                while i < n:
                    if spec[i] == '{':
                        depth += 1
                    elif spec[i] == '}':
                        depth -= 1
                        if depth == 0:
                            i += 1
                            break
                    i += 1
            continue
        if ch in 'pmb':
            j = i + 1
            if j < n and spec[j] == '{':
                depth, k = 0, j
                while k < n:
                    if spec[k] == '{':
                        depth += 1
                    elif spec[k] == '}':
                        depth -= 1
                        if depth == 0:
                            k += 1
                            break
                    k += 1
                cols.append(spec[i:k])
                i = k
                continue
            cols.append(ch)
            i += 1
            continue
        if ch in 'lcrXS':
            cols.append(ch)
            i += 1
            continue
        i += 1
    return cols


def split_cells(row_text):
    """按未转义的 & 拆单元格（跳过 \\&）。"""
    cells, buf, i, n = [], [], 0, len(row_text)
    while i < n:
        ch = row_text[i]
        if ch == '\\' and i + 1 < n:
            buf.append(row_text[i:i+2])
            i += 2
            continue
        if ch == '&':
            cells.append(''.join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append(''.join(buf))
    return cells


_RULE_RE = re.compile(
    r'(\\(?:top|mid|bottom)rule(?:\[[^\]]*\])?'
    r'|\\cmidrule(?:\([^)]*\))?(?:\{[^}]*\})?(?:\{[^}]*\})?'
    r'|\\hline|\\midrule)')


def split_rows(body):
    """把 tabular body 拆成行元素，返回 (rows, data_rows)。

    ⛔ 先按 \\\\ 拆物理行，再把每行里粘连的规则命令（\\toprule/\\midrule/
       \\bottomrule/\\cmidrule/\\hline）拆成独立元素，避免表头/首数据行
       与规则命令粘在一起被误判为规则行而漏处理。rows 拼接 == 原 body。
    """
    parts = re.split(r'(\\\\)', body)
    coarse, i = [], 0
    while i < len(parts):
        if i + 1 < len(parts) and parts[i+1] == r'\\':
            coarse.append(parts[i] + parts[i+1])
            i += 2
        else:
            coarse.append(parts[i])
            i += 1
    rows = []
    for c in coarse:
        # 把粘连的规则命令拆出来成独立元素
        rows.extend([seg for seg in _RULE_RE.split(c) if seg != ''])

    def is_data(r):
        return ('&' in r and 'toprule' not in r and 'midrule' not in r
                and 'bottomrule' not in r and 'cmidrule' not in r
                and 'hline' not in r and 'vdots' not in r)
    data = [r for r in rows if is_data(r)]
    return rows, data


def is_rule_or_blank(r):
    s = r.strip()
    return (s == '' or 'toprule' in s or 'midrule' in s or 'bottomrule' in s
            or 'cmidrule' in s or 'hline' in s)


def omit_columns(cols, rows, keep_front=KEEP_FRONT_COLS, keep_back=KEEP_BACK_COLS):
    """省略中间列：保留前 keep_front + ⋯ + 末 keep_back。返回 (新colspec, 新rows)。"""
    ncol = len(cols)
    keep_idx = list(range(keep_front)) + list(range(ncol - keep_back, ncol))
    new_cols = cols[:keep_front] + ['c'] + cols[ncol - keep_back:]
    new_colspec = ''.join(new_cols)
    new_rows = []
    for r in rows:
        if is_rule_or_blank(r) or '&' not in r:
            new_rows.append(r)
            continue
        m = re.search(r'\\\\\s*$', r)
        tail = m.group(0) if m else ''
        core = r[:m.start()] if m else r
        cells = split_cells(core)
        if len(cells) < ncol:
            new_rows.append(r)
            continue
        kept = [cells[k] for k in keep_idx[:keep_front]]
        kept.append(r' $\cdots$ ')
        kept += [cells[k] for k in range(ncol - keep_back, ncol)]
        new_rows.append(' & '.join(kept) + tail)
    return new_colspec, new_rows


def omit_rows(rows, data_rows, ncol, keep_head=KEEP_HEAD_ROWS, keep_tail=KEEP_TAIL_ROWS):
    """省略中间行：前 keep_head + ⋮ + 末 keep_tail。

    ⛔ 表头行（第一个 \\midrule 之前的含 & 行）始终保留，且不占 keep_head 名额，
       否则 keep_head=5 会被表头吃掉一个 → 正文只剩 4 行数据。
    """
    def is_body_data(r):
        return '&' in r and not is_rule_or_blank(r) and 'vdots' not in r

    # ⛔ 末 keep_tail 行按【位置】认，不按文本认：与末行同文本的中间行曾被重复输出、顺序错乱。
    seen = False
    body_positions = []
    for idx, r in enumerate(rows):
        if 'midrule' in r or 'hline' in r:
            seen = True
        elif seen and is_body_data(r):
            body_positions.append(idx)
    tail_positions = set(body_positions[-keep_tail:])

    out, count, seen_midrule = [], 0, False
    for idx, r in enumerate(rows):
        if 'midrule' in r or 'hline' in r:
            seen_midrule = True
            out.append(r)
            continue
        if is_body_data(r):
            if not seen_midrule:
                out.append(r)  # 表头，始终保留、不计数
                continue
            count += 1
            if count <= keep_head:
                out.append(r)
            elif count == keep_head + 1:
                out.append('\n' + r'\multicolumn{' + str(ncol) + r'}{c}{$\vdots$} \\')
                if idx in tail_positions:
                    out.append(r)
            elif idx in tail_positions:
                out.append(r)
        else:
            out.append(r)
    return out


def _cell_text(cell):
    """单元格的可读文字（去掉行尾 \\\\、常见格式命令、花括号和 $）。"""
    text = re.sub(r'\\\\\s*$', '', cell.strip())
    text = re.sub(r'\\(?:textbf|textit|emph|mathrm|mathbf|text)\s*\{([^{}]*)\}', r'\1', text)
    text = re.sub(r'\\[A-Za-z]+\*?', '', text)
    text = re.sub(r'[{}$~]', '', text)
    return re.sub(r'\s+', ' ', text).strip()[:30]


def omission_details(rows, ncol, cols_omitted, rows_omitted):
    """正文里被省掉的列（序号, 列名）和行（序号, 行首），与 omit_columns / omit_rows 同一规则。"""
    header, body, seen_rule = [], [], False
    for r in rows:
        if 'midrule' in r or 'hline' in r:
            seen_rule = True
            continue
        if '&' in r and not is_rule_or_blank(r) and 'vdots' not in r:
            if not seen_rule:
                header = header or split_cells(re.sub(r'\\\\\s*$', '', r))
            else:
                body.append(r)
    cols = []
    if cols_omitted:
        for k in range(KEEP_FRONT_COLS, ncol - KEEP_BACK_COLS):
            cols.append((k + 1, _cell_text(header[k]) if k < len(header) else ''))
    omitted = []
    if rows_omitted:
        for i in range(KEEP_HEAD_ROWS, max(KEEP_HEAD_ROWS, len(body) - KEEP_TAIL_ROWS)):
            omitted.append((i + 1, _cell_text(split_cells(body[i])[0])))
    return cols, omitted, len(body)


def build_appendix_entry(full_block, colspec, cap_text, label, is_wide, is_long):
    """按形态生成附录完整表：又宽又长→landscape+longtable；仅长→longtable；仅宽→resizebox。"""
    cap_line = r'\caption{' + cap_text + r'（完整数据）}\label{' + label + '}'
    if is_long:
        # longtable：caption 须在环境内、以 \\ 结束；把 tabular→longtable
        inner = full_block
        lt_begin = r'\begin{longtable}{' + colspec + '}'
        inner = re.sub(r'\\begin\{tabular\}', lambda mm: lt_begin, inner, count=1)
        # 上一步把原 colspec 留在后面，清掉紧跟的 {原spec}
        inner = re.sub(r'(\\begin\{longtable\}\{[^}]*\})\{[^}]*\}', lambda mm: mm.group(1), inner, count=1)
        inner = inner.replace(r'\end{tabular}', r'\end{longtable}')
        # caption 插到第一个 \toprule 前（用 lambda 替换串，避免 \c 被当转义）
        cap_prefix = cap_line + r' \\' + '\n'
        inner, k = re.subn(r'\\toprule', lambda mm: cap_prefix + r'\toprule', inner, count=1)
        if k == 0:
            inner = inner.replace(r'\begin{longtable}{' + colspec + '}',
                                  r'\begin{longtable}{' + colspec + '}\n' + cap_line + r' \\', 1)
        if is_wide:
            return ('\\begin{landscape}\n\\footnotesize\n' + inner.strip('\n')
                    + '\n\\normalsize\n\\end{landscape}\n')
        return inner.strip('\n') + '\n'
    # 仅宽：table[H] + resizebox
    return ('\\begin{table}[H]\n\\centering\n' + cap_line + '\n'
            + '\\resizebox{\\textwidth}{!}{%\n' + full_block + '\n}\n\\end{table}\n')


_CAPTION_RE = re.compile(r'\\caption\s*(\[[^\]]*\])?\s*\{')


def _brace_end(text, open_idx):
    """text[open_idx] == '{'：返回配对 '}' 之后的位置；不配对返回 -1。"""
    depth, i, n = 0, open_idx, len(text)
    while i < n:
        c = text[i]
        if c == '\\':
            i += 2
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def _captions(text, lo, hi):
    """[lo, hi) 内的 \\caption（花括号配对，支持 \\caption[短题]{...}）：[(start, end, 短题, 正文)]。"""
    found = []
    for m in _CAPTION_RE.finditer(text, lo, hi):
        end = _brace_end(text, m.end() - 1)
        if end < 0 or end > hi:
            continue
        found.append((m.start(), end, m.group(1) or '', text[m.end():end - 1]))
    return found


def own_caption(content, t_start, t_end):
    """本表自己的 caption（与 tabular 同在一个 table 环境内，题注可在表上或表下）。

    ⛔ 实测 bug：极短符号表（3 行）后紧跟一个裸 tabular（无 table 环境、无 caption），
       两者相距仅 156 字符 → 裸表继承了「符号说明表」这个 caption，
       于是 26 行结果数据被当符号表整表放行，一行没截。
    ⛔ 实测 bug：改题注时只看"表前最近的一个"，把紧邻上一张表（符号表）的题注改成
       "（部分，完整结果见附录表…）"；题注里带 $\\mathrm{kg}$ 这种嵌套花括号时还被改坏。
    """
    begins = list(re.finditer(r'\\begin\{table\*?\}', content[:t_start]))
    if not begins:
        return None
    env_begin = begins[-1].start()
    if re.search(r'\\end\{table\*?\}', content[env_begin:t_start]):
        return None  # 本表不在 table 环境里
    end_m = re.search(r'\\end\{table\*?\}', content[t_end:])
    env_end = t_end + end_m.start() if end_m else len(content)
    before = _captions(content, env_begin, t_start)
    if before:
        return before[-1]
    after = _captions(content, t_end, env_end)
    return after[0] if after else None


def nearest_caption(content, table_start, table_end=None):
    """取本表自己的 caption 正文；没有返回「完整结果」。"""
    cap = own_caption(content, table_start, table_end if table_end is not None else table_start)
    return cap[3] if cap else '完整结果'


def process_file(fp, label_counter, records=None):
    """计算单个 section 文件的瘦身结果（不写盘），返回 (新内容, [附录条目], 用到landscape, 用到longtable)。

    records 给了就往里追加每张瘦身表省略了什么（供 main 写盘成功后报告）。
    """
    with open(fp, 'r', encoding='utf-8', errors='ignore') as fh:
        content = fh.read()
    original = content
    entries = []
    used_landscape = used_longtable = False
    bn = os.path.basename(fp)
    safe = re.sub(r'[^a-zA-Z0-9]', '_', bn.replace('.tex', ''))

    tab_re = re.compile(r'(\\begin\{tabular\}\{)([^}]*)(\})(.*?)(\\end\{tabular\})', re.DOTALL)
    while True:
        target = None
        for m in tab_re.finditer(content):
            # ⛔ 已被 resizebox 包裹的表（本轮兜底缩放过、或 6.63 处理过）跳过，
            #    否则含合并表头的宽表会被反复选中 → 死循环。
            if 'resizebox' in content[max(0, m.start() - 40):m.start()]:
                continue
            # ⛔⛔ 符号说明表【绝不瘦身】：它是全文符号的唯一索引 —— 读者碰到不认识的
            #    符号就回查这张表。省掉中间行 = 那些符号在全文再无处可查，属交付缺陷。
            #    ⛔ 也不能"完整版进附录"：符号表的用途是随时回查，挪走同样破坏可用性。
            #    超长时的正确做法是 6.6 段把它转成 longtable 跨页（一行不删）。
            #    ⛔ 跳过必须写在这里（finditer 内部）而不是外层 continue ——
            #      外层是 while True + 每轮重新 finditer，外层 continue 会死循环。
            if NO_SLIM_RE.search(nearest_caption(content, m.start(), m.end()) or ''):
                continue
            cols = parse_colspec(m.group(2))
            rows, data = split_rows(m.group(4))
            if len(cols) > WIDE_COLS or len(data) > LONG_ROWS:
                target = m
                break
        if target is None:
            break
        colspec_raw = target.group(2)
        cols = parse_colspec(colspec_raw)
        rows, data = split_rows(target.group(4))
        is_wide = len(cols) > WIDE_COLS
        is_long = len(data) > LONG_ROWS
        # ⛔ 含 \multicolumn/\multirow 的跨列表头无法安全省列（省列后 colspec 与
        #    跨列声明对不齐 → LaTeX "Extra alignment tab" 硬崩）。检测到就禁用省列，
        #    宽度问题改由 resizebox 整体缩放兜底（对齐用户"能省则省、不能省再缩"的取舍）。
        body = target.group(4)
        has_span = ('\\multicolumn' in body) or ('\\multirow' in body)
        can_omit_cols = is_wide and not has_span
        full_block = target.group(0)
        # ⛔ 直接用 match 的绝对位置，不再 content.find() 二次定位（位置算错会把文件切烂）
        t_start, t_end = target.start(), target.end()
        own_cap = own_caption(content, t_start, t_end)
        cap_text = own_cap[3] if own_cap else '完整结果'
        label = 'tab:full_%s_%d' % (safe, label_counter[0])
        label_counter[0] += 1

        # 正文瘦身：能省列先省列，再按需省行；不能省列的宽表用 resizebox 兜底。
        new_cols_list = cols
        work_rows = rows
        if can_omit_cols:
            new_colspec, work_rows = omit_columns(cols, rows)
            new_cols_list = parse_colspec(new_colspec)
        else:
            new_colspec = colspec_raw
        ncol_body = len(new_cols_list)
        if is_long:
            _, work_data = split_rows(''.join(work_rows))
            work_rows = omit_rows(work_rows, work_data, ncol_body)

        # 判断正文是否已「瘦身」（省列或省行）——决定是否需要附录完整表 + 改 caption。
        body_slimmed = can_omit_cols or is_long
        core_block = (target.group(1) + new_colspec + target.group(3)
                      + ''.join(work_rows) + target.group(5))
        if is_wide and not can_omit_cols:
            # 宽但不能省列（含合并表头）：正文整体缩到页宽，避免横向溢出。
            new_block = ('\\resizebox{\\textwidth}{!}{%\n' + core_block + '\n}')
        else:
            new_block = core_block

        # 附录完整表：仅当正文确实瘦身了才需要（resizebox 缩放的正文已含完整数据）。
        if body_slimmed:
            entries.append(build_appendix_entry(full_block, colspec_raw, cap_text,
                                                 label, can_omit_cols, is_long))
            if records is not None:
                o_cols, o_rows, n_body = omission_details(rows, len(cols), can_omit_cols, is_long)
                records.append({'file': bn, 'caption': cap_text, 'label': label,
                                'cols': o_cols, 'rows': o_rows, 'n_rows': n_body, 'n_cols': len(cols)})
            if can_omit_cols and is_long:
                used_landscape = True
            if is_long:
                used_longtable = True

        # 改本表自己的 caption（同一 table 环境内，表上或表下），指向附录完整表。
        # ⛔ 仅当正文确实瘦身（进了附录）才改 caption 引用附录，否则 resizebox 兜底表
        #    会引用一个不存在的 label → 悬空 \ref。
        cap_abs = None
        if body_slimmed and own_cap and '部分' not in own_cap[3]:
            cs, ce, short, inner = own_cap
            cap_abs = (cs, ce, r'\caption' + short + '{' + inner
                       + r'（部分，完整结果见附录表\ref{' + label + r'}）}')

        # 按位置从后往前替换，前面的位置不失效（caption 可能在表前也可能在表后）
        edits = [(t_start, t_end, new_block)]
        if cap_abs:
            edits.append(cap_abs)
        for s, e, text in sorted(edits, key=lambda x: x[0], reverse=True):
            content = content[:s] + text + content[e:]

    return content, entries, used_landscape, used_longtable


def write_appendix(appendix_file, entries):
    """按 label 去重后追加到附录文件。返回新增条数。"""
    existing = set()
    if os.path.exists(appendix_file):
        with open(appendix_file, 'r', encoding='utf-8', errors='ignore') as af:
            existing = set(re.findall(r'\\label\{([^}]*)\}', af.read()))

    def lab(e):
        mm = re.search(r'\\label\{([^}]*)\}', e)
        return mm.group(1) if mm else None

    fresh = [e for e in entries if lab(e) not in existing]
    if not fresh:
        return 0
    mode = 'a' if os.path.exists(appendix_file) else 'w'
    with open(appendix_file, mode, encoding='utf-8') as af:
        if mode == 'w':
            af.write('\\section{完整结果表格}\n\n')
        for e in fresh:
            af.write(e + '\n')
    return len(fresh)


def ensure_package(content, pkg):
    if re.search(r'\\usepackage(\[[^\]]*\])?\{' + re.escape(pkg) + r'\}', content):
        return content, False
    m = re.search(r'\\begin\{document\}', content)
    if not m:
        return content, False
    return content[:m.start()] + '\\usepackage{' + pkg + '}\n' + content[m.start():], True


def inject_input(content):
    """返回 (新内容, 状态)：'already' 已引用附录表 / 'injected' 已插入 / 'none' 找不到插入点。"""
    if re.search(r'\\input\{sections/A_tables(?:\.tex)?\}', content):
        return content, 'already'
    inject = r'\input{sections/A_tables}'
    # ⛔ 替换串用 lambda：inject 里的 \input 当普通替换串会被 re 解析成转义 \i，
    #    直接抛 "bad escape"（15 个模板里 12 个带 A_code，全都走这条路）。
    m = re.search(r'\\input\{sections/A_code(?:\.tex)?\}', content)
    if m:
        return content[:m.start()] + inject + '\n' + content[m.start():], 'injected'
    inputs = list(re.finditer(r'\\input\{[^}]*\}', content))
    if inputs:
        last = inputs[-1]
        return content[:last.end()] + '\n' + inject + content[last.end():], 'injected'
    m = re.search(r'\\end\{document\}', content)
    if m:
        return content[:m.start()] + inject + '\n' + content[m.start():], 'injected'
    return content, 'none'


_GENERIC_LABELS = {'合计', '总计', '小计', '平均', '均值', '平均值', '其他', '其它', '总和', '总体',
                   'total', 'sum', 'mean', 'average', 'other', 'others', 'all'}
_TABLE_LIKE_RE = re.compile(
    r'\\begin\{(table\*?|tabular\*?|tabularx|longtable\*?|figure\*?)\}[\s\S]*?\\end\{\1\}')


def _distinctive(label):
    """够特别、在正文里出现多半就是在说这一行/列的标签（纯数字、年份、"合计"等不算）。"""
    text = label.strip()
    if len(text) < 2 or text.lower() in _GENERIC_LABELS:
        return False
    if not re.search(r'[A-Za-z\u4e00-\u9fff]', text):
        return False
    return not re.fullmatch(r'[\d\s.,%:：\-–—/()（）年月日号第]+', text)


def _blank(match):
    return re.sub(r'[^\n]', ' ', match.group(0))


def omitted_mentions(sections, records, limit=12):
    """正文（表格外、注释外）提到被省略行列的位置：[(文件, 行号, 文字, 记录)]。"""
    found = []
    for name in sorted(os.listdir(sections)):
        if not name.endswith('.tex') or re.search(r'appendix|a_code|a_tables|附录', name.lower()):
            continue
        try:
            with open(os.path.join(sections, name), 'r', encoding='utf-8', errors='ignore') as fh:
                text = fh.read()
        except OSError:
            continue
        lines = []
        for line in text.split('\n'):
            cut = re.search(r'(?<!\\)%', line)
            lines.append(line[:cut.start()] if cut else line)
        text = _TABLE_LIKE_RE.sub(_blank, '\n'.join(lines))
        for rec in records:
            labels = [label for _, label in rec['rows']] + [name_ for _, name_ in rec['cols']]
            for label in dict.fromkeys(labels):
                if not _distinctive(label):
                    continue
                hit = text.find(label)
                if hit >= 0:
                    found.append((name, text.count('\n', 0, hit) + 1, label, rec))
                    if len(found) >= limit:
                        return found
    return found


def _span(items):
    numbers = [n for n, _ in items]   # 省略的总是中间连续的一段
    return str(numbers[0]) if len(numbers) == 1 else '%d–%d' % (numbers[0], numbers[-1])


def report_omissions(paper_dir, sections, records):
    """写盘成功后逐表说明省了什么、完整表在哪，并提示正文里提到被省部分的地方。"""
    for rec in records:
        parts = []
        if rec['cols']:
            names = '、'.join(n for _, n in rec['cols'] if n) or '无列名'
            parts.append('第 %s 列（%s）' % (_span(rec['cols']), names))
        if rec['rows']:
            labels = [label for _, label in rec['rows'] if label]
            shown = '、'.join(labels[:5]) + ('…' if len(labels) > 5 else '')
            parts.append('第 %s 行（共 %d 行%s）' % (_span(rec['rows']), len(rec['rows']),
                                                  '，行首：' + shown if shown else ''))
        summary = ('表「%s」：正文省略了%s；完整表在附录（表\\ref{%s}）'
                   % (rec['caption'], '、'.join(parts) or '部分内容', rec['label']))
        print('  %s：%s' % (rec['file'], summary))
        _note('table_slim', {'file': os.path.join(paper_dir, 'sections', rec['file']).replace('\\', '/'),
                             'summary': summary})
    for name, line, label, rec in omitted_mentions(sections, records):
        advice = '读者在正文表里找不到它；把这句改为引用附录完整表（表\\ref{%s}），或把这一行/列留在正文表里' % rec['label']
        print('  ⚠ %s 第 %d 行提到「%s」，它在正文表「%s」里被省略了：%s' % (name, line, label, rec['caption'], advice))
        _note('table_slim_ref', {'file': os.path.join(paper_dir, 'sections', name).replace('\\', '/'),
                                 'line': line, 'text': label, 'table': rec['caption'], 'advice': advice})


def main():
    paper_dir = sys.argv[1] if len(sys.argv) > 1 else 'paper'
    sections = os.path.join(paper_dir, 'sections')
    main_tex = os.path.join(paper_dir, 'main.tex')
    appendix_file = os.path.join(sections, 'A_tables.tex')
    if not os.path.isdir(sections):
        return

    # ⛔ 全部先在内存里算完，确认附录一定会被正文引用后才写盘。
    #    旧版逐个 section 先写回截断后的表，最后注入 \input 失败 → 正文只剩首尾几行，
    #    附录没接上，完整数据从论文里消失（异常还被 compile_utils 吞掉）。
    label_counter = [0]
    records = []
    all_entries = []
    pending = []  # (path, new_content, name, n_entries)
    any_landscape = any_longtable = False
    for name in sorted(os.listdir(sections)):
        if not name.endswith('.tex'):
            continue
        low = name.lower()
        if re.search(r'appendix|a_code|a_tables|附录', name) or 'appendix' in low:
            continue
        fp = os.path.join(sections, name)
        with open(fp, 'r', encoding='utf-8', errors='ignore') as fh:
            original = fh.read()
        new_content, entries, lsc, ltb = process_file(fp, label_counter, records)
        if new_content != original:
            pending.append((fp, new_content, name, len(entries)))
        all_entries.extend(entries)
        any_landscape = any_landscape or lsc
        any_longtable = any_longtable or ltb

    if not pending:
        return

    mc = mc_new = None
    if all_entries:
        # 只有真有完整表进附录时才动 main.tex（仅 resizebox 兜底的表不需要附录）
        if os.path.exists(main_tex):
            with open(main_tex, 'r', encoding='utf-8', errors='ignore') as fh:
                mc = fh.read()
        mc_new, status = inject_input(mc) if mc is not None else (None, 'none')
        if status == 'none':
            print('  ⚠ 找不到 main.tex 或附录插入点，完整表无处安放：本轮不瘦身，正文表格保持原样')
            return
        mc_new, _ = ensure_package(mc_new, 'longtable')
        mc_new, _ = ensure_package(mc_new, 'float')
        if any_landscape:
            mc_new, _ = ensure_package(mc_new, 'pdflscape')

    # 写盘顺序：附录 → main.tex → 正文；任一步失败就把已写的恢复原样。
    backups = {}
    try:
        if all_entries:
            if os.path.exists(appendix_file):
                with open(appendix_file, 'r', encoding='utf-8', errors='ignore') as fh:
                    backups[appendix_file] = fh.read()
            else:
                backups[appendix_file] = None
            added = write_appendix(appendix_file, all_entries)
            print('  附录新增 %d 个完整表' % added)
        if mc_new is not None and mc_new != mc:
            backups[main_tex] = mc
            with open(main_tex, 'w', encoding='utf-8') as fh:
                fh.write(mc_new)
            print('  main.tex：已注入宏包/附录引用')
        for fp, new_content, name, n_entries in pending:
            with open(fp, 'r', encoding='utf-8', errors='ignore') as fh:
                backups[fp] = fh.read()
            with open(fp, 'w', encoding='utf-8') as fh:
                fh.write(new_content)
            print('  slimmed: %s (%d 个完整表移入附录)' % (name, n_entries))
    except Exception:
        for path, old in backups.items():
            try:
                if old is None:
                    if os.path.exists(path):
                        os.remove(path)
                else:
                    with open(path, 'w', encoding='utf-8') as fh:
                        fh.write(old)
            except OSError:
                pass
        raise
    # 只在全部写盘成功后报告：中途失败已整体恢复原样，此时没有任何表被省略
    report_omissions(paper_dir, sections, records)


if __name__ == '__main__':
    main()
