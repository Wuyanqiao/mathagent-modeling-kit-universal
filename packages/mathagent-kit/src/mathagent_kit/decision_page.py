"""Evidence-backed, reviewable, one-page decision aids. No Office process or network required."""
from __future__ import annotations

import hashlib
import json
import re

from . import decision_canvas, editorial, evidence as ev
from .local_lock import acquire, atomic_write

FOLDER=".mh/decision"
ACCEPTED=FOLDER+"/accepted.json"
DEST="output/decision"
READBACK=("instruction","fallback","labels","visual_review")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _write(ws,relative,data):
    path=ev._path(ws,relative)
    path.parent.mkdir(exist_ok=True,parents=True)
    if isinstance(data,dict):
        data=json.dumps(data,ensure_ascii=False,indent=2)+"\n"
    atomic_write(ev._path(ws,relative),data)


def _verify(ws,path,digest):
    file=ev._path(ws,path)
    if not file.is_file() or _sha(file.read_bytes())!=digest:
        raise ValueError(f"{path} 已更改或缺失，不能沿用原审阅。")
    return file


def _dir(token):
    if not isinstance(token,str) or not re.fullmatch("[a-f0-9]{64}",token):
        raise ValueError("请给出完整的 proof_id。")
    return FOLDER+"/"+token


def proof(ws,spec,p):
    design=editorial.prepare(ws,spec,p)
    data=decision_canvas.render(design)
    receipt=dict(request=p,design=design,items={k:_sha(b) for k,b in data.items()})
    token=ev._digest(receipt)
    folder=_dir(token)
    paths={name:folder+"/"+name for name in data}
    # Do not overwrite working edits, even in a proof directory.
    for name,piece in data.items():
        if ev._path(ws,paths[name]).exists():
            _verify(ws,paths[name],receipt["items"][name])
        else:
            _write(ws,paths[name],piece)
    if editorial.prepare(ws,spec,p)!=design:
        raise ValueError("生成校样时计算记录或正文变化。")
    _write(ws,folder+"/proof.json",receipt)
    return dict(ok=True,accepted=False,proof_id=token,paths=paths,
                anchors=design["anchors"],scope=design["scope"],readback=READBACK,
                next="查看彩印、灰印及所选可编辑文件。按页面顺序读出各项行动与退路，用键值对填回所有显示量及单位，"
                     "记录实际版面检查。原生应用分页和人工判断无法由程序代替。")


def _read(ws,spec,token):
    folder=_dir(token)
    receipt=ev._Files(ws).json(folder+"/proof.json")
    if ev._digest(receipt)!=token:
        raise ValueError("校样记录与要求签入的版本不一致。")
    design=editorial.prepare(ws,spec,receipt["request"])
    if design!=receipt["design"]:
        raise ValueError("正文、数值或读者要求已改变。请重新出样。")
    expected={"proof.png","gray.png"}|{"decision."+e for e in design["preference"]["formats"]}
    if set(receipt["items"])!=expected:
        raise ValueError("页稿与要求的文件不符。")
    for name,digest in receipt["items"].items():
        _verify(ws,folder+"/"+name,digest)
    return receipt


def _confirm(design,readback):
    if not isinstance(readback,dict) or set(readback)!=set(READBACK):
        raise ValueError(f"需要实际审阅记录 {READBACK}。")
    for k in ("instruction","fallback"):
        if readback[k]!=[row[k] for row in design["content"]["actions"]]:
            raise ValueError(f"页面读回的 {k} 和正文不一致，请检查是否遗漏行动或例外。")
    if readback["labels"]!={key:entry["label"] for key,entry in design["facts"].items()}:
        raise ValueError("需按实际打印精度逐项读回数值和单位。")
    if len(editorial._plain(readback["visual_review"],"visual_review",700))<12:
        raise ValueError("请说明彩印和灰印下的阅读情况以及可编辑文件需复核的位置。")


def destinations(spec):
    prefs=editorial.preference(spec.get("intake",{}).get("decision_page",{}))
    return [f"{DEST}/decision.{k}" for k in prefs.get("formats",())]


def _accept(ws,spec,p):
    ev._only(p,{"proof_id","readback","previous_id"})
    token=p["proof_id"]
    receipt=_read(ws,spec,token)
    _confirm(receipt["design"],p["readback"])
    folder=_dir(token)
    old={}
    if ev._path(ws,ACCEPTED).is_file():
        old=ev._Files(ws).json(ACCEPTED)
    if old.get("proof_id")!=p.get("previous_id") and old.get("proof_id")!=token:
        raise ValueError("已有正式页。请核对现稿并指定 previous_id，再签入下一版。")
    outputs=destinations(spec)
    if old and set(outputs)!=set(old["files"]):
        raise ValueError("原稿交付格式改变。请先归档旧项目产物。")
    staged={}
    for path in outputs:
        name=path.split("/")[-1]
        src=_verify(ws,folder+"/"+name,receipt["items"][name])
        dest=ev._path(ws,path)
        if dest.exists() and _sha(dest.read_bytes()) not in (receipt["items"][name],old.get("files",{}).get(path)):
            raise ValueError("已有人工编辑或同名文件，拒绝覆盖 "+path)
        staged[path]=src.read_bytes()
        if _sha(staged[path])!=receipt["items"][name]:
            raise ValueError("校样已变化。")
    for path,data in staged.items():
        _write(ws,path,data)
    meta=dict(proof_id=token,readback=p["readback"],files={path:_sha(data) for path,data in staged.items()})
    _write(ws,ACCEPTED,meta)
    return _audit(ws,spec)


def _audit(ws,spec):
    expected=destinations(spec)
    if not expected:
        return dict(ok=True,requested=False,findings=[])
    if not ev._path(ws,ACCEPTED).is_file():
        raise ValueError("尚缺正式决策页。请用 evidence editorial 制作 proof 并核对后 accept。")
    receipt=ev._Files(ws).json(ACCEPTED)
    proof=_read(ws,spec,receipt["proof_id"])
    _confirm(proof["design"],receipt["readback"])
    if set(receipt["files"])!=set(expected):
        raise ValueError("缺少决策页文件。")
    for path in expected:
        _verify(ws,path,proof["items"][path.split("/")[-1]])
    return dict(ok=True,requested=True,accepted=True,proof_id=receipt["proof_id"],files=expected,
                anchors=proof["design"]["anchors"],scope=proof["design"]["scope"],findings=[])


def audit(ws,spec):
    try:
        return _audit(ws,spec)
    except ev._ERRORS as exc:
        return dict(ok=False,error=str(exc),findings=[dict(code="decision_page",message=str(exc))])


def run(ws,spec,op,p):
    if op=="audit":
        ev._only(p,set())
        return audit(ws,spec)
    with acquire(ev._path(ws,".mh/decision.lock")):
        return proof(ws,spec,p) if op=="proof" else _accept(ws,spec,p)
