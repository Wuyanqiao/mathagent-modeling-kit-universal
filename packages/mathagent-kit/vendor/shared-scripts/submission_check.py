# -*- coding: utf-8 -*-
"""大数据竞赛结果文件核对：题目要求的结果文件有没有按规定交出来。

两种用法（都在工作区根目录运行）：
  python _utils/submission_check.py spec     # 赛题分析步骤：核对 SUBMISSION_SPEC.json 本身写得对不对
  python _utils/submission_check.py results  # 编程步骤：按 SUBMISSION_SPEC.json 逐个核对 submission/ 下的结果文件

SUBMISSION_SPEC.json 由赛题分析步骤从题面整理，每一项都要附题面原文（raw_quote）：
  {
    "schema": 1,
    "result_files": [
      {"id": "R1", "subproblem": 2, "path": "submission/result.csv", "format": "csv",
       "columns": ["id", "label"], "key_column": "id",
       "key_source": {"file": "user_data/test.csv", "column": "id"},
       "expected_rows": null, "encoding": null, "sheet": null,
       "value_rules": {"label": {"type": "int", "allowed": [0, 1], "nullable": false}},
       "raw_quote": "将测试集预测结果按 id,label 两列保存为 result.csv"}
    ],
    "paper_tables": [{"id": "T1", "subproblem": 1, "title": "表1 ……", "raw_quote": "……"}],
    "metrics": [{"name": "F1", "subproblem": 2, "raw_quote": "……"}]
  }
编号按文件名对应时（如"对 predict 文件夹里的每张图片给出预测"），key_source 写文件夹：
  {"dir": "user_data/数据/predict", "pattern": "*.png"}       编号 = 文件名（含扩展名）
  可加 "strip_extension": true（编号不带扩展名）、"recursive": true（含子文件夹，编号为相对路径）。
  解压时被缩短保存的长文件名，会按解压目录里的「长文件名对照.csv」还原成原名再比对。
数据留在用户电脑上（电脑访问开着、记了数据位置）时，key_source 写那里的完整路径（D:/比赛/test.csv），只读核对。

只核"零歧义"的事实：文件在不在、能不能读、列名/列序、行数、编号是否与测试集一一对应、
取值是否落在规定范围。模型好不好不在这里判。

退出码：0=通过（可能有提醒） 1=有不符项（❌ 开头的行） 2=没有 SUBMISSION_SPEC.json，无从核对
默认把明细写进 SUBMISSION_CHECK.json；后台复核时加 --no-write，只读不写。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SPEC_NAME = "SUBMISSION_SPEC.json"
REPORT_NAME = "SUBMISSION_CHECK.json"
FORMATS = {
    "csv": (".csv",),
    "tsv": (".tsv", ".txt"),
    "txt": (".txt", ".csv"),
    "xlsx": (".xlsx",),
    "xls": (".xls",),
    "json": (".json",),
}
VALUE_TYPES = {"int", "float", "number", "str", "string", "bool", "category"}
ENCODINGS = ("utf-8-sig", "utf-8", "gb18030")
RENAME_MAP = "长文件名对照.csv"   # 与后台解压（archive_import.RENAME_MAP_NAME）同名
EXAMPLES = 5
csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))


class SpecError(Exception):
    pass


# --------------------------------------------------------------------------- 读表


def _decode_attempts(path: Path, encoding: str | None):
    if encoding:
        return (encoding,)
    return ENCODINGS


def _open_text(path: Path, encoding: str | None):
    """按指定编码（未指定时依次试 utf-8-sig/utf-8/gb18030）读出整份文本的流。"""
    with path.open("rb") as stream:
        header = stream.read(8)
    if path.suffix.lower() in {".xlsx", ".xls", ".pdf", ".docx"} or header.startswith(
            (b"%PDF-", b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
        raise SpecError("二进制附件不能按文本表格读取，请核对 format 与文件类型")
    last = None
    for enc in _decode_attempts(path, encoding):
        try:
            with open(path, "r", encoding=enc, newline="") as handle:
                # 读一遍确认能完整解码；结果文件通常不大，超大文件也只是线性扫描
                for _ in iter(lambda: handle.read(1 << 20), ""):
                    pass
            return open(path, "r", encoding=enc, newline=""), enc
        except (UnicodeDecodeError, LookupError) as exc:
            last = exc
    raise SpecError(f"无法按 {encoding or '/'.join(ENCODINGS)} 解码（{type(last).__name__}）")


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_table(path: Path, fmt: str, *, encoding: str | None = None, sheet: str | None = None,
               columns_only: bool = False):
    """返回 (表头, 行迭代器, 实际编码)。行是字符串列表；columns_only 时只读表头。"""
    fmt = (fmt or "").lower()
    if fmt in ("csv", "tsv", "txt"):
        handle, used = _open_text(path, encoding)
        sample = handle.read(65536)
        handle.seek(0)
        first_line = sample.splitlines()[0] if sample else ""
        if fmt == "tsv":
            delimiter = "\t"
        elif fmt == "csv" and "," in first_line:
            delimiter = ","  # 题目说 csv 就是逗号；嗅探会被正文里的分号/竖线带偏
        else:
            try:
                delimiter = csv.Sniffer().sniff(sample, delimiters=",\t;|").delimiter
            except csv.Error:
                delimiter = ","
        reader = csv.reader(handle, delimiter=delimiter)
        try:
            header = [h.strip().lstrip("﻿") for h in next(reader)]
        except StopIteration:
            handle.close()
            return [], iter(()), used

        def rows():
            try:
                for row in reader:
                    yield [c.strip() for c in row]
            finally:
                handle.close()
        if columns_only:
            handle.close()
            return header, iter(()), used
        return header, rows(), used
    if fmt == "xlsx":
        try:
            import openpyxl
        except ImportError as exc:
            raise SpecError("缺 openpyxl，无法读取 xlsx") from exc
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        if sheet:
            if sheet not in book.sheetnames:
                book.close()
                raise SpecError(f"没有名为「{sheet}」的工作表（现有：{'、'.join(book.sheetnames)}）")
            ws = book[sheet]
        else:
            ws = book.worksheets[0]
        iterator = ws.iter_rows(values_only=True)
        try:
            header = [_cell(v) for v in next(iterator)]
        except StopIteration:
            book.close()
            return [], iter(()), None
        while header and header[-1] == "":
            header.pop()

        def rows():
            try:
                for values in iterator:
                    cells = [_cell(v) for v in values][:max(len(header), 1)]
                    if any(cells):
                        yield cells + [""] * (len(header) - len(cells))
            finally:
                book.close()
        if columns_only:
            book.close()
            return header, iter(()), None
        return header, rows(), None
    if fmt == "xls":
        try:
            import pandas as pd
            frame = pd.read_excel(path, sheet_name=sheet or 0, dtype=str, keep_default_na=False)
        except Exception as exc:
            raise SpecError(f"无法读取 xls（{type(exc).__name__}）") from exc
        header = [str(c).strip() for c in frame.columns]
        return header, ([_cell(v) for v in row] for row in frame.itertuples(index=False)), None
    if fmt == "json":
        handle, used = _open_text(path, encoding)
        with handle:
            try:
                data = json.load(handle)
            except ValueError as exc:
                raise SpecError(f"不是合法 JSON（{exc.msg}，第 {exc.lineno} 行）") from exc
        if isinstance(data, dict):
            for key in ("data", "results", "predictions", "records"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            return None, iter(()), used  # 结构自由的 JSON：只核能否解析
        header: list[str] = []
        for item in data:
            for key in item:
                if str(key) not in header:
                    header.append(str(key))
        return header, ([_cell(item.get(h)) for h in header] for item in data), used
    raise SpecError(f"不支持的格式 {fmt}")


# --------------------------------------------------------------------------- 取值规则


def _is_missing(text: str) -> bool:
    return text == "" or text.lower() in {"nan", "none", "null", "na", "n/a"}


def _as_number(text: str):
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _normalize_key(text: str) -> str:
    """只抹掉表格软件写出的 "12.0" 尾巴；前导零（"007"）是编号的一部分，必须原样比对。"""
    text = text.strip()
    match = re.fullmatch(r"([+-]?\d+)\.0+", text)
    return match.group(1) if match else text


def _value_problem(text: str, rule: dict) -> str | None:
    if _is_missing(text):
        return None if rule.get("nullable", False) else "空值"
    kind = str(rule.get("type") or "").lower()
    number = _as_number(text)
    if kind == "int" and (number is None or not number.is_integer()):
        return "不是整数"
    if kind in ("float", "number") and number is None:
        return "不是数值"
    if kind == "bool" and text.lower() not in {"0", "1", "true", "false"}:
        return "不是布尔值"
    allowed = rule.get("allowed")
    if isinstance(allowed, list) and allowed:
        normalized = {_normalize_key(_cell(a)) for a in allowed}
        if _normalize_key(text) not in normalized:
            return "不在允许取值内"
    if number is not None:
        low, high = rule.get("min"), rule.get("max")
        if isinstance(low, (int, float)) and number < low:
            return f"小于下限 {low}"
        if isinstance(high, (int, float)) and number > high:
            return f"大于上限 {high}"
    pattern = rule.get("pattern")
    if isinstance(pattern, str) and pattern:
        try:
            if not re.fullmatch(pattern, text):
                return "不符合格式要求"
        except re.error:
            return None
    return None


# --------------------------------------------------------------------------- 规范核对


def _inside(root: Path, rel: str) -> Path | None:
    rel = str(rel or "").replace("\\", "/").strip()
    if not rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel) or ".." in rel.split("/"):
        return None
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path


def _place_roots(root: Path) -> list[Path]:
    """电脑访问开着时用户电脑上的数据位置（跑步骤时读环境变量 MH_COMPUTER_ACCESS，后台复核时读工作区
    .mh/computer_access.json）。只用来读编号来源，结果文件仍只认工作区。"""
    raw = os.environ.get("MH_COMPUTER_ACCESS") or ""
    if not raw:
        try:
            raw = (root / ".mh" / "computer_access.json").read_text(encoding="utf-8")
        except OSError:
            return []
    try:
        policy = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(policy, dict) or policy.get("enabled") is not True:
        return []
    out = []
    for place in policy.get("places") or []:
        if isinstance(place, dict) and isinstance(place.get("path"), str):
            try:
                out.append(Path(place["path"]).resolve())
            except OSError:
                continue
    return out


def _source_path(root: Path, rel: str) -> Path | None:
    """编号来源：工作区里的相对路径；数据留在电脑上时也可以是数据位置里的完整路径（D:/…）。"""
    path = _inside(root, rel)
    if path is not None:
        return path
    text = str(rel or "").replace("\\", "/").strip()
    if not re.match(r"^[A-Za-z]:/", text):
        return None
    try:
        resolved = Path(text).resolve()
    except OSError:
        return None
    return resolved if any(resolved.is_relative_to(p) for p in _place_roots(root)) else None


def _quote_ok(entry: dict) -> bool:
    quote = entry.get("raw_quote")
    return isinstance(quote, str) and len(quote.strip()) >= 4


def load_spec(root: Path) -> dict:
    path = root / SPEC_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise
    except ValueError as exc:
        raise SpecError(f"{SPEC_NAME} 不是合法 JSON（{exc}）") from exc
    if not isinstance(data, dict):
        raise SpecError(f"{SPEC_NAME} 顶层必须是对象")
    return data


def validate_spec(root: Path, spec: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if spec.get("schema") not in (1, "1"):
        errors.append("schema 必须是 1")
    files = spec.get("result_files", [])
    tables = spec.get("paper_tables", [])
    metrics = spec.get("metrics", [])
    for name, value in (("result_files", files), ("paper_tables", tables), ("metrics", metrics)):
        if not isinstance(value, list):
            errors.append(f"{name} 必须是列表")
    if errors:
        return errors, warnings
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    for index, entry in enumerate(files, 1):
        label = f"result_files 第 {index} 项"
        if not isinstance(entry, dict):
            errors.append(f"{label} 必须是对象")
            continue
        rid = str(entry.get("id") or "").strip()
        label = f"结果文件 {rid or f'#{index}'}"
        if not rid:
            errors.append(f"{label} 缺 id")
        elif rid in seen_ids:
            errors.append(f"{label} id 重复")
        seen_ids.add(rid)
        rel = str(entry.get("path") or "").replace("\\", "/").strip()
        fmt = str(entry.get("format") or "").lower()
        if not rel.startswith("submission/") or _inside(root, rel) is None:
            errors.append(f"{label} 的 path 必须是 submission/ 下的相对路径：{rel or '空'}")
        elif rel.lower() in seen_paths:
            errors.append(f"{label} 与其他结果文件路径重复：{rel}")
        seen_paths.add(rel.lower())
        if fmt not in FORMATS:
            errors.append(f"{label} 的 format 必须是 {'/'.join(FORMATS)} 之一：{fmt or '空'}")
        elif rel and not rel.lower().endswith(FORMATS[fmt]):
            errors.append(f"{label} 的文件扩展名与 format={fmt} 不符：{rel}")
        if not _quote_ok(entry):
            errors.append(f"{label} 缺题面原文 raw_quote（要能指出题目哪句话要求交这个文件）")
        columns = entry.get("columns", [])
        if not isinstance(columns, list):
            errors.append(f"{label} 的 columns 应为列表，题面未限定列名时可省略或填 []")
            columns = []
        elif any(not isinstance(c, str) or not c.strip() for c in columns):
            errors.append(f"{label} 的 columns 中每个列名都必须是非空字符串")
            columns = []
        elif len({c.strip() for c in columns}) != len(columns):
            errors.append(f"{label} 的 columns 有重复列名")
        key = entry.get("key_column")
        if key is not None and (not isinstance(key, str) or not key.strip()):
            errors.append(f"{label} 的 key_column 必须是列名或 null")
            key = None
        if key and columns and key not in columns:
            errors.append(f"{label} 的 key_column「{key}」不在 columns 里")
        source = entry.get("key_source")
        if source is not None:
            if not key:
                errors.append(f"{label} 写了 key_source 却没有 key_column")
            elif isinstance(source, dict) and source.get("dir"):
                _keys, problem = _dir_keys(root, source)
                if problem:
                    errors.append(f"{label} 的 key_source {problem}")
            elif not isinstance(source, dict) or not source.get("file") or not source.get("column"):
                errors.append(f"{label} 的 key_source 要写成 {{\"file\": \"user_data/…\", \"column\": \"…\"}}"
                              "（数据留在电脑上的数据位置时写完整路径 D:/…）；"
                              "按文件名对应的写 {\"dir\": \"user_data/…\", \"pattern\": \"*.png\"}")
            else:
                src = _source_path(root, source["file"])
                if src is None or not src.is_file():
                    errors.append(f"{label} 的 key_source 文件不存在：{source['file']}")
                else:
                    src_fmt = source.get("format") or src.suffix.lower().lstrip(".")
                    try:
                        header, _, _ = read_table(src, "csv" if src_fmt == "txt" else src_fmt,
                                                  sheet=source.get("sheet"), columns_only=True)
                        if header is not None and source["column"] not in header:
                            errors.append(f"{label} 的 key_source 列「{source['column']}」不在 {source['file']} 的表头里"
                                          f"（表头：{'、'.join(header[:12])}）")
                    except SpecError as exc:
                        if "不支持的格式" in str(exc):
                            warnings.append(f"{label} 的 key_source 是 {src_fmt} 格式，本检查读不了，"
                                            "编号是否一一对应需在代码里自行核对")
                        else:
                            errors.append(f"{label} 的 key_source 读不了：{exc}")
                    except Exception as exc:
                        warnings.append(f"{label} 的 key_source 暂时读不了（{type(exc).__name__}），结果核对时再试")
        rows = entry.get("expected_rows")
        if rows is not None and (not isinstance(rows, int) or isinstance(rows, bool) or rows <= 0):
            errors.append(f"{label} 的 expected_rows 必须是正整数或 null")
        rules = entry.get("value_rules", {})
        if not isinstance(rules, dict):
            errors.append(f"{label} 的 value_rules 必须是对象")
        else:
            for column, rule in rules.items():
                if columns and column not in columns:
                    errors.append(f"{label} 的 value_rules 列「{column}」不在 columns 里")
                if not isinstance(rule, dict):
                    errors.append(f"{label} 的 value_rules「{column}」必须是对象")
                elif rule.get("type") and str(rule["type"]).lower() not in VALUE_TYPES:
                    errors.append(f"{label} 的 value_rules「{column}」type 只能是 {'/'.join(sorted(VALUE_TYPES))}")
        if fmt in ("xlsx", "xls") and entry.get("sheet") is not None and not isinstance(entry.get("sheet"), str):
            errors.append(f"{label} 的 sheet 必须是工作表名或 null")
    for index, entry in enumerate(tables, 1):
        if not isinstance(entry, dict) or not str(entry.get("title") or "").strip():
            errors.append(f"paper_tables 第 {index} 项缺 title")
        elif not _quote_ok(entry):
            errors.append(f"正文结果表「{entry.get('title')}」缺题面原文 raw_quote")
    for index, entry in enumerate(metrics, 1):
        if not isinstance(entry, dict) or not str(entry.get("name") or "").strip():
            errors.append(f"metrics 第 {index} 项缺 name")
        elif not _quote_ok(entry):
            warnings.append(f"评价指标「{entry.get('name')}」没附题面原文：若是自己选的指标，正文要说明理由")
    if not files and not tables:
        warnings.append("没有登记任何结果文件或正文结果表：请再确认题面确实没有要求提交预测结果/结果表")
    return errors, warnings


# --------------------------------------------------------------------------- 结果核对


def _renamed_back(root: Path, folder: Path) -> dict[Path, Path]:
    """解压时被缩短保存的文件：{实际保存的路径: 原来的路径}，按从 folder 往上找到的对照表还原。"""
    mapping: dict[Path, Path] = {}
    base = root.resolve()
    current = folder.resolve()
    while True:
        table = current / RENAME_MAP
        if table.is_file():
            try:
                rows = list(csv.reader(io.StringIO(table.read_text(encoding="utf-8-sig"))))
            except (OSError, UnicodeDecodeError, csv.Error):
                rows = []
            for row in rows[1:]:
                if len(row) >= 2 and row[0].strip() and row[1].strip():
                    mapping[(current / row[1].strip()).resolve()] = (current / row[0].strip()).resolve()
        if current == base or current.parent == current:
            return mapping
        current = current.parent


def _dir_keys(root: Path, source: dict) -> tuple[list[str], str | None]:
    """编号来源是一个文件夹（如待预测的图片）：编号 = 文件名；被缩短保存的长文件名还原成原名。"""
    folder = _source_path(root, source.get("dir"))
    if folder is None or not folder.is_dir():
        return [], f"文件夹不存在：{source.get('dir')}"
    pattern = str(source.get("pattern") or "*")
    recursive = bool(source.get("recursive"))
    found = sorted(p for p in (folder.rglob(pattern) if recursive else folder.glob(pattern))
                   if p.is_file() and not p.name.startswith(".") and p.name != RENAME_MAP)
    if not found:
        return [], f"文件夹 {source.get('dir')} 里没有符合 {pattern} 的文件"
    original = _renamed_back(root, folder)
    keys = []
    for path in found:
        real = original.get(path.resolve(), path.resolve())
        try:
            name = real.relative_to(folder.resolve()).as_posix() if recursive else real.name
        except ValueError:
            name = real.name
        if source.get("strip_extension") and Path(name).suffix:
            name = name[: -len(Path(name).suffix)]
        keys.append(_normalize_key(name))
    return keys, None


def _stem_key(key: str) -> str:
    last = key.rsplit("/", 1)[-1]
    return key[: -len(Path(last).suffix)] if Path(last).suffix else key


def _source_keys(root: Path, source: dict) -> tuple[list[str], str | None]:
    if source.get("dir"):
        return _dir_keys(root, source)
    path = _source_path(root, source.get("file"))
    if path is None or not path.is_file():
        return [], f"编号来源文件不存在：{source.get('file')}"
    fmt = source.get("format") or path.suffix.lower().lstrip(".")
    header, rows, _ = read_table(path, "csv" if fmt == "txt" else fmt, sheet=source.get("sheet"))
    if header is None or source.get("column") not in header:
        return [], f"编号来源 {source.get('file')} 里没有列「{source.get('column')}」"
    index = header.index(source["column"])
    keys = [_normalize_key(row[index]) for row in rows if len(row) > index and not _is_missing(row[index])]
    return keys, None


def check_result_file(root: Path, entry: dict) -> tuple[list[str], list[str], dict]:
    rid = entry.get("id") or entry.get("path")
    label = f"结果文件 {rid}（{entry.get('path')}）"
    errors: list[str] = []
    warnings: list[str] = []
    info: dict = {"id": rid, "path": entry.get("path")}
    path = _inside(root, entry.get("path"))
    if path is None:
        return [f"{label}：路径不合法"], warnings, info
    if not path.is_file():
        return [f"{label}：文件不存在"], warnings, info
    if path.stat().st_size == 0:
        return [f"{label}：是空文件"], warnings, info
    info["bytes"] = path.stat().st_size
    fmt = str(entry.get("format") or "").lower()
    try:
        header, rows, used = read_table(path, fmt, encoding=entry.get("encoding"), sheet=entry.get("sheet"))
    except SpecError as exc:
        return [f"{label}：{exc}"], warnings, info
    except Exception as exc:
        return [f"{label}：读取失败（{type(exc).__name__}: {exc}）"], warnings, info
    if used:
        info["encoding"] = used
    if header is None:
        info["structure"] = "json-free-form"
        if any(entry.get(k) for k in ("columns", "key_column", "value_rules", "expected_rows")):
            errors.append(f"{label} 的 JSON 缺少对象列表，无法验证已指定的行列要求")
        else:
            warnings.append(f"{label} 的 JSON 仅验证了能否解析，字段请人工对照题面")
        return errors, warnings, info
    expected = [c.strip() for c in entry.get("columns") or []]
    info["columns"] = header
    if expected and header != expected:
        if sorted(header) == sorted(expected):
            errors.append(f"{label}：列顺序与题目要求不一致（要求 {','.join(expected)}，实际 {','.join(header)}）")
        else:
            missing = [c for c in expected if c not in header]
            extra = [c for c in header if c not in expected]
            detail = []
            if missing:
                detail.append("缺列 " + "、".join(missing))
            if extra:
                detail.append("多出 " + "、".join(extra[:8]))
            errors.append(f"{label}：列名与题目要求不一致（{'；'.join(detail) or '名称不同'}）")
    key = entry.get("key_column")
    key_index = header.index(key) if key and key in header else None
    if key and key_index is None and not expected:
        errors.append(f"{label}：缺编号列「{key}」")
    rules = entry.get("value_rules") or {}
    if not expected:
        for column in rules:
            if column not in header and column != key:
                errors.append(f"{label} 缺少 value_rules 要求的列「{column}」")
    rule_index = {col: header.index(col) for col in rules if col in header}
    violations: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    n_rows = 0
    ragged = 0
    keys: list[str] = []
    for row in rows:
        n_rows += 1
        if len(row) != len(header):
            ragged += 1
            if len(row) < len(header):
                row = row + [""] * (len(header) - len(row))
        if key_index is not None:
            keys.append(_normalize_key(row[key_index]))
        for col, idx in rule_index.items():
            problem = _value_problem(row[idx], rules[col])
            if problem:
                counts[col] = counts.get(col, 0) + 1
                if len(violations.setdefault(col, [])) < EXAMPLES:
                    violations[col].append(f"第{n_rows}行={row[idx] or '空'}（{problem}）")
    info["rows"] = n_rows
    if n_rows == 0:
        errors.append(f"{label}：只有表头，没有数据行")
    if ragged:
        errors.append(f"{label}：{ragged} 行的列数与表头不一致（分隔符或引号可能写错）")
    exp_rows = entry.get("expected_rows")
    if isinstance(exp_rows, int) and not isinstance(exp_rows, bool) and n_rows != exp_rows:
        errors.append(f"{label}：数据行数 {n_rows}，题目要求 {exp_rows}")
    for col, count in counts.items():
        errors.append(f"{label}：列「{col}」有 {count} 个值不符合规定，例如 " + "；".join(violations[col]))
    if key_index is not None:
        blanks = sum(1 for k in keys if _is_missing(k))
        if blanks:
            errors.append(f"{label}：编号列「{key}」有 {blanks} 个空值")
        seen: set[str] = set()
        dups: list[str] = []
        for k in keys:
            if k in seen and len(dups) < EXAMPLES:
                dups.append(k)
            seen.add(k)
        n_dup = len(keys) - len(seen)
        if n_dup:
            errors.append(f"{label}：编号列「{key}」有 {n_dup} 个重复，例如 {'、'.join(dups)}")
        source = entry.get("key_source")
        if isinstance(source, dict) and (source.get("file") or source.get("dir")):
            try:
                expected_keys, problem = _source_keys(root, source)
            except Exception as exc:
                expected_keys, problem = [], f"编号来源读不了（{type(exc).__name__}）"
            if problem:
                warnings.append(f"{label}：{problem}，没能核对编号是否与测试集一一对应")
            else:
                want = set(expected_keys)
                missing = [k for k in expected_keys if k not in seen]
                extra = [k for k in seen if k not in want and not _is_missing(k)]
                info["source_keys"] = len(want)
                if (missing and extra and source.get("dir")
                        and {_stem_key(k) for k in want} == {_stem_key(k) for k in seen if not _is_missing(k)}):
                    warnings.append(f"{label}：编号与文件名只差扩展名（结果里如 {sorted(extra)[0]}，文件夹里如 "
                                    f"{expected_keys[0]}），去掉扩展名后一一对应；题目规定了写法就照题目改")
                    missing, extra = [], []
                if missing:
                    errors.append(f"{label}：测试集里有 {len(set(missing))} 个编号没出现在结果里，例如 "
                                  + "、".join(list(dict.fromkeys(missing))[:EXAMPLES]))
                if extra:
                    errors.append(f"{label}：结果里有 {len(extra)} 个编号不在测试集里，例如 "
                                  + "、".join(sorted(extra)[:EXAMPLES]))
    return errors, warnings, info


_CN_NUMBER = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _scope_numbers(root: Path) -> list[int]:
    """用户定的「只做哪几问」（CLAUDE.md 里后台写的 <!-- MH_PROBLEM_SCOPE=1,3 -->，原题编号）。没有标记 = 全部问题。"""
    try:
        text = (root / "CLAUDE.md").read_text(encoding="utf-8", errors="replace")[:400_000]
    except OSError:
        return []
    m = re.search(r"<!--\s*MH_PROBLEM_SCOPE=([qQ]?\d+(?:,[qQ]?\d+)*)\s*-->", text)
    return sorted({int(x.lstrip("qQ")) for x in m.group(1).split(",")} - {0}) if m else []


def _subproblem_no(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    m = re.search(r"\d+|[一二两三四五六七八九十]+", str(value or ""))
    if not m:
        return None
    text = m.group()
    if text.isdigit():
        return int(text)
    if "十" not in text:
        return _CN_NUMBER.get(text) if len(text) == 1 else None
    tens, _, ones = text.partition("十")
    return (_CN_NUMBER.get(tens, 0) if tens else 1) * 10 + (_CN_NUMBER.get(ones, 0) if ones else 0)


def check_results(root: Path, spec: dict) -> tuple[list[str], list[str], list[dict]]:
    errors: list[str] = []
    warnings: list[str] = []
    details: list[dict] = []
    scope = _scope_numbers(root)
    skipped: list[str] = []
    for entry in spec.get("result_files") or []:
        if not isinstance(entry, dict):
            continue
        number = _subproblem_no(entry.get("subproblem"))
        if scope and number is not None and number not in scope:
            # 只做其中几问：范围外那一问的结果文件不要求（没写 subproblem 的照常核）
            skipped.append(f"{entry.get('path')}（问题{number}）")
            continue
        e, w, info = check_result_file(root, entry)
        errors.extend(e)
        warnings.extend(w)
        info["ok"] = not e
        details.append(info)
    deliverables = root / "DELIVERABLES.json"
    if deliverables.is_file() and spec.get("result_files"):
        try:
            listed = {str(d.get("path", "")).replace("\\", "/")
                      for d in json.loads(deliverables.read_text(encoding="utf-8-sig")).get("deliverables", [])
                      if isinstance(d, dict)}
            unlisted = [e.get("path") for e in spec["result_files"]
                        if isinstance(e, dict) and e.get("path") not in listed
                        and not (scope and _subproblem_no(e.get("subproblem")) not in (None, *scope))]
            if unlisted:
                warnings.append("DELIVERABLES.json 没列出这些结果文件：" + "、".join(map(str, unlisted)))
        except Exception:
            pass
    if skipped:
        warnings.append("用户只做问题 " + "、".join(map(str, scope)) + "：范围外的结果文件不核对——" + "、".join(skipped))
    return errors, warnings, details


# --------------------------------------------------------------------------- 入口


def _print(errors: list[str], warnings: list[str], ok_line: str) -> None:
    for item in errors:
        print(f"❌ {item}")
    for item in warnings:
        print(f"⚠ {item}")
    if not errors:
        print(f"✅ {ok_line}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="大数据竞赛结果文件核对")
    parser.add_argument("mode", choices=("spec", "results"))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--no-write", action="store_true", help="只读核对，不写 SUBMISSION_CHECK.json")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        spec = load_spec(root)
    except FileNotFoundError:
        print(f"⚠ 没有 {SPEC_NAME}：赛题分析步骤还没整理提交要求，无从核对")
        return 2
    except SpecError as exc:
        print(f"❌ {exc}")
        return 1
    errors, warnings = validate_spec(root, spec)
    if args.mode == "spec" or errors:
        if args.mode == "results" and errors:
            errors = [f"{SPEC_NAME} 自身有问题，先修它：{e}" for e in errors]
        _print(errors, warnings, f"{SPEC_NAME} 结构合格：结果文件 {len(spec.get('result_files') or [])} 个，"
               f"正文结果表 {len(spec.get('paper_tables') or [])} 张，评价指标 {len(spec.get('metrics') or [])} 个")
        return 1 if errors else 0
    errors, more, details = check_results(root, spec)
    warnings.extend(more)
    total = len(details)
    passed = sum(1 for d in details if d.get("ok"))
    _print(errors, warnings, f"结果文件核对通过：{passed}/{total} 个文件符合题目要求" if total
           else "题目没有要求提交结果文件（只需正文结果表）")
    if not args.no_write:
        report = {"ok": not errors, "errors": errors, "warnings": warnings, "files": details}
        try:
            (root / REPORT_NAME).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            print(f"⚠ 核对明细没写成（{type(exc).__name__}）")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
