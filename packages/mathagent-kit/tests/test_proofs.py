"""Synthetic proofs only. No competition workspace, network, solver or external CAS."""
from fractions import Fraction
import json

import pytest

from mathagent_kit import proofs


def certificate(key, **changes):
    return dict(proofs.guide()["examples"][key], **changes)


def verdict(p, status):
    original = json.dumps(p, sort_keys=True)
    result = proofs.check(p)
    assert result["kind"] == "proof_certificate"
    assert result["status"] == status, result
    assert result["ok"] is (status == "proved")
    assert result["scope"] and result["reason"]
    assert json.loads(json.dumps(result)) == result
    assert original == json.dumps(p, sort_keys=True)
    return result


@pytest.mark.parametrize("name", list(proofs.guide()["examples"]))
def test_all_published_examples_are_replayable(name):
    verdict(certificate(name), "proved")


def test_identity_uses_exact_coefficients_and_finds_a_witness_away_from_grid():
    verdict(certificate("identity", lhs="(x+d)/3 - x/3", rhs="d/3"), "proved")
    roots = "(x+2)*(x+1)*x*(x-1)*(x-2)*(x-3)*(x-4)"
    result = verdict(certificate("identity", lhs=roots+"*d/100000000000000000000000", rhs=0), "counterexample")
    x, d = [Fraction(result["witness"][k]) for k in ("x", "d")]
    diff = (x+2)*(x+1)*x*(x-1)*(x-2)*(x-3)*(x-4)*d/10**23
    assert diff == Fraction(result["lhs_minus_rhs"]) != 0


def test_automatic_lower_bound_requires_positive_margin_for_strict_claim():
    p = certificate("strict", lhs="(x/3-2*y-1)**2+1/100", rhs=0)
    r = verdict(p, "proved")
    assert r["lower_bound"] == "1/100"
    assert r["decomposition"]["squares"] == [{"weight":"1/9", "constant":"-3", "linear":{"x":"1","y":"-6"}}]
    verdict(dict(p, lhs="(x-y)**2"), "counterexample")
    verdict(dict(p, lhs="x**6+y**4", relation=">="), "proved")
    verdict(dict(p, lhs="x**2-y**2"), "counterexample")
    verdict(dict(p, lhs="x*y"), "counterexample")


def test_box_factors_checked_against_domain_and_claim():
    p = certificate("sos")
    verdict(dict(p, bounds={}), "invalid")
    verdict(dict(p, bounds={"x": [0, 2]}), "counterexample")
    verdict(dict(p, bounds={"x": [0, "1/2"]}), "inconclusive")
    verdict(dict(p, relation=">"), "counterexample")
    verdict(dict(p, relation=">", margin="1/11", rhs="-1/11"), "proved")
    verdict(dict(p, margin="-1/11", rhs="1/11"), "invalid")
    verdict(dict(p, lhs="-(x-y)**2", terms=[dict(square="x-y", weight=-1)]), "invalid")
    verdict(dict(p, terms=[dict(square="x-y", factors=["c:hi"])]), "invalid")
    verdict(dict(p, terms=[dict(square="x-y", factors=["x:lo*x:hi"])]), "invalid")


def test_mismatched_certificate_does_not_refute_true_inequality():
    p = certificate("sos", terms=[dict(square="x-y", weight="1/2")])
    r = verdict(p, "inconclusive")
    assert "witness" not in r


def test_sampling_does_not_prove_and_only_in_domain_points_refute():
    # Tiny failing region deliberately missed by the fixed probe points.
    p = certificate("strict", variables=["x"], lhs="(x-1/7)**2", rhs="1/1000000", bounds={"x":[0, 1]})
    verdict(p, "inconclusive")
    verdict(dict(p, probes=[{"x":-1}]), "invalid")
    verdict(dict(p, probes=[{"y":1}]), "invalid")
    r = verdict(dict(p, probes=[{"x":"1/7"}]), "counterexample")
    assert r["witness"] == {"x":"1/7"} and r["lhs_minus_rhs"] == "-1/1000000"


def test_lp_requires_exact_primal_and_dual_feasibility_and_zero_gap():
    p = certificate("lp_optimality", A=[[3]], b=[1], c=[1], x=["1/3"], y=["1/3"])
    assert verdict(p, "proved")["upper_bound"] == "1/3"
    r = verdict(dict(p, x=["333333333333333333/1000000000000000000"]), "inconclusive")
    assert r["gap"] == "1/3000000000000000000"
    verdict(dict(p, x=["333333333333333334/1000000000000000000"]), "counterexample")
    verdict(dict(p, x=[-1]), "counterexample")
    verdict(dict(p, y=[-1]), "inconclusive")
    verdict(dict(p, y=[0], x=[0]), "inconclusive")
    verdict(dict(p, y=[1], x=[1]), "counterexample")
    verdict(dict(p, A=[[1,0],[2]]), "invalid")
    verdict(dict(p, A=[[1,0]]), "invalid")
    verdict(dict(p, sense="min"), "invalid")
    verdict(dict(p, y=[1/3]), "invalid")
    verdict(dict(p, b=["1/0"]), "invalid")


def test_farkas_strict_separation_and_nonnegativity():
    p = certificate("lp_infeasible")
    assert verdict(p, "proved")["bTy"] == "-1/2"
    verdict(dict(p, b=[2,-1]), "inconclusive")  # bᵀy == 0
    verdict(dict(p, y=[0,1]), "inconclusive")  # Aᵀy < 0
    verdict(dict(p, A=[[-1],[-1]], y=[-1,0]), "inconclusive")  # y < 0


@pytest.mark.parametrize("expr", [
    "__import__('os')", "open(x)", "x.real", "x**d", "x**-2", "x**(2**16)",
    "x**99999999", "(x**16)**16", "x/x", "1/(x-x)", "1/0", "x//2", "3.14", "1e8",
    "unknown", "x^2", "True", "1"*90, "1"*2000, " "*25, "-"*80+"1",
    "(a+b+c+d+e+f+g+x)**16", "(123456789012345678901234567890123456789012345**16)",
])
def test_rejects_unsafe_syntax_nonpolynomials_and_large_expansions(expr):
    verdict(certificate("identity", variables=list("abcdefgx"), lhs=expr, rhs=expr), "invalid")


def test_no_unsupported_or_silent_assumptions():
    p = proofs.example()
    verdict(dict(p, method="proof_by_simulation"), "inconclusive")
    verdict(dict(p, tolerance=1), "invalid")
    verdict(dict(p, variables=["x","x"]), "invalid")
    verdict(dict(p, lhs=True), "invalid")
    verdict(dict(p, lhs=1 << 4000), "invalid")
    verdict(dict(p, lhs=[]), "invalid")
    verdict(dict(p, lhs=[[[[[[[[1]]]]]]]]), "invalid")
    verdict(dict(p, lhs=["a"]*2000), "invalid")
    verdict(dict(p, lhs=["x"*1024]*100), "invalid")
    verdict(dict(p, lhs=""), "invalid")
    verdict(dict(p, method="sos", relation="<"), "invalid")
    verdict(dict(p, method="lp_optimality"), "invalid")
    verdict([], "invalid")
