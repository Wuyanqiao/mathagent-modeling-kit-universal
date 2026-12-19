"""Narrow evidence scopes with a reproducible, inspectable boundary.

Only raw CSV key partitions and whole-line statements support local invalidation.
Predictions, parameters, scripts, holdouts and all unscoped evidence retain
whole-file semantics. Delivery still audits the workspace and active manuscript.
"""
from __future__ import annotations
import csv
import hashlib
import io
import re
from . import evidence as ev
from .local_lock import atomic_write


def partition(files,p,*,write=False,previous=None):
    ev._only(p,{"id","source","key","columns","where","basis","dictionary"})
    source=ev._string(p["source"],"source")
    name=p["id"]
    if (source!=p["source"] or not re.fullmatch(r"(?:data|user_data)/[^\\]+\.csv",source,re.I)
            or not re.fullmatch("[a-z][a-z0-9_]{0,58}",name)):
        raise ValueError("分组仅对 data 或 user_data 下的原始 CSV 生效，使用稳定小写编号。")
    path=files.path(source)
    if path.relative_to(files.ws).as_posix()!=source:
        raise ValueError("请使用规范的相对路径。")
    key=ev._names(p["key"],"key")
    columns=ev._names(p["columns"],"columns")
    where=p["where"]
    if (not key or not set(key)<set(columns) or not isinstance(where,dict) or not set(where)<=set(key)
            or not set(key)-set(where)):
        raise ValueError("列出唯一键与全部使用列。仅按键中的预定分层字段筛选，保留层内对象标识。")
    allowed={k:set(ev._names(v,k)) for k,v in where.items()}
    if (not all(allowed.values()) or key!=p["key"] or columns!=p["columns"]
            or any(set(where[k])!=v for k,v in allowed.items())):
        raise ValueError("分层值不可为空。")
    basis=ev._string(p["basis"],"basis")
    if len(basis)<8:
        raise ValueError("事先说明隔离依据、不能共用的信息以及组间依赖。")
    if "dictionary" in p:
        domain=ev._string(p["dictionary"],"dictionary")
        normalized=files.path(domain).relative_to(files.ws).as_posix().casefold()
        if normalized==source.casefold() or normalized.startswith("views/"):
            raise ValueError("字典文件须独立于原表和派生数据。")
        files.read(domain)
    raw=files.read(source,text=True)
    if "\x00" in raw:
        raise ValueError("CSV 包含空字节。")
    try:
        reader=csv.reader(io.StringIO(raw,newline=""),strict=True)
        header=next(reader,[])
        if ev._names(header,"header")!=header or set(columns)-set(header):
            raise ValueError("CSV 应有唯一、完整的表头和全部指定列。")
        target=io.StringIO(newline="")
        writer=csv.writer(target,lineterminator="\r\n")
        writer.writerow(columns)
        found=set()
        selected=0
        for line,row in enumerate(reader,2):
            if len(row)!=len(header):
                raise ValueError(f"CSV 记录 {line} 字段数量不一致。")
            record=dict(zip(header,row))
            rid=tuple(record[c] for c in key)
            if any(not s or s!=s.strip() for s in rid) or rid in found:
                raise ValueError(f"CSV 记录 {line} 的键缺失、重复或有首尾空白。")
            found.add(rid)
            if any(record[k] not in choices for k,choices in allowed.items()):
                continue
            writer.writerow([record[c] for c in columns])
            selected+=1
    except csv.Error as exc:
        raise ValueError("无法按标准 CSV 解析文件。") from exc
    if not selected:
        raise ValueError("分组没有数据。不得以零替代缺失的组。")
    body=target.getvalue().encode("utf8")
    digest=hashlib.sha256(body).hexdigest()
    rel=f"views/{name}.csv"
    dest=files.path(rel)
    if write and (not dest.exists() or dest.read_bytes()!=body):
        if dest.exists():
            previous_sha=(previous or {}).get("files",{}).get(rel)
            if previous_sha!=hashlib.sha256(dest.read_bytes()).hexdigest():
                raise ValueError("已有同名文件或手工修改，先核实来源，不自动覆盖。")
        files.read(source)  # Re-read to reject a change during extraction.
        dest.parent.mkdir(exist_ok=True)
        atomic_write(dest,body,durable=True)
    if files.read(rel)!=digest:
        raise ValueError("分组结果与当前原表或列选择不符。核对变化并重新提取。")
    return dict(path=rel,basis=basis,rows=selected,source=source,header_sha256=ev._digest(header),
                sha256=digest,scope="有序选择。仅适用于不读取其他行列、没有全样本拟合或共同预处理的计算。")


def attach_views(files,records,parents,*,own=None):
    """A consumer explicitly reading a generated view must inherit its lineage."""
    for path in files.hashes:
        if path==own:
            continue
        if not path.casefold().startswith(("views/","derived/")):
            continue
        owners=[(k,v) for k,v in records.items() if v["action"] in ("partition","derive") and
                v["details"]["path"].casefold()==path.casefold()]
        if not owners and path.casefold().startswith("derived/"):
            raise ValueError("计算文件必须先用 evidence derive 登记。")
        if len(owners)!=1:
            raise ValueError("分组文件必须先用 evidence partition 登记。")
        key,owner=owners[0]
        parents[key]=owner


def same_scope(old,new):
    """Never forgive a payload, parent, scope, content or stored digest change."""
    if old["action"]=="partition":
        exempt={old["payload"]["source"]}
    elif old["action"]=="claim" and old["payload"].get("anchor_scope")=="line":
        exempt={i["path"] for i in old["payload"]["locations"]}
    else:
        return False
    if old["digest"]!=ev._digest({k:v for k,v in old.items() if k!="digest"}):
        return False
    if set(old["files"])!=set(new["files"]):
        return False
    if any(old[k]!=new[k] for k in ("action","payload","details","kind","parents")):
        return False
    changes={k for k,v in old["files"].items() if new["files"][k]!=v}
    return bool(changes) and changes<=exempt


def check_lines(files,p,details):
    from .manuscript import _source
    if "anchor_scope" not in p:
        return
    if p["anchor_scope"]!="line":
        raise ValueError("anchor_scope 仅支持 line。默认按全文追踪。")
    for x in details["locations"]:
        source=_source(files,x["path"])
        if source.splitlines()[x["line"]-1].strip()!=x["quote"]:
            raise ValueError("局部追踪请提交完整正文行，不能只选数值或子句。")
        if len(x["quote"])<5:
            raise ValueError("局部追踪请写明数量的对象与含义。")


def effects(records,stale):
    changed=[]
    marked=set(stale)
    for key in stale:
        rec=records[key]
        what=dict(id=key,kind=rec["kind"],caused_by=[k for k in rec["parents"] if k in marked])
        details=rec.get("details")
        if isinstance(details, dict) and rec["kind"]=="claim" and isinstance(details.get("locations"),list):
            what["locations"]=[{k:p.get(k) for k in ("path","section","line")}
                               for p in details["locations"] if isinstance(p,dict)]
        elif isinstance(details, dict) and "path" in details:
            what["path"]=details["path"]
        elif rec["kind"]=="binding":
            what.update(source=rec["payload"].get("source"),field=rec["payload"].get("pointer"))
        changed.append(what)
    return changed
