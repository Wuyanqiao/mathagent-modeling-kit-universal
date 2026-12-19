import numpy as np
import pytest
from mathagent_kit import laboratory as lab

run = lab.function("multivariate.latent_response")


def settings(total=None):
    rng=np.random.default_rng(27)
    x=rng.normal(size=(26,5))
    if total:
        x=np.exp(x)
        x=x/x.sum(1)[:,None]*total
    y=np.column_stack((x[:,0]-3*x[:,1], x[:,2]+x[:,1]+x[:,0]))+rng.normal(size=(26,2))
    return dict(matrix=x,response=y,columns=list('abcde'),targets=list('fg'),
                ids=[str(i) for i in range(len(x))],units=["kg","cm"],components=2,
                evaluation=dict(mode="independent"),composition_total=total)


def test_numerical_independent_pls_crosscheck():
    from sklearn.cross_decomposition import PLSRegression
    p=settings()
    r=run(**p)
    X,Y=p["matrix"],p["response"]
    est=PLSRegression(n_components=2,tol=1.e-23,max_iter=3000).fit(X[:-1],Y[:-1])
    f=r["validation"]
    assert f["pls2"]["rows"][-1]["error"]==pytest.approx(Y[-1]-est.predict(X[-1:])[0],abs=1e-8)
    assert not np.allclose(f["pls2"]["rmse"],f["simpls"]["rmse"])
    p["response"]*=np.array([1,1000])
    for a,b in run(**p)["validation"].items():
        assert b["standardized_rmse"]==pytest.approx(f[a]["standardized_rmse"])


def test_fixed_sum_interpretation_and_rank_failure():
    p=settings(100)
    fit=run(**p)["full_fit"]["simpls"]
    assert fit["rank"]==4
    B=np.array(fit["slope"])
    assert np.allclose(B[:-1]-B[-1],fit["substitution"]["effect_per_unit"])
    x=p["matrix"]
    assert np.allclose(x@B+fit["bias"],x@(B+2)+fit["bias"]-200)
    p["components"]=5
    assert run(**p)["validation"]["simpls"]["rmse"] is None
    x[3,2]+=.001
    with pytest.raises(ValueError):
        run(**p)


def test_delayed_labels_and_released_information():
    p=settings()
    t=np.arange(26)
    p["evaluation"]=dict(mode="forward",time=t,start=10,known=t,released=t+3)
    r=run(**p)["validation"]
    assert r["simpls"]["rows"][0]["n"]==8
    p["response"][8:10]*=7
    for a,b in run(**p)["validation"].items():
        assert b["rows"][0]==r[a]["rows"][0]
    p["evaluation"]["known"]=t+1
    with pytest.raises(ValueError):
        run(**p)


def test_degenerate_folds_and_no_loss_on_successes_only():
    p=settings()
    p["response"][1:,0]=.8
    v=run(**p)["validation"]
    assert v["simpls"]["rmse"] is None and v["simpls"]["failures"][0]["id"]=="0"
    assert v["mean"]["rmse"] and v["mean"]["standardized_rmse"] is None
