"""Portable chart data. External renderers only receive scalars and labels through a data file."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import re

from .execution_checks import local, read_json, fingerprint
from .local_lock import acquire, atomic_write

MARK = "unverified_external_engine"
ENGINES = ("tables","matlab_script","origin_bundle","both")


def _text(s, *, empty=False):
    # Origin CSV can be opened with formula-aware spreadsheet software.
    if (not isinstance(s,str) or (not s.strip() and not empty) or len(s)>128 or
        re.search(r"[\x00-\x1f]|^\s*[=+@-]",s)):
        raise ValueError("列名、单位、注释须为简短普通文本，不能以公式符号开头。")
    return s.strip()


def _spec(p):
    keys={"source","figure","x","y","columns","type","replace","missing","quantity"}
    if set(p)-keys or p.get("type","line") not in ("line","scatter","table"):
        raise ValueError("请核对来源、列信息和 type（line/scatter/table）。")
    stem=p["figure"]
    names=[p["x"],*p["y"]]
    if not isinstance(stem,str) or not re.fullmatch(r"fig_[A-Za-z0-9_]{1,54}",stem):
        raise ValueError("figure 请使用字母数字下划线，如 fig_residual。")
    if not (isinstance(p["y"],list) and 2<=len(names)<=64 and
            len(set(n.casefold() for n in names))==len(names) and set(names)==set(p["columns"])):
        raise ValueError("逐列提供长名、单位和可选注释。")
    cols=[]
    for n in names:
        c=p["columns"][n]
        if not isinstance(c,dict) or set(c)-{"name","unit","comment","kind"}:
            raise ValueError("columns 仅支持 name、unit、comment、kind。")
        kind=c.get("kind","number")
        if kind!="number" and not (kind=="date" and n==names[0]):
            raise ValueError("仅 x 支持 ISO 公历日期，其余列须为数值。")
        cols.append({"field":_text(n),"name":_text(c["name"]),"unit":_text(c["unit"],empty=True),
                     "comment":_text(c.get("comment",""),empty=True),"kind":kind})
    if len({c["name"] for c in cols[1:]})!=len(cols)-1:
        raise ValueError("系列长名需能区分不同曲线。")
    if (p.get("type")!="table" and len({c["unit"] for c in cols[1:]})>1):
        raise ValueError("不可将不同单位绘到同一纵轴。请分图或导出 table。")
    if not isinstance(p["source"],str) or not re.fullmatch(r"(?:results|tables|data|user_data)/[^\\]+\.csv",p["source"]):
        raise ValueError("请指定获准使用的 results、tables、data 或 user_data 下 UTF-8 CSV。")
    if p.get("missing","reject") not in ("reject","gap"):
        raise ValueError("缺失值策略只允许 reject 或 gap。")
    return stem,cols


def _table(path,cols,p):
    import datetime as dt
    import numpy as np
    if path.stat().st_size>128*1024**2:
        raise ValueError("文件过大，请先声明筛选规则并导出需要的列。")
    with path.open("r",encoding="utf-8-sig",newline="") as file:
        rows=csv.reader(file,strict=True)
        header=next(rows,[])
        if not header or len(set(header))!=len(header):
            raise ValueError("来源没有有效列名或存在重复列。")
        pos=[header.index(c["field"]) for c in cols]
        vals=[]
        for i,row in enumerate(rows,2):
            if len(row)!=len(header):
                raise ValueError(f"第 {i} 行列数不符。")
            line=[]
            for j,(k,col) in enumerate(zip(pos,cols)):
                cell=row[k].strip()
                if j and not cell and p.get("missing")=="gap":
                    line.append(float("nan"))
                    continue
                try:
                    if col["kind"]=="date":
                        value=(dt.date.fromisoformat(cell)-dt.date(1970,1,1)).days
                    else:
                        value=float(cell)
                        if not np.isfinite(value) or (abs(value)>=2**53 and value.is_integer()):
                            raise ValueError
                except (OverflowError,ValueError):
                    raise ValueError(f"第 {i} 行 {col['field']} 缺失或无法忠实表示。") from None
                line.append(value)
            vals.append(line)
    a=np.asarray(vals,dtype="float64")
    if not len(a) or np.any(~np.isfinite(a).any(axis=0)):
        raise ValueError("未找到有效观测。")
    if p.get("type","line")=="line" and (len(a)<2 or np.any(np.diff(a[:,0])<=0)):
        raise ValueError("连线需要严格递增的横坐标。请核实分组或选择散点表达。")
    return a


def _csv(a,cols,origin=False):
    import datetime as dt
    import math
    stream=io.StringIO(newline="")
    writer=csv.writer(stream)
    keys=["name","unit","comment"] if origin else ["field"]
    for key in keys:
        writer.writerow([c[key] for c in cols])
    date=cols[0]["kind"]=="date"
    for data in a:
        row=[repr(float(x)) if math.isfinite(x) else "" for x in data]
        if date:
            row[0]=(dt.date(1970,1,1)+dt.timedelta(days=int(data[0]))).isoformat()
        writer.writerow(row)
    return stream.getvalue().encode("utf-8-sig")


_M = r"""% unverified_external_engine
% Auxiliary rendering for local inspection. Review before use.
[here, stem] = fileparts(mfilename('fullpath'));
s = load(fullfile(here, [stem '.mat']));
% Decode labels from UTF-8 bytes. Do not rely on the host locale for MAT character arrays.
labels = jsondecode(native2unicode(s.labels(:).','UTF-8'));
s.names = cellstr(string(labels.names));
s.xLabel = labels.xLabel; s.yLabel = labels.yLabel;
x = s.values(:, 1);
if s.isDate
    x = datetime(1970,1,1) + days(x);
end
w = s.widthMm/25.4;
f = figure('Visible','off','Color','w','Units','inches','Position',[1 1 w max(2.1,w*0.57)]);
ax = axes(f); hold(ax, 'on');
set(ax,'FontName','Times New Roman','FontSize',s.fontPt,'TickDir','out',...
    'Box',s.frame,'LineWidth',0.7,'XGrid',s.gridX,'YGrid',s.gridY,'GridAlpha',0.14,...
    'Color',s.background,'TickLabelInterpreter','none');
patterns = {'-','--',':','-.'};
markers = {'o','s','^','d','v','>','<','p'};
for j=2:size(s.values,2)
    if s.points
        plot(ax,x,s.values(:,j),'Color',s.rgb(j-1,:),'LineStyle','none',...
            'Marker',markers{mod(j-2,numel(markers))+1},'MarkerSize',4.0,...
            'LineWidth',0.8,'DisplayName',s.names{j});
    else
        plot(ax,x,s.values(:,j),'Color',s.rgb(j-1,:),'LineStyle',patterns{mod(j-2,4)+1},...
            'LineWidth',s.linePt,'DisplayName',s.names{j});
    end
end
if s.isDate
    span = days(max(x)-min(x));
    if span > 730
        xtickformat(ax,'yyyy');
    elseif span > 65
        xtickformat(ax,'yyyy-MM');
    else
        xtickformat(ax,'MM-dd');
    end
end
xlabel(ax,s.xLabel,'Interpreter','none','FontName',s.labelFont,'FontSize',s.fontPt+0.5);
ylabel(ax,s.yLabel,'Interpreter','none','FontName',s.labelFont,'FontSize',s.fontPt+0.5);
if numel(s.names)>2
    lgd=legend(ax,'Location','northoutside','Orientation','horizontal',...
        'Interpreter','none','Box','off','FontName',s.labelFont,'FontSize',s.fontPt);
    lgd.NumColumns=min(numel(s.names)-1,max(1,floor(w/1.7)));
end
drawnow
set(f,'PaperUnits','inches','PaperPositionMode','manual',...
    'PaperPosition',[0 0 w max(2.1,w*0.57)],'PaperSize',[w max(2.1,w*0.57)],'InvertHardcopy','off');
print(f,fullfile(here,[stem '_inspection.png']),'-dpng','-r600');
close(f);
"""


def _bytes(stem,cols,table,p,engine,theme,source_hash):
    import numpy as np
    from scipy.io import savemat,loadmat
    from matplotlib.colors import to_rgb
    def label(c):
        return c["name"] + (f" ({c['unit']})" if c["unit"] else "")
    matlab=engine in ("both","matlab_script")
    origin=engine in ("both","origin_bundle")
    n=len(cols)-1
    if matlab and (p.get("type")=="table" or n>min(8,len(theme["colors"]))):
        raise ValueError("辅助 MATLAB 图须明确给出可读的同量纲线图或散点图。其余情形请用 tables。")
    names=[c["name"] for c in cols]
    quantity=_text(p["quantity"]) if "quantity" in p else None
    y_label=label({**cols[1],"name":quantity}) if quantity else (
        label(cols[1]) if n==1 else cols[1]["unit"] or ("数值" if theme["lang"]=="zh" else "Value"))
    props={"values":table,"names":np.array(names,dtype=object),"units":np.array([c["unit"] for c in cols],dtype=object),
           "comments":np.array([c["comment"] for c in cols],dtype=object),"isDate":cols[0]["kind"]=="date",
           "xLabel":label(cols[0]),"yLabel":y_label,
           "points":p.get("type")=="scatter","widthMm":theme["width_mm"],"fontPt":theme["font_pt"],
           "frame":"on" if theme["frame"] else "off","linePt":theme["line_pt"],"background":to_rgb(theme["background"]),
           "gridX":"on" if theme["grid"] in ("both","x") else "off","gridY":"on" if theme["grid"] in ("both","y") else "off",
           "labelFont":"Microsoft YaHei" if re.search(r"[\u3400-\u9fff]",str(cols)) or theme["lang"]=="zh" else "Times New Roman",
           "rgb":np.array([to_rgb(v) for v in theme["colors"][:n]])}
    # Some MATLAB readers reject multibyte characters inside a v5 character matrix,
    # even though scipy can read them back. A UTF-8 payload is portable and lossless.
    labels={key:np.asarray(props.pop(key)).tolist() for key in ("names","units","comments","xLabel","yLabel")}
    props["labels"]=np.frombuffer(json.dumps(labels,ensure_ascii=False).encode("utf-8"),dtype=np.uint8)
    buf=io.BytesIO()
    savemat(buf,props,do_compression=True,oned_as="row")
    raw=buf.getvalue()
    # Stable v5 descriptive header. Do not include the local host or clock.
    raw=b"MATLAB 5.0 MAT-file, MathAgent plot data".ljust(116,b" ")+raw[116:]
    if not np.array_equal(loadmat(io.BytesIO(raw))["values"],table,equal_nan=True):
        raise ValueError("MAT 数值往返比对失败。")
    meta=dict(figure=stem,quantity=quantity,source=p["source"],source_sha256=source_hash,columns=cols,rows=len(table),
              missing_policy=p.get("missing","reject"),gaps=np.isnan(table).sum(axis=0).tolist(),
              mat_date="days from 1970-01-01" if props["isDate"] else None,theme=theme,
              type=p.get("type","line"),engine=engine,status=MARK if matlab or origin else "data_only")
    data={stem+".csv":_csv(table,cols),stem+".mat":raw,
          stem+"_meta.json":json.dumps(meta,ensure_ascii=False,allow_nan=False,indent=2).encode()}
    if matlab:
        data[stem+".m"]=_M.encode()
    if origin:
        data[stem+"_origin.csv"]=_csv(table,cols,True)
        data[stem+"_origin.md"]=(f"# {MARK}\n\n导入 {stem}_origin.csv，编码 UTF-8，逗号分隔。\n"
          "前 3 行分别映射 Long Name、Units、Comments，第 4 行起为数值。首列 X，其余为 Y。"
          +("首列按 yyyy-MM-dd 读取。\n" if props["isDate"] else "\n")
          +f"核对 {len(table)} 行与各列单位，空缺处断开。使用 {meta['type']}，table 只导入数据。"
          +f"列宽 {theme['width_mm']} mm，线宽 {theme['line_pt']} pt，字号 {theme['font_pt']} pt。"
          +f"色序 {' / '.join(theme['colors'][:n])}。导出前核对首尾值、极值、图例和实际纸面效果。"
          +"本文件为辅助步骤，未经本机实跑及独立读图不得用作正文图。\n").encode()
    return data,meta


def _receipt(ws,stem):
    if not re.fullmatch(r"fig_[A-Za-z0-9_]{1,54}",stem):
        raise ValueError("图名须为 fig_ 开头的安全文件名。")
    return local(ws,".mh/plot_bridge/"+stem+".json",internal=True)


def verify(ws,answers,targets):
    folder=local(ws,".mh/plot_bridge",internal=True)
    required=sorted(targets or [path.stem for path in folder.glob("*.json")])
    if not required:
        raise ValueError("尚未导出已确认的绘图数据。")
    checks=[]
    for stem in required:
        file=_receipt(ws,stem)
        if not file.is_file():
            raise ValueError(f"{stem} 缺少绘图数据桥接。")
        row=read_json(file)
        if (row["engine"]!=answers["plot_bridge"] or row["source_sha256"]!=fingerprint(local(ws,row["source"]))
                or row["plan"]!=fingerprint(local(ws,".mh/writing_spec.json",internal=True))):
            raise ValueError(f"{stem} 的来源或已确认配置已变。")
        required_names={stem+suffix for suffix in (".mat",".csv","_meta.json")}
        if row["engine"] in ("both","matlab_script"):
            required_names.add(stem+".m")
        if row["engine"] in ("both","origin_bundle"):
            required_names.update({stem+"_origin.csv",stem+"_origin.md"})
        if set(row["files"])!=required_names or any(
                h!=fingerprint(local(ws,"plot_data/"+name)) for name,h in row["files"].items()):
            raise ValueError(f"{stem} 的桥接数据不全或发生变化。")
        checks.append({"figure":stem,"engine":row["engine"],"status":row["status"]})
    return checks


def run(ws,answers,p):
    from . import studio,plates
    engine=answers.get("plot_bridge")
    if engine not in ENGINES:
        raise ValueError("请在开工确认单中明确选择辅助数据或绘图脚本。")
    if not p:
        return {"ok":True,"checks":verify(ws,answers,answers.get("figures"))}
    try:
        stem,cols=_spec(p)
    except (TypeError,AttributeError,KeyError) as exc:
        raise ValueError("请核对 figure、source、x、y 与 columns 声明。") from exc
    plan=local(ws,".mh/writing_spec.json",internal=True)
    confirmed=fingerprint(plan)
    rule=(answers.get("figures") or {}).get(stem,{})
    width=studio._width(ws,answers,(rule.get("brief") or {}).get("width_mm"))
    theme=plates.theme_for(answers,width,workspace=ws)
    src=local(ws,p["source"])
    if set(t.casefold() for t in Path(p["source"]).parts) & {".mh","private","local_kb","external_kb"}:
        raise ValueError("不能将私有资料转为交付文件。")
    source_hash=fingerprint(src)
    try:
        table=_table(src,cols,p)
    except csv.Error as exc:
        raise ValueError("源文件 CSV 结构无效。") from exc
    data,meta=_bytes(stem,cols,table,p,engine,theme,source_hash)
    with acquire(local(ws,".mh/bridge.lock",internal=True)):
        record=_receipt(ws,stem)
        record.parent.mkdir(exist_ok=True)
        folder=local(ws,"plot_data")
        folder.mkdir(exist_ok=True)
        old=read_json(record)["files"] if record.exists() else {}
        if old and (p.get("replace") is not True or set(old)!=set(data)):
            raise ValueError("已有不同清单或未确认替换。请先核对清单。")
        for name in data:
            path=local(ws,"plot_data/"+name)
            if path.exists() and fingerprint(path)!=old.get(name):
                raise ValueError("保留已有编辑。请先核对手动修改的 "+name)
        if fingerprint(src)!=source_hash or confirmed!=fingerprint(plan):
            raise ValueError("处理期间来源或确认单改变。")
        row={k:meta[k] for k in ("engine","source","source_sha256","status")}
        row.update(plan=confirmed,files={name:hashlib.sha256(body).hexdigest() for name,body in data.items()})
        previous={n:(folder/n).read_bytes() for n in data if (folder/n).exists()}
        changed=[]
        try:
            for name,body in data.items():
                atomic_write(folder/name,body)
                changed.append(name)
            atomic_write(record,json.dumps(row,indent=2,ensure_ascii=False),durable=True)
        except Exception:
            for name in changed:
                if name in previous:
                    atomic_write(folder/name,previous[name])
                else:
                    (folder/name).unlink(missing_ok=True)
            raise
    return {"ok":True,"files":["plot_data/"+k for k in data],"metadata":meta,
            "note":"辅助数据只作跨软件复现参考，未经实际渲染及读图不得进入正文或附录。"}
