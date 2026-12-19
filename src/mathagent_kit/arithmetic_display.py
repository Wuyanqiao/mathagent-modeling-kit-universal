"""Small exact grammar for closed numerical equalities in display math.

An automatically derived arithmetic contract contains no inferred variables,
units, problem facts or citations. It certifies only the displayed arithmetic.
It cannot serve as a model equation or an empirical basis for an assertion.
"""
from __future__ import annotations
from fractions import Fraction
import re


_TOKEN=re.compile(r"\d+(?:\.\d+)?|\\(?:[dt]?frac|cdot|div|times|left|right|lvert|rvert)(?![a-zA-Z])|[{}()+\-*/|=]|\\[,;! ]|\s+")
_TIMES={r"\cdot",r"\times","*"}
_FRAC={r"\frac",r"\tfrac",r"\dfrac"}


class _Parser:
    def __init__(self,tokens):
        self.seq=tokens
        self.i=0

    @property
    def now(self):
        return self.seq[self.i] if self.i<len(self.seq) else ""

    def take(self):
        token=self.now
        self.i+=1
        return token

    def grouped(self,first,last):
        if self.take()!=first:
            raise ValueError
        n=self.expression()
        if self.take()!=last:
            raise ValueError
        return n

    def atom(self):
        op=self.now
        if op in {"+","-"}:
            self.take()
            return self.atom()*(1 if op=="+" else -1)
        if op in _FRAC:
            self.take()
            return self.grouped("{","}")/self.grouped("{","}")
        if op=="|":
            return abs(self.grouped("|","|"))
        if op=="(":
            return self.grouped("(",")")
        if op=="{":
            return self.grouped("{","}")
        if op and op[0].isdigit() and len(op)<=96:
            return Fraction(self.take())
        raise ValueError

    def product(self):
        result=self.atom()
        while self.now in _TIMES or self.now in {"/",r"\div"}:
            factor=self.take()
            rhs=self.atom()
            result=result*rhs if factor in _TIMES else result/rhs
        return result

    def expression(self):
        value=self.product()
        while self.now in {"+","-"}:
            op=self.take()
            rhs=self.product()
            value=value+rhs if op=="+" else value-rhs
        return value


def verify(raw):
    text=raw.strip().rstrip("。.,，;；").strip().replace("−","-")
    if not 1<=len(text)<=1024 or "=" not in text or not text:
        return
    found=_TOKEN.findall(text)
    if "".join(found)!=text or len(found)>256:
        return
    aliases={r"\lvert":"|",r"\rvert":"|"}
    items=[aliases.get(token,token) for token in found if not token.isspace() and token not in
           {r"\left",r"\right",r"\,",r"\;",r"\!",r"\ "}]
    parser=_Parser(items)
    try:
        values=[parser.expression()]
        while parser.now=="=":
            parser.take()
            values.append(parser.expression())
        if parser.now or len(values)<2:
            return
    except ZeroDivisionError:
        return dict(ok=False,code="undefined_arithmetic")
    except (ValueError,RecursionError):
        return
    return dict(ok=len(set(values))==1,code="exact_arithmetic",values=[str(q) for q in values])
