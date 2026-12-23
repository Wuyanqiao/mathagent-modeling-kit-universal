#!/usr/bin/env python3
r"""编译预处理的改稿留痕与保护（第一档 A5，2026-10-08）。

compile_utils.sh 在编译前会自动改论文源码（路径、浮动符、表格、图宽……）。以前这些改动
不告诉任何人：表里的 ✓/✗ 被清空、含分页命令的整行被删、手调过的图宽在下次预处理时被改回去，
只有模型自己存快照对比才看得出来。本工具：

  snapshot <paper>          预处理前给论文源码拍快照（.mh/precompile/<时间>/），打印快照目录
  report <snapshot>         预处理后逐文件对比，写出改动清单 CHANGES.md，登记到
                            .mh/precompile/changes.json（步骤卡读它）；没有改动就删掉这份快照
  restore <snapshot> [文件]  用快照恢复指定文件（不指定 = 恢复全部被改动/删除的文件）
  symbols <文件...>          ✓/✗ 换成任何字体都有的 √/×，其余表情删掉，逐个报告
  drop <命令> <文件...>      只删命令本身；原来 sed 把含命令的整行删掉，同行的标题/正文跟着丢
  widths-record <paper>     预处理结束时登记每处 \includegraphics 的写法（见 WidthContext）

图宽登记：模型为了过 8pt 检查手调了某张图的宽度后再跑预处理，以前会被"权威回填"改回去，
检查又不过，反复返工。现在预处理结束时记下每处插图的写法和整份文件的指纹（不含图宽参数）；
下次预处理时，文件其余内容没变、只有这处图宽变了，就认定是手调，保留不改。文件被整章重写
（指纹变了）时照常按 latex_includes 回填，写作步写错的宽度仍能纠正。
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

GUARD_DIR = Path(".mh") / "precompile"
LEDGER_NAME = "width_ledger.json"
CHANGES_NAME = "changes.json"
NOTES_NAME = "notes.jsonl"
KEEP_SNAPSHOTS = 10
KEEP_RECORDS = 30
MAX_FILE_BYTES = 5 * 1024 * 1024
DIFF_LINES_PER_FILE = 300
SUMMARY_FILES = 15

# 与 compile_utils.sh 4.5 段、收尾"满宽兜底"段同一套：并排图（minipage/subfigure/subfloat）不参与
SIDE_BY_SIDE_RE = re.compile(
    r'\\begin\{(minipage|subfigure|subfloat)\}.*?\\end\{\1\}'
    r'|\\subfloat\b.*?\\includegraphics\[[^\]]*\]\{[^}]*\}'
    r'|\\subfigure\b.*?\\includegraphics\[[^\]]*\]\{[^}]*\}',
    re.DOTALL)
INCLUDE_RE = re.compile(r'\\includegraphics\[([^\]]*)\]\s*\{([^}]*)\}')
_INCLUDE_OPTS_RE = re.compile(r'(\\includegraphics)\[[^\]]*\]')

CHECK_MARKS = "✓✔✅☑"
CROSS_MARKS = "✗✘❌☒✕✖"
# 原 sed 删除的那一组（含 ⚠️ 的变体选择符）+ 零宽字符；宋体等正文字体里都没有，会印成方框
DROPPED_SYMBOLS = "⚠⛔🔥💡📊📋🎯🔧♪ſ\ufe0f\u200b\u200c\u200d\ufeff"
CHECK_TEX = r"\ensuremath{\surd}"
CROSS_TEX = r"\ensuremath{\times}"
_LITERAL_RE = re.compile(
    r"\\begin\s*\{\s*(verbatim\*?|Verbatim\*?|BVerbatim|LVerbatim|lstlisting|minted|comment)\s*\}"
    r"[\s\S]*?\\end\s*\{\s*\1\s*\}"
)

DROP_COMMANDS = {
    "maketitle": (re.compile(r"(?<!\\)\\maketitle(?![A-Za-z@])"), r"\maketitle"),
    "clearpage": (re.compile(r"(?<!\\)\\clearpage(?![A-Za-z@])"), r"\clearpage"),
    "nopagebreak": (re.compile(r"(?<!\\)\\nopagebreak(?:\s*\[\s*\d\s*\])?(?![A-Za-z@])"), r"\nopagebreak"),
    "latex-includes": (re.compile(
        r"(?<!\\)\\input\s*\{[^{}\n]*latex_includes[^{}\n]*\}|(?<!\\)\\input\s+[^\s{}%]*latex_includes[^\s{}%]*"
    ), r"\input{…latex_includes…}"),
}


# --- small helpers -------------------------------------------------------------

def _now() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return now.isoformat(timespec="seconds"), now.astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _root(paper_dir: str | Path) -> Path:
    return Path(paper_dir).resolve().parent


def _rel(root: Path, path: str | Path) -> str:
    return Path(os.path.relpath(Path(path).resolve(), root)).as_posix()


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def _split_comment(line: str) -> tuple[str, str]:
    """Split a TeX line at its first unescaped percent sign."""
    for pos, char in enumerate(line):
        if char == "%":
            slashes = len(line[:pos]) - len(line[:pos].rstrip("\\"))
            if slashes % 2 == 0:
                return line[:pos], line[pos:]
    return line, ""


def _decode(data: bytes) -> str | None:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def note(kind: str, payload: dict) -> None:
    """Attach a structured note to the running snapshot (compile_utils exports its path)."""
    snap = os.environ.get("MH_PRECOMPILE_SNAPSHOT", "").strip()
    if not snap or not Path(snap).is_dir():
        return
    try:
        with open(Path(snap) / NOTES_NAME, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"kind": kind, **payload}, ensure_ascii=False) + "\n")
    except OSError:
        pass


# --- snapshot / report / restore -------------------------------------------------

def tracked_files(root: Path, paper_dir: Path) -> list[Path]:
    """Every source compile_utils.sh may rewrite: the paper's .tex tree plus figures/ and tables/ .tex."""
    found: set[Path] = set()
    paper = paper_dir.resolve()
    if paper.is_dir():
        found.update(p for p in paper.rglob("*.tex") if p.is_file())
    for sub in ("figures", "tables"):
        folder = root / sub
        if folder.is_dir():
            found.update(p for p in folder.glob("*.tex") if p.is_file())
    keep = []
    for path in sorted(found):
        try:
            rel = path.resolve().relative_to(root)
        except ValueError:
            continue
        if ".mh" in rel.parts or path.stat().st_size > MAX_FILE_BYTES:
            continue
        keep.append(path)
    return keep


def snapshot(paper_dir: Path) -> Path:
    root = _root(paper_dir)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    snap = root / GUARD_DIR / stamp
    files = {}
    for path in tracked_files(root, paper_dir):
        data = path.read_bytes()
        rel = _rel(root, path)
        target = snap / "files" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        files[rel] = hashlib.sha256(data).hexdigest()
    created, _local = _now()
    _write_json(snap / "manifest.json", {
        "version": 1, "created": created, "paper_dir": _rel(root, paper_dir), "files": files,
    })
    return snap


def _load_snapshot(snap: Path) -> tuple[Path, dict]:
    manifest = _read_json(snap / "manifest.json", {})
    if manifest.get("version") != 1 or not isinstance(manifest.get("files"), dict):
        raise ValueError(f"不是有效的预处理快照：{snap}")
    return snap.resolve().parents[2], manifest


def _status(root: Path, manifest: dict) -> list[tuple[str, str]]:
    before = manifest["files"]
    current = {_rel(root, p) for p in tracked_files(root, root / manifest["paper_dir"])}
    changes = []
    for rel, digest in sorted(before.items()):
        path = root / rel
        if not path.is_file():
            changes.append((rel, "removed"))
        elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            changes.append((rel, "modified"))
    changes.extend((rel, "added") for rel in sorted(current - set(before)))
    return changes


def _notes(snap: Path) -> list[dict]:
    out = []
    try:
        lines = (snap / NOTES_NAME).read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict) and isinstance(item.get("kind"), str):
            out.append(item)
    return out


def _diff(old: str, new: str, rel: str) -> tuple[list[str], int, int]:
    lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), f"预处理前/{rel}", f"预处理后/{rel}",
                                      n=1, lineterm=""))
    added = sum(1 for line in lines if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in lines if line.startswith("-") and not line.startswith("---"))
    return lines, added, removed


def _locate(root: Path, rel: object, text: object) -> int | None:
    """Line of the first mention in the file as preprocessing left it (later steps shift lines)."""
    if not isinstance(rel, str) or not isinstance(text, str) or not text:
        return None
    try:
        content = (root / rel).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    for number, line in enumerate(content.splitlines(), 1):
        if text in _split_comment(line)[0]:
            return number
    return None


def _note_lines(notes: list[dict], root: Path | None = None) -> list[str]:
    lines = []
    for item in notes:
        kind = item["kind"]
        if kind == "symbols":
            parts = [f"{n} 个 {ch} 换成 {'√' if ch in CHECK_MARKS else '×'}" for ch, n in item.get("replaced", {}).items()]
            parts += [f"删除 {n} 个 {ch if ch.isprintable() and ch.strip() else 'U+%04X' % ord(ch)}"
                      for ch, n in item.get("dropped", {}).items()]
            lines.append(f"- {item.get('file')}：" + "、".join(parts))
        elif kind == "drop":
            lines.append(f"- {item.get('file')}：删除 {item.get('count')} 处 {item.get('command')}"
                         "（只删命令本身，同一行其余内容保留）")
        elif kind == "width_kept":
            lines.append(f"- {item.get('file')}：{item.get('figure')} 保留手调宽度 `{item.get('opts')}`"
                         "（上次预处理之后改过，不再改回 latex_includes 的值）")
        elif kind == "table_slim":
            lines.append(f"- {item.get('file')}：{item.get('summary')}")
        elif kind == "table_slim_ref":
            line = (_locate(root, item.get("file"), item.get("text")) if root else None) or item.get("line")
            lines.append(f"- ⚠ {item.get('file')} 第 {line} 行提到「{item.get('text')}」，"
                         f"它在正文表「{item.get('table')}」里被省略了：{item.get('advice')}")
        elif kind == "preamble_kept":
            lines.append(f"- {item.get('file')}：用户上传的模板，预处理动到的导言区已换回原样（正文的修正保留）")
    return lines


def report(snap: Path) -> int:
    root, manifest = _load_snapshot(snap)
    changes = _status(root, manifest)
    notes = _notes(snap)
    if not changes:
        # 没改任何文件就不留快照和记录；"保留了手调宽度"这类说明照样打印给模型看
        shutil.rmtree(snap, ignore_errors=True)
        print("=== 预处理没有改动论文源码 ===")
        for line in _note_lines(notes, root)[:SUMMARY_FILES]:
            print("  " + line)
        return 0
    created, local = _now()
    rel_snap = _rel(root, snap)
    summary, details, records = [], [], []
    total_added = total_removed = 0
    for rel, status in changes:
        old_path, new_path = snap / "files" / rel, root / rel
        old = (_decode(old_path.read_bytes()) or "") if old_path.is_file() else ""
        new = (_decode(new_path.read_bytes()) or "") if new_path.is_file() else ""
        lines, added, removed = _diff(old, new, rel)
        total_added += added
        total_removed += removed
        label = {"modified": "改动", "added": "新增", "removed": "删除"}[status]
        summary.append(f"- {rel}（{label}）：+{added} / −{removed} 行")
        records.append({"path": rel, "status": status, "added": added, "removed": removed})
        shown = lines[:DIFF_LINES_PER_FILE]
        details += [f"### {rel}", "", "```diff", *shown]
        if len(lines) > len(shown):
            details.append(f"…（还有 {len(lines) - len(shown)} 行，用快照里的 files/{rel} 自行对比）")
        details += ["```", ""]
    note_lines = _note_lines(notes, root)
    body = [
        f"# 编译预处理改动清单（{local}）", "",
        f"快照：`{rel_snap}/`（预处理前的原样文件在 `files/` 下）", "",
        "改错了可以恢复：", "",
        f"- 恢复某个文件：`python _utils/precompile_guard.py restore {rel_snap} paper/sections/xxx.tex`",
        f"- 恢复全部被改动的文件：`python _utils/precompile_guard.py restore {rel_snap}`", "",
        f"## 改了 {len(changes)} 个文件（+{total_added} / −{total_removed} 行）", "",
        *(summary or ["- （没有文件内容变化）"]), "",
    ]
    if note_lines:
        body += ["## 需要知道的改动", "", *note_lines, ""]
    body += ["## 逐文件改动", "", *details]
    (snap / "CHANGES.md").write_text("\n".join(body) + "\n", encoding="utf-8")

    ledger_path = root / GUARD_DIR / CHANGES_NAME
    runs = _read_json(ledger_path, [])
    runs.append({
        "time": created, "snapshot": rel_snap, "report": f"{rel_snap}/CHANGES.md",
        "files": records, "added": total_added, "removed": total_removed,
        "notes": note_lines[:20],
    })
    _write_json(ledger_path, runs[-KEEP_RECORDS:])
    _prune(root)

    print(f"=== 预处理改了 {len(changes)} 个文件（+{total_added} / −{total_removed} 行），"
          f"清单：{rel_snap}/CHANGES.md（可恢复）===")
    for line in summary[:SUMMARY_FILES]:
        print("  " + line)
    if len(summary) > SUMMARY_FILES:
        print(f"  …另有 {len(summary) - SUMMARY_FILES} 个文件，见清单")
    for line in note_lines[:SUMMARY_FILES]:
        print("  " + line)
    return 0


def _prune(root: Path) -> None:
    folder = root / GUARD_DIR
    snaps = sorted(p for p in folder.iterdir() if p.is_dir() and (p / "manifest.json").is_file())
    for old in snaps[:-KEEP_SNAPSHOTS]:
        shutil.rmtree(old, ignore_errors=True)


def _snapshot_rel(root: Path, raw: str) -> str:
    for base in (Path.cwd(), root):
        candidate = (base / raw).resolve()
        try:
            return candidate.relative_to(root).as_posix()
        except ValueError:
            continue
    return Path(raw).as_posix()


def restore(snap: Path, paths: list[str]) -> int:
    root, manifest = _load_snapshot(snap)
    status = dict(_status(root, manifest))
    targets = [_snapshot_rel(root, p) for p in paths] or [
        rel for rel, state in status.items() if state in ("modified", "removed")
    ]
    if not targets:
        print("没有需要恢复的文件：当前源码与快照一致")
        return 0
    backup = snap / "before_restore" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    failed = 0
    for rel in targets:
        source = snap / "files" / rel
        if not source.is_file():
            print(f"⚠ 快照里没有 {rel}（预处理前不存在，或不在快照范围内）")
            failed += 1
            continue
        target = root / rel
        if target.is_file():
            keep = backup / rel
            keep.parent.mkdir(parents=True, exist_ok=True)
            keep.write_bytes(target.read_bytes())
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        print(f"  已恢复 {rel}")
    added = [rel for rel, state in status.items() if state == "added"]
    if added and not paths:
        print("  预处理新增的文件未删除（恢复后多半已不被引用）：" + "、".join(added))
    if backup.is_dir():
        print(f"  恢复前的版本另存在 {_rel(root, backup)}/")
    return 1 if failed else 0


# --- in-place fixes that replace whole-line sed deletions -----------------------

def _literal_spans(text: str) -> list[tuple[int, int]]:
    return [m.span() for m in _LITERAL_RE.finditer(text)]


def fix_symbols(text: str) -> tuple[str, dict, dict]:
    """✓/✗ → √/× outside literal blocks; other symbols removed. Returns (text, replaced, dropped)."""
    replaced: dict[str, int] = {}
    dropped: dict[str, int] = {}
    out, pos = [], 0
    spans = _literal_spans(text) + [(len(text), len(text))]
    for start, end in spans:
        for char in text[pos:start]:
            if char in CHECK_MARKS or char in CROSS_MARKS:
                replaced[char] = replaced.get(char, 0) + 1
                out.append(CHECK_TEX if char in CHECK_MARKS else CROSS_TEX)
            elif char in DROPPED_SYMBOLS:
                dropped[char] = dropped.get(char, 0) + 1
            else:
                out.append(char)
        # Code listings print verbatim: a macro would show up as text, so keep the old removal.
        for char in text[start:end]:
            if char in CHECK_MARKS or char in CROSS_MARKS or char in DROPPED_SYMBOLS:
                dropped[char] = dropped.get(char, 0) + 1
            else:
                out.append(char)
        pos = end
    return "".join(out), replaced, dropped


def fix_drop(text: str, pattern: re.Pattern) -> tuple[str, int]:
    """Remove active occurrences of one command; a line left empty by it is removed too."""
    lines = text.split("\n")
    out, count = [], 0
    for line in lines:
        cr = "\r" if line.endswith("\r") else ""
        body = line[:-1] if cr else line
        active, comment = _split_comment(body)
        new_active, n = pattern.subn("", active)
        if not n:
            out.append(line)
            continue
        count += n
        if not new_active.strip() and not comment:
            continue
        # Keep every other character as it was: "text%" vs "text %" differ in TeX.
        out.append(new_active + comment + cr)
    return "\n".join(out), count


def _rewrite_files(files: list[str], fixer, describe) -> int:
    for name in files:
        path = Path(name)
        if not path.is_file():
            continue
        text = _decode(path.read_bytes())
        if text is None:
            print(f"  ⚠ {path.name} 不是 UTF-8 编码，未处理（原文不动）")
            continue
        new, info = fixer(text)
        if new != text:
            path.write_bytes(new.encode("utf-8"))
            describe(path, info)
    return 0


def run_symbols(files: list[str]) -> int:
    def fixer(text):
        new, replaced, dropped = fix_symbols(text)
        return new, (replaced, dropped)

    def describe(path, info):
        replaced, dropped = info
        parts = [f"{n} 个 {ch} 换成 {'√' if ch in CHECK_MARKS else '×'}" for ch, n in replaced.items()]
        parts += [f"删除 {n} 个 {ch if ch.isprintable() and ch.strip() else 'U+%04X' % ord(ch)}"
                  for ch, n in dropped.items()]
        print(f"  {path.name}：" + "、".join(parts))
        note("symbols", {"file": path.as_posix(), "replaced": replaced, "dropped": dropped})

    return _rewrite_files(files, fixer, describe)


def run_drop(command: str, files: list[str]) -> int:
    pattern, shown = DROP_COMMANDS[command]

    def fixer(text):
        return fix_drop(text, pattern)

    def describe(path, count):
        print(f"  {path.name}：删除 {count} 处 {shown}（只删命令本身，同一行其余内容保留）")
        note("drop", {"file": path.as_posix(), "command": shown, "count": count})

    return _rewrite_files(files, fixer, describe)


# --- figure width ledger ----------------------------------------------------------

def file_signature(content: str) -> str:
    """Fingerprint of a source file ignoring \\includegraphics options."""
    return hashlib.sha256(_INCLUDE_OPTS_RE.sub(r"\1[]", content).encode("utf-8")).hexdigest()[:24]


def _mask(content: str) -> str:
    return SIDE_BY_SIDE_RE.sub("@@MHSIDE@@", content)


def _include_keys(masked: str):
    counts: dict[str, int] = {}
    for match in INCLUDE_RE.finditer(masked):
        path = match.group(2).strip()
        n = counts.get(path, 0)
        counts[path] = n + 1
        yield f"{path}#{n}", match.group(1)


def load_ledger(root: Path) -> dict:
    ledger = _read_json(root / GUARD_DIR / LEDGER_NAME, {})
    if ledger.get("version") != 1 or not isinstance(ledger.get("files"), dict):
        return {"version": 1, "files": {}}
    return ledger


class WidthContext:
    """Per-file width decisions for compile_utils.sh 4.5 (one Python process per file)."""

    def __init__(self, paper_dir: str | Path, tex_path: str | Path, content: str) -> None:
        self.root = _root(paper_dir)
        self.rel = _rel(self.root, tex_path)
        self.ledger = load_ledger(self.root)
        record = self.ledger["files"].get(self.rel)
        same = (isinstance(record, dict) and not record.get("pending")
                and record.get("sig") == file_signature(content))
        self.previous = record.get("includes", {}) if same else {}
        self.counts: dict[str, int] = {}
        self.manual: dict[str, bool] = {}
        self.kept: list[tuple[str, str]] = []

    def keep_manual(self, path: str, opts: str, authority: str | None) -> bool:
        """Call once per \\includegraphics, in document order of the masked content."""
        path = path.strip()
        n = self.counts.get(path, 0)
        self.counts[path] = n + 1
        key = f"{path}#{n}"
        entry = self.previous.get(key)
        manual = (isinstance(entry, dict) and opts != authority
                  and (entry.get("manual") is True or entry.get("opts") != opts))
        self.manual[key] = manual
        if manual:
            self.kept.append((path, opts))
        return manual

    def save(self, final_masked: str) -> None:
        includes = {key: {"opts": opts, "manual": bool(self.manual.get(key))}
                    for key, opts in _include_keys(final_masked)}
        self.ledger["files"][self.rel] = {"sig": None, "pending": True, "includes": includes}
        _write_json(self.root / GUARD_DIR / LEDGER_NAME, self.ledger)
        for path, opts in self.kept:
            note("width_kept", {"file": self.rel, "figure": path.rsplit("/", 1)[-1], "opts": opts})


def manual_keys(paper_dir: str | Path, tex_path: str | Path) -> set[str]:
    root = _root(paper_dir)
    record = load_ledger(root)["files"].get(_rel(root, tex_path), {})
    includes = record.get("includes", {}) if isinstance(record, dict) else {}
    return {key for key, entry in includes.items() if isinstance(entry, dict) and entry.get("manual") is True}


def include_keys(masked: str) -> list[str]:
    return [key for key, _opts in _include_keys(masked)]


def record_widths(paper_dir: Path) -> int:
    """Finalize the files 4.5 handled in this run: fingerprint + options as preprocessing left them."""
    root = _root(paper_dir)
    ledger = load_ledger(root)
    changed = False
    for rel, record in list(ledger["files"].items()):
        if not isinstance(record, dict) or not record.get("pending"):
            continue
        path = root / rel
        if not path.is_file():
            del ledger["files"][rel]
            changed = True
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        decided = record.get("includes", {})
        includes = {key: {"opts": opts, "manual": bool((decided.get(key) or {}).get("manual"))}
                    for key, opts in _include_keys(_mask(content))}
        ledger["files"][rel] = {"sig": file_signature(content), "includes": includes}
        changed = True
    if changed:
        _write_json(root / GUARD_DIR / LEDGER_NAME, ledger)
    return 0


def _split_preamble(text: str) -> tuple[str, str]:
    """(导言区, 从 \\begin{document} 起的其余部分)：切在第一个不在注释里的 \\begin{document}。"""
    pos = 0
    for line in text.splitlines(keepends=True):
        code, _comment = _split_comment(line)
        found = code.find("\\begin{document}")
        if found >= 0:
            return text[:pos + found], text[pos + found:]
        pos += len(line)
    return text, ""


def keep_preamble(snap: Path, paper_dir: Path) -> int:
    """用户上传的 LaTeX 模板：预处理不许改导言区。main.tex 的导言区和进预处理时（快照）不一样，就换回快照里的，
    正文部分的修正保留。只在 compile_utils.sh 判断出是用户模板时调用。"""
    try:
        root, _manifest = _load_snapshot(snap)
    except ValueError:
        return 0
    main = Path(paper_dir) / "main.tex"
    rel = _rel(root, main)
    before_path = snap / "files" / rel
    if not before_path.is_file() or not main.is_file():
        return 0
    before, now = _decode(before_path.read_bytes()), _decode(main.read_bytes())
    if before is None or now is None:
        return 0
    old_preamble, _old_rest = _split_preamble(before)
    new_preamble, new_rest = _split_preamble(now)
    if old_preamble == new_preamble or not new_rest:
        return 0
    main.write_bytes((old_preamble + new_rest).encode("utf-8"))
    note("preamble_kept", {"file": rel})
    print("  ⚠ 用户上传的模板：预处理动到了导言区，已换回原样（正文的修正保留）")
    return 0


# --- CLI ------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(description="编译预处理的改稿留痕与保护")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("snapshot").add_argument("paper_dir", type=Path)
    sub.add_parser("report").add_argument("snapshot", type=Path)
    restore_parser = sub.add_parser("restore")
    restore_parser.add_argument("snapshot", type=Path)
    restore_parser.add_argument("paths", nargs="*")
    sub.add_parser("symbols").add_argument("files", nargs="*")
    drop_parser = sub.add_parser("drop")
    drop_parser.add_argument("name", choices=sorted(DROP_COMMANDS))
    drop_parser.add_argument("files", nargs="*")
    sub.add_parser("widths-record").add_argument("paper_dir", type=Path)
    keep_parser = sub.add_parser("keep-preamble")
    keep_parser.add_argument("snapshot", type=Path)
    keep_parser.add_argument("paper_dir", type=Path)
    args = parser.parse_args(argv)
    if args.command == "snapshot":
        print(snapshot(args.paper_dir).as_posix())
        return 0
    if args.command == "report":
        return report(args.snapshot)
    if args.command == "restore":
        return restore(args.snapshot, args.paths)
    if args.command == "symbols":
        return run_symbols(args.files)
    if args.command == "drop":
        return run_drop(args.name, args.files)
    if args.command == "keep-preamble":
        return keep_preamble(args.snapshot, args.paper_dir)
    return record_widths(args.paper_dir)


if __name__ == "__main__":
    raise SystemExit(main())
