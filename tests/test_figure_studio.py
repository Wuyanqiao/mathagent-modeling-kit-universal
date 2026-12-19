"""No GUI, arbitrary scripts or external services in the figure workflow."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import numpy as np
import pandas as pd
from PIL import Image

from kit_test_support import init_confirmed_workspace
from mathagent_kit import (
    studio,
    figure_variants,
    figure_research,
    gallery,
    mcp_server,
    visual,
    plates,
    cli,
)


def sample(tmp_path, count=1, **opts):
    ws = tmp_path / "sample"
    names = ["joint", "distribution"][:count]
    rule = dict(
        purpose="Do high readings coincide?",
        variants=count,
        types=names,
        data_source="data/rows.csv",
        brief=dict(
            x="run",
            y="gain",
            width_mm=142,
            labels={"gain": "Gain", "run": "Dose"},
            units={"run": "mg", "gain": "dB"},
        ),
    )
    init_confirmed_workspace(
        ws,
        copy_utils=False,
        figure_style="soft_grid",
        extra_intake=dict(
            figures={"fig_gain": rule},
            figure_language="en",
            figure_palette="ocean",
            figure_format="pdf_and_png",
            **opts,
        ),
    )
    t = np.arange(1.0, 61.0)
    pd.DataFrame(dict(run=t, gain=t**0.5 + np.sin(t), other=t**2)).to_csv(
        ws / "data/rows.csv", index=False
    )
    p = dict(figure="fig_gain", data="data/rows.csv")
    return ws, p, names


def proposals(ws, p, choices):
    info = studio.run("consult", ws, p)
    assert info["ok"] and not info["questions"], info
    return {
        **p,
        "choices": choices,
        "confirmed": True,
        "plan_id": info["plan_id"],
        "rationale": "Inspect stratification and extremes without imposing linearity.",
    }


def comments(r):
    return dict(
        figure="fig_gain",
        receipt=r["receipt"],
        proof_id=r["proof_id"],
        observations=[
            dict(
                readout=(
                    "Increasing levels by observed quintile" if i == 0 else "Empirical spread in response"
                ),
                grayscale="The centre mark contrasts with the interquartile rule.",
                value="Retains observations across the entire exposure range.",
                limits="No causal or independent validation claim.",
            )
            for i in range(len(r["reviews"]))
        ],
    )


def record(ws, **kwargs):
    params = dict(
        data="data/rows.csv",
        code="code/plot_fig_gain.py",
        chart="joint",
        profile={"kind": "association"},
        purpose="Do high readings coincide?",
        columns=["run", "gain"],
        units="Dose in mg and gain in dB",
        insight="The centre of gain increases with exposure",
        alternative="A single coefficient obscures the spread across doses",
        readability="Group support appears beside each conditional interval",
    )
    return figure_research.record_review(ws, "fig_gain", **{**params, **kwargs})


def test_proof_before_delivery_and_input_binding(tmp_path):
    ws, p, names = sample(tmp_path)
    request = proposals(ws, p, names)
    assert not studio.run("render", ws, {**request, "choices": ["joint", "distribution"]})["ok"]
    assert not studio.run("render", ws, {**request, "confirmed": False})["ok"]
    assert not studio.run("render", ws, {**request, "choices": ["distribution"]})["ok"]
    assert not studio.run("consult", ws, {**p, "brief": {"x": "other"}})["ok"]
    (ws / "data/diff.csv").write_bytes((ws / p["data"]).read_bytes())
    assert not studio.run("consult", ws, {**p, "data": "data/diff.csv"})["ok"]
    r = studio.run("render", ws, request)
    assert r["ok"], r
    assert not (ws / "figures/fig_gain.pdf").exists()
    assert not studio.run("accept", ws, {**comments(r), "observations": []})["ok"]
    assert not studio.run("accept", ws, {**comments(r), "proof_id": "old"})["ok"]
    assert studio.run("accept", ws, comments(r))["ok"]
    with pytest.raises(ValueError):
        record(ws, purpose="Conclusion changed after seeing the data")
    with pytest.raises(ValueError):
        record(ws, columns=["other"])
    record(ws)
    assert figure_research.check_workspace(ws)["status"] in ("pass", "warn")
    source = ws / p["data"]
    source.write_bytes(source.read_bytes() + b"61,8.8,3721\n")
    assert not studio.run("render", ws, request)["ok"]
    assert figure_research.check_workspace(ws)["status"] == "fail"


def test_multiversion_does_not_select_for_user(tmp_path):
    ws, p, names = sample(tmp_path, 2)
    r = studio.run("render", ws, proposals(ws, p, names))
    assert r["ok"], r
    saved = studio.run("accept", ws, comments(r))
    assert saved["ok"], saved
    final = ws / "figures/fig_gain.pdf"
    assert not final.exists() and figure_variants.list_variants(ws)["ok"]
    assert figure_variants.select_variant(ws, "fig_gain", 2)["ok"]
    record(ws, chart="distribution")
    assert figure_research.check_workspace(ws)["status"] != "fail"
    assert figure_variants.select_variant(ws, "fig_gain", 1)["ok"]
    assert figure_research.check_workspace(ws)["status"] == "fail"
    record(ws)
    root = ws / "figures/_variants/fig_gain"
    (root / "2.png").write_bytes((root / "1.png").read_bytes())
    approved = final.read_bytes()
    assert not figure_variants.select_variant(ws, "fig_gain", 2)["ok"]
    assert final.read_bytes() == approved


def test_custom_detects_unrelated_formats(tmp_path):
    ws, p, names = sample(tmp_path)
    r = studio.run("render", ws, proposals(ws, p, names))
    pdf = Path(r["reviews"][0]["files"]["pdf"])
    (ws / "figures/fig_gain.pdf").write_bytes(pdf.read_bytes())
    Image.new("RGB", (2400, 1600), "white").save(ws / "figures/fig_gain.png")
    fail = studio.run("proof", ws, dict(figure="fig_gain"))
    assert not fail["ok"]
    assert not studio.run("accept", ws, comments(fail))["ok"]


def test_mcp_static_guides_and_local_cli(tmp_path, capsys):
    blocks, err = mcp_server._call_tool("figure_studio", {"action": "menu"})
    assert not err and len(blocks) == 3
    menu = json.loads(blocks[0]["text"])
    assert len(menu["designs"]) == 9
    for item in menu["designs"]:
        with Image.open(item["thumb_path"]) as image:
            assert image.width >= 750
    ws, p, names = sample(tmp_path)
    blocks, err = mcp_server._call_tool(
        "figure_studio", {"action": "consult", "workspace": str(ws), "payload": p}
    )
    assert not err and blocks[1]["type"] == "image"
    assert json.loads(blocks[0]["text"])["theme"]["palette"] == "ocean"
    request = tmp_path / "ask.json"
    request.write_text(json.dumps(p), encoding="utf8")
    args = cli.build_parser().parse_args(
        ["figure", "studio", "consult", "--workspace", str(ws), "--payload", str(request)]
    )
    assert args.func(args) == 0
    assert "data_sha256" in capsys.readouterr().out
    assert not (ws / ".mh/studio").exists()


def test_reference_is_local_and_advisory(tmp_path):
    path = gallery.SHEETS / "designs/joint.png"
    report = visual.inspect_visual(reference_image=str(path))
    assert report["ok"] and len(report["reference"]["nearest_palettes"]) == 3
    assert "ink_margins_ltrb" in report["reference"] and len(report["reference"]["confirm"]) == 3
    assert not list(tmp_path.iterdir())


def test_group_colors_log_and_full_menu():
    for family in (*gallery.renderer().STYLE_FAMILIES, "nature"):
        for pid in gallery.renderer().PALETTES:
            theme = plates.theme_for(dict(figure_style=family, figure_palette=pid), 160)
            assert theme["colors"] == gallery.renderer().PALETTES[pid]
            assert theme["background"].startswith("#")
    data = pd.DataFrame(
        {"x": np.arange(1.0, 21.0), "y": np.arange(1.0, 21.0) ** 0.5, "g": ["A", "B"] * 10}
    )
    b = dict(x="x", y="y", group="g", x_scale="log", color_order={"A": 1})
    fig, info = plates.draw(data, "joint", b, theme)
    assert fig.axes[0].get_xscale() == "log" and info["facts"]["color_order"] == {"A": 1, "B": 0}
    data.loc[0, "x"] = 0
    with pytest.raises(ValueError):
        plates.draw(data, "joint", b, theme)
    with pytest.raises(ValueError):
        visual.normalize_brief({"order": ["x", "x"]})


def test_missing_december_cannot_link_positive_runs():
    from mathagent_kit import lens

    df = pd.DataFrame([{"m": m, "c": c, "val": int(c > 1)} for c in [1, 2, 3] for m in range(1, 12)])
    b = dict(x="m", time="c", y="val", monthly=True, goal="Seasonal anomaly")
    info = lens.propose(df, b)
    theme = plates.theme_for({}, 156)
    _, obs = plates.draw(df, "seasonality", info["resolved"], theme)
    assert obs["facts"]["longest"] == 11 and obs["facts"]["missing"] == 3
    df.loc[0, "m"] = 13
    assert "seasonality" in lens.propose(df, b)["excluded"]
    with pytest.raises(ValueError):
        plates.draw(df, "seasonality", b, theme)


@pytest.mark.parametrize("codec", ["utf-16", "gb18030", "utf-8-sig"])
def test_same_encoding_for_intake_and_review(tmp_path, codec):
    from mathagent_kit import lens

    f = tmp_path / "samples.csv"
    f.write_text("时刻,载荷\n1,2\n2,3\n", encoding=codec)
    assert figure_research._table(f, ["时刻", "载荷"])["rows"] == len(lens.read_frame(f)) == 2


def test_host_cannot_change_print_after_measurement(tmp_path, monkeypatch):
    import matplotlib as mpl
    import fitz
    from matplotlib.figure import Figure

    def host(*args, **kwargs):
        raise AssertionError("host tries to reposition labels on save")

    monkeypatch.setattr(Figure, "savefig", host)
    with mpl.rc_context({"axes.formatter.use_mathtext": True, "axes.grid": True, "xtick.major.pad": 20}):
        ws, p, names = sample(tmp_path)
        out = studio.run("render", ws, proposals(ws, p, names))
        assert out["ok"], out
        with fitz.open(ws / Path(out["receipt"]).parent / "1.pdf") as d:
            assert "mathdefault" not in d[0].get_text()
        assert mpl.rcParams["xtick.major.pad"] == 20


def test_consult_rejects_unchecked_pooling_and_infeasible_optimum(tmp_path):
    for name in ("calibration", "frontier"):
        ws = tmp_path / name
        is_tradeoff = name == "frontier"
        rule = dict(
            variants=1,
            types=[name],
            purpose="Compare response across sites",
            data_source="data/s.csv",
            brief=(
                dict(x="cost", y="y", directions=["min", "max"])
                if is_tradeoff
                else dict(actual="y", predicted="cost", group="site")
            ),
        )
        if is_tradeoff:
            rule["data_profile"] = dict(kind="optimization", objectives=2, includes_infeasible=True)
        init_confirmed_workspace(ws, copy_utils=False, extra_intake=dict(figures={"fig_x": rule}))
        x = np.arange(40)
        df = pd.DataFrame(dict(cost=x, y=x + np.where(x % 2, 3, -3), site=np.where(x % 2, "N", "S")))
        df.to_csv(ws / "data/s.csv", index=False)
        p = dict(figure="fig_x", data="data/s.csv")
        r = studio.run("consult", ws, p)
        assert r["ok"] and r["questions"], r
        if is_tradeoff:
            assert "不可行" in r["excluded"][name]
            assert all(row["id"] != "nondominated" for row in r["findings"])
        else:
            assert "pooled/site" in r["cautions"]
            ack = studio.run("consult", ws, dict(p, brief=dict(acknowledge_risks=["pooled/site"])))
            assert ack["ok"] and not ack["questions"], ack
        blocked = studio.run(
            "render",
            ws,
            dict(p, plan_id=r["plan_id"], choices=[name], confirmed=True, rationale="Read observed data"),
        )
        assert not blocked["ok"]
    from mathagent_kit import lens

    df["feasible"] = x > 0
    assert "frontier" in lens.propose(df, rule["brief"])["excluded"]


@pytest.mark.parametrize("fmt,missing", [("pdf_and_png", "png"), ("svg_and_pdf", "svg")])
def test_custom_requires_explicit_formats(tmp_path, fmt, missing):
    ws = tmp_path / "w"
    init_confirmed_workspace(ws, copy_utils=False, extra_intake=dict(figure_format=fmt))
    (ws / "figures/fig_x.pdf").write_bytes(b"incomplete")
    out = studio.run("proof", ws, dict(figure="fig_x"))
    assert not out["ok"] and missing in out["error"]


def test_trial_style_no_project_data(tmp_path, monkeypatch):
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    opts = dict(
        figure_palette="custom",
        figure_colors=["#226688", "#C85A36", "#115945"],
        figure_style="framed_journal",
        figure_layout="single_panel_only",
        figure_language="en",
    )
    payload = dict(design="trajectory", preferences=opts)
    blocks, err = mcp_server._call_tool("figure_studio", dict(action="sample", payload=payload))
    assert not err and blocks[1]["type"] == "image"
    r = json.loads(blocks[0]["text"])
    assert r["synthetic"] and "receipt" not in r
    assert r["theme"]["colors"] == opts["figure_colors"]
    assert r["theme"]["single"] and r["theme"]["frame"]
    assert not studio.run("sample", tmp_path, dict(payload, data="x.csv"))["ok"]
    assert not (tmp_path / ".mh").exists()


def test_bin_stability_reveals_artifact():
    from mathagent_kit import lens

    x = np.arange(1.0, 121.0)
    f = pd.DataFrame(dict(x=x, y=x * 0.7 + 15 * np.sin(x * 0.09)))
    out = lens.propose(f, dict(goal="Compare trend", x="x", y="y"))
    met = next(r["metrics"] for r in out["findings"] if r["id"] == "association")
    assert [t["groups"] for t in met["bin_sensitivity"]] == [3, 4, 5, 6, 7]
    assert {r["reversal"] for r in met["bin_sensitivity"]} == {True, False}
    assert any("分箱数" in t for t in out["risks"])


@pytest.mark.parametrize("width", [89, 155, 170])
def test_observed_ranges_use_uniform_unambiguous_labels(width):
    x = np.r_[np.linspace(55, 106.6, 20), np.linspace(107.2, 139.2, 20), np.linspace(139.5, 260, 60)]
    df = pd.DataFrame(dict(pred=x, obs=x + np.sin(x)))
    theme = plates.theme_for(dict(figure_palette="ocean"), width)
    with plates.drawing(theme):
        fig, info = plates.draw(df, "calibration", dict(predicted="pred", actual="obs"), theme)
    labels = info["facts"]["x_rank_labels"]
    assert len(labels) == 5
    assert all(lbl.startswith("Q") for lbl in labels) or all("–" in lbl for lbl in labels)
    if width >= 155:
        ranges = [list(map(float, v.split("–"))) for v in labels]
        assert all(a[1] < b[0] for a, b in zip(ranges, ranges[1:]))
