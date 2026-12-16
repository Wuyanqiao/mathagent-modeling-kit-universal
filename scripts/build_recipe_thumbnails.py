"""Regenerate the three restored WebP thumbnails from the kit's local Python examples.

Run from the kit root with runtime/python/python.exe scripts/build_recipe_thumbnails.py.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import fitz
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "assets/recipe_gallery"
SOURCES = ROOT / "vendor/shared-scripts"
EXAMPLES = {
    "academic #8": "fig_loss_landscape",
    "journal #15": "fig_journal_15",
    "journal #98": "fig_journal_98",
}


def render(recipe: str, stem: str, work: Path) -> Image.Image:
    category, number = recipe.split(" #")
    path = SOURCES / f"figure_recipes_{category}.md"
    text = path.read_text(encoding="utf-8")
    section = re.search(rf"^## {number}\. .*?(?=^## \d+\. |\Z)", text, re.M | re.S)
    match = section and re.search(r"```python\n(.+?)```", section.group(), re.S)
    if not match:
        raise ValueError(f"Missing example for {recipe}")
    script = work / "render.py"
    script.write_text(
        "import sys, os\nsys.path.insert(0, os.getcwd())\n"
        "import matplotlib as mpl\nmpl.use('Agg')\n" + match[1], encoding="utf-8",
    )
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(script)], cwd=work, check=True, timeout=120)
    with fitz.open(work / "figures" / f"{stem}.pdf") as pdf:
        page = pdf[0]
        scale = 960 / page.rect.width
        raster = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
        image = Image.frombytes("RGB", (raster.width, raster.height), raster.samples)
        return image.resize((480, round(480 * page.rect.height / page.rect.width)), Image.Resampling.LANCZOS)


def main() -> None:
    with TemporaryDirectory(prefix="mathagent-recipes-") as folder:
        work = Path(folder)
        (work / "_utils").mkdir()
        shutil.copyfile(SOURCES / "plot_utils.py", work / "_utils/plot_utils.py")
        (work / "CLAUDE.md").write_text(
            "<!-- MH_FIGURE_SEED_NAME=mathagent-gallery -->\n"
            "<!-- MH_DATA_FIG_STYLE=clean_open -->\n"
            "<!-- MH_DATA_FIG_PALETTE=okabe_ito -->\n",
            encoding="utf-8",
        )
        for recipe, stem in EXAMPLES.items():
            image = render(recipe, stem, work)
            image.save(work / (recipe.replace(" #", "-") + ".webp"), quality=92, method=6)
        for path in work.glob("*.webp"):
            shutil.copyfile(path, GALLERY / "thumb" / path.name)
    refresh_index()


def refresh_index() -> None:
    """Refresh the gallery after changing a subset of rendered cards."""
    index = GALLERY / "index.json"
    data = json.loads(index.read_text(encoding="utf-8"))
    # Some historical thumbnails were replaced at a different aspect ratio.
    # Store their actual sizes so clients can reserve the correct space.
    for item in data["items"]:
        slug = item["recipe"].replace(" #", "-")
        with Image.open(GALLERY / "thumb" / f"{slug}.webp") as thumb:
            item.update(thumb=True, w=thumb.width, h=thumb.height)
    packed = json.dumps(data["items"], ensure_ascii=False, separators=(",", ":"))
    data["version"] = hashlib.sha256(packed.encode("utf-8")).hexdigest()[:16]
    index.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
