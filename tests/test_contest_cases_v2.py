"""Executable historical cases. Arithmetic checks do not use a solution key."""
import json
import math
from pathlib import Path
import shutil

import numpy as np
import pytest

from kit_test_support import KIT_ROOT, make_confirmed_intake
from mathagent_kit import execution, runtime, workspace, evidence


def solve(tmp_path, case, method):
    ws = tmp_path / "复算项目"
    answers = make_confirmed_intake(data_source="none", problem_scope="1", title=case, extra={
        "contest_year":"2024", "method_ids":([method] if method else []), "literature_mode":"offline_provided",
        "subagent_mode":"off", "decision_checkpoints":"milestone_summary",
    })
    init = workspace.init_workspace(ws, intake=answers, copy_utils=False)
    assert init["ok"], init.get("error")
    ticket = execution.run(ws,"claim",{"task":"analysis", "owner":"reader"})
    (ws/"PROBLEM_ANALYSIS.md").write_text("历史赛题复算。题目范围为第一问，检查约束并独立复算。",encoding="utf8")
    done = execution.run(ws,"complete",{"task":"analysis","owner":"reader","lease":ticket["lease"]})
    assert done["ok"] and done["ready"]==["modeling"]
    # The fixture supplies the solution script directly. Do not mark unperformed stages complete.
    script = ws/"code"/f"{case}.py"
    shutil.copyfile(KIT_ROOT/"benchmarks/contest_cases"/script.name,script)
    proc = runtime.run_python_script(script, [], cwd=ws, capture=True, timeout=100)
    assert proc.returncode == 0,proc.stderr
    assert evidence.run(ws,"artifact",dict(id="solver",kind="script",path="code/"+script.name))["ok"]
    return ws


def test_dragon(tmp_path):
    from openpyxl import load_workbook
    ws = solve(tmp_path,"dragon","mech_physics_kinematics")
    with np.load(ws/"results/dragon.npz") as x:
        pos, vel = x["positions"], x["velocities"]
    assert pos.shape==vel.shape==(224,301)
    assert pos[0,0]==pytest.approx(8.8)
    assert np.max(abs(abs(vel[0])-1)) < 1e-10
    displacement = np.diff(pos,axis=0)
    assert np.max(abs(abs(displacement[0])-2.86)) < 1e-9
    assert np.max(abs(abs(displacement[1:])-1.65)) < 1e-9
    assert np.max(abs((np.conj(displacement)*np.diff(vel,axis=0)).real)) < 1e-9
    # Integrate the arc independently and check every second.
    from scipy.integrate import quad
    b=.55/(2*math.pi)
    for t, p in enumerate(pos[0]):
        arc = quad(lambda angle:b*math.hypot(angle,1),abs(p)/b,32*math.pi)[0]
        assert arc == pytest.approx(t,abs=1e-7)
    assert np.all(np.diff(abs(pos),axis=0)>0)
    assert np.max(abs(pos-abs(pos)*np.exp(1j*abs(pos)/b)))<1e-9
    book = load_workbook(ws/"results/result1.xlsx",read_only=True)
    try:
        for sheet,n in zip(book,[449,225],strict=True):
            rows=sheet.iter_rows(values_only=True)
            for i,row in enumerate(rows,1):
                assert len(row)==302
            assert i==n
    finally:
        book.close()
    assert evidence.run(ws,"artifact",{"id":"result","kind":"result","path":"results/result1.xlsx",
                                      "depends_on":["solver"]})["ok"]
    # This checks a single registered artifact. The manuscript and delivery are intentionally unfinished.
    assert evidence.run(ws,"audit",{"require":["result"]})["ok"]
    assert not evidence.run(ws,"audit",{})["ok"]


def test_inspection(tmp_path):
    ws=solve(tmp_path,"inspection",None)
    out=json.loads((ws/"results/decision.json").read_text(encoding="utf8"))
    n, a, r = (out[k] for k in ("n","accept_at_most","reject_at_least"))
    prob=[math.comb(n,x)*.1**x*.9**(n-x) for x in range(n+1)]
    assert .9**(n-1)>.1>=.9**n
    assert sum(prob[:a+1])<=.1<sum(prob[:a+2])
    assert sum(prob[r:])<=.05<sum(prob[r-1:])
    assert (n,a,r)==(22,0,6)
