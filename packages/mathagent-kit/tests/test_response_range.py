from fractions import Fraction as F
import math
import random

import pytest

from mathagent_kit import laboratory as lab, dynamics


screen=lab.function("range_bound.screen")


def inspect(law,interval,y=0,tol=0):
    return screen(law,dict(a=interval),[dict(inputs={},y=y)],tol,"1")


@pytest.mark.parametrize("law,fn,interval",[
    ("exp(a)",math.exp,[-120,5]),
    ("sqrt(a**2+1)",lambda a:math.hypot(a,1),[-5,6]),
    ("log(a)",math.log,[.25,2]),
    ("2**2/a",lambda a:4/a,[-4,-.1]),
    ("-a**-3",lambda a:-a**-3,[1,2]),
    ("abs(a)*cos(a)",lambda a:abs(a)*math.cos(a),[-3,6]),
    ("sqrt(a)+sin(a)",lambda a:math.sqrt(a)+math.sin(a),[0,12])])
def test_enclosure_contains_independent_samples(law,fn,interval):
    r=inspect(law,interval)
    rng=random.Random(31)
    lo,hi=map(F,r["rows"][0]["enclosure"])
    for a in interval+[rng.uniform(*interval) for _ in range(1000)]:
        assert float(lo)<=fn(a)<=float(hi)


def test_exact_tie_and_beyond_float_literal():
    assert inspect("a+0.2",[0,.1],.4,.1)["status"]=="not_refuted"
    r=inspect("a+.200000000000000000000001",[0,.1],'.2',0)
    assert r["status"]=="refuted" and F(r["sse_floor"])==F(1,10**48)
    # A joint solution may not exist although each row is compatible.
    q=screen("a",dict(a=[0,1]),[dict(inputs={},y=v) for v in [0,1]],0,"units")
    assert q["status"]=="not_refuted"


@pytest.mark.parametrize("law",["1/a","a**-2","a**0","sqrt(a)","log(a)","exp(100*a)"])
def test_danger_or_domain_uncertainty_is_not_a_rejection(law):
    r=inspect(law,[-1,1],10**6)
    assert r["unresolved"]==[0] and r["status"]=="unresolved"


@pytest.mark.parametrize("law",["a**80","getattr(a,'id')","a if False else 0","a.imag","a***1","a + True"])
def test_reject_non_arithmetic(law):
    with pytest.raises(ValueError):
        inspect(law,[0,2])


def test_declared_calibration_contract_and_no_peeking():
    p=dynamics.examples()["inverse_fit"]
    p["observations"][0]["y"]=20
    r=dynamics.check(dict(p,calibration_tolerance=.5))
    assert not r["ok"] and r["optimizer"]=="not_started"
    assert r["range_check"]["disjoint"]==[0]
    p["observations"][-1]["y"]=-100
    assert dynamics.check(dict(p,calibration_tolerance=.5))==r
    assert "estimates" in dynamics.check(p)
    with pytest.raises(ValueError):
        dynamics.check(dict(p,calibration_tolerance=-1))
