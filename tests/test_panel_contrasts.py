import itertools
import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from mathagent_kit import laboratory

study=laboratory._load("causal_suite")
ids=dict(unit_col="v",time_col="t",y_col="out",treat_col="arm")


def panel(seed=4):
    rng=np.random.default_rng(seed)
    return pd.DataFrame([dict(v=i,t=k,out=0.57*i+0.4*k+1.3*(i%2 and k>=3)+rng.normal(),
                              x=rng.normal(),post=k>=3,arm=i%2)
                        for i in range(16) for k in range(6)])


@pytest.mark.parametrize("covariance",["HC3","unit_cluster"])
def test_panel_against_statsmodels_and_reference_df(covariance):
    df=panel()
    ans=study.did_twfe(df,**ids,post_col="post",controls=["x"],covariance=covariance)
    dummy=pd.get_dummies(df[["v","t"]].astype(str),drop_first=True,dtype=float)
    model=sm.OLS(df.out.to_numpy(),sm.add_constant(np.c_[df.arm*df.post,df.x,dummy]))
    fit=model.fit(cov_type="HC3",use_t=True) if covariance=="HC3" else model.fit(
        cov_type="cluster",use_t=True,cov_kwds={"groups":df.v})
    np.testing.assert_allclose([ans["att"],ans["se"],ans["p_value"]],
            [fit.params[1],fit.bse[1],fit.pvalues[1]],rtol=2.e-10)
    np.testing.assert_allclose(ans["ci_95"],fit.conf_int()[1])
    assert ans["df"]==(15 if covariance=="unit_cluster" else int(fit.df_resid))


def test_event_does_not_pool_tails_or_treat_no_leads_as_pass():
    d=panel()
    a=study.parallel_trend_event_study(d,**ids,event_time=3,window=(-2,1))
    d.loc[d.t.isin([0,5]),"out"]+=100000*d.arm
    b=study.parallel_trend_event_study(d,**ids,event_time=3,window=(-2,1))
    assert a==b and a["excluded"]==32
    assert a["joint_pre"]["p_value"]==pytest.approx(a["effects"][0]["p_value"])
    assert study.parallel_trend_event_study(d,**ids,event_time=3,window=(-1,1))["parallel_trend_pass"] is None
    with pytest.raises(ValueError):
        study.parallel_trend_event_study(d[d.t!=2],**ids,event_time=3,window=(-2,1))
    with pytest.raises(ValueError):
        study.parallel_trend_event_study(d[d.t.ne(2)|d.v.ne(2)],**ids,event_time=3,window=(-2,1))


def test_no_pseudoinverse_or_false_precision():
    d=panel()
    d["clone"]=d.post*d.arm
    with pytest.raises(ValueError,match="Rank deficient"):
        study.did_twfe(d,**ids,post_col="post",controls=["clone"])
    d["out"]=3*d.v+d.t+5*d.clone
    r=study.did_twfe(d,**ids,post_col="post")
    assert r["att"]==pytest.approx(5) and r["p_value"] is None
    for q in (pd.concat([d,d.head(1)]),d.assign(post=lambda f:(f.t>f.v)),d.assign(arm=d.clone)):
        with pytest.raises(ValueError):
            study.did_twfe(q,**ids,post_col="post")


def test_whole_unit_reassignment_and_correction():
    d=panel()
    d=d[d.v<4].copy()
    d["out"]=d.arm*d.post
    r=study.placebo_permutation_test(d,**ids,post_col="post")
    assert r["n_iter"]==6 and r["extreme"]==2 and r["empirical_p_value"]==1/3
    s=study.placebo_permutation_test(d,**ids,post_col="post",n_iter=4)
    assert s["correction"]==1 and s["empirical_p_value"]==(s["extreme"]+1)/5


def test_matching_against_partial_assignment_enumeration():
    cases=pd.DataFrame({"t":[0]*4+[1]*5,"a":[1.7,1.2,.5,2.3,1.3,2.5,1.9,3.2,3.1]})
    for limit in (.01,.13,.2):
        r=study.psm_nearest_neighbor(cases,treat_col="t",covariates=["a"],caliper=limit)
        p=r["scores"]
        possibilities=[]
        for ass in itertools.product(range(-1,4),repeat=5):
            used=[x for x in ass if x>=0]
            if len(set(used))!=len(used):
                continue
            dif=[abs(p[j]-p[i]) for i,j in enumerate(ass,4) if j>=0]
            if all(d<=limit for d in dif):
                possibilities.append((-len(used),sum(dif)))
        assert (-r["matched_pair_count"],r["distance_sum"])==pytest.approx(min(possibilities))
