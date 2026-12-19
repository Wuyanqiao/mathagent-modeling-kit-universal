from mathagent_kit import laboratory as lab,material_validators as mv
import pytest

curves=lab.function("interpolation_lab.compare")
sites=lab.function("interpolation_lab.scattered")


def test_analytic_extremum_between_queries():
    p=lab.examples()["interpolant_audit"]
    p["queries"]=[-1,0,1,2,3,4]
    q=curves(**p)["methods"]
    assert not q["linear"]["violations"] and not q["pchip"]["violations"]
    cubic=q["not-a-knot"]
    assert cubic["samples"]==[None,0,1,1,0,None]
    assert cubic["maximum"]==pytest.approx(dict(x=1.5,value=1.125))
    assert cubic["sampled_maximum"]==1 and cubic["largest_overshoot"]["segment"]==1
    assert cubic["left_derivative"]==pytest.approx(1.5)
    assert cubic["right_derivative"]==pytest.approx(-1.5)
    assert cubic["integral"]==pytest.approx(2.25)


def test_support_limits_and_crosscheck():
    p=lab.examples()["interpolant_audit"]
    assert curves(**dict(p,max_gap=1))["interior_unsupported"]==[1,2]
    assert curves(**p)["interior_tested"]==[1,2]
    for override in (dict(y=[0,1,None,0]),dict(max_gap=.5),dict(x=[0,1,1,2]),
                     dict(interval=[0,4]),dict(methods=["bad"])):
        with pytest.raises(ValueError):
            curves(**dict(p,**override))


def test_triangle_and_outside_queries():
    p=lab.examples()["planar_support"]
    a,b,c=sites(**p)["points"]
    assert a["value"]==1 and a["support"]==[0]
    assert b["value"]==pytest.approx(1.8)
    assert c["status"]=="outside_hull" and c["value"] is None
    assert sites(**dict(p,max_edge=1))["counts"]["unsupported_gap"]==1
    for t in ([[0,1],[0,1],[1,2]],[[0,1],[1,1],[2,1]]):
        with pytest.raises(ValueError):
            sites(**dict(p,points=t))


@pytest.mark.parametrize("method",["linear","not-a-knot","four-point"])
def test_independent_reconstruction(method):
    p=dict(x=[0,1,2,5,7,8],y=[1,3,5,11,15,17],queries=["2/3"],values=["2.3333"],
           method=method,integral="72",digits=4)
    assert mv.interpolant(p)==(True,True,2)
    assert mv.interpolant(dict(p,integral="72.001"))==(False,False,2)
    spec=dict(x=p["x"],y=p["y"],coefficients=[0,2,1],digits=5)
    assert mv.polynomial_ls(spec)==(True,True,3)
    assert mv.polynomial_ls(dict(spec,coefficients=[0,2,2]))==(False,False,3)
