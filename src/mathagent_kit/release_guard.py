"""Source package checks. Runs before writing and on every archive member."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import stat
import unicodedata
import zipfile

PRIVATE = {".mh","external_kb","private_kb","local_kb","engineering-archive","upgrade-local",
           "local_vectors","refs_raw.jsonl","credentials.json","config.toml","secrets.json",
           "private","local-kb","private-kb","external-kb","__pycache__",".env"}
FORMATS = {".doc",".docx",".docm",".xls",".xlsx",".ppt",".pptx",".pptm",".pdf",".db",
           ".faiss",".sqlite",".sqlite3",".index",".pkl",".pickle",".npz",".npy",".parquet",
           ".7z",".rar",".tgz",".tar",".gz",".zip",".bz2",".whl",".xz",".pyc"}
APPROVED = {
    "templates/latex/zh/huawei/logo.pdf": "d91446bd2df1da0fb07e4ad0b4af5887d8e9a9e4280ba8cc9781740c3a6430fc",
    "templates/latex/zh/huawei/title.pdf": "d373fd001e6d5f8a4025be09a138ba95cb99249b3389cbcdb27e145308cb9491",
}
MAX = 80 * 1024**2


def canonical(name):
    n = unicodedata.normalize("NFKC",str(name).replace("\\","/")).casefold()
    for part in n.split("/"):
        if (not part or part in {".",".."} or part.rstrip(" .") != part or ":" in part
                or any(ord(c)<32 for c in part) or part in PRIVATE or part.startswith(".env.")
                or ".local-kb." in part):
            raise ValueError("forbidden path")
    return n


def member(name, data):
    key = canonical(name)
    if APPROVED.get(key) and hashlib.sha256(data).hexdigest() == APPROVED[key]:
        return
    if (PurePosixPath(key).suffix in FORMATS or data.startswith((b"PK\x03\x04",b"\xd0\xcf\x11\xe0",b"SQLite format 3",b"\x93NUMPY"))
            or data.lstrip().startswith(b"%PDF-")):
        raise ValueError("private or unreviewed binary container")
    if b"mathagent.private.overlay/" in data and data.lstrip().startswith((b"{",b"[")):
        raise ValueError("private source index")
    if b"draft_unverified" in data and b'"rendered_sha256"' in data and not key.endswith(".py"):
        raise ValueError("private verification record")


def collect(root):
    """The untracked installation/runtime, caches and historical archives are never staged."""
    root=Path(root).resolve(strict=True)
    for parent,dirs,files in os.walk(root,followlinks=False):
        d=Path(parent)
        for name in sorted(dirs):
            p=d/name
            rel=p.relative_to(root).as_posix()
            if name in {"__pycache__",".git",".pytest_cache",".ruff_cache",".mypy_cache"} or rel in {
                    "runtime","vendor/archive","build","dist",".venv","venv"}:
                dirs.remove(name)
                continue
            canonical(rel)
            _regular(p,directory=True)
        for name in sorted(files):
            p=d/name
            if name in (".DS_Store","Thumbs.db","desktop.ini") or name.endswith((".pyc",".pyo")):
                continue
            rel=p.relative_to(root).as_posix()
            canonical(rel)
            _regular(p)
            yield rel,p


def _regular(path, *, directory=False):
    mode=path.lstat()
    if (getattr(mode,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR(mode.st_mode) if directory else stat.S_ISREG(mode.st_mode))
            or (not directory and (mode.st_nlink!=1 or mode.st_size>MAX))):
        raise ValueError("link, special file or oversized member")


def inspect_zip(source):
    seen=set()
    total=0
    with zipfile.ZipFile(source) as archive:
        for info in archive.infolist():
            key=canonical(info.filename.removesuffix("/"))
            total += info.file_size
            if (key in seen or info.file_size>MAX or total>2*1024**3 or info.flag_bits&1
                    or stat.S_ISLNK(info.external_attr>>16)):
                raise ValueError("duplicate, encrypted, linked or oversized archive entry")
            seen.add(key)
            if not info.is_dir():
                member(key,archive.read(info))
    return len(seen)


def check(root, archive=None):
    root=Path(root).resolve(strict=True)
    if archive:
        archive=Path(archive).resolve()
        if archive.is_relative_to(root) or archive.exists() or archive.suffix.lower()!=".zip":
            raise ValueError("select a new local ZIP outside the source tree")
    files={}
    for rel,p in collect(root):
        name=canonical(rel)
        if name in files:
            raise ValueError("case collision in source tree")
        data=p.read_bytes()
        try:
            member(rel,data)
        except ValueError as exc:
            raise ValueError(f"{rel}: {exc}") from exc
        files[name]=(rel,p,hashlib.sha256(data).hexdigest())
    if not files:
        raise ValueError("empty source tree")
    if archive:
        import tempfile
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=archive.parent,delete=False) as stage:
                temp=Path(stage.name)
            with zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED) as z:
                for rel,p,digest in files.values():
                    _regular(p)
                    data=p.read_bytes()
                    if hashlib.sha256(data).hexdigest()!=digest:
                        raise ValueError("source changed during packaging")
                    z.writestr(rel,data)
            if inspect_zip(temp)!=len(files):
                raise ValueError("archive membership changed")
            os.link(temp,archive)
        finally:
            if temp:
                temp.unlink(missing_ok=True)
    return {"ok":True, "checked":len(files),"archive_verified":bool(archive)}
