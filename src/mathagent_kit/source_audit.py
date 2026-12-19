"""Validate research inputs in the workspace without performing any network access."""
from __future__ import annotations

import datetime as dt
from urllib.parse import urlsplit
from .execution_checks import local, read_json, fingerprint

PATH = "DATA_SOURCES.json"


def active(a):
    return a.get("research_protocol") == "adaptive" or any(
        p.get("paradigm") for p in (a.get("subproblem_plans") or {}).values())


def _text(row, *fields):
    missing = [k for k in fields if not isinstance(row.get(k), str) or
               row[k].strip().casefold() in {"", "-", "tbd", "todo", "ok", "待定", "通过"}]
    if missing:
        raise ValueError(f"{PATH} 缺少依据 {missing}")


def _time(value):
    stamp = dt.datetime.fromisoformat(str(value))
    if stamp.utcoffset() is None:
        raise ValueError("发布时间和决策时刻须包含时区。")
    return stamp


def next_sources(permission, failure):
    if permission != "public":
        return ["保持离线，列出用户已有数据、无法识别的目标及补充数据所需授权。"]
    options = {
        "unavailable": "核对发布机构的下载目录、版本化归档和公开镜像。拒绝访问时不得绕过认证。",
        "format": "核对 MIME、文件签名及数据字典，查找同一机构的 CSV、分表或公开 API。",
        "coverage": "比较其他采样集或时空窗口，重新核对可用时点、尺度、定义和代表性。",
        "semantics": "查找原始统计口径或独立测量。未建立代理关系前，限制结论。",
    }
    return [options.get(failure, options["unavailable"]),
            "记录每次尝试、版本及失败依据。改变研究目标或外部授权须重新确认。"]


def audit(ws, answers):
    """Require verifiable inputs when data are used. A failed lookup is not an observation."""
    doc = read_json(local(ws, PATH))
    rows = doc.get("sources")
    gaps = doc.get("gaps", [])
    if not isinstance(rows, list) or not isinstance(gaps, list):
        raise ValueError("sources 和 gaps 应为数组。")
    if not rows:
        _text(doc, "no_data_reason", "scope_limit")
        if doc.get("scope") not in ("theory", "scenario", "unidentified"):
            raise ValueError("没有可用来源时只能标为理论、情景或不可识别，并说明原因。")
    checked, notes, units, used = {}, [], {}, set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("每项来源应为对象。")
        _text(row, "path", "origin", "version", "coverage", "selection_bias", "processing", "role")
        rel = row["path"].replace("\\","/")
        if row["role"] not in {"feature", "outcome", "calibration", "given", "scenario", "reference"}:
            raise ValueError(f"{rel} 需区分事前特征、事后结果、校准、题给、情景或参考。")
        if (rel,row["role"]) in used:
            raise ValueError(f"同一文件和用途重复登记 {rel}")
        used.add((rel,row["role"]))
        path = local(ws, rel)
        value = fingerprint(path)
        if row.get("sha256") and value != row["sha256"]:
            raise ValueError(f"{rel} 已变化，请核对版次。")
        if value in checked.values() and rel not in checked:
            _text(row, "duplicate_reason")
        checked[rel] = value
        dt.date.fromisoformat(str(row.get("accessed")))
        if "acquired_online" in row and type(row["acquired_online"]) is not bool:
            raise ValueError("acquired_online 须为布尔值。")
        if row.get("acquired_online"):
            url = urlsplit(row["origin"])
            if answers.get("additional_data") != "public" or url.scheme not in ("http","https") or not url.hostname:
                raise ValueError("本次获取网络数据须有补充数据授权与原始公开来源。")
            if url.username or url.password or url.query or url.fragment:
                raise ValueError("来源只保留不含凭据的公开地址，检索条件另记。")
        if row["role"] == "feature":
            if _time(row.get("available_at")) > _time(row.get("decision_at")):
                raise ValueError(f"{rel} 发布时间晚于决策时刻，不得作为当期特征。")
        dictionary = row.get("fields")
        if not isinstance(dictionary, dict) or not dictionary:
            raise ValueError(f"{rel} 需列出使用的字段、语义及单位。")
        for key, field in dictionary.items():
            if not isinstance(field, dict):
                raise ValueError(f"{key} 需说明含义和单位。")
            _text(field,"definition","unit")
            if key in units and units[key] != field["unit"]:
                _text(field,"conversion")
            units[key] = field["unit"]
        if path.suffix.lower() in {".csv",".tsv"}:
            import csv
            from .input_profile import _delimited
            table = _delimited(path)
            with path.open(encoding=table["encoding"],newline="") as f:
                header = next(csv.reader(f, delimiter=table["delimiter"]), [])
            if set(dictionary)-set(header) or len(set(header)) != len(header):
                raise ValueError(f"{rel} 字段与实际表头不符或存在重名列。")
            if table.get("ragged_rows") or table.get("duplicate_prefix_rows") or any(
                    k in c["types"] for c in table.get("columns",[]) for k in ("blank","missing_marker")):
                _text(row, "quality_action")
    if len(checked)>1:
        _text(doc,"harmonization")
    for gap in gaps:
        if not isinstance(gap,dict):
            raise ValueError("资料缺口需逐项登记。")
        _text(gap,"target","failure","attempt","impact","next_step")
        notes.extend(next_sources(answers.get("additional_data"),gap["failure"]))
        if gap.get("resolution") not in ("alternative","partial","unidentified"):
            raise ValueError("数据缺口必须记录替代路径或限定研究范围。")
        if gap["resolution"] == "alternative" and gap.get("replacement") not in checked:
            raise ValueError("替代来源须列入已核查来源。")
        if gap["resolution"]!="alternative" and doc.get("scope")=="complete":
            raise ValueError("未解决的数据缺口不能标为完全覆盖。")
    return dict(files=checked, suggestions=notes, unresolved=[g["target"] for g in gaps if g["resolution"]!="alternative"])


def parameters(ws):
    """Share the design-level provenance validator with legacy parameter inventories."""
    from . import evidence, inquiry
    path = local(ws, "PARAMETER_SOURCES.json")
    if not path.is_file():
        return
    rows = read_json(path).get("parameters")
    if not isinstance(rows, list):
        raise ValueError("PARAMETER_SOURCES.json 需要 parameters 数组。")
    items = {}
    for r in rows:
        if not isinstance(r,dict):
            raise ValueError("参数项应为对象。")
        key = r.get("id") or r.get("name") or r.get("symbol")
        if not key or key in items:
            raise ValueError("参数必须有唯一编号。")
        items[key] = r
    issues = inquiry.audit_parameters(evidence._Files(ws), items)
    if issues:
        raise ValueError(f"参数依据未核实 {issues}")


def check_design(ws, answers):
    """Enforce the same source coverage at planning and at final audit."""
    sources = audit(ws,answers)
    for q,row in read_json(local(ws,"MODEL_DESIGN.json")).items():
        if not row.get("paradigm"):
            continue
        missing = {f.replace("\\","/") for f in row.get("data",[])} - sources["files"].keys()
        if missing:
            raise ValueError(f"{q} 使用了未在 DATA_SOURCES.json 核实的输入 {sorted(missing)}。")
        if sources["unresolved"] and row.get("scope")=="population":
            raise ValueError("仍有未解决的来源缺口，先重审总体代表性及外推范围。")
    return sources
