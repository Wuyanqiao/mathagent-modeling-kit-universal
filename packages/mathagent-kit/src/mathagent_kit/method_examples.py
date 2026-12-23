"""Small, deliberately synthetic calls for a specific method, not validation data.

The public API only *returns text*. No user expressions or input files are
interpolated, imported or executed. The snippets run with a workspace's
_utils package, independently of this module.
"""
from __future__ import annotations

from pprint import pformat


def _planning(key, examples):
    if key == "opt_vrptw":
        return {k:v for k,v in examples["route_audit"].items() if k != "routes"}
    if key == "opt_eps_constraint":
        return examples["pareto_reference"]
    model = examples["linear_feasibility"]["model"]
    args = {"model": model}
    if key == "opt_lp":
        for var in model["variables"]:
            var.update(kind="continuous",tolerance=1e-8)
        model["rows"][0]["tolerance"] = 1e-8
    elif key == "opt_robust":
        args.update(rows={"load":dict(deviation={"a":2,"b":1},gamma=1.)})
    elif key == "opt_chance":
        args.update(max_probability=.25, scenarios=[
            dict(id=k,probability=p,limits=[dict(model["rows"][0],id="other",upper=b)])
            for k,p,b in [("low",.25,1),("high",.75,3)]])
    elif key == "opt_portfolio_cvar":
        model.update(sense="min",cost={"a":1,"b":2})
        args.update(tail_mass=.25,risk_weight=1.,loss_tolerance=1e-8,scenarios=[
            dict(id="up",probability=.8,loss={"a":1,"b":-1},offset=2),
            dict(id="down",probability=.2,loss={"a":-7,"b":-4},offset=9)])
    elif key == "opt_stochastic":
        model.update(sense="min")
        args.update(scenarios=[dict(id=str(i),probability=.5,cost={"z":5},
                                    variables=[dict(model["variables"][0],id="z")],
                                    rows=[dict(model["rows"][0],id="demand",lower=i,upper=None,
                                               coef={"a":1,"b":1,"z":1})]) for i in (1,2)])
    elif key != "opt_milp":
        raise KeyError(key)
    return args


# Each expression is the arguments of exactly one call. Set-up lines come first.
_CALLS = {
    "opt_nlp_sqp": ("", """lambda x: x @ x, [[0,0],[1,2]], [[-2,3]]*2,
        inequalities=[lambda z: 1-z[0]], equalities=[lambda z: z[0]+z[1]-1],
        tolerances=[1e-8]*2"""),
    "opt_nsga2": ("", """lambda x: ([x[0],(x[0]-1)**2], []), [[0,1]],
        senses=['min','min'], reference=[2,2], population=16, generations=6, seed=7"""),
    "opt_tsp_aco": ("", """[[0,2,9,2],[2,0,2,4],[9,2,0,2],[2,4,2,0]],
        seeds=[1,4], iterations=10, temperature=4"""),
    "opt_facility": ("", "[[0,2,4],[1,3,2],[2,6,1],[3,0,2]], [4,2,2,1], p=2"),
    "opt_jobshop": ("", """{'A':[('cut',3),('mill',5)], 'B':[('mill',2),('cut',4)]},
        tick_unit='minutes'"""),
    "fc_gm11": ("", "[10,11,12,14,15,17,19], steps=2"),
    "fc_conformal": ("", """[2,3,4,2,5,6,8,10,9], [1,2,4,4,6,7,6,8,9],
        [10,12], alpha=.2, test_true=[11,15]"""),
    "fc_var_vecm": ("""import numpy as np
m = np.array([[.4,.1],[-.3,.7]])
x = [np.array([2.,4.])]
for _ in range(12):
    x.append(m @ x[-1]+1)
""", "x[:-2], order=1, steps=2, regular_released=True"),
    "fc_ensemble": ("", """[[1,3],[3,1],[1,3]], [1.5,2.5,1.5], [[2,6]],
        origin=[1,2,3], label_release=[2,3,4], trained_until=[[0,1],[1,1],[2,2]],
        cutoff=4, ridge=0."""),
    "fc_bass_logistic": ("""import numpy as np
t = np.arange(20.)
y = 10/(1+np.exp(-.6*(t-8)))
""", """t[:-2], y[:-2], t[-2:], starts=[[9,.7,6],[12,.3,10]],
        lower=[.1,.01,1], upper=[20,1,18]"""),
    "eval_ahp": ("", "[[1,2,4],[.5,1,2],[.25,.5,1]]"),
    "eval_game_weight": ("", "[[.2,.3,.5],[.4,.2,.4]]"),
    "mech_ode_fit": ("""import numpy as np
t = np.array([0,.1,.4,.8,1.6,2.5])
y = np.exp(-.5*t)[:,None]
""", "lambda t,x,k: -k[0]*x, t, y, [1.], [.3], bounds=([0.],[2.])"),
    "mech_pde_fdm": ("""import numpy as np
wall = ('neumann',0)
""", """[np.linspace(0.,1.,17)], [0.,.02,.06], lambda p: 3+np.cos(np.pi*p[0]),
        scheme='fd', theta=.5, conductivity=1., boundaries=[{'x-':wall,'x+':wall}],
        units={'space':'m','time':'s','fields':['1']}"""),
    "mech_mc_sim": ("", """lambda p: (p['k']**2, p['k']<=1.8),
        {'k':{'dist':'uniform','low':1.,'high':2.}}, n_samples=128, seed=7"""),
    "cs_twfe": ("""import numpy as np
i,t = np.indices((7,5)).reshape(2,-1)
z = i*t
""", "z[:,None], 7*i+4*t-3*z, i, t"),
    "cs_did": ("""import numpy as np
import pandas as pd
i,t = np.indices((8,5)).reshape(2,-1)
g,after = (i>=4).astype(int), (t>=3).astype(int)
df = pd.DataFrame(dict(i=i,t=t,g=g,after=after,y=i+2*t+3*g*after))
""", "df, y_col='y', unit_col='i', time_col='t', treat_col='g', post_col='after'"),
    "cs_quantile": ("", "[[1],[2],[4],[5],[6],[11]], [2,8,12,16,11,38], q=.6"),
    "cs_survival": ("", "[1,1,2,4], [1,0,1,0], independent_censoring=True, unit='hours'"),
    "ml_kmeans_gmm": ("""import numpy as np
x = np.r_[np.arange(6),np.arange(20,26)][:,None]
""", "x, method='kmeans', settings=dict(k=2,seed=3), scaling='native', omit=[0,10]"),
    "ml_dbscan": ("""import numpy as np
x = np.r_[np.arange(6),np.arange(20,26)][:,None]
""", "x, method='dbscan', settings=dict(radius=2,min_samples=2), scaling='native', omit=[0,10]"),
    "ml_anomaly": ("import numpy as np\n", "np.arange(40.)[:,None], [[20],[64]], seeds=[0,1], reference_quantile=.9"),
    "gs_community": ("", """list('abcdef'), [['a','b',2],['b','c',2],['a','c',2],['d','e',2],
        ['d','f',2],['e','f',2],['c','d',1]], seeds=[0,1,2,3]"""),
    "gs_gwr": ("import numpy as np\nx = np.arange(8.)[:,None]\n",
               "x, 1+3*x[:,0], x, [[3.],[300.]], unit='km', bandwidth=2"),
    "gs_moran": ("", """[4,3,1,0], [[0,1,0,0],[1,0,1,0],[0,1,0,1],[0,0,1,0]],
        permutations='exact'"""),
    "gs_kriging_idw": ("", "[[0,0],[1,0],[1,1],[0,1]], [1,2,5,4], [[.5,.5]]"),
    "game_oat_tornado": ("", "lambda p: p['a']*p['b'], {'a':2.,'b':3.}, rel_delta=.1"),
    "game_sobol": ("", """lambda X: X[:,0] + 2*X[:,1], ['a','b'], [(0,1),(0,1)],
        n_base=256, seed=3, replicates=4"""),
}

_BINARY = {"ml_logistic_ridge":"logit", "ml_rf":"forest", "ml_gbdt":"gbdt", "ml_svm":"svc_rbf"}
_ROLLING = {
    "fc_linear_ridge":dict(name="slope",model="ridge",alpha=.5),
    "fc_gbdt_ts":dict(name="trees",model="gbdt",trees=4,leaf=1,depth=1,rate=.3,seeds=[21]),
    "ml_mlp":dict(name="small",model="mlp",width=2,iterations=1000,alpha=.1,seeds=[21,117]),
}
_FORECAST = {"fc_arima":dict(model="arima",order=[1,0,0]),"fc_ets":dict(model="ets",season=False),
             "fc_kalman":dict(model="state_space",season=False),"fc_garch":dict(model="garch")}


def example(method, entry):
    """Return a closed example for a method listed by the bundled index."""
    from . import laboratory
    module, fn = entry.split(".")
    first = (f"# 合成小例验证调用方式。真实研究需重设边界、留出与对照。\n"
             f"from _utils.algorithms.{module} import {fn}\n")
    if method in _CALLS:
        setup, args = _CALLS[method]
        return first + setup + f"result = {fn}({args})"
    if method in _FORECAST:
        criterion = 'mean_interval_score' if method == 'fc_garch' else 'mae'
        return first + f"""import numpy as np
rng = np.random.default_rng(52)
y = rng.normal(0,1,108)
for i in range(1,len(y)):
    y[i] += .48*y[i-1]
result = {fn}(y, development=[72,84], holdout=[96], horizon=4, period=4,
    candidates=[{_FORECAST[method]!r}], criterion={criterion!r})"""
    if method in _BINARY:
        return first + f"""def cohort(lo,hi,t):
    rows = range(lo,hi)
    return dict(ids=[f'p{{i}}' for i in rows], x=[[i/5, (7*i)%13] for i in rows],
        y=[int(i%3==0) for i in rows], available_at=[[t,t]]*len(rows),
        decision_time=[t+1]*len(rows), label_available_at=[t+2]*len(rows))
result = {fn}(cohort(0,30,0), cohort(30,39,3), ['x','z'], label='failure',
    candidates=[{_BINARY[method]!r}], exchangeable_units=True, folds=3, inner_folds=2)"""
    if method in {"eval_ewm","eval_critic","eval_gra","eval_rsr","eval_topsis"}:
        w = ", weights=[.5,.3,.2]" if method in {"eval_topsis","eval_gra","eval_rsr"} else ""
        return first + ("x = [[2,5,6],[3,4,7],[5,6,4],[6,1,9],[9,3,8]]\n"
                        f"result = {fn}(x{w}, directions=['benefit','cost','benefit'])")
    samples = laboratory.examples()
    if method in _ROLLING:
        args = dict(samples["conditional_forecast"],candidates=[_ROLLING[method]])
    elif method.startswith("opt_") and entry not in laboratory.OPERATORS.values():
        args = _planning(method, samples)
    else:
        operator = next(k for k,v in laboratory.OPERATORS.items() if v==entry)
        args = samples[operator]
    return first + "inputs = " + pformat(args,width=88,compact=True,sort_dicts=False) + f"\nresult = {fn}(**inputs)"
