"""Fixed-quota incidence designs and independently checkable counting bounds.

Use for balanced experiments, paired reviews, or sharing instruments between runs.
The construction targets dispersion of pair exposure, not equality of outcomes.
"""
from collections import Counter, defaultdict
from itertools import combinations, product
from math import comb, prod
import time


def _profile(groups):
    if not isinstance(groups, dict) or not groups or not all(type(s) is str and s.strip() for s in groups):
        raise ValueError("Name the disjoint strata")
    parts = {}
    labels = {}
    for s, row in sorted(groups.items()):
        if not isinstance(row, dict) or set(row)!={"members","take"}:
            raise ValueError("Supply members and the quota per block")
        a,k = row["members"],row["take"]
        if (not isinstance(a, (tuple,list)) or type(k) is not int or not 1<=k<=len(a)
                or any(type(i) is not str or not i.strip() or i in labels for i in a)
                or len(a)!=len(set(a))):
            raise ValueError("Check positive quotas and disjoint unique names")
        parts[s] = (tuple(a),k)
        labels.update({i:s for i in a})
    if sum(k for _,k in parts.values())<2:
        raise ValueError("At least two distinct members per block")
    return parts, labels


def _range(total, bins):
    q, r = divmod(total, bins)
    return q, q+int(r>0), (bins-r)*comb(q,2)+r*comb(q+1,2)


def _summary(counts, total, bins):
    """Convex exchange: moving 1 from a to b with a>=b+2 removes a-b-1 collisions."""
    low, high, bound = _range(total, bins)
    hist=Counter(counts)
    if not counts or sum(counts)!=total or len(counts)!=bins:
        raise ArithmeticError("Incidence totals disagree")
    return dict(histogram={str(a):n for a,n in sorted(hist.items())}, total=total,
                count=bins,minimum=min(counts),maximum=max(counts),balanced_range=[low,high],
                collision_bound=bound,collisions=sum(comb(a,2) for a in counts))


def _categories(parts):
    for a,(x,k) in parts.items():
        if k>1:
            yield (a,a),comb(k,2),list(combinations(x,2))
        for b,(y,j) in parts.items():
            if a<b:
                yield (a,b),k*j,list(product(x,y))


def audit(groups, blocks):
    """Verify the design from block membership alone, including every unobserved pair.

    A block is a list of distinct member IDs. Every block has the same stratum
    quotas. Distinguish counting *pairs* repeated across blocks from counting one
    occurrence per pair of blocks that share at least two members.
    """
    parts,labels = _profile(groups)
    if not isinstance(blocks,(list,tuple)) or not blocks:
        raise ValueError("Supply nonempty blocks")
    quotas={s:k for s,(_,k) in parts.items()}
    n,k=len(blocks),sum(quotas.values())
    distinct=set()
    loads,pairs,triples=Counter(),Counter(),Counter()
    membership=defaultdict(list)
    for j,b in enumerate(blocks):
        if (not isinstance(b,(tuple,list)) or len(b)!=k or any(i not in labels for i in b)
                or len(set(b))!=k or Counter(labels[i] for i in b)!=quotas):
            raise ValueError(f"Block {j} violates quota, identity or uniqueness")
        u=tuple(sorted(b))
        if u in distinct:
            raise ValueError(f"Duplicate unordered block {j}")
        distinct.add(u)
        loads.update(u)
        pairs.update(combinations(u,2))
        triples.update(combinations(u,3))
        for i in u:
            membership[i].append(j)
    shared=Counter(pair for js in membership.values() for pair in combinations(js,2))
    hist=Counter(shared.values())
    hist[0]=comb(n,2)-len(shared)
    rows = {s:_summary([loads[i] for i in x],n*t,len(x)) for s,(x,t) in parts.items()}
    stats=[]
    for (a,b),per,possible in _categories(parts):
        d=_summary([pairs[tuple(sorted(h))] for h in possible], n*per, len(possible))
        stats.append(dict(groups=[a,b],**d))
    contacts=n*comb(k,2)
    common=sum(v*r for v,r in hist.items())
    coll=sum(comb(r,2)*v for r,v in hist.items())
    threes=sum(comb(r,3)*v for r,v in hist.items())
    lower=sum(d['collision_bound'] for d in stats)
    if not (common==sum(d['collisions'] for d in rows.values()) and
            coll==sum(d['collisions'] for d in stats) and
            threes==sum(comb(t,2) for t in triples.values()) and contacts==sum(pairs.values())):
        raise ArithmeticError("Row and column double counts disagree")
    return dict(size=n,width=k,load_by_member={i:loads[i] for i in sorted(labels)},
                load_strata=rows,pair_strata=stats,
                intersection_histogram={str(a):v for a,v in sorted(hist.items())},
                constant_pair_assignments=contacts,load_only_shared_sum=common,
                blocks_sharing_two_or_more=sum(v for r,v in hist.items() if r>=2),
                repeated_triples=threes,
                balanced_loads=all(d['collisions']==d['collision_bound'] for d in rows.values()),
                pair_collisions=coll,pair_lower_bound=lower,pair_bound_attained=coll==lower,
                scope="Bound on sum choose(pair exposure,2) under declared quotas. A shared triple "
                      "counts as three pairs. Total assignments are fixed and the sum of block "
                      "intersections depends only on loads. Neither criterion proves outcome fairness.")


def _factorization(x):
    m=len(x)-1
    for j in range(m):
        yield [(x[m],x[j])]+[(x[(j-i)%m],x[(j+i)%m]) for i in range(1,(m+1)//2)]


def _cross(parts):
    # Every within-stratum edge is in exactly one matching. Pairing two
    # matchings produces blocks that cannot repeat a triple.
    (a,_),(b,_)=parts.values()
    return [u+v for A,B in zip(_factorization(a),_factorization(b))
            for u,v in product(A,B)]


def _select(parts, choices, size, solve, triple_limit):
    """Choose blocks from a pool. Failure need not exclude designs outside the pool."""
    from ortools.sat.python import cp_model as cp
    model=cp.CpModel()
    targets={}
    for x,t in parts.values():
        for i in x:
            targets[(i,)]=_range(size*t,len(x))[:2]
    for _,t,pairs in _categories(parts):
        for pair in pairs:
            targets[tuple(sorted(pair))]=_range(size*t,len(pairs))[:2]
    incidence=defaultdict(list)
    flags=[model.new_bool_var(str(j)) for j in range(len(choices))]
    for flag,block in zip(flags,choices):
        for r in range(1,4 if triple_limit else 3):
            for sub in combinations(sorted(block),r):
                incidence[sub].append(flag)
    for key,(lo,hi) in targets.items():
        model.add_linear_constraint(sum(incidence[key]),lo,hi)
    if triple_limit:
        for sub,terms in incidence.items():
            if len(sub)==3 and len(terms)>1:
                model.add_at_most_one(terms)
    model.add(sum(flags)==size)
    result=solve(model,flags)
    return [b for j,b in enumerate(choices) if result[j]] if result else []


def _cyclic(x, k, size, solve, triple_limit):
    """Full translation orbits, optionally trimming disjoint blocks from one orbit."""
    from ortools.sat.python import cp_model as cp
    v = len(x)
    excess = (-size)%v
    if excess*k>v:
        return []

    def shift(b, j):
        return tuple(sorted((i+j)%v for i in b))

    def key(b):
        return min(shift(b,-j) for j in b)

    def multiplicity(a):
        return sum(shift(a,-j)==a for j in a)

    def orbit(a):
        return [shift(a,j) for j in range(v)]

    atoms=[]
    for t in combinations(range(1,v),k-1):
        b=(0,)+t
        if key(b)!=b or multiplicity(b)>1:
            continue
        if triple_limit:
            ids=[key(t) for t in combinations(b,3)]
            if len(set(ids))<len(ids) or any(multiplicity(u)>1 for u in ids):
                continue
        atoms.append(b)

    low, high, _ = _range(size*comb(k,2), comb(v,2))
    if not atoms:
        return []
    pair_classes={key(p) for p in combinations(range(v),2)}
    candidates=[]
    if not excess:
        candidates.append((None,[],{}))
    else:
        for b in atoms:
            removed=[]
            used=set()
            for t in orbit(b):
                if used.isdisjoint(t):
                    removed.append(t)
                    used.update(t)
                if len(removed)==excess:
                    break
            if len(removed)!=excess:
                continue
            lost=Counter(key(p) for a in removed for p in combinations(a,2))
            bounds={}
            for p,num in lost.items():
                bounds[p]=(low+1,high+int(num*multiplicity(p)==v))
            need=sum((bounds.get(t,(low,high))[0]-low)*(v//multiplicity(t)) for t in pair_classes)
            if (need>(size+excess)*comb(k,2)-comb(v,2)*low or
                    any(lo>hi for lo,hi in bounds.values())):
                continue
            candidates.append((b,removed,bounds))
            if len(candidates)>=16:
                break

    for anchor,removed,bounds in candidates:
        model=cp.CpModel()
        flags=[model.new_bool_var(str(i)) for i in range(len(atoms))]
        pairs, triples = defaultdict(list), defaultdict(list)
        for b, flag in zip(atoms,flags):
            for t in combinations(b,2):
                pairs[key(t)].append(flag)
            if triple_limit:
                for t in combinations(b,3):
                    triples[key(t)].append(flag)
            if b==anchor:
                model.add(flag==1)
        for p in sorted(pair_classes):
            model.add_linear_constraint(multiplicity(p)*sum(pairs[p]), *bounds.get(p,(low,high)))
        for vs in triples.values():
            model.add_at_most_one(vs)
        model.add(sum(flags)==(size+excess)//v)
        keep=solve(model, flags)
        if keep:
            return [tuple(x[i] for i in t) for b,f in zip(atoms,keep) if f
                    for t in orbit(b) if t not in removed]
    return []


def design(groups, size, *, seconds=10., avoid_triples=True, strategy="auto"):
    """Seek distinct blocks, balanced workloads and minimum pair collisions at once.

    groups maps labels to {"members":[ids],"take":k}. Exact attainment, when
    possible, is certified by re-counting all incidences. The search time covers
    construction and CP-SAT, excluding imports and final audit. Exhaustion or
    infeasibility of a restricted pool is not a certificate for the full problem.
    """
    from ortools.sat.python import cp_model as cp
    parts,labels=_profile(groups)
    if (type(size) is not int or size<1 or type(seconds) not in (int,float) or not 0<seconds<=600
            or type(avoid_triples) is not bool or strategy not in ("cyclic","matching","direct","auto")):
        raise ValueError("Check size, time budget, triple switch and strategy")
    k=sum(t for _,t in parts.values())
    cap=prod(comb(len(x),t) for x,t in parts.values())
    if size>cap:
        return dict(status="too_few_distinct_blocks",capacity=cap,blocks=[],audit=None,attempts=[])
    if len(labels)>128 or k>8 or size>3000:
        raise ValueError("Partition large designs or audit a proposed solution separately")
    start=time.monotonic()
    attempts=[]
    def solve(model, flags):
        left=seconds-(time.monotonic()-start)
        if left<=0:
            raise TimeoutError
        solver=cp.CpSolver()
        solver.parameters.num_workers=1
        solver.parameters.random_seed=1
        solver.parameters.max_time_in_seconds=left
        result=solver.solve(model)
        attempts.append(dict(strategy=stage,variables=len(flags),status=solver.status_name(result),
                             branches=solver.num_branches))
        if result==cp.MODEL_INVALID:
            raise ArithmeticError("Invalid CP model")
        if result in (cp.OPTIMAL,cp.FEASIBLE):
            return [solver.value(f) for f in flags]
        return []
    blocks=[]
    stages=("cyclic","matching","direct") if strategy=="auto" else (strategy,)
    for stage in stages:
        before=len(attempts)
        try:
            if stage=="cyclic" and len(parts)==1 and comb(len(labels)-1,k-1)<=30000:
                blocks=_cyclic(next(iter(parts.values()))[0],k,size,solve,avoid_triples)
            if (stage=="matching" and len(parts)==2 and all(t==2 for _,t in parts.values())
                    and len({len(x) for x,t in parts.values()})==1 and len(labels)%4==0
                    and len(labels)<=80):
                pool=_cross(parts)
                if len(pool)>=size:
                    blocks=_select(parts,pool,size,solve,avoid_triples)
            if stage=="direct" and cap*comb(k,2)<=120000:
                pool=[sum(seq,()) for seq in product(*(combinations(x,t) for x,t in parts.values()))]
                blocks=_select(parts,pool,size,solve,avoid_triples)
        except TimeoutError:
            attempts.append(dict(strategy=stage,status="budget_exhausted"))
            break
        if len(attempts)==before:
            attempts.append(dict(strategy=stage,status="not_applicable_or_pool_limited"))
        if blocks:
            break
    if not blocks:
        return dict(status="no_witness",capacity=cap,blocks=[],audit=None,attempts=attempts)
    report=audit(groups,blocks)
    if (len(blocks)!=size or not report["balanced_loads"] or not report["pair_bound_attained"]
            or (avoid_triples and report["repeated_triples"])):
        raise ArithmeticError("Rejected design after independent double count")
    return dict(status="pair_bound_attained",capacity=cap,blocks=list(map(list,blocks)),
                audit=report,attempts=attempts)
