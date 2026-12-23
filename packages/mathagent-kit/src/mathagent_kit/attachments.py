"""Bounded attachment inventory. Never extract archive members or send cell values."""
from __future__ import annotations

from collections import Counter
from pathlib import PurePosixPath
import hashlib
import io
import re
import stat
import zipfile

from . import input_profile

MEMBERS = 320
BUDGET = 16_000_000
CHILD = 4_000_000
ARCHIVES = {".zip", ".tar", ".gz", ".rar", ".7z", ".tgz"}
TEXT = {".txt", ".md", ".pdf"}


def _kind(path):
    suffix = path.suffix.casefold()
    if suffix in ARCHIVES:
        return "archive"
    if re.search(r"字典|字段|单位|dictionary|codebook|readme|metadata", path.stem, re.I):
        return "dictionary_candidate"
    if suffix in TEXT:
        return "document"
    if suffix in (".tsv", ".csv", ".xls", ".xlsx"):
        return "table"
    return "attachment"


def inventory(paths, root, notes):
    left = BUDGET
    records = []
    hashes = {}
    truncated = False
    tables = 0

    def visit(name, size, get, depth, blocked=False):
        nonlocal left, truncated, tables
        if len(records) >= MEMBERS:
            truncated = True
            return
        path = PurePosixPath(name)
        kind = _kind(path)
        item = dict(name=name, bytes=size, kind=kind)
        records.append(item)
        if blocked:
            item["status"] = "unsafe_or_encrypted"
            return
        suffix = path.suffix.casefold()
        if size > min(CHILD, left) or (kind == "archive" and (depth >= 3 or suffix != ".zip")):
            item["status"] = "metadata_only"
            return
        left -= size
        try:
            raw = get()
            if len(raw) != size:
                raise ValueError("size")
            key = hashlib.sha256(raw).digest()
            if key in hashes:
                item["duplicate_of"] = hashes[key]
                return
            hashes[key] = name
            item["status"] = "fingerprinted"
            if kind == "archive":
                # Limit central directory parsing before zipfile allocates one object per member.
                # Ambiguous archives stay metadata-only and require a manual inspection.
                if raw.count(b"PK\x01\x02") > MEMBERS:
                    truncated = True
                    item.update(status="metadata_only", reason="entry_limit")
                    return
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    seen = set()
                    for member in archive.infolist():
                        if len(records) >= MEMBERS:
                            truncated = True
                            break
                        if member.is_dir():
                            continue
                        rel = member.filename.replace("\\", "/")
                        flags = (member.flag_bits & 1 or stat.S_ISLNK(member.external_attr >> 16)
                                 or any(p in (".", "..", "") or ":" in p or p.rstrip(" .") != p for p in rel.split("/"))
                                 or any(ord(c) < 32 for c in rel) or rel.casefold() in seen
                                 or member.file_size > 250 * max(member.compress_size, 1))
                        seen.add(rel.casefold())
                        visit(name+"!/"+rel, member.file_size, lambda: archive.read(member), depth+1, flags)
            elif depth and suffix in {".csv",".tsv"} and tables < input_profile.MAX_FILES:
                tables += 1
                item["profile"] = input_profile.delimited_bytes(raw[:input_profile.MAX_BYTES+1], suffix)
        except Exception as exc:
            item.update(status="manual_review", reason=type(exc).__name__)

    for f in sorted(paths, key=lambda p: (_kind(p) not in ("archive", "document"), str(p))):
        if len(records) >= MEMBERS:
            truncated = True
            break
        def read_selected():
            with f.open("rb") as stream:
                return stream.read(CHILD+1)
        visit(f.name if root == f else f.relative_to(root).as_posix(), f.stat().st_size, read_selected, 0)
    counts = Counter(r["kind"] for r in records)
    duplicates = sum("duplicate_of" in r for r in records)
    incomplete = sum(r.get("status") in ("manual_review","metadata_only","unsafe_or_encrypted") for r in records)
    if truncated or incomplete:
        notes.append("部分附件仅识别元数据或无法安全读取。按明细复核归档、大小、加密及格式，不能据此断言没有数据。")
    if duplicates:
        notes.append(f"已抽查内容中有 {duplicates} 份重复附件，请核实版本，防止重复计权或训练测试泄漏。")
    if counts["table"] and not counts["dictionary_candidate"]:
        notes.append("未按文件名找到独立字典。请核对字段定义、单位、编码、时间及空间边界。")
    return dict(counts=dict(counts), duplicates=duplicates, incomplete=incomplete, truncated=truncated,
                entries=records, limits=dict(total_bytes=BUDGET, per_file=CHILD, entries=MEMBERS, zip_depth=3))
