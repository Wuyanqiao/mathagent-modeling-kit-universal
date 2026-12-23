"""The agreed question scope and data references must survive workspace handoff."""

import json
from pathlib import Path

import pytest

from kit_test_support import KIT_ROOT, make_confirmed_intake
from mathagent_kit import workspace


def test_question_scope_round_trips_to_both_checks(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(KIT_ROOT / "vendor" / "shared-scripts"))
    import capability_check
    import submission_check

    ws = tmp_path / "project"
    answers = make_confirmed_intake(data_source="none", problem_scope="Q03，q1, 3,21,101")
    result = workspace.init_workspace(ws, intake=answers, copy_utils=False)
    assert result["ok"] and result["spec"]["problem_scope"] == "3,1,21,101"
    for guide in ("AGENTS.md", "CLAUDE.md"):
        assert "<!-- MH_PROBLEM_SCOPE=3,1,21,101 -->" in (ws / guide).read_text(encoding="utf-8")
    assert capability_check._scope_numbers(ws / "PROBLEM_ANALYSIS.md") == [1, 3, 21, 101]
    assert submission_check._scope_numbers(ws) == [1, 3, 21, 101]
    # Workspaces created before scope normalization may still have Q-prefixed markers.
    (ws / "CLAUDE.md").write_text("<!-- MH_PROBLEM_SCOPE=q1,Q03 -->", encoding="utf-8")
    assert capability_check._scope_numbers(ws / "PROBLEM_ANALYSIS.md") == [1, 3]
    assert submission_check._scope_numbers(ws) == [1, 3]


@pytest.mark.parametrize("scope", ["Q0", "1,,2", "all,1", "-1", "1-2", "abc", [0, 2]])
def test_invalid_scope_cannot_silently_become_all(tmp_path, scope):
    ws = tmp_path / "project"
    answers = make_confirmed_intake(data_source="none", problem_scope=scope)
    result = workspace.init_workspace(ws, intake=answers, copy_utils=False)
    assert not result["ok"] and not ws.exists()
    assert any(err["field"] == "problem_scope" for err in result["intake"]["errors"])


def test_relative_reference_survives_working_directory_change(tmp_path, monkeypatch):
    source = tmp_path / "附件.csv"
    source.write_text("x\n1\n", encoding="utf-8")
    ws = tmp_path / "project"
    monkeypatch.chdir(tmp_path)
    answers = make_confirmed_intake(data_source=source.name, extra={"data_copy_policy": "reference_only"})
    assert workspace.init_workspace(ws, intake=answers, copy_utils=False)["ok"]
    assert not list((ws / "data").iterdir())
    monkeypatch.chdir(ws)
    spec = json.loads((ws / ".mh" / "writing_spec.json").read_text(encoding="utf-8"))
    assert Path(spec["data_source"]).samefile(source)
    assert spec["data_source"] == spec["intake"]["data_source"]
    assert spec["data_source"] in (ws / "AGENTS.md").read_text(encoding="utf-8")
    answers["data_source"] = str(Path("..") / source.name)
    second = workspace.init_workspace(ws, intake=answers, copy_utils=False)
    assert second["ok"] and not second["changed_fields"]
