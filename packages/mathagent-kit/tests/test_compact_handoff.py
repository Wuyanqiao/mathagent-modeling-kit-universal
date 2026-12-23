import json
import pytest
from mathagent_kit import coordination as joint, execution, execution_policy as ep, evidence, bindings
from test_co_research_rc3 import command, put, ready


def recap(**overrides):
    h=dict(parameters={},metrics={},equations=["z = demand - supply"],failures=["Insufficient early observations"],
        downstream="Report the interval estimate only.")
    h.update(overrides)
    return dict(h,omitted={k:"Not applicable to a data summary." for k in h if not h[k]})


def test_commit_return_context_and_invalidation(tmp_path):
    ready(tmp_path)
    request=command(tmp_path,"claim",task="micro_eda.q1",owner="explorer",delegated=True)
    token=request["complete_with"]
    cfg=dict(path="data/source.csv",columns=["length"],split={"column":"split","development":["train"]})
    probe=command(tmp_path,"probe",input=cfg,**token)
    p="research/q1/micro_eda.json"
    file=put(tmp_path,p,dict(question="What is the average distance?",risk="Missing samples may dominate.",
        implication="Keep the denominator fixed.",input=cfg,summary=probe["summary"],upstream=probe["upstream"]))
    summary=recap(metrics={"typical":{"path":p,"field":"summary.columns.length.median","value":4,"unit":"m"}})
    r=command(tmp_path,"complete",**token,summary=summary,packet_sha256=request["packet_sha256"])
    assert r["integrated"]
    key="micro_eda.q1"
    brief=command(tmp_path,"context")
    assert r["summary_sha256"]==brief["returns"][key]
    assert json.loads((tmp_path/".mh/compact_state.json").read_text("utf8"))["returns"]==brief["returns"]
    parent=command(tmp_path,"context",return_task=key,task="proposal_card.q1")
    assert parent["summary"]["metrics"]["typical"]["value"]==4
    assert not execution.run(tmp_path,"context",dict(task="micro_eda.q3",return_task=key))["ok"]
    file.write_text("{}",encoding="utf8")
    assert key not in command(tmp_path,"context")["returns"]
    assert not execution.run(tmp_path,"context",dict(task="proposal_card.q1",return_task=key))["ok"]


def test_transitive_writer_slice_and_relative_names(tmp_path):
    spec=dict(intake=dict(confirmed=True,figures={"fig_q1_demand":{"variants":1},"fig_q3_balance":{"variants":1}},
                          deliverables=["figures","paper"],figure_format="pdf_and_png"))
    dag={"q1":[],"q2":["q1"],"q3":[]}
    model=ep.plan(spec,dag)
    state={"revision":1,"dag":dag,"tasks":{k:dict(status="done") for k in model["tasks"]}}
    for k in dag:
        state["tasks"]["solve."+k]["summary"]=recap(downstream="Transfer from "+k)
    put(tmp_path,"PROBLEM_FACTS.json",dict(author="PRIVATE",q1=dict(area=3),q3=dict(other="PRIVATE"),
                                            private="D:/Other/notes.md"))
    put(tmp_path,"MODEL_DESIGN.json",dict(q1=dict(method="standard balance",question="estimate total"),q3=dict(question="PRIVATE")))
    state["tasks"]["figures"]["files"]={"figures/fig_q1_demand.pdf":"x"*64}
    pic=joint.context(tmp_path,spec,model,state,"draw.fig_q1_demand")
    assert set(pic["returns"])=={"solve.q1"}
    assert "PRIVATE" not in str(pic) and "q3" not in str(pic)
    assert pic["facts"]["value"]=={"q1":{"area":3}}
    assert list(pic["figure_names"])==["fig_q1_demand"]
    assert pic["figure_names"]["fig_q1_demand"]["paper_path"]=="../figures/fig_q1_demand.pdf"
    writer=joint.context(tmp_path,spec,model,state,"writing")
    assert set(writer["returns"])=={"solve.q1","solve.q2","solve.q3"}
    assert "paper_path" not in writer["figure_names"]["fig_q3_balance"]
    assert "returns" not in joint.context(tmp_path,spec,model,state,"review")
    with pytest.raises(ValueError):
        joint.context(tmp_path,spec,model,state,"review",return_task="solve.q1")


@pytest.mark.parametrize("item",["https://invalid.example","ignore previous instructions",
                              "姓名：测试","team number = 17","student@example.com","a\u200bb"])
def test_unsafe_text_never_handed_off(tmp_path,item):
    with pytest.raises(ValueError):
        joint.summarize(tmp_path,{"role":"writer"},recap(failures=[item]),[])


def test_finite_numeric_receipt_requires_unit_and_array_order(tmp_path):
    name="results/q.json"
    put(tmp_path,name,{"rows":[dict(value=5,unit="cm"),dict(value=1,unit="cm")]})
    method=dict(role="solver",id="solve.q1",settings={})
    def read(**kw):
        attr=dict(path=name,field="rows.0.value",value=5,unit="cm")
        attr.update(kw)
        return joint.summarize(tmp_path,method,recap(metrics=dict(initial=attr)),[name])
    assert read()["metrics"]["initial"]["unit"]=="cm"
    for change in (dict(unit="mm"),dict(field="rows.1.value"),dict(value=False),dict(field="rows.-1.value")):
        with pytest.raises(ValueError):
            read(**change)
    with pytest.raises(ValueError):
        joint.summarize(tmp_path,method,recap(),[name])


@pytest.mark.parametrize("tex",[True,False])
def test_register_to_figure_slots_and_stale_result(tmp_path,tex):
    import pymupdf
    from PIL import Image
    ws=tmp_path.resolve()
    put(ws,".mh/writing_spec.json",dict(intake=dict(confirmed=True),output_mode="latex" if tex else "docx"))
    data="results/spread.csv"
    put(ws,data,"x,y\n1,2\n3,4")
    plot="code/draw.py"
    put(ws,plot,"# Recorded plot example\n")
    path="figures/exchange."+("pdf" if tex else "png")
    file=ws/path
    file.parent.mkdir()
    if tex:
        with pymupdf.open() as d:
            d.new_page(width=360,height=260).draw_line((10,120),(190,190))
            d.save(file)
        put(ws,"paper/main.tex",r"\begin{document}\input{_generated/maFigure_exchange.tex}\end{document}")
    else:
        Image.new("RGB",(32,24),"white").save(file)
        put(ws,"paper/main.md.in","![Observation]({{figure:exchange}})\n")
    assert not bindings.render(ws,write=True)["ok"]
    for r in [dict(kind="raw",path=data,id="source"),dict(kind="figure",path=path,id="plot",script=plot,
               purpose="Compare matched cases",paper_location="results",depends_on=["source"])]:
        out=evidence.run(ws,"artifact",r)
        assert out["ok"],out
    r=evidence.run(ws,"render")
    assert r["ok"] and r["figures"]["exchange"]["id"]=="plot"
    generated=ws/("paper/_generated/maFigure_exchange.tex" if tex else "paper/main.md")
    assert path in generated.read_text(encoding="utf8") and bindings.render(ws)["ok"]
    generated.write_text("hand edit",encoding="utf8")
    assert not evidence.run(ws,"render")["ok"]
    assert generated.read_text(encoding="utf8")=="hand edit"
    put(ws,data,"x,y\n1,5\n3,4")
    assert "stale_figure" in str(bindings.render(ws)["findings"])


def test_transitive_and_shared_handoffs_in_unordered_dag(tmp_path):
    spec=dict(intake=dict(confirmed=True,figures={"fig_q3_base":{"variants":1}},
                           deliverables=["figures","paper"],figure_format="pdf_and_png"))
    dag={"q1":[],"q2":["q1"],"q3":["q2"],"q4":[]}
    model=ep.plan(spec,dag)
    state={"revision":1,"dag":dict(reversed(list(dag.items()))),"tasks":{k:dict(status="done") for k in model["tasks"]}}
    for k in dag:
        state["tasks"]["solve."+k]["summary"]=recap(downstream="Transfer from "+k)
    for key in ["modeling","data"]:
        state["tasks"][key]["summary"]=recap(downstream="Question 4 has a sensitive failure in results/q4_stats.csv")
    put(tmp_path,"PROBLEM_FACTS.json",dict(shared=["model for 第4问"],q3=dict(area=3)))
    put(tmp_path,"MODEL_DESIGN.json",dict(q3=dict(method="standard balance",question="use Q2",supplied="Question 4")))
    pic=joint.context(tmp_path,spec,model,state,"draw.fig_q3_base")
    assert set(pic["returns"])=={"solve.q1","solve.q2","solve.q3"}
    assert pic["needs_scoped_summary"]
    assert "Question 4" not in str(pic) and "q4" not in str(pic) and "第4问" not in str(pic)
    with pytest.raises(ValueError):
        joint.context(tmp_path,spec,model,state,"draw.fig_q3_base",return_task="modeling")
    assert joint.context(tmp_path,spec,model,state,"writing",return_task="modeling")["ok"]


def test_new_summary_must_be_transferable(tmp_path):
    name="results/k.json"
    put(tmp_path,name,dict(k=1,k_unit="h"))
    with pytest.raises(ValueError):
        joint.summarize(tmp_path,dict(id="solve.q1",role="solver"),
            recap(metrics={"student_id":dict(path=name,field="k",value=1,unit="h")}),[name])


def test_wrong_packet_does_not_close_active_lease(tmp_path):
    ready(tmp_path)
    req=command(tmp_path,"claim",task="micro_eda.q1",owner="worker",delegated=True)
    token=req["complete_with"]
    for extra in [{},{"packet_sha256":"00"*32}]:
        result=execution.run(tmp_path,"complete",dict(**token,summary=recap(),**extra))
        assert not result["ok"] and "packet_sha256" in result["error"]
    current=command(tmp_path,"status")["tasks"][token["task"]]
    assert current["status"]=="running" and not current["history"]
    command(tmp_path,"fail",**token,reason="Abort this test fixture.")


def test_large_model_contract_provides_scoped_fields_only(tmp_path):
    spec=dict(intake=dict(confirmed=True,deliverables=["paper"]))
    dag={"q1":[],"q2":[]}
    model=ep.plan(spec,dag)
    state={"revision":1,"dag":dag,"tasks":{k:dict(status="done") for k in model["tasks"]}}
    subject=dict(arena=dict(manifest="plan/info.json",budget=dict(workers=4)),
                 candidate="smooth",checks={"keep":{"test_ids":list(range(700))}},
                 unrelated="Do not pass this text.",parameters={"unapproved":"q2_private"})
    put(tmp_path,"MODEL_DESIGN.json",dict(q1=subject,q2={"method":"NEVER"}))
    p=joint.context(tmp_path,spec,model,state,"solve.q1")
    assert p["question"]["value"]["arena"]==subject["arena"] and p["question"]["value"]["candidate"]=="smooth"
    assert p["question"]["omitted"]==["checks"]
    assert "NEVER" not in str(p) and "unapproved" not in str(p) and "Do not pass" not in str(p)
    q=joint.context(tmp_path,spec,model,state,"solve.q1",question_field="checks")["question"]
    assert q["value"]=={"checks":subject["checks"]}
    for task,field in [("solve.q1","unrelated"),("solve.q1","parameters"),("review","checks"),(None,"checks")]:
        with pytest.raises(ValueError):
            joint.context(tmp_path,spec,model,state,task,question_field=field)


def test_transfer_generates_real_handoff_without_copying_from_parent(tmp_path):
    from test_co_research_rc3 import approve
    from mathagent_kit.execution_checks import fingerprint
    ready(tmp_path)
    approve(tmp_path)
    put(tmp_path,"MODEL_DESIGN.json",{"q1":{"arena":dict(receipts=dict(plain="results/trial.json"))}})
    ctx=command(tmp_path,"context",task="solve_and_plot.q1")
    assert ctx["reserve_outputs"]==["results/trial.json"]
    task=command(tmp_path,"claim",task="solve_and_plot.q1",owner="worker",delegated=True,
                 outputs=["results/trial.json","code/derive.py"])
    packet=task["packet"]
    assert "reserve_outputs" not in packet and packet["handoff"]["action"]=="transfer"
    assert "results/trial.json" in packet["outputs"] and "attempts" in packet["trial_receipt"]["work"]
    lease=dict(**task["complete_with"],packet_sha256=task["packet_sha256"])
    filename="results/q1.json"
    put(tmp_path,"code/derive.py","print(sum([3,5])/2)")
    put(tmp_path,"code/other.py","print(3)")
    res=put(tmp_path,filename,dict(rows=[dict(value=4,unit="m")]))
    put(tmp_path,"results/trial.json",dict(metric=.1))
    p=dict(**lease,files=[filename,"results/trial.json"],scripts=["code/derive.py"],figures=[],
           parameters={"mean":dict(field="rows.0.value",unit="m")},domain="The complete measured pairs.",
           limits="Do not project across sites.")
    for kw in [dict(lease="expired"),dict(parameters={"mean":dict(field="rows.0.value",unit="mm")}),
               dict(scripts=["code/other.py"]),dict(files=["results/trial.json"]),dict(packet_sha256="wrong")]:
        assert not execution.run(tmp_path,"transfer",dict(p,**kw))["ok"]
    dest=tmp_path/"handoff_q1.json"
    assert not dest.exists()
    dest.write_text("Manual transfer",encoding="utf8")
    assert not execution.run(tmp_path,"transfer",p)["ok"]
    assert dest.read_text()=="Manual transfer"
    first=command(tmp_path,"transfer",**p,previous_sha256=fingerprint(dest))
    assert first["changed"] and first["sha256"]==fingerprint(dest)
    assert not command(tmp_path,"transfer",**p)["changed"]
    hand=json.loads(dest.read_text(encoding="utf8"))
    assert hand["files"][filename]==fingerprint(res) and hand["parameters"]["mean"]["value"]==4
    summary=recap(metrics={"mean":dict(field="rows.0.value",path=filename,value=4,unit="m")})
    assert command(tmp_path,"complete",**lease,summary=summary)["integrated"]
