import json
import shutil
import subprocess
import sys

import pytest

from mathagent_kit import paths, delivery_code as port, workspace, submission


def _write(w,n,t):
    f=w/n
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(t,encoding="utf8")


@pytest.fixture
def trial(tmp_path):
    w=tmp_path.resolve()
    _write(w,".mh/writing_spec.json",json.dumps({"intake":{"confirmed":True}}))
    _write(w,"_utils/__init__.py","# project\n")
    shutil.copytree(paths.VENDOR_ALGORITHMS_DIR,w/"_utils/algorithms",ignore=shutil.ignore_patterns("__pycache__"))
    _write(w,"data/in.json","[0,1,2,3]")
    _write(w,"results/answer.json","[1.5, 0.0, 2]")
    _write(w,"code/sub/calculate.py",'''from __future__ import annotations
import json
from pathlib import Path
from _utils.algorithms.observation_graph import integrate as area
from _utils.algorithms import pareto_front_indices as efficient, network_lab as graphs
import _utils.algorithms.frontier as curves
x=json.loads(Path("data/in.json").read_text())
g=graphs.paths(["i","j"],[["i","j",2]])
pts=[[j,j] for j in x]
assert len(efficient(pts))==1
r=area(time=x,values=[0,1,0,1],evaluated_at=x)
a=curves.pareto([],senses=["min","min"],reference=[4,4])
Path("results/answer.json").write_text(json.dumps([r["integral"],a["hypervolume"],g["route"] if g["route"] else g["distances"][0][1]]))
''')
    return w,dict(scripts=["code/sub/calculate.py"],inputs=["data/in.json"],expected={"results/answer.json":{}})


def test_standalone_solver_dependencies_and_fresh_run(trial):
    w,p=trial
    out=port.export(w,p)
    assert not out["verified"] and "code/numerical_methods/network_lab.py" in out["files"]
    assert not any("_utils" in n for n in out["files"])
    r=port.export(w,p,trusted=True)
    assert r["verified"]
    target=w/"submission_code"
    code=target/"code/numerical_methods"
    assert {q.stem for q in code.glob("*.py")}=={"__init__","observation_graph","network_lab","opt_multiobj","frontier"}
    assert (code/"LICENSE.txt").read_bytes()==(paths.KIT_ROOT/"LICENSE").read_bytes()
    assert "networkx" in (target/"requirements.txt").read_text(encoding="utf8")
    assert "_utils" not in (target/"code/sub/calculate.py").read_text(encoding="utf8")
    assert submission.build(w,{"files":["submission_code"]})["ok"]
    other=w/"other"
    shutil.copytree(target,other)
    subprocess.run([sys.executable,"-B",str(other/"main.py")],cwd=code,check=True)
    assert (other/"results/answer.json").read_text()=="[1.5, 0.0, 2]"
    _write(w,"_utils/algorithms/network_lab.py","raise RuntimeError()")
    with pytest.raises(ValueError,match="变化"):
        port.verify(w)
    with pytest.raises(ValueError,match="发行源码"):
        port.export(w,p)


@pytest.mark.parametrize("change",["from _utils.algorithms import *","import _utils.algorithms.network_lab",
    "from _utils.algorithms.mystery import solve","from _utils.algorithms import list_algorithms",
    'import importlib; importlib.import_module("_utils.algorithms.network_lab")'])
def test_no_registry_or_runtime_resolution(trial,change):
    w,p=trial
    _write(w,"code/sub/calculate.py",change)
    with pytest.raises(ValueError):
        port.export(w,p)


def test_no_unrelated_side_effects(trial):
    w,p=trial
    _write(w,"code/numerical_methods.py","pass")
    with pytest.raises(ValueError,match="冲突"):
        port.export(w,dict(p,modules=["code/numerical_methods.py"]))
    _write(w,"_utils/__init__.py","print(0)")
    with pytest.raises(ValueError,match="初始化"):
        port.export(w,p)
