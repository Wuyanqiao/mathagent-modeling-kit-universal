"""Multivariate diagnostics for paired units, variance reduction and association.

Rows are observations. Names/ids are stable identifiers, not row positions.
No automatic dropping of rows, imputation or swapping of directions.
"""
import math
import numpy as np


def _real(x):
    return type(x) in (float,int) and math.isfinite(x)


def _prob(x):
    if not _real(x) or not 0<x<1:
        raise ValueError("Specify a probability strictly between zero and one")
    return x


def test_table(records, *, alpha):
    """Recalculate continuous reference tests at full input precision.

    For each row: distribution, statistic, tail (upper/lower/two), df list,
    optional reported (digits, p, critical, reject). Two tails only for a
    symmetric null, with the positive cutoff listed. The single rounded
    statistic in a manuscript is insufficient for high-precision readback.
    """
    from scipy.stats import t, f, norm, chi2
    _prob(alpha)
    table = {"normal":(norm,0),"t":(t,1),"chi2":(chi2,1),"f":(f,2)}
    if not isinstance(records,(list,tuple)) or not records:
        raise ValueError("Supply a nonempty list of reference tests")
    out = []
    for row in records:
        if set(row)-{"distribution","statistic","tail","df","reported"}:
            raise ValueError("Unknown fields in test specification")
        dist,stat,tail,df = (row[k] for k in ("distribution","statistic","tail","df"))
        if (dist not in table or not _real(stat) or tail not in ("upper","lower","two")
                or (dist in ("f","chi2") and (stat<0 or tail=="two"))
                or type(df) is not list or len(df)!=table[dist][1]
                or any(not _real(k) or k<=0 for k in df)):
            raise ValueError("Review the reference law, statistic, tails and degrees of freedom")
        ref = table[dist][0](*df)
        if tail=="lower":
            p,critical = float(ref.cdf(stat)),float(ref.ppf(alpha))
        else:
            m = 2 if tail=="two" else 1
            p = min(m*float(ref.sf(abs(stat) if m==2 else stat)),1.)
            critical = float(ref.isf(alpha/m))
        if not math.isfinite(p) or not math.isfinite(critical):
            raise ValueError("Reference quantile or tail outside numerical support")
        issues=[]
        reject = p<=alpha
        if "reported" in row:
            d = row["reported"]
            k = d["digits"]
            if (type(k) is not int or not 0<=k<=15 or len(d)<2
                    or set(d)-{"digits","p","critical","reject"}):
                raise ValueError("Give decimal places and at least one reported field")
            if "reject" in d and d["reject"] is not reject:
                issues.append("decision")
            for name,truth,other in (("p",p,critical),("critical",critical,p)):
                if name in d:
                    if not _real(d[name]):
                        raise ValueError("Use numeric table entries and boolean decisions")
                    if round(truth,k)!=d[name]:
                        issues.append(name+"_may_be_swapped" if round(other,k)==d[name] else name)
            if d.get("p")==0:
                issues.append("report_upper_bound_not_zero")
        out.append(dict(distribution=dist,df=df,statistic=stat,tail=tail,critical=critical,p=p,
                        underflow=p==0,near_boundary=math.isclose(p,alpha,abs_tol=1e-14,rel_tol=1e-12),
                        reject=reject,issues=issues))
    return dict(alpha=alpha,tests=out,readback=any("reported" in r for r in records),
                discrepancies=sum(bool(r["issues"]) for r in out),
                scope="Reference calculation only. Check design, independence, approximation, "
                      "prior selection and multiplicity separately. Non-rejection does not show equality.")


def _array(data,cols=None):
    raw=np.asarray(data,dtype=object)
    if (raw.ndim!=2 or min(raw.shape)==0 or (cols and raw.shape[1]!=cols)
            or any(isinstance(z,(bool,np.bool_)) or not isinstance(z,(int,float,np.integer,np.floating))
                   for z in raw.flat)):
        raise ValueError("Give a finite rectangular numeric matrix")
    a=raw.astype(float)
    if not np.all(np.isfinite(a)):
        raise ValueError("Handle missing values and units explicitly")
    return a


def _aligned(left,right):
    if (not isinstance(left,dict) or not isinstance(right,dict)
            or not left or not all(type(k) is str and k.strip() for k in left)
            or set(left)!=set(right)):
        raise ValueError("One row per unit in each block with identical nonempty string keys")
    ids = sorted(left)
    return ids,_array([left[k] for k in ids]),_array([right[k] for k in ids])


def _scale(a):
    if len(a)<2 or np.any(np.ptp(a,axis=0)==0):
        raise ValueError("Zero variance. Report constant columns separately")
    mean=a.mean(0)
    std=a.std(0,ddof=1)
    if (not np.isfinite(std).all() or np.any(std<=0)
            or np.any(std<1e-13*np.max(abs(a),axis=0))):
        raise ValueError("Center nearly constant columns in source precision before fitting")
    return (a-mean)/std,mean,std


def _basis(z):
    q,s,vt=np.linalg.svd(z,full_matrices=False)
    if len(s)!=z.shape[1] or s[-1]<=1.e-10*s[0]:
        raise ValueError("Design is rank deficient or ill-conditioned. Resolve redundant inputs explicitly")
    return q,vt.T/s*math.sqrt(len(z)-1),float(s[0]/s[-1])


def _canonical(x,y):
    zx,mx,sx=_scale(x)
    zy,my,sy=_scale(y)
    qx,tx,cx=_basis(zx)
    qy,ty,cy=_basis(zy)
    u,r,vt=np.linalg.svd(qx.T@qy,full_matrices=False)
    # Simultaneous signs preserve within-pair correlation; never sign by sum.
    a,b = tx@u,ty@vt.T
    sign=np.sign(a[abs(a).argmax(0),np.arange(len(r))])
    a,b=a*sign,b*sign
    U,V=zx@a,zy@b
    err=max(np.max(abs(k.T@j/(len(x)-1)-z)) for k,j,z in (
        (U,U,np.eye(len(r))),(V,V,np.eye(len(r))),(U,V,np.diag(r))))
    if err>1e-7:
        raise ArithmeticError("Whitening residual too large")
    return (np.clip(r,0.,1.),a,b,U,V,qx,qy,zx,zy,mx,sx,my,sy,(cx,cy),float(err))


def _sequential(r,n,p,q,alpha):
    # H0 for row k: all roots from k through d vanish. Lawley's correction
    # updates the multiplier using *preceding* nonzero roots. A downstream
    # p-value cannot undo a previous failure to reject.
    if r[0]>=1-1.e-12:
        return dict(status="singular_joint_covariance",rows=[],retained=None)
    log_w = np.cumsum(np.log1p(-r[::-1]**2))[::-1]
    rows = []
    active = True
    adjustment = n-1-(p+q+1)/2
    for j,log_lambda in enumerate(log_w):
        df = (p-j)*(q-j)
        trial = dict(statistic=-float(log_lambda)*adjustment,distribution="chi2",df=[df],tail="upper")
        row = test_table([trial],alpha=alpha)["tests"][0]
        row.update(first=j+1,adjustment=float(adjustment),wilks=math.exp(log_lambda),tested=active)
        active = active and row["reject"]
        row["sequential_reject"] = active
        rows.append(row)
        if r[j]<1e-7:
            break
        adjustment += 1/float(r[j])**2-1
    return dict(status="approximate_bartlett_lawley",rows=rows,
                retained=sum(row["sequential_reject"] for row in rows))


def _correlation(a,b):
    if np.ptp(a)==0 or np.ptp(b)==0:
        return None
    return float(np.corrcoef(a,b)[0,1])


def canonical(left,right,*,gaussian_iid=False,alpha=.05,holdout=None,
              exchangeable=False,permutations=0,seed=23,delete_one=False):
    """Canonical correlations on two blocks keyed by the same unit ids.

    gaussian_iid explicitly requests approximate sequential inferences.
    Optional exchangeable-row permutation tests *only joint independence*,
    with no nuisance adjustment. Revalidate assumptions for dependent data.
    Use holdout={left: ...,right: ...} with previously unseen units.
    """
    _prob(alpha)
    if (any(type(a) is not bool for a in (gaussian_iid,exchangeable,delete_one))
            or type(permutations) is not int or permutations<0
            or (permutations and (not exchangeable or permutations<99))
            or type(seed) is not int or seed<0):
        raise ValueError("Declare assumptions explicitly. Global permutations require exchangeable units")
    ids,x,y = _aligned(left,right)
    n,p,q = len(ids),x.shape[1],y.shape[1]
    if p+q>=n:
        raise ValueError("Too few observations for a nonsingular joint covariance; reduce a priori")
    r,a,b,U,V,qx,qy,zx,zy,mx,sx,my,sy,conds,err = _canonical(x,y)

    def structure(z,own,cross):
        r1=z.T@own/(n-1)
        r2=z.T@cross/(n-1)
        return dict(structure=r1.tolist(),cross=r2.tolist(),
                    own_variance=np.mean(r1*r1,0).tolist(),redundancy=np.mean(r2*r2,0).tolist())

    out = dict(ids=ids,dimensions=[n,p,q],correlations=r.tolist(),
               coefficient_x=a.tolist(),coefficient_y=b.tolist(),condition_numbers=list(conds),
               x=structure(zx,U,V),y=structure(zy,V,U),residual=err,
               x_scale=dict(mean=mx.tolist(),sd=sx.tolist()),
               y_scale=dict(mean=my.tolist(),sd=sy.tolist()),
               near_tied=[i+1 for i in range(len(r)-1) if r[i]-r[i+1]<1e-7],
               perfect_to_precision=bool(r[0]>=1-1.e-12),holdout=None,global_null=None,
               sequential=_sequential(r,n,p,q,alpha) if gaussian_iid else None,alpha=alpha,
               scope="Weights use training z-scores. Within-block variance differs from cross-block "
                     "redundancy. Adjacent roots can exchange axes. Neither estimates an intervention. "
                     "Deletion refits are diagnostics only. Sequential tests assume iid Gaussian pairs.")
    if holdout is not None:
        keys,X,Y = _aligned(holdout["left"],holdout["right"])
        if (len(keys)<3 or set(ids)&set(keys) or X.shape[1]!=p or Y.shape[1]!=q):
            raise ValueError("Separate holdout ids and identical features required")
        xu,yv = (X-mx)/sx@a,(Y-my)/sy@b
        out["holdout"]=dict(ids=keys,correlations=[_correlation(i,j) for i,j in zip(xu.T,yv.T)])
    if permutations:
        rng=np.random.default_rng(seed)
        top=[]
        for _ in range(permutations):
            # Permuting whole rows preserves the marginal means, scales and
            # whitening bases. Maximize again after each reassignment.
            top.append(np.linalg.svd(qx.T@qy[rng.permutation(n)],compute_uv=False)[0])
        count=int(np.sum(np.asarray(top)>=r[0]-32*np.finfo(float).eps))
        out["global_null"]=dict(statistic="largest_root",permutations=permutations,seed=seed,
                                exceedances=count,p=(count+1)/(permutations+1),
                                null_quantiles=np.quantile(top,[.5,.95,.99]).tolist(),
                                scope="Global test only. No component-wise permutation claim.")
    if delete_one:
        rows=[]
        n_pair=min(2,len(r))
        for i,k in enumerate(ids):
            keep=np.arange(n)!=i
            try:
                if p+q>=n-1:
                    raise ValueError("One fewer observation would saturate the design")
                s,_,_,u,v,*rest=_canonical(x[keep],y[keep])
                if min(np.ptp(U[keep,0]),np.ptp(V[keep,0]))==0:
                    raise ValueError('The remaining projected sample is constant')
                def compare(Z,W):
                    q1 = np.linalg.qr(Z[keep,:n_pair]-Z[keep,:n_pair].mean(0))[0]
                    q2 = np.linalg.qr(W[:,:n_pair])[0]
                    smallest = np.linalg.svd(q1.T@q2,compute_uv=False)[-1]
                    return float(np.degrees(np.arccos(np.clip(smallest,0,1))))
                rows.append(dict(id=k,correlations=s.tolist(),angle_x=compare(U,u),angle_y=compare(V,v),
                                 first_x=abs(_correlation(U[keep,0],u[:,0])),
                                 first_y=abs(_correlation(V[keep,0],v[:,0]))))
            except (ValueError,ArithmeticError,np.linalg.LinAlgError) as e:
                rows.append(dict(id=k,failed=str(e)))
        out["deletions"]=dict(subspace_size=n_pair,rows=rows)
    return out


def _orientation(v):
    return np.sign(v[abs(v).argmax(0),np.arange(v.shape[1])])


def _names(labels,n):
    if (not isinstance(labels,(list,tuple)) or len(labels)!=n or
            any(type(a) is not str or not a.strip() for a in labels) or len(set(labels))!=n):
        raise ValueError("Use distinct, nonempty names covering the entire axis")
    return list(labels)


def correspondence(matrix,rows,columns,*,basis,axes=2):
    """Analyze a nonnegative two-way table, including zeros with positive margins.

    basis is 'counts' or 'mass'. Do not infer cell association by measuring
    the distance between *different* types of points. Use observed/expected,
    signed residuals and the full contributions. Zero cells stay zero. No
    automatic p-value: independence, design and sparse cells need review.
    """
    a=_array(matrix)
    n,p=a.shape
    rows,columns=_names(rows,n),_names(columns,p)
    if (min(n,p)<2 or type(axes) is not int or axes<1 or (a<0).any()
            or basis not in ("counts","mass")
            or (basis=="counts" and (np.any(a!=np.floor(a)) or a.sum()>2**52))):
        raise ValueError("Use a nonnegative table. Frequencies must be exact counts, not fractional weights")
    r=a.sum(1)
    c=a.sum(0)
    total=float(r.sum())
    if not math.isfinite(total) or min(r.min(),c.min())<=0:
        raise ValueError("Every margin must be positive. Missing or structural levels need explicit treatment")
    expected=(r/total)[:,None]*c
    if np.any(expected<=0):
        raise ValueError("Expected cell underflow")
    ratio=a/expected
    delta=ratio-1
    resid=(a-expected)/np.sqrt(expected)
    transformed=resid/math.sqrt(total)
    u,s,vt=np.linalg.svd(transformed,full_matrices=False)
    tol=16*np.finfo(float).eps*max(n,p)
    rank=min(int(np.sum(s>tol)),min(n,p)-1)
    s=s[:rank]
    sign=_orientation(vt[:rank].T)
    u,v=u[:,:rank]*sign,vt[:rank].T*sign
    inertia=float(s@s)
    discrepancy=float(np.sum(resid**2))
    if not math.isclose(inertia,discrepancy/total,rel_tol=1e-10,abs_tol=1.e-14):
        raise ArithmeticError("Total inertia disagrees with cell contributions")
    k=min(axes,rank)
    R=r/total
    C=c/total
    def profiles(mass,sv):
        points=sv/np.sqrt(mass)[:,None]*s
        d2=(points*points).sum(1)
        # Near-centroid profiles have no meaningful projected angle.
        quality=[float(sum(z[:k]**2)/d) if d>tol**2 else None for z,d in zip(points,d2)]
        return dict(mass=mass.tolist(),points=points[:,:k].tolist(),
                    contributions=(sv[:,:k]**2).tolist(),represented=quality)
    # On the joint map a scaled inner product (not distance) reconstructs lift − 1.
    fitted=(u[:,:k]*s[:k])@v[:,:k].T / np.sqrt(R[:,None]*C)
    change=(np.abs(delta)>tol)&(np.sign(delta)!=np.sign(fitted))
    contributions=resid**2/discrepancy if rank else None
    return dict(basis=basis,rows=rows,columns=columns,total=total,rank=rank,axes=k,
                inertias=(s**2).tolist(),inertia=inertia,represented=float(sum(s[:k]**2)/inertia) if rank else None,
                chi2=discrepancy if basis=="counts" else None,
                nominal_df=(n-1)*(p-1) if basis=="counts" else None,
                expected_below_five=int(np.sum(expected<5)) if basis=="counts" else None,
                expected=expected.tolist(),ratio=ratio.tolist(),pearson_residual=resid.tolist() if basis=="counts" else None,
                contributions=contributions.tolist() if rank else None,
                projected_relative_difference=fitted.tolist(),
                changed_sign=[[rows[i],columns[j]] for i,j in zip(*np.where(change))],
                row_map=profiles(R,u),column_map=profiles(C,v),
                scope="Distances are comparable within a profile type only. Inspect observed/expected "
                      "and signed departures on the full table. Small margins and row weighting can "
                      "dominate the result. Structural zeros require a restricted null model.")


def scaling(distances,labels,*,dimensions,unit):
    """Classical MDS with negative spectrum, reconstructed distances and normalized error.

    stress = sqrt(sum_{i<j}(d_ij−fitted_ij)^2 / sum_{i<j}d_ij^2).
    This objective is evaluated *after* classical Gram approximation.
    Off-diagonal zeros remain present. Input is dissimilarity, not similarity.
    """
    from scipy.spatial.distance import pdist,squareform
    a=_array(distances)
    n=len(a)
    tags=_names(labels,n)
    if (a.shape!=(n,n) or not np.array_equal(a,a.T) or np.any(np.diag(a)!=0) or np.any(a<0)
            or type(dimensions) is not int or not 1<=dimensions<n or not isinstance(unit,str)
            or not unit.strip() or a.max()==0):
        raise ValueError("Need a nonzero symmetric nonnegative distance table with zero diagonal, unit and dimension")
    scale=float(a.max())
    d=a/scale
    q=-.5*d**2
    h=q-q.mean(0)-q.mean(1)[:,None]+q.mean()
    w,v=np.linalg.eigh(h)
    w,v=w[::-1],v[:,::-1]
    tol=np.finfo(float).eps*n*64*np.max(abs(w))
    rank=int(sum(w>tol))
    k=min(dimensions,rank)
    points=v[:,:k]*_orientation(v[:,:k])*np.sqrt(w[:k])
    dist=squareform(pdist(points))
    triu=np.triu_indices(n,1)
    err=(d-dist)[triu]
    position=int(np.argmax(abs(err)))
    i,j=(int(idx[position]) for idx in triu)
    # Track whether this choice changes the nearest neighbour sets. Avoid
    # arbitrarily splitting exact ties after a rotation or unit conversion.
    def nearest(arr):
        r=arr.copy()
        np.fill_diagonal(r,np.inf)
        return [set(np.flatnonzero(row<=row.min()+1.e-11)) for row in r]
    intersect=[bool(old&new) for old,new in zip(nearest(d),nearest(dist))]
    if not np.isfinite(w*scale*scale).all() or not (w*scale*scale).any():
        raise ValueError("Rescale input distances for finite squared units")
    return dict(unit=unit,labels=tags,dimensions=k,rank_positive=rank,rank_negative=int(sum(w< -tol)),
                eigenvalues=(w*scale*scale).tolist(),euclidean_to_precision=bool(w[-1]>=-tol),
                retained_absolute_spectrum=float(sum(w[:k])/sum(abs(w))),
                boundary_tie=bool(k<rank and w[k-1]-w[k]<=tol),
                coordinates=(points*scale).tolist(),fitted=(dist*scale).tolist(),
                stress=float(np.linalg.norm(err)/np.linalg.norm(d[triu])),
                zero_pairs=[[tags[r],tags[c]] for r,c in zip(*triu) if d[r,c]==0],
                worst=dict(pair=[tags[i],tags[j]],observed=float(a[i,j]),fitted=float(scale*dist[i,j])),
                nearest_changed=[lab for lab,ok in zip(tags,intersect) if not ok],
                scope="Positive Gram axes only. Negative spectrum precludes exact Euclidean recovery. "
                      "Orientation and reflected coordinates are not identified. Stress measures pair "
                      "error relative to the original distances; clusters require separate validation.")


def _components(a,scale):
    if scale=="correlation":
        z,m,s=_scale(a)
    elif scale=="covariance":
        m=a.mean(0)
        z,s=a-m,np.ones(a.shape[1])
        if np.any(np.ptp(z,axis=0)==0):
            raise ValueError("Report constant features separately. Variable correlations are undefined")
    else:
        raise ValueError("Select 'correlation' or 'covariance' explicitly")
    _,d,vt=np.linalg.svd(z,full_matrices=False)
    vals = d**2/(len(z)-1)
    rank = int(np.sum(d>d[0]*max(z.shape)*np.finfo(float).eps))
    return z,m,s,vt.T*_orientation(vt.T),vals,rank


def components(matrix,columns,*,retain,scale,reference=None,rotation=False):
    """Variance geometry, per-feature representation and optional varimax.

    Standardized data are used with scale='correlation'. For covariance
    features must share suitable units. Varimax rotates PCA loadings. It
    does not fit a latent factor likelihood. A reference direction aligns
    signs but cannot justify utility weights or resolve repeated roots.
    """
    a=_array(matrix)
    n,p=a.shape
    cols=_names(columns,p)
    if (type(retain) is not int or not 1<=retain<=min(n-1,p) or type(rotation) is not bool
            or (rotation and scale!="correlation")):
        raise ValueError("Review retained dimension. Rotation here requires correlation scaling")
    z,m,s,v,vals,rank=_components(a,scale)
    if retain>rank:
        raise ValueError("Requested components exceed numerical rank")
    load=v[:,:retain]
    orientation=None
    if reference is not None:
        ref = _array([reference],p)[0]
        if not np.any(ref):
            raise ValueError("Need a nonzero direction in preprocessed feature space")
        prod=(ref/np.linalg.norm(ref))@load
        orientation=dict(aligned_cosine=abs(prod).tolist(),
                         unresolved=[int(j)+1 for j in np.flatnonzero(abs(prod)<1e-9)])
        load=load*np.where(prod< -1e-9,-1,1)
    scores = z@load
    factor = load*np.sqrt(vals[:retain])
    cor = factor/np.std(z,axis=0,ddof=1)[:,None]
    proportion = vals/vals.sum()
    quality = (cor**2).sum(1)
    repeated = [int(j)+1 for j in range(min(rank-1,retain)) if vals[j]-vals[j+1]<=1.e-8*vals[0]]
    rot=None
    if rotation:
        # Orthogonal varimax objective on Kaiser-normalized loadings.
        norms=np.linalg.norm(factor,axis=1,keepdims=True)
        unit = np.divide(factor,norms,out=np.zeros_like(factor),where=norms>0)
        Q=np.eye(retain)
        criterion=-math.inf
        converged=False
        for i in range(500):
            t=unit@Q
            u,_,vt=np.linalg.svd(unit.T@(t**3-t*np.mean(t**2,axis=0)))
            Q=u@vt
            value=float(np.sum(np.var((unit@Q)**2,axis=0)))
            if abs(value-criterion)<1e-12:
                converged=True
                break
            criterion=value
        Q=Q*_orientation(factor@Q)
        w=factor@Q
        rotated=scores/np.sqrt(vals[:retain])@Q
        discrepancy=float(np.max(abs(rotated@w.T-scores@load.T)))
        rot=dict(method="Kaiser-normalized orthogonal varimax on PCA loadings",
                 objective=value,iterations=i+1,converged=converged,
                 transform=Q.tolist(),loadings=w.tolist(),scores=rotated.tolist(),
                 variance=(w*w).sum(0).tolist(),reconstruction_delta=discrepancy,
                 max_off_diagonal_residual=float(np.max(abs((z.T@z/(n-1)-w@w.T)*(1-np.eye(p))))))
    return dict(columns=cols,scale=scale,rank=rank,mean=m.tolist(),divisor=s.tolist(),
                eigenvalues=vals.tolist(),proportion=proportion.tolist(),coefficients=load.tolist(),
                scores=scores.tolist(),component_correlations=cor.tolist(),
                per_column=dict(zip(cols,quality.tolist())),retained=float(sum(proportion[:retain])),
                orientation=orientation,repeated_after=repeated,split_tied_block=retain in repeated,
                rotation=rot,scope="Sample variation and projected variance only. Signs are conventions, "
                     "not benefit directions. Orthogonality is not independence. Never infer that a "
                     "high-variance axis must predict the outcome or justify a utility ranking.")


def pcr(matrix,response,columns,*,ids,components,scale,unit,independent):
    """Check original-unit PCR coefficients and exhaustive leave-one-unit-out risk.

    Fits one prespecified dimension, the entire OLS design if estimable,
    and the training mean on identical splits. Center, scale and learn axes
    *inside* each fold. For one independent observation per id only.
    """
    x=_array(matrix)
    n,p=x.shape
    cols=_names(columns,p)
    ids=_names(ids,n)
    y=_array([response],n)[0]
    if (independent is not True or n<4 or type(components) is not int or not 1<=components<=p
            or not isinstance(unit,str) or not unit.strip()):
        raise ValueError("Require independent units, positive dimension and a response unit")

    def fit(train,k):
        X,Y = x[train],y[train]
        if k==0:
            b = np.zeros(p)
        else:
            z,m,s,v,lam,rank=_components(X,scale)
            if k>rank or (k<rank and lam[k-1]-lam[k]<=1.e-8*lam[0]):
                raise ValueError("Rank loss or split an unresolved eigenspace")
            b = (v[:,:k]@np.linalg.lstsq(z@v[:,:k],Y-Y.mean(),rcond=None)[0])/s
        return float(Y.mean()-X.mean(0)@b),b

    def evaluate(k):
        trial = dict(components=k,fit=None,errors=[],omitted_ids=[],failures=[],rmse=None)
        try:
            bias,b = fit(np.arange(n),k)
            residual = y-(bias+x@b)
            sse=float(residual@residual)
            df=n-k-1
            trial["fit"]=dict(bias=bias,coefficients=dict(zip(cols,b.tolist())),sse=sse,df=df,
                              residual_sd=math.sqrt(sse/df) if df>0 else None,
                              fitted_rmse=math.sqrt(sse/n))
        except ValueError as e:
            trial["fit_failure"]=str(e)
        for i,name in enumerate(ids):
            try:
                bias,b = fit(np.arange(n)!=i,k)
                trial["errors"].append(float(y[i]-bias-x[i]@b))
                trial["omitted_ids"].append(name)
            except ValueError as e:
                trial["failures"].append(dict(id=name,reason=str(e)))
        if not trial["failures"]:
            trial["rmse"]=float(np.sqrt(np.mean(np.square(trial["errors"]))))
        return trial

    if scale not in ("covariance","correlation"):
        raise ValueError("Declare covariance or correlation")
    return dict(unit=unit,scale=scale,ols=evaluate(p),pcr=evaluate(components),mean=evaluate(0),
                scope="Independent units, fixed dimensions. Residual scale uses n−1−k, not n or "
                      "n−k. Validation errors for predeclared models are not unbiased estimates "
                      "of a winner selected on the same errors. No temporal or cluster extrapolation.")


def _covariance_directions(z, y, k, method):
    """Standardized regressions. PLS2 deflates observations, SIMPLS deflates the cross-product."""
    singular, vt = np.linalg.svd(z, full_matrices=False)[1:]
    r = int(sum(singular > singular[0] * max(z.shape) * 1.e-13))
    if method == "ols":
        k = r
    if k > r:
        raise ValueError("Dimension exceeds centered training rank")
    if method in ("pcr", "ols"):
        if k < r and singular[k-1] - singular[k] < 1.e-9*singular[0]:
            raise ValueError("Unstable PCR truncation inside a tied block")
        weights = vt[:k].T / singular[:k]
    else:
        # PLS2: E = Z R. Project E and the response residual off each
        # normalized score. SIMPLS keeps Z fixed and projects Z'Y onto
        # the complement of the previous X-loadings in predictor space.
        cross = z.T @ y
        eps = 1.e-11 * np.linalg.norm(z) * np.linalg.norm(y)
        R = np.eye(z.shape[1])
        block = []
        for _ in range(k):
            C = R.T @ cross
            u, d, _ = np.linalg.svd(C, full_matrices=False)
            if d[0] <= eps or (len(d)>1 and d[0]-d[1] <= eps):
                raise ValueError("No identifiable leading covariance direction")
            w = R @ u[:, 0]
            size = np.linalg.norm(z @ w)
            if size < 1.e-12 * singular[0]:
                raise ValueError("Vanishing score. Do not divide through")
            w = w / size
            block.append(w)
            loading = z.T @ (z @ w)
            if method == "simpls":
                v = R @ loading
                if np.linalg.norm(v) < 1.e-12 * singular[0]:
                    raise ValueError("Dependent SIMPLS loadings")
                v /= np.linalg.norm(v)
                R -= np.outer(v, v)
            else:
                # E'F = R'Z'Y because E is already orthogonal to all past scores.
                R -= np.outer(w, loading @ R)
        weights = np.column_stack(block)
    t = z @ weights
    if np.linalg.norm(t.T @ t - np.eye(k)) > 1.e-8:
        raise ValueError("Score orthogonality lost at this precision")
    a = t.T @ y
    b = weights @ a
    return b, r, {"x_fraction":float(np.square(t.T @ z).sum()/np.square(z).sum()),
                  "y_fraction":(np.square(a).sum(0)/np.square(y).sum(0)).tolist()}


def latent_response(matrix, response, columns, targets, *, units, ids, components,
                    evaluation, composition_total=None):
    """Fixed-dimension multiresponse validation in physical units.

    evaluation={"mode":"independent"} requests leave-one-unit-out with a declaration
    of independence. For sorted rows use {"mode":"forward","start":m,"time":[...],
    "known":[...],"released":[...]}. Times are numeric, one per observation. Predict
    at each time using only earlier rows with a label released by then. The latest
    predictor availability (known) must not exceed its prediction time. Use one
    external test, untouched during model and dimension choice, to assess a winner.

    composition_total asserts nonnegative mixtures with fixed row sum. Entries then
    describe replacement of the final component at fixed total, per unit transferred.
    Raw slopes are one representative. They are not interventions.
    """
    x, y = _array(matrix), _array(response)
    n, p = x.shape
    q = y.shape[1]
    names, labels = _names(columns, p), _names(targets, q)
    ids = _names(ids, n)
    k = components
    if (n < 4 or len(y)!=n or type(k) is not int or not 1<=k<=p
            or not isinstance(units, (list, tuple)) or len(units)!=q
            or any(type(a) is not str or not a.strip() for a in units)):
        raise ValueError("Require at least four paired rows, units for every target, and positive dimension")
    if composition_total is not None:
        if (not _real(composition_total) or composition_total<=0 or np.any(x<0) or p<2 or
                not np.allclose(x.sum(1), composition_total, rtol=1.e-12, atol=0)):
            raise ValueError("Require nonnegative rows with the declared positive total")
    if not isinstance(evaluation, dict):
        raise ValueError("Declare independent observations or chronological availability")
    ix = np.arange(n)
    if evaluation == {"mode":"independent"}:
        folds = [(ix[ix!=j], j) for j in range(n)]
    elif (evaluation.get("mode")=="forward" and
          set(evaluation)=={"mode","start","time","known","released"}):
        start = evaluation["start"]
        t, known, released = _array([evaluation[a] for a in ("time","known","released")],n)
        if (type(start) is not int or not 2<=start<n or np.any(np.diff(t)<=0)
                or np.any(known>t) or np.any(released<t)):
            raise ValueError("Check ordered origins, availability and training size")
        folds = [(ix[(ix<j)&(released<=t[j])],j) for j in range(start,n)]
    else:
        raise ValueError("Unsupported split policy")
    methods = ("mean","ols","pcr","pls2","simpls")
    fits, trial = {}, {s:dict(rows=[],failures=[]) for s in methods}
    for train, j in folds + [(ix, None)]:
        X, Y = x[train], y[train]
        for method in methods:
            try:
                if not len(train):
                    raise ValueError("No released training response")
                if method=="mean":
                    b, bias = np.zeros((p,q)), Y.mean(0)
                    r, detail = None, {}
                else:
                    z,mx,sx = _scale(X)
                    u,my,sy = _scale(Y)
                    bz,r,detail = _covariance_directions(z,u,k,method)
                    b = (bz * sy) / sx[:,None]
                    bias = my-mx @ b
                if j is None:
                    fitted = bias + X @ b
                    detail.update(rank=r, slope=b.tolist(), bias=bias.tolist(),
                                  fitted_rmse=np.sqrt(np.square(fitted-Y).mean(0)).tolist())
                    if composition_total is not None and method!="mean":
                        detail["substitution"] = dict(
                            donor=names[-1], recipients=names[:-1],
                            effect_per_unit=(b[:-1]-b[-1]).tolist() if r==p-1 else None,
                            identifiable_on_affine_hull=bool(r==p-1))
                    fits[method] = detail
                else:
                    error = y[j]-bias-x[j]@b
                    sd = Y.std(0,ddof=1) if len(Y)>1 else np.zeros(q)
                    trial[method]["rows"].append(dict(
                        id=ids[j], error=error.tolist(), n=len(train),
                        scaled=(error/sd).tolist() if np.all(sd>0) and np.all(np.ptp(Y,axis=0)>0) else None))
            except (ValueError, np.linalg.LinAlgError) as e:
                if j is None:
                    fits[method] = dict(failure=str(e))
                else:
                    trial[method]["failures"].append(dict(id=ids[j], reason=str(e)))
    for d in trial.values():
        d["rmse"] = d["standardized_rmse"] = None
        if d["failures"]:
            continue
        d["rmse"] = np.sqrt(np.mean([np.square(a["error"]) for a in d["rows"]],axis=0)).tolist()
        if all(a["scaled"] is not None for a in d["rows"]):
            d["standardized_rmse"] = float(np.sqrt(np.mean([np.square(a["scaled"]) for a in d["rows"]])))
    return dict(columns=names,targets=labels,units=list(units),components=k,
                mode=evaluation["mode"],composition_total=composition_total,full_fit=fits,validation=trial,
                scope="Complete paired folds only. Scaled loss divides each error by that training "
                      "target's sample SD. OLS uses the minimum-norm standardized solution. In-sample "
                      "variance fractions do not measure future accuracy. No external test or causal claim.")
