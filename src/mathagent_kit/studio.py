"""Research figure workflow. Separate menu, observation, authorization and publication.

All paths used for writes are workspace-relative. Neither custom rendering code
nor content of the reference gallery is ever executed by the MCP server.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import threading

from . import gallery, visual, figure_variants
from .execution_checks import local
from . import figure_argument, visual_profile
from .figure_research import _read, _hash
from .startup import write_local

LOCK = threading.RLock()
ACTIONS = ("menu", "sample", "consult", "render", "proof", "accept", "page")
STYLE_FIELDS = (
    "figure_style",
    "figure_style_family",
    "figure_style_custom",
    "figure_palette",
    "figure_colors",
    "figure_layout",
    "figure_language",
    "figure_format",
    "journal_profile",
    "visual_profile",
    "figures",
    "figure_groups",
    "figure_purposes",
    "figure_recipes",
    "variant_targets",
    "figure_variants",
    "figure_types",
    "output_mode",
)
ASSESS = ("readout", "grayscale", "value", "limits")


def _digest(d):
    return hashlib.sha256(
        json.dumps(d, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def _file(ws, rel):
    return local(ws, rel, internal=True)


def _record(ws, name):
    return _read(_file(ws, ".mh/" + name + ".json"))


def _context(ws):
    spec = _record(ws, "writing_spec")
    answers = spec.get("intake", {})
    if answers.get("confirmed") is not True:
        raise ValueError("绘制前请完成开工确认。独立绘图可用 consult 和 Python 绘图接口。")
    confirmed = _record(ws, "confirmed_plan")
    for k, v in confirmed.get("answers", {}).items():
        if k in STYLE_FIELDS and answers.get(k) != v:
            raise ValueError(f"确认单和执行规格 {k} 不同，先核对。")
    cfg = figure_variants.load_variant_config(ws)
    if cfg["config_errors"]:
        raise ValueError(str(cfg["config_errors"]))
    return {**spec, **answers}, cfg


def _rule(cfg, name):
    if name in cfg["figures"]:
        return cfg["figures"][name]
    if name in cfg["variant_targets"]:
        return dict(variants=cfg["figure_variants"], types=cfg["figure_types"])
    return dict(variants=1, types=cfg["figure_types"] if cfg["figure_variants"] == 1 else ["auto"])


def _design_choices():
    return [
        {"id": k, "name": v, "thumb_path": str(gallery.SHEETS / "designs" / (k + ".png"))}
        for k, v in gallery.DESIGNS.items()
    ]


def _examples():
    return [
        dict(id=key, readout=note, thumb_path=str(gallery.SHEETS / "arguments" / (key + ".png")))
        for key, note in (
            ("boundary", "从边界取剖面，再看行动在哪一点改变。三处读数应一致。"),
            ("identity", "从原量推导方向相反的区域，再分层核对支持数。配对不独立。"),
        )
    ]


def menu():
    return dict(
        ok=True,
        samples="全部为离线合成示例。浏览设计不会生成题目结果图。",
        roles=figure_argument.ROLES, evidence=figure_argument.SCHEMA,
        styles=str(gallery.SHEETS / "styles_v2.png"),
        palettes=str(gallery.SHEETS / "palettes_v2.png"),
        original_examples=_examples(),
        designs=_design_choices(),
        sample_preferences={
            "figure_style": "soft_grid",
            "figure_palette": "custom",
            "figure_colors": ["#146783", "#D96033", "#23866D", "#7559A1"],
        },
        ask=[
            "图要帮助读者判断什么，哪些观测会改变判断？变量、单位、时间窗和比较条件是什么？",
            "看样图后选择总览、局部、诊断或定制表达，确认是否允许多面板和每张图的总版本数。",
            "看同数据版式与完整色卡，选择主色、强调色、语言、线框和纸面栏宽。参考图要沿用和避开什么？",
            "是否有必须同色的类别、黑白印刷、交付格式和论文位置要求？不确定的统计结构留到实测后决定。",
        ],
        next="只展示适用示例。按图填写 figures，核实真实数据后用 consult 比较增量和局限。",
    )


def _sample(p):
    """Try one visual choice on artificial measurements, before workspace creation."""
    from . import plates, samples, optics, intake

    if set(p) - {"design", "preferences", "width_mm"}:
        raise ValueError("样图仅接受 design、preferences 与 width_mm，不能带入任务数据。")
    design = p.get("design", "trajectory")
    opts = {
        "figure_style": "soft_grid",
        "figure_language": "zh",
        "figure_palette": "ocean",
        **p.get("preferences", {}),
    }
    if "figure_style_family" in opts and "figure_style" not in p.get("preferences", {}):
        opts["figure_style"] = "academic"
    if set(opts) - (set(STYLE_FIELDS[:7]) | {"visual_profile"}) or opts.get("figure_language") not in {"en", "zh"}:
        raise ValueError("请提供版式、色板、布局与明确的样图语言 zh 或 en。")
    if opts["figure_style"] not in {*gallery.STYLE_LABELS, "academic", "nature"}:
        raise ValueError("请先用 menu 核对版式。")
    pid, err = intake._normalize_palette(opts["figure_palette"])
    if err or pid == "random":
        raise ValueError(err or "样图请选择固定色板，随机色板需进入确认工作区后核对。")
    opts["figure_palette"] = pid
    if pid == "custom" and not opts.get("figure_colors"):
        raise ValueError("请给出自定义色值。")
    theme = plates.theme_for(opts, p.get("width_mm", 118 if design == "matrix" else 155))
    frame, brief = samples.display_sample(design, theme["lang"])
    audit = visual._palette_check(theme["colors"], theme["background"], None)
    # A labeled proof has no path to accept and no access to project results.
    with plates.drawing(theme):
        fig, info = plates.draw(frame, design, brief, theme)
        w, h = fig.get_size_inches()
        ratio = h / (h + 0.35)
        fig.set_size_inches(w, h + 0.35)
        for ax in fig.axes:
            x, y, dx, dy = ax.get_position().bounds
            ax.set_position((x, 1 - ratio + y * ratio, dx, dy * ratio))
        for t in fig.texts:
            x, y = t.get_position()
            t.set_position((x, 1 - ratio + y * ratio))
        fig.text(
            0.5,
            0.012,
            (
                "模拟数据  /  仅供选择版式"
                if theme["lang"] == "zh"
                else "Synthetic example  /  style selection only"
            ),
            ha="center",
            va="bottom",
            color=plates.MUTE,
            size=8,
        )
        report = optics.inspect_figure(fig, theme["width_mm"])
        with tempfile.NamedTemporaryFile(prefix="mathagent-style-", suffix=".png", delete=False) as out:
            fig.canvas.print_figure(
                out, format="png", dpi=166, metadata={"Description": "Synthetic example only"}
            )
    return dict(
        ok=report["ok"],
        issues=report["issues"],
        synthetic=True,
        design=design,
        thumb_path=out.name,
        theme=theme,
        palette_audit=audit,
        next="只确认视觉表达。色板和版式需写回问卷，样图不能作为任务证据。",
    )


def _width(ws, options, requested=None):
    r = gallery.renderer()
    profile = options.get("journal_profile")
    page = r._paper_text_area_in(ws)[0] * r._paper_column_scale(ws) * 25.4
    if options.get("output_mode") == "docx":
        page = min(page, r.PAGE_MAX_W_IN * 25.4)
    if profile and profile != "preset_auto":
        value = r.project_publisher_width_in(profile, ws)
        if not value:
            raise ValueError("期刊栏宽未知，请核对。")
        page = min(value * 25.4, page)
    page = min(page, visual_profile.from_spec(options)["column_mm"] or page)
    if requested is not None and float(requested) > page + 0.05:
        raise ValueError(f"超过实际版心或期刊栏宽 {page:.1f} mm，请缩窄并重排。")
    return round(float(requested or page), 2)


def _standalone(ws, name, spec, opts):
    """Explicitly scoped per figure. Never override even a partial competition plan."""
    from . import intake

    if any(_file(ws, f".mh/{k}.json").exists() for k in
           ("writing_spec", "confirmed_plan", "intake", "figure_plan", "execution_plan")):
        raise ValueError("已有项目规格，请按项目确认单制图，不可改用 standalone。")
    if not isinstance(spec, dict) or spec.keys() - {"variants", "types"}:
        raise ValueError("standalone 只接受 variants 与 types。")
    if not isinstance(opts, dict) or opts.keys() - set(STYLE_FIELDS[:10]):
        raise ValueError("独立绘图只接受版式、配色、语言、布局、格式和期刊参数。")
    rule = visual.normalize_figures({name: spec})[name]
    for key, allowed in (
        ("figure_style", {*gallery.STYLE_LABELS, "academic", "nature"}),
        ("figure_language", {"zh", "en"}),
        ("figure_layout", {"single_and_multipanel", "multipanel_first", "single_panel_only", "twocolumn_aware"}),
        ("figure_format", {"preset_auto", "pdf_and_png", "png_only", "svg_and_pdf"}),
    ):
        if key in opts and opts[key] not in allowed:
            raise ValueError(f"请核实 {key}。")
    pid, error = intake._normalize_palette(opts.get("figure_palette", "auto_cns"))
    if error or pid == "random" or (pid == "custom" and not opts.get("figure_colors")):
        raise ValueError(error or "独立制图请提供可复现的配色。")
    return rule


def _subset(frame, spec):
    """One explicit row population. Never infer filters from column names."""
    if not isinstance(spec, dict) or set(spec) not in ({"column","equals"},{"column","between"}):
        raise ValueError("scope 必须指定 column 和 equals 或闭区间 between。")
    col = spec["column"]
    if not isinstance(col,str) or col not in frame:
        raise ValueError("筛选字段无效。")
    if "between" in spec:
        import math
        from .lens import _numeric
        bounds = spec["between"]
        if (not _numeric(frame[col]) or not isinstance(bounds,list) or len(bounds)!=2
                or not all(type(v) in (int,float) and abs(v)<=2**53 and math.isfinite(v) for v in bounds)
                or bounds[0]>bounds[1]):
            raise ValueError("between 使用原始数值列和有序的两个有限端点。")
        mask = frame[col].between(*bounds)
    else:
        value = spec["equals"]
        if type(value) not in (int,float,str):
            raise ValueError("筛选字段或值无效。")
        mask = frame[col].eq(value)
    view = frame.loc[mask].reset_index(drop=True)
    view.attrs["source_positions"] = list(map(int, frame.loc[mask].index))
    if not len(view):
        raise ValueError("没有匹配该口径的行，请核对类型或名称。")
    return view


def _consult(ws, p, *, render=False):
    from . import lens, plates

    name = p.get("figure", "")
    opts = {}
    rule = {}
    if "standalone" in p:
        opts = p.get("preferences", {})
        rule = _standalone(ws, name, p["standalone"], opts)
    elif render or _file(ws, ".mh/writing_spec.json").is_file():
        opts, cfg = _context(ws)
        rule = _rule(cfg, name)
    else:
        opts = p.get("preferences", {})
    data = p.get("data")
    source = local(ws, data)
    if not source.is_file():
        raise ValueError("请提供工作区中的可读本地表。")
    b = {**rule.get("brief", {}), **p.get("brief", {})}
    b.setdefault("goal", rule.get("purpose", ""))
    for key, value in rule.get("brief", {}).items():
        if key == "evidence" and isinstance(b[key], dict):
            if any(k in b[key] and b[key][k] != v for k, v in value.items()):
                raise ValueError("不得更改已确认的证据条件。")
            b[key] = {**value, **b[key]}
            continue
        if b.get(key) != value:
            raise ValueError(f"不得替换已确认的角色、尺度或配色映射 {key}。")
    if rule.get("purpose") and b["goal"] != rule["purpose"]:
        raise ValueError("本次论证目标与逐图确认单不符。")
    visual.normalize_brief({k: v for k, v in b.items() if k != "goal"})
    if b.get("goal"):
        visual._text(b["goal"], "goal")
    declared = rule.get("data_source", "").partition("::")[0]
    different = (
        declared
        and Path(declared).suffix.lower() in (".csv", ".xlsx", ".tsv", ".npz", ".parquet", ".json")
        and source != local(ws, declared)
    )
    if different and not p.get("derivation"):
        raise ValueError("与确认来源不同，请提交 derivation 说明转换依据并重新确认。")
    width = (b["width_mm"] if "standalone" in p and b.get("width_mm") and not opts.get("journal_profile")
             else _width(ws, opts, b.get("width_mm")))
    theme = plates.theme_for(opts, width, workspace=ws)
    dependencies = p.get("dependencies", [])
    if not isinstance(dependencies, list):
        raise ValueError("dependencies 请列出复算使用的其他工作区文件。")
    inputs = {path: _hash(local(ws, path)) for path in dependencies}
    from . import observation_table
    upstream,origin=observation_table.attach(ws,source)
    for key,h in upstream.items():
        if key in inputs and inputs[key]!=h:
            raise ValueError("声明的依赖已过期。")
        inputs[key]=h
    source_hash = _hash(source)
    frame = lens.read_frame(source)
    scope = p.get("scope")
    before = len(frame)
    if scope is not None:
        frame = _subset(frame, scope)
    if source_hash != _hash(source):
        raise ValueError("读入期间数据已变化，请重新剖析。")
    proposal = lens.propose(
        frame, b, designs=rule.get("types", ()), data_profile=rule.get("data_profile")
    )
    proposal["population"] = dict(total=before, used=len(frame), excluded=before-len(frame), scope=scope)
    from .invention import discover, support
    from .exploration import diagnostic

    proposal["support_checks"] = support(frame, b, proposal)

    proposal["inventions"] = discover(frame, b, proposal)
    discovery = diagnostic(frame, b, proposal, proposal["inventions"])
    if discovery["status"] == "confirm_roles":
        proposal["questions"].append(
            "发现疑似区间行，请核实后补 x_end、y_end，或确认每行是普通观测并设 row_kind=observations，再 consult。"
        )
    if proposal["inventions"]:
        custom = next(item for item in proposal["candidates"] if item["id"] == "custom")
        custom["panels"] = [r["construction"] for r in proposal["inventions"]]
        custom["reason"] = "可在 author.draw 中自主创作。图型开放，先判断真实证据是否支持。"
        custom["evidence"] = [r["id"] for r in proposal["inventions"]]
    proposal["evidence"] = figure_argument.prepare(
        frame, b, proposal, source_hash, strict=opts.get("figure_roles") == "evidence_first" or "evidence" in b
    )
    if proposal["evidence"]["strict"] and proposal["evidence"]["missing"]:
        proposal["questions"].append("请补充证据要素 " + "、".join(proposal["evidence"]["missing"]))
    plan = dict(
        figure=name, evidence=proposal["evidence"],
        data=data,
        derivation=p.get("derivation", ""),
        data_sha256=source_hash,
        brief=proposal["resolved"],
        theme=theme,
        rule=rule,
        preferences={k: opts.get(k) for k in STYLE_FIELDS},
        candidates=proposal["candidates"],
        standalone="standalone" in p,
        inventions=proposal["inventions"],
        inputs=inputs, scope=scope,
    )
    if origin:
        plan["lineage"]=proposal["lineage"]=origin
    proposal["plan_id"] = _digest(plan)
    proposal["inputs"] = inputs
    proposal.update(ok=True, theme=theme, rule=rule, data_sha256=source_hash)
    for candidate in proposal["candidates"]:
        if candidate["eligible"]:
            candidate.update(thumb_path=str(gallery.SHEETS / "designs" / (candidate["id"] + ".png")))
    proposal["palette_audit"] = visual._palette_check(theme["colors"], theme["background"], None)
    if opts.get("figure_recipes") or opts.get("figure_groups") or opts.get("figure_purposes"):
        proposal["questions"].append(
            "有限定的配方、图型组或用途。请按限制使用原配方或定制绘制，并用 proof 校样。"
        )
    proposal["review_required"] = bool(proposal["questions"])
    proposal["next"] = (
        "先核实 evidence，建议不代表已测事实。读 support_checks 和 inventions，复算关键读数。若内置图遗漏能推翻判断的关系，用 author.draw 按机制创作。"
        "普通方案走 render。核对反例、图型和总数，再带回原始输入、plan_id、confirmed=true 和 rationale。"
    )
    if discovery["status"] != "measured":
        proposal["next"] = discovery["next"] + " " + proposal["next"]
    proposal = dict(discovery=discovery, inventions=proposal.pop("inventions"), **proposal)
    return proposal, frame, opts


def _folder(ws, name):
    parent = _file(ws, f".mh/studio/{name}")
    parent.mkdir(exist_ok=True, parents=True)
    return Path(tempfile.mkdtemp(prefix="pass-", dir=parent))


def _seal(ws, folder, record, reports):
    digest = _digest(record)
    write_local(folder / "receipt.json", record)
    return dict(
        ok=all(x.get("ok") for x in reports),
        receipt=(folder / "receipt.json").relative_to(ws).as_posix(),
        proof_id=digest,
        reviews=reports,
        required=list(ASSESS),
        next="逐张打开彩色与灰阶校样，从图中复述发现、灰印分辨方式、相对替代方案的增益与局限。失真则重绘。通过后才可 accept。",
    )


def _render(ws, p, name, *, artists=None, script=None):
    from . import plates, optics

    report, frame, opts = _consult(ws, p, render=True)
    if p.get("confirmed") is not True or not p.get("plan_id") or report["plan_id"] != p["plan_id"]:
        raise ValueError("缺少确认，或文件、要求、设计已变化，请重新 consult。")
    if report["discovery"]["status"] == "confirm_roles":
        raise ValueError("疑似区间行，先核实角色并重新 consult。")
    figure_argument.require(report["evidence"])
    authored = {}
    if artists is not None:
        if not report["resolved"].get("goal"):
            raise ValueError("原创图需要具体的研究问题 goal。")
        if any(not r["acknowledged"] for r in report["cautions"].values()):
            raise ValueError("仍需核对 " + str(report["questions"]))
        answers = p.get("resolutions", {})
        if not isinstance(answers, dict):
            raise ValueError("resolutions 使用问题原文到逐条核对结果的映射。")
        for q in report["questions"]:
            if "当前不能直接使用内置设计" not in q and len(visual._text(answers.get(q), q)) < 6:
                raise ValueError("请在 resolutions 中逐项说明适用条件。")
        authored = dict(script=script, script_sha256=_hash(local(ws, script)),
                        argument=p["argument"], resolutions=answers)
    elif report["review_required"]:
        raise ValueError("仍需核对 " + str(report["questions"]))
    if artists is None and Path(p["data"]).suffix.lower() not in (".csv", ".tsv"):
        raise ValueError("先导出可复核的 CSV/TSV 绘图表，并基于它重新 consult。")
    reason = visual._text(p.get("rationale"), "rationale")
    choices = p.get("choices")
    rule = report["rule"]
    eligible = set(artists) if artists else {r["id"] for r in report["candidates"] if r["eligible"]}
    if (
        not isinstance(choices, list)
        or len(choices) != rule["variants"]
        or len(set(choices)) != len(choices)
        or not set(choices) <= eligible
    ):
        raise ValueError(f"只可按已确认总数 {rule['variants']} 选择不同且适用的设计 {sorted(eligible)}。")
    if rule["types"] != ["auto"] and choices != rule["types"]:
        raise ValueError("指定图型必须按确认单原顺序执行。自由命名的定制图请改用 proof。")
    brief = report["resolved"]
    theme = report["theme"]
    if not artists and brief.get("x_scale") == "log" and set(choices) - {"joint", "calibration"}:
        raise ValueError("多个设计并不共用对数横轴，请核对。")
    if brief.get("chart") not in (None, "", "auto", *choices):
        raise ValueError("选择与指定图型不符。")
    formats = gallery.renderer().figure_export_formats(opts) or ("pdf", "png")
    folder = _folder(ws, name)
    items = []
    reviews = []
    write_local(folder / "consult.json", report)
    for i, design in enumerate(choices, 1):
        with plates.drawing(theme):
            if artists is None:
                fig, info = plates.draw(frame, design, brief, theme)
            else:
                from .author import paint
                fig, info = paint(artists[design], frame, brief, theme, studies=report["inventions"])
            fig._mh_visual_profile = theme["visual_profile"]
            result = optics.finish(fig, folder / str(i), width_mm=theme["width_mm"], dpi=400)
            if "svg" in formats:
                fig.canvas.print_figure(folder / f"{i}.svg", format="svg")
        reviews.append(
            dict(design=design, **info, **{k: result[k] for k in ("ok", "issues", "files", "passes")})
        )
        files = {
            ext: _hash(folder / f"{i}.{ext}")
            for ext in {*formats, "pdf", "png", "gray.png", "optics.json"}
        }
        items.append(dict(design=design, files=files, ok=result["ok"], notes=info))
    if _hash(local(ws, p["data"])) != report["data_sha256"]:
        raise ValueError("数据已变化，请重新剖析。")
    if any(_hash(local(ws, f)) != h for f,h in report["inputs"].items()):
        raise ValueError("依赖文件已改变，请重新核实。")
    if authored and _hash(local(ws, script)) != authored["script_sha256"]:
        raise ValueError("绘图脚本在实绘期间改变，请核对。")
    record = dict(
        mode="render", evidence=report["evidence"],
        **authored,
        inputs=report["inputs"], scope=p.get("scope"), lineage=report.get("lineage"),
        independent=dict(rule=rule, preferences=opts) if "standalone" in p else None,
        figure=name,
        items=items,
        formats=list(formats),
        brief=brief,
        theme=theme,
        source=p["data"],
        sha256=report["data_sha256"],
        plan_id=report["plan_id"],
        settings=_digest(opts),
        derivation=p.get("derivation", ""),
        rationale=reason,
    )
    return _seal(ws, folder, record, reviews)


def _raster(path, folder, width):
    from PIL import Image
    import fitz

    issues = []
    if path.suffix.lower() == ".pdf":
        with fitz.open(path) as d:
            if len(d) != 1 or d[0].rect.is_empty:
                raise ValueError("每幅图请提供一页有效 PDF。")
            page = d[0]
            scale = width * 72 / 25.4 / page.rect.width
            if page.rect.height * scale > 900:
                raise ValueError("版面过高，需拆分。")
            spans = [
                s
                for block in page.get_text("dict", flags=0)["blocks"]
                for ln in block.get("lines", [])
                for s in ln["spans"]
                if s["text"].strip()
            ]
            if spans and min(s["size"] for s in spans) * scale < 5.98:
                issues.append("按目标栏宽印刷有文字低于 6 pt，请回到绘图脚本放大。")
            if any("Type3" in font[2] or not d.extract_font(font[0])[-1] for font in page.get_fonts()):
                issues.append("PDF 字体未嵌入或含 Type 3。")
            pix = page.get_pixmap(matrix=fitz.Matrix(scale * 3, scale * 3), alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    else:
        with Image.open(path, formats=["PNG"]) as src:
            if src.width * src.height > 40_000_000:
                raise ValueError("PNG 超过 4000 万像素。")
            if src.width * 25.4 / width < 299:
                issues.append("按实际阅读宽度不足 300 dpi。")
            img = Image.new("RGB", src.size, "white")
            rgba = src.convert("RGBA")
            img.paste(rgba, mask=rgba.getchannel("A"))
    if img.convert("L").getextrema()[1] - img.convert("L").getextrema()[0] < 15:
        issues.append("疑似空白或过低对比度。")
    img.save(folder / "1.png")
    img.convert("L").save(folder / "1.gray.png")
    return issues


def _proof(ws, p, name):
    opts, cfg = _context(ws)
    rule = _rule(cfg, name)
    if rule["variants"] > 1 and not _record(ws, "figure_variants").get("selections", {}).get(name):
        raise ValueError("自定义多方案请先由用户选择，再核验入稿文件。")
    existing = _record(ws, "studio/" + name + "/accepted")
    if existing.get("mode") == "render":
        raise ValueError("内置设计须重走原绘制流程，不能用自定义校样覆盖。")
    width = _width(ws, opts, rule.get("brief", {}).get("width_mm", p.get("width_mm")))
    planned = {}
    if opts.get("figure_roles") == "evidence_first" or any(
        "evidence" in b for b in (rule.get("brief", {}), p.get("brief", {}))
    ):
        report, _, _ = _consult(ws, p, render=True)
        figure_argument.require(report["evidence"])
        if p.get("plan_id") != report["plan_id"] or p.get("confirmed") is not True:
            raise ValueError("请先 consult 再确认实际绘图依据，不能跳过证据核对。")
        planned = dict(evidence=report["evidence"], source=p["data"], sha256=report["data_sha256"],
                       inputs=report["inputs"], scope=p.get("scope"), lineage=report.get("lineage"), brief=report["resolved"])
    paths = {ext: local(ws, f"figures/{name}.{ext}") for ext in ("pdf", "png", "svg")}
    hashes = {ext: _hash(file) for ext, file in paths.items() if file.is_file()}
    if opts.get("figure_format") not in (None, "preset_auto"):
        missing = set(gallery.renderer().figure_export_formats(opts)) - set(hashes)
        if missing:
            raise ValueError("用户指定的交付格式缺失 " + ", ".join(sorted(missing)))
    prioritize_png = opts.get("output_mode") == "docx" or opts.get("figure_format") == "png_only"
    order = ("png", "pdf") if prioritize_png else ("pdf", "png")
    chosen = next((k for k in order if k in hashes), None)
    if prioritize_png and chosen != "png":
        raise ValueError("本项目要求 PNG 入稿，请核实文件。")
    if not chosen:
        raise ValueError("请提供实际入稿 PDF 或 PNG。")
    folder = _folder(ws, name)
    issues = _raster(paths[chosen], folder, width)
    if "pdf" in hashes:
        issues.extend(visual_profile.pdf_issues(paths["pdf"]))
    other = next((k for k in order if k in hashes and k != chosen), None)
    if other:
        from PIL import Image, ImageChops, ImageStat

        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            issues.extend(_raster(paths[other], Path(tmp), width))
            with Image.open(folder / "1.png") as a, Image.open(Path(tmp) / "1.png") as b:
                if abs((a.width / a.height) / (b.width / b.height) - 1) > 0.01:
                    issues.append("不同交付格式的页面比例不符。")
                x, y = [im.convert("RGB").resize((240, 160), Image.Resampling.LANCZOS) for im in (a, b)]
                if max(ImageStat.Stat(ImageChops.difference(x, y)).mean) > 3:
                    issues.append("PDF 与 PNG 校样明显不同，请以同一画布导出。")
    reports = [
        dict(
            ok=not issues,
            issues=issues,
            width_mm=width,
            inspected=chosen,
            visual_profile=visual_profile.from_spec(opts),
            manual_checks=["对照纸面版式复核图内总标题、角标与网格。不能单凭位图推定标签语义。"],
            files={"png": str(folder / "1.png"), "gray": str(folder / "1.gray.png")},
        )
    ]
    item = dict(ok=not issues, files={ext: _hash(folder / ("1." + ext)) for ext in ("png", "gray.png")})
    return _seal(
        ws,
        folder,
        dict(
            mode="custom", **planned,
            figure=name,
            items=[item],
            settings=_digest(opts),
            width_mm=width,
            hashes=hashes,
            inspected=chosen,
            visual_profile=visual_profile.from_spec(opts),
            manual_checks=["对照纸面版式复核图内总标题、角标与网格。不能单凭位图推定标签语义。"],
        ),
        reports,
    )


def _verify_receipt(ws, name, path, proof_id):
    if not isinstance(path, str) or not re.fullmatch(
        rf"\.mh/studio/{re.escape(name)}/pass-[\w-]+/receipt\.json", path
    ):
        raise ValueError("校样回执路径无效。")
    rec = _record(ws, path[4:-5])
    folder = _file(ws, path).parent
    if not rec or _digest(rec) != proof_id or rec["figure"] != name:
        raise ValueError("读图确认必须绑定这次实际校样。")
    if rec.get("independent"):
        opts = rec["independent"]["preferences"]
        rule = _standalone(ws, name, rec["independent"]["rule"], opts)
    else:
        opts, cfg = _context(ws)
        rule = _rule(cfg, name)
    if _digest(opts) != rec["settings"]:
        raise ValueError("执行规格有变，请复核校样。")
    if any(_hash(local(ws, f)) != h for f,h in rec.get("inputs", {}).items()):
        raise ValueError("依赖文件已改变，请重新核实。")
    if rec.get("lineage"):
        from .observation_table import attach
        _,current=attach(ws,local(ws,rec["source"]))
        if current!=rec["lineage"]:
            raise ValueError("计算方法或分组范围有变，请重新检验数据。")
    if rec.get("script") and _hash(local(ws, rec["script"])) != rec["script_sha256"]:
        raise ValueError("实绘脚本已变化，请重新出图核对。")
    for i, item in enumerate(rec["items"], 1):
        if item["ok"] is not True:
            raise ValueError("校样存在阻断项，修正后重新绘制。")
        for ext, digest in item["files"].items():
            if _hash(_file(ws, (folder / f"{i}.{ext}").relative_to(ws).as_posix())) != digest:
                raise ValueError("实绘文件或检查记录已变化。")
    if rec.get("source") and _hash(local(ws, rec["source"])) != rec["sha256"]:
        raise ValueError("绘图数据已变化。")
    if rec["mode"] == "render":
        ids = [item["design"] for item in rec["items"]]
        if len(ids) != rule["variants"] or (rule["types"] != ["auto"] and rule["types"] != ids):
            raise ValueError("图型或数量与已确认的不同。")
    else:
        for ext, digest in rec["hashes"].items():
            if _hash(local(ws, f"figures/{name}.{ext}")) != digest:
                raise ValueError("自定义实绘文件已改变。")
    return rec, folder


def _script(rec):
    """Data-only literal. Do not interpolate labels or file names into code."""
    plan = {key: rec[key] for key in ("source", "brief", "theme", "sha256", "formats")}
    plan.update(scope=rec.get("scope"), inputs=rec.get("inputs", {}))
    plan["designs"] = [i["design"] for i in rec["items"]]
    return (
        "# Reproduce on a copy with the same MathAgent Modeling Kit on PYTHONPATH.\n"
        "import json\nfrom pathlib import Path\nfrom mathagent_kit.studio import replay\n"
        "PLAN = json.loads(" + repr(json.dumps(plan, ensure_ascii=False, allow_nan=False)) + ")\n"
        "if __name__ == '__main__':\n"
        "    replay(Path(__file__).resolve().parents[1], PLAN, Path(__file__).stem[5:])\n"
    )


def replay(root, plan, name):
    """Reproduce proofs in a fresh folder without selecting variants or changing paper files."""
    from . import lens, plates, optics

    data = local(root, plan["source"])
    if _hash(data) != plan["sha256"] or any(_hash(local(root, f)) != h for f,h in plan.get("inputs", {}).items()):
        raise ValueError("输入数据校验失败。")
    dest = Path(tempfile.mkdtemp(prefix="replay-" + name + "-", dir=root))
    df = lens.read_frame(data)
    if plan.get("scope") is not None:
        df = _subset(df, plan["scope"])
    for i, key in enumerate(plan["designs"], 1):
        with plates.drawing(plan["theme"]):
            fig, info = plates.draw(df, key, plan["brief"], plan["theme"])
            result = optics.finish(fig, dest / str(i), width_mm=plan["theme"]["width_mm"], dpi=400)
            if not result["ok"]:
                raise ValueError(result["issues"])
            if "svg" in plan["formats"]:
                fig.canvas.print_figure(dest / f"{i}.svg", format="svg")
            write_local(dest / f"{i}.json", info)
    print(dest)
    return dest


def _judge(rows, count):
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("每张实绘校样都须单独复核。")
    for row in rows:
        if not isinstance(row, dict) or set(row) != set(ASSESS):
            raise ValueError("读图意见须分别填写 " + ", ".join(ASSESS))
        if len(set(row.values())) != len(ASSESS) or any(
            len(visual._text(v, k)) < 6
            or v.lower().strip() in {"passed", "approved", "verified", "confirmed"}
            for k, v in row.items()
        ):
            raise ValueError("请提供各项具体的读图观察，不能用通过或重复文本代替。")
    if len({_digest(row) for row in rows}) != count:
        raise ValueError("不同表达需分别说明取舍。")


def _targets(ws, folder, rec, selected=None):
    name = rec["figure"]
    many = len(rec["items"]) > 1
    sources = {}
    if rec["mode"] == "render":
        metadata = {"figure": name}
        for i, item in enumerate(rec["items"], 1):
            if selected is not None and i != selected:
                continue
            base = f"figures/_variants/{name}/{i}" if many and not selected else f"figures/{name}"
            for ext in rec["formats"]:
                src = folder / f"{i}.{ext}"
                sources[base + "." + ext] = src
            metadata[str(i)] = dict(label=item["design"], note=gallery.DESIGNS.get(item["design"], rec["rationale"]))
        if not rec.get("script"):
            script = folder / f"plot_{name}.py"
            write_local(script, _script(rec))
            sources[f"code/plot_{name}.py"] = script
        if many and not selected:
            write_local(folder / "meta.json", metadata)
            sources[f"figures/_variants/{name}/meta.json"] = folder / "meta.json"
    return sources


def _accept(ws, p, name):
    target = _file(ws, f".mh/studio/{name}/accepted.json")
    rec, folder = _verify_receipt(ws, name, p["receipt"], p["proof_id"])
    _judge(p.get("observations"), len(rec["items"]))
    lock = target.with_suffix(".lock")
    with lock.open("x"):
        pass
    try:
        existing = _read(target)
        if existing and p.get("replaces") != existing["proof_id"]:
            raise ValueError("已登记图像，修订请用 replaces 指明已核实的旧 proof_id。")
        selected = None
        if rec.get("independent") and len(rec["items"]) > 1:
            selected = p.get("choice")
            if type(selected) is not int or not 1 <= selected <= len(rec["items"]):
                raise ValueError("请展示候选并等待用户明确选择，从 1 起填写 choice。")
        sources = _targets(ws, folder, rec, selected)
        if sources:
            # Never replace untracked work or mix a new PDF with a stale PNG.
            old = existing.get("outputs", {})
            if old and set(old) != set(sources):
                raise ValueError("输出清单变化，请使用新图名或另行迁移。")
            for ext in figure_variants.RENDERED_EXTS:
                rel = f"figures/{name}{ext}"
                if (selected or len(rec["items"]) == 1) and rel not in sources and local(ws, rel).exists():
                    raise ValueError("发现其他格式旧稿，不能混用。")
            for rel in sources:
                dst = local(ws, rel)
                if dst.exists() and old.get(rel) != _hash(dst):
                    raise ValueError(f"保留已有或人工改动的文件 {rel}，请核实或改名。")
            for rel, src in sources.items():
                dst = local(ws, rel)
                dst.parent.mkdir(exist_ok=True, parents=True)
                with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as f:
                    tmp = Path(f.name)
                try:
                    shutil.copyfile(src, tmp)
                    tmp.replace(dst)
                finally:
                    tmp.unlink(missing_ok=True)
        saved = dict(
            figure=name,
            mode=rec["mode"],
            receipt=p["receipt"],
            proof_id=p["proof_id"],
            observations=p["observations"],
            choice=selected,
            outputs={rel: _hash(local(ws, rel)) for rel in sources},
        )
        write_local(target, saved)
    finally:
        lock.unlink(missing_ok=True)
    return dict(
        ok=True,
        **saved,
        review_fields=_review_fields(rec, selected),
        next=(
            "在对话展示所有候选，等用户 pick-variant 选择。"
            if len(rec["items"]) > 1 and not selected
            else "独立校样已登记。交付选定的成图、数据说明、脚本、读图记录和局限。" if rec.get("independent")
            else "用 figure review 登记入稿图的数据、代码、读图结论和替代比较。"
        ),
    )


def _review_fields(rec, selected):
    """Carry immutable fields forward. Never draft the author's observations."""
    if rec["mode"] != "render" or (not selected and len(rec["items"]) > 1):
        return {}
    name = rec["figure"]
    return dict(figure=name, code=rec.get("script") or f"code/plot_{name}.py",
                data=rec["source"], purpose=rec["brief"].get("goal", ""),
                chart=rec["items"][(selected or 1)-1]["design"],
                derivation=rec.get("derivation", ""))


def binding(ws, name, src, code, chart, purpose, columns, derivation):
    """Called both at registration and later by the workspace recheck."""
    entry = _record(ws, "studio/" + name + "/accepted")
    needed = _record(ws, "confirmed_plan").get("print_proof") or _record(ws, "figure_plan").get(
        "print_proof"
    )
    if not entry and not needed:
        return {}
    if not entry:
        raise ValueError("缺少实际读图回执，请先用 figure studio proof 或 render，再 accept。")
    rec, _ = _verify_receipt(ws, name, entry["receipt"], entry["proof_id"])
    _judge(entry["observations"], len(rec["items"]))
    for rel, sha in entry["outputs"].items():
        if _hash(local(ws, rel)) != sha:
            raise ValueError("复核后的成图、候选或代码发生改变。")
    cfg = figure_variants.load_variant_config(ws)
    assigned = rec["independent"]["rule"] if rec.get("independent") else _rule(cfg, name)
    brief = rec.get("brief") or assigned.get("brief", {})
    goal = assigned.get("purpose") or brief.get("goal")
    if goal and purpose != goal:
        raise ValueError("登记目的与作图时确认的研究问题不一致。")
    if rec.get("derivation") and derivation != rec["derivation"]:
        raise ValueError("登记转换过程与确认单不同。")
    roles = {
        "calibration": "actual predicted",
        "trajectory": "time y group",
        "joint": "x y group",
        "paired": "pair group y",
        "distribution": "group y",
        "interval": "x y lower upper",
        "seasonality": "time x y",
        "frontier": "x y",
        "matrix": "",
    }
    required = {
        brief[k]
        for k in roles.get(chart, "x y group time pair weight facet actual predicted lower upper denominator numerator response x_end y_end").split()
        if brief.get(k)
    }
    if rec.get("scope"):
        required.add(rec["scope"]["column"])
    if chart == "matrix":
        required.update(brief.get("columns", []))
    if rec.get("evidence", {}).get("strict"):
        required.update(rec["evidence"]["record_lookup"]["keys"])
        if src != local(ws, rec["source"]) or _hash(src) != rec["sha256"]:
            raise ValueError("证据表与登记数据不符。")
    if required - set(columns):
        raise ValueError("未登记实绘列 " + str(sorted(required - set(columns))))
    if rec["mode"] == "render":
        if src != local(ws, rec["source"]) or code != local(ws, rec.get("script") or "code/plot_" + name + ".py"):
            raise ValueError("登记脚本或数据与制图依据不符。")
        selected = entry.get("choice") or 1
        if len(rec["items"]) > 1 and not rec.get("independent"):
            selection = _record(ws, "figure_variants").get("selections", {}).get(name)
            if not selection:
                raise ValueError("先由用户选择入稿图型。")
            selected = int(selection["choice"])
        item = rec["items"][selected - 1]
        if item["design"] != chart:
            raise ValueError("登记图型须使用入稿设计的精确 ID。")
        expected = {ext: item["files"][ext] for ext in rec["formats"]}
    else:
        expected = rec["hashes"]
    actual = {
        ext[1:]: _hash(local(ws, f"figures/{name}{ext}"))
        for ext in figure_variants.RENDERED_EXTS
        if local(ws, f"figures/{name}{ext}").exists()
    }
    if expected != actual:
        raise ValueError("入稿图与实际审阅版本不符。")
    return dict(
        proof_id=entry["proof_id"],
        statement=_digest(entry),
        **({"evidence": rec["evidence"]} if rec.get("evidence") else {}),
        **({"scope": rec["scope"]} if rec.get("scope") else {}),
        **({"author": rec["argument"]} if rec.get("script") else {}),
        design=item["design"] if rec["mode"] == "render" else None,
    )


def _page(ws, p, name):
    """Read back the selected image at its real size on the compiled paper."""
    from . import printed

    entry = _record(ws, f"studio/{name}/accepted")
    if not entry:
        raise ValueError("先确认校样并选择入稿图。")
    rec, folder = _verify_receipt(ws, name, entry["receipt"], entry["proof_id"])
    _judge(entry["observations"], len(rec["items"]))
    if rec["mode"] == "render":
        i = entry.get("choice") or 1
        if len(rec["items"]) > 1 and not rec.get("independent"):
            chosen = _record(ws, "figure_variants").get("selections", {}).get(name)
            if not chosen:
                raise ValueError("需先确认入稿图型。")
            i = int(chosen["choice"])
            if not 1 <= i <= len(rec["items"]):
                raise ValueError("入稿图编号越界。")
        expected = rec["items"][i - 1]["files"]
        for ext in rec["formats"]:
            if _hash(local(ws, f"figures/{name}.{ext}")) != expected[ext]:
                raise ValueError("落版文件与复核稿不符。")
        reference = folder / f"{i}.pdf"
    elif "pdf" in rec["hashes"]:
        reference = local(ws, f"figures/{name}.pdf")
    else:
        raise ValueError("自定义图需要同版 PDF 才能核对落版字号。")
    paper = local(ws, p["paper"])
    if paper.suffix.lower() != ".pdf" or paper == reference:
        raise ValueError("请提供编译后的论文 PDF。")
    result = printed.check(
        paper, reference, _folder(ws, name) / "page", page=p["page"], box_mm=p["box_mm"]
    )
    return dict(result, figure=name, proof_id=entry["proof_id"])


def run(action, workspace=".", payload=None):
    with LOCK:
        try:
            p = payload or {}
            if action == "menu":
                return menu()
            if action not in ACTIONS or not isinstance(p, dict):
                raise ValueError("未知绘图操作或输入。")
            if action == "sample":
                return _sample(p)
            if not str(workspace).strip() or str(workspace).startswith(("//", "\\\\")):
                raise ValueError("请指定本地工作区。")
            root = Path(workspace).resolve(strict=True)
            if action == "consult":
                return _consult(root, p)[0]
            name = p["figure"]
            if not figure_variants.is_valid_figure_stem(name):
                raise ValueError("请使用无后缀安全图名。")
            local(root, "figures/" + name + ".png")
            return {"render": _render, "proof": _proof, "accept": _accept, "page": _page}[action](
                root, p, name
            )
        except (
            ImportError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            RuntimeError,
            ArithmeticError,
        ) as exc:
            return dict(ok=False, error=str(exc))
