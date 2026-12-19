"""Read-only startup interactions and the reproducible confirmation receipt."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import json
import re
import tempfile
from typing import Any

from . import registry
from . import writing_reference

# A previous project may suggest preferences. It cannot grant permissions,
# choose inputs, or authorize computation in this one.
_REUSABLE = set("""
model_preference model_depth baseline_strategy risk_and_sanity validation_plan sensitivity_mode
decision_checkpoints method_ids algorithm_ids figure_style figure_style_family figure_style_custom
figure_palette figure_colors figure_language figure_layout figure_format journal_profile visual_profile diagram_style
diagram_palette illustration_style figure_roles cleaning_policy missing_policy writing_style citation_style
claim_trace qa_gate_mode impact_audit compile_mode solver_stack
flow_per_problem figure_3d_mode diagram_engine figure_reference
""".split())


def _remote(source: str) -> bool:
    return "://" in source or source.replace("\\", "/").startswith("//")


def history(source: str) -> tuple[dict, dict]:
    if not isinstance(source, str) or not source.strip() or _remote(source):
        raise ValueError("请选择本机已确认的项目目录或 confirmed_plan.json。")
    path = Path(source).expanduser().absolute()
    if not _local_file(path):
        raise ValueError("请选择本机项目，不能通过链接读取。")
    if path.is_dir():
        path = path / ".mh" / "confirmed_plan.json"
        if not _local_file(path.parent):
            raise ValueError("项目记录目录必须在本机。")
        if not path.exists():
            path = path.with_name("writing_spec.json")
    if path.name not in ("confirmed_plan.json", "writing_spec.json") or path.parent.name != ".mh":
        raise ValueError("只能使用项目 .mh 下的 confirmed_plan.json 或 writing_spec.json。")
    if not _local_file(path) or not path.is_file() or path.stat().st_size > 8_000_000:
        raise ValueError("历史记录过大，请检查文件。")
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    answers = doc.get("answers", doc.get("intake")) if isinstance(doc, dict) else None
    if not isinstance(answers, dict) or answers.get("confirmed") is not True:
        raise ValueError("历史项目尚未确认。")
    previous = {k:v for k,v in answers.items() if k in _REUSABLE or k in ("preset","contest_year","title","problem_scope")}
    prefs = {k:v for k,v in previous.items() if k in _REUSABLE}
    if prefs.get("writing_style") in writing_reference.BY_REFERENCE:
        prefs.pop("writing_style")
    if prefs.get("diagram_engine") == "ai-schematic":
        prefs.pop("diagram_engine")
    if prefs.get("figure_reference") == "cns_contact_sheet":
        prefs.pop("figure_reference")
    return prefs, previous



def _local_file(path):
    """Avoid following shares or redirected folders during optional input inspection."""
    import stat

    for part in reversed((path, *path.parents)):
        if getattr(part.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or part.is_symlink():
            return False
    return True


def _read_statement(path: Path) -> str:
    """Read a bounded text sample only. No macros, embedded scripts or external requests."""
    if path.stat().st_size > 8_000_000:
        raise ValueError("文件过大")
    if path.suffix.lower() == ".pdf":
        import pymupdf
        with pymupdf.open(path) as source:
            return "\n".join(source[i].get_text()[:12000] for i in range(min(12, len(source))))
    with path.open(encoding="utf-8-sig") as source:
        return source.read(64000)


def preflight(source, scope, preset):
    """Use only the selected input location. Findings are prompts, not authoritative rules."""
    import itertools
    info = {"submission_files": [], "simulation": False, "support": False,
            "statement_files": [], "notices": [], "truncated": False}
    notes = info["notices"]
    if preset in ("cumcm", "cumcm-docx"):
        notes.append("对照本届格式文件，分开核对电子匿名稿与纸质承诺书、编号页。另查支撑材料、源码、AI 使用边界与披露。")
    if not isinstance(source, str) or source in ("pasted", "none", "workspace_data", ""):
        return info
    if any(c in source for c in "\n\r\x00") or _remote(source):
        return info
    candidates = {}
    statements = []
    pattern = r"(?i)(?:result|answer|结果|答案)[_\- ]*([0-9]+)(?:[-_][a-z0-9]+)*\.(?:xlsx?|csv|txt|json)"
    try:
        root = Path(source).expanduser().absolute()
        if not _local_file(root):
            return info
        files = []
        pending = [(root, 0)]
        remaining = 320
        while pending and remaining > 0:
            parent, depth = pending.pop()
            listed = list(itertools.islice(parent.iterdir(), remaining+1)) if parent.is_dir() else [parent]
            info["truncated"] |= len(listed) > remaining
            for child in listed[:remaining]:
                remaining -= 1
                if child.name.startswith(".") or not _local_file(child):
                    continue
                if child.is_dir():
                    if depth < 3:
                        pending.append((child, depth+1))
                    else:
                        info["truncated"] = True
                elif child.is_file():
                    files.append(child)
        if pending or info["truncated"]:
            info["truncated"] = True
            notes.append("仅抽查指定目录的前三层子目录和最多 320 个条目，请核对其余附件。")
        from . import input_profile, attachments
        info["attachments"] = attachments.inventory(files, root, notes)
        info["truncated"] |= info["attachments"]["truncated"]
        profile = input_profile.inspect(files)
        if profile:
            info["data_profile"] = profile
            notes.extend(profile["suggestions"])
        for path in sorted(files):
            if re.fullmatch(pattern, path.name):
                candidates[path.name.casefold()] = path.name
            if path.suffix.lower() in attachments.TEXT:
                statements.append(path)
        statements.sort(key=lambda p: (not re.search(r"题|说明|要求|problem|statement|readme", p.stem, re.I),
                                        p.suffix.lower() != ".pdf", len(p.parts), str(p)))
        if len(statements) > 4:
            info["truncated"] = True
            notes.append("仅读取前四份可能的题面，请核对其余文档。")
        for path in statements[:4]:
            try:
                contents = _read_statement(path)
            except (OSError, ValueError, RuntimeError, ImportError):
                notes.append(f"{path.name} 无法提取文字，请手动核对附件。")
                continue
            if not contents.strip():
                notes.append("部分题面没有可识别文字，请核对扫描件。")
                continue
            info["statement_files"].append(path.name)
            for match in re.finditer(pattern, contents):
                candidates.setdefault(match[0].casefold(), match[0])
            info["simulation"] |= bool(re.search(
                r"模拟器|仿真器|正式测试|测试平台|simulator|official test", contents, re.I))
            info["support"] |= bool(re.search(r"支撑材料|support(?:ing)? materials", contents, re.I))
    except (OSError, ValueError, RuntimeError):
        notes.append("无法完整读取题目目录，请核对输入路径、题面和附件。")
    for name in sorted(candidates.values()):
        key = re.fullmatch(pattern, name)[1]
        if scope == "all" or scope is None or key.lstrip("0") in str(scope).split(","):
            info["submission_files"].append(name)
    if info["submission_files"]:
        notes.append("核对题面要求和附件表格。建议按原文件名提交，检查工作表、列顺序、行数及单位。")
    if info["simulation"]:
        notes.append("发现模拟器或正式测试要求。核实适用子问题、资格、开放时限、协议和日志。不得用本地模拟替代正式成绩。")
    if info["support"]:
        notes.append("题面提及支撑材料，核对归档范围及文件大小限制。")
    return info


def adaptive_default(answers):
    """A solver preference or one fixed axis cannot opt the other questions out."""
    return "adaptive" in (answers.get("baseline_strategy"), answers.get("validation_plan"))


def proof_only(answers: dict) -> bool:
    """A partial plan or an unknown number of questions cannot exempt the whole project."""
    scope = answers.get("problem_scope")
    plans = answers.get("subproblem_plans")
    if not isinstance(scope, str) or not re.fullmatch(r"[1-9]\d*(?:,[1-9]\d*)*", scope):
        return False
    expected = {"q"+part for part in scope.split(",")}
    if not isinstance(plans, dict) or set(plans) != expected:
        return False
    if (answers.get("simulation_mode", "none") != "none" or answers.get("submission_files")
            or answers.get("figures") or answers.get("variant_targets")
            or set(answers.get("deliverables") or []) & {"code", "figures", "slides_pptx", "submission_data"}):
        return False
    return all(isinstance(plan, dict) and plan.get("validation") in ("proof", "proof_certificate")
               and (plan.get("baseline") == "exempt" and str(plan.get("reason") or "").strip()
                    or plan.get("baseline") == "not_applicable" and str(plan.get("baseline_reason") or "").strip())
               and not plan.get("sensitivity") and plan.get("solver", "auto") == "auto"
               for plan in plans.values())


def _subproblem_plans(value, secret):
    if not isinstance(value, dict):
        raise ValueError("逐问方案须为以 q1、q2 等编号为键的对象。")
    plans = {}
    for name, plan in value.items():
        if not isinstance(name, str) or not re.fullmatch(r"[qQ]?[1-9][0-9]{0,5}", name):
            raise ValueError("仅支持 q1、q2 等正整数子问题编号。")
        key = "q" + name.lower().removeprefix("q")
        if key in plans or not isinstance(plan, dict) or not plan:
            raise ValueError("同一子问题只能有一个非空方案。")
        if set(plan) - set(registry.SUBPROBLEM_OPTIONS) - {"reason","baseline_reason"}:
            raise ValueError(f"{key} 出现未知选项，请对照逐问方案目录。")
        for field, choices in registry.SUBPROBLEM_OPTIONS.items():
            if field in plan and plan[field] not in choices:
                raise ValueError(f"{key}.{field} 可选 {', '.join(choices)}。")
        if "baseline_reason" in plan or plan.get("baseline") == "not_applicable":
            text = plan.get("baseline_reason")
            if (plan.get("baseline") != "not_applicable" or not plan.get("paradigm")
                    or not isinstance(text,str) or not text.strip() or len(text)>500
                    or any(ord(c)<32 for c in text) or secret.search(text)):
                raise ValueError(f"{key} 请指定研究范式 paradigm 和不适合比较的理由 baseline_reason。")
        if plan.get("baseline") in ("exempt","not_applicable") and plan.get("contribution"):
            raise ValueError(f"{key} 已豁免基准，不能同时要求竞争对照或消融。")
        if "reason" in plan or plan.get("baseline") == "exempt":
            reason = plan.get("reason")
            if (not isinstance(reason, str) or not reason.strip() or len(reason) > 500
                    or any(ord(c)<32 for c in reason) or secret.search(reason)):
                raise ValueError(f"{key} 需要单行、非空且不含凭据的说明，基准豁免必须说明理由。")
        if not (set(plan) & set(registry.SUBPROBLEM_OPTIONS)):
            raise ValueError(f"{key} 需要明确的验证、基准、求解器或灵敏度选项。")
        plans[key] = dict(plan)
    return plans

def extra_value(q: dict, value: Any, secret) -> Any:
    key = q["key"]
    if q["type"] == "integer":
        if type(value) is not int or value < q.get("minimum", 0) or value > q.get("maximum", 2**31-1):
            raise ValueError(f"{key} 超出允许的整数范围。")
        return value
    if key == "contest_context":
        from .contest_rules import validate_context
        if secret.search(json.dumps(value, ensure_ascii=False)):
            raise ValueError("赛事依据不得含私人凭据。")
        return validate_context(value)
    if key == "contest_year":
        year = str(value).strip()
        if not re.fullmatch("preset|20[0-9]{2}", year):
            raise ValueError("请选择 preset 或四位比赛年份。")
        return year
    if key == "deadline":
        if not isinstance(value, str):
            raise ValueError("交付时间必须包含日期和时区。")
        if value.strip().casefold() in {"无截止","无截止时间","演练无截止","不设截止","不限","none","no deadline"}:
            return ""
        try:
            aware = not value or datetime.fromisoformat(value).utcoffset() is not None
        except ValueError:
            aware = False
        if not aware:
            raise ValueError("请提供带时区的 ISO 交付时间。")
        return value
    if key == "writing_reference":
        if isinstance(value,dict):
            from .reference_layout import annotations
            marks={k:v for k,v in value.items() if k!="path"}
            annotations(marks)
            path=extra_value(q,value.get("path"),secret)
            return dict(marks,path=path)
        if not isinstance(value, str) or secret.search(value) or _remote(value):
            raise ValueError("请选择本地参考范文。")
        path = Path(value).expanduser().absolute()
        if not _local_file(path) or not path.is_file() or path.suffix.lower() not in (".md", ".txt", ".tex", ".docx", ".pdf"):
            raise ValueError("请选择本地 Markdown、TXT、TeX、DOCX 或 PDF 文件。")
        return str(path.resolve())
    if key == "subproblem_plans":
        return _subproblem_plans(value, secret)
    if key == "figures":
        if secret.search(json.dumps(value, ensure_ascii=False)):
            raise ValueError("逐图配置不能包含凭据。")
        if value == {}:
            return {}
        from .visual import normalize_figures
        return normalize_figures(value)
    if not isinstance(value, list) or any(not isinstance(v, str) or not v.strip() or len(v) > (2048 if key == "rules_documents" else 150) or
                                          any(ord(c)<32 for c in v) or secret.search(v) for v in value):
        raise ValueError(f"{key} 需要单行名称的数组。")
    values = [v.strip() for v in value]
    if len(set(values)) != len(values):
        raise ValueError("请移除重复项。")
    if key == "rules_documents":
        result = []
        for name in values:
            if _remote(name):
                raise ValueError("规则依据须为本地文件，不接受网络地址。")
            path = Path(name).expanduser().absolute()
            if not _local_file(path) or not path.is_file() or path.suffix.lower() not in (
                    ".doc", ".docx", ".pdf", ".md", ".txt", ".rtf", ".odt", ".htm", ".html"):
                raise ValueError("规则依据须为本地文档、PDF 或 HTML 存档。仅作证据，不执行脚本。")
            result.append(str(path.resolve()))
        if len(set(result)) != len(result):
            raise ValueError("规则文件不可重复。")
        return result
    if key == "submission_files":
        from pathlib import PureWindowsPath
        for name in values:
            if (name.startswith(".") or name.endswith(".") or any(c in name for c in '<>:"/\\|?*')
                    or not Path(name).suffix or PureWindowsPath(name).is_reserved()):
                raise ValueError("逐项填写 submission/ 内的文件名（含扩展名），不可带路径或保留字符。")
        if len({name.casefold() for name in values}) != len(values):
            raise ValueError("提交文件名不可重复。")
    if q.get("catalog") and values:
        catalogs=[q["catalog"]]+([q["additional_catalog"]] if q.get("additional_catalog") else [])
        unknown = set(values).difference(*(registry.ids(c) for c in catalogs))
        if unknown:
            raise ValueError(f"未找到 {sorted(unknown)}，请查阅 mma capabilities {' 或 '.join(catalogs)}。")
    return values


def receipt(rows, answers, preset, rules, missing, history_info, errors=(), *, preflight_info=None):
    mode = answers.get("control_mode", "grouped")
    grouped = {g["id"]: [] for g in registry.INTAKE_GROUPS}
    for q in rows:
        if q["key"] in missing or q["status"] == "error":
            grouped[q["group"]].append(q["key"])
    group = next((k for k,v in grouped.items() if v), None)
    by_key = {q["key"]:q for q in rows}
    review = []
    for g in registry.INTAKE_GROUPS:
        keys = grouped[g["id"]]
        if keys:
            needs = [k for k in keys if by_key[k]["required_without_default"]
                     or by_key[k]["default"] is None or by_key[k]["status"] == "error"]
            review.append({"group":g["id"], "title":g["title"],
                           "needs_input":needs,
                           "suggestions":{k:by_key[k]["default"] for k in keys if k not in needs}})
    core = [k for k in ("preset", "title", "problem_scope", "data_source") if k in missing]
    invalid = list(dict.fromkeys(e["field"] for e in errors
                                 if e["code"] != "missing_required" and e["field"] in by_key))
    required = [k for item in review for k in item["needs_input"]]
    if "control_mode" in missing:
        focus = ["control_mode"]
    elif "history_from" in missing or any(e["field"] == "history_from" for e in errors):
        focus = ["history_from"]
    elif invalid:
        focus = invalid[:4]
    elif errors and any(e["code"] != "missing_required" for e in errors):
        # An invalid control flag or unknown field needs correction before confirmation.
        focus = []
    elif core:
        focus = core if mode == "recommended" else [k for k in core if by_key[k]["group"] == by_key[core[0]]["group"]]
    elif not errors and missing == ["confirmed"]:
        focus = ["confirmed"]
    elif required:
        focus = [k for k in required if by_key[k]["group"] == by_key[required[0]]["group"]][:4]
    elif mode == "recommended" and review:
        # Review all suggested choices by group. Only a user can accept them.
        focus = ["accepted_groups"]
    elif mode == "expert":
        focus = grouped.get(group, [])
    else:
        focus = grouped.get(group, [])[:4]
    if focus and focus[0] in by_key:
        group = by_key[focus[0]]["group"]
    elif focus and focus[0] == "history_from":
        group = registry.INTAKE_GROUPS[0]["id"]
    elif focus == ["accepted_groups"]:
        group = None
    fixed = {k:preset[k] for k in ("lang","mode","tex_engine") if preset and k in preset}
    if rules:
        fixed["official_rules"] = rules
    if adaptive_default(answers):
        fixed["research_protocol"] = "adaptive"
    origin = {q["key"]: q["origin"] for q in rows if q.get("origin")}
    origin.update({k:"contest_rule" for k in fixed})
    if "research_protocol" in fixed:
        origin["research_protocol"] = "derived"
    decisions = [
        "清洗前核对样本量、缺失机制与异常值。数据不足时先按许可处理。",
        "比较模型前确认假设、划分、指标和基准。验证失败时记录原因再调整。",
        "绘图前检查真实数据与选定图型是否相容。改动指定方案需重新确认。",
    ]
    year = answers.get("contest_year", "preset")
    if year != "preset" and year not in str((rules or {}).get("checked_year","")):
        decisions.insert(0, "指定年份超出套件收录的规则范围。开工前核对当年官方文件，不能把旧规则当作新规则。")
    diff = {k:{"previous":v,"current":answers.get(k)} for k,v in history_info.items() if answers.get(k)!=v}
    reused = [k for k,v in origin.items() if v=="history"]
    return {"mode":mode, "active_group":group, "ask_next":focus, "origins":origin, "fixed":fixed,
            "review":review, "preflight":preflight_info or {},
            "history_reuse":({"inherited":reused,
                              "overridden":[k for k in diff if k in _REUSABLE and k in answers],
                              "reconfirm":[q["key"] for q in rows if q["key"] not in reused and q["key"] in missing],
                              "recommended":[k for k,v in origin.items() if v=="recommended"],
                              "excluded":[q["key"] for q in rows if q["key"] not in _REUSABLE
                                          and q.get("applicable") and q["key"] != "control_mode"],
                              "notice":"只复用兼容偏好。题面、范围、授权、交付文件、运行预算和目标图重新核实。"}
                             if mode=="history" else {}),
            "history_diff":diff, "deferred_decisions":decisions,
            "items":[{"field":q["key"], "label":q["label"], "value":q["value"], "origin":q.get("origin")}
                     for q in rows if q.get("origin")]}


def conversation(doc):
    """Short, replayable reply. Detailed choices stay in the unfiltered catalogue."""
    receipt = doc["confirmation"]
    active = set(receipt["ask_next"])
    out = {k:doc[k] for k in ("ok", "ready", "confirmed", "answers", "errors", "missing", "next_action")}
    out["confirmation"] = {k:receipt[k] for k in ("ask_next", "active_group", "mode")}
    if receipt["active_group"]=="figures_and_visualization" or (
        "accepted_groups" in active and any(r["group"]=="figures_and_visualization" for r in receipt["review"])
    ):
        from .studio import menu
        out["visual_choices"] = menu()
    fields = ("key", "label", "prompt", "choices", "choice_labels", "default",
              "gallery", "parameters", "dimensions", "example")
    out["questions"] = [{k:r[k] for k in fields if r.get(k) is not None}
                        for r in doc["questions"] if r["key"] in active]
    if "accepted_groups" in active:
        out["confirmation"]["review"] = receipt["review"]
        out["next_action"] = "逐组展示建议与选择后果，仅提交用户明确接受的组或字段。"
    if "confirmed" in active or doc["ready"]:
        for key in ("items", "origins", "deferred_decisions", "fixed"):
            out["confirmation"][key] = receipt[key]
    if "history_from" in active:
        out["next_action"] = "请指定本地历史工作区。只复用偏好，权限和交付要求重新确认。"
    for key in ("preflight","history_reuse","visual_warnings"):
        if receipt.get(key):
            out["confirmation"][key] = receipt[key]
    info = out["confirmation"].get("preflight", {})
    if len(info.get("attachments", {}).get("entries", [])) > 8:
        info = dict(info)
        info["attachments"] = {k:v for k,v in info["attachments"].items() if k != "entries"}
        info["details"] = "完整附件清单见非摘要模式 preflight.attachments.entries"
        out["confirmation"]["preflight"] = info
    if active and not doc["errors"] and set(r["key"] for r in out["questions"]) == active:
        out["next_action"] = "只询问本轮问题。保留已有选择，合并答复后再次校验。"
    return out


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
    if adaptive_default(answers):
        answers = dict(answers, research_protocol="adaptive")
    receipt = report["confirmation"]
    write_local(folder / "intake.json", raw)
    write_local(folder / "confirmed_plan.json", {"schema_version":2, "figure_review_version":1, "print_proof":True, "answers":answers, **receipt})
    lines = ["# 开工确认单", "", "| 选择 | 内容 | 来源 |", "|---|---|---|"]
    labels = {"explicit":"用户指定","recommended":"已接受推荐","history":"历史方案","contest_rule":"赛制要求",
              "derived":"根据已确认选项确定"}
    for row in receipt["items"]:
        text = json.dumps(row["value"], ensure_ascii=False).replace("|","&#124;")
        lines.append(f"| {row['label']} | {text} | {labels[row['origin']]} |")
    lines.extend(["", "## 赛制要求", "", json.dumps(receipt["fixed"],ensure_ascii=False), "", "## 后续决策", ""])
    lines.extend("- " + line for line in receipt["deferred_decisions"])
    if receipt.get("preflight",{}).get("notices"):
        lines.extend(["", "## 题面及附件核对", ""])
        lines.extend("- " + note for note in receipt["preflight"]["notices"])
    profile = receipt.get("preflight",{}).get("data_profile")
    if profile:
        lines.extend(["", "## 数据抽样范围", "", profile["limits"]])
        for sample in profile["tables"]:
            count = sum(row.get("sampled_rows", 0) for row in sample.get("sheets", [sample]))
            lines.append(f"- {sample['file']} · 抽样 {count} 行" if sample["status"] == "sampled"
                         else f"- {sample['file']} · 无法抽样，请人工检查。")
    if receipt.get("history_reuse"):
        lines.extend(["", "## 历史偏好", "", receipt["history_reuse"]["notice"],
                      "已复用 " + "、".join(receipt["history_reuse"]["inherited"])])
    write_local(folder / "confirmed_plan.md", "\n".join(lines)+"\n")
    figures = answers.get("figures") or {stem:{"variants":answers["figure_variants"],"types":answers["figure_types"]}
                                        for stem in answers.get("variant_targets",[])}
    write_local(folder / "figure_plan.json", {"review_version":1, "print_proof":True, "default_variants":1, "figures":figures})
    writing = {k:answers.get(k) for k in ("writing_style","decision_page","paper_sections","citation_style","writing_reference","template_mode")}
    writing.update(steps=[{"id":k,"check":v} for k,v in registry.WRITING_STEPS], rules=receipt["fixed"])
    expected=receipt.get("preflight",{}).get("writing_reference",{}).get("sha256")
    writing.pop("writing_reference",None)
    writing.update(writing_reference.read_for_project(answers,expected_hash=expected))
    write_local(folder / "writing_plan.json", writing)
