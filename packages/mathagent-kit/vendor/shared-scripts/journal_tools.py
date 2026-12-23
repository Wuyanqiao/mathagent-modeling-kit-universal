"""Shared numerical and geometric primitives for the journal examples.

Each recipe owns its data, encoding and layout. All example observations are
synthetic. Replace them with study data before interpreting any estimates.
"""
import numpy as np
from scipy import stats
from matplotlib import pyplot as plt
from matplotlib.patches import Wedge, Circle, PathPatch
from matplotlib.path import Path
from .plot_utils import PALETTE, set_paper_placement


def color(i):
    return PALETTE[i % len(PALETTE)]


def panels(rows=1, cols=1, width=7.5, height=4.6, polar=False, **kwargs):
    fig, axes = plt.subplots(rows, cols, figsize=(width, height), layout="constrained",
                             subplot_kw={"polar": polar}, **kwargs)
    set_paper_placement(fig, width_fraction=.96)
    return fig, axes


def section(fig, *args, **kwargs):
    return fig.add_subplot(*args, **kwargs)


def grid(rows=1, cols=1, width=8, height=5, **kwargs):
    fig = plt.figure(figsize=(width, height), layout="constrained")
    set_paper_placement(fig, width_fraction=.96)
    return fig, fig.add_gridspec(rows, cols, **kwargs)


def names(n, prefix="G"):
    return [f"{prefix}{i+1}" for i in range(n)]


def cloud(rng, n=60, shift=0, scale=1):
    return rng.normal(shift, scale, n)


def paired(rng, n=36):
    a = cloud(rng, n, 5)
    return a, a + cloud(rng, n, .65, .85)


def density(v):
    v = np.asarray(v)
    xs = np.linspace(v.min()-.4*v.std(), v.max()+.4*v.std(), 140)
    d = stats.gaussian_kde(v)(xs)
    return xs, d / d.max()


def half(ax, v, pos, side=1, c=0, width=.35, horizontal=False, **opts):
    x, d = density(v)
    fill = ax.fill_between if horizontal else ax.fill_betweenx
    return fill(x, pos, pos+side*width*d, color=color(c), alpha=.48, **opts)


def box(ax, series, positions=None, w=.22, horizontal=False):
    p = np.arange(len(series)) if positions is None else positions
    import inspect
    direction = {"orientation": "horizontal" if horizontal else "vertical"} if "orientation" in inspect.signature(ax.boxplot).parameters else {"vert": not horizontal}
    return ax.boxplot(list(series), positions=p, widths=w, manage_ticks=False, showfliers=False,
                      **direction, patch_artist=True,
                      boxprops=dict(facecolor="white",alpha=.84),medianprops=dict(color="#202832"))


def mark(ax, a, b, y, label):
    h = max(.03, .018*np.ptp(ax.get_ylim()))
    ax.plot([a,a,b,b],[y-h,y,y,y-h],lw=.9,c="#394653")
    ax.text((a+b)/2, y+h*.25, label,ha="center",va="bottom",fontsize=8)
    ax.set_ylim(top=max(ax.get_ylim()[1],y+5*h))


def ptext(p):
    return "p<.001" if p < .001 else f"p={p:.3f}"


def stars(p):
    return "***" if p < .001 else "**" if p < .01 else "*" if p < .05 else "ns"


def gradient(ax, first=0, last=1):
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("background", [color(first), "white", color(last)])
    ax.imshow(np.linspace(0,1,160)[:,None], transform=ax.transAxes, extent=(0,1,0,1),
              aspect="auto", origin="lower", cmap=cmap, alpha=.22, zorder=-1)


def ring(ax, labels):
    theta = np.arange(len(labels))*2*np.pi/len(labels)
    ax.set_theta_offset(np.pi/2)
    ax.set_theta_direction(-1)
    ax.set_xticks(theta, labels, fontsize=8)
    ax.tick_params(axis="y", labelsize=7)
    ax.grid(alpha=.3)
    return theta


def radar(ax, theta, v, c, label=None, fill=True):
    t = np.r_[theta,theta[0]]
    y = np.r_[v,v[0]]
    ax.plot(t,y,"o-",ms=3,lw=1.3,color=color(c),label=label)
    if fill:
        ax.fill(t,y,color=color(c),alpha=.14)


def polygons(ax, theta):
    ax.yaxis.grid(False)
    ax.set_yticks([])
    for r in (.25,.5,.75,1):
        ax.plot(np.r_[theta,theta[0]],np.full(len(theta)+1,r),lw=.65,color=".78",zorder=0)


def swarm(v, step=.05):
    # Greedy collision-free offsets for sorted observations.
    offsets = np.zeros(len(v))
    done = []
    for i in np.argsort(v):
        used = {offsets[j] for j in done if abs(v[j]-v[i])<step}
        for j in range(len(used)+1):
            k = (-1)**j*((j+1)//2)
            if k not in used:
                offsets[i] = k
                break
        done.append(i)
    return offsets*.055


def bivariate(rng, n=140, slope=.7, noise=.75):
    x = cloud(rng,n)
    return x, slope*x + cloud(rng,n,scale=noise)


def surface(x, y):
    X,Y = np.mgrid[x.min()-.5:x.max()+.5:56j, y.min()-.5:y.max()+.5:56j]
    z = stats.gaussian_kde(np.vstack([x,y]))(np.vstack([X.ravel(),Y.ravel()]))
    return X,Y,z.reshape(X.shape)


def pie_at(ax, x, y, values, radius):
    angles = np.r_[0,np.cumsum(values)]/np.sum(values)*360
    for k,(a,b) in enumerate(zip(angles,angles[1:])):
        ax.add_patch(Wedge((x,y),radius,a,b,fc=color(k),ec="white",lw=.5,zorder=3))


def clusters(rng, n=18, groups=3):
    centers = rng.normal(0,1.4,(groups,7))
    g = np.repeat(np.arange(groups),n)
    return centers[g] + rng.normal(0,.65,(len(g),7)), g


def scatter_groups(ax, xy, g):
    for k in np.unique(g):
        ax.scatter(*xy[g==k,:2].T,s=16,color=color(k),label=f"G{k+1}",alpha=.8)


def correlations(rng, p=7, n=60):
    latent = rng.normal(size=(n,3))
    x = latent @ rng.normal(size=(3,p)) + rng.normal(0,.7,(n,p))
    return np.corrcoef(x.T)


def heat(ax, z, *, norm=1, cmap="RdBu_r", **kw):
    a = ax.imshow(z,cmap=cmap,vmin=-norm,vmax=norm,aspect="auto",**kw)
    ax.set_xticks(np.arange(z.shape[1]),names(z.shape[1],"X"),fontsize=8)
    ax.set_yticks(np.arange(z.shape[0]),names(z.shape[0],"Y"),fontsize=8)
    return a


def dots(ax, values, areas=None):
    y,x = np.indices(values.shape)
    area = np.abs(values) if areas is None else areas
    a = ax.scatter(x,y,c=values,s=315*area,cmap="RdBu_r",vmin=-1,vmax=1)
    ax.set_xticks(np.arange(values.shape[1]),names(values.shape[1],"X"),fontsize=8)
    ax.set_yticks(np.arange(values.shape[0]),names(values.shape[0],"Y"),fontsize=8)
    ax.invert_yaxis()
    ax.margins(.15)
    return a


def group_bars(ax, rows, start=0):
    m = len(rows)
    for i,v in enumerate(rows):
        ax.bar(start+i,np.mean(v),.72,yerr=stats.sem(v),color=color(i),alpha=.78,capsize=3)
    ax.set_xticks(start+np.arange(m),names(m))
    ax.set_ylabel("Mean ± SEM")


def compare_groups(rng, shift=0):
    return [cloud(rng,22,mu+shift,.75) for mu in (3,3.32,4.28,5.26)]


def count_sets(rng):
    return rng.random((150,4)) < [.44,.52,.34,.65]


def upset(top, low, mask, groups=None):
    modes,inv = np.unique(mask, axis=0, return_inverse=True)
    inv = inv.ravel()
    order = [i for i in np.argsort(-np.bincount(inv)) if modes[i].any()][:10]
    base = np.zeros(len(order))
    for j in range(1 if groups is None else 2):
        ix = inv if groups is None else inv[groups==j]
        counts = np.bincount(ix,minlength=len(modes))[order]
        top.bar(range(len(order)),counts,bottom=base,color=color(j),label=f"G{j+1}")
        base += counts
    for i,k in enumerate(order):
        ids = np.flatnonzero(modes[k])
        low.scatter([i]*mask.shape[1],np.arange(mask.shape[1]),c=".9",s=18)
        low.plot([i]*len(ids),ids,"o-",color="#283b51",ms=4)
    low.set_yticks(np.arange(mask.shape[1]),list("ABCD")[:mask.shape[1]])
    top.set_xticks([])
    low.set_xticks([])
    top.set_ylabel("Count")


def venn(ax, a, b):
    from scipy.optimize import brentq
    r,s = np.sqrt([len(a)/np.pi,len(b)/np.pi])
    def overlap(d):
        u=np.clip((d*d+r*r-s*s)/(2*d*r),-1,1)
        v=np.clip((d*d+s*s-r*r)/(2*d*s),-1,1)
        return r*r*np.arccos(u)+s*s*np.arccos(v)-d*r*np.sqrt(max(0,1-u*u))
    n=len(a&b)
    d=brentq(lambda x:overlap(x)-n,abs(r-s)+1e-7,r+s) if 0<n<min(len(a),len(b)) else (r+s if not n else abs(r-s))
    for i,(x,h) in enumerate(((0,r),(d,s))):
        ax.add_patch(Circle((x,0),h,fc=color(i),alpha=.48))
    for x,t in [((-r+d-s)/2,len(a-b)),((r+d-s)/2,n),((d+s+r)/2,len(b-a))]:
        ax.text(x,0,str(t),ha="center",va="center",fontsize=8)
    ax.set(xlim=(-r-.3,d+s+.3), ylim=(-max(r,s)-.2,max(r,s)+.2),aspect="equal")
    ax.axis("off")


def ternary(ax, parts):
    v=np.array([[0,0],[1,0],[.5,np.sqrt(3)/2]])
    ax.plot(*v[[0,1,2,0]].T,color=".45",lw=1)
    for j,(x,y) in enumerate(v):
        ax.text(x+(x-.5)*.1,y+(y-.35)*.12,"ABC"[j],color=color(j),ha="center")
    ax.set(xlim=(-.12,1.12),ylim=(-.12,1),aspect="equal")
    ax.axis("off")
    return (parts / parts.sum(axis=1,keepdims=True)) @ v

def letters(pair_p, threshold=.05):
    """Compact letter display. Each shared letter is a nonsignificant clique."""
    from itertools import combinations
    maximal=[]
    ids=range(len(pair_p))
    for k in reversed(range(1,len(pair_p)+1)):
        for group in combinations(ids,k):
            if any(set(group)<=s for s in maximal):
                continue
            if all(pair_p[a,b]>=threshold for a,b in combinations(group,2)):
                maximal.append(set(group))
    return ["".join(chr(97+j) for j,s in enumerate(maximal) if i in s) for i in ids]


def ribbons(ax, columns, gradient=False):
    """Mass preserving paths for categorical flows. Each row is one item."""
    from matplotlib.colors import to_rgb
    from matplotlib.patches import Rectangle
    n=len(columns[0])
    for step,(left,right) in enumerate(zip(columns,columns[1:])):
        pos=lambda v:np.r_[0,np.cumsum(np.bincount(v))[:-1]].astype(float)
        a,b=pos(left),pos(right)
        for side,x in ((a,step),(b,step+1)):
            v=left if x==step else right
            for j,h in enumerate(np.bincount(v)):
                ax.add_patch(Rectangle((x-.023,side[j]),.046,h,color=color(j),ec="white",zorder=3))
        for i in np.unique(left):
            for j in np.unique(right):
                count=np.sum((left==i)&(right==j))
                if not count:
                    continue
                y,z=a[i],b[j]
                xx=np.linspace(0,1,75)
                yy=y+(z-y)*xx**2*(3-2*xx)
                patch=ax.fill_between(step+xx,yy,yy+count,color=color(i),alpha=0 if gradient else .54)
                if gradient:
                    fill=np.linspace(to_rgb(color(i)),to_rgb(color(j)),100)[None,:,:]
                    im=ax.imshow(fill,extent=(step,step+1,0,n),aspect="auto",alpha=.76)
                    im.set_clip_path(patch.get_paths()[0],ax.transData)
                a[i]+=count
                b[j]+=count
    ax.set(xlim=(-.06,len(columns)-.94),ylim=(-1,n+1),xticks=range(len(columns)),yticks=[])
    ax.set_xticklabels(names(len(columns),"Stage "))
    ax.spines[:].set_visible(False)


def order(x):
    from scipy.cluster.hierarchy import linkage,leaves_list
    return leaves_list(linkage(x,method="average",optimal_ordering=True))


def sample_effects(rng, n=270):
    """Two independent groups with known simulated mean differences."""
    x=rng.normal(5,1,(n,16))
    shift=rng.choice([0,-1.6,1.6],n,p=[.75,.125,.125])
    y=rng.normal(5+shift[:,None],1,(n,16))
    delta=y.mean(1)-x.mean(1)
    p = stats.ttest_ind(x,y,axis=1,equal_var=False).pvalue
    idx=np.argsort(p)
    q=np.empty(n)
    q[idx]=np.minimum.accumulate((p[idx]*n/np.arange(1,n+1))[::-1]).clip(0,1)[::-1]
    return delta,-np.log10(q.clip(1e-15))


def volcano(ax,x,y,cut=1):
    sig=(y>-np.log10(.05))&(abs(x)>cut)
    ax.scatter(x,y,s=9,c=np.where(sig,np.where(x>0,color(1),color(0)),"#bdc6d1"),alpha=.8)
    ax.axhline(-np.log10(.05),ls=":",c=".4",lw=.85)
    ax.set(xlabel="log2 ratio",ylabel="−log10(q)")


def enriched(x,y,rng):
    # Synthetic overlapping sets, tested against the observed hit fraction.
    hits=(y>-np.log10(.05)) & (x>1)
    ix=np.flatnonzero(hits)
    sets=[]
    for j in range(6):
        a=set(rng.choice(ix,min(len(ix),2+j),replace=False))
        sets.append(a | set(rng.choice(len(x),25,replace=False)))
    p=[stats.hypergeom.sf(len(s&set(ix))-1,len(x),len(ix),len(s)) for s in sets]
    return sets,-np.log10(np.maximum(p,1e-15))


def distance(x):
    from scipy.spatial.distance import pdist,squareform
    return squareform(pdist(x))


def pcoa(d):
    h=np.eye(len(d))-np.ones_like(d)/len(d)
    eig,u=np.linalg.eigh(-.5*h@(d**2)@h)
    return u[:, -2:][:,::-1]*np.sqrt(eig[-2:][::-1].clip(min=0))


def nmds(d):
    from sklearn.manifold import MDS
    return MDS(n_components=2,metric=False,dissimilarity="precomputed",n_init=4,
               max_iter=500,random_state=83).fit_transform(d)


def perm_test(d,g,rng,method):
    i,j=np.triu_indices(len(d),1)
    ranks=stats.rankdata(d[i,j])
    k=len(np.unique(g))
    def statistic(labels):
        same=labels[i]==labels[j]
        if method=="anosim":
            return (ranks[~same].mean()-ranks[same].mean())/(len(ranks)*.5)
        ss=sum(np.sum(d[np.ix_(labels==l,labels==l)]**2)/(2*sum(labels==l)) for l in np.unique(labels))
        total=np.sum(d**2)/(2*len(d))
        return ((total-ss)/(k-1))/(ss/(len(d)-k))
    stat=statistic(g)
    return stat,(1+sum(statistic(rng.permutation(g))>=stat for _ in range(199)))/200


def ordination(xy,g,other=None):
    fig,gs=grid(2,2,height=6,height_ratios=[1,4],width_ratios=[4,1])
    ax=section(fig,gs[1,0])
    top=section(fig,gs[0,0],sharex=ax)
    side=section(fig,gs[1,1],sharey=ax)
    b=g if other is None else other
    box(top,[xy[g==j,0] for j in np.unique(g)],w=.6,horizontal=True)
    box(side,[xy[b==j,1] for j in np.unique(b)],w=.6)
    top.set_yticks(range(len(np.unique(g))),names(len(np.unique(g))))
    side.set_xticks(range(len(np.unique(b))),names(len(np.unique(b)),"G" if other is None else "B"))
    top.tick_params(labelbottom=False)
    side.tick_params(labelleft=False)
    return fig,ax


def umap_small(x,neighbors=10):
    """Small-data UMAP using a fuzzy union and exact all-pairs cross entropy.

    Fixed curve coefficients for min_dist=.1 and spread=1. For large matrices
    supply coordinates from the study's scalable UMAP implementation instead.
    """
    from scipy.optimize import brentq,minimize
    d=distance(x)
    r=np.arange(len(x))[:,None]
    ix=np.argsort(d,axis=1)[:,1:neighbors+1]
    near=d[r,ix]
    delta=near-near[:,0,None]
    sigma=np.array([brentq(lambda s:np.exp(-row/s).sum()-np.log2(neighbors),1e-9,1e4)
                    for row in delta])
    w=np.zeros_like(d)
    w[r,ix]=np.exp(-delta/sigma[:,None])
    w=w+w.T-w*w.T
    i,j=np.triu_indices(len(x),1)
    p=w[i,j]
    def loss(y):
        y=y.reshape(-1,2)
        diff=y[i]-y[j]
        d2=(diff**2).sum(1)+1e-9
        a,b=1.576943,.895061
        z=np.log(a)+b*np.log(d2)
        value=np.logaddexp(0,z)-(1-p)*z
        grad=np.zeros_like(y)
        pair=(2*b*(p-1/(1+np.exp(z)))/d2)[:,None]*diff
        np.add.at(grad,i,pair)
        np.add.at(grad,j,-pair)
        return value.sum(),grad.ravel()
    init=pcoa(d)
    result=minimize(loss,init.ravel(),method="L-BFGS-B",jac=True,options={"maxiter":180})
    return result.x.reshape(-1,2)


def radial_tree(ax, rng, n=32, unrooted=False):
    """Generate a small synthetic ultrametric tree, draw branches and return tip angles."""
    from scipy.cluster.hierarchy import linkage, leaves_list
    from scipy.spatial.distance import pdist
    group = np.repeat(np.arange(4), n // 4)
    traits = np.eye(4)[group]*3 + rng.normal(0, .26, (n, 4))
    z = linkage(pdist(traits), method="average", optimal_ordering=True)
    leaves = leaves_list(z)
    angles = 2*np.pi*(np.arange(n)+.5)/n
    theta = dict(zip(leaves, angles))
    height = dict.fromkeys(leaves, 1.)
    for index, (left, right, level, _) in enumerate(z):
        a,b = int(left),int(right)
        r = .06+.94*(1-level/z[-1,2])
        angle = .5*(theta[a]+theta[b])
        for child in (a,b):
            if unrooted:
                ax.plot([angle,theta[child]],[r,height[child]],color="#344659",lw=1)
            else:
                ax.plot([theta[child]]*2,[r,height[child]],color="#344659",lw=1)
        if not unrooted:
            curve = np.linspace(theta[a],theta[b],50)
            ax.plot(curve,np.full_like(curve,r),color="#344659",lw=1)
        theta[n+index],height[n+index] = angle,r
    ax.set_axis_off()
    return angles, group[leaves]


def heat_ring(ax, theta, values, bottom, thickness=.13, cmap="viridis"):
    colors = plt.get_cmap(cmap)(np.clip(values,0,1))
    ax.bar(theta, thickness, width=2*np.pi/len(theta)*.96, bottom=bottom, color=colors, lw=0)


def chord_link(ax, a, b, width, c, alpha=.45):
    """A quadratic link between positions on a unit circle in Cartesian axes."""
    path=Path([(np.cos(a),np.sin(a)),(0,0),(np.cos(b),np.sin(b))],
              [Path.MOVETO,Path.CURVE3,Path.CURVE3])
    ax.add_patch(PathPatch(path,facecolor="none",edgecolor=c,lw=width,alpha=alpha))
