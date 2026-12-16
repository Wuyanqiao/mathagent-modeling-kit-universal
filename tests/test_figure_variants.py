"""Tests for local figure_variants, 6-stage quality gates, formal counts, impact audit, and server removal."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

_KIT_ROOT = Path(__file__).resolve().parents[1]
_SRC_DIR = _KIT_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from mathagent_kit import figure_variants, gates, paths, progress  # noqa: E402


def _load_change_impact_module() -> Any:
    script = paths.VENDOR_SCRIPTS_DIR / "change_impact_audit.py"
    spec = importlib.util.spec_from_file_location("_test_change_impact_audit", str(script))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_spec(
    ws: Path,
    *,
    preset: str = "cumcm",
    output_mode: str = "docx",
    figure_variants_n: int = 1,
    variant_targets: list[str] | None = None,
    figure_types: list[str] | None = None,
    confirmed: bool = True,
    include_intake: bool = True,
) -> Path:
    targets = list(variant_targets or [])
    ftypes = list(figure_types or ["auto"])
    spec: dict[str, Any] = {
        "schema_version": 3,
        "preset": preset,
        "output_mode": output_mode,
        "language": "zh",
        "title": "Test Problem",
        "figure_types": ftypes,
        "figure_variants": figure_variants_n,
        "variant_targets": targets,
    }
    if include_intake:
        spec["intake"] = {
            "confirmed": confirmed,
            "preset": preset,
            "title": "Test Problem",
            "data_source": "./data",
            "problem_scope": "",
            "figure_style": "academic",
            "diagram_engine": "html",
            "run_mode": "auto",
            "subagent_mode": "auto",
            "fast_mode": False,
            "bigdata": False,
            "figure_types": ftypes,
            "figure_variants": figure_variants_n,
            "variant_targets": targets,
        }
    p = ws / ".mh" / "writing_spec.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _create_variant_group(
    ws: Path,
    fig_name: str,
    variants: dict[int, tuple[str, dict[str, bytes]]],
) -> Path:
    gdir = ws / "figures" / "_variants" / fig_name
    gdir.mkdir(parents=True, exist_ok=True)
    meta: dict[str, Any] = {}
    for idx, (label, files) in variants.items():
        meta[str(idx)] = {"label": label}
        for ext, payload in files.items():
            ext_clean = ext if ext.startswith(".") else f".{ext}"
            (gdir / f"{idx}{ext_clean}").write_bytes(payload)
    (gdir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return gdir


def _stub_external_gate_scripts(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_run_script_check(
        name: str,
        script: Path,
        args: list[str],
        ws: Path,
        *,
        advisory: bool = False,
        skip_codes: tuple[int, ...] = (2,),
        warn_codes: tuple[int, ...] = (),
    ) -> dict[str, Any]:
        return {"name": name, "status": "pass", "returncode": 0, "stdout": "", "stderr": ""}

    monkeypatch.setattr(gates, "_run_script_check", _fake_run_script_check)


# ---------------------------------------------------------------------------
# 1. Single-variant (default / no opt-in)
# ---------------------------------------------------------------------------


def test_one_variant_no_opt_in_clean_and_rejects_selection(tmp_path: Path) -> None:
    _write_spec(tmp_path, figure_variants_n=1, variant_targets=[])

    listed = figure_variants.list_variants(tmp_path)
    assert listed["ok"] is True
    assert listed["opt_in"] is False
    assert listed["figure_variants"] == 1
    assert listed["count"] == 0
    assert listed["pending_count"] == 0
    assert listed["issues"] == []

    sel = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert sel["ok"] is False
    assert "not opted in" in sel["error"].lower()

    chk = gates._check_figure_variants(tmp_path)
    assert chk["status"] == "skipped"


def test_one_variant_rejects_unauthorized_variant_dir_and_fails_gates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_external_gate_scripts(monkeypatch)
    _write_spec(tmp_path, figure_variants_n=1, variant_targets=[])
    (tmp_path / "figures").mkdir(parents=True, exist_ok=True)
    (tmp_path / "figures" / "fig_q1_result.png").write_bytes(b"PNG-CORE")
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {1: ("折线图", {".png": b"PNG-V1"}), 2: ("热力图", {".png": b"PNG-V2"})},
    )

    listed = figure_variants.list_variants(tmp_path)
    assert listed["opt_in"] is False
    assert listed["unauthorized_groups"] == ["fig_q1_result"]
    assert listed["groups"][0]["authorized"] is False
    assert listed["groups"][0]["status"] == "unauthorized"

    sel = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert sel["ok"] is False

    fig_gate = gates.run_gate("figures", tmp_path)
    assert fig_gate["passed"] is False
    fv_chk = next(c for c in fig_gate["checks"] if c["name"] == "figure_variants")
    assert fv_chk["status"] == "fail"
    assert "fig_q1_result" in fv_chk["unauthorized_groups"]


# ---------------------------------------------------------------------------
# 2. 3 variants: multi-format per logical chart, selection, stale cleanup, user artifacts
# ---------------------------------------------------------------------------


def test_three_variants_multiformat_counts_one_logical_chart_per_variant(tmp_path: Path) -> None:
    _write_spec(
        tmp_path,
        figure_variants_n=3,
        variant_targets=["fig_q1_result"],
        figure_types=["折线图", "热力图", "箱线图"],
    )
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {
            1: ("折线图", {".png": b"PNG-1", ".pdf": b"%PDF-1"}),
            2: ("热力图", {".png": b"PNG-2"}),
            3: ("箱线图", {".pdf": b"%PDF-3", ".svg": b"<svg>3</svg>", ".html": b"<div>3</div>"}),
        },
    )

    listed = figure_variants.list_variants(tmp_path)
    assert listed["ok"] is True
    assert listed["opt_in"] is True
    assert listed["figure_variants"] == 3
    assert listed["count"] == 1
    assert listed["valid_count"] == 1
    assert listed["pending_count"] == 1
    assert listed["selected_count"] == 0
    assert listed["issues"] == []

    grp = listed["groups"][0]
    assert grp["valid"] is True
    assert grp["variant_count"] == 3  # 6 files -> 3 logical variants
    assert grp["status"] == "pending"
    assert [v["index"] for v in grp["variants"]] == [1, 2, 3]
    assert grp["variants"][0]["formats"] == ["pdf", "png"]
    assert grp["variants"][1]["formats"] == ["png"]
    assert grp["variants"][2]["formats"] == ["html", "pdf", "svg"]


def test_select_variant_promotes_exact_files_and_cleans_stale_mixed_formats_preserving_user_artifacts(
    tmp_path: Path,
) -> None:
    _write_spec(
        tmp_path,
        figure_variants_n=3,
        variant_targets=["fig_q1_result"],
        figure_types=["折线图", "热力图", "箱线图"],
    )
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {
            1: ("折线图", {".png": b"PNG-V1", ".pdf": b"%PDF-V1"}),
            2: ("热力图", {".png": b"PNG-V2"}),
            3: ("箱线图", {".pdf": b"%PDF-V3", ".svg": b"<svg>V3</svg>"}),
        },
    )

    # Unrelated user artifacts that must NEVER be deleted
    fig_dir = tmp_path / "figures"
    user_notes = fig_dir / "notes.txt"
    user_other_fig = fig_dir / "fig_q2_other.pdf"
    user_results = fig_dir / "problem_1_results.json"
    user_custom_pptx = fig_dir / "fig_q1_result.pptx"
    user_notes.write_text("keep me", encoding="utf-8")
    user_other_fig.write_bytes(b"%PDF-OTHER")
    user_results.write_text('{"ok": true}', encoding="utf-8")
    user_custom_pptx.write_bytes(b"USER-CUSTOM-DECK")

    # Pick variant 1 (has .png + .pdf)
    r1 = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r1["ok"] is True
    assert r1["choice"] == 1
    assert r1["label"] == "折线图"
    assert sorted(r1["promoted_files"]) == ["figures/fig_q1_result.pdf", "figures/fig_q1_result.png"]
    assert (fig_dir / "fig_q1_result.png").read_bytes() == b"PNG-V1"
    assert (fig_dir / "fig_q1_result.pdf").read_bytes() == b"%PDF-V1"
    assert (tmp_path / ".mh" / "figure_variants.json").is_file()

    # Switch to variant 2 (has .png ONLY -> stale .pdf from choice 1 MUST be removed)
    r2 = figure_variants.select_variant(tmp_path, "fig_q1_result", "2")
    assert r2["ok"] is True
    assert r2["choice"] == 2
    assert r2["label"] == "热力图"
    assert r2["promoted_files"] == ["figures/fig_q1_result.png"]
    assert r2["removed_stale"] == ["figures/fig_q1_result.pdf"]
    assert (fig_dir / "fig_q1_result.png").read_bytes() == b"PNG-V2"
    assert not (fig_dir / "fig_q1_result.pdf").exists()

    # Switch to variant 3 (has .pdf + .svg -> stale .png from choice 2 MUST be removed)
    r3 = figure_variants.select_variant(tmp_path, "fig_q1_result", 3)
    assert r3["ok"] is True
    assert r3["choice"] == 3
    assert sorted(r3["promoted_files"]) == ["figures/fig_q1_result.pdf", "figures/fig_q1_result.svg"]
    assert r3["removed_stale"] == ["figures/fig_q1_result.png"]
    assert not (fig_dir / "fig_q1_result.png").exists()
    assert (fig_dir / "fig_q1_result.pdf").read_bytes() == b"%PDF-V3"
    assert (fig_dir / "fig_q1_result.svg").read_bytes() == b"<svg>V3</svg>"

    # All unrelated user artifacts remain untouched
    assert user_notes.read_text(encoding="utf-8") == "keep me"
    assert user_other_fig.read_bytes() == b"%PDF-OTHER"
    assert user_results.read_text(encoding="utf-8") == '{"ok": true}'
    assert user_custom_pptx.read_bytes() == b"USER-CUSTOM-DECK"

    listed = figure_variants.list_variants(tmp_path)
    assert listed["selected_count"] == 1
    assert listed["pending_count"] == 0
    assert listed["groups"][0]["selected"] == 3
    assert listed["groups"][0]["selection_stale"] is False


def test_stale_version_detected_when_source_modified_or_promoted_removed_and_cleared_on_reselect(
    tmp_path: Path,
) -> None:
    _write_spec(tmp_path, figure_variants_n=3, variant_targets=["fig_q1_result"])
    gdir = _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {
            1: ("折线图", {".png": b"PNG-V1-OLD"}),
            2: ("热力图", {".png": b"PNG-V2"}),
            3: ("散点图", {".png": b"PNG-V3"}),
        },
    )

    assert figure_variants.select_variant(tmp_path, "fig_q1_result", 1)["ok"] is True

    # Mutate variant 1 source without re-promoting -> must detect stale version
    (gdir / "1.png").write_bytes(b"PNG-V1-UPDATED")
    listed = figure_variants.list_variants(tmp_path)
    grp = listed["groups"][0]
    assert grp["selection_stale"] is True
    assert grp["selected"] is None
    assert grp["status"] == "stale"
    assert "fig_q1_result" in listed["stale_figures"]
    assert gates._check_figure_variants(tmp_path)["status"] == "fail"

    # Re-select variant 1 -> promotes updated bytes and clears stale flag
    re_res = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert re_res["ok"] is True
    assert (tmp_path / "figures" / "fig_q1_result.png").read_bytes() == b"PNG-V1-UPDATED"
    listed_after = figure_variants.list_variants(tmp_path)
    assert listed_after["groups"][0]["selection_stale"] is False
    assert listed_after["groups"][0]["selected"] == 1
    assert gates._check_figure_variants(tmp_path)["status"] == "pass"

    # Delete promoted file -> detected as stale
    (tmp_path / "figures" / "fig_q1_result.png").unlink()
    listed_missing = figure_variants.list_variants(tmp_path)
    assert listed_missing["groups"][0]["selection_stale"] is True
    assert listed_missing["groups"][0]["selected"] is None


# ---------------------------------------------------------------------------
# 3. >5 variants (no historical 1-5 or binary limit)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("total_variants,pick_idx", [(7, 7), (10, 10)])
def test_more_than_five_variants_numeric_order_and_selection(
    tmp_path: Path, total_variants: int, pick_idx: int
) -> None:
    labels = [f"ChartType_{i}" for i in range(1, total_variants + 1)]
    _write_spec(
        tmp_path,
        figure_variants_n=total_variants,
        variant_targets=["fig_q1_multi"],
        figure_types=labels,
    )
    _create_variant_group(
        tmp_path,
        "fig_q1_multi",
        {
            i: (labels[i - 1], {".png": f"PNG-{i}".encode(), ".pdf": f"%PDF-{i}".encode()})
            for i in range(1, total_variants + 1)
        },
    )

    listed = figure_variants.list_variants(tmp_path)
    assert listed["opt_in"] is True
    assert listed["figure_variants"] == total_variants
    assert listed["issues"] == []
    grp = listed["groups"][0]
    assert grp["valid"] is True
    assert grp["variant_count"] == total_variants
    # Strict numeric sorting: 1..10, never lexicographic 1, 10, 2, ...
    assert [v["index"] for v in grp["variants"]] == list(range(1, total_variants + 1))

    sel = figure_variants.select_variant(tmp_path, "fig_q1_multi", pick_idx)
    assert sel["ok"] is True
    assert sel["choice"] == pick_idx
    assert sel["label"] == labels[pick_idx - 1]
    assert (tmp_path / "figures" / "fig_q1_multi.png").read_bytes() == f"PNG-{pick_idx}".encode()
    assert (tmp_path / "figures" / "fig_q1_multi.pdf").read_bytes() == f"%PDF-{pick_idx}".encode()
    assert gates._check_figure_variants(tmp_path)["status"] == "pass"


# ---------------------------------------------------------------------------
# 4. Error & rejection cases
# ---------------------------------------------------------------------------


def test_rejects_malformed_paths_and_names(tmp_path: Path) -> None:
    _write_spec(tmp_path, figure_variants_n=2, variant_targets=["fig_q1_result"])
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {1: ("折线图", {".png": b"P1"}), 2: ("热力图", {".png": b"P2"})},
    )

    for bad_name in ("", "   ", "../escape", "a/b", "a\\b", "fig_q1_result.png", "_hidden", ".dot", "fig q1"):
        res = figure_variants.select_variant(tmp_path, bad_name, 1)
        assert res["ok"] is False, f"Expected failure for {bad_name!r}"

    # Malformed entries directly inside figures/_variants/
    (tmp_path / "figures" / "_variants" / "stray.png").write_bytes(b"STRAY")
    (tmp_path / "figures" / "_variants" / "bad.name").mkdir()
    listed = figure_variants.list_variants(tmp_path)
    assert len(listed["malformed_entries"]) == 2
    assert gates._check_figure_variants(tmp_path)["status"] == "fail"


def test_rejects_wrong_count_and_non_contiguous_indices(tmp_path: Path) -> None:
    _write_spec(tmp_path, figure_variants_n=3, variant_targets=["fig_q1_result"])

    # Too few (2 of 3)
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {1: ("折线图", {".png": b"P1"}), 2: ("热力图", {".png": b"P2"})},
    )
    assert figure_variants.select_variant(tmp_path, "fig_q1_result", 1)["ok"] is False
    assert gates._check_figure_variants(tmp_path)["status"] == "fail"

    # Non-contiguous ({1, 2, 4})
    gdir = tmp_path / "figures" / "_variants" / "fig_q1_result"
    (gdir / "4.png").write_bytes(b"P4")
    (gdir / "meta.json").write_text(
        json.dumps({"1": {"label": "折线图"}, "2": {"label": "热力图"}, "4": {"label": "箱线图"}}, ensure_ascii=False),
        encoding="utf-8",
    )
    res_nc = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert res_nc["ok"] is False
    assert "non-contiguous" in res_nc["error"].lower()

    # Too many (4 of 3)
    (gdir / "3.png").write_bytes(b"P3")
    (gdir / "meta.json").write_text(
        json.dumps(
            {
                "1": {"label": "折线图"},
                "2": {"label": "热力图"},
                "3": {"label": "箱线图"},
                "4": {"label": "雷达图"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    res_many = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert res_many["ok"] is False
    assert "wrong variant count" in res_many["error"].lower()


def test_rejects_missing_meta_missing_labels_invalid_keys_and_duplicate_types(tmp_path: Path) -> None:
    _write_spec(tmp_path, figure_variants_n=2, variant_targets=["fig_q1_result"])
    gdir = _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {1: ("折线图", {".png": b"P1"}), 2: ("热力图", {".png": b"P2"})},
    )

    # Missing meta.json
    (gdir / "meta.json").unlink()
    r = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r["ok"] is False and "meta.json" in r["error"].lower()

    # Corrupt JSON
    (gdir / "meta.json").write_text("{bad json", encoding="utf-8")
    r = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r["ok"] is False

    # Missing label for variant 2
    (gdir / "meta.json").write_text(json.dumps({"1": {"label": "折线图"}}), encoding="utf-8")
    r = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r["ok"] is False and "label" in r["error"].lower()

    # Empty whitespace label
    (gdir / "meta.json").write_text(
        json.dumps({"1": {"label": "折线图"}, "2": {"label": "   "}}), encoding="utf-8"
    )
    r = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r["ok"] is False and "label" in r["error"].lower()

    # Legacy non-numeric key
    (gdir / "meta.json").write_text(
        json.dumps({"1": {"label": "折线图"}, "2": {"label": "热力图"}, "A": {"label": "旧方案"}}),
        encoding="utf-8",
    )
    r = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r["ok"] is False and "malformed key" in r["error"].lower()

    # Exact duplicate label
    (gdir / "meta.json").write_text(
        json.dumps({"1": {"label": "折线图"}, "2": {"label": "折线图"}}), encoding="utf-8"
    )
    r = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r["ok"] is False and "duplicate" in r["error"].lower()

    # Case & whitespace normalized duplicate label
    (gdir / "meta.json").write_text(
        json.dumps({"1": {"label": "Line Chart"}, "2": {"label": "  line   chart "}}),
        encoding="utf-8",
    )
    r = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r["ok"] is False and "duplicate" in r["error"].lower()


def test_rejects_nonexistent_and_invalid_choices(tmp_path: Path) -> None:
    _write_spec(tmp_path, figure_variants_n=3, variant_targets=["fig_q1_result"])
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {
            1: ("折线图", {".png": b"P1"}),
            2: ("热力图", {".png": b"P2"}),
            3: ("箱线图", {".png": b"P3"}),
        },
    )

    for bad_choice in (0, -1, 4, 99, "0", "-2", "01", "A", "B", "1.5", "", True, False, None):
        res = figure_variants.select_variant(tmp_path, "fig_q1_result", bad_choice)  # type: ignore[arg-type]
        assert res["ok"] is False, f"Expected choice rejection for {bad_choice!r}"


def test_rejects_no_opt_in_unconfirmed_and_unauthorized_targets(tmp_path: Path) -> None:
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {1: ("折线图", {".png": b"P1"}), 2: ("热力图", {".png": b"P2"})},
    )

    # 1. Missing writing_spec.json
    assert figure_variants.select_variant(tmp_path, "fig_q1_result", 1)["ok"] is False

    # 2. Unconfirmed intake (confirmed=False)
    _write_spec(tmp_path, figure_variants_n=2, variant_targets=["fig_q1_result"], confirmed=False)
    res_unconf = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert res_unconf["ok"] is False
    assert "confirmed" in res_unconf["error"].lower()

    # 3. Intake dict missing confirmed key
    spec_p = tmp_path / ".mh" / "writing_spec.json"
    spec_data = json.loads(spec_p.read_text(encoding="utf-8"))
    del spec_data["intake"]["confirmed"]
    spec_p.write_text(json.dumps(spec_data), encoding="utf-8")
    assert figure_variants.select_variant(tmp_path, "fig_q1_result", 1)["ok"] is False

    # 4. Empty variant_targets with figure_variants > 1
    _write_spec(tmp_path, figure_variants_n=2, variant_targets=[], confirmed=True)
    res_empty = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert res_empty["ok"] is False
    assert gates._check_figure_variants(tmp_path)["status"] == "fail"

    # 5. Confirmed for different figure only
    _write_spec(tmp_path, figure_variants_n=2, variant_targets=["fig_q2_other"], confirmed=True)
    res_unauth = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert res_unauth["ok"] is False
    assert "not an authorized variant target" in res_unauth["error"].lower()


def test_rejects_malformed_files_inside_group(tmp_path: Path) -> None:
    _write_spec(tmp_path, figure_variants_n=2, variant_targets=["fig_q1_result"])
    gdir = _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {1: ("折线图", {".png": b"P1"}), 2: ("热力图", {".png": b"P2"})},
    )

    # Unexpected non-numeric filename (e.g., A.png)
    (gdir / "A.png").write_bytes(b"LEGACY")
    assert figure_variants.select_variant(tmp_path, "fig_q1_result", 1)["ok"] is False
    (gdir / "A.png").unlink()

    # Zero-byte file
    (gdir / "2.png").write_bytes(b"")
    r_zero = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r_zero["ok"] is False and "0 bytes" in r_zero["error"].lower()
    (gdir / "2.png").write_bytes(b"P2")

    # HTML-only variant without rendered image/vector
    (gdir / "2.png").unlink()
    (gdir / "2.html").write_text("<div>unrendered</div>", encoding="utf-8")
    r_html = figure_variants.select_variant(tmp_path, "fig_q1_result", 1)
    assert r_html["ok"] is False and "no rendered" in r_html["error"].lower()


# ---------------------------------------------------------------------------
# 5. No server / no popup / no legacy A/B or optional references
# ---------------------------------------------------------------------------


def test_no_server_probe_url_or_legacy_references_in_owned_modules() -> None:
    owned_active = [
        _SRC_DIR / "mathagent_kit" / "figure_variants.py",
        _SRC_DIR / "mathagent_kit" / "gates.py",
        _SRC_DIR / "mathagent_kit" / "progress.py",
        paths.VENDOR_SCRIPTS_DIR / "change_impact_audit.py",
    ]
    retired = [
        _SRC_DIR / "mathagent_kit" / "dashboard.py",
        _SRC_DIR / "mathagent_kit" / "optional_figures.py",
        paths.VENDOR_SCRIPTS_DIR / "figure_optional_pool_check.py",
    ]
    forbidden_tokens = (
        "ThreadingHTTPServer",
        "BaseHTTPRequestHandler",
        "webbrowser",
        "127.0.0.1",
        "preview_server",
        "preview_url",
        "start_live_preview",
        "maybe_auto_open_preview",
        "_preview_port_alive",
        "Live Web Preview",
        "实时可视化预览台",
        "optional_figures",
        "figure_optional_pool",
        "manage_optional_figures",
        "list-optional",
        "adopt-optional",
        "list_ab_candidates",
        "select_ab_candidate",
        "select_ab_figure",
        "pick-ab",
        "figures/_optional",
        "figures/_ab",
    )

    for fp in owned_active:
        src = fp.read_text(encoding="utf-8")
        for tok in forbidden_tokens:
            assert tok not in src, f"Forbidden legacy/server token {tok!r} found in {fp.name}"

    for fp in retired:
        if not fp.exists():
            continue
        src = fp.read_text(encoding="utf-8")
        for tok in forbidden_tokens:
            assert tok not in src, f"Forbidden legacy/server token {tok!r} found in {fp.name}"
        lines = [ln for ln in src.splitlines() if ln.strip()]
        assert len(lines) == 1 and "Retired" in lines[0], f"{fp.name} should be removed or a one-line retirement docstring"


def test_progress_and_gates_never_create_preview_server_or_emit_urls(tmp_path: Path) -> None:
    (tmp_path / "PROBLEM_ANALYSIS.md").write_text("# Problem Analysis\n", encoding="utf-8")
    snap = progress.update_progress(tmp_path, "analysis", "passed", note="done")
    assert "preview_server" not in snap
    assert not (tmp_path / ".mh" / "preview_server.json").exists()

    md_text = (tmp_path / "PROGRESS.md").read_text(encoding="utf-8")
    term_text = progress.render_terminal_status(tmp_path)
    assert "127.0.0.1" not in md_text
    assert "http://" not in md_text
    assert "127.0.0.1" not in term_text
    assert "Live Web Preview" not in term_text

    res = gates.run_gate("analysis", tmp_path)
    assert res["passed"] is True
    assert not any(a.get("mcp_tool") == "start_live_preview" for a in res["next_actions"])


# ---------------------------------------------------------------------------
# 6. Six-stage quality gates (analysis, manifest, variants, pending before writing)
# ---------------------------------------------------------------------------


def test_analysis_stage_gate_standard_and_stats_and_all_stages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_external_gate_scripts(monkeypatch)

    # Standard workspace missing PROBLEM_ANALYSIS.md -> FAIL
    ws_std = tmp_path / "std"
    ws_std.mkdir()
    _write_spec(ws_std, preset="cumcm")
    res_fail = gates.run_gate("analysis", ws_std)
    assert res_fail["passed"] is False
    assert any(c["name"] == "problem_analysis_doc" and c["status"] == "fail" for c in res_fail["checks"])

    # Standard workspace with PROBLEM_ANALYSIS.md -> PASS and advances progress
    (ws_std / "PROBLEM_ANALYSIS.md").write_text("# 赛题分析\n", encoding="utf-8")
    res_pass = gates.run_gate("analysis", ws_std)
    assert res_pass["passed"] is True
    assert any(c["name"] == "problem_analysis_doc" and c["status"] == "pass" for c in res_pass["checks"])
    snap = progress.scan_workspace_snapshot(ws_std)
    st_analysis = next(s for s in snap["stages"] if s["id"] == "analysis")
    assert st_analysis["status"] == "passed"

    # Stats workspace requires TOPIC_PLAN.md (even if PROBLEM_ANALYSIS.md exists)
    ws_stats = tmp_path / "stats"
    ws_stats.mkdir()
    _write_spec(ws_stats, preset="stats")
    (ws_stats / "PROBLEM_ANALYSIS.md").write_text("# Wrong doc for stats\n", encoding="utf-8")
    res_stats_fail = gates.run_gate("analysis", ws_stats)
    assert res_stats_fail["passed"] is False
    assert any(c["name"] == "topic_plan_doc" and c["status"] == "fail" for c in res_stats_fail["checks"])

    (ws_stats / "TOPIC_PLAN.md").write_text("# 选题与数据规划\n", encoding="utf-8")
    res_stats_pass = gates.run_gate("analysis", ws_stats)
    assert res_stats_pass["passed"] is True
    assert any(c["name"] == "topic_plan_doc" and c["status"] == "pass" for c in res_stats_pass["checks"])

    # `all` runs all 6 stages including analysis
    ws_all = tmp_path / "all_check"
    ws_all.mkdir()
    _write_spec(ws_all, preset="cumcm")
    res_all = gates.run_gate("all", ws_all)
    check_names = [c["name"] for c in res_all["checks"]]
    assert "problem_analysis_doc" in check_names
    assert "modeling_report_doc" in check_names
    assert "code_dir" in check_names
    assert "figures_dir" in check_names
    assert "paper_main_md" in check_names
    assert "paper_main_docx" in check_names

    # Unknown stage error lists all 6 stages including analysis (no stale message)
    with pytest.raises(ValueError) as exc_info:
        gates.run_gate("bogus_stage", ws_std)
    msg = str(exc_info.value)
    for st in ("analysis", "modeling", "code", "figures", "writing", "compile", "all"):
        assert st in msg


def test_figures_gate_fails_on_missing_planned_core_renders_and_passes_when_rendered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_external_gate_scripts(monkeypatch)
    _write_spec(tmp_path, figure_variants_n=1, variant_targets=[])
    (tmp_path / "PROBLEM_ANALYSIS.md").write_text(
        "# Analysis\n"
        "<!-- BEGIN FIGURE_MANIFEST -->\n"
        "**数据图（Matplotlib）**\n"
        "- fig_q1_result [RESULT]\n"
        "- fig_q2_compare [COMPARE]\n"
        "**流程/架构图（HTML）**\n"
        "- fig_roadmap\n"
        "<!-- END FIGURE_MANIFEST -->\n",
        encoding="utf-8",
    )
    fig_dir = tmp_path / "figures"
    fig_dir.mkdir()
    (fig_dir / "fig_q1_result.png").write_bytes(b"PNG1")
    # Putting missing figure inside historical _optional/ must NOT satisfy core manifest
    opt_dir = fig_dir / "_optional"
    opt_dir.mkdir()
    (opt_dir / "fig_q2_compare.png").write_bytes(b"OPT")

    res_fail = gates.run_gate("figures", tmp_path)
    assert res_fail["passed"] is False
    planned_chk = next(c for c in res_fail["checks"] if c["name"] == "planned_core_figures")
    assert planned_chk["status"] == "fail"
    assert planned_chk["missing_core"] == ["fig_q2_compare", "fig_roadmap"]

    # Render missing core figures directly under figures/
    (fig_dir / "fig_q2_compare.pdf").write_bytes(b"%PDF2")
    (fig_dir / "fig_roadmap.png").write_bytes(b"PNG3")

    res_pass = gates.run_gate("figures", tmp_path)
    assert res_pass["passed"] is True
    planned_ok = next(c for c in res_pass["checks"] if c["name"] == "planned_core_figures")
    assert planned_ok["status"] == "pass"
    assert planned_ok["rendered_count"] == 3


def test_gates_fail_on_pending_choice_before_final_writing_and_pass_after_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_external_gate_scripts(monkeypatch)
    _write_spec(
        tmp_path,
        preset="cumcm-docx",
        output_mode="docx",
        figure_variants_n=3,
        variant_targets=["fig_q1_result"],
        figure_types=["折线图", "热力图", "箱线图"],
    )
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {
            1: ("折线图", {".png": b"P1"}),
            2: ("热力图", {".png": b"P2"}),
            3: ("箱线图", {".png": b"P3"}),
        },
    )
    (tmp_path / "figures" / "fig_q2_core.png").write_bytes(b"CORE")
    (tmp_path / "paper").mkdir(parents=True, exist_ok=True)
    (tmp_path / "paper" / "main.md").write_text("# Title\n\n## 摘要\n\n正文内容。\n", encoding="utf-8")

    # Pending choice MUST fail figures, writing, and compile gates with CLI & MCP hints
    for stage_name in ("figures", "writing", "compile"):
        res = gates.run_gate(stage_name, tmp_path)
        assert res["passed"] is False, f"Stage {stage_name} should fail on pending variant choice"
        fv = next(c for c in res["checks"] if c["name"] == "figure_variants")
        assert fv["status"] == "fail"
        assert fv["pending_figures"] == ["fig_q1_result"]
        sel_actions = [a for a in res["next_actions"] if a["id"] == "select_figure_variant"]
        assert sel_actions, f"Missing actionable hint for stage {stage_name}"
        assert "mma figure pick-variant fig_q1_result" in sel_actions[0]["cli"]
        assert sel_actions[0]["mcp_tool"] == "select_figure_variant"

    # Also test unauthorized extra variant group hint
    _create_variant_group(
        tmp_path,
        "fig_unauth_extra",
        {1: ("A类", {".png": b"X1"}), 2: ("B类", {".png": b"X2"})},
    )
    res_unauth = gates.run_gate("writing", tmp_path)
    assert res_unauth["passed"] is False
    fix_actions = [a for a in res_unauth["next_actions"] if a["id"] == "fix_figure_variants"]
    assert fix_actions
    assert "mma figure list-variants" in fix_actions[0]["cli"]
    assert fix_actions[0]["mcp_tool"] == "select_figure_variant"

    # Remove unauthorized extra group and pick variant 2
    for fp in (tmp_path / "figures" / "_variants" / "fig_unauth_extra").iterdir():
        fp.unlink()
    (tmp_path / "figures" / "_variants" / "fig_unauth_extra").rmdir()

    sel = figure_variants.select_variant(tmp_path, "fig_q1_result", 2)
    assert sel["ok"] is True

    # Now figures and writing gates pass cleanly
    assert gates.run_gate("figures", tmp_path)["passed"] is True
    assert gates.run_gate("writing", tmp_path)["passed"] is True


# ---------------------------------------------------------------------------
# 7. Formal progress & impact/orphan counts (stem dedup + candidate exclusion)
# ---------------------------------------------------------------------------


def test_progress_counts_pdf_png_once_and_excludes_candidates_rejected_historical_optional(
    tmp_path: Path,
) -> None:
    fig_dir = tmp_path / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    # Candidate, rejected, historical optional, historical A/B, and helper grid files ONLY
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {1: ("折线图", {".png": b"V1", ".pdf": b"%V1"}), 2: ("热力图", {".png": b"V2"})},
    )
    (fig_dir / "_optional").mkdir()
    (fig_dir / "_optional" / "fig_old_bonus.png").write_bytes(b"OPT")
    (fig_dir / "_ab" / "fig_arch").mkdir(parents=True)
    (fig_dir / "_ab" / "fig_arch" / "A.png").write_bytes(b"ABA")
    (fig_dir / "_rejected").mkdir()
    (fig_dir / "_rejected" / "fig_rej1.png").write_bytes(b"REJ1")
    (fig_dir / "rejected").mkdir()
    (fig_dir / "rejected" / "fig_rej2.png").write_bytes(b"REJ2")
    (fig_dir / "candidates").mkdir()
    (fig_dir / "candidates" / "fig_cand.png").write_bytes(b"CAND")
    (fig_dir / "fig_base_grid.png").write_bytes(b"GRID")

    snap_empty = progress.scan_workspace_snapshot(tmp_path)
    assert snap_empty["metrics"]["figure_count"] == 0
    assert snap_empty["figures"] == []
    st_fig_empty = next(s for s in snap_empty["stages"] if s["id"] == "figures")
    assert st_fig_empty["inferred_present"] is False
    assert gates._list_formal_rendered_stems(fig_dir) == []

    # Add 2 formal logical figures: fig_q1_result (.pdf + .png) and fig_q2_compare (.png)
    (fig_dir / "fig_q1_result.pdf").write_bytes(b"%PDF-Q1")
    (fig_dir / "fig_q1_result.png").write_bytes(b"PNG-Q1")
    (fig_dir / "fig_q2_compare.png").write_bytes(b"PNG-Q2")

    snap = progress.scan_workspace_snapshot(tmp_path)
    assert snap["metrics"]["figure_count"] == 2  # PDF+PNG of fig_q1_result counted ONCE!
    assert snap["metrics"]["figure_file_count"] == 3
    rel_paths = [f["rel_path"] for f in snap["figures"]]
    assert sorted(rel_paths) == [
        "figures/fig_q1_result.pdf",
        "figures/fig_q1_result.png",
        "figures/fig_q2_compare.png",
    ]
    assert gates._list_formal_rendered_stems(fig_dir) == ["fig_q1_result", "fig_q2_compare"]

    md_path = progress.write_progress_markdown(tmp_path, snap)
    md_text = md_path.read_text(encoding="utf-8")
    assert "图表 `2` 张" in md_text
    assert "_variants" not in md_text
    assert "_optional" not in md_text
    assert "_ab" not in md_text
    assert "rejected" not in md_text


def test_change_impact_audit_excludes_candidates_rejected_historical_optional_and_counts_stem_once(
    tmp_path: Path,
) -> None:
    cia = _load_change_impact_module()
    fig_dir = tmp_path / "figures"
    paper_dir = tmp_path / "paper"
    fig_dir.mkdir(parents=True)
    paper_dir.mkdir(parents=True)

    # Formal figure with BOTH PDF + PNG
    (fig_dir / "fig_q1_result.pdf").write_bytes(b"%PDF-Q1")
    (fig_dir / "fig_q1_result.png").write_bytes(b"PNG-Q1")

    # Non-formal candidate, rejected, and historical files
    _create_variant_group(
        tmp_path,
        "fig_q1_result",
        {1: ("折线图", {".png": b"V1", ".pdf": b"%V1"}), 2: ("热力图", {".png": b"V2"})},
    )
    (fig_dir / "_optional").mkdir()
    (fig_dir / "_optional" / "fig_hist_opt.png").write_bytes(b"HIST")
    (fig_dir / "_ab" / "fig_arch").mkdir(parents=True)
    (fig_dir / "_ab" / "fig_arch" / "A.pdf").write_bytes(b"%ABA")
    (fig_dir / "rejected").mkdir()
    (fig_dir / "rejected" / "fig_discarded.png").write_bytes(b"REJ")
    (fig_dir / "candidates").mkdir()
    (fig_dir / "candidates" / "fig_cand.png").write_bytes(b"CAND")

    # Paper references fig_q1_result.png
    (paper_dir / "main.md").write_text(
        "# Paper\n\n## 摘要\n\n模型准确率为 95.25%。\n\n## 一、结果\n\n"
        "准确率为 95.25%，见图：\n\n![结果](../figures/fig_q1_result.png)\n",
        encoding="utf-8",
    )

    # Snapshot must track only formal artifacts, never _variants/_optional/_ab/rejected/candidates
    snap = cia.take_snapshot(tmp_path)
    assert snap["ok"] is True
    fp_data = json.loads((tmp_path / ".mh" / "artifact_fingerprints.json").read_text(encoding="utf-8"))
    tracked_keys = set(fp_data["files"].keys())
    assert "figures/fig_q1_result.png" in tracked_keys
    assert "figures/fig_q1_result.pdf" in tracked_keys
    for bad_prefix in ("figures/_variants/", "figures/_optional/", "figures/_ab/", "figures/rejected/", "figures/candidates/"):
        assert not any(k.startswith(bad_prefix) for k in tracked_keys), f"Unexpected tracked path under {bad_prefix}"

    # Modifying a candidate variant must NOT appear as a formal impact change
    (fig_dir / "_variants" / "fig_q1_result" / "2.png").write_bytes(b"V2-MODIFIED")
    impact = cia.analyze_impact(tmp_path)
    assert impact["changed_files"] == []
    assert impact["changed_layers"] == []

    # Consistency check: PDF+PNG of fig_q1_result counted ONCE, zero false orphans
    cons = cia.check_consistency(tmp_path)
    assert cons["status"] == "pass"
    assert cons["core_figures"] == ["fig_q1_result"]
    assert cons["core_figure_count"] == 1
    assert cons["orphan_figures"] == []

    # Unreferenced formal figure IS still caught as an orphan (and message has no legacy _optional hint)
    (fig_dir / "fig_q2_orphan.png").write_bytes(b"ORPHAN-PNG")
    (fig_dir / "fig_q2_orphan.pdf").write_bytes(b"%ORPHAN-PDF")
    cons2 = cia.check_consistency(tmp_path)
    assert cons2["status"] == "fail"
    assert cons2["core_figure_count"] == 2
    assert cons2["orphan_figures"] == ["fig_q2_orphan"]
    assert all("_optional" not in iss for iss in cons2["issues"])
