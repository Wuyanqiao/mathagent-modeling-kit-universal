"""Offline claim/experiment cross-checks. Project Python files are parsed, never imported.

A source match is a review lead. A blocking mismatch requires a contradictory
claim and a specific code path or a failing numerical trace. Neither class of
finding implies intent or establishes that the whole model is wrong.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from typing import Any

from . import manuscript


@dataclass(frozen=True)
class Location:
    path: str
    line: int
    text: str

    def public(self):
        return {"path": self.path, "line": self.line, "excerpt": self.text.strip()[:240]}


class Inputs:
    """Bounded local text reader compatible with manuscript._source."""

    def __init__(self, ws):
        self.ws = ws
        self.read_files = []
        self.remaining = 64 * 1024 * 1024

    def path(self, name):
        from .execution_checks import local
        return local(self.ws, name)

    def read(self, name, *, text=True):
        path = self.path(name)
        if path.stat().st_size > min(self.remaining, 16 * 1024 * 1024):
            raise ValueError(f"文件过大，无法完成审计 {name}")
        data = path.read_bytes()
        self.remaining -= len(data)
        self.read_files.append(name)
        return data.decode("utf-8-sig") if text else data

    def claims(self):
        spec = ".mh/writing_spec.json"
        from .execution_checks import local
        config = local(self.ws, spec, internal=True)
        mode = ""
        if config.is_file() and config.stat().st_size < 2_000_000:
            doc = json.loads(config.read_text(encoding="utf-8-sig"))
            mode = doc.get("output_mode") if isinstance(doc, dict) else ""
        mains = ["paper/main.tex", "paper/main.md"]
        if mode == "docx":
            mains.reverse()
        main = next((n for n in mains if self.path(n).is_file()), None)
        if not main:
            return []
        rows = []
        # Follow the active manuscript instead of matching abandoned draft files.
        for path, text in manuscript._sources(self, main).items():
            listing = False
            for n, line in enumerate(text.splitlines(), 1):
                if re.search(r"\\begin\{(?:lstlisting|verbatim|minted)\}", line):
                    listing = True
                if re.search(r"\\end\{(?:lstlisting|verbatim|minted)\}", line):
                    listing = False
                    continue
                if listing:
                    continue
                if re.match(r"\s*(?:\\appendix\b|\\section\*?\{附录|#{1,6}\s*(?:附录|appendix\b))", line, re.I):
                    break
                if line.strip():
                    rows.append(Location(path, n, line))
        return rows


def _matches(pattern, value):
    return bool(re.search(pattern, value, re.I))


def _claim(rows, pattern, exception="", *, also=""):
    """Search within a sentence. Exclude explicit limitations and negations."""
    for row in rows:
        text = row.text.replace(r"\%", "%").replace("％", "%")
        text = re.sub(r"[*$]", "", text)
        text = re.sub(r"\\(?:textbf|emph|textit|mathrm|text)\{([^{}]*)\}",r"\1",text)
        for sentence in re.split(r"[。；;!?！？]|\.\s+", text):
            hit = re.search(pattern, sentence, re.I)
            if not hit or (also and not _matches(also, sentence)):
                continue
            if exception and _matches(exception, sentence):
                continue
            before = sentence[max(0, hit.start() - 12):hit.start()]
            if _matches(r"(?:并未|并非|未采用|不采用|不代表|不能|无法|没有|不作|未做|未进行|并不|并无|未证明|未|不|非|\bnot|\bno)\s*$", before):
                continue
            return Location(row.path, row.line, sentence.strip())


def _finding(code, at, message, fix, *support, severity="error", **details):
    return {**at.public(), "code": code, "severity": severity, "message": message, "fix": fix,
            "evidence": [s.public() for s in support], **details}


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _value(node):
    return node.value if isinstance(node, ast.Constant) and type(node.value) in (float, int) else None


def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def _assigns(nodes):
    for node in nodes:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    yield target.id, node.value, node


def _block(node):
    """Keep name lookup within its function; nested definitions are scanned separately."""
    pending = list(node.body)
    while pending:
        item = pending.pop()
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield item
        pending.extend(ast.iter_child_nodes(item))


def _slice_after(expr):
    """Identify a remaining-horizon slice such as obs[day, t:] or obs[t+1:t+h]."""
    for node in ast.walk(expr):
        if isinstance(node, ast.Subscript):
            parts = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            for part in parts:
                if isinstance(part, ast.Slice) and part.lower and (
                    isinstance(part.lower, ast.Name) or
                    (isinstance(part.lower, ast.BinOp) and isinstance(part.lower.op, ast.Add))
                ):
                    return node


_TRUTH = r"(?:^|_)(?:true|truth|actual|realized|observed|real|future|oracle|target)(?:_|$)"
_FORECAST = r"fcst|forecast|predic|(?:^|_)(pred|prev|prior|estimate|projection)(?:_|$)"
_CONTROLLER = r"scenario|dispatch|controller|predict|forecast|policy|schedule|plan|mpc|optimi|solve|decision"


def _forecast(nodes, rows, loc):
    # Distinguish a blend used as a forecast from a residual computed for scoring.
    aliases = {}
    for key, value, stmt in _assigns(nodes):
        source = _slice_after(value)
        if source and (_matches(_TRUTH, key) or _matches(_TRUTH, _name(source.value))):
            aliases[key] = source
        elif isinstance(value, ast.Name) and value.id in aliases:
            aliases[key] = aliases[value.id]
        else:
            aliases.pop(key, None)
        if not isinstance(value, ast.BinOp) or not isinstance(value.op, ast.Add):
            continue
        if _matches(r"error|score|resid|mse|loss|bias|metric|diff|regret", key):
            continue
        for raw, other in ((value.left, value.right), (value.right, value.left)):
            if not isinstance(raw, ast.BinOp) or not isinstance(raw.op, ast.Mult):
                continue
            weight = next((_value(side) for side in (raw.left, raw.right) if _value(side) is not None), None)
            if weight is None or weight <= 0:
                continue
            origin = next((aliases[v] for v in sorted(_names(raw)) if v in aliases), None)
            if not origin:
                sliced = _slice_after(raw)
                if sliced and _matches(_TRUTH, _name(sliced.value)):
                    origin = sliced
            if not origin or not any(_matches(_FORECAST, v) for v in [key, *_names(other)]):
                continue
            consumer = None
            for later in nodes:
                if getattr(later, 'lineno', 0) <= stmt.lineno:
                    continue
                if isinstance(later, ast.Assign) and any(_name(t) == key for t in later.targets):
                    break
                if isinstance(later, ast.Call) and _matches(_CONTROLLER, _name(later.func)) and key in _names(later):
                    consumer = later
                    break
            claim = _claim(rows, r"完美因果|因果(?:反事实|预测|预报|仿真)",
                           r"仅作|理想化|使用未来真值|事后上界|并非因果|非因果|oracle|upper bound|不具备|不能证明")
            claim = claim or _claim(rows, r"(?:严格|完全|纯|无泄露的?)因果|"
                                 r"(?:零|无)未来(?:信息|数据)(?:泄漏|泄露)|(?:strictly |fully )?causal (?:forecast|prediction|simulation)",
                           r"仅作|理想化|使用未来真值|事后上界|并非因果|非因果|oracle|upper bound|不具备|不能证明")
            if not claim:
                continue
            refs = [loc(origin), loc(stmt)]
            if consumer:
                refs.append(loc(consumer))
            yield _finding("forecast_truth_blend", claim,
                           f"该预测分支将剩余区间真值以系数 {weight:g} 混入预测量 {key}，与因果口径冲突。"
                           "仅涉及这条分支，需核对是否用于所报实验。",
                           "按决策时刻截断可用数据后重跑，或明确标为使用未来信息的理想化情景，单独报告可实施策略。",
                           *refs, severity="error" if consumer else "warning", truth_weight=weight)
            return


def _sample_count(expr, assignments, depth=0):
    if depth >= 5:
        return None
    if isinstance(expr, (ast.List, ast.Tuple)):
        return len(expr.elts)
    if isinstance(expr, ast.ListComp) and len(expr.generators) == 1 and not expr.generators[0].ifs:
        return _sample_count(expr.generators[0].iter, assignments, depth + 1)
    if isinstance(expr, ast.Name):
        return _sample_count(assignments.get(expr.id), assignments, depth + 1)
    return None


def _projection(nodes, assignments, loc):
    loops = [n for n in nodes if isinstance(n, ast.For)]
    local = {key: expr for key, expr, _ in _assigns(nodes)}
    for node in nodes:
        if not isinstance(node, ast.Return) or not node.value:
            continue
        for mul in ast.walk(node.value):
            if not isinstance(mul, ast.BinOp) or not isinstance(mul.op, ast.Mult):
                continue
            for scale, mean in ((mul.left, mul.right), (mul.right, mul.left)):
                factor = _value(scale) if not isinstance(scale, ast.Name) else _value(assignments.get(scale.id))
                if factor is None or not math.isfinite(factor):
                    continue
                if isinstance(mean, ast.Name):
                    mean = local.get(mean.id)
                if not isinstance(mean, ast.BinOp) or not isinstance(mean.op, ast.Div):
                    continue
                denom = mean.right
                if not isinstance(denom, ast.Call) or _name(denom.func) != "len" or not denom.args:
                    continue
                sample = denom.args[0]
                size = _sample_count(sample, assignments)
                if not size or size >= factor or not isinstance(sample, ast.Name):
                    continue
                for loop in loops:
                    if sample.id not in _names(loop.iter):
                        continue
                    reset = next((kw for kw in ast.walk(loop) if isinstance(kw, ast.keyword)
                                  and _matches(r"^(?:s_init|init(?:ial)?_?(?:state|soc)|soc_?0|soc_init|state_init)$", kw.arg or "")
                                  and _value(kw.value) is not None), None)
                    refs = [loc(sample), loc(loop), loc(mul)]
                    if reset:
                        refs.append(loc(reset))
                    return size, factor, reset is not None, refs


def _algebraic(nodes, functions):
    """Conservative call-graph check. Unknown calls rule out a 'pure arithmetic' diagnosis."""
    safe = {"abs", "int", "float", "bool", "max", "min", "round", "sum", "len", "pow"}
    pending, visited = [nodes], set()
    while pending:
        for node in pending.pop():
            if isinstance(node, (ast.For, ast.While, ast.comprehension, ast.Await, ast.Yield)):
                return False
            if not isinstance(node, ast.Call):
                continue
            name = _name(node.func)
            if isinstance(node.func, ast.Name) and name in functions:
                if name not in visited:
                    visited.add(name)
                    pending.append(list(_block(functions[name])))
            elif isinstance(node.func, ast.Name) and name in safe:
                continue
            elif isinstance(node.func, ast.Attribute) and _name(node.func.value) == "math":
                continue
            else:
                return False
    return True


def _threshold(nodes):
    assignments = {key: val for key, val, _ in _assigns(nodes)}
    for ret in nodes:
        if not isinstance(ret, ast.Return) or not isinstance(ret.value, (ast.Tuple, ast.List)) or len(ret.value.elts) < 2:
            continue
        feasible = ret.value.elts[1]
        if isinstance(feasible, ast.Call) and _name(feasible.func) == "bool" and feasible.args:
            feasible = feasible.args[0]
        if isinstance(feasible, ast.Name):
            feasible = assignments.get(feasible.id)
        if isinstance(feasible, (ast.Compare, ast.BoolOp)) and any(isinstance(n, ast.Compare) for n in ast.walk(feasible)):
            return feasible
    return None


_MONTE_CARLO = r"蒙特卡尔?[洛罗]|Monte[- ]?Carlo|(?<![A-Za-z])MC(?![A-Za-z])|随机仿真"
_MC = _MONTE_CARLO + r"|Sobol"
_BOUND = r"代理|简化模型|近似响应|经验公式|surrogate|proxy|未测量|不能代表|并未进行|仅为估算"
_FULL = r"全周期|全过程|全年连续|完整年度|连续全年|full[- ](?:cycle|year|horizon)"


def _mc_findings(call, functions, assignments, rows, loc, result):
    callback = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg in
                                                 {"evaluate", "evaluator", "model_fn", "func", "fn"}), None)
    if not isinstance(callback, ast.Name) or callback.id not in functions:
        return
    fn = functions[callback.id]
    nodes = sorted(_block(fn), key=lambda n: getattr(n, "lineno", 0))
    size = next((_value(kw.value) for kw in call.keywords if kw.arg == "n_samples"), None)
    matched = type(size) is int and size == result.get("n_samples")
    sample_pattern = rf"(?<!\d){size}(?!\d)" if size else ""
    projection = _projection(nodes, assignments, loc)
    if projection:
        count, scale, reset, evidence = projection
        claim = _claim(rows, _FULL, r"代表日|抽样日|外推|等效|非连续|近似(?:估计|仿真|全周期)|并未运行|未做|没有进行|不能代替|extrapolat|representative", also=_MC)
        if claim:
            text = f"抽取 {count} 个样本取均值后乘 {scale:g}。"
            if reset:
                text += "循环内按常数重置初态。"
            yield _finding("period_extrapolation", claim, text + "该计算无法证明完整时域的连续仿真。",
                           "逐步传递终态并按完整时域重跑，或改报代表样本外推，量化抽样偏差。",
                           loc(call), *evidence, sample_count=count, multiplier=scale, state_reset=reset,
                           severity="error" if matched and _matches(sample_pattern, claim.text) else "warning")
    threshold = _threshold(nodes)
    if not threshold or not _algebraic(nodes, functions):
        return
    claim = _claim(rows, r"全清|清除率|全任务|实际(?:系统|算法|仿真)|系统(?:级|维持)|任务成功率|"
                         r"完整仿真|真实(?:系统|验证|算法|任务)|full[- ](?:mission|simulation)|mission success",
                   _BOUND, also=_MC)
    if not claim:
        return
    rate = result.get("feasibility_rate")
    confirmed = matched and _matches(sample_pattern, claim.text) and _finite(rate) and 0 <= rate <= 1 and any(
        abs(float(s) - 100 * rate) <= 0.5 * 10 ** (-len(s.partition(".")[2])) + 1e-8
        for s in re.findall(r"(\d+(?:\.\d+)?)\s*%", claim.text)
    )
    yield _finding("proxy_success_rate", claim,
                   f"响应函数 {fn.name} 仅有代数计算，成功判定来自阈值比较。该路径未见完整任务调用。",
                   "保留逐次任务调用、失败及输出记录后重新计算。若只核验代理，应说明适用范围与校准误差。",
                   loc(fn), loc(threshold), loc(call), severity="error" if confirmed else "warning",
                   sample_count=size, matched_result="results/sensitivity.json" if confirmed else None)


def _numerical(nodes, scope, rows, loc):
    if _matches(r"upwind|advect|convection", scope):
        # The first two matrix entries for one flow direction implement a
        # two-point first difference. Do not infer the order of the whole PDE.
        for branch in (n for n in nodes if isinstance(n, ast.If) and isinstance(n.test, ast.Compare)):
            steps = [s for s in branch.body if isinstance(s, ast.AugAssign)]
            if len(steps) != 2 or len(branch.body) != 2:
                continue
            a, b = steps
            if not (isinstance(a.target, ast.Subscript) and isinstance(b.target, ast.Subscript)
                    and isinstance(a.value, ast.BinOp) and isinstance(a.value.op, ast.Div)
                    and ast.dump(a.value) == ast.dump(b.value) and {type(a.op), type(b.op)} == {ast.Add, ast.Sub}
                    and isinstance(a.target.slice, ast.Name) and isinstance(b.target.slice, ast.BinOp)
                    and isinstance(b.target.slice.op, ast.Sub) and _value(b.target.slice.right) == 1
                    and _name(b.target.slice.left) == a.target.slice.id):
                continue
            claim = _claim(rows, r"二阶迎风|second[- ]order upwind", r"未使用|不使用|尚未|弃用|作为对照|参照方案|并非|不采用")
            if claim:
                yield _finding("upwind_stencil", claim,
                               "所示迎风分支只向主对角和相邻对角加入一对等幅反号系数，单独对应一阶迎风。",
                               "核对所用分支与高阶修正项。按实际离散式报告阶数，并分别做时空加密检验。",
                               loc(branch), loc(a), loc(b), severity="warning")
            break
    calls = [n for n in nodes if isinstance(n, ast.Call)]
    implicit = next((n for n in calls if any(k.arg == "theta" and _value(k.value) == 1 for k in n.keywords)), None)
    tri = next((n for n in calls if _matches(r"tridiag|solve_banded", _name(n.func))), None)
    if implicit and tri and implicit.lineno < tri.lineno:
        claim = _claim(rows, r"交替方向隐式|\bADI\b", r"顺序分裂|一阶分裂|顺序隐式|尚未采用|未采用")
        if claim:
            yield _finding("implicit_splitting", claim, "发现全隐式步后继续求解三对角方程。需复核交替方向与顺序分裂的具体格式。",
                           "列出两个方向的离散更新和时间步，区分端面效应、网格误差与分裂误差。",
                           loc(implicit), loc(tri), severity="warning")
    lp = next((n for n in calls if _name(n.func) == "linprog"), None)
    if lp:
        claim = _claim(rows, r"唯一最优|unique optimum", r"不能推出|不能保证|未证明|可能不|不一定|不确保|并不保证|未必",
                       also=_LP)
        claim = claim or _claim(rows, r"严格凸性|strictly convex",
                       r"不能推出|不能保证|未证明|可能不|不一定|不确保|并不保证|未必", also=_LP)
        if claim:
            yield _finding("lp_uniqueness", claim, "代码调用线性规划求解器，获得最优解未必能证明唯一性。",
                           "给出唯一性证明或在固定最优目标下分别求关键变量上下界，若存在多解则相应收窄表述。",
                           loc(lp), severity="warning")


def _scope_checks(nodes, scope, rows, loc):
    calls = [n for n in nodes if isinstance(n, ast.Call)]
    local_run = next((n for n in calls if _matches(r"(?:local|mock|fake).*(?:sim|server|client)|"
                         r"(?:sim|server).*local", _name(n.func))), None)
    if local_run:
        formal = _claim(rows, r"正式(?:匿名)?测试|官方(?:平台)?测试|official (?:test|evaluation)",
                        r"本地|替代|自建|非官方|模拟|不能|尚未|未完成|截止|已关闭|local|mock|unofficial|不可用")
        if formal:
            disclosure = _claim(rows, r"本地.{0,35}仿真|自建.{0,30}模拟|local (?:simulation|server)")
            yield _finding("official_test_scope", formal,
                           "代码包含本地模拟器。即使正文另有说明，孤立的正式测试标签仍需核实来源。",
                           "逐表标明本地复现或官方测试。正式成绩单独附可核验的官方回执，缺失时不得宣称通过。",
                           loc(local_run), *([disclosure] if disclosure else []), severity="warning",
                           local_disclosed=bool(disclosure))
    grid = next((n for n in calls if _name(n.func) in {"arange", "linspace", "meshgrid", "product"}), None)
    if grid and _matches(r"verify.*grid|grid.*(?:check|test)|coverage|blind|cover|certif|exhaustive|enumerat", scope):
        proof = _claim(rows, r"穷举证明|全盘零盲区形式化验证|网格(?:计算|检验|验证|枚举)?(?:严格)?证明|"
                             r"grid (?:search )?proves",
                       r"不能|不足|仅限|不代表|未覆盖|未给出|离散域内|不构成|界限|Lipschitz|利普希茨",
                       also=r"任意(?:位置|方向|点)|连续(?:全域|覆盖|区域|空间)|全域|continuous (?:coverage|domain)")
        if proof and _claim(rows, r"步长|网格|grid (?:size|spacing)"):
            yield _finding("grid_extrapolation", proof,
                           "发现网格抽样与连续域全称主张，有限状态无失败本身无法排除网格间反例。",
                           "补充连续域误差上界或解析证明，否则仅报告网格分辨率及离散验证结果。",
                           loc(grid), severity="warning")


def _read_program(source, path, rows, result):
    tree = ast.parse(source, filename=path)
    lines = source.splitlines()

    def loc(node):
        return Location(path, node.lineno, lines[node.lineno - 1])

    functions = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assignments = {key: expr for key, expr, _ in _assigns(ast.walk(tree))}
    for scope, fn in [("", tree), *functions.items()]:
        nodes = sorted(_block(fn), key=lambda n: getattr(n, "lineno", 0))
        for node in nodes:
            if isinstance(node, ast.Call) and _matches(r"monte_?carlo|mc_robustness|sobol", _name(node.func)):
                yield from _mc_findings(node, functions, assignments, rows, loc, result)
        yield from _forecast(nodes, rows, loc)
        yield from _numerical(nodes, scope, rows, loc)
        yield from _scope_checks(nodes, scope, rows, loc)


def _finite(x):
    return type(x) in (float, int) and math.isfinite(x)


TRACE_FILE = "results/science_trace.json"


def guide():
    """Optional records generated alongside a solver run. Times are monotone numeric ticks."""
    return {"path": TRACE_FILE, "example": {
        "decisions": [{"run_id": "rolling", "decision_at": 12, "latest_available_at": 11,
                       "feature_available_at":{"load":10,"price":11}}],
        "trajectories": [{"run_id": "rollout", "expected_steps": 2,
                          "steps": [{"step": 0, "start": 20, "end": 21},
                                    {"step": 1, "start": 21, "end": 19}]}]},
        "notes": ["严格因果结论须有逐时点记录或已复算的时序验证，完整周期蒙特卡洛须逐次提供连续轨迹。"
                  "用 run_id 和可选 case_id 区分每条轨迹。多问用 subproblem（如 q2）标明适用题号。请保留失败案例。",
                  "时间采用同一数值单位。latest_available_at 填写全部输入实际可获得的最迟时刻，不能用预报目标时刻替代。",
                  "连续轨迹按步号从 0 记录同一状态量的首末值。报告完整时域须给出全部步数。"
                  "此文件供复算，不能替代原始输入、程序与执行日志。"]}


def _trace_checks(data):
    if not isinstance(data, dict) or not (data.get("decisions") or data.get("trajectories")):
        raise ValueError(f"{TRACE_FILE} 需要非空 decisions 或 trajectories 数组")
    for section in ("decisions", "trajectories"):
        observed = set()
        records = data.get(section, [])
        if not isinstance(records, list):
            raise ValueError(f"{TRACE_FILE} 的 {section} 应为数组")
        for i, record in enumerate(records):
            if not isinstance(record, dict) or not isinstance(record.get("run_id"), str) or not record["run_id"].strip():
                raise ValueError(f"{section}[{i}] 缺少 run_id")
            ref = Location(TRACE_FILE, 1, f"{section}[{i}] {record['run_id']}")
            if "subproblem" in record and not re.fullmatch(r"q[1-9][0-9]*", str(record["subproblem"])):
                raise ValueError(f"{ref.text} subproblem 需要题号（如 q1）。")
            if section == "decisions":
                decision = record.get("decision_at")
                available = record.get("latest_available_at")
                if not (_finite(decision) and _finite(available)):
                    raise ValueError(f"{ref.text} 需要可比的数值时间")
                times = record.get("feature_available_at", {})
                if not isinstance(times, dict) or not all(_finite(t) for t in times.values()):
                    raise ValueError(f"{ref.text} feature_available_at 需要数值时刻。")
                if times and max(times.values()) > available:
                    yield _finding("availability_mismatch", ref, "登记的最晚可用时刻早于具体特征的发布时间。",
                                   "用各变量发布时间的最大值填写 latest_available_at。")
                    available = max(times.values())
                if available > decision:
                    yield _finding("future_input", ref, f"决策时刻 {decision} 使用了时刻 {available} 才可用的输入。",
                                   "按数据可获得时间重建历史窗口并重跑。")
                continue
            case_id = record.get("case_id", "")
            if not isinstance(case_id,str) or ("case_id" in record and not case_id.strip()):
                raise ValueError(f"{ref.text} case_id 应为非空字符串。")
            key = (record["run_id"].strip(), case_id.strip())
            if key in observed:
                raise ValueError(f"{ref.text} 轨迹编号重复或无效，多个情景请提供不同 case_id。")
            observed.add(key)
            count, steps = record.get("expected_steps"), record.get("steps")
            if type(count) is not int or count < 1 or not isinstance(steps, list):
                raise ValueError(f"{ref.text} 需要正整数 expected_steps 和 steps 数组")
            if len(steps) != count:
                yield _finding("incomplete_trajectory", ref, f"轨迹应有 {count} 步，实际 {len(steps)} 步。",
                               "补全轨迹或按实际覆盖范围报告。")
            for j, step in enumerate(steps):
                if not isinstance(step, dict) or not all(_finite(step.get(k)) for k in ("start", "end")):
                    raise ValueError(f"{ref.text}.steps[{j}] 缺少有效首末状态")
                if type(step.get("step")) is not int or step["step"] != j:
                    raise ValueError(f"{ref.text}.steps[{j}] 步号不连续")
                if j and not math.isclose(steps[j-1]["end"], step["start"], rel_tol=1e-8, abs_tol=1e-9):
                    yield _finding("state_discontinuity", ref, f"第 {j-1} 步末态与第 {j} 步初态不符。",
                                   "检查重置和跨期状态传递，将独立情景拆为独立轨迹。", step=j)
                    break


_DISCLOSURE = (r"不具备|不能|尚未|未完成|缺失|缺少|无法|并非|不代表|未能|未做|未采用|不适用|未进行|"
               r"假设|拟开展|计划进行|待复核|需(?:另行)?验证|若能|题目要求|not (?:yet|performed)|unavailable")
_TRIALS = r"(?<![\d.])([1-9]\d{0,7})\s*(?:次|组|个样本|样本|runs?\b|trials?\b|samples?\b)"
_LP = r"线性规划|(?<![A-Za-z])LP(?![A-Za-z])|linear program"
_RATE = r"全清(?:可行|成功)?率|任务成功率|任务通过率|mission success"
_LIMIT = r"不能推出|不能保证|未证明|可能不|不一定|不确保|并不保证|未必|不构成|不足以|未给出|不等于"
_CAUSAL = r"(?:完美|严格|完全|纯)因果(?:反事实|预测|预报|仿真|调度|策略|控制)|strictly causal (?:prediction|forecast|simulation)"
_OFFICIAL = r"(?:正式|官方)(?:平台|匿名)?测试(?:成绩|结果|成功率|通过率|清除率|耗时|得分)|official (?:test|evaluation) (?:score|results)"


def _current_verification(ws):
    from . import evidence
    records = evidence._store(ws)
    ids = [key for key,row in records.items() if row["kind"] == "verification"]
    stale = set(evidence._audit(ws, records, ids, [])["stale"])
    return {key:records[key] for key in ids if key not in stale}


def _subject(sentence):
    numbers = {"一":"1","二":"2","三":"3","四":"4","五":"5","六":"6","七":"7","八":"8","九":"9"}
    tags = set(re.findall(r"(?:第(?=[\d一二三四五六七八九]+\s*问)|问题\s*|(?<![a-z])q)(\d+|[一二三四五六七八九])",sentence,re.I))
    subjects = {"q"+numbers.get(n,n) for n in tags}
    return next(iter(subjects)) if len(subjects)==1 else None


def _trials(claim):
    # Match the number next to Monte Carlo, not a Sobol budget elsewhere in the sentence.
    text = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", claim.text)
    anchor = re.search(_MONTE_CARLO,text,re.I)
    options = list(re.finditer(_TRIALS,text,re.I))
    if not options:
        return None
    match = min(options,key=lambda m:min(abs(m.end()-anchor.start()),abs(m.start()-anchor.end()))) if anchor else options[0]
    return int(match[1])


def _reported_rate(claim, rate):
    anchor = re.search(_RATE + r"|测试(?:成功|通过)率", claim.text, re.I)
    matches = list(re.finditer(r"(\d+(?:\.\d+)?)\s*%", claim.text))
    if not matches:
        return False
    value = min(matches,key=lambda m:min(abs(m.end()-anchor.start()),abs(m.start()-anchor.end()))) if anchor else matches[0]
    s = value[1]
    return abs(float(s) - rate * 100) <= 0.5 * 10 ** (-len(s.partition(".")[2])) + 1e-8


def _scope_evidence(ws, rows, trace, answers):
    """Enforce evidence for explicit empirical claims. This never asserts falsification."""
    from .execution_checks import _simulation_audit

    episodes = trace.get("trajectories", [])
    complete = [trial for trial in episodes if len(trial["steps"]) == trial["expected_steps"] >= 2]
    verified = None
    seen = set()
    for row in rows:
        # Limit each obligation to a single assertion. Disclosing one proxy
        # elsewhere must not excuse a different claim of an actual experiment.
        for sentence in re.split(r"[。；;！？]|\.\s+", row.text):
            if _matches(_DISCLOSURE, sentence):
                continue
            part = [Location(row.path, row.line, sentence)]
            annual = _claim(part, _FULL, _BOUND + r"|代表日|抽样日|近似|外推|representative|extrapolat", also=_MC)
            causal = _claim(part, _CAUSAL, r"使用未来|真值|理想化|合成情景|oracle|upper bound")
            official = _claim(part, _OFFICIAL, r"替代|本地|模拟|非官方|local|mock|unofficial")
            mission = _claim(part, _RATE, _BOUND, also=_MC)
            optimum = _claim(part, r"唯一最优|最优解唯一|全局最优|unique optimum|globally optimal",_LIMIT,also=_LP)
            grid = _claim(part, r"(?:有限)?网格(?:搜索|计算|检验|验证|枚举|穷举|抽样)?(?:即可|严格)?证明",
                          _LIMIT + r"|解析|区间界|上界|下界|误差界|Lipschitz|利普希茨",
                          also=r"任意(?:位置|点)|连续(?:全域|覆盖|区域|空间)|全域|零盲区")
            if not (annual or causal or official or mission or optimum or grid):
                continue
            if (official or causal or mission or optimum or grid) and verified is None:
                verified = _current_verification(ws)
            subject = _subject(sentence)
            info = [v["details"] for v in (verified or {}).values()
                    if not subject or v["details"]["subproblem"]==subject]
            if annual and "period" not in seen:
                count = sum(not subject or trial.get("subproblem",subject)==subject for trial in complete)
                expected = _trials(annual) or 1
                if count < expected:
                    seen.add("period")
                    yield _finding("trajectory_proof_missing", annual,
                        f"完整时域仿真至少需 {expected} 条连续轨迹，实际可核对 {count} 条。",
                        f"在 {TRACE_FILE} 登记每次仿真的起止状态和完整步数，或按实际抽样与外推范围改写。")
            decisions = any(not subject or d.get("subproblem",subject)==subject for d in trace.get("decisions",[]))
            if causal and "time" not in seen and not decisions and not any(
                    v["kind"] in ("temporal_holdout", "paired_forecast") for v in info):
                seen.add("time")
                yield _finding("decision_proof_missing", causal, "严格因果实验缺少决策时间与输入可用时点记录。",
                               f"登记 temporal_holdout、paired_forecast 或 {TRACE_FILE} 中的决策记录，无法核对时说明合成条件。")
            if official and "official" not in seen:
                mode = answers.get("simulation_mode") if answers.get("simulation_mode") in ("official", "official_live") else "archived"
                review = _simulation_audit(ws, dict(answers, simulation_mode=mode), verified)
                rate_claim = "%" in official.text and _matches(r"测试(?:成功|通过)率", official.text)
                matched = any(v["kind"]=="simulation" and v["source"]=="official" and
                    v["subproblem"] in review["verified"] and (not rate_claim or
                    _reported_rate(official,v["success_rate"])) for v in info)
                if not matched or review["findings"]:
                    seen.add("official")
                    yield _finding("official_proof_missing", official, "正式成绩缺少可复核的正式测试记录。",
                                   "用 verify 关联原始日志并核实平台回执。如只是本地测试，请在该处明确注明。")
            if mission and "%" in mission.text and "mission" not in seen:
                trials = _trials(mission)
                if not any(v["kind"] in ("simulation","mission_replay") and v["source"]!="surrogate" and
                           (not trials or v["n"]==trials) and
                           _reported_rate(mission, v["success_rate"]) for v in info):
                    seen.add("mission")
                    yield _finding("mission_proof_missing", mission, "任务成功率缺少样本数及成功比例一致的逐案试验记录。",
                                   "用 verify 登记 simulation 的全部成功和失败场景。代理判定应限定为代理模型结果。")
            if optimum and "optimum" not in seen:
                # Without an unambiguous mapping, a different feasible solution may belong to another model.
                opts = [v for v in info if v["kind"]=="optimization"]
                unique = _matches(r"唯一|unique",optimum.text)
                if len(opts)==1 and (opts[0].get("strictly_better") or (unique and opts[0].get("equally_good"))):
                    seen.add("optimum")
                    yield _finding("optimality_counterexample", optimum,
                        "同一组约束下已复算出更优解或与唯一性主张冲突的等价解。请核实结论对应的模型与数值容差。",
                        "报告目标值和差距。确定是否还需另列打破平局的准则，无法证明时收窄结论。",
                        objective=opts[0]["objective"],alternative=opts[0]["alternative_objective"])
            if grid and "grid" not in seen and not any(v["kind"]=="rectangle_coverage" for v in info):
                seen.add("grid")
                yield _finding("continuum_proof_missing", grid,
                    "有限网格点验证不足以证明连续区域无盲区。未找到配套的连续覆盖证书。",
                    "矩形与静态圆盘可用 rectangle_coverage 复算。其他问题请说明解析论证与误差界，或仅报告离散验证范围。")
            if len(seen)==6:
                return


def _research_scope(ws, rows, answers):
    """Conservative review of explicit extrapolation from registered scopes."""
    from . import inquiry, evidence
    files = evidence._Files(ws)
    if not files.path(inquiry.PLAN).is_file():
        return
    design = files.json(inquiry.PLAN)
    if not isinstance(design,dict):
        return
    for q,row in design.items():
        if not inquiry.adaptive(answers,q) or not isinstance(row,dict):
            continue
        relevant = [r for r in rows if _subject(r.text)==q or (len(design)==1 and not _subject(r.text))]
        cues = []
        if row.get("scope") in ("sample","local","scenario"):
            cues.append(("scope_extrapolation",
                         r"普遍适用|可直接推广到所有|适用于全部地区|guaranteed for all|generalizes to all",
                         "研究范围未覆盖所宣称的总体。"))
        if row.get("inference")!="causal":
            cues.append(("unsupported_causal",
                         r"证明.{0,12}因果|证实.{0,16}导致|causality (?:is )?proven|establish(?:es|ed)? causality|proves? a causal effect",
                         "描述或预测不能直接给出因果识别。"))
        if row.get("scope")=="scenario":
            cues.append(("scenario_probability",
                         r"实际成功概率为|真实发生概率为|real.world probability (?:is|of)|observed success probability",
                         "人为抽样频率不能直接报告为真实概率。"))
        if any(isinstance(v,dict) and v.get("relation")=="replacement" for v in (row.get("upstream") or {}).values()):
            cues.append(("model_discontinuity",
                         r"直接复用原模型|沿用原分类器|unchanged (?:model|classifier)|same trained (?:model|classifier)",
                         "设计记录为替代模型，不能宣称原模型已获外部验证。"))
        for code,pattern,message in cues:
            claim = _claim(relevant,pattern,r"不代表|不能|未能|没有|尚未|并非|no evidence|does not|cannot|not established")
            if claim:
                yield _finding(code,claim,message,"限定结论并核对该问证据、适用范围和反例。",subproblem=q)


def audit(ws: Path, *, require_proof=False, answers=None, manuscript_expected=True) -> dict[str, Any]:
    """Read only the selected manuscript, user programs and experiment records."""
    from .execution_checks import _files
    files = Inputs(Path(ws).resolve())
    findings = []
    rows = []
    programs = []
    try:
        rows = files.claims() if manuscript_expected else []
        result = {}
        sensitivity = "results/sensitivity.json"
        if files.path(sensitivity).is_file():
            obj = json.loads(files.read(sensitivity))
            if isinstance(obj, dict):
                mc = obj.get("mc") or obj.get("mc_robustness")
                if isinstance(mc, dict):
                    result = mc
        trace = {}
        if files.path(TRACE_FILE).is_file():
            from .evidence import _loads
            trace = _loads(files.read(TRACE_FILE))
            findings.extend(_trace_checks(trace))
        if rows and require_proof:
            from . import design
            findings.extend(_scope_evidence(files.ws, rows, trace, answers or {}))
            findings.extend(design.claim_checks(files.ws, rows, answers or {}))
            findings.extend(_research_scope(files.ws, rows, answers or {}))
        if rows:
            programs = _files(files.ws, "code", (".py",))
            reported = set()
            for path in programs:
                source = files.read(path)
                try:
                    for item in _read_program(source, path, rows, result):
                        key = (item["code"], item["path"], item["line"])
                        if key not in reported:
                            findings.append(item)
                            reported.add(key)
                except SyntaxError as exc:
                    findings.append(_finding("program_parse", Location(path, exc.lineno or 1, ""),
                                             "程序无法解析，相关实验尚未核实。",
                                             "检查语法及 Python 版本后重新核对。", severity="warning"))
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        findings.append(_finding("science_scan_incomplete", Location(files.read_files[-1] if files.read_files else ".", 1, ""),
                                 f"科学审计无法完整读取输入。{exc}", "核对工作区文件、格式和路径后再检查。"))
    return {"ok": not any(f["severity"] == "error" for f in findings), "findings": findings,
            "inputs": list(dict.fromkeys(files.read_files)), "programs": len(programs),
            "manuscript_lines": len(rows)}
