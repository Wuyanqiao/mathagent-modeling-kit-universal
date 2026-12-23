"""Static SI exponent and scale check of an explicitly transcribed scalar law."""
from __future__ import annotations

import ast
from fractions import Fraction


def _n(value):
    try:
        if not isinstance(value,(int,float,str)) or isinstance(value,bool) or len(str(value))>48:
            raise ValueError
        if "e" in str(value).casefold() and abs(int(str(value).lower().split("e")[1]))>64:
            raise ValueError
        number=Fraction(str(value))
        if max(abs(number.numerator).bit_length(),number.denominator.bit_length())>256:
            raise ValueError
        return number
    except (ValueError,OverflowError,ZeroDivisionError):
        raise ValueError("use small finite integer or rational dimensions and scales") from None


def _unit(name,table):
    if name=="1":
        return {},Fraction(1)
    item=table.get(name,{})
    if (not isinstance(item,dict) or not isinstance(item.get("powers"),dict)
            or set(item)-{"powers","scale"} or set(item["powers"])-{"kg","m","s","mol","K","A","cd"}
            or name.casefold() in {"degc","°c","摄氏度","°f","degf","华氏度","celsius","fahrenheit"}):
        raise ValueError("define SI powers for "+name+" and convert affine temperatures before using them")
    scale=_n(item.get("scale",1))
    units={k:_n(v) for k,v in item["powers"].items() if v}
    if scale<=0 or any(abs(v)>48 for v in units.values()):
        raise ValueError("expected SI powers and a positive scale")
    return {k:v for k,v in units.items() if v},scale


def _product(a,b,sign):
    x,y=a[0],b[0]
    return ({k:x.get(k,0)+sign*y.get(k,0) for k in set(x)|set(y) if x.get(k,0)+sign*y.get(k,0)},
            a[1]*(b[1]**sign))


def _power(a,n):
    if abs(n)>12 or n.denominator not in (1,2) or (n.denominator==2 and a[1]!=1):
        raise ValueError("reduce large powers or convert to SI before fractional powers")
    if abs(n)*max(a[1].numerator.bit_length(),a[1].denominator.bit_length())>8192:
        raise ValueError("scale overflow, reduce the expression")
    return {k:v*n for k,v in a[0].items() if v*n},(a[1]**int(n) if n.denominator==1 else Fraction(1))


def check(law,inputs,outputs,dimensions):
    """Validate named expressions. Numeric constants are dimensionless.

    Units with different scales require explicit, separately named conversion
    parameters. Offsets, tensors and fields must be reduced to scalar laws.
    """
    if not isinstance(law,dict) or set(law)!=set(outputs) or not isinstance(dimensions,dict):
        raise ValueError("provide one expression per declared output")
    base={k:_unit(v,dimensions) for k,v in inputs.items()}
    dimensionless=({},Fraction(1))
    used=set()

    def visit(n):
        if isinstance(n,ast.Name) and n.id in base:
            used.add(n.id)
            return base[n.id]
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            _n(n.value)
            return dimensionless
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
            return visit(n.operand)
        if isinstance(n,ast.BinOp):
            a=visit(n.left)
            b=visit(n.right)
            if isinstance(n.op,(ast.Add,ast.Sub)):
                if a!=b:
                    raise ValueError("sum mixes dimensions or unit scales")
                return a
            if isinstance(n.op,(ast.Mult,ast.Div)):
                return _product(a,b,1 if isinstance(n.op,ast.Mult) else -1)
            if isinstance(n.op,ast.Pow):
                neg=isinstance(n.right,ast.UnaryOp) and isinstance(n.right.op,ast.USub)
                t=n.right.operand if neg else n.right
                if isinstance(t,ast.Constant):
                    return _power(a,_n(t.value)*(-1 if neg else 1))
                if a==b==dimensionless:
                    return dimensionless
        if (isinstance(n,ast.Call) and isinstance(n.func,ast.Name)
                and len(n.args)==1 and not n.keywords):
            x=visit(n.args[0])
            if n.func.id=="sqrt":
                return _power(x,Fraction(1,2))
            if n.func.id=="abs":
                return x
            if n.func.id in ("exp","log","sin","cos","tan"):
                if x!=dimensionless:
                    raise ValueError("argument of "+n.func.id+" must be dimensionless on unit scale")
                return dimensionless
        raise ValueError("use arithmetic on declared symbols, abs, sqrt, exp, log or trigonometric functions")

    for name,s in law.items():
        if not isinstance(s,str) or len(s)>800:
            raise ValueError("reduce the scalar expression")
        try:
            tree=ast.parse(s,mode="eval")
        except (SyntaxError,ValueError,RecursionError,OverflowError):
            raise ValueError("invalid scalar law") from None
        if len(list(ast.walk(tree)))>160:
            raise ValueError("reduce expression size")
        if visit(tree.body)!=_unit(outputs[name],dimensions):
            raise ValueError("output unit or scale mismatch for "+name)
    if used!=set(inputs):
        raise ValueError("unused inputs "+str(sorted(set(inputs)-used)))
    return True
