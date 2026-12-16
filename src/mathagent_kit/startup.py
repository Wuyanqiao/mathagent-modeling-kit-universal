"""Read-only startup interactions and the reproducible confirmation receipt."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import json
import re
import tempfile
from typing import Any

from . import registry
from .writing_reference import writing_guidance

# A previous project may suggest preferences. It cannot grant permissions,
# choose inputs, or authorize computation in this one.
_REUSABLE = set("""
model_preference model_depth baseline_strategy risk_and_sanity validation_plan sensitivity_mode
decision_checkpoints method_ids algorithm_ids figure_style figure_style_family figure_style_custom
figure_palette figure_colors figure_language figure_layout figure_format journal_profile diagram_style
diagram_palette illustration_style figure_roles cleaning_policy missing_policy writing_style citation_style
claim_trace qa_gate_mode impact_audit compile_mode
""".split())


def history(source: str) -> tuple[dict, dict]:
    if not isinstance(source, str) or not source.strip() or "://" in source or source.startswith(("//", "\\\\")):
        raise ValueError("请选择本机已确认的项目目录或 confirmed_plan.json。")
    path = Path(source).expanduser()
    if path.is_dir():
        path = path / ".mh" / "confirmed_plan.json"
        if not path.exists():
            path = path.with_name("writing_spec.json")
    if path.name not in ("confirmed_plan.json", "writing_spec.json") or path.parent.name != ".mh":
        raise ValueError("只能使用项目 .mh 下的 confirmed_plan.json 或 writing_spec.json。")
    if path.stat().st_size > 8_000_000:
        raise ValueError("历史记录过大，请检查文件。")
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    answers = doc.get("answers", doc.get("intake")) if isinstance(doc, dict) else None
    if not isinstance(answers, dict) or answers.get("confirmed") is not True:
        raise ValueError("历史项目尚未确认。")
    prefs = {k:v for k,v in answers.items() if k in _REUSABLE}
    if prefs.get("writing_style") == "reference":
        prefs.pop("writing_style")
    return prefs, {k:answers.get(k) for k in ("preset", "contest_year", "title", "problem_scope")}


def extra_value(q: dict, value: Any, secret) -> Any:
    key = q["key"]
    if q["type"] == "integer":
        if type(value) is not int or value < q.get("minimum", 0) or value > q.get("maximum", 2**31-1):
            raise ValueError(f"{key} 超出允许的整数范围。")
        return value
    if key == "contest_year":
        year = str(value).strip()
        if not re.fullmatch("preset|20[0-9]{2}", year):
            raise ValueError("请选择 preset 或四位比赛年份。")
        return year
    if key == "deadline":
        if not isinstance(value, str):
            raise ValueError("交付时间必须包含日期和时区。")
        if value and datetime.fromisoformat(value).utcoffset() is None:
            raise ValueError("请提供带时区的 ISO 交付时间。")
        return value
    if key == "writing_reference":
        if not isinstance(value, str) or secret.search(value) or value.startswith(("//", "\\\\")):
            raise ValueError("请选择本地参考范文。")
        path = Path(value).expanduser()
        if not path.is_file() or path.suffix.lower() not in (".md", ".txt", ".tex", ".docx", ".pdf"):
            raise ValueError("请选择本地 Markdown、TXT、TeX、DOCX 或 PDF 文件。")
        return str(path.resolve())
    if key == "figures":
        if secret.search(json.dumps(value, ensure_ascii=False)):
            raise ValueError("逐图配置不能包含凭据。")
        if value == {}:
            return {}
        from .visual import normalize_figures
        return normalize_figures(value)
    if not isinstance(value, list) or any(not isinstance(v, str) or not v.strip() or len(v) > 150 or
                                          any(ord(c)<32 for c in v) or secret.search(v) for v in value):
        raise ValueError(f"{key} 需要单行名称的数组。")
    values = [v.strip() for v in value]
    if len(set(values)) != len(values):
        raise ValueError("请移除重复项。")
    if q.get("catalog") and values:
        unknown = set(values) - set(registry.ids(q["catalog"]))
        if unknown:
            raise ValueError(f"未找到 {sorted(unknown)}，请查阅 mma capabilities {q['catalog']}。")
    return values


def receipt(rows, answers, preset, rules, missing, history_info, errors=()):
    mode = answers.get("control_mode", "grouped")
    grouped = {g["id"]: [] for g in registry.INTAKE_GROUPS}
    for q in rows:
        if q["key"] in missing or q["status"] == "error":
            grouped[q["group"]].append(q["key"])
    group = next((k for k,v in grouped.items() if v), None)
    if "control_mode" in missing:
        focus = ["control_mode"]
    elif "history_from" in missing or any(e["field"] == "history_from" for e in errors):
        focus = ["history_from"]
    elif not errors and missing == ["confirmed"]:
        focus = ["confirmed"]
    elif mode in ("expert", "recommended"):
        focus = [k for batch in grouped.values() for k in batch]
    else:
        focus = grouped.get(group, [])
    fixed = {k:preset[k] for k in ("lang","mode","tex_engine") if preset and k in preset}
    if rules:
        fixed["official_rules"] = rules
    origin = {q["key"]: q["origin"] for q in rows if q.get("origin")}
    origin.update({k:"contest_rule" for k in fixed})
    decisions = [
        "清洗前核对样本量、缺失机制与异常值。数据不足时先按许可处理。",
        "比较模型前确认假设、划分、指标和基准。验证失败时记录原因再调整。",
        "绘图前检查真实数据与选定图型是否相容。改动指定方案需重新确认。",
    ]
    year = answers.get("contest_year", "preset")
    if year != "preset" and year not in str((rules or {}).get("checked_year","")):
        decisions.insert(0, "指定年份超出套件收录的规则范围。开工前核对当年官方文件，不能把旧规则当作新规则。")
    diff = {k:{"previous":v,"current":answers.get(k)} for k,v in history_info.items() if answers.get(k)!=v}
    return {"mode":mode, "active_group":group, "ask_next":focus, "origins":origin, "fixed":fixed,
            "history_diff":diff, "deferred_decisions":decisions,
            "items":[{"field":q["key"], "label":q["label"], "value":q["value"], "origin":q.get("origin")}
                     for q in rows if q.get("origin")]}


def write_local(target: Path, value):
    data = value if isinstance(value,str) else json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if target.is_symlink():
        raise ValueError(f"不通过链接写入 {target.name}")
    if target.is_file() and target.read_text(encoding="utf-8")==data:
        return
    with tempfile.NamedTemporaryFile("w", encoding="utf8",dir=target.parent,delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(data)
    try:
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


def save(ws: Path, raw: dict, report: dict):
    folder = ws / ".mh"
    answers = report["answers"]
    receipt = report["confirmation"]
    write_local(folder / "intake.json", raw)
    write_local(folder / "confirmed_plan.json", {"schema_version":2, "answers":answers, **receipt})
    lines = ["# 开工确认单", "", "| 选择 | 内容 | 来源 |", "|---|---|---|"]
    labels = {"explicit":"用户指定","recommended":"已接受推荐","history":"历史方案","contest_rule":"赛制要求",
              "derived":"根据已确认选项确定"}
    for row in receipt["items"]:
        text = json.dumps(row["value"], ensure_ascii=False).replace("|","&#124;")
        lines.append(f"| {row['label']} | {text} | {labels[row['origin']]} |")
    lines.extend(["", "## 赛制要求", "", json.dumps(receipt["fixed"],ensure_ascii=False), "", "## 后续决策", ""])
    lines.extend("- " + line for line in receipt["deferred_decisions"])
    write_local(folder / "confirmed_plan.md", "\n".join(lines)+"\n")
    figures = answers.get("figures") or {stem:{"variants":answers["figure_variants"],"types":answers["figure_types"]}
                                        for stem in answers.get("variant_targets",[])}
    write_local(folder / "figure_plan.json", {"default_variants":1, "figures":figures})
    writing = {k:answers.get(k) for k in ("writing_style","paper_sections","citation_style","writing_reference","template_mode")}
    writing.update(steps=[{"id":k,"check":v} for k,v in registry.WRITING_STEPS], rules=receipt["fixed"])
    writing.update(writing_guidance(writing["writing_style"], writing["writing_reference"]))
    write_local(folder / "writing_plan.json", writing)
