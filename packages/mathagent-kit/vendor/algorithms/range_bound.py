"""Refute a proposed model before fitting it, by set inclusion.

Enclose outputs at each covariate value over a full parameter box. Disjoint
bands rule out a simultaneous fit at the specified absolute tolerance. Even
overlap at every row does not prove a joint fit exists. No string evaluation,
machine transcendental functions, random sampling, or optimization.
"""
from __future__ import annotations

import ast
from fractions import Fraction as F
from math import isqrt
import re


class _Unresolved(ValueError):
    pass


def _q(v):
    s=str(v)
    if (type(v) not in (str,int,float) or len(s)>56 or
            not re.fullmatch(r"[+-]?(?:\d+/\d+|(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,2})?)",s)):
        raise ValueError("Use small rational or decimal inputs")
    try:
        return F(s)
    except (ValueError,ZeroDivisionError) as exc:
        raise ValueError("Invalid rational input") from exc


def _pair(v):
    if isinstance(v,(list,tuple)):
        a,b=map(_q,v)
        if a>b:
            raise ValueError("Reverse-ordered interval")
        return a,b
    a=_q(v)
    return a,a


def _bound(lo,hi):
    # Keep intermediate cost bounded with outward dyadic rounding.
    if max(abs(lo),abs(hi))>2**512:
        raise _Unresolved("output_scale")
    if max(lo.denominator.bit_length(),hi.denominator.bit_length())>168:
        k=2**96
        lo=F(lo*k//1,k)
        hi=-F(-hi*k//1,k)
    return lo,hi


def _frac(a,b):
    if a<=0<=b:
        raise _Unresolved("denominator_may_vanish")
    return _bound(1/b,1/a)


def _power(a,b,n):
    if n<0:
        return _frac(*_power(a,b,-n))
    if n==0 and a<=0<=b:
        raise _Unresolved("zero_to_zero")
    ends=[a**n,b**n]
    if n and a<=0<=b and n%2==0:
        ends.append(F(0))
    return _bound(min(ends),max(ends))


def _unary(name,a,b):
    if name in ("sin","cos"):
        return F(-1),F(1)
    if name=="abs":
        return (0 if a<=0<=b else min(abs(a),abs(b)))+F(0),max(abs(a),abs(b))
    if name=="exp":
        # 1+t <= exp(t). Apply this at x/n and -x/n.
        if b>=64:
            raise _Unresolved("exponential_too_large")
        return _bound(max(F(0),1+a/64)**64,(1-b/64)**-64)
    if name=="log":
        if a<=0:
            raise _Unresolved("log_domain")
        return _bound(1-1/a,b-1)
    if name=="sqrt":
        if a<0:
            raise _Unresolved("sqrt_domain")
        k=2**72
        l=isqrt(a*k*k//1)
        h=isqrt(b*k*k//1)
        return _bound(F(l,k),F(h+(h*h!=b*k*k),k))
    raise ValueError("Unsupported function")


def _compile(formula):
    if not isinstance(formula,str) or len(formula)>800 or not formula.isascii():
        raise ValueError("Use a short expression with ASCII identifiers")
    try:
        tree=ast.parse(formula,mode="eval")
    except (ValueError,SyntaxError,RecursionError) as exc:
        raise ValueError("Invalid scalar expression") from exc
    nodes=len(list(ast.walk(tree)))
    if nodes>120:
        raise ValueError("Expression too large")
    names=set()

    def build(node):
        if isinstance(node,ast.Name):
            k=node.id
            names.add(k)
            return lambda env:env[k]
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):
            v=_pair(ast.get_source_segment(formula,node))
            return lambda env:v
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
            f=build(node.operand)
            if isinstance(node.op,ast.UAdd):
                return f
            def neg(env):
                a,b=f(env)
                return -b,-a
            return neg
        if (isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and not node.keywords
                and node.func.id in ("exp","sqrt","sin","cos","abs","log") and len(node.args)==1):
            f=build(node.args[0])
            return lambda env:_unary(node.func.id,*f(env))
        if isinstance(node,ast.BinOp):
            left=build(node.left)
            op=node.op
            if isinstance(op,ast.Pow):
                n=node.right
                minus=isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub)
                n=n.operand if minus else n
                if not isinstance(n,ast.Constant) or type(n.value) is not int or n.value>12:
                    raise ValueError("Only small integer powers supported")
                degree=-n.value if minus else n.value
                return lambda env:_power(*left(env),degree)
            if not isinstance(op,(ast.Add,ast.Sub,ast.Mult,ast.Div)):
                raise ValueError("Unsupported arithmetic")
            right=build(node.right)
            def binary(env):
                a,b=left(env)
                c,d=right(env)
                if isinstance(op,ast.Add):
                    return _bound(a+c,b+d)
                if isinstance(op,ast.Sub):
                    return _bound(a-d,b-c)
                if isinstance(op,ast.Div):
                    c,d=_frac(c,d)
                values=[a*c,a*d,b*c,b*d]
                return _bound(min(values),max(values))
            return binary
        raise ValueError("Use named variables and supported scalar arithmetic")

    return build(tree.body),names,nodes


def screen(formula,bounds,observations,tolerance,unit):
    """Check a scalar model under stated input and parameter bounds.

    Inputs in each {inputs,y} row can be numbers or [lo,hi]. Use ** for
    integer powers. sin/cos are conservatively enclosed by [-1,1].
    tolerance is a hard absolute acceptance band in the given response unit,
    never inferred from a standard deviation. Check dimensions separately.
    The SSE floor uses every available row, counting unresolved rows as zero.
    """
    f,names,nodes=_compile(formula)
    if (not isinstance(bounds,dict) or not bounds or not bounds.keys()<=names
            or not isinstance(observations,list) or not observations or nodes*len(observations)>350000
            or not isinstance(unit,str) or not unit.strip()):
        raise ValueError("Use named parameters, response unit and observations")
    box={k:_pair(v) for k,v in bounds.items()}
    tol=_q(tolerance)
    if tol<0:
        raise ValueError("Negative acceptance band")
    rows=[]
    disjoint=[]
    unresolved=[]
    floor=F(0)
    for i,row in enumerate(observations):
        if (set(row)!={"inputs","y"} or not isinstance(row["inputs"],dict)
                or set(row["inputs"])!=names-box.keys()):
            raise ValueError("Pass all covariates exactly once per row")
        obs=_q(row["y"])
        env={k:_pair(v) for k,v in row["inputs"].items()}
        try:
            lo,hi=f(dict(env,**box))
        except _Unresolved as exc:
            unresolved.append(i)
            rows.append(dict(index=i,status="unresolved",reason=str(exc)))
            continue
        gap=max(obs-hi,lo-obs,F(0))
        if gap>tol:
            disjoint.append(i)
        rows.append(dict(index=i,status="disjoint" if gap>tol else "not_refuted",
                         enclosure=[str(lo),str(hi)],absolute_error_floor=str(gap)))
        # Downward rounding is valid for a one-sided sum of nonnegative terms.
        floor+=gap*gap
        if floor.denominator.bit_length()>512:
            floor=F(floor*2**96//1,2**96)
    return dict(status="refuted" if disjoint else "unresolved" if unresolved else "not_refuted",
                unit=unit,tolerance=str(tol),disjoint=disjoint,unresolved=unresolved,
                sse_floor=str(floor),rows=rows)
