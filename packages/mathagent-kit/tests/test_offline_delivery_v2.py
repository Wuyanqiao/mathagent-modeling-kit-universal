"""A local prediction project, through every applicable task, without mocked gates."""
import json
import math
import pytest

from kit_test_support import make_confirmed_intake
from mathagent_kit import execution, experiments, workspace, evidence, runtime

MODEL = """from pathlib import Path
import csv, json
rows = list(csv.DictReader(Path('data/series.csv').open(encoding='utf8')))
y = [float(r['value']) for r in rows]
train = y[:5]
slope = (train[-1] - train[0]) / (len(train)-1)
pred = {'base': [train[-1]] * len(y[5:]),
        'trend': [train[-1] + slope * offset for offset in range(1, len(y)-4)]}
result = dict(train_ids=list(range(1,6)),test_ids=list(range(6,len(y)+1)),actual=y[5:],
              predictions=pred,chronological=True)
Path('results/predictions.json').write_text(json.dumps(result), encoding='utf8')
"""


@pytest.mark.parametrize("depth", ["balanced","advanced"])
def test_time_series_offline_delivery(tmp_path,depth):
    ws = tmp_path/"forecast"
    raw = ws/"data/series.csv"
    raw.parent.mkdir(parents=True)
    raw.write_text("time,value\n1,1\n2,3\n3,6\n4,6\n5,9\n6,12\n7,13\n8,14\n", encoding="utf8")
    options = dict(model_depth=depth,deliverables=["code"], decision_checkpoints="milestone_summary",
                   subagent_mode="off", run_mode="auto", validation_plan="cv_and_diagnostics",
                   risk_and_sanity="strict_both", baseline_strategy="strict_arena",
                   subproblem_plans={"q1":{"validation":"paired_forecast"}})
    intake = make_confirmed_intake(data_source="workspace_data", extra=options)
    start = workspace.init_workspace(ws, intake=intake, copy_utils=False)
    assert start["ok"], start.get("error")

    def write(name, text):
        path = ws/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(text if isinstance(text,str) else json.dumps(text),encoding="utf8")

    def claim(task, **extra):
        args = {"task":task,"owner":"offline"}
        res = execution.run(ws, "claim", {**args, **extra})
        assert res["ok"], (task,res)
        return dict(args, lease=res["lease"])

    def complete(ticket):
        result = execution.run(ws,"complete",ticket)
        assert result["ok"] and result["status"]=="done", (ticket["task"],result)

    t = claim("analysis")
    write("PROBLEM_ANALYSIS.md","# 问题 1\n根据前五个时刻预测后三个时刻的数值。")
    complete(t)
    t = claim("data")
    write("DATA_AUDIT.md","合成测试序列，共八期，时间递增，无缺失值。")
    complete(t)
    t = claim("modeling")
    if depth=="advanced":
        design={"q1":dict(question="趋势是否改善三期预测？",assumption="训练期斜率持续",
                         falsifier="若MAE改善不到1个单位保留末值预测",change="用首末斜率外推",
                         reference="训练期末值",reference_run="base",candidate="trend",
                         metric="mae",lower_is_better=True,minimum_gain=1,comparison="cmp1")}
        write("MODEL_DESIGN.json",design)
        assert evidence.run(ws,"design")["ok"]
    write("MODELING_REPORT.md","# 建模报告\n## 问题 1\n基线沿用训练集末值。改进模型按首末斜率外推，"
          "假设局部趋势持续。只用前五期估计斜率，用后三期的平均绝对误差比较。")
    complete(t)
    t = claim("solve", outputs=["code/problem1.py","results/predictions.json"], inputs=["data/series.csv"])
    write("code/problem1.py", MODEL)
    (ws/"results").mkdir(exist_ok=True)
    proc = runtime.run_python_script(ws/"code/problem1.py", [], cwd=ws, capture=True, timeout=25)
    assert proc.returncode == 0,proc.stderr
    data = json.loads((ws/"results/predictions.json").read_text())
    metrics = {key:sum(abs(a-b) for a,b in zip(data["actual"], vals))/len(vals)
               for key,vals in data["predictions"].items()}
    write("RESULTS.md",f"留出集 MAE，基准 {metrics['base']}，改进 {metrics['trend']}。")
    complete(t)
    t = claim("validation", outputs=["results/holdout.json"])
    paired = dict(kind="paired_forecast", decision_time=[5]*3, available_until=[5]*3,
                  target_time=data["test_ids"], actual=data["actual"],
                  last_observed=data["predictions"]["base"], baseline=data["predictions"]["base"],
                  predicted=data["predictions"]["trend"])
    params = dict(id="forecast", subproblem="q1", path="results/holdout.json",
                  inputs=["data/series.csv","results/predictions.json","code/problem1.py"])
    write("results/holdout.json", dict(paired, available_until=[5,6,5]))
    assert not evidence.run(ws, "verify", params)["ok"]
    write("results/holdout.json", paired)
    verified = evidence.run(ws, "verify", params)
    assert verified["ok"], verified
    trace = evidence.run(ws, "trace", {"id":"forecast"})["chain"]["forecast"]["details"]
    assert trace["mae"]["model"] == metrics["trend"] and trace["warnings"]
    assert math.isclose(metrics["trend"],2/3) and metrics["base"]==4
    write("results/validation.json",dict(diagnostics={"residuals":[1,0,-1]},cv={"holdout_mae":metrics}))
    complete(t)
    t = claim("sensitivity")
    write("results/sensitivity.json",{"not_applicable":"模型参数全部由观测决定，没有另设假设参数。"})
    complete(t)
    t = claim("code")
    for rid,role in (("base","baseline"),("trend","improved")):
        logged = experiments.log_experiment(ws,"q1",role,rid,{"mae":metrics[rid]},run_id=rid,
                                            code_file="code/problem1.py",data_file="data/series.csv")
        assert logged["ok"], logged
    cmp = evidence.run(ws,"compare",dict(id="cmp1",subproblem="q1",baseline="base",candidates=["trend"],
                                        metric="mae",lower_is_better=True,validation="results/predictions.json"))
    assert cmp["ok"],cmp
    complete(t)
    complete(claim("delivery"))
    audit = execution.run(ws,"audit")
    assert audit["ok"] and audit["finished"] and not audit["unmet"]
    assert "compile" not in audit["tasks"] and "figures" not in audit["tasks"]
    if depth=="advanced":
        verdict=evidence.run(ws,"design",{"final":True})
        assert verdict["ok"] and verdict["decisions"]["q1"]["meets_threshold"],verdict
        design["q1"]["minimum_gain"]=5
        write("MODEL_DESIGN.json",design)
        audit=execution.run(ws,"audit")
        assert not audit["ok"] and "modeling" in audit["unmet"] and "delivery" in audit["unmet"]
    raw.write_text(raw.read_text().replace("8,14","8,16"))
    changed = execution.run(ws,"audit")
    assert not changed["ok"] and "delivery" in changed["unmet"]
    assert "forecast" in changed["evidence"]["stale"]
