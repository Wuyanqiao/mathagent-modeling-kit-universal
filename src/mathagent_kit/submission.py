"""Static check of the submitted source bundle, without executing or extracting it."""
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
            for expected in sorted(required):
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


def _dependencies(code, name):
    tree = ast.parse(code, filename=name)
    for n in ast.walk(tree):
        if isinstance(n,ast.Constant) and isinstance(n.value,str):
            if n.value.replace("\\","/").split("/")[-1] in _CONFIGS:
                yield n.value.replace("\\","/").split("/")[-1]
        if isinstance(n,ast.ImportFrom):
            imports = [n.module or ""]
        elif isinstance(n,ast.Import):
            imports = [alias.name for alias in n.names]
        else:
            continue
        for module in imports:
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
        sizes = [item.file_size for item in items if item.filename.endswith(".py")]
        if sum(sizes)>32*1024**2 or max(sizes or [0])>4*1024**2:
            raise ValueError("待检查代码体积过大，请拆分支撑包。")
        if len(names)!=len(items):
            issue("duplicate_zip_path","压缩包存在重名条目。")
        for path in sorted(names):
            parts = PurePosixPath(path.replace("\\","/")).parts
            if not parts or path.startswith(("/","\\")) or ".." in parts or ":" in path:
                issue("unsafe_zip_path","压缩包条目路径不安全。",path)
                continue
            if ".mh" in parts or parts[-1] in (".env","config.toml"):
                issue("private_metadata","禁止提交执行状态或可能含有密钥的配置。",path)
            if not path.endswith(".py"):
                continue
            body=z.read(path)
            try:
                for need in sorted(set(_dependencies(body,path))):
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
    if not re.fullmatch(r"[\w-]+\.zip",output):
        raise ValueError("output 应为工作区根目录的 ZIP 文件名。")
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
    paths.update(f.relative_to(ws).as_posix() for f in _path(ws,"code").glob("*.py"))
    pending = list(paths)
    while pending:
        name = pending.pop()
        f = _path(ws,name)
        if not f.is_file() or (f.relative_to(ws).parts[0] not in ("code","data","tables","results","submission","figures","paper","logs")
                and not (name.startswith("_utils/") and f.suffix == ".py")
                and name not in _CONFIGS | {"README.md","requirements.txt","RESULTS.md"}):
            raise ValueError(f"不能直接打包 {name}")
        if f.name in (".env","config.toml") or f.suffix.lower() in (".key",".pem",".pfx",".zip"):
            raise ValueError(f"请移除私密文件或嵌套压缩包 {name}")
        if f.suffix == ".py":
            for need in _dependencies(f.read_bytes(),name):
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
        tmp.replace(target)
        return dict(ok=True,path=output,files=sorted(paths),findings=findings,size_bytes=target.stat().st_size,
                    limitation="静态检查不代替在干净环境复跑。请额外核对数据授权和提交范围。")
    finally:
        tmp.unlink(missing_ok=True)
