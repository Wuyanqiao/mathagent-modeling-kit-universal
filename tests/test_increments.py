import numpy as np
import pandas as pd
import pytest
from mathagent_kit import studio, visual


def probe(tmp_path, data, bio, scope=None):
    pd.DataFrame(data).to_csv(tmp_path/"records.csv",index=False)
    return studio.run("consult",tmp_path, dict(data="records.csv",figure="fig_probe",scope=scope,
                     brief=dict(goal="Separate drift from local fluctuations",**bio)))


def test_coordinate_join_and_common_starts(tmp_path):
    rng=np.random.default_rng(158)
    x=rng.choice(60, 43, replace=False)
    y=rng.integers(-5,6,len(x)).astype(float)
    y[0]=np.nan
    data=dict(location=x,reading=y)
    offsets=[2,6,15]
    domain=[6,49]
    report=probe(tmp_path, data,dict(x="location",y="reading",offsets=offsets),
                 dict(column="location",between=domain))
    study=report["inventions"][0]["evidence"]
    original={a:b for a,b in zip(x,y) if np.isfinite(b) and domain[0]<=a<=domain[1]}
    starts={a for a in original if all(a+h in original for h in offsets)}
    assert len(starts)==study["shared_origins"]
    for row in study["comparisons"]:
        h=row["offset"]
        diffs=[v-u for a,u in original.items() for b,v in original.items() if b-a==h]
        assert len(diffs)==row["n"]
        assert row["rms"]==pytest.approx(np.sqrt(np.mean(np.square(diffs))))
        assert row["mean_absolute"]==pytest.approx(np.mean(np.abs(diffs)))
        assert row["mean"]==pytest.approx(np.mean(diffs))
        assert row["unchanged"]["count"]==diffs.count(0)
        if starts:
            assert row["shared"]["mean"]==pytest.approx(np.mean([original[a+h]-original[a] for a in starts]))


def test_months_and_threshold_not_required(tmp_path):
    data=dict(at=["2018-11-01","2018-12-01","2019-02-01","2019-03-01"],v=[0,2,4,8])
    terms=dict(time="at",y="v",cadence="month",offsets=[1,2,7])
    r=probe(tmp_path,data,terms)
    rows=r["inventions"][0]["evidence"]["comparisons"]
    assert [row["n"] for row in rows]==[2,1,0]
    assert rows[0]["mean_absolute"]==3 and rows[1]["mean_absolute"]==2
    data["at"][0]="2018-12-02"
    assert not probe(tmp_path,data,terms)["ok"]


@pytest.mark.parametrize("bad",[[True],[0],[1.2],[1,1],[-1],[],[2**54]])
def test_offsets_must_be_literally_valid(bad):
    with pytest.raises(ValueError):
        visual.normalize_brief(dict(x="a",y="b",offsets=bad))


def test_clock_independent_of_cut_and_empty_distance(tmp_path):
    q=dict(time="tick",y="z",cadence="hour")
    data=dict(tick=range(40),z=np.arange(40)**2)
    report=probe(tmp_path,data,q)
    assert report["inventions"][0]["evidence"]["source"]=="dyadic"
    missing=probe(tmp_path,data,dict(q,offsets=[100]))
    assert missing["discovery"]["status"]=="check_inputs"
    assert not probe(tmp_path,data,q,dict(column="tick",between=[2,1]))["ok"]
