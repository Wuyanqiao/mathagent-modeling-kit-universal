"""QA edge cases from independent reports, all writes restricted to temporary projects."""
import json
import re
import runpy
import subprocess
import sys

from kit_test_support import make_confirmed_intake, KIT_ROOT
from mathagent_kit import workspace, intake, execution_policy, evidence, mcp_server

SCRIPTS=KIT_ROOT/"vendor/shared-scripts"


def test_cumcm_scaffold_tracks_confirmed_scope_and_never_replaces_user_text(tmp_path):
    project=tmp_path/"fresh"
    settings=make_confirmed_intake(data_source="none",problem_scope="2,4,5,7")
    result=workspace.init_workspace(project,intake=settings,copy_utils=False)
    assert result["ok"], result
    paper=project/"paper"
    path=paper/"main.tex"
    text=path.read_text(encoding="utf8")
    assert b"\r" not in path.read_bytes()
    assert re.findall(r"_problem(\d+)\}",text)==["2","4","5","7"]
    for section in re.findall(r"\\input\{(sections/[^}]+)\}",text):
        assert (paper/(section+".tex")).is_file()
    path.write_text("User text",encoding="utf8")
    res=workspace.init_workspace(project,intake=dict(settings,allow_reinit=True),copy_utils=False)
    assert res["ok"] and path.read_text(encoding="utf8")=="User text"


def test_heterogeneous_study_only_singles_out_one_question(tmp_path):
    answers=make_confirmed_intake(data_source="none",problem_scope="1,2",
                                  extra={"subproblem_plans":{"q2":{"contribution":"ablation"}}})
    spec={"intake":answers}
    assert "MODEL_DESIGN.json" in execution_policy.plan(spec,{})["tasks"]["modeling"]["outputs"]
    (tmp_path/".mh").mkdir()
    (tmp_path/".mh/writing_spec.json").write_text(json.dumps(spec))
    draft=evidence.run(tmp_path,"help")["modeling_design"]["example"]["q1"]
    (tmp_path/"MODEL_DESIGN.json").write_text(json.dumps({"q2":draft}))
    assert evidence.run(tmp_path,"design")["ok"]
    bad=intake.describe_intake(dict(answers,subproblem_plans={"q1":{"contribution":"ablation",
                                  "baseline":"exempt","reason":"数学证明"}}))
    assert not bad["ready"]


def test_both_manifest_readers_accept_markdown_and_keep_eda_outside_triplets(tmp_path):
    file=tmp_path/"PROBLEM_ANALYSIS.md"
    file.write_text("## 图表清单\n- fig_data [EDA] 问题0\n- fig_q1_main [RESULT+COMPARE+VALIDATE]\n"
                    "- fig_sensitivity_sobol_mc [VALIDATE] 跨问\n## 其他示例\n- fig_q7_result [RESULT]\n",encoding="utf8")
    ok, names, diagrams=runpy.run_path(str(SCRIPTS/"figure_manifest.py"))["read_manifest"](tmp_path)
    assert ok and len(names)==3 and "fig_q7_result" not in names
    check=runpy.run_path(str(SCRIPTS/"figure_evidence_triplet_check.py"))["evaluate_triplet"]
    status=check(tmp_path)
    assert set(status["subproblems"])=={"q1"} and status["subproblems"]["q1"]["status"]=="pass",status


def test_review_cli_uses_workspace_and_never_mutates_on_help(tmp_path):
    def call(name,*args):
        return subprocess.run([sys.executable,"-B","-X","utf8",str(SCRIPTS/name),*args],
                              capture_output=True,text=True,encoding="utf8",cwd=tmp_path)
    doc=tmp_path/"main.tex"
    doc.write_text('中文"abc"')
    out=call("normalize_cjk_quotes.py","--help",doc)
    assert out.returncode==0 and "--dry-run" in out.stdout and doc.read_text()=='中文"abc"'
    out=call("pdf_page_density_check.py","--workspace",tmp_path)
    assert out.returncode==1 and "main.pdf" in out.stdout


def test_decision_alias_conflict_rejected_before_recording(tmp_path):
    opts={"action":"decide","chosen":"A","chosen_option":"B","workspace":str(tmp_path)}
    msg,err=mcp_server._call_tool("record_modeling_decision",opts)
    assert err and "Conflicting" in msg[0]["text"]
    assert not list(tmp_path.iterdir())
