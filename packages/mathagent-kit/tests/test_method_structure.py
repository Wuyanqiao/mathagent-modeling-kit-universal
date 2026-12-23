"""Closed contracts and counterexamples for offline method selection."""
import ast
import json
from pathlib import Path

import pytest
from mathagent_kit import argument_map, modeling_kb as kb, private_kb, mcp_server


def recommend(query, **options):
    return kb.recommend_modeling_methods(query,include_figure_pack=False,**options)


def test_closed_calls_use_the_actual_method():
    rows=kb._load_index()["methods"]
    assert len(rows)==len({m["id"] for m in rows}) and len(rows)>=96
    for m in rows:
        card=kb.get_modeling_method(m["id"])
        assert card["ok"] and "local_checks" not in card and len(m["knowledge"])==15
        if m["solver_tier"]=="T3":
            assert not card["solver"]["entry"] and card["diagnostic_refs"]
            assert not set(card)&{"algorithm_spec","template_spec"}
            continue
        key="template_spec" if m["solver_tier"]=="T2" else "algorithm_spec"
        spec=card[key]
        assert spec["id"]==card["solver"]["entry"] and spec["example_method"]==m["id"]
        assert spec["example_data"]=="synthetic"
        tree=ast.parse(spec["example"])
        module,fn=spec["id"].split(".")
        assert any(isinstance(z,ast.ImportFrom) and z.module=="_utils.algorithms."+module
                   and z.names[0].name==fn for z in tree.body)
        call=tree.body[-1].value
        assert isinstance(call,ast.Call) and call.func.id==fn
        assert not m["knowledge"]["provenance"]["verified"]
    assert not kb.get_algorithm_spec("statistics_lab.rolling_regression",method_id="fc_garch")["ok"]


@pytest.mark.parametrize("method,what",[
    ("fc_gbdt_ts","gbdt"),("ml_mlp","mlp"),("fc_linear_ridge","ridge"),
    ("fc_garch","garch"),("ml_rf","forest"),("ml_svm","svc_rbf"),("fc_kalman","state_space")])
def test_selector_for_shared_functions(method,what):
    text=kb.get_modeling_method(method)["algorithm_spec"]["example"]
    assert repr(what) in text


def test_structure_is_a_set_of_open_questions():
    r=recommend("干燥环境中随外界温度和内部水分变化，薄片的尺寸如何缩小？")
    assert r["ok"] and r["primary_candidates"][0]["domain"]=="mechanism"
    labels={x["tag"]:x["status"] for x in r["structure"]["evidence"]}
    assert labels["参数可辨识性"]=="check_if_applicable" and "非线性耦合" in labels
    assert r["primary_candidates"][0]["id"]!=r["baseline_method"]["id"]


@pytest.mark.parametrize("q",["给我一个建模方案","", "无标签数据，请做二分类",
                              "零或负值用GM(1,1)","非等间隔采样做SARIMA"])
def test_insufficient_evidence_does_not_force_a_method(q):
    r=recommend(q)
    assert r["ok"] and r["requires_clarification"] and not r["primary_candidates"]


def test_opt_out_and_unrelated_synonym_noise():
    r=recommend("不考虑成本分摊，用最短路")
    assert [v["id"] for v in r["primary_candidates"]]==["gs_shortest_path"]
    r=recommend("DID effect with adoption at different dates")
    assert all(v["domain"]=="causal_stats" for v in r["primary_candidates"])
    assert {"cs_did","cs_psm_did"}.issubset(r["structure"]["excluded"])
    assert r["baseline_method"]["id"] not in r["structure"]["excluded"]
    r=recommend("考察不同学校的差别，计算两两对比后实现AHP")
    assert "eval_ahp" in [c["id"] for c in r["primary_candidates"]]
    assert not kb.search_modeling_methods("ranking",conditions=[])["ok"]
    assert not recommend("abc",data_profile={"conditions":{"exogenous":"yes"}})["ok"]
    assert not recommend("abc",data_profile={"n_rows":-1})["ok"]


def test_native_multi_sheet_shape_does_not_imply_independence(tmp_path):
    info={"files":{"adj.xlsx":{"sheets":{"log":{"rows":10000,"null_rate":{}},
                                        "subjects":{"rows":12,"null_rate":{"age":.275}}}}}}
    (tmp_path/"DATA_PROFILE.json").write_text(json.dumps(info),encoding="utf8")
    q="按时间序列预测未来用电量"
    r=recommend(q,workspace=tmp_path)
    d=r["data_context"]
    assert d["max_rows"]==10000 and d["table_count"]==2 and d["screening_count"] is None
    assert d["max_missing_pct"]==27.5 and d["effective_sample_size"] is None
    assert any(f["method_id"]=="data_quality" for f in r["pre_risk_flags"])
    r=recommend(q,workspace=tmp_path,data_profile={"n_independent":11,"conditions":{"regular_time":False}})
    assert r["data_context"]["effective_sample_size"]==11 and "fc_arima" in r["structure"]["excluded"]
    assert r["data_context"]["table_count"]==2
    assert not recommend(q,sample_size=3,data_profile={"n_independent":4})["ok"]
    assert not recommend(q,data_profile={"files":[{"missing_rate":100}]})["ok"]
    assert recommend(q,data_profile={"files":[{"missing_pct":.5}]})["data_context"]["max_missing_pct"]==.5
    assert recommend(q,data_profile={"files":[{"missing_rate":.5}]})["data_context"]["max_missing_pct"]==50


def test_private_pages_can_be_queried_only_while_current_and_attached(tmp_path):
    f=tmp_path/"source.md"
    f.write_text("linearity\ncheck linear cost\n",encoding="utf8")
    run=lambda act,**kw:private_kb.run(tmp_path,act,entry="k_test",**kw)
    sid=run("mount",source=f)["added"][0]
    d=dict(intent="identification",type="identity",family="cost_probe",
           anchors=[dict(source=sid,page=i,role=role,inspected=True) for i,role in [(1,"law"),(2,"answer")]],
           spec=dict(variables=["x"],lhs="3*x-x",rhs="2*x",
                     probes=[dict(values={"x":1},expected=2),dict(values={"x":-1},expected=-2)]))
    p={"method_ids":["opt_lp"]}
    run("draft",payload=d)
    with pytest.raises(ValueError):
        run("link",payload=p)
    run("verify",payload=d)
    run("publish",payload=d)
    query=lambda **kw:kb.get_modeling_method("opt_lp",workspace=tmp_path,**kw)["local_checks"]
    assert not query()
    run("link",payload=p)
    assert [a["page"] for a in query()[0]["links"]]==[1,2]
    assert "source.md" not in repr(query()) and "3*x" not in repr(query())
    assert not query(excluded_families=["cost_probe"])
    with pytest.raises(ValueError):
        run("link",payload={"method_ids":["does_not_exist"]})
    def get_mcp(profile):
        content,err=mcp_server._call_tool("recommend_modeling_methods",dict(
            mode="get",workspace=str(tmp_path),method_id="opt_lp",data_profile=profile))
        assert not err
        return json.loads(content[0]["text"])
    assert "local_checks" not in get_mcp({})
    assert get_mcp({"local_pages":True})["local_checks"]==query()
    run("disable")
    assert not query()
    run("enable")
    run("link",payload={"method_ids":[]})
    assert not query()
    run("link",payload=p)
    f.write_text("new edition",encoding="utf8")
    assert not query()


def test_unsupported_jump_from_computability_to_identification():
    assert list(argument_map._jumps("组合赋权得到纳什均衡"))
    assert list(argument_map._jumps("前趋势通过检验即可保证识别"))
    assert not list(argument_map._jumps("非负最小二乘不能保证达到纳什均衡"))
