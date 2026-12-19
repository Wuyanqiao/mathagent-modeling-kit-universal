"""Exact small discrete convex-cost flows with optional minimum orders.

Positive supply means required net outflow. On arc e, sending the j-th integer
unit costs first+(j-1)*step. A setup cost is paid once for positive flow.
Minimum orders are optional unless required=True. Integral input units only.
The solver enumerates decisions to open arcs. For each decision it exports
either a separating cut or a flow and feasible residual prices. The separate
checker verifies the certificates in the original compact graph, without a
solver or unit-arc expansion.
"""
from __future__ import annotations

from itertools import product


def _int(v):
    if type(v) is not int or abs(v)>10**12:
        raise ValueError("Use bounded integer quanta for flow and cost")
    return v


def _graph(supply, arcs):
    if not isinstance(supply,dict) or not supply or not all(isinstance(k,str) and k.strip() for k in supply):
        raise ValueError("Use named nodes including all transshipment points")
    if sum(_int(v) for v in supply.values()):
        raise ValueError("Balance total supply and demand explicitly")
    if not isinstance(arcs,list) or not arcs:
        raise ValueError("Supply a list of arcs")
    edges={}
    choices=[]
    for e in arcs:
        if not isinstance(e,dict) or set(e)-{"id","tail","head","capacity","first","step","setup","minimum","required"}:
            raise ValueError("Unexpected arc fields")
        k,u,v=e["id"],e["tail"],e["head"]
        if not isinstance(k,str) or not k.strip() or k in edges or u==v or u not in supply or v not in supply:
            raise ValueError("Require distinct IDs and valid endpoints")
        cap,first,step,setup,minimum=(_int(e.get(field,0)) for field in
                                       ["capacity","first","step","setup","minimum"])
        required=e.get("required",False)
        if ("first" not in e or "capacity" not in e or type(required) is not bool or step<0
                or not 0<=minimum<=cap or (required and not minimum)):
            raise ValueError("Check costs, nondecreasing marginals, bounds and required minimum")
        if cap and (setup or minimum>1) and not required:
            choices.append(k)
        edges[k]=(u,v,cap,first,step,setup,max(1,minimum) if required or k in choices else 0)
    if len(choices)>15:
        raise ValueError("Too many discrete activation choices for full enumeration")
    return edges,sorted(choices)


def _bounds(edges, choices, mask):
    active=dict(zip(choices,mask))
    return {k:(e[-1],e[2]) if active.get(k,1) else (0,0) for k,e in edges.items()}


def _net(supply, edges, bounds):
    b=supply.copy()
    for k,(u,v,*_) in edges.items():
        b[u]-=bounds[k][0]
        b[v]+=bounds[k][0]
    return b


def _cut(supply, edges, bounds):
    """Find an actual deficient cut in the compact network."""
    import networkx as nx
    b=_net(supply,edges,bounds)
    g=nx.DiGraph()
    src,tgt=object(),object()
    g.add_nodes_from([src,tgt,*b])
    for v,val in b.items():
        if val>0:
            g.add_edge(src,v,capacity=val)
        elif val<0:
            g.add_edge(v,tgt,capacity=-val)
    for k,(u,v,*_) in edges.items():
        lo,hi=bounds[k]
        g.add_edge(u,v,capacity=hi-lo+g.get_edge_data(u,v,{}).get("capacity",0))
    _,(left,_)=nx.minimum_cut(g,src,tgt)
    return sorted(v for v in b if v in left)


def _residual(edges, bounds, flow):
    for k,(u,v,_,c,d,*_) in edges.items():
        x=flow[k]
        lo,hi=bounds[k]
        if x<hi:
            yield u,v,c+x*d
        if x>lo:
            yield v,u,-c-(x-1)*d


def _prices(supply, edges, bounds, flow):
    price=dict.fromkeys(supply,0)
    for _ in supply:
        changed=False
        for u,v,w in _residual(edges,bounds,flow):
            if price[v]>price[u]+w:
                price[v]=price[u]+w
                changed=True
        if not changed:
            return price
    raise ArithmeticError("Residual negative cycle in reported solution")


def _check(supply, edges, bounds, cert):
    if set(cert)=={"cut"}:
        subset=set(cert["cut"])
        if not subset<=supply.keys():
            raise ValueError("Unknown node in cut")
        capacity=0
        for k,(u,v,*_) in edges.items():
            lo,hi=bounds[k]
            if u in subset and v not in subset:
                capacity+=hi
            if v in subset and u not in subset:
                capacity-=lo
        if sum(supply[v] for v in subset)<=capacity:
            raise ValueError("The cut does not prove infeasibility")
        return None
    if set(cert)!={"price","flow"}:
        raise ValueError("Provide either flow and prices or a cut")
    p,f=cert["price"],cert["flow"]
    if (set(p)!=set(supply) or set(f)!=set(edges) or
            any(type(x) is not int for x in [*p.values(),*f.values()])):
        raise ValueError("Wrong domains for integral flow or prices")
    b=supply.copy()
    cost=0
    for k,(u,v,_,c,d,a,_) in edges.items():
        x=f[k]
        lo,hi=bounds[k]
        if not lo<=x<=hi:
            raise ValueError("Activation or capacity violation")
        b[u]-=x
        b[v]+=x
        cost+=c*x+d*x*(x-1)//2+(a if x else 0)
    if any(b.values()):
        raise ValueError("Unbalanced solution")
    if any(w+p[u]-p[v]<0 for u,v,w in _residual(edges,bounds,f)):
        raise ValueError("A residual unit has negative reduced cost")
    return cost


def check(supply, arcs, choices, certificates):
    """Verify every binary activation and compare their exact costs. A fixed
    activation is optimal if every residual marginal has nonnegative reduced
    cost: any finite feasible change decomposes into balanced moves whose
    successive marginal costs can only increase.
    """
    e,order=_graph(supply,arcs)
    if choices!=order or not isinstance(certificates,dict) or len(certificates)!=2**len(order):
        raise ValueError("Missing or duplicated activation decisions")
    costs={}
    for mask in product((0,1),repeat=len(order)):
        key="b"+"".join(map(str,mask))
        if key not in certificates:
            raise ValueError("Missing activation "+key)
        costs[key]=_check(supply,e,_bounds(e,order,mask),certificates[key])
    optimum=min((v for v in costs.values() if v is not None),default=None)
    best=[k for k,v in costs.items() if v is not None and v==optimum]
    return dict(feasible=bool(best),optimum=optimum,optimal_activations=best,costs=costs,
                flow=certificates[best[0]]["flow"] if best else None,certified=True)


def minimize(supply, arcs):
    """Solve the integral model and return independently checkable certificates.

    supply is a node:net_supply mapping. Each arc has id, tail, head,
    capacity and first. Optional nonnegative step, minimum, required (bool)
    and setup. Name each arc even for parallel edges. Scale measured units
    explicitly before using this integer model.
    """
    import numpy as np
    from ortools.graph.python import min_cost_flow

    edges,choices=_graph(supply,arcs)
    n={v:i for i,v in enumerate(sorted(supply))}
    sizes=sum(cap if step else 1 for _,_,cap,_,step,*_ in edges.values())
    if (len(n)>2000 or sizes>200000 or (sizes+len(n))*(2**len(choices))>6_000_000
            or sum(cap*(abs(c)+step*cap) for _,_,cap,c,step,*_ in edges.values())>2**57
            or sum(abs(x) for x in supply.values())>2**55):
        raise ValueError("Model too large for complete enumeration and integral expansion")
    if any((abs(c)+step*cap)*(len(n)+1)>2**57 for _,_,cap,c,step,*_ in edges.values()):
        raise ValueError("Rescale integral costs")
    certificates={}
    for mask in product((0,1),repeat=len(choices)):
        key="b"+"".join(map(str,mask))
        bounds=_bounds(edges,choices,mask)
        b=_net(supply,edges,bounds)
        net=min_cost_flow.SimpleMinCostFlow()
        for v in n:
            net.set_node_supply(n[v],b[v])
        blocks={}
        constant=0
        for k in sorted(edges):
            u,v,_,c,d,a,_=edges[k]
            lo,hi=bounds[k]
            constant+=c*lo+d*lo*(lo-1)//2+(a if lo else 0)
            if hi==lo:
                continue
            if d:
                l=hi-lo
                blocks[k]=net.add_arcs_with_capacity_and_unit_cost(
                    np.full(l,n[u],dtype=np.int32),np.full(l,n[v],dtype=np.int32),
                    np.ones(l,dtype=np.int64),c+d*np.arange(lo,hi,dtype=np.int64))
            else:
                blocks[k]=net.add_arc_with_capacity_and_unit_cost(n[u],n[v],hi-lo,c)
        status=net.solve()
        if status==net.INFEASIBLE:
            certificates[key]=dict(cut=_cut(supply,edges,bounds))
        elif status==net.OPTIMAL:
            flow={k:z[0] for k,z in bounds.items()}
            for k,idx in blocks.items():
                flow[k]+=int(net.flows(idx).sum()) if isinstance(idx,np.ndarray) else net.flow(idx)
            cert=dict(flow=flow,price=_prices(supply,edges,bounds,flow))
            if _check(supply,edges,bounds,cert)!=constant+net.optimal_cost():
                raise ArithmeticError("Expanded and compact costs differ")
            certificates[key]=cert
        else:
            raise ArithmeticError(f"Unresolved activation {key}, solver status {status}")
    result=check(supply,arcs,choices,certificates)
    return dict(result,choices=choices,certificates=certificates)
