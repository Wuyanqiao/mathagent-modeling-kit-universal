"""Auditable graph calculations. Labels are distinct strings, including isolates.

Use one meaning of the edge numbers per analysis. In particular, a travel
time is not a friendship strength or a channel capacity. No input edges
are silently merged or symmetrized.
"""
from __future__ import annotations

from itertools import combinations, permutations
import math
import random

import networkx as nx


def _number(x, name="weight"):
    if type(x) not in (float, int) or not math.isfinite(x):
        raise ValueError(f"Expected a finite {name}")
    return x


def _integer(x, name, lower=0):
    if type(x) is not int or (lower is not None and x < lower):
        raise ValueError(f"Invalid integer {name}")
    return x


def _graph(nodes, edges, directed=False, meaning="distance"):
    if (not isinstance(nodes, (list, tuple)) or len(nodes) < 2
            or not all(isinstance(v, str) and v.strip() == v and v for v in nodes)
            or len(set(nodes)) != len(nodes) or type(directed) is not bool):
        raise ValueError("Name all nodes with distinct nonempty strings and specify direction")
    g = nx.DiGraph() if directed else nx.Graph()
    g.add_nodes_from(sorted(nodes))
    for e in edges:
        if len(e) != (4 if meaning == "flow" else 3):
            raise ValueError("Use edge triples or (tail, head, capacity, cost) for flows")
        a, b, x, *tail = e
        if a not in g or b not in g or a == b or g.has_edge(a, b):
            raise ValueError("Check endpoints, loops and duplicate or parallel links")
        if meaning == "flow":
            g.add_edge(a, b, capacity=_integer(x, "capacity"), weight=_integer(tail[0], "cost", None))
        else:
            w = _number(x, meaning)
            if meaning == "strength" and w <= 0:
                raise ValueError("Use strictly positive interaction strengths")
            g.add_edge(a, b, weight=w)
    return g


def _same(a, b):
    if type(a) is int and type(b) is int:
        return a == b
    return math.isclose(a, b, rel_tol=1e-11, abs_tol=1e-13)


def paths(nodes, edges, *, directed=False, origin=None, target=None, crosscheck=True):
    """All-pairs shortest distances on edges (u,v,length). Include isolates.

    For nonnegative lengths use Dijkstra, otherwise directed Bellman-Ford.
    Cross-check with Floyd-Warshall. Mean distance uses reachable distinct
    pairs only. Unreachable is null. The clustering coefficient is explicitly
    unweighted on undirected graphs, with degree <2 contributing zero.
    """
    g = _graph(nodes, edges, directed)
    negative = any(d["weight"] < 0 for _, _, d in g.edges(data=True))
    if negative and (not directed or nx.negative_edge_cycle(g, weight="weight")):
        raise ValueError("Negative cycle: finite shortest walks do not exist for all reachable pairs")
    if (origin is None) != (target is None) or origin is not None and (origin not in g or target not in g):
        raise ValueError("Name both endpoints or neither")
    if type(crosscheck) is not bool:
        raise ValueError("Provide a boolean crosscheck switch")
    method = "bellman-ford" if negative else "dijkstra"
    dist = dict(nx.shortest_path_length(g, weight="weight", method=method))
    if crosscheck:
        oracle = nx.floyd_warshall(g, weight="weight")
        for a in g:
            for b in g:
                if not _same(dist[a].get(b, math.inf), oracle[a][b]):
                    raise ArithmeticError(f"Independent distance check failed for {a}, {b}")
    pairs = list((permutations if directed else combinations)(g, 2))
    reach = [dist[a][b] for a, b in pairs if b in dist[a]]
    if not all(math.isfinite(v) for v in reach):
        raise ArithmeticError("Distance overflow")
    selected = None
    if origin is not None and target in dist[origin]:
        route = nx.shortest_path(g, origin, target, weight="weight", method=method)
        length = sum(g[a][b]["weight"] for a, b in zip(route, route[1:]))
        if not _same(length, dist[origin][target]):
            raise ArithmeticError("Returned route and shortest distance disagree")
        selected = dict(nodes=route, distance=length)
    return dict(nodes=list(g), algorithm=method, floyd_checked=crosscheck, route=selected,
                distances=[[dist[i].get(j) for j in g] for i in g],
                reachable=len(reach), denominator=len(pairs), total=math.fsum(reach),
                mean_reachable=math.fsum(reach)/len(reach) if reach else None,
                mean_local_clustering=None if directed else nx.average_clustering(g, count_zeros=True))


def forest(nodes, edges):
    """Minimum spanning forest on undirected edge costs; verify by exchange.

    A non-tree edge cheaper than the largest tree edge on its path disproves
    optimality. A zero exchange gap witnesses a tie (to numerical precision).
    """
    g = _graph(nodes, edges, meaning="cost")
    tree = nx.minimum_spanning_tree(g, algorithm="kruskal", weight="weight")
    components = sorted(sorted(group) for group in nx.connected_components(g))
    if (tree.number_of_edges() != len(g)-len(components) or not nx.is_forest(tree)
            or sorted(sorted(group) for group in nx.connected_components(tree)) != components):
        raise ArithmeticError("Spanning forest invariant failed")
    exchange = []
    for i, j, w in g.edges(data="weight"):
        if tree.has_edge(i, j):
            continue
        path = nx.shortest_path(tree, i, j)
        heavy = max(tree[u][v]["weight"] for u, v in zip(path, path[1:]))
        if w < heavy and not _same(w, heavy):
            raise ArithmeticError("A strictly cheaper exchange exists")
        exchange.append([i, j, w-heavy, _same(w, heavy)])
    kept = sorted([a, b, d] for a, b, d in tree.edges(data="weight"))
    return dict(components=components, connected=len(components) == 1, total=sum(e[2] for e in kept),
                edges=kept, unique_to_tolerance=not any(r[-1] for r in exchange),
                min_exchange_gap=min((r[2] for r in exchange), default=None),
                ties=[r[:2] for r in exchange if r[-1]])


def check_flow(nodes, edges, source, sink, flows):
    """Check finite directed integer flows and compute dual witnesses.

    'flows' has one nonnegative value per edge in input order. Negative
    costs and antiparallel edges are allowed. Bellman-Ford starts at zero
    at every vertex, thus checks for improving cycles even off the s-t path.
    """
    g = _graph(nodes, edges, directed=True, meaning="flow")
    if source not in g or sink not in g or sink == source or len(flows) != len(edges):
        raise ValueError("Check source, sink and one value per edge")
    balance = dict.fromkeys(g, 0)
    residual = []
    cost = 0
    for (a, b, cap, price), v in zip(edges, flows):
        if _integer(v, "flow") > cap:
            raise ValueError("Capacity exceeded")
        balance[a] += v
        balance[b] -= v
        cost += v*price
        if v < cap:
            residual.append((a, b, price))
        if v > 0:
            residual.append((b, a, -price))
    value = balance[source]
    if value < 0 or balance[sink] != -value or any(balance[u] for u in g if u not in {source, sink}):
        raise ValueError("Flow conservation failed")
    reach = {source}
    potential = dict.fromkeys(g, 0)
    for _ in g:
        changed = False
        for a, b, cost_per in residual:
            if a in reach:
                reach.add(b)
            if potential[a]+cost_per < potential[b]:
                potential[b] = potential[a]+cost_per
                changed = True
    cut = sum(cap for a, b, cap, _ in edges if a in reach and b not in reach)
    if sink not in reach and cut != value:
        raise ArithmeticError("Flow value does not equal cut")
    return dict(value=value, cost=cost, node_net_out=balance, maximum=sink not in reach,
                min_cost_at_value=not changed, potential=potential if not changed else None,
                cut_capacity=cut if sink not in reach else None, reachable=sorted(reach))


def flow(nodes, edges, *, source, sink, amount=None):
    """Maximum flow plus minimum cost at given amount (default maximum).

    Edge quadruples: tail, head, nonnegative integer capacity, integer price
    per unit. Negative-cost circulations may appear. State explicitly whether
    they are physically meaningful before adopting this model.
    """
    g = _graph(nodes, edges, directed=True, meaning="flow")
    if source not in g or sink not in g or sink == source:
        raise ValueError("Choose two distinct existing endpoints")
    max_value, plan = nx.maximum_flow(g, source, sink)
    max_flows = [plan[i][j] for i, j, _, _ in edges]
    cert = check_flow(nodes, edges, source, sink, max_flows)
    if not cert["maximum"] or cert["value"] != max_value:
        raise ArithmeticError("Missing maximum-flow certificate")
    value = max_value if amount is None else _integer(amount, "requested amount")
    answer = dict(feasible=value <= max_value, amount=value, maximum=max_value,
                  maximum_plan=max_flows, cut_side=cert["reachable"], cut_capacity=cert["cut_capacity"])
    if value > max_value:
        return dict(answer, cost=None, flows=None, optimality=None)
    g.nodes[source]["demand"] = -value
    g.nodes[sink]["demand"] = value
    cost, plan = nx.network_simplex(g)
    vals = [plan[i][j] for i, j, _, _ in edges]
    check = check_flow(nodes, edges, source, sink, vals)
    if not check["min_cost_at_value"] or check["value"] != value or check["cost"] != cost:
        raise ArithmeticError("Negative residual cycle or incorrect flow or objective")
    return dict(answer, cost=cost, flows=vals, optimality=check)


def communities(nodes, edges, *, seeds=(0, 1, 2, 3), resolution=1.0):
    """Run weighted Louvain repeatedly, treating edge numbers as strengths.

    Recompute modularity from internal edge mass and weighted degree. Report
    all distinct partitions, including isolates. No global optimum claim.
    """
    g = _graph(nodes, edges, meaning="strength")
    if (not seeds or len(set(seeds)) != len(seeds) or _number(resolution) <= 0
            or not g.number_of_edges()):
        raise ValueError("Need positive total strength, distinct seeds and positive resolution")
    m = sum(d for i, j, d in g.edges(data="weight"))
    reports = []
    for seed in seeds:
        groups = nx.community.louvain_communities(g, seed=_integer(seed, "seed"), resolution=resolution)
        value = nx.community.modularity(g, groups, resolution=resolution)
        ref = 0.
        for group in groups:
            inside = sum(w for a, b, w in g.edges(data="weight") if a in group and b in group)
            incident = sum(d for _, d in g.degree(group, weight="weight"))
            ref += inside/m - resolution*(incident/(2*m))**2
        if not _same(value, ref):
            raise ArithmeticError("Inconsistent modularity")
        reports.append(dict(seed=seed, modularity=float(ref), partition=sorted(sorted(c) for c in groups)))
    return dict(weight="strength", resolution=resolution, reports=reports,
                best=max(reports, key=lambda row: row["modularity"]),
                distinct=len({tuple(map(tuple, row["partition"])) for row in reports}),
                method="Louvain heuristic. Stability over seeds is not proof of a unique partition.")


def _service(g, denominator):
    # Original pairs are the population, including lost endpoints. A route
    # between only two survivors cannot make the whole network look healthy.
    connected = 0
    efficiency = 0.
    distance = 0
    for a, row in nx.all_pairs_dijkstra_path_length(g):
        for b, d in row.items():
            if a < b:
                connected += 1
                distance += d
                efficiency += 1/d
    return dict(giant=max((len(c) for c in nx.connected_components(g)), default=0),
                reachable=connected, fraction_reachable=connected/denominator,
                efficiency=efficiency/denominator,
                mean_reachable=distance/connected if connected else None)


def _loads(g):
    # One unit per connected pair. Divide ties over shortest paths.
    return nx.betweenness_centrality(g, normalized=False, weight="weight", endpoints=False)


def _cascade(g, removed, capacities, den, details):
    trial = g.copy()
    trial.remove_nodes_from(removed)
    fallen = []
    if capacities is not None:
        while trial.number_of_nodes() > 2:
            load = _loads(trial)
            lost = [u for u, w in load.items() if w > capacities[u] and not _same(w, capacities[u])]
            if not lost:
                break
            fallen.append([dict(node=u, load=load[u], capacity=capacities[u]) for u in sorted(lost)])
            trial.remove_nodes_from(lost)
    record = _service(trial, den)
    record.update(direct=len(removed), secondary=sum(map(len, fallen)), survivors=len(trial))
    if details:
        record.update(removed=removed, waves=fallen)
    return record


def resilience(nodes, edges, *, counts, trials, seed, targeting="degree", margin=None, reserve=0):
    """Undirected attack and random failure at the SAME outage counts.

    Use positive integer distances, not strengths. Static targeting uses
    descending initial degree or shortest-path load with node-ID tie-break.
    Each random trial draws a permutation, then uses its prefixes for the
    nested shock sizes. All shocks start from the intact graph. If margin
    is specified, freeze capacity_i=(1+margin)*initial_load_i+reserve and
    synchronously remove overloaded nodes to closure. Unit demand between
    surviving endpoints is split evenly across shortest paths. Zero load
    implies zero capacity if reserve=0. The model is a stress scenario.
    """
    import numpy as np
    g = _graph(nodes, edges)
    for a, b, d in edges:
        _integer(d, "positive integer distance", 1)
    counts = list(counts)
    if (not counts or not all(type(n) is int and 0 <= n <= len(g) for n in counts)
            or sorted(set(counts)) != counts or targeting not in ("degree", "load")):
        raise ValueError("Use strictly increasing outage counts and degree or load")
    _integer(trials, "trial count", 2)
    rng = random.Random(_integer(seed, "seed"))
    if (_number(reserve) < 0 or (margin is not None and _number(margin) < 0)
            or margin is None and reserve):
        raise ValueError("Provide nonnegative headroom for cascades")
    loads = _loads(g)
    capacities = None if margin is None else {u: (1+margin)*w+reserve for u, w in loads.items()}
    if capacities is not None and not all(math.isfinite(w) for w in capacities.values()):
        raise ValueError("Capacity overflow")
    scores = dict(g.degree()) if targeting == "degree" else loads
    order = sorted(g, key=lambda u: (-scores[u], u))
    den = math.comb(len(g), 2)
    baseline = _service(g, den)
    target = [_cascade(g, order[:k], capacities, den, True) for k in counts]
    null = [[] for _ in counts]
    for _ in range(trials):
        attack = rng.sample(list(g), len(g))
        for j, k in enumerate(counts):
            null[j].append(_cascade(g, attack[:k], capacities, den, False))
    def summarize(sample):
        values = np.array(sample)
        return dict(mean=float(values.mean()), sd=float(values.std(ddof=1)),
                    range95=np.quantile(values, [.025, .975]).tolist())
    curves = []
    for k, row, records in zip(counts, target, null):
        metrics = {key: summarize([s[key] for s in records])
                   for key in ("giant", "efficiency", "fraction_reachable", "secondary", "survivors")}
        curves.append(dict(count=k, targeted=row, random=metrics,
                           efficiency_deficit=metrics["efficiency"]["mean"]-row["efficiency"]))
    return dict(nodes=len(g), pairs=den, targeting=targeting, baseline=baseline, rank=order,
                loads=loads, capacities=capacities, curves=curves, trials=trials, seed=seed,
                interpretation="Disconnected or lost pairs contribute zero. Range95 is the empirical "
                               "range of simulated outcomes, not a confidence interval for the mean. "
                               "Rerouting and overload assumptions require external validation.")
