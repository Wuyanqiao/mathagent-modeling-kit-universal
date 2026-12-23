"""Precedence-only schedules, exact integer crashing and path-switch risk.

Finish-to-start, zero lag, unlimited resources. Dates are elapsed durations
from a common origin. Include dummy milestones explicitly if needed.
"""
from __future__ import annotations

from fractions import Fraction as F
from graphlib import TopologicalSorter


def _duration(v):
    if type(v) not in (int,float,str) or len(str(v))>40:
        raise ValueError("Specify a finite rational duration")
    if isinstance(v,str) and set(v)-set("0123456789./"):
        raise ValueError("Use decimals or exact fractions")
    t=F(str(v))
    if t<0 or max(t.numerator,t.denominator)>10**36:
        raise ValueError("Use nonnegative bounded durations")
    return t


def _graph(tasks):
    if (not isinstance(tasks,dict) or not 1<=len(tasks)<=1500 or
            any(not isinstance(k,str) or not k.strip() for k in tasks)):
        raise ValueError("Supply a map of task names")
    before={}
    after={k:[] for k in sorted(tasks)}
    d={}
    for k in after:
        row=tasks[k]
        if not isinstance(row,dict) or set(row)-{"after","duration"}:
            raise ValueError("Each activity has duration and optional after")
        pred=row.get("after",[])
        if not isinstance(pred,list) or len(set(pred))!=len(pred) or not set(pred)<=tasks.keys():
            raise ValueError("Unknown, repeated or malformed predecessor")
        before[k]=sorted(pred)
        for p in pred:
            after[p].append(k)
        d[k]=_duration(row["duration"])
    if sum(map(len,before.values()))>50000:
        raise ValueError("Reduce redundant dependencies")
    order=list(TopologicalSorter(before).static_order())
    return order,before,after,d


def _longest(order,before,after,d):
    end={}
    paths={}
    parent={}
    for k in order:
        pred=before[k]
        start=max((end[i] for i in pred),default=0)
        end[k]=start+d[k]
        tied=[i for i in pred if end[i]==start]
        paths[k]=sum(paths[i] for i in tied) if tied else 1
        parent[k]=tied[0] if tied else None
    finish=max(end.values())
    last=[k for k in order if end[k]==finish and not after[k]]
    count=sum(paths[k] for k in last)
    path=[last[0]]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    latest={}
    tails={}
    for k in reversed(order):
        due=min((latest[j] for j in after[k]),default=finish)
        latest[k]=due-d[k]
        tails[k]=sum(tails[j] for j in after[k] if latest[j]==due) if after[k] else 1
    through={k:paths[k]*tails[k] if end[k]==latest[k]+d[k] else 0 for k in order}
    return finish,count,path[::-1],through,end,latest


def _number(x):
    return int(x) if x.denominator==1 else str(x)


def schedule(tasks, unit, deadline=None):
    """Return exact times, total and free float, one longest path and the
    number of critical paths through each task, counting ties and dummies.
    A deadline shifts contractual slack. It never redefines criticality.
    """
    if not isinstance(unit,str) or not unit.strip():
        raise ValueError("Specify the common time unit")
    order,b,a,d=_graph(tasks)
    finish,n,path,through,end,latest=_longest(order,b,a,d)
    delta=None if deadline is None else _duration(deadline)-finish
    rows={}
    for k in order:
        start=end[k]-d[k]
        slack=latest[k]-start
        free=min((end[t]-d[t] for t in a[k]),default=finish)-end[k]
        rows[k]=dict(start=_number(start),end=_number(end[k]),latest_start=_number(latest[k]),
                     latest_end=_number(latest[k]+d[k]),slack=_number(slack),free_float=_number(free),
                     deadline_slack=None if delta is None else _number(delta+slack),
                     critical_paths=through[k])
    return dict(duration=_number(finish),unit=unit,activities=rows,critical_path_count=n,
                one_path=path,mandatory=sorted(k for k in order if through[k]==n),
                deadline_slack=None if delta is None else _number(delta))


def scenarios(tasks, unit, deadline, cases, basis):
    """Compute the longest path in each supplied joint scenario. Contrast
    with using just one baseline path on the SAME scenarios. Each case has
    the full durations mapping and optional probability (all or none).
    Probability statements are conditional on this discrete joint law.
    """
    if not isinstance(basis,str) or not basis.strip() or not cases or len(cases)>100000:
        raise ValueError("Provide a joint scenario basis and explicit scenarios")
    order,b,a,d=_graph(tasks)
    if len(cases)*(len(d)+sum(map(len,b.values())))>4_000_000:
        raise ValueError("Reduce joint scenario size")
    baseline=schedule(tasks,unit)
    deadline=_duration(deadline)
    path=baseline["one_path"]
    critical=dict.fromkeys(order,F(0))
    fixed_success=success=switched=duration=error=weight=F(0)
    distribution={}
    weighted="probability" in cases[0]
    for item in cases:
        if (set(item)!=({"durations","probability"} if weighted else {"durations"})
                or set(item["durations"])!=set(d)):
            raise ValueError("Provide the same complete activities and weighting for each scenario")
        prob=_duration(item["probability"]) if weighted else F(1,len(cases))
        weight+=prob
        actual={k:_duration(v) for k,v in item["durations"].items()}
        finish,_,_,through,_,_=_longest(order,b,a,actual)
        fixed=sum(actual[k] for k in path)
        fixed_success+=prob*(fixed<=deadline)
        success+=prob*(finish<=deadline)
        switched+=prob*(finish>fixed)
        duration+=prob*finish
        error+=prob*(finish-fixed)
        distribution[finish]=distribution.get(finish,F(0))+prob
        for k in through:
            if through[k]:
                critical[k]+=prob
    if weight!=1:
        raise ValueError("Probabilities must sum to one exactly")
    cdf=F(0)
    for t,mass in sorted(distribution.items()):
        cdf+=mass
        if cdf>=F(19,20):
            break
    return dict(basis=basis,unit=unit,scenarios=len(cases),reference_path=path,
                reference_ties=baseline["critical_path_count"],deadline=_number(deadline),
                probability_by_deadline=float(success),fixed_path_probability=float(fixed_success),
                false_assurance=float(fixed_success-success),strict_path_switch=float(switched),
                expected_delay_vs_fixed=float(error),expected_duration=float(duration),
                quantile_95=_number(t),criticality_including_ties={k:float(p) for k,p in critical.items()})


def _crash_data(tasks, compress, deadline, cost_unit):
    order,b,a,d=_graph(tasks)
    if (not isinstance(cost_unit,str) or not cost_unit.strip() or not isinstance(compress,dict)
            or not compress.keys()<=tasks.keys() or type(deadline) is not int or not 0<=deadline<=10**10
            or any(type(row["duration"]) is not int or row["duration"]>10**8 for row in tasks.values())):
        raise ValueError("Use nonnegative integer time ticks, a cost unit and known activity IDs")
    room={}
    cost={}
    for k in order:
        r=compress.get(k,dict(minimum=int(d[k]),unit_cost=0))
        if (set(r)!={"minimum","unit_cost"} or type(r["minimum"]) is not int or type(r["unit_cost"]) is not int
                or not 0<=r["minimum"]<=d[k] or not 0<=r["unit_cost"]<=10**8):
            raise ValueError("Each crashable activity requires integral minimum and nonnegative unit_cost")
        room[k]=int(d[k])-r["minimum"]
        cost[k]=r["unit_cost"]
    return order,b,a,{k:int(v) for k,v in d.items()},room,cost


def check_crash(tasks, unit, deadline, compress, cost_unit, savings, path_flow):
    """Certify a compression schedule using nonnegative integer flow.

    Send q units of price through source-to-sink paths. Then every schedule
    meeting deadline D saves at least sum(d_i*f_i)-D*q weighted time.
    A unit of compression on task i costs c_i. Subtract at most
    (f_i-c_i)_+ times its room to get a valid lower bound on money.
    """
    order,b,a,d,room,cost=_crash_data(tasks,compress,deadline,cost_unit)
    if (set(savings)!=set(order) or
            any(type(t) is not int or not 0<=t<=room[k] for k,t in savings.items())):
        raise ValueError("Include integral compression for every activity")
    if set(path_flow)!=set(order):
        raise ValueError("All activities need an explicit outgoing price map")
    f={}
    for k in order:
        out=path_flow[k]
        if (set(out)!=set(a[k] or [""]) or
                any(type(t) is not int or t<0 for t in out.values())):
            raise ValueError("Invalid price flow")
        f[k]=sum(out.values())
        if b[k] and f[k]!=sum(path_flow[i][k] for i in b[k]):
            raise ValueError("Prices do not conserve flow")
    q=sum(f[k] for k in order if not b[k])
    lower=sum(f[k]*d[k]-max(0,f[k]-cost[k])*room[k] for k in order)-q*deadline
    total=sum(savings[k]*cost[k] for k in order)
    actual={k:dict(duration=d[k]-savings[k],after=b[k]) for k in order}
    plan=schedule(actual,unit,deadline)
    on_time=plan["duration"]<=deadline
    return dict(feasible=on_time,cost=total,cost_unit=cost_unit,lower_bound=lower,plan=plan,
                optimal=on_time and total==lower,certificate=dict(savings=savings,path_flow=path_flow))


def crash(tasks, unit, deadline, compress, cost_unit):
    """Least linear crash cost. Include minimum and unit_cost for each
    adjustable task. Integer times and costs. Split each activity into
    start/end events so the LP has a network matrix with unit columns.
    Accept only if an exact primal and price certificate can be recovered.
    """
    from scipy.optimize import linprog
    from scipy.sparse import coo_matrix
    order,b,a,d,room,cost=_crash_data(tasks,compress,deadline,cost_unit)
    fast=schedule({k:dict(duration=d[k]-room[k],after=b[k]) for k in order},unit,deadline)
    if fast["duration"]>deadline:
        return dict(feasible=False,fastest=fast,cost=None,cost_unit=cost_unit,lower_bound=None,optimal=None,reason="unattainable_even_at_minima")
    n=len(order)
    index={k:i for i,k in enumerate(order)}
    row=[]
    col=[]
    data=[]
    rhs=[]
    outgoing={k:{} for k in order}
    def add(terms,r):
        for j,v in terms:
            row.append(len(rhs))
            col.append(j)
            data.append(v)
        rhs.append(r)
    for k,i in index.items():
        add([(i,1),(i+n,-1),(i+2*n,-1)],-d[k])
        for t in a[k] or [""]:
            outgoing[k][t]=len(rhs)
            if t:
                add([(i+n,1),(index[t],-1)],0)
            else:
                add([(i+n,1)],deadline)
        if not b[k]:
            # Explicit source row keeps the recovered dual balanced, even
            # when zero-duration source activities share the same start.
            add([(i,-1)],0)
    mat=coo_matrix((data,(row,col)),shape=(len(rhs),3*n)).tocsr()
    result=linprog([0]*(2*n)+list(cost.values()),A_ub=mat,b_ub=rhs,
                   bounds=[(None,None)]*(2*n)+[(0,room[k]) for k in order],method="highs-ds")
    if not result.success:
        raise ArithmeticError("Unable to recover a witnessed optimum")
    price={k:{t:round(-result.ineqlin.marginals[i]) for t,i in p.items()} for k,p in outgoing.items()}
    savings={k:round(result.x[i+2*n]) for k,i in index.items()}
    proof=check_crash(tasks,unit,deadline,compress,cost_unit,savings,price)
    if not proof["optimal"]:
        raise ArithmeticError("Rejecting floating-point solution without an exact certificate")
    return proof
