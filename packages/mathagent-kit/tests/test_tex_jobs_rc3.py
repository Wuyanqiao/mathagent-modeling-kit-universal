"""Offline compiler, worker, artifact and helper migration regressions."""
from pathlib import Path
import json
import os
import subprocess
import sys
import time

import pytest

from mathagent_kit import bibliography, execution, gates, paths, runtime, tex_jobs, workspace


def paper(tmp_path):
    p = tmp_path / "paper"
    p.mkdir()
    (p / "main.tex").write_text("fixture")
    return p


def test_require_complete_entries_not_comments_or_old_bbl(tmp_path):
    p = paper(tmp_path)
    (p / "other.aux").write_text(r"\citation{key2}")
    (p / "main.aux").write_text("\\citation{key1}\n\\@input{other.aux}\n\\bibstyle{plain}\n\\bibdata{refs}")
    (p / "refs.bib").write_text("not used by fake")
    (p / "main.bbl").write_text("before")
    report = {}

    def incomplete(args, cwd):
        assert str(cwd).isascii()
        assert (cwd / "db0000.bib").is_file()
        assert r"\citation{key2}" in (cwd / "paper.aux").read_text()
        (cwd / "paper.bbl").write_text("\\begin{thebibliography}{2}\n\\bibitem{key1} text\n"
                                        "%\\bibitem{key2}\n\\end{thebibliography}")
        return subprocess.CompletedProcess(args, 0, "", "")
    result = bibliography.run(tmp_path, p / "main.tex", False, str, lambda _: False, incomplete, report)
    assert result.returncode and report["attempts"][0]["coverage"] == .5
    assert (p / "main.bbl").read_text() == "before"


def test_crash_retries_compatible_style_and_verifies_coverage(tmp_path):
    p = paper(tmp_path)
    (p / "main.aux").write_text("\\citation{key1}\n\\bibstyle{gbt7714-numeric}\n\\bibdata{refs}")
    (p / "refs.bib").write_text("bibliography")
    calls = []
    report = {}
    def compile_step(cmd, cwd):
        calls.append((cwd / "paper.aux").read_text())
        if len(calls) == 1:
            (cwd / "paper.bbl").write_bytes(b"")
            return subprocess.CompletedProcess(cmd, 0xc0000005, "", "")
        (cwd / "paper.bbl").write_text("\\begin{thebibliography}{1}\n\\bibitem[X(2017)]{key1} A\n"
                                        "\\end{thebibliography}")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    result = bibliography.run(tmp_path, p / "main.tex", False, str, lambda _: False, compile_step, report)
    assert not result.returncode and report["coverage"] == 1.0 and report["entries"] == 1
    assert "gbt7714-numerical" in calls[1] and "gbt7714-numerical" not in (p / "main.aux").read_text()


def test_bcf_remaps_local_sources_only(tmp_path):
    p = paper(tmp_path)
    aux = '<root><datasource>{}</datasource><citekey>k</citekey></root>'
    def call(args, cwd):
        assert "db0000.bib" in (cwd / "paper.bcf").read_text()
        (cwd / "paper.bbl").write_text("\\entry{k}{book}{}\n\\endentry\n\\endinput\n")
        return subprocess.CompletedProcess(args, 0, "", "")
    (p / "refs.bib").write_text("data")
    for value, ok in [("refs.bib", True), ("../../outside", False), ("https://example.invalid/request", False)]:
        (p / "main.bcf").write_text(aux.format(value))
        assert bool(bibliography.run(tmp_path, p / "main.tex", True, str, bool, call, {}).returncode) != ok


def test_expired_process_and_child_release_open_pdf(tmp_path):
    import psutil
    child = "import time; f=open('locked.pdf','w');f.write('held');f.flush();time.sleep(20)"
    script = ("import os,sys,subprocess,time;from pathlib import Path;"
              f"p=subprocess.Popen([sys.executable,'-c',{child!r}]);"
              "Path('ids').write_text(f'{os.getpid()} {p.pid}');time.sleep(20)")
    with pytest.raises(subprocess.TimeoutExpired):
        tex_jobs.run_step([sys.executable, "-c", script], cwd=tmp_path, env=os.environ.copy(),
                          timeout=2, capture_output=True)
    for pid in (tmp_path / "ids").read_text().split():
        try:
            assert psutil.Process(int(pid)).status() == psutil.STATUS_ZOMBIE
        except psutil.NoSuchProcess:
            pass
    (tmp_path / "locked.pdf").rename(tmp_path / "free.pdf")


def test_async_independent_build_status_without_competition(tmp_path):
    if not runtime.find_binary("pdflatex"):
        pytest.skip("No LaTeX installation")
    p = paper(tmp_path)
    (p / "main.tex").write_text(r"\documentclass{article}\begin{document}Math $x^2$.\end{document}")
    assert not runtime.compile_latex_paper(tmp_path, main="../other.tex", async_mode=True)["ok"]
    assert not execution.run(tmp_path, "build_status", {"job_id": "../../file"})["ok"]
    queued = runtime.compile_latex_paper(tmp_path, engine="pdflatex", async_mode=True, timeout_seconds=100)
    assert queued["status"] == "queued"
    t = time.monotonic()
    while time.monotonic() - t < 105:
        result = execution.run(tmp_path, "build_status", {"job_id": queued["job_id"]})
        if result.get("status") not in ("queued", "running"):
            break
        time.sleep(.2)
    assert result["status"] == "succeeded", result
    assert Path(result["result"]["pdf"]).stat().st_size > 0


def test_old_helper_requires_exact_digest_and_preserves_customizations(tmp_path, monkeypatch):
    import hashlib
    utils = tmp_path / "_utils"
    workspace._populate_utils(tmp_path)
    name = "contest_preset_compliance_check.py"
    original = (utils / name).read_bytes()
    known = b"old helper content"
    (utils / name).write_bytes(known)
    (utils / "academic_writing_check.py").write_bytes(b"personal")
    fake = tmp_path / "fixtures"
    (fake / "notices").mkdir(parents=True)
    (fake / "notices/workspace-helpers.json").write_text(json.dumps({name: [hashlib.sha256(known).hexdigest()]}))
    monkeypatch.setattr(paths, "VENDOR_DIR", fake)
    first = gates.run_gate("analysis", tmp_path)
    assert name in first["utils_migration"]["preserved"]
    assert (utils / name).read_bytes() == known
    update = gates.run_gate("analysis", tmp_path, sync_utils=True)["utils_migration"]
    assert update["updated"] == [name]
    assert (tmp_path / update["backup_dir"] / name).read_bytes() == known
    assert (utils / name).read_bytes() == original
    assert (utils / "academic_writing_check.py").read_bytes() == b"personal"
