"""Local artifact contracts used by the execution scheduler and read-only audits."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import re
from pathlib import Path, PureWindowsPath
import stat
import zipfile

from . import eval_judge, experiments, gates, paths, progress, runtime
from .execution_policy import subproblems
from .startup import proof_only


def local(ws: Path, name: str, *, internal=False) -> Path:
    if not isinstance(name, str):
        raise ValueError("文件名必须是工作区相对路径。")
    parts = name.replace("\\", "/").split("/")
    if (not internal and parts[0].lower() == ".mh") or any(
        part in ("", ".", "..") or part.rstrip(". ") != part or ":" in part or PureWindowsPath(part).is_reserved()
        or any(ord(c) < 32 for c in part) for part in parts
    ):
        raise ValueError(f"非法工作区路径 {name!r}。")
    path = ws
    for part in parts:
        path /= part
        try:
            meta = path.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(meta.st_mode) or getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or (not stat.S_ISDIR(meta.st_mode) and (not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1))):
            raise ValueError(f"文件或目录是链接或非常规文件 {name!r}。")
    if not path.resolve().is_relative_to(ws):
        raise ValueError(f"文件超出工作区 {name!r}。")
    return path


def read_json(path: Path) -> dict:
    from .evidence import _loads
    value = _loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} 应为 JSON 对象。")
    return value


def fingerprint(path: Path) -> str:
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"产物不存在或为空 {path.name}")
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _files(ws: Path, folder: str, suffixes=()) -> list[str]:
    base = local(ws, folder)
    if not base.is_dir():
        return []
    result = []
    for root, dirs, files in os.walk(base, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git"))
        for name in dirs:
            local(ws, (Path(root) / name).relative_to(ws).as_posix())
        for name in sorted(files):
            path = Path(root) / name
            if not suffixes or path.suffix.casefold() in suffixes:
                result.append(path.relative_to(ws).as_posix())
    return result


def derived(name):
    """Exports never stand in for model inputs. Explicit solver reads take precedence."""
    key = name.replace("\\", "/").casefold()
    return key in ("claim_trace.md", "deliverables.json") or key.startswith(("plot_data/", "submission_code/")) or bool(
        re.fullmatch(r"results/(?:[^/]+/)*(?:cmp|compare)[_-][^/]+\.json", key))


def _downstream(name):
    if derived(name):
        return True
    return bool(re.match(r"^(?:plot|draw|cmp|compare|validat(?:e|ion)|verif(?:y|ication)|sensitivity|sobol|science_trace)(?:[_-]|$)",
                         Path(name).stem, re.I))


def gather(ws: Path, task: dict, spec: dict, *, excluded=()) -> list[str]:
    """Include observed files alongside required paths, including newly added raw data."""
    key = task["id"]
    files = set(task["outputs"])
    a = spec["intake"]
    from . import co_research
    files.update(co_research.dependencies(ws,task))
    if key == "analysis":
        if local(ws, "SUBPROBLEM_DAG.json").is_file():
            files.add("SUBPROBLEM_DAG.json")
    elif key == "data":
        for folder in ("data", "user_data"):
            files.update(_files(ws, folder))
    elif key == "modeling":
        if a.get("prior_strategy") in ("scout","matrix"):
            from .precedents import dependencies
            files.update(dependencies(ws))
        from . import parameter_contract
        if a.get("execution_rhythm")=="subproblem_co_research":
            files.update(parameter_contract.sources(ws))
        if local(ws,parameter_contract.PATH).is_file():
            files.update(parameter_contract.check(ws)["files"])
        for path in ("MATH_SANITY_SPEC.json", "PROBLEM_FACTS.json", "PARAMETER_SOURCES.json"):
            if local(ws, path).is_file():
                files.add(path)
    elif key == "solve" and not proof_only(a):
        scripts = [f for f in _files(ws, "code", (".py", ".m", ".r", ".jl", ".ipynb", ".cpp"))
                   if f.casefold() not in excluded and not _downstream(f)]
        results = [f for f in _files(ws, "results", (".csv", ".json", ".xlsx"))
                   if f.casefold() not in excluded and not _downstream(f)]
        if not results:
            results = [f for f in _files(ws, "figures", (".json", ".csv"))
                       if f.casefold() not in excluded and Path(f).stem.endswith("_results")]
        if not scripts or not results:
            raise ValueError(task["acceptance"])
        files.update(scripts + results)
    elif key.startswith("draw."):
        stem = key.split(".", 1)[1]
        final = [f"figures/{stem}.{ext}" for ext in ("pdf", "png", "svg", "jpg", "jpeg", "webp")]
        files.update(name for name in final if local(ws, name).is_file())
        if not files:
            raise ValueError(task["acceptance"])
    elif key == "figures":
        figures = _files(ws, "figures", (".pdf", ".png", ".svg", ".jpg", ".jpeg", ".webp"))
        renders = [f for f in figures if not progress._is_excluded_figure_rel(Path(f).parts[1:])]
        if not renders:
            raise ValueError("未发现正式图表。")
        files.update(figures)
        for path in ("FIGURE_MANIFEST.json", "figures/FIGURE_SOURCES.json", "figures/FIGURE_REPORT.md", "FIGURE_REPORT.md"):
            if local(ws, path).is_file():
                files.add(path)
    elif key == "code" and local(ws,"EXPERIMENT_LEDGER.jsonl").is_file():
        files.add("EXPERIMENT_LEDGER.jsonl")
    elif key == "writing":
        files.update(_files(ws, "paper", (".tex", ".bib", ".md", ".sty", ".cls")))
    elif key == "delivery":
        if a.get("decision_page"):
            from . import decision_page
            files.update(decision_page.destinations(spec))
        for folder in ("plot_data", "submission_code"):
            files.update(_files(ws, folder))
        files.update(f for f in _files(ws, "results", (".json",)) if derived(f))
        if local(ws, "CLAIM_TRACE.md").is_file():
            files.add("CLAIM_TRACE.md")
        if local(ws, "SUBMISSION_SPEC.json").is_file():
            files.add("SUBMISSION_SPEC.json")
        if local(ws, "DELIVERABLES.json").is_file():
            files.add("DELIVERABLES.json")
            for entry in _deliverables(ws):
                files.add(entry)
        expected = set(a.get("deliverables", []))
        if a.get("editable_pptx"):
            expected.add("slides_pptx")
        if a.get("submission_check") == "official_plus_support_zip":
            expected.add("support_zip")
        for name in a.get("submission_files", []):
            output = "submission/" + name
            target = local(ws, output)
            if not target.is_file() or not target.stat().st_size:
                raise ValueError(f"缺少已确认的提交文件 {output}")
            files.add(output)
        for kind, directories, suffixes in (
            ("slides_pptx", ("figures", "slides", "output"), (".pptx",)),
            ("submission_data", ("submission", "output"), (".csv", ".xlsx", ".txt", ".json")),
            ("support_zip", ("output", "support", "submission"), (".zip",)),
            ("tables", ("tables", "output"), (".csv", ".xlsx", ".md", ".tex")),
        ):
            if kind not in expected or (kind == "submission_data" and a.get("submission_files")):
                continue
            candidates = [f for folder in directories for f in _files(ws, folder, suffixes)]
            if kind in {"slides_pptx", "support_zip"}:
                candidates.extend(path.name for path in ws.iterdir() if path.suffix.lower() in suffixes and path.is_file())
            if not candidates:
                raise ValueError(f"已确认交付 {kind}，尚缺 {directories} 下的对应文件 {suffixes}。")
            files.update(candidates)
    return sorted(files)


def _deliverables(ws: Path) -> list[str]:
    path = local(ws, "DELIVERABLES.json")
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = raw.get("deliverables") if isinstance(raw, dict) else raw
    if not isinstance(rows, list) or not rows:
        raise ValueError("DELIVERABLES.json 缺少非空的交付清单。")
    result = []
    for row in rows:
        name = row.get("path") if isinstance(row, dict) else row
        result.append(local(ws, name).relative_to(ws).as_posix())
    return result


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _quantitative(value):
    if isinstance(value, list):
        return any(_quantitative(v) for v in value)
    if isinstance(value, dict):
        return any(_quantitative(v) for v in value.values())
    return _finite(value)


def _index_rows(raw, required):
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"缺少非空的参数结果，需包含 {required}。")
    keys = set()
    for row in raw:
        name = row.get("parameter") if isinstance(row, dict) else None
        if not isinstance(name, str) or not name.strip() or name in keys or any(
            not _finite(row.get(key)) for key in required
        ):
            raise ValueError(f"参数结果缺失、重复或无效，需包含 {required}。")
        keys.add(name)
    return keys


def _aliases(row, mapping):
    if not isinstance(row,dict):
        return row
    normalized = dict(row)
    for key,names in mapping.items():
        for name in names:
            if name not in row:
                continue
            if key in normalized and normalized[key] != row[name]:
                raise ValueError(f"字段冲突 {key} 与 {name}。")
            normalized[key] = row[name]
    return normalized


def _sensitivity(ws: Path, global_mode: bool, *, strict: bool = False):
    report = read_json(local(ws, "results/sensitivity.json"))
    path = local(ws, "PARAMETER_SOURCES.json")
    params = (read_json(path).get("parameters") or []) if path.is_file() else []
    aliases = {}
    l4 = set()
    for p in params:
        names = [p[k].strip() for k in ("id", "name", "symbol") if isinstance(p.get(k), str) and p[k].strip()]
        if p.get("critical") is True or str(p.get("level", "")).upper().startswith("L4"):
            if not names:
                raise ValueError("L4 参数缺少 id、name 或 symbol。")
            l4.add(names[0])
        for name in set(names):
            aliases[name] = None if name in aliases else names[0]

    def resolve(rows):
        ids = {aliases.get(name, name) for name in rows}
        if None in ids or len(ids) != len(rows):
            raise ValueError("灵敏度参数别名不唯一或重复，需使用唯一的参数 id。")
        return ids
    if not l4 and not global_mode and isinstance(report.get("not_applicable"), str) and report["not_applicable"].strip():
        return {"not_applicable": report["not_applicable"]}
    oat = report.get("oat", report)
    rows = oat.get("ranked_parameters")
    if isinstance(rows, list):
        rows = [_aliases(row, {"base_value":("nominal", "baseline_value"),"y_low":("response_low",),
                               "y_high":("response_high",),"parameter":("parameter_id",)}) for row in rows]
    variables = _index_rows(rows, ("base_value", "y_low", "y_high"))
    variables = resolve(variables)
    if not l4 <= variables:
        raise ValueError(f"OAT 缺少 L4 参数 {l4 - variables}。")
    if strict:
        robustness = (report.get("robustness") or report.get("period_delete") or
                      report.get("leave_one_period") or report.get("development_delete_end_year") or
                      report.get("stress"))
        if not robustness:
            raise ValueError("灵敏度交付还缺少条件扰动或按期段删除的稳健性结果。请登记 robustness、period_delete、leave_one_period 或 development_delete_end_year，并在正文说明范围。")
    if global_mode:
        sobol, mc = report.get("sobol") or {}, report.get("mc") or {}
        if type(sobol.get("n_base")) is not int or sobol["n_base"] < 2:
            raise ValueError("Sobol 结果缺少有效的 n_base。")
        indices = _index_rows(sobol.get("indices"), ("S1", "ST"))
        if not l4 <= resolve(indices):
            raise ValueError("Sobol 指数未覆盖 L4 参数。")
        interval = mc.get("ci_95")
        if (type(mc.get("n_samples")) is not int or mc["n_samples"] < 2
                or not all(_finite(mc.get(key)) for key in ("mean", "std")) or mc["std"] < 0
                or not isinstance(interval, list) or len(interval) != 2
                or not all(_finite(v) for v in interval) or interval[0] > interval[1]):
            raise ValueError("蒙特卡洛结果需提供 n_samples、mean、std 和 ci_95。")
    return {"tested": sorted(variables), "global": global_mode}


def _check_file(path: Path):
    ext = path.suffix.casefold()
    if ext in (".md", ".tex", ".py", ".csv", ".txt"):
        with path.open("rb") as f:
            if not any(block.strip() for block in iter(lambda: f.read(65536), b"")):
                raise ValueError(f"文件没有有效内容 {path.name}")
    elif ext == ".json":
        from .evidence import _loads
        value = _loads(path.read_text(encoding="utf-8-sig"))
        if value is None or value in ({}, [], ""):
            raise ValueError(f"缺少有效数据 {path.name}")
        digest_data = value if isinstance(value, (dict, list)) else [value]
        json.dumps(digest_data, allow_nan=False)
    elif ext == ".pdf":
        with path.open("rb") as f:
            if f.read(5) != b"%PDF-":
                raise ValueError(f"无效 PDF {path.name}")
            f.seek(max(0, path.stat().st_size - 2048))
            if b"%%EOF" not in f.read():
                raise ValueError(f"PDF 不完整 {path.name}")
    elif ext in (".docx", ".pptx", ".xlsx", ".zip"):
        marker = {".docx": "word/document.xml", ".pptx": "ppt/presentation.xml",
                  ".xlsx": "xl/workbook.xml"}.get(ext)
        with zipfile.ZipFile(path) as archive:
            if not archive.namelist() or (marker and marker not in archive.namelist()):
                raise ValueError(f"无效交付包 {path.name}")


def _impact(ws: Path, mode: str) -> dict:
    local(ws, ".mh/artifact_fingerprints.json", internal=True)
    check = gates._run_script_check("impact_" + mode, paths.VENDOR_SCRIPTS_DIR / "change_impact_audit.py",
                                    [mode, "--root", ".", "--json"], ws)
    if check["status"] != "pass":
        if not (mode == "consistency" and check.get("returncode") == 2
                and not any((ws / f"paper/main.{ext}").is_file() for ext in ("md", "tex"))):
            raise ValueError(f"牵连审计未通过 {check}")
    return {"status": check["status"], "mode": mode}


def before_compile(ws, spec):
    if spec["intake"].get("impact_audit") == "continuous_strict":
        _impact(ws, "consistency")
        _impact(ws, "snapshot")


def build(ws, spec):
    if spec.get("output_mode") == "docx":
        result = runtime.export_docx_paper(ws)
    else:
        engine = spec.get("tex_engine") or "xelatex"
        if engine not in ("xelatex", "pdflatex", "lualatex"):
            raise ValueError("不支持该编译引擎。")
        result = runtime.compile_latex_paper(ws, engine=engine)
    if not result.get("ok"):
        raise ValueError(result.get("error") or result.get("tail_log") or "编译失败。")


def _comparison_subjects(ws, answers):
    """Cover explicit questions even before a solver has logged their first run."""
    local(ws, "EXPERIMENT_LEDGER.jsonl")
    logged = {experiments._norm_sub(row["subproblem"]) for row in experiments.list_experiments(ws)["items"]
              if row.get("model_role") in experiments._ARENA_ROLES}
    scope = answers.get("problem_scope", "all")
    expected = set() if scope == "all" else {experiments._norm_sub(s) for s in scope.split(",")}
    graph = local(ws, "SUBPROBLEM_DAG.json")
    if graph.is_file():
        for key in subproblems(read_json(graph), scope):
            subject = experiments._norm_sub(key)
            expected.add(subject)
            path = local(ws, f"results/{key}.json")
            reason = read_json(path).get("exemption") if path.is_file() else None
            if isinstance(reason, str) and reason.strip():
                expected.discard(subject)
    if expected - logged:
        # Use the same section/exemption parser as the code gate. Never load project scripts.
        for name in ("MODELING_REPORT.md", "PROBLEM_ANALYSIS.md", "TOPIC_PLAN.md"):
            local(ws, name)
        script = paths.VENDOR_SCRIPTS_DIR / "baseline_arena_check.py"
        spec = importlib.util.spec_from_file_location("_mma_baseline", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _, exempt, all_exempt = module._parse_exempt_and_declared_subs(ws)
        expected = set() if all_exempt else expected - exempt
    plans = answers.get("subproblem_plans", {})
    exempt = {k for k, v in plans.items() if v.get("baseline") == "exempt" and str(v.get("reason", "")).strip()}
    from . import inquiry, source_audit
    if source_audit.active(answers):
        design = local(ws,"MODEL_DESIGN.json")
        rows = read_json(design) if design.is_file() else {}
        for sub, row in rows.items():
            if not inquiry.adaptive(answers,sub):
                continue
            if row.get("comparison"):
                expected.add(sub)
                exempt.discard(sub)
            elif plans.get(sub,{}).get("baseline",answers.get("baseline_strategy")) not in (
                    "strict_arena","multi_candidate_arena"):
                # These questions go through the frozen per-claim tests instead.
                exempt.add(sub)
    return (logged | expected | set(plans)) - exempt


def _figure_sources(record, records):
    """Follow audited ancestors, excluding scripts and the rendered file itself."""
    pending, visited, sources = list(record["parents"]), set(), set()
    while pending:
        key = pending.pop()
        if key in visited:
            continue
        visited.add(key)
        parent = records[key]
        pending.extend(parent["parents"])
        if parent["kind"] in ("raw", "data", "clean", "result", "table"):
            sources.add(parent["payload"]["path"])
        elif parent["kind"] == "comparison":
            sources.add(parent["payload"]["validation"])
            for trial in parent["details"]["runs"].values():
                sources.add(trial["data"])
                sources.update(trial["artifacts"])
    files = {Path(name.replace("\\", "/")) for name in sources}
    for field in ("path", "script"):
        files.discard(Path(record["payload"][field].replace("\\", "/")))
    return files


def _figure_findings(ws, records, targets, answers):
    allowed = {"pdf_and_png": (".pdf", ".png"), "png_only": (".png",),
               "svg_and_pdf": (".svg", ".pdf")}.get(answers.get("figure_format"), gates._FORMAL_RENDERED_EXTS)
    covered = set()
    for key, record in records.items():
        if record["kind"] != "figure":
            continue
        payload = record["payload"]
        path = Path(payload["path"].replace("\\", "/"))
        if path.parent != Path("figures") or path.stem not in targets or path.suffix.lower() not in allowed:
            continue
        stem = path.stem
        covered.add(stem)
        choice = targets[stem]
        missing = [k for k in ("purpose", "paper_location") if k in choice and choice[k] != payload[k].strip()]
        sources = _figure_sources(record, records)
        # Free text and external reference descriptions are not local file names.
        source = choice.get("data_source", "").replace("\\", "/")
        ref = Path(source)
        is_local = (source and ":" not in source and not PureWindowsPath(source).anchor
                    and ".." not in ref.parts and (ref.suffix or "/" in source or (ws / ref).is_file()))
        if is_local and len(ref.parts) == 1 and not (ws / ref).exists():
            candidates = [item for item in sources if item.name == ref.name]
            if len(candidates) == 1:
                ref = candidates[0]
        if not sources or (is_local and ref not in sources):
            missing.append("data_source")
        if missing:
            yield {"code": "figure_plan_mismatch", "figure": stem, "id": key, "fields": missing}
    for stem in sorted(targets.keys() - covered):
        yield {"code": "missing_figure_evidence", "figure": stem}


def _simulation_audit(ws, answers, records):
    """Bind requested platform tests to checked runs, including archived logs."""
    mode = answers.get("simulation_mode")
    report = {"mode": mode, "logs": [], "findings": [], "verified": [],
              "origin_review": [], "scope": "归档核对只比对日志。正式验证须复核回执，离线程序无法认证平台身份。"}
    if mode not in ("official", "archived", "official_live", "local_surrogate"):
        return report
    surrogate = mode == "local_surrogate"
    if surrogate:
        from .simulation import scope_text
        report["scope"] = scope_text(answers)
    planned = {q for q, row in answers.get("subproblem_plans", {}).items()
               if row.get("validation") == "simulation"}
    scope = answers.get("problem_scope", "all")
    requested = {experiments._norm_sub(s) for s in scope.split(",")} if scope != "all" else set()
    decisions_path = local(ws, ".mh/decisions.json", internal=True)
    decisions = read_json(decisions_path).get("decisions", []) if decisions_path.is_file() else []
    logs, verified = set(), set()
    for key, record in records.items():
        if record.get("kind") != "verification":
            continue
        info = record["details"]
        if info.get("kind") != "simulation" or info.get("source") != ("surrogate" if surrogate else "official") or not info.get("ok"):
            continue
        if mode in ("official_live","local_surrogate") and info.get("simulation_mode") != mode:
            continue
        sub = info["subproblem"]
        if (planned and sub not in planned) or (requested and sub not in requested):
            continue
        names = info.get("log_files", [])
        if not names:
            continue
        logs.update(names)
        if (mode in ("official","official_live") or info.get("log_review") != "matched" or
                info.get("matched_episodes", 0) != info.get("n") or not info.get("n")):
            # Tie any manual review to the exact verification record and log contents.
            decision = "protocol." + record["digest"][:32]
            if not any(d.get("id") == decision and d.get("status") == "decided"
                       and d.get("chosen") == "verified" and d.get("actor") == "user"
                       and str(d.get("rationale") or "").strip() for d in decisions):
                report["findings"].append(dict(code="manual_log_review", subproblem=sub, id=key,
                    decision_id=decision, manual_logs=info.get("manual_logs") or names,
                    message="请用户独立核对平台身份、提交批次、原始记录和成功失败回执。确认后用指定 decision_id 登记 verified 及复核依据。"))
                continue
            report["origin_review"].append(key)
        verified.add(sub)
    report.update(logs=sorted(logs), verified=sorted(verified))
    if planned - verified or not verified:
        report["findings"].append(dict(code="missing_surrogate_records" if surrogate else "missing_official_simulation",
            subproblems=sorted(planned - verified),
            message="请提供代理试验的原始记录与适用范围。" if surrogate else "缺少有效的正式平台验证及原始日志。使用 evidence verify 的 inputs 绑定日志。平台不可用时记录未完成范围，不能以本地或代理结果代替。"))
    return report


def _validation_findings(ws, answers, records, validators=None):
    """Never accept a boolean 'passed' instead of the selected question-specific check."""
    from .domain_checks import KINDS
    path = local(ws, "results/validation.json")
    rows = read_json(path).get("subproblems", {}) if path.is_file() else {}
    if validators is None:
        validators = {q: plan.get("validation", answers.get("validation_plan", "cv_and_diagnostics"))
                      for q, plan in answers.get("subproblem_plans", {}).items()}
    def meaningful(value):
        return isinstance(value, str) and value.strip().casefold() not in {
            "", "-", "略", "待定", "待补充", "同上", "无", "已证", "通过", "tbd", "todo", "n/a", "ok"}
    for sub, kind in validators.items():
        row = rows.get(sub) or {}
        if not isinstance(row, dict):
            row = {}
        if kind == "adaptive":
            from .inquiry import adaptive
            if adaptive(answers,sub):
                # design.assess(final=True) validates raw evidence for this question.
                continue
            kind = "cv_and_diagnostics"
        if kind == "proof_certificate":
            from .evidence import _digest
            rec = records.get(str(row.get("certificate")), {})
            info = rec.get("details", {})
            path = local(ws, "MODEL_DESIGN.json")
            original = read_json(path).get(sub, {}) if path.is_file() else {}
            fields = [row.get(k) for k in ("bridge","proof","boundary_cases")]
            ok = (rec.get("kind") == "verification" and info.get("ok") is True
                  and info.get("kind") == kind and info.get("subproblem") == sub
                  and info.get("status") == "proved" and isinstance(info.get("statement"), dict)
                  and _digest(info["statement"]) == _digest(row.get("formal_statement"))
                  == _digest(original.get("formal_statement"))
                  and all(map(meaningful, fields)) and len({x.strip() for x in fields}) == 3)
        elif kind == "baseline_arena":
            ok = any(r["kind"] == "verification" and info.get("kind") == kind
                     and info.get("subproblem") == sub and info.get("ok")
                     and (info.get("task") == "knapsack" or info.get("frozen_reference"))
                     and bool(info.get("evaluation", {}).get("candidate"))
                     for r in records.values() for info in (r["details"],))
        elif kind in KINDS or kind == "model_discovery":
            source = answers.get("simulation_mode") if kind == "simulation" else None
            if source in ("archived","official_live"):
                source = "official"
            elif source == "local_surrogate":
                source = "surrogate"
            ok = any(record["kind"] == "verification" and info["kind"] == kind and
                     info["subproblem"] == sub and info["ok"] and
                     (source not in ("official", "local", "surrogate") or info["source"] == source)
                     for record in records.values() for info in (record["details"],))
        elif kind == "proof":
            ok = meaningful(row.get("proof"))
            if proof_only(answers) or answers.get("model_depth"):
                ok = (ok and meaningful(row.get("boundary_cases"))
                      and row["proof"].strip() != row["boundary_cases"].strip())
        else:
            keys = {"comprehensive": ("diagnostics", "cv", "uncertainty", "ablation"),
                    "mechanistic_conservation": ("residual", "conservation", "boundary", "units")
                    }.get(kind, ("diagnostics", "cv"))
            row = _aliases(row, {"cv":("cross_validation","rolling_origin","spatial_holdout","temporal_holdout"),
                                 "diagnostics":("diagnostic_checks",)})
            ok = _quantitative(row) and all(_finite(row.get(k)) or meaningful(row.get(k)) or
                                            (isinstance(row.get(k),(list,dict)) and _quantitative(row[k])) for k in keys)
        if not ok:
            yield {"code": "missing_validation", "subproblem": sub, "kind": kind}


def _proof_findings(records):
    reports = {key: row for key, row in records.items() if row.get("kind") == "report"}
    proofs = {key for key, row in reports.items() if "RESULTS.md" in row["files"]}
    if not any("results/validation.json" in row["files"] and proofs.intersection(row["parents"])
               for row in reports.values()):
        yield {"code": "missing_proof_review",
               "message": "请以两条 report 证据关联 RESULTS.md 与其独立复核报告 results/validation.json。"}


def audit_evidence(ws, spec):
    """Read-only delivery checks for both workflow audit and the final delivery task."""
    from . import evidence
    try:
        ws = Path(ws).resolve(strict=True)
        answers = spec["intake"]
        scope = answers.get("deliverables", [])
        targets = answers.get("figures") or {name: {} for name in answers.get("variant_targets", [])}
        subjects = _comparison_subjects(ws, answers)
        from . import source_audit
        adaptive = source_audit.active(answers)
        require = ["comparison"] if subjects or (not adaptive and not answers.get("subproblem_plans")) else []
        if proof_only(answers):
            require.append("report")
        elif "paper" in scope:
            require.append("claim")
        if "figures" in scope or targets:
            require.append("figure")
        store = local(ws, ".mh/evidence.json", internal=True)
        before = fingerprint(store) if store.is_file() else None
        result = evidence.run(ws, "audit", {"require": require, "review": "paper" in scope})
        if "checked" not in result and "paper" in scope:
            # A missing or unreadable manuscript must not hide stale upstream evidence.
            review_error = result["error"]
            result = evidence.run(ws, "audit", {"require": require})
            result["findings"].append({"code": "review_unavailable", "error": review_error})
        if "checked" not in result:
            return result
        rows = evidence._store(ws)
        if before != (fingerprint(store) if store.is_file() else None):
            raise ValueError("核对期间证据记录已更新，请重新运行检查。")
        stale = set(result["stale"])
        valid = {k: rows[k] for k in result["checked"] if k not in stale}
        plans = answers.get("subproblem_plans", {})
        compared = set()
        for record in valid.values():
            if record["kind"] != "comparison":
                continue
            details = record["details"]
            if plans.get(details["subproblem"], {}).get("baseline", answers.get("baseline_strategy")) == "multi_candidate_arena":
                methods = {r["method"] for r in details["runs"].values()
                           if r["role"] in experiments._ALTERNATIVE_ROLES and r.get("constraints_ok") is True}
                if len(methods) < 2:
                    continue
            compared.add(details["subproblem"])
        for sub in sorted(subjects - compared):
            result["findings"].append({"code": "missing_comparison", "subproblem": sub,
                                       "strategy": plans.get(sub, {}).get("baseline", answers.get("baseline_strategy", "strict_arena"))})
        result["findings"].extend(_figure_findings(ws, valid, targets, answers))
        if "figures" in scope or targets:
            from .figure_research import check_workspace
            review = check_workspace(ws)
            result["figure_review"] = review
            result["findings"].extend(dict(code="figure_research",error=e) for e in review["errors"])
        if proof_only(answers):
            result["findings"].extend(_proof_findings(valid))
        if plans:
            result["findings"].extend(_validation_findings(ws, answers, valid))
        from . import research, submission
        simulation = _simulation_audit(ws, answers, valid)
        result["simulation"] = simulation
        result["findings"].extend(simulation["findings"])
        if "paper" in scope and answers.get("simulation_mode") in ("official_live","local_surrogate"):
            from .simulation import scope_findings
            result["findings"].extend(scope_findings(ws,answers,compiled=True))
        scripts = set()
        if "code" in scope or (spec.get("official_rules") or {}).get("require_source_code_in_appendix"):
            for record in valid.values():
                if record["kind"] == "comparison":
                    scripts.update(trial["code"] for trial in record["details"]["runs"].values())
                elif record["kind"] in ("figure", "table", "clean"):
                    scripts.add(record["payload"]["script"])
            if adaptive:
                # Non-comparative work can have solver and verifier programs as well.
                for row in read_json(local(ws,"MODEL_DESIGN.json")).values():
                    for check in row.get("checks",{}).values():
                        scripts.update(check[k] for k in ("solver","independent") if check.get(k))
                for record in valid.values():
                    if record["kind"] == "verification":
                        scripts.update(k for k in record["files"] if k.startswith("code/") and
                                       Path(k).suffix.lower() in (".py",".jl",".r",".m",".cpp",".ipynb"))
        if answers.get("plot_bridge","python_only") != "python_only":
            from . import plot_bridge
            try:
                result["plot_bridge"] = plot_bridge.verify(ws,answers,targets)
            except (ValueError,OSError,TypeError,KeyError) as exc:
                result["findings"].append({"code":"plot_bridge","error":str(exc)})
        result["findings"].extend(submission.audit_outputs(ws, spec, logs=simulation["logs"], scripts=scripts))
        quality = research.audit(ws, spec=spec)
        if adaptive:
            from . import design
            verdict = design.assess(ws,spec,{"final":True})
            result["research_complete"] = verdict.get("research_complete",False)
            result["research_decisions"] = verdict.get("decisions",{})
            if "data_source" in answers and answers["data_source"] != "none":
                result["sources"] = source_audit.check_design(ws,answers)
                if result["sources"]["unresolved"]:
                    result["research_complete"] = False
            source_audit.parameters(ws)
            if not verdict["ok"]:
                result["findings"].extend(i for i in verdict["findings"] if i["severity"]=="error")
        from . import parameter_contract
        if answers.get("execution_rhythm")=="subproblem_co_research":
            parameter_contract.sources(ws)
        if constants:=parameter_contract.check(ws,code=True):
            result["parameters"]=constants
        result["quality"] = quality
        result["findings"].extend(f for f in quality["findings"] if f["severity"] == "error")
        result.update(ok=not result["findings"], required_subproblems=sorted(subjects),
                      required_figures=sorted(targets))
        if not result["ok"]:
            result.setdefault("error", "请按已确认的子问题与逐图计划补齐交付证据。")
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, RecursionError,
            RuntimeError, zipfile.BadZipFile) as exc:
        return {"ok": False, "error": str(exc), "findings": [{"code": "invalid_input", "error": str(exc)}]}


def check_evidence(ws, spec):
    result = audit_evidence(ws, spec)
    if not result["ok"]:
        raise ValueError(f"交付证据缺失或过期 {result.get('findings', [])[:4]}")
    return {"count": result["count"], "valid_kinds": result["valid_kinds"]}


def verify(ws: Path, spec: dict, task: dict, files: list[str]) -> dict:
    """Run kit-owned checks. A caller cannot supply their own gate result."""
    a = spec["intake"]
    key, stage = task["id"], task["stage"]
    checked = {}
    for name in files:
        path = local(ws, name)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"缺少非空产物 {name}。")
        if not name.startswith(("data/", "user_data/")):
            _check_file(path)
    from . import co_research
    if key.startswith(co_research.PREFIXES):
        checked["investigation"] = co_research.verify(ws,task,a)
    elif key == "analysis":
        doc = local(ws, "SUBPROBLEM_DAG.json")
        if doc.is_file():
            checked["dag"] = subproblems(read_json(doc), a.get("problem_scope", "all"))
        if a.get("execution_rhythm") == "subproblem_co_research":
            if not doc.is_file():
                raise ValueError("逐问共创须提供 SUBPROBLEM_DAG.json 并标明题号间依赖。")
            checked["dag"] = {co_research.question(k):[co_research.question(p) for p in v] for k,v in checked["dag"].items()}
            if len(checked["dag"]) != len(read_json(doc)["subproblems"]):
                raise ValueError("规范化后存在重复题号。")
    elif key == "data":
        from . import source_audit
        if source_audit.active(a):
            checked["sources"] = source_audit.audit(ws,a)
    elif key == "modeling":
        if a.get("prior_strategy") in ("scout","matrix"):
            from .precedents import check
            checked["precedents"]=check(ws,a)
        from . import source_audit
        if source_audit.active(a):
            source_audit.parameters(ws)
            if a.get("data_source","none") != "none":
                source_audit.check_design(ws,a)
    elif key.startswith("solve."):
        data = read_json(local(ws, task["outputs"][0]))
        if proof_only(a):
            if any(not isinstance(data.get(k), str) or not data[k].strip() for k in ("statement", "proof")):
                raise ValueError("纯证明题需给出命题 statement 和推导 proof。")
        elif not _quantitative(data) and not data.get("exemption"):
            raise ValueError("子问题结果缺少量化证据或理论豁免说明。")
    elif key == "validation":
        validation = read_json(local(ws, "results/validation.json"))
        validators = task.get("settings", {}).get("validators")
        if validators or a.get("simulation_mode") in ("official", "archived", "official_live", "local_surrogate"):
            from . import evidence
            records = evidence._store(ws)
            kinds = {"verification", "report"} if proof_only(a) else {"verification"}
            targets = [k for k, row in records.items() if row["kind"] in kinds]
            review = evidence._audit(ws, records, targets, [])
            valid = {k: records[k] for k in review["checked"] if k not in review["stale"]}
            missing = list(_validation_findings(ws, a, valid, validators))
            if proof_only(a):
                missing.extend(_proof_findings(valid))
            simulation = _simulation_audit(ws, a, valid)
            missing.extend(simulation["findings"])
            if missing:
                raise ValueError(f"分问验证缺失或无效 {missing}")
            checked["validators"] = validators
            if simulation["logs"]:
                checked["simulation"] = simulation
        from . import design, source_audit
        if source_audit.active(a):
            assessment = design.assess(ws,spec,{"final":True})
            if not assessment["ok"]:
                raise ValueError(f"核对冻结方案与分问证据 {assessment['findings']}")
            checked["research"] = assessment["decisions"]
        validation = _aliases(validation, {"cv":("cross_validation","rolling_origin","spatial_holdout","temporal_holdout"),
                                           "diagnostics":("diagnostic_checks",)})
        if a.get("research_protocol") != "adaptive" and not validators and task["required_keys"] and (any(not validation.get(k) and not _finite(validation.get(k)) for k in task["required_keys"]) or not _quantitative(validation)):
            raise ValueError(task["acceptance"])
    elif key == "independent_review":
        from .review_packet import current
        checked["independent_review"]=current(ws)
        if checked["independent_review"]["disputed"]:
            raise ValueError("摘要仍有未获支持的主张。查看冻结回执，修改稿件并重新独立审阅。")
    elif key == "sensitivity":
        global_mode = a.get("sensitivity_mode") == "global_sobol_mc" or any(
            plan.get("sensitivity") == "global_sobol_mc" for plan in a.get("subproblem_plans", {}).values())
        checked["sensitivity"] = _sensitivity(ws, global_mode, strict=True)
    elif key == "code":
        runs = experiments.list_experiments(ws)["items"]
        from . import source_audit
        if (not runs and (not source_audit.active(a) or _comparison_subjects(ws,a))) or any(
                not _quantitative(run.get("metrics")) for run in runs):
            raise ValueError("缺少含数值指标的实验记录。")
        plans = a.get("subproblem_plans", {})
        if a.get("baseline_strategy") == "multi_candidate_arena" or plans:
            for sub in sorted(_comparison_subjects(ws, a)):
                if plans.get(sub, {}).get("baseline", a.get("baseline_strategy")) != "multi_candidate_arena":
                    continue
                methods = {r["method_id"] for r in runs if experiments._norm_sub(r["subproblem"]) == sub
                           and r.get("model_role") in experiments._ALTERNATIVE_ROLES
                           and r.get("constraints_ok") is True}
                if len(methods) < 2:
                    raise ValueError(f"{sub} 多方案对比需要至少两种满足约束的候选方法。")
    if stage:
        for path in ("PROGRESS.md", ".mh/progress.json", ".mh/events.jsonl", "MODEL_RISK_PROBE.json"):
            local(ws, path, internal=True)
        if local(ws, "DELIVERABLES.json").is_file() and stage == "compile":
            _deliverables(ws)
        result = gates.run_gate(stage, ws)
        if not result.get("passed"):
            failures = [c["name"] for c in result.get("checks", []) if c["status"] == "fail"]
            raise ValueError(f"阶段 {stage} 未通过检查 {failures}。查看 mma gate {stage}。")
        statuses = {c["name"]: c["status"] for c in result["checks"]}
        checked["gate"] = {"stage": stage, "summary": result["summary"], "checks": statuses}
        if stage == "compile" and a.get("compile_mode") == "compile_and_compliance":
            if any(statuses.get(k) != "pass" for k in ("contest_preset_compliance", "delivery_audit")):
                raise ValueError("编译后必须通过赛制检查和交付审核。")
        if a.get("impact_audit") == "continuous_strict" or stage in ("code", "figures", "writing", "compile"):
            # A copied template has no obligation to cite figures until the manuscript exists.
            modes = ("consistency", "snapshot") if stage in ("writing", "compile") else ("snapshot",)
            checked["impact"] = [_impact(ws, mode) for mode in modes]
    if key == "delivery":
        checked["evidence"] = check_evidence(ws, spec)
        if "paper" in a.get("deliverables", ["paper"]):
            if not local(ws, "CLAIM_TRACE.md").is_file():
                raise ValueError("论文缺少 CLAIM_TRACE.md，需重新审查结果来源。")
            result = gates._run_script_check("claim_trace_check", paths.VENDOR_SCRIPTS_DIR / "claim_trace_check.py", ["."], ws,
                                             advisory=False, skip_codes=(2,))
            if result["status"] == "fail":
                raise ValueError("论文数值的来源已过期，需复核声明及对应结果。")
            checked["claim_trace"] = result["status"]
        if a.get("claim_trace") == "strict_plus_deliverables_audit":
            result = gates._run_script_check("delivery_audit", paths.VENDOR_SCRIPTS_DIR / "delivery_audit.py", [], ws)
            if result["status"] != "pass":
                raise ValueError(f"交付真实性核对未通过 {result}")
            checked["delivery_audit"] = "pass"
        if a.get("qa_gate_mode") == "strict_plus_eval_judge":
            judge = eval_judge.evaluate_workspace(ws)
            if not judge.get("ok") or not _finite(judge.get("total_score")):
                raise ValueError("终审评分未成功完成。")
            checked["judge"] = judge
    return checked
