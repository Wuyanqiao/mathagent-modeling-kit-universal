"""Distribution of a statistic under draws from a finite empirical law.

An empirical resample does not add measured units. Neither exact enumeration
nor a tight Monte Carlo error bound warrants population coverage. Use block,
cluster or model-based alternatives for dependent/non-exchangeable data.
"""
from __future__ import annotations

from collections import defaultdict
import math
import numpy as np


def _median_law(x, size):
    """Count ordered strings with specified central order statistics.

    For 2k draws, a strict middle pair (a,b) splits the string into exactly
    k entries <=a (maximum a) and k >=b (minimum b). Count placements and
    assignments. Recover equal central pairs from the marginal kth rank.
    """
    values,counts=np.unique(x,return_counts=True)
    before=[0,*map(int,np.cumsum(counts))]
    n=len(x)
    m=len(values)
    rank=(size+1)//2
    denom=n**size
    multiplicity=defaultdict(int)
    if size>300 or m>260:
        raise ValueError("Reduce exact order problem or request simulation")
    def count_le(num):
        return sum(math.comb(size,j)*num**j*(n-num)**(size-j) for j in range(rank,size+1))
    last=0
    for i,a in enumerate(values):
        current=count_le(before[i+1])
        mass=current-last
        last=current
        if size%2==0:
            ways=math.comb(size,rank)*(before[i+1]**rank-before[i]**rank)
            for j in range(i+1,m):
                ways_hi=(n-before[j])**rank-(n-before[j+1])**rank
                pairs=ways*ways_hi
                multiplicity[float(.5*a+.5*values[j])]+=pairs
                mass-=pairs
        if mass<0:
            raise ArithmeticError("Negative multiplicity")
        if mass:
            multiplicity[float(a)]+=mass
    if sum(multiplicity.values())!=denom:
        raise ArithmeticError("Incomplete enumeration")
    return multiplicity


def empirical(values, *, sources, ids, statistic, size=None, alpha=.05, method="exact",
              repetitions=None, seed=None, independent_units, unit):
    """Sample with replacement from *observed* independent units only.

    Supply sources=['observed', ...] and distinct ids. Pass one independent
    value per sampling unit under an explicit exchangeability assumption.
    size defaults to n. A different size gives a future subgroup scenario,
    not an ordinary n-out-of-n bootstrap for the same statistic. The exact
    option enumerates ordered draws or counts central pairs for the median.
    'simulate' requires an explicit seed and number of repetitions. Return
    inverted empirical CDF endpoints, no interpolation. Tail counts describe
    simulation resolution, not the number of independent observations.
    """
    n=len(values)
    if (independent_units is not True or isinstance(ids,str) or len(ids)!=n
            or any(not isinstance(i,str) or not i or i.strip()!=i for i in ids)
            or len(set(ids))!=n):
        raise ValueError("Declare independent measured units with distinct IDs. Use a block design for dependence")
    if len(sources)!=n or any(s!="observed" for s in sources):
        raise ValueError("Use measured units only. Do not count predictions, imputations or duplicates as observations")
    if (n<2 or any(not isinstance(v,(int,float,np.floating,np.integer)) or isinstance(v,bool)
                    or not math.isfinite(v) for v in values) or not isinstance(unit,str) or not unit.strip()):
        raise ValueError("Provide finite observations and state the measurement unit")
    if (type(alpha) not in (float,int) or not 0<alpha<1 or alpha/2==0 or 1-alpha/2>=1):
        raise ValueError("Use a representable two-sided tail probability")
    size=n if size is None else size
    if type(size) is not int or size<1 or statistic=="sd" and size<2:
        raise ValueError("Use positive sample sizes and at least two draws for sample SD")
    functions=dict(mean=np.mean,median=np.median,range=np.ptp,sd=lambda u,axis:np.std(u,axis=axis,ddof=1))
    if statistic not in functions:
        raise ValueError("Choose mean, median, range or sd")
    func=functions[statistic]
    x=np.array(values,float)
    law=None
    if method=="exact":
        if repetitions is not None or seed is not None:
            raise ValueError("No random parameters in an exact enumeration")
        if statistic=="median":
            law=_median_law(x,size)
        elif size>22 or n**size>2_000_000:
            raise ValueError("Use simulate for more than 2 million ordered strings")
        count=n**size
    elif method=="simulate":
        if (type(seed) is not int or seed<0 or type(repetitions) is not int
                or not 100<=repetitions<=2_000_000 or repetitions*size>100_000_000):
            raise ValueError("Set a seed, 100..2000000 repetitions, at most 100 million draws")
        rng=np.random.default_rng(seed)
        count=repetitions
    else:
        raise ValueError("Choose exact or simulate")
    if law is None:
        out=np.empty(count)
        chunk=max(1,250000//size)
        for i in range(0,count,chunk):
            stop=min(i+chunk,count)
            if method=="exact":
                index=np.stack(np.unravel_index(np.arange(i,stop), (n,)*size), axis=1)
            else:
                index=rng.integers(n,size=(stop-i,size))
            out[i:stop]=func(x[index],axis=1)
        u,m=np.unique(out,return_counts=True)
        law=dict(zip(u.tolist(),map(int,m)))
    a=sorted(law.items())
    if not all(math.isfinite(v) for v in law):
        raise ValueError("Nonfinite statistic. Check units")
    center=math.fsum(v*(w/count) for v,w in a)
    estimate=float(func(x,axis=0))
    variance=math.fsum((v-center)**2*(w/count) for v,w in a)
    from fractions import Fraction
    tail=Fraction(str(alpha))/2
    def quantile(probability):
        rank=math.ceil(probability*count)
        c=0
        for v,w in a:
            c+=w
            if c>=rank:
                return v
        raise ArithmeticError("Missing quantile")
    tails={}
    if method=="simulate":
        # Simultaneous 95% bounds for CDF simulation error, conditional on
        # the observed empirical law. No invented precision at extreme tails.
        eps=math.sqrt(math.log(40)/(2*count))
        tails=dict(expected_per_tail=float(count*tail),cdf_error_95=eps,
                   dkw_brackets=[[quantile(p-eps) if p>eps else None,
                                  quantile(p+eps) if 1-p>eps else None] for p in (tail,1-tail)])
    return dict(n=n,unit=unit,statistic=statistic,size=size,estimate=estimate,
                sampling="same_size" if size==n else "subgroup",method=method,alpha=alpha,
                support_seen=len(a),draw_sequences=str(count),seed=seed,simulation=tails,
                resample_mean=center,resample_sd=math.sqrt(variance),
                mse_from_observed_statistic=variance+(center-estimate)**2 if size==n else None,
                percentiles=[quantile(tail),quantile(1-tail)],
                scope="Conditional empirical law, iid units assumed. Neither a coverage guarantee "
                      "nor a process stability test. Simulated summaries use the empirical denominator B.")
