"""Cross-artifact scientific checks never execute the program being reviewed."""
import json
import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import science_audit as science


def write(ws, name, text):
    p = ws/name
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf8")


def project(ws, code, paper, result=None):
    write(ws, "code/run.py", code)
    write(ws, "paper/main.md", paper)
    if result:
        write(ws, "results/sensitivity.json", result)
    return science.audit(ws)


def codes(report):
    return {row["code"] for row in report["findings"]}


BLEND = """
def propose(t):
    actual_rem = obs[t:]
    forecast = .9 * prior + .1 * actual_rem
    return plan(forecast)
"""

SCALE = """
sample_dates = [2, 5, 8]
sample = [lookup(day) for day in sample_dates]
def annual(x):
    total = 0
    for day in sample:
        total += run(x, day, initial_state=4)
    avg = total / len(sample)
    return 30 * avg, True
monte_carlo(annual, n_samples=50)
"""

PROXY = """
def elapsed(x):
    return 300 + x * x

def assess(x):
    good = x > 4
    return elapsed(x), bool(good)

monte_carlo(assess, n_samples=40)
"""


def test_future_slice_blended_into_control(tmp_path):
    write(tmp_path,"paper/main.tex", r"\input{sections/results}")
    write(tmp_path,"paper/sections/results.tex","% 标题\n完美因果预测。")
    write(tmp_path,"code/run.py",BLEND + "\nraise RuntimeError('MUST NOT BE EXECUTED')")
    result = science.audit(tmp_path)
    assert not result["ok"] and codes(result) == {"forecast_truth_blend"}
    row = result["findings"][0]
    assert row["line"] == 2 and row["truth_weight"] == .1
    assert [ref["line"] for ref in row["evidence"]] == [3,4,5]


@pytest.mark.parametrize("source,paper", [
    (BLEND, "该结果为理想化情景，并非因果预测。"),
    (BLEND, "# 附录\n完美因果预测。"),
    (BLEND.replace("[t:]","[:t]"), "严格因果预测。"),
    (BLEND.replace("+ .1", "- .1"), "严格因果预测。"),
    (BLEND.replace("forecast","error"), "严格因果预测。"),
    (BLEND, "~~~\n完美因果预测。\n~~~"),
])
def test_no_overreach(tmp_path, source, paper):
    assert project(tmp_path,source,paper)["findings"] == []


def test_representative_sample_conflicts_with_full_horizon(tmp_path):
    r = project(tmp_path,SCALE,"50 次全周期蒙特卡洛试验。",{"mc":{"n_samples":50}})
    assert not r["ok"] and codes(r)=={"period_extrapolation"}
    assert r["findings"][0]["state_reset"] and r["findings"][0]["sample_count"] == 3
    r = project(tmp_path,SCALE,"50 次等效全周期蒙特卡洛采用代表日外推。",{"mc":{"n_samples":50}})
    assert r["findings"] == []


def test_proxy_reproduces_specific_claimed_success_rate(tmp_path):
    res = {"mc":{"n_samples":40,"feasibility_rate":.775}}
    claim = "40 样本随机仿真验证任务成功率达 77.5%。"
    report = project(tmp_path,PROXY,claim,res)
    assert not report["ok"] and codes(report)=={"proxy_success_rate"}
    assert not project(tmp_path,PROXY,"仅报告代理公式评估的任务成功率，40 样本随机仿真为 77.5%。",res)["findings"]
    assert project(tmp_path,PROXY.replace("300 + x * x","simulate(x)"), claim, res)["ok"]
    assert project(tmp_path,PROXY,claim.replace("77.5","60"),res)["ok"]


def test_structural_clues_alone_require_human_review(tmp_path):
    code = """
def advect(u, i):
    if u[i] >= 0:
        c[i] -= u[i] / h
        l[i-1] += u[i] / h
def verify_coverage():
    a = np.linspace(0, 1, 16)
    LocalSimServer()
    linprog(c)
"""
    report = project(tmp_path,code,"二阶迎风。网格穷举证明任意位置覆盖。线性规划解全局唯一最优。本地仿真。\n正式测试成绩如下。")
    assert report["ok"]
    assert codes(report)=={"upwind_stencil","grid_extrapolation","lp_uniqueness","official_test_scope"}
    assert next(r for r in report["findings"] if r["code"]=="official_test_scope")["local_disclosed"]


def test_check_running_records_without_paper(tmp_path):
    trace = science.guide()["example"]
    write(tmp_path,science.TRACE_FILE,trace)
    assert science.audit(tmp_path)["ok"]
    trace["decisions"][0]["latest_available_at"] += 2
    trace["trajectories"][0]["steps"][1]["start"] = 111
    trace["trajectories"][0]["expected_steps"] += 5
    write(tmp_path,science.TRACE_FILE,trace)
    report = science.audit(tmp_path)
    assert not report["ok"]
    assert codes(report)=={"future_input","state_discontinuity","incomplete_trajectory"}


def test_untrusted_links_or_invalid_logs_fail_closed(tmp_path):
    write(tmp_path,"paper/main.tex",r"\input{../old}")
    assert not science.audit(tmp_path)["ok"]
    write(tmp_path,"paper/main.tex","")
    write(tmp_path,science.TRACE_FILE,{"decisions":[{"run_id":"sim","decision_at":True,"latest_available_at":3}]})
    assert not science.audit(tmp_path)["ok"]
