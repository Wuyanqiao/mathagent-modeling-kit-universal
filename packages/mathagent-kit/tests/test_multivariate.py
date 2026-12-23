import json
import math

import pytest
import numpy as np
from scipy import stats

from mathagent_kit import laboratory as lab

mv = lab._load("multivariate")


def sample(n=120,start=0):
    rng = np.random.default_rng(42+start)
    x = rng.normal(size=(n,3))
    y = rng.normal(size=(n,2))*.25
    y[:,0] -= 2*x[:,0]
    y[:,1] += x[:,2]-.3*x[:,1]
    return {k:{str(i+start):r.tolist() for i,r in enumerate(a)}
            for k,a in [("left",x),("right",y)]}


def test_signed_correlations_and_whitening():
    args=sample()
    args["right"] = dict(reversed(list(args["right"].items())))
    r = mv.canonical(**args,holdout=sample(90,300),delete_one=True,gaussian_iid=True)
    assert r["sequential"]["retained"]==2
    rho=r["correlations"]
    assert min(r["holdout"]["correlations"])>.90
    x = np.array([args["left"][i] for i in r["ids"]])
    y = np.array([args["right"][i] for i in r["ids"]])
    corr=np.corrcoef(x.T,y.T)
    a=corr[:3,:3]
    b=corr[:3,3:]
    c=corr[3:,3:]
    direct=np.linalg.solve(c,b.T@np.linalg.solve(a,b))
    assert rho==pytest.approx(np.sqrt(np.sort(np.linalg.eigvals(direct))[::-1]))
    g=np.linalg.det(corr)/np.linalg.det(a)/np.linalg.det(c)
    assert r["sequential"]["rows"][0]["wilks"]==pytest.approx(g)
    assert r["sequential"]["rows"][1]["adjustment"]==pytest.approx(120-2-3+rho[0]**-2)
    for block in ["x","y"]:
        assert r[block]["redundancy"]==pytest.approx(np.array(r[block]["own_variance"])*np.square(rho))
    assert sum(r["y"]["own_variance"])==pytest.approx(1.)
    assert r["residual"]<1e-11
    assert len(r["deletions"]["rows"])==len(x)
    assert all(0<=row["angle_x"]<=90 for row in r["deletions"]["rows"])
    json.dumps(r,allow_nan=False)


def test_permutation_reestimates_roots_preserving_unit():
    opts=sample(25)
    with pytest.raises(ValueError):
        mv.canonical(**opts,permutations=99)
    q=mv.canonical(**opts,exchangeable=True,permutations=99,seed=52)
    assert q["sequential"] is None
    k=q["ids"]
    rng=np.random.default_rng(52)
    root=[]
    for _ in range(99):
        perm={i:opts["right"][j] for i,j in zip(k,rng.permutation(k))}
        root.append(mv.canonical(opts["left"],perm)["correlations"][0])
    assert q["global_null"]["null_quantiles"]==pytest.approx(np.quantile(root,[.5,.95,.99]))


def test_degenerate_units_withhold_pvalues():
    left=sample(30)["left"]
    r=mv.canonical(left,left,gaussian_iid=True)
    assert r["perfect_to_precision"] and r["sequential"]["retained"] is None
    with pytest.raises(ValueError):
        mv.canonical(left,dict(left,t=[1]))
    with pytest.raises(ValueError):
        mv.canonical(**sample(10),holdout=sample(6))
    with pytest.raises(ValueError):
        mv.canonical(left,{i:[1.] for i in left})
    with pytest.raises(ValueError):
        mv.canonical(left,{i:[x[0],x[0]] for i,x in left})
    with pytest.raises(ValueError):
        mv.canonical(**sample(5))


def test_test_readback_checks_critical_probability_and_tail():
    r=mv.test_table([dict(distribution="chi2",statistic=2.,df=[2],tail="upper",
                       reported=dict(p=5.9915,critical=.3679,reject=True,digits=4)),
                     dict(distribution="t",statistic=-2.,df=[10],tail="two"),
                     dict(distribution="normal",statistic=-3.,df=[],tail="lower"),
                     dict(distribution="f",statistic=5.,df=[2,13],tail="upper")],alpha=.05)
    assert r["discrepancies"]==1
    chi,t,n,f=r["tests"]
    assert sorted(chi["issues"])==["critical_may_be_swapped","decision","p_may_be_swapped"]
    assert chi["p"]==pytest.approx(math.exp(-1))
    assert t["p"]==pytest.approx(.073388,abs=1e-6) and not t["reject"]
    assert n["critical"]<0 and n["reject"]
    assert f["p"]==pytest.approx(stats.f.sf(5,2,13))
    with pytest.raises(ValueError):
        mv.test_table([dict(distribution="f",statistic=0,tail="two",df=[1,1])],alpha=.05)


def test_profile_distance_and_joint_map():
    tab = np.array([[0,3,5,1],[2,1,2,1],[3,5,0,5]])
    t = mv.correspondence(tab,list("abc"),list("defg"),basis="counts",axes=3)
    assert t["chi2"]==pytest.approx(stats.chi2_contingency(tab,correction=False).statistic)
    assert t["axes"]==2 and not t["changed_sign"]
    profiles = tab/tab.sum(1,keepdims=True)
    a = np.array(t["row_map"]["points"])
    assert np.sum((a[2]-a[1])**2)==pytest.approx(np.sum((profiles[2]-profiles[1])**2/(tab.sum(0)/tab.sum())))
    assert np.sum(t["row_map"]["contributions"],axis=0)==pytest.approx(np.ones(2))
    weights = mv.correspondence(.1*tab,list("abc"),list("defg"),basis="mass",axes=1)
    assert weights["chi2"] is None and weights["inertias"]==pytest.approx(t["inertias"])
    assert weights["projected_relative_difference"]!=t["projected_relative_difference"]
    flat = mv.correspondence([[1,2],[3,6]],list("xy"),list("ab"),basis="counts")
    assert flat["rank"]==0 and flat["represented"] is None and not flat["changed_sign"]
    for a in ([[1,0],[2,0]],[[1,-2],[3,4]],[[2,3],[1,.5]]):
        with pytest.raises(ValueError):
            mv.correspondence(a,list("xy"),list("ab"),basis="counts")


def test_dimension_and_negative_spectrum():
    from scipy.spatial.distance import pdist,squareform
    v = np.array([[0,1],[0,0],[1,1],[1,0],[1,0]])
    D = squareform(pdist(v))
    r = mv.scaling(D,list("abcde"),dimensions=2,unit="m")
    assert r["rank_positive"]==2 and r["euclidean_to_precision"] and r["stress"]<1.e-10
    assert r["zero_pairs"]==[["d","e"]]
    r = mv.scaling(D[:4,:4],list("abcd"),dimensions=1,unit="m")
    assert r["boundary_tie"]
    r = mv.scaling(squareform(pdist(v,"cityblock")),list("abcde"),dimensions=2,unit="hops")
    assert r["rank_negative"]>0 and r["stress"]>.1
    with pytest.raises(ValueError):
        mv.scaling([[0,1],[2,0]],list("ab"),dimensions=1,unit="m")


def test_orientation_neutral_axes_and_rotation_invariance():
    x = np.array([[0,1],[1,0],[2,-1],[3,-2]])
    c = mv.components(x,list("xy"),scale="correlation",retain=1,reference=[1,1])
    assert c["orientation"]["unresolved"]==[1] and c["per_column"]["y"]==pytest.approx(1)
    with pytest.raises(ValueError):
        mv.components(x,list("xy"),scale="correlation",retain=2)
    x = np.random.default_rng(314).normal(size=(60,6))
    c = mv.components(x,list("abcdef"),scale="correlation",retain=3,rotation=True)
    Q = np.array(c["rotation"]["transform"])
    np.testing.assert_allclose(Q@Q.T,np.eye(3),atol=1e-10)
    assert c["rotation"]["reconstruction_delta"]<1.e-10
    assert sum(c["rotation"]["variance"])==pytest.approx(sum(c["eigenvalues"][:3]))
    assert list(c["per_column"].values())==pytest.approx(np.sum(np.square(c["rotation"]["loadings"]),axis=1))


def test_pcr_is_not_supervised_dimension_selection():
    x = np.array([[a+k/30,a-k/30] for a in range(10) for k in (-1,1)])
    y=x[:,0]-x[:,1]
    assert mv.components(x,list("ab"),scale="correlation",retain=1)["retained"]>.99
    spec = dict(ids=list(map(str,range(20))),components=1,scale="correlation",unit="a",independent=True)
    result=mv.pcr(x,y,list("ab"),**spec)
    assert result["pcr"]["rmse"]>.05 and result["ols"]["rmse"]<1.e-9
    assert result["pcr"]["fit"]["df"]==18
    x[:,0]=1
    x[2,0]=3
    r=mv.pcr(x,y,list("ab"),**spec)
    assert r["pcr"]["rmse"] is None and r["pcr"]["failures"][0]["id"]=="2"


def test_exact_matrix_spectra_including_multiplicity_and_wrong_readback():
    from mathagent_kit import material_validators as v
    for p in (dict(form="pca",matrix=[[0,0],[2,0],[0,1],[2,1]],digits=6,values=[1,1]),
              dict(form="canonical",matrix=[[1,"1/3"],["1/3",1]],split=1,digits=4,values=["0.3333"]),
              dict(form="correspondence",matrix=[[1,3],[3,1]],digits=1,values=["0.5"])):
        assert v.spectrum(p)==(True,True,len(p["values"]))
        p["values"][-1]=0
        assert not v.spectrum(p)[0]


def test_fixed_prototype_box_and_cohort_invariance():
    from fractions import Fraction
    import itertools
    model=lab.function("decision_analysis.prototypes")
    p=lab.examples()["prototype_grade"]
    v=model(**p)["observations"]["x"]
    p["observations"].append(dict(id="extra",values=[42,66]))
    assert v==model(**p)["observations"]["x"]
    for k,d in enumerate(("absolute","squared"),1):
        assert v[d]["winners"]==["h"]
        r=v[d]["pairwise"][0]
        def price(a,b):
            return (3*Fraction(abs(a-2),7)**k+Fraction(abs(b-8),6)**k
                    -3*Fraction(abs(a-9),7)**k-Fraction(abs(b-2),6)**k)/4
        assert Fraction(r["min_margin"])==min(price(*q) for q in itertools.product(range(5,8),range(3,8)))
        assert not v[d]["unique_throughout"]
    p["levels"][0]["values"][0]="<2"
    with pytest.raises(ValueError):
        model(**p)
