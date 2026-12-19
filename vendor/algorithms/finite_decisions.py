"""Rational finite-state policies and finite games. No sampled tie-breaking."""
from fractions import Fraction as Q
from itertools import product
from math import comb
import re


def _number(v):
    s = str(v)
    if len(s) > 36 or not re.fullmatch(r"[+-]?(?:\d+/\d+|(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,2})?)", s):
        raise ValueError("Use finite decimal or rational payoffs")
    try:
        x = Q(s)
    except (ZeroDivisionError, ValueError) as exc:
        raise ValueError("Invalid value") from exc
    if x.denominator > 10**15 or abs(x) > 10**20:
        raise ValueError("Use a common scale and justifiable precision")
    return x


def _unit(label):
    if not isinstance(label, str) or not label or label.strip() != label:
        raise ValueError("Supply a nonempty distinct label or unit")
    return label


def _vector(values, n):
    if not isinstance(values, (list, tuple)) or len(values) != n:
        raise ValueError("Align entries with the declared state or action order")
    return list(map(_number,values))


def _law(values, n):
    row = _vector(values, n)
    if min(row) < 0 or sum(row) != 1:
        raise ValueError("Probabilities must sum to one exactly")
    return row


def _dot(x,y):
    return sum((a*b for a,b in zip(x,y)), Q())


def backward(states, initial, stages, terminal, *, discount, sense, unit):
    """Finite-horizon fully observed Markov decision problem.

    stages[t][state] lists feasible {id, value, transition} actions in order.
    value is expected immediate cost or reward at t. transition uses the
    specified state order. Include an explicit absorbing state if needed.
    Records every tied optimum. A first-tie policy is used for forward replay.
    """
    _unit(unit)
    n, horizon = len(states), len(stages)
    d = _number(discount)
    if (not isinstance(states, list) or not 1 <= n <= 80 or not 1 <= horizon <= 120 or
            len(set(map(_unit, states))) != n or not 0 < d <= 1 or sense not in ("min","max")):
        raise ValueError("Check finite stages, unique states, discount and sense")
    start = _law(initial,n)
    values = _vector(terminal,n)
    decision, replay, best = [], [], min if sense == "min" else max
    total = 0
    for t in reversed(range(horizon)):
        menu = stages[t]
        if not isinstance(menu,dict) or set(menu) != set(states):
            raise ValueError("Every state needs an explicit menu")
        policy, chosen, proposed = {}, [], []
        for state in states:
            if not isinstance(menu[state],list) or not menu[state]:
                raise ValueError("Provide at least one feasible action at every state")
            options = {}
            for a in menu[state]:
                total += n
                if total > 500000 or set(a) != {"id","value","transition"} or _unit(a["id"]) in options:
                    raise ValueError("Use distinct, explicit finite actions within the small-case limit")
                immediate, row = _number(a["value"]), _law(a["transition"],n)
                options[a["id"]] = (immediate+d*_dot(row,values), immediate,row)
            target = best(x[0] for x in options.values())
            winners = [k for k,v in options.items() if v[0]==target]
            policy[state] = dict(optimal=winners, value=str(target),
                                 opportunity_loss={k:str(abs(v[0]-target)) for k,v in options.items()})
            chosen.append(options[winners[0]][1:])
            proposed.append(target)
        values = proposed
        decision.append(policy)
        replay.append(chosen)
    value = _dot(start,values)
    occupancy = [list(map(str,start))]
    ledger = []
    for t, actions in enumerate(reversed(replay)):
        ledger.append(d**t*_dot(start,[v for v,_ in actions]))
        start = [_dot(start,[row[j] for _,row in actions]) for j in range(n)]
        if sum(start) != 1:
            raise ArithmeticError("Policy loses probability mass")
        occupancy.append(list(map(str,start)))
    ledger.append(d**horizon*_dot(start,_vector(terminal,n)))
    if sum(ledger) != value:
        raise ArithmeticError("Forward and backward values differ")
    return dict(states=states, unit=unit,sense=sense, value=str(value),policy=decision[::-1],
                first_tie_occupancy=occupancy,discounted_contributions=list(map(str,ledger)),
                scope="known transition laws, observed state, finite horizon, additive objective")


def _tables(a,b):
    n,m = len(a),len(a[0]) if a else 0
    if n*m < 1 or n*m > 20000 or n!=len(b):
        raise ValueError("Use two complete, aligned payoff matrices")
    return [[_vector(row,m) for row in table] for table in (a,b)]


def _br(payoffs):
    top = max(payoffs)
    return [k for k,v in enumerate(payoffs) if v==top]


def _cut(when_first, when_second):
    # Partition an opponent's probability by the sign of a payoff difference.
    points = {Q(0),Q(1)}
    if when_first != when_second:
        switch = when_second/(when_second-when_first)
        if 0 < switch < 1:
            points.add(switch)
    v = sorted(points)
    return sorted(points | {(a+b)/2 for a,b in zip(v,v[1:])})


def simultaneous(row_payoff, column_payoff, *, units):
    """Pure Nash equilibria for both players maximizing. In 2x2 games
    give mixed witnesses from each best-response region, not every point.
    Indices start at zero. Strategies are independent.
    """
    a,b = _tables(row_payoff,column_payoff)
    if len(units)!=2 or isinstance(units,str):
        raise ValueError("Provide units separately for each player")
    n,m = len(a),len(a[0])
    rows = [_br(v) for v in zip(*a)]
    cols = [_br(v) for v in b]
    pure = [[i,j] for i,j in product(range(n),range(m)) if i in rows[j] and j in cols[i]]
    candidates = []
    if n == m == 2:
        grid_p = _cut(b[0][0]-b[0][1],b[1][0]-b[1][1])
        grid_q = _cut(a[0][0]-a[1][0],a[0][1]-a[1][1])
        for p,q in product(grid_p,grid_q):
            if p in (0,1) and q in (0,1):
                continue
            u,v = [p,1-p],[q,1-q]
            ar = [_dot(r,v) for r in a]
            bc = [_dot(u,c) for c in zip(*b)]
            income = [_dot(u,ar),_dot(v,bc)]
            if income == [max(ar),max(bc)]:
                candidates.append(dict(row=list(map(str,u)),column=list(map(str,v)),
                                       earned=list(map(str,income))))
    return dict(units=list(map(_unit,units)), pure=pure, mixed_witnesses=candidates,
                best_row=rows,best_column=cols,
                scope="pure plus 2x2 mixed witnesses" if n==m==2 else "pure only. Mixed strategies not tested")


def commitment(leader_payoff, follower_payoff, *, units):
    """Observed pure commitment. Follower maximizes, keeping all best replies.
    Report both extreme tie conventions, never silently select one.
    """
    a,b = _tables(leader_payoff,follower_payoff)
    if len(units)!=2 or isinstance(units,str):
        raise ValueError("Supply leader and follower units")
    replies = [_br(v) for v in b]
    cases = {}
    for key, fn in [("optimistic",max),("pessimistic",min)]:
        values = [fn(a[i][j] for j in replies[i]) for i in range(len(a))]
        choices = _br(values)
        cases[key] = dict(leader=choices,value=str(max(values)),each=list(map(str,values)),
                          outcomes=[[i,j] for i in choices for j in replies[i] if a[i][j]==values[i]])
    return dict(units=list(map(_unit,units)), follower_best=replies,**cases,
                tied_response_matters=cases["optimistic"]["each"]!=cases["pessimistic"]["each"],
                scope="finite pure leader commitments and exact follower maximization")


def shares(players, coalitions, *, interpretation, unit):
    """Shapley allocation for all 2^n observed or modeled coalition values.

    Every record is {members, value}. For gains test coalition lower bounds.
    For costs test upper bounds instead. Feasible transfers are unrestricted.
    Core membership of this split and existence of some stable split differ.
    """
    _unit(unit)
    n = len(players)
    if (not isinstance(players,list) or not 1 <= n <= 13 or len(set(map(_unit,players))) != n
            or len(coalitions) != 2**n or interpretation not in {"gain","cost"}):
        raise ValueError("Specify 1-13 players and a complete gain or cost game")
    bits = {p:1<<j for j,p in enumerate(players)}
    worth = {}
    for r in coalitions:
        if (set(r) != {"members","value"} or not isinstance(r["members"],list)
                or len(set(r["members"]))!=len(r["members"]) or set(r["members"])-set(players)):
            raise ValueError("Supply known, distinct coalition members")
        mask = sum(bits[p] for p in r["members"])
        if mask in worth:
            raise ValueError("Duplicate coalition")
        worth[mask] = _number(r["value"])
    if worth[0] != 0:
        raise ValueError("Specify values relative to the empty coalition with value zero")
    weights = [Q(1,n*comb(n-1,j)) for j in range(n)]
    pieces = {p:[Q() for _ in range(n)] for p in players}
    for mask,v in worth.items():
        size = mask.bit_count()
        for p,bit in bits.items():
            if not mask & bit:
                pieces[p][size] += weights[size]*(worth[mask|bit]-v)
    allocation = {p:sum(x) for p,x in pieces.items()}
    if sum(allocation.values()) != worth[2**n-1]:
        raise ArithmeticError("Grand total mismatch")
    direction = 1 if interpretation=="gain" else -1
    violations, gap, witness = 0,Q(),None
    for mask,v in sorted(worth.items()):
        members = [p for p in players if bits[p]&mask]
        assigned = sum(allocation[p] for p in members)
        delta = direction*(v-assigned)
        if delta>0:
            violations += 1
            if delta>gap:
                gap = delta
                witness = dict(members=members,own=str(v),assigned=str(assigned))
    return dict(unit=unit, interpretation=interpretation, grand_total=str(worth[2**n-1]),
                allocation={p:str(v) for p,v in allocation.items()},
                by_predecessor_count={p:list(map(str,v)) for p,v in pieces.items()},
                in_core=not violations, blocking_count=violations,largest_violation=str(gap),
                witness=witness, scope="core test of this transferable allocation only")
