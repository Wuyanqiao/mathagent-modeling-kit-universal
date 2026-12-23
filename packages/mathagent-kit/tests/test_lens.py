"""Design evidence, adversarial inputs, and agreement with rendered numbers."""

from itertools import product
import json

import numpy as np
import pandas as pd
import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import lens


def evaluate(data, **roles):
    roles.setdefault("goal", "比较组间差异")
    result = lens.propose(data, roles)
    json.dumps(result, allow_nan=False)
    evidence = {item["id"] for item in result["findings"]}
    for candidate in result["candidates"]:
        if candidate["eligible"]:
            assert candidate["id"] not in result["excluded"]
            assert candidate["panels"] and candidate["reason"] and candidate["caveat"]
            assert candidate["evidence"] and set(candidate["evidence"]) <= evidence
    return result


def facts(result, key):
    return next(item["metrics"] for item in result["findings"] if item["id"] == key)


def possible(result):
    return [c["id"] for c in result["candidates"] if c["eligible"]]


def test_ingestion_local_and_lossless(tmp_path):
    encoded = "对象,条件,值\n01,NA,2.5\n1,C,3.5\n01,C,4\n"
    for codec in ["utf-8-sig", "utf-16", "gb18030"]:
        path = tmp_path / "示例.csv"
        path.write_text(encoded, encoding=codec)
        assert lens.read_frame(path)["对象"].tolist() == ["01", "1", "01"]
        r = evaluate(path, pair="对象", y="值", group="条件")
        assert facts(r, "changes")["incomplete"] == 1
        assert facts(r, "changes")["median"] == 1.5
    file = tmp_path / "book.xlsx"
    pd.DataFrame({"v": [1, 2, 3]}).to_excel(file, index=False)
    assert evaluate(file, y="v")["profile"]["columns"]["v"]["median"] == 2


def test_never_fetches_remote_data_or_silently_renames_columns(tmp_path):
    for source in ("https://example.invalid/data.csv", "//example/share/data.tsv"):
        with pytest.raises(ValueError):
            lens.read_frame(source)
    p = tmp_path / "data.tsv"
    p.write_text("a\ta\n1\t2\n")
    with pytest.raises(ValueError, match="重复"):
        lens.read_frame(p)
    with pytest.raises(ValueError, match="重复"):
        lens.read_frame(pd.DataFrame([[1, 2]], columns=[1, "1"]))
    with pytest.raises(ValueError, match="无效"):
        evaluate(pd.DataFrame({"v": [1]}), y="absent")


def test_same_sample_different_questions_and_user_request():
    frame = pd.DataFrame({"a": range(20), "b": np.sin(np.arange(20)), "g": ["A", "B"] * 10})
    axes = dict(x="a", y="b", group="g")
    compare = evaluate(frame, goal="组间分位差异", **axes)
    assert possible(compare)[0] == "distribution"
    joint = evaluate(frame, goal="联合关系和重叠", **axes)
    assert possible(joint)[0] == "joint"
    requested = evaluate(frame, goal="联合关系", chart="distribution", **axes)
    assert possible(requested)[0] == "distribution"
    assert evaluate(frame, goal="", **axes)["review_required"]
    inappropriate = evaluate(frame, chart="折线图", **axes)
    assert inappropriate["review_required"]
    assert any("勿把类别" in risk for risk in inappropriate["risks"])


def test_group_direction_reversal_measured_and_surfaced_even_without_hue():
    # Positive within each stratum, negative when pooled.
    frame = pd.DataFrame({"x": np.r_[0:6, 10:16], "y": np.r_[10:16, 0:6], "g": ["a"] * 6 + ["b"] * 6})
    r = evaluate(frame, x="x", y="y", group="g")
    assert facts(r, "association")["pearson"] < 0
    assert facts(r, "heterogeneity")["within_centered_r"] == pytest.approx(1)
    assert any("符号反转" in warning for warning in r["risks"])
    auto = evaluate(frame, x="x", y="y")
    assert facts(auto, "possible_reversal/g")["pooled_r"] < 0
    assert "group" not in auto["resolved"]
    assert auto["questions"]
    assert auto["cautions"]["strata/g"]["acknowledged"] is False
    reviewed = evaluate(frame, x="x", y="y", acknowledge_risks=["strata/g"])
    assert reviewed["cautions"]["strata/g"]["acknowledged"]
    assert reviewed["risks"] and not reviewed["review_required"]
    with pytest.raises(ValueError, match="acknowledge_risks"):
        evaluate(frame, x="x", y="y", acknowledge_risks=["*"])
    invalid = evaluate(frame, x="x", y="y", chart="interval", acknowledge_risks=["strata/g"])
    assert "interval" not in possible(invalid) and invalid["review_required"]


def test_non_linearity_and_missingness_no_input_mutation():
    x = np.linspace(-2, 2, 51)
    frame = pd.DataFrame({"x": x, "y": x * x, "id": range(len(x))})
    frame.loc[0, "x"] = np.inf
    frame.loc[50, "y"] = np.nan
    before = frame.copy()
    r = evaluate(frame, x="x", y="y", denominator="x")
    pd.testing.assert_frame_equal(frame, before)
    assert r["profile"]["columns"]["x"]["missing"] == 1
    assert r["profile"]["columns"]["id"]["type"] == "identifier"
    assert any("耦合" in v for v in r["risks"])
    assert any("转折" in v for v in r["risks"])
    metrics = facts(r, "association")
    assert abs(metrics["pearson"]) < 1e-10
    assert sum(x["n"] for x in metrics["x_bands"]) == 49


def test_paired_confirmation_and_unmatched_cases():
    df = pd.DataFrame({"p": [1, 1, 2, 2, 3], "g": [1, 0, 0, 1, 0], "v": [4, 8, 2, 6, 0]})
    args = dict(pair="p", group="g", y="v", order=["0", "1"])
    r = evaluate(df, **args)
    change = facts(r, "changes")
    assert change["incomplete"] == 1 and change["median"] == 0
    assert change["positive"] == change["negative"] == 1
    duplicate = evaluate(pd.concat([df, df.iloc[:1]]), chart="paired", **args)
    assert "paired" not in possible(duplicate) and duplicate["review_required"]
    with pytest.raises(ValueError):
        evaluate(df, y="v", group="g", order=[0, 0])


def test_weights_facet_do_not_fall_through_to_pooled_render():
    data = pd.DataFrame({"g": ["A", "B", "A", "B"], "v": [0, 0, 2, 2], "w": [1, 1, 3, 3]})
    weighted = evaluate(data, y="v", weight="w")
    assert not possible(weighted)
    assert facts(weighted, "weighted_mean")["weighted_mean"] == 1.5
    assert facts(weighted, "weights")["kish_n"] == pytest.approx(3.2)
    assert not possible(evaluate(data, y="v", facet="g"))
    with pytest.raises(ValueError):
        evaluate(data.assign(w=[1, -1, 1, 1]), y="v", weight="w")


def test_no_imaginary_confidence_bands_or_paired_denominators():
    df = pd.DataFrame(
        dict(
            x=list("ABCDE"),
            a=[1, 3, 5, 6, np.nan],
            p=[1, 2, 3, 5, 8],
            lo=[0, 1, 2, np.nan, 7],
            hi=[2, 3, 4, 6, 9],
        )
    )
    names = dict(x="x", y="p", actual="a", predicted="p", lower="lo", upper="hi")
    r = evaluate(df, **names)
    errors = facts(r, "errors")
    assert errors["mae"] == errors["mean_error"] == 1
    assert errors["n_bounds"] == 3 and errors["inside_bounds"] == 2
    assert "interval" not in possible(r)
    assert "interval" in possible(evaluate(df, interval_kind="sample range", **names))
    assert "calibration" not in possible(evaluate(df, units={"a": "cm", "p": "m"}, **names))
    df.loc[0, "hi"] = -1
    invalid = evaluate(df, interval_kind="range", **names)
    assert "interval" not in possible(invalid)
    assert "n_bounds" not in facts(invalid, "errors")


@pytest.mark.parametrize("directions", product(["min", "max"], repeat=2))
def test_frontier_with_ties_against_exhaustive_pairs(directions):
    points = np.random.default_rng(411).integers(0, 6, size=(75, 2))
    values = points * np.array([1 if d == "min" else -1 for d in directions])
    good = [
        p
        for p, v in zip(points, values)
        if not np.any((values <= v).all(axis=1) & (values < v).any(axis=1))
    ]
    data = pd.DataFrame(points, columns=["x", "y"])
    assert "frontier" not in possible(evaluate(data, x="x", y="y", chart="frontier"))
    r = evaluate(data, x="x", y="y", directions=directions)
    assert facts(r, "nondominated")["efficient_rows"] == len(good)
    assert facts(r, "nondominated")["efficient_points"] == len(np.unique(good, axis=0))


def test_time_gap_and_repeated_coordinates():
    dates = pd.date_range("2018-05-20", periods=7)
    df = pd.DataFrame({"when": dates, "v": range(7)})
    roles = dict(time="when", y="v")
    r = evaluate(df.iloc[::-1], **roles)
    series = facts(r, "timing")["series"][0]
    assert series["lag1_r"] == pytest.approx(1)
    assert series["end_change"] == 6
    gap = evaluate(df.drop(index=4), **roles)
    assert facts(gap, "timing")["series"][0]["lag1_r"] is None
    repeated = pd.concat([df, df.iloc[:1].assign(v=np.nan)])
    assert "trajectory" not in possible(evaluate(repeated, **roles))


def test_seasonality_uses_period_mean_without_filling_gaps():
    df = pd.DataFrame({"period": [1, 1, 2, 2, 4, 4], "slot": [1, 2] * 3, "y": [1, 2, 3, 2, 8, 2]})
    roles = dict(time="period", x="slot", y="y", intent="seasonality")
    r = evaluate(df, **roles)
    assert possible(r)[0] == "seasonality"
    assert facts(r, "deviation")["max_positive"] == 4
    assert facts(r, "deviation")["missing_cells"] == 2
    for bad in (df.assign(y=3), pd.concat([df, df]), df.assign(period=[1, 1, 3, 3, 9999, 9999])):
        assert "seasonality" not in possible(evaluate(bad, **roles))


def test_matrix_uses_pairwise_counts_no_extra_variables():
    df = pd.DataFrame(
        dict(a=[1, 2, 3, 4, 5], b=[2, 4, 6, 8, np.nan], c=[np.nan, 1, 0, -1, -2], sample_id=range(5))
    )
    r = evaluate(df, columns=["a", "b", "c"])
    assert possible(r) == ["matrix"]
    pairs = facts(r, "correlations")["pairs"]
    assert [row["n"] for row in pairs] == [4, 4, 3]
    assert pairs[2]["pearson"] == pytest.approx(-1)
    assert "matrix" not in possible(evaluate(df.assign(c=2), columns=["a", "b", "c"]))


def test_measurement_agreement_with_actual_plates():
    """Compare nine independent discovery paths to a real in-memory draw."""
    from mathagent_kit import plates

    theme = plates.theme_for(
        dict(figure_palette="custom", figure_colors=["#145679", "#CE3D35", "#008370"]), 170
    )
    x = np.repeat(np.arange(20), 3)
    df = pd.DataFrame(dict(x=x, y=np.cos(x) + np.arange(len(x)) % 3, z=np.sin(x)))
    cases = {
        "joint": (df, dict(x="x", y="y")),
        "matrix": (df, dict(columns=["x", "y", "z"])),
        "distribution": (df, dict(y="y")),
        "calibration": (df, dict(predicted="x", actual="y")),
        "frontier": (df, dict(x="x", y="y", directions=["min", "max"])),
        "trajectory": (
            pd.DataFrame(dict(t=[1, 2, 3, 4, 5], y=[1, 2, np.nan, 1, 2])),
            dict(time="t", y="y"),
        ),
        "seasonality": (
            pd.DataFrame(dict(t=[1, 1, 2, 2, 3, 3], x=[1, 2] * 3, y=[1, 3, 7, 1, 4, 2])),
            dict(time="t", x="x", y="y"),
        ),
        "interval": (
            pd.DataFrame(dict(group=list("ABC"), y=[3, 5, 4], l=[1, 2, 2], h=[4, 6, 7])),
            dict(x="group", y="y", lower="l", upper="h", interval_kind="range"),
        ),
        "paired": (
            pd.DataFrame(dict(subject=[1, 1, 2, 2, 3], g=list("ababa"), y=[2, 3, 4, 2, 1])),
            dict(group="g", y="y", pair="subject"),
        ),
    }
    assert set(cases) <= set(plates.DESIGNS)
    for key, (data, roles) in cases.items():
        plan = evaluate(data, chart=key, **roles)
        assert possible(plan)[0] == key
        figure, meta = plates.draw(lens.read_frame(data), key, plan["resolved"], theme)
        figure.canvas.draw()
        rendered = meta["facts"]
        number = rendered["complete_pairs"] if key == "paired" else rendered["n"]
        assert plan["candidates"][0]["n"] == number
        if key in ("joint", "calibration"):
            if key == "calibration":
                metrics = facts(plan, "errors")
                assert rendered["bias"] == pytest.approx(metrics["mean_error"])
                assert rendered["mae"] == pytest.approx(metrics["mae"])
                bands = metrics["absolute_by_prediction"]
            else:
                bands = facts(plan, "association")["x_bands"]
            assert [row["n"] for row in bands] == rendered["x_rank_n"]
            quantiles = [[b[k] for k in ("p10", "q1", "median", "q3", "p90")] for b in bands]
            np.testing.assert_allclose(quantiles, rendered["right_decile_quartile_summary"])
        elif key == "frontier":
            assert facts(plan, "nondominated")["efficient_rows"] == rendered["efficient_n"]
        elif key == "paired":
            assert facts(plan, "changes")["median"] == rendered["median_change"]
        elif key == "seasonality":
            assert facts(plan, "deviation")["max_positive"] == pytest.approx(rendered["peak"])
        elif key == "interval":
            assert facts(plan, "bounds")["median_width"] == np.median(rendered["widths"])
        elif key == "matrix":
            assert [p["n"] for p in facts(plan, "correlations")["pairs"]] == [
                rendered["pairwise_n"][i][j] for i in range(3) for j in range(i)
            ]
        figure.clear()


@pytest.mark.parametrize("design,x,y", [("joint", "x", "y"), ("calibration", "predicted", "actual")])
def test_log_scale_candidate_contract(design, x, y):
    b = {x: "x", y: "y", "goal": "Check scale", "x_scale": "log", "chart": design}
    df = pd.DataFrame({"x": np.arange(1, 41), "y": np.arange(1, 41) ** 1.4})
    result = lens.propose(df, b)
    assert [v["id"] for v in result["candidates"] if v["eligible"]] == [design]
    df.loc[0, "x"] = 0
    bad = lens.propose(df, b)
    assert bad["review_required"] and "零" in bad["excluded"][design]
    assert not any(v["eligible"] for v in bad["candidates"])
