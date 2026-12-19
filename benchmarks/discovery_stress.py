"""Offline equation search under noise and shift, with fixed controls and no retries.

Run with the kit Python. Every planned draw is retained. Threshold crossings on
linear and quadratic controls measure apparent improvements on one finite test
set, not a significance test or evidence of a novel mechanism.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from statistics import fmean
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mathagent_kit import discovery


SEED = 20261217
REPEATS = 5
FAMILIES = ("linear", "quadratic", "hinge", "saturation", "interaction",
            "hinge_shift", "saturation_shift", "interaction_shift")
NOISE = .15
MIN_GAIN = .02
SIZES = (56, 36, 48)


def _draw(family, seed):
    rng = np.random.default_rng(seed)
    kind = family.removesuffix("_shift")
    knot, half = rng.uniform(.23, .77), rng.uniform(.08, .65)

    def samples(part, size):
        lower = .5 if part == "test" and family.endswith("_shift") else 0.
        x = rng.uniform(lower, lower + 1, size)
        z = rng.uniform(.1, 1, size)
        hinge = np.maximum(0, x - knot)
        truth = {
            "linear": 1 + 3*x,
            "quadratic": 1 + x + 3*x*x,
            "hinge": 1 + x + 5*hinge,
            "saturation": 6*x/(x + half),
            "interaction": 1 + x + 6*hinge*z,
        }[kind]
        observed = truth + rng.normal(0, NOISE, size)
        return [dict(id=f"{seed}_{part}_{i}", y=float(v),
                     x=[float(x[i]), float(z[i])] if kind == "interaction" else [float(x[i])])
                for i, v in enumerate(observed)]

    fit = samples("fit", SIZES[0])
    cal = samples("calibration", SIZES[1])
    data = dict(features=["x", "z"] if kind == "interaction" else ["x"],
                fit=fit, calibration=cal, minimum_gain=MIN_GAIN, max_terms=2)
    plan = discovery.propose(data)
    frozen = deepcopy(plan)
    test = dict(kind="model_discovery", test=samples("test", SIZES[2]))
    result = discovery.evaluate(plan, data, test)
    if plan != frozen or not result["ok"] or result["n"] != SIZES[2]:
        raise ValueError("Changed plan, rejected verification or unexpected test size")
    return dict(family=family, seed=seed, reference=result["reference"], rmse=result["rmse"],
                reference_rmse=result["reference_rmse"], gain=result["gain"],
                meets_threshold=result["meets_threshold"], extrapolated=result["extrapolated"],
                passes_stability_checks=result["passes_stability_checks"], by_range=result["by_range"],
                drop_largest_contributor=result["drop_largest_contributor"])


def _summary(rows):
    valid = [row for row in rows if "error" not in row]
    n = len(valid)
    stats = dict(planned=len(rows), failed=len(rows) - n, evaluated=n)
    if n:
        improved = sum(r["gain"] > 1e-10 for r in valid)
        worse = sum(r["gain"] < -1e-10 for r in valid)
        passed = sum(r["meets_threshold"] for r in valid)
        stats.update(improved=improved, worse=worse, tied=n-improved-worse,
                     passes_stability_checks=sum(r["passes_stability_checks"] for r in valid),
                     meets_threshold=passed, below_threshold_rate=(n-passed)/n,
                     mean_rmse=fmean(r["rmse"] for r in valid),
                     mean_reference_rmse=fmean(r["reference_rmse"] for r in valid),
                     mean_gain=fmean(r["gain"] for r in valid),
                     worst_gain=min(r["gain"] for r in valid))
    return stats


def run():
    rows = []
    for i, family in enumerate(FAMILIES):
        for k in range(REPEATS):
            seed = SEED + i * REPEATS + k
            try:
                rows.append(_draw(family, seed))
            except (ValueError, ArithmeticError, RuntimeError, np.linalg.LinAlgError) as exc:
                rows.append(dict(family=family, seed=seed, error=str(exc)))
    nulls = _summary([r for r in rows if r["family"] in ("linear", "quadratic")])
    exceedances = nulls.get("meets_threshold", 0)
    overall = _summary(rows)
    return dict(ok=not overall["failed"], seed=SEED, repeats=REPEATS, sizes=SIZES, noise_sd=NOISE,
                minimum_gain=MIN_GAIN, overall=overall,
                by_family={f: _summary([r for r in rows if r["family"] == f]) for f in FAMILIES},
                negative_controls=dict(evaluated=nulls["evaluated"], apparent_false_positives=exceedances,
                                       rate=exceedances/nulls["evaluated"] if nulls["evaluated"] else None),
                scope="Same holdout RMSE for both frozen equations. Shift tests x in [0.5,1.5] after "
                      "training on [0,1]. Rates use evaluated draws. All failed draws are listed. "
                      "Negative controls have a known linear or quadratic truth. A crossing is descriptive "
                      "and may reflect sampling variation. No real-world or originality guarantee.",
                draws=rows)


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, allow_nan=False))
    raise SystemExit(0 if report["ok"] else 1)
