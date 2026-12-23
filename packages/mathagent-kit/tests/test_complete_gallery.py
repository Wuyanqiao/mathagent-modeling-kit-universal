"""End-to-end inventory checks for the visual menus presented to users."""
import json
from pathlib import Path

import pytest
from PIL import Image

from kit_test_support import make_confirmed_intake
from mathagent_kit import assets, cli, gallery, intake, mcp_server, workspace


def plan(**selection):
    return make_confirmed_intake(data_source="none", extra=selection)


def check(**selection):
    doc = intake.describe_intake(plan(**selection))
    assert doc["ready"], doc["errors"]
    return doc["answers"]


def test_every_menu_and_id_can_be_selected():
    counts = {row["id"]: row["total"] for row in gallery.browse()["items"]}
    assert counts == dict(designs=9, styles=7, custom=6, palettes=54, publishers=23, purposes=10,
                          groups=102, recipes=274, templates=188, diagram_palettes=4,
                          illustrations=6, ai=2535, cns=13048)
    questions = {q["key"]: q for q in intake.describe_intake()["questions"]}
    available = set()
    for q in questions.values():
        menu = q.get("gallery")
        if menu:
            available.update(menu if isinstance(menu, list) else [menu])
    assert set(counts) == available
    for category in ("palettes", "styles", "publishers", "diagram_palettes", "illustrations"):
        response = gallery.browse(category, limit=100)
        field = response["field"]
        for entry in response["items"]:
            key = entry["id"]
            assert key in questions[field]["choices"]
            answer = check(**{field: key})
            if category == "styles":
                assert answer[field] == entry[field] and answer["figure_style_family"] == entry["figure_style_family"]
            else:
                assert answer[field] == key
    for section in ("groups", "recipes", "templates", "ai", "cns"):
        field = gallery.SECTIONS[section][0]
        ids = list(gallery.by_id(section))
        assert check(**{field: ids})[field] == ids
    assert len(check(figure_purposes=gallery.index("recipes")["fits"])["figure_purposes"]) == 10


@pytest.mark.parametrize("section", ["styles", "palettes"])
def test_static_sheet_order_and_live_mcp_images(section):
    result = gallery.browse(section, limit=100)
    with Image.open(result["guide_path"]) as sheet:
        assert json.loads(sheet.info["MathAgentCatalogue"]) == [[it["number"], it["id"]] for it in result["items"]]
    content, error = mcp_server._call_tool("browse_figure_gallery", {"section": section, "include_images": True})
    assert not error and content[1]["type"] == "image"
    assert json.loads(content[0]["text"])["items"] == result["items"]


def test_browsing_and_selection_are_read_only(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["figure", "catalog", "groups", "--query", "line", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows["total"] == 1 and rows["items"][0]["id"] == "line"
    assert cli.main(["figure", "catalog", "recipes", "--limit", "0", "--json"]) == 1
    assert not json.loads(capsys.readouterr().out)["ok"]
    first = gallery.browse("recipes", limit=2)
    second = gallery.browse("recipes", limit=2, offset=first["next_offset"])
    assert [x["number"] for x in first["items"] + second["items"]] == [1, 2, 3, 4]
    assert gallery.browse("recipes", query="journal #1")["total"] == 1
    assert gallery.browse("ai", offset=2534)["items"][0]["number"] == 2535
    assert gallery.browse("cns", offset=13047)["items"][0]["number"] == 13048
    assert all(Path(x["thumb_path"]).is_file() for x in gallery.browse("diagram_palettes")["items"])
    blocks, error = mcp_server._call_tool("browse_figure_gallery",
                                          {"section": "recipes", "limit": 20, "include_images": True})
    assert not error and len(blocks) == 5 and json.loads(blocks[0]["text"])["next_offset"] == 4
    # Number 6 is the third swatch in the second row, even if a filtered page is open.
    assert check(figure_palette="第二排第三套")["figure_palette"] == gallery.browse("palettes")["items"][5]["id"]
    assert check(figure_palette="第 2 排第 3 套")["figure_palette"] == check(figure_palette="P06")["figure_palette"]
    assert check(figure_style="S01")["figure_style_family"] == "clean_open"
    assert check(figure_style="第 2 排第 1 款")["figure_style_family"] == "framed_journal"
    assert check(figure_style="柔和网格风")["figure_style_family"] == "soft_grid"
    assert check(figure_palette="第 16 号")["figure_palette"] == "ocean"
    assert check(figure_palette="Teal Orange")["figure_palette"] == "teal_orange"
    assert not list(tmp_path.iterdir())


def test_discover_categories_and_show_only_the_requested_template_sources(capsys):
    result = gallery.browse("recipes")
    assert len(result["categories"]) == 6
    assert sum(it["total"] for it in result["categories"]) == 274
    assert cli.main(["figure", "catalog", "templates", "--engine", "drawio", "--json"]) == 0
    templates = json.loads(capsys.readouterr().out)
    assert templates["total"] == 169
    assert len(templates["categories"]) == 9
    assert all("drawio" in it["engines"] for it in templates["items"])
    assert not gallery.browse("recipes", engine="drawio")["ok"]
    assert gallery.browse("templates", engine="html")["total"] == 188
    images = gallery.browse("templates", engine="image")
    assert images["total"] == 14
    assert sum(len(it["illustration_examples"]) for it in images["items"]) == 18
    for it in images["items"]:
        assert it["thumb_path"] != it["diagram_thumb_path"]
        assert it["thumb_path"] == it["illustration_examples"][0]["thumb_path"]
    blocks, err = mcp_server._call_tool("browse_figure_gallery",
                                       {"section": "templates", "engine": "image", "include_images": True})
    assert not err and len(blocks) == 5 and blocks[1]["mimeType"] == "image/jpeg"
    styles = gallery.browse("illustrations")["items"]
    assert all(it["note"] and bool(it["example_count"]) == ("thumb_path" in it) for it in styles)


@pytest.mark.parametrize("selection", [
    {"figure_style": "第四排第二款"},
    {"figure_style": "第一排第三款"},
    {"figure_style": "nature", "figure_style_custom": {"frame": "journal"}},
    {"figure_style": "nature", "figure_style_family": "soft_grid"},
    {"figure_style_custom": {"font": "huge"}},
    {"figure_palette": "custom"},
    {"figure_palette": "custom", "figure_colors": ["#001122", "#001122"]},
    {"figure_palette": "ocean", "figure_colors": ["#161616", "#009900"]},
    {"journal_profile": "nature_not_found"},
    {"figure_groups": ["invalid"]},
    {"figure_recipes": ["journal #15"], "figure_types": ["箱线图"]},
    {"figure_recipes": ["journal #15"], "figure_groups": ["violin", "raincloud"]},
    {"figure_groups": ["violin"], "figure_purposes": ["看分布", "看趋势"]},
    {"figure_recipes": ["basic #1"], "figure_purposes": ["比大小", "看分布"]},
    {"figure_recipes": ["journal #1"], "figure_purposes": ["看地理"]},
    {"figure_recipes": ["journal #98"], "figure_layout": "single_panel_only"},
    {"figure_groups": ["multi_panel"], "figure_layout": "single_panel_only"},
    {"diagram_templates": ["graphical-abstract"], "diagram_engine": "drawio"},
    {"reference_domain": "cns", "reference_ids": ["neurips2024-2534"]},
    {"reference_ids": ["fake-00000"]},
    {"reference_ids": ["neurips2024-2534"], "figure_reference": "none"},
])
def test_incompatible_selections_rejected_before_writes(tmp_path, selection):
    ws = tmp_path / "blocked"
    result = workspace.init_workspace(ws, intake=plan(**selection))
    assert not result["ok"] and not ws.exists()


def test_confirmed_catalogue_is_same_in_guide_recommendation_and_cli(tmp_path, capsys):
    ws = tmp_path / "图库"
    settings = dict(figure_style="soft_grid", figure_style_custom={"lw": "thin", "font": "large"},
                    figure_palette="custom", figure_colors=["#5522AA", "#0B7859"],
                    journal_profile="ieee_single", figure_purposes=["看分布"],
                    figure_groups=["小提琴图"], figure_recipes=["journal #15"],
                    diagram_templates=["overview-competition"], diagram_palette="mist",
                    illustration_style="technical", reference_ids=["neurips2024-2534"])
    assert workspace.init_workspace(ws, intake=plan(**settings), copy_utils=False)["ok"]
    for guide in ("CLAUDE.md", "AGENTS.md"):
        text = (ws / guide).read_text(encoding="utf8")
        for fragment in ("MH_DATA_FIG_STYLE=soft_grid", "MH_DATA_FIG_COLORS=#5522AA,#0B7859",
                         "journal #15", "ieee_single", "mist", "technical", "neurips2024-2534"):
            assert fragment in text
    result = assets.plan_figure_pack("model", workspace=ws)
    assert result["ok"] and result["rendering_plan"]["journal_width_in"] == pytest.approx(3.5)
    assert [i["recipe"] for i in result["recipes"]] == ["journal #15"]
    assert not (ws / "figures/_variants").exists()
    assert cli.main(["figure", "get", "overview-competition", "--no-source", "--workspace", str(ws)]) == 0
    assert json.loads(capsys.readouterr().out)["palette"] == "mist"
    assert cli.main(["recipe", "search", "--group", "violin", "--workspace", str(ws), "--json"]) == 0
    assert [i["recipe"] for i in json.loads(capsys.readouterr().out)["items"]] == ["journal #15"]
    blocks, error = mcp_server._call_tool("get_figure_template", {"template_id": "overview-competition",
                                         "workspace": str(ws), "include_source": False})
    assert not error and json.loads(blocks[0]["text"])["palette"] == "mist"
