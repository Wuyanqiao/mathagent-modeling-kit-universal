import numpy as np
import pytest

from mathagent_kit import evidence, failure_modes, sample_stability as ss
from test_mechanism_competition import prepare, run, get, put


@pytest.mark.parametrize("kind",["rmse","mae","mse","accuracy","r2","min","max","sum","mean"])
@pytest.mark.parametrize("lower",[True,False])
def test_independent_deleted_units(kind,lower):
    units=["L","M","M","L","N","N","P","P","N","Q","T"]
    n=len(units)
    rng=np.random.default_rng(724)
    agg=kind in ("min","max","sum","mean")
    for trial in range(9):
        series={k:rng.normal(size=n) for k in ("p","z","q")}
        y=rng.normal(size=n)
        if kind=="accuracy":
            series={k:np.sign(v) for k,v in series.items()}
            y=np.sign(y)
        if kind=="r2" and trial==3:
            y+=1.e10
            for v in series.values():
                v+=1.e10
        data={"values" if agg else "predictions":{k:v.tolist() for k,v in series.items()},"test_ids":list(range(n))}
        if agg:
            data.update(reduction=kind,mode="aggregate")
        else:
            data["actual"]=y.tolist()
        clock=dict(sampling_units=dict(test=units,train=["other"],basis="shocks",require_stability=True))
        got=ss.influence(clock,data,kind,lower,"p",["z","q"],.1)
        expected=[]
        for label in set(units):
            mask=np.array(units)!=label
            def value(k):
                v=series[k][mask]
                if agg:
                    return getattr(np,kind)(v)
                delta=v-y[mask]
                if kind=="accuracy":
                    return np.mean(delta==0)
                if kind=="mae":
                    return np.mean(abs(delta))
                if kind=="r2":
                    r=y[mask]-y[mask][0]
                    return 1-sum(delta**2)/sum((r-r.mean())**2)
                return np.mean(delta**2)**(.5 if kind=="rmse" else 1)
            rival=(min if lower else max)(value("z"),value("q"))
            expected.append((1 if lower else -1)*(rival-value("p")))
        assert got["minimum_gain"]==pytest.approx(min(expected),abs=1e-12)
        assert got["tied_or_lost"]==sum(x<=0 for x in expected)


def test_one_batch_flips_gain_without_inventing_replication():
    data=dict(mode="aggregate",test_ids=["1","2","3","4"],reduction="mean",
              values={"inc":[6,6,-2,-2],"ref":[0]*4})
    by_row=ss.influence({},data,"utility",False,"inc",["ref"],0.)
    unit={"test":["X","X","Y","Z"],"require_stability":True,"basis":"patients"}
    by_subject=ss.influence(dict(sampling_units=unit),data,"utility",False,"inc",["ref"],0.)
    assert by_row["stable"] and not by_subject["stable"]
    assert by_subject["worst_omitted"]=="X" and by_subject["minimum_gain"]==-2


def test_undefined_metric_large_scales_and_non_independence():
    v=dict(test_ids=[1,2,3],actual=[8,8,2],predictions=dict(a=[8,8,2],b=[5,5,2]))
    r=ss.influence({},v,"r2",False,"a",["b"],0)
    assert not r["stable"] and not r["assessable"] and r["first_undefined"]=="3"
    v["actual"]=[4,4,4]
    assert ss.influence({},v,"r2",False,"a",["b"],0)["undefined"]==3
    x=ss._sum_except([1e120,2.,-1e120,.2],[[0,2],[1],[3]])
    assert x==pytest.approx([2.2,.2,2])
    clock=dict(train_ids=[2],test_ids=[3],sampling_units=dict(test=["A"],train=["A"],basis="object",require_stability=False))
    with pytest.raises(ValueError,match="重复"):
        ss.check_units(clock)


def test_real_grouped_contest_requires_stability(tmp_path):
    row=prepare(tmp_path)
    path=row["arena"]["manifest"]
    clock=get(tmp_path,path)
    clock["sampling_units"]=dict(train=["A"]*len(clock["train_ids"]),test=["B"]*len(clock["test_ids"]),
                                 basis="only one test unit",require_stability=True)
    put(tmp_path,path,clock)
    result=run(tmp_path)
    assert not result["competition"]["influence"]["assessable"]
    assert not result["competition"]["granted"] and not result["innovation"]["supported"]
    assert result["competition"]["selected"]=="parent"


def test_rejects_probe_detached_from_declared_mechanism(tmp_path):
    prepare(tmp_path)
    d=get(tmp_path,"design/development.json")
    d["signals"]["v"].reverse()
    put(tmp_path,"design/development.json",d)
    r=evidence.run(tmp_path,"design",dict(register=True))
    assert not r["ok"] and "诊断" in str(r)


def test_same_physical_period_and_lag_have_to_match():
    p=dict(kind="periodic",period=3,ticks=[1,2,3])
    term=[dict(kind="sin",feature="time",period=1.5)]
    assert failure_modes.trace_component(p,{"time":[0,.5,1]},term,["time"])["term"]==0
    with pytest.raises(ValueError):
        failure_modes.trace_component(p,{"time":[0,.5,2]},term,["time"])
    p=dict(kind="lag",steps=2,signal=[3,8,1,2])
    assert failure_modes.trace_component(p,{"x":[0,0,3,8]},[dict(kind="linear",feature="x")],["x"])["term"]==0
