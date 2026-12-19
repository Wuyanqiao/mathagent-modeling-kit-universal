import numpy as np
import pytest

from mathagent_kit import laboratory

ode = laboratory._load("ode_calibrate")
fit = ode.fit_ode_parameters
propagate = ode.mc_ode_uncertainty
times = np.linspace(0., 2., 11)


def rate(t, y, p):
    return [sum(p)]


def test_estimate_and_uncertainty_against_analytic_fixed_intercept():
    observed = 1.6 * times + .03 * np.cos(7 * times)
    slope = observed @ times / (times @ times)
    residual = (slope * times - observed)[1:]
    se = np.sqrt((residual @ residual) / ((len(times) - 2) * (times @ times)))
    r = fit(rate, times, observed, [0], [1.])
    assert r["ok"] and r["diagnostics"]["df"] == 9
    assert r["theta"] == pytest.approx([slope], rel=1e-8)
    assert r["theta_se"] == pytest.approx([se], rel=1e-6)
    assert r["by_state"][0]["initial_mismatch"] == pytest.approx(-.03)
    observed[0] = -1000.
    r2 = fit(rate, times, observed, [0], [1.])
    assert r2["theta_se"] == pytest.approx(r["theta_se"])
    assert r2["r2"] == pytest.approx(r["r2"])


def test_flat_ridge_bound_and_short_record_are_not_precise_estimates():
    r = fit(rate, times, times + .002, [0], [.4, .4])
    assert r["diagnostics"]["scaled_jacobian_rank"] == 1
    assert r["theta_se"] is None
    r = fit(rate, times, times, [0], [.3], bounds=(0, .7))
    assert "active_bound" in r["diagnostics"]["se_withheld"]
    r = fit(rate, [0, 1], [0, 1], [0], [.3])
    assert r["theta_se"] is None and r["r2"] is None


def test_solver_failure_not_a_large_finite_data_value():
    with pytest.raises(ValueError, match="derivative"):
        fit(lambda t, y, th: [np.nan], times, np.full_like(times, 1e6), [0], [1.])


def test_unequal_response_units_and_small_rates():
    def rhs(t, y, p):
        return [p[0], -1e8 * p[0]]

    observed = np.column_stack([times * 3e-9, -times * .3])
    with pytest.raises(ValueError, match="response_scale"):
        fit(rhs, times, observed, [0, 0], [1e-8])
    r = fit(rhs, times, observed, [0, 0], [1e-8], response_scale=[1e-8, 1])
    assert r["ok"] and r["theta"] == pytest.approx([3e-9], abs=1e-16)
    assert r["r2"] is None and r["by_state"][0]["r2"] > .99999


def test_ensemble_has_explicit_denominator_and_failed_draws():
    r = propagate(rate, times, [0], [-.4], [0], n_samples=2)
    assert r["valid_runs"] == 2 and r["q50"][-1] == pytest.approx(-.8)
    r = propagate(rate, times, [0], [-.4], [0], n_samples=3, clip_min=0)
    assert r["clipped_runs"] == 3 and r["q50"][-1] == 0
    r = propagate(lambda t, y, th: [np.nan if th[0] < 0 else th[0]], times, [0],
                  [0], [1], n_samples=15)
    assert not r["ok"] and 0 < r["valid_runs"] < 15
    assert len(r["failed"]) + r["valid_runs"] == 15 and "conditional" in r["scope"]
    r = propagate(lambda t, y, th: [np.nan], times, [0], [0], [1], n_samples=1)
    assert r["q95"] is None and not r["ok"]


def test_covariance_is_used():
    r = propagate(rate, times, [0], [0., 1.], covariance=[[.1, -.1], [-.1, .1]], n_samples=10)
    assert r["q05"] == pytest.approx(times, abs=1e-7)
    with pytest.raises(ValueError):
        propagate(rate, times, [0], [0., 1.], covariance=[[.1, -.2], [-.2, .1]])
