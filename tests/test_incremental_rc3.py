"""Concurrent publication, paper fingerprints and measured paint regressions."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from mathagent_kit import execution as ex, execution_checks as checks, execution_policy, experiments
from mathagent_kit.tex_layout import signature


def write(ws, name, text):
    path = ws / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def initial(ws):
    spec = {"intake": {"confirmed": True, "decision_checkpoints": "none"}}
    write(ws, ".mh/writing_spec.json", json.dumps(spec))
    assert ex.initialize(ws)["ok"]
    return spec


def test_prevent_orphan_publish_after_takeover(tmp_path):
    ws = tmp_path.resolve()
    initial(ws)
    claim = {"task": "analysis", "owner": "author", "output_dirs": ["results/q1"]}
    for root in ("results", "../paper", "data/q1", ".mh", "data", "results/x/."):
        assert not ex.run(ws, "claim", {**claim, "output_dirs": [root]})["ok"]
    old = ex.run(ws, "claim", claim)
    assert old["ok"], old
    name = "results/q1/series.csv"
    stage = write(ws, old["staging"] + "/" + name, "1\n")
    now = ex.run(ws, "takeover", {"task": "analysis", "owner": "editor",
                 "previous_lease": old["lease"], "reason": "先前进程中止"})
    assert now["ok"] and now["staging"] != old["staging"]
    msg = {**old["complete_with"], "path": name, "sha256": checks.fingerprint(stage)}
    assert not ex.run(ws, "publish", msg)["ok"]
    new = write(ws, now["staging"] + "/" + name, "4\n")
    msg.update(now["complete_with"])
    assert not ex.run(ws, "publish", msg)["ok"]
    assert not (ws / name).exists()
    msg.update(sha256=checks.fingerprint(new))
    for path in ("results/q10/a.csv", "results/q1", "data/raw.csv", "results/q1/../q2/series.csv"):
        assert not ex.run(ws, "publish", {**msg, "path": path})["ok"]
    assert ex.run(ws, "publish", msg)["ok"]
    assert (ws / name).read_text() == "4\n"
    assert not ex.run(ws, "publish", {**msg, **old["complete_with"]})["ok"]


def test_mutually_exclusive_trees(tmp_path):
    ws = tmp_path.resolve()
    spec = initial(ws)
    state = ex._checked_state(ws / ".mh/state.json")
    plan = execution_policy.plan(spec, {})
    plan["tasks"]["data"]["depends_on"] = []
    a = ex._claim(ws, state, plan, "analysis", {"owner": "alpha", "output_dirs": ["results/q2"]})
    assert a["ok"]
    for root in ("results/q2/detail", "results/q2", "results/Q2"):
        with pytest.raises(ValueError, match="冲突"):
            ex._claim(ws, state, plan, "data", {"owner": "beta", "output_dirs": [root]})
    assert ex._claim(ws, state, plan, "data", {"owner": "beta", "output_dirs": ["results/q20"]})["ok"]


def test_multiprocess_lease_and_jsonl(tmp_path):
    ws = tmp_path.resolve()
    initial(ws)
    script = """from mathagent_kit import execution, experiments
from pathlib import Path
import sys
w=Path(sys.argv[1])
i=sys.argv[2]
claim=execution.run(w,"claim",{"owner":"worker"+i, "task":"analysis", "output_dirs":["results/p"+i]})
assert claim.get("ok") or "等待" in str(claim) or claim.get("error"),claim
for j in range(5):
    r=experiments.log_experiment(w,"q1","candidate","example",{"error":j},run_id=f"trial{i}-{j}")
    assert r.get("ok"), r
"""
    out = []
    env = {**os.environ, "PYTHONPATH": str(Path(ex.__file__).parents[1])}
    for i in range(5):
        out.append(subprocess.Popen([sys.executable, "-B", "-c", script, str(ws), str(i)], env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
    for child in out:
        std, _ = child.communicate(timeout=60)
        assert child.returncode == 0, std
    result = ex._checked_state(ws / ".mh/state.json")
    assert result["revision"] == 2 and result["tasks"]["analysis"]["status"] == "running"
    ledger = ws / "EXPERIMENT_LEDGER.jsonl"
    assert len({json.loads(r)["run_id"] for r in ledger.read_text(encoding="utf8").splitlines()}) == 25
    previous = ledger.read_bytes() + b'{"unfinished":'
    ledger.write_bytes(previous)
    assert not experiments.log_experiment(ws, "q1", "candidate", "ex", {"value": 1})["ok"]
    assert ledger.read_bytes() == previous


@pytest.mark.parametrize(("old", "new", "equal"), [
    (r"\includegraphics[width=.6\textwidth]{a}", r"\includegraphics[width=.74\textwidth]{a}", True),
    (r"\includegraphics[width=.6\textwidth]{a}", r"\includegraphics[width=.6\textwidth]{b}", False),
    (r"\includegraphics[trim=2 4 9 8]{a}", r"\includegraphics[trim=2 4 0 8]{a}", False),
    (r"\begin{tabular}{p{3cm}r}x&12\\\end{tabular}", r"\begin{tabular}{p{2cm}r}x&12\\\end{tabular}", True),
    (r"\begin{tabular}{rr}x&12\\\end{tabular}", r"\begin{tabular}{rr}x&12\end{tabular}", False),
    (r"\resizebox{\linewidth}{!}{data 7}", "data 7", True),
    (r"\resizebox{\linewidth}{!}{data 7}", "data 8", False),
    (r"\renewcommand{\arraystretch}{1.2}", r"\renewcommand{\arraystretch}{1.4}", True),
    (r"\begin{align}a&=0\\b&=2\end{align}",r"\begin{align}a&=0 b&=2\end{align}",False),
    (r"$x \small y$",r"$x  y$",False), ("2.03", "2.030", False),
    ("x\ny", "x\n\ny", False), (r"x\\y","x y",True),
    (r"\begin{verbatim}x\\y\end{verbatim}", r"\begin{verbatim}x y\end{verbatim}",False),
    (r"\newcommand{\v}{\small A}",r"\newcommand{\v}{ A}",False),
])
def test_safe_layout(tmp_path, old, new, equal):
    assert (signature(write(tmp_path, "before", old)) == signature(write(tmp_path, "after", new))) is equal


def test_three_layers_after_compilation(tmp_path, monkeypatch):
    w = tmp_path.resolve()
    spec = initial(w)
    keys = ("writing", "review", "compile", "delivery")
    model = execution_policy.plan(spec, {})
    model["tasks"] = {k: model["tasks"][k] for k in keys}
    model["tasks"]["writing"]["depends_on"] = []
    state = {"tasks": {}}
    ex._align(state, model)
    for name, body in {"paper/main.tex":r"Value 42 \input{tab}", "paper/tab.tex":r"\resizebox{.6\linewidth}{!}{x $f(t)$}",
                       "CLAIM_TRACE.md":"source", "REVIEW.md":"accepted", "paper/main.pdf":"paper",
                       "results/cmp_a.json":"{}", "plot_data/fig.csv":"a\n34"}.items():
        write(w,name,body)
    monkeypatch.setattr(checks, "verify", lambda *args: {"gate": {"status": "pass"}})
    monkeypatch.setattr(checks, "check_evidence", lambda *args: {})
    for key in keys:
        task = state["tasks"][key]
        inputs = ex._fingerprints(w, ["paper/main.tex"], {}) if key == "review" else {}
        task.update(status="running", started_epoch=0, started_at="now", lease="token", history=[],
                    owner="worker", attempts=1, inputs=inputs, extra=[])
        r = ex._complete(w, spec, state, model, key, {"lease":"token", "owner":"worker"}, "complete")
        assert r["ok"], r
    def states():
        ex._refresh(w, spec, state, model)
        return [state["tasks"][k]["status"] for k in keys]
    assert states() == ["done"] * 4
    for path in ("CLAIM_TRACE.md", "results/cmp_a.json", "plot_data/fig.csv"):
        write(w, path, "updated")
        assert states() == ["done"] * 3 + ["stale"]
    write(w, "paper/main.tex", r"\small Value 42 \input{tab}")
    write(w, "paper/tab.tex", r"\resizebox{.96\linewidth}{!}{x $f(t)$}")
    assert states() == ["done"] * 2 + ["stale"] * 2
    assert len(state["tasks"]["writing"]["layout_revisions"]) == 2
    write(w, "paper/tab.tex", r"\resizebox{.96\linewidth}{!}{x $f(t+1)$}")
    assert states() == ["stale"] * 4


def test_rendered_not_hidden_colours(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(ex.__file__).parents[2] / "vendor/shared-scripts"))
    import palette_audit as audit
    import pymupdf
    from PIL import Image, ImageDraw
    initial(tmp_path)
    write(tmp_path, ".mh/writing_spec.json", json.dumps({"intake": {"figure_palette": "okabe_ito"}}))
    base = tmp_path / "figures"
    base.mkdir(exist_ok=True)
    im = Image.new("RGBA", (100, 100), (240, 228, 66, 0))
    ImageDraw.Draw(im).rectangle((5, 5, 60, 60), fill="#0072B2")
    im.save(base / "contrast.png")
    with pymupdf.open() as doc:
        p = doc.new_page(width=100, height=100)
        p.draw_rect((1,1,90,90), color=None, fill=(240/255,228/255,66/255))
        p.draw_rect((0,0,100,100), color=None, fill=(0,114/255,178/255))
        doc.save(base / "hidden.pdf")
    r = audit.audit_workspace_palettes(tmp_path)
    assert r["contrast_screen"]["review_count"] > 0
    assert r["effective"]["background"] == 0
    assert len(r["observed"]) == 2
    assert all(q["selected"] == ["#0072B2"] for q in r["observed"].values())
    assert audit.main(["--workspace",str(tmp_path),"--fail-on","any"]) == 0
    ImageDraw.Draw(im).rectangle((72, 5, 95, 85), fill="#F0E442")
    im.save(base / "contrast.png")
    assert audit.main(["--workspace",str(tmp_path),"--fail-on","background"]) == 1
