"""Independent numerical and refusal checks for studio discoveries."""
import json

import numpy as np
import pandas as pd
import pytest

from mathagent_kit import author, exploration, invention, lens, studio, visual


def study(data, **roles):
    df = lens.read_frame(pd.DataFrame(data))
    req = {"goal":"What could change the interpretation?", **roles}
    proposal = lens.propose(df, req)
    ideas = invention.discover(df, req, proposal)
    diagnosis = exploration.diagnostic(df, req, proposal, ideas)
    json.dumps([diagnosis, ideas], allow_nan=False)
    return diagnosis, {v["id"]: v["evidence"] for v in ideas}


def test_role_discovery_is_not_consent(tmp_path):
    bars = pd.DataFrame(dict(start_u=[0, 3, 9, 11], end_u=[3, 9, 11, 20],
                             start_v=[1, 4, 2, 1], end_v=[2, 5, 1, 2]))
    bars.iloc[::-1].to_csv(tmp_path / "inputs.csv", index=False)
    brief = dict(x="start_u", y="start_v", goal="How do the boundaries meet?")
    q = dict(figure="fig_task", data="inputs.csv", brief=brief,
             standalone=dict(variants=1, types=["auto"]))
    report = studio.run("consult", tmp_path, q)
    assert report["discovery"]["status"] == "confirm_roles"
    assert report["review_required"] and "x_end" not in report["resolved"]
    base = dict(q, plan_id=report["plan_id"], confirmed=True, choices=["joint"])
    assert not studio.run("render", tmp_path, base)["ok"]
    roles = report["inventions"][0]["evidence"]["confirm_roles"]
    assert roles == dict(x_end="end_u", y_end="end_v")
    verified = studio.run("consult", tmp_path, dict(q, brief=dict(brief, **roles)))
    assert verified["plan_id"] != report["plan_id"]
    f = verified["inventions"][0]["evidence"]
    assert (f["rises"], f["falls"], f["equal"]) == (1, 1, 1)
    assert "interval_hypothesis" not in study(bars, **brief, row_kind="observations")[1]
    with pytest.raises(ValueError):
        visual.normalize_brief(dict(roles, row_kind="observations"))
    # Conflicting labels and near contacts never authorise a guessed boundary.
    bars["end_v_b"] = bars.end_v
    assert "confirm_roles" not in study(bars, **brief)[1]["interval_hypothesis"]
    bars["end_u"] = bars.end_u + 1e-12
    assert "interval_hypothesis" not in study(bars, **brief)[1]


def test_gaps_telescope_and_do_not_define_a_calendar():
    t = np.arange(11)**2
    y = np.array([np.nan, 0, 3, np.nan, np.nan, 1, 9, 8, np.nan, 2, np.nan])
    f = study(dict(epoch=t[::-1], signal=y[::-1]), time="epoch", y="signal")[1]
    r = f["observed_path"]
    assert "calendar_contrast" not in f
    assert (r["observed_edges"], r["interior_gaps"], r["leading"], r["trailing"]) == (3, 2, 1, 1)
    assert r["observed_travel"] == 12 and r["exposed_change"] == 10
    assert r["exposed_change"] + r["gap_endpoint_change"] == r["net"] == 2
    assert r["widest_by_rows"]["start"] == 9
    t[3] = t[2]
    d, f = study(dict(epoch=t, signal=y), time="epoch", y="signal")
    assert d["status"] == "check_inputs" and not f


def test_calendar_against_joint_regression_with_month_indicators():
    stamp = pd.date_range("1990-01-01", periods=84, freq="MS")
    x = np.array((stamp-stamp[0]).days) / 365.2425
    y = 20*x + np.sin(stamp.month.to_numpy()) * np.where(x<3, 1, 2)
    y[[20, 58]] = np.nan
    y[36:48] = 1e4  # unpaired middle year must not influence the comparison
    f = study(dict(stamp=stamp, value=y), time="stamp", y="value")[1]["calendar_contrast"]
    assert f["omitted_middle_year"] == 1993
    for half in f["phases"]:
        lo, hi = half["years"]
        use = (stamp.year >= lo) & (stamp.year <= hi) & np.isfinite(y)
        X = np.column_stack((x[use],np.eye(12)[stamp.month[use]-1]))
        coef = np.linalg.lstsq(X, y[use], rcond=None)[0]
        assert half["observed"]["slope_per_year"] == pytest.approx(coef[0])
        assert half["observed"]["phase"] == pytest.approx(coef[1:] - coef[1:].mean())
        assert half["complete"]["cells"] == 35


def test_same_x_never_split_and_errors_have_a_sign():
    x = np.repeat(np.arange(6), 6)
    y = np.square(x) + np.tile(np.arange(6), 6)
    f = study(dict(u=x, v=y), x="u", y="v")[1]["conditional_profile"]
    for mode in ["primary", "sensitivity"]:
        blocks = f[mode]["blocks"]
        assert sum(r["n"] for r in blocks) == len(x)
        for r in blocks:
            values = y[(x>=r["left"]) & (x<=r["right"])]
            assert len(values) == r["n"]
            assert r["median"] == np.median(values)
    error = study(dict(u=x, v=y), actual="v", predicted="u")[1]["error_profile"]
    assert sum(b["n"] * b["bias"] for b in error["primary"]["blocks"]) == pytest.approx((y-x).sum())


def test_intervals_touch_and_brute_force_extrema():
    from itertools import product
    a, b = np.array([0, 2, 4, 4]), np.array([1, 4, 7, 6])
    data = dict(a=a,b=b,m=(a+b)/2,k=list("abcd"))
    f = study(data, x="k",y="m",lower="a",upper="b",interval_kind="range")[1]["order_bounds"]
    for row in f["rank_ranges"]:
        i = data["k"].index(row["label"])
        assignments = np.array(list(product(*zip(a,b))))
        assert row["first"] == 1 + np.min((assignments>assignments[:,i,None]).sum(axis=1))
        assert row["last"] == np.max((assignments>=assignments[:,i,None]).sum(axis=1))


def test_matrix_checks_common_rows_in_variable_order():
    a = np.arange(8)
    b = np.array([0,1,2,3,4,-30,-40,-50])
    c = np.array([0,5,1,8,7,np.nan,np.nan,np.nan])
    f = study(dict(a=a,b=b,c=c), columns=["b","a","c"])[1]["common_support"]
    assert f["complete"] == 5 and f["sign_changes"] == 1
    assert f["pairs"][0]["pair"] == pytest.approx(np.corrcoef(a,b)[0,1])
    assert f["pairs"][0]["common"] == pytest.approx(1)


def test_exact_scores_not_display_bins_and_value_of_a_single_extreme():
    a = np.tile([0,1,1], 10)
    p = np.repeat(np.linspace(0,1,10), 3)
    f = study(dict(a=a,p=p), actual="a", predicted="p")[1]["probability_audit"]
    assert f["reliability"] - f["resolution"] + f["uncertainty"] == pytest.approx(np.mean((a-p)**2))
    assert f["resolution"] == pytest.approx(0)
    v = np.array([1,2,5,8,10,12,17,71,72])
    f = study(dict(v=v), y="v")[1]["deletion_range"]
    means = [np.delete(v,i).mean() for i in range(len(v))]
    assert f["without_one_range"] == pytest.approx([min(means),max(means)])


def test_empty_is_explainable_and_no_plot_for_constant():
    d, f = study(dict(v=[7]*20), y="v")
    assert not f and d["status"] == "insufficient_evidence"
    d, f = study(dict(subject_id=np.arange(20), value=np.arange(20)))
    assert not f and d["status"] == "need_roles" and d["numeric_candidates"] == ["value"]


def test_artist_reads_only_fresh_verified_evidence(tmp_path):
    data = pd.DataFrame(dict(v=np.arange(10)))
    data.to_csv(tmp_path/"values.csv", index=False)
    script = tmp_path/"artist.py"
    script.write_text("# local script", encoding="utf-8")
    q = dict(figure="fig_sample", data="values.csv", brief=dict(y="v",goal="Sensitivity to deletion"),
             standalone=dict(variants=1, types=["auto"]))
    report = studio.run("consult",tmp_path,q)

    def artist(sheet,frame):
        measured = sheet.studies["deletion_range"]["evidence"]
        assert measured["mean"] == 4.5
        sheet.canvas(90)
        ax = sheet.axis(18,10,sheet.w-27,60)
        ax.scatter(frame.v, np.zeros(len(frame)))
        sheet.facts["mean"] = measured["mean"]

    req = dict(q,confirmed=True,plan_id=report["plan_id"],rationale="Check sensitivity",
               argument=dict(contrast="Bars hide extremes",construction="Place observations on the raw scale",
                             falsifier="Remove each row and verify"))
    result = author.draw(tmp_path,req,script=script,designs={"Deletion influence":artist})
    assert result["reviews"][0]["facts"]["mean"] == 4.5
