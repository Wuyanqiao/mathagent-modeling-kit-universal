"""Scope contest clauses to one edition. No network or guessed cross-year rules."""
import json
import re

from .paths import ASSETS_DIR

ROOT = ASSETS_DIR / "contest_rules"
_PRIORITY = {"guide": 1, "template": 2, "rules": 3, "problem": 4, "notice": 5, "erratum": 6}
_TEXT = {"division", "language", "problem", "team", "mode"}
_FLAGS = {"ai_used", "independent_work", "independent_review", "human_verified"}
_NUMS = {"body_page_limit", "body_start", "total_page_limit", "char_limit", "max_support_mb",
         "max_pdf_mb", "summary_max_pages", "margin_mm", "min_font_pt"}
_BOOL = {"forbid_identity", "exclude_cover_in_electronic_pdf", "require_toc", "forbid_toc",
         "require_source_code_in_appendix", "forbid_header", "control_sheet", "inline_ai",
         "ai_in_support", "strict_size"}
_LIST = {"font_pt", "paper_size", "deliverables", "documents", "required_files"}
_STR = {"team_format", "filename", "header", "footer", "typography", "ai_detail", "ai_disclosure",
        "independence", "support"}
_NAME = re.compile(r"[\w .-]+")


def _year(value):
    if not re.fullmatch(r"(?:19|20|21)\d\d", str(value)):
        raise ValueError("规则年份应为四位数字。")
    return int(value)


def _clause(key, v):
    if key in _NUMS:
        return type(v) in (int, float) and 0 < v < 10**9 and (key in {"margin_mm", "min_font_pt", "max_pdf_mb", "max_support_mb"} or type(v) is int)
    if key in _BOOL:
        return type(v) is bool
    if key in _LIST:
        return isinstance(v, list) and all(
            type(x) in (int, float) and 0 < x <= 100 if key == "font_pt" else
            isinstance(x, str) and x.strip() and (key != "required_files" or _NAME.fullmatch(x))
            for x in v)
    if key in _STR and isinstance(v, str) and v.strip():
        if key in {"filename", "ai_detail"}:
            return bool(_NAME.fullmatch(v.replace("{team}", "t").replace("{problem}", "p")))
        if key == "team_format":
            return bool(re.fullmatch(r"[\w#-]+", v))
        return True
    return False


def validate_context(value):
    if value is None:
        return {}
    if not isinstance(value, dict) or set(value) - _TEXT - _FLAGS - {"year", "rules"}:
        raise ValueError("contest_context 仅接受年份、组别、语言、场景、队号、题号、AI 使用、独立性和规则来源。")
    ctx = dict(value)
    if ctx.get("year") in ("", None, "preset"):
        ctx.pop("year", None)
    else:
        ctx["year"] = _year(ctx["year"])
    for key in _TEXT & ctx.keys():
        v = ctx[key]
        if not isinstance(v, str) or not re.fullmatch(r"[\w -]{1,80}", v) or not v.strip():
            raise ValueError(f"请检查 {key}。")
        ctx[key] = v.strip()
    if ctx.get("mode", "practice") not in {"practice", "research", "official"}:
        raise ValueError("mode 应为 practice、research 或 official。")
    for key in _FLAGS & ctx.keys():
        if type(ctx[key]) is not bool:
            raise ValueError(f"{key} 必须使用布尔值。")
    if "rules" in ctx:
        if not isinstance(ctx["rules"], list):
            raise ValueError("rules 应是有明确书面依据的条款列表。")
        rows = []
        for row in ctx["rules"]:
            if (not isinstance(row, dict) or row.get("kind") not in _PRIORITY
                    or set(row) - {"kind", "year", "division", "language", "problem", "source", "locator", "clauses"}
                    or not isinstance(row.get("clauses"), dict) or not row["clauses"]
                    or any(not isinstance(row.get(k), str) or not row[k].strip() for k in ("source", "locator"))
                    or any(not isinstance(row.get(k, ""), str) for k in ("division", "language", "problem"))):
                raise ValueError("当届原文应注明 kind、year、source、locator 和 clauses。")
            for key, val in row["clauses"].items():
                if not _clause(key, val):
                    raise ValueError(f"无法应用条款 {key}，请按字段类型登记并核对原文。")
            rows.append(dict(row, year=_year(row.get("year"))))
        ctx["rules"] = rows
    return ctx


def resolve(preset_id, context=None):
    """Return one projection for the questionnaire, workspace, audit and delivery."""
    ctx = validate_context(context)
    preset = json.loads((ROOT / "presets_official.json").read_text(encoding="utf-8-sig"))["presets"].get(preset_id, {})
    editions = json.loads((ROOT / "editions.json").read_text(encoding="utf-8-sig"))
    rows = [r for r in editions if preset_id in r["presets"]] + ctx.get("rules", [])
    ctx.setdefault("mode", "practice")
    ctx.setdefault("language", "en" if preset_id in {"default-en", "mcm", "mcm-docx", "apmcm", "apmcm-docx"} else "zh")
    winner, conflicts, unresolved, ignored = {}, [], [], []
    tied = set()
    for row in sorted(rows, key=lambda r: _PRIORITY[r["kind"]]):
        if any(row.get(key) and row[key] != ctx.get(key) for key in ("year", "language", "division", "problem")):
            ignored.append({k: v for k, v in row.items() if k not in ("clauses", "presets")})
            continue
        source = {k: v for k, v in row.items() if k not in ("clauses", "presets")}
        source["origin"] = "edition" if "presets" in row else "supplied"
        for key, value in row["clauses"].items():
            old = winner.get(key, (preset.get(key), dict(kind="preset", source="presets_official.json",
                                                       year=preset.get("checked_year"))))
            if old[0] is not None and old[0] != value:
                tie = old[1]["kind"] == row["kind"]
                conflicts.append(dict(clause=key, old=old[0], old_source=old[1], new=value, source=source,
                                      reason="同级原文冲突，待核" if tie else "适用范围一致，按来源优先级选择后者"))
                if tie:
                    tied.add(key)
                    continue
            if old[1]["kind"] != row["kind"]:
                tied.discard(key)
            winner[key] = (value, source)
    for key in sorted(tied):
        unresolved.append(f"{key} 有同级冲突，请确认勘误。")
        winner.pop(key, None)
    if all(winner.get(key, (False,))[0] for key in ("require_toc", "forbid_toc")):
        unresolved.append("目录条款同时要求和禁止，请核实适用范围。")
    # Legacy workspaces still run their configured checks. Never label them as
    # verified, or inject unmatched legacy constraints into a dated edition.
    resolved = dict(preset) if not ctx.get("year") and ctx["mode"] != "official" else {
        k: preset[k] for k in ("organizer", "official_site") if k in preset}
    if ctx.get("year"):
        resolved["checked_year"] = str(ctx["year"])
    if not winner:
        unresolved.append("未核实该赛事、年份、语言及组别的适用规则。预设仅供参考。")
    elif not any(row[1]["kind"] in {"rules", "problem"} for row in winner.values()):
        unresolved.append("缺少当届题面或规则正文，不能仅凭模板、指南或通知判定合规。")
    if winner and "ai_disclosure" not in winner:
        unresolved.append("AI 使用及披露条款未核实。")
    if "ai_disclosure" in winner and winner["ai_disclosure"][1]["kind"] == "guide":
        unresolved.append("AI 条款仅有辅助指南，仍需核对该届独立政策。")
    if (preset_id in {"mcm","mcm-docx"} and ctx.get("year")==2026 and
            not any(r.get("problem")==ctx.get("problem") and r.get("kind")=="problem"
                    and r.get("year")==ctx["year"] for r in rows)):
        unresolved.append("请按题号核对指定文种和提交清单。")
    if ctx["mode"] == "official":
        if "ai_used" not in ctx:
            unresolved.append("须按实际情况确认 AI 使用。")
        if "independence" in winner and ctx.get("independent_work") is not True:
            unresolved.append("未确认参赛队独立或主导核心工作，披露不能代替独立完成。")
        if (winner.get("independence", (None,))[0] == "team_led_manual_checks"
                and ctx.get("ai_used") and ctx.get("human_verified") is not True):
            unresolved.append("尚未逐项人工核验 AI 输出。")
    resolved.update({k: v for k, (v, _) in winner.items()})
    resolved.update(context=ctx, conflicts=conflicts, unresolved=unresolved, ignored_sources=ignored,
                    sources={k: s for k, (_, s) in winner.items()},
                    rule_status="unverified" if not winner else "partial" if unresolved else "scoped")
    return resolved


def configure_template(path, preset_id, rules):
    """Substitute only trusted tokens in a *newly copied* English template."""
    ctx = rules.get("context") or {}
    team = ctx.get("team", "") if ctx.get("mode") == "official" else ""
    problem = ctx.get("problem", "")
    year = str(ctx.get("year",""))
    source = path.read_text(encoding="utf-8")
    if preset_id == "mcm":
        if re.fullmatch(r"\d{4}", year):
            source = source.replace(r"\newcommand{\ContestYear}{}", r"\newcommand{\ContestYear}{"+year+"}")
        if re.fullmatch(r"[a-zA-Z0-9-]+",team):
            source = source.replace("tcn = 0000", "tcn = "+team)
        if re.fullmatch("[A-Z]",problem):
            source = source.replace("problem = A,", "problem = "+problem+",")
    elif preset_id == "apmcm":
        if re.fullmatch(r"[a-zA-Z0-9-]+",team):
            source = source.replace(r"\baominghao{PRACTICE}",r"\baominghao{"+team+"}")
        if re.fullmatch("[A-Z]",problem):
            source = source.replace(r"\tihao{A}",r"\tihao{"+problem+"}")
    path.write_text(source, encoding="utf-8")
