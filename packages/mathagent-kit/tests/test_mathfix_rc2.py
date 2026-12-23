"""Synthetic regressions for the mathematical, source and sensitivity audits."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pytest

from kit_test_support import KIT_ROOT

for root in (KIT_ROOT / "vendor", KIT_ROOT / "vendor/shared-scripts"):
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

import claim_code_check as claims
import facts_audit as facts
import math_sanity_check as sanity
import model_risk_probe as risks
from algorithms import monte_carlo_robustness, oat_tornado_analysis, sobol_saltelli_indices


def write(ws, name, obj):
    path = ws / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")
    return path


def test_equation_shapes_and_physical_dimensions():
    units = {"power": "W", "energy": "kWh", "time": "s", "height": "m",
             "speed": "km/h", "force": "N", "mass": "kg", "area": "m²"}
    eqs = [{"lhs": "energy", "rhs": "power * time"}, {"expr": "height == speed * time"},
           {"equation": "energy = force * height"}, "area = height ^ 2",
           "0 <= height <= sqrt(area)", "mass * height / time^2 == force",
           {"expression": "z = power / area", "units": {"z": "kg / (s^3)"}}]
    assert not sanity.check_equation_dimensions(eqs, units)
    assert sanity.parse_unit_expr("kW*h") == sanity.parse_unit_expr("kWh")
    assert sanity.parse_unit_expr("J/s") == sanity.parse_unit_expr("W")
    assert sanity.parse_unit_expr("kg / m / s^2") == sanity.parse_unit_expr("Pa")
    assert sanity.parse_unit_expr("元") != sanity.parse_unit_expr("万元")
    invalid = [{"id": "no expression"}, "speed = height", "height = height + time - time",
               "log(area)", "time + missing", "power <= area", "area = 5"]
    assert len(sanity.check_equation_dimensions(invalid, units)) == len(invalid)


def test_formula_text_cannot_execute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bad = ["__import__('pathlib').Path('unexpected').touch()"]
    assert sanity.check_equation_dimensions(bad, {})
    assert not (tmp_path / "unexpected").exists()


def test_results_contract_before_and_after_solving(tmp_path, monkeypatch):
    write(tmp_path, "MATH_SANITY_SPEC.json", {"invariants": [
        {"kind": "sum_to", "key": "q1.weights", "target": 1, "tol": 0},
        {"kind": "conservation", "lhs_keys": ["q1.weights"], "rhs_keys": ["q2.total"]},
        {"kind": "bounds", "key": "q1.weights.0", "min": 0, "max": 1},
    ]})
    planning = sanity.run_math_sanity(tmp_path)
    assert planning["status"] == "pending" and planning["invariants_checked"] == 0
    assert len(sanity.run_math_sanity(tmp_path, require_results=True)["invariant_violations"]) == 3
    write(tmp_path, "results/q1.json", {"weights": [.25, .75]})
    assert sanity.run_math_sanity(tmp_path)["status"] == "fail"
    write(tmp_path, "results/q2.json", {"total": 1, "example": 12.3482})
    assert sanity.main([str(tmp_path), "--require-results"]) == 0
    monkeypatch.chdir(tmp_path)
    assert 12.3482 in facts._load_results_sources()[1]
    write(tmp_path, "results/q1.json", {"weights": [.25, .750001]})
    assert sanity.main([str(tmp_path), "--require-results"]) == 1


@pytest.mark.parametrize("spec", ["{", [], {}, {"invariants": ["wrong shape"]},
                                  {"invariants": [{"kind": "unknown"}]},
                                  {"invariants": [{"kind": "bounds", "key": "v", "max": 0}]}])
def test_invalid_specs_and_nan_never_pass(tmp_path, spec):
    write(tmp_path, "MATH_SANITY_SPEC.json", spec)
    write(tmp_path, "results.json", {"v": float("nan")})
    assert sanity.main([str(tmp_path)]) == 1


def test_results_do_not_guess_across_questions(tmp_path):
    write(tmp_path, "figures/all_results.json", {"score": 1})
    write(tmp_path, "results/q1.json", {"score": 3})
    assert sanity._load_workspace_results(tmp_path)["score"] == 3
    write(tmp_path, "results/q2.json", {"score": 5})
    result = sanity._load_workspace_results(tmp_path)
    assert "score" not in result and result["q1"]["score"] == 3


def test_numeric_audit_ignores_labels_dates_and_comments(tmp_path):
    write(tmp_path, "code/task.py",
          '"""1215 rows"""\nimport datetime\nstart = datetime.date(2023, 11, 14)\n'
          'labels = ["8:00-17:00", "123.45"]  # 9876\nx = -27.2\ny = 1_235.75  # 11\n')
    messages = facts.audit_code_against_facts({"value": -27.2}, tmp_path / "code")
    assert len(messages) == 1 and "task.py:6" in messages[0] and "1235.75" in messages[0]
    write(tmp_path, "figures/chart.py", '"""[7, 8, 9]"""\nplt.plot(x)  # json.load(f)\n')
    assert not facts.audit_figure_scripts(tmp_path / "figures")
    assert facts.audit_figure_data_source(tmp_path / "figures")


def test_binary_sources_keep_hash_and_use_correct_reader(tmp_path, monkeypatch):
    import openpyxl
    monkeypatch.chdir(tmp_path)
    text = write(tmp_path, "data/input.txt", "sample: 1234\n")
    pdf = tmp_path / "data/input.pdf"
    pdf.write_bytes(b"%PDF-\xff\x00")
    sheet = tmp_path / "data/table.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.append([7321])
    workbook.save(sheet)
    workbook.close()
    sources = [{"path": str(p), "sha256": facts.compute_source_hash(p)} for p in [pdf, sheet, text]]
    data = {"_meta": {"source_files": sources}, "sample": 1234, "entry": {"value": 7321, "source": "table.xlsx"}}
    monkeypatch.setattr(facts, "_pdf_text_layer_text", lambda p: "sample" if p else "")
    real_read = Path.read_text

    def check_read(self, *args, **kwargs):
        assert self.suffix not in {".xlsx", ".pdf"}
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", check_read)
    assert not facts.audit_facts_against_ocr(data, stage="prob")
    assert "sample" in facts._verified_source_texts(data)
    pdf.write_bytes(b"changed")
    assert any("sha256" in item and item.startswith("⛔") for item in facts.audit_facts_against_ocr(data, "modeling"))


def test_params_requirement_is_visible_before_code(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    write(tmp_path, "PROBLEM_FACTS.json", {"sample": 7733})
    facts.run_audit("modeling")
    assert "code/params.py" in capsys.readouterr().out
    assert facts.audit_params_py_enforced()
    write(tmp_path, "code/params.py", "N = 7733")
    write(tmp_path, "code/task.py", "# import params")
    assert facts.audit_params_py_enforced()
    write(tmp_path, "code/task.py", "from .params import N")
    assert not facts.audit_params_py_enforced()


def test_rejected_and_active_methods_are_distinct(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["claim_code_check", "--strict"])
    write(tmp_path, "code/model.py", 'x = "GRB.INTEGER"  # LpInteger\n')
    write(tmp_path, "paper/main.tex", r"只使用 LP，避免引入 0-1 整数变量或 MILP。We do not use a Monte Carlo method.")
    assert claims.main() == 0
    write(tmp_path, "paper/main.tex", "未采用模拟，但采用MILP求解。")
    assert claims.main() == 1
    write(tmp_path, "code/model.py", "v = Variable(cat='Binary')\n")
    assert claims.main() == 0
    write(tmp_path, "paper/main.tex", "采用 Monte Carlo 而非 MILP。")
    assert claims.main() == 1


def test_risk_probe_negation_in_both_directions(tmp_path):
    write(tmp_path, "DATA_PROFILE.json", {"n_rows": 24})
    write(tmp_path, "MODELING_REPORT.md", "LSTM 未被采用，不使用神经网络。未做灵敏度分析。")
    res = risks.probe_workspace_risks(tmp_path, write_report=False)
    assert res["ok"] and any(x["code"] == "missing_sensitivity_plan" for x in res["risks"])
    write(tmp_path, "MODELING_REPORT.md", "采用LSTM进行预测，不用传统模型。50,000 variables MILP。")
    res = risks.probe_workspace_risks(tmp_path, write_report=False)
    assert res["high_risk_count"] == 2


def test_oat_requires_actual_perturbations_and_keeps_units():
    with pytest.raises(ValueError, match="abs_delta"):
        oat_tornado_analysis(lambda p: p["x"], {"x": 0})
    oat = oat_tornado_analysis(lambda p: 3 * p["x"] + p["y"], {"x": 0, "y": 0},
                               bounds={"x": (0, 1)}, abs_delta={"y": .25})
    switch, offset = oat["ranked_parameters"]
    assert switch["swing_abs"] == 3 and offset["swing_abs"] == .5
    assert switch["delta_high_pct"] is None and switch["delta_high_abs"] == 3
    negative = oat_tornado_analysis(lambda p: p["x"], {"x": -10})["ranked_parameters"][0]
    assert negative["value_low"] < -10 < negative["value_high"]


def test_explicit_distribution_and_legacy_warning():
    spec = {"x": {"dist": "uniform", "low": -5, "high": -2},
            "y": {"dist": "normal", "mean": 1, "std": .1}}
    result = monte_carlo_robustness(lambda p: (p["y"], -5 <= p["x"] <= -2), spec)
    assert result["feasibility_rate"] == 1 and abs(result["mean"] - 1) < .05
    with pytest.warns(FutureWarning, match="normal"):
        legacy = monte_carlo_robustness(lambda p: p["y"], {"y": (1, .1)})
    assert legacy == monte_carlo_robustness(lambda p: p["y"], {"y": spec["y"]})
    for bad in [{"dist": "normal", "mean": 1, "std": -1},
                {"dist": "uniform", "low": 1, "high": 0}, {"low": 1, "high": 2}]:
        with pytest.raises(ValueError):
            monte_carlo_robustness(lambda p: p["x"], {"x": bad})
    with pytest.raises(ValueError):
        sobol_saltelli_indices(lambda x: np.array([0]), ["x"], [(0, 1)])
    with pytest.raises(ValueError, match="real"):
        monte_carlo_robustness(lambda p: np.complex128(1j), spec)


def test_honesty_uses_same_axes_and_current_function(tmp_path):
    import honesty_code_check as honesty

    script = write(tmp_path, "code/gen_fig_all.py", """
def draw_a(ax):
    ax.bar(x, y)
    ax.set_ylim(0, 12)
def draw_b(ax):
    ax.scatter(x, y)
    ax.set_ylim(.85, 1)
fig, axes = plt.subplots(1, 2)
axes[0].barh(x, y)
axes[1].set_xlim(15, 45)
fig, ax = plt.subplots()
ax.bar(x, y)
fig, ax = plt.subplots()
ax.set_ylim(12, 45)
plt.figure()
plt.bar(x, y)
plt.figure()
plt.ylim(17, 42)
""")
    assert honesty.inspect_script(script) == []


def test_honesty_catches_real_local_violations(tmp_path):
    import honesty_code_check as honesty

    script = write(tmp_path, "gen_fig.py", """note = 'allow_nonzero_bar_baseline'
axes[0].bar(x, y)
axes[1].barh(x, y)
axes[0].set_ylim(bottom=.3)
axes[1].set_xlim((.1, 1))
plt.figure()
plt.bar(x, y)
plt.ylim(3, 12)
df.fillna(value=0)
""")
    actual = {(f["rule"], f["line"]) for f in honesty.inspect_script(script)}
    assert actual == {("bar_nonzero_baseline", 4), ("barh_nonzero_baseline", 5),
                      ("bar_nonzero_baseline", 8), ("silent_missing_as_zero", 9)}


def test_submission_empty_columns_keep_individual_rules(tmp_path, capsys):
    import submission_check as submission

    row = {"id": "out", "raw_quote": "请提交计算结果", "format": "csv", "columns": [],
           "path": "submission/output.csv", "value_rules": {"value": {"type": "number"}}}
    write(tmp_path, "SUBMISSION_SPEC.json", {"schema": 1, "result_files": [row]})
    assert submission.main(["spec", "--root", str(tmp_path)]) == 0
    assert "非空字符串列表" not in capsys.readouterr().out
    write(tmp_path, row["path"], "any,value\n1,2.3\n")
    assert not submission.check_result_file(tmp_path, row)[0]
    write(tmp_path, row["path"], "any,other\n1,2.3\n")
    assert "value_rules" in submission.check_result_file(tmp_path, row)[0][0]
    bad = dict(row, columns=[""])
    assert submission.validate_spec(tmp_path, {"schema": 1, "result_files": [bad]})[0]


def test_delivery_audit_binary_files_and_unreadable_disclosure(tmp_path):
    import delivery_audit as delivery
    import submission_check as submission

    for name, content in [("out.pdf", b"%PDF-\x00\xfa"), ("out.xlsx", b"PK\x03\x04\xff")]:
        path = tmp_path / name
        path.write_bytes(content)
        assert delivery._read(path) == ""
        with pytest.raises(submission.SpecError, match="二进制"):
            submission.read_table(path, "csv")
    manifest = write(tmp_path, "DELIVERABLES.json", {"deliverables": ["out.pdf", {"path": "out.xlsx"}]})
    assert delivery._audit_deliverables(manifest) == ([], [])
    write(tmp_path, "code/solver.py", "subset = data.sample(n=100)")
    assert delivery._audit_sampling(tmp_path / "code", tmp_path / "out.pdf")[0]
    (tmp_path / "out.xlsx").write_bytes(b"")
    assert delivery._audit_deliverables(manifest)[0]
