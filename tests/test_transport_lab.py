import json
from copy import deepcopy
import numpy as np
import pytest

from mathagent_kit import laboratory as lab, domain_checks

ev=lab._load("evolution")
tr=lab._load("transport")
D=("dirichlet",0)
N=("neumann",0)


def setup(v=1,w=1):
    return dict(boundaries=[{k:N for k in ["x-","x+","y-","y+"][:2*v]}]*w,
                units={"space":"m","time":"s","fields":["1"]*w},conductivity=1.)


@pytest.mark.parametrize("name,order",[("heun",2),("rk4",4)])
def test_nonautonomous_accuracy(name,order):
    errors=[]
    for n in (8,16,32,64,128,256):
        r=ev.ode(lambda t,y:-t*y,[1.],[0,1],method=name,max_step=1/n,exact=lambda t:[np.exp(-t*t/2)])
        assert r["steps"]==n
        errors.append(r["max_abs_error"][0])
    rates=np.log2(np.array(errors[:-1])/errors[1:])
    assert np.all(np.diff(errors)<0) and np.all(rates>0)
    assert np.max(np.abs(rates[-2:]-order))<.04
    if name=="heun":
        # Exact step multiplier through order h^3 minus the one-step Heun value:
        # -x^3 h^3/6. The accumulated coefficient is exp(-.5) integral_0^1 x^3/6 dx.
        # Check pre-asymptotic values too, using an independent closed product.
        for n,e in zip((8,16,32,64,128,256),errors):
            t=np.arange(n)/n
            one=1-t/n+(t**2-1)/(2*n*n)+t/(2*n**3)
            assert e==pytest.approx(np.prod(one)-np.exp(-.5),abs=2e-15)
        assert abs(rates[0]-2)>.3 and abs(rates[-1]-2)<.02
        assert errors[-1]*256**2==pytest.approx(np.exp(-.5)/24,rel=.01)


@pytest.mark.parametrize("solver",["heun","rk4","BDF","Radau"])
def test_linear_invariant_and_actual_clock(solver):
    p=lab.examples()["linear_response"]
    p.update(method=solver,times=[0,.2,.47,.49,.96,1.01])
    out=ev.linear_ode(**p)
    assert out["invariants"]["max_abs_drift"][0]<1e-12
    assert not out["negative"] and out["max_step"]<.051
    assert out["internal_time"][-1]==1.01
    assert abs(out["state"][-1][0]-np.exp(-1.01))<.00025
    with pytest.raises(ValueError,match="invariant"):
        ev.linear_ode(**dict(p,invariants=[[0,1]]))


def test_forced_exponential_and_failures():
    a=ev.linear_ode([[-100]],[1],[0,.25,.5],forcing=[5],method="BDF")
    b=ev.linear_ode([[-100]],[1],[0,.25,.5],forcing=[5])
    assert abs(a["state"][-1][0]-.05)<1e-8
    assert b["amplification"]>1 and b["max_abs_error"][0]>100
    c=ev.ode(lambda t,y:[1.],[0],[0,.125,1.01],method="heun",breakpoints=[.11])
    assert .11 in c["internal_time"] and c["state"][-1][0]==pytest.approx(1.01)
    with pytest.raises(ValueError):
        ev.ode(lambda t,y:[1.,2.],[0],[0,1])
    with pytest.raises(ValueError):
        ev.ode(lambda t,y:y,[0],[0,1],breakpoints=[2])


@pytest.mark.parametrize("scheme",["fv","fd"])
@pytest.mark.parametrize("dim",[1,2])
def test_heat_spatial_and_balance(scheme,dim):
    err=[]
    for n in (8,16):
        r=tr.heat_mode([n]*dim,length=[2]*dim,horizon=.05,steps=5,scheme=scheme)
        assert r["max_discrete_balance"]<2e-13 and r["final_time"]==.05
        err.append(r["final_max_error"])
    assert 3.6<err[0]/err[1]<4.5


def test_stability_is_stencil_specific():
    x=np.linspace(0,1,6)
    y=np.linspace(0,1,11)
    for dt in (.0041,.008):
        with pytest.raises(ValueError,match="CFL"):
            tr.diffusion([x,y],[0,dt],1,theta=0,**setup(2),scheme="fd")
    s=tr.diffusion([x,y],[0,.004],1,theta=0,**setup(2),scheme="fd")
    assert np.isclose(s["steps"][0]["explicit_cfl"],1)
    test=dict(theta_x=1.3,theta_y=1.1,cx=.47,cy=.5)
    assert tr.advection_gain(**test,scheme="lax_wendroff")["counterexample"]
    assert not tr.advection_gain(**test,scheme="lax_friedrichs")["counterexample"]


@pytest.mark.parametrize("scheme",["fv","fd"])
def test_wall_flux_sign_and_resistance(scheme):
    x=np.linspace(0,2,10)
    # u=3+x, k=2. At x=0 the outward flux is 2. At x=2 it is -2.
    d=setup()
    d.update(boundaries=[{"x-":("neumann",2),"x+":("robin",4,5.5)}],conductivity=2)
    out=tr.diffusion([x],[0,.1,.7],lambda p:3+p[0],**d,scheme=scheme,theta=1)
    assert np.abs(out["state"][-1]-out["state"][0]).max()<2e-13
    assert np.abs(out["steps"][-1]["inward"]).max()<2e-13
    # Independent two materials in series, continuous flux on a nonuniform mesh.
    if scheme=="fv":
        x=np.r_[0,.1,.24,.5,.9,1.]
        trial=tr.diffusion([x],[0,1],lambda p:np.where(p[0]<.5,p[0],.5+.25*(p[0]-.5)),
                           conductivity=lambda t,p,u:np.where(p[0]<.5,1.,4.),
                           boundaries=[{"x-":D,"x+":("dirichlet",.625)}],units=d["units"])
        np.testing.assert_allclose(trial["state"][-1],trial["state"][0],rtol=1e-12)


@pytest.mark.parametrize("radial",[0,1,2])
def test_moving_storage_choice(radial):
    x=[np.linspace(0,1,11)]
    controls=dict(**setup(),radial=radial,stretch=lambda t:1-t/2,record_every=3)
    comoving=tr.diffusion(x,[0,.4,.9,1],1.,frame="material",**controls)
    inventory=tr.diffusion(x,[0,.4,.9,1],1.,frame="conservative",**controls)
    assert comoving["state"].shape[0]==2 and len(comoving["steps"])==3
    np.testing.assert_allclose(comoving["state"][-1],1.,atol=1e-12)
    np.testing.assert_allclose(inventory["state"][-1],2**(radial+1),atol=1e-12)
    assert inventory["steps"][-1]["inventory"]==pytest.approx([1/(radial+1)])
    assert np.abs(comoving["steps"][-1]["storage_vs_inventory"][0])>.2


@pytest.mark.parametrize("d",[1,2])
def test_nonlinear_newton_picard_and_independent_response(d):
    x=[np.linspace(0,1,9)]*d
    opts=setup(d,2)
    opts.update(conductivity=lambda t,p,u:.02+.1*u[::-1]**2,
                source=lambda t,p,u:np.stack([u[1]**2,-u[1]**2]))
    times=np.linspace(0,.1,6)
    runs=[tr.diffusion(x,times,[2,1],solver=alg,**opts) for alg in ("picard","newton")]
    y=1
    for h in np.diff(times):
        y=(np.sqrt(1+4*h*y)-1)/(2*h)
    for r in runs:
        assert np.abs(r["state"][-1,1]-y).max()<1e-9
        assert np.abs(r["state"][-1,0]+y-3).max()<1e-9
    assert runs[1]["steps"][-1]["iterations"]<runs[0]["steps"][-1]["iterations"]


def test_nonphysical_and_failure_record():
    x=[np.linspace(0,1,5)]
    with pytest.raises(ArithmeticError,match="No step"):
        tr.diffusion(x,[0,1],1,source=lambda t,x,u:-4*u,**setup(),max_iter=5)
    out=tr.diffusion(x,[0,.05,.1],.05,source=-1,nonnegative=[0],**setup())
    assert out["negative"][0]==pytest.approx(-.05)
    with pytest.raises(ValueError,match="conflict"):
        tr.diffusion(x,[0,.1],1,conductivity=1,boundaries=[{"x-":D,"x+":N}],scheme="fd",units=setup()["units"])
    with pytest.raises(ValueError,match="symmetry"):
        tr.diffusion(x,[0,.1],1,conductivity=1,boundaries=[{"x-":D,"x+":N}],radial=2,units=setup()["units"])
    with pytest.raises(ValueError):
        tr.diffusion(x,[0,.1],1,**dict(setup(),conductivity=-1))


def test_string_nonzero_velocity():
    x=np.linspace(0,1,101)
    t=np.linspace(0,1,201)
    result=tr.wave(x,t,0,lambda x:np.pi*np.sin(np.pi*x),speed=1.)
    assert np.abs(result["state"][:,50]-np.sin(np.pi*t)).max()<.0002
    assert np.ptp(result["energy"])<5e-12
    with pytest.raises(ValueError,match="CFL"):
        tr.wave(x,[0,.012,.024],0,0,speed=1.)


def test_actual_tail_nested_and_independent():
    p=lab.examples()["grid_accuracy"]
    for i,r in enumerate(p["levels"]):
        r["grids"]["x"]=(np.linspace(0,1,2**(i+1)+1)**1).tolist()
    assert ev.refinement(**p)["numerically_supported"]
    bad=deepcopy(p)
    bad["levels"][-1]["grids"]["x"][-2]=.96
    with pytest.raises(ValueError,match="nested"):
        ev.refinement(**bad)
    bad=deepcopy(p)
    bad["levels"][1]["grids"]["t"]=[0,.6,1]
    with pytest.raises(ValueError,match="differ"):
        ev.refinement(**bad)
    assert ev.refinement(**dict(p,delivered=[3.751]))["delivered_mismatch"]
    p["levels"][-1]["values"]=[3.2]
    result=ev.refinement(**p)
    assert not result["accepted_extrapolation"] and result["unstable"]
    for row in p["levels"]:
        row["values"]=[1.]
    result=ev.refinement(**p)
    assert "order_unresolved" in result["flags"] and not result["numerically_supported"]


@pytest.mark.parametrize("kind",["linear_response","grid_accuracy","heat_equation"])
def test_replay_json_no_internal_jit(kind):
    p=dict(kind=kind,inputs=lab.examples()[kind])
    result=lab.run(p)["computed"]
    if kind=="grid_accuracy":
        p["claim"]={k:result[k] for k in ("method","uncertain_digits","delivered_mismatch","numerically_supported")}
    else:
        loss=max(result["max_abs_error"]) if kind=="linear_response" else result["worst_max_error"]
        p["claim"]=dict(max_error=loss,steps=result["steps"])
    assert domain_checks.check(json.loads(json.dumps(p,allow_nan=False)))["verified"]
    p["claim"].update(steps=0)
    assert not domain_checks.check(p)["verified"]


@pytest.mark.parametrize("theta",[0,.5,1])
@pytest.mark.parametrize("scheme",["fd","fv"])
def test_stationary_system_matches_full_rebuild(theta,scheme):
    grids=[np.linspace(0,2,9),np.linspace(-1,1,13)]
    t=[0,.001953125,.00390625,.005859375,.007]
    opts=setup(2)
    opts["boundaries"][0].update({"x-":("dirichlet",1),"y+":("robin",1.3,2.)})
    opts.update(source=.1,scheme=scheme,theta=theta)
    v=tr.diffusion(grids,t,lambda p:1+p[0],**opts)
    w=tr.diffusion(grids,t,lambda p:1+p[0],**dict(opts,conductivity=lambda t,p,u:1.))
    np.testing.assert_allclose(v["state"],w["state"],rtol=1e-12,atol=1e-12)
    assert v["reused_operator"] and not w["reused_operator"]
    assert v["static_factorizations"]==(0 if theta==0 else 2)
    assert not v["active_wall"]


@pytest.mark.parametrize("scheme",["fd","fv"])
def test_explicit_active_exchange_and_convergence(scheme):
    opts=setup()
    opts["boundaries"][0]["x+"]=("robin",-.5,0)
    with pytest.raises(ValueError,match="negative"):
        tr.diffusion([[0,.5,1]],[0,1],1,scheme=scheme,**opts)
    opts["boundaries"][0]["x-"]=("robin",.5,0)
    opts["boundaries"][0]["x+"]=("signed_robin",-.5,0)
    def truth(t,p):
        return np.exp(.5*p[0]+.25*t)
    e=[]
    for n in (8,16,32):
        out=tr.diffusion([np.linspace(0,1,n+1)],np.linspace(0,.2,n+1),
                         lambda p:truth(0,p),exact=truth,theta=.5,scheme=scheme,**opts)
        assert out["active_wall"]
        e.append(out["errors"][-1,0])
    assert 3.4<e[1]/e[2]<4.6
    opts["boundaries"][0]["x+"]=("signed_robin",-4,0)
    with pytest.raises(ValueError,match="refine"):
        tr.diffusion([[0,.5,1]],[0,.1],1,**opts)
