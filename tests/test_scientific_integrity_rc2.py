"""Small, local counterexamples to unsupported empirical claims."""
import json
import math

import pytest

from mathagent_kit import domain_checks, evidence, research, science_audit


def save(ws, name, content):
    path = ws/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(content if isinstance(content,str) else json.dumps(content),encoding="utf8")
    return path


@pytest.fixture
def ws(tmp_path):
    save(tmp_path, ".mh/writing_spec.json", {"output_mode":"docx",
        "intake":{"confirmed":True,"deliverables":["paper"]}})
    return tmp_path


def issues(ws, spec=None):
    report = research.audit(ws,"writing",only={"experiment_scope","formulas"},spec=spec)
    assert not any(r["code"]=="check_unavailable" for r in report["findings"]), report
    return {r["code"] for r in report["findings"]}


def test_same_parameter_across_statement_coefficients_implementation_and_probes(ws):
    save(ws, "PROBLEM_FACTS.json", {"derived_formulas":[{"name":"D_4",
        "formula":"4.2e-4*exp(-0.30/C)*exp(-3850/T_K)", "probes":"results/seen.json"}]})
    cases = [{"inputs":{"C":c,"T_K":t},"actual":.00042*math.exp(-.3/c-3850/t)}
             for c,t in ((.15,323.15),(.1,303.15))]
    save(ws,"results/seen.json", cases)
    correct = r"$D_{4}(C,T)=4.2\times10^{-4}\exp\left(-\frac{0.30}{C}-\frac{3850}{T+273.15}\right)$"
    save(ws,"paper/main.md", correct)
    save(ws,"code/run.py","# Q4_D_C=0.52\nQ4_D_C=0.30\nraise Exception('do not import')")
    assert not issues(ws)
    save(ws,"paper/main.md", correct.replace("4.2","1.9").replace("-4","-3").replace("3850","4020"))
    save(ws,"code/run.py","Q4_D_C=0.52")
    cases[1]["actual"] *= 0.8
    save(ws,"results/seen.json", cases)
    assert issues(ws)=={"formula_parameter_conflict","formula_output_conflict","formula_constant_conflict"}
    assert issues(ws,{"intake":{"deliverables":["code"]}})=={"formula_output_conflict","formula_constant_conflict"}


def test_formula_probe_does_not_allow_general_python(ws):
    sample = evidence.run(ws, "help")["formula_probe"]
    facts = sample["PROBLEM_FACTS.json"]
    save(ws,"PROBLEM_FACTS.json", facts)
    save(ws,"results/coefficients.json", sample["results/coefficients.json"])
    assert not issues(ws)
    facts["derived_formulas"][0]["formula"]="open('marker','w')"
    save(ws,"PROBLEM_FACTS.json", facts)
    report = research.audit(ws,"code")
    assert not report["ok"] and report["findings"][0]["code"]=="check_unavailable"


def test_trajectory_counts_continuity_feature_availability_and_no_double_counting(ws):
    save(ws,"paper/main.md","2 次全周期蒙特卡洛试验。采用严格因果预测。")
    assert issues(ws)=={"trajectory_proof_missing","decision_proof_missing"}
    sample = science_audit.guide()["example"]
    save(ws, science_audit.TRACE_FILE,sample)
    assert issues(ws)=={"trajectory_proof_missing"}
    sample["trajectories"].append(dict(sample["trajectories"][0]))
    save(ws, science_audit.TRACE_FILE,sample)
    assert issues(ws)=={"science_scan_incomplete"}
    sample["trajectories"][1]["case_id"]="b"
    save(ws, science_audit.TRACE_FILE,sample)
    assert not issues(ws)
    sample["decisions"][0]["feature_available_at"]["price"] = 13
    save(ws, science_audit.TRACE_FILE,sample)
    assert issues(ws)=={"availability_mismatch","future_input"}
    save(ws,"paper/main.md","采用代表日外推估算全周期蒙特卡洛；仿真基于理想化情景，并非严格因果预测。")
    (ws/science_audit.TRACE_FILE).unlink()
    assert not issues(ws)


def test_temporal_features_can_be_published_after_the_last_observation(ws):
    check = evidence.run(ws,"help")["verification_inputs"]["temporal_holdout"]
    assert domain_checks.check(check)["ok"]
    save(ws,"paper/main.md","采用严格因果预测。")
    save(ws,"results/time.json", check)
    result = evidence.run(ws,"verify",{"id":"time1","path":"results/time.json","subproblem":"q1"})
    assert result["ok"] and not issues(ws),result
    check.update(feature_available_at={"load":[3],"price":[5]}, fit_until=[5])
    conflict = domain_checks.check(check)
    assert not conflict["ok"] and conflict["availability_conflicts"]=={"price":[0],"[fit_until]":[0]}
    save(ws,"results/time.json", check)
    assert issues(ws)=={"decision_proof_missing"}


def test_alternative_feasible_solution_under_exact_same_constraints():
    lp = dict(kind="optimization",sense="min",x=[1,0],c=[1,1],objective=1,alternative_x=[0,1],
              bounds=[[0,None],[0,None]],integer=[0],constraints=[{"a":[1,1],"op":"=","b":1}])
    assert domain_checks.check(lp)["equally_good"]
    assert domain_checks.check(dict(lp,c=[1,.5]))["strictly_better"]
    for alt in ([0,0],[1,0],[.5,.5],[-1,2]):
        with pytest.raises(ValueError):
            domain_checks.check(dict(lp, alternative_x=alt))
    with pytest.raises(ValueError):
        domain_checks.check(dict(lp,c=[1,.5],bound=1))


EPISODES = [{"case_id":"a","success":True},{"case_id":"b","success":False}]
LOG = [dict(row,run_id="batch03") for row in EPISODES]


def register(ws, source, *files, key="run1"):
    path = "results/"+key+".json"
    save(ws,path,dict(kind="simulation",source=source,episodes=EPISODES,reported_rate=.5))
    return evidence.run(ws,"verify",dict(id=key,path=path,subproblem="q1",inputs=list(files)))


@pytest.mark.parametrize("fmt,content",[
    ("json",{"episodes":LOG}),
    ("jsonl","\n".join(json.dumps(row) for row in LOG)),
    ("csv","case_id,run_id,success\na,runA,true\nb,runB,false\n"),
])
def test_formal_results_need_all_raw_records_and_changes_invalidate_claims(ws,fmt,content):
    save(ws,"paper/main.md","正式测试成绩如下。")
    assert issues(ws)=={"official_proof_missing"}
    assert not register(ws,"official")["ok"]
    assert not register(ws,"official","results/run1.json")["ok"]
    name = "data/native."+fmt
    save(ws,name,content)
    result = register(ws,"official",name)
    assert result["ok"], result
    details = result["record"]["details"]
    assert details["log_files"]==[name] and details["log_review"]=="matched"
    assert details["matched_episodes"]==2 and details["failures"]==["b"]
    assert not issues(ws)
    save(ws,name,"changed")
    assert evidence.run(ws,"trace",{"id":"run1"})["stale"]==["run1"]
    assert issues(ws)=={"official_proof_missing"}


@pytest.mark.parametrize("logs",[
    LOG[:1], LOG*2, EPISODES, [LOG[0],dict(LOG[1],success=True)],
    {"episodes":LOG,"source":"local"}, [dict(row,source="surrogate") for row in LOG],
])
def test_do_not_suppress_failures_or_relabel_local_as_official(ws,logs):
    save(ws,"data/native.json",logs)
    assert not register(ws,"official","data/native.json")["ok"]


def test_manual_review_required_for_proprietary_format(ws):
    save(ws,"paper/main.md","正式测试成绩如下。")
    save(ws,"data/native.log","original export, platform specific")
    record = register(ws,"official","data/native.log")["record"]
    assert record["details"]["log_review"]=="manual_required"
    assert issues(ws)=={"official_proof_missing"}
    save(ws,".mh/decisions.json",{"decisions":[dict(id="protocol."+record["digest"][:32],
        status="decided",actor="user",chosen="verified",rationale="两条原始回执，已逐案核对状态和时间")]})
    assert not issues(ws)


def test_proxy_is_not_evidence_of_mission_success(ws):
    save(ws,"paper/main.md","2 次蒙特卡洛任务成功率为 50%。")
    assert register(ws,"surrogate")["ok"]
    assert issues(ws)=={"mission_proof_missing"}
    save(ws,"paper/main.md","2 次蒙特卡洛代理模型估计任务成功率为 50%。")
    assert not issues(ws)
    assert register(ws,"local",key="local")["ok"]
    for bad in ("3 次蒙特卡洛任务成功率为 50%。","2 次蒙特卡洛任务成功率为 60%。"):
        save(ws,"paper/main.md",bad)
        assert issues(ws)=={"mission_proof_missing"}
    save(ws,"paper/main.md","2 次蒙特卡洛任务成功率为 50%。")
    assert not issues(ws)


def test_scoped_empirical_claims_must_use_the_right_question_and_the_right_rate(ws):
    save(ws,"data/native.json",LOG)
    assert register(ws,"official","data/native.json")["ok"]
    for text in ("第一问正式测试成功率为 95%。","问题二正式测试成功率为 50%。"):
        save(ws,"paper/main.md",text)
        assert issues(ws)=={"official_proof_missing"}
    save(ws,"paper/main.md","第一问正式测试成功率为 50%。\n12,288 次 Sobol 与 2 次MC任务成功率达50%，对比基线为80%。")
    assert not issues(ws)
    save(ws,"paper/main.md","12,288 次 Sobol 与 2 次MC任务成功率达80%，对比基线为50%。")
    assert issues(ws)=={"mission_proof_missing"}


def test_lp_counterexample_does_not_reject_ties_or_other_problems(ws):
    save(ws,"results/lp.json",dict(kind="optimization",sense="min",x=[1,0],c=[1,1],objective=1,
        alternative_x=[0,1],bounds=[[0,None],[0,None]],constraints=[{"a":[1,1],"op":"=","b":1}]))
    assert evidence.run(ws,"verify",dict(id="lp",path="results/lp.json",subproblem="q2"))["ok"]
    save(ws,"paper/main.md","第二问LP全局唯一最优。")
    assert issues(ws)=={"optimality_counterexample"}
    save(ws,"paper/main.md","第二问LP有全局最优解，不能保证唯一最优。")
    assert not issues(ws)
    save(ws,"paper/main.md","第一问LP有唯一最优解。")
    assert not issues(ws)


def test_finite_grid_is_not_a_continuous_coverage_argument(ws):
    save(ws,"paper/main.md","仅在离散网格点验证了覆盖，不能证明连续区域零盲区。")
    assert not issues(ws)
    save(ws,"paper/main.md","有限网格穷举证明连续区域零盲区。")
    assert issues(ws)=={"continuum_proof_missing"}
    save(ws,"results/coverage.json",evidence.run(ws,"help")["verification_inputs"]["rectangle_coverage"])
    assert evidence.run(ws,"verify",dict(id="cover",path="results/coverage.json",subproblem="q2"))["ok"]
    save(ws,"paper/main.md","第二问在网格穷举证明连续区域零盲区，具体见凸圆盘包含各网格单元的证书。")
    assert not issues(ws)


def test_compare_code_with_manuscript_even_without_project_facts(ws):
    save(ws,"code/params.py","Q4_D_T = 3850.0")
    save(ws,"paper/main.md",r"$D_4(C,T)=1.9\times10^{-3}\exp\left(-\frac{0.52}{C}-\frac{4020}{T+273.15}\right)$")
    assert issues(ws)=={"formula_constant_conflict"}
    save(ws,"code/params.py","# Q4_D_T = 3850.0")
    assert not issues(ws)


def test_paired_forecast_checks_actual_release_times(ws):
    example = evidence.run(ws,"help")["verification_inputs"]["paired_forecast"]
    example["feature_available_at"]={"report":[1,2,6,4]}
    sample = domain_checks.check(example)
    assert not sample["ok"] and sample["availability_conflicts"]=={"report":[2]}


def test_mixed_native_logs_must_not_silently_count_the_unparsed_file(ws):
    save(ws,"data/a.json",LOG[:1])
    save(ws,"data/b.evt","unknown native format")
    result = register(ws,"official","data/a.json","data/b.evt")
    assert result["ok"], result
    details = result["record"]["details"]
    assert details["matched_episodes"]==1 and details["manual_logs"]==["data/b.evt"]
    assert details["log_review"]=="manual_required"
