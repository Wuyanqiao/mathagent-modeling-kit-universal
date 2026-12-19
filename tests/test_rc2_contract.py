"""Synthetic regression cases for the unified entry point. No contest directories or external services."""
import json
from concurrent.futures import ThreadPoolExecutor
import zipfile

import pytest

from kit_test_support import make_confirmed_intake
from mathagent_kit import (domain_checks, evidence, execution, execution_checks as checks,
                           execution_policy, experiments, gates, mcp_server, progress, research,
                           runtime, submission, workspace)


def write(ws, name, obj):
    path = ws / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf8")
    return path


def rpc(name, **kwargs):
    content, err = mcp_server._call_tool(name, kwargs)
    return json.loads(content[0]["text"]), err


@pytest.fixture
def ws(tmp_path):
    write(tmp_path, ".mh/writing_spec.json", {"intake":{"confirmed":True,"deliverables":["code"]}})
    write(tmp_path, "code/example.py", "x=2\n")
    write(tmp_path, "results/example.json", {"out":[2.456]})
    return tmp_path


def test_mcp_partial_and_reinit_preserves_other_choices(tmp_path):
    bad, error = rpc("get_startup_checklist", answers={"figure_palette":"not-a-palette"}, summary=True)
    assert not error and not bad["ready"] and bad["errors"]
    ws = tmp_path / "example"
    intake = make_confirmed_intake(data_source="none", extra={"figure_palette":"ocean","max_parallel":4})
    init = workspace.init_workspace(ws, intake=intake, copy_utils=False)
    assert init["ok"], init
    change = {"allow_reinit":True, "use_defaults":True, "figure_palette":"coral"}
    assert not workspace.init_workspace(ws, intake=change, copy_utils=False)["ok"]
    res, err = rpc("init_workspace",workspace=str(ws),confirmed=True,intake=change,copy_utils=False)
    assert not err and res["intake"]["max_parallel"]==4 and res["intake"]["figure_palette"]=="coral", res
    claim, err = rpc("manage_execution",workspace=str(ws),action="claim",task_id="analysis",owner="alice")
    assert not err and claim["lease"], claim
    conflict, err = rpc("manage_execution",workspace=str(ws),action="complete",task="analysis",payload={"task":"solve"})
    assert err and "Conflicting" in conflict["error"]


@pytest.mark.parametrize("tex",[False, True])
def test_compute_to_paper_drift_and_authorship(ws,tex):
    spec = {"id":"answer","source":"results/example.json","pointer":"/out/0","decimals":2,"script":"code/example.py"}
    if tex:
        write(ws,"paper/main.tex",r"\input{_generated/vars.tex}"+"\n"+r"\begin{document}\input{sections/text}\end{document}")
        write(ws,"paper/sections/text.tex",r"Result \maVar{answer}.")
    else:
        write(ws,"paper/main.md.in","The value is {{answer}}.")
    assert evidence.run(ws,"bind",spec)["ok"]
    assert runtime._binding_error(ws)
    res = evidence.run(ws,"render")
    assert res["ok"] and res["values"]["answer"]=="2.46", res
    out = ws / res["updated"][0]
    assert "2.46" in out.read_text("utf8")
    assert not runtime._binding_error(ws)
    write(ws,"code/example.py","x=3")
    assert not evidence.run(ws,"render")["ok"]
    assert runtime._binding_error(ws)
    assert evidence.run(ws,"bind",{**spec,"replace":True})["ok"]
    out.write_text("hand edited",encoding="utf8")
    assert not evidence.run(ws,"render")["ok"]
    assert out.read_text("utf8")=="hand edited"


def test_quality_gate_reads_tex_inputs_and_equation(ws):
    spec = {"intake":{"confirmed":True,"deliverables":["paper"]}}
    write(ws,"PROBLEM_FACTS.json",{"derived_formulas":[{"name":"K_1","formula":"2*exp(-3/x)*exp(-7/T_K)"}]})
    write(ws,"paper/main.tex",r"\begin{document}\input{sections/body}\end{document}")
    write(ws,"paper/sections/body.tex","公式与正文"*60+"\n"+r"K_1(x,T)=2\exp(-3/x-8/T_K)")
    assert progress._safe_body_count(ws)["count"]>=300
    rep = research.audit(ws, "writing", spec=spec)
    assert not rep["ok"] and any(f["code"]=="formula_parameter_conflict" for f in rep["findings"]),rep
    write(ws,"paper/sections/body.tex",r"K_1(x,T)=2\exp(-3/x-7/T_K)")
    assert not research.formulas(ws)


def test_per_question_contract_verification_and_staleness(ws):
    spec = {"intake":{"confirmed":True,"problem_scope":"1,2","deliverables":["code"],
            "subproblem_plans":{"q1":{"validation":"proof","baseline":"exempt","reason":"理论推导"},
                                "q2":{"validation":"temporal_holdout","solver":"python","sensitivity":"global_sobol_mc"}}}}
    write(ws,".mh/writing_spec.json",spec)
    task = execution_policy.plan(spec,{"q1":[],"q2":["q1"]})["tasks"]
    assert "sobol" in task["sensitivity"]["acceptance"]
    assert checks._comparison_subjects(ws,spec["intake"])=={"q2"}
    assert "figures" not in task
    write(ws,"results/validation.json",{"subproblems":{"q1":{"proof":"假设及推导见正文第一节"}}})
    with pytest.raises(ValueError,match="q2"):
        checks.verify(ws,spec,task["validation"],["results/validation.json"])
    sample = dict(kind="temporal_holdout",actual=[5],predicted=[4],available_until=[3],decision_time=[2],target_time=[3])
    rec = dict(id="holdout",subproblem="q2",path="results/test_set.json")
    write(ws,rec["path"],sample)
    assert not evidence.run(ws,"verify",rec)["ok"]
    write(ws,rec["path"],{**sample,"available_until":[1]})
    assert evidence.run(ws,"verify",rec)["ok"]
    checks.verify(ws,spec,task["validation"],["results/validation.json"])
    assert not evidence.run(ws,"audit")["ok"]  # verified holdout alone does not establish a fair comparison
    write(ws,rec["path"],sample)
    with pytest.raises(ValueError,match="q2"):
        checks.verify(ws,spec,task["validation"],["results/validation.json"])


def test_domain_recomputation():
    opt = dict(kind="optimization",x=[2],c=[3],constraints=[{"a":[1],"op":">=","b":2}],
               objective=6,integer=[0],bound=5,sense="min")
    assert domain_checks.check(opt)["relative_gap"] == pytest.approx(1/6)
    assert not domain_checks.check({**opt,"x":[1.5],"objective":4.5,"bound":4})["ok"]
    assert not domain_checks.check(dict(kind="continuous_system",time=[0,1,4],state=[0,3,3],net_change=[2,1]))["ok"]
    trial = dict(kind="simulation",episodes=[{"case_id":"s","success":False}],source="local",reported_rate=1)
    assert not domain_checks.check(trial)["ok"]
    assert domain_checks.check({**trial,"reported_rate":0})["wilson_95"][1] > 0
    with pytest.raises(ValueError):
        domain_checks.check({**trial,"episodes":trial["episodes"]*2})


def test_parameter_alias_and_semantic_state(ws):
    param = {"name":"幅度","id":"s","symbol":"sigma","level":"L4","value":7}
    def digest(p):
        write(ws,"PARAMETER_SOURCES.json",{"parameters":[p]})
        return execution._fingerprints(ws,["PARAMETER_SOURCES.json"],{})
    assert digest(param)==digest(dict(param,sensitivity_tested=True))
    assert digest(param)!=digest(dict(param,value=8))
    write(ws,"results/sensitivity.json",{"ranked_parameters":[{"parameter":"sigma","base_value":8,"y_low":0,"y_high":1}]})
    assert checks._sensitivity(ws,False)["tested"]==["s"]


def test_delivery_and_dependency_check(ws):
    write(ws,"code/example.py","from _utils.helper import f\nfile = 'PROBLEM_FACTS.json'\n")
    write(ws,"README.md","python code/example.py")
    req={"files":["README.md"]}
    assert not evidence.run(ws,"package",req)["ok"]
    write(ws,"_utils/helper.py","def f(): return 1")
    write(ws,"PROBLEM_FACTS.json",{"given":1})
    package=evidence.run(ws,"package",req)
    assert package["ok"],package
    with zipfile.ZipFile(ws/package["path"]) as z:
        assert {"_utils/helper.py","PROBLEM_FACTS.json"}<=set(z.namelist())
    write(ws,"code/example.py","x=0")
    assert any(r["code"]=="stale_submission" for r in submission.inspect(ws))
    intake={"confirmed":True,"deliverables":["submission_data"],"submission_files":["requested.csv"]}
    task=execution_policy.plan({"intake":intake},{})["tasks"]["delivery"]
    write(ws,"submission/wrong.csv","a,b\n1,2")
    with pytest.raises(ValueError,match="requested"):
        checks.gather(ws,task,{"intake":intake})
    write(ws,"submission/requested.csv","a,b\n1,2")
    assert "submission/requested.csv" in checks.gather(ws,task,{"intake":intake})


def test_concurrent_registration(ws):
    write(ws,"data/raw.csv","x\n1")
    def log(i):
        return experiments.log_experiment(ws,"q1","candidate","method",{"cost":i},code_file="code/example.py",
                                          data_file="data/raw.csv",run_id="run"+str(i))
    with ThreadPoolExecutor(max_workers=6) as pool:
        res=list(pool.map(log,range(12)))
    assert all(r["ok"] for r in res),res
    records=experiments.list_experiments(ws)["items"]
    assert len(records)==12 and all(r["data_file"]=="data/raw.csv" for r in records)
