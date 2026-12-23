"""Search privately by project. Retrieval, reading a source and verifying a claim are distinct steps."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from .execution_checks import local,fingerprint,read_json
from .local_lock import acquire,atomic_write,append_line
from . import scholarship

PROVIDERS=("crossref","openalex","semantic_scholar","dblp","arxiv","aminer")
AXES={"equation":"控制方程、目标函数、约束或识别假设",
      "parameters":"参数范围、单位和工况",
      "benchmark":"评估方法、基准和信息时点"}
FIELDS=("original","condition","failure","change","prediction")
CHANNELS=("structure","domain")
LOG="_tmp/refs_raw.jsonl"
MATRIX=scholarship.PRIOR
TTL=7*86400


def instructions(answers):
    return {"channels":dict(structure="数学结构、边界与可求解形式",domain="实际现象、领域机理或可用观测"),
            "mode":answers.get("literature_mode","offline_provided"),
            "action":"search_literature(mode='scout', workspace=..., query=结构词, domain_query=机理词, question='q1')",
            "matrix":{"target":MATRIX,"action":"manage_evidence prior","dimensions":AXES,"fields":list(FIELDS)},
            "boundary":"检索词只含公开概念。先看原文再填差异和验证预期。断网或无先例时记录空缺并继续，不能据此宣称首创。"}

def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()


def _query(value):
    if (not isinstance(value,str) or not 2<=len(value.strip())<=180
            or re.search(r"(?i)[:][/\\]|[\\@]|[\x00-\x1f]|(?:api.?key|password|access.?token|robot.?id)\s*[:=]",value)):
        raise ValueError("只提供简洁的公开研究词，不得包含路径、登录信息、链接或题面材料。")
    return " ".join(value.split())


def _source(ws,name,term,limit):
    from . import runtime,paths
    try:
        p=runtime.run_python_script(paths.VENDOR_TOOLS_DIR/"scholar_fetch.py",
            ["scout-source",name,"--term="+term,"--max",str(limit)],cwd=ws,capture=True,timeout=19)
        if p.returncode:
            return {"items":[],"status":"unavailable"}
        row=json.loads(p.stdout)
        if not (isinstance(row,dict) and isinstance(row.get("items"),list) and isinstance(row.get("status"),str)):
            raise ValueError("invalid catalogue result")
        return row
    except subprocess.TimeoutExpired:
        return {"items":[],"status":"timeout"}
    except (OSError,ValueError,TypeError,RuntimeError):
        return {"items":[],"status":"unavailable"}


def _one(ws,name,term,limit,online,refresh):
    cache_key=_digest([name,term,limit])
    cache=local(ws,".mh/scholar/"+cache_key+".json",internal=True)
    old=None
    corrupt=False
    if cache.is_file():
        try:
            row=read_json(cache)
            check=row.pop("digest")
            if (check!=_digest(row) or not row["items"] or row["lookup"]!=cache_key or
                    datetime.fromisoformat(row["fetched"]).timestamp()>time.time()+1):
                raise ValueError
            old=row
        except (ValueError,TypeError,KeyError,OSError,OverflowError):
            corrupt=True
    age=time.time()-datetime.fromisoformat(old["fetched"]).timestamp() if old else None
    current=old and 0<=age<TTL
    cause="offline"
    if current and not refresh:
        cause="cache_hit"
    elif online:
        response=_source(ws,name,term,limit)
        cause=response["status"]
        if response["items"] and cause=="ok":
            row={"lookup":cache_key,"items":response["items"][:limit],"fetched":_now()}
            with acquire(local(ws,".mh/refs.lock",internal=True)):
                cache.parent.mkdir(exist_ok=True)
                atomic_write(cache,json.dumps(dict(row,digest=_digest(row)),ensure_ascii=False))
            return dict(row,database=name,status="live",attempt=cause)
    return dict(old or {"items":[],"fetched":None},database=name,status=(
        "cached" if current else "stale_cache" if old else "unresolved"),attempt=cause,cache_invalid=corrupt)


def _pair(ws,provider,queries,limit,online,refresh,reverse):
    # Serialize a single provider, stagger the two channels across independent providers.
    out={}
    names=list(CHANNELS)
    if reverse:
        names.reverse()
    previous=None
    for key in names:
        allowed=online and previous not in ("http_429","http_401","http_403","timeout","unconfigured","unavailable")
        if allowed and previous=="ok":
            time.sleep(3.1 if provider=="arxiv" else .5)
        row=_one(ws,provider,queries[key],limit,allowed,refresh)
        if online and not allowed and row["attempt"]=="offline":
            row["attempt"]="deferred_after_"+previous
        previous=row["attempt"]
        out[key]=row
    return out


def _select(rows,limit):
    # Round-robin the catalogues; no ranking by citation count or submission date.
    seen=set()
    results=[]
    for i in range(limit):
        for row in rows:
            if i>=len(row["items"]):
                continue
            item=row["items"][i]
            if not isinstance(item,dict) or not isinstance(item.get("title"),str) or not item["title"].strip():
                continue
            tag=str(item.get("doi") or item["title"]).strip().casefold()
            if tag in seen:
                continue
            seen.add(tag)
            results.append(dict(item,database=row["database"],retrieved=row["fetched"],availability=row["status"]))
            if len(results)==limit:
                return results
    return results


def scout(workspace,p):
    ws=Path(workspace).resolve(strict=True)
    spec=read_json(local(ws,".mh/writing_spec.json",internal=True))
    a=spec["intake"]
    if a.get("confirmed") is not True:
        raise ValueError("请先确认文献来源。")
    if set(p)-{"query","domain_query","max_results","providers","question","refresh"}:
        raise ValueError("请核对结构词、领域词、题号和来源。")
    term={"structure":_query(p.get("query")),"domain":_query(p.get("domain_query"))}
    if term["structure"].casefold()==term["domain"].casefold():
        raise ValueError("请从数学结构和领域过程分别提炼检索词。")
    q=p.get("question","q1")
    providers=p.get("providers",["openalex","crossref"])
    limit=p.get("max_results",5)
    refresh=p.get("refresh",False)
    if (not isinstance(q,str) or not re.fullmatch(r"q[1-9]\d*",q)
        or type(limit)!=int or not 1<=limit<=20 or type(refresh)!=bool or not providers
        or not isinstance(providers,list) or len(providers)!=len(set(providers))
        or any(n not in PROVIDERS for n in providers)):
        raise ValueError("请核对题号、来源和每通道 1–20 的候选数。")
    if a.get("prior_strategy")=="provided_only":
        raise ValueError("本次仅依题设推导。")
    mode=a.get("literature_mode")
    if "aminer" in providers and mode!="aminer_if_configured":
        raise ValueError("当前方案未授权 AMiner。")
    online=(mode in ("free_public","aminer_if_configured")
            and os.environ.get("MATHAGENT_OFFLINE","").strip().casefold() not in ("1","yes","on","true"))
    # Resolve the shared directory once before dispatch. Its creation while resolving
    # descendants can produce a transient path-prefix mismatch on Windows.
    with acquire(local(ws,".mh/refs.lock",internal=True)):
        local(ws,".mh/scholar",internal=True).mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=min(len(providers),6)) as pool:
        jobs=[pool.submit(_pair,ws,n,term,limit,online,refresh,i%2) for i,n in enumerate(providers)]
        pairs=[j.result() for j in jobs]
    out={}
    log=[]
    with acquire(local(ws,".mh/refs.lock",internal=True)):
        folder=local(ws,"_tmp/scout")
        folder.mkdir(exist_ok=True,parents=True)
        for key in CHANNELS:
            rows=[pair[key] for pair in pairs]
            items=_select(rows,limit)
            for item in items:
                item["read_first"]=not bool(re.match(r"(?i)^\s*(?:correction|review for|figure \d|peer review|retraction|erratum)",item["title"]))
            items.sort(key=lambda r:not r["read_first"])
            status=[{k:r[k] for k in ("database","status","attempt","fetched")} for r in rows]
            entry=dict(question=q,channel=key,query=term[key],checked=_now(),sources=status,items=items)
            results="_tmp/scout/"+_digest(entry)+".json"
            path=local(ws,results)
            if not path.exists():
                atomic_write(path,json.dumps(entry,ensure_ascii=False,indent=2))
            elif read_json(path)!=entry:
                raise ValueError("同名检索存档已变化。")
            info=dict(results=results,sha256=fingerprint(path),**entry)
            log.append(json.dumps(dict(info,raw=rows),ensure_ascii=False,allow_nan=False))
            out[key]=info
        for line in log:
            append_line(local(ws,LOG),line)
    missing=[key for key,row in out.items() if not row["items"]]
    partial=any(s["attempt"] not in ("ok","cache_hit") for row in out.values() for s in row["sources"])
    return dict(ok=True,question=q,online_permitted=online,channels=out,log=LOG,incomplete=bool(missing or partial),
                missing=missing,verified=False,
                next=("检索不全。可补充人工导出、DOI 和原文，先继续建模并注明范围。" if missing or partial else
                      "核读来源与正文页，先比较结构和适用条件。候选题录尚不能充当引文依据。"),
                matrix=instructions(a)["matrix"])


def _explain(s):
    return (isinstance(s,str) and len(s.strip())>=4
            and not re.fullmatch(r"(?i)(?:同上|未知|无|待定|暂无|n/?a|tbd|todo|待补充|待确认|缺失|未检查|占位符|[.?\s…-])+",s.strip()))


def check_matrix(neighbor):
    matrix=neighbor.get("matrix")
    if not isinstance(matrix,dict) or set(matrix)!=set(AXES):
        raise ValueError("先例改造矩阵须覆盖控制关系、参数和评估基准。")
    for k,dim in matrix.items():
        if not isinstance(dim,dict):
            raise ValueError("先例改造维度需要结构化内容。")
        if set(dim)=={"not_applicable"} and k=="parameters" and _explain(dim["not_applicable"]):
            continue
        if (set(dim)!=set(FIELDS) or not all(_explain(dim[f]) for f in FIELDS)
                or len({dim[f].strip() for f in FIELDS})!=len(FIELDS)):
            raise ValueError(f"{AXES[k]} 请独立说明原做法、本题差异、失效条件、改造和可验证预期。")
    if matrix["equation"]==matrix["benchmark"]:
        raise ValueError("模型机制与检验设计不可重复。")
    return matrix


def _validate(ws,rows):
    if not isinstance(rows,list) or not rows:
        raise ValueError("需要检索记录数组。")
    found=set()
    for row in rows:
        q=row["question"]
        channel=row["channel"]
        if (not re.fullmatch(r"q[1-9]\d*",q) or channel not in (*CHANNELS,"manual") or
                not isinstance(row["closest"],list) or not row["closest"]):
            raise ValueError("逐问绑定渠道和最近先例。")
        path=row["results"]
        if not path.startswith(("_tmp/scout/","data/","user_data/","paper/sources/")) or not path.endswith(".json"):
            raise ValueError("须绑定工作区内独立的 JSON 题录。")
        f=local(ws,path)
        if fingerprint(f)!=row["sha256"]:
            raise ValueError("检索结果已变化。")
        exported=json.loads(f.read_text(encoding="utf-8-sig"))
        when=date.fromisoformat(row["search_date"])
        if when>datetime.now(timezone.utc).date() or not row["query"].strip() or not row["database"].strip():
            raise ValueError("请核对检索日期、数据库与检索式。")
        if channel!="manual" and (not isinstance(exported,dict) or
                any(exported.get(k)!=row[k] for k in ("question","channel","query")) or
                path!=f"_tmp/scout/{_digest(exported)}.json" or exported["checked"][:10]!=row["search_date"]):
            raise ValueError("先例与检索渠道不符。")
        for ref in row["closest"]:
            check_matrix(ref)
            key=ref["key"]
            if not isinstance(key,str) or not key.strip() or (q,key) in found:
                raise ValueError("先例键应逐问唯一。")
            found.add((q,key))
            parts=[ref[s] for s in ("shared","difference","test")]
            if not all(_explain(s) for s in parts) or len(set(parts))!=3:
                raise ValueError("请明确相同、不同和区分两者的实验。")
            target=ref["metadata"]
            meta=scholarship._metadata(exported,target)
            if (not meta or not meta.get("title") or not scholarship.compare_fields(key,meta,target,[],[]) or
                    (channel!="manual" and not any(r["database"]==row["database"] and
                      scholarship._norm(r["title"])==scholarship._norm(target["title"]) for r in exported["items"]))):
                raise ValueError("请先核对最接近先例的标题、作者、年份和 DOI。")
    return sorted(set(q for q,k in found))


def status(ws,answers):
    path=local(ws,MATRIX)
    guide=instructions(answers)
    if not path.is_file():
        return {"state":"no_matrix","claim_limit":"只能说明已实现的改动，未核对先例。","guide":guide}
    try:
        rows=json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(rows,list) and rows and all(isinstance(r,dict) and "channel" not in r for r in rows):
            return {"state":"legacy","guide":guide}
        return {"state":"pending_reading","questions":_validate(ws,rows),"sha256":fingerprint(path),
                "claim_limit":"仅确认题录与改造记录，仍须逐页核对原文和论文引用。"}
    except (ValueError,OSError,KeyError,AttributeError,TypeError,IndexError) as exc:
        return {"state":"invalid","reason":str(exc),"guide":guide}


def manage(ws,answers,p):
    if not p:
        return {"ok":True,**status(ws,answers)}
    if set(p)-{"records","previous_sha256"}:
        raise ValueError("使用 records 提交完整的先例改造记录。")
    path=local(ws,MATRIX)
    with acquire(local(ws,".mh/refs.lock",internal=True)):
        if (fingerprint(path) if path.exists() else None)!=p.get("previous_sha256"):
            raise ValueError("替换已有矩阵需先核对 previous_sha256。")
        _validate(ws,p["records"])
        path.parent.mkdir(exist_ok=True)
        atomic_write(path,json.dumps(p["records"],ensure_ascii=False,allow_nan=False,indent=2),durable=True)
    return {"ok":True,**status(ws,answers)}


GAPS="paper/prior_limits.json"


def signatures(ws,sub):
    path=local(ws,MATRIX)
    sources=[]
    if path.is_file():
        for row in json.loads(path.read_text(encoding="utf-8-sig")):
            if row.get("question")==sub and "channel" in row:
                sources.append(dict(entry=row,result=fingerprint(local(ws,row["results"]))))
    miss=local(ws,GAPS)
    if miss.is_file() and (gap:=read_json(miss).get(sub)):
        sources.append({"limitation":gap})
    return sources


def dependencies(ws):
    found=[]
    if local(ws,GAPS).is_file():
        found.append(GAPS)
    path=local(ws,MATRIX)
    if path.is_file():
        rows=json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(rows,list) or not all(isinstance(r,dict) for r in rows):
            raise ValueError("先例矩阵应为检索记录数组。")
        if any("channel" in r for r in rows):
            found.append(MATRIX)
            found.extend(r["results"] for r in rows if r["results"].startswith("_tmp/scout/"))
    return found


def check(ws,answers):
    summary=status(ws,answers)
    if summary["state"]=="invalid":
        raise ValueError("先例矩阵不可用。"+summary["reason"])
    gap=local(ws,GAPS)
    gaps=read_json(gap) if gap.is_file() else {}
    covered=set(summary.get("questions",[]))
    for sub,row in gaps.items():
        if (not re.fullmatch(r"q[1-9]\d*",sub) or not isinstance(row,dict)
            or not all(_explain(row.get(key)) for key in ("looked_at","unavailable","claim_limit"))
            or len(set(row[k] for k in ("looked_at","unavailable","claim_limit")))!=3):
            raise ValueError("逐问说明检索范围、缺失的依据和结论限制，不能填空值。")
    if covered.intersection(gaps):
        raise ValueError("已有最近先例，请更新过期的空缺说明。")
    if answers.get("prior_strategy")=="matrix":
        from .execution_policy import subproblems
        scope=answers.get("problem_scope","all")
        dag=local(ws,"SUBPROBLEM_DAG.json")
        subjects=set(subproblems(read_json(dag),scope) if dag.is_file() else
                     [f"q{n}" for n in scope.split(",")] if scope!="all" else answers.get("subproblem_plans",{}))
        plan=local(ws,"MODEL_DESIGN.json")
        if plan.is_file():
            subjects.update(read_json(plan))
        missing={"q"+str(i).removeprefix("q") for i in subjects}-covered-set(gaps)
        if missing or not (covered or gaps):
            raise ValueError("需逐问填写先例改造矩阵或在 paper/prior_limits.json 中说明 looked_at、unavailable、claim_limit。缺少 "+str(sorted(missing)))
    return dict(summary,limited=sorted(gaps))
