#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""读 FIGURE_MANIFEST，按后台对账同一口径列出规划的图名（一行一个）。

画图步骤的完成检查、规划对照和结尾对账以前各用一段不同的 awk 数图，同一份
manifest 能数出 0/1/2/3 张不同的"应画数"，模型不知道信哪一个。这里与后台
workflow_engine._read_figure_manifest 的规则逐条一致（有对账一致性测试）：

  1. 依次找 PROBLEM_ANALYSIS.md / PAPER_PLAN.md / MODELING_REPORT.md / TOPIC_PLAN.md
     里第一个 <!-- BEGIN FIGURE_MANIFEST --> … <!-- END FIGURE_MANIFEST --> 区块
     （TOPIC_PLAN.md 是统计建模的选题规划，排在最后，数模工作区的查找顺序不变）；
  2. 优先按 ** 粗体章节标题归类：含 drawio/html/tikz → 流程/架构图；含 数据图/
     matplotlib/gen_fig → 数据图；总数行、场景图和不认识的标题下的图名不计；
  3. 没有规范章节（没有章节标题，或有图名落在第一个章节标题之前）时，按图名前缀兜底。

用法：
  python _utils/figure_manifest.py            # 数据图（paper-figure 负责）
  python _utils/figure_manifest.py --drawio   # 流程/架构/TikZ 图（paper-figure-drawio/-html 负责）
退出码：0 = 找到 manifest（可能列表为空）；2 = 没有 manifest。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    # 输出给 bash 的 for 循环用：Windows 默认按 \r\n 换行，名字会带上 \r 而对不上文件
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

PLAN_FILES = ("PROBLEM_ANALYSIS.md", "PAPER_PLAN.md", "MODELING_REPORT.md", "TOPIC_PLAN.md")
DRAWIO_FIG_PREFIXES = (
    "fig_arch", "fig_flow", "fig_roadmap", "fig_pipeline", "fig_framework", "fig_er",
    "fig_overview", "fig_system", "fig_module", "fig_index", "fig_hierarchy",
    "fig_multiagent", "fig_topology", "fig_dataflow", "fig_pkg", "fig_class", "fig_seq",
    "fig_gantt", "fig_network", "fig_model_decision", "fig_decision", "fig_state",
    "fig_uml", "tikz_",
)
SCENE_NAME_PREFIXES = ("fig_scene",)
ITEM_RE = re.compile(r"^[ \t]*-[ \t]+(fig_[A-Za-z0-9_]+|tikz_[A-Za-z0-9_]+)")


def classify_by_sections(block: str):
    data, drawio, seen = [], [], set()
    current, saw_section = None, False
    for line in block.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("**"):
            low = stripped.lower()
            if "总数" in stripped or "total" in low or "all=" in low.replace(" ", ""):
                current = "ignore"
            elif "drawio" in low or "html" in low or "tikz" in low:
                current = "drawio"
            elif "数据图" in stripped or "matplotlib" in low or "gen_fig" in low:
                current = "data"
            else:
                current = "ignore"   # 场景图（paper-illustration）与不认识的标题
            saw_section = True
            continue
        match = ITEM_RE.match(stripped)
        if not match:
            continue
        name = match.group(1)
        if current is None:
            return [], []            # 图名落在第一个章节标题之前：结构不规范，走前缀兜底
        if name in seen:
            continue
        seen.add(name)
        if current == "drawio":
            drawio.append(name)
        elif current == "data":
            data.append(name)
    if not saw_section:
        return [], []
    return data, drawio


def read_manifest(root: Path):
    """Returns (found, data_figs, drawio_figs)."""
    for plan_name in PLAN_FILES:
        path = root / plan_name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        # A named Markdown section is an alternative to HTML markers.
        # End at the next heading of equal/higher rank, excluding examples below it.
        if not re.search(r"<!--\s*BEGIN FIGURE_MANIFEST", text, re.I):
            heading = re.search(r"(?im)^(#{1,6})[ \t]+(?:FIGURE_MANIFEST|图表清单)[ \t]*$", text)
            if heading:
                rest = text[heading.end():]
                body = re.split(r"(?m)^#{1,"+str(len(heading[1]))+r"}[ \t]+",rest,maxsplit=1)[0]
                text = "<!-- BEGIN FIGURE_MANIFEST -->\n"+body+"\n<!-- END FIGURE_MANIFEST -->"
        begin = re.search(r"<!--\s*BEGIN FIGURE_MANIFEST\s*-->", text, re.I)
        end = re.search(r"<!--\s*END FIGURE_MANIFEST\s*-->", text, re.I)
        if not begin or not end or end.start() <= begin.end():
            continue
        block = text[begin.end():end.start()]
        data, drawio = classify_by_sections(block)
        if data or drawio:
            return True, data, drawio
        names = re.findall(r"^[ \t]*-[ \t]+(fig_[A-Za-z0-9_]+|tikz_[A-Za-z0-9_]+)", block, re.MULTILINE)
        if not names:
            continue
        seen = set()
        names = [n for n in names if not (n in seen or seen.add(n))]
        data, drawio = [], []
        for name in names:
            low = name.lower()
            if any(low.startswith(p) for p in DRAWIO_FIG_PREFIXES + SCENE_NAME_PREFIXES):
                drawio.append(name)
            else:
                data.append(name)
        return True, data, drawio
    return False, [], []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--drawio", action="store_true", help="列流程/架构/TikZ 图而不是数据图")
    args = ap.parse_args(argv)
    found, data, drawio = read_manifest(Path(args.root))
    for name in (drawio if args.drawio else data):
        print(name)
    return 0 if found else 2


if __name__ == "__main__":
    sys.exit(main())
