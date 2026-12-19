"""Case-deletion challenge, calibrated classification and paired validation.

Use a development sample and an untouched external sample with immutable row IDs.
All clocks are comparable numbers in one declared time system. The classification
split is for exchangeable *units* (possibly repeated measurements), not forecasts.
Never learn feature engineering, a threshold or the calibrator from the test set.
"""
from __future__ import annotations

import math
import warnings

import numpy as np


def _scalar(x):
    return isinstance(x, (float, int, np.integer, np.floating)) and not isinstance(x, bool) and math.isfinite(x)


def _array(x, ndim, allow_missing=False):
    objects = np.asarray(x, object)
    if (objects.ndim != ndim or objects.size == 0
            or not all(_scalar(v) or (allow_missing and (v is None or
                       (isinstance(v, (float, np.floating)) and np.isnan(v)))) for v in objects.flat)):
        raise ValueError("Provide a nonempty rectangular numeric array with the requested dimensions")
    return np.asarray(objects, float)


def _labels(labels, n, unique=True):
    if (isinstance(labels, str) or len(labels) != n
            or any(not isinstance(v, str) or not v.strip() or v.strip() != v for v in labels)
            or (unique and len(set(labels)) != n)):
        raise ValueError("Provide nonblank string IDs, one per item. Row IDs and variable names must be unique")
    return list(labels)


def _sample(data, names, allow_missing=False):
    unknown = set(data) - {"x","y","ids","groups","decision_time","available_at","label_available_at"}
    if unknown:
        raise ValueError(f"Unrecognized data fields {sorted(unknown)}")
    x, y = _array(data["x"], 2, allow_missing), _array(data["y"], 1)
    if x.shape != (len(y), len(names)):
        raise ValueError("Column order and sample lengths must agree")
    ids = _labels(data["ids"], len(y))
    groups = _labels(data.get("groups", ids), len(y), False)
    return x, y, ids, np.array(groups)


def _timing(data, names, sample, required):
    n = len(sample[1])
    if not required and not any(k in data for k in ("decision_time","available_at","label_available_at")):
        return None
    if not {"decision_time","available_at","label_available_at"} <= data.keys():
        raise ValueError("Supply decision_time, available_at (n × p) and label_available_at clocks")
    times = _array(data["decision_time"], 1)
    releases = _array(data["available_at"], 2)
    labels = _array(data["label_available_at"], 1)
    if times.size != n or releases.shape != sample[0].shape or labels.size != n:
        raise ValueError("One release time per feature value and one decision and label time per row")
    late = np.argwhere(releases > times[:, None])
    if late.size:
        i, j = late[0]
        raise ValueError(f"Feature unavailable at decision time for {sample[2][i]} / {names[j]}")
    return times, labels


def quality_profile(development, names, *, holdout=None, require_clocks=False, label="outcome"):
    """Inspect numeric columns, exact/affine target copies and train/test overlap.

    Inputs are dicts with x, y, ids and optional groups of dependent observations.
    available_at includes upstream release, feature construction and revision time.
    Rows in a group stay together. Independent provenance must still be checked.
    """
    _labels(names, len(names))
    if not names or label in names:
        raise ValueError("Separate the outcome column from the explanatory variables")
    dev = _sample(development, names, True)
    timing = _timing(development, names, dev, require_clocks)
    x, y, ids, groups = dev
    columns, proxies = {}, []
    for j, name in enumerate(names):
        vec = x[:, j]
        valid = np.isfinite(vec)
        unique = len(np.unique(vec[valid]))
        columns[name] = dict(missing=int((~valid).sum()), unique=unique, constant=unique <= 1)
        if valid.sum() >= 4 and unique > 1 and np.ptp(y[valid]) > 0:
            # Compare centered, normalized vectors. Avoid flagging tiny-scale noise as an exact copy.
            a = vec[valid] - vec[valid].mean()
            b = y[valid] - y[valid].mean()
            if np.linalg.norm(a - b * ((b @ a) / (b @ b))) <= 1e-11 * np.linalg.norm(a):
                proxies.append(name)
    repeated = len(ids) - len(np.unique(x, axis=0))
    shared_rows, shared_feature_vectors, holdout_n = [], 0, 0
    if holdout is not None:
        probe = _sample(holdout, names, True)
        xx, yy, tags, other_groups = probe
        holdout_n = len(tags)
        if set(tags).intersection(ids) or set(groups).intersection(other_groups):
            raise ValueError("Holdout row IDs and independent groups must be disjoint from development")
        test_clock = _timing(holdout, names, probe, timing is not None)
        if test_clock is not None:
            if timing is None or max(np.max(timing[1]), np.max(timing[0])) > np.min(test_clock[0]):
                raise ValueError("Development labels must be available before holdout decisions")
        def key(row):
            return tuple(float(z) if np.isfinite(z) else None for z in row)
        features = {key(row) for row in x}
        observed = {(key(row), z) for row, z in zip(x, y)}
        shared_feature_vectors = sum(key(row) in features for row in xx)
        shared_rows = [tag for tag,row,z in zip(tags,xx,yy) if (key(row), z) in observed]
    return dict(columns=columns, n=len(ids), independent_units=len(set(groups)),
                repeated_features=int(repeated), possible_target_proxies=proxies,
                holdout_n=holdout_n, matching_features=shared_feature_vectors,
                matching_rows=shared_rows, timing="declared" if timing else "unknown",
                caution="Matching rows may reflect real ties. Investigate records, target-derived features, "
                        "and assignment to independent units before making any claims.")


def _paired_ci(a, b, groups, samples, seed):
    """Paired loss difference a-b. Resample entire independent units, retain observation weighting."""
    if type(samples) is not int or not 100 <= samples <= 100000:
        raise ValueError("Use between 100 and 100000 bootstrap replications")
    diff = np.asarray(a) - b
    _, index = np.unique(groups, return_inverse=True)
    counts, totals = np.bincount(index), np.bincount(index, weights=diff)
    size = len(counts)
    record = dict(mean=float(diff.mean()), resampling_units=size, replicates=0,
                  few_units=size < 20, percentile_95=None,
                  scope="Paired test losses conditional on the fitted models. Assumes independent units.")
    if size < 2:
        return record
    rng = np.random.default_rng(seed)
    estimates = []
    block = max(1, 500000 // size)
    for j in range(0, samples, block):
        idx = rng.integers(size, size=(min(block, samples-j), size))
        estimates.extend(totals[idx].sum(axis=1) / counts[idx].sum(axis=1))
    record.update(replicates=samples, percentile_95=np.quantile(estimates, [.025,.975]).tolist())
    return record


def _summary(y, prediction):
    e = y - prediction
    tss = (y-y.mean()) @ (y-y.mean())
    return dict(n=len(y), mae=float(np.abs(e).mean()), rmse=float(np.sqrt(np.mean(e**2))),
                r2=float(1 - e @ e / tss) if tss > 0 else None)


def _fit(x, y, robust=False):
    # Standardize on this fit's own rows, then recover coefficients in original units.
    center, scale = x.mean(axis=0), x.std(axis=0)
    if min(scale) <= 0:
        raise ValueError("Constant feature, remove or reparameterize")
    z = np.column_stack([np.ones(len(y)), (x-center) / scale])
    if len(y) <= z.shape[1] or np.linalg.matrix_rank(z) < z.shape[1]:
        raise ValueError("Fitting needs positive residual degrees of freedom and full column rank")
    beta = np.linalg.lstsq(z, y, rcond=None)[0]
    weights = np.ones(len(y))
    converged = not robust
    for iteration in range(1, 201 if robust else 1):
        residuals = y - z @ beta
        if np.linalg.norm(residuals) <= 1e-12 * max(np.linalg.norm(y), np.finfo(float).tiny):
            converged = True
            break
        mad = np.median(abs(residuals)) / 0.6744897501960817
        if mad <= np.finfo(float).eps * np.linalg.norm(y):
            # MAD collapse can occur with exact inliers. A zero scale is not an ordinary fit.
            break
        weights = np.minimum(1., 1.345 * mad / np.maximum(abs(residuals), np.finfo(float).tiny))
        root = np.sqrt(weights)
        new, _, rank, _ = np.linalg.lstsq(z * root[:, None], y * root, rcond=None)
        if rank != z.shape[1]:
            break
        delta = np.linalg.norm(new-beta)
        beta = new
        if delta <= 1e-10 * max(np.linalg.norm(beta), mad):
            converged = True
            break
    params = np.r_[beta[0] - center @ (beta[1:] / scale), beta[1:] / scale]
    return params, dict(status="ok" if converged else "unstable", coefficients=params.tolist(),
                        fit=_summary(y, z @ beta), weights=weights.tolist() if robust else None)


def _influence(x, y, ids, names, ordered):
    from statsmodels.stats.diagnostic import het_breuschpagan
    from statsmodels.stats.stattools import durbin_watson, jarque_bera

    center, scale = x.mean(axis=0), x.std(axis=0)
    z = np.column_stack([np.ones(len(y)), (x-center)/scale])
    n, p = z.shape
    q, r = np.linalg.qr(z, mode="reduced")
    r_inv = np.linalg.solve(r, np.eye(p))
    pinv = r_inv @ q.T
    beta = pinv @ y
    res = y - z @ beta
    leverage = np.clip(np.sum(q*q, axis=1), 0., 1.)
    tss, rss = float((y-y.mean())@(y-y.mean())), float(res@res)
    stochastic = np.linalg.norm(res) > 1e-11 * max(np.linalg.norm(y), np.finfo(float).tiny)
    df = n-p
    s2 = rss / df
    valid = (1-leverage > 1e-10)
    hc3, bp, jb, dw = None, None, None, None
    if stochastic:
        if valid.all():
            unit = np.eye(p)
            unit[1:,1:] = np.diag(1/scale)
            unit[0,1:] = -center/scale
            hc3 = np.linalg.norm((unit @ pinv) * (res/(1-leverage)), axis=1).tolist()
        if np.ptp(res**2) > np.finfo(float).eps * rss:
            lm, prob, *_ = het_breuschpagan(res, z, robust=True)
            if _scalar(prob):
                bp = dict(statistic=float(lm), asymptotic_p=float(prob))
        jb_ = jarque_bera(res)
        jb = dict(statistic=float(jb_[0]), asymptotic_p=float(jb_[1]))
        if ordered:
            dw = float(durbin_watson(res))
    rows = []
    for i in range(n):
        h = float(leverage[i])
        row = dict(id=ids[i], leverage=h, residual=float(res[i]), high_leverage=h>2*p/n,
                   cook=None, dffits=None, studentized_deleted=None, loo_prediction=None,
                   sign_changes=[], r2_without=None, rank_lost=not bool(valid[i]))
        if valid[i]:
            e = float(res[i]/(1-h))
            row["loo_prediction"] = float(y[i] - e)
            new = beta - pinv[:,i]*e
            row["sign_changes"] = [v for v,a,b in zip(names,beta[1:],new[1:]) if a*b < 0 and
                                   min(abs(a),abs(b))>1e-10*np.std(y)]
            ss = max(0, rss - e * res[i])
            total = tss - (y[i]-y.mean())**2 * n/(n-1)
            if total > 1e-12*tss:
                row["r2_without"] = float(1 - ss/total)
            if stochastic:
                row["cook"] = float(h*e*e/(p*s2))
                if df>1 and ss>1e-12*rss:
                    t = float(res[i] / np.sqrt((1-h)*ss/(df-1)))
                    row.update(studentized_deleted=t, dffits=t*math.sqrt(h/(1-h)))
        rows.append(row)
    return dict(vif=dict(zip(names,(n * np.sum(r_inv[1:]**2, axis=1)).tolist())),
                condition_standardized=float(np.linalg.cond(z)),
                hc3_standard_errors=hc3, breusch_pagan_koenker=bp, jarque_bera=jb,
                durbin_watson=dw, df=df, rows=rows, variance_resolved=bool(stochastic),
                interpretation="Screening only. A high influence score cannot justify exclusion. "
                               "HC3 does not account for clustered or serial errors.")


def _review_case(case, names, ids, x, y):
    if not isinstance(case, dict) or case.get("id") not in ids:
        raise ValueError("Select a real development case")
    i = ids.index(case["id"])
    reason = case.get("kind")
    if reason not in {"measurement_error", "real_tail", "new_regime", "unresolved"}:
        raise ValueError("Classify the suspected case by its origin, independent of the fit")
    disposition = "retain_for_analysis"
    corrected = None
    if reason == "measurement_error":
        if not all(isinstance(case.get(k), str) and case[k].strip() for k in ("source", "record")):
            raise ValueError("A measurement error requires an independent source and a locatable record")
        disposition = "check_original_record"
        if "correction" in case:
            c = case["correction"]
            j = c["column"]
            if j != "response" and j not in names:
                raise ValueError("Unknown column")
            original = y[i] if j == "response" else x[i,names.index(j)]
            if (not _scalar(c.get("before")) or not _scalar(c.get("after"))
                    or original != c["before"] or original == c["after"]):
                raise ValueError("Correction does not match the raw value or does not change it")
            xx, yy = x.copy(), y.copy()
            if j == "response":
                yy[i] = c["after"]
            else:
                xx[i,names.index(j)] = c["after"]
            corrected = (xx, yy)
            disposition = "proposed_correction_pending_source_review"
    elif "correction" in case:
        raise ValueError("A real tail, another regime or an unresolved record is not a measurement error")
    elif reason == "new_regime":
        disposition = "assess_external_validity_by_regime"
    if set(case)-{"id","kind","source","record","correction"}:
        raise ValueError("Do not prescribe deletions based on model diagnostics")
    return i, disposition, corrected


def regression_review(development, names, *, holdout=None, case=None, ordered=False,
                      samples=999, seed=17):
    """Challenge a linear association with all original rows, Huber IRLS and every leave-one fit.

    Example case: {"id":"r9","kind":"measurement_error","source":"instrument ledger",
    "record":"p3 #9","correction":{"column":"response","before":0,"after":10}}.
    The correction and leave-one branches are counterfactual. No source is overwritten.
    Paired CIs compare absolute errors on the very same external observations.
    """
    if type(ordered) is not bool or "response" in names:
        raise ValueError("Use a boolean order flag and reserve response for the outcome")
    profile = quality_profile(development, names, holdout=holdout)
    x, y, ids, _ = _sample(development, names)
    if len(ids) <= x.shape[1]+2:
        raise ValueError("Too few residual degrees of freedom for deletion diagnostics")
    beta, original = _fit(x,y)
    robust, huber = _fit(x,y,True)
    variants = {"original":original, "huber":huber}
    parameters = {"original":beta, "huber":robust}
    diag = _influence(x,y,ids,names,ordered)
    current = None
    if case is not None:
        i, disposition, corrected = _review_case(case,names,ids,x,y)
        current = dict(case=case, disposition=disposition, source_verified=False,
                       policy="Keep original. Show omission only as sensitivity to this row.")
        mask = np.arange(len(y)) != i
        if diag["rows"][i]["rank_lost"]:
            variants["omission"] = dict(status="rank_loss")
        else:
            parameters["omission"], variants["omission"] = _fit(x[mask],y[mask])
        if corrected:
            parameters["correction"], variants["correction"] = _fit(*corrected)
    if holdout is not None:
        xt, yt, tags, group = _sample(holdout,names)
        ref_loss = abs(yt - (beta[0] + xt @ beta[1:]))
        for key, b in parameters.items():
            pred = b[0] + xt @ b[1:]
            variants[key]["external"] = dict(ids=tags, predictions=pred.tolist(), **_summary(yt,pred))
            variants[key]["mae_minus_original"] = _paired_ci(abs(yt-pred),ref_loss,group,samples,seed)
    return dict(profile=profile, models=variants, diagnostics=diag, review=current,
                external_available=holdout is not None,
                scope="Descriptive sensitivity. Deletion, a large fit R² and a small p value "
                      "do not establish generalization or causation. Inspect unequal leverage and timing.")


def binary_score(y, probability, *, threshold=0.5, fp_cost=1., fn_cost=1., bins=8):
    """Binary scores, with rows of the confusion matrix ordered by truth (0,1), columns by prediction."""
    from sklearn.metrics import average_precision_score, roc_auc_score
    y, p = _array(y,1), _array(probability,1)
    if y.shape!=p.shape or not set(y) <= {0,1} or min(p)<0 or max(p)>1:
        raise ValueError("Aligned labels 0/1 and probabilities in [0,1] required")
    if (not _scalar(threshold) or not 0<=threshold<=1 or type(bins) is not int or not 2<=bins<=100
            or not all(_scalar(v) and v>0 for v in (fp_cost, fn_cost))):
        raise ValueError("Check threshold, reliability bins and positive error costs")
    action = p >= threshold
    pos = y==1
    tn, fp, fn, tp = [int(v) for v in np.bincount(2*pos + action,minlength=4)]
    indices = np.minimum((bins*p).astype(int), bins-1)
    rows = []
    for i in range(bins):
        mask = indices == i
        if mask.any():
            rows.append(dict(bin=i, n=int(mask.sum()), predicted=float(p[mask].mean()),
                             observed=float(y[mask].mean())))
    return dict(threshold=float(threshold), matrix=[[tn,fp],[fn,tp]], n=len(y),
                prevalence=float(pos.mean()), accuracy=(tp+tn)/len(y),
                recall=tp/(tp+fn) if tp+fn else None,
                specificity=tn/(tn+fp) if tn+fp else None,
                precision=tp/(tp+fp) if tp+fp else None,
                f1=2*tp/(2*tp+fn+fp) if 2*tp+fn+fp else None,
                auc=float(roc_auc_score(y,p)) if len(set(y))==2 else None,
                average_precision=float(average_precision_score(y,p)) if pos.any() else None,
                average_cost=(fp_cost*fp+fn_cost*fn)/len(y),
                brier=float(np.mean((y-p)**2)), reliability=rows,
                ece=sum(r["n"]*abs(r["predicted"]-r["observed"]) for r in rows)/len(y))


def _predictor(name, seed):
    from sklearn.pipeline import make_pipeline
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.naive_bayes import GaussianNB
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis, QuadraticDiscriminantAnalysis
    choices = {
        "svc_linear": SVC(kernel="linear",C=1.,tol=1e-6),
        "svc_rbf": SVC(kernel="rbf",C=1.,gamma="scale",tol=1e-6),
        "knn": KNeighborsClassifier(n_neighbors=5, algorithm="kd_tree"),
        "gaussian_nb": GaussianNB(),
        "gbdt": GradientBoostingClassifier(
            n_estimators=60, max_depth=2, min_samples_leaf=3, learning_rate=.08, random_state=seed),
        "logit": LogisticRegression(max_iter=1500, random_state=seed),
        "forest": RandomForestClassifier(n_estimators=96, min_samples_leaf=2, n_jobs=1, random_state=seed),
        "lda": LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto"),
        "qda": QuadraticDiscriminantAnalysis(reg_param=.05),
    }
    if name not in choices:
        raise ValueError(f"Unknown classifier, choose from {list(choices)}")
    return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),
                         StandardScaler(), choices[name])


def _folds(y, groups, k, seed):
    from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
    unique = len(np.unique(groups))
    if type(k) is not int or k<2 or k>unique or min(np.bincount(y.astype(int),minlength=2))<k:
        raise ValueError("Insufficient independent outcomes for stratified folds")
    kwargs = dict(n_splits=k,shuffle=True,random_state=seed)
    split = (StratifiedGroupKFold(**kwargs).split(y,y,groups) if unique<len(y)
             else StratifiedKFold(**kwargs).split(y,y))
    pairs = list(split)
    for train, valid in pairs:
        if (set(groups[train]).intersection(groups[valid]) or
                len(set(y[train]))!=2 or len(set(y[valid]))!=2):
            raise ValueError("Insufficient independent events per split for nested calibration")
    return pairs


def _predict(predictor, x):
    probabilities = predictor.predict_proba(x)[:,1]
    if not np.isfinite(probabilities).all() or min(probabilities)<0 or max(probabilities)>1:
        raise ValueError("Classifier returned invalid probabilities")
    return probabilities


def _model(name, x, y, groups, seed, inner_folds):
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.exceptions import ConvergenceWarning
    pairs = _folds(y, groups, inner_folds, seed)
    if any(np.isnan(x[i]).all(axis=0).any() for i,_ in pairs):
        raise ValueError("An inner training split has an entirely missing feature")
    estimator = _predictor(name,seed)
    # Each inner out-of-fold score is produced without that row or any of its group.
    calibrated = CalibratedClassifierCV(estimator,method="sigmoid",cv=pairs,ensemble=False,n_jobs=1)
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        warnings.simplefilter("error", RuntimeWarning)
        calibrated.fit(x, y)
    return calibrated, pairs


def _threshold(y, p, fp_cost, fn_cost):
    # Sweep all distinct decision sets in O(n log n), including predict-none if reachable.
    reference = fp_cost/(fp_cost+fn_cost)
    order = np.argsort(p,kind="stable")
    prob, truth = p[order], y[order]
    levels = np.unique(np.r_[0., prob, reference, 1.])
    left = np.searchsorted(prob, levels,side="left")
    missed = np.r_[0.,np.cumsum(truth)][left]
    false = np.sum(truth==0) - (left-missed)
    risk = (missed*fn_cost + false*fp_cost)/len(y)
    idx = np.lexsort((levels, abs(levels-reference),risk))[0]
    return float(levels[idx])


def _cost(y, p, t, fp, fn):
    return np.where(p>=t, (1-y)*fp, y*fn)


def binary_challenge(development, holdout, names, *, label, candidates=("logit","gaussian_nb","knn","forest"),
                     fp_cost=1., fn_cost=1., folds=4, inner_folds=3, samples=999, seed=139,
                     matched_rows_reason=None, exchangeable_units=False):
    """Select a cost-sensitive binary rule in nested group folds, then score one independent holdout.

    Declare exchangeability, comparable availability clocks and row ids for each sample.
    Use groups for repeated units. For a time-dependent process use forward splits instead.
    Pre-specified logit, gaussian_nb, knn, forest, gbdt, lda, qda, svc_linear and
    svc_rbf are available. SVC uses the same nested calibration splits as its
    competitors. Its raw scores are margins without a Brier interpretation.
    Thresholds are optimized on outer out-of-fold predictions, not on the holdout.
    The single-case explanation changes one variable to its training median at a time.
    """
    from time import perf_counter
    import hashlib
    import json

    if (exchangeable_units is not True or not isinstance(label,str) or not label.strip()
            or holdout is None or not candidates or len(set(candidates)) != len(candidates)
            or not all(_scalar(v) and v>0 for v in (fp_cost,fn_cost))):
        raise ValueError("Declare exchangeable units, a label, distinct models, costs and an independent sample")
    profile = quality_profile(development,names,holdout=holdout,require_clocks=True,label=label)
    if profile["matching_rows"] and not (isinstance(matched_rows_reason,str) and matched_rows_reason.strip()):
        raise ValueError("Identical rows cross samples. Investigate and document genuine ties before fitting")
    if profile["possible_target_proxies"]:
        raise ValueError("Possible outcome leakage or deterministic target. Check feature provenance")
    x, y, ids, group = _sample(development,names,True)
    xt, yt, tags, test_group = _sample(holdout,names,True)
    if set(y)!={0,1} or not set(yt)<={0,1}:
        raise ValueError("Use binary 0/1 labels with both classes present in development")
    outer = _folds(y, group, folds, seed)
    costs = dict(fp_cost=fp_cost, fn_cost=fn_cost)
    scores, trials = {}, []
    trace = []
    for f,(train, valid) in enumerate(outer):
        inner = _folds(y[train],group[train],inner_folds,seed+f)
        trace.append(dict(outer_valid=[ids[j] for j in valid],
                          calibration=[[ids[train[i]] for i in v] for _,v in inner]))
    for name in candidates:
        probs = np.full(len(ids),np.nan)
        for f,(train, valid) in enumerate(outer):
            rec = dict(name=name, fold=f, n=len(train), validation_n=len(valid),
                       preprocess="fold median + missingness indicators + scaling",
                       calibration="nested sigmoid", objective="average_cost")
            start = perf_counter()
            try:
                predictor,_ = _model(name,x[train],y[train],group[train],seed+f,inner_folds)
                probs[valid] = _predict(predictor,x[valid])
                rec.update(status="success", brier=float(np.mean((y[valid]-probs[valid])**2)))
            except (ValueError, ArithmeticError, Warning, np.linalg.LinAlgError) as exc:
                rec.update(status="failed",reason=str(exc))
            rec["elapsed_s"] = perf_counter()-start
            trials.append(rec)
        if np.isfinite(probs).all():
            t = _threshold(y,probs,fp_cost,fn_cost)
            scores[name] = dict(score=binary_score(y,probs,threshold=t,**costs),
                                predictions=probs.tolist())
    if not scores:
        return dict(status="no_complete_candidate", profile=profile, trials=trials,
                    splits=trace, development=scores, selected=None, external=None)
    selected = min(scores, key=lambda k:(scores[k]["score"]["average_cost"],scores[k]["score"]["brier"],k))
    threshold = scores[selected]["score"]["threshold"]
    frozen = dict(selected=selected, threshold=threshold, names=list(names), seed=seed, folds=folds,
                  inner_folds=inner_folds, costs=costs, label=label, ids=ids, candidates=list(candidates),
                  development_sha256=hashlib.sha256(json.dumps(
                      [np.where(np.isfinite(x),x,None).tolist(),y.tolist(),group.tolist()],
                      ensure_ascii=False,allow_nan=False).encode()).hexdigest())
    signature = hashlib.sha256(json.dumps(frozen,sort_keys=True).encode()).hexdigest()
    report = dict(profile=profile, trials=trials, splits=trace, development=scores,
                  selected=selected, frozen=frozen, frozen_sha256=signature,
                  matched_rows_reason=matched_rows_reason, external=None,
                  scope="OOF metrics include threshold and model selection. Use the untouched holdout "
                        "for performance. Group exchangeability and label provenance require independent review.")
    try:
        model,_ = _model(selected,x,y,group,seed,inner_folds)
        probability = _predict(model,xt)
        original = _predictor(selected,seed).fit(x,y)
        raw = _predict(original,xt) if hasattr(original,"predict_proba") else None
        margin = original.decision_function(xt) if raw is None else None
        if raw is None and not np.isfinite(margin).all():
            raise ValueError("Invalid margin")
    except (ValueError, ArithmeticError, Warning, np.linalg.LinAlgError) as exc:
        return dict(report,status="refit_failed", reason=str(exc))
    risk = _cost(yt,probability,threshold,fp_cost,fn_cost)
    reference = fp_cost/(fp_cost+fn_cost)
    constant = np.full(len(yt), y.mean())
    ref_loss = _cost(yt,constant,reference,fp_cost,fn_cost)
    if raw is None:
        assigned = original.predict(xt)
        raw_loss = _cost(yt,assigned,.5,fp_cost,fn_cost)
        raw_score = dict(labels=assigned.astype(int).tolist(),margin=margin.tolist(),
                         average_cost=float(raw_loss.mean()),brier=None,
                         rule="SVC decision. Zero margins use the classifier tie rule.")
        brier_diff = None
    else:
        raw_loss = _cost(yt,raw,reference,fp_cost,fn_cost)
        raw_score = binary_score(yt,raw,threshold=reference,**costs)
        brier_diff = _paired_ci((yt-probability)**2,(yt-raw)**2,test_group,samples,seed)
    perturbed = np.tile(xt[0],(len(names),1))
    np.fill_diagonal(perturbed,np.nanmedian(x,axis=0))
    deltas = probability[0] - _predict(model,perturbed)
    explanation = dict(id=tags[0], probability=float(probability[0]),
                       probability_minus_median_substitution=dict(zip(names,deltas.tolist())),
                       scope="Local model response only. Correlated features may form unrealistic pairs. "
                             "Neither a causal effect nor an additive decomposition.")
    external = dict(ids=tags, predictions=probability.tolist(),
                    score=binary_score(yt,probability,threshold=threshold,**costs),
                    calibrated_at_cost_threshold=binary_score(yt,probability,threshold=reference,**costs),
                    uncalibrated=raw_score,
                    prior=binary_score(yt,constant,threshold=reference,**costs),
                    cost_minus_prior=_paired_ci(risk,ref_loss,test_group,samples,seed),
                    cost_minus_uncalibrated_default=_paired_ci(risk,raw_loss,test_group,samples,seed),
                    brier_minus_uncalibrated=brier_diff,
                    local_explanation=explanation)
    return dict(report,status="scored", external=external)


def linear_intervals(x, y, queries, *, target, unit, alpha=.05):
    """Pointwise OLS intervals with an intercept and *fixed* predictor choices.

    Distinguish a conditional mean (mean) from one independent new observation
    (individual). Return both so the inferential target can be peer reviewed.
    Normal iid errors, constant variance and a correctly specified linear
    conditional mean are assumptions. Do not apply post selection, with cluster
    dependence, or to uncertain future covariates as if they were known.
    """
    from scipy.stats import t
    from scipy.optimize import linprog
    if target not in ("mean","individual") or not isinstance(unit,str) or not unit.strip():
        raise ValueError("State whether the target is a mean or an individual, and give its unit")
    if not _scalar(alpha) or not 0<alpha<1:
        raise ValueError("Use 0 < alpha < 1")
    x,y,q=_array(x,2),_array(y,1),_array(queries,2)
    n,p=x.shape
    if len(y)!=n or q.shape[1]!=p or not n>p+1:
        raise ValueError("Align inputs and require positive residual degrees of freedom")
    center,scale=x.mean(0),x.std(0)
    if np.any(scale==0):
        raise ValueError("Constant predictor duplicates the intercept")
    z=np.column_stack([np.ones(n),(x-center)/scale])
    rows=np.column_stack([np.ones(len(q)),(q-center)/scale])
    u,s,vt=np.linalg.svd(z,full_matrices=False)
    if s[-1] <= s[0]*np.finfo(float).eps*max(z.shape):
        raise ValueError("Regression coefficient vector not identified")
    coefficients=vt.T@((u.T@y)/s)
    df=n-p-1
    residual=y-z@coefficients
    noise=float(np.linalg.norm(residual)/math.sqrt(df))
    if np.linalg.norm(residual)<=np.linalg.norm(y)*np.finfo(float).eps*max(z.shape)*4:
        raise ValueError("Negligible residual variance. Review measurement precision before interval estimation")
    critical=float(t.isf(alpha/2,df))
    result=[]
    for i,row in enumerate(rows):
        leverage=float(np.square((vt@row)/s).sum())
        pred=float(row@coefficients)
        hull=linprog(np.zeros(n),A_eq=z.T,b_eq=row,method="highs")
        status="outside" if hull.status==2 else "inside" if hull.success else "indeterminate"
        def limits(offset):
            margin=critical*noise*math.sqrt(leverage+offset)
            return [pred-margin,pred+margin]
        result.append(dict(index=i,value=pred,leverage=leverage,hull=status,
                           mean=limits(0),individual=limits(1),requested=limits(int(target=="individual"))))
    if not np.isfinite(critical) or any(not np.isfinite(a["individual"]).all() for a in result):
        raise ValueError("Nonfinite endpoints. Check data scale and probability")
    return dict(target=target,unit=unit,alpha=alpha,df=df,n=n,pointwise=True,
                rms_residual_df=noise,condition_scaled=float(s[0]/s[-1]),rows=result,
                outside=[r["index"] for r in result if r["hull"]=="outside"],
                scope="Gaussian iid errors, fixed model. Hull warnings require extrapolation review.")


def factorial(values, names, *, replication, order=None):
    """Fixed-effect balanced crossed experiments with a final replicate axis.

    replication='independent' means iid errors at all cells and replicates.
    'block' means each replicate spans all cells as a complete additive block.
    'none' means one run per cell, so the highest interactions must be assumed
    absent before testing lower terms. order is the maximum interaction order
    in the fitted model. Report the complete orthogonal SS decomposition, even
    for terms pooled into error. Not for repeated subjects or split plots.
    """
    from itertools import combinations
    from scipy.stats import f
    d=len(names)
    names=_labels(names,d)
    if not 1<=d<=6 or replication not in ("independent","block","none"):
        raise ValueError("Declare 1..6 crossed factors and the replication design")
    x=_array(values,d+1)
    runs=x.shape[-1]
    if min(x.shape[:-1])<2 or (replication=="none")!=(runs==1):
        raise ValueError("Require at least two levels per factor, and an explicit final replicate axis")
    if order is None:
        order=d
    if type(order) is not int or not 1<=order<=d:
        raise ValueError("Select the highest included order")
    # Orthogonal averaging/centering operators for a complete Cartesian design.
    # Using deviations rather than raw second moments avoids cancellation.
    centered=x-x.mean()
    cells=centered.mean(-1,keepdims=True)
    block=centered.mean(tuple(range(d)),keepdims=True) if replication=="block" else 0.
    pure=centered-cells-block
    residual_ss=float(np.sum(pure*pure))
    blocks=dict(ss=float(np.sum(np.square(block))*cells.size),df=runs-1 if replication=="block" else 0)
    residual_df=cells.size*(runs-1)-blocks["df"]
    terms=[]
    for k in range(1,d+1):
        for axes in combinations(range(d),k):
            rest=tuple(i for i in range(d) if i not in axes)
            effect=cells.mean(rest,keepdims=True)
            for i in axes:
                effect=effect-effect.mean(i,keepdims=True)
            ss=float(np.sum(effect**2)*(x.size//effect.size))
            df=math.prod(x.shape[i]-1 for i in axes)
            if k>order:
                residual_df+=df
                residual_ss+=ss
            terms.append(dict(factors=[names[i] for i in axes],df=df,ss=ss,in_model=k<=order))
    total=float((centered**2).sum())
    partition=math.fsum([blocks["ss"],residual_ss]+[t["ss"] for t in terms if t["in_model"]])
    if (not math.isclose(total,partition,rel_tol=1e-10) or
            residual_df+blocks["df"]+sum(t["df"] for t in terms if t["in_model"])!=x.size-1):
        raise ArithmeticError("Decomposition failed. Re-center or check the numerical scale")
    reason=None
    if not residual_df:
        reason="no_residual_df"
    elif not total or residual_ss<=np.finfo(float).eps**2*total*max(x.shape)**2:
        reason="negligible_error"
    for term in terms:
        term.update(f=None,p=None,partial_eta2=None)
        if reason is None and term["in_model"]:
            stat=term["ss"]/term["df"]/(residual_ss/residual_df)
            term.update(f=stat,p=float(f.sf(stat,term["df"],residual_df)),
                        partial_eta2=term["ss"]/(term["ss"]+residual_ss))
    return dict(n=x.size,replication=replication,order=order,terms=terms,total_ss=total,blocks=blocks,
                error=dict(ss=residual_ss,df=residual_df),tests_unavailable=reason,
                scope="Gaussian equal-variance errors. Unadjusted p values. Inspect interactions "
                      "before interpreting averages. Omitted interactions are pooled into error.")


def gaussian_check(values, *, resolution, samples=4999, seed=7):
    """Fit-check iid Gaussian data, re-estimating mean and sample SD in each draw.

    resolution=0 for continuous data. For nearest-grid readings with origin
    zero use their positive step. Simulate rounding as well as parameter fitting.
    Report both ECDF one-sided gaps; never reuse fixed-CDF KS critical values.
    The rounded composite null uses plug-in parameters, hence approximate, not
    an exact Lilliefors test. A non-rejection is not evidence of equivalence.
    """
    from scipy.special import ndtr
    a=_array(values,1)
    n=len(a)
    if (n<4 or np.ptp(a)==0 or type(samples) is not int or not 100<=samples<=100000
            or type(seed) is not int or seed<0 or not _scalar(resolution) or resolution<0):
        raise ValueError("Check sample size, variability, resolution, repetitions and seed")
    if not resolution and np.unique(a).size<n:
        raise ValueError("Ties under a continuous null. Specify measurement resolution or another law.")
    if resolution and not np.allclose(a/resolution,np.rint(a/resolution),rtol=0,atol=1e-7):
        raise ValueError("Observations must lie on the declared zero-based grid")
    frac=np.arange(n)/n
    def gaps(x):
        mu=x.mean(1,keepdims=True)
        sd=x.std(1,ddof=1,keepdims=True)
        ordered=np.sort(x,axis=1)-mu
        # Supremum over all support points. For a grid, the extremes between
        # consecutive observed values occur at the two bracketing jumps.
        z=np.where(sd>0,sd,1)
        plus=(frac+1/n-ndtr((ordered+.5*resolution)/z)).max(1)
        minus=(ndtr((ordered-.5*resolution)/z)-frac).max(1)
        return np.maximum(0,plus),np.maximum(0,minus),(sd==0).ravel()
    plus,minus,_=gaps(a[None,:])
    obs=float(max(plus[0],minus[0]))
    rng=np.random.default_rng(seed)
    exceed=degenerate=0
    size=max(1,500000//n)
    for first in range(0,samples,size):
        simulated=rng.normal(a.mean(),a.std(ddof=1),size=(min(samples-first,size),n))
        if resolution:
            simulated=resolution*np.rint(simulated/resolution)
        hi,lo,bad=gaps(simulated)
        degenerate+=int(bad.sum())
        exceed+=int(((np.maximum(hi,lo)>=obs) & ~bad).sum())
    bounds=[(1+exceed)/(samples+1),(1+exceed+degenerate)/(samples+1)]
    return dict(n=n,statistic=obs,plus=float(plus[0]),minus=float(minus[0]),step=resolution,
                seed=seed,samples=samples,exceed=exceed,degenerate=degenerate,
                p=None if degenerate else bounds[0],p_range=bounds,
                scope="Parametric bootstrap with refitting. Bounds reflect undefined replicates, "
                      "not sampling uncertainty or proof that any candidate distribution is correct.")


def group_means(groups, *, unit, primary, independent_units, alpha=.05):
    """Contrast classical and Welch one-way tests of equality of all means.

    Declare assumptions and the primary test before inspecting p values.
    Inference is conditional on normal independent observations, with a common
    variance additionally required for pooling. The Welch test is approximate.
    No pretest switch and no inference about individual pairs or equivalence.
    """
    from scipy.stats import f
    if (not isinstance(groups,dict) or len(groups)<2 or not isinstance(unit,str) or not unit.strip()
            or primary not in ("pooled","welch") or independent_units is not True or not _scalar(alpha)
            or not 0<alpha<1):
        raise ValueError("Specify independent groups, unit, primary test and size")
    labels=_labels(list(groups),len(groups))
    data=[_array(groups[k],1) for k in labels]
    k=len(data)
    n=np.asarray(list(map(len,data)))
    if n.min()<2:
        raise ValueError("Need replicates within every group")
    means=np.array([a.mean() for a in data])
    var=np.array([a.var(ddof=1) for a in data])
    total=int(n.sum())
    ss=float(n@np.square(means-np.average(means,weights=n)))
    err=float(var@(n-1))
    def contrast(stat,df):
        p=float(f.sf(stat,k-1,df))
        if not np.isfinite([stat,df,p]).all():
            raise ValueError("Check numerical scale")
        return dict(f=float(stat),df=[k-1,float(df)],p=p,reject=p<alpha)
    pooled=contrast(ss/(k-1)*(total-k)/err,total-k) if err else None
    welch=None
    if np.all(var>0):
        w=n/var
        s=np.sum((1-w/w.sum())**2/(n-1))
        stat=w@np.square(means-np.average(means,weights=w))/(k-1)
        welch=contrast(stat/(1+2*(k-2)*s/(k*k-1)),(k*k-1)/(3*s))
    tests=dict(welch=welch,pooled=pooled)
    change=None if not welch else pooled["reject"]!=welch["reject"]
    return dict(labels=labels,unit=unit,primary=primary,alpha=alpha,tests=tests,
                summaries=[dict(group=v,n=int(m),mean=float(a),variance=float(b))
                           for v,m,a,b in zip(labels,n,means,var)],
                decision_sensitive=change,primary_available=tests[primary] is not None,
                scope="Omnibus tests, not proof of equivalence or effects in every pair. "
                      "Null results mark unavailable tests for degenerate within-group variance.")


def _regression_protocol(candidates):
    """A small closed repertoire. Seeds are repetitions, never hyperparameters."""
    out={}
    for trial in candidates:
        if not isinstance(trial,dict):
            raise ValueError("Describe each regression by a named specification")
        c=dict(trial)
        name=c.pop("name",None)
        model=c.pop("model",None)
        allowed={"ridge":{"alpha"},"ols":set(),"rbf":{"gamma","alpha"},
                 "mlp":{"width","alpha","iterations","seeds"},"svr":{"C","epsilon","gamma"},
                 "gbdt":{"trees","leaf","depth","rate","seeds"},
                 "forest":{"trees","leaf","seeds"},"knn":{"neighbors"}}
        if (not isinstance(name,str) or not name.strip() or name in out
                or name in ("persistence","seasonal","mean")
                or model not in allowed or set(c)!=allowed[model]):
            raise ValueError("Unique candidate names and explicit parameters required")
        for key,value in c.items():
            if key=="seeds":
                if (not isinstance(value,list) or not 1<=len(value)<=40 or
                        any(type(v) is not int or not 0<=v<=2**32-1 for v in value) or
                        len(set(value))!=len(value)):
                    raise ValueError("Use distinct deterministic seeds")
            elif key in ("width","iterations","trees","leaf","neighbors","depth"):
                if type(value) is not int or not 1<=value<=dict(
                        width=512,iterations=20000,trees=2000,leaf=5000,neighbors=5000,depth=40)[key]:
                    raise ValueError(f"Invalid positive {key}")
            elif key=="rate" and (not _scalar(value) or not 0<value<=1):
                raise ValueError("Choose a shrinkage rate in (0,1]")
            elif not _scalar(value) or not 0<value<=1.e10:
                raise ValueError(f"Specify positive finite {key}")
        if dict(model=model,**c) in out.values():
            raise ValueError("Duplicate specifications")
        out[name]=dict(model=model,**c)
    return out


def _regressor(spec,seed):
    from sklearn import ensemble,kernel_ridge,linear_model,neighbors,neural_network,svm
    mode=spec["model"]
    p={k:v for k,v in spec.items() if k not in ("seeds","model")}
    if mode=="ols":
        return linear_model.LinearRegression()
    if mode=="ridge":
        return linear_model.Ridge(**p)
    if mode=="rbf":
        return kernel_ridge.KernelRidge(kernel="rbf",**p)
    if mode=="svr":
        return svm.SVR(kernel="rbf",**p)
    if mode=="knn":
        return neighbors.KNeighborsRegressor(n_neighbors=p["neighbors"],algorithm="brute")
    if mode=="gbdt":
        return ensemble.GradientBoostingRegressor(n_estimators=p["trees"],max_depth=p["depth"],
              learning_rate=p["rate"],min_samples_leaf=p["leaf"],random_state=seed)
    if mode=="forest":
        return ensemble.RandomForestRegressor(n_estimators=p["trees"],
              min_samples_leaf=p["leaf"],random_state=seed,n_jobs=1)
    if mode=="mlp":
        return neural_network.MLPRegressor(hidden_layer_sizes=(p["width"],),alpha=p["alpha"],
              activation="tanh",solver="lbfgs",max_iter=p["iterations"],
              max_fun=p["iterations"]*20,random_state=seed)
    raise ValueError("Unknown regression family")


def _regression_fit(spec,x,y,query):
    """No test outcome, test statistics or target-derived hyperparameter passed."""
    from time import perf_counter
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.preprocessing import StandardScaler
    xx=StandardScaler().fit(x)
    yy=StandardScaler().fit(y.reshape(-1,1))
    z=xx.transform(x)
    v=yy.transform(y.reshape(-1,1)).ravel()
    trials=[]
    for seed in spec.get("seeds",[None]):
        start=perf_counter()
        row=dict(seed=seed,ok=False,prediction=None,train_rmse=None)
        try:
            if spec["model"]=="ols" and np.linalg.matrix_rank(z)<z.shape[1]:
                raise ValueError("Nonidentifiable unrestricted slopes")
            reg=_regressor(spec,seed)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                reg.fit(z,v)
                f=yy.inverse_transform(reg.predict(xx.transform(query)).reshape(-1,1))
                yhat=yy.inverse_transform(reg.predict(z).reshape(-1,1)).ravel()
            row["warnings"]=[str(w.message)[:400] for w in caught]
            if not np.isfinite(f).all() or not np.isfinite(yhat).all():
                raise ValueError("Non-finite prediction")
            row.update(train_rmse=math.sqrt(float(np.mean((y-yhat)**2))),
                       prediction=float(f[0,0]))
            if any(issubclass(w.category,ConvergenceWarning) for w in caught):
                raise ValueError("Nonconvergence")
            row.update(ok=True,exit="fit")
        except (ValueError,ArithmeticError,np.linalg.LinAlgError,RuntimeError) as e:
            row["exit"]=str(e)[:350]
        row["elapsed_s"]=perf_counter()-start
        trials.append(row)
    # Dropping an adverse seed would silently change the preregistered algorithm.
    success=all(row["ok"] for row in trials)
    predictions=[row["prediction"] for row in trials] if success else []
    return dict(repeats=trials,prediction=float(np.mean(predictions)) if success else None,
                spread=[min(predictions),max(predictions)] if success else None)


def _trajectory_scores(rows):
    common=[r for r in rows if all(v["prediction"] is not None for v in r["runs"].values())]
    def metrics(recs,key):
        e=[r["runs"][key]["prediction"]-r["actual"] for r in recs]
        return dict(n=len(e),mae=float(np.mean(np.abs(e))),rmse=float(np.linalg.norm(e)/len(e)**.5),
                   bias=float(np.mean(e))) if e else None
    scores={}
    for name in rows[0]["runs"]:
        ok=[r for r in rows if r["runs"][name]["prediction"] is not None]
        scores[name]=dict(full=metrics(ok,name) if len(ok)==len(rows) else None,
                          available=metrics(ok,name),common=metrics(common,name),
                          failed=[r["id"] for r in rows if r["runs"][name]["prediction"] is None],
                          failure_rate=1-len(ok)/len(rows))
    return scores


def rolling_regression(data,names,*,target,unit,development,holdout,candidates,
                       period=1,criterion="mae",lookback=None):
    """Temporal supervised regression with delayed releases and fixed reference models.

    One trajectory, one target per decision, in increasing decision_time order.
    data: x, y, ids, available_at (features), decision_time and label_available_at.
    development and holdout list row IDs to predict, in order. The final
    specification is frozen before any holdout outcomes can enter selection.
    Refit at each decision using then-released earlier outcomes. All rows must
    contain only the vintage available at their historical decision (including
    preprocessing). Changes of vintage require reconstructing that input table.
    period>1 requires complete regular slots. Last known matching season is used.

    Model options: ols, ridge(alpha), rbf(gamma,alpha) kernel ridge,
    svr(C,epsilon,gamma), knn(neighbors), forest(trees,leaf,seeds),
    gbdt(trees,leaf,depth,rate,seeds) and
    mlp(width,alpha,iterations,seeds). Give each specification a unique name.
    Training-only standardization of X and y. Stochastic repetitions are
    averaged; a failed fit invalidates the whole ensemble for that origin.
    """
    import hashlib
    import json
    if (not all(isinstance(s,str) and s.strip() for s in (target,unit)) or
            not names or target in names or "groups" in data or criterion not in ("mae","rmse")):
        raise ValueError("One trajectory, distinct features and target, named unit, MAE or RMSE")
    names=_labels(names,len(names))
    sample=_sample(data,names)
    x,y,tags,_=sample
    decisions,released=_timing(data,names,sample,True)
    if not (np.all(np.diff(decisions)>0) and np.all(released>decisions)):
        raise ValueError("Require ordered decisions before response release")
    if (type(period) is not int or not 1<=period<=len(tags)
            or (lookback is not None and (type(lookback) is not int or lookback<2))):
        raise ValueError("Positive integer period and a window of at least two decisions")
    if period>1 and not np.allclose(np.diff(decisions),decisions[1]-decisions[0],rtol=1e-10,atol=0):
        raise ValueError("Seasonal lags require regular decision slots")
    indices={r:i for i,r in enumerate(tags)}
    order=[]
    for subset in (development,holdout):
        if not subset or any(k not in indices for k in _labels(subset,len(subset))):
            raise ValueError("List the row IDs of both stages")
        order.append([indices[k] for k in subset])
    dev,test=order
    if sorted(set(dev+test))!=dev+test or max(released[dev])>decisions[test[0]]:
        raise ValueError("Selection must finish with fully released development labels before testing")
    specs=_regression_protocol(candidates)
    refs=["mean","persistence"]+(["seasonal"] if period>1 else [])
    warnings_list=set()
    def trial(i,models):
        start=0 if lookback is None else max(0,i-lookback)
        rows=np.arange(start,i)
        fit=rows[released[rows]<=decisions[i]]
        if len(fit)<2:
            raise ValueError(f"Too few previously released outcomes at {tags[i]}")
        prior=y[fit]
        relevant=fit[(i-fit)%period==0]
        values={"mean":float(prior.mean()),"persistence":float(prior[-1])}
        if period>1:
            values["seasonal"]=float(y[relevant[-1]]) if relevant.size else None
        runs={k:dict(prediction=v) for k,v in values.items()}
        xt=x[fit]
        outside=[k for k,a,b,q in zip(names,xt.min(axis=0),xt.max(axis=0),x[i]) if q<a or q>b]
        proxy=[]
        if len(fit)>=4 and np.ptp(prior)>0:
            b=prior-prior.mean()
            for k,a in zip(names,xt.T):
                a=a-a.mean()
                if np.linalg.norm(a)>0 and np.linalg.norm(a-b*(a@b)/(b@b))<=1e-11*np.linalg.norm(a):
                    proxy.append(k)
                    warnings_list.add("Affine response proxy; check independent feature provenance")
        for name,spec in models.items():
            runs[name]=_regression_fit(spec,xt,prior,x[i:i+1])
        return dict(id=tags[i],decision=float(decisions[i]),train_ids=[tags[j] for j in fit],
                    pending_ids=[tags[j] for j in rows if released[j]>decisions[i]],
                    n=int(len(fit)),outside_margins=outside,possible_proxies=proxy,
                    actual=float(y[i]),runs=runs)
    first=[trial(i,specs) for i in dev]
    scores=_trajectory_scores(first)
    eligible=[k for k,v in scores.items() if v["full"]]
    chosen=min(eligible,key=lambda k:scores[k]["full"][criterion])
    lock=dict(name=chosen,specification=specs.get(chosen),criterion=criterion,development=development,
              names=names,target=target,unit=unit,period=period,lookback=lookback,search=specs)
    protocol=hashlib.sha256(json.dumps(lock,sort_keys=True,allow_nan=False).encode()).hexdigest()
    frozen={} if chosen in refs else {chosen:specs[chosen]}
    final=[trial(i,frozen) for i in test]
    if len(test)==1:
        warnings_list.add("One test case is not evidence of systematic superiority")
    return dict(protocol=lock,protocol_sha256=protocol,development=first,holdout=final,
                scores=dict(development=scores,holdout=_trajectory_scores(final)),
                cautions=sorted(warnings_list),scope="Conditional replay with declared clocks. "
                "Overlapping training sets and horizons preclude treating forecast errors as independent. "
                "The frozen specification is refitted when additional labels become available.")
