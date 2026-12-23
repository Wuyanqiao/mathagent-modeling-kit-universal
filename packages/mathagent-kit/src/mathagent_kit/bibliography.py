"""Local, path-independent BibTeX and Biber. Validate new entries before publication."""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree as ET

_AUX = re.compile(r"^\\(citation|bibdata|bibstyle|@input)\{([^{}\n]*)\}", re.M)
_ITEM = re.compile(r"^\s*\\bibitem\s*(?:\[(?:[^\[\]]|\[[^\]]*\])*\]\s*)?\{([^{}\r\n]+)\}", re.M)
_ENTRY = re.compile(r"^\s*\\entry\{([^{}\r\n]+)\}\{", re.M)


@contextmanager
def _ascii_dir():
    base = Path(tempfile.gettempdir())
    if not str(base).isascii() and os.name == "nt":
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetShortPathNameW(str(base), buf, len(buf))
        if 0 < n < len(buf):
            base = Path(buf.value)
    if not str(base).isascii():
        base = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Temp" if os.name == "nt" else Path("/tmp")
    if not str(base).isascii():
        raise ValueError("找不到可写的纯 ASCII 临时目录。")
    with tempfile.TemporaryDirectory(prefix="mma-bib-", dir=base) as name:
        yield Path(name)


def _file(ws, tex_dir, name, ext):
    from .execution_checks import local
    name = name.strip().replace("\\", "/")
    if (not name or name.startswith("/") or ":" in name or any(c in name for c in "\0{}%~#$\n\r")
            or "://" in name):
        raise ValueError("文献只允许使用项目中的本地文件。")
    if not name.lower().endswith(ext):
        name += ext
    # Accommodate a shared ../refs folder only when it is still inside the project.
    path = Path(os.path.abspath(tex_dir / name))
    if not path.is_relative_to(ws):
        raise ValueError("文献文件越出工作区。")
    return local(ws, path.relative_to(ws).as_posix())


def _aux(ws, tex_dir, src, depth=0, seen=None):
    seen = set() if seen is None else seen
    if src in seen or depth > 48 or len(seen) > 2048:
        raise ValueError("辅助文件递归或重复引用，请核对分章结构。")
    seen.add(src)
    for op, text in _AUX.findall(src.read_text(encoding="utf-8-sig", errors="replace")):
        if op == "@input":
            part = _file(ws, tex_dir, text, ".aux")
            if part.is_file():
                yield from _aux(ws, tex_dir, part, depth + 1, seen)
        else:
            yield op, text


def _prepare(ws, tex_dir, tmp, records, bcf):
    keys, missing, names = set(), [], {}

    def source(value):
        path = _file(ws, tex_dir, value, ".bib")
        if path not in names:
            alias = f"db{len(names):04d}.bib"
            if not path.is_file():
                missing.append(path.name)
            else:
                shutil.copyfile(path, tmp / alias)
            names[path] = alias
        return names[path]

    style = ""
    if bcf:
        content = bcf.read_bytes()
        if re.search(rb"<!DOCTYPE|<!ENTITY", content, re.I):
            raise ValueError("不接受包含外部定义的 bcf。")
        # Preserve bcf namespace declarations and the exact configuration Biber uses.
        doc = ET.fromstring(content)
        for node in doc.iter():
            kind = node.tag.split("}")[-1]
            val = (node.text or "").strip()
            if kind == "citekey" and val:
                keys.add(val)
            elif kind == "datasource":
                if node.attrib.get("type", "file") != "file" or node.attrib.get("datatype", "bibtex") != "bibtex":
                    raise ValueError("仅支持本地 BibTeX 数据源。")
                source(val)

        def replace(m):
            from xml.sax.saxutils import unescape
            return m[1] + source(unescape(m[2].strip())) + m[3]
        xml, n = re.subn(r"(<(?:[\w.-]+:)?datasource\b[^>]*>)([^<>]+)(</(?:[\w.-]+:)?datasource>)",
                         replace, content.decode("utf-8-sig"))
        if n != sum(1 for t in doc.iter() if t.tag.split("}")[-1] == "datasource"):
            raise ValueError("Biber 数据源无法安全重写。")
        (tmp / "paper.bcf").write_text(xml, encoding="utf8")
    else:
        lines = []
        for op, value in records:
            if op == "citation":
                keys.update(k.strip() for k in value.split(",") if k.strip())
            elif op == "bibdata":
                value = ",".join(source(x)[:-4] for x in value.split(","))
            elif op == "bibstyle":
                style = value
                path = _file(ws, tex_dir, value, ".bst")
                if path.is_file():
                    shutil.copyfile(path, tmp / "custom.bst")
                    value = "custom"
                elif not re.fullmatch(r"[A-Za-z0-9._+-]+", value) or ".." in value:
                    raise ValueError("找不到项目下的文献样式。")
            lines.append("\\" + op + "{" + value + "}\n")
        (tmp / "paper.aux").write_text("".join(lines), encoding="utf8")
    return keys - {"*"}, missing, style


def validate_bbl(data: bytes, requested: set[str], *, biber=False):
    text = data.decode("utf-8-sig")
    # Drop TeX comments before checking. A commented-out entry is not a citation.
    text = re.sub(r"(?<!\\)%[^\n]*", "", text)
    keys = (_ENTRY if biber else _ITEM).findall(text)
    absent = sorted(requested - set(keys))
    closed = (len(re.findall(r"\\endentry\b", text)) == len(keys) and r"\endinput" in text
              if biber else r"\begin{thebibliography}" in text and r"\end{thebibliography}" in text)
    return {"bytes": len(data), "entries": len(keys), "cited": len(requested),
            "coverage": (len(requested) - len(absent)) / max(len(requested), 1) if requested else None,
            "missing_keys": absent[:25], "complete": closed,
            "ok": bool(len(data) >= 32 and keys and not absent and closed)}


def _commit(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        pending = Path(f.name)
        f.write(data)
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def run(ws, main, bcf_updated, find_binary, miktex, compile_step, report):
    """Return None for documents without a bibliography, a process result otherwise."""
    from .execution_checks import local
    def sibling(ext):
        return local(ws, main.with_suffix(ext).relative_to(ws).as_posix())
    def failure(message, code=1):
        return subprocess.CompletedProcess([name], code, "", f"{name}: {message}")
    name = "Biber" if bcf_updated else "BibTeX"
    try:
        src = sibling(".aux")
        bcf = sibling(".bcf") if bcf_updated else None
        records = list(_aux(ws, main.parent, src)) if src.is_file() and not bcf else []
        if not bcf and not any(op == "bibdata" for op, _ in records):
            return None
        report.update(engine=name, sandbox="ascii", attempts=[])
        binary = find_binary(name.lower())
        if not binary:
            return failure("未找到本地文献处理器。", 127)
        flags = ["--disable-installer"] if not bcf and miktex(binary) else []
        if bcf:
            flags = ["--noconf"]
        with _ascii_dir() as tmp:
            keys, missing, style = _prepare(ws, main.parent, tmp, records, bcf)
            out = tmp / "paper.bbl"
            engines = [(binary, flags)]
            aux_file = tmp / "paper.aux"
            original = aux_file.read_text(encoding="utf8") if not bcf else ""
            # The preferred name has changed across gbt7714 releases. Try a
            # compatible processor before changing even an equivalent style.
            aliases = {"gbt7714-numeric": "gbt7714-numerical", "gbt7714-numerical": "gbt7714-numeric"}
            styles = [style]
            if style in aliases and not (tmp / "custom.bst").is_file():
                styles.append(aliases[style])
            if style.startswith("gbt7714") and miktex(binary):
                # The small MiKTeX BibTeX can crash even on an ASCII-only fixture.
                # Run variants only when available next to the existing distribution.
                variants = []
                for tool, args in [("bibtexu", ["-W"]), ("bibtex8", ["-8", "-W"])]:
                    candidate = shutil.which(tool, path=str(Path(binary).parent))
                    if candidate:
                        variants.append((candidate, args))
                engines = variants + engines

            for use_style in styles:
                if use_style != style:
                    new = re.sub(r"\\bibstyle\{[^}]*\}", lambda _: r"\bibstyle{" + use_style + "}", original)
                    aux_file.write_text(new, encoding="utf8")
                    report["fallback"] = use_style
                for processor, options in engines:
                    out.unlink(missing_ok=True)
                    step = compile_step([processor, *options, "paper"], cwd=tmp)
                    data = out.read_bytes() if out.is_file() else b""
                    try:
                        check = validate_bbl(data, keys, biber=bool(bcf))
                    except UnicodeDecodeError:
                        check = dict(validate_bbl(b"", keys), encoding_error=True, bytes=len(data))
                    report["attempts"].append({**check, "returncode": step.returncode,
                                               "processor": Path(processor).stem.lower(),
                                               "style": use_style, "missing_files": missing})
                    if not step.returncode and not missing and check["ok"]:
                        _commit(sibling(".bbl"), data)
                        report.update(ok=True, **{k: check[k] for k in ("bytes", "entries", "cited", "coverage")})
                        return step
                    if step.returncode == 124 or missing or check["ok"] or (check["entries"] and check["missing_keys"]):
                        break
                if step.returncode == 124 or missing or (check["entries"] and check["missing_keys"]):
                    break
            report["ok"] = False
            return failure(f"文献未通过，缺文件 {missing}，缺引用 {check['missing_keys']}，"
                           f"条目 {check['entries']}，字节 {check['bytes']}。"
                           + (step.stderr or step.stdout or "")[-600:], step.returncode or 1)
    except (ET.ParseError, ValueError, OSError) as exc:
        report["ok"] = False
        return failure(str(exc))
