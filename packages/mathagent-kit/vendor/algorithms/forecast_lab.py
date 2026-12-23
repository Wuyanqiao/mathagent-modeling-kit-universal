"""Univariate, fixed-calendar forecasting with explicit release times.

The origin o means "just after tick o-1". Input rows are indexed 0..n-1.
No interpolation across unknown releases. Models are compared on their
original response scale, never by pooling BICs across different samples.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from itertools import product
import json
import math
import time
import warnings

import numpy as np


def _int(x, lo, hi, name):
    if type(x) is not int or not lo <= x <= hi:
        raise ValueError(f"Expected {name} integer in [{lo}, {hi}]")
    return x


def _finite(x):
    return isinstance(x, (int, float, np.floating, np.integer)) and not isinstance(x, bool) and math.isfinite(x)


def _data(series, ticks=None, released=None):
    if len(series) < 4 or not all(x is None or _finite(x) for x in series):
        raise ValueError("Provide real measurements or explicit nulls for missing ticks.")
    y = np.asarray(series, dtype=float)
    t = np.arange(len(y)) if ticks is None else np.asarray(ticks)
    a = t.copy() if released is None else np.asarray(released)
    if (t.shape != y.shape or a.shape != y.shape or t.dtype.kind not in "iuf"
            or a.dtype.kind not in "iuf" or not np.isfinite([t, a]).all() or np.any(a < t)):
        raise ValueError("Supply one actual release time per tick, no earlier than the measurement.")
    # Check increments relative to the cadence, never relative to a large epoch.
    dt = np.diff(t.astype(float))
    if min(dt) <= 0 or not np.allclose(dt, dt[0], atol=0, rtol=1e-8):
        raise ValueError("Irregular series or a missing tick. Reindex first, retaining gaps.")
    return y, t, a


def _break_scan(x, period):
    """One exploratory level/slope break after accounting for fixed seasonality."""
    n = len(x)
    edge = max(6, 2 * period)
    if n < 2 * edge + 1:
        return {"status": "insufficient_cycles"}
    t = np.arange(n)
    base = np.column_stack([np.ones(n), t/n])
    if period > 1:
        base = np.column_stack([base, np.eye(period)[t % period, 1:]])
    # Residualize the two change regressors by Frisch-Waugh-Lovell.
    # Tail sums keep the scan linear in n for fixed period.
    Q, _ = np.linalg.qr(base, mode="reduced")
    r = x - Q @ (Q.T @ x)
    rss = r @ r
    if rss <= np.finfo(float).eps * max(float(x @ x), 1e-30):
        return {"status": "base_already_exact"}
    tail = lambda z: np.cumsum(z[::-1], axis=0)[::-1][edge:n-edge+1]
    u = t / n
    q0, q1 = tail(Q), tail(Q*u[:, None])
    s00 = tail(np.ones(n)) - (q0*q0).sum(axis=1)
    s01 = tail(u) - (q0*q1).sum(axis=1)
    s11 = tail(u**2) - (q1*q1).sum(axis=1)
    z0, z1 = tail(r), tail(u*r)
    det = s00*s11 - s01*s01
    if np.min(det) <= 0:
        return {"status":"singular_design"}
    b0, b1 = (z0*s11 - z1*s01)/det, (z1*s00 - z0*s01)/det
    reduction = z0*b0 + z1*b1
    i = int(np.argmax(reduction))
    k = i + edge
    gain = n * math.log(rss / max(rss - reduction[i], 1e-14*rss)) - 3*math.log(n)
    return {"status":"exploratory", "first_post_index": k, "bic_gain": float(gain),
            "level_shift": float(b0[i]+k*b1[i]/n), "slope_change_per_tick": float(b1[i]/n),
            "improves_penalized_fit": gain > 0, "tested_splits": len(reduction),
            "limit": "One data-selected change. Recheck against serial dependence and hold out later observations."}


def diagnostics(series, *, origin, period, ticks=None, released=None, trend="c", lags=12):
    """Inspect only a released prefix. ADF tests unit root and KPSS tests stationarity.

    'ct' includes a linear trend in both tests. Two-sided STL, spectral
    peaks and candidate breaks are retrospective, not future regressors.
    """
    from statsmodels.tsa.stattools import acf, pacf, adfuller, kpss
    from statsmodels.tsa.seasonal import STL
    from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch
    y,t,a = _data(series, ticks, released)
    _int(origin, 8, len(y), "origin")
    x = y[:origin]
    if not np.isfinite(x).all() or max(a[:origin]) > t[origin-1]:
        raise ValueError("The diagnostic window contains gaps or observations released later.")
    period = _int(period, 1, 1024, "period")
    lag = min(_int(lags, 1, 200, "lags"), len(x)//2-1)
    if trend not in ("c", "ct"):
        raise ValueError("Choose constant c or linear trend ct in advance.")
    result = dict(origin=origin, test_terms=trend, lag=lag, n=len(x), period=period,
                  scope="retrospective_training_only", warnings=[])
    if np.ptp(x) == 0:
        return dict(result, status="constant", tests=None, change=None)
    result.update(status="computed", change=_break_scan(x,period), tests={})
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        for name,fn in (("ADF", adfuller), ("KPSS", kpss)):
            try:
                opts = ({"autolag": "AIC", "maxlag":min(lag,len(x)//2-1-len(trend))}
                        if name=="ADF" else {"nlags":"auto"})
                stat,p,k = fn(x, regression=trend, **opts)[:3]
                if not (_finite(stat) and _finite(p)):
                    raise ArithmeticError("nonfinite statistic")
                result["tests"][name] = {
                    "null": "unit_root" if name=="ADF" else "stationary_given_terms",
                    "stat":float(stat), "p":float(p), "lag":int(k),
                    "p_at_table_edge": name=="KPSS" and float(p) in (.01,.1)}
            except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:
                result["tests"][name] = {"unavailable":str(exc)}
        result["acf"] = acf(x, nlags=lag, adjusted=False).tolist()
        try:
            pc = pacf(x, nlags=lag, method="ywm")
            result["pacf"] = pc.tolist() if np.isfinite(pc).all() else None
        except (ValueError,np.linalg.LinAlgError):
            result["pacf"] = None
        result["decomposition"] = None
        if period > 1 and len(x) >= 2*period:
            d = STL(x, period=period, robust=True).fit()
            result["decomposition"] = dict(trend=d.trend.tolist(), season=d.seasonal.tolist(),
                                           remainder=d.resid.tolist(), uses_two_sided_windows=True)
        lb = acorr_ljungbox(x, lags=[lag], return_df=True)
        p = float(lb.lb_pvalue.iloc[0])
        result["tests"]["Ljung_Box"] = dict(lag=lag, p=p if math.isfinite(p) else None,
                                             null="no_serial_correlation_through_lag")
        # This is a screening test on demeaned input. A fitted mean model
        # should be checked separately before interpreting volatility.
        k = min(lag, len(x)//5)
        p = het_arch(x - x.mean(), nlags=k)[1]
        result["tests"]["ARCH_LM"] = dict(lag=k,p=float(p) if _finite(p) else None,
                                           null="no_ARCH_in_demeaned_input")
        result["warnings"] = list(dict.fromkeys(str(w.message) for w in notices))
    return result


def order_grid(*, p, d, q, seasonal=None, trend="n", iterations=120):
    """Return the complete Cartesian product, preserving all planned orders.

    Example seasonal=[[0,1,1],[1,0,0]]. Period comes from the task.
    """
    season = [[0,0,0]] if seasonal is None else seasonal
    if not p or not d or not q or not season or len(p)*len(d)*len(q)*len(season)>50000:
        raise ValueError("Use a finite nonempty grid with at most 50000 cells.")
    return [dict(model="sarima" if any(s) else "arima", order=[i,j,k], seasonal=list(s),
                 trend=trend, iterations=iterations) for i,j,k,s in product(p,d,q,season)]


_INCREMENTS = ("drift", "last_increment", "median_increment")


def trend_baselines(spans=(3,)):
    """Declare trend competitors a priori; spans count differences, not levels.

    Use only when the calendar and physical interpretation admit extrapolation.
    Do not pick spans after looking at the holdout.
    """
    spans = [_int(n, 2, 128, "span") for n in spans]
    if len(set(spans)) != len(spans):
        raise ValueError("Use distinct window lengths")
    return ([dict(model="drift"), dict(model="last_increment")]
            + [dict(model="median_increment", span=n) for n in spans])


def _specs(candidates, period):
    specs = {"naive": {"model":"naive"}}
    if period > 1:
        specs["seasonal_naive"] = {"model":"seasonal_naive"}
    for src in candidates:
        if not isinstance(src,dict):
            raise ValueError("Each candidate needs a model and explicit options")
        s = src.copy()
        model = s.get("model")
        if model not in ("lag_equation","arima","sarima","ets","state_space","garch",*_INCREMENTS):
            raise ValueError("Select a trend baseline, lag_equation, arima, sarima, ets, state_space or garch. Naives are always included.")
        alias = s.pop("name", None)
        permitted = {"model", "iterations", "skip_reason"}
        if model=="lag_equation":
            permitted={"model","skip_reason","terms","intercept"}
            terms=s.get("terms")
            if (not isinstance(terms,list) or not 1<=len(terms)<=32
                    or any(not isinstance(v,list) or not 1<=len(v)<=3 for v in terms)):
                raise ValueError("Supply one to 32 lag products, each with one to three lags")
            for term in terms:
                for lag in term:
                    _int(lag,1,20000,"lag")
            if len({tuple(sorted(v)) for v in terms})!=len(terms) or type(s.get("intercept")) is not bool:
                raise ValueError("Specify distinct terms and an explicit intercept decision")
        elif model in _INCREMENTS:
            permitted.remove("iterations")
            if model == "median_increment":
                permitted.add("span")
                n=_int(s.get("span"),2,128,"span")
                if alias is None:
                    alias=f"median_increment_{n}"
        elif model in ("arima","sarima"):
            permitted.update(("order","seasonal","trend"))
            s.setdefault("seasonal",[0,0,0])
            s.setdefault("trend","n")
            if s["trend"] not in ("n","c","t","ct"):
                raise ValueError("Unknown deterministic term")
            for key in ("order","seasonal"):
                if len(s.get(key,()))!=3:
                    raise ValueError("Specify three orders per polynomial")
                for j,n in enumerate(s[key]):
                    _int(n,0,2 if j==1 else 32,key)
            if model=="arima" and any(s["seasonal"]) or model=="sarima" and (period<2 or not any(s["seasonal"])):
                raise ValueError("Seasonal models require nonzero seasonal orders and period >=2")
            if alias is None:
                alias=f"{model}{tuple(s['order'])}{tuple(s['seasonal'])}/{s['trend']}"
        elif model in ("ets","state_space"):
            permitted.add("season")
            s.setdefault("season",period>1)
            if type(s["season"]) is not bool or (s["season"] and period==1):
                raise ValueError("season must match a real calendar")
        if set(s)-permitted:
            raise ValueError(f"Unknown candidate options: {sorted(set(s)-permitted)}")
        if model not in _INCREMENTS:
            _int(s.setdefault("iterations",120),1,5000,"iterations")
        if "skip_reason" in s and (not isinstance(s["skip_reason"],str) or not s["skip_reason"].strip()):
            raise ValueError("An unattempted model needs an exclusion reason")
        key=model if alias is None else alias
        if not isinstance(key,str) or not key.strip() or key in specs:
            raise ValueError("Candidate names must be unique")
        specs[key]=s
    return specs


def _naive(z, steps, cycle, alpha):
    pred = np.resize(z[-cycle:], steps)
    # At horizon h the seasonal predictor's most recent observable match
    # is ceil(h / cycle) seasons behind the target.
    widths = []
    for h in range(1,steps+1):
        offset = ((h-1)//cycle+1)*cycle
        errs = np.abs(z[offset:] - z[:-offset])
        widths.append(np.quantile(errs, 1-alpha, method="higher") if len(errs) else np.nan)
    return pred, pred-np.array(widths), pred+np.array(widths)


def _increment_fit(s, z, steps, alpha, record):
    # One slope per historical endpoint. At endpoint j fit on [0,j], never
    # on the residual's own target. Bands describe this training vintage only.
    span=s.get("span",1)
    base=z[span:]
    if s["model"]=="drift":
        slopes=(base-z[0])/np.arange(1,len(z))
    elif s["model"]=="last_increment":
        slopes=np.diff(z)
    else:
        slices=np.lib.stride_tricks.sliding_window_view(np.diff(z),span)
        slopes=np.median(slices,axis=1)
    pred=base[-1]+slopes[-1]*np.arange(1,steps+1)
    widths=np.full(steps,np.nan)
    support=[]
    for lead in range(1,steps+1):
        errors=np.abs((base[lead:]-base[:-lead])-lead*slopes[:-lead])
        support.append(len(errors))
        if len(errors):
            widths[lead-1]=np.quantile(errors,1-alpha,method="higher")
    record.update(slope=float(slopes[-1]),interval="training_vintage_prefix_absolute_error",
                  calibration_counts=support,likelihood=None)
    return pred,pred-widths,pred+widths


def _lag_equation(s,z,steps,record):
    """Pooled nonlinear recurrence estimated linearly in its parameters.

    Each term is a list of positive lags to multiply. E.g. [[1],[1,1]]
    expands to y[t-1] and its square. [[p],[2*p]] with an intercept pools
    seasonal AR(2) coefficients. Multi-step predictions are recursive, with
    a separate indication of excursions outside observed training support.
    """
    lag=max(max(term) for term in s["terms"])
    def features(data,t):
        columns=[np.prod([data[t-i] for i in term],axis=0) for term in s["terms"]]
        if s["intercept"]:
            columns.append(np.ones_like(t,dtype=float))
        return np.stack(columns,axis=-1)
    n=len(z)-lag
    record.update(effective_n=max(n,0),interval="not_estimated",likelihood=None)
    if n<=len(s["terms"])+s["intercept"]:
        record.update(status="insufficient_history",exit_reason="No residual degrees for fitted recurrence")
        return
    with np.errstate(over="raise",invalid="raise"):
        X=features(z,np.arange(lag,len(z)))
        scales=np.max(abs(X),axis=0)
        if np.any(scales==0):
            raise ValueError("Zero lag product")
        b,_,rank,sv=np.linalg.lstsq(X/scales,z[lag:],rcond=None)
        if rank<len(b):
            raise ValueError("Unidentified lag equation")
        params=b/scales
        if not np.isfinite(params).all():
            raise ValueError("Invalid coefficient scale")
        errors=z[lag:]-X@params
        state=np.concatenate((z,np.zeros(steps)))
        for t in range(len(z),len(state)):
            state[t]=features(state,t)@params
        pred=state[len(z):]
        record.update(coefficients=params.tolist(),scaled_condition=float(sv[0]/sv[-1]),
                      residual_df=n-int(rank),in_sample_sse=float(errors@errors),
                      extrapolated_leads=(np.flatnonzero((pred<z.min())|(pred>z.max()))+1).tolist())
    return pred,np.full(steps,np.nan),np.full(steps,np.nan)


def _fit(s,z,steps,period,alpha,record):
    model=s["model"]
    if model in ("naive","seasonal_naive"):
        record.update(interval="training_historical_absolute_error", likelihood=None)
        return _naive(z, steps, 1 if model=="naive" else period, alpha)
    if model=="lag_equation":
        return _lag_equation(s,z,steps,record)
    if model in _INCREMENTS:
        return _increment_fit(s,z,steps,alpha,record)
    iterations = s["iterations"]
    if model=="garch":
        # Normal innovation approximation. This forecasts dispersion around a
        # constant mean, not direction or a conditional risk guarantee.
        from arch import arch_model
        from scipy.stats import norm
        fit=arch_model(z, mean="Constant", vol="GARCH", p=1, q=1, dist="normal", rescale=False).fit(
            disp="off",show_warning=False, options={"maxiter":iterations})
        ok = fit.convergence_flag==0
        message=str(fit.optimization_result.message)
        n,k,ll=int(fit.nobs),int(fit.num_params),float(fit.loglikelihood)
        params=fit.params.to_dict()
        family="gaussian_garch"
    else:
        if model=="ets":
            from statsmodels.tsa.exponential_smoothing.ets import ETSModel
            opts = dict(seasonal="add", seasonal_periods=period) if s["season"] else {}
            from pandas import Series
            estimator = ETSModel(Series(z), error="add",trend="add",**opts)
        elif model=="state_space":
            from statsmodels.tsa.statespace.structural import UnobservedComponents
            estimator = UnobservedComponents(z,level="local linear trend",
                                                seasonal=period if s["season"] else None)
        else:
            from statsmodels.tsa.statespace.sarimax import SARIMAX
            seasonal = (*s["seasonal"],period) if model=="sarima" else (0,0,0,0)
            estimator = SARIMAX(z, order=tuple(s["order"]), seasonal_order=seasonal,
                                trend=s["trend"], enforce_invertibility=True, enforce_stationarity=True)
        fit = estimator.fit(maxiter=iterations,disp=False)
        ok = bool(fit.mle_retvals.get("converged",False))
        message = str(fit.mle_retvals.get("task",fit.mle_retvals.get("warnflag","unknown")))
        n=int(getattr(fit,"nobs_effective",fit.nobs))
        k=int(fit.df_model)
        ll=float(fit.llf)
        params=dict(zip(fit.param_names, map(float,fit.params)))
        family="gaussian_sarimax" if model in ("arima","sarima") else model
        if model in ("arima","sarima"):
            roots=[fit.arroots,fit.maroots]
            record["root_moduli"]=[[float(abs(r)) for r in row if np.isfinite(r)] for row in roots]
            distance=min((abs(u-v) for u in roots[0] for v in roots[1] if np.isfinite([u,v]).all()),default=None)
            record["closest_ar_ma_roots"] = None if distance is None else float(distance)
    record.update(optimizer=message, effective_n=n,
                  parameters={k:float(v) if _finite(v) else None for k,v in params.items()})
    if math.isfinite(ll) and n>0:
        record["likelihood"]=dict(log_likelihood=ll, parameter_count=k, family=family,
            aic=-2*ll+2*k, bic=-2*ll+k*math.log(n),
            compare_only_within=[record["train_hash"],family,n,s.get("order",[0,0])[1],s.get("seasonal",[0,0])[1]])
    if not ok:
        record["status"]="not_converged"
        record["exit_reason"]=message
        return
    if not math.isfinite(ll) or n<=k or not all(_finite(x) for x in params.values()):
        raise ValueError("Invalid likelihood, fitted parameters or effective sample size")
    record["interval"]="model_based_normal_approximation"
    if model=="garch":
        f=fit.forecast(horizon=steps,reindex=False)
        var=np.asarray(f.variance.iloc[-1],dtype=float)
        record["conditional_variance"]=var.tolist()
        center=np.asarray(f.mean.iloc[-1],dtype=float)
        width=norm.ppf(1-alpha/2)*np.sqrt(var)
        return center,center-width,center+width
    if model=="ets":
        f=fit.get_prediction(start=len(z),end=len(z)+steps-1,method="exact")
        ci=np.asarray(f.pred_int(alpha=alpha))
    else:
        f=fit.get_forecast(steps=steps)
        ci=np.asarray(f.conf_int(alpha=alpha))
    return np.asarray(f.predicted_mean),ci[:,0],ci[:,1]


def _trial(s, name, train, start, stop, origin, h, period, alpha):
    steps=h+origin-stop
    record=dict(name=name, origin=origin, start=start, stop=stop, effective_n=len(train),
                train_hash=sha256(np.asarray(train,dtype="<f8").tobytes()).hexdigest(),
                preprocessing="identity", status=None, exit_reason=None, elapsed_s=0.0,
                likelihood=None, forecast=None, lower=None, upper=None)
    if "skip_reason" in s:
        return dict(record,status="unattempted",exit_reason=s["skip_reason"])
    if not len(train) or not np.isfinite(train).all():
        return dict(record,status="missing_input",exit_reason="unreleased or missing training observations")
    if (s["model"]=="seasonal_naive" and len(train)<period
            or (s.get("season") or s["model"]=="sarima") and len(train)<2*period):
        return dict(record,status="insufficient_history",exit_reason="not enough complete cycles")
    if s["model"] in _INCREMENTS and len(train)<=s.get("span",1):
        return dict(record,status="insufficient_history",exit_reason="not enough observed increments")
    if s["model"]=="state_space" and s["season"] and period+1>160:
        return dict(record,status="unattempted",exit_reason="seasonal state dimension exceeds limit")
    if s["model"]=="sarima":
        seasonal=s["seasonal"]
        if period*(max(seasonal[0],seasonal[2])+seasonal[1])+sum(s["order"])>160:
            return dict(record,status="unattempted",exit_reason="state dimension would exceed implementation limit")
    begin=time.perf_counter()
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        try:
            f=_fit(s, train.copy(), steps, period, alpha, record)
            if f is not None:
                if any(np.shape(v)!=(steps,) for v in f):
                    raise ValueError("Forecast length mismatch")
                center,lo,hi=(v[-h:] for v in f)
                if not np.isfinite(center).all() or np.any(lo>hi):
                    raise ValueError("Invalid forecast")
                record.update(status="success",exit_reason="completed",forecast=center.tolist(),
                              lower=[float(x) if _finite(x) else None for x in lo],
                              upper=[float(x) if _finite(x) else None for x in hi])
        except ImportError as exc:
            record.update(status="missing_dependency",exit_reason=str(exc))
        except (ValueError,RuntimeError,ArithmeticError,TypeError,np.linalg.LinAlgError,IndexError,AttributeError) as exc:
            record.update(status="fit_failed",exit_reason=f"{type(exc).__name__}: {exc}")
        finally:
            record["elapsed_s"]=round(time.perf_counter()-begin,7)
            record["warnings"]=list(dict.fromkeys(str(w.message) for w in notices))
    return record


def _points(rows):
    for row in rows:
        if row["status"]=="success":
            for j,(y,p,lo,hi) in enumerate(zip(row["actual"],row["forecast"],row["lower"],row["upper"])):
                if y is not None:
                    yield (row["origin"],j+1,y,p,lo,hi)


def _metrics(points,alpha):
    n=len(points)
    if not n:
        return None
    errors=[p-y for _,_,y,p,_,_ in points]
    pairs=[(y,l,h) for _,_,y,_,l,h in points if l is not None and h is not None]
    intervals=None
    if pairs:
        intervals=dict(count=len(pairs),coverage=sum(l<=y<=h for y,l,h in pairs)/len(pairs),
            mean_width=math.fsum(h-l for y,l,h in pairs)/len(pairs),
            mean_interval_score=math.fsum(h-l+2*max(l-y,y-h,0)/alpha for y,l,h in pairs)/len(pairs))
    return dict(n=n,mae=math.fsum(map(abs,errors))/n,rmse=math.sqrt(math.fsum(x*x for x in errors)/n),
                bias=math.fsum(errors)/n,intervals=intervals)


def score_trials(report):
    """Rebuild metrics by origin and horizon. No silent complete-case ranking.

    If a fit fails, display the performance of a separate, explicitly named
    deployment rule reverting to persistence. With missing truth, full-task
    errors are undefined. All concentration/width metrics retain denominators.
    """
    origins,specs,h=report["origins"],report["candidates"],report["horizon"]
    alpha=report["alpha"]
    if len(set(origins))!=len(origins) or any(type(o) is not int or o<=0 for o in origins):
        raise ValueError("Use distinct origins")
    if not origins or "naive" not in specs or (report["period"]>1 and "seasonal_naive" not in specs):
        raise ValueError("Missing design or required baseline")
    expected=set(product(origins,specs))
    trials={(t["origin"],t["name"]):t for t in report["trials"]}
    if len(trials)!=len(report["trials"]) or set(trials)!=expected:
        raise ValueError("Missing, duplicate or unexpected candidate/window")
    for (o,name),row in trials.items():
        duration_omitted=report.get("timing")=="omitted_for_replay" and "elapsed_s" not in row
        if (not row["exit_reason"] or not 0<=row["start"]<=row["stop"]<=o
                or row["status"] not in {"success","unattempted","missing_input","missing_dependency",
                                        "not_converged","insufficient_history","fit_failed"}
                or not duration_omitted and (not _finite(row.get("elapsed_s")) or row["elapsed_s"]<0)):
            raise ValueError("Incomplete trial status")
        b=trials[o,"naive"]
        if (any(row[key]!=b[key] for key in ("actual","train_hash","start","stop","preprocessing"))
                or len(row["actual"])!=h or not all(x is None or _finite(x) for x in row["actual"])):
            raise ValueError("Inconsistent evaluation support")
        likelihood=row["likelihood"]
        spec=specs[name]
        model=spec["model"]
        simple=model in ("naive","seasonal_naive","lag_equation",*_INCREMENTS)
        if (simple and likelihood is not None or not simple and row["status"]=="success" and likelihood is None):
            raise ValueError("Unexpected or missing model likelihood")
        if likelihood is not None:
            ll,k=likelihood["log_likelihood"],likelihood["parameter_count"]
            family={"arima":"gaussian_sarimax","sarima":"gaussian_sarimax","garch":"gaussian_garch"}.get(model,model)
            n=row["effective_n"]
            group=[row["train_hash"],family,n,spec.get("order",[0,0])[1],spec.get("seasonal",[0,0])[1]]
            if (not _finite(ll) or type(k) is not int or k<=0 or type(n) is not int
                    or not 0<n<=row["stop"]-row["start"] or likelihood["family"]!=family
                    or likelihood["compare_only_within"]!=group or row["status"]=="success" and k>=n):
                raise ValueError("Inconsistent likelihood comparison group")
            if (not math.isclose(likelihood["bic"],-2*ll+k*math.log(row["effective_n"]),abs_tol=1e-8)
                    or not math.isclose(likelihood["aic"],-2*ll+2*k,abs_tol=1e-8)):
                raise ValueError("Information criterion not reproducible")
        if row["status"]=="success":
            if (any(len(row[k])!=h for k in ("forecast","lower","upper"))
                    or not all(_finite(x) for x in row["forecast"])
                    or any((l is not None or u is not None) and not (_finite(l) and _finite(u) and l<=u)
                           for l,u in zip(row["lower"],row["upper"]))):
                raise ValueError("Incomplete point or interval forecasts")
        elif any(row[k] is not None for k in ("forecast","lower","upper")):
            raise ValueError("Unsuccessful fit cannot contribute forecasts")
    target=len(origins)*h
    common=[o for o in origins if all(trials[o,s]["status"]=="success" for s in specs)]
    result={}
    for s in specs:
        rows=[trials[o,s] for o in origins]
        points=list(_points(rows))
        shared=list(_points([r for r in rows if r["origin"] in common]))
        deployed=list(_points([r if r["status"]=="success" else trials[r["origin"],"naive"] for r in rows]))
        summary=dict(counts=dict(Counter(r["status"] for r in rows)),
                     task_count=target,unscored_count=target-len(points),available=_metrics(points,alpha),
                     common=_metrics(shared,alpha),full=_metrics(points,alpha) if len(points)==target else None,
                     fallback_to_naive=_metrics(deployed,alpha) if len(deployed)==target else None,
                     by_horizon={str(i):_metrics([v for v in points if v[1]==i],alpha) for i in range(1,h+1)})
        # Pairwise common origins retain a useful comparison even when one
        # deliberately omitted specification empties the global intersection.
        summary["paired_against"]={}
        for ref in (n for n,cfg in specs.items() if cfg["model"] in ("naive","seasonal_naive",*_INCREMENTS)):
            if ref not in specs or ref==s:
                continue
            subset=[o for o in origins if trials[o,s]["status"]==trials[o,ref]["status"]=="success"]
            summary["paired_against"][ref]={
                "origins":subset,"candidate":_metrics(list(_points([trials[o,s] for o in subset])),alpha),
                "reference":_metrics(list(_points([trials[o,ref] for o in subset])),alpha)}
        result[s]=summary
    return dict(common_origins=common, models=result)


def support_audit(report, *, lower=None, upper=None):
    """Compare raw predictions with predeclared physical support, without editing them.

    For a valid target, intersecting an interval with **known** support is a set
    operation. Disjoint intervals remain empty. Never learn bounds on test data.
    """
    if (lower is None and upper is None) or not all(v is None or _finite(v) for v in (lower,upper)):
        raise ValueError("Provide a finite bound from the domain definition")
    lo=-math.inf if lower is None else lower
    hi=math.inf if upper is None else upper
    if lo>=hi:
        raise ValueError("Empty support")
    summary={}
    for key in report["candidates"]:
        issues={s:[] for s in ("point_outside","interval_outside","empty_intersection","invalid_truth")}
        for row in report["trials"]:
            if row["name"]!=key:
                continue
            for j,y in enumerate(row["actual"]):
                where=[row["origin"],j+1]
                if y is not None and not lo<=y<=hi:
                    issues["invalid_truth"].append(where)
                if row["status"]!="success":
                    continue
                if not lo<=row["forecast"][j]<=hi:
                    issues["point_outside"].append(where)
                l,u=row["lower"][j],row["upper"][j]
                if l is None or u is None:
                    continue
                if l<lo or u>hi:
                    issues["interval_outside"].append(where)
                if u<lo or l>hi:
                    issues["empty_intersection"].append(where)
        summary[key]=issues
    return {"bounds":[lower,upper],"models":summary,"indices":["origin","lead"],"forecasts_edited":False}


def rolling_search(series, *, origins, horizon, period, candidates, ticks=None, released=None,
                   window=None, alpha=.1, phase="development"):
    """Compare planned orders, persistence and last season on a common calendar.

    Tick o is the first target in the fold named o. Provide numeric calendar
    slots including missing rows. released[i] gives first knowledge of the
    *supplied value*, not the earliest announcement of a prior revision.
    Late final observations require a longer forecast, internal gaps are
    retained as missing. No data-driven imputation or test-set reselection.
    Use period=1 to declare a nonseasonal series. A final holdout accepts
    at most one frozen challenger, plus the automatic reference models.
    Lag products use strictly positive offsets, e.g. dict(model="lag_equation",
    terms=[[1],[1,1]],intercept=False) fits a quadratic discrete growth map.
    Point forecasts from that model do not provide prediction intervals.
    """
    y,t,a=_data(series,ticks,released)
    h=_int(horizon,1,len(y)-1,"horizon")
    _int(period,1,1024,"period")
    if window is not None:
        _int(window,1,len(y),"window")
    if phase not in ("development","holdout") or (phase=="holdout" and len(candidates)>1):
        raise ValueError("Only one preselected model may challenge the references on holdout")
    if not _finite(alpha) or not 0<alpha<1:
        raise ValueError("Require 0 < alpha < 1")
    origins=[_int(o,1,len(y)-h,"origin") for o in origins]
    if not origins or sorted(set(origins))!=origins:
        raise ValueError("Use unique, chronological and complete test windows.")
    specs=_specs(candidates,period)
    result=dict(phase=phase,period=period,horizon=h,alpha=alpha,window=window,origins=origins,
                candidates=specs,trials=[],calendar=t.tolist(),release_times=a.tolist(),
                overlap=any(v-u<h for u,v in zip(origins,origins[1:])),
                counting_unit="origin × lead. Overlapping forecasts are dependent.",
                coverage_scope="Realized coverage for scored intervals. No exchangeability guarantee.",
                release_assumption="given" if released is not None else "contemporaneous_assumed")
    for o in origins:
        available=a[:o] <= t[o-1]
        idx=np.flatnonzero(available)
        stop=int(idx[-1]+1) if len(idx) else 0
        start=0 if window is None else max(0,stop-window)
        train=np.where(available[start:stop],y[start:stop],np.nan)
        for name,s in specs.items():
            row=_trial(s,name,train,start,stop,o,h,period,alpha)
            row.update(unavailable_ticks=(np.flatnonzero(~available[start:])+start).tolist(),
                       actual=[float(v) if _finite(v) else None for v in y[o:o+h]])
            result["trials"].append(row)
    result["scores"]=score_trials(result)
    return result


def replay_signature(report):
    """Digest deterministic trial contents, excluding volatile wall-clock measurements."""
    body=dict(report,trials=[{k:v for k,v in x.items() if k!="elapsed_s"} for x in report["trials"]])
    return sha256(json.dumps(body,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()


def challenge(series, *, development, holdout, horizon, period, candidates, ticks=None, released=None,
              window=None, alpha=.1, criterion="mae"):
    """Prequential validation with one selection boundary, followed by a frozen challenge.

    Select only using complete development windows whose truths are known by
    the first holdout origin. Refit on newly released observations at each
    holdout origin, without changing the specification. Loss is minimized,
    keeping persistence and seasonal persistence automatically in contention.
    """
    if criterion not in ("mae","rmse","mean_interval_score"):
        raise ValueError("Declare a point or interval loss before forecasting")
    y,t,a=_data(series,ticks,released)
    if not development or not holdout or max(development)+horizon>min(holdout):
        raise ValueError("Development target windows must precede holdout")
    first=_int(min(holdout),1,len(y)-1,"holdout")
    for o in development:
        _int(o,1,first-horizon,"development origin")
    if any(max(a[o:o+horizon])>t[first-1] for o in development):
        raise ValueError("A development label was not released in time for selection")
    opts=dict(period=period,horizon=horizon,window=window,alpha=alpha)
    dev=rolling_search(series[:first],origins=development,candidates=candidates,
                       ticks=t[:first],released=None if released is None else a[:first],**opts)
    scores={}
    for key,summary in dev["scores"]["models"].items():
        loss=summary["full"]
        if loss and criterion=="mean_interval_score":
            loss=loss["intervals"]
            if not loss or loss["count"]!=summary["task_count"]:
                continue
        if loss:
            scores[key]=loss[criterion]
    limits=() if period==1 else ("seasonal_naive",)
    if "naive" not in scores or any(name not in scores for name in limits):
        raise ValueError("Both applicable references must be fully scorable on development")
    winner=min(scores,key=scores.get)
    fixed=dev["candidates"][winner]
    finalists=[] if winner in ("naive","seasonal_naive") else [dict(fixed,name=winner)]
    test=rolling_search(series,origins=holdout,candidates=finalists,ticks=t,released=released,
                        phase="holdout",**opts)
    return {"development":dev,"holdout":test,"selected":winner,"loss":criterion,
            "development_losses":scores,"excluded_for_incomplete_loss":sorted(set(dev["candidates"])-scores.keys()),
            "criterion_scope":"selected on development only. No inferential superiority claim."}
