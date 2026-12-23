#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""结果数字对账：汇总 JSON、各问 JSON、RESULTS.md 的关键数字必须是同一套。

只报零歧义的矛盾（同一 JSON 字段两处数值不同），不按"数字像不像"猜：

  [A] figures/all_results.json 里某一问的子结构，与 problem_N_results.json 同一路径的
      数值字段对不上（常见原因：分问结果重算后汇总没重新生成）。
  [B] RESULTS.md 的 RESULTS_KEYS 块里登记的 `文件::路径 = 值`，与当前 JSON 对不上
      （手抄错、或 JSON 重算后 RESULTS.md 没跟着更新）。
  [C] 后一问 JSON 顶层 `inherits` 声明用了前一问的某个结果，与前一问当前 JSON 对不上
      （前一问重算后后一问没跟着重跑）。

用法：
  python _utils/results_consistency_check.py                  # 对账（默认）
  python _utils/results_consistency_check.py --emit problem_1_results.json::summary.total_sorties \\
         problem_1_results.json::summary.type_counts
      从 JSON 取真实值，打印一段可直接贴进 RESULTS.md 的 RESULTS_KEYS 块。

退出码：0 = 未见矛盾；1 = 有矛盾（必修）；2 = 没有可对账的内容（不代表通过）。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_BLOCK_RE = re.compile(r"<!--\s*RESULTS_KEYS\b(.*?)-->", re.S)
_LINE_RE = re.compile(r"^\s*([^\s:=]+\.json)::(\S+)\s*=\s*(.+?)\s*$")
_PROBLEM_FILE_RE = re.compile(r"^problem_(\d+)_results\.json$")
_PROBLEM_KEY_RE = re.compile(r"^(?:problem|prob|p|q|question|问题)[_\-\s]?0*(\d+)$", re.I)
# Run metadata legitimately differs between a per-problem run and the aggregate run.
_META_KEY_RE = re.compile(r"(^_|meta$|^meta|seed|timestamp|wall|elapsed|runtime|cpu|version|python|numpy|scipy)", re.I)
_MAX_LIST = 50
_MAX_LEAVES = 20000


def _load(path: Path):
    def bad_constant(value):
        raise ValueError(f"non-finite JSON constant {value}")
    with path.open(encoding="utf-8-sig") as fh:
        return json.load(fh, parse_constant=bad_constant)


def _find_json(name: str, root: Path):
    for candidate in (root / "figures" / name, root / name, root / "output" / name):
        if candidate.is_file():
            return candidate
    return None


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _leaves(obj, prefix="", out=None):
    """Numeric leaves keyed by relative path; long arrays and run metadata skipped."""
    if out is None:
        out = {}
    if len(out) >= _MAX_LEAVES:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            if _META_KEY_RE.search(str(k)):
                continue
            _leaves(v, f"{prefix}.{k}" if prefix else str(k), out)
    elif isinstance(obj, list):
        if len(obj) <= _MAX_LIST:
            for i, v in enumerate(obj):
                _leaves(v, f"{prefix}[{i}]", out)
    elif _number(obj) and math.isfinite(float(obj)):
        out[prefix] = obj
    return out


def _decimals_of(v) -> int | None:
    if isinstance(v, int):
        return 0
    text = repr(float(v))
    if "e" in text or "E" in text:
        return None
    return len(text.split(".")[1]) if "." in text else 0


def _same_number(summary, per_problem) -> bool:
    """The aggregate may round a per-problem value; it may not change it."""
    if isinstance(summary, int) and isinstance(per_problem, int):
        return summary == per_problem
    a, b = float(summary), float(per_problem)
    if a == b or abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b)):
        return True
    d = _decimals_of(summary)
    return d is not None and d <= 10 and round(b, d) == round(a, d)


def _problem_subtrees(aggregate, n: int, depth=0, path=""):
    if depth > 3 or not isinstance(aggregate, dict):
        return
    for k, v in aggregate.items():
        here = f"{path}.{k}" if path else str(k)
        m = _PROBLEM_KEY_RE.match(str(k).strip())
        if isinstance(v, dict) and ((m and int(m.group(1)) == n) or str(k).strip() == str(n)):
            yield here, v
        elif isinstance(v, dict) and not _META_KEY_RE.search(str(k)):
            yield from _problem_subtrees(v, n, depth + 1, here)


def check_aggregate(root: Path):
    """[A] all_results.json vs problem_N_results.json. Returns (problems, compared)."""
    agg_path = _find_json("all_results.json", root)
    if agg_path is None:
        return [], 0
    try:
        aggregate = _load(agg_path)
    except (OSError, ValueError) as exc:
        return [f"[A] {agg_path.name} 无法解析：{exc}"], 0
    problems, compared = [], 0
    folder = agg_path.parent
    for per_path in sorted(folder.glob("problem_*_results.json")):
        m = _PROBLEM_FILE_RE.match(per_path.name)
        if not m:
            continue
        try:
            per = _leaves(_load(per_path))
        except (OSError, ValueError) as exc:
            problems.append(f"[A] {per_path.name} 无法解析：{exc}")
            continue
        for where, sub in _problem_subtrees(aggregate, int(m.group(1))):
            for rel, summary_value in _leaves(sub).items():
                if rel not in per:
                    continue
                compared += 1
                if not _same_number(summary_value, per[rel]):
                    problems.append(
                        f"[A] {agg_path.name}::{where}.{rel} = {summary_value!r}，"
                        f"但 {per_path.name}::{rel} = {per[rel]!r}（汇总与分问结果不是同一次计算）")
    return problems, compared


def _resolve(obj, path: str):
    for token in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        if token.startswith("["):
            idx = int(token[1:-1])
            if not isinstance(obj, list) or idx >= len(obj):
                raise KeyError(path)
            obj = obj[idx]
        else:
            if not isinstance(obj, dict) or token not in obj:
                raise KeyError(path)
            obj = obj[token]
    return obj


def _display(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return f"{v:.12g}"
    return str(v)


def _matches_text(value, text: str) -> bool:
    text = text.strip().strip("`'\"")
    if isinstance(value, bool):
        return text.lower() in (("true", "1") if value else ("false", "0"))
    if _number(value):
        try:
            written = float(text.replace(",", ""))
        except ValueError:
            return False
        dec = len(text.split(".")[1]) if "." in text and "e" not in text.lower() else None
        if dec is None:
            return abs(written - float(value)) <= 1e-9 * max(1.0, abs(float(value)))
        return abs(written - float(value)) <= 0.5 * 10 ** (-dec) + 1e-12
    return text == str(value)


def check_results_keys(root: Path):
    """[B] RESULTS.md RESULTS_KEYS entries vs current JSON. Returns (problems, compared)."""
    results_md = root / "RESULTS.md"
    if not results_md.is_file():
        return [], 0
    text = results_md.read_text(encoding="utf-8", errors="replace")
    problems, compared = [], 0
    cache = {}
    for block in _BLOCK_RE.findall(text):
        for line in block.splitlines():
            m = _LINE_RE.match(line)
            if not m:
                continue
            name, path, written = m.groups()
            compared += 1
            if name not in cache:
                found = _find_json(name, root)
                try:
                    cache[name] = _load(found) if found else None
                except (OSError, ValueError):
                    cache[name] = None
            data = cache[name]
            if data is None:
                problems.append(f"[B] RESULTS_KEYS 引用的 {name} 不存在或无法解析")
                continue
            try:
                value = _resolve(data, path)
            except KeyError:
                problems.append(f"[B] RESULTS_KEYS 的 {name}::{path} 在当前 JSON 里不存在")
                continue
            if isinstance(value, (dict, list)):
                problems.append(f"[B] RESULTS_KEYS 的 {name}::{path} 是结构不是单个值，请用 --emit 展开到具体字段")
            elif not _matches_text(value, written):
                problems.append(f"[B] RESULTS.md 登记 {name}::{path} = {written}，当前 JSON 是 {_display(value)}")
    return problems, compared


def check_inherits(root: Path):
    """[C] 后一问声明继承的前一问结果，与前一问当前 JSON 对不上。Returns (problems, compared).

    各问 JSON 顶层可选 `inherits`：[{"from": "problem_1_results.json::best.cost", "value": 1520.0}]
    （后一问读到并用上的值）。前一问重算后后一问没跟着重跑，这里就会对不上。
    """
    problems, compared = [], 0
    cache = {}
    for path in sorted((root / "figures").glob("problem_*_results.json")):
        try:
            data = _load(path)
        except (OSError, ValueError):
            continue  # 写坏的文件由编排层单独判定，这里不重复报
        entries = data.get("inherits") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("from"), str) or "::" not in entry["from"]:
                continue
            if "value" not in entry or isinstance(entry["value"], (dict, list)):
                continue
            name, src_path = entry["from"].split("::", 1)
            if name not in cache:
                found = _find_json(name, root)
                try:
                    cache[name] = _load(found) if found else None
                except (OSError, ValueError):
                    cache[name] = None
            source = cache[name]
            compared += 1
            if source is None:
                problems.append(f"[C] {path.name} 声明继承 {entry['from']}，但 {name} 不存在或无法解析")
                continue
            try:
                current = _resolve(source, src_path)
            except KeyError:
                problems.append(f"[C] {path.name} 声明继承 {entry['from']}，前一问 JSON 里没有这个字段")
                continue
            used = entry["value"]
            if isinstance(current, (dict, list)):
                problems.append(f"[C] {path.name} 继承的 {entry['from']} 是结构不是单个值，请写到具体字段")
            elif _number(used) and _number(current):
                if not _same_number(used, current):
                    problems.append(
                        f"[C] {path.name} 用的 {entry['from']} = {_display(used)}，"
                        f"但前一问当前结果是 {_display(current)}（前一问重算后这一问没跟着重跑）")
            elif used != current:
                problems.append(
                    f"[C] {path.name} 用的 {entry['from']} = {_display(used)}，前一问当前结果是 {_display(current)}")
    return problems, compared


def emit(specs, root: Path) -> int:
    lines, errors = [], []
    for spec in specs:
        if "::" not in spec:
            errors.append(f"格式应为 文件名::字段路径：{spec}")
            continue
        name, path = spec.split("::", 1)
        found = _find_json(name, root)
        if found is None:
            errors.append(f"找不到 {name}")
            continue
        try:
            value = _resolve(_load(found), path)
        except (KeyError, OSError, ValueError):
            errors.append(f"{name} 里没有 {path}")
            continue
        if isinstance(value, dict):
            for rel, leaf in list(_leaves(value).items())[:60]:
                lines.append(f"{name}::{path}.{rel} = {_display(leaf)}")
            for k, v in value.items():
                if isinstance(v, (str, bool)):
                    lines.append(f"{name}::{path}.{k} = {_display(v)}")
        elif isinstance(value, list):
            for i, leaf in enumerate(value[:20]):
                if not isinstance(leaf, (dict, list)):
                    lines.append(f"{name}::{path}[{i}] = {_display(leaf)}")
            if len(value) > 20:
                errors.append(f"{name}::{path} 是长度 {len(value)} 的数组，只输出前 20 项；引用具体元素请写下标")
        else:
            lines.append(f"{name}::{path} = {_display(value)}")
    print("<!-- RESULTS_KEYS（由 _utils/results_consistency_check.py --emit 生成；数值变了要重新生成，勿手改）")
    for line in lines:
        print(line)
    print("-->")
    for e in errors:
        print(f"⚠ {e}", file=sys.stderr)
    return 1 if errors and not lines else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--emit", nargs="+")
    args = ap.parse_args(argv)
    root = Path(args.root)
    if args.emit:
        return emit(args.emit, root)
    agg_problems, agg_n = check_aggregate(root)
    key_problems, key_n = check_results_keys(root)
    inh_problems, inh_n = check_inherits(root)
    problems = agg_problems + key_problems + inh_problems
    print(f"[results_consistency_check] 汇总↔分问对比 {agg_n} 个字段；RESULTS_KEYS 核对 {key_n} 条；"
          f"跨问继承核对 {inh_n} 条")
    for p in problems[:40]:
        print(f"  ❌ {p}")
    if len(problems) > 40:
        print(f"  …另有 {len(problems) - 40} 处")
    if problems:
        print("⛔ 结果数字前后不一致：以当前 JSON 为准重新生成汇总/RESULTS_KEYS，"
              "并核对 RESULTS.md 正文引用的数字；不要反过来改 JSON 迁就报告。")
        return 1
    if agg_n == 0 and key_n == 0 and inh_n == 0:
        print("（没有可对账的内容：无 all_results.json 分问子结构，RESULTS.md 也没有 RESULTS_KEYS 块）")
        return 2
    print("✅ 已对账的字段未见矛盾（只覆盖上面统计到的字段，不代表正文每个数字都已核对）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
