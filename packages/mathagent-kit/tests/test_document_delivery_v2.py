"""Offline PDF delivery with the actual preset engines and short bilingual fixtures."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kit_test_support import init_confirmed_workspace  # noqa: E402
from mathagent_kit import gates, runtime  # noqa: E402

# Keep the documents independent of optional TeX packages. Chinese text uses
# the font supplied by the CUMCM template, not an OS-specific font name.
ZH = r"""
\documentclass{article}
\begin{document}
\font\cjk="[simkai.ttf]" at 12pt \cjk
摘要：预测模型在留出集上的平均绝对误差为 $2$。
\newpage
\label{mh:body-start}
模型检验：两次预测的误差分别为 $1$ 和 $3$。
\[
  \frac{|1|+|3|}{2}=2.
\]
\label{mh:body-end}
\end{document}
"""

EN = r"""
\documentclass{article}
\begin{document}
\begin{center}Summary Sheet\end{center}
The mean absolute error is 2 on the held-out sample.
\newpage
\tableofcontents
\newpage
\section{Model validation}
The absolute errors are 1 and 3. Their mean is
\[
  \frac{|1|+|3|}{2}=2.
\]
\end{document}
"""


@pytest.mark.parametrize("preset,engine,source,markers", [
    ("cumcm", "xelatex", ZH, ("摘要", "模型检验")),
    ("mcm", "pdflatex", EN, ("Summary Sheet", "Contents", "Model validation")),
])
def test_offline_latex_delivery(tmp_path, preset, engine, source, markers):
    if not runtime.find_binary(engine):
        pytest.skip(f"Local {engine} unavailable")
    fitz = pytest.importorskip("fitz")
    ws = tmp_path / preset
    # Exercise the original rc2 comparison contract independently of adaptive registration.
    init_confirmed_workspace(ws, preset=preset, copy_utils=False,
        extra_intake={"baseline_strategy":"strict_arena","validation_plan":"cv_and_diagnostics"})
    paper = ws / "paper"
    if preset == "cumcm" and not (paper / "simkai.ttf").is_file():
        pytest.skip("CUMCM Kai font unavailable")
    (paper / "main.tex").write_text(source, encoding="utf-8")
    result = runtime.compile_latex_paper(ws)
    assert result["ok"] and result["engine"] == engine, result
    assert Path(result["pdf"]) == paper / "main.pdf"
    with fitz.open(result["pdf"]) as doc:
        assert doc.page_count == len(markers)
        for i, marker in enumerate(markers):
            assert marker in doc[i].get_text()
        if preset == "mcm":
            assert "Model validation" in doc[1].get_text()  # second-pass TOC
    report = gates.run_gate("compile", ws)
    assert report["passed"], [item for item in report["checks"] if item["status"] == "fail"]
    if preset == "mcm":
        (paper / "main.tex").write_text(r"\documentclass{article}\begin{document}\badcommand\end{document}", encoding="utf-8")
        failed = runtime.compile_latex_paper(ws)
        assert not failed["ok"] and failed["pdf"] is None
        assert "badcommand" in failed["tail_log"]


@pytest.mark.parametrize("distribution", ["miktex", "texlive"])
def test_offline_compile_options_and_failed_bibliography(tmp_path, monkeypatch, distribution):
    paper = tmp_path / "paper"
    paper.mkdir()
    (paper / "main.tex").write_text("fixture")
    (paper / "main.aux").write_text(r"\bibdata{refs}")
    (paper / "main.pdf").write_bytes(b"stale")
    monkeypatch.setattr(runtime, "find_binary", lambda name: f"/{distribution}/bin/{name}")
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, int(cmd[0].endswith("bibtex")), "", "")

    monkeypatch.setattr(runtime.subprocess, "run", run)
    result = runtime.compile_latex_paper(tmp_path)
    assert not result["ok"] and result["pdf"] is None
    tex, bib = calls
    assert "-halt-on-error" in tex
    if distribution == "miktex":
        assert "--disable-write18" in tex
        assert "--disable-installer" in tex and "--disable-installer" in bib
    else:
        assert "-no-shell-escape" in tex
        assert "--disable-installer" not in tex + bib
