"""The complete recipe list must be browsable offline, including its visual examples."""

import json
import re

from PIL import Image

from kit_test_support import KIT_ROOT
from mathagent_kit import assets


def test_each_recipe_has_a_decodable_thumbnail_with_matching_dimensions():
    gallery = KIT_ROOT / "assets" / "recipe_gallery"
    index = json.loads((gallery / "index.json").read_text(encoding="utf-8"))
    assert index["count"] == len(index["items"]) == 274
    expected = set()
    for item in index["items"]:
        path = gallery / "thumb" / (item["recipe"].replace(" #", "-") + ".webp")
        expected.add(path)
        assert item["thumb"] is True, item["recipe"]
        with Image.open(path) as image:
            assert image.format == "WEBP"
            image.load()
            assert (item["w"], item["h"]) == image.size, path.name
    assert len(expected) == len(index["items"])
    assert expected == set((gallery / "thumb").glob("*.webp"))


def test_restored_recipes_resolve_to_their_own_gallery_examples():
    for category, num in (("academic", 8), ("journal", 15), ("journal", 98)):
        item = assets.get_recipe_code(category, num)
        assert item["ok"] and item["thumb_path"].endswith(f"{category}-{num}.webp")
        example = re.search(r"```python\n(.+?)```", item["markdown"], re.S)
        assert example, item["recipe"]
        compile(example[1], item["source_file"], "exec")
