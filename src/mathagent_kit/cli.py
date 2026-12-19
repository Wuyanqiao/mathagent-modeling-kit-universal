"""Unified `mma` CLI for MathAgent Modeling Kit."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import evidence, execution, interfaces, registry, visual
from . import __version__, ai_refine, assets, config, decisions, eval_judge, experiments, figure_variants, gallery, gates, intake, installer, mechanism_overlay, modeling_kb, paths, pptx_export, progress, reviewer, runtime, setup_all, workspace


from contextvars import ContextVar
from contextlib import redirect_stdout

_json_stream = ContextVar("json_stream",default=None)


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),file=_json_stream.get() or sys.stdout)


def _load_json_object_file(path_str: str, *, label: str = "JSON file") -> tuple[dict[str, Any] | None, str | None]:
    """Read and validate a UTF-8 (with optional BOM) JSON object file or '-' stdin."""
    raw_path = (path_str or "").strip()
    if not raw_path:
        return None, f"{label} path is empty."
    if raw_path == "-":
        try:
            text = sys.stdin.read()
        except OSError as exc:
            return None, f"Failed to read {label} from stdin: {exc}"
        source_desc = "stdin"
    else:
        p = Path(raw_path).expanduser()
        if not p.exists():
            return None, f"{label} not found: {p}"
        if not p.is_file():
            return None, f"{label} is not a file: {p}"
        try:
            text = p.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            return None, f"Failed to read {label} '{p}': {exc}"
        source_desc = str(p)

    if not text.strip():
        return None, f"{label} is empty: {source_desc}"
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON in {label} '{source_desc}': {exc.msg} (line {exc.lineno}, col {exc.colno})"
    if not isinstance(data, dict):
        return None, f"{label} must contain a JSON object, got {type(data).__name__}: {source_desc}"
    return data, None


def _format_intake_checklist(intake_doc: dict[str, Any]) -> str:
    """Render a readable, grouped startup intake checklist with all choices and confirmation guidance."""
    def _fmt_val(val: Any) -> str:
        if isinstance(val, (bool, list, dict, int, float)):
            return json.dumps(val, ensure_ascii=False)
        return str(val)

    lines: list[str] = []
    ready = bool(intake_doc.get("ready"))
    confirmed = bool(intake_doc.get("confirmed"))
    use_defaults = bool(intake_doc.get("use_defaults"))
    lines.append(
        f"Startup Intake Checklist (ready={'yes' if ready else 'no'}, "
        f"confirmed={'yes' if confirmed else 'no'}, use_defaults={'yes' if use_defaults else 'no'})"
    )

    if intake_doc.get("summary"):
        lines.append(f"  Summary  : {intake_doc['summary']}")

    confirmation = intake_doc.get("confirmation", {})
    lines.append("本轮先确认 " + ("、".join(confirmation.get("ask_next", [])) or "请查看校验结果"))
    for notice in confirmation.get("preflight", {}).get("notices", []):
        lines.append("  " + notice)
    core_fields = intake_doc.get("core_required_fields") or []
    if core_fields:
        lines.append(
            "  Core Req : "
            + ", ".join(str(x) for x in core_fields)
            + " (always required even when use_defaults=true)"
        )

    supplied = [str(x) for x in (intake_doc.get("supplied") or [])]
    defaulted = [str(x) for x in (intake_doc.get("defaulted") or [])]
    if supplied:
        lines.append("  Supplied : " + ", ".join(supplied))
    if defaulted:
        lines.append("  Defaulted: " + ", ".join(defaulted))

    missing = intake_doc.get("missing") or []
    if missing:
        lines.append("  Missing  : " + ", ".join(str(x) for x in missing))

    errors = intake_doc.get("errors") or []
    if errors:
        lines.append("  Errors   :")
        for err in errors:
            if isinstance(err, dict):
                fld = err.get("field") or err.get("key") or ""
                code = err.get("code") or ""
                msg = err.get("message") or err.get("error") or json.dumps(err, ensure_ascii=False)
                code_s = f" [{code}]" if code else ""
                prefix = f"{fld}{code_s}: " if fld else ""
                lines.append(f"    - {prefix}{msg}")
            else:
                lines.append(f"    - {err}")

    answers = intake_doc.get("answers") if isinstance(intake_doc.get("answers"), dict) else {}
    supplied_set = set(supplied)
    defaulted_set = set(defaulted)
    questions = intake_doc.get("questions") or []

    def _render_question(idx: int, q: Any) -> None:
        if not isinstance(q, dict):
            lines.append(f"  {idx}. {q}")
            return
        key = str(q.get("key") or q.get("id") or q.get("field") or f"item_{idx}")
        label = str(q.get("label") or q.get("title") or "").strip()
        prompt = str(q.get("prompt") or q.get("question") or "").strip()
        req_when = str(q.get("required_when") or "").strip()
        if q.get("required"):
            req_tag = " [required]"
        elif req_when:
            req_tag = f" [required when {req_when}]"
        else:
            req_tag = ""
        status = str(q.get("status") or "").strip()
        status_tag = f" [{status}]" if status else ""

        heading = label or prompt or key
        lines.append(f"  {idx}. [{key}]{req_tag}{status_tag} {heading}")
        if prompt and prompt != heading:
            lines.append(f"     {prompt}")

        raw_choices = q.get("choices") or q.get("options") or q.get("enum") or []
        choice_labels = q.get("choice_labels") if isinstance(q.get("choice_labels"), dict) else {}
        if raw_choices:
            choice_entries: list[tuple[str, str]] = []
            for c in raw_choices:
                if isinstance(c, dict):
                    val = c.get("value") if c.get("value") is not None else c.get("id", "")
                    val_s = json.dumps(val, ensure_ascii=False) if isinstance(val, bool) else str(val)
                    lbl = str(c.get("label") or c.get("name") or "").strip()
                else:
                    val_s = json.dumps(c, ensure_ascii=False) if isinstance(c, bool) else str(c)
                    lbl = str(choice_labels.get(val_s) or choice_labels.get(str(c)) or "").strip()
                choice_entries.append((val_s, lbl))

            has_labels = any(lbl and lbl != val_s for val_s, lbl in choice_entries)
            if has_labels or len(choice_entries) > 4:
                lines.append(f"     Choices ({len(choice_entries)}):")
                for val_s, lbl in choice_entries:
                    if lbl and lbl != val_s:
                        lines.append(f"       - {val_s}: {lbl}")
                    else:
                        lines.append(f"       - {val_s}")
            else:
                lines.append("     Choices: " + ", ".join(val_s for val_s, _ in choice_entries))

            if key == "figure_palette":
                lines.append("     CNS Shorthands: " + ", ".join(intake.CNS_PALETTE_SHORTHANDS))
        elif choice_labels:
            lines.append("     Accepted / Examples:")
            for val_k, lbl in choice_labels.items():
                lines.append(f"       - {val_k}: {lbl}")

        if "default" in q and q["default"] not in (None, ""):
            lines.append(f"     Default: {_fmt_val(q['default'])}")
        elif q.get("required_without_default") and q.get("required"):
            lines.append("     Default: (none — must be provided explicitly)")

        cur_val = q.get("value") if "value" in q else answers.get(key)
        if cur_val is not None and cur_val != "" and (cur_val != [] or key in supplied_set or key in defaulted_set):
            lines.append(f"     Current: {_fmt_val(cur_val)}")

        for dim, values in q.get("dimensions", {}).items():
            lines.append(f"     {gallery.DIMENSIONS[dim][0]} ({dim})  {' / '.join(values)}")
        if q.get("notes"):
            lines.append(f"     Note   : {q['notes']}")

    if questions:
        groups = [g for g in (intake_doc.get("groups") or []) if isinstance(g, dict)]
        q_by_key: dict[str, dict[str, Any]] = {}
        for q in questions:
            if isinstance(q, dict):
                qk = q.get("key") or q.get("id") or q.get("field")
                if qk is not None:
                    q_by_key[str(qk)] = q

        idx_counter = 0
        if groups:
            rendered_keys: set[str] = set()
            for grp in groups:
                g_title = str(grp.get("title") or grp.get("id") or "Group")
                g_desc = str(grp.get("description") or "").strip()
                g_keys = [str(k) for k in (grp.get("question_keys") or [])]
                if not g_keys and grp.get("id"):
                    gid = str(grp["id"])
                    g_keys = [
                        str(q.get("key"))
                        for q in questions
                        if isinstance(q, dict) and str(q.get("group") or "") == gid and q.get("key")
                    ]
                grp_questions = [q_by_key[k] for k in g_keys if k in q_by_key and k not in rendered_keys]
                if not grp_questions:
                    continue
                lines.append("")
                lines.append(f"== {g_title} ==")
                if g_desc:
                    lines.append(f"  {g_desc}")
                for q in grp_questions:
                    idx_counter += 1
                    rendered_keys.add(str(q.get("key") or q.get("id") or q.get("field")))
                    _render_question(idx_counter, q)

            leftover = [
                q for q in questions
                if not isinstance(q, dict) or str(q.get("key") or q.get("id") or q.get("field") or "") not in rendered_keys
            ]
            if leftover:
                lines.append("")
                lines.append("== Additional Questions ==")
                for q in leftover:
                    idx_counter += 1
                    _render_question(idx_counter, q)
        else:
            lines.append("")
            lines.append("== Questions ==")
            for q in questions:
                idx_counter += 1
                _render_question(idx_counter, q)

    lines.append("")
    lines.append("== Confirmation & Next Step ==")
    next_step = str(
        intake_doc.get("next_action")
        or 'Confirm all answers with the user, set "confirmed": true ONLY after explicit confirmation, '
        "and run `mma init <workspace> --intake <intake.json>`."
    )
    lines.append(f"  Next Step: {next_step}")
    lines.append("  Confirmation Guide:")
    lines.append(
        "    1. Supply all core required fields explicitly: preset, title, problem_scope ('all' or e.g. '1,2'), "
        "and data_source (local path, or 'pasted' / 'none' / 'workspace_data')."
    )
    lines.append(
        "    2. Provide template_path for custom templates. When figure_variants > 1, "
        "specify suffix-free figure stems in variant_targets (e.g. [\"fig_q1_result\"])."
    )
    lines.append(
        '    3. Either answer every remaining option explicitly and set "confirmed": true, OR after reviewing the shown '
        'recommended defaults above, explicitly set both "use_defaults": true and "confirmed": true.'
    )
    lines.append(
        '    4. Set "confirmed": true ONLY after explicit user confirmation (partial replies never apply silent defaults; '
        "never put API keys/secrets in intake — manage optional credentials separately via `mma config list`)."
    )
    lines.append(
        "    5. Validate with `mma intake --answers <intake.json>`, then initialize with "
        "`mma init <workspace> --intake <intake.json>`."
    )
    receipt = intake_doc.get("confirmation", {})
    if receipt.get("ask_next"):
        lines.append("本轮先确认  " + "、".join(receipt["ask_next"]))
    for message in receipt.get("visual_warnings", []) + receipt.get("deferred_decisions", []):
        lines.append(f"- {message}")
    return "\n".join(lines)


def _cmd_doctor(args: argparse.Namespace) -> int:
    rep = runtime.doctor_report()
    if args.json:
        _print_json(rep)
        return 0
    print(f"MathAgent Modeling Kit v{__version__}")
    print(f"  Kit Root       : {rep['kit_root']}")
    print(f"  Config File    : {rep['config_file']} ({'found' if rep['config_exists'] else 'not created yet'})")
    print(f"  Host Python    : {rep['host_python']['version']} ({rep['host_python']['executable']})")
    print(f"  Runtime Dir    : {rep['runtime_dir'] or '(not mounted)'}")
    print(f"  Runtime Python : {rep['runtime_python'] or '(not mounted)'}")
    print("\nBinaries:")
    for k, v in rep["binaries"].items():
        print(f"  {k:10s}: {v or 'MISSING'}")
    if rep.get("capabilities"):
        print("\nCore Capabilities:")
        caps = rep["capabilities"]
        we = caps.get("word_math_engine", {})
        print(f"  {'word_math_engine':18s}: {'READY' if we.get('ready') else 'MISSING'} ({we.get('node') or 'no node'})")
        hr = caps.get("html_pdf_renderer", {})
        print(f"  {'html_pdf_renderer':18s}: {'READY' if hr.get('ready') else 'MISSING'} ({hr.get('backend')}: {hr.get('binary') or '-'})")
        pe = caps.get("pptx_exporter", {})
        if pe:
            print(f"  {'pptx_exporter':18s}: {'READY' if pe.get('ready') else 'MISSING'} (python-pptx={'OK' if pe.get('python_pptx') else 'MISSING'}, dom={pe.get('html_backend') or '-'})")
        de = caps.get("drawio_exporter", {})
        print(f"  {'drawio_exporter':18s}: {'READY' if de.get('ready') else 'MISSING'}")
        lc = caps.get("latex_compiler", {})
        print(f"  {'latex_compiler':18s}: {'READY' if lc.get('ready') else 'MISSING'}")
    print("\nActive Scientific Python Packages:")
    active_pkgs = rep.get("active_packages") or rep["host_packages"]
    have = [k for k, ok in active_pkgs.items() if ok]
    miss = [k for k, ok in active_pkgs.items() if not ok]
    print(f"  Compute Python : {rep.get('active_compute_python', rep['host_python']['executable'])}")
    print(f"  Installed      : {', '.join(have) or '(none)'}")
    print(f"  Missing        : {', '.join(miss) or '(none)'}")
    print("\nAssets:")
    for k, info in rep["assets"].items():
        print(f"  {k:22s}: {'OK' if info['exists'] else 'MISSING'}")
    print("\nOptional AI Roles:")
    for role, info in rep["ai_roles"].items():
        st = f"configured ({info['model']} @ {info['base_url']})" if info["configured"] else "unconfigured (offline tools unaffected)"
        print(f"  {role:10s}: {st}")
    if rep["recommendations"]:
        print("\nRecommendations:")
        for rec in rep["recommendations"]:
            print(f"  - {rec}")
    return 0


def _cmd_runtime_extract(args: argparse.Namespace) -> int:
    zp = Path(args.zip).expanduser().resolve() if args.zip else paths.find_portable_zip()
    if not zp or not zp.is_file():
        print("Error: portable zip not found. Pass --zip <path/to/mathagent-runtime-portable.zip>", file=sys.stderr)
        return 1
    comps = [c.strip() for c in args.components.split(",") if c.strip()]
    dest = Path(args.dest).expanduser().resolve() if args.dest else None
    res = runtime.extract_runtime_from_zip(zp, comps, dest_root=dest)
    _print_json(res)
    return 0


def _cmd_config(args: argparse.Namespace) -> int:
    if args.cfg_action == "list":
        cat = config.credential_catalog()
        if args.json:
            _print_json(cat)
            return 0
        print(f"MathAgent 可选账号密码本 ({cat['config_file']})")
        print(f"  {cat['summary']}\n")
        for it in cat["credentials"]:
            status = (
                f"已配置 ({it['model'] or 'key'} @ {it['base_url'] or 'default'} | key={it['api_key_masked']})"
                if it["configured"]
                else ("已显式跳过 (enabled=false)" if not it["enabled"] else "未填写（跳过，自动走离线/免费兜底）")
            )
            proto = f" | protocol={it['protocol']}" if it.get("protocol") else ""
            print(f"  [{it['section']:8s}] {it['title']}{proto}")
            print(f"             状态: {status}")
            print(f"             跳过兜底: {it['fallback_when_skipped']}")
        return 0
    if args.cfg_action == "disable":
        res = config.save_credential_section(args.section, {"enabled": False})
        if args.json:
            _print_json(res)
        else:
            print(f"Disabled optional credential section [{args.section}] in {res.get('config_file')}")
        return 0 if res.get("ok") else 1
    if args.cfg_action == "set":
        vals: dict[str, Any] = {"enabled": True}
        if args.base_url:
            vals["base_url"] = args.base_url
        if args.api_key:
            vals["aminer_api_key" if args.section == "scholar" else "api_key"] = args.api_key
        if args.model:
            vals["model"] = args.model
        if args.protocol:
            vals["protocol"] = args.protocol
        if args.max_attempts is not None:
            vals["max_attempts_per_figure"] = args.max_attempts
        if args.max_figures is not None:
            vals["max_figures_per_project"] = args.max_figures
        if args.min_score is not None:
            vals["min_vision_score"] = args.min_score
        res = config.save_credential_section(args.section, vals)
        if args.json:
            _print_json(res)
        else:
            print(f"Updated [{args.section}] in {res.get('config_file')}: {', '.join(res.get('updated_keys', []))}")
        return 0 if res.get("ok") else 1
    return 1


def _cmd_presets(args: argparse.Namespace) -> int:
    all_presets = workspace.get_all_presets_with_rules()
    if args.json:
        _print_json(all_presets)
        return 0
    for pid, spec in all_presets.items():
        rules = spec.get("official_rules") or {}
        lim = []
        if rules.get("total_page_limit"):
            lim.append(f"<= {rules['total_page_limit']}p")
        elif rules.get("body_page_limit"):
            lim.append(f"body<={rules['body_page_limit']}p")
        if rules.get("char_limit"):
            lim.append(f"<={rules['char_limit']}字")
        if rules.get("ai_disclosure") in ("required", "required_exempt_from_page_limit"):
            lim.append("AI声明必写")
        lim_s = f" [{', '.join(lim)}]" if lim else ""
        print(f"{pid:18s} | {spec['mode']:5s} | {spec['lang']:2s} | {spec['scene']:9s} | {spec['name']}{lim_s}")
    return 0


def _cmd_capabilities(args):
    result = interfaces.check() if args.check else registry.browse(
        args.section,query=args.query,offset=args.offset,limit=args.limit)
    if args.json or args.check or not result["ok"]:
        _print_json(result)
    else:
        print(f"{result['section']} · 共 {result['total']} 项")
        for row in result["items"]:
            print(f"{row['id']}  {row['name']}  {row.get('total',row.get('description',''))}  {row['mcp']}")
        if result["next_offset"] is not None:
            print(f"下一页请加 --offset {result['next_offset']}")
    return 0 if result["ok"] else 1


def _cmd_kb(args):
    from . import private_kb
    try:
        item=None
        if args.payload:
            item,error=_load_json_object_file(args.payload,label="private knowledge validation")
            if error:
                raise ValueError(error)
        result = private_kb.run(args.workspace, args.action, source=args.source, source_id=args.id,
                                rendered=args.rendered, entry=args.entry, pages=args.pages,
                                confirmed=args.confirmed, topic=args.topic, everything=args.all,
                                payload=item, excluded_families=args.exclude_family)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, ImportError) as exc:
        result = {"ok": False, "error":str(exc) if isinstance(exc, ValueError)
                  else f"无法读取本地资料，检查文件、路径及组件 {type(exc).__name__}"}
    _print_json(result)
    return 0 if result["ok"] else 1


def _cmd_workflow(args):
    payload = {}
    if args.payload:
        payload, error = _load_json_object_file(args.payload,label="action payload")
        if error:
            _print_json({"ok":False, "error":error})
            return 1
    if args.command == "evidence" and getattr(args,"trust_workspace",False):
        if args.action not in ("replay","export"):
            result = {"ok":False,"error":"--trust-workspace 仅用于 replay / export。"}
        else:
            from . import submission, delivery_code
            try:
                worker = submission.replay if args.action=="replay" else delivery_code.export
                result = worker(Path(args.workspace).resolve(strict=True),payload,trusted=True)
            except (ValueError, OSError, TypeError, KeyError) as exc:
                result = {"ok":False,"error":str(exc)}
    elif args.command == "figure" and getattr(args,"fig_action",None) == "studio":
        from . import studio
        result=studio.run(args.action,args.workspace,payload)
    elif args.command == "figure" and getattr(args,"fig_action",None) == "review":
        result = interfaces.project_action("evidence",args.workspace,"figure_review",payload)
    elif args.command == "figure":
        unknown = sorted(set(payload) - visual.INSPECT_SCHEMA["properties"].keys())
        result = ({"ok": False, "error": "未知检查参数 " + ", ".join(unknown)
                   + "。真实表请用 mma figure studio consult --workspace . --payload ask.json，"
                     "将 goal 和变量角色写入 brief。inspect 的输入见 mma figure inspect --help。"}
                  if unknown else visual.inspect_visual(**payload))
    else:
        result = interfaces.project_action(args.command, args.workspace, args.action, payload)
    _print_json(result)
    return 0 if result.get("ok") else 1


def _cmd_intake(args: argparse.Namespace) -> int:
    answers_data: dict[str, Any] | None = None
    if args.answers:
        answers_data, err = _load_json_object_file(args.answers, label="answers file")
        if err:
            payload = {
                "ok": False,
                "ready": False,
                "error": err,
                "intake": intake.describe_intake(None),
            }
            if args.json:
                _print_json(payload)
            else:
                print(f"Error: {err}", file=sys.stderr)
                print(_format_intake_checklist(payload["intake"]))
            return 1

    overrides = {k[7:]:v for k,v in vars(args).items() if k.startswith("answer_")}
    if overrides:
        answers_data = {**(answers_data or {}),**overrides}
    res = intake.describe_intake(answers_data)
    if args.summary:
        from .startup import conversation
        _print_json(conversation(res))
    elif args.json:
        _print_json(res)
    else:
        print(_format_intake_checklist(res))
    return 0 if res.get("ok", True) else 1


def _cmd_init(args: argparse.Namespace) -> int:
    intake_data: dict[str, Any] | None = None
    if args.intake:
        intake_data, err = _load_json_object_file(args.intake, label="intake file")
        if err:
            payload = {
                "ok": False,
                "error": err,
                "intake": intake.describe_intake(None),
            }
            if args.json:
                _print_json(payload)
            else:
                print(f"Error: {err}", file=sys.stderr)
                print(_format_intake_checklist(payload["intake"]))
            return 1

    res = workspace.init_workspace(
        Path(args.workspace),
        intake=intake_data,
        copy_utils=not args.no_utils,
    )
    if not res.get("ok"):
        if not isinstance(res.get("intake"), dict):
            res = {
                **res,
                "ok": False,
                "intake": intake.describe_intake(intake_data),
            }
        if args.json:
            _print_json(res)
        else:
            print(
                f"Error: {res.get('error') or 'Workspace initialization blocked: incomplete or unconfirmed startup intake.'}",
                file=sys.stderr,
            )
            print(_format_intake_checklist(res["intake"]))
        return 1

    if args.json:
        _print_json(res)
    else:
        spec = res.get("spec") or {}
        spec_intake = spec.get("intake") if isinstance(spec.get("intake"), dict) else {}
        fig_types = spec.get("figure_types") or spec_intake.get("figure_types") or ["auto"]
        fig_variants = spec.get("figure_variants") or spec_intake.get("figure_variants") or 1
        variant_targets = spec.get("variant_targets") or spec_intake.get("variant_targets") or []
        vt_str = f", targets={','.join(str(x) for x in variant_targets)}" if variant_targets else ""
        print(f"Initialized competition workspace: {res['workspace']}")
        print(f"  Preset    : {res['preset']} ({spec.get('name', '')})")
        print(
            f"  Mode      : {spec.get('output_mode', '')} ({spec.get('language', '')}) "
            f"| Run={spec.get('run_mode', '')} | Subagent={spec.get('subagent_mode', '')} "
            f"| Fast={bool(spec.get('fast_mode', False))} | BigData={bool(spec.get('bigdata', False))}"
        )
        print(
            f"  Figures   : style={spec.get('figure_style', '')}, diagram={spec.get('diagram_engine', '')}, "
            f"types={','.join(str(x) for x in fig_types)}, variants={fig_variants}{vt_str}"
        )
        print(f"  Template  : {res.get('template_files_copied', 0)} files copied")
        print(f"  _utils    : {res.get('utils_files_copied', 0)} helper files synced (+{res.get('html_templates_copied', 0)} HTML templates)")
        for note in res.get("gallery_migration", {}).get("guidance", []):
            print(f"  图库升级    {note}")
        if res.get("data_files_copied"):
            print(f"  Data      : {res['data_files_copied']} files copied into data/")
        if res.get("guides_created"):
            print(f"  Guides    : {', '.join(res['guides_created'])}")
    return 0


def _cmd_figure_catalog(args: argparse.Namespace) -> int:
    default_limit = 100 if args.section == "palettes" else 20
    result = gallery.browse(args.section, query=args.query, category=args.category, fit=args.fit,
                            group=args.group, palette=args.palette, engine=args.engine,
                            limit=args.limit if args.limit is not None else default_limit, offset=args.offset)
    if args.json:
        _print_json(result)
    elif not result["ok"]:
        print(result["error"], file=sys.stderr)
    else:
        print(f"{args.section}  ·  {result['total']} 项" + (f"  ·  {result['field']}" if result["field"] else ""))
        if result.get("guide_path"):
            print(f"编号对照图  {result['guide_path']}")
        if result.get("categories"):
            print("全部分类  " + " · ".join(f"{c['name']} ({c['id']}, {c['total']})" for c in result["categories"]))
        for item in result["items"]:
            detail = item.get("total") or " ".join(item.get("colors", [])) or item.get("labels") or item.get("when") or item.get("note") or " / ".join(item.get("engines", []))
            print(f"  {item['number']:>3}  {item['id']}  {item['name']}  {detail}")
            if item.get("choices"):
                print("       " + " / ".join(item["choices"]))
            if item.get("shared_example"):
                print(f"       共用基础示例 {item['shared_example']}，用实际数据适配所选细节。")
            if item.get("thumb_path"):
                print(f"       {item['thumb_path']}")
        if result["next_offset"] is not None:
            print(f"下一页沿用筛选条件，改用 --offset {result['next_offset']}")
        if args.section == "overview":
            print("展开目录用 mma figure catalog <目录名>。可加 --query 关键词、--limit 数量和 --json。")
    return 0 if result["ok"] else 1


def _cmd_recipe_search(args: argparse.Namespace) -> int:
    res = assets.search_recipes(
        " ".join(args.query),
        category=args.category or "",
        fit=args.fit or "",
        group=args.group,
        workspace=Path(args.workspace),
        limit=args.limit,
        code_only=args.code_only,
    )
    if args.json:
        _print_json(res)
        return 0 if res.get("ok", True) else 1
    if not res.get("ok", True):
        print(res.get("error", "Invalid gallery selection."), file=sys.stderr)
        return 1
    print(f"Matched {res.get('total_matched', 0)} recipes (showing {res.get('returned', 0)}):")
    for it in res.get("items", []):
        flag = "code" if it["code_available"] else "thumb-only"
        if it.get("shared_example"):
            flag += ", 共用示例 " + it["shared_example"]
        print(f"  {it['recipe']:16s} [{it['fit']:6s}] ({flag}) {it['name']} / {it['en']} — {it['when']}")
    return 0


def _cmd_recipe_get(args: argparse.Namespace) -> int:
    res = assets.get_recipe_code(args.category, args.number)
    if args.json:
        _print_json(res)
        return 0 if res.get("ok") else 1
    if not res.get("ok"):
        print(f"Error: {res.get('error')}", file=sys.stderr)
        return 1
    if res.get("example_note"):
        print(res["example_note"])
    print(res["markdown"])
    return 0


def _cmd_figure_search(args: argparse.Namespace) -> int:
    res = assets.search_figure_templates(
        " ".join(args.query),
        scene=args.scene or "",
        category=args.category or "",
        palette=args.palette,
        workspace=Path(args.workspace),
        limit=args.limit,
    )
    if args.json:
        _print_json(res)
        return 0 if res.get("ok", True) else 1
    if not res.get("ok", True):
        print(res.get("error", "Invalid gallery selection."), file=sys.stderr)
        return 1
    print(f"Matched {res.get('total_matched', 0)} diagram templates (showing {res.get('returned', 0)}):")
    for it in res.get("items", []):
        fmts = "/".join(x for x, ok in (("drawio", it["has_drawio"]), ("html", it["has_html"])) if ok)
        print(f"  {it['id']:26s} [{it['category']:10s}] ({fmts:11s}) {it['name']} — {it['use'][:65]}")
    return 0


def _cmd_figure_recommend(args: argparse.Namespace) -> int:
    ws = Path(args.workspace or ".").resolve()
    res = assets.plan_figure_pack(
        " ".join(args.query),
        task_type=args.task_type or "",
        figure_name=args.figure_name,
        discipline=args.discipline or "",
        scene=args.scene or "",
        include_contact_sheet=bool(args.contact_sheet),
        workspace=ws,
    )
    if args.json:
        _print_json(res)
        return 0 if res.get("ok") else 1
    if not res.get("ok"):
        print(res.get("error", "No compatible gallery selection."), file=sys.stderr)
        return 1
    print(
        f"Figure Recommendation [{res['detected_task_type']} | {res['detected_discipline']}] "
        f"for: {res['query'] or '(general)'}"
    )
    for warning in res.get("visual_check",{}).get("warnings",[]):
        print("  绘图提示  " + str(warning))
    if comparison := res.get("design_comparison"):
        print("  设计比较  " + comparison["instruction"])
        for item in comparison["candidates"]:
            print(f"    {item['recipe']}  {item['name']}  {item['gain']}")
            print(f"       所需数据  {item['needs']}  核对  {item['check']}  {item['caution']}".rstrip())
        for item in comparison["excluded"]:
            print(f"    排除 {item['group']}  {item['reason']}")
        print("  替代方案  " + comparison["non_graphical"])
    if plan := res.get("rendering_plan"):
        targets = ", ".join(plan.get("variant_targets") or [])
        print(f"  Chart types       : {', '.join(plan['figure_types'])}")
        print(f"  Versions per plot : {plan['figure_variants']} for {targets}, 1 elsewhere" if targets
              else "  Versions per plot : 1")
        print(f"  Diagram style     : {plan['diagram_style']}")
        for key in ("figure_style_family", "figure_style_custom", "journal_profile", "visual_profile", "figure_purposes",
                    "figure_groups", "figure_recipes", "diagram_templates", "resolved_diagram_palette",
                    "illustration_style", "reference_domain", "reference_ids"):
            if plan.get(key):
                print(f"  {key:20s} {plan[key]}")
    tb = res.get("triplet_blueprint", {})
    print(f"  Triplet Composite : {tb.get('recommended_composite_recipe') or '-'}")
    for role, desc in (tb.get("roles") or {}).items():
        print(f"    [{role:8s}] {desc}")
    print(f"  Manifest Example  : {tb.get('manifest_hint', '')}")
    pal = res.get("recommended_palette")
    if pal:
        print(f"  Data Palette      : {pal['id']} ({' '.join(pal.get('colors', [])[:5])}) -> {pal['python_usage']}")
    print("  Top Recipes:")
    for it in res.get("recipes", []):
        print(f"    - {it['recipe']:16s} {it.get('name', '')}")
    if res.get("cns_playbooks"):
        print("  CNS Multi-panel Playbooks:")
        for it in res["cns_playbooks"]:
            print(f"    - {it['id']} [{it.get('journal', '')} {it.get('year', '')} | panels={it.get('panel_count', 0)}]")
    if res.get("cns_contact_sheet"):
        print(f"  CNS Contact Sheet : {res['cns_contact_sheet']}")
    if res.get("diagram_templates"):
        print("  Diagram Templates :")
        for it in res["diagram_templates"]:
            print(f"    - {it['id']:26s} {it.get('name', '')}")
    if res.get("editable_3d_hint"):
        print(f"  3D Mechanism Hint : {res['editable_3d_hint']}")
    return 0


def _cmd_figure_get(args: argparse.Namespace) -> int:
    res = assets.get_figure_template(
        args.template_id,
        palette=args.palette,
        workspace=Path(args.workspace),
        include_source=not args.no_source,
    )
    _print_json(res)
    return 0 if res.get("ok") else 1


def _cmd_figure_list_variants(args: argparse.Namespace) -> int:
    res = figure_variants.list_variants(Path(args.workspace))
    if args.json:
        _print_json(res)
        return 0 if res.get("ok", True) else 1
    if not res.get("ok", True):
        print(f"Error: {res.get('error') or 'Failed to list figure variants'}", file=sys.stderr)
        return 1
    groups = res.get("groups") or res.get("figures") or res.get("items") or []
    if not groups:
        print("No figure variants found under figures/_variants/.")
        return 0
    for g in groups:
        if not isinstance(g, dict):
            print(f"  {g}")
            continue
        fig_name = g.get("figure") or g.get("figure_name") or g.get("name") or "?"
        variants_map = g.get("variants") or g.get("candidates") or g.get("options") or {}
        parts: list[str] = []
        if isinstance(variants_map, dict):
            def _vkey(k: Any) -> tuple[int, str]:
                s = str(k)
                return (0, f"{int(s):09d}") if s.isdigit() else (1, s)

            for idx_key in sorted(variants_map.keys(), key=_vkey):
                v = variants_map[idx_key]
                lbl = (v.get("label") if isinstance(v, dict) else "") or ""
                parts.append(f"{idx_key}:{lbl}" if lbl else str(idx_key))
        elif isinstance(variants_map, list):
            for v in variants_map:
                if isinstance(v, dict):
                    idx_key = v.get("index") or v.get("choice") or v.get("id") or "?"
                    lbl = v.get("label") or ""
                    parts.append(f"{idx_key}:{lbl}" if lbl else str(idx_key))
                else:
                    parts.append(str(v))
        sel = g.get("selected")
        sel_s = f" [selected={sel}]" if sel not in (None, "") else " [pending]"
        print(f"  {fig_name} ({', '.join(parts)}){sel_s}")
    return 0


def _cmd_figure_pick_variant(args: argparse.Namespace) -> int:
    res = figure_variants.select_variant(Path(args.workspace), args.figure_name, str(args.index).strip())
    if args.json:
        _print_json(res)
    elif res.get("ok"):
        fig = res.get("figure") or res.get("figure_name") or args.figure_name
        chosen = res.get("choice") or res.get("index") or args.index
        label = res.get("label") or ""
        label_s = f" ({label})" if label else ""
        copied = res.get("copied") or []
        print(f"Selected variant {chosen}{label_s} for {fig} -> {', '.join(copied)}")
    else:
        print(f"Error: {res.get('error')}", file=sys.stderr)
    return 0 if res.get("ok") else 1


def _cmd_impact(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    mode_map = {"snapshot": "snapshot", "check": "impact", "consistency": "consistency"}
    cli_args = [mode_map[args.impact_action], "--root", str(ws)]
    for ch in getattr(args, "changed", None) or []:
        cli_args += ["--changed", ch]
    if args.json:
        cli_args.append("--json")
    proc = runtime.run_python_script(
        paths.VENDOR_SCRIPTS_DIR / "change_impact_audit.py",
        cli_args,
        cwd=ws,
        capture=False,
    )
    return proc.returncode


def _cmd_model(args: argparse.Namespace) -> int:
    act = args.model_action
    if act == "examine":
        from . import laboratory
        if args.payload:
            data, error = _load_json_object_file(args.payload, label="kind, inputs and optional claim")
            res = {"ok":False,"error":error} if error else laboratory.examine(data)
        else:
            try:
                res = laboratory.catalog(args.function)
                if not args.function:
                    res["examples"] = {k: {"kind":k,"inputs":v} for k,v in laboratory.examples().items()}
            except (ValueError, ImportError) as exc:
                res = {"ok":False,"error":str(exc)}
        _print_json(res)
        return 0 if res["ok"] else 1
    if act == "triage":
        from . import triage
        payload,error=_load_json_object_file(args.payload,label="goal, team and topics")
        res=triage.compare(payload) if not error else {"ok":False,"error":error}
        if args.json or not res["ok"]:
            _print_json(res)
        else:
            print(res["table"])
            for row in res["rows"]:
                print(" · ".join([row["id"],*row["blocked"],*row["questions"]]))
            print(res["scope"])
        return 0 if res["ok"] else 1
    if act == "catalog":
        res = modeling_kb.get_modeling_catalog(domain=args.domain or "")
        if args.json:
            _print_json(res)
            return 0 if res.get("ok") else 1
        print(res.get("catalog_markdown", ""))
        print(f"(methods={res.get('method_count', 0)}, algorithms={res.get('algorithm_count', 0)}, ~{res.get('approx_tokens', 0)} tokens)")
        return 0 if res.get("ok") else 1

    profile=None
    if act in ("search","recommend") and getattr(args,"profile",None):
        profile,error=_load_json_object_file(args.profile,label="data profile with optional conditions")
        if error:
            _print_json({"ok":False,"error":error})
            return 1
    if act == "search":
        res = modeling_kb.search_modeling_methods(
            " ".join(args.query),
            domain=args.domain or "",
            task_family=args.task_family or "",
            decision_type=args.decision_type or "",
            objective_count=args.objective_count or "",
            uncertainty_mode=args.uncertainty_mode or "",
            data_structure=args.data_structure or "",
            sample_size=args.sample_size,
            role_tier=args.role_tier or "",conditions=(profile or {}).get("conditions"),
            limit=args.limit,
        )
        if args.json:
            _print_json(res)
            return 0 if res.get("ok") else 1
        print(f"Matched {res.get('total_matched', 0)}/{res.get('total_library', 0)} modeling methods (showing {res.get('returned', 0)}):")
        for m in res.get("items", []):
            ref=m.get("algorithm_ref") or m.get("template_ref")
            alg = f" | {m['solver_tier']} {ref or '需要自行建模'}"
            print(f"  {m['id']:26s} [{m['domain']:16s} | {m['role_tier']:8s} | s={m.get('score', 0):5.2f}] {m['name']} ({m['en']}){alg}")
        return 0 if res.get("ok") else 1

    if act == "get":
        res = modeling_kb.get_modeling_method(args.method_id,workspace=args.workspace,
                                               excluded_families=args.exclude_family)
        _print_json(res)
        return 0 if res.get("ok") else 1

    if act == "recommend":
        ws = Path(args.workspace).resolve() if args.workspace else None
        res = modeling_kb.recommend_modeling_methods(
            " ".join(args.query),
            domain=args.domain or "",
            task_family=args.task_family or "",
            decision_type=args.decision_type or "",
            objective_count=args.objective_count or "",
            uncertainty_mode=args.uncertainty_mode or "",
            data_structure=args.data_structure or "",
            sample_size=args.sample_size,data_profile=profile,
            workspace=ws,
            limit=args.limit,
        )
        if args.json:
            _print_json(res)
            return 0 if res.get("ok") else 1
        if not res.get("ok"):
            print(f"Error: {res.get('error')}", file=sys.stderr)
            return 1
        print(f"Modeling Recommendation [domain={res['detected_domain']}] for: {res['query']}")
        for item in (res.get("research_strategy") or {}).values():
            if item:
                print("  -", " / ".join(item) if isinstance(item,list) else item)
        for item in res.get("structure",{}).get("evidence",[]):
            print(f"  {item['tag']} [{item['status']}]  {item['question']}")
        if res["detected_domain"] == "proof" or res.get("requires_clarification"):
            for flag in res.get("pre_risk_flags",[]):
                print(f"  {flag['method_id']}  {flag['reason']}")
            return 0
        bm = res["baseline_method"]
        fb = res["fallback_method"]
        print(f"  Baseline  : {bm['id']} — {bm['name']} ({bm['en']})")
        print("  Primary Candidates:")
        for c in res.get("primary_candidates", []):
            print(f"    - {c['id']} [{c['solver_tier']}] {c['name']}  {c['scope']}")
            print(f"      适用  {c['conditions']}   排除  {c['excludes']}")
            print(f"      对照  {c['strong_baseline']}   诊断  {c['check']}")
        print(f"  Fallback  : {fb['id']} — {fb['name']}")
        if res.get("matched_algorithm_specs"):
            print("  Algorithm API Contracts:")
            for sp in res["matched_algorithm_specs"]:
                rk = ", ".join(sp.get("return_keys", {}).keys()) or sp.get("return_type", "")
                print(f"    - {sp['import_stmt']}  |  {sp['signature']}  -> keys: [{rk}]")
        if res.get("pre_risk_flags"):
            print("  Pre-Risk Flags:")
            for rf in res["pre_risk_flags"]:
                print(f"    [{rf['severity'].upper()}] {rf['method_id']}: {rf['reason']}")
        visual=res.get("figure_evidence",{})
        if visual:
            print(f"  作图依据  {visual['purpose']}")
        return 0

    if act == "algo-list":
        res = modeling_kb.list_reusable_algorithms(args.domain or "")
        if args.json:
            _print_json(res)
            return 0
        print(f"Verified Pure-Python Modeling Algorithms ({res['count']} functions | {res['workspace_import_prefix']}):")
        for it in res.get("items", []):
            print(f"  {it['id']:44s} [{it['domain']:16s}] {it['summary']}")
        return 0

    if act == "algo-spec":
        res = modeling_kb.get_algorithm_spec(args.algo_ref)
        if args.json:
            _print_json(res)
            return 0 if res.get("ok") else 1
        if not res.get("ok"):
            print(f"Error: {res.get('error')}", file=sys.stderr)
            return 1
        print(f"Algorithm Contract: {res['id']} [{res['domain']}]")
        print(f"  Import   : {res['import_stmt']}")
        print(f"  Signature: {res['signature']}")
        print(f"  Returns  : {res['return_type']} -> {res['return_keys']}")
        if res.get("pitfalls"):
            print(f"  Pitfalls : {' ; '.join(res['pitfalls'])}")
        if res.get("example"):
            print("  Example  :")
            for ln in res["example"].splitlines():
                print(f"    {ln}")
        return 0

    if act == "probe":
        ws = Path(args.workspace).resolve()
        cli_args = [str(ws)]
        if args.no_write:
            cli_args.append("--no-write")
        if args.json:
            cli_args.append("--json")
        proc = runtime.run_python_script(paths.VENDOR_SCRIPTS_DIR / "model_risk_probe.py", cli_args, cwd=ws, capture=False)
        return proc.returncode

    if act == "sanity":
        ws = Path(args.workspace).resolve()
        cli_args = [str(ws)]
        if args.json:
            cli_args.append("--json")
        proc = runtime.run_python_script(paths.VENDOR_SCRIPTS_DIR / "math_sanity_check.py", cli_args, cwd=ws, capture=False)
        return proc.returncode

    return 1


def _cmd_decide(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    act = args.decide_action
    if act == "list":
        res = decisions.list_decisions(ws)
        if args.json:
            _print_json(res)
            return 0
        print(f"Modeling Decisions ({res['count']} total | pending={res['pending_count']}, decided={res['decided_count']}):")
        for d in res.get("items", []):
            st = f"DECIDED -> {d.get('chosen')}" if d.get("status") == "decided" else f"PENDING (rec={d.get('recommended')})"
            print(f"  [{d['id']:20s}] {d.get('title', '')} — {st}")
        return 0

    if act == "propose":
        opts = json.loads(args.options_json) if args.options_json else []
        res = decisions.propose_decision(
            ws,
            args.decision_id,
            stage=args.stage,
            title=args.title,
            question=args.question,
            options=opts,
            recommended=args.recommended,
            context=args.context,
        )
        if args.json:
            _print_json(res)
        elif res.get("ok"):
            print(f"Proposed decision [{args.decision_id}] -> {res['decision_log']}")
        else:
            print(f"Error: {res.get('error')}", file=sys.stderr)
        return 0 if res.get("ok") else 1

    if act == "choose":
        res = decisions.record_decision(
            ws,
            args.decision_id,
            args.option,
            rationale=args.rationale,
            actor=args.actor,
            stage=args.stage,
            title=args.title,
        )
        if args.json:
            _print_json(res)
        elif res.get("ok"):
            print(f"Finalized decision [{args.decision_id}] -> {args.option} (synced to {res['decision_log']})")
        else:
            print(f"Error: {res.get('error')}", file=sys.stderr)
        return 0 if res.get("ok") else 1

    return 1


def _cmd_exp(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    act = args.exp_action
    if act == "log":
        try:
            metrics = json.loads(args.metrics)
        except json.JSONDecodeError as exc:
            print(f"Error: invalid --metrics JSON: {exc}", file=sys.stderr)
            return 1
        res = experiments.log_experiment(
            ws,
            args.subproblem,
            args.role,
            args.method_id,
            metrics,
            code_file=args.code_file,
            data_file=args.data_file,
            seed=args.seed,
            constraints_ok=not args.infeasible,
            max_violation=args.max_violation,
            runtime_sec=args.runtime_sec,
            notes=args.notes,
            artifacts=args.artifact,
            run_id=args.run_id,
        )
        if args.json:
            _print_json(res)
        elif res.get("ok"):
            e = res["entry"]
            print(f"Logged experiment {e['run_id']} [{e['subproblem']}/{e['model_role']}] {e['method_id']} -> {e['metrics']}")
        else:
            print(f"Error: {res.get('error')}", file=sys.stderr)
        return 0 if res.get("ok") else 1

    if act == "list":
        res = experiments.list_experiments(ws, subproblem=args.subproblem or "", role=args.role or "")
        if args.json:
            _print_json(res)
            return 0
        print(f"Experiment Ledger ({res['count']}/{res['total_runs']} runs):")
        for e in res.get("items", []):
            ok_tag = "OK" if e.get("constraints_ok", True) else "INFEASIBLE"
            print(f"  {e['run_id']:24s} [{e['subproblem']}/{e['model_role']:10s}] {e['method_id']:22s} ({ok_tag}) {e['metrics']}")
        return 0

    if act == "compare":
        res = experiments.compare_subproblem(
            ws,
            args.subproblem,
            primary_metric=args.primary_metric or "",
            lower_is_better=not args.higher_is_better,
            diagnostic_baseline=args.diagnostic_baseline,
        )
        if args.json:
            _print_json(res)
            return 0 if res.get("ok") else 1
        if not res.get("ok"):
            print(f"Error: {res.get('error')}", file=sys.stderr)
            return 1
        print(f"Subproblem Arena [{res['subproblem']}] (baseline={res['baseline_run_id']}, primary={res['primary_metric']}, winner={res['recommended_winner']}):")
        for c in res.get("comparisons", []):
            d_str = ", ".join(
                f"{k}={v['value']} ({v['delta_pct']:+.2f}%)" if v.get("delta_pct") is not None else f"{k}={v['value']}"
                for k, v in (c.get("deltas_vs_baseline") or {}).items()
            )
            print(f"  {c['run_id']:24s} [{c['model_role']:10s}] {c['method_id']:20s} | {d_str}")
        print(f"Arena JSON: {res['arena_json']}")
        return 0

    if act == "promote":
        res = experiments.promote_experiment(ws, args.run_id, notes=args.notes or "", diagnostic_baseline=args.diagnostic_baseline)
        if args.json:
            _print_json(res)
        elif res.get("ok"):
            print(f"Promoted {res['promoted_from']} -> {res['final_entry']['run_id']} (arena: {res['arena']['arena_json']})")
        else:
            print(f"Error: {res.get('error')}", file=sys.stderr)
        return 0 if res.get("ok") else 1

    return 1


def _cmd_verify(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    cli_args = [str(ws)]
    if args.json:
        cli_args.append("--json")
    proc = runtime.run_python_script(paths.VENDOR_SCRIPTS_DIR / "claim_trace_check.py", cli_args, cwd=ws, capture=False)
    return proc.returncode


def _cmd_eval(args: argparse.Namespace) -> int:
    if args.eval_action == "list":
        res = eval_judge.list_benchmark_cases()
        if args.json:
            _print_json(res)
            return 0 if res.get("ok") else 1
        print(f"ModelingBench-Mini Benchmark Suite ({res.get('count', 0)} cases):")
        for c in res.get("cases", []):
            contest = c.get("contest") or c.get("preset") or "-"
            print(f"  {c['id']:22s} [{contest:8s} | {c['domain']:16s}] {c['title']} (baseline={c.get('expected_baseline', '-')})")
        return 0 if res.get("ok") else 1

    if args.eval_action == "retrieval":
        res = eval_judge.evaluate_modeling_retrieval()
        if args.json:
            _print_json(res)
            return 0 if res.get("ok") else 1
        if not res.get("ok"):
            print(f"Error: {res.get('error')}", file=sys.stderr)
            return 1
        print(f"Modeling Retrieval Benchmark ({res['benchmark']}, n={res['case_count']} cases):")
        for label, key in (("Mode A — Raw Free-Text Prompt Only", "raw_prompt_only"), ("Mode B — 6-Dim Structured Facets + Prompt", "faceted_routing")):
            m = res[key]
            print(
                f"  {label}:\n"
                f"    Recall@3={m['recall_at_3']:.1%} | Recall@5={m['recall_at_5']:.1%} | MRR={m['mrr']:.4f} | "
                f"DomainAcc={m['domain_accuracy']:.1%} | BaselineHit={m['baseline_hit_rate']:.1%} | MisrouteRate={m['misroute_rate']:.1%}"
            )
            if m["missed_top3_ids"]:
                print(f"    Missed Top-3: {', '.join(m['missed_top3_ids'])}")
            if m["misrouted_ids"]:
                print(f"    Misrouted   : {', '.join(m['misrouted_ids'])}")
        return 0

    ws = Path(args.workspace).resolve()
    res = eval_judge.evaluate_workspace(ws)
    if args.json:
        _print_json(res)
        return 0
    print(f"ModelingJudge 工程完整度 {res['total_score']}/{res['max_score']} — {res['grade']}")
    print(res["score_scope"])
    for issue in res.get("blocking_findings", []):
        print(f"  [待核对] {issue}")
    for dim, info in res["dimensions"].items():
        notes = f" | {'; '.join(info['notes'])}" if info.get("notes") else ""
        print(f"  {dim:26s}: {info['score']:2d}/{info['max']:2d}{notes}")
    return 0


def _cmd_figure_gen_image(args: argparse.Namespace) -> int:
    raw = list(args.extra_args)
    if raw and raw[0] == "--":
        raw = raw[1:]
    if "--auto-refine" not in raw:
        return _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "gpt_image.py", raw)

    # Parse scored-refine flags and forward remaining args to gpt_image.py
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--doc-type", default="competition")
    ap.add_argument("--max-retries", "--refine-retries", dest="max_retries", type=int, default=2)
    ap.add_argument("--lang", default="zh")
    ap.add_argument("--aspect-ratio", default=None)
    ap.add_argument("--style", default="paper-architecture")
    ap.add_argument("--workspace", default=".")
    ap.add_argument("--auto-refine", action="store_true")
    known, rest = ap.parse_known_args(raw)
    if reason := config.service_restriction("image", Path(known.workspace)):
        _print_json({"ok": False, "error": reason})
        return 1
    res = ai_refine.run_scored_refine(
        known.prompt,
        Path(known.workspace) / known.output,
        doc_type=known.doc_type,
        max_retries=known.max_retries,
        lang=known.lang,
        aspect_ratio=known.aspect_ratio,
        style=known.style,
        extra_args=rest,
        workspace=Path(known.workspace),
    )
    _print_json(res)
    return 0 if res.get("ok") else 1


def _cmd_figure_export_pptx(args: argparse.Namespace) -> int:
    out_p = Path(args.output) if args.output else None
    res = pptx_export.export_html_to_pptx(
        Path(args.input),
        output=out_p,
        render_math=not args.no_render_math,
        math_fallback=args.math_fallback,
        width_in=args.width_in,
    )
    if args.json:
        _print_json(res)
    elif res.get("ok"):
        c = res.get("counts", {})
        print(
            f"Exported native PPTX: {res['output_pptx']} "
            f"(bg_imgs={c.get('bg_images', 0)}, shapes={c.get('native_shapes')}, textboxes={c.get('native_textboxes')}, "
            f"groups={c.get('groups')}, formula_pngs={c.get('complex_formula_pngs')}, "
            f"text_coverage={res.get('text_coverage_ratio', 0):.0%})"
        )
    else:
        print(f"Error: {res.get('error', 'PPTX export failed')}", file=sys.stderr)
        if res.get("stderr"):
            print(res["stderr"], file=sys.stderr)
    return 0 if res.get("ok") else 1


def _cmd_figure_grid_overlay(args: argparse.Namespace) -> int:
    out_p = Path(args.output) if args.output else None
    res = mechanism_overlay.render_coordinate_grid(
        Path(args.image),
        out_grid_path=out_p,
        step=args.step,
    )
    if args.json:
        _print_json(res)
    elif res.get("ok"):
        print(f"Grid ruler overlay saved: {res['grid_image']} ({res['width_px']}x{res['height_px']}, step={res['step_pct']}%)")
    else:
        print(f"Error: {res.get('error')}", file=sys.stderr)
    return 0 if res.get("ok") else 1


def _cmd_figure_build_3d_overlay(args: argparse.Namespace) -> int:
    spec_p = Path(args.spec_json).expanduser().resolve()
    spec, err = _load_json_object_file(str(spec_p), label="spec JSON")
    if err or spec is None:
        if args.json:
            _print_json({"ok": False, "error": err})
        else:
            print(f"Error: {err}", file=sys.stderr)
        return 1
    out_html = Path(args.output) if args.output else spec_p.with_suffix(".html")
    res = mechanism_overlay.build_3d_mechanism_html(
        spec,
        out_html,
        base_dir=spec_p.parent,
        embed_base=not args.no_embed_base,
        export_pdf=bool(args.export_pdf),
        export_pptx=bool(args.export_pptx),
        math_fallback=args.math_fallback,
    )
    if args.json:
        _print_json(res)
    elif res.get("ok"):
        parts = [f"HTML={res['output_html']}"]
        if res.get("output_pdf"):
            parts.append(f"PDF={res['output_pdf']}")
        if res.get("output_pptx"):
            parts.append(f"PPTX={res['output_pptx']}")
        print(f"Built layered 3D mechanism diagram ({res['arrow_count']} arrows, {res['label_count']} labels): " + " | ".join(parts))
    else:
        print(f"Error: {res.get('error')}", file=sys.stderr)
    return 0 if res.get("ok") else 1


def _cmd_figure_export_drawio(args: argparse.Namespace) -> int:
    import tempfile

    drawio_bin = runtime.find_binary("drawio")
    if not drawio_bin:
        print(
            "Error: draw.io CLI not found. Run `setup.cmd` or `mma setup` to extract bundled draw.io.",
            file=sys.stderr,
        )
        return 1
    src = Path(args.input).expanduser().resolve()
    if not src.is_file():
        print(f"Error: file not found: {src}", file=sys.stderr)
        return 1
    out = Path(args.output).expanduser().resolve() if args.output else src.with_suffix(f".{args.format}")
    out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="ma_drawio_") as td:
        env = config.build_tool_env(extra={"APPDATA": td, "LOCALAPPDATA": td})
        cmd = [drawio_bin, "--export", "--format", args.format, "--crop", "--output", str(out)]
        if args.format == "png":
            cmd += ["--scale", str(args.scale), "--transparent"]
        cmd.append(str(src))
        proc = subprocess.run(cmd, env=env, text=True, encoding="utf-8", errors="replace")
        if proc.returncode == 0 and out.is_file() and out.stat().st_size > 1000:
            print(f"Exported: {out}")
            return 0
        # Fallback for PNG: export PDF then rasterize at 350 DPI via PyMuPDF
        if args.format == "png":
            tmp_pdf = Path(td) / "fallback.pdf"
            p2 = subprocess.run(
                [drawio_bin, "--export", "--format", "pdf", "--crop", "--output", str(tmp_pdf), str(src)],
                env=env,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if p2.returncode == 0 and tmp_pdf.is_file():
                try:
                    import fitz
                    with fitz.open(str(tmp_pdf)) as doc:
                        pix = doc[0].get_pixmap(matrix=fitz.Matrix(350 / 72.0, 350 / 72.0), alpha=False)
                        pix.save(str(out))
                    print(f"Exported (via PDF->350DPI PNG): {out}")
                    return 0
                except Exception as exc:
                    print(f"PDF->PNG fallback failed: {exc}", file=sys.stderr)
    return proc.returncode or 1


def _cmd_ref_candidates(args: argparse.Namespace) -> int:
    res = assets.pick_reference_candidates(
        Path(args.workspace),
        args.figure_name,
        kind=args.kind,
        shape=args.shape,
        round_num=args.round,
        domain=getattr(args, "domain", "auto"),
        discipline=getattr(args, "discipline", ""),
        license_policy=getattr(args, "license_policy", "cc-by"),
        query=getattr(args, "query", ""),
        layout=getattr(args, "layout", ""),
    )
    if args.json:
        _print_json(res)
    else:
        print(res.get("stdout", ""))
        if res.get("stderr") or res.get("error"):
            print(res.get("stderr") or res.get("error"), file=sys.stderr)
    return 0 if res["ok"] else res.get("returncode") or 1


def _cmd_ref_use(args: argparse.Namespace) -> int:
    res = assets.use_reference_figure(
        Path(args.workspace),
        args.figure_name,
        args.ref_id,
        license_policy=getattr(args, "license_policy", "cc-by"),
    )
    if args.json:
        _print_json(res)
    else:
        print(res.get("stdout") or res.get("error", ""))
        if res.get("stderr"):
            print(res["stderr"], file=sys.stderr)
    return 0 if res["ok"] else res.get("returncode") or 1


def _cmd_cns_search(args: argparse.Namespace) -> int:
    ws = Path(args.workspace) if getattr(args, "workspace", "") else None
    res = assets.search_cns_references(
        " ".join(args.query),
        section=args.section,
        discipline=args.discipline,
        pattern=args.pattern,
        panels=args.panels,
        curated_only=args.curated_only,
        cc_by_only=args.cc_by_only,
        limit=args.limit,
        include_contact_sheet=bool(getattr(args, "contact_sheet", False)),
        workspace=ws,
    )
    if args.json:
        _print_json(res)
        return 0 if res.get("ok") else 1
    if not res.get("ok"):
        print(res.get("error", "CNS search failed"), file=sys.stderr)
        return 1
    print(f"Matched {res.get('total_matched', 0)} CNS figures (showing {res.get('returned', 0)}):")
    for it in res.get("items", []):
        panels_s = ",".join(it.get("panels") or [])
        tag = f"panels=[{panels_s}]" if panels_s else f"ar={it.get('aspect_ratio', 0)}"
        cc = "CC-BY" if it.get("cc_by_safe") else (it.get("license") or "non-OA")
        print(f"  {it['id']} [{it['journal']} {it['year']} | {it['discipline']} / {it['pattern']} | {tag} | {cc}]")
        if it.get("layout_notes"):
            print(f"    layout: {it['layout_notes'][:95]}")
        elif it.get("caption_playbook"):
            print(f"    caption: {it['caption_playbook'][:95]}")
    if res.get("contact_sheet_path"):
        print(f"Contact Sheet: {res['contact_sheet_path']}")
    elif res.get("contact_sheet_note"):
        print(f"Contact Sheet Note: {res['contact_sheet_note']}")
    return 0


def _cmd_cns_palettes(args: argparse.Namespace) -> int:
    if args.palette_id:
        res = assets.get_cns_palette(args.palette_id)
        _print_json(res)
        return 0 if res.get("ok") else 1
    res = assets.list_cns_palettes(
        discipline=args.discipline,
        tier=args.tier,
        colorblind_only=args.colorblind_only,
    )
    if args.json:
        _print_json(res)
        return 0 if res.get("ok") else 1
    print(f"Audited offline CNS palettes ({res.get('count', 0)}/{res.get('total_available', 0)}):")
    for p in res.get("palettes", []):
        cols = " ".join(p.get("colors", [])[:6])
        cb = "CB-safe" if p.get("colorblind_safe") else "check-gs"
        print(f"  {p['id']:34s} [{p.get('tier', ''):11s} | {p.get('discipline', ''):10s} | {cb}] {cols}")
    return 0


def _cmd_passthrough(script_path: Path, passthrough_args: list[str], cwd: Path | None = None) -> int:
    if not script_path.is_file():
        print(f"Error: script not found: {script_path}", file=sys.stderr)
        return 1
    if script_path.name in {"scholar_fetch.py", "arxiv_fetch.py", "gpt_image.py",
                            "data_fig_vision_check.py", "drawio_vision_check.py", "tikz_vision_check.py"}:
        # These tools need the project's consent even when invoked from another directory.
        parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
        parser.add_argument("--workspace", type=Path)
        opts, passthrough_args = parser.parse_known_args(passthrough_args)
        cwd = opts.workspace or cwd
    proc = runtime.run_python_script(script_path, passthrough_args, cwd=cwd, capture=False)
    return proc.returncode


def _cmd_compile(args: argparse.Namespace) -> int:
    out = runtime.compile_latex_paper(
        Path(args.workspace),
        main=args.main,
        engine=args.engine,
        async_mode=args.async_mode, timeout_seconds=args.timeout_seconds,
    )
    ok = bool(out.get("ok"))
    if args.json:
        _print_json(out)
    else:
        if out.get("error"):
            print(f"Error: {out['error']}", file=sys.stderr)
        elif out.get("job_id"):
            print(f"Queued {out['job_id']}. Poll workflow build_status with this job_id.")
        else:
            print(f"Compile {'SUCCESS' if ok else 'FAILED'} ({out.get('engine')}): {out.get('pdf') or out.get('main_tex')}")
            for repair in out.get("package_repairs", []):
                status = "resolved" if repair["resolved"] else repair.get("error", "unresolved")
                print(f"{repair['manager']} {repair['file']}  {status}")
            if not ok and out.get("tail_log"):
                print(out["tail_log"])
    return 0 if ok else 1


def _cmd_gate(args: argparse.Namespace) -> int:
    res = gates.run_gate(args.stage, Path(args.workspace), sync_utils=args.sync_utils)
    if args.json:
        _print_json(res)
    else:
        s = res["summary"]
        print(f"Gate [{res['stage']}] ({res['output_mode']}): {'PASS' if res['passed'] else 'FAIL'} "
              f"(pass={s['pass']}, warn={s['warn']}, fail={s['fail']})")
        for c in res["checks"]:
            icon = {"pass": "OK", "warn": "WARN", "fail": "FAIL", "skipped": "SKIP"}.get(c["status"], "?")
            detail = c.get("reason") or c.get("error") or ""
            print(f"  [{icon:4s}] {c['name']} {detail}")
        if res.get("next_actions"):
            print("\nSuggested Next Actions:")
            for act in res["next_actions"]:
                print(f"  -> {act['reason']}")
                print(f"     CLI: {act['cli']}  |  MCP: {act['mcp_tool']}")
    return 0 if res["passed"] else 1


def _cmd_script_list(_args: argparse.Namespace) -> int:
    print("=== vendor/tools ===")
    for p in sorted(paths.VENDOR_TOOLS_DIR.glob("*.py")):
        print(f"  tools/{p.name}")
    print("\n=== vendor/shared-scripts ===")
    for p in sorted(paths.VENDOR_SCRIPTS_DIR.glob("*.py")):
        print(f"  scripts/{p.name}")
    return 0


def _cmd_script_run(args: argparse.Namespace) -> int:
    name = args.name
    candidates = []
    if "/" in name:
        prefix, fname = name.split("/", 1)
        if not fname.endswith(".py"):
            fname += ".py"
        if prefix == "tools":
            candidates.append(paths.VENDOR_TOOLS_DIR / fname)
        elif prefix in ("scripts", "shared-scripts"):
            candidates.append(paths.VENDOR_SCRIPTS_DIR / fname)
    else:
        fname = name if name.endswith(".py") else f"{name}.py"
        candidates.extend([paths.VENDOR_TOOLS_DIR / fname, paths.VENDOR_SCRIPTS_DIR / fname])

    for c in candidates:
        if c.is_file():
            cwd = Path(args.workspace).resolve() if args.workspace else Path.cwd()
            return _cmd_passthrough(c, args.script_args, cwd=cwd)
    print(f"Error: script '{name}' not found. Run `mma script list` to see available scripts.", file=sys.stderr)
    return 1


def _cmd_review(args: argparse.Namespace) -> int:
    if args.review_action == "status":
        res = reviewer.get_review_status(args.job_id)
        _print_json(res)
        return 0 if res.get("ok") else 1

    prompt = args.prompt or ""
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    if not prompt:
        print("Error: provide --prompt or --prompt-file", file=sys.stderr)
        return 1

    if args.review_action == "start":
        res = reviewer.start_review_async(
            prompt,
            workspace=Path(args.workspace),
            system=args.system or "",
            thread_file=args.thread_file or "",
            review_doc=args.review_doc or "",
            timeout=args.timeout,
        )
        _print_json(res)
        return 0 if res["ok"] else 1
    res = reviewer.run_review_sync(
        prompt,
        workspace=Path(args.workspace),
        system=args.system or "",
        thread_file=args.thread_file or "",
        review_doc=args.review_doc or "",
        timeout=args.timeout,
    )
    if args.json:
        _print_json(res)
    else:
        print(res["response"])
        if res["stderr"]:
            print(res["stderr"], file=sys.stderr)
    return 0 if res["ok"] else 1


def _cmd_install_skills(args: argparse.Namespace) -> int:
    packs = [p.strip() for p in args.packs.split(",") if p.strip()]
    dest = Path(args.dest) if args.dest else None
    res = installer.install_skills(args.target, packs=packs, dest=dest, dry_run=args.dry_run)
    if args.json:
        _print_json(res)
    else:
        mode = "(dry-run) " if args.dry_run else ""
        print(f"{mode}Installed {res['skill_count']} skills to {res['dest']}")
        print(f"  Packs : {', '.join(res['packs'])}")
        print(f"  Skills: {', '.join(res['skills'])}")
        for item in res["migrated"]:
            print(f"  Legacy registration  {item['original']} -> {item['backup']}")
        for path in res["preserved"]:
            print(f"  Preserved custom skill  {path}")
        if res.get("backups"):
            print(f"  Backups ({len(res['backups'])} unowned existing skill(s) preserved):")
            for bk in res["backups"]:
                print(f"    - {bk['skill']}: {bk['original']} -> {bk['backup']}")
    return 0


def _cmd_setup(args: argparse.Namespace) -> int:
    if args.check:
        st = setup_all.check_setup_status()
        if args.json:
            _print_json(st)
        else:
            print(f"MathAgent Modeling Kit Setup Status ({st['kit_root']})")
            print(f"  Runtime Python : {st['runtime_python'] or 'MISSING'}")
            print(f"  Node.js (DOCX) : {st.get('node') or 'MISSING'}")
            print(f"  HTML->PDF      : {st.get('html_pdf_renderer') or 'MISSING'}")
            print(f"  draw.io CLI    : {st['drawio'] or 'MISSING'}")
            print(f"  Pandoc         : {st['pandoc'] or 'MISSING'}")
            print(f"  XeLaTeX        : {st['xelatex'] or 'MISSING'}")
            print(f"  Global `mma`    : {st['global_mma'] or 'NOT ON PATH'}")
            print(f"  Config File    : {st['config_file']} ({'OK' if st['config_exists'] else 'MISSING'})")
            print("\nAgents:")
            for nm, info in st["agents"].items():
                if not info.get("detected"):
                    print(f"  {nm:18s}: not detected")
                    continue
                mcp_str = ""
                if "mcp_configured" in info:
                    mcp_str = f" | MCP={'OK' if info['mcp_configured'] else 'NO'}"
                elif "mcp_profiles" in info:
                    ok_n = sum(1 for x in info["mcp_profiles"] if x["mcp_configured"])
                    mcp_str = f" | MCP={ok_n}/{len(info['mcp_profiles'])} profiles"
                own_str = (
                    f" (owned={info['skills_owned']})"
                    if info.get("skills_owned") and info["skills_owned"] != info["skills_installed"]
                    else ""
                )
                print(f"  {nm:18s}: skills={info['skills_installed']}{own_str} "
                      f"| SKILL.md current={info['skills_current']}{mcp_str}")
                for field, label in (("skills_drifted", "Different (older or locally edited)"),
                                     ("skills_unreadable", "Unreadable"), ("skills_missing", "Missing")):
                    if info[field]:
                        print(f"    {label}  {', '.join(info[field])}")
                if upgrade := info.get("skills_upgrade"):
                    print(f"    Skills directory  {info['skills_dir']}")
                    print(f"    Inspect pack scope  {upgrade['dry_run']}")
                    if upgrade["replace_without_backup"] or upgrade["automatic_backup"]:
                        print(f"    {upgrade['guidance']}")
                    if upgrade["replace_without_backup"]:
                        print(f"    Replace without backup  {', '.join(upgrade['replace_without_backup'])}")
                    if upgrade["automatic_backup"]:
                        print(f"    Auto-backup in {upgrade['backup_dir']}  {', '.join(upgrade['automatic_backup'])}")
                    print(f"    Install after review  {upgrade['install']}")
        return 0

    res = setup_all.run_universal_setup(
        with_texlive=args.with_texlive,
        install_deps=args.install_deps,
        api_url=args.api_url or "",
        api_key=args.api_key or "",
        model=args.model or "",
        dry_run=args.dry_run,
        uninstall=args.uninstall,
    )
    if args.json:
        _print_json(res)
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    snap = progress.scan_workspace_snapshot(ws)
    progress.write_progress_markdown(ws, snap)
    if args.json:
        _print_json(snap)
    else:
        print(progress.render_terminal_status(ws))
    return 0


def _cmd_progress(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    if args.prog_action == "show":
        snap = progress.scan_workspace_snapshot(ws)
        if args.json:
            _print_json(snap)
        else:
            print(progress.render_terminal_status(ws))
        return 0
    snap = progress.update_progress(
        ws,
        args.stage,
        args.status,
        note=args.note or "",
        percent=args.percent,
    )
    if args.json:
        _print_json({"ok": True, "overall_percent": snap["overall_percent"], "current_stage": snap["current_stage"]})
    else:
        print(progress.render_terminal_status(ws))
    return 0


def _cmd_mcp_config(args: argparse.Namespace) -> int:
    _print_json(installer.generate_mcp_config(args.target))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mma",
        description="MathAgent Modeling Kit — Cross-agent CLI for mathematical modeling competitions",
    )
    p.add_argument("--version", action="version", version=f"mathagent-modeling-kit {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    # doctor
    sp = sub.add_parser("doctor", help="Check environment, binaries, scientific packages, assets, and AI roles")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_doctor)

    # runtime
    sp_rt = sub.add_parser("runtime", help="Manage optional offline portable runtime")
    rt_sub = sp_rt.add_subparsers(dest="rt_action", required=True)
    sp_rte = rt_sub.add_parser("extract", help="Selectively extract components from a portable runtime zip")
    sp_rte.add_argument("--zip", help="Path to portable runtime zip (auto-detected if sibling)")
    sp_rte.add_argument("--components", required=True, help="Comma-separated: python,drawio,pandoc,texlive,node,git")
    sp_rte.add_argument("--dest", help="Destination runtime directory (default: <kit>/runtime)")
    sp_rte.set_defaults(func=_cmd_runtime_extract)

    # config (optional credential book)
    sp_cfg = sub.add_parser("config", help="List, set, or skip optional API credentials (~/.mathagent/config.toml)")
    cfg_sub = sp_cfg.add_subparsers(dest="cfg_action", required=True)
    sp_cl = cfg_sub.add_parser("list", help="Show all 4 optional API credentials, status, and offline fallbacks")
    sp_cl.add_argument("--json", action="store_true")
    sp_cl.set_defaults(func=_cmd_config)

    sp_cs_set = cfg_sub.add_parser("set", help="Set credentials for an optional tool section (image/vision/reviewer/scholar)")
    sp_cs_set.add_argument("section", choices=("image", "vision", "reviewer", "scholar"))
    sp_cs_set.add_argument("--base-url", default="")
    sp_cs_set.add_argument("--api-key", default="")
    sp_cs_set.add_argument("--model", default="")
    sp_cs_set.add_argument("--protocol", default="", choices=("", "auto", "openai-images", "gemini", "openai-chat"))
    sp_cs_set.add_argument("--max-attempts", type=int, default=None)
    sp_cs_set.add_argument("--max-figures", type=int, default=None)
    sp_cs_set.add_argument("--min-score", type=float, default=None)
    sp_cs_set.add_argument("--json", action="store_true")
    sp_cs_set.set_defaults(func=_cmd_config)

    sp_cd = cfg_sub.add_parser("disable", help="Explicitly skip/disable an optional credential section")
    sp_cd.add_argument("section", choices=("image", "vision", "reviewer", "scholar"))
    sp_cd.add_argument("--json", action="store_true")
    sp_cd.set_defaults(func=_cmd_config)

    # presets
    sp = sub.add_parser("presets", help="List supported competition workspace presets")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_presets)

    # intake
    sp_in = sub.add_parser("intake", help="Inspect or validate the startup intake checklist (no side effects)")
    sp_in.add_argument("--answers", default="", help="Optional path to a partial or full intake JSON file (or '-' for stdin)")
    sp_in.add_argument("--json", action="store_true")
    sp_in.add_argument("--summary", action="store_true", help="Only this turn's questions and decision context (JSON)")
    interfaces.add_intake_flags(sp_in)
    sp_in.set_defaults(func=_cmd_intake)
    sp_registry = sub.add_parser("capabilities",help="Read the local capability registry and verify reachability")
    sp_registry.add_argument("section",nargs="?",choices=["overview",*registry.SECTIONS],default="overview")
    sp_registry.add_argument("--query",default="")
    sp_registry.add_argument("--offset",type=int,default=0)
    sp_registry.add_argument("--limit",type=int,default=20)
    sp_registry.add_argument("--check",action="store_true")
    sp_registry.add_argument("--json",action="store_true")
    sp_registry.set_defaults(func=_cmd_capabilities)
    kb = sub.add_parser("kb",help="Manage an offline, project-local read-only source overlay")
    kb.add_argument("action",choices=("mount","status","unmount","search","prefer","revoke","enable","disable","options",
                                      "draft","verify","publish","withdraw","link","style"))
    kb.add_argument("source",nargs="?",help="Local file or folder for mount, or a PDF to inspect for style")
    kb.add_argument("--workspace",default=".")
    kb.add_argument("--rendered",help="Local PDF rendering for a single legacy slide deck")
    pick = kb.add_mutually_exclusive_group()
    pick.add_argument("--id",help="Source ID shown by status")
    pick.add_argument("--all",action="store_true",help="Unmount all sources and derived entries")
    kb.add_argument("--entry",help="Preference ID or k_... project-local evidence ID")
    kb.add_argument("--payload",help="Local draft/check/activation JSON. publish only changes the local project index.")
    kb.add_argument("--exclude-family",action="append",default=[],help="Exclude an exercise family and withhold broad page hits")
    kb.add_argument("--pages",nargs="+",type=int,default=[])
    kb.add_argument("--topic",help="Subject tag from options")
    kb.add_argument("--confirmed",action="store_true",help="User has explicitly confirmed this preference")
    kb.add_argument("--json",action="store_true")
    kb.set_defaults(func=_cmd_kb)
    for command, module in (("workflow",execution),("evidence",evidence)):
        sp_task = sub.add_parser(command,help=module.__doc__.splitlines()[0])
        sp_task.add_argument("action",choices=module.ACTIONS,help=(
            "Use sources for local input checks, design to register or assess hypotheses, blind_review for fresh reviews, replay for audited scripts."
            if command=="evidence" else "Read status and next_steps, then claim. Use complete_with fields for complete or fail. Audit research_complete separately."))
        sp_task.add_argument("--workspace",default=".")
        sp_task.add_argument("--payload",help="Action payload JSON file, '-' reads stdin")
        sp_task.add_argument("--json",action="store_true",help="Always returns structured JSON")
        if command=="evidence":
            sp_task.add_argument("--trust-workspace",action="store_true",
                                 help="Authorize local export or replay of reviewed workspace scripts. Not a security sandbox.")
        sp_task.set_defaults(func=_cmd_workflow)

    # init
    sp = sub.add_parser("init", help="Initialize a mathematical modeling competition workspace from a confirmed startup intake JSON")
    sp.add_argument("workspace", help="Target project directory")
    sp.add_argument(
        "--intake",
        default="",
        help="Path to user-confirmed startup intake JSON file (confirmed=true; or '-' for stdin). Omit to display the startup checklist without creating files.",
    )
    sp.add_argument("--no-utils", action="store_true", help="Do not copy _utils/_templates helper scripts into workspace")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_init)

    # recipe
    sp_rec = sub.add_parser("recipe", help="Search and extract from 274 matplotlib chart recipes (incl. 156 journal & #41-#44 triplets)")
    rec_sub = sp_rec.add_subparsers(dest="rec_action", required=True)
    sp_rs = rec_sub.add_parser("search", help="Search chart recipes")
    sp_rs.add_argument("query", nargs="*")
    sp_rs.add_argument("--category", default="")
    sp_rs.add_argument("--fit", default="")
    sp_rs.add_argument("--group", default="")
    sp_rs.add_argument("--workspace", default=".")
    sp_rs.add_argument("--code-only", action="store_true", help="Only show recipes with runnable Python code")
    sp_rs.add_argument("--limit", type=int, default=12)
    sp_rs.add_argument("--json", action="store_true")
    sp_rs.set_defaults(func=_cmd_recipe_search)

    sp_rg = rec_sub.add_parser("get", help="Get complete recipe Markdown & Python code")
    sp_rg.add_argument("category", help="basic | advanced | competition | empirical | academic | journal")
    sp_rg.add_argument("number", help="Recipe number (e.g. 1, 8)")
    sp_rg.add_argument("--json", action="store_true")
    sp_rg.set_defaults(func=_cmd_recipe_get)

    # figure
    sp_fig = sub.add_parser("figure", help="Search diagram templates, plan figures, manage figure variants, export DrawIO/PPTX, or generate AI schematics")
    fig_sub = sp_fig.add_subparsers(dest="fig_action", required=True)
    from .studio import ACTIONS
    drawing = fig_sub.add_parser("studio", help="Review sample plates, consult, proof, render and approve for print",
        description='consult reads actual local rows. Example payload '
                    '{"figure":"fig_rate","data":"table.csv","brief":{"goal":"Where does the sign change?","x":"t","y":"v"},'
                    '"standalone":{"variants":1}}. Omit standalone in an existing competition. '
                    'Read discovery, support_checks and inventions. Resolve uncertain roles and consult again. For original plots use mathagent_kit.author.draw locally. '
                    'Use accept only after viewing the color and gray images. Independent variants require choice.')
    drawing.add_argument("action",choices=ACTIONS)
    drawing.add_argument("--payload",help="JSON file or '-' for stdin")
    drawing.add_argument("--workspace",default=".")
    drawing.add_argument("--json",action="store_true")
    drawing.set_defaults(func=_cmd_workflow)
    review = fig_sub.add_parser("review",help="Record analytical value and source bindings of a rendered figure")
    review.add_argument("--workspace",default=".")
    review.add_argument("--payload",required=True)
    review.add_argument("--json",action="store_true")
    review.set_defaults(func=_cmd_workflow)
    sp_inspect = fig_sub.add_parser("inspect",help="Inspect local palette, reference image or chart suitability",
        description='Inspect preferences or an existing profile, e.g. {"data_profile":{"kind":"comparison","has_pairs":true}}. '
                    'Read a table with mma figure studio consult. Payload keys: '
                    + ", ".join(visual.INSPECT_SCHEMA["properties"])
                    + ". data_profile keys: " + ", ".join(visual.PROFILE_SCHEMA["properties"])
                    + ". kind: " + ", ".join(visual.PROFILE_GROUPS))
    sp_inspect.add_argument("--payload",required=True,help="JSON file or '-' for stdin")
    sp_inspect.add_argument("--json",action="store_true")
    sp_inspect.set_defaults(func=_cmd_workflow)
    catalog = fig_sub.add_parser("catalog", help="Browse all local visual options and sample images before work")
    catalog.add_argument("section", nargs="?", default="overview", choices=["overview", *gallery.SECTIONS])
    for flag in ("query", "category", "fit", "group"):
        catalog.add_argument("--" + flag, default="")
    catalog.add_argument("--palette", default="ink", choices=list(gallery.diagram_palettes()))
    catalog.add_argument("--engine", default="", choices=["html", "drawio", "image"],
                         help="Templates only: require HTML, editable DrawIO or existing illustration examples")
    catalog.add_argument("--limit", type=int, help="Rows per page, 1–100 (20, or 100 for palettes)")
    catalog.add_argument("--offset", type=int, default=0)
    catalog.add_argument("--json", action="store_true")
    catalog.set_defaults(func=_cmd_figure_catalog)

    sp_fs = fig_sub.add_parser("search", help="Search 188 curated diagram templates")
    sp_fs.add_argument("query", nargs="*")
    sp_fs.add_argument("--scene", default="", help="e.g. 国赛, 美赛, 华为杯, 统计建模, MathorCup")
    sp_fs.add_argument("--category", default="")
    sp_fs.add_argument("--palette", default="auto")
    sp_fs.add_argument("--workspace", default=".")
    sp_fs.add_argument("--limit", type=int, default=12)
    sp_fs.add_argument("--json", action="store_true")
    sp_fs.set_defaults(func=_cmd_figure_search)

    sp_frec = fig_sub.add_parser("recommend", help="One-stop figure router: triplet blueprint, recipes, CNS playbooks, templates & audited palette")
    sp_frec.add_argument("query", nargs="*")
    sp_frec.add_argument("--task-type", default="", choices=("", "forecast", "optimize", "evaluate", "mechanism", "empirical"))
    sp_frec.add_argument("--discipline", default="", help="bio-med | phys-eng | energy-env | mat-chem | ai-comp | inter-soc")
    sp_frec.add_argument("--scene", default="", help="Contest scene, e.g. 国赛, 美赛, 华为杯")
    sp_frec.add_argument("--contact-sheet", action="store_true", help="Also attempt to stitch a 3x2 CNS visual contact sheet")
    sp_frec.add_argument("--workspace", default="")
    sp_frec.add_argument("--figure-name", default="", help="Confirmed target figure stem")
    sp_frec.add_argument("--json", action="store_true")
    sp_frec.set_defaults(func=_cmd_figure_recommend)

    sp_fg = fig_sub.add_parser("get", help="Get diagram template source (.drawio/.html) and preview PNG")
    sp_fg.add_argument("template_id")
    sp_fg.add_argument("--palette", default="auto")
    sp_fg.add_argument("--workspace", default=".")
    sp_fg.add_argument("--no-source", action="store_true")
    sp_fg.set_defaults(func=_cmd_figure_get)

    sp_fe = fig_sub.add_parser("export-drawio", help="Export .drawio file to cropped PNG or PDF")
    sp_fe.add_argument("input")
    sp_fe.add_argument("--output", default="")
    sp_fe.add_argument("--format", default="png", choices=("png", "pdf"))
    sp_fe.add_argument("--scale", type=int, default=4)
    sp_fe.set_defaults(func=_cmd_figure_export_drawio)

    sp_fp = fig_sub.add_parser("export-pptx", help="Export HTML diagram to native editable PowerPoint (.pptx)")
    sp_fp.add_argument("input", help="Source HTML figure file, e.g. figures/fig_roadmap.html")
    sp_fp.add_argument("--output", default="", help="Output .pptx path")
    sp_fp.add_argument("--no-render-math", action="store_true", help="Skip offline Temml math rendering")
    sp_fp.add_argument("--math-fallback", default="png", choices=("png", "text"), help="Complex math strategy (default: png 3x transparent inset)")
    sp_fp.add_argument("--width-in", type=float, default=10.0, help="Slide width in inches (default: 10.0)")
    sp_fp.add_argument("--json", action="store_true")
    sp_fp.set_defaults(func=_cmd_figure_export_pptx)

    sp_fgr = fig_sub.add_parser("grid-overlay", help="Overlay a 0-100%% coordinate ruler grid on a clean 3D base image for anchor picking")
    sp_fgr.add_argument("image", help="Path to clean zero-text 3D base image (.png/.jpg/.webp)")
    sp_fgr.add_argument("--output", default="", help="Optional output preview grid PNG path")
    sp_fgr.add_argument("--step", type=int, default=10, help="Major grid interval in percent (default: 10)")
    sp_fgr.add_argument("--json", action="store_true")
    sp_fgr.set_defaults(func=_cmd_figure_grid_overlay)

    sp_f3d = fig_sub.add_parser("build-3d-overlay", help="Compile declarative 3D mechanism overlay JSON into HTML + optional vector PDF & native PPTX")
    sp_f3d.add_argument("spec_json", help="Declarative JSON spec describing base_image, arrows, labels (with <sub>/<sup>), and legend")
    sp_f3d.add_argument("--output", default="", help="Output HTML path (default: same stem as spec_json)")
    sp_f3d.add_argument("--export-pdf", action="store_true", help="Also export cropped vector-annotated PDF via Playwright")
    sp_f3d.add_argument("--export-pptx", action="store_true", help="Also export native editable PowerPoint (.pptx)")
    sp_f3d.add_argument("--no-embed-base", action="store_true", help="Link base image via file URI instead of embedding base64")
    sp_f3d.add_argument("--math-fallback", default="png", choices=("png", "text"))
    sp_f3d.add_argument("--json", action="store_true")
    sp_f3d.set_defaults(func=_cmd_figure_build_3d_overlay)

    sp_flv = fig_sub.add_parser("list-variants", help="List multi-type figure variants under figures/_variants/")
    sp_flv.add_argument("--workspace", default=".")
    sp_flv.add_argument("--json", action="store_true")
    sp_flv.set_defaults(func=_cmd_figure_list_variants)

    sp_fpv = fig_sub.add_parser("pick-variant", help="Promote chosen variant index from figures/_variants/<figure>/<index>.* into figures/<figure>.*")
    sp_fpv.add_argument("figure_name", help="Target figure stem without extension, e.g. fig_q1_result")
    sp_fpv.add_argument("index", help="1-based variant index to promote, e.g. 1, 2, 3")
    sp_fpv.add_argument("--workspace", default=".")
    sp_fpv.add_argument("--json", action="store_true")
    sp_fpv.set_defaults(func=_cmd_figure_pick_variant)

    sp_gi = fig_sub.add_parser("gen-image", help="Run gpt_image.py (supports --auto-refine --doc-type competition|journal|thesis|report|slides|draft --max-retries 2)")
    sp_gi.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_gi.set_defaults(func=_cmd_figure_gen_image)

    # ref
    sp_ref = sub.add_parser("ref", help="Pick deduplicated composition references (AI top-venue + CC-BY CNS)")
    ref_sub = sp_ref.add_subparsers(dest="ref_action", required=True)
    sp_rc = ref_sub.add_parser("candidates", help="Draw 6 candidates and render 3x2 contact sheet")
    sp_rc.add_argument("figure_name", help="Target figure name, e.g. fig_arch_overview")
    sp_rc.add_argument("--workspace", default=".")
    sp_rc.add_argument("--kind", default="architecture", choices=("architecture", "method"))
    sp_rc.add_argument("--shape", default="wide", choices=("wide", "square"))
    sp_rc.add_argument("--round", type=int, default=1)
    sp_rc.add_argument("--domain", default="auto", choices=("auto", "ai", "cns"))
    sp_rc.add_argument("--discipline", default="", help="bio-med | phys-eng | energy-env | mat-chem | ai-comp | inter-soc")
    sp_rc.add_argument("--license-policy", default="cc-by", choices=("cc-by", "preview-only", "all"))
    sp_rc.add_argument("--query", default="", help="Semantic keywords for Top-30 pool ranking, e.g. '多目标 帕累托 双流'")
    sp_rc.add_argument("--layout", default="", help="Preferred topology layout tag, e.g. twin_streams, flow_drilldown, parallel_lanes")
    sp_rc.add_argument("--json", action="store_true")
    sp_rc.set_defaults(func=_cmd_ref_candidates)

    sp_ru = ref_sub.add_parser("use", help="Select a candidate reference ID for the figure")
    sp_ru.add_argument("figure_name")
    sp_ru.add_argument("ref_id")
    sp_ru.add_argument("--workspace", default=".")
    sp_ru.add_argument("--license-policy", default="cc-by", choices=("cc-by", "preview-only", "all"))
    sp_ru.add_argument("--json", action="store_true")
    sp_ru.set_defaults(func=_cmd_ref_use)

    # cns (offline CNS paper figure gallery: audited palettes + multi-panel layout playbooks)
    sp_cns = sub.add_parser("cns", help="Search 13,048 offline CNS journal figures, layout playbooks & audited palettes")
    cns_sub = sp_cns.add_subparsers(dest="cns_action", required=True)
    sp_cs = cns_sub.add_parser("search", help="Search CNS Hero & Result figure layout playbooks offline")
    sp_cs.add_argument("query", nargs="*")
    sp_cs.add_argument("--section", default="all", choices=("all", "hero", "results"))
    sp_cs.add_argument("--discipline", default="")
    sp_cs.add_argument("--pattern", default="")
    sp_cs.add_argument("--panels", type=int, default=0, help="Minimum multi-panel count (e.g. 3)")
    sp_cs.add_argument("--curated-only", action="store_true")
    sp_cs.add_argument("--cc-by-only", action="store_true")
    sp_cs.add_argument("--contact-sheet", action="store_true", help="Fetch top 6 CNS thumbnails online and stitch a 3x2 contact sheet PNG")
    sp_cs.add_argument("--workspace", default="", help="Workspace directory for caching contact sheet under _tmp/cns_preview/")
    sp_cs.add_argument("--limit", type=int, default=6)
    sp_cs.add_argument("--json", action="store_true")
    sp_cs.set_defaults(func=_cmd_cns_search)

    sp_cp = cns_sub.add_parser("palettes", help="List or inspect offline WCAG/grayscale-audited CNS palettes")
    sp_cp.add_argument("palette_id", nargs="?", default="")
    sp_cp.add_argument("--discipline", default="")
    sp_cp.add_argument("--tier", default="", choices=("", "curated", "synthesized"))
    sp_cp.add_argument("--colorblind-only", action="store_true")
    sp_cp.add_argument("--json", action="store_true")
    sp_cp.set_defaults(func=_cmd_cns_palettes)

    # scholar & arxiv
    sp_sch = sub.add_parser("scholar", help="Academic search & real BibTeX fetcher (scholar_fetch.py)")
    sp_sch.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_sch.set_defaults(func=lambda a: _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "scholar_fetch.py", a.extra_args))

    sp_arx = sub.add_parser("arxiv", help="arXiv search & PDF download (arxiv_fetch.py)")
    sp_arx.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_arx.set_defaults(func=lambda a: _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "arxiv_fetch.py", a.extra_args))

    # docx
    sp_dx = sub.add_parser("docx", help="Chinese/English academic Word (.docx) export, precheck, and template fill")
    dx_sub = sp_dx.add_subparsers(dest="dx_action", required=True)
    sp_dxe = dx_sub.add_parser("export", help="Convert Markdown paper to formatted Word .docx")
    sp_dxe.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_dxe.set_defaults(func=lambda a: _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "docx_export.py", a.extra_args))

    sp_dxp = dx_sub.add_parser("precheck", help="Check Markdown traps before Word export")
    sp_dxp.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_dxp.set_defaults(func=lambda a: _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "docx_precheck.py", a.extra_args))

    sp_dxw = dx_sub.add_parser("words", help="Count chapter & body words consistently")
    sp_dxw.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_dxw.set_defaults(func=lambda a: _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "count_chapter_words.py", a.extra_args))

    sp_dxa = dx_sub.add_parser("analyze", help="Analyze user .docx template placeholders")
    sp_dxa.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_dxa.set_defaults(func=lambda a: _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "docx_template_analyze.py", a.extra_args))

    sp_dxf = dx_sub.add_parser("fill", help="Fill Markdown content into user .docx template")
    sp_dxf.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_dxf.set_defaults(func=lambda a: _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "docx_template_fill.py", a.extra_args))

    sp_dxpr = dx_sub.add_parser("profiles", help="List bundled DOCX style profiles")
    sp_dxpr.add_argument("--json", action="store_true")
    sp_dxpr.set_defaults(func=lambda a: (_print_json(assets.list_docx_profiles()) if a.json else [print(f"{x['id']:28s} {x['file']}") for x in assets.list_docx_profiles()], 0)[1])

    # compile
    sp_cmp = sub.add_parser("compile", help="Compile LaTeX competition paper (xelatex/pdflatex + bibtex)")
    sp_cmp.add_argument("workspace", nargs="?", default=".")
    sp_cmp.add_argument("--engine", default="", choices=("", "xelatex", "pdflatex", "lualatex"))
    sp_cmp.add_argument("--async-mode", "--async", action="store_true")
    sp_cmp.add_argument("--timeout-seconds", type=int, default=1800)
    sp_cmp.add_argument("--main", default="paper/main.tex")
    sp_cmp.add_argument("--json", action="store_true")
    sp_cmp.set_defaults(func=_cmd_compile)

    # vision
    sp_vis = sub.add_parser("vision", help="Visual figure QC (data/drawio/tikz) and ledger status")
    vis_sub = sp_vis.add_subparsers(dest="vis_action", required=True)
    sp_vc = vis_sub.add_parser("check", help="Run visual check on figures")
    sp_vc.add_argument("kind", choices=("data", "drawio", "tikz"))
    sp_vc.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_vc.set_defaults(
        func=lambda a: _cmd_passthrough(
            paths.VENDOR_TOOLS_DIR / {
                "data": "data_fig_vision_check.py",
                "drawio": "drawio_vision_check.py",
                "tikz": "tikz_vision_check.py",
            }[a.kind],
            a.extra_args,
        )
    )
    sp_vs = vis_sub.add_parser("status", help="Inspect vision QC ledger status")
    sp_vs.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_vs.set_defaults(func=lambda a: _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "vision_ledger.py", ["status", *a.extra_args]))

    # review
    sp_rev = sub.add_parser("review", help="External reviewer model (sync or async start/status)")
    rev_sub = sp_rev.add_subparsers(dest="review_action", required=True)
    for act in ("run", "start"):
        sr = rev_sub.add_parser(act, help=f"{'Synchronously run' if act == 'run' else 'Asynchronously start'} external LLM review")
        sr.add_argument("--prompt", default="")
        sr.add_argument("--prompt-file", default="")
        sr.add_argument("--system", default="")
        sr.add_argument("--thread-file", default="")
        sr.add_argument("--review-doc", default="")
        sr.add_argument("--workspace", default=".", help="Project directory for service permissions")
        sr.add_argument("--timeout", type=int, default=None)
        sr.add_argument("--json", action="store_true")
        sr.set_defaults(func=_cmd_review)
    srs = rev_sub.add_parser("status", help="Poll async review job status")
    srs.add_argument("job_id")
    srs.set_defaults(func=_cmd_review)

    # gate
    sp_g = sub.add_parser("gate", help="Run stage quality gate (analysis/modeling/code/figures/writing/compile/all)")
    sp_g.add_argument("stage", choices=("analysis", "modeling", "code", "figures", "writing", "compile", "all"))
    sp_g.add_argument("--workspace", default=".")
    sp_g.add_argument("--sync-utils", action="store_true", help="Back up and refresh unchanged legacy helpers")
    sp_g.add_argument("--json", action="store_true")
    sp_g.set_defaults(func=_cmd_gate)

    # impact (change-impact ripple audit & cross-artifact consistency)
    sp_imp = sub.add_parser("impact", help="Full-chain change-impact ripple audit & cross-artifact sync check")
    imp_sub = sp_imp.add_subparsers(dest="impact_action", required=True)
    sp_is = imp_sub.add_parser("snapshot", help="Record artifact fingerprints in .mh/artifact_fingerprints.json")
    sp_is.add_argument("--workspace", default=".")
    sp_is.add_argument("--json", action="store_true")
    sp_is.set_defaults(func=_cmd_impact)

    sp_ic = imp_sub.add_parser("check", help="Detect modified files, print ripple checklist, and run cross-artifact sync audit")
    sp_ic.add_argument("--workspace", default=".")
    sp_ic.add_argument("--changed", action="append", default=[], help="Explicit modified file path(s)")
    sp_ic.add_argument("--json", action="store_true")
    sp_ic.set_defaults(func=_cmd_impact)

    sp_icons = imp_sub.add_parser("consistency", help="Hard check: broken figure refs, orphan core figures, Abstract-vs-Body numeric sync")
    sp_icons.add_argument("--workspace", default=".")
    sp_icons.add_argument("--json", action="store_true")
    sp_icons.set_defaults(func=_cmd_impact)

    # model (HMML-Lite 96-method KB, 32 pure-Python algorithms, 6-dim risk probe & SymPy math sanity)
    sp_mod = sub.add_parser("model", help="Search/recommend 96 HMML-Lite methods, list 32 Python algorithms, run 6-dim risk probe & SymPy sanity")
    mod_sub = sp_mod.add_subparsers(dest="model_action", required=True)
    lab=mod_sub.add_parser("examine",help="Inspect local solvers or recompute a scientific challenge")
    group=lab.add_mutually_exclusive_group()
    group.add_argument("--payload",help="Local JSON with kind, inputs and optional claim")
    group.add_argument("--function",help="Show a helper's signature and contract")
    lab.set_defaults(func=_cmd_model)
    triage=mod_sub.add_parser("triage",help="Compare topic fit, evidence availability and hard constraints")
    triage.add_argument("--payload",required=True,help="JSON of topics, goal, team and optional hours")
    triage.add_argument("--json",action="store_true")
    triage.set_defaults(func=_cmd_model)

    sp_mcat = mod_sub.add_parser("catalog", help="Print compact Progressive-Disclosure L1 Catalog of all 96 methods + 32 Python algorithms")
    sp_mcat.add_argument("--domain", default="")
    sp_mcat.add_argument("--json", action="store_true")
    sp_mcat.set_defaults(func=_cmd_model)

    sp_ms = mod_sub.add_parser("search", help="Search the 96-method HMML-Lite knowledge base (hybrid BM25 + 6-dim facets)")
    sp_ms.add_argument("query", nargs="*")
    sp_ms.add_argument("--domain", default="")
    sp_ms.add_argument("--task-family", default="")
    sp_ms.add_argument("--decision-type", default="", choices=("", "continuous", "discrete_integer", "routing_sequence", "allocation", "none_estimation"))
    sp_ms.add_argument("--objective-count", default="", choices=("", "single", "multi"))
    sp_ms.add_argument("--uncertainty-mode", default="", choices=("", "deterministic", "stochastic", "robust_interval", "game_strategic"))
    sp_ms.add_argument("--data-structure", default="", choices=("", "tabular", "time_series", "panel", "spatial", "graph", "no_data_mechanistic", "pairwise_matrix"))
    sp_ms.add_argument("--profile",help="Data profile JSON with optional conditions")
    sp_ms.add_argument("--sample-size", type=int, default=None)
    sp_ms.add_argument("--role-tier", default="")
    sp_ms.add_argument("--limit", type=int, default=10)
    sp_ms.add_argument("--json", action="store_true")
    sp_ms.set_defaults(func=_cmd_model)

    sp_mg = mod_sub.add_parser("get", help="Get full Method Card JSON + live reflected Python algorithm API contract")
    sp_mg.add_argument("method_id")
    sp_mg.add_argument("--workspace", help="Include linked, checked private page pointers for this project")
    sp_mg.add_argument("--exclude-family",action="append",default=[])
    sp_mg.set_defaults(func=_cmd_model)

    sp_mr = mod_sub.add_parser("recommend", help="One-stop modeling router: Baseline + Primary + Fallback + API contracts + pre-risks")
    sp_mr.add_argument("query", nargs="*")
    sp_mr.add_argument("--domain", default="")
    sp_mr.add_argument("--task-family", default="")
    sp_mr.add_argument("--decision-type", default="", choices=("", "continuous", "discrete_integer", "routing_sequence", "allocation", "none_estimation"))
    sp_mr.add_argument("--objective-count", default="", choices=("", "single", "multi"))
    sp_mr.add_argument("--uncertainty-mode", default="", choices=("", "deterministic", "stochastic", "robust_interval", "game_strategic"))
    sp_mr.add_argument("--data-structure", default="", choices=("", "tabular", "time_series", "panel", "spatial", "graph", "no_data_mechanistic", "pairwise_matrix"))
    sp_mr.add_argument("--profile",help="Data profile JSON with optional conditions")
    sp_mr.add_argument("--sample-size", type=int, default=None)
    sp_mr.add_argument("--workspace", default="")
    sp_mr.add_argument("--limit", type=int, default=3)
    sp_mr.add_argument("--json", action="store_true")
    sp_mr.set_defaults(func=_cmd_model)

    sp_mal = mod_sub.add_parser("algo-list", help="List 32 verified pure-Python modeling algorithm functions in vendor/algorithms/")
    sp_mal.add_argument("--domain", default="")
    sp_mal.add_argument("--json", action="store_true")
    sp_mal.set_defaults(func=_cmd_model)

    sp_mas = mod_sub.add_parser("algo-spec", help="Inspect live reflected signature, return-key schema, pitfalls & runnable snippet for an algorithm")
    sp_mas.add_argument("algo_ref", help="e.g. dea_ccr_efficiency or eval_weights.dea_ccr_efficiency")
    sp_mas.add_argument("--json", action="store_true")
    sp_mas.set_defaults(func=_cmd_model)

    sp_mpr = mod_sub.add_parser("probe", help="Run 6-dimension modeling risk probe (writes MODEL_RISK_PROBE.json)")
    sp_mpr.add_argument("--workspace", default=".")
    sp_mpr.add_argument("--no-write", action="store_true")
    sp_mpr.add_argument("--json", action="store_true")
    sp_mpr.set_defaults(func=_cmd_model)

    sp_msan = mod_sub.add_parser("sanity", help="Run SymPy dimensional homogeneity & algebraic conservation invariant check")
    sp_msan.add_argument("--workspace", default=".")
    sp_msan.add_argument("--json", action="store_true")
    sp_msan.set_defaults(func=_cmd_model)

    # decide (Human Gate decisions & DECISION_LOG.md)
    sp_dec = sub.add_parser("decide", help="Manage Human Gate modeling decisions (DECISION_LOG.md + .mh/decisions.json)")
    dec_sub = sp_dec.add_subparsers(dest="decide_action", required=True)

    sp_dl = dec_sub.add_parser("list", help="List pending and finalized modeling decisions")
    sp_dl.add_argument("--workspace", default=".")
    sp_dl.add_argument("--json", action="store_true")
    sp_dl.set_defaults(func=_cmd_decide)

    sp_dp = dec_sub.add_parser("propose", help="Propose a Human Gate decision with candidate options")
    sp_dp.add_argument("decision_id")
    sp_dp.add_argument("--stage", default="modeling")
    sp_dp.add_argument("--title", default="")
    sp_dp.add_argument("--question", default="")
    sp_dp.add_argument("--options-json", default="[]", help="JSON array of {id, label, pros, cons, risk_level}")
    sp_dp.add_argument("--recommended", default="")
    sp_dp.add_argument("--context", default="")
    sp_dp.add_argument("--workspace", default=".")
    sp_dp.add_argument("--json", action="store_true")
    sp_dp.set_defaults(func=_cmd_decide)

    sp_dc = dec_sub.add_parser("choose", help="Finalize a decision option and sync DECISION_LOG.md")
    sp_dc.add_argument("decision_id")
    sp_dc.add_argument("option")
    sp_dc.add_argument("--rationale", default="")
    sp_dc.add_argument("--actor", default="user")
    sp_dc.add_argument("--stage", default="modeling")
    sp_dc.add_argument("--title", default="")
    sp_dc.add_argument("--workspace", default=".")
    sp_dc.add_argument("--json", action="store_true")
    sp_dc.set_defaults(func=_cmd_decide)

    # exp (Versioned Experiment Ledger & Baseline vs Improved Arena)
    sp_exp = sub.add_parser("exp", help="Log, compare, and promote Baseline/Improved/Final experiments (EXPERIMENT_LEDGER.jsonl)")
    exp_sub = sp_exp.add_subparsers(dest="exp_action", required=True)

    sp_el = exp_sub.add_parser("log", help="Append an immutable experiment run entry to EXPERIMENT_LEDGER.jsonl")
    sp_el.add_argument("subproblem", help="Subproblem id, e.g. q1, q2")
    sp_el.add_argument("role", choices=experiments._VALID_ROLES)
    sp_el.add_argument("method_id", help="Method ID from HMML-Lite KB or custom identifier")
    sp_el.add_argument("--metrics", required=True, help="JSON object of quantitative metrics, e.g. '{\"rmse\": 0.12}'")
    sp_el.add_argument("--artifact", action="append", default=[], help="Repeat for each workspace-relative result or calibration file")
    sp_el.add_argument("--code-file", default="")
    sp_el.add_argument("--data-file", default="")
    sp_el.add_argument("--seed", type=int, default=42)
    sp_el.add_argument("--infeasible", action="store_true", help="Mark run constraints_ok=False")
    sp_el.add_argument("--max-violation", type=float, default=0.0)
    sp_el.add_argument("--runtime-sec", type=float, default=None)
    sp_el.add_argument("--notes", default="")
    sp_el.add_argument("--run-id", default="")
    sp_el.add_argument("--workspace", default=".")
    sp_el.add_argument("--json", action="store_true")
    sp_el.set_defaults(func=_cmd_exp)

    sp_els = exp_sub.add_parser("list", help="List logged experiment runs")
    sp_els.add_argument("--subproblem", default="")
    sp_els.add_argument("--role", default="")
    sp_els.add_argument("--workspace", default=".")
    sp_els.add_argument("--json", action="store_true")
    sp_els.set_defaults(func=_cmd_exp)

    sp_ec = exp_sub.add_parser("compare", help="Compare all runs for a subproblem vs Baseline and write problem_N_arena.json")
    sp_ec.add_argument("subproblem")
    sp_ec.add_argument("--primary-metric", default="")
    sp_ec.add_argument("--higher-is-better", action="store_true")
    sp_ec.add_argument("--workspace", default=".")
    sp_ec.add_argument("--json", action="store_true")
    sp_ec.set_defaults(func=_cmd_exp)

    sp_ep = exp_sub.add_parser("promote", help="Promote a feasible run_id to official `final` status for its subproblem")
    sp_ep.add_argument("run_id")
    sp_ep.add_argument("--notes", default="")
    for experiment_parser in (sp_ec, sp_ep):
        experiment_parser.add_argument("--diagnostic-baseline", default="", help="Explain an infeasible control. Never compute gains against it.")
    sp_ep.add_argument("--workspace", default=".")
    sp_ep.add_argument("--json", action="store_true")
    sp_ep.set_defaults(func=_cmd_exp)

    # verify (CLAIM_TRACE.md & PARAMETER_SOURCES.json audit)
    sp_ver = sub.add_parser("verify", help="Verify paper claim traceability and parameter source L1-L4 compliance")
    ver_sub = sp_ver.add_subparsers(dest="verify_action", required=True)
    sp_vc2 = ver_sub.add_parser("claims", help="Verify CLAIM_TRACE.md & PARAMETER_SOURCES.json against ledger & manuscript")
    sp_vc2.add_argument("--workspace", default=".")
    sp_vc2.add_argument("--json", action="store_true")
    sp_vc2.set_defaults(func=_cmd_verify)

    # eval (ModelingBench-Mini & ModelingJudge 100-point rubric)
    sp_ev = sub.add_parser("eval", help="List ModelingBench-Mini cases or score a workspace with ModelingJudge (100-pt rubric)")
    ev_sub = sp_ev.add_subparsers(dest="eval_action", required=True)
    sp_evl = ev_sub.add_parser("list", help="List the 6-domain ModelingBench-Mini benchmark cases")
    sp_evl.add_argument("--json", action="store_true")
    sp_evl.set_defaults(func=_cmd_eval)
    sp_evr = ev_sub.add_parser("run", help="Report engineering coverage and unresolved delivery evidence")
    sp_evr.add_argument("--workspace", default=".")
    sp_evr.add_argument("--json", action="store_true")
    sp_evr.set_defaults(func=_cmd_eval)
    sp_evret = ev_sub.add_parser("retrieval", help="Run quantitative Recall@3 / Recall@5 / MRR / misroute-rate benchmark on the Retrieval Golden Set")
    sp_evret.add_argument("--json", action="store_true")
    sp_evret.set_defaults(func=_cmd_eval)

    # script escape hatch
    sp_sc = sub.add_parser("script", help="List or run any vendored tool or shared-script directly")
    sc_sub = sp_sc.add_subparsers(dest="sc_action", required=True)
    sp_scl = sc_sub.add_parser("list", help="List all vendored Python scripts")
    sp_scl.set_defaults(func=_cmd_script_list)
    sp_scr = sc_sub.add_parser("run", help="Run a vendored script with kit environment")
    sp_scr.add_argument("name", help="Script name, e.g. facts_audit or tools/venue_submission_check")
    sp_scr.add_argument("--workspace", default="")
    sp_scr.add_argument("script_args", nargs=argparse.REMAINDER)
    sp_scr.set_defaults(func=_cmd_script_run)

    # install-skills
    sp_ins = sub.add_parser("install-skills", help="Install cleaned Agent Skills into Antigravity / DSH / Claude / Codex / Cursor / Agents")
    sp_ins.add_argument("--target", default="agents", choices=installer.ALL_TARGETS)
    sp_ins.add_argument("--packs", default="core,writing,figures", help="Comma-separated: core,writing,figures")
    sp_ins.add_argument("--dest", default="", help="Override destination skills directory")
    sp_ins.add_argument("--dry-run", action="store_true")
    sp_ins.add_argument("--json", action="store_true")
    sp_ins.set_defaults(func=_cmd_install_skills)

    # mcp-config
    sp_mc = sub.add_parser("mcp-config", help="Print ready-to-use MCP configuration for any supported Agent")
    sp_mc.add_argument("--target", default="generic", choices=("claude", "codex", "dsh", "antigravity", "cursor", "generic"))
    sp_mc.set_defaults(func=_cmd_mcp_config)

    # setup (one-command universal installer)
    sp_st = sub.add_parser("setup", help="One-command setup: offline/Unix runtime + global CLI + all local Agents (Claude/Codex/DSH/Antigravity/Cursor)")
    sp_st.add_argument("--check", action="store_true", help="Check agent setup and compare installed SKILL.md files without updating them")
    sp_st.add_argument("--uninstall", action="store_true", help="Cleanly remove installed skills & MCP entries from all agents")
    sp_st.add_argument("--dry-run", action="store_true")
    sp_st.add_argument("--with-texlive", action="store_true", help="Also force-extract bundled TeX Live even if host xelatex exists")
    sp_st.add_argument("--install-deps", action="store_true", help="On macOS/Linux, automatically install Python dependencies from requirements.txt")
    sp_st.add_argument("--api-url", default="", help="Optional reviewer/vision OpenAI-compatible Base URL")
    sp_st.add_argument("--api-key", default="", help="Optional reviewer/vision API Key")
    sp_st.add_argument("--model", default="", help="Optional reviewer model id")
    sp_st.add_argument("--json", action="store_true")
    sp_st.set_defaults(func=_cmd_setup)

    # python (scientific runtime)
    sp_py = sub.add_parser("python", help="Run any modeling/plotting script with the bundled 254+ package scientific Python runtime")
    sp_py.add_argument("extra_args", nargs=argparse.REMAINDER)
    sp_py.set_defaults(func=lambda a: runtime.run_python_args(a.extra_args))

    # status & progress
    sp_sta = sub.add_parser("status", help="Show live 6-stage progress bar, metrics, and artifact snapshot in terminal")
    sp_sta.add_argument("workspace", nargs="?", default=".")
    sp_sta.add_argument("--json", action="store_true")
    sp_sta.set_defaults(func=_cmd_status)

    sp_pr = sub.add_parser("progress", help="Update or inspect live 6-stage competition progress")
    pr_sub = sp_pr.add_subparsers(dest="prog_action", required=True)
    sp_prs = pr_sub.add_parser("set", help="Set stage status (updates PROGRESS.md and .mh/progress.json)")
    sp_prs.add_argument("stage", choices=progress.STAGE_IDS)
    sp_prs.add_argument("status", choices=("pending", "running", "passed", "done", "failed", "skipped"))
    sp_prs.add_argument("--workspace", default=".")
    sp_prs.add_argument("--note", default="")
    sp_prs.add_argument("--percent", type=int, default=None)
    sp_prs.add_argument("--json", action="store_true")
    sp_prs.set_defaults(func=_cmd_progress)
    sp_prsh = pr_sub.add_parser("show", help="Show progress snapshot")
    sp_prsh.add_argument("workspace", nargs="?", default=".")
    sp_prsh.add_argument("--json", action="store_true")
    sp_prsh.set_defaults(func=_cmd_progress)

    # mcp stdio server
    sp_mcp = sub.add_parser("mcp", help="Run lightweight stdio MCP server")
    sp_mcp.set_defaults(func=lambda _a: _run_mcp())

    return p


def _run_mcp() -> int:
    from .mcp_server import run_stdio_server
    run_stdio_server()
    return 0


def _dispatch_passthrough(argv: list[str]) -> int | None:
    """Intercept passthrough subcommands before argparse so arbitrary flags (--source, --body, --help) forward cleanly."""
    if not argv:
        return None
    cmd = argv[0]
    if cmd == "python":
        return runtime.run_python_args(argv[1:])
    if cmd == "scholar":
        return _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "scholar_fetch.py", argv[1:])
    if cmd == "arxiv":
        return _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "arxiv_fetch.py", argv[1:])
    if len(argv) >= 2 and cmd == "figure" and argv[1] == "gen-image":
        if "--auto-refine" in argv[2:]:
            return _cmd_figure_gen_image(argparse.Namespace(extra_args=argv[2:]))
        return _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "gpt_image.py", argv[2:])
    if len(argv) >= 2 and cmd == "docx":
        dx_map = {
            "export": "docx_export.py",
            "precheck": "docx_precheck.py",
            "words": "count_chapter_words.py",
            "analyze": "docx_template_analyze.py",
            "fill": "docx_template_fill.py",
        }
        if argv[1] in dx_map:
            return _cmd_passthrough(paths.VENDOR_TOOLS_DIR / dx_map[argv[1]], argv[2:])
    if len(argv) >= 3 and cmd == "vision" and argv[1] == "check" and argv[2] in ("data", "drawio", "tikz"):
        v_map = {
            "data": "data_fig_vision_check.py",
            "drawio": "drawio_vision_check.py",
            "tikz": "tikz_vision_check.py",
        }
        return _cmd_passthrough(paths.VENDOR_TOOLS_DIR / v_map[argv[2]], argv[3:])
    if len(argv) >= 2 and cmd == "vision" and argv[1] == "status":
        return _cmd_passthrough(paths.VENDOR_TOOLS_DIR / "vision_ledger.py", ["status", *argv[2:]])
    if len(argv) >= 3 and cmd == "script" and argv[1] == "run":
        rest = list(argv[2:])
        ws_dir = Path.cwd()
        if rest and rest[0] == "--workspace" and len(rest) >= 2:
            ws_dir = Path(rest[1]).resolve()
            rest = rest[2:]
        if not rest:
            return None
        name = rest[0]
        tail = rest[1:]
        if len(tail) >= 2 and tail[0] == "--workspace":
            ws_dir = Path(tail[1]).resolve()
            tail = tail[2:]
        ns = argparse.Namespace(name=name, workspace=str(ws_dir), script_args=tail)
        return _cmd_script_run(ns)
    return None


def main(argv: list[str] | None = None) -> int:
    raw=list(sys.argv[1:] if argv is None else argv)
    code=_dispatch(raw)
    if code==0 and raw and not set(raw)&{"--help","-h"}:
        from . import ai_usage
        try:
            ws=next((v.split("=",1)[1] for v in raw if v.startswith("--workspace=")),None)
            if not ws and "--workspace" in raw:
                ws=raw[raw.index("--workspace")+1]
            cmd=raw[0]
            sub=raw[1] if len(raw)>1 else ""
            name=cmd+"-"+sub if cmd+"-"+sub in ai_usage.OBSERVE else cmd
            action=sub if cmd in {"workflow","evidence","exp","figure"} else ""
            ai_usage.observe(ws or Path.cwd(),"cli",name,action)
        except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):
            print("工具已执行，使用记录未能保存。请手工补记并检查原文件。",file=sys.stderr)
    return code


def _dispatch(argv):
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    intercepted = _dispatch_passthrough(raw_argv)
    if intercepted is not None:
        return int(intercepted)
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    structured = args.command in ("workflow","evidence") or getattr(args,"json",False) or (
        args.command=="intake" and getattr(args,"summary",False))
    if structured and args.command in {"workflow","evidence","intake","init","gate","exp","figure","capabilities"}:
        token = _json_stream.set(sys.stdout)
        try:
            with redirect_stdout(sys.stderr):
                return int(args.func(args))
        except (ValueError, OSError, TypeError, KeyError) as exc:
            _print_json({"ok":False,"code":type(exc).__name__,"error":str(exc)})
            return 1
        finally:
            _json_stream.reset(token)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
