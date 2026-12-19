import math
import numpy as np
import pytest
from mathagent_kit import laboratory as lab,material_validators as mv

ev=lab._load("evolution")


@pytest.mark.parametrize("method",["heun","rk4","BDF","Radau"])
@pytest.mark.parametrize("equal",[False,True])
def test_declared_switch_one_sided(method,equal):
    def pulse(t,u):
        return [3 if (.375<=t<.625 if equal else .375<t<=.625) else -1]
    r=ev.ode(pulse,[1],[0,.5,.75,1],breakpoints=[.375,.625],max_step=.75,method=method)
    assert np.array(r["state"]).ravel()==pytest.approx([1,1,1.25,1],abs=2e-12)


def test_interior_and_endpoint_extrema():
    q=ev.turning_points(lambda t,z:[z[1],-z[0]],[2,0],[0,5*math.pi+.4],max_step=.15)
    assert q["resolved"]
    for r in q["trials"]:
        t=r["components"]["0"]
        assert t["maximum"]["value"]==pytest.approx(2)
        assert t["maximum"]["return_intervals"]==pytest.approx([2*math.pi])
        assert t["minimum"]["return_intervals"]==pytest.approx([2*math.pi]*2)
    q=ev.turning_points(lambda t,z:[-1],[1],[0,2],max_step=.1)
    t=q["trials"][0]["components"]["0"]
    assert t["maximum"]["endpoint"] and t["minimum"]["endpoint"]
    assert t["maximum"]["value"]==1 and t["minimum"]["value"]==pytest.approx(-1)


def test_do_not_call_flat_signal_periodic():
    r=ev.turning_points(lambda t,z:[0],[1],[0,2],max_step=.1)
    assert not r["resolved"] and not r["trials"][0]["components"]["0"]["turns"]


def test_boundary_trial_failed_guess_visible_and_distinct_eigenmodes():
    x=np.linspace(0,1,19)
    def system(u,y,p):
        return np.stack([y[1],-p[0]*y[0]])
    def bc(a,b,p):
        return np.array([a[0],b[0],a[1]-1])
    guesses=[dict(state=np.zeros((2,len(x))),parameters=[0])]
    for v in [math.pi,2*math.pi]:
        guesses.append(dict(state=[np.sin(v*x)/v,np.cos(v*x)],parameters=[v*v]))
    r=ev.boundary_trials(system,bc,x,guesses,tolerance=1e-7)
    assert r["converged"]==r["checked"]==2 and not r["trials"][0]["success"]
    for v,k in zip(r["trials"][1:],[1,2]):
        assert v["parameters"][0]==pytest.approx((k*math.pi)**2,rel=1e-7)
        assert v["boundary_error"]<1e-9 and v["max_scaled_defect"]<=1e-7


def test_modes_are_checked_component_by_component():
    p=dict(matrix=[[-3,0],[3,0]],initial=[1,0],end=1,
           modes=[dict(rate=-3,amplitude=[1,-1]),dict(rate=0,amplitude=[0,1])])
    assert mv.linear_modes(p)==(True,True,2)
    p["modes"][0]["rate"]=-2
    assert mv.linear_modes(p)==(False,False,2)
