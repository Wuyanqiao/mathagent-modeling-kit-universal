"""Exact tail probabilities of additive, finite, rational outcomes.

Support values can be negative. Each row is the marginal law of one
component, not a draw the planner may optimize after learning the outcome.
"""
from __future__ import annotations

from fractions import Fraction
from math import lcm, prod
import re


def _exact(x):
    if type(x) not in (int, str, float, Fraction) or not re.fullmatch(
            r"-?\d{1,16}(?:\.\d{1,16}|/[1-9]\d{0,15})?", str(x)):
        raise ValueError("Use an exact decimal, integer, or fractional string")
    return Fraction(str(x))


def _marginal(options):
    if not 1 <= len(options) <= 128:
        raise ValueError("Each component needs 1 to 128 distinct outcomes")
    row = {}
    for value, mass in options:
        v, p = _exact(value), _exact(mass)
        if v in row or not 0 < p <= 1:
            raise ValueError("Merge equal values first and omit impossible outcomes")
        row[v] = p
    if sum(row.values()) != 1:
        raise ValueError("Marginal probabilities must sum to one exactly")
    return sorted(row.items())


def _independent(rows):
    # Accumulate integer weights with a common denominator per component.
    # Keep both sum-product (event mass) and max-product (largest path).
    states, den = {Fraction(0): (1, 1, 1)}, 1
    work = 0
    for row in rows:
        scale = lcm(*(p.denominator for _, p in row))
        den *= scale
        work += len(states) * len(row)
        if den.bit_length() > 7000 or work > 1_500_000:
            raise ValueError("Exact convolution budget exceeded. Regroup or coarsen with error bounds")
        nxt = {}
        for value, p in row:
            weight = int(p * scale)
            for total, (mass, best, paths) in states.items():
                key = total + value
                old, top, count = nxt.get(key, (0, 0, 0))
                nxt[key] = (old + mass * weight, max(top, best * weight), count + paths)
                if len(nxt) > 20000:
                    raise ValueError("Too many distinct sums for exact convolution")
        states = nxt
    assert sum(r[0] for r in states.values()) == den
    return ({x: Fraction(v[0], den) for x, v in states.items()}, states, den)


def _common_rank(rows):
    # An explicit alternative joint law. Shared quantiles need not be extremal.
    jumps = {}
    start = sum(row[0][0] for row in rows)
    for row in rows:
        q = 0
        for (a, p), (b, _) in zip(row, row[1:]):
            q += p
            jumps[q] = jumps.get(q, 0) + b - a
    law, prev = {}, 0
    for q in sorted(jumps):
        law[start] = q - prev
        prev = q
        start += jumps[q]
    law[start] = 1 - prev
    return law


def additive_tail(components, threshold, *, dependence, unit, confidence="9/10",
                  include_law=False, rationale=None):
    """P(sum >= threshold), exact for a specified dependence model.

    components: [[[value, mass], ...], ...]. threshold in the same unit.
    dependence: "unknown" for bounds, "independent" for convolution, or
    "common_rank" for a shared Uniform(0,1) quantile across components.
    Declare the basis for any joint law. The guarantee is the largest
    attainable score t for which P(sum >= t) >= confidence.
    """
    if (not 1 <= len(components) <= 128 or not isinstance(unit, str) or not unit.strip()
            or type(include_law) is not bool or dependence not in ("unknown", "independent", "common_rank")):
        raise ValueError("Specify the common unit, finite components and dependence")
    if dependence != "unknown" and (not isinstance(rationale, str) or not rationale.strip()):
        raise ValueError("Explain why the assumed joint law is justified or hypothetical")
    rows = [_marginal(row) for row in components]
    t, q = _exact(threshold), _exact(confidence)
    if not 0 < q <= 1:
        raise ValueError("Confidence must be positive and no larger than one")
    if any(lcm(*(x.denominator for x in seq)).bit_length() > 3500
           for seq in ([v for row in rows for v, _ in row], [p for row in rows for _, p in row])):
        raise ValueError("Simplify marginal denominators first")
    lower = sum(r[0][0] for r in rows)
    upper = sum(r[-1][0] for r in rows)
    mean = sum(x * p for row in rows for x, p in row)
    if t <= lower:
        bounds = [1, 1]
    elif t > upper:
        bounds = [0, 0]
    else:
        # From E[S] <= t + (U-t) P(S>=t) and E[S] >= L + (t-L) P(S>=t).
        lo = max(0, (mean-t)/(upper-t)) if t < upper else 0
        hi = min(1, (mean-lower)/(t-lower))
        for row in rows:
            possible = sum(p for x, p in row if x + upper - row[-1][0] >= t)
            sufficient = sum(p for x, p in row if x + lower - row[0][0] >= t)
            hi, lo = min(hi, possible), max(lo, sufficient)
        bounds = [lo, hi]
    out = dict(unit=unit, dependence=dependence, rationale=rationale, threshold=str(t),
               event="sum >= threshold", marginal_mean=str(mean), confidence=str(q),
               marginal_outer_bounds=[str(x) for x in bounds],
               probability=None, guaranteed_value=None, variance=None, largest_path=None,
               event_paths=None, all_paths=None,
               limitation="Marginal bounds can be conservative. A joint law requires separate justification.")
    if dependence == "unknown":
        return out
    if dependence == "independent":
        law, details, divisor = _independent(rows)
        paths = [data for x, data in details.items() if x >= t]
        out["largest_path"] = str(Fraction(max((p[1] for p in paths), default=0), divisor))
        out["event_paths"] = sum(p[2] for p in paths)
        out["all_paths"] = prod(map(len, rows))
    else:
        law = _common_rank(rows)
    probability = sum((p for x, p in law.items() if x >= t), Fraction())
    tail = 0
    for value in sorted(law, reverse=True):
        tail += law[value]
        if tail >= q:
            out["guaranteed_value"] = str(value)
            break
    if not (sum(law.values()) == 1 and sum(x*p for x,p in law.items()) == mean
            and bounds[0] <= probability <= bounds[1]):
        raise ArithmeticError("Joint law failed marginal checks")
    out.update(probability=str(probability), variance=str(sum((x-mean)**2*p for x,p in law.items())))
    if include_law:
        out["law"] = [[str(x),str(p)] for x,p in sorted(law.items())]
    return out
