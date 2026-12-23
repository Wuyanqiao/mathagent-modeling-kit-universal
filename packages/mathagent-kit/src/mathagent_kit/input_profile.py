"""Bounded, read-only previews of data structure. No rows are exported or executed."""
from __future__ import annotations

from collections import Counter
import csv
import datetime as dt
import io
from itertools import islice
import math
import re
import zipfile

MAX_ROWS = 200
MAX_COLS = 24
MAX_BYTES = 512_000
MAX_FILES = 4


def _value_type(value):
    if value is None or not str(value).strip():
        return "blank"
    text = str(value).strip()
    if text.startswith("="):
        return "formula"
    if text.lower() in ("na","nan","n/a","null","none","-inf","inf","#n/a","#div/0!"):
        return "missing_marker"
    if isinstance(value, (dt.datetime, dt.date)) or re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}\b", text):
        try:
            dt.datetime.fromisoformat(text.replace("/", "-"))
            return "datetime"
        except ValueError:
            pass
    try:
        return "numeric" if math.isfinite(float(text)) else "missing_marker"
    except (TypeError, ValueError, OverflowError):
        return "text"


def _describe(rows, *, truncated=False):
    rows = iter(rows)
    first = next(rows, None)
    if first is None:
        return {"sampled_rows": 0, "empty": True, "truncated": truncated}
    # Row 1 is only a header candidate. Do not echo arbitrary cell contents to the host.
    width = min(len(first), MAX_COLS)
    counts = [Counter() for _ in range(width)]
    dates = [[] for _ in counts]
    sampled = ragged = 0
    seen = set()
    numeric = [[] for _ in counts]
    for row in islice(rows, MAX_ROWS+1):
        if sampled == MAX_ROWS:
            truncated = True
            break
        ragged += len(first) != len(row)
        sampled += 1
        seen.add(tuple(str(x) for x in row[:MAX_COLS]))
        for i in range(width):
            value = row[i] if i < len(row) else None
            kind = _value_type(value)
            counts[i][kind] += 1
            if kind == "numeric":
                numeric[i].append(float(value))
            if kind == "datetime":
                dates[i].append(dt.datetime.fromisoformat(str(value).strip().replace("/", "-")))
    summary = []
    for i, counter in enumerate(counts):
        item = {"index": i+1, "types": dict(counter)}
        # Report diagnostics, never column contents or individual records.
        item["has_unit_hint"] = bool(re.search(r"[\[(（].+?[\])）]|[%‰°]", str(first[i])))
        if len(numeric[i]) >= 4:
            from statistics import quantiles
            q1, _, q3 = quantiles(numeric[i], n=4, method="inclusive")
            margin = 1.5 * (q3-q1)
            item["constant"] = len(set(numeric[i])) == 1
            item["outside_iqr_fences"] = sum(not q1-margin <= x <= q3+margin for x in numeric[i])
        if len(dates[i]) > 1:
            try:
                gaps = [(b-a).total_seconds() for a,b in zip(dates[i],dates[i][1:])]
                item.update(non_increasing=any(g <= 0 for g in gaps), irregular=len(set(gaps)) > 1)
                if len(set(gaps)) == 1 and gaps[0] > 0:
                    item["interval_seconds"] = gaps[0]
            except TypeError:
                item["mixed_timezones"] = True
        summary.append(item)
    return {"sampled_rows":sampled, "duplicate_prefix_rows":sampled-len(seen), "header_width":len(first), "ragged_rows":ragged,
            "blank_headers":sum(_value_type(k)=="blank" for k in first[:width]),
            "truncated":bool(truncated or len(first)>MAX_COLS), "columns":summary}


def _delimited(path):
    with path.open("rb") as stream:
        buf = stream.read(MAX_BYTES+1)
    return delimited_bytes(buf, path.suffix)


def delimited_bytes(buf, suffix):
    truncated = len(buf) > MAX_BYTES
    if truncated:
        buf = buf[:MAX_BYTES].rpartition(b"\n")[0]
        if not buf:
            raise ValueError("no complete record")
    encodings = ("utf-16",) if buf.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig","gb18030")
    for codec in encodings:
        try:
            text = buf.decode(codec)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("unknown encoding")
    if "\x00" in text:
        raise ValueError("binary data")
    try:
        delimiter = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = "\t" if suffix.lower()==".tsv" else ","
    rows = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
    return dict(encoding=codec, delimiter=delimiter, **_describe(rows, truncated=truncated))


def _xlsx(path):
    if path.stat().st_size > 8_000_000:
        raise ValueError("large workbook")
    with zipfile.ZipFile(path) as archive:
        if sum(f.file_size for f in archive.infolist()) > 32_000_000:
            raise ValueError("large workbook")
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        sheets = []
        for index, sheet in enumerate(book.worksheets[:3], 1):
            rows = sheet.iter_rows(max_row=MAX_ROWS+2 if not sheet.max_row else min(sheet.max_row,MAX_ROWS+2),
                                   max_col=min(MAX_COLS, sheet.max_column or MAX_COLS), values_only=True)
            sheets.append(dict(sheet_index=index, declared_shape=[sheet.max_row,sheet.max_column],
                               **_describe(rows, truncated=(sheet.max_column or 0)>MAX_COLS)))
        return {"sheet_count":len(book.worksheets), "sheets":sheets, "truncated":len(book.worksheets)>3}
    finally:
        book.close()


def inspect(files):
    """Sample selected local tables only. All findings are prompts, never permissions."""
    tables = sorted(p for p in files if p.suffix.lower() in (".csv",".tsv",".xlsx"))
    if not tables:
        return {}
    reports, flags = [], set()
    for path in tables[:MAX_FILES]:
        try:
            result = _xlsx(path) if path.suffix.lower()==".xlsx" else _delimited(path)
        except Exception as exc:  # optional input, including corrupt third-party workbook parsers
            reports.append({"file":path.name, "status":"manual_review", "reason":type(exc).__name__})
            flags.add("部分表格无法安全抽样，需人工核对格式、损坏或依赖缺失。")
            continue
        reports.append(dict(file=path.name,status="sampled",**result))
        for sample in result.get("sheets",[result]):
            if sample.get("duplicate_prefix_rows"):
                flags.add("抽样记录存在相同字段组合。核实主键、重复测量和分组划分，勿直接去重。")
            if any(c.get("constant") or c.get("outside_iqr_fences") for c in sample.get("columns", [])):
                flags.add("发现常量列或四分位距筛查的可疑值。复查量纲、取样偏差与极值影响，保留原记录。")
            if sample.get("ragged_rows") or sample.get("blank_headers"):
                flags.add("检查表头、合并单元格或不等长记录，确认每个变量的单位。")
            for col in sample.get("columns",[]):
                if "blank" in col["types"] or "missing_marker" in col["types"]:
                    flags.add("发现空值或缺失标记，确认含义和处理方式，避免把待填结果模板当作观测。")
                if "formula" in col["types"]:
                    flags.add("检测到公式，未执行或刷新。核实公式引用与缓存值。")
                if "datetime" in col["types"]:
                    flags.add("存在时间列。按决策时刻区分已知、预测、实际观测与事后参照，核对发布时间。")
                if col.get("non_increasing") or col.get("irregular") or col.get("mixed_timezones"):
                    flags.add("时间间隔不一、时点重复或时区混用，划分数据前先检查粒度与分组。")
    return {"tables":reports,"total_files":len(tables),"suggestions":sorted(flags),
            "limits":"仅读取前四个表格，各取前三张工作表、前24列。假定首行为表头，抽样其后最多200行。未回传数据行，不代表全量检查。"}
