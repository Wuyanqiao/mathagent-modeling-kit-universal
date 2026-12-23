"""Independent squared-distance algebra and release-sized counterexamples."""
from fractions import Fraction
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"vendor"))
from algorithms import decision_analysis as da


def criterion(name="growth", direction="benefit", **kw):
    return {"direction":direction, "name":name, "source":"survey", "unit":"index",
            "rationale":"outcome per unit of effort", **kw}


def run(data, criteria=None, weights=(1,1), **opts):
    return da.evaluate(data, criteria or [criterion(),criterion("time","cost")], weights,
                       weight_basis="symmetry of the two normalized coordinates", **opts)


def test_unit_weight_tie_and_domain():
    r = run([[9,9], [2,2]])
    assert r["checks"]["stability"]["tied"] == ["1","2"]
    r = run([[9,9], [9,9]])
    assert r["undefined"] and r["scores"][0]["score"] is None
    assert "constant" in {v["kind"]for v in r["checks"]["dependence"]}
    r = run([[0,2],[3,4]], weights=[1,0])
    assert r["checks"]["stability"]["columns"][1]["status"] == "excluded_zero_weight"
    assert r["scores"][0]["label"] == "2"
    with pytest.raises(ValueError):
        run([[1,0],[5,2]], [criterion(),criterion("power","reciprocal")])


def test_counterexample_when_multiplier_reaches_half():
    r = run([[0,0],[3,3]],weights=(2,1), labels=["short","large"],
            manuscript={"short": "0.333333", "large": "0.666"}, weight_sources=["same","same"])
    checks = r["checks"]
    first,second = checks["stability"]["columns"]
    assert len(checks) == 8
    assert first["open_safe_multipliers"] == ["0.5000000000000000000000000","unbounded"]
    assert first["lower"]["ties"][0]["other"] == "short"
    assert float(second["open_safe_multipliers"][1]) == 2
    assert checks["weights"]["shared_origin"] and not checks["weights"]["independent_votes_established"]
    assert r["scores"][0]["label"] == "large" and not r["scores"][0]["matches"]
    assert r["scores"][1]["matches"]


@pytest.mark.parametrize("norm", ["vector","range"])
def test_all_bounds_against_independent_euclidean_distance(norm):
    rng = np.random.default_rng(240)
    tests = 0
    for _ in range(15):
        A = rng.integers(1,50,(7,3))
        w = rng.integers(1,6,3)
        r = run(A,[criterion(v) for v in ("profit","life","coverage")],w,normalization=norm)
        z = (A/np.linalg.norm(A,axis=0) if norm == "vector" else
             (A-A.min(axis=0))/np.ptp(A,axis=0))
        def score(weights):
            a,b = [np.linalg.norm((z-f(z,axis=0))*weights,axis=1) for f in [np.min,np.max]]
            return a/(a+b)
        report = r["checks"]["stability"]
        v = score(w)
        assert np.allclose([float(x["score"]) for x in r["scores"]], sorted(v,reverse=True))
        i = int(v.argmax())
        for j,col in enumerate(report["columns"]):
            for side in ("lower","upper"):
                bound = col[side]
                if not bound:
                    continue
                a,b = map(Fraction,bound["factor_bounds"])
                poly = list(map(Fraction,bound["ties"][0]["polynomial_z2_z_1"]))
                f = lambda k: poly[0]*k**4 + poly[1]*k**2 + poly[2]
                assert f(a)*f(b)<=0
                trial = w.astype(float)
                trial[j]*=float(a)
                alt = score(trial)
                challenger = int(bound["ties"][0]["other"])-1
                assert alt[i] == pytest.approx(alt[challenger], abs=2e-12)
                tests+=1
    assert tests >= 15


def test_threshold_changes_and_display_ties_do_not_overwrite_raw():
    cs = [criterion("pH","target", target=7,threshold_step=1,resolution=".04"),
          criterion("speed","interval",interval=[1,5],threshold_step=1)]
    r = run([[7,2],[6,3],[8,5]],cs)
    assert r["stress"]["threshold"]["hits"] and r["stress"]["measurement"]["tested"] == 6
    close = run([[99.001,1],[99.002,1]])
    assert close["scores"][0]["label"]=="2"
    assert close["precision"]["after_normalization_before_ideals"]["3"]["changes"]
    assert close["scores"][0]["score"] == "1"
    trunc = run([[4,1],[5,4],[6,6]],sensitivity_budget=0)
    assert trunc["checks"]["deletion"]["status"] == "truncated"


@pytest.mark.parametrize("row,w", [([None,2],[1,1]),([1,float("nan")],[1,1]),([2,2],[1,-1]),
                                   ([2,2],[0,0]),([2,2],[True,1]),([2],[1,1])])
def test_invalid_inputs(row,w):
    with pytest.raises(ValueError):
        run([[1,3],row],weights=w)
