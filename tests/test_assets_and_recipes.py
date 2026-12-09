"""Tests for asset search, bilingual semantic expansion, and all 274 runnable recipes (incl. 156 journal & #36-#44)."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "src"))

from mathagent_kit import assets, paths, runtime  # noqa: E402


def test_all_274_recipes_have_runnable_code():
    res = assets.search_recipes("", limit=50)
    assert res["total_matched"] == 274
    assert "journal" in res["code_categories"]

    # Check journal #1, #42, #100, #156 and new advanced #36..#44 extraction & AST validity
    for cat, num in (
        ("journal", 1), ("journal", 42), ("journal", 100), ("journal", 156),
        ("advanced", 36), ("advanced", 37), ("advanced", 38), ("advanced", 39), ("advanced", 40),
        ("advanced", 41), ("advanced", 42), ("advanced", 43), ("advanced", 44),
    ):
        rec = assets.get_recipe_code(cat, num)
        assert rec["ok"] is True, f"{cat} #{num} failed: {rec}"
        m = re.search(r"```python\n([\s\S]+?)```", rec["markdown"])
        assert m, f"{cat} #{num} missing python code block"
        ast.parse(m.group(1))
        if cat == "advanced" and num >= 36:
            assert rec["thumb_path"] and Path(rec["thumb_path"]).is_file()

    # Check get_recipe.py CLI also resolves journal recipes
    proc = runtime.run_python_script(
        paths.VENDOR_SCRIPTS_DIR / "get_recipe.py",
        ["journal", "1"],
        capture=True,
        timeout=30,
    )
    assert proc.returncode == 0
    assert "```python" in proc.stdout


def test_bilingual_synonym_semantic_search():
    # English acronym recalls Chinese/English recipes
    r_shap = assets.search_recipes("SHAP", limit=10)
    assert r_shap["returned"] > 0

    r_pareto = assets.search_recipes("Pareto", limit=10)
    assert r_pareto["returned"] > 0

    r_arima = assets.search_recipes("ARIMA", limit=10)
    assert r_arima["returned"] > 0

    r_code_only = assets.search_recipes("热力图", code_only=True, limit=10)
    assert r_code_only["returned"] > 0
    assert all(it["code_available"] for it in r_code_only["items"])

    # Scene alias resolution (CUMCM -> 国赛)
    t_cumcm = assets.search_figure_templates("roadmap", scene="CUMCM", limit=10)
    assert t_cumcm["returned"] > 0
    assert any("国赛" in it["scenes"] for it in t_cumcm["items"])


def test_figure_template_retrieval_and_profiles():
    tpl = assets.get_figure_template("overview-competition", palette="ink", include_source=True)
    assert tpl["ok"] is True
    assert tpl["html_path"] and Path(tpl["html_path"]).is_file()
    assert tpl["preview_png"] and Path(tpl["preview_png"]).is_file()
    assert "<div" in (tpl.get("html_source") or "")

    profiles = assets.list_docx_profiles()
    ids = {p["id"] for p in profiles}
    assert {"competition_zh", "competition_mcm", "stats_zh"}.issubset(ids)
