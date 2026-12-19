"""Inspect and package submissions. Only explicit, trusted local replay executes code."""
import ast
from pathlib import Path, PurePosixPath
import zipfile
import hashlib
import json
import re
import tempfile
from .evidence import _path

_CONFIGS = {"PROBLEM_FACTS.json","PARAMETER_SOURCES.json","DATA_PROFILE.json","DATA_FACTS.json",
            "SUBMISSION_SPEC.json","MATH_SANITY_SPEC.json"}


def _hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _limit(spec):
    mb = (spec.get("official_rules") or {}).get("max_support_mb")
    return int(mb * 1024 ** 2) if type(mb) in (int, float) and mb > 0 else None


def _check_workbook(path):
    """Read stored results, not a ZIP marker, and never evaluate untrusted formulas."""
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError("核对 Excel 提交结果需要 openpyxl。") from exc
    try:
        book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
        try:
            nonempty = False
            values = hashlib.sha256()
            for sheet in book.worksheets:
                # Some exporters write A1:A1 even for sheets with thousands of rows.
                sheet.reset_dimensions()
                for row in sheet.iter_rows():
                    for cell in row:
                        if cell.data_type == "e":
                            raise ValueError(f"{sheet.title}!{cell.coordinate} 包含 Excel 错误 {cell.value}")
                        if cell.value is not None and str(cell.value).strip():
                            nonempty = True
                            values.update(repr((sheet.title, cell.coordinate, cell.value)).encode("utf-8"))
            if not nonempty:
                raise ValueError("未读取到任何结果值。使用公式时需重算并保留缓存结果。")
            return values.digest()
        finally:
            book.close()
    except Exception as exc:
        raise ValueError(f"{path.name} 无法作为有效的 Excel 结果交付。{exc}") from exc


def audit_outputs(ws, spec, *, logs=(), scripts=()):
    """Audit declared deliverables early, including the exact bytes in a support bundle."""
    from . import gates, paths
    a = spec["intake"]
    findings = []
    def issue(code, message, rel):
        findings.append(dict(code=code, severity="error", path=rel, message=message))

    scripts = {_path(ws, name).relative_to(ws).as_posix() for name in scripts}
    _official(ws, spec, issue, scripts)
    if a.get("code_delivery")=="click_to_run":
        try:
            from .delivery_code import members
            scripts=set(members(ws,scripts))
        except (ValueError,OSError,KeyError,TypeError) as exc:
            issue("unverified_export",str(exc),"submission_code")
    required = set(logs) | scripts
    for name in a.get("submission_files", []):
        rel = "submission/" + name
        path = _path(ws, rel)
        if not path.is_file() or not path.stat().st_size:
            issue("missing_submission_file", "请在 submission/ 保存已确认的指定文件。", rel)
            continue
        if name.lower().endswith(".xlsx"):
            try:
                actual = _check_workbook(path)
            except ValueError as exc:
                issue("invalid_workbook", str(exc), rel)
                continue
            for source in ("data", "user_data"):
                original = _path(ws, source + "/" + name)
                if not original.is_file():
                    continue
                try:
                    template = _check_workbook(original)
                except ValueError:
                    continue  # Empty or formula-only templates may have no cached values.
                if actual == template:
                    issue("unchanged_template", "提交结果与同名原始工作簿的值完全一致，请确认已写入求解结果。", rel)
                    break
        required.add(rel)
    if _path(ws, "SUBMISSION_SPEC.json").is_file():
        result = gates._run_script_check("submission_results", paths.VENDOR_SCRIPTS_DIR / "submission_check.py",
                                         ["results", "--no-write"], ws)
        if result["status"] != "pass":
            issue("submission_spec_failed", result.get("stdout") or result.get("reason") or
                  "按 SUBMISSION_SPEC.json 检查格式、字段与行键未通过。", "SUBMISSION_SPEC.json")
    if not ("support_zip" in a.get("deliverables", []) or a.get("submission_check") == "official_plus_support_zip"):
        return findings

    archives = list(ws.glob("*.zip"))
    for name in ("output", "support", "submission"):
        archives.extend(_path(ws, name).rglob("*.zip"))
    if not archives:
        issue("missing_support_zip", "尚未生成确认的支撑包。", "support_materials.zip")
        return findings
    limit = _limit(spec)
    # A separate answer workbook may be required outside the support ZIP.
    # A stale copy in the bundle must never disagree with the standalone answer.
    log_paths = set(logs)
    supplied = set()
    for archive in sorted(archives):
        rel = archive.relative_to(ws).as_posix()
        archive = _path(ws, rel)
        if not archive.is_file() or not zipfile.is_zipfile(archive):
            issue("invalid_support_zip", "支撑包不可读取。", rel)
            continue
        if limit and archive.stat().st_size > limit:
            issue("support_zip_over_limit", f"支撑包超出已装载赛制上限 {limit} 字节。", rel)
        if archive.parent != ws and archive.parent.parent != ws:
            # research.audit already covers the root and top-level output folders.
            findings.extend(inspect(ws, rel))
        with zipfile.ZipFile(archive) as bundle:
            if not any(not item.is_dir() and item.file_size for item in bundle.infolist()):
                issue("empty_support_zip", "支撑包内没有可交付的文件。", rel)
            members = {}
            for item in bundle.infolist():
                members.setdefault(PurePosixPath(item.filename).name, []).append(item)
            for expected in required & set(bundle.namelist()):
                if expected.startswith("submission_code/") and _path(ws,expected).is_file():
                    with bundle.open(expected) as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest()==_hash(_path(ws,expected)):
                            supplied.add(expected)
                        else:
                            issue("stale_submission",f"{expected} 与复现包不一致。",rel)
            for expected in sorted(required):
                if expected.startswith("submission_code/"):
                    continue  # Check the full relative path, including the bundled inputs.
                src = _path(ws, expected)
                if not src.is_file():
                    continue
                for item in members.get(src.name, []):
                    if (expected not in log_paths and
                            set(PurePosixPath(item.filename).parts[:-1]) & {"data", "user_data"}):
                        continue  # The original empty workbook is a separate input.
                    if item.file_size == src.stat().st_size:
                        with bundle.open(item) as stream:
                            if hashlib.file_digest(stream, "sha256").hexdigest() == _hash(src):
                                supplied.add(expected)
                                continue
                    if expected not in log_paths | scripts or item.filename == expected:
                        issue("stale_submission", f"{item.filename} 与当前验收文件 {expected} 不一致。", rel)
    for missing in sorted(log_paths - supplied):
        issue("missing_protocol_log", "支撑包中缺少与验证记录一致的正式日志。请核对提交授权和脱敏要求后打包。", missing)
    for missing in sorted(scripts - supplied):
        issue("missing_verified_script", "支撑包缺少实际求解、清洗或作图所用的当前脚本。", missing)
    return findings


_PROCESS = re.compile(rb"""\bmma(?:\.cmd)?[ '",\]]+?(?:exp|gate|execution|evidence|workflow)\b|(?:subprocess\.\w+|Popen|os\.system)\s*\(\s*\[?\s*["']mma(?:\.cmd)?["' ]|\b(?:EXPERIMENT_LEDGER|AGENT_HANDOFF|DECISION_LOG)\b""", re.I)
_PRIVATE = re.compile(rb"""(?:[A-Z]:[\\/]Users[\\/]|/home/[\w.-]+/|/Users/[\w.-]+/|(?:api[_-]?key|password|access[_-]?token)\s*[=:]\s*['"]?[A-Za-z0-9_/-]{12,})""", re.I)


def _dependencies(code, name, ws):
    tree = ast.parse(code, filename=name)
    for n in ast.walk(tree):
        if isinstance(n,ast.Constant) and isinstance(n.value,str):
            if n.value.replace("\\","/").split("/")[-1] in _CONFIGS:
                yield n.value.replace("\\","/").split("/")[-1]
            rel = n.value.replace("\\", "/")
            if re.fullmatch(r"[\w ./-]+\.(?i:json|yaml|yml|toml|csv|npy|npz|txt|parquet|xlsx)", rel) and ".." not in rel.split("/"):
                # Resolve concrete file reads only. Do not pack an old result
                # merely because its name occurs as an output literal.
                if not rel.startswith("/") and _path(ws, rel).is_file() and (
                        ("/" not in rel and rel.endswith((".json", ".yaml", ".yml", ".toml")))
                        or rel.startswith(("data/", "code/"))):
                    yield rel
        if isinstance(n,ast.ImportFrom):
            imports = [n.module or ""]
        elif isinstance(n,ast.Import):
            imports = [alias.name for alias in n.names]
        else:
            continue
        for module in imports:
            if module and not module.startswith("_utils"):
                root = str(PurePosixPath(name).parent)
                for base in (root, ""):
                    rel = (PurePosixPath(base) / module.replace(".", "/")).as_posix()
                    if _path(ws, rel + ".py").is_file() or _path(ws, rel + "/__init__.py").is_file():
                        yield rel + ".py"
                        break
            if module.startswith("_utils."):
                yield module.replace(".","/")+".py"
            if module == "_utils" and isinstance(n,ast.ImportFrom):
                for alias in n.names:
                    yield "_utils/"+alias.name+".py"


def _member(need,names):
    if need in names:
        return need
    if need.endswith(".py") and need[:-3]+"/__init__.py" in names:
        return need[:-3]+"/__init__.py"
    return None


def inspect(ws, name="support_materials.zip"):
    zip_path = _path(ws,name)
    findings = []
    def issue(code, message, rel=name, level="error"):
        findings.append(dict(code=code, message=message, path=rel, severity=level))
    with zipfile.ZipFile(zip_path) as z:
        items = z.infolist()
        if len(items)>10000:
            raise ValueError("支撑包文件数异常，请检查。")
        names = {item.filename for item in items}
        portable = {n for n in names if n.casefold().startswith("submission_code/") and not n.endswith("/")}
        if portable:
            from .delivery_code import members
            try:
                receipt = members(ws)
                if portable != set(receipt) or any(n.casefold().startswith(("code/","_utils/")) for n in names):
                    issue("portable_inventory","独立目录清单不全、含额外文件或混入研发脚本。")
                else:
                    for n in sorted(portable):
                        with z.open(n) as stream:
                            if hashlib.file_digest(stream,"sha256").hexdigest()!=receipt[n]:
                                issue("stale_submission","独立交付文件与无参验收版本不符。",n)
            except (ValueError,KeyError,OSError,TypeError) as exc:
                issue("portable_inventory",str(exc))
        sizes = [item.file_size for item in items if item.filename.endswith(".py")]
        if sum(sizes)>32*1024**2 or max(sizes or [0])>4*1024**2:
            raise ValueError("待检查代码体积过大，请拆分支撑包。")
        if len({n.casefold().replace("\\","/") for n in names})!=len(items):
            issue("duplicate_zip_path","压缩包存在重名条目。")
        for path in sorted(names):
            parts = PurePosixPath(path.replace("\\","/")).parts
            if not parts or path.startswith(("/","\\")) or ".." in parts or ":" in path:
                issue("unsafe_zip_path","压缩包条目路径不安全。",path)
                continue
            if (set(i.casefold() for i in parts) & {".mh","private","local_kb","external_kb","plot_data","_tmp"}
                    or parts[-1].casefold() in (".env","config.toml")):
                issue("private_metadata","禁止提交执行状态或可能含有密钥的配置。",path)
            if any(i.casefold() in {"__pycache__", ".git", ".pytest_cache", ".venv"} for i in parts) or path.lower().endswith((".pyc", ".key", ".pem", ".pfx")):
                issue("private_metadata", "支撑包中包含缓存、私密文件或内部目录。", path)
            if path.lower().endswith((".py",".md",".txt",".json",".log",".toml",".yaml",".yml",".csv")):
                with z.open(path) as f:
                    if _PRIVATE.search(f.read(2 * 1024**2)):
                        issue("private_content", "文件含机器路径或疑似明文凭据，请脱敏并重新打包。", path)
            if not path.endswith(".py") or path in portable:
                continue
            body=z.read(path)
            if _PROCESS.search(body):
                issue("internal_script", "检测到流程或台账调用，请分离求解与内部记录，保留真实研究代码并披露工具。", path)
            try:
                for need in sorted(set(_dependencies(body,path,ws))):
                    if not _member(need,names):
                        issue("missing_dependency",f"压缩包缺少 {need}，请补入实际运行依赖。",path)
            except (SyntaxError,UnicodeError) as exc:
                issue("invalid_python",str(exc),path)
            original = _path(ws,path)
            if original.is_file() and hashlib.sha256(original.read_bytes()).digest()!=hashlib.sha256(body).digest():
                issue("stale_submission","包内脚本与当前执行脚本不一致。",path)
        if not sizes:
            issue("no_python","包内未找到 Python 代码，其他语言需单独核验。",level="warning")
    return findings


def build(ws,p):
    """Pack only requested project files and the static dependencies they name."""
    if set(p)-{"files","output","max_mb","replace"} or not isinstance(p.get("files"),list) or not p["files"]:
        raise ValueError("仅打包 files 中指定的代码、说明、数据和产物。")
    output = p.get("output","support_materials.zip")
    if not isinstance(output,str):
        raise ValueError("output 应为相对路径。")
    output = output.replace("\\","/")
    if not re.fullmatch(r"(?:(?:output|support|submission)/)?[\w-]+(?:\.[\w-]+)*\.zip",output):
        raise ValueError("output 应为根目录、output/、support/ 或 submission/ 下的 ZIP 文件名。")
    target = _path(ws,output)
    if target.exists() and p.get("replace") is not True:
        raise ValueError("支撑包已存在，核对文件清单后再传 replace=true。")
    limit=p.get("max_mb",20)
    if type(limit) is not int or not 1<=limit<=1024:
        raise ValueError("max_mb 必须是 1 到 1024 的整数。")
    spec_path = _path(ws, ".mh/writing_spec.json")
    official_limit = _limit(json.loads(spec_path.read_text(encoding="utf-8-sig"))) if spec_path.is_file() else None
    max_bytes = limit * 1024 ** 2
    if official_limit:
        max_bytes = min(max_bytes, official_limit)
    if any(not isinstance(n, str) for n in p["files"]):
        raise ValueError("files 中每项必须是相对路径。")
    paths = {_path(ws, name).relative_to(ws).as_posix() for name in p["files"]}
    omitted = []
    portable = any(n=="submission_code" or n.startswith("submission_code/") for n in paths)
    if portable:
        from .delivery_code import members
        paths.discard("submission_code")
        paths.update(members(ws))
    for f in (() if portable else _path(ws,"code").glob("*.py")):
        name = f.relative_to(ws).as_posix()
        if _PROCESS.search(_path(ws,name).read_bytes()):
            omitted.append(name)
        else:
            paths.add(name)
    pending = list(paths)
    while pending:
        name = pending.pop()
        f = _path(ws,name)
        provided = (name.startswith(("support/","inputs/","scenarios/")) and
                    f.suffix.lower() in (".md",".txt",".json",".csv",".xlsx",".npy",".npz",".yaml",".yml",".py"))
        if not f.is_file() or (not provided and f.relative_to(ws).parts[0] not in ("submission_code","code","data","tables","results","submission","figures","paper","logs")
                and not (name.startswith("_utils/") and f.suffix == ".py")
                and name not in _CONFIGS | {"README.md","requirements.txt","RESULTS.md"}
                and not (f.parent == ws and f.suffix.lower() in (".json",".yaml",".yml",".toml",".csv",".npy",".npz"))):
            raise ValueError(f"不能直接打包 {name}")
        if f.name in (".env","config.toml") or f.suffix.lower() in (".key",".pem",".pfx",".zip"):
            raise ValueError(f"请移除私密文件或嵌套压缩包 {name}")
        if f.suffix == ".py" and not name.startswith("submission_code/"):
            for need in _dependencies(f.read_bytes(),name,ws):
                dep=_path(ws,need)
                if dep.is_file():
                    dependencies = {need}
                elif need.endswith(".py") and _path(ws,need[:-3]+"/__init__.py").is_file():
                    dependencies = {q.relative_to(ws).as_posix() for q in dep.with_suffix("").rglob("*.py")}
                else:
                    raise ValueError(f"{name} 缺少 {need}")
                pending.extend(dependencies - paths)
                paths.update(dependencies)
    if not any(Path(n).suffix.lower() in (".md",".txt") and "readme" in n.lower() for n in paths):
        raise ValueError("请提供含环境、依赖、执行命令和预期输出的 README。")
    with tempfile.NamedTemporaryFile(dir=ws,suffix=".zip",delete=False) as stream:
        tmp = Path(stream.name)
    try:
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for name in sorted(paths):
                f = _path(ws,name)
                z.write(f, f.relative_to(ws).as_posix())
        findings=inspect(ws,tmp.name)
        if tmp.stat().st_size > max_bytes or any(f["severity"]=="error" for f in findings):
            return {"ok":False,"error":"支撑包超限或缺少依赖。","findings":findings,"size_bytes":tmp.stat().st_size,
                    "max_bytes":max_bytes}
        target.parent.mkdir(parents=True,exist_ok=True)
        _path(ws,output)
        tmp.replace(target)
        return dict(ok=True,path=output,files=sorted(paths),omitted_internal=omitted,findings=findings,size_bytes=target.stat().st_size,
                    limitation="静态检查不代替在干净环境复跑。请额外核对数据授权和提交范围。")
    finally:
        tmp.unlink(missing_ok=True)


def _safe_members(bundle):
    """Validate every path and total size before any bytes hit the disk."""
    import stat
    from pathlib import PureWindowsPath
    seen = set()
    size = 0
    for item in bundle.infolist():
        name = item.filename
        parts = name.rstrip("/").split("/")
        if (not all(parts) or any(p in {".", ".."} or p.endswith((" ", ".")) for p in parts)
                or "\\" in name or ":" in name or PureWindowsPath(name).is_reserved()
                or any(PureWindowsPath(p).is_reserved() for p in parts)
                or name.casefold().rstrip("/") in seen or item.flag_bits & 1
                or stat.S_ISLNK(item.external_attr >> 16)):
            raise ValueError(f"拒绝不可移植、重名、加密或链接条目 {name}")
        seen.add(name.casefold().rstrip("/"))
        size += item.file_size
        if len(seen) > 10000 or size > 2 * 1024**3:
            raise ValueError("解包规模超过复跑上限，需另行核验。")


def _match(a, b, atol, rtol):
    import math
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(_match(a[k], b[k], atol, rtol) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(_match(x, y, atol, rtol) for x, y in zip(a, b))
    if type(a) in (int, float) and type(b) in (int, float):
        return math.isfinite(a) and math.isfinite(b) and abs(b-a) <= atol + rtol * abs(a)
    return type(a) is type(b) and a == b


def _compare_output(reference, produced, tolerance):
    import csv
    from .evidence import _loads
    if not produced.is_file() or not produced.stat().st_size:
        return "missing"
    if _hash(reference) == _hash(produced):
        return "identical"
    if reference.suffix.lower() not in (".json", ".csv"):
        return "different_bytes_needs_review"

    def load(path):
        if path.suffix.lower() == ".json":
            return _loads(path.read_text(encoding="utf-8-sig"))
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        if not rows:
            return []
        # Preserve categorical labels and IDs with leading zeros.
        def value(s):
            return float(s) if re.fullmatch(r"[+-]?(?:0|[1-9]\d*)(?:\.\d+)?(?:[Ee][+-]?\d+)?", s) else s
        return rows[:1] + [[value(s) for s in row] for row in rows[1:]]
    return "within_tolerance" if _match(load(reference), load(produced), **tolerance) else "different_values"


def replay(ws, p, *, trusted=False):
    """Only an explicit local invocation may execute trusted project Python.

    The temporary directory provides file separation, not a security sandbox.
    Never infer commands or execution permission from the archive or README.
    """
    import math
    import os
    import platform
    import subprocess
    import sys
    import time
    from .evidence import _names, _only
    _only(p, {"archive", "mode", "scripts", "inputs", "expected", "timeout", "args", "seed"})
    ws = Path(ws).resolve()
    mode = p.get("mode", "static")
    archive = p.get("archive", "support_materials.zip")
    if mode not in {"static", "full", "cached", "replay"} or (mode != "static" and not trusted):
        raise ValueError("复跑需本地明确授权运行已审查的脚本，远程接口只提供静态检查。")
    path = _path(ws, archive)
    result = {"ok": False, "mode": mode, "executed": [], "comparison": {}, "archive": archive,
              "scope": "仅证明指定脚本在新目录的输出一致性。训练范围、数据许可与外部依赖仍需独立复核。"}
    try:
        with zipfile.ZipFile(path) as bundle:
            _safe_members(bundle)
            result.update(sha256=_hash(path), findings=inspect(ws, archive))
            if any(r["severity"] == "error" for r in result["findings"]):
                return result
            if mode == "static":
                result.update(ok=True, scope="仅静态清单及已知依赖检查，未执行。")
                return result
            scripts = _names(p.get("scripts"), "scripts")
            inputs = _names(p.get("inputs", []), "inputs")
            expected = p.get("expected")
            timeout = p.get("timeout", 120)
            args = p.get("args", {})
            if (not scripts or not isinstance(expected, dict) or not expected or not isinstance(args, dict)
                    or set(args) - set(scripts) or type(timeout) != int or not 1 <= timeout <= 86400):
                raise ValueError("请指定 scripts、expected，按需指定 args 与秒数 timeout。")
            for key, opts in expected.items():
                if (not isinstance(opts, dict) or set(opts) - {"atol", "rtol"} or any(
                        type(t) not in (float, int) or not math.isfinite(t) or t < 0 for t in opts.values())
                        or key in scripts + inputs or not _path(ws, key).is_file()):
                    raise ValueError(f"请核对参考产物及容差 {key}。")
            if any(not isinstance(v, list) or any(not isinstance(x, str) for x in v) for v in args.values()):
                raise ValueError("脚本参数应为字符串数组。")
            if mode == "cached" and not inputs:
                raise ValueError("缓存复算需明确指定缓存文件。")
            for name in scripts + inputs:
                source = _path(ws, name)
                if (name not in bundle.namelist() or not source.is_file() or
                        (name in scripts and source.suffix != ".py")):
                    raise ValueError(f"缺少当前工作区与支撑包共有的依赖或脚本 {name}。")
                with bundle.open(name) as f:
                    if hashlib.file_digest(f, "sha256").hexdigest() != _hash(source):
                        raise ValueError(f"脚本或输入与工作区不一致 {name}。")
            with tempfile.TemporaryDirectory(prefix="mma-replay-") as root:
                run_dir = Path(root).resolve()
                bundle.extractall(run_dir)
                portable = scripts == ["submission_code/main.py"]
                prefix = "submission_code/" if portable else ""
                if portable:
                    from .delivery_code import RECEIPT
                    registered=json.loads(_path(ws,RECEIPT).read_text(encoding="utf-8"))
                    if set(expected)!=set(registered["expected"]) or any(args.values()):
                        raise ValueError("独立包应复跑 main.py 的全部原始验收结果，且不传参数。")
                # Expected values must be regenerated, even if supplied in the archive.
                for key in expected:
                    target = _path(run_dir, prefix+key)
                    target.parent.mkdir(exist_ok=True, parents=True)
                    target.unlink(missing_ok=True)
                env = {k: v for k, v in os.environ.items() if k.upper() in {
                    "SYSTEMROOT", "WINDIR", "PATH", "LANG", "LC_ALL", "NUMBER_OF_PROCESSORS"}}
                env.update(TMP=root, TEMP=root, HOME=root, USERPROFILE=root, MPLCONFIGDIR=root,
                           PYTHONNOUSERSITE="1", PYTHONPATH=root, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
                if "seed" in p:
                    if type(p["seed"]) != int or not 0 <= p["seed"] < 2**32:
                        raise ValueError("seed 必须是 32 位非负整数。")
                    env["PYTHONHASHSEED"] = str(p["seed"])
                result.update(environment={"python": sys.version, "system": platform.system(),
                                            "hash_seed": p.get("seed")}, inputs=inputs,
                              parameters=args, tolerances=expected)
                start = time.monotonic()
                for name in scripts:
                    remaining = timeout - (time.monotonic()-start)
                    if remaining <= 0:
                        raise TimeoutError("超过总复跑时限。")
                    # Embedded Python may ignore PYTHONPATH and omit the
                    # script directory. Replicate the documented project paths.
                    bootstrap = ("import os,sys,runpy; sys.argv=sys.argv[1:]; "
                                 "sys.path[:0]=[os.path.dirname(os.path.abspath(sys.argv[0])),os.getcwd()]; "
                                 "runpy.run_path(sys.argv[0],run_name='__main__')")
                    proc = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", bootstrap, name, *args.get(name, [])],
                                          cwd=run_dir, env=env, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=remaining)
                    result["executed"].append({"script": name, "returncode": proc.returncode})
                    if proc.returncode:
                        result.update(error=f"{name} 退出码 {proc.returncode}，请检查依赖与参数。")
                        return result
                for key, opts in expected.items():
                    result["comparison"][key] = _compare_output(_path(ws, key), _path(run_dir, prefix+key),
                                                               {"atol": 0, "rtol": 0, **opts})
                result["ok"] = all(v in {"identical", "within_tolerance"} for v in result["comparison"].values())
    except (ValueError, OSError, zipfile.BadZipFile, subprocess.TimeoutExpired, RuntimeError) as exc:
        result["error"] = str(exc)
    return result


def _official(ws, spec, issue, scripts):
    rules = spec.get("official_rules") or {}
    ctx = rules.get("context") or {}
    intake = spec.get("intake") or {}
    independent = ctx.get("independent_review") or intake.get("reviewer_mode") == "independent_host"
    if independent:
        from .blind_review import run
        registry = _path(ws, ".mh/blind")
        batches = []
        for path in registry.glob("*/manifest.json"):
            receipt = run(ws, {"op":"status", "id":path.parent.name})
            batches.append(receipt)
        if not batches or not any(r["complete"] and any(k in r["materials"] for k in
                ("paper/main.pdf", "paper/main.docx")) for r in batches):
            issue("independent_review_required", "缺少针对当前匿名成稿的完整冻结回执。自审和确定性检查须另列。", ".mh/blind")
    if "paper" in intake.get("deliverables",[]) and (independent or intake.get("reviewer_mode")=="external_if_configured"):
        from . import review_packet
        try:
            report=review_packet.current(ws)
            if report["disputed"]:
                issue("abstract_disputed","冻结回执中尚有应修订的摘要主张。",".mh/blind")
        except (OSError,KeyError,TypeError,ValueError) as exc:
            issue("rendered_review_required",str(exc),".mh/blind")
    if ctx.get("mode") != "official":
        return
    if intake.get("ai_disclosure") and "paper" in intake.get("deliverables",[]):
        from . import ai_usage
        try:
            use=ai_usage.run(ws,spec,{"op":"status"})
            if not use["team_attested"]:
                issues="、".join(use["pending"]) or "待队员核实当前成稿及工具记录"
                issue("ai_team_check_required",issues,".mh/ai_usage_log.jsonl")
        except (ValueError, OSError, TypeError, KeyError, RuntimeError) as exc:
            issue("ai_record_unreadable",str(exc),".mh/ai_usage_log.jsonl")
    for risk in rules.get("unresolved", []):
        issue("rule_unresolved", risk, ".mh/writing_spec.json")
    if not rules.get("sources"):
        issue("edition_missing", "正式提交须核实适用年份和原文。", ".mh/writing_spec.json")
    folder = _path(ws, "submission")
    team = ctx.get("team", "")
    problem = ctx.get("problem", "")
    expected = set(rules.get("required_files", [])) | set(intake.get("submission_files", []))
    name = rules.get("filename", "").replace("{team}",team).replace("{problem}", problem)
    if name:
        expected.add(name)
    if rules.get("control_sheet"):
        stem = problem+team+"cns"
        if not any((folder / (stem+ext)).is_file() for ext in (".pdf",".jpg")):
            issue("control_missing", "须由参赛队单独核实、签署并提供控制页。", "submission/"+stem+".pdf")
        else:
            expected.update(stem+ext for ext in (".pdf",".jpg") if (folder/(stem+ext)).is_file())
    detail = rules.get("ai_detail") if ctx.get("ai_used") else None
    if detail and not rules.get("ai_in_support"):
        expected.add(detail)
    if detail and rules.get("ai_in_support"):
        archives = [arc for parent in (ws, folder, _path(ws,"support"), _path(ws,"output")) for arc in parent.glob("*.zip")]
        found = False
        for archive in archives:
            with zipfile.ZipFile(_path(ws,archive.relative_to(ws).as_posix())) as z:
                found |= any(PurePosixPath(item.filename).name == detail and item.file_size for item in z.infolist())
        if not found:
            issue("ai_detail_missing", f"请在支撑包中提供 {detail}，核实版本、用途、交互、采纳修改和核验。", detail)
    for filename in sorted(expected):
        rel = "submission/" + filename
        path = _path(ws,rel)
        if not path.is_file() or not path.stat().st_size:
            issue("official_file_missing", "缺少当届要求的正式文件。", rel)
        elif filename == name:
            original = _path(ws,"paper/main"+path.suffix.lower())
            if not original.is_file() or _hash(original) != _hash(path):
                issue("stale_official_paper", "按队号命名的成稿与已审核稿件不一致。", rel)
    for path in folder.rglob("*"):
        rel = path.relative_to(ws).as_posix()
        path = _path(ws,rel)
        if not path.is_file():
            continue
        if rules.get("support") == "pdf_only" and path.name != name:
            issue("pdf_only", "仅提交规定的单份 PDF，研究材料另存。", rel)
        if rules.get("control_sheet") and path.suffix.lower() in {".zip",".rar"} and path.stem != problem+team+"fj":
            issue("support_name", "支撑材料名称与当届规则不一致。", rel)
        if path.name not in expected and path.suffix.lower() in {".log", ".py", ".json", ".toml", ".md", ".txt"}:
            issue("undeclared_work_file", "正式目录含未声明的过程文件，请另存并复核用途。", rel)
    main = _path(ws,"paper/main.pdf")
    if scripts and rules.get("require_source_code_in_appendix") and main.is_file():
        import fitz
        with fitz.open(main) as doc:
            text = "\n".join(page.get_text() for page in doc)
        for path in sorted(scripts):
            if Path(path).name.casefold() not in text.casefold():
                issue("appendix_script_check", "未能按文件名定位核验过的程序，请逐份核实附录源代码。",path)
