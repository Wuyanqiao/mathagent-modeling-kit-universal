"""Read-only setup diagnostics against a synthetic home and synthetic packs."""

import json
from pathlib import Path

import pytest

from kit_test_support import KIT_ROOT  # noqa: F401 - sets the local src import path
from mathagent_kit import cli, installer, paths, runtime, setup_all


@pytest.fixture
def isolated_skills(tmp_path, monkeypatch):
    home = tmp_path / "home"
    packs = tmp_path / "packs"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(paths, "USER_CONFIG_FILE", home / ".mathagent/config.toml")
    monkeypatch.setattr(paths, "SKILLS_DIR", packs)
    monkeypatch.setattr(runtime, "check_html_renderer", lambda: {"ready": False})
    monkeypatch.setattr(runtime, "find_runtime_python", lambda: None)
    monkeypatch.setattr(runtime, "find_binary", lambda name: None)
    monkeypatch.setattr(setup_all.shutil, "which", lambda name: None)
    for pack, name in (("core", "workflow"), ("figures", "drawing"), ("figures", "diagram"),
                       ("figures", "palette")):
        source = packs / installer.PACK_ALIASES[pack] / name
        source.mkdir(parents=True)
        (source / "SKILL.md").write_bytes(f"# {name}\nCurrent instructions\n".encode())
    dest = home / ".agents/skills"
    for _, source in installer.iter_pack_skills()[1]:
        target = dest / source.name
        target.mkdir(parents=True)
        body = (source / "SKILL.md").read_bytes()
        (target / "SKILL.md").write_bytes(b"\xef\xbb\xbf" + body.replace(b"\n", b"\r\n"))
        if source.name != "palette":
            marker = {"owner": installer.SKILL_OWNER_ID, "skill": source.name}
            (target / installer.SKILL_OWNER_MARKER).write_text(json.dumps(marker), encoding="utf-8")
    return dest


def _snapshot(folder):
    return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None
            for p in folder.rglob("*")}


def test_current_includes_unowned_and_ignores_only_bom_and_line_endings(isolated_skills):
    status = setup_all.check_setup_status()["agents"]
    assert status["codex"] == {"detected": False}
    universal = status["universal_agents"]
    assert universal["skills_owned"] == "3/4"
    assert universal["skills_installed"] == universal["skills_current"] == "4/4"
    assert universal["skills_drifted"] == []
    assert "skills_upgrade" not in universal


def test_check_reports_drift_and_exact_pack_scope_without_writes(tmp_path, isolated_skills, capsys):
    (isolated_skills / "drawing/SKILL.md").write_text("Old instructions", encoding="utf-8")
    (isolated_skills / "palette/SKILL.md").write_text("Private custom content", encoding="utf-8")
    (isolated_skills / "diagram/custom.txt").write_text("Preserve this", encoding="utf-8")
    before = _snapshot(tmp_path)
    assert cli.main(["setup", "--check", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)["agents"]["universal_agents"]
    assert report["skills_installed"] == "4/4"
    assert report["skills_current"] == "2/4"
    assert report["skills_drifted"] == ["drawing", "palette"]
    upgrade = report["skills_upgrade"]
    assert upgrade["dry_run"] == "mma install-skills --target agents --packs figures --dry-run"
    assert upgrade["replace_without_backup"] == ["diagram", "drawing"]
    assert upgrade["automatic_backup"] == ["palette"]
    assert cli.main(["setup", "--check"]) == 0
    text = capsys.readouterr().out
    assert "SKILL.md current=2/4" in text and "drawing, palette" in text
    assert "without backup" in text and installer.BACKUP_DIR_NAME in text
    assert "Private custom content" not in text
    assert cli.main([*upgrade["dry_run"].split()[1:], "--json"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["dry_run"] and plan["skills"] == upgrade["skills"]
    assert plan["replaced_owned"] == upgrade["replace_without_backup"]
    assert [b["skill"] for b in plan["backups"]] == upgrade["automatic_backup"]
    assert _snapshot(tmp_path) == before


def test_corrupt_missing_and_never_installed_are_distinct(tmp_path, isolated_skills):
    (isolated_skills / "drawing/SKILL.md").write_bytes(b"\xff")
    (isolated_skills / "workflow/SKILL.md").unlink()
    client = tmp_path / "home/.codex"
    client.mkdir()
    before = _snapshot(tmp_path)
    agents = setup_all.check_setup_status()["agents"]
    report = agents["universal_agents"]
    assert report["skills_unreadable"] == ["drawing"]
    assert report["skills_missing"] == ["workflow"]
    assert report["skills_current"] == "2/4"
    assert report["skills_installed"] == "3/4"
    assert report["skills_drifted"] == []
    assert agents["codex"]["skills_current"] == "0/4"
    assert "--target codex --packs core,figures" in agents["codex"]["skills_upgrade"]["dry_run"]
    assert _snapshot(tmp_path) == before
