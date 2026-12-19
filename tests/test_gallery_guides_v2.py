from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_rebuilt_gallery_guides_replace_legacy_cards():
    guide = ROOT / "assets" / "gallery_guides"
    assert (guide / "styles_v2.png").is_file()
    assert (guide / "palettes_v2.png").is_file()
    assert len(list((guide / "style_cards_v2").glob("*.png"))) == 7
    assert not (guide / "styles.png").exists()
    assert not (guide / "palettes.png").exists()
