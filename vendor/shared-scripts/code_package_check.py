# -*- coding: utf-8 -*-
"""大数据竞赛代码交付核对：评委拿到 code/ 能不能照着说明跑起来。

用法（在工作区根目录运行）：
  python _utils/code_package_check.py [--code code] [--no-write]
  python _utils/code_package_check.py --paper     # 论文步骤：附录有没有收录 code/ 下全部自己写的程序

必修（❌ 开头，退出码 1）：
  1. code/main.py 存在且能解析——一键运行入口
  2. 操作说明 code/README.md 存在，写了运行环境/依赖、运行命令（main.py）和输出位置
  3. code/requirements.txt 存在；代码里 import 的第三方库都写进去了
  4. 代码里没有本机绝对路径（C:\\…、/Users/…），评委机器上不存在这些路径
  5. 代码没有引用 Modex 内部工具（_utils/ 里的模块）：评委那边没有这些文件，代码会跑不起来
  6. 每个 .py 都能通过语法解析
提醒（⚠ 开头，不阻断）：用了随机性却没固定种子、README 没说数据放哪、code/ 里有过大的文件等。

--paper 只核论文附录（官方：自己编写的程序必须放入论文附录，源程序另作支撑材料提交）：
code/ 下每个程序文件要么被 lstinputlisting 命令引用，要么八成以上的代码行原样出现在 paper/ 的 .tex 里
（选了 Word 输出的稿子是 paper/ 下的 .md，代码块里原样贴入同样算）。
另提醒（不阻断）：论文里找不到运行命令（如 python code/main.py）——官方要求附录写明实际使用的软件名称和命令。

退出码：0=通过 1=有必修项 2=没有 code/ 目录（--paper 时还包括没有 paper/）
默认写 CODE_CHECK.json；后台复核时加 --no-write，只读不写。
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import re
import sys
import tokenize
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

REPORT_NAME = "CODE_CHECK.json"
SKIP_DIRS = {"__pycache__", ".ipynb_checkpoints", ".venv", "venv", "env", "node_modules", ".git"}
README_NAMES = ("README.md", "readme.md", "README.txt", "操作说明.md", "说明.md")
LARGE_FILE_MB = 50
# 算"自己编写的程序"的扩展名（附录要收录）；README、requirements、数据和模型文件不算
PROGRAM_SUFFIXES = {".py", ".r", ".m", ".jl", ".c", ".cpp", ".h", ".java", ".sql", ".sh", ".js", ".ts", ".go", ".rs"}
APPENDIX_SHARE = 0.8      # 程序里 8 个字符以上的行，至少这么多比例要原样出现在论文源码里
# 论文里的运行命令（附录要写“实际使用的软件名称、命令”）：python code/main.py、Rscript x.R、pip install 等
RUN_COMMAND_RE = re.compile(
    r"(?i)(?:\b(?:python3?|py|rscript|julia|java|node|bash)\s+(?:-{1,2}[\w-]+\s+)*[\w./\\{}~:-]*\.(?:py|r|jl|jar|js|sh)\b"
    r"|\bmatlab\s+-(?:batch|r)\b|\bpip3?\s+install\b"
    r"|(?:运行|执行)\s*(?:\\texttt\s*\{)?\s*[\w./\\{}~:-]*\.(?:py|m|r|jl|jar|js|sh)\b)")

# import 名 → pip 包名（只列名字不同的常见库；其余按 import 名本身比对）
PIP_NAMES = {
    "sklearn": "scikit-learn", "cv2": "opencv-python", "PIL": "pillow", "yaml": "pyyaml",
    "bs4": "beautifulsoup4", "skimage": "scikit-image", "Crypto": "pycryptodome",
    "docx": "python-docx", "pptx": "python-pptx", "dateutil": "python-dateutil",
    "sentence_transformers": "sentence-transformers", "mpl_toolkits": "matplotlib",
    "google": "protobuf", "attr": "attrs", "serial": "pyserial", "Levenshtein": "python-levenshtein",
    "fitz": "pymupdf", "osgeo": "gdal", "jwt": "pyjwt", "dotenv": "python-dotenv",
    "sklearn_crfsuite": "sklearn-crfsuite", "pyecharts": "pyecharts", "geopy": "geopy",
}
# 名字不同但同一个包里带出来的：写了右边任何一个都算
ALIASES = {
    "scikit-learn": {"sklearn"}, "opencv-python": {"opencv-python-headless", "opencv-contrib-python",
                                                   "opencv-contrib-python-headless"},
    "pillow": {"pil"}, "matplotlib": {"mpl-toolkits"},
    "torch": {"pytorch"},
}
# Modex 内部工具里常被代码引用的模块名（_utils 目录存在时以它的实际内容为准）
INTERNAL_MODULES = {
    "run_compute", "compute_checkpoint", "plot_utils", "stats_utils", "results_consistency_check",
    "data_profile", "submission_check", "code_package_check", "bigdata_package", "dl_env",
    "capability_audit", "capability_check", "delivery_audit", "leakage_audit", "data_ingest_check",
    "facts_audit", "logic_audit", "claim_code_check",
}
RANDOM_LIBS = {"random", "numpy", "sklearn", "torch", "lightgbm", "xgboost", "catboost",
               "tensorflow", "keras", "torchvision", "ultralytics", "timm"}
SEED_PATTERN = re.compile(r"(default_rng\s*\(\s*(?!None\b)[\w+-]|seed\s*\(|random_state\s*=|manual_seed|set_seed|set_all_seeds|seed\s*=|SEED\s*=)")
ABS_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]{1,2}[^\\/]|(?:^|[\"'])/(?:Users|home|root)/|\\\\Users\\\\")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip().lower())


def _requirements(path: Path) -> set[str]:
    names: set[str] = set()
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return names
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "--")):
            continue
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9_.\-]*)", line)
        if match:
            names.add(_norm(match.group(1)))
    return names


def _py_files(code_dir: Path) -> list[Path]:
    files = []
    for path in sorted(code_dir.rglob("*.py")):
        if any(part in SKIP_DIRS for part in path.relative_to(code_dir).parts):
            continue
        files.append(path)
    return files


def _local_names(code_dir: Path) -> set[str]:
    names = set()
    for path in code_dir.rglob("*"):
        rel = path.relative_to(code_dir).parts
        if any(part in SKIP_DIRS for part in rel):
            continue
        if path.is_file() and path.suffix == ".py":
            names.add(path.stem)
        elif path.is_dir():
            names.add(path.name)
    return names


def _string_tokens(source: str):
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.STRING:
                yield tok.start[0], tok.string
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return


def check(root: Path, code_rel: str = "code") -> tuple[list[str], list[str], dict]:
    errors: list[str] = []
    warnings: list[str] = []
    code_dir = root / code_rel
    info: dict = {"code_dir": code_rel}
    files = _py_files(code_dir)
    info["py_files"] = [p.relative_to(root).as_posix() for p in files]
    stdlib = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}
    local = _local_names(code_dir)
    utils_dir = root / "_utils"
    internal = set(INTERNAL_MODULES)
    if utils_dir.is_dir():
        internal |= {p.stem for p in utils_dir.glob("*.py")}
    imports: dict[str, list[str]] = {}
    optional_imports: dict[str, list[str]] = {}
    seeds_seen = False
    for path in files:
        rel = path.relative_to(root).as_posix()
        try:
            with tokenize.open(path) as handle:
                source = handle.read()
            tree = ast.parse(source, filename=rel)
        except SyntaxError as exc:
            errors.append(f"{rel} 第 {exc.lineno} 行语法错误：{exc.msg}")
            continue
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            errors.append(f"{rel} 读不了（{type(exc).__name__}）")
            continue
        guarded = set()
        for node in ast.walk(tree):
            # try: import xgboost / except ImportError: 这类可选依赖只提醒，不算漏写
            if isinstance(node, ast.Try) and any(
                    handler.type is None or any(
                        isinstance(t, ast.Name) and t.id in {"ImportError", "ModuleNotFoundError", "Exception"}
                        for t in (handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]))
                    for handler in node.handlers):
                for child in node.body:
                    guarded.update(id(n) for n in ast.walk(child))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for name in names:
                top = name.split(".")[0]
                bucket = optional_imports if id(node) in guarded else imports
                bucket.setdefault(top, []).append(f"{rel}:{getattr(node, 'lineno', 0)}")
        if SEED_PATTERN.search(source):
            seeds_seen = True
        for line, literal in _string_tokens(source):
            if literal.lower().startswith(("'http", '"http', "r'http", 'r"http')):
                continue
            if ABS_PATH.search(literal):
                errors.append(f"{rel} 第 {line} 行写死了本机绝对路径 {literal[:60]}：改成相对路径或命令行参数")
    main = code_dir / "main.py"
    if not main.is_file():
        errors.append(f"缺一键运行入口 {code_rel}/main.py")
    third_party = {}
    for top, where in sorted(imports.items()):
        if top == "_utils":
            if not (utils_dir / "__init__.py").is_file():
                errors.append(f"{where[0]} 引用了 _utils，缺少本地包，请随支撑材料提供。")
            continue
        if top in stdlib or top in local:
            continue
        if top in internal:
            errors.append(f"代码引用了 Modex 内部工具 {top}（{where[0]}）：评委那边没有这个文件，"
                          "把要用的函数写进 code/ 里")
            continue
        third_party[top] = where
    for name in sorted(local & internal):
        if (code_dir / f"{name}.py").is_file():
            warnings.append(f"code/{name}.py 与内部工具同名：若是复制来的内部工具，请改写成自己的实现")
    info["third_party"] = sorted(third_party)
    req = code_dir / "requirements.txt"
    if not req.is_file():
        errors.append(f"缺依赖清单 {code_rel}/requirements.txt")
    else:
        listed = _requirements(req)
        info["requirements"] = sorted(listed)
        missing = []
        for top in third_party:
            pip_name = _norm(PIP_NAMES.get(top, top))
            accepted = {pip_name, _norm(top)} | {_norm(a) for a in ALIASES.get(pip_name, set())}
            if not accepted & listed:
                missing.append(PIP_NAMES.get(top, top))
        if missing:
            errors.append(f"requirements.txt 漏写了代码用到的库：{'、'.join(sorted(set(missing)))}")
        optional_missing = sorted({
            PIP_NAMES.get(top, top) for top in optional_imports
            if top != "_utils" and top not in stdlib and top not in local and top not in internal and top not in third_party
            and not ({_norm(PIP_NAMES.get(top, top)), _norm(top)} & listed)
        })
        if optional_missing:
            warnings.append("这些库按可选依赖导入（缺了会走备用分支），可在 requirements.txt 注明："
                            + "、".join(optional_missing))
    readme = next((code_dir / n for n in README_NAMES if (code_dir / n).is_file()), None)
    if readme is None:
        errors.append(f"缺操作说明 {code_rel}/README.md（评分要求附详细的操作说明文档）")
    else:
        text = readme.read_text(encoding="utf-8-sig", errors="replace")
        info["readme"] = readme.relative_to(root).as_posix()
        gaps = []
        if len(re.sub(r"\s", "", text)) < 200:
            gaps.append("篇幅太短（不到 200 字）")
        if "main.py" not in text:
            gaps.append("没写运行命令（python main.py …）")
        if not re.search(r"requirements|pip install|依赖|环境", text, re.I):
            gaps.append("没写运行环境与依赖安装")
        if not re.search(r"submission|输出|结果文件|生成", text):
            gaps.append("没写结果输出到哪里")
        if gaps:
            errors.append(f"操作说明 {info['readme']} 不完整：" + "；".join(gaps))
        if not re.search(r"数据|data", text, re.I):
            warnings.append("操作说明没写原始数据放在哪个目录")
        running = f"{sys.version_info.major}.{sys.version_info.minor}"
        stated = sorted(set(re.findall(r"Python\s*(3\.\d+)", text, re.I)) - {running})
        if stated:
            warnings.append(f"操作说明写的 Python 版本（{'、'.join(stated)}）与本次实际运行的 {running} 不一致，"
                            "请写实际用的版本")
    if set(third_party) & RANDOM_LIBS or "random" in imports:
        if not seeds_seen:
            warnings.append("代码用到随机性（随机数/模型训练），但没看到固定随机种子：复现结果可能对不上")
    big = []
    for path in code_dir.rglob("*"):
        if path.is_file() and not any(part in SKIP_DIRS for part in path.relative_to(code_dir).parts):
            size_mb = path.stat().st_size / 1024 / 1024
            if size_mb > LARGE_FILE_MB:
                big.append(f"{path.relative_to(root).as_posix()}（{size_mb:.0f}MB）")
    if big:
        warnings.append("code/ 里有很大的文件，支撑材料可能过大：" + "、".join(big[:5]))
    return errors, warnings, info


def program_files(root: Path, code_rel: str = "code") -> list[Path]:
    code_dir = root / code_rel
    return [path for path in sorted(code_dir.rglob("*"))
            if path.is_file() and path.suffix.lower() in PROGRAM_SUFFIXES
            and not any(part in SKIP_DIRS for part in path.relative_to(code_dir).parts)]


def word_source(root: Path) -> bool:
    """Word 稿（选了 Word 输出）：以 CLAUDE.md 参数段的 output_format 为准——中途从 PDF 改成 Word 的项目，
    paper/ 里还留着旧的 .tex，不能拿旧稿的附录充数；没有参数段时看 paper/ 里是不是只有 main.md。"""
    try:
        match = re.search(r"(?m)^- output_format: *(\S+)", (root / "CLAUDE.md").read_text(encoding="utf-8",
                                                                                         errors="replace"))
    except OSError:
        match = None
    if match:
        return match.group(1) == "docx"
    return (root / "paper" / "main.md").is_file() and not (root / "paper" / "main.tex").is_file()


def paper_source(root: Path) -> str:
    """论文源稿全文：LaTeX 稿读 paper/ 下的 .tex，Word 稿读 paper/ 下的 .md（换过格式时另一种格式的旧稿不算）。"""
    pattern = "*.md" if word_source(root) else "*.tex"
    return "\n".join(path.read_text(encoding="utf-8", errors="replace")
                     for path in sorted((root / "paper").rglob(pattern)) if path.is_file())


def appendix_gaps(root: Path, code_rel: str = "code") -> tuple[list[str], dict]:
    """论文附录缺哪些源程序。返回 (缺项说明, 明细)。"""
    tex = paper_source(root)
    tex_lines = {line.strip() for line in tex.splitlines()}
    gaps: list[str] = []
    covered = 0
    files = program_files(root, code_rel)
    for path in files:
        rel = f"{code_rel}/{path.relative_to(root / code_rel).as_posix()}"
        if re.search(r"\\lstinputlisting\s*(\[[^\]]*\])?\s*\{[^}]*" + re.escape(path.name) + r"\s*\}", tex):
            covered += 1
            continue
        lines = [line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
                 if len(line.strip()) >= 8]
        if not lines:
            covered += 1
            continue
        share = sum(1 for line in lines if line in tex_lines) / len(lines)
        if share >= APPENDIX_SHARE:
            covered += 1
        elif share > 0:
            gaps.append(f"{rel}（附录里只有约 {share:.0%} 的代码）")
        else:
            gaps.append(f"{rel}（附录里没有）")
    return gaps, {"program_files": len(files), "in_appendix": covered}


def appendix_statement_warnings(root: Path) -> list[str]:
    """附录要写实际使用的软件名称和命令（官方格式规范第 6 条）；论文里找不到运行命令只提醒。"""
    tex = paper_source(root)
    if RUN_COMMAND_RE.search(tex):
        return []
    return ["论文里没找到运行命令：官方要求附录写明实际使用的软件名称（含版本）和命令，"
            "在附录开头加一段，例如“运行环境 Python 3.11；运行命令 python main.py --data-dir data”"]


def main_paper(root: Path, code_rel: str) -> int:
    if not (root / "paper").is_dir():
        print("⚠ 还没有 paper/ 目录，无从核对论文附录")
        return 2
    for item in appendix_statement_warnings(root):
        print(f"⚠ {item}")
    gaps, info = appendix_gaps(root, code_rel)
    if gaps:
        how = ("在 paper/main.md 的附录里用代码块（```python … ```）逐个文件原样贴入" if word_source(root)
               else "用 lstlisting 原样贴入，或 \\lstinputlisting 引用 code/ 下的文件")
        print("❌ 论文附录没有收录全部自己编写的程序（官方要求程序必须放入论文附录，源程序另作支撑材料提交）："
              + "；".join(gaps[:12]) + "。" + how)
        return 1
    print(f"✅ 论文附录收录了 code/ 下全部 {info['program_files']} 个程序文件")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="大数据竞赛代码交付核对")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--code", default="code")
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--paper", action="store_true", help="只核论文附录是否收录全部源程序")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not (root / args.code).is_dir():
        print(f"⚠ 没有 {args.code}/ 目录，无从核对")
        return 2
    if args.paper:
        return main_paper(root, args.code)
    errors, warnings, info = check(root, args.code)
    for item in errors:
        print(f"❌ {item}")
    for item in warnings:
        print(f"⚠ {item}")
    if not errors:
        print(f"✅ 代码交付核对通过：{len(info.get('py_files', []))} 个源文件，"
              f"第三方库 {len(info.get('third_party', []))} 个均已写进 requirements.txt")
    if not args.no_write:
        try:
            (root / REPORT_NAME).write_text(json.dumps(
                {"ok": not errors, "errors": errors, "warnings": warnings, **info},
                ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            print(f"⚠ 核对明细没写成（{type(exc).__name__}）")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
