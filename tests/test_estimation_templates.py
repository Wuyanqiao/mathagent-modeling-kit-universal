import numpy as np
import pytest
from mathagent_kit import laboratory as lab

a=lab._load("estimation_templates")


def test_stationary_vector_recursion_and_rank():
    m=np.array([[.4,.1],[-.3,.7]])
    x=[np.array([2.,4.])]
    for _ in range(12):
        x.append(m@x[-1]+1.)
    r=a.vector_lags(x[:-2],order=1,steps=2,regular_released=True)
    np.testing.assert_allclose(r["predictions"],x[-2:])
    assert r["stable"] and r["spectral_radius"]==pytest.approx(np.sqrt(.31))
    with pytest.raises(ValueError):
        a.vector_lags(np.ones((9,2)),order=1,steps=1,regular_released=True)


def test_no_early_ceiling_support():
    times=np.arange(0,20,dtype=float)
    y=10/(1+np.exp(-.6*(times-8)))
    opts=dict(starts=[[9,.7,6],[12,.3,10]],lower=[.1,.01,1],upper=[20,1,18])
    r=a.saturation(times[:-2],y[:-2],times[-2:],**opts)
    assert r["best"]["candidate"]==pytest.approx(y[-2:]) and r["local_support"]
    short=a.saturation(times[:5],y[:5],times[-2:],**opts)
    assert not short["local_support"]
    with pytest.raises(ValueError):
        a.saturation(times,y[::-1],[21.],**opts)


def test_combination_has_frozen_base_clock():
    opts=dict(predictions=[[1,3],[3,1],[1,3]],outcomes=[1.5,2.5,1.5],
              forecast=[[2,6]],origin=[1,2,3],label_release=[2,3,4],
              trained_until=[[0,1],[1,1],[2,2]],cutoff=4,ridge=0.)
    r=a.stack(**opts)
    assert r["weights"]==pytest.approx([.75,.25]) and r["predictions"]==pytest.approx([3])
    assert r["equal"]==[4] and r["simplex_gap"]<1e-6
    with pytest.raises(ValueError):
        a.stack(**dict(opts,cutoff=3))
    opts["trained_until"][0][1]=2
    with pytest.raises(ValueError):
        a.stack(**opts)


def test_time_and_unit_effects_do_not_identify_constants_within_units():
    i,t=np.indices((7,5)).reshape(2,-1)
    z=i*t
    y=7*i+4*t-3*z
    r=a.two_way(z[:,None],y,i,t)
    assert r["slopes"]==pytest.approx([-3]) and r["df"]==23
    with pytest.raises(ValueError):
        a.two_way(i[:,None],y,i,t)


def test_pinball_against_line_through_pairs():
    x=np.array([1.,2,4,5,6,11])
    y=np.array([2.,8,12,16,11,38])
    for q in [.1,.4,.6,.9]:
        r=a.quantile(x[:,None],y,q=q)
        def loss(i,j):
            residual=y-y[i]-(x-x[i])*(y[j]-y[i])/(x[j]-x[i])
            return np.maximum(q*residual,(q-1)*residual).mean()
        assert r["mean_loss"]==pytest.approx(min(loss(i,j) for i in range(6) for j in range(i)))
    with pytest.raises(ValueError):
        a.quantile(x[:,None],y,q=1)


def test_risk_set_ties_and_incomplete_curve():
    kw=dict(independent_censoring=True,unit="hours")
    r=a.survival([1,1,2,4],[1,0,1,0],**kw)
    assert r["curve"][-1]["survival"]==pytest.approx(3/8)
    assert r["median"]==2
    assert a.survival([1,2,3],[0,0,0],**kw)["median"] is None
    with pytest.raises(ValueError):
        a.survival([1],[2],**kw)


def test_spatial_support():
    x=np.arange(8.)[:,None]
    r=a.geographic(x,1+3*x[:,0],x,[[3.],[300.]],unit="km",bandwidth=2)
    assert r["local"][0]["coefficients"]==pytest.approx([1,3])
    assert r["local"][1]["coefficients"] is None
    with pytest.raises(ValueError):
        a.geographic(x,x[:,0],x,[[3]],unit="km",bandwidth=0)


@pytest.mark.parametrize("method",["kmeans","mixture","dbscan"])
def test_block_stability_separates_noise(method):
    x=np.r_[np.arange(6),np.arange(20,26)][:,None]
    kwargs=dict(method=method,settings=dict(k=2,seed=3) if method!="dbscan"
                else dict(radius=2,min_samples=2),scaling="native",omit=[0,10])
    r=a.partition(x,**kwargs)
    assert r["compared"]==10 and r["assigned_ari"]==1
    with pytest.raises(ValueError):
        a.partition(x,**dict(kwargs,omit=[1,1]))


def test_reference_based_flags_do_not_depend_on_other_scored_observations():
    x=np.arange(40.)[:,None]
    opts=dict(seeds=[0,1],reference_quantile=.9)
    r=a.rarity(x,[[20],[64]],**opts)
    assert r["frequency"][0]==0 and r["frequency"][1]==1
    b=a.rarity(x,[[20]],**opts)
    assert b["trials"][0]["scores"][0]==r["trials"][0]["scores"][0]
    with pytest.raises(ValueError):
        a.rarity([[1]]*5,[[1]],**opts)


def test_gradient_boosting_uses_same_fold_protocol_and_released_labels():
    p=lab.examples()["classification_trials"]
    r=lab.function("statistics_lab.binary_challenge")(**dict(p,candidates=["gbdt"]))
    assert r["status"]=="scored" and r["development"]["gbdt"]
    s=lab.examples()["conditional_forecast"]
    c=dict(model="gbdt",name="shallow",trees=1,leaf=1,depth=1,rate=1.,seeds=[21])
    f=lab.function("statistics_lab.rolling_regression")
    r=f(**dict(s,candidates=[c]))
    fold=r["development"][0]
    # Least-squares split into the first two and last two targets in released rows.
    assert fold["runs"]["shallow"]["prediction"]==pytest.approx(4.)
    with pytest.raises(ValueError):
        f(**dict(s,candidates=[dict(c,depth=0)]))


def test_small_network_replay_uses_previous_outcomes_only():
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    p=lab.examples()["conditional_forecast"]
    candidate=dict(name="small",model="mlp",width=2,iterations=1000,seeds=[21,117],alpha=.1)
    f=lab.function("statistics_lab.rolling_regression")
    r=f(**dict(p,candidates=[candidate]))
    base=p["data"]
    x,y=np.array(base["x"]),np.array(base["y"])
    sx,sy=StandardScaler().fit(x[:4]),StandardScaler().fit(y[:4,None])
    checks=[]
    for seed in candidate["seeds"]:
        estimator=MLPRegressor(hidden_layer_sizes=(2,),activation="tanh",solver="lbfgs",random_state=seed,
                               max_iter=1000,max_fun=20000,alpha=.1)
        estimator.fit(sx.transform(x[:4]),sy.transform(y[:4,None]).ravel())
        checks.append(sy.inverse_transform(estimator.predict(sx.transform(x[4:5]))[:,None])[0,0])
    assert r["development"][0]["runs"]["small"]["prediction"]==pytest.approx(np.mean(checks))
