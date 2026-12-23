"""Create a portable script bundle. Only an explicit, local trust decision enables execution."""
from __future__ import annotations

import ast
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

from .execution_checks import local, read_json, fingerprint, _files
from .local_lock import acquire, atomic_write

_COMMAND=re.compile(r"(?i)\b(?:python(?:3(?:\.\d+)?)?(?:\.exe)?|py)\s+(?:-[BIuO]\s+)*-m\s+code(?:\.|\b)")
_FORBIDDEN=re.compile(r"(?i)(?:^|[/\\])(?:\.mh|_utils|local_kb|external_kb|private)(?:[/\\]|$)")
_PRIVATE_SCRIPT={"mathagent_kit","plot_utils","_utils","stats_utils","run_compute","compute_checkpoint"}
ENTRY="submission_code/main.py"
RECEIPT=".mh/submission_code.json"


def policy(source, name):
    """Allow import code (stdlib). Forbid local guessing and relative package imports."""
    issues=[]
    for i,line in enumerate(source.splitlines(),1):
        if _COMMAND.search(line):
            issues.append({"code":"module_invocation","path":name,"line":i})
    if name.casefold().endswith(".py"):
        try:
            root=ast.parse(source,filename=name)
        except SyntaxError as exc:
            return issues+[{"code":"invalid_python","path":name,"line":exc.lineno}]
        for node in ast.walk(root):
            if ((isinstance(node,ast.ImportFrom) and (node.level or (node.module or "").split(".")[0]=="code")) or
                (isinstance(node,ast.Import) and any(a.name.startswith("code.") for a in node.names))):
                issues.append({"code":"package_import","path":name,"line":node.lineno})
            if isinstance(node,(ast.List,ast.Tuple)):
                args=[v.value if isinstance(v,ast.Constant) and isinstance(v.value,str) else "" for v in node.elts]
                if any(a=="-m" and b.startswith("code.") for a,b in zip(args,args[1:])):
                    issues.append({"code":"module_invocation","path":name,"line":node.lineno})
    return issues


def source_policy(ws):
    files=_files(ws,"code",(".py",".md",".txt",".sh",".cmd",".ps1"))
    files.extend(n for n in ("README.md","paper/main.md","paper/main.tex") if local(ws,n).is_file())
    return [i for f in files for i in policy(local(ws,f).read_text(encoding="utf-8-sig",errors="replace"),f)]


def _literal(node):
    try:
        return ast.literal_eval(node)
    except (ValueError,TypeError,RecursionError):
        raise ValueError("参数默认值包含表达式，请拆出可声明的常量。") from None


def _name(node):
    return ast.unparse(node) if isinstance(node,(ast.Name,ast.Attribute)) else ""


def _arguments(call):
    """Understand the small declarative subset only. Unsupported parsers require manual adaptation."""
    args=[_literal(a) for a in call.args]
    kw={k.arg:k.value for k in call.keywords}
    if not args or not all(isinstance(a,str) and a for a in args) or set(kw)-{
            "action","default","required","nargs","type","help","choices","metavar","dest"}:
        raise ValueError("不支持动态解析器。请改为显式 PARAMS。")
    key=next((s for s in args if s.startswith("--")),args[0]).lstrip("-").replace("-","_")
    if "dest" in kw:
        key=_literal(kw["dest"])
    if not isinstance(key,str) or not key.isidentifier():
        raise ValueError("参数名无效。")
    action=_literal(kw["action"]) if "action" in kw else "store"
    if action not in ("store","store_true","store_false"):
        raise ValueError("不支持此 argparse 动作，请提供无参适配入口。")
    multiple=_literal(kw["nargs"]) if "nargs" in kw else None
    if ("default" in kw and isinstance(kw["default"],ast.Call)
            and _name(kw["default"].func) in ("Path","pathlib.Path")
            and len(kw["default"].args)==1 and not kw["default"].keywords
            and "type" in kw and _name(kw["type"]) in ("Path","pathlib.Path")):
        kw["default"]=kw["default"].args[0]
    default=_literal(kw["default"]) if "default" in kw else (
        action=="store_false" if action!="store" else [] if multiple=="*" else None)
    required=(not args[0].startswith("-") and multiple not in ("?","*")) or ("required" in kw and _literal(kw["required"]))
    kind=_name(kw["type"]) if "type" in kw else ("str" if action=="store" else "bool")
    if kind not in ("str","int","float","bool","Path","pathlib.Path"):
        raise ValueError("无法安全推断参数类型，请将其改写为标准数据类型。")
    return key,dict(default=default,required=required,kind=kind,multiple=multiple,
                    choices=_literal(kw["choices"]) if "choices" in kw else None)


def _cast(key,spec,value):
    if value is None:
        if spec["required"]:
            raise ValueError(f"交付缺少参数 {key}，请在 parameters 中声明。")
        return value
    multiple=spec["multiple"]
    series=multiple not in (None,"?")
    if series and (not isinstance(value,list) or (multiple=="+" and not value) or
                   (type(multiple)==int and len(value)!=multiple)):
        raise ValueError(f"参数 {key} 的元素数量不符。")
    seq=value if series else [value]
    for x in seq:
        kind=spec["kind"]
        types={"str":(str,), "float":(int,float), "int":(int,), "bool":(bool,), "Path":(str,), "pathlib.Path":(str,)}
        if type(x) not in types[kind] or (spec["choices"] is not None and x not in spec["choices"]):
            raise ValueError(f"交付参数 {key} 类型或取值不符。")
    return value


def _rewrite(source, name, params):
    from .submission import _PRIVATE, _PROCESS
    if policy(source,name) or _PRIVATE.search(source.encode()) or _PROCESS.search(source.encode()):
        raise ValueError(f"{name} 含内部流程、绝对路径、错误的包导入或语法错误。")
    tree=ast.parse(source)
    parents={child:n for n in ast.walk(tree) for child in ast.iter_child_nodes(n)}
    parser_names=set()
    options={}
    base={}
    has_base=False
    parsed=[]
    edits=[]
    for n in ast.walk(tree):
        if isinstance(n,(ast.ImportFrom,ast.Import)):
            modules=[n.module] if isinstance(n,ast.ImportFrom) else [a.name for a in n.names]
            if any((m or "").split(".")[0] in _PRIVATE_SCRIPT for m in modules):
                raise ValueError(f"{name} 依赖套件私有模块。请先分离计算与工具调用。")
        if isinstance(n,ast.Constant) and isinstance(n.value,str):
            if (_FORBIDDEN.search(n.value) or re.search(r"(?i)^(?:[a-z]:[\\/]|[/\\]{2}|/(?:home|var|tmp|data|root|usr|mnt|users)/)",n.value)):
                raise ValueError(f"{name} 有外部目录引用。")
        if isinstance(n,(ast.Assign,ast.AnnAssign)):
            target=n.targets[0] if isinstance(n,ast.Assign) and len(n.targets)==1 else getattr(n,"target",None)
            if isinstance(target,ast.Name) and target.id=="PARAMS":
                if parents.get(n) is not tree or not isinstance(n.value,ast.Dict) or has_base:
                    raise ValueError("只允许一个顶层常量 PARAMS 字典。")
                has_base=True
                base=_literal(n.value)
                edits.append((n,"pass"))
            if isinstance(n.value,ast.Call) and _name(n.value.func) in ("argparse.ArgumentParser","ArgumentParser"):
                if not isinstance(target,ast.Name):
                    raise ValueError("请使用单个命名的参数解析器。")
                parser_names.add(target.id)
                edits.append((n,"pass"))
    if len(parser_names)>1:
        raise ValueError("多个解析器不能可靠合并，请编写无参入口。")
    for n in ast.walk(tree):
        if isinstance(n,ast.Name) and n.id=="__file__":
            continue
        if not isinstance(n,ast.Call):
            continue
        func=_name(n.func)
        if func in ("input","getpass.getpass") or func.endswith(".parse_known_args"):
            raise ValueError("交付脚本不能等待人工输入或依赖动态参数。")
        if func.endswith(".add_argument") and func.split(".")[0] in parser_names:
            key,rule=_arguments(n)
            if key in options or not isinstance(parents[n],ast.Expr):
                raise ValueError("不支持重复或动态定义参数。")
            options[key]=rule
            edits.append((parents[n],"pass"))
        if func.endswith(".parse_args"):
            if n.args or n.keywords or func.split(".")[0] not in parser_names or parsed:
                raise ValueError("不能静态确定所有参数。请提供明确无参入口。")
            parsed.append(n)
    if not isinstance(params,dict) or set(params)-(set(base)|set(options)) or set(base)&set(options):
        raise ValueError(f"{name} 参数项未声明或与原有 PARAMS 冲突。")
    final={**base,**params}
    exprs=[]
    for key,rule in options.items():
        final[key]=_cast(key,rule,params.get(key,rule["default"]))
        expr=f"PARAMS[{key!r}]"
        if rule["kind"] in ("Path","pathlib.Path") and final[key] is not None:
            expr=("_Path("+expr+")" if rule["multiple"] in (None,"?") else f"[_Path(x) for x in {expr}]")
        exprs.append(f"{key}={expr}")
    if options and not parsed:
        raise ValueError("未找到参数解析入口。")
    if parsed:
        edits.append((parsed[0],"_Namespace("+", ".join(exprs)+")"))
    _check_params(final)
    offsets=[0]
    raw=source.encode()
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1]+len(line))
    # Keep original comments and mathematical variable names. Only replace confirmed literal declarations.
    for node,replacement in sorted(edits,key=lambda pair:(pair[0].lineno,pair[0].col_offset),reverse=True):
        a=offsets[node.lineno-1]+node.col_offset
        b=offsets[node.end_lineno-1]+node.end_col_offset
        raw=raw[:a]+replacement.encode()+raw[b:]
    text=raw.decode()
    parsed_tree=ast.parse(text)
    first=0
    for i,stmt in enumerate(parsed_tree.body):
        if (isinstance(stmt,ast.ImportFrom) and stmt.module=="__future__" or
                i==0 and isinstance(stmt,ast.Expr) and isinstance(stmt.value,ast.Constant) and isinstance(stmt.value.value,str)):
            first=stmt.end_lineno
        else:
            break
    header=["from pathlib import Path as _Path","import os as _os","import sys as _sys"]
    if parsed:
        header.append("from argparse import Namespace as _Namespace")
    depth=len(Path(name).parts)-2
    up=".parent"*max(0,depth+1)
    header+=["",f"PARAMS = {final!r}", "_HERE = _Path(__file__).resolve().parent",
             f"_PROJECT = _HERE{up}", "_sys.path.insert(0, str(_PROJECT / 'code'))", "_sys.path.insert(0, str(_HERE))",
             "if __name__ == '__main__':", "    _os.chdir(_PROJECT)", ""]
    lines=text.splitlines(keepends=True)
    lines.insert(first, "\n"+"\n".join(header)+"\n")
    patched="".join(lines)
    final_tree=ast.parse(patched)
    for node in ast.walk(final_tree):
        if (isinstance(node,ast.Name) and node.id in parser_names and isinstance(node.ctx,ast.Load)) or (
                isinstance(node,ast.Attribute) and _name(node)=="sys.argv"):
            raise ValueError("仍有运行参数依赖，请提供无参适配入口。")
    return patched


def _check_params(params):
    serialized=json.dumps(params,allow_nan=False,ensure_ascii=False)
    if len(serialized)>100_000:
        raise ValueError("请把大规模数值移到独立输入文件。")
    def walk(value):
        if isinstance(value,dict):
            for key,item in value.items():
                if not isinstance(key,str) or re.search(r"(?i)passw|secret|token|api.?key|robot.?id",key):
                    raise ValueError("参数不得包含凭据或身份。")
                walk(item)
        if isinstance(value,(list,tuple)):
            for item in value:
                walk(item)
        if isinstance(value,str) and (_FORBIDDEN.search(value) or re.match(r"(?i)(?:[a-z]:|[\\/]|https?://)",value)
                                        or ".." in value.replace("\\","/").split("/")):
            raise ValueError("参数只能指向交付目录中的相对文件。")
    walk(params)


def _runner(scripts,folders):
    return f'''"""Run all computations in the declared order. Outputs are regenerated locally."""
from pathlib import Path
import os
import runpy
import sys

PARAMS = {{"scripts": {scripts!r}, "folders": {folders!r}}}
ROOT = Path(__file__).resolve().parent


def main():
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "code"))
    for directory in PARAMS["folders"]:
        (ROOT / directory).mkdir(exist_ok=True, parents=True)
    for name in PARAMS["scripts"]:
        os.chdir(ROOT)
        runpy.run_path(str(ROOT / name), run_name="__main__")


if __name__ == "__main__":
    main()
'''


def _configuration(ws,p):
    scripts=p.get("scripts")
    expected=p.get("expected")
    inputs=p.get("inputs",[])
    modules=p.get("modules",[])
    parameters=p.get("parameters",{})
    if (set(p)-{"scripts","expected","inputs","modules","parameters","timeout","replace","trace","requirements"}
            or not isinstance(expected,dict) or not expected or not scripts or
            not all(isinstance(v,list) and all(isinstance(n,str) for n in v) for v in (scripts,inputs,modules))
            or not isinstance(parameters,dict) or set(parameters)-set(scripts+modules)):
        raise ValueError("请给出按执行顺序排列的 scripts、inputs、可选 modules / parameters 及逐文件 expected 误差字典。")
    for name in scripts+modules:
        if not name.startswith("code/") or not name.endswith(".py"):
            raise ValueError("仅可导出 code/ 下的 Python 文件。")
    if len({n.casefold() for n in [*scripts,*modules,*inputs,*expected]})!=len(scripts+modules+inputs)+len(expected):
        raise ValueError("脚本、输入、预期结果必须分离。")
    for name in inputs:
        if (not name.startswith(("data/","user_data/","inputs/","scenarios/")) or Path(name).suffix.lower() not in
                {".csv",".json",".jsonl",".tsv",".txt",".xlsx",".npy",".npz",".mat",".dat",".parquet"}):
            raise ValueError("输入应为 data/、inputs/、user_data/ 或 scenarios/ 中获准交付的原始数据。")
    for name,opts in expected.items():
        if (not name.startswith(("results/","figures/","tables/","submission/","plot_data/"))
                or not isinstance(opts,dict) or set(opts)-{"atol","rtol"} or
                any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1e-5 for v in opts.values())):
            raise ValueError("expected 请声明产物及严格数值容差，默认要求逐字节一致。")
    for name in scripts+modules+inputs+list(expected):
        if "\\" in name or _FORBIDDEN.search(name) or any(x.startswith(".") for x in name.split("/")):
            raise ValueError("请使用可移植的相对路径。")
        fingerprint(local(ws,name))
    # Static dependency checks keep timing, protocol and upstream-question
    # artifacts inside a clean zero-argument bundle.
    sources = {name: local(ws, name).read_text(encoding="utf-8-sig") for name in scripts+modules}
    source_text = "\n".join(sources.values())
    input_set = set(inputs)
    if "inputs/clock.json" in source_text or "clock.json" in source_text:
        if "inputs/clock.json" not in input_set:
            raise ValueError("脚本读取发布时钟，但交付 inputs 缺少 inputs/clock.json。")
    if "inputs/protocol.json" in source_text or "protocol.json" in source_text:
        if "inputs/protocol.json" not in input_set:
            raise ValueError("脚本读取协议文件，但交付 inputs 缺少 inputs/protocol.json。")
    for upstream in sorted(set(re.findall(r"results/(q[0-9A-Za-z_-]+)\.json", source_text))):
        producer = "code/" + upstream + ".py"
        if producer not in scripts:
            raise ValueError(f"脚本读取 {upstream}.json，但交付顺序没有先运行 {producer}。")
        consumer_positions = [scripts.index(n) for n, text in sources.items()
                              if n != producer and f"results/{upstream}.json" in text]
        if consumer_positions and scripts.index(producer) >= min(consumer_positions):
            raise ValueError(f"脚本读取 {upstream}.json 前没有先运行 {producer}。")
    if type(p.get("timeout",180)) is not int or not 1<=p.get("timeout",180)<=3600:
        raise ValueError("timeout 为 1 到 3600 秒。")
    return scripts,modules,inputs,expected,parameters


def _prepare(ws,stage,p):
    scripts,modules,inputs,expected,parameters=_configuration(ws,p)
    from .portable_solvers import SolverBundle
    origins={}
    solvers=SolverBundle(ws,stage,origins,scripts+modules)
    for name in scripts+modules+inputs:
        path=local(ws,name)
        target=local(stage,name)
        target.parent.mkdir(parents=True,exist_ok=True)
        origins[name]=fingerprint(path)
        if name in inputs:
            shutil.copyfile(path,target)
        else:
            source=solvers.adapt(path.read_text(encoding="utf-8-sig"),name)
            converted=_rewrite(source,name,parameters.get(name,{}))
            target.write_text(converted,encoding="utf8",newline="\n")
        if fingerprint(path)!=origins[name]:
            raise ValueError("准备期间源文件发生变化。")
    folders=sorted({Path(k).parent.as_posix() for k in expected})
    (stage/"main.py").write_text(_runner(scripts,folders),encoding="utf8",newline="\n")
    requirements=p.get("requirements",[])
    if not isinstance(requirements,list) or not all(isinstance(x,str) and re.fullmatch(
            r"[a-zA-Z][\w.-]*(?:(?:==|>=|~=)[\w.-]+)?",x) for x in requirements):
        raise ValueError("requirements 仅允许明确的包名与版本。")
    requirements=solvers.requirements(requirements)
    if requirements:
        (stage/"requirements.txt").write_text("\n".join(requirements)+"\n",encoding="utf8")
    text=["# Reproduce the calculations","",f"Test environment: Python {sys.version.split()[0]}.",
          "Run python main.py from any working directory. No arguments are required.",
          "Input files are included. Review dependencies and per-script PARAMS before changing a setting.",
          "Scripts run in this order.","",*["- "+name for name in scripts],"","Outputs","",
          *["- "+name for name in expected]]
    if solvers.included:
        text+=["","Local numerical methods","",
               "The included modules retain their original license in code/numerical_methods/LICENSE.txt.",
               "Review requirements.txt for dependencies of these modules, including optional routines."
               if requirements else "The numerical modules use the standard library.",
               "",*["- "+name for name in sorted(solvers.included)]]
    (stage/"README.md").write_text("\n".join(text)+"\n",encoding="utf8")
    return origins


_TRACE = r"""
from pathlib import Path
import sys, runpy, json, os
root=Path(sys.argv[1]).resolve()
seen={}
def trace(frame,event,arg):
    if event=="call":
        f=frame.f_code.co_filename
        if not os.path.normcase(f).startswith(os.path.normcase(str(root/"code")+os.sep)):
            return
    if event=="line":
        seen.setdefault(frame.f_code.co_filename,set()).add(frame.f_lineno)
    return trace
sys.argv=[str(root/"main.py")]
sys.settrace(trace)
try:
    runpy.run_path(sys.argv[0],run_name="__main__")
finally:
    sys.settrace(None)
    (root.parent/"lines.json").write_text(json.dumps({Path(f).relative_to(root).as_posix():sorted(v) for f,v in seen.items()}))
"""


def _steps(stage,traces):
    """Line-level observations only. Do not infer a scientific justification from an import."""
    steps=[]
    for name,numbers in traces.items():
        source=local(stage,name).read_text(encoding="utf8")
        tree=ast.parse(source)
        for node in sorted(ast.walk(tree),key=lambda n:getattr(n,"lineno",0)):
            if getattr(node,"lineno",None) not in numbers or not isinstance(node,(
                    ast.Assign, ast.AugAssign, ast.AnnAssign, ast.For, ast.While, ast.If, ast.Return, ast.Expr)):
                continue
            if isinstance(node,ast.Expr) and not isinstance(node.value,ast.Call):
                continue
            segment=ast.get_source_segment(source,node) or ""
            first=segment.strip().splitlines()[0]
            if first.startswith(("_","PARAMS","if __name__","pass","from ","import ")):
                continue
            calls=sorted({ast.unparse(v.func) for v in ast.walk(node) if isinstance(v,ast.Call)
                         and v.lineno==node.lineno and isinstance(v.func,(ast.Attribute,ast.Name))})
            names=sorted({v.id for v in ast.walk(node) if isinstance(v,ast.Name) and
                          isinstance(v.ctx,ast.Store) and v.lineno==node.lineno})
            if calls or names or isinstance(node,(ast.Return,ast.If,ast.While)):
                steps.append({"script":name,"line":node.lineno,"statement":type(node).__name__,
                              "variables":names[:12],"calls":calls[:12],"expression":first[:220]})
    return steps


def _execute(ws,stage,p, *, trace=False):
    from .tex_jobs import run_step
    from .submission import _compare_output
    with tempfile.TemporaryDirectory(prefix="mma-reproduce-") as root:
        root=Path(root).resolve()
        run=root/"clean"
        shutil.copytree(stage,run)
        before=tree_hashes(run)
        env={k:v for k,v in os.environ.items() if k.upper() in {
            "PATH","SYSTEMROOT","WINDIR","LANG","LC_ALL","NUMBER_OF_PROCESSORS"}}
        env.update(TMP=str(root),TEMP=str(root),HOME=str(root),USERPROFILE=str(root),
                   MPLCONFIGDIR=str(root/"mpl"),MPLBACKEND="Agg",PYTHONNOUSERSITE="1",
                   PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0")
        cmd=[sys.executable,"-B","-X","utf8"]
        cmd+=(["-c",_TRACE,str(run)] if trace else [str(run/"main.py")])
        start=time.monotonic()
        result=run_step(cmd,cwd=root,env=env,timeout=p.get("timeout",180),
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        if result.returncode:
            raise ValueError(f"独立目录无参运行失败，进程退出码 {result.returncode}。请核对依赖和相对路径。")
        if any(fingerprint(local(run,k))!=v for k,v in before.items()):
            raise ValueError("运行改写了输入或求解程序。")
        checks={}
        for name,tolerances in p["expected"].items():
            comparison=_compare_output(local(ws,name),local(run,name),{"atol":0,"rtol":0,**tolerances})
            if comparison not in ("identical","within_tolerance"):
                raise ValueError(f"交付代码未重现 {name} ({comparison})。")
            checks[name]=comparison
        record=dict(runtime=round(time.monotonic()-start,4),comparison=checks)
        if trace:
            record["steps"]=_steps(stage,read_json(root/"lines.json"))
        return record


def tree_hashes(root):
    if not root.is_dir():
        raise ValueError("导出目录缺失。")
    out={}
    for folder,dirs,files in os.walk(root,followlinks=False):
        for entry in sorted(dirs+files):
            rel=(Path(folder)/entry).relative_to(root).as_posix()
            node=local(root,rel)
            if node.is_file():
                out[rel]=fingerprint(node)
    return out


def _publish(ws,stage,receipt,p):
    dest=local(ws,"submission_code")
    meta=local(ws,RECEIPT,internal=True)
    backup=None
    if dest.exists():
        if (p.get("replace") is not True or not meta.is_file() or not dest.is_dir()
                or tree_hashes(dest)!=read_json(meta)["files"]):
            raise ValueError("交付目录已存在。只可在原导出内容未被用户改动时显式 replace。")
        backup=local(ws,f".mh/export_history/{uuid4().hex}",internal=True)
        backup.parent.mkdir(exist_ok=True,parents=True)
        dest.replace(backup)
    try:
        stage.replace(dest)
        atomic_write(meta,json.dumps(receipt,ensure_ascii=False,allow_nan=False,indent=2),durable=True)
    except Exception:
        if dest.is_dir() and not stage.exists():
            dest.replace(stage)
        if backup:
            backup.replace(dest)
        raise


def verify(ws):
    path=local(ws,RECEIPT,internal=True)
    if not path.is_file():
        raise ValueError("请在本机审阅源码并运行 mma evidence export --trust-workspace。")
    receipt=read_json(path)
    if receipt.get("verified") is not True or not receipt.get("comparison"):
        raise ValueError("交付脚本尚未完成独立目录无参执行。")
    if tree_hashes(local(ws,"submission_code"))!=receipt["files"]:
        raise ValueError("交付程序或输入已变化，请重新验证。")
    for name,h in {**receipt["origins"],**receipt["expected"]}.items():
        if fingerprint(local(ws,name))!=h:
            raise ValueError(f"程序、计算输入或参考结果已变化 {name}")
    return {"verified":True,"comparison":receipt["comparison"],"entry":ENTRY}


def members(ws, scripts=()):
    verify(ws)
    receipt=read_json(local(ws,RECEIPT,internal=True))
    missing=sorted(set(scripts)-receipt["origins"].keys())
    if missing:
        raise ValueError("无参包未包括本次求解、清洗或绘图所用脚本 "+", ".join(missing))
    return {"submission_code/"+name:h for name,h in receipt["files"].items()}


def export(ws,p,*,trusted=False):
    """The default MCP route prepares and inspects only. Never execute a workspace script from an RPC."""
    ws=Path(ws).resolve(strict=True)
    if read_json(local(ws,".mh/writing_spec.json",internal=True))["intake"].get("confirmed") is not True:
        raise ValueError("请先确认启动计划。")
    if not p:
        return {"ok":True, **verify(ws)}
    with acquire(local(ws,".mh/export.lock",internal=True)):
        with tempfile.TemporaryDirectory(prefix="export-",dir=ws/".mh") as temp:
            stage=Path(temp).resolve()/"submission_code"
            stage.mkdir()
            origins=_prepare(ws,stage,p)
            files=tree_hashes(stage)
            expected={name:fingerprint(local(ws,name)) for name in p["expected"]}
            if not trusted:
                return dict(ok=True,verified=False,files=sorted(files),entry=ENTRY,
                            note="只执行了静态检查。请先审阅源码，再用本机 CLI 的 --trust-workspace 运行。")
            try:
                result=_execute(ws,stage,p)
                if p.get("trace") is True:
                    result["steps"]=_execute(ws,stage,p,trace=True)["steps"]
            except subprocess.TimeoutExpired as exc:
                raise ValueError("交付程序运行超时，已清退本次进程。") from exc
            if any(fingerprint(local(ws,f))!=h for f,h in {**origins,**expected}.items()):
                raise ValueError("独立重现期间输入或结果发生变化。")
            receipt=dict(verified=True,entry=ENTRY,files=files,origins=origins,expected=expected,
                         when=datetime.now(timezone.utc).isoformat(),python=sys.version.split()[0],**result)
            _publish(ws,stage,receipt,p)
            return {"ok":True,**verify(ws),"runtime":result["runtime"],"steps":result.get("steps",[])}
