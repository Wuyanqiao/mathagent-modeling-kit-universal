"""Synthetic linear thermal networks, with analytical or independent reference solutions."""
import json
import math

import pytest

from mathagent_kit import physics

np = pytest.importorskip("numpy")


def numerical_case(**changes):
    p = physics.example()
    del p["holdout"], p["max_holdout_rmse_K"]
    return dict(p, **changes)


def test_transient_example_forcing_switch_and_holdout_are_replayable():
    p = physics.guide()["example"]
    before = json.dumps(p)
    result = physics.check(p)
    assert result["ok"] and result["kind"] == "physical_replay"
    assert result["max_temperature_error_K"] < 1e-11
    assert result["source_J"] == 8
    assert result["boundary_J"] == pytest.approx(sum(p["reported_K"][-1])-sum(p["initial_K"])-8)
    assert result["holdout"]["status"] == "passed"
    assert result["holdout"]["replay_rmse_K"] == pytest.approx(.04050985702278)
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    assert json.dumps(p) == before


def test_unequal_capacity_insulated_network_has_zero_mode():
    # C = (1,3), G=3/2. Weighted mean is constant, difference decays as exp(-2t).
    times = [0, .01, 1.5]
    p = numerical_case(capacity_J_K=[1, 3], links_W_K=[[0, 1, 1.5]],
                       initial_K=[306, 298], time_s=times,
                       boundary_W_K=[0, 0], power_W=[[0, 0], [0, 0]],
                       reported_K=[[300+6*math.exp(-2*t), 300-2*math.exp(-2*t)] for t in times])
    result = physics.check(p)
    assert result["ok"]
    assert result["max_node_residual_J"] < 1e-10
    assert result["boundary_J"] == result["source_J"] == 0.
    assert result["holdout"]["status"] == "not_supplied" and result["warnings"]


def test_insulated_uniform_heating_conserves_total_energy():
    p = numerical_case(initial_K=[300, 300], boundary_W_K=[0, 0], power_W=[[2, 2], [1, 1]],
                       reported_K=[[300, 300], [302, 302], [304, 304]])
    result = physics.check(p)
    assert result["ok"] and result["source_J"] == 8. and result["boundary_J"] == 0.


def test_different_capacities_heat_sinks_and_multiple_boundaries_vs_matrix_exponential():
    expm = pytest.importorskip("scipy.linalg").expm
    # Independent augmented matrix exponential in the original state coordinates.
    op = np.array([[-4., 1., 0.], [1., -3., 2.], [0., 2., -3.]])
    c, h = np.array([3., 1., 2.]), np.array([3., 0., 1.])
    times = [0, .000001, 1.7, 20.]
    temps = [[295., 299., 302.]]
    power = [[-1, 0, 2], [0, 0, 10], [1, 1, 1]]
    ambient = [[300, 300, 301], [305, 300, 300], [306, 300, 302]]
    for k, dt in enumerate(np.diff(times)):
        augmented = np.zeros((4, 4))
        augmented[:3, :3] = op / c[:, None]
        augmented[:3, -1] = (h * ambient[k] + power[k]) / c
        temps.append((expm(dt*augmented) @ np.array(temps[-1]+[1.]))[:3].tolist())
    p = numerical_case(time_s=times, capacity_J_K=c.tolist(), boundary_W_K=h.tolist(),
                       links_W_K=[[0, 1, 1], [1, 2, 2]], power_W=power,
                       ambient_K=ambient, reported_K=temps, initial_K=temps[0])
    result = physics.check(p)
    assert result["ok"] and result["max_temperature_error_K"] < 1e-9
    assert result["max_node_residual_J"] < 1e-9


def test_cancelling_node_errors_pass_total_energy_but_fail_each_node():
    p = numerical_case(max_temperature_error_K=1)
    p["reported_K"][1][0] += .25
    p["reported_K"][1][1] -= .25
    result = physics.check(p)
    assert not result["ok"]
    assert result["max_global_residual_J"] < 1e-10 and abs(result["net_residual_J"]) < 1e-10
    assert result["max_node_residual_J"] == pytest.approx(.25)


def test_bad_initial_and_boundary_values_do_not_restart_replay_from_submitted_state():
    p = numerical_case(max_energy_error_J=20)
    p["reported_K"][0][0] += 1
    result = physics.check(p)
    assert not result["ok"] and result["worst_temperature"]["step"] == 0
    p = numerical_case()
    p["ambient_K"][0][1] += 1
    result = physics.check(p)
    assert not result["ok"] and result["worst_temperature"]["node"] == 1


def test_correct_numerical_trajectory_can_fail_holdout():
    p = physics.example()
    p["holdout"][1]["observed_K"] += 1
    result = physics.check(p)
    assert not result["ok"] and result["holdout"]["status"] == "failed"
    assert result["max_temperature_error_K"] < 1e-10


def test_matching_observations_cannot_hide_bad_forcing():
    p = physics.example()
    p["power_W"][1][1] += 2
    result = physics.check(dict(p, max_energy_error_J=10, max_temperature_error_K=10))
    assert not result["ok"] and result["holdout"]["status"] == "failed"
    assert result["holdout"]["reported_rmse_K"] < .1 < result["holdout"]["replay_rmse_K"]


@pytest.mark.parametrize("changes", [
    {"capacity_J_K":[True, 2]}, {"capacity_J_K":[0, 2]}, {"time_s":[0, 1, 1]},
    {"initial_K":[0, -1]}, {"ambient_K":[[300, 0]]}, {"boundary_W_K":[1, -1]},
    {"links_W_K":[[0, 2, 1]]}, {"links_W_K":[[0, 0, 1]]}, {"links_W_K":[[0, 1, 0]]},
    {"links_W_K":[[0, 1, 1], [1, 0, 1]]}, {"max_energy_error_J":float("inf")},
    {"max_temperature_error_K":float("nan")}, {"capacity_J_K":[1e-25, 1.]},
    {"power_W":[[1, "2"], [1, 2]]}, {"initial_K":[1 << 2000, 1]},
    {"holdout":[]}, {"holdout":[{"step":0, "node":0, "observed_K":302}]},
    {"holdout":[{"step":1, "node":0, "observed_K":302}]*2},
    {"holdout":[{"step":-1, "node":0, "observed_K":302}]},
    {"holdout":[{"step":1, "node":2, "observed_K":302}]},
    {"holdout":[{"step":1, "node":0, "observed_K":-2}]},
    {"tolerance":1e10},
])
def test_invalid_inputs_rejected(changes):
    with pytest.raises(ValueError):
        physics.check(dict(physics.example(), **changes))


def test_holdout_limit_required_together_with_observations():
    with pytest.raises(ValueError):
        physics.check(numerical_case(max_holdout_rmse_K=1))
    with pytest.raises(ValueError):
        physics.check(numerical_case(holdout=physics.example()["holdout"]))
