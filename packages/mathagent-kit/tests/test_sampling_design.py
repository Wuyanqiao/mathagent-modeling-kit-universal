from itertools import product
import json
import numpy as np
import pytest
from mathagent_kit import laboratory as lab, material_validators as mv

st=lab._load("statistics_lab")
rs=lab._load("resampling")
gray=lab._load("forecast_suite")


@pytest.mark.parametrize("size",range(1,8))
@pytest.mark.parametrize("stat",["median","mean","range","sd"])
def test_empirical_law_matches_all_strings(size,stat):
    x=[-3,0,0,1]
    opts=dict(ids=list("abcd"),statistic=stat,size=size,unit="mm",alpha=.2,
              independent_units=True,sources=["observed"]*4)
    if stat=="sd" and size==1:
        with pytest.raises(ValueError):
            rs.empirical(x,**opts)
        return
    r=rs.empirical(x,**opts)
    a=np.array(list(product(x,repeat=size)))
    d=dict(median=np.median,mean=np.mean,range=np.ptp,sd=lambda v,axis:v.std(axis,ddof=1))[stat](a,axis=1)
    assert r["resample_sd"]==pytest.approx(d.std())
    assert r["resample_mean"]==pytest.approx(d.mean())
    assert r["percentiles"]==pytest.approx(np.quantile(d,[.1,.9],method="inverted_cdf"))
    if size==4:
        assert r["mse_from_observed_statistic"]==pytest.approx(np.mean((d-r["estimate"])**2))


def test_units_forecast_and_tail():
    p=lab.examples()["resampling_law"]
    for delta in [dict(independent_units=False),dict(ids=list("abba")),
                  dict(sources=["observed"]*3+["modelled"]),dict(alpha=True)]:
        with pytest.raises(ValueError):
            rs.empirical(**dict(p,**delta))
    q=rs.empirical(**p,method="simulate",seed=32,repetitions=500,alpha=.002)
    assert q["simulation"]["expected_per_tail"]==.5
    assert q["simulation"]["dkw_brackets"][0][0] is None
    assert q["simulation"]["dkw_brackets"][1][1] is None


def test_intervals_and_hull():
    import statsmodels.api as sm
    p=dict(x=[[1,0],[1,1],[0,1],[.4,.9],[1,.2]],y=[1,7,5,4,2],
           queries=[[.5,.5],[.1,.1]],unit="g",target="individual")
    r=st.linear_intervals(**p)
    assert r["outside"]==[1]
    model=sm.OLS(p["y"],sm.add_constant(np.array(p["x"]))).fit()
    pred=model.get_prediction(sm.add_constant(np.array(p["queries"])))
    np.testing.assert_allclose([w["requested"] for w in r["rows"]],pred.conf_int(obs=True))
    np.testing.assert_allclose([w["mean"] for w in r["rows"]],pred.conf_int())
    with pytest.raises(ValueError):
        st.linear_intervals(**dict(p,y=[1,1,1,1,1]))
    with pytest.raises(ValueError):
        st.linear_intervals(**dict(p,target="response"))


def test_factoring_replication_and_block():
    a=np.arange(12).reshape(2,3,2)
    x=a+np.sin(a)
    r=st.factorial(x,["batch","time"],replication="independent")
    b=st.factorial(x,["batch","time"],replication="block")
    assert r["error"]["df"]==6 and b["error"]["df"]==5
    assert r["error"]["ss"]==pytest.approx(b["error"]["ss"]+b["blocks"]["ss"])
    col_mean=x.mean((0,2))
    assert r["terms"][1]["ss"]==pytest.approx(((col_mean-x.mean())**2).sum()*4)
    no=st.factorial(x[:,:,:1],["batch","time"],replication="none")
    assert no["tests_unavailable"]=="no_residual_df" and not any(t["p"] for t in no["terms"])
    main=st.factorial(x[:,:,:1],["batch","time"],replication="none",order=1)
    assert main["error"]["df"]==2
    assert main["error"]["ss"]==pytest.approx(no["terms"][-1]["ss"])
    assert main["terms"][-1]["p"] is None
    assert st.factorial(np.ones((2,3)),["t"],replication="independent")["tests_unavailable"]
    with pytest.raises(ValueError):
        st.factorial(x,["batch","time"],replication="none")


def test_refitted_test_and_ties():
    from scipy.stats import kstest
    x=np.array([1,3,7,11,12,20,23.])
    r=st.gaussian_check(x,resolution=0)
    assert r["statistic"]==pytest.approx(kstest((x-x.mean())/x.std(ddof=1),"norm").statistic)
    assert r["p"]==(r["exceed"]+1)/(1+r["samples"])
    x[-1]=x[0]
    with pytest.raises(ValueError,match="Ties"):
        st.gaussian_check(x,resolution=0)
    from scipy.special import ndtr
    distances=[abs((x<=i).mean()-ndtr((i+.5-x.mean())/x.std(ddof=1))) for i in range(-100,100)]
    assert st.gaussian_check(x,resolution=1)["statistic"]==pytest.approx(max(distances))
    v=st.gaussian_check([1,1,1,2],resolution=1)
    assert v["degenerate"] and v["p"] is None


def test_scale_free_grey_model():
    x=np.array([6,7,8,8.9,9.2,9.8,10,9.5,11])
    r=gray.gm11_forecast(x,3)
    for units in [1e-20,1.,1e18]:
        v=gray.gm11_forecast(x*units,3)
        assert v["posterior_error_C"]==pytest.approx(np.std(x-r["fitted"])/x.std())
        np.testing.assert_allclose(np.array(v["forecast"])/units,r["forecast"])
    c=gray.gm11_forecast([.2]*9,1)
    assert c["posterior_error_C"] is None and c["forecast"]==[.2]
    with pytest.raises(ValueError):
        gray.gm11_forecast(x,True)


def test_source_anova_and_fit():
    p=dict(groups=[[1,3],[2,4]],between="1",within="4",statistic="0.5",digits=[2,2,2])
    assert mv.one_factor(p)==(True,True,3)
    assert mv.one_factor(dict(p,within=5))==(False,False,3)
    q=dict(design=[[1,0],[1,1],[1,2]],response=[-1,1,3],coefficients=[-1,2],digits=3)
    assert mv.design_ls(q)==(True,True,2)
    assert mv.design_ls(dict(q,coefficients=[2,-1]))==(False,False,2)


def test_declared_test_and_sensitivity():
    from statsmodels.stats.oneway import anova_oneway
    groups={"a":[1,2,3],"b":[4,6,8,10],"c":[2,3,7,8]}
    options=dict(unit="km",primary="welch",independent_units=True)
    r=st.group_means(groups,**options)
    for name,value in [("welch","unequal"),("pooled","equal")]:
        alt=anova_oneway([np.array(v) for v in groups.values()],use_var=value)
        assert r["tests"][name]["p"]==pytest.approx(alt.pvalue)
    r=st.group_means(dict(groups,c=[1,1,1]),**options)
    assert r["decision_sensitive"] is None and not r["primary_available"]
    with pytest.raises(ValueError):
        st.group_means(groups,**dict(options,independent_units=False))
