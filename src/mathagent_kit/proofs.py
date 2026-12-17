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
            "lp_optimality": dict(kind=_KIND, method="lp_optimality",
                                  A=[[2, 1], [1, 2]], b=[4, 5], c=[3, 3], x=[1, 2], y=[1, 1]),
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
    _fields(p, "kind method A b y" if infeasible else "kind method A b c x y")
    b = vec(p["b"])
    y = vec(p["y"], len(b))
    rows = p["A"]
    if type(rows) is not list or len(rows) != len(b):
        raise ValueError("A 的行数须等于 b 的长度。")
    n = len(vec(rows[0]))
    A = [vec(row, n) for row in rows]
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
        elif method in ("lp_optimality", "lp_infeasible"):
            scope = ("连续线性规划 max cᵀx, Ax≤b, x≥0 的最优性，不证明唯一性或整数规划结论。"
                     if method == "lp_optimality" else "连续系统 Ax≤b, x≥0 的不可行性。")
            result = _lp(p)
        else:
            result = _result("inconclusive", "此类命题须另作独立证明。支持 identity、sos、lp_optimality 和 lp_infeasible。")
    except KeyError as exc:
        result = _result("invalid", f"缺少证书字段 {exc}。")
    except ValueError as exc:
        result = _result("invalid", str(exc))
    return dict(kind=_KIND, method=method, ok=result["status"] == "proved", scope=scope, **result)
