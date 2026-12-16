"""Regression tests for the standalone statistics plan checker."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vendor" / "shared-scripts"))
import stats_coherence_check as checker


def write_plan(root, *, confirmed=True, n=4, method="描述统计", tables=True):
    if confirmed is not None:
        path = root / ".mh" / "writing_spec.json"
        path.parent.mkdir()
        path.write_text(json.dumps({"intake": {"confirmed": confirmed}}), encoding="utf-8-sig")
    names = [f"fig_q1_{i + 1}" for i in range(n)]
    plan = [
        "## 研究问题", f"### 研究问题一：{method}",
        "## 图表预规划", "<!-- BEGIN FIGURE_MANIFEST -->", "**数据图**",
        *(f"- {name}" for name in names), "<!-- END FIGURE_MANIFEST -->",
        *(f"- {name} (basic #1) 分组趋势 章节: 研究问题一" for name in names),
    ]
    if tables:
        plan += ["### 表格清单", *(f"- 表：统计{i} 章节: 正文" for i in range(4)), "- 表：汇总 章节: 附录"]
    (root / "TOPIC_PLAN.md").write_text("\n".join(plan), encoding="utf-8")


def test_confirmed_stats_plan_uses_advisory_counts(tmp_path, capsys):
    write_plan(tmp_path)
    assert checker.run(["--stage", "plan", "--root", str(tmp_path)]) == checker.EXIT_OK
    result = capsys.readouterr().out
    assert "fail=0 warn=3" in result
    assert "无需为凑数自动补图" in result
    assert "40% 仅供参考" in result
    assert "用了 4 次" in result


@pytest.mark.parametrize("confirmed", [None, False, "true", 1])
def test_legacy_or_unconfirmed_plans_keep_figure_checks(tmp_path, confirmed):
    write_plan(tmp_path, confirmed=confirmed)
    report = checker.Report()
    checker.run_plan(tmp_path, checker.research_questions(tmp_path), report)
    assert len(report.fails) == 3
    assert any("至少 6 张" in msg for msg in report.fails)
    assert any("进阶图型" in msg for msg in report.fails)
    assert any("同一种图型" in msg for msg in report.fails)


@pytest.mark.parametrize("n", [0, 1])
def test_required_method_evidence_still_blocks_even_with_empty_manifest(tmp_path, n):
    write_plan(tmp_path, n=n, method="双重差分")
    report = checker.Report()
    checker.run_plan(tmp_path, checker.research_questions(tmp_path), report)
    assert len(report.fails) == 1
    assert "平行趋势图" in report.fails[0]


def test_table_and_recipe_checks_still_block(tmp_path):
    write_plan(tmp_path, n=1, tables=False)
    plan = tmp_path / "TOPIC_PLAN.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("(basic #1)", ""), encoding="utf-8")
    report = checker.Report()
    checker.run_plan(tmp_path, checker.research_questions(tmp_path), report)
    assert len(report.fails) == 2
    assert any("配方编号" in msg for msg in report.fails)
    assert any("表格清单" in msg for msg in report.fails)
