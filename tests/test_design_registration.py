"""Registration of actual rendered designs and similarly named custom recipes."""

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure

from kit_test_support import init_confirmed_workspace
from mathagent_kit import figure_research as review, gallery, studio


def cases():
    t = np.arange(24)
    oscillation = np.sin(0.75 * t)
    x = np.arange(8)
    s = np.arange(36)
    return {
        "joint": (
            {"x": t, "y": t * 0.3 + oscillation},
            {"x": "x", "y": "y"},
            {"kind": "association"},
            "scatter",
            "Response grows with input, with local reversals.",
        ),
        "distribution": (
            {"y": x},
            {"y": "y"},
            {"kind": "distribution", "sample_size": len(x)},
            "column_scatter",
            "All eight individual observations are evenly spaced.",
        ),
        "calibration": (
            {"y": t + oscillation, "p": t},
            {"actual": "y", "predicted": "p"},
            {"kind": "regression", "has_truth": True},
            "residual",
            "The signed prediction errors cross zero.",
        ),
        "trajectory": (
            {"t": t, "y": oscillation},
            {"time": "t", "y": "y"},
            {"kind": "time_series"},
            "line",
            "The observed path has repeated peaks and troughs.",
        ),
        "frontier": (
            {"x": x, "y": np.sqrt(x + 1)},
            {"x": "x", "y": "y", "directions": ["min", "max"]},
            {"kind": "optimization", "objectives": 2, "includes_infeasible": False},
            "pareto_front",
            "Higher costs produce smaller incremental gains.",
        ),
        "interval": (
            {"g": list("ABCDEFGH"), "y": x, "l": x - 0.5, "h": x + 1},
            {"x": "g", "y": "y", "lower": "l", "upper": "h", "interval_kind": "range"},
            {"kind": "comparison", "has_intervals": True},
            "dot_ci",
            "All observed ranges span 1.5 units.",
        ),
        "paired": (
            {"g": ["A", "B"] * 12, "y": t, "i": np.repeat(np.arange(12), 2)},
            {"group": "g", "pair": "i", "y": "y", "order": ["A", "B"]},
            {"kind": "paired", "has_pairs": True},
            "paired",
            "Every paired change equals one unit.",
        ),
        "seasonality": (
            {"t": s // 12 + 2010, "x": s % 12 + 1, "y": s * 0.05 + np.cos(s)},
            {"time": "t", "x": "x", "y": "y", "monthly": True},
            {"kind": "time_series"},
            "heatmap",
            "The last year has the largest positive departures.",
        ),
        "matrix": (
            {"x": t, "y": t * 0.3 + oscillation, "z": oscillation},
            {"columns": ["x", "y", "z"]},
            {"kind": "multivariate", "dimensions": 3},
            "corr",
            "The first and second variables are positively correlated.",
        ),
    }


def setup_case(tmp_path, chart, columns, brief, profile, insight):
    ws = tmp_path / "project"
    rule = dict(variants=1, types=[chart], data_source="data/source.csv",
                purpose="Check the observed variation", brief=brief)
    init_confirmed_workspace(
        ws, preset="cumcm", copy_utils=False,
        extra_intake=dict(figures={"fig_case": rule}, figure_palette="ocean", figure_format="png_only"),
    )
    pd.DataFrame(columns).to_csv(ws / rule["data_source"], index=False)
    return ws, dict(
        chart=chart, data=rule["data_source"], code="code/plot_fig_case.py",
        columns=list(columns), profile=profile, purpose=rule["purpose"],
        units="Dimensionless test values", insight=insight,
        alternative="One summary would discard the individual values.",
        readability="Labels identify the quantities and visible ranges.",
    )


def accept(ws, proof, params):
    assert proof["ok"], proof
    # Fixture answers exercise the approval schema, not a human quality judgement.
    observations = [dict(readout=params["insight"], value=params["alternative"],
                         grayscale="Positions are distinguishable in grayscale.",
                         limits="Synthetic observations only.")]
    receipt = studio.run("accept", ws, dict(figure="fig_case", receipt=proof["receipt"],
                                            proof_id=proof["proof_id"], observations=observations))
    assert receipt["ok"], receipt


def test_all_designs_have_registered_gallery_groups():
    assert set(cases()) == set(gallery.DESIGNS) == set(review._DESIGN_GROUPS)
    groups = {r["group"] for r in gallery.by_id("recipes").values()}
    assert set(review._DESIGN_GROUPS.values()) <= groups


@pytest.mark.parametrize("chart", sorted(cases()))
def test_approved_design_selected_group_and_workspace_recheck(tmp_path, chart):
    columns, brief, profile, group, insight = cases()[chart]
    ws, params = setup_case(tmp_path, chart, columns, brief, profile, insight)
    request = dict(figure="fig_case", data=params["data"])
    proposal = studio.run("consult", ws, request)
    assert proposal["ok"] and not proposal["questions"], proposal
    proof = studio.run("render", ws, dict(
        **request, choices=[chart], confirmed=True, plan_id=proposal["plan_id"],
        rationale="Check the measured pattern against a single aggregate.",
    ))
    accept(ws, proof, params)
    record = review.record_review(ws, "fig_case", **params)
    assert record["paper_proof"]["design"] == chart
    assert record["data_observed"]["design_group"] == group
    assert review.check_workspace(ws)["status"] in {"pass", "warn"}

    incompatible = {
        "calibration": {"has_truth": False},
        "paired": {"has_pairs": False},
        "frontier": {"objectives": 1},
        "seasonality": {"has_time": False},
        "trajectory": {"has_time": False},
        "interval": {"has_intervals": False},
    }
    if chart in incompatible:
        with pytest.raises(ValueError):
            review.record_review(ws, "fig_case", **{**params, "profile": {**profile, **incompatible[chart]}})
    if chart == "frontier":
        with pytest.raises(ValueError, match="不可行"):
            review.record_review(ws, "fig_case", **{**params, "profile": {**profile, "includes_infeasible": True}})


@pytest.mark.parametrize("chart, error", [
    ("calibration", "概率"),
    ("distribution", "组内样本量"),
])
def test_custom_proof_keeps_original_recipe_requirements(tmp_path, chart, error):
    columns, brief, profile, _, insight = cases()[chart]
    ws, params = setup_case(tmp_path, chart, columns, brief, profile, insight)
    fig = Figure(figsize=(6, 3))
    ax = fig.subplots()
    ax.scatter(np.arange(len(columns["y"])), columns["y"])
    fig.savefig(ws / "figures/fig_case.png", dpi=400)
    (ws / params["code"]).write_text("ax.scatter(x, y)\n", encoding="utf-8")
    accept(ws, studio.run("proof", ws, {"figure": "fig_case"}), params)
    with pytest.raises(ValueError, match=error):
        review.record_review(ws, "fig_case", **params)
