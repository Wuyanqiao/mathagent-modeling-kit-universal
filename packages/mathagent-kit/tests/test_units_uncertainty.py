import itertools
import numpy as np
import pytest
from mathagent_kit import laboratory

sens = laboratory._load("sensitivity_kit")
spatial = laboratory._load("graph_spatial")
fc = laboratory._load("forecast_suite")


def test_centered_sensitivity_does_not_disappear_under_unit_change():
    args = dict(param_names=["x","y"],bounds=[(-1.,1.)]*2, n_base=1024, replicates=5)
    for scale, shift in ((1e-12, 0), (10, 1e6)):
        res = sens.sobol_saltelli_indices(
            lambda z: scale * (2*z[:,0]+z[:,1]+3*z[:,0]*z[:,1])+shift, **args)
        # V = 4/3 + 1/3 + 1.  Both total effects contain 1 in addition to the main term.
        rows = {r["parameter"]:r for r in res["indices"]}
        assert res["evaluations"] == 4*1024*5
        assert rows["x"]["S1"] == pytest.approx(.5,abs=.012)
        assert rows["x"]["ST"] == pytest.approx(.875,abs=.012)
        assert rows["y"]["interaction"] == pytest.approx(.375,abs=.012)
        assert rows["y"]["scramble_se"]["ST"] >= 0
    fixed = sens.sobol_saltelli_indices(lambda z: np.zeros(len(z)), **args)
    assert not fixed["ok"] and not fixed["indices"]
    with pytest.raises(ValueError):
        sens.sobol_saltelli_indices(lambda z: z[:,0],["x"],[(0,1)],n_base=57)


def test_one_at_a_time_checks_interior_reference():
    row = sens.oat_tornado_analysis(lambda p:p["x"]**2, {"x":0},abs_delta={"x":3})["ranked_parameters"][0]
    assert row["endpoint_change"] == 0 and row["swing_abs"] == 9 and row["baseline_extreme"]


def test_empirical_tail_uses_fractional_mass_and_ties():
    data = [0.]*9+[100.]
    unif = {"s":{"dist":"uniform","low":0,"high":1}}
    for alpha, expected in [(.1,100.),(.15,100/1.5),(.4,25.)]:
        values = iter(data)
        r = sens.monte_carlo_robustness(lambda x:next(values), unif,n_samples=10,alpha=alpha)
        assert r["cvar_upper"] == pytest.approx(expected)
        assert r["n_samples"] == 10 and r["feasibility_rate"] is None
        assert r["var_upper"] == 0
    with pytest.raises(ValueError,match="boolean"):
        sens.monte_carlo_robustness(lambda x:(x["s"],"False"),unif)


def test_spatial_reference_law_and_change_of_units():
    w = np.zeros((4,4))
    w[0,1] = w[1,0] = w[1,2] = w[2,1] = 1.
    values = np.array([2.0,3.,4.,8.])
    null = []
    for v in itertools.permutations(values-values.mean()):
        a,b,c,d = v
        null.append(4/3*(a*b+b*(a+c)/2+c*b)/np.dot(v,v))
    p = np.mean(np.abs(np.array(null)+1/3)>=abs(null[0]+1/3)-1e-12)
    for scale in [1.,1e-13]:
        result = spatial.morans_i(values * scale,w,permutations="exact")
        assert result["morans_i"] == pytest.approx(null[0])
        assert result["p_value"] == pytest.approx(p)
        assert result["permutations"] == 24 and result["isolates"] == [3]
    with pytest.raises(ValueError):
        spatial.morans_i([5]*4,w)
    with pytest.raises(ValueError):
        spatial.morans_i(values,-w)


def test_distance_validation_excludes_whole_block():
    xy = np.array([[0],[1],[50],[51]]) * 1e-14
    z = [0.,0.,1.,1.]
    r = spatial.idw_interpolate(xy,z,[[2.55e-13]],blocks=["a","a","b","b"])
    assert r["loocv_rmse"] < .01 and r["block_rmse"] == pytest.approx(1.)
    assert r["predictions"] == pytest.approx([.5])
    with pytest.raises(ValueError,match="duplicate"):
        spatial.idw_interpolate([[0],[0]],[1,2],[[0]])


def test_rolling_zero_denominator_and_negligible_units():
    a = fc.rolling_cv_evaluate([1,2,3,0,0,0,0],lambda t,h:[1e-10]*h,horizon=2,initial_train=3)
    assert a["mape_pct"] is None and a["r2"] is None and a["overlapping_targets"]
    assert a["rmse"] == pytest.approx(1e-10,abs=1e-15) and a["smape_pct"] == 200
    residual = np.sin(np.arange(5100))
    d = fc.residual_diagnostics(residual*1e-10)
    assert d["shapiro_n"] == 0 and d["normal_pass"] is None
    assert d["lag1_autocorr"] == pytest.approx(np.cos(1),abs=.001)
    with pytest.raises(ValueError):
        fc.conformal_prediction_interval([1.,2.],[1.,2.],[3.],test_true=[1.,2.])
