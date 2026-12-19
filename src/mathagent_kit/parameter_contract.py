"""Literal scientific constants from problem text and frozen design decisions.

Materialize before solving. Nothing in a problem document or user script is
executed, interpolated into an expression or presented as an official threshold
without an actual matching statement. The output module is portable.
"""
from __future__ import annotations

import ast
from decimal import Decimal, InvalidOperation
import hashlib
import math
import re

from . import evidence as ev
from .local_lock import acquire, atomic_write

PATH = "PARAMETER_MAP.json"
MODULE = "code/params.py"
FACTS = "PROBLEM_FACTS.json"
_CODE = '''"""Named numeric constants. Generated from source facts and fixed design choices."""
PARAMS = {params!r}
UNITS = {units!r}


def constant(name, unit):
    if UNITS[name] != unit:
        raise ValueError("Unit mismatch for " + name)
    return PARAMS[name]
'''


def guide():
    return {
        "file":PATH,
        "row":{"source":"PROBLEM_FACTS.json | MODEL_DESIGN.json | design/*.json",
               "pointer":"/given/length","unit":"m","basis":"物理定义或设定理由"},
        "facts":"题设值另写 quote 和 origin。按事实表 _meta.source_files 的相对路径和 sha256 复核原句与数值。",
        "design":"研究者约定的阈值、误差和预算用设计文件。不要在题面事实中伪造对应原句。",
        "write":"先用参数名到 row 的映射生成 PARAMETER_MAP.json，再传 write=true。输出只含数字和简短单位。",
        "usage":"在 code 下用 from params import constant 及 constant('length','m') 读取。便携解释器需先将脚本目录加入 sys.path。"
    }


def _read_value(files,source,pointer):
    if not isinstance(pointer,str) or not pointer.startswith("/") or len(pointer)>440:
        raise ValueError("请使用 JSON Pointer 定位数值。")
    node=files.json(source)
    for raw in pointer[1:].split("/"):
        k=raw.replace("~1","/").replace("~0","~")
        if isinstance(node,dict) and k in node:
            node=node[k]
        elif isinstance(node,list) and re.fullmatch("0|[1-9][0-9]*",k) and int(k)<len(node):
            node=node[int(k)]
        else:
            raise ValueError("指定的参数在来源中不存在。")
    if type(node) not in (int,float) or not math.isfinite(node):
        raise ValueError("仅接受 JSON 中的有限数值。不得用占位、布尔值或表达式。")
    return node


def _literal(quote,x):
    """Scientific notation with no substring or silent percent conversion."""
    target=Decimal(str(x))
    for m in re.finditer(r"(?<![\d.])[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?(?!\d)",quote.replace("−","-")):
        try:
            if Decimal(m[0])==target:
                return True
        except InvalidOperation:
            pass
    return False


def _facts(files,row,value):
    origin=ev._string(row["origin"],"origin")
    meta=files.json(FACTS)["_meta"]
    matches=[m for m in meta["source_files"] if m["path"]==origin]
    if len(matches)!=1 or not origin.lower().endswith((".txt",".md",".csv",".tex")):
        raise ValueError("请指向 _meta.source_files 中唯一的可读题面文本。")
    text=files.read(origin,text=True)
    key=files.path(origin).relative_to(files.ws).as_posix()
    if matches[0]["sha256"]!=files.hashes[key]:
        raise ValueError("题面文本摘要与事实表不符。")
    quote=ev._string(row["quote"],"quote")
    context=quote.replace(row["unit"],"")
    start=text.find(quote)
    end=start+len(quote)
    cut_number=(start>0 and quote[0].isdigit() and text[start-1] in "-+−.0123456789"
                or end<len(text) and quote[-1].isdigit() and text[end] in "0123456789")
    if (len(quote)<5 or text.count(quote)!=1 or cut_number or not re.search(r"[^\W\d_]",context)
            or not _literal(quote,value)):
        raise ValueError("未在原始摘录中找到完整数值。换算数需独立注明转换，不能登记为题设原值。")
    if re.search(r"\d\s*[%％]",quote) and row["unit"] not in ("%","％"):
        raise ValueError("百分号原值保留百分数单位，转换到比例请另行计算。")


def compile_map(files):
    from .coordination import _unsafe
    table=files.json(PATH)
    if not isinstance(table,dict) or not 1<=len(table)<=1000:
        raise ValueError("提供非空的参数名到来源映射。")
    values,units,roles={},{},{}
    for name,row in sorted(table.items()):
        if not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}",name) or _unsafe(name) or not isinstance(row,dict):
            raise ValueError("参数名需为不含身份信息的简短标识。")
        unit=ev._string(row["unit"],"unit")
        if len(unit)>42 or _unsafe(unit) or len(ev._string(row["basis"],"basis"))<5:
            raise ValueError("逐项列出单位或无量纲标识、定义和设定理由。")
        source=ev._string(row["source"],"source")
        fact=source==FACTS
        expected={"source","pointer","unit","basis"}|({"origin","quote"} if fact else set())
        if (set(row)!=expected or fact and str(row.get("pointer","")).startswith("/_") or not (fact or source=="MODEL_DESIGN.json" or
                 re.fullmatch(r"design/[A-Za-z][\w-]{0,79}\.json",source))):
            raise ValueError("区分题设与设计，来源字段不完整或包含未登记信息。")
        value=_read_value(files,source,row["pointer"])
        if fact:
            _facts(files,row,value)
        values[name],units[name],roles[name]=value,unit,"given" if fact else "chosen"
    return _CODE.format(params=values,units=units).encode("utf8"),dict(values=values,units=units,roles=roles)


def _uses(files,report):
    """Check declared constant imports and literal units, never import project code."""
    readers={}
    units=report["units"]
    from .execution_checks import _files
    for name in sorted(_files(files.ws,"code",(".py",))):
        if name==MODULE:
            continue
        tree=ast.parse(files.read(name,text=True))
        funcs={a.asname or a.name for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)
               and n.module=="params" and n.level==0 for a in n.names if a.name=="constant"}
        objects={a.asname or a.name for n in ast.walk(tree) if isinstance(n,ast.Import)
                 for a in n.names if a.name=="params"}
        for call in (c for c in ast.walk(tree) if isinstance(c,ast.Call)):
            f=call.func
            if not (isinstance(f,ast.Name) and f.id in funcs or isinstance(f,ast.Attribute)
                    and isinstance(f.value,ast.Name) and f.value.id in objects and f.attr=="constant"):
                continue
            if (len(call.args)!=2 or call.keywords or any(not isinstance(a,ast.Constant)
                    or not isinstance(a.value,str) for a in call.args)):
                raise ValueError(f"{name}:{call.lineno} 请传入参数名和单位两个字符串常量。")
            key,unit=(a.value for a in call.args)
            if key not in units or units[key]!=unit:
                raise ValueError(f"{name}:{call.lineno} 参数名或单位与已核对来源不符。")
            readers.setdefault(key,[]).append(dict(path=name,line=call.lineno))
    if missing:=sorted(units.keys()-readers.keys()):
        raise ValueError(f"尚未在计算程序中找到明确引用的登记参数 {missing}。")
    return readers


def sources(ws):
    """Verify the actual source snapshot before a co-research handoff."""
    f=ev._Files(ws)
    if not f.path(FACTS).is_file():
        return {}
    info=f.json(FACTS).get("_meta",{})
    if not isinstance(info,dict) or not info.get("problem_id") or not info.get("source_files"):
        raise ValueError("已提供 PROBLEM_FACTS.json。协作前请填 _meta.problem_id 和 source_files 的 path、sha256。纯文本题面 source_pages=[]。")
    seen=set()
    for ref in info["source_files"]:
        name=ref["path"]
        if name in seen or name==FACTS or f.read(name)!=ref["sha256"]:
            raise ValueError("事实表所指题面重复或已改变，请重新读取原题再分工。")
        seen.add(name)
    return f.hashes


def check(ws,*,code=False):
    files=ev._Files(ws)
    if not files.path(PATH).is_file():
        return {}
    body,report=compile_map(files)
    if files.read(MODULE)!=hashlib.sha256(body).hexdigest():
        raise ValueError("参数模块与来源不一致，先核对设计和数据版本。")
    if code:
        try:
            report["readers"]=_uses(files,report)
        except SyntaxError as exc:
            raise ValueError("参数读取程序无法解析。") from exc
    return dict(roles=report["roles"],files=files.hashes,readers=report.get("readers",{}),
                scope="只核对文字出处、显式引用与单位，不能证明运行时已使用、单位转换正确或阈值合理。")


def run(ws,p):
    ev._only(p,{"write","previous_sha256","audit"})
    if any(type(p.get(k,False)) is not bool for k in ("write","audit")) or p.get("write") and p.get("audit"):
        raise ValueError("请分开写入与复核。")
    files=ev._Files(ws)
    if not p and not files.path(PATH).is_file():
        return dict(ok=True,guide=guide())
    with acquire(files.path(".mh/parameters.lock")):
        if p.get("audit"):
            info=check(ws,code=True)
            if not info:
                raise ValueError("尚无 PARAMETER_MAP.json。")
            return dict(ok=True,**info)
        content,report=compile_map(files)
        dest=files.path(MODULE)
        digest=hashlib.sha256(content).hexdigest()
        before=files.read(MODULE) if dest.exists() else None
        changed=before!=digest
        if p.get("write") and changed:
            if before!=p.get("previous_sha256"):
                raise ValueError("已有参数文件，核对差异后传回 previous_sha256。")
            for name in list(files.hashes):
                files.read(name)
            dest.parent.mkdir(exist_ok=True)
            atomic_write(dest,content,durable=True)
        return dict(ok=True,path=MODULE,sha256=digest,previous_sha256=before,
                    updated=bool(p.get("write") and changed),needs_write=changed and not p.get("write"),**report)
