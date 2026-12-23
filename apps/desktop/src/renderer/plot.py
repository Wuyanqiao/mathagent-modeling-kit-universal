"""Standalone figure studio. Run in the workspace with render or export INDEX FORMAT."""
import csv
import json
import shutil
import sys
from pathlib import Path

folder = Path(__file__).resolve().parent
root = Path.cwd().resolve()
options = json.loads((folder / "plot.json").read_text(encoding="utf-8"))


def table():
    import pandas as pd
    import numpy as np

    path = (root / options["source"]).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("Source outside the workspace")
    if path.suffix.lower() in (".xls", ".xlsx", ".xlsm"):
        frame = pd.read_excel(path, header=None, keep_default_na=False)
    else:
        with path.open("rb") as raw:
            utf16 = raw.read(2) in (b"\xff\xfe", b"\xfe\xff")
        for encoding in (["utf-16"] if utf16 else ["utf-8-sig", "gb18030"]):
            try:
                with path.open(encoding=encoding, newline="") as stream:
                    sep = csv.Sniffer().sniff(stream.readline(), delimiters=",;\t").delimiter
                    stream.seek(0)
                    frame = pd.read_csv(stream, sep=sep, header=None, dtype=str, keep_default_na=False)
                break
            except UnicodeDecodeError:
                if encoding != "utf-8-sig":
                    raise
    if len(frame) < 2:
        raise ValueError("Provide a table with headers and at least one observation")
    frame.columns = [str(v).strip() for v in frame.iloc[0]]
    frame = frame.iloc[1:].reset_index(drop=True).infer_objects()
    if not all(frame.columns) or not frame.columns.is_unique:
        raise ValueError("Provide a table with unique headers and at least one observation")
    x = options["x"] or frame.columns[0]
    for col in frame.select_dtypes(include=["object", "string"]):
        # Do not collapse codes like 0012 to an integer or treat NA as a null label.
        if frame[col].astype(str).str.match(r"^0\d+").any():
            continue
        converted = pd.to_numeric(frame[col], errors="coerce")
        if converted.notna().all():
            frame[col] = converted
    y = options["y"] or [c for c in frame.columns if c != x and pd.api.types.is_numeric_dtype(frame[c])]
    if x not in frame or not y or x in y or not set(y) <= set(frame.columns):
        raise ValueError("Check the X and numeric Y headers. Columns: " + ", ".join(frame.columns)[:400])
    if frame[x].isna().any() or (frame[x] == "").any() or not np.isfinite(frame[y].to_numpy(dtype=float)).all():
        raise ValueError("Resolve missing or non-finite values in the selected columns first")
    return frame[x], frame[y].astype(float)


def render():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    import numpy as np

    x, series = table()
    colors = options["colors"]
    style = options["layout"]
    framed = style in ("framed_journal", "crisp_dark")
    weight = 2.9 if style == "bold_edge" else 1.4 if style == "nature" else 1.9
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "DejaVu Sans"],
        "axes.unicode_minus": False, "axes.spines.top": framed, "axes.spines.right": framed,
        "axes.edgecolor": "#172636" if framed else "#CED5DF" if style == "minimal_bare" else "#718197",
        "axes.linewidth": weight / 2.2, "font.size": 10, "legend.frameon": False,
        "text.parse_math": False, "svg.fonttype": "path", "pdf.fonttype": 42,
    })
    n = len(x)
    positions = np.arange(n)
    ticks = np.linspace(0, n-1, min(9, n), dtype=int)
    labels = x.astype(str).to_numpy()
    numeric = x.dtype.kind in "iuf"
    for idx, chart in enumerate(options["charts"], 1):
        fig, ax = plt.subplots(figsize=(7.2, 4.45), layout="constrained")
        ax.set_axisbelow(True)
        if style in ("framed_journal", "soft_grid"):
            ax.grid(axis="both" if framed else "y", linestyle="--", alpha=.3)
        if framed:
            ax.tick_params(direction="in")
        if chart == "heatmap":
            im = ax.imshow(series.T, cmap=LinearSegmentedColormap.from_list("series", colors),
                           aspect="auto", interpolation="nearest")
            ax.set_yticks(range(len(series.columns)), series.columns)
            fig.colorbar(im, ax=ax, shrink=.8)
        elif chart in ("box", "violin"):
            if chart == "box":
                patches = ax.boxplot(series.to_numpy(), patch_artist=True, medianprops={"color": "#172636"})["boxes"]
            else:
                patches = ax.violinplot(series.to_numpy(), showmedians=True)["bodies"]
            for i, patch in enumerate(patches):
                patch.set_facecolor(colors[i % len(colors)])
            ax.set_xticks(np.arange(1, len(series.columns)+1), series.columns, rotation=18)
        else:
            for i, (key, values) in enumerate(series.items()):
                color = colors[i % len(colors)]
                points = x if numeric else positions
                if chart == "bar":
                    width = .8 / len(series.columns)
                    ax.bar(positions + width * (i-(len(series.columns)-1)/2), values, width, label=key, color=color)
                elif chart in ("scatter", "lollipop"):
                    if chart == "lollipop":
                        ax.vlines(points, 0, values, color=color, linewidth=weight)
                    ax.scatter(points, values, label=key, color=color, s=weight*15, alpha=.88)
                elif chart in ("area", "line"):
                    if chart == "area":
                        ax.fill_between(points, 0, values, color=color, alpha=.18)
                    ax.plot(points, values, label=key, color=color, linewidth=weight, marker="o" if n < 36 else None)
                else:
                    raise ValueError("Unsupported chart")
            ax.legend(loc="best", ncol=min(3, len(series.columns)))
        if chart not in ("box", "violin"):
            ax.set_xlabel(x.name)
            if not numeric or chart in ("bar", "heatmap"):
                ax.set_xticks(ticks, labels[ticks], rotation=20, ha="right")
        if options["title"]:
            ax.set_title(options["title"], pad=14)
        for ext in ("png", "pdf", "svg"):
            with (folder / f"{idx}.{ext}").open("xb") as out:
                fig.savefig(out, format=ext, dpi=220)
        plt.close(fig)
    print(json.dumps({"x": x.name, "y": list(series), "rows": n}, ensure_ascii=False))


def export(idx, ext):
    if not 1 <= idx <= len(options["charts"]) or ext not in ("png", "pdf", "svg", "pptx"):
        raise ValueError("Invalid candidate or format")
    source = folder / f"{idx}.png"
    if ext == "pptx":
        from pptx import Presentation
        from pptx.util import Inches
        deck = Presentation()
        deck.slide_width, deck.slide_height = Inches(10), Inches(6.18)
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_picture(str(source), 0, 0, width=deck.slide_width)
    destination = root / "figures" / f"fig_{folder.name}_{idx}.{ext}"
    if not destination.resolve().is_relative_to(root):
        raise ValueError("Destination outside workspace")
    destination.parent.mkdir(exist_ok=True)
    with destination.open("xb") as target:
        if ext == "pptx":
            deck.save(target)
        else:
            with source.with_suffix("." + ext).open("rb") as data:
                shutil.copyfileobj(data, target)
    print(destination.relative_to(root).as_posix())


if __name__ == "__main__":
    if sys.argv[1] == "render":
        render()
    elif sys.argv[1] == "export":
        export(int(sys.argv[2]), sys.argv[3])
