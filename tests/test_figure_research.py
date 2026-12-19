"""Scientific selection, semantic alternatives and strict evidence in new workspaces."""
import json
import ast
from pathlib import Path
import sys

import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import assets, cli, figure_research as fr, gallery, interfaces, visual


def project(ws, profile=None, **updates):
    plan = {"variants": 1, "types": ["auto"]}
    if profile:
        plan["data_profile"] = profile
    intake = {"confirmed": True, "figure_reference": "none", "figures": {"fig_x": plan}, **updates}
    root = ws/".mh"
    root.mkdir(exist_ok=True)
    (root/"writing_spec.json").write_text(json.dumps({"intake": intake}), encoding="utf8")
    (root/"figure_plan.json").write_text(json.dumps({"review_version":1,"figures":intake["figures"]}), encoding="utf8")


def evidence(ws):
    project(ws)
    from PIL import Image, ImageDraw
    (ws/"figures").mkdir()
    pixels = Image.new("RGB", (400,240), "white")
    ImageDraw.Draw(pixels).line([(x*35, 200-2*x*x) for x in range(10)], fill="black",width=4)
    pixels.save(ws/"figures/fig_x.png")
    (ws/"data.csv").write_text("x,y\n"+"".join(f"{x},{x*x}\n" for x in range(10)), encoding="utf8")
    (ws/"plot.py").write_text("import matplotlib.pyplot as plt\nplt.plot(range(10),[x*x for x in range(10)])",encoding="utf8")
    return dict(data="data.csv",code="plot.py",profile={"kind":"time_series"},chart="折线图",columns=["x","y"],
                purpose="定位变化趋势",units="横轴秒，纵轴米",insight="相邻位置的差分逐步增加",
                alternative="逐点列表无法直观看出弯曲方向",readability="用实线和位置区分")


@pytest.mark.parametrize("query,profile,group", [
    ("校准误差", {"kind":"classification","has_probabilities":True}, "calibration"),
    ("传播", {"kind":"field","has_time":True}, "spacetime"),
    ("区间", {"kind":"time_series","has_intervals":True}, "prediction"),
    ("单次趋势", {"kind":"time_series","has_intervals":False}, "line"),
    ("受限的多目标", {"kind":"optimization","objectives":4}, "parallel"),
    ("两个参数的交互", {"kind":"sensitivity","has_grid":True}, "surface"),
    ("joint density", {"kind":"association","sample_size":800}, "joint_density"),
    ("是否一致", {"kind":"paired","has_pairs":True}, "paired"),
    ("网络", {"kind":"network","has_edges":True}, "network"),
    ("局部放大", {"kind":"association","has_outliers":True}, "scatter"),
])
def test_auto_shortlist_does_not_imply_more_renders(tmp_path,query,profile,group):
    project(tmp_path,profile)
    result=assets.plan_figure_pack(query,workspace=tmp_path,figure_name="fig_x")
    assert result["ok"] and len(result["recipes"]) == 1
    comparison=result["design_comparison"]
    assert comparison["considered"]==274
    candidates=comparison["candidates"]
    assert candidates[0]["group"] == result["recipes"][0]["group"] == group
    assert all(row["gain"] and row["check"] and row["needs"] for row in candidates)
    assert len(set(row["group"] for row in candidates)) == len(candidates)
    assert comparison["non_graphical"]
    assert not (tmp_path/"figures").exists()


def test_negative_capability_and_explicit_boundaries(tmp_path):
    project(tmp_path,{"kind":"classification","has_probabilities":False,"has_truth":False})
    result=assets.plan_figure_pack("校准",workspace=tmp_path,figure_name="fig_x")
    assert not result["ok"] and not result["recipes"]
    assert result["design_comparison"]["excluded"]
    project(tmp_path,{"kind":"association","has_outliers":True},figure_layout="single_panel_only",
            figure_groups=["scatter"],figure_recipes=["journal #41"])
    plan=assets.plan_figure_pack("局部放大",workspace=tmp_path,figure_name="fig_x")
    assert [row["recipe"] for row in plan["design_comparison"]["candidates"]] == ["journal #41"]
    assert [row["recipe"] for row in plan["recipes"]] == ["journal #41"]
    assert "design_comparison" not in plan["visual_check"]


def test_every_example_is_reviewed_and_directly_accessible():
    rows=gallery.by_id("recipes")
    assert len(rows)==274
    assert rows["advanced #34"]["group"]=="heatmap"
    assert "树" in rows["basic #5"]["name"]
    for key,item in rows.items():
        assert item["selection"] in {"representative","alternative","conditional"}
        assert key in gallery.by_id("groups")[item["group"]]["variants"]
        if item["selection"]=="conditional":
            assert item["caution"]
        assert assets.search_recipes(key,limit=1)["items"][0]["recipe"]==key
    assert len({r["group"] for r in assets.search_recipes(limit=12)["items"]}) == 12
    sample = assets.search_recipes(limit=12)["items"]
    assert len({r["fit"] for r in sample}) == len({r["fit"] for r in rows.values()})
    assert len({r["category"] for r in sample}) == len({r["category"] for r in rows.values()})


def test_recipe_examples_use_distinct_output_files():
    outputs = {}
    for key in gallery.by_id("recipes"):
        recipe = assets.get_recipe_code(*key.split(" #"))
        script = recipe["markdown"].split("```python")[1].split("```")[0]
        for node in ast.walk(ast.parse(script)):
            if isinstance(node, ast.Call) and ast.unparse(node.func).endswith("save_fig") and len(node.args)>1:
                destination = ast.unparse(node.args[1])
                assert destination not in outputs, (key, outputs.get(destination))
                outputs[destination] = key
    assert set(outputs.values()) == set(gallery.by_id("recipes"))


def test_matching_specialized_design_needs_specific_intent():
    default = fr.compare_designs("效果",{"kind":"regression"})
    targeted = fr.compare_designs("安慰剂检验",{"kind":"regression"})
    assert not any(c["group"] == "placebo" for c in default["candidates"])
    assert targeted["candidates"][0]["group"] == "placebo"
    assert assets.recipe_requires_multipanel(gallery.by_id("recipes")["competition #8"])


def test_plan_loss_and_derived_export_are_audited(tmp_path):
    params = evidence(tmp_path)
    plan = tmp_path/".mh/figure_plan.json"
    content = json.loads(plan.read_text(encoding="utf8"))
    content["figures"]["fig_x"].update(data_source="series.json", data_profile={"kind":"time_series"})
    plan.write_text(json.dumps(content),encoding="utf8")
    (tmp_path/".mh/confirmed_plan.json").write_text(json.dumps({
        "figure_review_version":1, "answers":{"figures":content["figures"]}}), encoding="utf8")
    src = tmp_path/"series.json"
    src.write_text(json.dumps({"records":[(x,x*x) for x in range(10)]}),encoding="utf8")
    with pytest.raises(ValueError,match="derivation"):
        fr.record_review(tmp_path,"fig_x",**params)
    fr.record_review(tmp_path,"fig_x",**params,derivation="按 records 的前两列导出 x 与 y")
    assert fr.check_workspace(tmp_path)["status"]=="pass"
    src.write_text("{}",encoding="utf8")
    assert fr.check_workspace(tmp_path)["status"]=="fail"
    plan.unlink()
    assert any("恢复" in msg for msg in fr.check_workspace(tmp_path)["errors"])


def test_legacy_and_new_gate_cli_and_mcp(tmp_path,capsys):
    assert fr.check_workspace(tmp_path)["status"]=="skip"
    params=evidence(tmp_path)
    assert fr.check_workspace(tmp_path)["status"]=="fail"
    p=tmp_path/"payload.json"
    p.write_text(json.dumps({"figure":"fig_x",**params}),encoding="utf8")
    assert cli.main(["figure","review","--workspace",str(tmp_path),"--payload",str(p),"--json"])==0
    assert json.loads(capsys.readouterr().out)["ok"]
    assert fr.check_workspace(tmp_path)["status"]=="pass"
    result=interfaces.project_action("evidence",str(tmp_path),"figure_review",dict(figure="fig_x",**params))
    assert result["ok"] and result["review"]["data_observed"]["rows"]==10
    assert fr.check_workspace(tmp_path)["status"]=="pass"
    (tmp_path/"figures/fig_extra.png").write_bytes(b"unreviewed")
    assert fr.check_workspace(tmp_path)["status"]=="fail"


@pytest.mark.parametrize("file",["data.csv","plot.py","figures/fig_x.png"])
def test_stale_claims_are_blocking(tmp_path,file):
    fr.record_review(tmp_path,"fig_x",**evidence(tmp_path))
    assert fr.check_workspace(tmp_path)["status"]=="pass"
    target=tmp_path/file
    target.write_bytes(target.read_bytes()+b"\n")
    assert fr.check_workspace(tmp_path)["status"]=="fail"


def test_small_summary_requires_a_reason_and_invalid_sources_are_blocked(tmp_path):
    params=evidence(tmp_path)
    params.update(chart="柱状图",profile={"kind":"comparison"})
    (tmp_path/"data.csv").write_text("x,y\nA,2\nB,3\nC,4\n",encoding="utf8")
    with pytest.raises(ValueError,match="retain_reason"):
        fr.record_review(tmp_path,"fig_x",**params)
    fr.record_review(tmp_path,"fig_x",**params,retain_reason="保留关键阈值两侧相对位置")
    assert fr.check_workspace(tmp_path)["status"]=="warn"
    for replacement in (dict(columns=["missing"]),dict(data="../data.csv"),dict(code="data.csv"),
                        dict(contrast="ok"),dict(insight="ok"),dict(readability=params["insight"])):
        with pytest.raises((ValueError,TypeError)):
            fr.record_review(tmp_path,"fig_x",**{**params,**replacement})
    assert fr.check_workspace(tmp_path)["status"]=="warn"


def test_data_formats_and_profile_mismatch(tmp_path):
    params=evidence(tmp_path)
    params.update(data="data.json",profile={"kind":"time_series","has_intervals":True})
    file=tmp_path/"data.json"
    for obj in ({"x":[1,2],"y":[2]}, [{"x":"a","y":1},{"x":"b","y":2}], {"x":[1,2],"y":[5,float("inf")]}):
        file.write_text(json.dumps(obj),encoding="utf8")
        with pytest.raises(ValueError):
            fr.record_review(tmp_path,"fig_x",**params)
    file.write_text(json.dumps({"x":list(range(10)),"y":list(range(10))}),encoding="utf8")
    params["profile"]["has_intervals"]=False
    fr.record_review(tmp_path,"fig_x",**params)
    assert fr.check_workspace(tmp_path)["status"]=="pass"


def test_text_preflight_and_used_swatches(tmp_path,monkeypatch):
    monkeypatch.syspath_prepend(str(KIT_ROOT/"vendor/shared-scripts"))
    import figure_text_budget as budget
    import palette_audit as audit
    import pymupdf
    path=tmp_path/"plot.py"
    path.write_text("ax.set(xlabel='this axis has a very long unit and a lengthy explanation')",encoding="utf8")
    assert budget.scan_file(path)
    path.write_text("ax.set(xlabel='Duration (h)')",encoding="utf8")
    assert not budget.scan_file(path)
    (tmp_path/"CLAUDE.md").write_text("MH_DATA_FIG_COLORS=#004070,#FFFFFF",encoding="utf8")
    (tmp_path/"figures").mkdir()
    with pymupdf.open() as pdf:
        page=pdf.new_page()
        page.draw_line((10,10),(120,80),color=(0,64/255,112/255),width=3)
        pdf.save(tmp_path/"figures/ink.pdf")
    report=audit.audit_workspace_palettes(tmp_path)
    assert report["contrast_screen"]["review_count"]==1
    assert report["observed"]["ink.pdf"]["contrast_screen"]["review_count"]==0
