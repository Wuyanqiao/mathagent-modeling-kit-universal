"""Small, closed relational algebra for numerical claims and plotted data.

Names denote columns, never expressions. Exact rational arithmetic is retained
through selection and reduction. Float conversion occurs at the serialization
boundary. The spec and source hashes allow every derived row to be revisited.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
import io
import json
import math
import re

from . import evidence as ev


@dataclass
class Row:
    data: dict
    sources: frozenset


@dataclass
class Table:
    rows: list
    names: list
    units: dict
    keys: list
    steps: list
    inputs: list
    calendar: dict | None = None


def _names(xs,choices=(),*,empty=False):
    out=ev._names(xs,"fields")
    if out!=xs or not empty and not out or choices and set(out)-set(choices):
        raise ValueError("请列出实际存在、无重复且不带首尾空白的字段。")
    return out


def _number(s):
    if (type(s) not in (str,int,float) or len(str(s))>128 or
            not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?",str(s))):
        raise ValueError("请输入明确的有限十进制数。")
    try:
        x=Decimal(str(s))
    except (InvalidOperation,ValueError):
        raise ValueError("数值列含未登记的缺测码或非十进制值。") from None
    if not x.is_finite() or abs(x.adjusted())>308 or abs(x.as_tuple().exponent)>400:
        raise ValueError("数值超出可复算的常用范围。")
    return Fraction(x)


def _safe_float(value):
    output=float(value)
    if not math.isfinite(output) or not output and value:
        raise ValueError("该量级不能用双精度表示，请先核实量纲。")
    return output


def _visible(v):
    if not isinstance(v,Fraction):
        return v
    return v.numerator if v.denominator==1 and abs(v)<2**53 else _safe_float(v)


def _key(row,names):
    values=tuple(row.data[n] for n in names)
    if any(v is None or isinstance(v,str) and (not v.strip() or v!=v.strip()) for v in values):
        raise ValueError("对象、分层与配对所需的标识不能缺失或有首尾空白。")
    return values


def _unique(rows,names):
    out={}
    for row in rows:
        k=_key(row,names)
        if k in out:
            raise ValueError("指定的键不唯一。重复观测须显式保留重复编号或先登记聚合尺度。")
        out[k]=row
    return out


def _load(files,spec):
    ev._only(spec,{"source","keys","units","where","missing","dictionary"})
    source=ev._string(spec["source"],"source")
    if source!=spec["source"] or not re.fullmatch(r"(?:data|user_data|results|views|tables)/[^\\]+\.csv",source,re.I):
        raise ValueError("请提供工作区 data、user_data、results、views 或 tables 下的 UTF-8 CSV。")
    if files.path(source).relative_to(files.ws).as_posix()!=source:
        raise ValueError("请使用规范的相对路径。")
    if "dictionary" in spec:
        dictionary=ev._string(spec["dictionary"],"dictionary")
        if dictionary==source or not dictionary.startswith(("data/","user_data/","design/")):
            raise ValueError("字典须为单独的数据说明。")
        files.read(dictionary)
    contents=files.read(source,text=True)
    if "\0" in contents:
        raise ValueError("输入表含空字符。")
    reader=csv.reader(io.StringIO(contents,newline=""),strict=True)
    header=_names(next(reader,[]))
    keys=_names(spec["keys"],header)
    units=spec["units"]
    if not isinstance(units,dict) or not units or set(units)-set(header) or set(units)&set(keys):
        raise ValueError("显式指定量列及单位，原始标识按文本保留，不能同时拿来估计。")
    for field,unit in units.items():
        if ev._string(unit,"unit")!=unit or len(unit)>60:
            raise ValueError("逐列核实简短单位。")
    filters=spec.get("where",{})
    if not isinstance(filters,dict) or set(filters)-set(header) or set(filters)&set(units):
        raise ValueError("where 只按已声明的分层或样本标签筛选，不按结果值筛选。")
    choices={k:set(_names(v)) for k,v in filters.items()}
    missing=spec.get("missing",[""])
    if not isinstance(missing,list) or any(not isinstance(v,str) for v in missing) or len(missing)!=len(set(missing)):
        raise ValueError("missing 指明各缺测代码，不自动把 0 当缺测。")
    kept=[]
    count=0
    for line,values in enumerate(reader,2):
        count+=1
        if len(values)!=len(header):
            raise ValueError(f"CSV 记录 {line} 字段数与表头不符。")
        record=dict(zip(header,values))
        if any(record[k] not in v for k,v in choices.items()):
            continue
        for name in units:
            x=record[name]
            record[name]=None if x in missing else _number(x)
        kept.append(Row(record,frozenset(((source,line),))))
    if not kept:
        raise ValueError("没有满足预先条件的观测。")
    _unique(kept,keys)
    initial=dict(op="read",source=source,records=count,kept=len(kept),excluded=count-len(kept),
                 missing={k:sum(row.data[k] is None for row in kept) for k in units})
    return Table(kept,header,dict(units),keys,[initial],[source])


def _add(t,name,unit=None):
    if ev._string(name,"as")!=name or name.casefold() in {s.casefold() for s in t.names} or len(name)>100:
        raise ValueError("输出列须有唯一新名称，不能覆盖原数据。")
    t.names.append(name)
    if unit:
        t.units[name]=unit
    return name


def _period(value,mode):
    if not isinstance(value,str):
        raise ValueError("日期须使用完整日历键。")
    if mode=="year" and re.fullmatch("[0-9]{4}",value):
        date(int(value),1,1)
        return int(value)
    if mode=="month" and re.fullmatch(r"[0-9]{4}-[0-9]{2}(?:-01)?",value):
        d=date.fromisoformat(value[:7]+"-01")
        return d.year*12+d.month-1
    if mode=="day" and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):
        return date.fromisoformat(value).toordinal()
    raise ValueError("日、月、年分别用 YYYY-MM-DD、YYYY-MM（或月首）、YYYY。先聚合到相应频率。")


def _stamp(n,mode):
    if mode=="year":
        return f"{n:04d}"
    if mode=="month":
        return f"{n//12:04d}-{n%12+1:02d}"
    return date.fromordinal(n).isoformat()


def _calendar(t,s):
    ev._only(s,{"op","group","field","as","freq","start","end"})
    group=_names(s.get("group",[]),t.keys,empty=True)
    field=s["field"]
    if set(t.keys)!=set(group)|{field} or field in group or t.calendar:
        raise ValueError("日历轴和分组列须恰好组成原始唯一键，每个表只展开一次日历。")
    mode=s["freq"]
    first,last=(_period(s[k],mode) for k in ("start","end"))
    groups={}
    for row in t.rows:
        stamp=_period(row.data[field],mode)
        if not first<=stamp<=last:
            raise ValueError("声明时窗以外仍有行，请显式登记样本划分。")
        index=groups.setdefault(_key(row,group),{})
        if stamp in index:
            raise ValueError("同一对象同一周期存在多条记录，不能自动挑选。")
        index[stamp]=row
    if first>last or (last-first+1)*len(groups)>max(2000000,len(t.rows)*4):
        raise ValueError("日历范围异常，请分区或核对频率。")
    name=_add(t,s["as"])
    rows=[]
    gaps=0
    for key,mapping in groups.items():
        for k in range(first,last+1):
            instant=_stamp(k,mode)
            row=mapping.get(k)
            if row is None:
                gaps+=1
                data=dict.fromkeys(t.names)
                data.update(zip(group,key))
                data[field]=instant
                row=Row(data,frozenset())
            row.data[name]=instant
            rows.append(row)
    t.rows=rows
    t.keys=[*group,name]
    t.calendar=dict(field=name,groups=group,mode=mode,first=first)
    return dict(absent_periods=gaps,series=len(groups),periods=last-first+1)


def _lag(t,s):
    ev._only(s,{"op","value","lag","as","rate"})
    if not t.calendar or type(s["lag"]) is not int or s["lag"]<=0:
        raise ValueError("先声明明确日历，再提供正整数滞后期。")
    field=s["value"]
    unit=t.units[field]
    step=s["lag"]
    c=t.calendar
    mode=c["mode"]
    duration=1
    if "rate" in s:
        rate=s["rate"]
        if rate==mode:
            duration=step
        elif (mode,rate)==("month","year"):
            duration=Fraction(step,12)
        else:
            raise ValueError("不能猜测跨年实际天数，请用同一频率或明确月转年。")
        unit+="/"+rate
    name=_add(t,s["as"],unit)
    source={(_key(row,c["groups"]),_period(row.data[c["field"]],mode)):row for row in t.rows}
    unavailable=outside=valid=0
    rows=[]
    for (group,period),row in source.items():
        prior=source.get((group,period-step))
        y=row.data[field]
        x=prior.data[field] if prior else None
        change=None
        if period-step<c["first"]:
            outside+=1
        elif x is None or y is None:
            unavailable+=1
        else:
            valid+=1
            change=(y-x)/duration
        lineage=row.sources.union(prior.sources) if prior else row.sources
        rows.append(Row({**row.data,name:change},lineage))
    t.rows=rows
    return dict(paired=valid,no_prior_period=outside,unavailable_endpoints=unavailable,lag=step,frequency=mode)


def _join(t,s,files):
    ev._only(s,{"op","other","on","select","support"})
    other=_load(files,s["other"])
    on=_names(s["on"],t.keys)
    if set(on)!=set(t.keys) or set(on)!=set(other.keys):
        raise ValueError("配对必须用两表完整键，不能按行号、重复对象或部分键对齐。")
    obj=_unique(other.rows,on)
    support=s["support"]
    if support not in ("common","exact") or not isinstance(s["select"],dict) or not s["select"]:
        raise ValueError("选择共同支持或严格相同支持，并显式指定右表字段及新列名。")
    if other.inputs[0] in t.inputs:
        raise ValueError("重复挂接同一数据源可能重复计数。")
    output={field:_add(t,name,other.units[field]) for field,name in s["select"].items()}
    rows=[]
    for row in t.rows:
        mate=obj.get(_key(row,on))
        if mate:
            rows.append(Row({**row.data,**{name:mate.data[k] for k,name in output.items()}},
                            row.sources|mate.sources))
    if support=="exact" and not len(rows)==len(obj)==len(t.rows):
        raise ValueError("两表对象不完全重合。共同支持需显式确认并解释排除对象。")
    report=dict(left_only=len(t.rows)-len(rows),right_only=len(obj)-len(rows),
                right=other.steps[0],paired=len(rows))
    t.rows=rows
    t.inputs+=other.inputs
    return report


def _aggregate(t,s):
    ev._only(s,{"op","by","value","method","as","weight","denominator","count"})
    cols=_names(s["by"],t.names,empty=True)
    if set(cols)&set(t.units):
        raise ValueError("按对象标识或标签分层，不能按结果量自动切组。")
    field,method=s["value"],s["method"]
    if method not in ("mean","sum","weighted_mean","min","max","median"):
        raise ValueError("未知的聚合方法。")
    weighted=method=="weighted_mean"
    if ("weight" in s)!=weighted or ("denominator" in s)!=weighted:
        raise ValueError("加权平均须显式指定权重列与输出分母。")
    if weighted and (s["weight"] not in t.units or field==s["weight"]):
        raise ValueError("权重须为独立量列。")
    if any(row.data[field] is None or weighted and row.data[s["weight"]] is None for row in t.rows):
        raise ValueError("聚合前须用 complete 明确共同支持与被排除数量。")
    grouped={}
    for row in t.rows:
        grouped.setdefault(_key(row,cols),[]).append(row)
    units=t.units.copy()
    t.names=list(cols)
    t.keys=list(cols)
    t.units={}
    if not cols:
        _add(t,"population")
        t.keys=["population"]
    out=_add(t,s["as"],units[field])
    count=_add(t,s.get("count","count"),"observations")
    if weighted:
        denom=_add(t,s["denominator"],units[s["weight"]])
    rows=[]
    constant=zero_weights=0
    for key,members in grouped.items():
        y=[row.data[field] for row in members]
        n=len(y)
        constant+=int(min(y)==max(y))
        item=dict(zip(cols,key)) if cols else dict(population="all")
        if weighted:
            w=[r.data[s["weight"]] for r in members]
            if min(w)<0 or sum(w)==0:
                raise ValueError("权重不得为负，每一组的总权重须为正。")
            zero_weights+=w.count(0)
            item[denom]=sum(w)
            value=sum(v*u for v,u in zip(y,w))/item[denom]
        elif method=="mean":
            value=sum(y)/n
        elif method=="median":
            v=sorted(y)
            value=(v[n//2]+v[(n-1)//2])/2
        else:
            value={"min":min,"max":max,"sum":sum}[method](y)
        item[out]=value
        item[count]=Fraction(n)
        origins=frozenset().union(*(r.sources for r in members))
        rows.append(Row(item,origins))
    t.rows=rows
    t.calendar=None
    return dict(groups=len(rows),constant_groups=constant,zero_weights=zero_weights,
                min_count=min(map(len,grouped.values())),max_count=max(map(len,grouped.values())))


def _extrema(t,s):
    ev._only(s,{"op","by","value","which","atol"})
    cols=_names(s.get("by",[]),t.names,empty=True)
    field=s["value"]
    tol=_number(s["atol"])
    if tol<0 or s["which"] not in ("min","max") or field not in t.units:
        raise ValueError("提供实际指标、比较方向与非负的绝对并列容差。")
    groups={}
    for row in t.rows:
        if row.data[field] is None:
            raise ValueError("请先核实缺失值及共同支持。")
        groups.setdefault(_key(row,cols),[]).append(row)
    select=max if s["which"]=="max" else min
    rows=[]
    ties=stored=0
    for group in groups.values():
        best=select(r.data[field] for r in group)
        winners=[r for r in group if abs(r.data[field]-best)<=tol]
        ties+=len(winners)>1
        stored+=sum(r.data[field]==best for r in winners)
        rows.extend(winners)
    t.rows=rows
    return dict(tied_groups=ties,exact_winners=stored,within_tolerance=len(rows)-stored,unit=t.units[field])


def _combine(t,s):
    ev._only(s,{"op","left","right","as","basis"})
    left,right=s["left"],s["right"]
    first,last=t.units[left],t.units[right]
    if left==right or len(ev._string(s["basis"],"basis"))<5:
        raise ValueError("核对两个不同量的配对顺序、共同支持和比较依据。")
    ratio=s["op"]=="ratio"
    if not ratio and first!=last:
        raise ValueError("作差前须统一单位。")
    unit=("ratio" if first==last else f"({first})/({last})") if ratio else first
    name=_add(t,s["as"],unit)
    missing=neg=0
    for row in t.rows:
        x,y=row.data[left],row.data[right]
        if x is None or y is None:
            row.data[name]=None
            missing+=1
        elif ratio and not y:
            raise ValueError("存在零分母。请重新界定指标和支持范围。")
        else:
            row.data[name]=x/y if ratio else x-y
            neg+=int(ratio and y<0)
    return dict(unit=unit,incomplete=missing,negative_denominator=neg)


def _convert(t,s):
    ev._only(s,{"op","value","as","from","to","factor","offset","basis"})
    field=s["value"]
    before,unit=t.units[field],ev._string(s["to"],"to")
    factor=_number(s["factor"])
    offset=_number(s.get("offset",0))
    if before!=s["from"] or unit==before or len(ev._string(s["basis"],"basis"))<5 or factor<=0:
        raise ValueError("需有可追溯的正比例换算依据、旧单位和不同的新单位。")
    name=_add(t,s["as"],unit)
    for row in t.rows:
        x=row.data[field]
        row.data[name]=x*factor+offset if x is not None else None
    return dict(unit=unit,advisory="按声明值重算。量纲、比例及零点需结合字典独立核对。")


def _apply(t,s,files):
    if not isinstance(s,dict) or not isinstance(s.get("op"),str):
        raise ValueError("步骤须为带有 op 的对象。")
    mode=s["op"]
    if mode=="join":
        return _join(t,s,files)
    if mode=="complete":
        ev._only(s,{"op","fields"})
        keys=_names(s["fields"],t.units)
        t.rows=[r for r in t.rows if all(r.data[k] is not None for k in keys)]
        return dict(complete=keys)
    if mode=="presence":
        ev._only(s,{"op","value","as"})
        field=s["value"]
        if field not in t.units:
            raise ValueError("presence 要求已声明的量列。")
        key=_add(t,s["as"],"ratio")
        for row in t.rows:
            row.data[key]=Fraction(int(row.data[field] is not None))
        return dict(present=sum(row.data[key]!=0 for row in t.rows))
    methods=dict(calendar=_calendar,lag_change=_lag,aggregate=_aggregate,extrema=_extrema,
                 difference=_combine,ratio=_combine,convert=_convert)
    if mode not in methods:
        raise ValueError("只允许核准的观测操作，不执行公式字符串、用户模块或外部指令。")
    return methods[mode](t,s)


def run(files,spec):
    if not isinstance(spec,dict):
        raise ValueError("提供含 table 和 steps 的计算说明。")
    ev._only(spec,{"table","steps"})
    ops=spec.get("steps")
    if not isinstance(ops,list) or len(ops)>64:
        raise ValueError("按研究问题分解计算步骤，每个序列至多 64 步。")
    try:
        t=_load(files,spec["table"])
        for i,step in enumerate(ops):
            original=len(t.rows)
            stats=_apply(t,step,files)
            if not t.rows:
                raise ValueError(f"第 {i+1} 步后没有共同观测。")
            if any(isinstance(v,Fraction) and max(v.numerator.bit_length(),v.denominator.bit_length())>8192
                   for r in t.rows for v in r.data.values()):
                raise ValueError("中间量过大，请核实单位或按问题拆分计算。")
            t.steps.append(dict(op=step["op"],before=original,after=len(t.rows),**stats))
    except csv.Error as exc:
        raise ValueError("CSV 解析失败。") from exc
    _unique(t.rows,t.keys)
    return t


def record(t):
    digest=hashlib.sha256()
    for row in t.rows:
        digest.update(json.dumps([str(row.data[k]) if row.data[k] is not None else None for k in t.names],
                                 separators=(",",":"),ensure_ascii=False).encode("utf8")+b"\n")
    return dict(keys=t.keys,units=t.units,inputs=t.inputs,trace=t.steps,
                exact_sha256=digest.hexdigest(),rows=len(t.rows))


def anchors(t,key):
    """A record number starts at two and is not a text line for multi-line CSV cells."""
    if not isinstance(key,dict) or set(key)!=set(t.keys):
        raise ValueError("回查须给出完整结果键。")
    for row in t.rows:
        if all(key[k]==row.data[k] for k in key):
            return dict(values={k:_visible(row.data[k]) for k in t.names},
                        source_records=[dict(path=f,record=n) for f,n in sorted(row.sources)],
                        boundary="列出形成该行的原始记录。极值、共同支持与筛选条件须另核对所有参照记录。")
    raise ValueError("回查键无对应结果。")


def csv_bytes(t,columns):
    out=io.StringIO(newline="")
    fields=_names(columns,t.names)
    if not set(t.keys)<=set(fields) or not set(t.units)&set(fields):
        raise ValueError("导出须含完整标识和至少一个量列。")
    writer=csv.writer(out,lineterminator="\r\n")
    writer.writerow(fields)
    for row in t.rows:
        writer.writerow([_visible(row.data[k]) for k in fields])
    return out.getvalue().encode("utf8")


def observed(files,rule,sources,*,sample=None):
    """Bind a registered transformation to the raw rows, not just the aggregate."""
    s=rule["observations"]
    ev._only(s,{"program","value","id"})
    t=run(files,s["program"])
    if set(t.inputs)-set(sources) or t.keys!=[s["id"]] or t.units[s["value"]]!=rule["unit"]:
        raise ValueError("逐项复算须使用已登记的数据、同一单位与一个唯一标识。")
    ids=[r.data[s["id"]] for r in t.rows]
    ev._sample_ids(ids,"ids")
    values=[r.data[s["value"]] for r in t.rows]
    if None in values:
        raise ValueError("未覆盖的估计量需要说明缺失边界或显式选择共同支持。")
    expected=[_safe_float(v) for v in values]
    if sample is not None:
        raw=ev._series(sample["observed"],len(ids))
        if ids!=sample["ids"] or any(not math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
                                     for a,b in zip(expected,raw)):
            raise ValueError("观测编号、排序或派生数值与登记的逐行计算不一致。")
    return record(t)


def materialize(files,p,*,write=False,previous=None):
    from .local_lock import atomic_write
    ev._only(p,{"id","program","columns","basis","depends_on"})
    if not re.fullmatch("[a-z][a-z0-9_]{0,58}",p["id"]) or len(ev._string(p["basis"],"basis"))<6:
        raise ValueError("计算表需稳定的小写编号及统计依据。")
    result=run(files,p["program"])
    rel="derived/"+p["id"]+".csv"
    contents=csv_bytes(result,p["columns"])
    sha=hashlib.sha256(contents).hexdigest()
    dest=files.path(rel)
    if write and (not dest.exists() or files.read(rel)!=sha):
        old=files.hashes.pop(rel,None)
        if old is not None and old!=(previous or {}).get("files",{}).get(rel):
            raise ValueError("已有同名文件或手工修改，先核实来源。")
        for path in list(files.hashes):
            files.read(path)
        dest.parent.mkdir(exist_ok=True)
        atomic_write(dest,contents,durable=True)
    if files.read(rel)!=sha:
        raise ValueError("计算表与来源或已登记的操作不符，请核对后重新物化。")
    return dict(path=rel,sha256=sha,**record(result))


def attach(ws,path):
    """Before drawing, verify ownership and all underlying inputs, including joined tables."""
    rel=path.relative_to(ws).as_posix()
    if not rel.casefold().startswith(("derived/","views/")):
        return {},None
    records=ev._store(ws)
    owners=[k for k,v in records.items() if v.get("action") in ("derive","partition")
            and v["details"]["path"]==rel]
    if len(owners)!=1:
        raise ValueError("绘图前先登记派生表和来源。")
    root=owners[0]
    audit=ev._audit(ws,records,owners,[])
    if not audit["ok"]:
        raise ValueError("派生表的来源、过程或输出已改变，请先逐项复核。")
    deps={k:v for name in audit["checked"] for k,v in records[name]["files"].items()
          if k!=rel and not k.startswith(".mh/")}
    # Scoped inputs are rechecked through their registered owner at acceptance.
    for k in audit["checked"]:
        r=records[k]
        if r["action"]=="partition":
            src=r["payload"]["source"]
            if not any(src in records[j]["files"] for j in audit["checked"] if records[j]["action"]!="partition"):
                deps.pop(src,None)
    rec=records[root]
    return deps,dict(id=root,digest=rec["digest"],path=rel,steps=rec["details"].get("trace",[]),rows=rec["details"]["rows"])


def guide():
    return dict(file="derived/<id>.csv",table=dict(source="data/measurements.csv",keys=["date"],units={"reading":"m"},
              where={"split":["dev"]},missing=[""]),steps=[
                {"op":"calendar","field":"date","as":"month","freq":"month","start":"2020-01","end":"2021-12"},
                {"op":"lag_change","value":"reading","lag":12,"rate":"year","as":"change"},
                {"op":"complete","fields":["change"]}],
        actions=["join","calendar","presence","lag_change","complete","difference","ratio","convert","aggregate","extrema"],
        register="把 table、steps 放进 program，传 id、basis、columns（含键）。用 evidence trace 的 row 按键回查。",
        verify="设计中 sample_summary 的 observations 传 program、id（结果键列名）、value（结果数值列）。按次序逐值复算。")
