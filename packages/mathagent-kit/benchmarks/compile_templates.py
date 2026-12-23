"""Compile the bundled manuscript skeletons offline, with short synthetic chapters."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mathagent_kit import runtime


def check(src):
    key = "/".join(src.parts[-3:-1])
    engine = "pdflatex" if key.startswith("en/") else "xelatex"
    binary = runtime.find_binary(engine)
    if not binary:
        return key, {"error": f"Missing {engine}"}
    with tempfile.TemporaryDirectory(prefix="mma-tex-test-") as tmp:
        work = Path(tmp) / "paper"
        shutil.copytree(src.parent, work)
        text = re.sub(r"%[^\n]*", "", src.read_text(encoding="utf8"))
        filled = []
        for dep in re.findall(r"\\input\{([\w/.-]+)\}", text):
            part = (work / dep).with_suffix(".tex").resolve()
            if not part.is_relative_to(work.resolve()):
                raise ValueError(dep)
            if not part.exists():
                part.parent.mkdir(exist_ok=True, parents=True)
                part.write_text("Mathematical modeling validation. $y=2x+1$.\\par\n", encoding="utf8")
                filled.append(dep)
        flags = ["--disable-installer", "--disable-write18"] if runtime._is_miktex(binary) else ["-no-shell-escape"]
        cmd = [binary, *flags, "-halt-on-error", "-interaction=nonstopmode", "-file-line-error", "main.tex"]
        try:
            for _ in range(2):
                result = subprocess.run(cmd, cwd=work, timeout=270, capture_output=True)
                if result.returncode:
                    return key, {"error": (result.stdout + result.stderr).decode("utf8", "replace")[-1000:]}
            with pymupdf.open(work / "main.pdf") as pdf:
                if not len(pdf):
                    return key, {"error": "Empty PDF"}
                return key, {"pages": len(pdf), "synthetic_inputs": filled}
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            return key, {"error": str(exc)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("templates", nargs="*", help="Optional folder names such as cumcm")
    args = parser.parse_args()
    files = [s for s in (ROOT / "templates/latex").glob("*/*/main.tex")
             if not args.templates or s.parent.name in args.templates]
    with ThreadPoolExecutor(args.jobs) as pool:
        checks = dict(pool.map(check, files))
    passed = sum("pages" in row for row in checks.values())
    print(json.dumps({"total": len(checks), "passed": passed, "results": checks}, ensure_ascii=False))
    sys.exit(0 if passed and passed == len(files) else 1)
