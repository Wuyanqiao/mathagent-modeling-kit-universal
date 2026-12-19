"""Small constructed counterexamples for reference selection and optimization bounds."""
import itertools
import json
import math
from random import Random

import pytest

from mathagent_kit import baselines


def test_seasonal_weak_comparator_is_exposed_without_failing_audit():
    p = baselines.example()
    r = baselines.check(p)
    ev = r["evaluation"]
    c = ev["candidate"]
    assert r["ok"] and r["selected"] == "seasonal_drift"
    assert c["score"] == 1 < ev["scores"]["persistence"]
    assert c["gain"] == -1 and not c["better"] and not c["beats_all"]
    assert ev["selected_predictions"] == p["series"][24:]
    assert set(ev["scores"]) == {"persistence", "local_trend", "seasonal_naive", "rolling_median",
                                 "seasonal_drift", "holt", "ridge_ar2", "adaptive_bias"}
    assert c["worst_target"] == 24 and c["losses"] == 8
    json.dumps(r, allow_nan=False)


def test_selection_cannot_use_embargoed_labels_or_test_outcomes():
    p = dict(baselines.example(), horizon=3)
    del p["candidate"]
    head = dict(p, stage="select", series=p["series"][:22])
    freeze = baselines.check(head)
    assert freeze["evaluation"] is None
    assert freeze["calibration"]["embargoed_targets"] == [22, 23]
    assert freeze["calibration"]["last"] == 21
    a = baselines.check(dict(p, selection_id=freeze["selection_id"]))
    b = baselines.check(dict(p, series=p["series"][:22] + [41] * 10))
    assert freeze["selected"] == a["selected"] == b["selected"]
    assert freeze["selection_id"] == a["selection_id"] == b["selection_id"]
    assert freeze["calibration"] == a["calibration"] == b["calibration"]
    assert a["evaluation"]["selected_predictions"][0] == b["evaluation"]["selected_predictions"][0]
    assert a["evaluation"]["candidate"] is None
    assert b["evaluation"]["retrospective_best"] != b["selected"]
    assert b["evaluation"]["retrospective_gap"] > 0
    with pytest.raises(ValueError, match="selection_id"):
        baselines.check(dict(p, selection_id=freeze["selection_id"], metric="rmse"))
    with pytest.raises(ValueError, match="select"):
        baselines.check(dict(p, stage="select"))


@pytest.mark.parametrize("task", ["forecast", "inventory"])
def test_every_internal_reference_is_causal_even_when_h_exceeds_period(task):
    rng = Random(2026)
    y = [rng.random() * 25 for _ in range(60)]
    plan = (20, 4, 1) if task == "inventory" else None
    start, h, period = 18, 6, 4
    reference = baselines._references(y, start, h, period, plan)
    for t in range(start, len(y)):
        altered = y[:t-h+1] + [40.] * h
        result = baselines._references(altered, start, h, period, plan)
        for name, pred in reference.items():
            assert result[name][-1] == pred[t-start], (name, t)


def test_external_reference_is_replayed_and_competes_on_calibration_only():
    p = baselines.example()
    p["series"] = [1, 2, 31, 4, 3, 6, 15, 9, 0, 2, 0, 4] + [5] * 12 + [7] * 8
    p["references"] = {"target_level": dict(predictions=[5] * 20, available_until=[0] * 20)}
    p["candidate"] = dict(predictions=[6] * 7 + [4], available_until=[0] * 8)
    p["scenario_ids"] = ["normal"] * 7 + ["storm"]
    r = baselines.check(p)
    c = r["evaluation"]["candidate"]
    assert r["selected"] == "target_level" and r["calibration"]["scores"]["target_level"] == 0
    assert c["gain"] == .75 and c["better"] and not c["beats_all"]
    assert c["worst_target"] == 31 and c["worst_excess"] == 1
    assert c["wins"] == 7 and c["losses"] == 1
    assert c["worst_scenario"] == "storm"
    assert r["evaluation"]["scenarios"]["storm"]["gain"] == -1
    assert baselines.check(dict(p, metric="rmse"))["evaluation"]["candidate"]["score"] == math.sqrt(2)
    p["references"]["target_level"]["available_until"][3] = 1
    with pytest.raises(ValueError, match="selection_id"):
        baselines.check(dict(p, selection_id=r["selection_id"]))
    p["references"]["target_level"]["available_until"][3] = 15
    bad = baselines.check(p)
    assert not bad["ok"] and bad["invalid_targets"] == [15] and bad["selected"] is None


def test_reject_lookahead_in_fit_or_feature_and_exclude_overcapacity():
    p = baselines.guide()["inventory"]
    p["candidate"].update(fit_until=[0]*7 + [31], feature_available_at={"rain": [23, 25] + [0]*6})
    p["candidate"]["predictions"][3] = 31
    r = baselines.check(p)
    assert not r["ok"] and r["invalid_targets"] == [25, 27, 31]
    assert r["evaluation"]["candidate"] is None


def test_finite_capacity_newsvendor_replays_risk_and_separates_hindsight():
    p = baselines.guide()["inventory"]
    result = baselines.check(p)
    ev = result["evaluation"]
    assert result["ok"] and "critical_fractile" in ev["scores"]
    assert ev["candidate_risk"] == {"shortage_units": 14, "surplus_units": 6, "shortage_periods": 4}
    assert ev["candidate"]["score"] == (5 * 14 + 6) / 8
    assert ev["perfect_information_lower_bound"] == 5 * (2 + 3) / 8
    assert ev["perfect_information_lower_bound"] <= min(ev["scores"].values())
    assert "perfect_information_lower_bound" not in ev["scores"]
    assert max(ev["selected_predictions"]) <= p["capacity"]


@pytest.mark.parametrize("patch", [
    dict(candidate=dict(predictions=[1], available_until=[0])),
    dict(candidate=dict(predictions=[1]*8, available_until=[False]*8)),
    dict(series=[1]*31+[float("nan")]), dict(series=[10**500]*32), dict(horizon=True),
    dict(season=8), dict(metric="bogus"), dict(horizon=0), dict(test_start=13),
    dict(references={"holt": {}}), dict(stage="test"), dict(test_strat=14),
    dict(scenario_ids=["storm"]), dict(scenario_ids=["regular"] * 7 + [""]),
])
def test_invalid_preconditions_are_explicit(patch):
    with pytest.raises(ValueError):
        baselines.check(dict(baselines.example(), **patch))


def test_exact_reference_records_loss_and_does_not_score_infeasibility():
    p = baselines.guide()["knapsack"]
    r = baselines.check(p)
    ev = r["evaluation"]
    assert r["ok"] and r["selected"] == "exact_dp"
    assert ev["methods"]["density"]["value"] == 160
    assert ev["methods"]["exact_dp"]["items"] == ["B", "C"]
    assert ev["lower_bound"] == ev["upper_bound"] == 220 < ev["fractional_upper_floor"]
    assert ev["candidate"]["gain"] == -60 and ev["candidate"]["optimality_gap_upper"] == 60
    assert ev["optimal_value_certified"]
    infeasible = baselines.check(dict(p, candidate={"items": ["A", "B", "C"]}))
    assert not infeasible["ok"] and "gain" not in infeasible["evaluation"]["candidate"]
    for bad in (["A", "A"], ["x"]):
        with pytest.raises(ValueError):
            baselines.check(dict(p, candidate={"items": bad}))
    with pytest.raises(ValueError):
        baselines.check(dict(p, constraints=["forbid C"]))


def test_knapsack_reference_and_witness_against_independent_enumeration():
    rng = Random(195)
    for n in range(1, 10):
        for _ in range(8):
            items = [dict(id=str(i), weight=3*rng.randint(1, 20), value=rng.randint(0, 10)) for i in range(n)]
            capacity = rng.randint(1, 60)
            best = max(sum(r["value"] for r in subset)
                       for k in range(n+1) for subset in itertools.combinations(items, k)
                       if sum(r["weight"] for r in subset) <= capacity)
            result = baselines.check(dict(kind="baseline_arena", task="knapsack", items=items,
                                          capacity=capacity))
            ev = result["evaluation"]
            assert ev["methods"]["exact_dp"]["weight"] <= capacity
            assert ev["selected_score"] == best <= ev["fractional_upper_floor"]
            assert ev["lower_bound"] == ev["upper_bound"] == best


def test_large_instance_returns_honest_interval_instead_of_optimum_claim():
    p = baselines.guide()["knapsack"]
    p["capacity"] = 500001
    for row in p["items"]:
        row["weight"] *= 10000
    p["items"][0]["weight"] += 1
    p["candidate"]["items"] = ["B", "C"]
    r = baselines.check(p)
    ev = r["evaluation"]
    assert r["selected"] == "density" and ev["selected_score"] == 160
    assert ev["candidate"]["better"] and ev["candidate"]["gain"] == 60
    assert not ev["optimal_value_certified"] and ev["lower_bound"] == 220 < ev["upper_bound"]
    assert ev["candidate"]["optimality_gap_lower"] == 0
