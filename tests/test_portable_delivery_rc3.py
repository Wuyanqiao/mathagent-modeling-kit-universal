import csv
import json
import zipfile
import pytest
from mathagent_kit import delivery_code as port, evidence, submission


def put(w,n,s):
    f=w/n
    f.parent.mkdir(exist_ok=True,parents=True)
    f.write_text(s if isinstance(s,str) else json.dumps(s),encoding="utf8")
    return f


PROGRAM='''"""Calculate work."""
from __future__ import annotations
import argparse
from pathlib import Path
import json
p=argparse.ArgumentParser()
p.add_argument("--factor",type=float,required=True)
p.add_argument("--input",type=Path,default=Path("data/force.csv"))
args=p.parse_args()
force=float(args.input.read_text().strip())
amount=force*args.factor
Path("results/work.json").write_text(json.dumps({"work":amount}))
'''


@pytest.fixture
def work(tmp_path):
    w=tmp_path.resolve()
    put(w,".mh/writing_spec.json",{"intake":{"confirmed":True,"plot_bridge":"both","figure_style":"nature",
                                           "figure_palette":"custom","figure_colors":["#1F4173","#C85D3F"]}})
    put(w,"code/work.py",PROGRAM)
    put(w,"data/force.csv","2.5\n")
    put(w,"results/work.json",{"work":10.0})
    return w,{"scripts":["code/work.py"],"inputs":["data/force.csv"],
              "expected":{"results/work.json":{}},"parameters":{"code/work.py":{"factor":4.0}}}


def test_local_trust_and_repeat(work):
    w,p=work
    assert not evidence.run(w,"export",{**p,"trusted":True})["ok"]
    assert not evidence.run(w,"export",p)["verified"] and not (w/"submission_code").exists()
    d=port.export(w,dict(p,trace=True),trusted=True)
    assert d["verified"] and any("amount" in s["variables"] for s in d["steps"])
    text=(w/"submission_code/code/work.py").read_text()
    assert "PARAMS =" in text and "parse_args(" not in text
    put(w,"code/research.py","print('not for distribution')")
    pkg=submission.build(w,{"files":["submission_code"]})
    assert pkg["ok"] and "code/research.py" not in pkg["files"]
    r=submission.replay(w,{"mode":"full","scripts":[port.ENTRY],"expected":p["expected"]},trusted=True)
    assert r["ok"] and r["comparison"]=={"results/work.json":"identical"}
    with zipfile.ZipFile(w/pkg["path"],"a") as z:
        z.writestr("submission_code/data/secret.txt","no")
    assert "portable_inventory" in {s["code"] for s in submission.inspect(w)}
    put(w,"submission_code/edited.md","private note")
    with pytest.raises(ValueError):
        port.export(w,dict(p,replace=True),trusted=True)
    assert not evidence.run(w,"export",{})["ok"]


def test_no_answer_leakage(work):
    w,p=work
    put(w,"code/work.py",PROGRAM.replace("amount=force*args.factor","amount=force+args.factor"))
    with pytest.raises(ValueError,match="未重现"):
        port.export(w,p,trusted=True)
    assert not (w/"submission_code").exists()
    put(w,"code/work.py",PROGRAM.replace("amount=force*args.factor","amount=json.loads(Path('results/work.json').read_text())['work']"))
    with pytest.raises(ValueError,match="运行失败"):
        port.export(w,p,trusted=True)


def test_stale_export(work):
    w,p=work
    port.export(w,p,trusted=True)
    put(w,"results/work.json",{"work":96})
    with pytest.raises(ValueError,match="发生|变化"):
        port.verify(w)


@pytest.mark.parametrize("expression",[
    "from .local import run","from code.model import X","import code.m","from _utils import plot",
    "import mathagent_kit","input('x')","print('python -m code.solver')",
    "cmd=['python','-m','code.test']","import sys;print(sys.argv[1])",
    "PARAMS={}\nPARAMS={}","PARAMS={'key':'../secret'}",
])
def test_rejected_code(expression):
    with pytest.raises(ValueError):
        port._rewrite(expression,"code/t.py",{})


def test_dynamic_and_required(work):
    w,p=work
    assert not evidence.run(w,"export",dict(p,parameters={}))["ok"]
    assert not evidence.run(w,"export",dict(p,parameters={"code/work.py":{"factor":True}}))["ok"]
    assert not port.policy("import code","code/t.py")
    put(w,"code/work.py",PROGRAM.replace('default=Path("data/force.csv")','default=Path.cwd()'))
    assert not evidence.run(w,"export",p)["ok"]


@pytest.fixture
def data(work):
    w,_=work
    put(w,"results/day.csv","day,output,other\n2023-01-01,2.5,a\n2023-01-02,3.5,b\n")
    p=dict(figure="fig_speed",source="results/day.csv",x="day",y=["output"],
           columns={"day":{"kind":"date","name":"Day","unit":""},
                    "output":{"name":"Speed","unit":"m/s","comment":"Surface sensor"}})
    return w,p


def test_bridge_values(data):
    from scipy.io import loadmat
    w,p=data
    r=evidence.run(w,"plot_bridge",p)
    assert r["ok"] and r["metadata"]["status"]=="unverified_external_engine"
    base=w/"plot_data"
    mat=loadmat(base/"fig_speed.mat")
    assert mat["values"][:,1].tolist()==[2.5,3.5] and mat["values"][1,0]-mat["values"][0,0]==1
    assert json.loads(mat["labels"].tobytes())["names"]==["Day","Speed"]
    assert mat["rgb"][0,0]==pytest.approx(31/255)
    script=(base/"fig_speed.m").read_text()
    assert "600" in script and "mfilename" in script and "unverified_external_engine" in script
    with (base/"fig_speed_origin.csv").open(encoding="utf-8-sig") as f:
        rows=list(csv.reader(f))
        assert [r[-1] for r in rows]==["Speed","m/s","Surface sensor","2.5","3.5"]
    assert evidence.run(w,"plot_bridge",{})["ok"]
    put(w,p["source"],"day,output\n2023-01-01,2\n2023-01-02,6\n")
    assert not evidence.run(w,"plot_bridge",{})["ok"]
    assert evidence.run(w,"plot_bridge",dict(p,replace=True))["ok"]
    put(w,"plot_data/fig_speed.m","% my new script")
    assert not evidence.run(w,"plot_bridge",dict(p,replace=True))["ok"]
    assert not evidence.run(w,"plot_bridge",{})["ok"]


@pytest.mark.parametrize("change",["wrong_name","injection","unsorted","nan","duplicate_header","bad_unit","disabled"])
def test_bridge_does_not_guess(data,change):
    w,p=data
    if change=="wrong_name":
        p["figure"]="../bad"
    elif change=="injection":
        p["columns"]["output"]["name"]=" =BAD()"
    elif change=="unsorted":
        put(w,p["source"],"day,output\n2023-01-02,2\n2023-01-01,0\n")
    elif change=="nan":
        put(w,p["source"],"day,output\n2023-01-01,nan\n2023-01-02,2\n")
    elif change=="duplicate_header":
        put(w,p["source"],"day,output,output\n2023-01-01,1,2\n2023-01-02,2,3\n")
    elif change=="bad_unit":
        p["columns"]["other"]={"name":"Temperature","unit":"K"}
        p["y"].append("other")
    else:
        put(w,".mh/writing_spec.json",{"intake":{"confirmed":True}})
    assert not evidence.run(w,"plot_bridge",p)["ok"]
    assert not (w/"plot_data").exists()
