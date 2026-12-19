"""Counterexamples use small independent fixtures, never contest workspaces."""
import math

import pytest

from mathagent_kit import domain_checks, dynamics


def sample(kind):
    return dynamics.examples()[kind]


def check(data):
    return domain_checks.check(data)


def test_weighted_calibration_and_unseen_error():
    p = sample("inverse_fit")
    result = check(p)
    assert result["ok"] and result["sensitivity_rank"]==2
    assert result["estimates"]==pytest.approx({"a":4, "k":math.log(2)})
    assert 1<=result["scaled_fisher_condition"]<10
    p["observations"][-1]["y"] = 200
    failed = check(p)
    assert not failed["ok"] and failed["holdout_rmse"]>100
    assert failed["worst_holdout_index"]==5
    assert failed["estimates"]==result["estimates"]


def test_nonidentifiable_parameters_with_perfect_predictions():
    p = sample("inverse_fit")
    p["formula"] = "a*k*t"
    for i,row in enumerate(p["observations"]):
        row["y"] = 1.5*i
    result = check(p)
    assert result["holdout_rmse"]<1e-6
    assert not result["ok"] and result["scaled_fisher_condition"] is None
    assert result["sensitivity_rank"]==1


def test_identical_condition_number_does_not_mean_equal_precision():
    p = sample("inverse_fit")
    base = check(p)
    for row in p["observations"]:
        row["sigma"]=1000
    weak = check(p)
    assert not weak["ok"] and weak["weak_parameters"]
    assert weak["sensitivity_rank"]==2
    assert weak["scaled_fisher_condition"]==pytest.approx(base["scaled_fisher_condition"],rel=.1)


def test_bad_calibration_inputs_fail_without_running_project_code(tmp_path):
    p = sample("inverse_fit")
    for bad in (dict(fit_count=6), dict(formula=f"open({str(tmp_path/'flag')!r},'w')"),
                dict(fit_count=2), dict(bounds={"a":[0,1],"k":[1,2]})):
        with pytest.raises(ValueError):
            check(dict(p,**bad))
    assert not (tmp_path/"flag").exists()
    p["observations"][0]["inputs"]["a"] = 9
    with pytest.raises(ValueError):
        check(p)


def test_mesh_motion_and_global_cancellation():
    p = sample("moving_balance")
    assert check(p)["ok"]
    p["eulerian_flux"][1][1] = 0
    result = check(p)
    assert not result["ok"] and result["worst_interval"]==1
    assert result["drift"]==pytest.approx(0)
    assert result["max_cell_error"]==pytest.approx(1/3)


@pytest.mark.parametrize("d", [1,2,3])
def test_uniform_field_preserved_on_nonuniform_moving_grid(d):
    # Constant Eulerian density, no material transport. Cells move through the material.
    p = dict(kind="moving_balance", dimension=d, time=[0,.5,3],
             faces=[[0,1,3],[0,.9,2.9],[0,.8,2.2]], density=[[2,2]]*3,
             face_density=[[2,2,2]]*2, eulerian_flux=[[0,0,0]]*2, source=[[0,0]]*2)
    assert check(p)["ok"]
    p["face_density"]=[[0,0,0]]*2
    assert not check(p)["ok"]
    p["faces"][0][1] = 4
    with pytest.raises(ValueError):
        check(p)


def test_time_integral_and_local_sources():
    p = dict(kind="moving_balance", dimension=1,time=[0,2], faces=[[0,1],[0,1]],
             density=[[1],[4]],face_density=[[1,1]], eulerian_flux=[[1,0]],source=[[1]])
    assert check(p)["ok"]
    assert not check(dict(p,time=[0,1]))["ok"]


def test_task_success_needs_every_target_by_deadline():
    p = sample("mission_replay")
    result = check(p)
    assert result["ok"] and result["source"]=="local" and result["slowest_success"]==8
    assert result["misses"]==[{"case_id":"s2","unfinished":["b"]}]
    assert not check(dict(p,reported_rate=1))["ok"]
    assert not check(dict(p,deadline=7.9))["ok"]
    assert not check(dict(p,max_speed=.999))["ok"]
    with pytest.raises(ValueError):
        check(dict(p,episodes=p["episodes"][:1], reported_rate=1))
    p["episodes"][0]["events"].pop()
    assert check(p)["success_rate"]==0


def test_detection_and_action_have_separate_geometries():
    p = sample("mission_replay")
    ep = p["episodes"][0]
    ep["targets"]["a"].update(heading_deg=0,half_angle_deg=89)
    assert not check(p)["ok"]
    ep["targets"]["a"]["heading_deg"] = -179
    assert check(p)["ok"]
    ep["events"][0]["decided_at"] = 1
    assert check(p)["violations"]==[["s1","event_time"]]


@pytest.mark.parametrize("field,value,violation", [
    ("soc_start",2,"reset"), ("soc_end",1,"state_equation"), ("grid",2,"balance"),
    ("charge",.01,"simultaneous"), ("available_until",25,"future_input"),
    ("cost",18,"step_cost"), ("demand",-1,"negative_power")])
def test_storage_rejects_bad_schedule(field,value,violation):
    p = sample("storage_dispatch")
    p["steps"][1][field]=value
    result=check(p)
    assert not result["ok"] and result["violations"][violation]["tick"]==24


def test_storage_two_stage_and_cost_reconciliation():
    p = sample("storage_dispatch")
    result=check(p)
    assert result["ok"] and result["external_cost"]==pytest.approx(4.19)
    assert result["throughput_cost"]==pytest.approx(.181)
    assert not check(dict(p,reported_cost=4.19))["ok"]
    assert not check(dict(p,terminal_soc=3))["ok"]
    assert not check(dict(p,max_import=1))["ok"]
    for row in p["steps"]:
        row.update(commitment=1, contract_price=.8, committed_at=22,commitment_available_until=21)
    with pytest.raises(ValueError):
        check(p)
    # First interval buys 1 above commitment, second exports 0.27 below commitment.
    p.update(settlement="two_stage", reported_cost=2*.8+1-.27*.4+.181)
    assert check(p)["ok"]
    p["steps"][0]["commitment_available_until"]=23
    assert not check(p)["ok"]


def test_slicing_and_replication_never_replace_continuous_storage():
    p = sample("storage_dispatch")
    with pytest.raises(ValueError):
        check(dict(p,expected_steps=100))
    p["steps"][1]["tick"]=23
    with pytest.raises(ValueError):
        check(p)
    p["steps"][1]["tick"]=24
    p["steps"][1]["soc_start"] = float("nan")
    with pytest.raises(ValueError):
        check(p)


def multi_case():
    from copy import deepcopy
    base = sample("storage_dispatch")
    steps = base.pop("steps")
    steps[0]["information"] = {"actual":[1,23]}
    steps[1]["information"] = {"actual":[1.54,24]}
    scenario = {"steps":steps,"reported_cost":base.pop("reported_cost")}
    base.update(scenarios={"left":scenario,"right":deepcopy(scenario)},alpha=.25)
    return base


def test_nonanticipativity_by_observed_prefix_and_empirical_cvar():
    p = multi_case()
    other = p["scenarios"]["right"]
    other["steps"][0].update(charge=0, grid=1, soc_end=2)
    other["steps"][1].update(discharge=0, grid=1.54, soc_start=2)
    other["reported_cost"] = 1+1.54*3
    bad=check(p)
    assert not bad["ok"] and not bad["invalid_cases"]
    assert bad["first_conflict"]["tick"]==23
    assert bad["nonanticipativity_conflicts"]==2
    # A later observation cannot justify different decisions already taken.
    other["steps"][1]["information"]["actual"][0] = 1.55
    assert check(p)["nonanticipativity_conflicts"]==1
    other["steps"][1]["information"]["actual"][0] = 1.54
    other["steps"][0]["information"]["actual"][0] = .9
    result=check(p)
    assert result["ok"] and result["worst_case"]=="right"
    assert result["mean_cost"]==pytest.approx((5.62+4.371)/2)
    assert result["empirical_cvar"]==pytest.approx((5.62+.5*4.371)/1.5)
    assert check(dict(p,alpha=.95))["empirical_cvar"]==pytest.approx(5.62)
    other["steps"][0]["information"]["actual"][1] = 24
    with pytest.raises(ValueError):
        check(p)


def test_commitment_must_be_based_on_information_at_signing():
    p=multi_case()
    p["settlement"]="two_stage"
    for name, row in p["scenarios"].items():
        for step in row["steps"]:
            step.update(commitment=0,contract_price=step["buy"],committed_at=22,
                        commitment_available_until=22)
    other = p["scenarios"]["right"]["steps"]
    other[0]["information"]["actual"][0]=.8
    other[0]["commitment"]=1
    # Both retain the same actual cost. The sole violation is the early commitment.
    result=check(p)
    assert not result["ok"] and not result["invalid_cases"]
    assert result["first_conflict"]["control"]=="commitment"
    other[0]["committed_at"]=23
    with pytest.raises(ValueError):
        check(p)
    for name, row in p["scenarios"].items():
        row["steps"][0]["committed_at"]=23
    assert check(p)["ok"]
