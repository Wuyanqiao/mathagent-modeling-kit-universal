"""Small, explicitly scoped panel contrasts and observational design diagnostics.

These estimate numerical contrasts. Neither matching, placebo pushes nor
failure to reject a pre-period test establishes a causal interpretation.
"""
from __future__ import annotations

import itertools
import math
from typing import Any, Sequence

import numpy as np
import pandas as pd
from scipy.stats import f as fisher_f, t as student_t


def _panel(df,y,unit,time,treat,post=None,controls=()):
    names=[y,unit,time,treat,*controls]+([post] if post is not None else [])
    if (not isinstance(df,pd.DataFrame) or not df.columns.is_unique or
            any(c not in df.columns for c in names) or len(set(names))!=len(names) or df.empty):
        raise ValueError("Supply nonempty panel data and different named columns")
    d=df[names].reset_index(drop=True).copy()
    if d.isnull().values.any() or d.duplicated([unit,time]).any():
        raise ValueError("Each unit and time pair must be unique and fully observed")
    if any(not pd.api.types.is_numeric_dtype(d[c]) or not np.isfinite(d[c].astype(float)).all()
           for c in names if c!=unit):
        raise ValueError("Use finite numeric periods, indicators, outcomes and controls")
    if (set(d[treat])!={0,1} or (d.groupby(unit,observed=True)[treat].nunique()!=1).any()):
        raise ValueError("Use a fixed binary group. Staggered adoption requires cohort comparisons.")
    if post is not None:
        flags=d.groupby(time,observed=True)[post]
        if (set(d[post])!={0,1} or (flags.nunique()!=1).any()
                or not flags.first().sort_index().is_monotonic_increasing):
            raise ValueError("A common ordered intervention date is required")
    d[treat]=d[treat].astype(int)
    if post is not None:
        d[post]=d[post].astype(int)
    return d


def _support(d,unit,time,treat):
    # Reject a non-estimable contrast rather than accepting a minimum-norm
    # coefficient for an empty cell.
    if (d.groupby(time,observed=True)[treat].nunique()!=2).any():
        raise ValueError("Both groups must be represented in each comparison period")
    if d.groupby(unit,observed=True).size().min()<2:
        raise ValueError("At least two observations per unit required")
    groups=d.groupby(unit,observed=True)[treat].first()
    return dict(units=int(len(groups)),treated=int(groups.sum()),periods=int(d[time].nunique()),
                balanced=len(groups)*d[time].nunique()==len(d))


def _fe_fit(d,response,regressors,unit,time,covariance):
    """Use a column-scaled design and check rank before inference.

    HC3 assumes independent errors. For arbitrary within-unit correlation,
    cluster by unit using the CR1 finite-sample factor and G-1 reference df.
    """
    if covariance not in ("HC3","unit_cluster"):
        raise ValueError("Select HC3 or unit_cluster")
    codes,labels=pd.factorize(d[unit])
    g=len(labels)
    if covariance=="unit_cluster" and g<3:
        raise ValueError("More independent clusters needed")
    times=d[time].nunique()
    n=len(d)
    if n*(g+times+regressors.shape[1])>35_000_000:
        raise ValueError("For large panels use a sparse fixed-effects implementation")
    dummy=[pd.get_dummies(v,drop_first=True,dtype=float).to_numpy()
           for v in (codes,d[time].to_numpy())]
    X=np.column_stack((np.ones(n),regressors,*dummy))
    y=d[response].to_numpy(dtype=float)
    scale=np.linalg.norm(X,axis=0)
    k=len(scale)
    if (n<=k or np.any(scale==0) or not np.isfinite(scale).all()):
        raise ValueError("Unidentified effects or no residual degrees of freedom")
    X=X/scale
    U,s,V=np.linalg.svd(X,full_matrices=False)
    if min(s)<=max(s)*np.finfo(float).eps*max(X.shape):
        raise ValueError("Rank deficient: effect or control absorbed by fixed effects")
    linear_map=(V.T/s)@U.T
    beta=linear_map@y
    errors=y-X@beta
    b=beta/scale
    influence=linear_map.T/scale[None,:]
    if covariance=="HC3":
        leave=1-np.sum(U*U,axis=1)
        if min(leave)<1.e-10:
            raise ValueError("Near-unit leverage makes HC3 undefined")
        weighted=influence*(errors/leave)[:,None]
        cov=weighted.T@weighted
        df=n-k
    else:
        contributions=np.zeros((g,k))
        np.add.at(contributions,codes,influence*errors[:,None])
        cov=contributions.T@contributions*(g/(g-1))*((n-1)/(n-k))
        df=g-1
    sst=np.linalg.norm(y-y.mean())
    r2=float(1-(np.linalg.norm(errors)/sst)**2) if sst else None
    if np.linalg.norm(errors)<=np.linalg.norm(y)*max(X.shape)*np.finfo(float).eps:
        cov[:]=0
    if not np.isfinite(cov).all() or not np.isfinite(b).all():
        raise ArithmeticError("Ill-scaled panel")
    return b,cov,r2,df,float(s[0]/s[-1])


def _contrast(value,variance,df):
    se=math.sqrt(max(0.,variance))
    if se==0:
        return dict(se=se,t_stat=None,p_value=None,ci_95=None)
    z=float(value/se)
    p=float(2*student_t.sf(abs(z),df=df))
    margin=float(student_t.ppf(.975,df=df))*se
    return dict(se=se,t_stat=z,p_value=p,ci_95=[float(value-margin),float(value+margin)])


def did_twfe(df:pd.DataFrame,*,y_col:str,unit_col:str,time_col:str,treat_col:str,post_col:str,
             controls:Sequence[str]|None=None,covariance:str="HC3")->dict[str,Any]:
    """Two-way fixed-effects interaction for fixed groups and a common date.

    The legacy att key holds a regression coefficient. A causal effect needs
    a justified comparison group, no anticipation/interference, correct timing
    and suitable trend assumptions. Do not include post-treatment controls.
    Specify unit_cluster for within-unit dependence when many units are independent.
    """
    cols=list(controls or [])
    d=_panel(df,y_col,unit_col,time_col,treat_col,post_col,cols)
    design=_support(d,unit_col,time_col,treat_col)
    reg=np.column_stack([d[treat_col].astype(float)*d[post_col],d[cols].to_numpy(dtype=float)])
    beta,cov,r2,df_ref,cond=_fe_fit(d,y_col,reg,unit_col,time_col,covariance)
    stats=_contrast(beta[1],cov[1,1],df_ref)
    p=stats["p_value"]
    return dict(att=float(beta[1]),**stats,significant_05=None if p is None else p<.05,
                r2=r2,n_obs=len(d),support=design,covariance=covariance,df=df_ref,
                scaled_condition=cond,scope="Common-time interaction. Identification assumptions "
                   "are external. HC3 does not correct within-unit serial correlation. "
                   "Cluster inference needs sufficiently many independent clusters.")


def parallel_trend_event_study(
    df:pd.DataFrame,*,y_col:str,unit_col:str,time_col:str,treat_col:str,
    event_time:int|float,window:tuple[int,int]=(-3,3),ref_rel:int=-1,
    covariance:str="unit_cluster",
)->dict[str,Any]:
    """Trim to a common event window and test pre-period contrasts jointly.

    Never fold omitted tails into the reference. A missing reference or
    missing group in any requested period is an error. A missing testable
    lead, singular covariance or no residual noise gives an unknown screen.
    """
    if (len(window)!=2 or any(type(k) is not int for k in (*window,ref_rel)) or
            not window[0]<=ref_rel<0<=window[1] or not math.isfinite(event_time)):
        raise ValueError("Event window must contain a pre-treatment reference and time zero")
    data=_panel(df,y_col,unit_col,time_col,treat_col)
    rel=data[time_col].to_numpy(float)-float(event_time)
    take=(rel>=window[0])&(rel<=window[1])
    d=data.loc[take].reset_index(drop=True)
    rel=rel[take]
    if (window[1]-window[0]+1>len(d) or set(rel)!=set(range(window[0],window[1]+1))):
        raise ValueError("Need a complete consecutive event window in the specified time unit")
    support=_support(d,unit_col,time_col,treat_col)
    if d.loc[rel==ref_rel,unit_col].nunique()!=support["units"]:
        raise ValueError("Reference period missing for one or more units")
    ks=[i for i in range(window[0],window[1]+1) if i!=ref_rel]
    reg=np.column_stack([(rel==k)*d[treat_col].to_numpy(float) for k in ks])
    beta,cov,_,df_ref,_=_fe_fit(d,y_col,reg,unit_col,time_col,covariance)
    effects=[dict(rel_time=k,coef=float(beta[i]),**_contrast(beta[i],cov[i,i],df_ref))
             for i,k in enumerate(ks,1)]
    pre=[i for i,k in enumerate(ks,1) if k<0]
    pvals=[effects[i-1]["p_value"] for i in pre if effects[i-1]["p_value"] is not None]
    p=stat=None
    if pre:
        C=cov[np.ix_(pre,pre)]
        if np.linalg.matrix_rank(C)==len(pre) and min(np.linalg.eigvalsh(C))>0:
            stat=float(beta[pre]@np.linalg.solve(C,beta[pre])/len(pre))
            p=float(fisher_f.sf(stat,len(pre),df_ref))
    return dict(ref_rel_time=ref_rel,effects=effects,parallel_trend_pass=None if p is None else p>=.05,
                min_pre_p_value=min(pvals,default=None),joint_pre=dict(stat=stat,p_value=p,
                df=[len(pre),df_ref]),support=support,covariance=covariance,excluded=len(data)-len(d),
                scope="Joint Wald F screen. Non-rejection is not equivalence or proof of parallel trends.")


def placebo_permutation_test(
    df:pd.DataFrame,*,y_col:str,unit_col:str,time_col:str,treat_col:str,post_col:str,
    n_iter:int=200,seed:int=42,
)->dict[str,Any]:
    """Two-sided label reassignment on a balanced common-date panel.

    Exact over all labels when within budget. Otherwise draw n_iter times
    independently including possible repetitions and add one to both counts.
    Valid randomization inference needs an exchangeable assignment design.
    """
    if type(n_iter) is not int or not 2<=n_iter<=2_000_000 or type(seed) is not int or seed<0:
        raise ValueError("Use a positive randomization budget and nonnegative integer seed")
    d=_panel(df,y_col,unit_col,time_col,treat_col,post_col)
    support=_support(d,unit_col,time_col,treat_col)
    if not support["balanced"]:
        raise ValueError("Paired randomization requires a balanced panel")
    means=d.groupby([unit_col,post_col],observed=True)[y_col].mean().unstack()
    delta=(means[1]-means[0]).to_numpy(float)
    labels=d.groupby(unit_col,observed=True)[treat_col].first().reindex(means.index)
    n,g=len(labels),int(labels.sum())
    def stat(chosen):
        take=np.zeros(n,bool)
        take[list(chosen)]=True
        return float(np.mean(delta[take])-np.mean(delta[~take]))
    observed=stat(np.flatnonzero(labels))
    rng=np.random.default_rng(seed)
    exhaustive=math.comb(n,g)<=n_iter
    draws=itertools.combinations(range(n),g) if exhaustive else (
        rng.choice(n,size=g,replace=False) for _ in range(n_iter))
    vals=np.fromiter((stat(x) for x in draws),dtype=float)
    tolerance=100*np.finfo(float).eps*float(max(abs(delta)))
    extreme=int(np.count_nonzero(abs(vals)>=abs(observed)-tolerance))
    correction=int(not exhaustive)
    p=(extreme+correction)/(len(vals)+correction)
    return dict(true_att=observed,placebo_mean=float(vals.mean()),
                placebo_std=float(vals.std(ddof=0 if exhaustive else 1)),empirical_p_value=p,
                placebo_pass=p<.05,n_iter=len(vals),extreme=extreme,exhaustive=exhaustive,
                correction=correction,seed=None if exhaustive else seed,
                scope="Reassignment of whole units at a fixed treatment count. "
                      "Only a reference distribution absent exchangeability.")


def psm_nearest_neighbor(
    df:pd.DataFrame,*,treat_col:str,covariates:Sequence[str],caliper:float=.05,
)->dict[str,Any]:
    """One-to-one minimum propensity distance without replacement.

    Maximize the count of pairs within an absolute probability caliper first.
    For each covariate, compare means relative to its *pre-match* pooled
    within-arm SD throughout. A nonzero imbalance at zero spread is undefined.
    No outcome enters matching. The diagnostic refers to retained pairs only.
    """
    import warnings
    from scipy.optimize import linear_sum_assignment
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    cols=list(covariates)
    if (not cols or len(set(cols))!=len(cols) or treat_col in cols or not df.columns.is_unique
            or set(df[treat_col])!={0,1} or not 0<=caliper<=1):
        raise ValueError("Binary treatment, distinct pre-treatment features and caliper in [0,1] required")
    X=df[cols].to_numpy(dtype=float)
    if not np.isfinite(X).all():
        raise ValueError("Handle missing pre-treatment records first")
    t=df[treat_col].to_numpy(dtype=int)
    a,b=np.flatnonzero(t),np.flatnonzero(1-t)
    if min(len(a),len(b))<2 or len(a)*(len(b)+len(a))>8_000_000:
        raise ValueError("Use at least two units per arm and a small dense matching problem")
    with warnings.catch_warnings():
        warnings.simplefilter("error",ConvergenceWarning)
        try:
            Z=StandardScaler().fit_transform(X)
            ps=LogisticRegression(max_iter=1000).fit(Z,t).predict_proba(Z)[:,1]
        except ConvergenceWarning as e:
            raise ValueError("Propensity model did not converge") from e
    # A skipped unit costs more than any sum of admissible distances.
    distance=abs(ps[a,None]-ps[b])
    skip=float(1+min(len(a),len(b)))
    cost=np.column_stack([np.where(distance<=caliper,distance,2*skip),
                          np.full((len(a),len(a)),skip)])
    left,right=linear_sum_assignment(cost)
    pairs=[(int(a[i]),int(b[j])) for i,j in zip(left,right) if j<len(b)]
    m=[i for i,j in pairs]
    c=[j for i,j in pairs]
    sd=np.sqrt((X[a].var(axis=0,ddof=1)+X[b].var(axis=0,ddof=1))/2)
    def balance(first,second):
        diff=abs(X[first].mean(0)-X[second].mean(0))
        return {k:(float(d/s) if s else 0. if d==0 else None) for k,d,s in zip(cols,diff,sd)}
    before=balance(a,b)
    after=balance(m,c) if pairs else {}
    return dict(matched_pair_count=len(m),matched_indices=m+c,smd_before=before,smd_after=after,
                balance_pass=len(m)>=2 and all(v is not None and v<.15 for v in after.values()),
                pairs=[list(p) for p in pairs],retained_treated=len(m)/len(a),
                scores=ps.tolist(),distance_sum=sum(float(abs(ps[i]-ps[j])) for i,j in pairs),
                scope="In-sample propensity distances. The 0.15 SMD screen is descriptive. "
                      "Assess common support, ties and unobserved confounding separately.")
