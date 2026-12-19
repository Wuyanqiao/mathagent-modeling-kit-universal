import json
from copy import deepcopy

import pytest

from mathagent_kit import argument_map as am, evidence, dimensions, research, laboratory

SPEC={"intake":{"deliverables":["paper"],"confirmed":True}}
MAIN="paper/main.tex"


def put(ws,path,data):
    p=ws/path
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(data if isinstance(data,str) else json.dumps(data,ensure_ascii=False),encoding="utf8")


def draft(ws,text):
    put(ws,".mh/writing_spec.json",SPEC)
    put(ws,MAIN,text)
    report=evidence.run(ws,"arguments")
    assert report["ok"],report
    return report["draft"]


def errors(ws,book):
    r=evidence.run(ws,"arguments",dict(op="audit",book=book))
    assert "findings" in r,r
    return {f["code"] for f in r["findings"] if f.get("severity","error")=="error"}


def fill(books,key,role,out):
    books["equations"][key].update(role=role,domain="public scenarios",inputs={"t":"s"},outputs=out)


def test_real_equation_wrong_purpose(tmp_path):
    main=r"""\includeonly{used}
\begin{document}
\include{used}\include{old}
\begin{algorithm}
\State Compute CVaR using Eq. (2).
\end{algorithm}
% \begin{equation} a = t \end{equation}
\end{document}
"""
    put(tmp_path,"paper/used.tex",r"""\begin{align}
x &= f(t) \tag{2}\label{eq:weather}\\
y &= g(t) \tag{4}\label{eq:loss}
\end{align}""")
    book=draft(tmp_path,main)
    assert len(book["equations"])==2 and len(book["steps"])==1
    fill(book,"eq:weather","temperature",{"x":"K"})
    fill(book,"eq:loss","risk",{"y":"h"})
    need=book["steps"][0]["needs"][0]
    need.update(role="risk",outputs={"y":"h"})
    assert {"equation_purpose"}<=errors(tmp_path,book)
    need.update(role="temperature",outputs={"x":"K"})
    assert "unserved_operation" in errors(tmp_path,book)
    proper=draft(tmp_path,main.replace("Eq. (2)",r"\eqref{eq:loss}"))
    proper["equations"]=book["equations"]
    proper["steps"][0]["needs"][0].update(role="risk",outputs={"y":"h"})
    assert not errors(tmp_path,proper)
    put(tmp_path,am.PATH,proper)
    assert research.audit(tmp_path,only=["arguments"],stage="writing")["ok"]
    path=tmp_path/"paper/used.tex"
    path.write_text(path.read_text("utf8").replace("g(t)","g(2t)"),encoding="utf8")
    assert "equation_stale" in errors(tmp_path,proper)
    assert not research.audit(tmp_path,only=["arguments"],stage="writing")["ok"]


def test_double_inclusion_and_dimensions(tmp_path):
    p=draft(tmp_path,r"\[A=E+F\]")
    row=next(iter(p["equations"].values()))
    row.update(role="balance",domain="power on",inputs={"E":"W","F":"W"},outputs={"A":"W"},
               sum_components={"E":["a","b"],"F":["b"]},law={"A":"E+F"})
    p["dimensions"]={"W":{"powers":{"kg":1,"m":2,"s":-3}}}
    assert errors(tmp_path,p)=={"double_counted_component"}
    row["sum_components"]["E"]=["a"]
    assert not errors(tmp_path,p)
    row["law"]["A"]="E+F*F"
    assert errors(tmp_path,p)=={"equation_dimensions"}


def test_law_checker():
    d={"m":{"powers":{"m":1}},"s":{"powers":{"s":1}},"v":{"powers":{"m":1,"s":-1}},
       "h":{"powers":{"s":1},"scale":3600}}
    assert dimensions.check({"v":"sqrt(x**2)/t"},{"x":"m","t":"s"},{"v":"v"},d)
    for bad in ["u+t","u+exp(t)","t*u","u+0*t","unknown(t)","u+eval(t)"]:
        with pytest.raises(ValueError):
            dimensions.check({"x":bad},{"u":"s","t":"h"},{"x":"s"},d)


def verify(ws,data):
    put(ws,"results/a.json",data)
    r=evidence.run(ws,"verify",dict(id="comparison1",path="results/a.json",subproblem="q1"))
    assert r["ok"],r


def test_constraint_hole_and_feasibility(tmp_path):
    text=r"""\begin{equation} C1: x \le b \label{eq:set}\end{equation}
\State Check constraints C1 through C2."""
    book=draft(tmp_path,text)
    fill(book,"eq:set","feasibility",{"flag":"1"})
    inputs=laboratory.examples()["scenario_constraints"]
    verify(tmp_path,dict(kind="scenario_constraints",inputs=inputs,
                        claim=dict(feasible=False,failed_cases=["restricted"],worst={"C1":["restricted",.1,"m"]})))
    book["constraints"]=[dict(evidence=["comparison1"],equation="eq:set",rules=["C1"],cases=inputs["cases"],feasible=False)]
    assert errors(tmp_path,book)=={"unchecked_constraints"}
    book["steps"]=draft(tmp_path,text.replace(" through C2",""))["steps"]
    assert not errors(tmp_path,book)
    book["constraints"][0]["feasible"]=True
    assert errors(tmp_path,book)=={"constraint_status"}


def test_contrast_direction_and_freshness(tmp_path):
    text=r"时长降低 10\%，95\% 置信区间另见附录。"
    book=draft(tmp_path,text)
    inputs=laboratory.examples()["controlled_contrast"]
    data=laboratory.run(dict(kind="controlled_contrast",inputs=inputs))["computed"]
    verify(tmp_path,dict(kind="controlled_contrast",inputs=inputs,claim={
        k:data[k] for k in ("exact","unit","statistic","denominator","changed","frozen","isolated")}))
    row=book["statements"][0]
    row.update(evidence=["comparison1"],kind="observation",basis="calculation",
               weakest="same starting threshold",limits="given scenarios only")
    assert not errors(tmp_path,book)
    for other in [text.replace("降低","提高"),text.replace("10","10.1")]:
        put(tmp_path,MAIN,other)
        row["quote"]=other
        assert "contrast_readback" in errors(tmp_path,book)
    put(tmp_path,"results/a.json",{})
    assert "argument_evidence_stale" in errors(tmp_path,book)


@pytest.mark.parametrize("text,code",[
    ("相关系数证明了因果关系。","association_to_cause"),
    ("训练集第一说明普遍最优。","sample_to_universal"),
    ("这是必要条件，因此足以判定。","necessity_to_sufficiency"),
    ("网格收敛证明了物理闭合。","discrete_to_physical"),
    ("Correlation proves causal effects.","association_to_cause")])
def test_scope(tmp_path,text,code):
    p=draft(tmp_path,text)
    assert code in errors(tmp_path,p)
    p=draft(tmp_path,"相关系数不能证明因果关系。A necessary condition is not always sufficient.")
    assert not errors(tmp_path,p)


def test_multi_channel(tmp_path):
    body="A May >3 kWh/m2"
    memo="Memo. A May >3 kWh/m2"
    raw=body+"\n"+memo
    p=draft(tmp_path,raw)
    tokens=dict(object="A",period="May",trigger=">3",unit="kWh/m2")
    p["decisions"]=[dict(canonical=tokens,channels=["body","memo"],
        readbacks=[dict(path=MAIN,line=i+1,channel=k,quote=q,tokens=tokens)
                   for i,(k,q) in enumerate(zip(["body","memo"],[body,memo]))])]
    assert not errors(tmp_path,p)
    for bad in [memo.replace(">3",">30"),memo.replace("/","*"),memo.replace("May","March")]:
        put(tmp_path,MAIN,body+"\n"+bad)
        p["decisions"][0]["readbacks"][1]["quote"]=bad
        assert "action_mismatch" in errors(tmp_path,p)
