"""The desktop catalogue selector must be respected without making network calls in tests."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mathagent_kit import mcp_server, runtime  # noqa: E402


@pytest.mark.parametrize("name", ["openalex", "crossref", "semantic_scholar", "arxiv", "dblp", "aminer"])
def test_catalogue_selection(tmp_path, monkeypatch, name):
    calls = []

    def offline(script, args, **options):
        calls.append((script.name, args, options["cwd"]))
        payload = {"status": "ok", "items": [{"title": "Sample", "source": name}]}
        return subprocess.CompletedProcess([], 0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(runtime, "run_python_script", offline)
    blocks, error = mcp_server._invoke_tool("search_literature", {
        "mode": "search", "query": "heat transfer", "max_results": 7, "providers": [name],
        "workspace": str(tmp_path),
    })
    assert not error
    assert json.loads(blocks[0]["text"])["items"][0]["source"] == name
    assert calls == [("scholar_fetch.py", ["scout-source", name, "--term=heat transfer", "--max", "7"], tmp_path.resolve())]


def test_rejects_unknown_catalogue(monkeypatch):
    monkeypatch.setattr(runtime, "run_python_script", lambda *a, **k: pytest.fail("unexpected tool invocation"))
    _, error = mcp_server._invoke_tool("search_literature", {
        "mode": "search", "query": "search", "providers": ["unknown"],
    })
    assert error


def test_offline_project_never_sends_search_terms(tmp_path, monkeypatch):
    mh = tmp_path / ".mh"
    mh.mkdir()
    (mh / "writing_spec.json").write_text(json.dumps({
        "intake": {"confirmed": True, "literature_mode": "offline_provided"},
    }), encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("network process started"))
    blocks, error = mcp_server._invoke_tool("search_literature", {
        "mode": "search", "query": "private", "providers": ["arxiv"], "workspace": str(tmp_path),
    })
    assert error
    assert not json.loads(blocks[0]["text"])["items"]
