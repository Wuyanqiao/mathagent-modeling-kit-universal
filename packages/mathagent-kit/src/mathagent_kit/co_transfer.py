"""Prepare a checked per-question handoff from the files named in a live lease."""
from __future__ import annotations

import hashlib
import json
from pathlib import PurePosixPath
import re

from . import execution_checks as ck
from .local_lock import atomic_write


def protocol():
    return dict(action="transfer",payload=dict(files="list[results/… or tables/…]",
        scripts="list[code/…]",figures="list[figures/…]",parameters={"name":{"field":"key","unit":"unit"}},
        domain="what the observations cover",limits="where the estimate fails"),
        submit="用本次 task, owner, lease 和以上字段登记本问交接。提供已预留的文件路径。"
               "程序从结果提取参数，核对单位，写入内容摘要。已有文件仅在提交相同 previous_sha256 时更新。委派任务另附 packet_sha256。"
               "回交 complete 时另传 summary，委派任务加 packet_sha256。")


def work_protocol():
    return {
        "conditions":{"information":"同一可用信息","constraints":"同一限制","precision":"同一精度","budget":"同一预算说明"},
        "run_id":"levels 或 receipts 中的运行编号","test_ids":"manifest.test_ids","outputs":"同序预测数值数组",
        "config":"本次入选的配置对象",
        "work":{"train_ids":"manifest.train_ids","available":"available_at 全部列名列表","used":"用到的子集",
                "parameters":"估计参数个数","attempts":[{"config":"本次配置对象","status":"ok | failed | skipped",
                    "seconds":"实测时长，未运行填 0","workers":"使用并行数","exit":"实际退出原因"}],
                "selected":"成功尝试的下标，从 0 开始"},
        "check":"每次都记，统一 seed。台账 runtime_sec 填尝试的累计秒数，artifacts 指向本次实际回执。"
    }


def requirements(ws, rule, subject):
    """Output names only. Do not forward raw manifests, development data or other questions."""
    from .coordination import _clean, _references
    if not subject or rule["role"]!="solver":
        return {}
    wanted={}
    if rule["id"].startswith("solve_and_plot."):
        wanted["handoff"]=protocol()
    path=ck.local(ws,"MODEL_DESIGN.json")
    if path.is_file() and path.stat().st_size<=2*1024**2:
        model=ck.read_json(path)
        row=model.get(subject,model.get(subject[1:],{})) if isinstance(model,dict) else {}
        arena=row.get("arena") if isinstance(row,dict) else None
        if isinstance(arena,dict):
            wanted["trial_receipt"]=work_protocol()
            rec=arena.get("receipts")
            if row.get("protocol"):
                ref=ck.local(ws,row["protocol"])
                if ref.is_file() and ref.stat().st_size<=2*1024**2:
                    policy=ck.read_json(ref)
                    rec=policy.get("receipts") if isinstance(policy,dict) else None
            if isinstance(rec,dict) and _clean(rec) and _references(rec)<={subject} and len(json.dumps(rec,ensure_ascii=False))<=1300:
                wanted["required_receipts"]=rec
    return wanted


def assigned(task,rule):
    return set(rule["outputs"])|set(task.get("extra",[]))


def owns(task,rule,path):
    return path in assigned(task,rule) or any(path.startswith(root+"/") for root in task.get("output_dirs",[]))


def _bundle(ws,task,rule,paths,dirs):
    if not isinstance(paths,list) or any(not isinstance(p,str) for p in paths):
        raise ValueError("交接仅接受相对路径列表。")
    result={}
    seen=set()
    for p in paths:
        if p.casefold() in seen or not p.startswith(dirs) or "\\" in p or not owns(task,rule,p):
            raise ValueError(f"未由本问预留、目录不符或重复的文件 {p}。")
        seen.add(p.casefold())
        path=ck.local(ws,p)
        if not path.is_file() or path.stat().st_size==0:
            raise ValueError(f"缺少有效产物 {p}。")
        result[p]=ck.fingerprint(path)
        if p in task.get("published",{}) and task["published"][p]!=result[p]:
            raise ValueError("产物已在暂存发布后改变。")
    return result


def assemble(ws,task,rule,p,answers):
    from . import co_research, coordination
    if set(p)-{"task","owner","lease","files","scripts","figures","parameters","domain","limits","previous_sha256","packet_sha256"}:
        raise ValueError("仅接受 transfer 指定的参数。")
    if task.get("delegated") and p.get("packet_sha256")!=task["packet_sha256"]:
        raise ValueError("请传回领取任务时的 packet_sha256。")
    sub=rule["id"].split(".")[1]
    result,out=rule["outputs"]
    dest=ck.local(ws,out)
    hand=dict(files=_bundle(ws,task,rule,p.get("files"),("results/","tables/")),
              scripts=_bundle(ws,task,rule,p.get("scripts"),"code/"),
              figures=_bundle(ws,task,rule,p.get("figures"),"figures/"),
              parameters={},domain=coordination._text(p.get("domain")),limits=coordination._text(p.get("limits")))
    co_research._text(hand,"domain")
    co_research._text(hand,"limits")
    if result not in hand["files"] or not hand["scripts"] and not rule["settings"].get("theory"):
        raise ValueError("交接须含本问结果，计算题请绑定实际脚本。")
    reserved=co_research._plans(co_research._proposal(ws,sub),answers)
    if {PurePosixPath(f).stem for f in hand["figures"]}!=reserved:
        raise ValueError("交接图名与经确认的计划不符。")
    doc=ck.read_json(ck.local(ws,result))
    if not isinstance(p.get("parameters"),dict):
        raise ValueError("parameters 应为名称到字段和单位的映射。")
    for name,request in p["parameters"].items():
        if (not isinstance(request,dict) or set(request)!={"field","unit"} or not re.fullmatch(r"[\w.-]{1,64}",name)
                or not isinstance(request["field"],str) or not coordination._clean({name:request})):
            raise ValueError("参数只需指定核对过的字段名与单位。")
        row=dict(request,value=coordination._pointer(doc,request["field"]))
        co_research._parameter(row,doc)
        hand["parameters"][name]=row
    for group in ("files","scripts","figures"):
        for path,h in hand[group].items():
            if ck.fingerprint(ck.local(ws,path))!=h:
                raise ValueError("交接期间产物有变化。")
    data=(json.dumps(hand,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode("utf8")
    sha=hashlib.sha256(data).hexdigest()
    before=ck.fingerprint(dest) if dest.is_file() else None
    if before!=sha:
        if before!=p.get("previous_sha256"):
            raise ValueError("已有交接记录，核对内容后再提供 previous_sha256。")
        atomic_write(dest,data,durable=True)
    task.setdefault("published",{})[out]=sha
    return dict(ok=True,task=rule["id"],path=out,sha256=sha,changed=before!=sha,parameters=hand["parameters"])
