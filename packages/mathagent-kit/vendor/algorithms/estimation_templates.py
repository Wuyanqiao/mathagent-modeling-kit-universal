"""T2 estimation recipes. The caller chooses design, release clock, units
and external validation. Outputs make no causal or transfer guarantee.
"""
import warnings
import numpy as np


def _data(a,d):
    x=np.asarray(a,dtype=float)
    if x.ndim!=d or not x.size or not np.isfinite(x).all():
        raise ValueError("Use aligned finite vectors or matrices")
    return x


def _design(X,y):
    x,z=_data(X,2),_data(y,1)
    if len(x)!=len(z):
        raise ValueError("Samples must align")
    return np.column_stack([np.ones(len(x)),x]),z


def _identified(x):
    scale=np.linalg.norm(x,axis=0)
    if len(x)<=x.shape[1] or not np.all(scale>0) or np.linalg.cond(x/scale)>1e9:
        raise ValueError("Insufficient independent design variation after scaling")


def vector_lags(history, *, order, steps, regular_released):
    """Fit constant-intercept VAR(p) to stationary, previously released levels.

    Confirm a common vintage at each time. Rerun at each origin and use a
    separate integration/cointegration study before a level interpretation.
    """
    from statsmodels.tsa.api import VAR
    x=_data(history,2)
    if (regular_released is not True or type(order) is not int or not 1<=order<len(x)
            or type(steps) is not int or not 1<=steps<=10000 or x.shape[1]<2):
        raise ValueError("Need complete regular multivariate history and positive lag and horizon")
    a=np.column_stack([np.ones(len(x)-order)]+[x[order-k:len(x)-k] for k in range(1,order+1)])
    _identified(a)
    fit=VAR(x).fit(order,trend="c")
    pred=fit.forecast(x[-order:],steps)
    params=np.linalg.lstsq(a,x[order:],rcond=None)[0]
    recheck=list(x[-order:])
    for _ in range(steps):
        recheck.append(np.concatenate([[1],*reversed(recheck[-order:])])@params)
    radius=float(max(abs(np.linalg.eigvals(np.vstack([
        params[1:].T,np.eye(x.shape[1]*(order-1),x.shape[1]*order)])))))
    if not np.isfinite(pred).all() or not np.allclose(recheck[-steps:],pred,rtol=1e-7,atol=1e-9):
        raise ValueError("Check scaling or shorten unstable recursive forecast")
    return dict(predictions=pred.tolist(),intercept=fit.intercept.tolist(),
                matrices=fit.coefs.tolist(),spectral_radius=radius,stable=radius<1.,
                scope="regular VAR with constant only. No structural impulse identification")


def saturation(times, y, future, *, starts, lower, upper):
    """Three-parameter cumulative logistic curve. Supply bounds for ceiling,
    positive rate and midpoint in physical time. Check support before extrapolation.
    """
    from scipy.optimize import least_squares
    from scipy.special import expit
    t,z,q=_data(times,1),_data(y,1),_data(future,1)
    x0,lo,hi=_data(starts,2),_data(lower,1),_data(upper,1)
    if (len(t)!=len(z) or len(t)<4 or min(z)<0 or np.any(np.diff(z)<0) or
            np.any(np.diff(np.r_[t,q])<=0) or len(lo)!=3 or len(hi)!=3 or
            x0.shape[1]!=3 or np.any(lo>=hi) or min(lo[:2])<=0 or np.any((x0<lo)|(x0>hi))):
        raise ValueError("Use nonnegative cumulative observations, ordered times and feasible starts")
    def curve(x,r):
        return x[0]*expit(x[1]*(r-x[2]))
    trials=[]
    for start in x0:
        fit=least_squares(lambda x:curve(x,t)-z,start,bounds=(lo,hi),x_scale="jac",max_nfev=500)
        u=fit.x
        s=np.linalg.svd(fit.jac*(hi-lo),compute_uv=False)
        ratio=float(s[-1]/s[0]) if s[0] else 0.
        trials.append(dict(start=start.tolist(),params=u.tolist(),success=bool(fit.success),
                           rss=float(2*fit.cost),singular_ratio=ratio,active=fit.active_mask.tolist(),
                           brackets_inflection=bool(t[0]<u[2]<t[-1]),candidate=curve(u,q).tolist()))
    best=min((t for t in trials if t["success"]),key=lambda t:t["rss"],default=None)
    supported=bool(best and best["brackets_inflection"] and best["singular_ratio"]>1e-7
                   and not any(best["active"]))
    return dict(best=best,trials=trials,local_support=supported,
                scope="cumulative logistic fit. Independent accuracy and ceiling stability untested")


def stack(predictions, outcomes, forecast, *, origin, label_release, trained_until, cutoff, ridge):
    """Simplex combination of out-of-time base predictions. Rows are decisions.
    trained_until[i][j] is the last datum used for base j at decision i.
    Tuning the shrinkage requires earlier splits. Test rows have no outcomes.
    """
    from scipy.optimize import minimize
    base,z,new=_data(predictions,2),_data(outcomes,1),_data(forecast,2)
    o,r,a=_data(origin,1),_data(label_release,1),_data(trained_until,2)
    if (o.shape!=z.shape or r.shape!=o.shape or a.shape!=base.shape or len(o)!=len(base)
            or new.shape[1]!=base.shape[1] or base.shape[1]<2 or len(base)<2
            or not np.isfinite(cutoff) or not 0<=ridge<np.inf
            or np.any(np.diff(o)<=0) or np.any(a>o[:,None]) or np.any(o>=r) or max(r)>cutoff):
        raise ValueError("Use frozen out-of-time rows with all calibration labels released at the cutoff")
    n=base.shape[1]
    equal=np.full(n,1/n)
    scale=max(float(np.mean((base-z[:,None])**2)),np.finfo(float).tiny)
    errors=(base-z[:,None])/np.sqrt(scale*len(base))
    def value(w):
        return np.sum((errors@w)**2)+ridge*np.sum((w-equal)**2)
    def gradient(w):
        return 2*(errors.T@(errors@w)+ridge*(w-equal))
    opt=minimize(value,equal,method="SLSQP",jac=gradient,
                 bounds=[(0,1)]*n,constraints={"type":"eq","fun":lambda w:w.sum()-1},
                 options={"ftol":1e-13})
    w=opt.x
    g=gradient(w)
    gap=float(g@w-g.min())
    if (not opt.success or min(w)<0 or abs(w.sum()-1)>1e-8 or not 0<=gap+1e-12<1e-5):
        raise ValueError("Did not certify a sufficiently small simplex gap")
    return dict(weights=w.tolist(),predictions=(new@w).tolist(),equal=(new@equal).tolist(),
                simplex_gap=gap,scope="fixed base columns and cutoff. Rebuild feature vintages separately")


def two_way(X,y,entities,periods):
    """OLS slopes net of additive unit and time intercepts. One row per unit
    and period. Compare dummy fit with projection. No treatment interpretation.
    """
    from statsmodels.api import OLS
    x,z=_design(X,y)
    if not len(entities)==len(z)==len(periods) or len(set(zip(entities,periods)))!=len(z):
        raise ValueError("One observation per entity and period")
    def dummy(v):
        if any(a is None or not str(a).strip() or a!=a for a in v) or len(set(v))<2:
            raise ValueError("Both dimensions need at least two valid groups")
        codes={a:i for i,a in enumerate(dict.fromkeys(v))}
        return np.eye(len(codes))[[codes[a] for a in v],1:]
    m=np.column_stack([x[:,0],dummy(entities),dummy(periods)])
    design=np.column_stack([m,x[:,1:]])
    _identified(design)
    k=x.shape[1]-1
    fit=OLS(z,design).fit()
    q=np.linalg.qr(m,mode="reduced")[0]
    a=np.column_stack([x[:,1:],z])
    a-=q@(q.T@a)
    b=np.linalg.lstsq(a[:,:-1],a[:,-1],rcond=None)[0]
    if not np.allclose(b,fit.params[-k:],rtol=1e-7,atol=1e-9):
        raise ArithmeticError("Within transformation mismatch")
    return dict(slopes=b.tolist(),df=int(fit.df_resid),residuals=fit.resid.tolist(),
                scope="additive two-way effects only. Plan panel dependence analysis separately")


def quantile(X,y, *, q):
    """Fit one conditional quantile with an intercept via linear programming.
    Report pinball loss and sign coverage. No conditional coverage guarantee.
    """
    from scipy.optimize import linprog
    from scipy.sparse import hstack,eye
    x,z=_design(X,y)
    _identified(x)
    n,p=x.shape
    if not 0<q<1:
        raise ValueError("Require an interior quantile")
    a=hstack([x,eye(n),-eye(n)],format="csr")
    r=linprog(np.r_[np.zeros(p),np.full(n,q),np.full(n,1-q)],
              A_eq=a,b_eq=z,bounds=[(None,None)]*p+[(0,None)]*(2*n),method="highs")
    if not r.success:
        raise ValueError(str(r.message))
    beta=r.x[:p]
    delta=z-x@beta
    losses=np.maximum(q*delta,(q-1)*delta)
    dual=r.eqlin.marginals
    if (np.max(np.abs(x.T@dual))>1e-6 or dual.min()<q-1-1e-7 or dual.max()>q+1e-7
            or not np.isclose(losses.sum(),z@dual,rtol=1e-7,atol=1e-8)):
        raise ValueError("Pinball dual backcheck failed. Rescale predictors and response")
    return dict(coefficients=beta.tolist(), mean_loss=float(losses.mean()),
                primal_dual_gap=float(losses.sum()-z@dual),
                scope="single quantile on training data. No uniqueness or noncrossing claim")


def survival(time,event, *, independent_censoring,unit):
    """One-sample Kaplan-Meier with right censoring only, no late entry.
    Observations censored at t remain at risk for events at t.
    """
    from statsmodels.duration.survfunc import SurvfuncRight
    t,e=_data(time,1),_data(event,1)
    if (not isinstance(unit,str) or not unit.strip() or independent_censoring is not True
            or len(t)!=len(e) or min(t)<0 or not set(e)<={0.,1.}):
        raise ValueError("Provide nonnegative times, 0/1 event indicator and defend independent censoring")
    curve=[]
    n,rate,median=len(e),1.,None
    for tick in np.unique(t):
        group=e[t==tick]
        deaths=int(group.sum())
        rate*=1-deaths/n
        if median is None and rate<=.5:
            median=float(tick)
        curve.append(dict(time=float(tick),risk=n,events=deaths,censored=len(group)-deaths,survival=rate))
        n-=len(group)
    if e.sum():
        fit=SurvfuncRight(t,e)
        if not np.allclose(fit.surv_prob,[row["survival"] for row in curve if row["events"]]):
            raise ArithmeticError("Product limit mismatch")
    return dict(curve=curve,median=median,unit=unit,scope="right censoring only. No extrapolation or Cox fit")


def geographic(X,y,coords,queries, *, bandwidth, unit):
    """Gaussian spatially weighted coefficient surfaces in projected coordinates.
    Select bandwidth outside the validation region. No local significance claims.
    """
    x,z=_design(X,y)
    _identified(x)
    p,r=_data(coords,2),_data(queries,2)
    if (len(p)!=len(z) or p.shape[1]!=r.shape[1] or not 0<bandwidth<np.inf
            or not isinstance(unit,str) or not unit.strip()):
        raise ValueError("Use metric locations with positive bandwidth in the same units")
    rows=[]
    for loc in r:
        w=np.exp(-.5*np.sum(((p-loc)/bandwidth)**2,axis=1))
        a=x*np.sqrt(w[:,None])
        effective=float(w.sum()**2/(w@w)) if w@w>0 else 0
        estimate=None
        if effective>x.shape[1]:
            try:
                _identified(a)
                estimate=np.linalg.lstsq(a,z*np.sqrt(w),rcond=None)[0].tolist()
            except ValueError:
                pass
        rows.append(dict(at=loc.tolist(),effective=effective,coefficients=estimate))
    return dict(local=rows, unit=unit,scope="fixed-bandwidth associations. Withhold unsupported local estimates")


def partition(X, *, scaling, method, settings, omit):
    """Prespecified K-means, finite Gaussian mixture or DBSCAN partition.
    Omit the declared block and refit the scale. Compare adjusted Rand on
    overlapping assigned points only and report all noise and lost coverage.
    """
    from sklearn.cluster import KMeans, DBSCAN
    from sklearn.mixture import GaussianMixture
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import adjusted_rand_score
    from sklearn.exceptions import ConvergenceWarning
    x=_data(X,2)
    if (not omit or len(set(omit))!=len(omit) or any(type(i) is not int or not 0<=i<len(x) for i in omit)
            or scaling not in ("z","native")):
        raise ValueError("Choose a distance scale and a nonempty valid deletion block")
    keep=np.ones(len(x),bool)
    keep[omit]=False
    if keep.sum()<3:
        raise ValueError("Too few observations for a deletion study")
    def predict(z):
        if scaling=="z":
            z=StandardScaler().fit_transform(z)
        if method in ("kmeans","mixture"):
            k=settings.get("k")
            if (set(settings)!={"k","seed"} or type(settings["seed"]) is not int or
                    type(k) is not int or not 1<k<len(np.unique(z,axis=0))):
                raise ValueError("Declare k below the distinct sample count and an integer seed")
            estimator = (KMeans(n_clusters=k,n_init=10,random_state=settings["seed"]) if method=="kmeans"
                         else GaussianMixture(n_components=k,n_init=3,random_state=settings["seed"]))
        elif method=="dbscan":
            if set(settings)!={"radius","min_samples"} or not 1<settings["min_samples"]<=len(z):
                raise ValueError("Check distance radius and neighborhood size")
            estimator=DBSCAN(eps=settings["radius"],min_samples=settings["min_samples"])
        else:
            raise ValueError("Select kmeans, mixture or dbscan")
        with warnings.catch_warnings():
            warnings.simplefilter("error",ConvergenceWarning)
            return estimator.fit_predict(z)
    full,refit=predict(x),predict(x[keep])
    overlap=full[keep]
    assigned=(overlap>=0)&(refit>=0)
    parts=[a[assigned] for a in (overlap,refit)]
    meaningful=all(1<len(set(v))<len(v) for v in parts)
    return dict(labels=full.tolist(),refit=refit.tolist(),omitted=omit,noise=int(sum(full<0)),
                refit_noise=int(sum(refit<0)),compared=int(assigned.sum()),
                assigned_ari=float(adjusted_rand_score(*parts)) if meaningful else None,
                scope="single block deletion. No evidence of true labels or a selected number of clusters")


def rarity(reference, observations, *, seeds, reference_quantile):
    """Isolation forest scores. Keep training reference fixed, use a declared
    in-sample screening quantile, report instability without deleting anything.
    """
    from sklearn.ensemble import IsolationForest
    x,y=_data(reference,2),_data(observations,2)
    if (not seeds or len(set(seeds))!=len(seeds) or any(type(k) is not int for k in seeds)
            or x.shape[1]!=y.shape[1] or not 0<reference_quantile<1
            or len(x)<4 or len(np.unique(x,axis=0))<2):
        raise ValueError("Specify a varying reference, aligned groups, distinct seeds and screening quantile")
    trials=[]
    for seed in seeds:
        fit=IsolationForest(n_estimators=100,random_state=seed,n_jobs=1).fit(x)
        cut=float(np.quantile(-fit.score_samples(x),reference_quantile,method="higher"))
        scores=-fit.score_samples(y)
        trials.append(dict(seed=seed,cut=cut,scores=scores.tolist(),flag=(scores>cut).tolist()))
    return dict(trials=trials,frequency=np.mean([row["flag"] for row in trials],axis=0).tolist(),
                scope="triage only. No calibrated false positive rate or automatic exclusion")
