"""Local execution protocol. Hosts claim one task before writing and present its lease to finish.

The orchestrator runs the domain agent, this module enforces declared ownership,
dependency order, user checkpoints and artifact checks. No daemon is required.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Any
from uuid import uuid4

from . import decisions
from . import execution_checks as checks
from .execution_checks import fingerprint, local, read_json
from .execution_policy import digest, plan

ACTIONS = ("initialize", "status", "audit", "claim", "complete", "build", "approve", "fail", "takeover",
           "resume", "handoff", "build_status", "publish", "probe", "revise", "context", "transfer")


def _meta(ws, name):
    return local(ws, ".mh/" + name, internal=True)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def _lock(ws):
    """OS locks are released even when a client crashes. Do not remove the shared lock path."""
    from .local_lock import acquire
    with acquire(_meta(ws, "execution.lock")):
        yield


def _write(path, value):
    data = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    from .local_lock import atomic_write
    atomic_write(path, data, durable=path.name == "state.json")


def _resources():
    info = {"cpu_count": os.cpu_count(), "available_memory_mb": None, "gpu": "unknown"}
    try:
        import psutil
        info["available_memory_mb"] = psutil.virtual_memory().available // (1024 * 1024)
    except (ImportError, OSError):
        pass
    if "CUDA_VISIBLE_DEVICES" in os.environ:
        info["gpu"] = {"cuda_visible_devices": os.environ["CUDA_VISIBLE_DEVICES"], "verified": False}
    elif os.name == "nt":
        import winreg
        adapters = []
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}") as root:
                for i in range(winreg.QueryInfoKey(root)[0]):
                    key = winreg.EnumKey(root, i)
                    if key.isdigit():
                        with winreg.OpenKey(root, key) as adapter:
                            adapters.append(winreg.QueryValueEx(adapter, "DriverDesc")[0])
        except OSError:
            pass
        if adapters:
            info["gpu"] = {"adapters": adapters, "compute_verified": False}
    elif Path("/dev/nvidia0").exists():
        info["gpu"] = {"device": "/dev/nvidia0", "compute_verified": False}
    return info


def _budget(state, model):
    settings = model["policy"]
    now = time.time()
    elapsed = max(0, now - state["started_epoch"])
    limits = []
    minutes = settings.get("budget_minutes")
    if minutes:
        limits.append(60 * minutes - elapsed)
    raw = settings.get("deadline")
    if raw:
        deadline = datetime.fromisoformat(raw)
        if not deadline.tzinfo:
            raise ValueError("截止时间必须包含时区。")
        limits.append(deadline.timestamp() - now)
    remaining = min(limits) if limits else None
    return {**settings, "elapsed_seconds": round(elapsed, 2),
            "remaining_seconds": round(max(0, remaining), 2) if limits else None,
            "exhausted": bool(limits and remaining <= 0),
            "prioritize_required": bool(limits and remaining < 900) or settings["compute_budget"] == "economy"}


def _source(ws):
    result = {}
    for name in ("intake.json", "confirmed_plan.json"):
        path = _meta(ws, name)
        if path.exists():
            record = read_json(path)
            result[name] = digest({k: v for k, v in record.items() if k not in ("updated_at", "created_at")})
    return result


def _save(ws, state, model, event, key="", reason=""):
    """State is authoritative. The graph, artifact index and handoff are derived views."""
    state["revision"] += 1
    state["updated_at"] = _now()
    state["plan_id"] = model["id"]
    state["last_event"] = dict(action=event, task=key, reason=reason, at=state["updated_at"])
    records = state["tasks"]
    artifacts = {}
    for name, task in records.items():
        for path, sha in task.get("files", {}).items():
            row = artifacts.setdefault(path, dict(sha256=sha, consumers=[]))
            row["consumers"].append(name)
    checkpoints = _meta(ws, "checkpoints")
    checkpoints.mkdir(exist_ok=True)
    task_graph = dict(plan_id=model["id"], nodes=list(model["tasks"]), edges=[
        {"from": dep, "to": name} for name, rule in model["tasks"].items() for dep in rule["depends_on"]
    ])
    _write(_meta(ws, "execution_plan.json"), model)
    _write(_meta(ws, "task_graph.json"), task_graph)
    from . import coordination
    compact=coordination.reduced_state(ws,read_json(_meta(ws,"writing_spec.json")),state)
    _write(_meta(ws,"compact_state.json"),compact)
    _write(_meta(ws, "artifacts.json"), {"revision": state["revision"], "artifacts": artifacts})
    lines = ["# 执行交接", "", f"更新于 {state['updated_at']}，第 {state['revision']} 次记录。", "",
             "使用 status 查看可领取任务及最新预算。接手运行中任务要显式调用 takeover。",
             "模型合同与已通过的上游文件只读。修改后先用 resume 核对受影响的任务。", ""]
    if state.get("handoff"):
        lines.extend([state["handoff"], ""])
    for name, rule in model["tasks"].items():
        task = records[name]
        note = task.get("reason") or task.get("note") or ""
        lines.append(f"- {name} [{task['status']}] {task.get('owner', '')} {note}")
        if name in compact["returns"]:
            lines.append("  已验收摘要 "+compact["returns"][name][:12]+"。用 context 的 return_task 单独读取。")
        if task["status"] != "done":
            lines.append("  " + rule["acceptance"] + " " + "、".join(rule["outputs"]))
    _write(_meta(ws, "handoff.md"), "\n".join(lines) + "\n")
    state.pop("checksum", None)
    state["checksum"] = digest(state)
    _write(_meta(ws, f"checkpoints/{state['revision']:06d}.json"), state)
    _write(_meta(ws, "state.json"), state)


def _checked_state(path):
    state = read_json(path)
    signature = state.pop("checksum", None)
    if not signature or signature != digest(state):
        raise ValueError("state.json 摘要不符，请核对 checkpoints 中保留的执行记录。")
    state["checksum"] = signature
    return state


def _load(ws, action):
    """Only explicit resume can recover from a missing or broken committed state."""
    path = _meta(ws, "state.json")
    if path.exists():
        try:
            return _checked_state(path), None
        except ValueError:
            if action != "resume":
                raise
    directory = _meta(ws, "checkpoints")
    versions = sorted((int(p.stem), p.name) for p in directory.glob("*.json")
                      if p.stem.isascii() and p.stem.isdigit() and len(p.stem) <= 16)
    if not versions:
        if path.exists():
            raise ValueError("执行状态损坏，未找到有效检查点。")
        return None, None
    if action != "resume":
        raise ValueError("缺少 state.json，请执行 resume 从检查点恢复。")
    for revision, name in reversed(versions):
        try:
            state = _checked_state(_meta(ws, "checkpoints/" + name))
        except (ValueError, OSError):
            continue
        if revision != state.get("revision") or state.get("version") != 2:
            continue
        # Never reuse a revision number or resurrect a superseded writer.
        state["revision"] = versions[-1][0]
        for task in state["tasks"].values():
            if task["status"] == "running":
                _stop(task, "从检查点恢复，旧写入凭据已失效。")
                task.update(status="failed", reason="请确认原执行者已停止后重新领取。")
        return state, name
    raise ValueError("没有通过摘要校验的执行检查点。")


def _stale(rec, reason):
    if rec["status"] == "running":
        rec["blocked_reason"] = reason
    else:
        rec.update(status="stale", reason=reason)


def _align(state, model):
    old = state["tasks"]
    state["tasks"] = {}
    for key, rule in model["tasks"].items():
        task = old.get(key, {"status": "pending", "attempts": 0, "duration_seconds": 0.0})
        if task.get("contract") != rule["contract"] and task["status"] != "pending":
            task.update(status="stale", reason="已确认的任务约定发生变化。")
            task.pop("lease", None)
        task["contract"] = rule["contract"]
        state["tasks"][key] = task


def _fingerprints(ws, names, cache):
    result = {}
    for name in names:
        if name not in cache:
            path = local(ws, name)
            if name in ("MODEL_DESIGN.json","MATH_SANITY_SPEC.json","SUBPROBLEM_DAG.json",
                        "PROBLEM_FACTS.json","DATA_SOURCES.json"):
                cache[name] = digest(checks.read_json(path))
            elif name == "PARAMETER_SOURCES.json":
                params = checks.read_json(path)
                for row in params.get("parameters", []):
                    if isinstance(row, dict):
                        row.pop("sensitivity_tested", None)
                cache[name] = digest(params)
            elif name in ("MODELING_REPORT.md","PROBLEM_ANALYSIS.md","DATA_AUDIT.md","TOPIC_PLAN.md"):
                # Universal newline decoding preserves paragraphs, code indentation and math.
                source = path.read_text(encoding="utf-8-sig")
                cache[name] = digest(source.rstrip("\n"))
            else:
                cache[name] = fingerprint(path)
        result[name] = cache[name]
    return result


def _layout_digest(path):
    from .tex_layout import signature
    return signature(path)


def _layout_change(ws, task, changed, actual, compiler):
    """Keep editorial decisions only while all semantic hashes are unchanged."""
    if compiler.get("status") not in ("running", "failed", "done", "awaiting_approval", "pending", "stale"):
        return False
    known = task.get("layout_digests", {})
    if not all(name in known and _layout_digest(local(ws, name)) == known[name] for name in changed):
        return False
    if compiler.get("status") in ("done", "awaiting_approval"):
        _stale(compiler, "版式已调整，需重新编译并查看最终渲染页面。")
    for name in changed:
        task.setdefault("layout_revisions", []).append({
            "file": name, "before": task["files"][name], "after": actual[name], "at": _now(), "proof": known[name],
        })
        task["files"][name] = actual[name]
    return True


def _reference_hash(spec, key):
    """Fingerprint external inputs only for the stages using them, without copying data."""
    answers = spec["intake"]
    raw = None
    if key == "analysis" and answers.get("rules_documents"):
        from .startup import _local_file
        rules = {}
        for name in answers["rules_documents"]:
            path = Path(name)
            if not path.is_file() or not _local_file(path):
                raise ValueError("当届规则依据已失效，请复核原件和条款。")
            rules[name] = fingerprint(path)
        return digest(rules)
    if key == "data" and answers.get("data_copy_policy")=="reference_only":
        if answers["data_source"] not in ("workspace_data", "pasted", "none"):
            raw = answers["data_source"]
    if key == "writing":
        raw = answers.get("writing_reference")
        if isinstance(raw,dict):
            raw=raw["path"]
    if not raw:
        return ""
    source = Path(raw)
    if source.is_file():
        return fingerprint(source)
    if not source.is_dir():
        raise ValueError(f"外部来源已失效 {source.name}")
    return digest({file.relative_to(source).as_posix():fingerprint(file) for file in source.rglob("*")
                   if file.is_file() and not file.is_symlink() and file.stat().st_size and
                   file.resolve().is_relative_to(source)})


def _gather(ws, rule, spec, state):
    """Keep later validation and visualization outputs out of the solver's contract."""
    key = rule["id"]
    excluded = set()
    if key == "solve":
        for name, record in state["tasks"].items():
            if name != "solve" and not name.startswith(("solve.","solve_and_plot.")):
                excluded.update(path.casefold() for path in record.get("extra", []))
    rec = state["tasks"][key]
    files = set(checks.gather(ws, rule, spec, excluded=excluded))
    # Bind all existing solver helpers and results, including undeclared imports.
    # _refresh ignores later additions but never ignores a changed bound file.
    for root in rec.get("output_dirs", []):
        paths = checks._files(ws, root)
        if not paths:
            raise ValueError(f"已保留的输出目录没有产物 {root}")
        files.update(paths)
    return files | set(rec.get("extra", []))


def _refresh(ws, spec, state, model):
    """Transitive invalidation in topological order. The audit path only changes memory."""
    _align(state, model)
    cache = {}
    items = state["tasks"]
    for key, rule in model["tasks"].items():
        task = items[key]
        if task["status"] not in ("done", "awaiting_approval", "running"):
            continue
        blocked = [dep for dep in rule["depends_on"] if items[dep]["status"] != "done"]
        if blocked:
            _stale(task, "上游待复核 " + ", ".join(blocked))
            continue
        try:
            if task.get("delegated") and task["status"]!="running":
                if not task.get("summary") or task.get("summary_sha256")!=digest(task["summary"]):
                    raise ValueError("交接摘要缺失或已更改。")
            if _reference_hash(spec, key) != task.get("source_hash",""):
                raise ValueError("引用的外部输入已经变化。")
            files = task.get("inputs", {})
            if task["status"] != "running":
                if not task.get("verified_at") or (rule["stage"] and "gate" not in task.get("checks", {})):
                    raise ValueError("缺少验收记录。")
                files = {**files, **task["files"]}
                observed = _gather(ws, rule, spec, state)
                if key == "solve":
                    # Later validators and plotters may add their own scripts.
                    observed = {f for f in observed if not f.startswith(("code/", "results/")) or f in files}
                expected = task["files"].keys()
                if key != "delivery":
                    # Exports have their own final audit. A declared read is still binding.
                    expected = {f for f in expected if not checks.derived(f)}
                    observed = {f for f in observed if not checks.derived(f)}
                    files = {f: h for f, h in files.items() if f in task.get("inputs", {}) or not checks.derived(f)}
                if observed != expected:
                    raise ValueError("产物或输入清单已变化。")
                if key == "delivery":
                    checks.check_evidence(ws, spec)
                if key == "validation" and any(task.get("checks", {}).get(k) for k in ("validators", "simulation", "research")):
                    # A revised source log or proof review must invalidate downstream tasks.
                    # Registering unrelated figures and comparisons must not.
                    checks.verify(ws, spec, rule, rule["outputs"])
                if key == "figures":
                    review = _meta(ws,"figure_review.json")
                    if (fingerprint(review) if review.is_file() else "") != task.get("figure_review",""):
                        raise ValueError("科研图分析依据已变化。")
                    choice = _meta(ws, "figure_variants.json")
                    if (fingerprint(choice) if choice.is_file() else "") != task.get("selection", ""):
                        raise ValueError("选图记录已变化。")
                if task["status"] == "done" and rule["requires_approval"]:
                    decision = task.get("approval")
                    records = read_json(_meta(ws, "decisions.json")).get("decisions", [])
                    if not decision or decision not in records:
                        raise ValueError("用户确认记录需重新核对。")
            actual = _fingerprints(ws, files, cache)
            # A legacy hash is accepted for migration only when the bytes still match.
            if "fingerprint_version" not in task:
                for f in files:
                    if files[f] != actual[f] and fingerprint(local(ws,f)) == files[f]:
                        actual[f] = files[f]
            changed = [f for f in files if files[f] != actual[f]]
            if changed and key in ("review", "compile"):
                for row in items.get("writing", {}).get("layout_revisions", []):
                    f = row["file"]
                    if (f in changed and f in task.get("inputs", {}) and row["before"] == task["inputs"][f]):
                        task["inputs"][f] = row["after"]
                        if actual[f] == row["after"]:
                            changed.remove(f)
            if changed and not (key == "writing" and _layout_change(ws, task, changed, actual, items.get("compile", {}))):
                raise ValueError("文件已变化 " + ", ".join(changed))
        except (OSError, ValueError) as e:
            _stale(task, str(e))


def _wait_reason(rule, tasks):
    remaining = [k for k in rule["depends_on"] if tasks[k]["status"] != "done"]
    return "等待 " + ", ".join(remaining) if remaining else ""


def _status(state, model, audit=False):
    budget = _budget(state, model)
    tasks = {}
    ready = []
    keys = state["tasks"]
    running = [k for k, v in keys.items() if v["status"] == "running"]
    blocked = [k for k in running if keys[k].get("blocked_reason")]
    full = len(running) >= budget["max_parallel"]
    for name, rule in model["tasks"].items():
        record = keys[name]
        reason = record.get("blocked_reason") or record.get("reason") or ""
        if record["status"] in ("stale", "pending", "failed"):
            wait = _wait_reason(rule, keys)
            limit = "时间预算已用完，请确认新预算。" if budget["exhausted"] else (
                "等待并行名额。" if full else "")
            reason = wait or limit or reason
            if not wait and not limit:
                ready.append(name)
        tasks[name] = {**rule, **record, "reason": reason}
    unmet = {name: row["reason"] or row["status"] for name, row in tasks.items() if row["status"] != "done"}
    result = dict(ok=not unmet if audit else True, finished=not unmet, ready=ready, tasks=tasks, unmet=unmet,
                  plan_id=model["id"], budget=budget, resources=state["resources"], revision=state["revision"],
                  handoff=state.get("handoff", ""))
    if blocked:
        result["stop_required"] = [
            {"task": key, "owner": keys[key]["owner"], "reason": keys[key]["blocked_reason"],
             "next_action": "请原执行者停止写入，用原 owner、lease、task 和 reason 执行 fail 释放占用，再处理上游。"}
            for key in blocked
        ]
    if audit:
        requirements = {}
        for key, entry in model["requirements"].items():
            owner = entry["task"]
            record = tasks.get(owner, {})
            if not entry["applicable"]:
                status, evidence = "not_applicable", "未选择对应的交付物。"
            elif owner == "scheduler":
                status, evidence = "applied", f"state.json revision {state['revision']}"
            else:
                status = record["status"]
                evidence = record.get("verified_at") if status == "done" else unmet[owner]
            requirements[key] = {**entry, "status": status, "evidence": evidence}
        result.update(requirements=requirements, completed_count=len(tasks) - len(unmet), task_count=len(tasks))
        if unmet:
            result["error"] = "存在未完成或需重新验收的任务。"
    return result


def _text(payload, key):
    text = payload.get(key)
    if not isinstance(text, str) or not text.strip() or len(text) > 2000 or any(ord(c) < 32 for c in text):
        raise ValueError(f"{key} 应为非空单行文本。")
    return text.strip()


def _paths(ws, payload, key):
    raw = payload.get(key, [])
    if not isinstance(raw, list):
        raise ValueError(f"{key} 应为相对文件名列表。")
    return [local(ws, p).relative_to(ws).as_posix() for p in raw]


def _intersects(a, b):
    left, right = a.casefold(), b.casefold()
    return left == right or left.startswith(right + "/") or right.startswith(left + "/")


def _guidance(rule):
    """Generate hints outside the task signature. Help text must not reset prior decisions."""
    task = rule["id"]
    hints = {
        "analysis": "题面事实表附 _meta.problem_id、source_files 的 path 和 sha256。区分题设原值、设计设定与计算结果。",
        "modeling": "事实表项目编码前准备 code/params.py。用 PARAMETER_MAP.json 和 evidence parameters 定位原值及研究阈值、检查单位并生成程序可读的参数。",
        "data": "对照字段、单位与时点写 DATA_SOURCES.json，evidence sources 可先离线核验。",
        "writing": "正文写定后，用 evidence editorial 定位可复算依据，摘要写清问题、方法、发现、检验与边界。选了决策页则逐条绑定行动、触发条件、理由与退路，审阅实际成图再确认。",
        "review": "编译前核对推导、数据与写作。已选成稿独审的项目另在编译后审查匿名渲染页。",
        "independent_review":"按已确认权限选 review_start 或独立宿主。缺席须如实登记。只给 packet，先复述最小结论，再覆盖摘要主张。",
        "sensitivity": "oat.ranked_parameters 每项提供 parameter、base_value、y_low、y_high。不适用须写明依据并排除关键参数。",
        "figures": "逐张对照研究问题、候选方案、数据绑定和可读性，再运行 figure review。",
        "delivery": "已选无参包时先用 evidence export 静态检查、本机复算，辅助绘图用 evidence plot_bridge。用 evidence package 生成独立支撑包，审阅脚本后从本机命令行执行受信复算。",
    }
    if task=="data" and "DATA_SOURCES.json" not in rule["outputs"]:
        return ""
    return hints.get(task,"")


def _claim(ws, state, model, key, payload, transfer=False):
    rule = model["tasks"][key]
    task = state["tasks"][key]
    owner = _text(payload, "owner")
    view = _status(state, model)
    if transfer:
        if task["status"] != "running" or _text(payload, "previous_lease") != task["lease"]:
            raise ValueError("原任务未运行或交接凭据已失效。")
        if view["budget"]["exhausted"] or task.get("blocked_reason"):
            raise ValueError("需先处理失效的上游或已耗尽的预算。")
        reason = _text(payload, "reason")
        extra, inputs = task["extra"], task["inputs"]
        roots = task.get("output_dirs", [])
    else:
        if key not in view["ready"]:
            raise ValueError(view["unmet"].get(key, "结果已经验收，可复用。"))
        reason = ""
        if key == "solve" or key.startswith(("solve.", "solve_and_plot.")):
            from . import source_audit, design
            spec = read_json(_meta(ws,"writing_spec.json"))
            if source_audit.active(spec["intake"]):
                review = design.assess(ws,spec,{})
                if not review["ok"] or not review.get("frozen"):
                    raise ValueError(f"先核对与冻结逐问设计 {review['findings']}")
        extra = _paths(ws, payload, "outputs")
        roots = _paths(ws, payload, "output_dirs")
        for root in roots:
            target = local(ws, root)
            if (not re.fullmatch(r"(?:results|code|figures|plot_data)/.+", root)
                    or (target.exists() and not target.is_dir())):
                raise ValueError("分问输出目录应为 results、code、figures 或 plot_data 下的子目录。")
        inputs = _fingerprints(ws, _paths(ws, payload, "inputs"), {})
    outputs = list(dict.fromkeys(rule["outputs"] + extra))
    for name in outputs + roots:
        local(ws, name)
        if name.split("/")[0].lower() in ("data", "user_data", "_utils", "_templates"):
            raise ValueError(f"只读目录不能登记为产物 {name}。")
        if any(_intersects(name, p) for p in inputs):
            raise ValueError("任务不能覆写声明的只读输入。")
    for other, rec in state["tasks"].items():
        if other == key:
            continue
        if (model["policy"]["max_parallel"] > 1 and rec.get("owner") == owner
                and other in rule["depends_on"] and (key in ("review", "independent_review", "critic", "validation") or key.startswith("result_critique."))):
            raise ValueError("独立审查应由不同于上游作者的角色认领。")
        reserved = model["tasks"][other]["outputs"] + rec.get("extra", []) + rec.get("output_dirs", [])
        if rec["status"] == "running" and any(_intersects(p, q) for p in inputs for q in reserved):
            raise ValueError(f"输入正在由 {other} 写入。")
        if rec["status"] in ("running", "done", "awaiting_approval"):
            reserved = list(set(reserved) | rec.get("files", {}).keys() | rec.get("inputs", {}).keys())
        if any(_intersects(p, q) for p in outputs + roots for q in reserved):
            raise ValueError(f"产物路径与 {other} 冲突。")
    if key == "compile":
        checks.before_compile(ws, read_json(_meta(ws, "writing_spec.json")))
    if transfer:
        _stop(task, reason)
    updated = {"status": "running", "fingerprint_version":2, "contract": rule["contract"], "owner": owner, "lease": uuid4().hex,
               "extra": extra, "inputs": inputs, "output_dirs": roots, "started_at": _now(), "started_epoch": time.time(),
               "attempts": task["attempts"] + 1, "history": task.get("history", []), "revisions":task.get("revisions",[]),
               "duration_seconds": task["duration_seconds"]}
    delegated = task.get("delegated",False) if transfer else payload.get("delegated",False)
    if type(delegated) is not bool or (delegated and model["policy"]["subagent_mode"]=="off"):
        raise ValueError("未允许分派专职任务。")
    updated["delegated"]=delegated
    updated["source_hash"] = _reference_hash(read_json(_meta(ws,"writing_spec.json")),key)
    state["tasks"][key] = updated
    from . import private_kb
    skip = payload.get("skip_preferences", [])
    if not isinstance(skip,list) or any(not isinstance(entry,str) or entry not in private_kb.PREFERENCES for entry in skip):
        raise ValueError("临时覆盖请用 skip_preferences 指定本次不应用的偏好列表。")
    notes = []
    if rule["role"]!="reviewer" and _meta(ws,"local_kb/index.json").is_file():
        try:
            notes = private_kb.hints(ws,key.split(".")[0],skip=skip)
        except (OSError, ValueError, TypeError, KeyError):
            notes = [{"notice":"私有知识不可用，按已确认的当前需求继续。"}]
    from . import coordination
    if key=="writing":
        from . import writing_reference
        notes.append({"composition":writing_reference.composition_for(ws,read_json(_meta(ws,"writing_spec.json"))["intake"])})
    if key=="modeling":
        from . import precedents
        a=read_json(_meta(ws,"writing_spec.json"))["intake"]
        if a.get("prior_strategy") in ("scout","matrix"):
            notes.append({"precedents":precedents.status(ws,a)})
    packet=coordination.context(ws,read_json(_meta(ws,"writing_spec.json")),model,state,key) if delegated else None
    if delegated:
        updated["packet_sha256"]=digest(packet)
    return {"ok": True, "preferences":notes, "lease": updated["lease"],
            **({"packet":packet,"packet_sha256":updated["packet_sha256"],
                "return_receipt":"complete 时原样附回 packet_sha256 和本次 summary。",
                "return_schema":coordination.FORMAT} if delegated else {}), "task": key, "owner": owner,
            "staging": ".mh/staging/" + updated["lease"], "output_dirs": roots,
            "outputs": outputs, "read_only_inputs": list(inputs), "acceptance": rule["acceptance"],
            "hint": _guidance(rule), "complete_with": {"task": key, "owner": owner, "lease": updated["lease"]}}


def _publish(ws, task, rule, payload):
    """Commit staged bytes under the state lock. Stopped workers cannot publish."""
    import hashlib
    if (task["status"] != "running" or task.get("blocked_reason")
            or _text(payload, "owner") != task["owner"] or _text(payload, "lease") != task["lease"]):
        raise ValueError("任务已停止、受阻或已交接，不能发布产物。")
    target = local(ws, _text(payload, "path"))
    name = target.relative_to(ws).as_posix()
    if (name not in rule["outputs"] + task["extra"]
            and not any(name.startswith(root + "/") for root in task.get("output_dirs", []))):
        raise ValueError("目标文件未在本次租约中预留。")
    source = local(ws, f'.mh/staging/{task["lease"]}/{name}', internal=True)
    expected = _text(payload, "sha256").lower()
    if not source.is_file() or not source.stat().st_size or not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError("需提供非空暂存文件与 SHA-256。")
    target.parent.mkdir(exist_ok=True, parents=True)
    digest = hashlib.sha256()
    temp = None
    try:
        # Snapshot bytes: never rename a file the previous writer might still have open.
        with source.open("rb") as src, tempfile.NamedTemporaryFile(dir=ws/".mh", delete=False) as stream:
            temp = Path(stream.name)
            for block in iter(lambda: src.read(1024 * 1024), b""):
                stream.write(block)
                digest.update(block)
            stream.flush()
            os.fsync(stream.fileno())
        if digest.hexdigest() != expected:
            raise ValueError("暂存文件摘要不符，原产物未变。")
        temp.replace(local(ws, name))
    finally:
        if temp:
            temp.unlink(missing_ok=True)
    task.setdefault("published", {})[name] = expected
    return {"ok": True, "task": rule["id"], "path": name, "sha256": expected}


def _stop(task, reason):
    duration = round(max(0, time.time() - task["started_epoch"]), 3)
    task["duration_seconds"] = round(task["duration_seconds"] + duration, 3)
    task["history"].append(dict(owner=task["owner"], started_at=task["started_at"], ended_at=_now(),
                                duration_seconds=duration, failure=reason))
    task.pop("lease", None)


def _approve(ws, state, model, key, payload):
    task = state["tasks"][key]
    if task["status"] != "awaiting_approval" or payload.get("confirmed") is not True:
        raise ValueError("仅在用户明确同意当前阶段后使用 confirmed=true。")
    rationale = _text(payload, "rationale")
    for path in (".mh/decisions.json", ".mh/decisions.json.part", "DECISION_LOG.md", "DECISION_LOG.md.part"):
        local(ws, path, internal=True)
    decision = decisions.record_decision(ws, f"stage.{key}.{state['revision']}", "approved", actor="user",
                                         rationale=rationale, stage=model["tasks"][key]["stage"],
                                         title=f"确认阶段 {key}", question=f"接受当前 {key} 结果并继续？")
    if not decision.get("ok"):
        raise ValueError(decision["error"])
    task.update(status="done", approval=decision["decision"], reason="")


def _complete(ws, spec, state, model, key, payload, action):
    task = state["tasks"][key]
    if (task["status"] != "running" or _text(payload, "owner") != task.get("owner")
            or _text(payload, "lease") != task.get("lease")):
        raise ValueError("任务认领已失效或不属于当前执行者。")
    rule = model["tasks"][key]
    if action == "fail":
        reason = _text(payload, "reason")
        _stop(task, reason)
        task.update(status="failed", reason=reason)
        return {"ok": True, "task": key, "status": "failed", "reason": reason}
    if action == "build" and key != "compile":
        raise ValueError("只有 compile 任务可以调用 build。")
    # A mismatched return is not an attempt at accepting this task. Check
    # the receipt before compiling, mutating state or revoking a live lease.
    if task.get("delegated") and (not task.get("packet_sha256") or
                                  payload.get("packet_sha256")!=task["packet_sha256"]):
        raise ValueError("本次摘要回传的任务切片与领取时不一致。检查 packet_sha256 后用原 lease 重发。")
    try:
        if task.get("blocked_reason"):
            raise ValueError(task["blocked_reason"])
        if action == "build":
            checks.build(ws, spec)
        files = sorted(_gather(ws, rule, spec, state))
        before = _fingerprints(ws, files, {})
        if any(f not in before or fingerprint(local(ws, f)) != h for f, h in task.get("published", {}).items()):
            raise ValueError("暂存发布后文件已被改动。")
        if key == "writing":
            task["layout_digests"] = {f: _layout_digest(local(ws, f)) for f in files
                                      if f.startswith("paper/") and f.endswith(".tex")}
        if key == "compile" and spec.get("output_mode") != "docx":
            revisions = state["tasks"]["writing"].get("layout_revisions", [])
            if revisions and any(local(ws, row["file"]).stat().st_mtime_ns >
                                 local(ws, "paper/main.pdf").stat().st_mtime_ns for row in revisions):
                raise ValueError("版式调整后请重新编译论文，当前 PDF 早于 TeX 修改。")
        if task.get("delegated") or "summary" in payload:
            from .coordination import summarize
            from .startup import proof_only
            task["summary"] = summarize(ws,rule,payload.get("summary"),files,theory=proof_only(spec["intake"]))
            task["summary_sha256"]=digest(task["summary"])
        report = checks.verify(ws, spec, rule, files)
        if key.startswith("proposal_card."):
            requested = {name.casefold() for name in report["investigation"]["reserved"]}
            for other, rec in state["tasks"].items():
                if other!=key and other.startswith("proposal_card.") and rec["status"] in ("awaiting_approval","done"):
                    existing=rec["checks"]["investigation"]["reserved"]
                    if requested.intersection(f.casefold() for f in existing):
                        raise ValueError(f"图名已由 {other} 保留。")
        if key.startswith("solve_and_plot."):
            for other,rec in state["tasks"].items():
                if other==key or not other.startswith("solve_and_plot.") or rec["status"] not in ("running","done"):
                    continue
                overlap = set(files).intersection(set(rec.get("files",{})) | set(rec.get("extra",[])))
                if any(f.startswith(("results/","figures/")) for f in overlap):
                    raise ValueError("另一分问已认领输出，请使用独立文件。")
        if _fingerprints(ws, files, {}) != before:
            raise ValueError("检查期间产物发生变化，请重新验收。")
        if rule["stage"] or key == "delivery":
            path = _meta(ws, "decisions.json")
            if path.is_file() and any(d.get("status") != "decided" for d in read_json(path).get("decisions", [])):
                raise ValueError("尚有未决事项，请先核对 DECISION_LOG.md。")
        if key == "figures":
            selection = _meta(ws, "figure_variants.json")
            task["selection"] = fingerprint(selection) if selection.is_file() else ""
            review = _meta(ws,"figure_review.json")
            task["figure_review"] = fingerprint(review) if review.is_file() else ""
        if key == "analysis":
            state["dag"] = report.get("dag", {})
        _stop(task, "")
        status = "awaiting_approval" if rule["requires_approval"] else "done"
        task.update(status=status, verified_at=_now(), files=before, checks=report,
                    reason="等待用户确认。" if status == "awaiting_approval" else "")
        result={"ok": True, "task": key, "status": status, "checks": report}
        if task.get("summary_sha256"):
            result.update(summary_sha256=task["summary_sha256"],integrated=status=="done")
        return result
    except (ValueError, OSError, RuntimeError, TypeError, AttributeError, KeyError,
            checks.zipfile.BadZipFile, ImportError) as exc:
        reason = str(exc)[:1600] or type(exc).__name__
        _stop(task, reason)
        task.update(status="failed", reason=reason)
        return {"ok": False, "task": key, "status": "failed", "error": reason}


def _cycle(ws, state, model, key, payload, action):
    from . import co_research
    task = state["tasks"][key]
    if (task["status"]!="running" or task.get("blocked_reason") or task["owner"]!=_text(payload,"owner")
            or task["lease"]!=_text(payload,"lease")):
        raise ValueError("请先领取当前分问任务。")
    phase,_,sub=key.partition(".")
    rule=model["tasks"][key]
    if action=="transfer":
        if phase!="solve_and_plot":
            raise ValueError("transfer 仅用于本问求解任务。")
        from .co_transfer import assemble
        return assemble(ws,task,rule,payload,read_json(_meta(ws,"writing_spec.json"))["intake"])
    if action=="probe":
        if phase!="micro_eda":
            raise ValueError("probe 仅用于已认领的 micro_eda。")
        result={"ok":True, "upstream":co_research.upstream(ws,rule["settings"])}
        if "input" in payload:
            result["summary"]=co_research.probe(ws, rule["settings"], payload["input"])
        return result
    if phase!="result_critique":
        raise ValueError("仅在实算评议时可提出 revise。")
    target=payload.get("target","solve_and_plot")
    if target not in ("proposal_card","solve_and_plot"):
        raise ValueError("返修目标为方案或求解。")
    reason=_text(payload,"reason")
    revisions=task.setdefault("revisions",[])
    if len(revisions)>=2:
        raise ValueError("两次针对性改进后仍存在问题。暂停并重新评估假设、独立验证集及研究范围。")
    previous = state["tasks"]["solve_and_plot."+sub]
    revisions.append({"reason":reason,"target":target,"at":_now(),"files":dict(previous["files"])})
    _stop(task,reason)
    task.update(status="pending",reason=reason)
    _stale(previous,reason)
    if target=="proposal_card":
        _stale(state["tasks"][target+"."+sub],reason)
    return {"ok":True,"returned_to":target+"."+sub,"revision_count":len(revisions)}


def _run(ws, action, payload):
    spec = read_json(_meta(ws, "writing_spec.json"))
    receipt = _meta(ws, "confirmed_plan.json")
    if receipt.is_file() and read_json(receipt).get("answers") != spec.get("intake"):
        raise ValueError("已保存的需求与开工确认单不同。请先核对变更并重新确认。")
    old, recovered = _load(ws, action)
    if old is None and action != "initialize":
        raise ValueError("该项目尚未生成执行计划，请先使用 initialize。")
    state = old if old is not None else {
        "version": 2, "revision": 0, "started_epoch": time.time(), "started_at": _now(),
        "tasks": {}, "resources": _resources(), "dag": {},
    }
    model = plan(spec, state["dag"])
    sources = _source(ws)
    same = model["id"] == state.get("plan_id") and state.get("sources") == sources
    if action != "initialize" and not same:
        raise ValueError("确认记录与执行计划不一致，请核对原始需求并重新确认初始化。")
    if action == "initialize":
        state["sources"] = sources
        _budget(state, model)
        if not same:
            _refresh(ws, spec, state, model)
            _save(ws, state, model, action)
        return {"ok": True, "plan_id": model["id"], "task_count": len(model["tasks"]),
                "revision": state["revision"], "plan": ".mh/execution_plan.json"}
    _refresh(ws, spec, state, model)
    if action == "context":
        from .coordination import context
        return context(ws,spec,model,state,payload.get("task"),return_task=payload.get("return_task"),
                       question_field=payload.get("question_field"))
    if action in ("status", "audit"):
        if action == "audit" and read_json(_meta(ws, "execution_plan.json")) != model:
            raise ValueError("execution_plan.json 与已确认配置不符，请检查后执行 resume。")
        result = _status(state, model, action == "audit")
        result["next_steps"] = [{"task":k,"purpose":model["tasks"][k]["acceptance"],
                                 "outputs":model["tasks"][k]["outputs"], "hint":_guidance(model["tasks"][k])} for k in result["ready"]]
        result["awaiting_confirmation"] = [k for k,v in result["tasks"].items()
                                             if v["status"]=="awaiting_approval"]
        if action == "audit":
            result["evidence"] = checks.audit_evidence(ws, spec)
            if "research_complete" in result["evidence"]:
                result["research_complete"] = result["evidence"]["research_complete"]
                result["conclusion_scope"] = ("已核对约定的结论证据" if result["research_complete"]
                                              else "仅交付限定结果。存在未验证的目标，请查看 research_decisions 及 sources。")
            result["deliverables"] = sorted(set().union(*(set(t.get("files",{})) for k,t in
                result["tasks"].items() if k in ("writing","compile","delivery","figures") and t["status"]=="done")))
            if not result["evidence"]["ok"]:
                result.update(ok=False, finished=False, error="交付证据未通过检查，请核对 evidence 与 unmet。")
        return result
    if action in ("resume", "handoff"):
        if action == "handoff":
            state["handoff"] = _text(payload, "reason")
        reason = f"已恢复检查点 {recovered}" if recovered else state.get("handoff", "")
        _save(ws, state, model, action, reason=reason)
        result = _status(state, model)
        if recovered:
            result["recovered_from"] = ".mh/checkpoints/" + recovered
        return result
    key = _text(payload, "task")
    if key not in model["tasks"]:
        raise ValueError(f"未知任务 {key}。请根据 status 中的任务编号执行。")
    if action in ("claim", "takeover"):
        result = _claim(ws, state, model, key, payload, action == "takeover")
    elif action in ("probe","revise","transfer"):
        result = _cycle(ws, state, model, key, payload, action)
    elif action == "publish":
        result = _publish(ws, state["tasks"][key], model["tasks"][key], payload)
    elif action == "approve":
        _approve(ws, state, model, key, payload)
        result = {"ok": True, "task": key, "status": "done"}
    else:
        result = _complete(ws, spec, state, model, key, payload, action)
        if result["ok"] and key == "analysis":
            model = plan(spec, state["dag"])
            _align(state, model)
    _save(ws, state, model, action, key, result.get("error") or result.get("reason") or "")
    result["ready"] = _status(state, model)["ready"]
    if result.get("ok") is False:
        result.update(code="verification_failed",retryable=True,
                      recovery="失败已记录。按检查明细修正，在 ready 后重新领取，保留旧实验。")
    return result


def run(workspace: Path, action: str, payload: dict | None = None) -> dict[str, Any]:
    """One operation per host call. status and audit never mutate the workspace."""
    try:
        if action not in ACTIONS or (payload is not None and not isinstance(payload, dict)):
            raise ValueError(f"请选择 {', '.join(ACTIONS)} 并提供 JSON 对象。")
        ws = Path(workspace).absolute()
        import stat
        # Short Windows paths (e.g. TEMP's 8.3 alias) resolve to a different spelling.
        if not ws.is_dir() or ws.is_symlink() or (getattr(ws.lstat(),"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("工作区目录不存在或已重定向。")
        ws = ws.resolve()
        if action == "build_status":
            from . import tex_jobs
            return tex_jobs.status(ws, (payload or {}).get("job_id"))
        if not _meta(ws, "writing_spec.json").is_file():
            raise ValueError("工作区没有已确认的 writing_spec.json。")
        if action in ("status", "audit", "context"):
            return _run(ws, action, payload or {})
        if read_json(_meta(ws, "writing_spec.json")).get("intake", {}).get("confirmed") is not True:
            raise ValueError("尚未确认启动计划。")
        with _lock(ws):
            return _run(ws, action, payload or {})
    except BlockingIOError:
        return {"ok": False, "error": "另一执行者正在更新调度记录，请稍后重试。"}
    except (ValueError, OSError, RuntimeError, TypeError, AttributeError, KeyError, ImportError, OverflowError) as exc:
        return {"ok":False,"error":str(exc) or type(exc).__name__,"code":type(exc).__name__,
                "action":str(action),"recovery":"先看 workflow status 的可领取任务、责任人及待确认项。状态损坏时用 resume。"}


def initialize(workspace: Path) -> dict[str, Any]:
    return run(workspace, "initialize", {})
