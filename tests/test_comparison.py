import pytest
from mathagent_kit import laboratory

cmp = laboratory._load("comparison")


def test_reversible_percent_is_not_symmetric():
    p=laboratory.examples()["controlled_contrast"]
    d=cmp.contrast(**p)
    assert d["exact"]=="1/10" and d["denominator"]==90
    claim={k:d[k] for k in ("exact","unit","statistic","denominator","changed","frozen","isolated")}
    assert laboratory.run({"kind":"controlled_contrast","inputs":p,"claim":claim})["verified"]
    p["alternative"],p["reference"]=p["reference"],p["alternative"]
    assert cmp.contrast(**p)["exact"]=="-1/9"
    assert not laboratory.run({"kind":"controlled_contrast","inputs":p,"claim":claim})["verified"]
    p["alternative"]["value"]=0
    p["reference"]["value"]=-1
    with pytest.raises(ValueError,match="positive"):
        cmp.contrast(**p)
    assert cmp.contrast(**p,statistic="difference")["value"]==1


def test_extra_change():
    p=laboratory.examples()["controlled_contrast"]
    p["alternative"]["factors"]["rate"]=3
    with pytest.raises(ValueError,match="changes"):
        cmp.contrast(**p)
    p["changed"]+=p["frozen"]
    p["frozen"]=[]
    with pytest.raises(ValueError,match="isolated"):
        cmp.contrast(**p)
    assert not cmp.contrast(**dict(p,isolate=None))["isolated"]


@pytest.mark.parametrize("key",["period","metric","population","unit","start","endpoint"])
def test_definition(key):
    p=laboratory.examples()["controlled_contrast"]
    p["reference"][key]="mismatch"
    with pytest.raises(ValueError,match="differ"):
        cmp.contrast(**p)


def test_between_samples_feasible_then_infeasible():
    p=laboratory.examples()["passage"]
    a,b=p["snapshots"][:2]
    a["values"]=[6,1]
    b["values"]=[0,4]
    p["snapshots"]=[a,b]
    r=cmp.field_event(**p)
    assert r["first_non_strict"]==r["strict_infimum"]==1
    assert r["first_checked_report"] is None
    a["values"]=[6,2]
    r=cmp.field_event(**p)
    assert r["first_non_strict"]==1 and r["strict_infimum"] is None
    r=cmp.field_event(**p,condition="all_above")
    assert r["first_non_strict"]==1 and r["strict_infimum"] is None


def test_plateau_report_and_uncertainty():
    p=laboratory.examples()["passage"]
    p["snapshots"][0]["values"]=[3,2]
    r=cmp.field_event(**p,time_error=.5,value_error=.49)
    assert r["irregular"] and r["first_non_strict"]==0 and r["strict_infimum"]==2
    assert r["first_checked_report"]["time"]==r["first_with_margin"]==3
    r=cmp.field_event(**p,time_error=.5,value_error=.5)
    assert r["first_with_margin"] is None
    p["snapshots"][-1]["values"]=[2,4]
    assert cmp.field_event(**p,time_error=.25)["first_with_margin"] is None
    claim=dict(first_non_strict=0,strict_infimum=2,first_report=3,first_with_margin=3)
    assert laboratory.run({"kind":"passage","inputs":p,"claim":claim})["verified"]
    p["snapshots"][2]["state"][1]="imputed"
    assert not laboratory.run({"kind":"passage","inputs":p,"claim":claim})["verified"]


def test_support_gap():
    p=laboratory.examples()["passage"]
    p["coordinates"]=[0,1]
    for row in p["snapshots"]:
        row["bounds"]=[0,1]
    r=p["snapshots"][-1]
    r.update(state=["observed","outside"],bounds=[0,.5],values=[0,0])
    with pytest.raises(ValueError,match="null"):
        cmp.field_event(**p)
    r["values"][1]=None
    out=cmp.field_event(**p)
    assert out["strict_infimum"]==2 and out["unresolved_intervals"]==[2]
    r=p["snapshots"][1]
    r.update(state=["missing","observed"],values=[None,3])
    out=cmp.field_event(**p)
    assert out["strict_infimum"] is None
    assert not out["first_checked_report"]["first_among_declared"]
    assert out["levels"][-1]["extreme"]==0
    r["state"][0]="outside"
    with pytest.raises(ValueError,match="domain"):
        cmp.field_event(**p)


def test_random_time_reversal_independent_linear_program():
    import numpy as np
    from scipy.optimize import linprog
    rng=np.random.default_rng(812)
    for trial in range(150):
        v=rng.integers(-8,6,size=(2,4))
        sol=linprog([1.],A_ub=(v[1]-v[0])[:,None],b_ub=-v[0],bounds=[(0,1)],method="highs")
        rows=[dict(time=13*j,values=z.tolist(),state=["observed"]*4) for j,z in enumerate(v)]
        r=cmp.field_event(rows,unit="A",time_unit="s",threshold=0)
        if sol.success:
            assert r["first_non_strict"]==pytest.approx(sol.fun*13)
        else:
            assert r["first_non_strict"] is None


def test_constraint_or_original_units():
    p=laboratory.examples()["scenario_constraints"]
    p["rules"].append(dict(id="D",unit="s",op=">",tolerance=1,basis="clock resolution"))
    p["rows"].extend([dict(rule="D",case=case,lhs=i,rhs=12,unit="s")
                      for i,case in enumerate(p["cases"],13)])
    check=cmp.constraints(**p)
    assert check["failed_cases"]==["open","restricted"]  # strict uses the inner margin
    p["require"]={"any":["C1","D"]}
    out=cmp.constraints(**p)
    assert out["feasible"] and out["worst"]["C1"]["case"]=="restricted"
    assert out["worst"]["D"]["case"]=="open"
    claim=dict(feasible=True,failed_cases=[],worst={"C1":["restricted",.1,"m"],"D":["open",-1,"s"]})
    assert laboratory.run(dict(kind="scenario_constraints",inputs=p,claim=claim))["verified"]
    with pytest.raises(ValueError):
        cmp.constraints(**dict(p,require={"any":["C1","missing"]}))
    with pytest.raises(ValueError):
        cmp.constraints(**dict(p,require="C1"))
    p["rows"][-1]["unit"]="ms"
    with pytest.raises(ValueError,match="original"):
        cmp.constraints(**p)


@pytest.mark.parametrize("name,x,ok",[("auc",0,True),("r2",-1,True),("r2",1.0001,False),("vif",.2,False),
                                      ("correlation",-1.005,False),("ks_scaled",2,True),("ks_raw",2,False)])
def test_bounds(name,x,ok):
    assert cmp.statistic_range(name,x,definition="fixed by protocol")["within_bounds"] is ok
