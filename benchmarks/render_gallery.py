"""Offline smoke test for bundled recipes only, with no contest inputs or exports.

Run in a fresh Python process. The normal setup_style and drawing code run as-is.
Use a small Agg render by default. --publication uses the real exporter in a temporary workspace.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import traceback
import warnings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from mathagent_kit import assets, gallery, workspace


def render_all(tmp, names, thumbnails=None, publication=False, archive=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    workspace._populate_utils(tmp)
    (tmp / "CLAUDE.md").write_text("MH_FIGURE_SEED_NAME=recipe_gallery\nMH_DATA_FIG_PALETTE=tableau", encoding="utf8")
    (tmp / "figures").mkdir()
    sys.path.insert(0, str(tmp))
    from _utils import plot_utils

    images = []
    failures = {}

    real_export = plot_utils.save_fig

    def render(fig, path, *args, **kwargs):
        if publication:
            import pymupdf
            from PIL import Image
            real_export(fig, path, *args, **kwargs)
            target = Path(path)
            if not target.suffix:
                target = Path(str(path) + ".pdf")
            if target.suffix.lower() == ".pdf":
                with pymupdf.open(target) as doc:
                    page = doc[0].get_pixmap(matrix=pymupdf.Matrix(0.5, 0.5))
                    if np.ptp(np.frombuffer(page.samples, dtype="uint8")) < 10:
                        raise AssertionError("blank PDF")
            elif target.suffix.lower() in (".png", ".jpg", ".jpeg"):
                with Image.open(target) as picture:
                    picture.verify()
            elif not target.stat().st_size:
                raise AssertionError("empty export")
            if archive is not None:
                destination = archive / target.name
                if destination.exists():
                    raise AssertionError(f"publication file would be overwritten: {target.name}")
                shutil.copyfile(target, destination)
            images.append(str(target))
            return
        plot_utils._prepare_math_labels(fig)
        fig.set_dpi(110 if thumbnails else 48)
        canvas = FigureCanvasAgg(fig)
        canvas.draw()
        rgb = np.asarray(canvas.buffer_rgba())[:, :, :3]
        if np.ptp(rgb) < 10 or min(rgb.shape[:2]) < 32:
            raise AssertionError("empty or undersized canvas")
        if thumbnails is not None:
            from PIL import Image
            # Render a fresh demonstration from the recipe, with margins around external labels.
            stream = io.BytesIO()
            canvas.print_figure(stream, format="png", dpi=110, bbox_inches="tight", pad_inches=0.16)
            stream.seek(0)
            with Image.open(stream) as im:
                size = (480, max(1, round(480 * im.height / im.width)))
                tile = im.convert("RGB").resize(size, Image.Resampling.LANCZOS)
                tile.save(thumbnails / (name.replace(" #", "-") + ".webp"), quality=92)
        images.append(str(path))

    plot_utils.save_fig = render
    import logging
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    for i, name in enumerate(names, 1):
        if i == 1 or not i % 25:
            print(f"[{i}/{len(names)}] {name}", file=sys.stderr, flush=True)
        row = assets.get_recipe_code(*name.split(" #"))
        code = re.search(r"\x60{3}python\n([\s\S]+?)\x60{3}", row.get("markdown", ""))
        before = len(images)
        try:
            if not row.get("thumb_path") or not code:
                raise ValueError("missing code or thumbnail")
            with plt.rc_context(), warnings.catch_warnings(), contextlib.redirect_stdout(io.StringIO()):
                warnings.simplefilter("ignore")
                env = {"__file__": str(tmp/"recipe.py"), "__name__": "__main__"}
                exec(compile(code[1], name, "exec"), env)
            if len(images) <= before:
                raise AssertionError("no output")
        except (Exception, SystemExit):
            failures[name] = traceback.format_exc(limit=4)
            print(f"{name}: {failures[name].splitlines()[-1]}", file=sys.stderr, flush=True)
        finally:
            plt.close("all")
    return {"ok": not failures, "total": len(names), "passed": len(names)-len(failures),
            "canvases": len(images), "failures": failures}


def main():
    catalog = gallery.by_id("recipes")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publication", action="store_true", help="Run real exports, reopen and check files")
    parser.add_argument("--archive", type=Path, help="Keep all publication outputs in a new proof directory")
    mode.add_argument("--thumbnails", type=Path, help="Write new WebP cards into a new output folder")
    parser.add_argument("names", nargs="*")
    args = parser.parse_args()
    names = args.names or list(catalog)
    if not names or any(k not in catalog for k in names):
        raise SystemExit("Use bundled identifiers such as 'academic #8'.")
    thumbnails = args.thumbnails.resolve() if args.thumbnails else None
    archive = args.archive.resolve() if args.archive else None
    if archive:
        if not args.publication:
            parser.error("--archive requires --publication")
        archive.mkdir(parents=True, exist_ok=False)
    if thumbnails:
        thumbnails.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="mma-render-") as workspace_dir:
        tmp = Path(workspace_dir).resolve()
        os.environ["MPLCONFIGDIR"] = str(tmp / "mpl")
        with contextlib.chdir(tmp):
            result = render_all(tmp, names, thumbnails, args.publication, archive)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
