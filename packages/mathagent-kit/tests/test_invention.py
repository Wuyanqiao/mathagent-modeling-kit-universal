"""Independent checks of the identities that motivate bespoke visual arguments."""

import json
from itertools import combinations, product

import numpy as np
import pandas as pd
import pytest

from mathagent_kit import invention, lens


def inspect_table(values, *, profile=None, **brief):
    frame = lens.read_frame(pd.DataFrame(values))
    brief.setdefault("goal", "主动检查反例")
    proposal = lens.propose(frame, brief, data_profile=profile)
    untouched = frame.copy()
    before = json.dumps([brief, proposal])
    ideas = invention.discover(frame, brief, proposal)
    assert before == json.dumps([brief, proposal])
    pd.testing.assert_frame_equal(frame, untouched)
    json.dumps(ideas, allow_nan=False)
    for idea in ideas:
        assert all(idea.get(k) for k in ("id", "question", "evidence", "construction", "falsifier", "limits"))
    assert len({v["id"] for v in ideas}) == len(ideas) <= 3
    return {v["id"]: v["evidence"] for v in ideas}


def test_ratio_reconstruction_is_unit_invariant_and_counts_every_pair_once():
    rng = np.random.default_rng(8657)
    n = rng.integers(2, 27, 113)
    d = rng.integers(10, 38, len(n))
    expected = [0] * 4
    for i, j in combinations(range(len(d)), 2):
        if d[i] == d[j]:
            expected[3] += 1
            continue
        if d[i] > d[j]:
            i, j = j, i
        outcome = 0 if n[j] <= n[i] else 1 if n[j] * d[i] < n[i] * d[j] else 2
        expected[outcome] += 1
    for multiplier in (1, 100, 1000):
        table = {"D": d, "N": n, "R": multiplier * n / d}
        info = inspect_table(table, denominator="D", numerator="N", y="R")["ratio_geometry"]
        observed = [info[key] for key in (
            "numerator_not_higher", "higher_but_rate_lower", "rate_not_lower", "denominator_ties"
        )]
        assert observed == expected
        assert info["comparable"] == sum(observed[:3])


def test_ratio_refuses_zero_or_conflicting_amounts_and_handles_rounding_ties():
    data = {"base": [1, 2, 3, 4], "share": [2, 1, .5, .25], "amount": [2, 2, 1.5, 2]}
    args = dict(denominator="base", numerator="amount", y="share")
    check = inspect_table(data, **args)["ratio_check"]
    assert not check["scale_consistent"]
    data["base"][0] = 0
    assert inspect_table(data, **args)["ratio_check"]["nonpositive"] == 1
    data["base"] = [2 + 1e-12, 2, 3, 4]
    assert inspect_table(data, denominator="base", y="share")["ratio_geometry"]["denominator_ties"] == 1


def test_sparse_response_observations_never_bridge_a_missing_node_or_mixed_replicates():
    # At y=1 the only interior x is absent; at y=2 it is missing; at y=3 it disagrees.
    table = dict(a=[1, 3, 1, 2, 3, 1, 2, 2, 3],
                 b=[1, 1, 2, 2, 2, 3, 3, 3, 3],
                 c=[5, 6, 2, np.nan, 8, 9, 3, 6, 5])
    args = dict(x="a", y="b", response="c", threshold=5, threshold_source="外部限额", sense="<=")
    facts = inspect_table(table, **args)["response_boundary"]
    assert facts["unobserved"] == facts["incomplete_nodes"] == facts["mixed"] == 1
    assert facts["x_flips"] == 0 and facts["y_flips"] == 2
    assert facts["pass_all"] == 3 and facts["fail_all"] == 3
    assert facts["y_example"] == [
        dict(x=1, y=2, low=2, high=2),
        dict(x=1, y=3, low=9, high=9),
    ]
    assert not inspect_table(table, x="a", y="b", response="c")


def test_response_is_sparse_even_when_all_coordinates_differ():
    n = 16000
    table = dict(x=np.arange(n), y=np.arange(n)[::-1], v=np.arange(n))
    facts = inspect_table(table, x="x", y="y", response="v", threshold=3, threshold_source="任务",
                          sense=">=")["response_boundary"]
    assert facts["pass_all"] == n - 3 and facts["unobserved"] == n * (n - 1)
    assert facts["x_flips"] == facts["y_flips"] == 0


def test_four_corner_identity_survives_axis_exchange_and_row_permutation():
    nodes = list(product((2, 3, 8), (1, 5, 6)))
    table = pd.DataFrame([(u, v, u * v + v) for u, v in nodes], columns=["u", "v", "z"])
    for a, b in (("u", "v"), ("v", "u")):
        f = inspect_table(table.sample(frac=1, random_state=15), x=a, y=b, response="z")["interaction"]
        assert f["rectangles"] == 4 and f["contrast_range"] == [1, 20]


@pytest.mark.parametrize("dx,dy", list(product(["min", "max"], repeat=2)))
def test_linear_utility_exposes_unsupported_and_tie_only_points(dx, dy):
    # (3,6.25) is Pareto but below the chord. (1,3) is optimal ONLY at lambda=3.
    cost = np.array([0, 1, 2, 3, 4, 2, 1], float)
    gain = np.array([0, 3, 6, 6.25, 8, 6, 2], float)
    table = {"A": cost if dx == "min" else -cost, "B": gain if dy == "max" else -gain}
    args = dict(x="A", y="B", directions=[dx, dy])
    f = inspect_table(table, **args)["switch_cost"]
    assert f["pareto"] == 5
    assert f["unsupported"] == f["at_tie_only"] == 1
    assert f["penalty_range"] == [1., 3.]
    test = f["example"]
    scores = gain - test["penalty"] * cost
    for (x, y) in test["xy"]:
        assert scores.max() == y * f["sign"][1] - test["penalty"] * x * f["sign"][0]
    assert not inspect_table(table, **args, profile={"includes_infeasible": True})
    assert not inspect_table({**table, "feasible": [True] * 6 + [False]}, **args)


def test_covariance_decomposition_uses_common_scale_and_honors_screening():
    frame = dict(a=[0, 2, 1, 3, 4, 7, 10, 8, 9, 11, 13], b=[9, 7, 8, 6, 5, 14, 11, 13, 12, 10, 8],
                 label=["a"] * 5 + ["b"] * 6)
    for roles in ({}, dict(group="label"), dict(facet="label")):
        f = inspect_table(frame, x="a", y="b", **roles)["composition"]
        assert f["within_term"] < 0 < f["pooled_r"]
        assert f["common_x_span"] is None
        assert f["within_term"] + f["between_term"] == pytest.approx(np.corrcoef(frame["a"], frame["b"])[0, 1])
        assert f["screened"] == (0 if roles else 1)


def test_threshold_equality_missed_and_false_passes_are_distinct():
    values = dict(a=[2, 1, 2, 3, 0, 1], p=[2, 2, 1, 1, 2, 1])
    roles = dict(actual="a", predicted="p", threshold=2, threshold_source="验收标准", sense=">=")
    ideas = inspect_table(values, **roles)
    f = ideas["decision_errors"]
    assert f["false_pass"] == f["false_fail"] == 2
    assert f["both_pass"] == f["both_fail"] == 1
    assert ideas["error_balance"]["net"] == 0 and ideas["error_balance"]["gross"] == 6
    assert not inspect_table(values, **roles, units=dict(a="m", p="s"))
    single = inspect_table(values, y="a", threshold=2, threshold_source="约定", sense="<=")["margin"]
    assert single["at_limit"] == 2 and single["passed"] == 5


def test_weights_are_not_silently_dropped_for_other_designs():
    table = dict(w=[1, 2, 3, 4, 0], z=[6, 7, 8, 9, 10], a=[4, 4, 3, 2, 1])
    ideas = inspect_table(table, weight="w", x="a", y="z", directions=["min", "max"])
    assert list(ideas) == ["weight_shift"]
    f = ideas["weight_shift"]
    assert f["positive"] + f["negative"] == pytest.approx(f["shift"], abs=1e-12)
    assert f["shift"] == pytest.approx(np.average(table["z"], weights=table["w"]) - np.mean(table["z"]))


def test_regular_time_and_ordered_pairs_use_different_denominators():
    series = dict(t=[5, 4, 3, 2, 1], y=[8, 6, 7, 5, 8])
    facts = inspect_table(series, time="t", y="y")["turnover"]
    assert facts["observations"] == 5 and facts["n"] == 4
    assert facts["net"] == 0 and facts["gross"] == 8
    series["t"][0] = 9
    assert not inspect_table(series, time="t", y="y")
    paired = dict(person=[1, 2, 3, 4, 5, 1, 2, 3, 4], condition=["A"] * 5 + ["B"] * 4,
                  z=[6, 8, 9, 2, 4, 4, 8, 12, 1])
    facts = inspect_table(paired, pair="person", group="condition", order=["A", "B"], y="z")["pair_balance"]
    assert facts["n"] == 4 and facts["net"] == 0 and facts["gross"] == 6 and facts["incomplete"] == 1


def test_near_and_far_contrasts_are_exact_even_with_ties():
    table = dict(x=[1, 3, 2, 5, 5, 8, 6, 4, 1, 6, 1], y=[4, 3, 1, 5, 6, 7, 8, 1, 2, 3, 4])
    f = inspect_table(table, x="x", y="y")["scale_contrast"]
    for name in ["near", "far"]:
        diffs = [
            b - a for (i, a), (j, b) in combinations(sorted(zip(table["x"], table["y"])), 2)
            if i != j and (j-i > f["x_iqr"]) == (name == "far")
        ]
        assert f[name] == dict(n=len(diffs), up=sum(d > 0 for d in diffs), down=sum(d < 0 for d in diffs))
    assert not inspect_table(dict(a=[2] * 5), y="a")


def test_boundary_intervals_respect_endpoints_missingness_and_units():
    frame = dict(
        a=[1, 2, 3, 4, 5], b=[3, 6, 5, 5, 8], low=[1, 6, 5, 4, np.nan], high=[5, 7, 6, 5, 10]
    )
    roles = dict(x="a", y="b", lower="low", upper="high", interval_kind="实测极差", threshold=5,
                 threshold_source="题设")
    under = inspect_table(frame, sense="<=", **roles)["margin"]
    assert under["passed"] == 3 and under["n"] == 5
    assert under["intervals"] == dict(n=4, kind="实测极差", pass_all=2, fail_all=1, crosses=1, estimate_outside=0)
    above = inspect_table(frame, sense=">=", **roles)["margin"]["intervals"]
    assert above["pass_all"] == 2 and above["fail_all"] == 0 and above["crosses"] == 2
    assert "intervals" not in inspect_table(frame, units=dict(low="m", high="cm"), sense=">=", **roles)["margin"]


def test_all_cutpoints_ignore_zero_gaps_and_avoid_fabricating_a_switch():
    groups = ["A"] * 5 + ["B"] * 10
    # The groups have equal means but different tails.
    y = [0, 0, 5, 10, 10] + [5] * 10
    f = inspect_table(dict(groups=groups, y=y), y="y", group="groups")["crossing"]
    assert f["reversals"] == 1 and f["min_group_n"] == 5
    assert not inspect_table(dict(group=groups, y=[1] * 5 + [5] * 10), y="y", group="group")
