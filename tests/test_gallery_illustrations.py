"""Exercise the local style writer and stop all generation at the transport boundary."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import gallery, runtime


SCRIPT = KIT_ROOT / "vendor/tools/gpt_image.py"


def _project(root, **answers):
    path = root / ".mh/writing_spec.json"
    path.parent.mkdir(exist_ok=True)
    choices = dict(confirmed=True, figure_reference="none", illustration_style="technical",
                   diagram_style="indigo", ai_diagram_opt_in="external_if_configured")
    choices.update(answers)
    path.write_text(json.dumps({"intake": choices}), encoding="utf-8-sig")
    return path


@pytest.fixture
def image(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = importlib.util.spec_from_file_location("image_cli", SCRIPT)
    cli = importlib.util.module_from_spec(module)
    module.loader.exec_module(cli)
    monkeypatch.setenv("GPT_IMAGE_API_KEY", "offline-test")
    monkeypatch.setenv("GPT_IMAGE_BASE_URL", "https://example.invalid")
    monkeypatch.setattr(cli.socket, "create_connection", lambda *a, **kw: pytest.fail("unexpected network"))
    monkeypatch.setattr(cli, "runtime_reference", lambda *a, **kw: pytest.fail("references disabled"))
    return cli


def _run(image, *args):
    old = sys.argv
    try:
        sys.argv = [str(SCRIPT), *args]
        with pytest.raises(SystemExit) as e:
            image.main()
        return e.value.code
    finally:
        sys.argv = old


def _capture(image, *args, expected=0):
    prompts = []

    def stop(base, key, prompt, **kwargs):
        prompts.append(prompt)
        raise SystemExit(0)

    image._call_gemini_image_api = stop
    assert _run(image, "--output", "figure.png", "--protocol", "gemini", *args) == expected
    assert len(prompts) == int(expected == 0)
    return prompts[0] if prompts else None


@pytest.mark.parametrize("look", ["auto", *gallery.LOOKS])
def test_confirmed_look_reaches_house_and_prompts(tmp_path, image, look):
    assert tuple(gallery.LOOKS) == image.HOUSE_LOOKS
    assert set(image._LOOK_DIRECTIONS) == set(gallery.LOOKS)
    _project(tmp_path, illustration_style=look)
    assert _run(image, "--house-style-init", "style.json") == 0
    house = json.loads(Path("style.json").read_text(encoding="utf-8"))
    assert house["look"] == (image.auto_look(house["seed"]) if look == "auto" else look)
    assert house["colour_plan"]["lock"] == "B"
    direction = image._LOOK_DIRECTIONS[house["look"]]
    for style in ("legacy", "paper-architecture", "paper-schematic"):
        text = _capture(image, "--prompt", "Draw the water cycle", "--style", style)
        assert direction in text and "#435CA3" in text
    spec = {"kind": "schematic", "description": "Water cycle", "strings": ["Flow"]}
    Path("spec.json").write_text(json.dumps(spec), encoding="utf-8")
    assert direction in _capture(image, "--spec", "spec.json")
    assert direction in _capture(image, "--spec", "spec.json", "--house-style", "style.json")
    spec["kind"] = "architecture"
    Path("spec.json").write_text(json.dumps(spec), encoding="utf-8")
    assert _capture(image, "--spec", "spec.json") == _capture(
        image, "--spec", "spec.json", "--house-style", "style.json"
    )


def test_reference_selections_reach_illustrations_without_substitution(tmp_path, image, monkeypatch):
    from PIL import Image
    from mathagent_kit import assets

    assert all(image._LAYOUT_REF_ID.fullmatch(key) for section in ("ai", "cns") for key in gallery.by_id(section))
    for key in ("../other", "unsafe..path", "x/../../foo", "abc" * 30, "name:alt"):
        assert not image._LAYOUT_REF_ID.fullmatch(key)
    key = next(k for k, row in gallery.by_id("cns").items() if len(k) > 48 and row.get("cc_by"))
    _project(tmp_path, figure_reference="offline_gallery", reference_domain="cns", reference_ids=[key])
    spec = {"kind": "architecture", "description": "Water cycle", "strings": ["Flow"]}
    Path("spec.json").write_text(json.dumps(spec), encoding="utf-8")
    # A caption alone must not trigger the automatic attachment of a different example.
    _capture(image, "--spec", "spec.json")
    cache = tmp_path / "_mcm_ai/cns_cache"
    cache.mkdir(parents=True)
    Image.new("RGB", (512, 256), "white").save(cache / (key + ".png"))
    assert assets.use_reference_figure(tmp_path, "fig_one", key)["ok"]
    spec["layout_ref"] = {"id": key, "borrow": "Use the layout for grouped stages."}
    Path("spec.json").write_text(json.dumps(spec), encoding="utf-8")
    ref = image.layout_reference(spec)
    assert ref["domain"] == "cns" and ref["id"] == key

    def inspect(request, *args, **kwargs):
        assert request["layout_ref"]["id"] == key
        return ref, None, "disabled"

    monkeypatch.setattr(image, "runtime_reference", inspect)
    _capture(image, "--spec", "spec.json")
    for settings in ({"figure_reference": "none"},
                     {"figure_reference": "offline_gallery", "reference_domain": "ai"},
                     {"figure_reference": "offline_gallery", "reference_ids": ["neurips2024-2534"]}):
        _project(tmp_path, **settings)
        _capture(image, "--spec", "spec.json", expected=4)


def test_local_writer_is_the_only_image_gate_exception(tmp_path, image, monkeypatch):
    _project(tmp_path, ai_diagram_opt_in="none", diagram_style="warm_brown")
    folder = tmp_path / "figures"
    folder.mkdir()
    args = ["--house-style-init=style.json", "--seed", "23", "--family", "0"]
    result = runtime.run_python_script(SCRIPT, args, cwd=folder, capture=True, timeout=30)
    assert result.returncode == 0, (result.stdout, result.stderr)
    house = json.loads((folder / "style.json").read_text(encoding="utf-8"))
    assert house["look"] == "technical"
    assert house["colour_plan"]["lock"] == "A"
    monkeypatch.setattr(runtime.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected process"))
    for extra in (["--prompt", "x"], ["--spec=a.json"], ["--output", "x"], ["--check"],
                  ["--house-style-init", "duplicate"], ["--seed", "4"], ["--unknown"]):
        blocked = runtime.run_python_script(SCRIPT, args + extra, cwd=folder, capture=True)
        assert blocked.returncode == 1 and "外部生图" in blocked.stderr
    _capture(image, "--prompt", "Water cycle", expected=1)


def test_unconfirmed_and_corrupt_projects_cannot_generate(tmp_path, image):
    path = _project(tmp_path, confirmed=False)
    _capture(image, "--prompt", "Flow", expected=1)
    path.write_text("{", encoding="utf-8")
    _capture(image, "--prompt", "Flow", expected=1)


def test_stale_project_styles_are_rejected(tmp_path, image):
    _project(tmp_path)
    for look, family in (("clean", "B"), ("technical", "A"), ("technical", "C")):
        house = image.house_style(12, look=look, family=family)
        Path("old.json").write_text(json.dumps(house), encoding="utf-8")
        _capture(image, "--prompt", "Flow", "--house-style", "old.json", expected=1)
    assert _run(image, "--house-style-init", "style.json", "--look", "clean") != 0
    assert _run(image, "--house-style-init", "style.json", "--family", "A") != 0
    assert not Path("style.json").exists()
    old = image.house_style(12, palette=["#435CA3"], look="technical")
    Path("style.json").write_text(json.dumps(old), encoding="utf-8")
    record = {"ok": True, "style": "paper-architecture", "house_style": old["id"]}
    Path("AI_IMAGE_LEDGER.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    assert _run(image, "--house-style-init", "style.json", "--seed", "12") == 0
    assert json.loads(Path("style.json").read_text(encoding="utf-8"))["colour_plan"]["lock"] == "B"


def test_local_init_discards_credentials_even_when_enabled(tmp_path, monkeypatch):
    _project(tmp_path)
    credentials = dict.fromkeys(["GPT_IMAGE_API_KEY", "EDITOR_AI_API_KEY", "OPENAI_API_KEY", "AMINER_API_KEY"],
                                "offline-test")
    monkeypatch.setattr(runtime.subprocess, "run", lambda *args, **kw: kw["env"])
    env = runtime.run_python_script(SCRIPT, ["--house-style-init", "style.json"], cwd=tmp_path,
                                    extra_env=credentials, capture=True)
    assert credentials.keys().isdisjoint(env)


def test_mono_3d_and_legacy(tmp_path, image):
    path = _project(tmp_path, diagram_style="mono")
    assert "Black and white only" in _capture(image, "--prompt", "Flow")
    style = "paper-3d-clean-base"
    assert _capture(image, "--prompt", "Flow", "--style", style) == image.build_paper_prompt("Flow", style)
    path.write_text("{}", encoding="utf-8")
    assert _capture(image, "--prompt", "Flow") == image.build_prompt("Flow", "zh")
    assert _run(image, "--house-style-init", "style.json", "--seed", "23") == 0
    assert json.loads(Path("style.json").read_text(encoding="utf-8"))["look"] == "rich"
