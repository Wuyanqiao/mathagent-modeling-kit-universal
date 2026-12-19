"""Private three-stage source extraction. Never load executable material from a source.

Only identifiers, page coordinates, fingerprints and controlled verdicts are
persisted. To advance a record the analyst resubmits the same local evidence.
The index is a review aid, not a distribution channel or a source of constants.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from fractions import Fraction
from pathlib import Path

from . import laboratory, proofs

from .material_validators import VALIDATORS

TYPES = ("identity","vector_closeness","secant_support",*VALIDATORS)
ISSUES = ("ocr","overlap","index_conflict","unit_conflict","numeric_conflict","missing_answer",
          "missing_formula","ambiguous_domain","not_reviewed","unverified_import")
ACTIONS = ("draft","verify","publish","withdraw","link")


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,
                                     allow_nan=False,separators=(",",":")).encode()).hexdigest()


def _number(x):
    if isinstance(x, bool) or not re.fullmatch(r"-?\d{1,32}(?:\.\d{1,32}|/[1-9]\d{0,31})?",str(x)):
        raise ValueError("Use bounded integers, decimal literals or exact fractions")
    return Fraction(str(x))


def _identity(data):
    import sympy as sp
    if set(data)!={"variables","lhs","rhs","probes"}:
        raise ValueError("An identity needs variables, lhs, rhs, probes")
    ring = proofs._Ring(data["variables"])
    lhs, rhs = data["lhs"],data["rhs"]
    if not all(isinstance(x,str) and len(x)<=500 for x in (lhs,rhs)) or lhs.strip()==rhs.strip():
        raise ValueError("Supply distinct forms for independent verification")
    left, right = ring.parse(lhs),ring.parse(rhs)
    symbols = {k:sp.Symbol(k) for k in ring.names}
    dims = {k:{} for k in ring.names}
    parse = laboratory._load("identifiability")._polynomial
    x,y = [parse(v,symbols,dims,{}) for v in (lhs,rhs)]
    exact = bool(sp.Poly(x-y,*symbols.values()).is_zero)
    if not 2<=len(data["probes"])<=25 or not (x.free_symbols or y.free_symbols):
        raise ValueError("Require a nonconstant identity and two independent check points")
    points=set()
    matches=0
    for row in data["probes"]:
        if set(row)!={"values","expected"} or set(row["values"])!=set(symbols):
            raise ValueError("Each probe needs its complete values and answer")
        nums=tuple(_number(row["values"][k]) for k in ring.names)
        points.add(nums)
        def value(poly):
            return sum(c*math.prod(a**b for a,b in zip(nums,term)) for term,c in poly.items())
        matches+=int(value(left)==_number(row["expected"])==value(right))
    return exact, (left==right and len(points)==matches==len(data["probes"])),len(points)


def _vector(data):
    """Independent formula using raw squared differences / sum of raw squares."""
    import sympy as sp
    raw,reported,places=data["matrix"],data["reported"],data["digits"]
    normalization=data.get("normalization","vector")
    if (set(data)-{"normalization"}!={"matrix","reported","digits","directions"} or not 2<=len(raw)<=50
            or normalization not in ("range","vector")):
        raise ValueError("Specify the raw matrix, directions, printed scores and precision")
    d=data["directions"]
    if (not 1<=len(d)<=12 or type(places) is not int or not 2<=places<=12 or
        len(reported)!=len(raw) or any(len(r)!=len(d) for r in raw)
        or not all(s in ("benefit","cost","reciprocal") for s in d)):
        raise ValueError("Unsupported columns, direction or reporting precision")
    matrix=[[_number(x) for x in row] for row in raw]
    def transform(x,s):
        if s=="reciprocal" and x<=0:
            raise ValueError("Reciprocal observations must be positive")
        return sp.Rational(-x if s=="cost" else 1/x if s=="reciprocal" else x)
    cols=[[transform(x,s) for x in col] for col,s in zip(zip(*matrix),d)]
    if all(max(c)==min(c) for c in cols):
        raise ValueError("Constant alternatives do not define a closeness ratio")
    if normalization=="vector" and any(not sum(v*v for v in c) for c in cols):
        raise ValueError("Zero norm")
    criteria=[dict(name=f"f{j}",unit="1",direction=s,source="declared",
                   rationale="as stated") for j,s in enumerate(d)]
    result=laboratory.function("decision_analysis.evaluate")(
        matrix,criteria,[1]*len(d),weight_basis="equal",display_places=places,normalization=normalization,
        manuscript={str(i+1):v for i,v in enumerate(reported)})
    exact=True
    for row in result["scores"]:
        i=int(row["label"])-1
        def distance(ref):
            def scale(c):
                return sum(v*v for v in c) if normalization=="vector" else (max(c)-min(c))**2
            return sum((c[i]-ref(c))**2/scale(c) for c in cols if min(c)<max(c))
        a,b=distance(min),distance(max)
        s=sp.sqrt(a)/(sp.sqrt(a)+sp.sqrt(b))
        # Numeric agreement alone cannot pass: clear the radicals in the
        # defining ratio and verify the correct nonnegative branch.
        exact &= bool(sp.simplify((1-s)**2*a-s**2*b)==0 and 0<=s<=1 and
                      abs(s.evalf(60)-sp.Rational(row["score"]))<sp.Rational(1,10**36))
    return exact,all(x["matches"] for x in result["scores"]),len(raw)


def _secant(data):
    import sympy as sp
    if set(data)!={"time","values","reported_count","valid_indices"}:
        raise ValueError("Supply time, values, valid_indices and reported_count")
    time,values=data["time"],data["values"]
    if not 3<=len(time)<=1000 or len(values)!=len(time) or type(data["reported_count"]) is not int:
        raise ValueError("Provide a finite uneven grid and a reported integer count")
    report=laboratory.function("observation_graph.difference")(
        time,values,method="secant",unit="level",time_unit="time")
    symbolic=True
    times=list(map(_number,time))
    indices=[]
    for i,row in enumerate(report["rates"]):
        a,b=max(0,i-1),min(len(time)-1,i+1)
        if any(v is None for v in values[a:b+1]):
            symbolic &= row["value"] is None
            continue
        indices.append(i)
        v,w=map(lambda x:sp.Rational(_number(x)),[values[a],values[b]])
        t,u=sp.Rational(times[a]),sp.Rational(times[b])
        x=sp.Symbol("x")
        val=sp.diff(sp.interpolate([(t,v),(u,w)],x),x)
        symbolic &= bool((u-t)*val==w-v and math.isclose(float(val),row["value"],rel_tol=1e-10,abs_tol=1e-10))
    return symbolic and bool(indices), (
        len(indices)==report["rate_counts"]["computable"]==data["reported_count"]
        and data["valid_indices"]==indices),len(indices)


def _anchor(doc, row):
    """Bind the page to its actual local rendering; blank scanned text is allowed."""
    sid,page=row["source"],row["page"]
    if set(row)-{"source","page","role","clip","inspected"} or sid not in doc["sources"]:
        raise ValueError("An anchor must refer to a mounted source")
    src=doc["sources"][sid]
    if type(page) is not int or str(page) not in src["pages"] or row["role"] not in ("law","answer","conflict"):
        raise ValueError("Invalid page or role")
    view=row.get("clip",[0,0,1,1])
    if (len(view)!=4 or any(type(x) not in (float,int) for x in view)
        or not (0<=view[0]<view[2]<=1 and 0<=view[1]<view[3]<=1)):
        raise ValueError("Use relative positive-area page coordinates")
    result=dict(source=sid,page=page,role=row["role"],inspected=row.get("inspected") is True,
                clip=view,sha256=src["sha256"])
    if src["format"] in (".pdf",".ppt"):
        import pymupdf as fitz
        with fitz.open(src.get("rendered",src["path"])) as pdf:
            p=pdf[page-1]
            w,h=p.rect.width,p.rect.height
            rect=fitz.Rect(view[0]*w,view[1]*h,view[2]*w,view[3]*h)
            if max(w,h)>4000:
                raise ValueError("Page dimensions exceed the local review limit")
            pixels=p.get_pixmap(matrix=fitz.Matrix(1.5,1.5),clip=rect,
                                colorspace=fitz.csGRAY,alpha=False).samples
            if not pixels or min(pixels)>244:
                raise ValueError("Empty region, recheck the original page")
            result["visual_sha256"]=hashlib.sha256(pixels).hexdigest()
    else:
        if page in src["blank"] or "clip" in row:
            raise ValueError("Specify a nonempty text position, without image coordinates")
    return result


def _live(doc, row, stale):
    """A page pointer must refer to the same reviewed source and both checks."""
    return (row.get("state") == "project_indexed" and row.get("applicability") != "inapplicable"
            and all(row.get(k) is True for k in ("verified", "symbolic", "independent"))
            and not row.get("issues") and row.get("cases",0) > 0 and bool(row.get("anchors"))
            and {a["source"] for a in row["anchors"]} == set(row["depends_on"])
            and not stale.intersection(row["depends_on"])
            and all(a.get("inspected") is True and a["source"] in doc["sources"]
                    and doc["sources"][a["source"]]["sha256"] == a["sha256"]
                    and str(a["page"]) in doc["sources"][a["source"]]["pages"]
                    for a in row["anchors"]))


def _note_digest(card):
    return digest({k:card[k] for k in ("id","knowledge","solver_tier")})


def _attach(doc, entry, prior, payload, stale):
    from . import modeling_kb
    if not prior or not _live(doc, prior, stale):
        raise ValueError("只能把当前项目已双重验算且来源有效的命题连到方法卡。")
    if not isinstance(payload,dict) or set(payload)!={"method_ids"}:
        raise ValueError("请提供 method_ids 清单，用空清单撤销全部关联。")
    ids = payload["method_ids"]
    by_id = {m["id"]:m for m in modeling_kb._load_index()["methods"]}
    if (not isinstance(ids,list) or len(ids)>8 or not all(isinstance(k,str) and k in by_id for k in ids)
            or len(ids)!=len(set(ids))):
        raise ValueError("一次提交至多 8 个无重复的现有方法标识。")
    prior["links"] = {k:_note_digest(by_id[k]) for k in ids}
    return {"entry":entry,"method_ids":ids,"relation":"related_check_only"}


def process(doc,action,entry,payload,topics,stale):
    """Promote only a fully replayable proposition, locally. No automatic task approval."""
    if not isinstance(entry,str) or not re.fullmatch(r"k_[a-z][a-z_0-9]{1,46}",entry):
        raise ValueError("Use an opaque local ID starting with k_")
    records=doc["derived"]
    prior=records.get(entry)
    if action=="link":
        return _attach(doc,entry,prior,payload,stale)
    if action=="withdraw":
        if not prior:
            raise ValueError("Unknown knowledge record")
        del records[entry]
        return {"withdrawn":entry}
    if (not isinstance(payload,dict) or len(json.dumps(payload,allow_nan=False))>150000 or
            set(payload)-{"anchors","intent","family","type","spec","issues","alternatives","applicability"}):
        raise ValueError("Use anchors, intent, family, type, spec and optional issues, alternatives or applicability")
    if payload.get("type") not in TYPES or payload.get("intent") not in topics:
        raise ValueError("Use an approved topic and verification method")
    if not isinstance(payload.get("family"),str) or not re.fullmatch("[a-z][a-z_0-9]{1,40}",payload["family"]):
        raise ValueError("Use one opaque family ID for an exercise and its variants")
    anchors=payload.get("anchors",[])
    if not 1<=len(anchors)<=12 or any(a.get("source") in stale for a in anchors):
        raise ValueError("Refresh or remove changed sources before verification")
    bound=[_anchor(doc,r) for r in anchors]
    issues=set(payload.get("issues",[]))
    if issues-set(ISSUES):
        raise ValueError("Unknown review finding")
    if any(not r["inspected"] for r in bound):
        issues.add("not_reviewed")
    for role,code in (("law","missing_formula"),("answer","missing_answer")):
        if not any(x["role"]==role for x in bound):
            issues.add(code)
    if any(x["role"]=="conflict" for x in bound):
        issues.add("numeric_conflict")
    alts=payload.get("alternatives",[])
    if not isinstance(alts,list) or len(alts)>12:
        raise ValueError("Keep up to twelve local alternative readings")
    if alts and not issues:
        issues.add("ocr")
    application=payload.get("applicability","unassessed")
    if application not in ("unassessed","candidate","inapplicable"):
        raise ValueError("Applicability remains separate; no automatic approval")
    row={"state":"draft_unverified","verified":False,"anchors":bound,
         "depends_on":sorted({a["source"] for a in bound}),
         "family":payload["family"],"intent":payload["intent"],"type":payload["type"],
         "applicability":application,"issues":sorted(issues),"payload_digest":digest(payload),
         "alternative_digests":[digest(v) for v in alts]}
    if action=="draft":
        if prior:
            raise ValueError("Withdraw or version the previous draft; never overwrite its interpretation")
    else:
        if (not prior or prior.get("payload_digest")!=row["payload_digest"] or prior["anchors"]!=bound):
            raise ValueError("Draft the exact same source fingerprint, page interpretation and calculation first")
        if action=="publish" and prior["state"]!="checked":
            raise ValueError("Project-local activation requires an independent verification first")
        if not issues:
            try:
                exact,numeric,count={"identity":_identity,"vector_closeness":_vector,
                                     "secant_support":_secant,**VALIDATORS}[payload["type"]](payload["spec"])
                row.update(symbolic=bool(exact),independent=bool(numeric),cases=int(count))
                if exact and numeric and count:
                    row.update(verified=True,state="project_indexed" if action=="publish" else "checked")
                else:
                    row["issues"].append("numeric_conflict")
            except (KeyError,ValueError,IndexError,ImportError,AttributeError,TypeError,ArithmeticError,RuntimeError):
                row["issues"].append("unverified_import")
    records[entry]=row
    return {"entry":entry,**{k:row[k] for k in ("state","verified","applicability","issues","symbolic",
                                                "independent","cases") if k in row},
            "scope":"仅限本项目给出的读法、数值与原页位置。适用条件和题族隔离需另行判断。"}
