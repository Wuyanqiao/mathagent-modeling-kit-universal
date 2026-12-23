#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""打包统计建模大赛的“数据及其他材料”（2026 参赛须知第（七）项，非必传）。

须知要求：使用公开数据的注明来源，并可提交所收集、使用的数据，数据的收集过程或
出处，以及数据分析程序。本脚本把这些材料整理成一个 zip：

  DATA_SOURCES.json        数据来源登记（机器可读）
  data/                    原始数据（data/raw/）与处理后数据（data/processed/）
  user_data/…              参赛队上传的数据中，DATA_SOURCES.json 登记过的文件
  code/**/*.py             数据处理与分析程序
  数据说明.md              由 DATA_SOURCES.json 渲染：每个数据集的来源、获取方式、时间范围、
                           文件与处理说明；模拟数据一律写明“模拟生成”

RESULTS.md 不打包：它是给写作步骤用的结果登记（含 RESULTS_KEYS 块、不适用检查清单等平台内部内容），
结果本身已写进论文。包内文本文件若出现平台内部用语（工作流、Modex、RESULTS_KEYS、_utils/ 等），
打印 WARN 提醒（这些文件会原样交给大赛），不影响退出码。

单个文件超过 50 MB 不打包，并在“数据说明.md”里列出；整个压缩包超过 95 MB 报错
（官方上限 100 MB）。

用法：python _utils/stats_package.py --root . --out paper/数据及其他材料.zip
退出码：0 成功；1 失败（没有 DATA_SOURCES.json、登记无法解析、压缩包超限等）；
        2 不适用（不是统计建模工作区：CLAUDE.md 没有 MH_STATS_MODE=1 且没有 TOPIC_PLAN.md）。
只用 Python 标准库。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EXIT_OK, EXIT_FAIL, EXIT_NOT_APPLICABLE = 0, 1, 2
FILE_LIMIT = 50 * 1024 * 1024
PACKAGE_LIMIT = 95 * 1024 * 1024
DEFAULT_OUT = "paper/数据及其他材料.zip"
ORIGIN_LABELS = {
    "user": "参赛队上传（自有或自行收集的数据）",
    "public": "公开渠道下载",
    "simulated": "模拟生成",
}
SKIP_DIRS = {"__pycache__", ".ipynb_checkpoints", ".git", ".mh"}
# 平台内部用语：交给大赛的数据包里不该出现（只提醒，不判失败）
INTERNAL_TERMS = ("工作流", "Modex", "MH_STATS", "RESULTS_KEYS", "TOPIC_PLAN", "_utils/", "自圆其说", "comp-stats")
TEXT_SUFFIXES = {".md", ".json", ".py", ".txt", ".r", ".do", ".m", ".ipynb", ".yaml", ".yml"}


def is_stats_workspace(root: Path) -> bool:
    try:
        claude = (root / "CLAUDE.md").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        claude = ""
    return bool(re.search(r"MH_STATS_MODE\s*=\s*1\b", claude)) or (root / "TOPIC_PLAN.md").is_file()


def load_datasets(root: Path) -> list[dict[str, Any]]:
    path = root / "DATA_SOURCES.json"
    if not path.is_file():
        raise ValueError("缺少 DATA_SOURCES.json（数据来源登记），无法说明数据出处")
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"DATA_SOURCES.json 不是合法 JSON：{exc}") from exc
    datasets = payload.get("datasets") if isinstance(payload, dict) else None
    if not isinstance(datasets, list) or not datasets:
        raise ValueError("DATA_SOURCES.json 没有登记任何数据集（顶层应为 {\"datasets\": [...]}）")
    return [item for item in datasets if isinstance(item, dict)]


def relative_inside(root: Path, raw: str) -> str | None:
    """登记路径 → 工作区内的相对路径（POSIX）；在工作区外返回 None。"""
    candidate = Path(raw)
    target = (candidate if candidate.is_absolute() else root / raw.replace("\\", "/")).resolve()
    try:
        return target.relative_to(root).as_posix()
    except ValueError:
        return None


def collect(root: Path, datasets: list[dict[str, Any]], out: Path) -> tuple[list[str], list[str], list[str]]:
    """返回（要打包的相对路径, 登记但找不到的文件, 工作区外的登记路径）。"""
    chosen: list[str] = []

    def add(relative: str) -> None:
        if relative not in chosen:
            chosen.append(relative)

    if (root / "DATA_SOURCES.json").is_file():
        add("DATA_SOURCES.json")
    data_dir = root / "data"
    if data_dir.is_dir():
        for path in sorted(data_dir.rglob("*")):
            if path.is_file() and not path.is_symlink() and not (set(path.relative_to(root).parts) & SKIP_DIRS):
                add(path.relative_to(root).as_posix())
    code_dir = root / "code"
    if code_dir.is_dir():
        for path in sorted(code_dir.rglob("*.py")):
            if path.is_file() and not path.is_symlink() and not (set(path.relative_to(root).parts) & SKIP_DIRS):
                add(path.relative_to(root).as_posix())
    missing: list[str] = []
    outside: list[str] = []
    for item in datasets:
        for raw in item.get("files") or []:
            relative = relative_inside(root, str(raw))
            if relative is None:
                outside.append(str(raw))
            elif (root / relative).is_file():
                add(relative)          # user_data/ 里只打包登记过的文件
            else:
                missing.append(str(raw))
    out_relative = relative_inside(root, str(out))
    chosen = [relative for relative in chosen if relative != out_relative]
    return chosen, missing, outside


def cell(value: Any) -> str:
    text = " ".join(str(value if value is not None else "").split())
    return text.replace("|", "\\|") or "—"


def origin_of(item: dict[str, Any]) -> str:
    return str(item.get("origin") or "").strip().lower()


def source_text(item: dict[str, Any]) -> str:
    """模拟数据一律写“模拟生成”，绝不转述登记里可能写错的机构名。"""
    if origin_of(item) == "simulated":
        return "模拟生成（程序按设定规则生成，不是任何机构发布的数据）"
    source = cell(item.get("source"))
    url = str(item.get("url") or "").strip()
    return f"{source}（{url}）" if url else source


def render_readme(datasets: list[dict[str, Any]], packed: list[str], skipped: list[tuple[str, int]],
                  missing: list[str], outside: list[str]) -> str:
    lines = [
        "# 数据及其他材料说明",
        "",
        "本压缩包按全国大学生统计建模大赛参赛须知第（七）项整理，包含论文所用数据、"
        "数据来源与收集过程说明，以及数据分析程序。",
        "",
    ]
    if any(origin_of(item) == "simulated" for item in datasets):
        lines += ["> 注意：下列标为“模拟生成”的数据集是程序按设定规则生成的模拟数据，不是真实统计数据。", ""]
    lines += [
        "## 数据集一览",
        "",
        "| 序号 | 数据集 | 获取方式 | 来源 | 时间范围 | 规模 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for index, item in enumerate(datasets, 1):
        size = []
        if item.get("rows") not in (None, ""):
            size.append(f"{item.get('rows')} 行")
        if item.get("columns") not in (None, ""):
            size.append(f"{item.get('columns')} 列")
        lines.append(
            f"| {index} | {cell(item.get('name'))} | {ORIGIN_LABELS.get(origin_of(item), cell(item.get('origin')))} | "
            f"{source_text(item)} | {cell(item.get('period'))} | {cell(' × '.join(size))} |"
        )
    lines.append("")
    lines += ["## 各数据集说明", ""]
    for index, item in enumerate(datasets, 1):
        lines.append(f"### {index}. {cell(item.get('name'))}")
        lines.append("")
        lines.append(f"- 获取方式：{ORIGIN_LABELS.get(origin_of(item), cell(item.get('origin')))}")
        lines.append(f"- 来源：{source_text(item)}")
        lines.append(f"- 时间范围：{cell(item.get('period'))}")
        files = [str(raw) for raw in item.get("files") or []]
        lines.append("- 文件：" + ("、".join(f"`{raw}`" for raw in files) if files else "—"))
        lines.append(f"- 收集与处理说明：{cell(item.get('notes'))}")
        lines.append("")
    lines += [
        "## 包内文件",
        "",
        "- `DATA_SOURCES.json`：数据来源登记（机器可读）",
        "- `data/raw/`、`data/processed/`：原始数据与处理后数据",
        "- `user_data/`：参赛队上传的数据（只含已登记的文件）",
        "- `code/`：数据处理与分析程序（入口一般为 `code/main.py`）",
        "",
        f"共打包 {len(packed)} 个文件。",
        "",
    ]
    if skipped or missing or outside:
        lines += ["## 未打包的文件", ""]
        for relative, size in skipped:
            lines.append(f"- `{relative}`（{size / 1024 / 1024:.1f} MB，超过单文件 50 MB 上限，未打包；可按上文来源自行获取）")
        for raw in missing:
            lines.append(f"- `{raw}`（DATA_SOURCES.json 登记了，但工作区里找不到）")
        for raw in outside:
            lines.append(f"- `{raw}`（不在工作区内，未打包）")
        lines.append("")
    return "\n".join(lines)


def build(root: Path, out: Path) -> tuple[int, list[str]]:
    datasets = load_datasets(root)
    chosen, missing, outside = collect(root, datasets, out)
    packed: list[str] = []
    skipped: list[tuple[str, int]] = []
    for relative in chosen:
        size = (root / relative).stat().st_size
        if size > FILE_LIMIT:
            skipped.append((relative, size))
        else:
            packed.append(relative)
    readme = render_readme(datasets, packed, skipped, missing, outside)
    out.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".stats_package_", suffix=".zip", dir=str(out.parent))
    os.close(handle)
    temporary_path = Path(temporary)
    try:
        with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("数据说明.md", readme.encode("utf-8"))
            for relative in packed:
                archive.write(root / relative, arcname=relative)
        total = temporary_path.stat().st_size
        if total > PACKAGE_LIMIT:
            raise ValueError(
                f"压缩包约 {total / 1024 / 1024:.1f} MB，超过 95 MB（官方上限 100 MB）；"
                "请删减 data/ 中的中间文件或大文件后重试"
            )
        os.replace(temporary_path, out)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    notes = [f"{relative}（{size / 1024 / 1024:.1f} MB）超过 50 MB，未打包" for relative, size in skipped]
    notes += [f"登记的文件找不到：{raw}" for raw in missing]
    notes += [f"登记的文件不在工作区内，未打包：{raw}" for raw in outside]
    notes += internal_term_notes(root, packed)
    return len(packed) + 1, notes


def internal_term_notes(root: Path, packed: list[str]) -> list[str]:
    """包内文本文件里的平台内部用语：这些文件会原样交给大赛，提醒回到统计分析步骤改成研究者口吻。"""
    notes = []
    for relative in packed:
        if Path(relative).suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = (root / relative).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        hits = [term for term in INTERNAL_TERMS if term in text]
        if hits:
            notes.append(f"{relative} 含平台内部用语（{'、'.join(hits)}）：数据包会原样交给大赛，"
                         "应回到统计分析步骤改成研究者口吻后重新打包")
    return notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="把统计建模论文用到的数据、数据来源说明和分析程序打包成“数据及其他材料”压缩包（2026 参赛须知第（七）项）。",
        epilog="退出码：0 成功；1 失败；2 不适用（非统计建模工作区）。单文件超 50 MB 跳过，整包超 95 MB 报错。",
    )
    parser.add_argument("--root", default=".", help="工作区根目录（默认当前目录）")
    parser.add_argument("--out", default=DEFAULT_OUT, help=f"输出 zip 路径（默认 {DEFAULT_OUT}，相对工作区根目录）")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not is_stats_workspace(root):
        print("SKIP: 不适用（不是统计建模工作区：CLAUDE.md 没有 MH_STATS_MODE=1，也没有 TOPIC_PLAN.md）")
        return EXIT_NOT_APPLICABLE
    out = Path(args.out)
    if not out.is_absolute():
        out = root / out
    try:
        count, notes = build(root, out)
    except (OSError, ValueError) as exc:
        print(f"FAIL: 数据及其他材料没有打包成功：{exc}")
        return EXIT_FAIL
    for note in notes:
        print(f"WARN: {note}")
    size = out.stat().st_size / 1024 / 1024
    print(f"OK: 已生成 {out.relative_to(root).as_posix() if out.is_relative_to(root) else out}"
          f"（{count} 个文件，含 数据说明.md，约 {size:.1f} MB）")
    return EXIT_OK


def run(argv: list[str] | None = None) -> int:
    """命令行入口：意外错误也按“失败”报告（退出 1），不吐堆栈；打包失败不影响论文出稿。"""
    try:
        return main(argv)
    except Exception as exc:
        print(f"FAIL: 数据及其他材料没有打包成功：{type(exc).__name__}: {exc}")
        return EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(run())
