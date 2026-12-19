"""Release invariants for single-skill discovery and LaTeX recovery."""
from pathlib import Path
import hashlib
import subprocess

import pytest

from mathagent_kit import installer, registry, routing, tex_packages


def test_routes_are_complete_and_scoped():
    rows = {row["id"]:row["parameters"] for row in registry.browse("routes")["items"]}
    assert set(rows["full"]["fields"]) == set(registry.ids("startup"))
    assert "figure_palette" in rows["plot"]["fields"]
    assert "contest_year" not in rows["plot"]["fields"]
    assert "model_preference" not in rows["compile"]["fields"]
    assert "reviewer_mode" in rows["review"]["fields"]
    assert "figure_style" not in rows["review"]["fields"]
    assert len(list(routing.entry_dir().glob("modules/*/GUIDE.md"))) == 22


def test_migration_recognizes_exact_content_across_both_roots(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    native = tmp_path / ".codex/skills"
    shared = tmp_path / ".agents/skills"
    source = b"# Released guide\n"
    known = (hashlib.sha256(source).hexdigest(),)
    monkeypatch.setattr(installer, "LEGACY_SKILLS",
                        {n:known for n in (routing.ENTRY, "paper-figure", "comp-modeling")})
    for path in (native, shared):
        for name in (routing.ENTRY, "paper-figure", "comp-modeling"):
            directory = path / name
            directory.mkdir(parents=True)
            (directory / "SKILL.md").write_bytes(b"my own skill" if name == "comp-modeling" else
                                                 b"\xef\xbb\xbf" + source.replace(b"\n", b"\r\n"))
    dry = installer.install_skills("codex", dry_run=True)
    assert len(dry["migrated"]) == 3 and len(dry["preserved"]) == 2
    assert len(list(tmp_path.rglob("SKILL.md"))) == 6
    installed = installer.install_skills("codex", packs=["figures"])
    assert installed["skills"] == [routing.ENTRY]
    for record in installed["migrated"] + installed["backups"]:
        assert (Path(record["backup"])/"SKILL.md").read_text(encoding="utf-8-sig") == source.decode()
    for root in (native, shared):
        assert (root/"comp-modeling/SKILL.md").read_bytes() == b"my own skill"
        assert not (root/"paper-figure/SKILL.md").exists()
    assert not (native/routing.ENTRY).exists()
    assert len(list((shared/routing.ENTRY).rglob("SKILL.md"))) == 1
    assert len(list((shared/routing.ENTRY).rglob("GUIDE.md"))) == 22
    again = installer.install_skills("agents")
    assert not again["migrated"] and not again["backups"]


def proc(cmd, diagnostic="", code=0):
    return subprocess.CompletedProcess(cmd, code, diagnostic, "")


@pytest.mark.parametrize("value", ["chapters/intro.tex", "foo.tex", "../foo.sty", "photo.png",
                                    "--evil.sty", "a&b.sty", "x/hello.cls", "refs.bib"])
def test_do_not_install_manuscript_files(value):
    assert tex_packages.missing_file(f"File \x60{value}' not found") is None


@pytest.mark.parametrize("env,permitted", [
    ({},False), ({"MATHAGENT_OFFLINE":"1"},False), ({"MATHAGENT_TEX_AUTO_INSTALL":"0"},False),
    ({"MATHAGENT_TEX_AUTO_INSTALL":"1"},True),
    ({"MATHAGENT_TEX_AUTO_INSTALL":"1", "MATHAGENT_OFFLINE":"1"},False),
    ({"MATHAGENT_TEX_AUTO_INSTALL":"ask"},False),
])
def test_miktex_recovery_keeps_shell_escape_disabled(env,permitted):
    cmd = ["xelatex", "--disable-installer", "--disable-write18", "./main.tex"]
    steps, events = [], []

    def run(args):
        steps.append(args)
        if "--disable-installer" in args:
            return proc(args, "LaTeX Error: File \x60foo.sty' not found.", 1)
        return proc(args)

    result = tex_packages.run_with_repair(cmd, run, env, events)
    assert bool(result.returncode) == (not permitted)
    assert events[0]["resolved"] == permitted
    assert len(steps) == (2 if permitted else 1)
    assert all("--disable-write18" in args for args in steps)
    if permitted:
        assert "--enable-installer" in steps[-1]


def test_texlive_maps_file_to_package_and_retries(monkeypatch):
    monkeypatch.setattr(tex_packages.shutil, "which", lambda *a, **kw: "/texlive/bin/tlmgr")
    calls, events = [], []

    def run(args):
        if not calls:
            return proc(args, "File \x60foo.sty' not found", 1)
        return proc(args)

    def manager(args, **kwargs):
        calls.append(args)
        return proc(args, "bundle-name:\n  texmf-dist/tex/latex/vendor/foo.sty\n")

    result = tex_packages.run_with_repair(["pdflatex"], run, {"MATHAGENT_TEX_AUTO_INSTALL":"1"}, events, manager)
    assert result.returncode == 0
    assert calls[0][-1] == r"/foo\.sty$"
    assert calls[1][1:] == ["install", "bundle-name"]
    assert events[0]["resolved"]
