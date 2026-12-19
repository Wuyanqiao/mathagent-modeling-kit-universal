"""Read-only cross-checks shared by CLI, MCP, stage gates and final delivery."""
import ast
from pathlib import Path
import math
import re
import zipfile
from . import bindings, evidence as ev, manuscript, submission


def _arrhenius(formula):
    """Recognize A*exp(-B/x)*exp(-C/T) and its combined-exponent equivalent."""
    text = re.sub(r"\s+|\\(?:left|right|,|;|!|quad)", "", formula).replace("−", "-")
    text = text.strip("$").rstrip(",.，。").replace(r"\dfrac", r"\frac")
    text = text.replace("T_{K}", "T_K").replace("T_{\\mathrm{K}}", "T_K")
    text = re.sub(r"\\(?:tag|label)\{[^{}]*\}$", "", text).rstrip(",.，。")
    text = re.sub(r"\\(?:times|cdot)10\^\{([+-]?\d+)\}",r"e\1",text)
    text = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}",r"\1/(\2)",text)
    text = text.replace(r"\exp","exp").replace(r"\cdot", "*").replace(r"\times", "*")
    n = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    m = re.fullmatch(fr"({n})\*?exp\(-({n})/\(?([A-Za-z])\)?(?:\)\*?exp\()?-({n})/\(?(?:T_K|T\+273\.15)\)?\)[.,]?",text)
    if m:
        return (m[3],float(m[1]),float(m[2]),float(m[4]))


def _expression(text):
    """Compile a small arithmetic expression to a tree. No code evaluation or imports."""
    if not isinstance(text, str) or not 1 <= len(text) <= 1024:
        raise ValueError("公式应为长度不超过 1024 的算术表达式。")
    try:
        node = ast.parse(text, mode="eval").body
    except SyntaxError as exc:
        raise ValueError("数值探针需要 Python 算术表达式。") from exc
    if sum(1 for _ in ast.walk(node)) > 128:
        raise ValueError("公式过长，请拆分待核验的算式。")
    return node


def _value(node, inputs):
    if isinstance(node, ast.Name) and node.id in inputs:
        value = inputs[node.id]
    elif isinstance(node, ast.Constant):
        value = node.value
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
        value = (-1 if isinstance(node.op, ast.USub) else 1) * _value(node.operand,inputs)
    elif isinstance(node, ast.BinOp) and isinstance(node.op,(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Pow)):
        a, b = _value(node.left, inputs), _value(node.right, inputs)
        if isinstance(node.op,ast.Add):
            value = a+b
        elif isinstance(node.op,ast.Sub):
            value = a-b
        elif isinstance(node.op,ast.Mult):
            value = a*b
        elif isinstance(node.op,ast.Div):
            if not b:
                raise ValueError("公式探针遇到零分母。")
            value = a/b
        else:
            value = math.pow(a,b)
    elif isinstance(node, ast.Call) and isinstance(node.func,ast.Name) and len(node.args)==1 and not node.keywords:
        funcs = {"exp":math.exp,"sqrt":math.sqrt,"log":math.log,"sin":math.sin,"cos":math.cos,"abs":abs}
        if node.func.id not in funcs:
            raise ValueError("公式使用了未支持的函数。")
        value = funcs[node.func.id](_value(node.args[0],inputs))
    else:
        raise ValueError("公式缺少参数，或含有未支持的表达式。")
    return ev._number(value,"formula")


def _probe(files, row):
    """Recompute supplied operating points independently of the project's solver."""
    name, path = row["name"], row["probes"]
    tree = _expression(row["formula"])
    cases = files.json(path)
    if not isinstance(cases, list) or not cases or len(cases)>10000:
        raise ValueError(f"{name} 的 probes 文件需要 1 到 10000 个实际计算点。")
    atol, rtol = ev._number(row.get("atol",0), "atol"), ev._number(row.get("rtol",1e-7),"rtol")
    if not 0 <= atol <= 0.01 or not 0 <= rtol <= 0.01:
        raise ValueError("探针容差须在 0 到 0.01 之间，需按实际单位设置。")
    failures = []
    for i, case in enumerate(cases):
        if not isinstance(case,dict) or not isinstance(case.get("inputs"),dict):
            raise ValueError(f"{path}[{i}] 需要 inputs 与 actual。")
        actual = ev._number(case["actual"],"actual")
        expected = _value(tree,case["inputs"])
        if not math.isclose(actual, expected, rel_tol=rtol, abs_tol=atol):
            failures.append({"index":i,"observed":actual,"computed":expected})
    if failures:
        return [{"code":"formula_output_conflict", "severity":"error", "path":path, "name":name,
                 "mismatches":len(failures), "examples":failures[:4],
                 "message":"独立代入登记公式与结果文件不符。请核查实际读取的单位、参数和求解代码。"}]
    return []


def _constant_parameters(ws, files, refs):
    """Audit explicit Qn_<quantity>_<variable> assignments, never code comments."""
    from .execution_checks import _files
    if not refs:
        return
    expected = {}
    for (label,number),(x,a,b,c) in refs.items():
        for suffix,value in (("0",a),(x,b),("T",c)):
            expected[f"Q{number}_{label}_{suffix}"] = value
    for path in _files(ws, "code", (".py",)):
        try:
            tree = ast.parse(files.read(path, text=True))
        except SyntaxError:
            continue  # Reported by the program audit.
        for stmt in tree.body:
            if not isinstance(stmt,(ast.Assign,ast.AnnAssign)) or stmt.value is None:
                continue
            targets = stmt.targets if isinstance(stmt,ast.Assign) else [stmt.target]
            for target in targets:
                if not isinstance(target,ast.Name) or target.id not in expected:
                    continue
                try:
                    actual = _value(stmt.value,{})
                except (ValueError,OverflowError):
                    continue
                if not math.isclose(expected[target.id],actual,rel_tol=1e-10):
                    yield {"code":"formula_constant_conflict", "severity":"warning","path":path,
                           "line":stmt.lineno,"name":target.id,"recorded":expected[target.id],"constant":actual,
                           "message":"同名代码常量与题面或正文公式不符。核查该常量是否用于实际运行，并用原始输出做多点回算。"}


def formulas(ws, *, manuscript_expected=True):
    facts = ev._path(ws,"PROBLEM_FACTS.json")
    files = ev._Files(ws)
    data = files.json("PROBLEM_FACTS.json") if facts.is_file() else {}
    if not isinstance(data,dict):
        raise ValueError("PROBLEM_FACTS.json 应为对象。")
    matches, inferred, findings = {}, {}, []
    rows = data.get("derived_formulas", [])
    if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
        raise ValueError("derived_formulas 应为公式对象数组。")
    for row in rows:
        if "probes" in row:
            findings.extend(_probe(files,row))
        name = re.fullmatch(r"([A-Za-z]+)_q?(\d+)",str(row.get("name","")))
        val = _arrhenius(str(row.get("formula","")))
        if name and val:
            if val != matches.setdefault(name.groups(),val):
                raise ValueError("登记了不一致的同名公式 " + row["name"])
    if not manuscript_expected:
        return findings + list(_constant_parameters(ws, files, matches))
    mode = files.json(".mh/writing_spec.json").get("output_mode") if files.path(".mh/writing_spec.json").is_file() else None
    sources = ["paper/main.md","paper/main.tex"] if mode=="docx" else ["paper/main.tex","paper/main.md"]
    sources = [f for f in sources if files.path(f).is_file()][:1]
    for main in sources:
        for path,text in manuscript._sources(files,main).items():
            for idx,line in enumerate(text.splitlines(),1):
                m = re.search(r"(?<![a-zA-Z])([a-zA-Z]+)_\{?q?(\d+)\}?\s*(?:\([^)]*\))?\s*&?=\s*(.*)",line)
                if not m:
                    continue
                ref = matches.get((m[1],m[2]))
                rhs = re.split(r"\$|\\(?:end|label|tag)\{|[，。]",m[3],maxsplit=1)[0]
                got = _arrhenius(rhs.strip().rstrip("\\"))
                if got and not ref:
                    inferred[(m[1],m[2])] = got
                if ref and (not got or got[0]!=ref[0]) and "exp" in rhs:
                    findings.append(dict(code="formula_manual_review",severity="warning",path=path,line=idx,
                        message="未能自动解析同名指数式，请逐项核对系数、变量和温标。"))
                if ref and got and ref[0]==got[0] and not all(math.isclose(a,b,rel_tol=1e-10)
                                                           for a,b in zip(ref[1:],got[1:])):
                    findings.append(dict(code="formula_parameter_conflict",severity="error",path=path,line=idx,
                        message=f"{m[1]}_{m[2]} 指数模型的系数与 PROBLEM_FACTS.json 冲突。核对原题、运行参数及使用该结果的段落。",
                        recorded=list(ref[1:]),manuscript=list(got[1:])))
    findings.extend(_constant_parameters(ws, files, {**inferred, **matches}))
    return findings


def audit(workspace,stage="delivery",*,only=None,spec=None):
    """Never run code in a project. Fail visibly if a requested check cannot run."""
    ws = Path(workspace).resolve(strict=True)
    findings, checks = [], {}
    def run(name, fn):
        if only and name not in only:
            return
        try:
            rows=fn()
            checks[name]=len(rows)
            for row in rows:
                findings.append({"check":name,"severity":"error",**row})
        except (OSError, ValueError, TypeError, RuntimeError, KeyError, AttributeError, IndexError,
                ImportError, zipfile.BadZipFile, RecursionError, OverflowError) as exc:
            findings.append(dict(code="check_unavailable",check=name,severity="error",message=str(exc)))
    if spec is None:
        files = ev._Files(ws)
        spec = files.json(".mh/writing_spec.json") if files.path(".mh/writing_spec.json").is_file() else {}
    a = spec.get("intake",{})
    from . import design
    if design.required(a) or (ws / design.PATH).is_file():
        def design_checks():
            verdict = design.assess(ws,spec,{"final":stage in ("writing","review","compile","delivery")})
            rows = verdict["findings"]
            if stage=="modeling":
                # Diagnostic design calls may show drafts. A gate has to
                # require the confirmed evidence before production runs.
                rows = [dict(row,severity="error") if row.get("code") in
                        ("study_not_frozen","ablation_prerequisites") else row for row in rows]
            return rows
        run("model_design",design_checks)
    if stage in ("code","writing","review","compile","delivery"):
        from . import science_audit
        paper = stage != "code" and "paper" in a.get("deliverables",["paper"])
        run("formulas",lambda: formulas(ws, manuscript_expected=paper))
        run("experiment_scope",lambda: science_audit.audit(
            ws, require_proof=True, answers=a, manuscript_expected=paper)["findings"])
        if paper:
            from . import paper_audit, argument_map
            run("arguments",lambda: argument_map.audit(ws,spec,stage=stage)["findings"])
            run("bindings",lambda: bindings.render(ws)["findings"])
            if a.get("decision_page") and stage in ("review","compile","delivery"):
                from . import decision_page
                run("decision_page",lambda: decision_page.audit(ws,spec)["findings"])
            run("manuscript",lambda: paper_audit.audit(ws,compiled=stage in ("compile","delivery"))["findings"])
    if stage in ("compile","delivery"):
        if stage=="delivery" and ("support_zip" in a.get("deliverables",[]) or
                                 a.get("submission_check")=="official_plus_support_zip"):
            for folder in (".","output","support","submission"):
                target=ws if folder=="." else ev._path(ws,folder)
                for archive in target.glob("*.zip"):
                    run("submission",lambda: submission.inspect(ws,archive.relative_to(ws).as_posix()))
    errors=sum(f["severity"]=="error" for f in findings)
    return {"ok":not errors,"checks":checks,"errors":errors,"findings":findings,
            "scope":"本地一致性和研究范围核对。无法凭静态文件证明物理假设、原创性、官方资格或获奖水平。"}
