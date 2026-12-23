"""Recognize unambiguous polynomial objectives without evaluating TeX.

A symbolic dimensional equation specifies what must hold. It never certifies
actual units, the domain of the variables, or equality of the implemented cost.
"""
from __future__ import annotations

import re
from collections import Counter

_SYMBOL=r"(?:[A-Za-z]|\\(?:alpha|beta|gamma|delta|epsilon|zeta|eta|theta|iota|kappa|lambda|mu|nu|xi|pi|rho|sigma|tau|phi|chi|psi|omega|Delta|Gamma|Theta|Phi|Omega))(?![a-z]{2})"
_FACTOR=re.compile(rf"(?P<s>{_SYMBOL})(?:_\{{?(?P<i>[a-zA-Z0-9]+)\}}?)?(?:\^\{{?(?P<p>[1-9])\}}?)?")
_NUMBER=re.compile(r"(?:\d+(?:\.\d+)?|\.\d+)")
_SUM=re.compile(r"\\sum_\{([a-zA-Z])=([01])\}\^(?:\{([1-9]\d*|[a-zA-Z])\}|([a-zA-Z1-9]))")
_OP=re.compile(rf"^\\(min|max)(?![A-Za-z])\s*({_SYMBOL})\s*=\s*(.+)$")


def _parse(term):
    factors=Counter()
    indices={}
    used=set()
    if m:=_SUM.match(term):
        upper=m[3] or m[4]
        if upper==m[1]:
            return
        indices[m[1]]=dict(start=int(m[2]),stop=upper)
        term=term[m.end():].strip()
    leading=_NUMBER.match(term)
    if leading:
        term=term[leading.end():].strip()
    glue=False
    while term:
        if term.startswith(("*",r"\times",r"\cdot")):
            if (not leading and not factors) or glue:
                return
            term=term[1 if term[0]=="*" else 6 if term.startswith(r"\times") else 5:].strip()
            glue=True
            continue
        f=_FACTOR.match(term)
        if not f:
            return
        ident=f["s"].lstrip("\\")
        sub=f["i"]
        if sub:
            ident+="_"+sub
            used.update(sub)
        factors[ident]+=int(f["p"] or 1)
        term=term[f.end():].strip()
        glue=False
    if glue or not factors or not set(indices)<=used:
        return
    return dict(exponents=dict(factors),indices=indices)


def infer(raw,source_hash):
    """Derive roles and homogeneous-term obligations, never the physical units."""
    text=re.sub(r"\\(?:,|;|!|quad| )"," "," ".join(raw.strip().split()))
    if len(text)>1200 or text.count("{")!=text.count("}"):
        return
    m=_OP.match(text.rstrip(",.;。"))
    if not m:
        return
    target=m[2].lstrip("\\")
    raw_terms=re.split(r"\s*[+-]\s*",m[3].lstrip("+-"))
    if len(raw_terms)>48:
        return
    symbols=set()
    counts=set()
    obligations=[]
    for raw_term in raw_terms:
        item=_parse(raw_term)
        if not item or target in item["exponents"]:
            return
        symbols.update(item["exponents"])
        counts.update(v["stop"] for v in item["indices"].values() if v["stop"].isalpha())
        obligations.append(item)
    if counts&symbols or target in counts:
        return
    inputs={s:f"[{s}]" for s in sorted(symbols)}
    inputs.update({s:"1" for s in sorted(counts)})
    return dict(sha256=source_hash,role="objective",inputs=inputs,outputs={target:f"[{target}]"},
                domain="显式有界求和的多项式目标。每个加项的量纲须与输出相同。尚待确认实际可行域、物理单位及比例尺。",
                inference=dict(direction=m[1],require_equal_to=target,terms=obligations,review="pending"))


def validate(suggestion,row,dimensions):
    from .dimensions import _product,_unit,_n,_power
    binding=suggestion["inference"]
    expected=binding["require_equal_to"]
    if (row.get("role")!="objective" or set(row["inputs"])!=set(suggestion["inputs"])
            or set(row["outputs"])!={expected}):
        raise ValueError("请按目标函数的变量、输出与实际计算作用登记。")
    if row.get("domain")==suggestion["domain"]:
        raise ValueError("请落实目标函数的实际可行域与参数范围。")
    inputs=row["inputs"]
    def dim(name):
        if name=="1" or name in dimensions or name.casefold() in {"degc","°c","摄氏度","°f","degf","华氏度"}:
            return _unit(name,dimensions)
        # An unanalyzed unit is an opaque symbol. Distinct spellings do not cancel.
        return ({"opaque:"+name:_n(1)},_n(1))
    for term in binding["terms"]:
        unit=dim("1")
        for x,power in term["exponents"].items():
            unit=_product(unit,_power(dim(inputs[x]),_n(power)),1)
        for index in term["indices"].values():
            if index["stop"] in inputs and inputs[index["stop"]]!="1":
                raise ValueError("求和上界必须是无量纲的计数。")
        if unit!=dim(row["outputs"][expected]):
            raise ValueError("加项与目标的量纲或比例尺不同，请明确单位换算。")
