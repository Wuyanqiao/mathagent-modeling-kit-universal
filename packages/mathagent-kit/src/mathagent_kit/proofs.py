"""Small exact certificate checker. No evaluation of user code or numerical tolerances."""
from __future__ import annotations

import ast
from fractions import Fraction
from itertools import islice, product
from keyword import iskeyword
import re

_KIND = "proof_certificate"
_UNKNOWN_SCOPE = "仅核验所提交的数学命题。题意、建模假设及论文中的对应关系仍需独立复核。"


def example():
    return dict(kind=_KIND, method="identity", variables=["x", "d"],
                lhs="(x+d)**2-x**2", rhs="2*x*d+d**2")


def guide():
    return {
        "examples": {
            "identity": example(),
            "sos": dict(kind=_KIND, method="sos", variables=["x", "y"],
                        bounds={"x": [0, 1]}, lhs="x+y**2-2*x*y", rhs="0",
                        terms=[{"square": "x-y"}, {"square": "1", "factors": ["x:lo", "x:hi"]}]),
            "strict": dict(kind=_KIND, method="sos", variables=["x", "y"], relation=">",
                           lhs="x**2+2*x*y+2*y**2", rhs="-1/3"),
            "margin_bound": dict(kind=_KIND, method="margin_bound", x=[[-1],[1]], y=[-1,1],
                      linear="1/2",squared="1/2",weights=["3/4"],bias=0,
                      alpha=["3/4","3/4"],lower="7/8",upper="7/8"),
            "feedback_band": dict(kind=_KIND, method="feedback_band", branch="nonzero",
                     lower=dict(matrix=[[0,0],["1/2",0]],injection=[1,0],weights=[0,3],capacity=10),
                     upper=dict(matrix=[[0,0],["2/3",0]],injection=[1,0],weights=[0,4],capacity=12)),
            "scalar_map": dict(kind=_KIND,method="scalar_map",variable="z",
                               update="z-z**3",fixed=0,claim="attracting"),
            "lattice_optimum": dict(kind=_KIND, method="lattice_optimum", variables=["x","y"],
                  sense="min", objective="3*x**2-3*x+y**2", nonnegative=["5-x-y"],x=[1,0],value=0),
            "polynomial_optimum": dict(kind=_KIND, method="polynomial_optimum",
                  variables=["x","y"], sense="min", objective="x**2+y**2",
                  nonnegative=["x+y-4"], weights=[4], x=[2,2], value=8),
            "lp_optimality": dict(kind=_KIND, method="lp_optimality",
                                  A=[[2, 1], [1, 2]], b=[4, 5], c=[3, 3], x=[1, 2], y=[1, 1]),
            "lp_unbounded": dict(kind=_KIND, method="lp_unbounded",
                                 A=[[1,-1]], b=[1], c=[0,1], x=[0,0], direction=[0,1]),
            "lp_infeasible": dict(kind=_KIND, method="lp_infeasible",
                                  A=[[2], [-1]], b=[1, -1], y=["1/2", 1]),
        },
        "guide": [
            "先把论文命题写成可复核的量词、定义域与结论。只对提交的式子或矩阵作精确推断，不由此声称模型正确。",
            "系数使用整数或字符串分数，如 1/3。表达式支持变量、整数、括号、+ - *、除以非零整数、**0 到 **16。"
            "至多 8 个变量，单式至多 1024 字符，展开总次数至多 24，每步至多 512 项。超限请拆分引理。",
            "identity 证明全体实数上的 lhs = rhs。sos 默认 lhs >= rhs，relation 亦可填 >。"
            "bounds 声明闭区间，未列变量为任意实数。probes 可给出最多 16 组完整变量赋值用于寻找反例。",
            "sos 未给 terms 时尝试对二次式精确配方或检查非负偶次单项式。"
            "给出 terms 时精确验证 lhs-rhs = margin + Σ weight * square**2 * Π factors。"
            "weight 默认 1，margin 默认 0，均非负。严格不等式的显式证书须给正 margin。"
            "x:lo 表示 x 减下界，x:hi 表示上界减 x。",
            "lp_optimality 仅核验连续线性规划 max cᵀx, Ax≤b, x≥0。须给原始解 x 和对偶解 y。"
            "lp_infeasible 用 y≥0, Aᵀy≥0, bᵀy<0 排除所有可行 x。规模上限为 64×64。",
            "lp_unbounded 对同一形式须给一个可行基点 x 和 direction，使沿此方向一直可行且目标严格增长。",
            "margin_bound 核对线性分类训练目标 min ‖w‖²+Σ(linear·s+squared·s²)，"
            "s=max(0,1−y·(wx+b))。提供原始点、对偶 α 与所称上下界，界相等才证明最优。未证泛化。",
            "feedback_band 证明非负离散映射 Ax+b(wᵀx)/(1+wᵀx/K) 在给定逐项有理数上下界内，"
            "恒存在唯一非零非负不动点且局部渐近稳定（nonzero），或只有零不动点且局部渐近稳定（zero）。"
            "需先验证实际转移函数与界的包含关系，未证明长期策略最优。",
            "scalar_map 核对一维实多项式迭代在有理不动点附近的两侧局部性质。"
            "claim 取 attracting（局部渐近稳定）、neutral（稳定但不吸引）或 unstable（不稳定）。"
            "导数为 −1 时检查两步迭代，展开过大请分解证明。",
            "polynomial_optimum 核实连续实变量目标的全局最优值及取值点。"
            "把条件写成 nonnegative 列表各式 ≥ 0 和 zero 列表各式 = 0。最小化取 f−value，最大化取 value−f。"
            "按顺序扣除非负常数 weights 乘非负条件、多项式 multiples 乘等式。"
            "terms 可另扣除加权平方乘非负条件的积，factors 是从 0 起的条件下标。余式自动配方。"
            "未证时用 directions 和坐标方向寻找能严格改善的一段可行线段。",
            "lattice_optimum 对全部变量要求整数，输入同上。二次余式可自动扣除整数差 t 的非负项 |g| t(t+sign(g))，"
            "其中 g 为报告点偏导。未证时只以可行整数点反驳，不能用连续松弛或非整数步作反例。",
            "只有 proved 可作为相应命题的证明。counterexample 提供反例，inconclusive 需补证或缩小结论，"
            "invalid 需修正输入。有限探测未发现反例不能提升结论等级。",
        ],
    }


def _limit_input(p):
    # Bound work before parsing expressions or allocating a matrix.
    stack, count, size = [(p, 0)], 0, 0
    while stack:
        v, depth = stack.pop()
        count += 1
        if count > 5000 or size > 65536 or depth > 6:
            raise ValueError("证明输入过大或嵌套过深，请拆分。")
        if type(v) in (list, dict):
            if len(v) > 128:
                raise ValueError("单组数据项过多。")
            if type(v) is dict:
                if any(type(k) is not str or len(k) > 64 for k in v):
                    raise ValueError("字段名不合法。")
                v = v.values()
            stack.extend((x, depth+1) for x in v)
        elif type(v) is str and len(v) <= 1024:
            size += len(v)
        elif type(v) is not int or v.bit_length() > 256:
            raise ValueError("仅接受有界整数或短字符串。小数请改用精确分数，如 1/10。")


def _fields(p, allowed):
    if type(p) is not dict or p.keys() - set(allowed.split()):
        raise ValueError(f"存在未知字段。允许字段为 {allowed}。")


def _q(v):
    if type(v) is int or (type(v) is str and re.fullmatch(r"-?[0-9]{1,64}(/[1-9][0-9]{0,63})?", v)):
        return Fraction(v)
    raise ValueError("请用整数或精确分数字符串，如 -2/3，分母须为正。")


def _bounded(v):
    if max(v.numerator.bit_length(), v.denominator.bit_length()) > 2048:
        raise ValueError("运算中间分数过大，请缩放系数或拆分。")
    return v


def _result(status, reason, **data):
    return dict(status=status, reason=reason, **data)


class _Ring:
    """Sparse rational polynomials. Each exponent tuple follows the declared variable order."""

    def __init__(self, names):
        if (type(names) is not list or not 1 <= len(names) <= 8
                or not all(type(s) is str and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,31}", s)
                           and not iskeyword(s) for s in names) or len(set(names)) != len(names)):
            raise ValueError("声明 1 至 8 个不同的变量名，以英文字母开头。")
        self.names = names
        self.one = (0,) * len(names)
        self.units = [tuple(int(i == j) for i in range(len(names))) for j in range(len(names))]
        self.budget = 100_000

    def _put(self, out, key, val):
        self.budget -= 1
        if self.budget < 0 or sum(key) > 24:
            raise ValueError("展开次数或运算量超过限制，请拆分引理。")
        v = _bounded(out.get(key, 0) + val)
        if v:
            out[key] = v
        else:
            out.pop(key, None)
        if len(out) > 512:
            raise ValueError("多项式展开超过 512 项。")

    def const(self, v):
        return {self.one: _bounded(Fraction(v))} if v else {}

    def add(self, a, b, sign=1):
        out = a.copy()
        for key, value in b.items():
            self._put(out, key, value * sign)
        return out

    def mul(self, a, b):
        out = {}
        for i, u in a.items():
            for j, v in b.items():
                self._put(out, tuple(x+y for x, y in zip(i, j)), u*v)
        return out

    def parse(self, expr):
        if type(expr) is int:
            return self.const(expr)
        if (type(expr) is not str or not re.fullmatch(r"[a-zA-Z0-9_()+*/ -]+", expr)
                or re.search(r"[0-9]{80}", expr)):
            raise ValueError("表达式仅允许已声明变量、整数与有理多项式运算。")
        try:
            tree = ast.parse(expr.strip(), mode="eval")
        except (SyntaxError, RecursionError):
            raise ValueError("请检查多项式语法和嵌套层数。") from None

        def integer(node):
            return isinstance(node, ast.Constant) and type(node.value) is int and node.value.bit_length() <= 256

        def visit(node, depth=0):
            if depth > 40:
                raise ValueError("表达式嵌套过深。")
            if integer(node):
                return self.const(node.value)
            if isinstance(node, ast.Name) and node.id in self.names:
                return {self.units[self.names.index(node.id)]: Fraction(1)}
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                return self.add({}, visit(node.operand, depth+1), -1 if isinstance(node.op, ast.USub) else 1)
            if isinstance(node, ast.BinOp):
                a = visit(node.left, depth+1)
                op, right = node.op, node.right
                if isinstance(op, ast.Pow) and integer(right) and 0 <= right.value <= 16:
                    out = self.const(1)
                    for _ in range(right.value):
                        out = self.mul(out, a)
                    return out
                if isinstance(op, ast.Div) and integer(right) and right.value:
                    return self.mul(a, self.const(Fraction(1, right.value)))
                if isinstance(op, ast.Mult):
                    return self.mul(a, visit(right, depth+1))
                if isinstance(op, (ast.Add, ast.Sub)):
                    return self.add(a, visit(right, depth+1), -1 if isinstance(op, ast.Sub) else 1)
            raise ValueError("请检查变量名、运算符、非零整数分母和 0 至 16 的整数幂。")

        return visit(tree.body)

    def substitute(self, p, i, value):
        out = {}
        for key, coeff in p.items():
            k = key[:i] + (0,) + key[i+1:]
            self._put(out, k, coeff * value**key[i])
        return out

    def witness(self, point, delta):
        return _result("counterexample", "该点不满足原命题。", lhs_minus_rhs=str(delta),
                       witness={k: str(v) for k, v in zip(self.names, point)})

    def identity(self, p):
        if not p:
            return _result("proved", "两侧展开后的各单项式系数逐项相等。")
        point = []
        for i in range(len(self.names)):
            # A nonzero polynomial of degree d in x_i cannot specialize to the zero
            # polynomial at d+1 distinct rationals. Keep one nonzero specialization.
            for v in range(max(key[i] for key in p) + 1):
                q = self.substitute(p, i, Fraction(v))
                if q:
                    p = q
                    point.append(v)
                    break
        return self.witness(point, p[self.one])

    def squares(self, p):
        """Return a certified lower bound and a decomposition, or None. No pivot tolerance."""
        if all(c > 0 and all(k % 2 == 0 for k in key) for key, c in p.items() if key != self.one):
            return p.get(self.one, 0), {"method": "even_monomials"}
        if any(sum(key) > 2 for key in p):
            return None
        steps = []
        for i, unit in enumerate(self.units):
            # p = a x_i² + b(other) x_i + c. Remove a (x_i + b/(2a))² exactly.
            a = p.get(tuple(2*k for k in unit), 0)
            if a < 0 or (not a and any(key[i] for key in p)):
                return None
            if not a:
                continue
            root = {unit: Fraction(1)}
            for key, value in p.items():
                if key[i] == 1:
                    rest = key[:i] + (0,) + key[i+1:]
                    root[rest] = _bounded(value / (2*a))
            p = self.add(p, self.mul(root, root), -a)
            steps.append(dict(weight=str(a), constant=str(root.get(self.one, 0)),
                              linear={k: str(root[u]) for k, u in zip(self.names, self.units) if u in root}))
        if p.keys() - {self.one}:
            return None
        return p.get(self.one, 0), {"method": "complete_squares", "squares": steps}

    def _box(self, bounds, probes):
        if type(bounds) is not dict or bounds.keys() - set(self.names):
            raise ValueError("bounds 只能约束已声明的变量。")
        box = {}
        for name, pair in bounds.items():
            if type(pair) is not list or len(pair) != 2 or _q(pair[0]) >= _q(pair[1]):
                raise ValueError("请给出严格递增的区间端点。")
            box[name] = tuple(map(_q, pair))
        if type(probes) is not list or len(probes) > 16:
            raise ValueError("至多提供 16 组反例探测点。")
        points = []
        for probe in probes:
            if type(probe) is not dict or set(probe) != set(self.names):
                raise ValueError("每个探测点须给全变量赋值。")
            if any(not lo <= _q(probe[k]) <= hi for k, (lo, hi) in box.items()):
                raise ValueError("探测点超出声明区间。")
            points.append([_q(probe[k]) for k in self.names])
        return box, points

    def _explicit_sos(self, terms, margin, box):
        if type(terms) is not list or not 1 <= len(terms) <= 32:
            raise ValueError("显式证书须有 1 至 32 项。")
        total = self.const(margin)
        for term in terms:
            _fields(term, "weight square factors")
            weight = _q(term.get("weight", 1))
            factors = term.get("factors", [])
            if weight < 0 or type(factors) is not list or len(factors) > 16:
                raise ValueError("每项权重须非负，区间因子至多 16 个。")
            root = self.parse(term["square"])
            item = self.mul(root, root)
            for factor in factors:
                if type(factor) is not str:
                    raise ValueError("区间因子须为 x:lo 或 x:hi。")
                name, _, end = factor.partition(":")
                if name not in box or end not in ("lo", "hi"):
                    raise ValueError("区间因子须为已声明边界的 x:lo 或 x:hi。")
                lo, hi = box[name]
                var = {self.units[self.names.index(name)]: Fraction(1)}
                mul = self.add(var, self.const(lo), -1) if end == "lo" else self.add(self.const(hi), var, -1)
                item = self.mul(item, mul)
            total = self.add(total, item, weight)
        return total

    def sos(self, p, diff):
        relation = p.get("relation", ">=")
        if relation not in (">=", ">"):
            raise ValueError("sos 只接受 >= 或 >。")
        box, points = self._box(p.get("bounds", {}), p.get("probes", []))
        if "terms" in p:
            margin = _q(p.get("margin", 0))
            if margin < 0:
                raise ValueError("margin 须非负。")
            total = self._explicit_sos(p["terms"], margin, box)
            if total != diff:
                reason = "平方和展开与 lhs-rhs 不相等。请核对系数、符号和区间因子。"
            elif relation == ">" and not margin:
                reason = "已证非负，严格为正仍需正下界或单独排除等号。"
            else:
                return _result("proved", "精确展开与非负加权平方和一致，所有区间因子在声明域内非负。",
                               lower_bound=str(margin), terms=len(p["terms"]))
        else:
            if "margin" in p:
                raise ValueError("margin 只用于显式 terms 证书。")
            decomposition = self.squares(diff)
            if decomposition:
                margin, steps = decomposition
                if margin > 0 or (margin == 0 and relation == ">="):
                    return _result("proved", "精确分解为非负平方项与常数下界。", lower_bound=str(margin),
                                   decomposition=steps)
            reason = "自动配方不足以证明。请补充显式平方和证书，或改用其他证明。"
        # Search only for refutations, never for a successful proof.
        axes = []
        for name in self.names:
            if name in box:
                lo, hi = box[name]
                axes.append([lo, hi, (lo+hi)/2, (lo*3+hi)/4, (lo+hi*3)/4])
            else:
                axes.append(list(map(Fraction, [0, 1, -1, 2, -2])))
        points.extend(zip(*axes))
        points.extend(islice(product(*axes), 48))
        for point in points:
            value = diff
            for i, v in enumerate(point):
                value = self.substitute(value, i, v)
            d = value.get(self.one, 0)
            if d < 0 or (not d and relation == ">"):
                return self.witness(point, d)
        return _result("inconclusive", reason + " 有限探测未发现反例。")


def _lp(p):
    def vec(row, n=None):
        if type(row) is not list or not 1 <= len(row) <= 64 or (n is not None and len(row) != n):
            raise ValueError("请核对矩阵和向量形状，各维度应在 1 到 64 之间。")
        return list(map(_q, row))

    def dot(row, v):
        return _bounded(sum(a*b for a, b in zip(row, v, strict=True)))

    infeasible = p["method"] == "lp_infeasible"
    ray = p["method"] == "lp_unbounded"
    _fields(p, "kind method A b c x direction" if ray else "kind method A b y" if infeasible else "kind method A b c x y")
    b = vec(p["b"])
    rows = p["A"]
    if type(rows) is not list or len(rows) != len(b):
        raise ValueError("A 的行数须等于 b 的长度。")
    n = len(vec(rows[0]))
    A = [vec(row, n) for row in rows]
    if ray:
        x, c, h = (vec(p[v],n) for v in ("x","c","direction"))
        slack = [_bounded(v-dot(row,x)) for row,v in zip(A,b)]
        rates = [dot(row,h) for row in A]
        growth = dot(c,h)
        detail = dict(b_minus_Ax=list(map(str,slack)),Ad=list(map(str,rates)),growth=str(growth))
        if min(x+slack+h)<0 or max(rates)>0 or growth<=0:
            return _result("inconclusive","基点可行、方向非负、约束左侧不增和目标严格递增必须同时成立。",**detail)
        return _result("proved","对一切 t≥0，x+t·direction 可行，且目标沿该射线无界增大。",**detail)
    y = vec(p["y"], len(b))
    aty = [dot(col, y) for col in zip(*A)]
    upper = dot(b, y)
    if infeasible:
        if min(y) >= 0 and min(aty) >= 0 and upper < 0:
            return _result("proved", "任一可行解均应满足 0 ≤ yᵀAx ≤ yᵀb < 0，矛盾。", bTy=str(upper),
                           ATy=list(map(str, aty)))
        return _result("inconclusive", "乘子须同时满足 y≥0、Aᵀy≥0 和 bᵀy<0。无效乘子不能说明问题可行。")
    c, x = vec(p["c"], n), vec(p["x"], n)
    lower = dot(c, x)
    slacks = [_bounded(bi-dot(row, x)) for row, bi in zip(A, b)]
    dual = [_bounded(v-ci) for v, ci in zip(aty, c)]
    if min(x) < 0 or min(slacks) < 0:
        return _result("counterexample", "提交的原始解违反非负性或原始约束，无法成为最优解。",
                       witness={"x": list(map(str, x)), "b_minus_Ax": list(map(str, slacks))})
    if min(y) < 0 or min(dual) < 0:
        return _result("inconclusive", "对偶乘子不可行，无法给出有效上界。", ATy_minus_c=list(map(str, dual)))
    details = dict(lower_bound=str(lower), upper_bound=str(upper), gap=str(_bounded(upper-lower)),
                   b_minus_Ax=list(map(str, slacks)), ATy_minus_c=list(map(str, dual)))
    if lower != upper:
        return _result("inconclusive", "原始与对偶目标有正间隙。仅得到上下界，最优性未证。", **details)
    return _result("proved", "原始与对偶均可行且 cᵀx = bᵀy，弱对偶界取等。", **details)


def _polynomial_optimum(p):
    """Prove a sharp global polynomial bound, or refute local optimality.

    A failed multiplier certificate alone is never a counterexample. To
    refute the point we construct a whole feasible segment with strict
    improvement for every sufficiently small positive displacement.
    """
    from math import comb

    _fields(p, "kind method variables objective sense nonnegative zero x value weights multiples terms directions")
    ring = _Ring(p["variables"])
    if p["sense"] not in ("min", "max"):
        raise ValueError("sense 应为 min 或 max。")
    sign = 1 if p["sense"] == "min" else -1
    n = len(ring.names)

    def vec(row):
        if type(row) is not list or len(row) != n:
            raise ValueError("每个点和方向须按完整变量顺序给出。")
        return list(map(_q, row))

    def polys(key):
        rows = p.get(key, [])
        if type(rows) is not list or len(rows) > 48:
            raise ValueError("每类多项式条件最多 48 条。")
        return [ring.parse(s) for s in rows]

    lattice=p["method"]=="lattice_optimum"
    x = vec(p["x"])
    if lattice and any(t.denominator!=1 for t in x):
        return _result("counterexample","取值点违反整数条件。",witness=dict(x=list(map(str,x))))
    f, g, h = ring.parse(p["objective"]), polys("nonnegative"), polys("zero")
    val = _q(p["value"])

    def at(poly):
        for i, v in enumerate(x):
            poly = ring.substitute(poly, i, v)
        return poly.get(ring.one, 0)

    slacks, eq, measured = list(map(at, g)), list(map(at, h)), at(f)
    detail = dict(x=list(map(str, x)), value=str(measured), nonnegative=list(map(str, slacks)),
                  zero=list(map(str, eq)))
    if any(z < 0 for z in slacks) or any(eq) or measured != val:
        return _result("counterexample", "报告点不满足原约束或目标回代不符。", witness=detail)
    gap = ring.mul(ring.const(sign), ring.add(f, ring.const(val), -1))
    remainder = gap.copy()
    weights = p.get("weights", [0]*len(g))
    mult = polys("multiples") if "multiples" in p else [{} for _ in h]
    dirs = p.get("directions", [])
    if type(dirs) is not list or len(dirs) > 16:
        raise ValueError("至多提供 16 个改进方向。")
    dirs = [vec(d) for d in dirs]
    if lattice and any(v.denominator!=1 for d in dirs for v in d):
        raise ValueError("格点探测的方向每个分量都必须为整数。")
    if (type(weights) is not list or len(weights) != len(g) or len(mult) != len(h)
            or any(_q(a) < 0 for a in weights)):
        raise ValueError("非负约束乘子须非负，等式乘子可用多项式，均须与原约束一一对应。")
    for a, constraint in zip(weights, g):
        remainder = ring.add(remainder, constraint, -_q(a))
    for m, constraint in zip(mult, h):
        remainder = ring.add(remainder, ring.mul(m, constraint), -1)
    if "terms" in p:
        if type(p["terms"]) is not list or not 1 <= len(p["terms"]) <= 32:
            raise ValueError("请给出 1 至 32 项加权平方。")
        for term in p["terms"]:
            _fields(term, "weight square factors")
            square = ring.parse(term["square"])
            part = ring.mul(square, square)
            k = _q(term.get("weight", 1))
            factors = term.get("factors", [])
            if (k < 0 or type(factors) is not list or len(factors) > 16
                    or any(type(i) is not int or not 0 <= i < len(g) for i in factors)):
                raise ValueError("平方权重须非负，因子须指向从零编号的非负约束。")
            for i in factors:
                part = ring.mul(part, g[i])
            remainder = ring.add(remainder, part, -k)
    if lattice:
        # For integer t = z_i − x_i the product of consecutive integers
        # is nonnegative even when its real relaxation dips below zero.
        cuts=[]
        if all(sum(key)<=2 for key in remainder):
            base=remainder
            for i,unit in enumerate(ring.units):
                grad=Fraction(0)
                for key,c in base.items():
                    if key[i]:
                        rem=tuple(a-b for a,b in zip(key,unit))
                        grad=_bounded(grad+_bounded(c*key[i])*(x[rem.index(1)] if any(rem) else 1))
                if grad:
                    d=ring.add({unit:Fraction(1)},ring.const(-x[i]))
                    s=1 if grad>0 else -1
                    remainder=ring.add(remainder,ring.mul(d,ring.add(d,ring.const(s))),-abs(grad))
                    cuts.append(dict(variable=ring.names[i],center=str(x[i]),step=s,weight=str(abs(grad))))
        done=ring.squares(remainder)
        if done and done[0]>=0:
            return _result("proved","目标差由约束、非负平方及整数相邻积组成，报告整数点可行并取等。",
                           certificate=detail,integer_products=cuts,decomposition=done[1])
        for d in dirs+[[s*i for i in v] for v in ring.units for s in (-1,1)]:
            x=[_bounded(_q(a)+b) for a,b in zip(p["x"],d)]
            if all(at(t)>=0 for t in g) and not any(at(t) for t in h) and at(gap)<0:
                return _result("counterexample","找到目标严格更优的可行整数点。",
                               witness=dict(point=list(map(str,x)),value=str(at(f))))
        return _result("inconclusive","整数点可行，格点分解不足，有限整数探测未找到反例。",checked=detail)
    done = ring.squares(remainder)
    if done and done[0] >= 0:
        return _result("proved", "目标差展开为非负约束、平方项和等式的多项式倍数，且报告点可行并取等。",
                       certificate=detail, decomposition=done[1])
    ray = _Ring(["t"])

    def series(poly, d):
        # Exact Taylor coefficients for the polynomial along x+t*d.
        result = {}
        for key, c in poly.items():
            term = ray.const(c)
            for a, b, e in zip(x, d, key):
                if e:
                    term = ray.mul(term, {(j,): _bounded(comb(e,j)*a**(e-j)*b**j)
                                          for j in range(e+1) if a**(e-j)*b**j})
            result = ray.add(result, term)
        return {j: c for (j,), c in result.items() if c}

    def radius(row):
        # A positive leading coefficient dominates the remaining terms on
        # 0 < t <= min(1, lead / (2 * sum(abs(higher coefficients)))).
        if not row:
            return Fraction(1)
        lead = row[min(row)]
        rest = _bounded(sum(map(abs, row.values()))-abs(lead))
        return 0 if lead < 0 else min(Fraction(1), _bounded(lead/(2*rest))) if rest else Fraction(1)

    for d in dirs + [[Fraction(s*i) for i in v] for v in ring.units for s in (-1, 1)]:
        improvement = series(ring.add({}, gap, -1), d)
        t = radius(improvement)
        if not improvement or not t or any(series(poly, d) for poly in h):
            continue
        for poly in g:
            t = min(t, radius(series(poly, d)))
            if not t:
                break
        if t:
            trial = [_bounded(a+t*b) for a, b in zip(x,d)]
            return _result("counterexample", "沿所给方向，对每个 0 < t ≤ step，原约束成立且目标严格改善。该点甚至不是局部最优。",
                           witness=dict(direction=list(map(str,d)), step=str(t), point=list(map(str,trial)),
                                        improvement={str(k):str(v) for k,v in sorted(improvement.items())}))
    return _result("inconclusive", "点可行，但给定乘子和平方项不足以证明目标界。有限方向未找到反例。",
                   checked=detail)


def _margin_bound(p):
    _fields(p,"kind method linear squared x y alpha weights bias lower upper")
    def vector(v):
        if type(v) is not list or not v:
            raise ValueError("需要非空有理数组。")
        return list(map(_q,v))
    a,y,w = map(vector,[p["alpha"],p["y"],p["weights"]])
    if (type(p["x"]) is not list or len(a)!=len(y) or len(a)!=len(p["x"])
            or set(y)!={1,-1}):
        raise ValueError("需等长的特征、两类 ±1 标签及对偶变量。")
    x = list(map(vector,p["x"]))
    if any(len(r)!=len(w) for r in x):
        raise ValueError("特征矩阵与参数维度不符。")
    b,u,v,low,high = map(_q,[p["bias"],p["linear"],p["squared"],p["lower"],p["upper"]])
    if min(u,v)<0 or u+v<=0 or low>high:
        raise ValueError("惩罚系数或所称界无效。")

    def total(values):
        s = Fraction(0)
        for part in values:
            s = _bounded(s+part)
        return s

    if min(a)<0 or total(t*h for t,h in zip(a,y)) or (not v and max(a)>u):
        return _result("inconclusive","对偶乘子不可行。")
    # For a>=0, L(s) >= a*(1-y*f) - sup_{s>=0}(a*s-L(s)).
    # yᵀa=0 cancels b. Complete a square in each coordinate of w.
    conjugate = total((h-u)**2/(4*v) for h in a if h>u) if v else 0
    penalty = total(total(t*h*z for t,h,z in zip(a,y,col))**2/4 for col in zip(*x))
    dual = _bounded(total(a)-penalty-conjugate)
    slack = [max(Fraction(0),1-h*(b+total(t*z for t,z in zip(w,row)))) for h,row in zip(y,x)]
    primal = _bounded(total(t*t for t in w)+total((u+v*s)*s for s in slack))
    bounds = dict(primal=str(primal),dual=str(dual),gap=str(primal-dual))
    if not low<=dual<=primal<=high:
        return _result("inconclusive","所给原对偶点无法推出所称界。",**bounds)
    return _result("proved","非负松弛的共轭下界与原始代价夹住训练目标。",**bounds,
                   attained=dual==primal,lower=str(low),upper=str(high))


def _feedback_band(p):
    """Entrywise nonnegative coefficient boxes for a scalar saturating loop."""
    _fields(p,"kind method lower upper branch")
    if p["branch"] not in ("zero","nonzero"):
        raise ValueError("请指定分支 zero 或 nonzero。")
    ends=[]
    for point in (p["lower"],p["upper"]):
        _fields(point,"matrix injection weights capacity")
        a=point["matrix"]
        if type(a) is not list or not 1<=len(a)<=10:
            raise ValueError("使用 1 至 10 维非负系统。")
        n=len(a)
        def vector(r):
            if type(r) is not list or len(r)!=n:
                raise ValueError("请核对矩阵大小和向量维度。")
            v=list(map(_q,r))
            if min(v)<0:
                raise ValueError("此证明仅适用于非负系统。")
            return v
        matrix=list(map(vector,a))
        b=vector(point["injection"])
        w=vector(point["weights"])
        cap=_q(point["capacity"])
        if cap<=0:
            raise ValueError("饱和容量须为正。")
        ends.append((matrix,b,w,cap))

    def entries(mat,b,w,cap):
        return sum(mat,[])+b+w+[cap]

    if len(ends[0][0])!=n or any(l>u for l,u in zip(entries(*ends[0]),entries(*ends[1]))):
        raise ValueError("上下界须逐项同形有序。")

    def resolve(A,b,w,cap):
        # Exact elimination on (I-A)[u v]=[b 1]. With A>=0, v>0 proves
        # A v<v, so rho(A)<1 and the resolvent is a nonnegative power series.
        rows=[[int(i==j)-z for j,z in enumerate(row)]+[b[i],Fraction(1)] for i,row in enumerate(A)]
        for j in range(n):
            k=next((k for k in range(j,n) if rows[k][j]),None)
            if k is None:
                return None
            rows[k],rows[j]=rows[j],rows[k]
            pivot=rows[j][j]
            rows[j]=[_bounded(x/pivot) for x in rows[j]]
            for i in range(n):
                if i!=j:
                    rows[i]=[_bounded(x-rows[i][j]*y) for x,y in zip(rows[i],rows[j])]
        u=[row[-2] for row in rows]
        v=[row[-1] for row in rows]
        if min(v)<=0 or min(u)<0:
            return None
        gain=_bounded(sum(x*y for x,y in zip(w,u)))
        return gain,u,v,cap

    lo,hi=(resolve(*a) for a in ends)
    if not hi or not lo:
        return _result("inconclusive","不能用正缩放证明整个区间的无反馈转移矩阵严格收缩。")
    detail=dict(gain=[str(lo[0]),str(hi[0])],upper_scaling=list(map(str,hi[2])))
    if p["branch"]=="nonzero" and lo[0]<=1:
        return _result("counterexample","在下界参数上 g≤1，没有非零非负平衡。",endpoint="lower",**detail)
    if p["branch"]=="zero" and hi[0]>1:
        return _result("counterexample","在上界参数上 g>1，另有非零非负不动点。",endpoint="upper",**detail)
    proof=("上界处正向量 v 满足 Av=v−1，故全盒中 ρ(A)<1。令 u=(I−A)⁻¹b、g=wᵀu。"
           "由非负幂级数，u 和 g 对系数逐项单调。设 s=wᵀx，非零解必有 s>0 且 1+s/K=g，"
           "故仅 g>1 时另有唯一解 K(1−1/g)u。")
    if p["branch"]=="zero" and hi[0]==1:
        return _result("inconclusive",proof+"增益上界恰为 1，线性化不足以证明局部渐近稳定。",**detail)
    if p["branch"]=="nonzero":
        detail["enclosure"]=[[str(_bounded(K*(1-1/g)*x)) for x in u] for g,u,_,K in (lo,hi)]
        proof+="在非零分支取 t=1/g²。"
    else:
        detail["enclosure"]=[["0"]*n,["0"]*n]
        proof+="在零分支取 t=1。"
    proof+=("雅可比 J=A+t b wᵀ 且 tg<1。在各自参数下令 v=(I−A)⁻¹1，"
            "z=v+t u(wᵀv)/(1−tg)>0，直接代入得 Jz=z−1<z。"
            "故加权无穷范数严格小于 1，由导数连续性得局部渐近稳定。")
    return _result("proved",proof,**detail)


def _scalar_map(p):
    """Local two-sided stability for a real polynomial at a rational point."""
    _fields(p,"kind method variable update fixed claim")
    if p["claim"] not in ("attracting","unstable","neutral"):
        raise ValueError("请明确声称 attracting、unstable 或 neutral。")
    ring=_Ring([p["variable"]])
    point=_q(p["fixed"])
    h={(1,):Fraction(1)}

    def compose(poly,inner):
        result={}
        for degree in range(max((i[0] for i in poly),default=0),-1,-1):
            result=ring.add(ring.mul(result,inner),ring.const(poly.get((degree,),0)))
        return result

    g=ring.add(compose(ring.parse(p["update"]),ring.add(ring.const(point),h)),ring.const(-point))
    if (0,) in g:
        return _result("counterexample","不满足不动点方程。",fixed=str(point),residual=str(g[(0,)]))
    slope=g.get((1,),Fraction(0))
    info=dict(fixed=str(point),slope=str(slope),iterations=1)
    if abs(slope)!=1:
        gap=abs(1-abs(slope))
        tail=sum(abs(v) for (j,),v in g.items() if j>1)
        radius=min(Fraction(1),gap/(2*tail)) if tail else Fraction(1)
        info.update(radius=str(_bounded(radius)),tail_bound_on_ratio=str(_bounded(tail*radius)))
        state="attracting" if abs(slope)<1 else "unstable"
        why="在给定邻域内，非零偏差更新的绝对倍率与导数绝对值之差不超过距 1 间隙的一半。"
    else:
        if slope<0:
            g=compose(g,g)
            info["iterations"]=2
        shift=ring.add(g,h,-1)
        if not shift:
            state="neutral"
            why="所查迭代为恒等映射，由连续性得局部稳定。任意非零初始偏差均不会趋零。"
        else:
            m=min(i[0] for i in shift)
            lead=shift[(m,)]
            rest=sum(abs(v) for (j,),v in shift.items() if j>m)
            # For 0<|h|<=r<=1, |shift/h^m-c|<=rest*r and
            # |shift/h|<=(|c|+rest)*r. This fixes both sign and direction.
            r=min(Fraction(1),1/(2*(abs(lead)+rest)))
            if rest:
                r=min(r,abs(lead)/(2*rest))
            info.update(radius=str(_bounded(r)),order=m,coefficient=str(lead),
                        tail_bound_after_factoring=str(_bounded(rest*r)),
                        displacement_over_distance_bound=str(_bounded((abs(lead)+rest)*r)))
            if m%2==1 and lead<0:
                state="attracting"
                why="增量由首个非零项定号，且不超过当前偏差绝对值的一半。两侧均单调趋向唯一不动点。"
            else:
                state="unstable"
                info["escaping_side"]="both" if m%2 else ("positive" if lead>0 else "negative")
                why="首个非零项保证至少一侧偏差严格向外增长。若始终不离开邻域，单调极限会给出另一个不动点，矛盾。"
        if slope<0:
            why+=" 结论先对偶数次迭代成立，再由原映射连续性或偶数子列逃离得到原系统结论。"
    info["classification"]=state
    match=p["claim"]==state
    return _result("proved" if match else "counterexample",
                   ("" if match else "所报分类与精确判别矛盾。")+why,**info)


def check(p):
    """Return a JSON-compatible verdict. Only an exact proof sets ok to True."""
    scope, method = _UNKNOWN_SCOPE, None
    try:
        _limit_input(p)
        if type(p) is not dict or p.get("kind") != _KIND or type(p.get("method")) is not str:
            raise ValueError("请指定 kind=proof_certificate 和 method。")
        method = p["method"]
        if method in ("identity", "sos"):
            fields = "kind method variables lhs rhs"
            _fields(p, fields if method == "identity" else fields + " relation bounds terms margin probes")
            ring = _Ring(p["variables"])
            diff = ring.add(ring.parse(p["lhs"]), ring.parse(p["rhs"]), -1)
            if method == "identity":
                scope = "对所有实变量的多项式恒等式 lhs = rhs。"
                result = ring.identity(diff)
            else:
                scope = "仅限所列实变量及 bounds 声明的闭区间，未约束变量遍历实数。"
                result = ring.sos(p, diff)
        elif method == "margin_bound":
            scope="仅覆盖给定二类训练样本的线性软间隔目标。上下界间有差距时不得声称精确最优。"
            result=_margin_bound(p)
        elif method == "feedback_band":
            scope="仅在给定非负系数盒内证明所选分支的存在、唯一性与局部渐近稳定性。不推断全局收敛或最优性。"
            result=_feedback_band(p)
        elif method == "scalar_map":
            scope="仅限给定一维实多项式迭代的不动点与两侧局部稳定性，未证全局性质。"
            result=_scalar_map(p)
        elif method == "lattice_optimum":
            scope="仅证明所列多项式在全整数变量、给定约束下的全局最优值和取值点。未证唯一性或连续问题结论。"
            result=_polynomial_optimum(p)
        elif method == "polynomial_optimum":
            scope = "仅证明给定实多项式约束上的目标全局最优值与取值点。未证唯一性、整数性及约束完整性。"
            result = _polynomial_optimum(p)
        elif method in ("lp_optimality", "lp_infeasible", "lp_unbounded"):
            scope = ("连续线性规划 max cᵀx, Ax≤b, x≥0 的最优性，不证明唯一性或整数规划结论。"
                     if method == "lp_optimality" else "连续线性规划 max cᵀx, Ax≤b, x≥0 无界。"
                     if method == "lp_unbounded" else "连续系统 Ax≤b, x≥0 的不可行性。")
            result = _lp(p)
        else:
            result = _result("inconclusive", "此类命题须另作独立证明。支持 identity、sos、margin_bound、feedback_band、scalar_map、polynomial_optimum、lattice_optimum、lp_optimality、lp_infeasible 和 lp_unbounded。")
    except KeyError as exc:
        result = _result("invalid", f"缺少证书字段 {exc}。")
    except ValueError as exc:
        result = _result("invalid", str(exc))
    return dict(kind=_KIND, method=method, ok=result["status"] == "proved", scope=scope, **result)
