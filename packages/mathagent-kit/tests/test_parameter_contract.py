import json
import pytest
from mathagent_kit import evidence as ev, parameter_contract as pc, execution_checks as checks
from test_co_research_rc3 import put


def data(ws):
    put(ws,".mh/writing_spec.json",dict(intake=dict(confirmed=True)))
    source=put(ws,"problem.txt","Each span is 15.75 m. The cost is 12%.")
    meta={"problem_id":"anonymous","source_files":[dict(path="problem.txt",sha256=checks.fingerprint(source))],"source_pages":[]}
    put(ws,pc.FACTS,dict(_meta=meta,given=[15.75,12]))
    put(ws,"MODEL_DESIGN.json",dict(q1=dict(tolerance=.005)))
    rows=dict(length=dict(source=pc.FACTS,pointer="/given/0",origin="problem.txt",quote="Each span is 15.75 m.",
                           unit="m",basis="Design span in metres."),
              epsilon=dict(source="MODEL_DESIGN.json",pointer="/q1/tolerance",unit="ratio",basis="Predefined tolerance."))
    put(ws,pc.PATH,rows)
    return rows


def test_parameterization_and_consumer(tmp_path):
    ws=tmp_path.resolve()
    data(ws)
    assert pc.sources(ws)
    initial=ev.run(ws,"parameters")
    assert initial["ok"] and initial["needs_write"] and not (ws/pc.MODULE).exists()
    r=ev.run(ws,"parameters",dict(write=True))
    assert r["ok"] and r["updated"] and r["sha256"]==checks.fingerprint(ws/pc.MODULE)
    assert r["roles"]==dict(length="given",epsilon="chosen")
    assert not ev.run(ws,"parameters",dict(write=True))["updated"]
    body=(ws/pc.MODULE).read_text(encoding="utf8")
    assert "problem.txt" not in body and "span" not in body
    put(ws,"code/measure.py","from params import constant as val\nspan=val('length','m')\n")
    assert not ev.run(ws,"parameters",dict(audit=True))["ok"]
    for unit in ["%","ratio"]:
        put(ws,"code/tol.py",f"import params as fixed\ntol=fixed.constant('epsilon','{unit}')")
        res=ev.run(ws,"parameters",dict(audit=True))
        assert res["ok"]==(unit=="ratio"),res
    put(ws,"MODEL_DESIGN.json",dict(q1=dict(tolerance=.003)))
    assert not ev.run(ws,"parameters",dict(audit=True))["ok"]
    assert not ev.run(ws,"parameters",dict(write=True))["ok"]
    assert ev.run(ws,"parameters",dict(write=True,previous_sha256=r["sha256"]))["updated"]
    put(ws,"problem.txt","Each span is 15.75 m. The cost is 8%.")
    assert not ev.run(ws,"parameters")["ok"]
    with pytest.raises(ValueError):
        pc.sources(ws)


@pytest.mark.parametrize("override",[
    dict(quote="The cost is 12%."),dict(quote="15.75 m"),dict(source="../problem.txt"),
    dict(origin="design/private.txt"),dict(pointer="/given/-1"),dict(pointer="/given/0 "),
    dict(pointer="/given/1",quote="The cost is 12%.",unit="ratio"),
    dict(pointer="/_meta/confidential"),dict(unit="m\nimport sys"),
])
def test_deny_unregistered_or_unmatched_parameter(tmp_path,override):
    rows=data(tmp_path)
    rows["length"].update(override)
    put(tmp_path,pc.PATH,rows)
    assert not ev.run(tmp_path,"parameters",dict(write=True))["ok"]
    assert not (tmp_path/pc.MODULE).exists()


@pytest.mark.parametrize("x,ok",[(1,False),(-1.1,True),(1.1,False),(15.75,True),(.1575,False),(1.2,True)])
def test_signed_values(x,ok):
    assert pc._literal("The range starts at −1.1 and ends at 15.75, scale is 12e-1.",x)==ok
