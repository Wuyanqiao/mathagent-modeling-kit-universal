import json
from pathlib import Path
import threading

import pytest
from mathagent_kit import precedents as p, evidence, scholarship, mcp_server


def save(w,n,d):
    path=w/n
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(d),encoding="utf8")
    return path


@pytest.fixture
def trial(tmp_path,monkeypatch):
    w=tmp_path.resolve()
    save(w,".mh/writing_spec.json",{"intake":{"confirmed":True,"literature_mode":"free_public"}})
    monkeypatch.delenv("MATHAGENT_OFFLINE",raising=False)
    monkeypatch.setattr(p.time,"sleep",lambda n:None)
    q={"query":"control envelope","domain_query":"thermal relaxation","max_results":2}
    return w,q


def provider(ws,name,q,n):
    return {"items":[{"title":"Synthetic metadata "+q,"authors":["Example"],"year":1999}],"status":"ok"}


def test_two_channels_and_cache(trial,monkeypatch):
    w,q=trial
    first=threading.Barrier(2,timeout=5)
    calls=[]
    def both(ws,name,term,n):
        calls.append((name,term))
        if len(calls)<=2:
            first.wait()
        return provider(ws,name,term,n)
    monkeypatch.setattr(p,"_source",both)
    blocks,err=mcp_server._call_tool("search_literature",dict(q,workspace=str(w),mode="scout"))
    assert not err and len(calls)==4 and calls[0][1]!=calls[1][1],(blocks,calls)
    assert not json.loads(blocks[0]["text"])["verified"]
    monkeypatch.setattr(p,"_source",lambda *_:pytest.fail("unexpected request"))
    assert not p.scout(w,q)["incomplete"]
    save(w,".mh/writing_spec.json",{"intake":{"confirmed":True,"literature_mode":"offline_provided"}})
    out=p.scout(w,dict(q,refresh=True))
    assert not out["online_permitted"] and all(c["items"] for c in out["channels"].values())
    assert not p.scout(w,dict(q,query="new query"))["channels"]["structure"]["items"]
    assert len((w/p.LOG).read_text().splitlines())==8
    for f in (w/".mh/scholar").glob("*.json"):
        f.write_text("{}")
    assert len(p.scout(w,q)["missing"])==2


def test_no_permission_and_429(trial,monkeypatch):
    w,q=trial
    calls=[]
    def lost(*args):
        calls.append(args)
        return {"items":[],"status":"http_429"}
    monkeypatch.setattr(p,"_source",lost)
    out=p.scout(w,q)
    assert out["ok"] and out["incomplete"] and len(calls)==2
    for channel in out["channels"].values():
        assert all("429" in row["attempt"] for row in channel["sources"])
    assert not evidence.run(w,"scout",dict(q,providers=["aminer"]))["ok"]
    assert not evidence.run(w,"scout",dict(q,query="C:/Private/notes"))["ok"]
    monkeypatch.setenv("MATHAGENT_OFFLINE","1")
    assert p.scout(w,q)["missing"] and len(calls)==2


def test_prior_matrix_and_gaps(trial,monkeypatch):
    w,q=trial
    monkeypatch.setattr(p,"_source",provider)
    r=p.scout(w,q)["channels"]["domain"]
    ref=r["items"][0]
    matrix={axis:{field:axis+" "+field for field in p.FIELDS} for axis in p.AXES}
    row={k:r[k] for k in ("question","channel","query","results","sha256")}
    row.update(search_date=r["checked"][:10],database=ref["database"],
               closest=[dict(key="1",metadata=scholarship._metadata(r,ref),matrix=matrix,
                             shared="Common structure",difference="Vary forcing",test="Remove forcing")])
    a={"prior_strategy":"matrix","problem_scope":"1,2"}
    assert p.manage(w,a,{"records":[row]})["state"]=="pending_reading"
    assert p.signatures(w,"q1") and not p.signatures(w,"q2")
    with pytest.raises(ValueError):
        p.check(w,a)
    save(w,p.GAPS,{"q2":{"looked_at":"course archive","unavailable":"no primary data",
                         "claim_limit":"do not claim priority"}})
    assert p.check(w,a)["limited"]==["q2"]
    assert p.GAPS in p.dependencies(w)
    with pytest.raises(ValueError):
        p.manage(w,a,{"records":[row]})
    old=p.fingerprint(w/p.MATRIX)
    matrix["parameters"]["failure"]="TBD"
    with pytest.raises(ValueError):
        p.manage(w,a,{"records":[row],"previous_sha256":old})
    (w/row["results"]).write_text("[]")
    with pytest.raises(ValueError,match="已变化"):
        p.check(w,a)
