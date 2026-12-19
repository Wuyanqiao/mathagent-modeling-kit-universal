"""Counterexamples for offline peer review of constructed manuscripts."""

import pytest

from mathagent_kit import evidence, manuscript, paper_audit, research


def write(ws, path, content):
    file = ws/path
    file.parent.mkdir(exist_ok=True, parents=True)
    file.write_text(content, encoding="utf8")


def review(ws, text):
    write(ws, "paper/main.md", text)
    return paper_audit.audit(ws, compiled=False)


@pytest.mark.parametrize("text, code", [
    ("成本从 100.00 万元下降至 80.00 万元，降幅为 **25.00%**。", "relative_change_mismatch"),
    ("准确率由 65.0% 提高至 70.0%，提升了 5.0%。", "relative_change_mismatch"),
    ("MAE从0.56降至0.35，提升75%。", "relative_change_mismatch"),
    ("500次随机试验，成功475次，成功率为94.6%。", "observed_rate_mismatch"),
    ("全部123个测试样本中有106个命中，命中率为90%。", "observed_rate_mismatch"),
    ("10次实验中11次成功，成功率为110%。", "observed_rate_mismatch"),
])
def test_check_displayed_arithmetic(tmp_path, text, code):
    report = review(tmp_path, "# 结果\n"+text)
    assert not report["ok"], report
    assert any(f["code"] == code and f["line"] == 2 and f["excerpt"] for f in report["findings"])


def test_prose_and_number_rounding(tmp_path):
    report = review(tmp_path, """# 摘要
准确率由65.0%提高至70.0%，提升5个百分点。
成本从1,200万元降至900万元，降低25%。
每个样本耗时从1h降至15min，减少75%。
RMSE由1.00降到0.87，下降12.68%。
预测误差从1.00降至0.75，提升25%。
10例测试中8例成功，成功率为80%。
10次试验中2次失败，成功率为80%。
10次独立试验，失败2次，失败率为20%。
~~~py
RMSE由1.00降到0.87，下降70%。
~~~
# 附录
10例测试中8例成功，成功率为97%。
""")
    assert not report["findings"], report


def test_qualified_values_and_zero_baseline_are_questions(tmp_path):
    report = review(tmp_path, "费用从0元增加至80元，增幅为30%。预测结果从1.00降至0.85，降低约12%。")
    assert report["ok"]
    assert {f["code"] for f in report["findings"]} == {"relative_zero_baseline","relative_change_mismatch"}


def test_paper_caption_and_abstract_with_different_scopes(tmp_path):
    report = review(tmp_path, """## 摘要
问题二的 RMSE 为 0.991。
## 问题一
RMSE为1.241。
图3(a)中的逸出距离为183m。
![图3(a) 逸出距离59.6 m](../figures/foo.png)
## 问题二
均方根误差为0.9912。
## 结论
问题二的RMSE为0.221。
""")
    assert report["ok"]
    rows = [r for r in report["findings"] if r["code"]=="measurement_needs_reconciliation"]
    assert [(r["line"], r["counterpart"]["line"]) for r in rows] == [(6,5),(10,2)]


def test_audit_reads_only_linked_python_comments(tmp_path):
    write(tmp_path, "paper/main.tex", r"""\begin{document}
\section{问题四}
通过186,696组对抗状态检验，最坏可听距为936.945m。
\appendix
\lstinputlisting[language=Python]{../code/problem4.py}
% \lstinputlisting{../code/old.py}
\end{document}""")
    write(tmp_path, "code/problem4.py", '"""151万次网格穷举，最坏可听距939.6m。"""\nraise Exception("never run reviewed code")')
    write(tmp_path, "code/old.py", "# 最坏可听距729.6m。")
    rows = paper_audit.audit(tmp_path,compiled=False)["findings"]
    assert {r["metric"] for r in rows} == {"最坏可听距", "状态数"}, rows
    assert all(r["path"] == "code/problem4.py" and r["counterpart"]["line"] == 3 for r in rows)


def test_evidence_guards_overclaim_and_negation(tmp_path):
    report = review(tmp_path, """## 验证
网格加密后误差可忽略，因此证明了模型物理真实性。
费用复算一致足以保证决策最优。
离散点结果一致，说明连续曲面的计算完全一致。
相关系数大于0.9，说明二者存在因果关系。
将随机森林与线性回归组合是本文的创新点。
依据首月数据外推产量预计耗时42.0125小时。
""")
    assert report["ok"]
    assert {r["code"] for r in report["findings"]} == {
        "numerical_vs_physical","internal_check_vs_optimality","discrete_vs_continuous",
        "causal_interpretation","algorithm_stack_claim","unqualified_precision"}
    assert not review(tmp_path, "数值收敛不能证明物理真实性。费用复算一致，不足以说明方案最优。")["findings"]


def test_review_uses_registered_metric_and_actual_worst_case(tmp_path):
    spec = {"output_mode":"docx","intake":{}}
    quote = "MAE增加了12.30%，所有测试样本均优于基准。"
    write(tmp_path,"paper/main.md","## 摘要\n"+quote)
    records = {
        "cmp":dict(kind="comparison",details=dict(metric="mae",lower_is_better=True,
             runs={"x":{"improvement_pct":12.30}},
             paired={"x":{"losses":1,"ties":2,"worst_case":"day_2","worst_gain":-5}})),
        "gain":dict(kind="claim",payload=dict(comparison="cmp",run_id="x",quantity="improvement_pct"),
                    details=dict(displayed="12.30%",locations=[{"quote":quote,"path":"paper/main.md","line":2}]))}
    result = manuscript.review(evidence._Files(tmp_path),spec,{},records)
    assert not result["ok"]
    assert result["findings"][0]["code"]=="metric_direction_reversed"
    assert result["warnings"][0]["worst_case"]=="day_2"


def test_real_research_gate_uses_nested_source(tmp_path):
    write(tmp_path,"paper/main.tex",r"\begin{document}\input{section}\end{document}")
    write(tmp_path,"paper/section.tex",r"成本从 12 万元降低至 6 万元，降低了 10\%。")
    report = research.audit(tmp_path,"writing",only={"manuscript"},spec={"intake":{"deliverables":["paper"]}})
    assert not report["ok"] and report["findings"][0]["code"]=="relative_change_mismatch", report
    assert report["findings"][0]["path"]=="paper/section.tex"


def test_interprets_only_loaded_kit_macros(tmp_path):
    from mathagent_kit import bindings
    write(tmp_path, bindings.MACROS, r"\expandafter\def\csname maValcost\endcsname{75.00}")
    body = r"\begin{document}成本从100.00元降至\maVar{cost}元，降低了50\%。\end{document}"
    write(tmp_path,"paper/main.tex", body)
    assert paper_audit.audit(tmp_path,compiled=False)["ok"]
    write(tmp_path,"paper/main.tex", r"\input{_generated/vars.tex}"+body)
    findings = paper_audit.audit(tmp_path,compiled=False)["findings"]
    assert findings[0]["code"]=="relative_change_mismatch"
    assert "75.00" in findings[0]["excerpt"]


def test_direct_review_and_quality_both_check_arithmetic(tmp_path):
    write(tmp_path,"paper/main.md","## 摘要\n总成本从200.0元降至150.0元，降幅为50%。")
    result = manuscript.review(evidence._Files(tmp_path),{"intake":{},"output_mode":"docx"},{},{})
    assert not result["ok"]
    assert result["findings"][0]["code"]=="relative_change_mismatch"


def test_rendered_inline_identifier_vs_code_listing(tmp_path):
    report = review(tmp_path, "采用 \x60fig_q3_search_trajectory\x60 的构图。\n~~~py\nPROBLEM_FACTS.json\n~~~")
    assert [r["line"] for r in report["findings"]] == [1]

