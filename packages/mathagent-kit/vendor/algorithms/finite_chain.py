"""Exact, small homogeneous Markov chains, with initial-law-specific limits.

States are indexed in the supplied order. A row is a conditional law and
a distribution is a row vector. No inferred transition crosses a path boundary.
"""
from __future__ import annotations

from fractions import Fraction
from math import gcd, lcm
import re


def _prob(v):
    s=str(v)
    if len(s)>33 or not re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+|\d+/\d+)(?:[eE][+-]?\d{1,2})?",s):
        raise ValueError("Give nonnegative rational entries, e.g. 1/3")
    try:
        p=Fraction(s)
    except (ValueError,ZeroDivisionError) as e:
        raise ValueError("Invalid transition") from e
    if p>1 or p.denominator>10**15:
        raise ValueError("Enter a probability from 0 to 1 at a declared finite precision")
    return p


def _row(vector,n):
    if not isinstance(vector,(list,tuple)) or len(vector)!=n:
        raise ValueError("One entry per state required")
    row=list(map(_prob,vector))
    if sum(row)!=1:
        raise ValueError("Row does not sum to one exactly. Use fractions for thirds.")
    return row


def _period(g,component):
    import networkx as nx
    sub=g.subgraph(component)
    level=nx.single_source_shortest_path_length(sub,component[0])
    period=0
    for i,j in sub.edges:
        period=gcd(period,level[i]+1-level[j])
    return period,[level[i]%period for i in component]


def _equilibrium(square):
    import sympy as sp
    m=square.rows
    kernel=(square.T-sp.eye(m)).nullspace()
    if len(kernel)!=1:
        raise ArithmeticError("Expected an irreducible closed class")
    v=kernel[0].T/sum(kernel[0])
    if min(v)<=0 or v*square!=v:
        raise ArithmeticError("Unverified equilibrium")
    return v


def _display(vec):
    return list(map(str,vec))


def analyse(states, initial, *, steps, transition=None, paths=None):
    """Supply exactly one of a stochastic matrix or paths of observed states.

    Every path must have the same physical lag and no missing slots. Split
    at gaps, sampling changes and individual boundaries before estimation.
    Steps count transitions, so the first record has index 0. The limit is
    evaluated for the *given* starting law. The Cesàro mean still exists
    when the ordinary limit fails. Results with empirical transitions are
    conditional plug-in estimates, not a test of the Markov assumption.
    """
    import networkx as nx
    import sympy as sp
    n=len(states)
    if (not isinstance(states,(tuple,list)) or not 1<=n<=24 or
            not all(isinstance(s,str) and 1<=len(s.strip())<=100 and s.strip()==s for s in states)
            or len(set(states))!=n):
        raise ValueError("Use 1 to 24 different state names")
    if type(steps) is not int or not 0<=steps<=128:
        raise ValueError("Use 0 to 128 transitions")
    if (paths is None)==(transition is None):
        raise ValueError("Specify a transition matrix or independent trajectory segments")
    mu=sp.Matrix([_row(initial,n)])
    counts=None
    if paths is not None:
        if (not isinstance(paths,(tuple,list)) or not paths or len(paths)>10000
                or any(not isinstance(path,(tuple,list)) or not path for path in paths)
                or sum(map(len,paths))>100000):
            raise ValueError("Require nonempty segments and at most 100000 observations")
        lookup={name:i for i,name in enumerate(states)}
        counts=[[0]*n for _ in range(n)]
        for path in paths:
            if any(not isinstance(x,str) or x not in lookup for x in path):
                raise ValueError("Unknown state. Split paths rather than bridging a missing observation.")
            for a,b in zip(path,path[1:]):
                counts[lookup[a]][lookup[b]]+=1
        missing=[s for s,row in zip(states,counts) if not sum(row)]
        if missing:
            raise ValueError(f"No observed exits (including self-transitions) from {missing}")
        rows=[[Fraction(a,sum(row)) for a in row] for row in counts]
    else:
        if len(transition)!=n:
            raise ValueError("Matrix must have one row per state")
        rows=[_row(row,n) for row in transition]
    if lcm(*(p.denominator for row in rows for p in row)).bit_length()*max(n,steps)>8500:
        raise ValueError("Common denominator too large for exact finite powers")
    P=sp.Matrix(rows)
    nodes=list(range(n))
    g=nx.DiGraph()
    g.add_nodes_from(nodes)
    g.add_edges_from(P.todok().keys())
    classes=sorted(sorted(c) for c in nx.attracting_components(g))
    transient=sorted(set(nodes).difference(*classes))
    trans_law=mu[:,transient]
    Q=P.extract(transient,transient)
    identity=sp.eye(len(transient))
    if transient:
        visits=trans_law*(identity-Q).inv()
        mean_time=sum(visits)
    else:
        mean_time=sp.S.Zero
    result=[]
    cesaro=sp.zeros(1,n)
    converges=True
    phase_cache={}
    for indices in classes:
        period,phase=_period(g,indices)
        stationary=_equilibrium(P.extract(indices,indices))
        # On first entry at t, phase(state)-t mod d is fixed thereafter.
        # Sum over t=1+j+kd with a transient geometric series, without a
        # cutoff or a global LCM of the periods.
        offsets=[sp.S.Zero]*period
        for i,k in zip(indices,phase):
            offsets[k]+=mu[i]
        if transient:
            R=P.extract(transient,indices)
            if period not in phase_cache:
                phase_cache[period]=trans_law*(identity-Q**period).inv()
            z=phase_cache[period]
            for j in range(period):
                masses=z*R
                for v,k in zip(masses,phase):
                    offsets[(k-1-j)%period]+=v
                z=z*Q
        weight=sum(offsets)
        if weight<0 or (transient and weight!=sum(mu[:,indices])+sum(visits*R)):
            raise ArithmeticError("Incorrect absorption mass")
        for i,prob in zip(indices,stationary):
            cesaro[i]=weight*prob
        converges &= len(set(offsets))==1
        limits=[[str(period*prob*offsets[(k-t)%period]) for prob,k in zip(stationary,phase)]
                for t in range(period)]
        result.append(dict(states=[states[i] for i in indices],period=period,phase=phase,
                           reached=str(weight),stationary=_display(stationary),
                           offsets=_display(offsets),limits_by_step_mod_period=limits))
    finite=mu*P**steps
    if sum(finite)!=1 or sum(cesaro)!=1 or cesaro*P!=cesaro or min(cesaro)<0:
        raise ArithmeticError("Probability conservation failed")
    return dict(states=list(states),counts=counts,transition=[_display(r) for r in rows],
                steps=steps,distribution=_display(finite),classes=result,
                transient=[states[i] for i in transient],expected_steps_to_closed=str(mean_time),
                unique_stationary=len(classes)==1,
                power_converges=all(r["period"]==1 for r in result),
                common_limit=len(classes)==1 and result[0]["period"]==1,
                cesaro=_display(cesaro),limit=_display(cesaro) if converges else None,
                scope="Conditional on the supplied or fitted homogeneous one-step law. "
                      "No inference of stationarity, causal effects or uncertainty from these counts.")
