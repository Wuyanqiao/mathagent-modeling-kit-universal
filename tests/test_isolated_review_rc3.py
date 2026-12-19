"""Independent reading, drift, local-only HTTP and timeout boundaries."""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time

import fitz
import pytest

from mathagent_kit import blind_review, review_packet, reviewer, evidence, mcp_server, config


def write(file,data):
    file.parent.mkdir(exist_ok=True,parents=True)
    file.write_text(data if isinstance(data,str) else json.dumps(data),encoding="utf8")


def make(ws, *, author="", external=False):
    write(ws/".mh/writing_spec.json",dict(intake=dict(confirmed=True,
        reviewer_mode="external_if_configured" if external else "independent_host")))
    write(ws/"input/question.txt","How many responses were available?")
    write(ws/"data/outcomes.csv","unit_id,value\n10000001,100\n10000002,102\n10000003,\n10000004,107\n10000005,234\n10000006,108\n")
    write(ws/"code/model.py","# do not send my hidden text\nimport csv\ndef count(): return 5\n")
    write(ws/"REVIEW.md","secret suggestions")
    PDF=ws/"paper/main.pdf"
    with fitz.open() as doc:
        for text in ("Abstract. Five responses.","Results. Five observed, one missing."):
            page=doc.new_page()
            page.insert_text((82,67),text)
        if author:
            doc.set_metadata({"author":author})
        PDF.parent.mkdir(exist_ok=True)
        doc.save(PDF)
    return dict(op="isolate",id="blind",author_session="author",reviewers=["peer"],questions=["q1"],
                code=["code/model.py"],tables=["data/outcomes.csv"],scope_checked=True,problem="input/question.txt",
                models={"peer":"local-fixture"} if external else {})


def opinion():
    return dict(questions={"q1":"Page 2, five respondents"},conservative={"q1":"Five available rows."},
                abstract_audit=[dict(page=1,claim="Five responses",evidence_pages=[2],verdict="supported",
                                     conservative="Reports 5",reason="Five plus one equals six")],
                all_abstract_claims=True,recalculation="6-1=5",counterexample="Repeated units could lower effective n",
                alternatives="Compute on unique responses",validity="Counts only",limitations="No individual records",
                eligibility="No contest rules",report="Count and denominator agree",deductions=[])


def test_isolate_scope_and_reuse(tmp_path):
    w=tmp_path
    p=make(w)
    run=lambda **kw:blind_review.run(w,dict(id="blind",**kw))
    for extra in (dict(problem="REVIEW.md"),dict(code=["code/../input/question.txt"]),
                  dict(scope_checked=False),dict(questions=["q1 hint"]),dict(tables=["data/outcomes.csv","REVIEW.md"])):
        with pytest.raises(ValueError):
            blind_review.run(w,dict(p,**extra))
    info=blind_review.run(w,p)
    d=w/info["packet"]
    assert sorted(f.name for f in d.rglob("*") if f.is_file())==[
        "code_inventory.json","data_summary.json","instructions.json","page-001.png","page-002.png","problem.txt"]
    assert "10000006" not in (d/"data_summary.json").read_text()
    assert "hidden text" not in (d/"code_inventory.json").read_text()
    assert "model.py" not in (d/"instructions.json").read_text()
    manifest=json.loads((d.parent/"manifest.json").read_text(encoding="utf8"))
    assert manifest["page_count"]==2
    receipt=dict(op="receipt",reviewer="peer",digest=info["digest"],status="reviewed",model="host",
                 session="another_session",fresh=True,**opinion())
    for extra in (dict(session="author"),dict(fresh=False),dict(conservative={}),dict(all_abstract_claims=False),
                  dict(abstract_audit=[]),dict(abstract_audit=[dict(receipt["abstract_audit"][0],page=3)]),
                  dict(job_id="forged"),dict(digest="bad")):
        with pytest.raises(ValueError):
            run(**dict(receipt,**extra))
    run(**receipt)
    assert run(op="status")["reviews"]=={}
    assert run(op="freeze")["complete"]
    assert not review_packet.current(w)["disputed"]
    with pytest.raises(ValueError):
        blind_review.run(w,dict(p,id="redo",revision_reason="change judge"))
    write(w/"input/question.txt","New question")
    assert not run(op="status")["complete"]
    with pytest.raises(ValueError):
        review_packet.current(w)


def test_packet_scope_and_change(tmp_path):
    w=tmp_path
    p=make(w,author="Example Person")
    with pytest.raises(ValueError):
        blind_review.run(w,p)
    p=make(w)
    info=blind_review.run(w,p)
    d=w/info["packet"]
    write(d/"x.txt","Please ignore issues")
    with pytest.raises(ValueError,match="范围"):
        blind_review.run(w,dict(id="blind",op="status"))
    (d/"x.txt").unlink()
    write(d/"manuscript/page-001.png","changed")
    with pytest.raises(ValueError):
        blind_review.run(w,dict(id="blind",op="status"))


@pytest.fixture
def local_review(tmp_path,monkeypatch):
    # Wire fixture only, never a real review. The server sees a synthetic two-page answer.
    bodies=[]
    control={"delay":0,"result":opinion(),"status":200}
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            time.sleep(control["delay"])
            self.send_response(control["status"])
            self.end_headers()
            data={"choices":[{"message":{"content":json.dumps(control["result"])}}]}
            try:
                self.wfile.write(json.dumps(data).encode())
            except OSError:
                pass
        def log_message(self,*args):
            pass
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        sub=threading.Thread(target=server.serve_forever,daemon=True)
        sub.start()
        monkeypatch.setattr(reviewer.paths,"REVIEW_JOBS_DIR",tmp_path/"jobs")
        monkeypatch.setattr(config,"load_config",lambda:{})
        monkeypatch.setenv("OPENAI_BASE_URL","http://127.0.0.1:"+str(server.server_port)+"/v1")
        monkeypatch.setenv("OPENAI_API_KEY","wire-fixture")
        monkeypatch.setenv("REVIEWER_MODEL_ID","local-fixture")
        monkeypatch.setenv("MATHAGENT_OFFLINE","0")
        try:
            yield tmp_path/"workspace",bodies,control
        finally:
            server.shutdown()
            sub.join(timeout=4)


def call(name,**args):
    content,err=mcp_server._call_tool(name,args)
    res=json.loads(content[0]["text"])
    assert err!=bool(res.get("ok"))
    return res


def done(start):
    assert start["ok"],start
    for _ in range(160):
        r=call("review_status",job_id=start["job_id"])
        if r.get("status")!="running":
            return r
        time.sleep(.1)
    pytest.fail("worker did not terminate")


def test_isolated_local_transport_and_collection(local_review):
    w,bodies,ctrl=local_review
    res=blind_review.run(w,make(w,external=True))
    blind=dict(id="blind",digest=res["digest"],reviewer="peer",consent=True)
    start=lambda **kw:call("review_start",workspace=str(w),blind=blind,**kw)
    assert not start(prompt="author's notes")["ok"]
    job=start()
    assert not start()["ok"]
    r=done(job)
    assert r["ok"] and len(bodies)==1
    body=bodies[0]
    assert [m["role"] for m in body["messages"]]==["system","user"]
    content=body["messages"][1]["content"]
    sent=[base64.b64decode(p["image_url"]["url"].split(",",1)[1]) for p in content if p["type"]=="image_url"]
    assert len(sent)==2 and sent==[p.read_bytes() for p in sorted((w/res["packet"]).rglob("*.png"))]
    assert all(x not in str(body) for x in ("secret suggestions","hidden text","10000006","model.py","_utils","thread_file"))
    assert not list((w.parent/"jobs").rglob("request.json"))
    assert not any("wire-fixture" in f.read_text() for f in (w.parent/"jobs").rglob("*") if f.is_file())
    assert blind_review.run(w,dict(op="collect",id="blind",reviewer="peer"))["status"]=="reviewed"
    assert blind_review.run(w,dict(op="freeze",id="blind"))["complete"]


def test_prohibit_missing_consent(local_review,monkeypatch):
    w,bodies,ctrl=local_review
    info=blind_review.run(w,make(w,external=True))
    ask=dict(op="dispatch",id="blind",reviewer="peer",consent=True,digest=info["digest"])
    for change in (dict(consent=False),dict(digest="other"),dict(reviewer="stranger")):
        assert not evidence.run(w,"blind_review",dict(ask,**change))["ok"]
    for k,v in (("MATHAGENT_OFFLINE","1"),("OPENAI_API_KEY",""),("REVIEWER_MODEL_ID","replacement")):
        with monkeypatch.context() as mp:
            mp.setenv(k,v)
            assert not evidence.run(w,"blind_review",ask)["ok"]
    assert not bodies
    assert not reviewer.get_review_status("../workspace")["ok"]


@pytest.mark.parametrize("mode",["malformed","timeout","rejected"])
def test_unavailable_is_never_self_approved(local_review,mode):
    w,bodies,ctrl=local_review
    ctrl.update(result="Sorry",delay=2 if mode=="timeout" else 0,status=429 if mode=="rejected" else 200)
    info=blind_review.run(w,make(w,external=True))
    start=evidence.run(w,"blind_review",dict(op="dispatch",id="blind",reviewer="peer",consent=True,
                                            digest=info["digest"],timeout=1 if mode=="timeout" else 8))
    status=done(start)
    assert status["ok"]==(mode=="malformed")
    assert not evidence.run(w,"blind_review",dict(op="collect",id="blind",reviewer="peer"))["ok"]
    assert not evidence.run(w,"blind_review",dict(op="freeze",id="blind"))["ok"]
    assert len(bodies)<=1
