import json
import pytest

from mathagent_kit import delivery_code, execution_checks

def test_strict_sensitivity_requires_robustness_record(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "results/sensitivity.json").write_text(json.dumps({
        "oat": {"ranked_parameters": [{"parameter":"drift","base_value":1,
                                       "y_low":0.9,"y_high":1.1}]}
    }), encoding="utf8")
    with pytest.raises(ValueError, match="稳健性"):
        execution_checks._sensitivity(tmp_path, False, strict=True)
    (tmp_path / "results/sensitivity.json").write_text(json.dumps({
        "oat": {"ranked_parameters": [{"parameter":"drift","base_value":1,
                                       "y_low":0.9,"y_high":1.1}]},
        "robustness": {"kind":"leave_one_period","records":[{"period":"a"}]}
    }), encoding="utf8")
    assert execution_checks._sensitivity(tmp_path, False, strict=True)["tested"] == ["drift"]

def _bundle(tmp_path, scripts, inputs):
    (tmp_path / "code").mkdir()
    for name,text in scripts.items():
        (tmp_path / name).write_text(text, encoding="utf8")
    for name in inputs:
        p=tmp_path / name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text("{}",encoding="utf8")
    p={"scripts":list(scripts),"inputs":inputs,
       "expected":{"results/q1.json":{},"results/q2.json":{}}}
    for name in p["expected"]:
        (tmp_path/name).parent.mkdir(parents=True,exist_ok=True)
        (tmp_path/name).write_text("{}",encoding="utf8")
    return p

def test_clean_export_requires_runtime_inputs_and_order(tmp_path):
    scripts={"code/q1.py":"from pathlib import Path\nPath('results/q1.json').write_text('{}')",
             "code/q2.py":"from pathlib import Path\nPath('inputs/clock.json').read_text()\nPath('inputs/protocol.json').read_text()\nPath('results/q1.json').read_text()\nPath('results/q2.json').write_text('{}')"}
    p=_bundle(tmp_path,scripts,["data/monthly.csv","inputs/clock.json","inputs/protocol.json"])
    delivery_code._configuration(tmp_path,p)
    bad=dict(p,inputs=["data/monthly.csv"])
    with pytest.raises(ValueError, match="发布时钟"):
        delivery_code._configuration(tmp_path,bad)
    bad=dict(p,scripts=["code/q2.py"],inputs=["data/monthly.csv","inputs/clock.json","inputs/protocol.json"],
             expected={"results/q2.json":{}})
    with pytest.raises(ValueError, match="q1"):
        delivery_code._configuration(tmp_path,bad)
