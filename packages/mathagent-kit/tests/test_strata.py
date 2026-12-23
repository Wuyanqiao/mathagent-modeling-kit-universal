"""Independent checks for the evidence in stratified figure suggestions."""

import json
from itertools import combinations, product

import numpy as np
import pandas as pd
import pytest

from mathagent_kit import lens, strata


def _run(frame, **roles):
    table = lens.read_frame(frame)
    brief = dict(goal="核对实际比较的对象与分母", y="value", **roles)
    ideas = strata.explore(table, brief, lens.propose(table, brief))
    json.dumps(ideas, ensure_ascii=False, allow_nan=False)
    return ideas


def _facts(frame, expected, **roles):
    idea, = _run(frame, **roles)
    assert idea["id"] == expected
    assert all(idea[field] for field in ("question", "construction", "falsifier", "limits"))
    return idea["evidence"]


def test_pooling_can_hide_opposite_shifts_and_rank_reversal():
    frame = pd.DataFrame(dict(g=list("aaabbb"), mass=[1, 1, 8] * 2, value=[1, 2, 9, 9, 8, 1]))
    assert np.average(frame.value, weights=frame.mass) == frame.value.mean()
    facts = _facts(frame, "group_weights", group="g", weight="mass")
    a, b = facts["by_group"]
    assert (a["shift"], b["shift"]) == (3.5, -3.5)
    assert (a["rank_change"], b["rank_change"], facts["ranks_changed"]) == (-1, 1, 2)
    assert a["max_weight_share"] == 0.8
    assert a["after_drop"]["shift_range"] == [0, 0]
    assert _run(frame, weight="mass") == []


def test_tied_maxima_are_deleted_individually_and_invariant_to_row_order():
    frame = pd.DataFrame(dict(g=["a"] * 5 + ["b", "b", None], f=[1] * 5 + [1, 2, 1],
                              mass=[4, 1, 4, 4, 10, 0, 1, 5], value=[2, 3, -1, 7, None, 6, None, 8]))
    roles = dict(group="g", facet="f", weight="mass")
    facts = _facts(frame, "group_weights", **roles)
    assert facts == _facts(frame.iloc[::-1], "group_weights", **roles)
    assert facts["missing_keys"] == 1 and facts["ranked"] == 1
    a, zero, empty = facts["by_group"]
    assert a["levels"] == {"g": "a", "f": 1}
    assert (a["n"], a["missing"], a["max_weight_ties"]) == (4, 1, 3)
    shifts = []
    for i in [0, 2, 3]:
        rest = frame.iloc[:4].drop(i)
        shifts.append(np.average(rest.value, weights=rest.mass) - rest.value.mean())
    assert a["after_drop"]["shift_range"] == pytest.approx([min(shifts), max(shifts)])
    assert zero["n"] == zero["zero_weight"] == 1
    assert zero["equal_mean"] == 6 and zero["weighted_mean"] is zero["equal_rank"] is None
    assert empty["n"] == 0 and empty["shift"] is None


def test_competition_ranks_and_no_remaining_mass():
    frame = pd.DataFrame(dict(f=list("aabbcc"), mass=[1, 1, 2, 0, 0, 1], value=[.1, .2, .15, .15, 0, .1]))
    facts = _facts(frame, "group_weights", facet="f", weight="mass")
    assert [r["equal_rank"] for r in facts["by_group"]] == [1, 1, 3]
    assert [r["weighted_rank"] for r in facts["by_group"]] == [1, 1, 3]
    assert facts["by_group"][1]["after_drop"] is None
    assert facts["by_group"][2]["equal_mean"] == .05


def _paired(x, y):
    return pd.DataFrame([(i, k, v) for i, (a, b) in enumerate(zip(x, y)) for k, v in [(1, a), (2, b)]],
                        columns=["unit", "visit", "value"])


def test_every_object_increases_but_every_comparison_reverses():
    frame = _paired(range(6), range(11, 5, -1))
    roles = dict(pair="unit", group="visit")
    assert _run(frame, **roles) == []
    facts = _facts(frame, "pair_order", **roles, order=[1, 2])
    assert facts["discordant"] == facts["comparisons"] == 15
    assert facts["increases"] == 6 and facts["change_range"] == [1, 11]
    (u, v), (x, y) = facts["example"]
    assert u < x and v > y
    reverse = _facts(frame.iloc[::-1], "pair_order", **roles, order=[2, 1])
    assert reverse["discordant"] == 15 and reverse["decreases"] == 6
    assert _run(pd.concat([frame, frame.iloc[:1]]), **roles, order=[1, 2]) == []


def test_order_counts_include_every_tie_and_exclude_unmatched_units():
    rng = np.random.default_rng(316)
    x, y = rng.integers(-3, 4, size=(2, 35))
    frame = _paired(x, y)
    frame.loc[len(frame)] = [40, 1, 5]
    facts = _facts(frame, "pair_order", pair="unit", group="visit", order=[1, 2])
    assert facts["incomplete"] == 1 and facts["n"] == len(x)
    counts = dict(tied_both=0, tied_first_only=0, tied_last_only=0, concordant=0, discordant=0)
    for i, j in combinations(range(len(x)), 2):
        u, v = x[i] - x[j], y[i] - y[j]
        if not u or not v:
            k = "tied_both" if u == v else ("tied_first_only" if not u else "tied_last_only")
        else:
            k = "concordant" if u * v > 0 else "discordant"
        counts[k] += 1
    assert {k: facts[k] for k in counts} == counts


def test_group_distribution_preserves_opposite_majority_ties_and_missing():
    x, y = [0, 0, 1, 16], [1, 1, 1]
    frame = pd.DataFrame(dict(g=list("aaaabbbbc") + [None], value=x + y + [None, None, 0]))
    facts = _facts(frame, "group_distribution", group="g")
    assert facts["missing_keys"] == 1
    assert [g["n"] for g in facts["by_group"]] == [4, 3, 0]
    row, = facts["by_pair"]
    assert row["comparisons"] == 12 and row["opposite"] is True
    assert row["second_higher"] == sum(a < b for a, b in product(x, y))
    assert row["first_higher"] == sum(a > b for a, b in product(x, y))
    assert row["ties"] == 3


def test_constant_groups_do_not_offer_a_distribution_contrast():
    frame = pd.DataFrame(dict(g=list("aaabbb"), value=[1, 1, None, 5, 5, 5]))
    assert _run(frame, group="g") == []


def test_common_time_distinguishes_pairwise_and_all_group_support():
    days = ["2021-01-01", "2021-01-03", "2021-01-07", "2021-01-18"]
    frame = pd.DataFrame(dict(g=list("aaaabbbcc"), date=days + days[1:] + days[2:],
                              value=[100, 4, 5, None, 8, 5, 1, 4, 2]))
    roles = dict(group="g", time="date")
    facts = _facts(frame, "common_time", **roles)
    assert facts["common_times"] == 1 and facts["recorded_times"] == 4 and facts["missing"] == 1
    assert [r["common_mean"] for r in facts["by_group"]] == [5, 5, 4]
    a, b, c = facts["by_pair"]
    assert a["n"] == 2 and a["opposite"] is True and a["common_difference"] == 2
    assert (a["second_higher"], a["ties"], a["first_higher"]) == (1, 1, 0)
    assert b["n"] == 1 and c["n"] == 2
    assert facts == _facts(frame.iloc[::-1], "common_time", **roles)
    assert _run(pd.concat([frame, frame.iloc[:1]]), **roles) == []


def test_disjoint_timestamps_do_not_imply_an_interpolated_difference():
    frame = pd.DataFrame(dict(g=list("aabb"), tick=[0, 3, 1, 2], value=[1, 5, 4, 3]))
    facts = _facts(frame, "common_time", group="g", time="tick")
    assert facts["common_times"] == 0
    assert facts["by_pair"][0]["common_difference"] is None
    assert facts["by_pair"][0]["opposite"] is None
    assert _run(frame, group="g", x="tick") == []


def test_excluded_keys_cannot_turn_into_an_extra_group_or_invalidate_dates():
    frame = pd.DataFrame(dict(g=[1., 1., 2., 2., np.inf], mass=[3, 1, 3, 1, 1],
                              value=[1, 2, 3, 4, 5], date=["2020-01-01", "2020-01-02"] * 2 + ["?"]))
    weights = _facts(frame, "group_weights", group="g", weight="mass")
    assert weights["missing_keys"] == 1 and weights["ranked"] == 2
    times = _facts(frame, "common_time", group="g", time="date")
    assert times["unlocated"] == 1 and times["common_times"] == 2
    assert np.isinf(frame.g.iloc[-1])
