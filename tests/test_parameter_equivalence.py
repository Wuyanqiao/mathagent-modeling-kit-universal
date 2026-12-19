import json
import math
from fractions import Fraction

import pytest

from mathagent_kit import domain_checks, dynamics, evidence, laboratory

structural = laboratory.function("identifiability.structural")
fit = laboratory.function("identifiability.bounded_fit")


def input_map():
    return laboratory.examples()["parameter_equivalence"]


def test_measurement_cost_repeat_and_prior():
    p = input_map()
    p["measurements"] += [{"name":"repeat","formula":"a*b","cost":0,"unit":{}},
                          {"name":"meter","formula":"b","cost":5,"unit":{}}]
    d = structural(**p,regularization="low a")
    assert d["design"]["cheapest"] == {"cost":"1","observations":["separate_a"]}
    assert d["design"]["menu"][1]["separates_witnesses"] == []
    assert d["witnesses"][0]["alternate"] == {"a":"1","b":"4"}
    assert not d["separate_estimates_proved"]
    stopped = fit(lambda _: pytest.fail("must be blocked"),[1],.1,p["parameters"],structural_check=d)
    assert stopped["status"] == "refit_combinations_or_change_experiment"


def test_nonlinear_constant_group_substitution():
    # Generic calibration of a detector with quadratic drift plus offset.
    units = {"z":{"V":1},"gain":{"V":-1},"drift":{"V":1},"offset":{"V":1}}
    params = {k: {"value":x,"bounds":[0,20]} for k,x in {"drift":3,"offset":10}.items()}
    f = structural([{"formula":"z+gain*drift**2+offset","unit":{"V":1}}], ["z"], params,
                   units=units,constants={"gain":.1},proposals=[{"drift":4}])
    assert f["witnesses"][0]["alternate"]["offset"] == "93/10"
    for proof in f["witnesses"]:
        d,c = map(Fraction,proof["alternate"].values())
        assert d*d/10 + c == Fraction(109,10)


def test_joint_output_removes_counterexample_but_no_global_claim():
    p = input_map()
    p["laws"].append(dict(formula="a*x",unit={}))
    result = structural(**p)
    assert result["status"] == "no_witness_found" and not result["separate_estimates_proved"]
    assert result["design"]["initial_rank"] == 2
    assert not domain_checks.check(dict(kind="parameter_equivalence",inputs=p,
                                        claim={"global_injectivity":True}))["ok"]


def test_sign_symmetry_full_rank():
    p = input_map()
    p["parameters"]["b"]["bounds"] = [-3,3]
    p["laws"] = [dict(formula="a+b**2*x",unit={})]
    p["proposals"] = []
    d = structural(**p)
    assert d["status"] == "structural_counterexample" and d["design"]["initial_rank"] == 2
    assert d["design"]["cheapest"] is None


@pytest.mark.parametrize("source",["eval('5')","a/b","abs(x)", "x**(3**20)", "x.real", "x**34", "a[0]", "1e333"])
def test_grammar(source):
    p=input_map()
    p["laws"][0]["formula"]=source
    with pytest.raises(ValueError):
        structural(**p)


def test_units_enforced():
    p=input_map()
    p["units"]["a"]={"s":1}
    with pytest.raises(ValueError,match="dimensions"):
        structural(**p)
    p["units"]["a"]={"°C":1}
    with pytest.raises(ValueError,match="absolute"):
        structural(**p)


def test_local_diagnostics_noise_and_convergence():
    pars={"u":{"value":2,"bounds":[0,4]}}
    f=lambda p:[t*p["u"] for t in range(4)]
    weak=fit(f,[0,1,2,3],200,pars,starts=2,profile_points=3)
    assert weak["status"]=="sample_resolution_insufficient"
    assert weak["weak_parameters"]==["u"] and weak["rank"]==1
    failed=fit(f,[0,1,2,3],.01,pars,starts=2,max_evaluations=1)
    assert failed["status"]=="solver_not_converged"
    good=fit(f,[0,1,2,3],.01,pars,starts=3,profile_points=5,regularization={"u":{"center":2,"scale":1}})
    assert good["status"]=="local_fit_only"
    assert good["estimate"]["u"]==pytest.approx(140002/140001)
    assert good["linearized_standard_errors"]["u"]==pytest.approx(.01/math.sqrt(14))
    assert min(s["delta_chi_square_vs_grid_min"] for s in good["profiles"]["u"])==0


def test_parameter_and_decision_claim_evidence(tmp_path):
    spec=tmp_path/".mh/writing_spec.json"
    spec.parent.mkdir()
    spec.write_text(json.dumps({"intake":{"confirmed":True}}))
    for kind,opts in laboratory.examples().items():
        if kind not in {"parameter_equivalence","decision_boundary"}:
            continue
        p=dict(kind=kind,inputs=opts)
        with pytest.raises(ValueError):
            domain_checks.check(p)
        if kind=="parameter_equivalence":
            p["claim"]={"global_injectivity":False}
        else:
            rows=laboratory.examine(p)["computed"]["scores"]
            opts["manuscript"]={r["label"]:r["display"] for r in rows}
            p["claim"]={"scope":"given_weights_and_objects","ranks":{r["label"]:r["rank"] for r in rows}}
            assert domain_checks.check(p)["ok"]
            opts["manuscript"]["A"]="0"
            assert not domain_checks.check(p)["ok"]
            opts["manuscript"]={r["label"]:r["display"] for r in rows}
        path=tmp_path/(kind+".json")
        path.write_text(json.dumps(p))
        rec=evidence.run(tmp_path,"verify",dict(id=kind,path=path.name,subproblem="q1"))
        assert rec["ok"],rec
    assert evidence.run(tmp_path,"audit")["ok"]
    path.write_text("{}")
    assert not evidence.run(tmp_path,"audit")["ok"]


def test_counterexample_in_original_inverse_route():
    p=dynamics.examples()["inverse_fit"]
    p["formula"]="a*k*t"
    for i,r in enumerate(p["observations"]):
        r["y"]=1.5*i
    data=domain_checks.check(p)
    assert data["predictions_meet_limit"] and not data["ok"]
    assert data["structural"]["status"]=="structural_counterexample"
