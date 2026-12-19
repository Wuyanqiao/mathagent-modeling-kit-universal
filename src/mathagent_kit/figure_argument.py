"""Prepare a falsifiable question before deciding how to display evidence."""
from __future__ import annotations

import hashlib
import re


ROLES = {
    "framework": "各问的输入和结论怎样衔接",
    "mechanism": "哪种耦合能解释观测",
    "observations": "原始观测在哪里偏离常态",
    "structure": "哪些假设把输入变成预测",
    "result": "相对于参照，量值改变多少",
    "validation": "样本外误差是否支持判断",
    "sensitivity": "改变哪个条件会动摇结论",
    "decision": "最优选择何时切换",
    "counterexample": "结论在哪种边界下不成立",
}

TEXT = ("comparison", "baseline", "unit", "denominator", "applies", "falsifier", "change")
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "role": {"enum": list(ROLES)},
        "keys": {"type": "array", "items": {"type": "string", "minLength": 1},
                 "uniqueItems": True, "minItems": 1},
        **{k: {"type":"string", "minLength":1} for k in TEXT},
    },
}


def validate(entry):
    if not isinstance(entry, dict) or entry.keys() - SCHEMA["properties"].keys():
        raise ValueError("brief.evidence 仅接受 role、keys 与 " + "、".join(TEXT))
    if "role" in entry and (not isinstance(entry["role"], str) or entry["role"] not in ROLES):
        raise ValueError("请按一个读者问题选择职责 " + "、".join(ROLES))
    if "keys" in entry:
        keys = entry["keys"]
        if (not isinstance(keys, list) or not keys or not all(isinstance(k,str) and k.strip() for k in keys)
                or len(set(keys)) != len(keys)):
            raise ValueError("evidence.keys 请列出合起来能唯一标识原记录的不同列名。")
    for k in TEXT:
        if k in entry and (not isinstance(entry[k], str) or not entry[k].strip() or
                entry[k].strip().casefold() in {"todo","ok","tbd","通过","待定","不适用","n/a","none","无"}):
            raise ValueError(f"evidence.{k} 缺少实质条件。没有分母时请说明按何种原始量比较。")
    values = [entry[k].strip().casefold() for k in TEXT if k in entry]
    if len(set(values)) != len(values):
        raise ValueError("证据各项不能重复填充同一段话。")


def _contrast(b):
    if b.get("predicted") and b.get("actual"):
        return "validation", f"{b['predicted']} 对照 {b['actual']}", "误差为零的参照线", "按条件分层后残差偏向一侧"
    if b.get("denominator") and b.get("y"):
        return "sensitivity", f"{b['y']} 与原始计数", "分母相近的记录", "按分母匹配后方向改变"
    if b.get("threshold") is not None:
        return "decision", str(b.get("response") or b.get("y")), str(b["threshold"]), "改变判定边界后行动发生切换"
    if b.get("time") and b.get("y"):
        return "observations", f"{b['y']} 在不同观测时间的对照", "上一有效观测，注明时间间隔", "只在跨越缺口时出现变化"
    if b.get("group") and b.get("y"):
        return "observations", f"{b['y']} 按 {b['group']} 分层", "合并样本的描述", "合并结果与组内结果方向相反"
    if b.get("x") and b.get("y"):
        return "result", f"{b['x']} 与 {b['y']}", "全部有效配对的描述", "删除极端配对后判断反转"
    return "observations", None, None, None


def prepare(frame, b, proposal, digest, *, strict=False):
    """Do not invent units, sampling assumptions, identities or statistical claims."""
    entry = b.get("evidence", {})
    validate(entry)
    role, comparison, baseline, counter = _contrast(b)
    keys = entry.get("keys", [])
    if keys:
        if any(c not in frame for c in keys):
            raise ValueError("evidence.keys 指向不存在的列。")
        if (frame[keys].isna().any().any() or frame.duplicated(keys).any() or
                any(frame[k].astype(str).str.strip().eq("").any() for k in keys)):
            raise ValueError("合并记录键重复或缺失，先核实配对与分层。")
    suggestions = dict(role=role, comparison=comparison, baseline=baseline, falsifier=counter)
    if proposal.get("inventions"):
        idea = proposal["inventions"][0]
        suggestions.update(falsifier=idea["falsifier"], change=idea["question"])
    if b.get("units"):
        suggestions["unit"] = b["units"]
    if b.get("denominator"):
        suggestions["denominator"] = b["denominator"]
    if entry.get("role") not in (role, None):
        # Changing the analytical question invalidates role-specific suggestions.
        for k in ("baseline","comparison","falsifier","change"):
            suggestions.pop(k, None)
    question = b.get("goal", "").strip()
    if entry and len(re.findall("[?？]", question)) > 1:
        raise ValueError("一幅核心图只锁定一个读者问题，拆分或删去不改变判断的面板。")
    missing = [k for k in ("role", *TEXT) if k not in entry]
    if not question:
        missing.append("goal")
    if strict and not keys:
        missing.append("keys")
    ids = frame.attrs.get("source_positions", range(len(frame)))
    h = hashlib.sha256()
    for i in ids:
        h.update((str(int(i))+"\n").encode("ascii"))
    return dict(
        question=question, status="draft" if missing else "declared", strict=strict,
        declared=entry, missing=missing, suggestions={k:v for k,v in suggestions.items() if k not in entry and v},
        record_lookup=dict(source_sha256=digest, keys=keys,
                           locator="keys" if keys else "zero_based_table_position_after_parsing",
                           selection_sha256=h.hexdigest(), rows=len(frame),
                           first=int(ids[0]) if len(frame) else None, last=int(ids[-1]) if len(frame) else None),
        sequence=["原始支持和缺口", "最简单的参照", "最直接的反例", "只改变一个条件，重读差异"],
        design="同一量跨情景对照共享标尺，位置、线型或形状冗余编码。删去对判断没有增量的面板。"
    )


def require(check):
    if check["missing"] and check["strict"]:
        raise ValueError("绘图前请完成 brief.evidence 与研究问题 " + "、".join(check["missing"]))
