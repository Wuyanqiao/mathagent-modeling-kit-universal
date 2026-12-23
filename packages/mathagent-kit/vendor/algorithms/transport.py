"""Diffusion and reaction in a comoving 1D or rectangular 2D domain.

Finite volume (FV): cell averages on orthogonal, possibly graded cells,
series resistances at faces, Dirichlet data at the wall.
Finite difference (FD): nodal divergence stencil on uniform grids, mirrored
flux ghost points and strong value boundaries. The flux balance for FD is
reported on free nodes only. A Dirichlet reservoir is outside that balance.

All coefficients and source terms are evaluated from the user's scalar
laws, never parsed from a string. Discretization can only check the
equations posed. The continuum closure and the measurements require their
own tests. See diffusion for units, signs and frame conventions.
"""
from __future__ import annotations

import math
from itertools import product

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import factorized, spsolve


def _real(x):
    if isinstance(x,(bool,np.bool_)) or not np.isscalar(x) or not np.isrealobj(x) or not np.isfinite(x):
        raise ValueError("Expected finite real coefficients")
    return float(x)


def _grid(x):
    data=np.asarray(x)
    if (data.ndim!=1 or data.size<3 or data.dtype.kind not in "iuf"
            or not np.isfinite(data).all() or not np.all(np.diff(data.astype(float))>0)):
        raise ValueError("At least two finite intervals per coordinate required")
    return data.astype(float)


def _field(value, shape, name):
    raw=np.asarray(value)
    if raw.dtype.kind not in "iuf" or not np.isfinite(raw).all():
        raise ValueError(f"Nonfinite or non-numeric {name}")
    if len(shape)>1 and raw.shape==(shape[0],):
        raw=raw.reshape(-1,*([1]*(len(shape)-1)))
    try:
        return np.broadcast_to(raw,shape).astype(float,copy=True)
    except ValueError as exc:
        raise ValueError(f"{name} must broadcast to {shape}") from exc


def _call(v,*args):
    return v(*args) if callable(v) else v


def _geometry(grids, span, scheme, radial):
    """Construct node volumes and edge areas for the instant, shared by all fields."""
    if np.ndim(span)==0:
        span=[span]*len(grids)
    if len(span)!=len(grids) or any(_real(x)<=0 for x in span):
        raise ValueError("Require one positive stretch per axis")
    axes=[s*x for x,s in zip(grids,span)]
    n=len(axes)
    if scheme=="fv":
        nodes=[(x[1:]+x[:-1])/2 for x in axes]
        faces=axes
    else:
        nodes=axes
        faces=[np.r_[x[0],(x[1:]+x[:-1])/2,x[-1]] for x in axes]
    if radial:
        # Per steradian (per radian and length in a cylinder). Power = dimension - 1.
        dv=[np.diff(faces[0]**(radial+1))/(radial+1)]
    else:
        dv=[np.diff(x) for x in faces]
    pts=tuple(np.meshgrid(*nodes,indexing="ij"))
    volume=np.prod(np.meshgrid(*dv,indexing="ij"),axis=0)
    shape=volume.shape
    labels=np.arange(volume.size).reshape(shape)
    links=[]
    walls={}
    for dim,axis in enumerate(nodes):
        right=np.moveaxis(labels,dim,0)[1:].ravel()
        left=np.moveaxis(labels,dim,0)[:-1].ravel()
        repeat=volume.size//len(axis)
        if radial:
            area=faces[0]**radial
        elif n==1:
            area=np.ones(len(axis)+1)
        else:
            area=np.tile(dv[1-dim],len(axis)+1)
        f=faces[dim][1:-1]
        links.append((left,right,area[repeat:-repeat],np.repeat(f-axis[:-1],repeat),
                      np.repeat(axis[1:]-f,repeat)))
        for i,side in ((0,"-"),(-1,"+")):
            index=np.moveaxis(labels,dim,0)[i].ravel()
            gap=abs(faces[dim][i]-axis[i])
            loc=[x.ravel()[index] for x in pts]
            loc[dim]=np.full(len(index),faces[dim][i])
            walls["xy"[dim]+side]=(index,area[:repeat] if i==0 else area[-repeat:],gap,tuple(loc))
    return dict(links=links,walls=walls,nodes=nodes,points=pts,volume=volume)


def _series(k1,k2,l1,l2,area):
    """Zero on insulating interfaces, including the zero-over-zero case."""
    g=np.zeros_like(area,dtype=float)
    active=(k1>0)&(k2>0)
    if active.any():
        g[active]=area[active]/(l1[active]/k1[active]+l2[active]/k2[active])
    return g


def _operator(g,t,u,model):
    shape=u.shape
    n=g["volume"].size
    nf=shape[0]
    a=t,g["points"],u
    v=np.tile(g["volume"].ravel(),nf)
    def coeff(name):
        return _field(_call(model[name],*a),shape,name).ravel()
    diffusion=coeff("conductivity")
    mass=coeff("capacity")*v
    source=coeff("source")*v
    if (diffusion<0).any() or (mass<=0).any():
        raise ValueError("Capacity must be positive and conductivity nonnegative")
    values=np.zeros_like(mass)
    dirichlet=np.zeros(len(mass),bool)
    heat=np.zeros_like(mass)
    exchange=np.zeros_like(mass)
    ii,jj,gg=[],[],[]
    active_wall=False
    for j in range(nf):
        offset=n*j
        for lo,hi,area,d1,d2 in g["links"]:
            x,y=lo+offset,hi+offset
            ii.append(x)
            jj.append(y)
            gg.append(_series(diffusion[x],diffusion[y],d1,d2,area))
        walls=model["boundaries"][j]
        if set(walls)!=set(g["walls"]):
            raise ValueError("Specify every boundary including each insulating side")
        for side,(positions,area,half,pts) in g["walls"].items():
            boundary=walls[side]
            if (not isinstance(boundary,(list,tuple)) or len(boundary) not in (2,3)
                    or boundary[0] not in ("dirichlet","neumann","robin","signed_robin")
                    or len(boundary)!=(3 if boundary[0] in ("robin","signed_robin") else 2)):
                raise ValueError("Use ('dirichlet',value), ('neumann',outward_flux) or ('robin',h,ambient); use signed_robin for active transfer")
            sel=positions+offset
            def data(d):
                return _field(_call(d,t,pts),area.shape,"boundary")
            if model["radial"] and side=="x-":
                if boundary[0]!="neumann" or data(boundary[1]).any():
                    raise ValueError("Specify a zero flux on the radial symmetry axis")
                continue
            if boundary[0]=="neumann":
                heat[sel]-=data(boundary[1])*area
                continue
            env=data(boundary[-1])
            if boundary[0]=="dirichlet" and half==0:
                common=dirichlet[sel]
                if not np.allclose(values[sel][common],env[common],rtol=1e-12,atol=1e-14):
                    raise ValueError("Conflicting prescribed values at an FD corner")
                values[sel]=env
                dirichlet[sel]=True
                continue
            k=diffusion[sel]
            if boundary[0]=="dirichlet":
                conductance=area*k/half
            else:
                h=data(boundary[1])
                if (h<0).any() and boundary[0]!="signed_robin":
                    raise ValueError("A passive transfer coefficient cannot be negative")
                if (h<0).any():
                    # A signed law may inject energy. Do not silently apply
                    # the zero-resistance shortcut for an insulating wall.
                    active_wall=True
                    d=k+h*half
                    if ((h<0)&(d<=64*np.finfo(float).eps*k)).any():
                        raise ValueError("Unresolved active Robin wall, refine or check the sign of h")
                    conductance=area*h if half==0 else np.divide(
                        area*k*h,d,where=k>0,out=np.zeros_like(area))
                else:
                    conductance=(_series(k,h,np.full_like(area,half),np.ones_like(area),area)
                                 if half>0 else area*h)
            exchange[sel]+=conductance
            heat[sel]+=conductance*env
    i,j,w=np.concatenate(ii),np.concatenate(jj),np.concatenate(gg)
    adj=sparse.csr_matrix((np.r_[w,w],(np.r_[i,j],np.r_[j,i])),shape=(mass.size,mass.size))
    out=np.asarray(adj.sum(axis=1)).ravel()+exchange
    lap=adj-sparse.diags(out,format="csr")
    system=dict(mass=mass,load=source+heat,lap=lap,source=source,release=out,
                fixed=dirichlet,known=values,edges=(i,j,w),heat=heat,wall=exchange,
                active_wall=active_wall)
    if not all(np.isfinite(z).all() for key,z in system.items() if key not in ("lap","edges")):
        raise ArithmeticError("Nonfinite spatial operator")
    return _flux(system,u.ravel())


def _flux(system,u0):
    i,j,w=system["edges"]
    mass=system["mass"]
    dirichlet=system["fixed"]
    flow=w*(u0[j]-u0[i])
    # Reconstruct fluxes separately from the sparse linear-system product.
    faces=np.zeros_like(mass)
    np.add.at(faces,i,flow)
    np.add.at(faces,j,-flow)
    wall=system["heat"]-system["wall"]*u0
    fixed_exchange=np.zeros_like(mass)
    cross=dirichlet[i]^dirichlet[j]
    np.add.at(fixed_exchange,i[cross],flow[cross])
    np.add.at(fixed_exchange,j[cross],-flow[cross])
    rate=system["source"]+wall+faces
    if not (np.isfinite(rate).all() and np.isfinite(fixed_exchange).all()):
        raise ArithmeticError("Nonfinite spatial flux")
    return dict(system,rate=rate,exchange=wall+fixed_exchange)


def _linearize(old,op,z,h,theta,mode):
    m,m0=op["mass"],old["mass"]
    if mode=="material":
        m=theta*m+(1-theta)*m0
    scale=m0 if mode=="conservative" else m
    a=sparse.diags(m,format="csr")-h*theta*op["lap"]
    b=scale*z+h*((1-theta)*old["rate"]+theta*op["load"])
    fixed=op["fixed"]
    if fixed.any():
        a=sparse.diags((~fixed).astype(float))@a+sparse.diags(fixed.astype(float))
        b[fixed]=op["known"][fixed]
    return a,b


def _residual(old,op,z,y,h,theta,mode):
    m=op["mass"]
    storage=((m*y-old["mass"]*z) if mode=="conservative"
             else (theta*m+(1-theta)*old["mass"])*(y-z))
    rhs=h*((1-theta)*old["rate"]+theta*op["rate"])
    r=storage-rhs
    fixed=op["fixed"]
    r[fixed]=m[fixed]*(y[fixed]-op["known"][fixed])
    return r,storage


def _colors(shape):
    """A local source and face law couple a node only to its von Neumann neighbors."""
    nf,*spatial=shape
    index=np.arange(math.prod(spatial)).reshape(spatial)
    all_edges=[index.ravel()]
    nei=[index.ravel()]
    for d in range(len(spatial)):
        p=np.moveaxis(index,d,0)
        lo,hi=p[:-1].ravel(),p[1:].ravel()
        all_edges.extend((lo,hi))
        nei.extend((hi,lo))
    c,r=np.concatenate(all_edges),np.concatenate(nei)
    # A 3-color line or 5-color plane separates each Manhattan one-ball.
    color=sum((i+1)*x for i,x in enumerate(np.indices(spatial)))%(2*len(spatial)+1)
    for component,slot in product(range(nf),range(2*len(spatial)+1)):
        mask=color.ravel()[c]==slot
        if not mask.any():
            continue
        rows=np.concatenate([r[mask]+j*index.size for j in range(nf)])
        cols=np.tile(c[mask],nf)+component*index.size
        yield np.unique(cols),rows,cols


def _newton(y,r,calc,groups):
    rows,cols,vals=[],[],[]
    for batch,indices,columns in groups:
        plus=y.copy()
        plus[batch]+=np.sqrt(np.finfo(float).eps)*np.maximum(1,np.abs(y[batch]))
        rr=calc(plus)[0]
        rows.append(indices)
        cols.append(columns)
        vals.append((rr[indices]-r[indices])/(plus[columns]-y[columns]))
    jac=sparse.csr_matrix((np.concatenate(vals),(np.concatenate(rows),np.concatenate(cols))),
                          shape=(len(y),len(y)))
    delta=spsolve(jac,-r)
    if not np.isfinite(delta).all():
        raise ArithmeticError("Newton step failed: inspect the Jacobian and boundary constraints")
    return delta


def _advance(old,state,t,geometry,h,model,theta,mode,solver,max_iter,rtol,atol,relax,groups):
    z=state.ravel()
    shape=state.shape
    fixed=old["fixed"]

    def norm(delta,y):
        scale=atol+rtol*np.maximum(np.abs(z),np.abs(y))
        return float(np.max(np.abs(delta)/scale))

    def calc(y):
        op=_operator(geometry,t,y.reshape(shape),model)
        r,s=_residual(old,op,z,y,h,theta,mode)
        if not np.array_equal(op["fixed"],fixed):
            raise ValueError("Change boundary type only at an explicit restart")
        return r,op,s

    y=z.copy()
    # An explicit time step can still involve a nonlinear storage law.
    for it in range(1,max_iter+1):
        r,op,storage=calc(y)
        if solver=="picard":
            a,b=_linearize(old,op,z,h,theta,mode)
            dy=spsolve(a,b)-y
        else:
            dy=_newton(y,r,calc,groups)
        if not np.isfinite(dy).all():
            raise ArithmeticError("Implicit iteration produced a nonfinite update")
        step=relax
        candidate=y+step*dy
        full=calc(candidate)
        if solver=="newton":
            before=norm(r/op["mass"],y)
            for _ in range(12):
                after=norm(full[0]/full[1]["mass"],candidate)
                if after<=1 or after<=(1-1e-4*step)*before:
                    break
                step*=.5
                candidate=y+step*dy
                full=calc(candidate)
            else:
                raise ArithmeticError(f"No Newton descent at t={t}, reduce the time step")
        r,op,storage=full
        update=norm(candidate-y,candidate)
        residual=norm(r/op["mass"],candidate)
        y=candidate
        if residual<=1 and (update<=1 or (not model["nonlinear"] and step==1)):
            return y.reshape(shape),op,storage,r,it,update,residual
    raise ArithmeticError(f"{solver} failed at t={t} after {max_iter} steps, "
                          f"scaled update {update:g}, residual {residual:g}. No step accepted.")


def diffusion(grids, time, initial, *, boundaries, conductivity, capacity=1., source=0., scheme="fv",
              theta=1., solver="picard", frame="material", stretch=1., radial=0, units,
              rtol=1e-9, atol=1e-11, max_iter=40, relaxation=1., nonnegative=(),
              record_every=1, exact=None):
    """Solve a local diffusion-reaction system. Axes are x and optionally y.

    Arrays are (fields, nx[, ny]). initial is that array or initial(points).
    grids give material cell faces (FV) or uniformly spaced nodes (FD).
    radial=1/2 gives cylinder/sphere, in 1D FV starting at zero. stretch(t)
    scales physical coordinates about zero (uniform material motion). Time
    steps are the actual supplied intervals; no integration beyond the end.

    For each field with conductivity k, capacity c and volumetric source q:
      material      c V du/dt = sum(inward k grad(u) fluxes) + V q
      conservative  d(c V u)/dt = same right hand side
    For material storage, c V is theta-weighted at old and new times.
    The second is for an inventory transported with the mesh, including
    dilution. Neither describes relative advection across moving cells.
    Supply those three as constants, field vectors or pointwise functions
    (t, points, u), points=tuple of physical grid arrays. Nonlinear laws
    may couple fields at the same location. Newton relies on that locality.

    boundaries is a list of one dictionary per field, with x-/x+ and y-/y+.
    Entries ('neumann', outward_flux), ('dirichlet', wall_value), or
    ('robin', transfer_coefficient, ambient). The last means
    -k du/dn = h (u_wall - ambient) with h >= 0. Use signed_robin only
    for deliberate active transfer. Growth can be physical then. Do not
    infer stability from the diffusion CFL. Boundary parameters may be
    functions (t, face_points). Coordinate, time and field units and the
    frame must be explicit. Provide consistent SI units, e.g.
    units={'space':'m','time':'s','fields':['K']}. Use a separate
    dimensions check on the actual physical laws and definitions.

    theta=0, 0.5 or 1: forward Euler, Crank-Nicolson or backward Euler.
    The explicit positivity test covers diffusion only. Invariants and
    nonnegativity are monitored even at steps not saved. Nonlinear failures
    stop with the offending physical time. No clipping or fallback.
    """
    if scheme not in ("fd","fv") or solver not in ("picard","newton") or frame not in ("material","conservative"):
        raise ValueError("Choose scheme, frame and nonlinear solver")
    if _real(theta) not in (0,.5,1) or not 0<_real(relaxation)<=1 or min(_real(atol),_real(rtol))<=0:
        raise ValueError("Invalid time weight, relaxation or solver tolerance")
    if type(max_iter) is not int or max_iter<1 or type(record_every) is not int or record_every<1:
        raise ValueError("Use positive integer budgets")
    if len(grids) not in (1,2) or not boundaries:
        raise ValueError("Supply 1D or 2D coordinates and field boundaries")
    axes=list(map(_grid,grids))
    if type(radial) is not int or radial not in (0,1,2) or (
            radial and (scheme!="fv" or len(axes)!=1 or axes[0][0]!=0)):
        raise ValueError("Use radial FV on [0,R]")
    if scheme=="fd":
        for x in axes:
            if not np.allclose(np.diff(x),np.diff(x)[0],rtol=2e-10,atol=0):
                raise ValueError("Nodal FD expects a uniform grid per axis; FV supports grading")
    t=_grid(time) if len(time)>2 else np.array([_real(z) for z in time])
    if len(t)<2 or not np.all(np.diff(t)>0):
        raise ValueError("Increase the physical time coordinate strictly")
    nf=len(boundaries)
    if (not isinstance(units,dict) or set(units)!={"space","time","fields"}
            or not isinstance(units["fields"],(tuple,list)) or len(units["fields"])!=nf or
            not all(isinstance(x,str) and x.strip() for x in (units["space"],units["time"],*units["fields"]))):
        raise ValueError("Declare time, space and all scalar field units")
    if any(type(k) is not int or not 0<=k<nf for k in nonnegative):
        raise ValueError("Specify the indices for nonnegative fields")
    model={"conductivity":conductivity,"capacity":capacity,"source":source,"radial":radial,
           "nonlinear":any(callable(x) for x in (conductivity,capacity,source)),"boundaries":boundaries}
    geom=_geometry(axes,_call(stretch,t[0]),scheme,radial)
    shape=(nf,*geom["volume"].shape)
    state=_field(_call(initial,geom["points"]),shape,"initial")
    op=_operator(geom,t[0],state,model)
    fixed=op["fixed"]
    if not np.allclose(state.ravel()[fixed],op["known"][fixed],rtol=rtol,atol=atol):
        raise ValueError("Initial and prescribed FD boundary data conflict")
    groups=list(_colors(shape)) if solver=="newton" else None
    field_axes=tuple(range(1,len(shape)))
    active=(~fixed).reshape(shape)
    if not np.all(active.any(axis=field_axes)):
        raise ValueError("No free nodes")
    def total(a):
        return np.where(active,a.reshape(shape),0).sum(axis=field_axes)
    # Only a genuinely time- and state-independent operator is reusable.
    # Cache at most four exact step lengths within this solve. The final
    # shortened step must never inherit another interval's factorization.
    stationary=(not callable(stretch) and not model["nonlinear"] and solver=="picard"
                and relaxation==1 and not any(callable(v) for row in boundaries
                                               for edge in row.values() for v in edge[1:]))
    solves={}
    factorizations=0
    snapshots=[state.copy()]
    coords=[geom["nodes"]]
    at=[t[0]]
    extrema=[state.min(axis=field_axes)]
    maxima=[state.max(axis=field_axes)]
    balances=[]
    initial_amount=total(op["mass"]*state.ravel())
    accumulated=np.zeros(nf)
    expected=np.zeros(nf)
    errors=[]
    def compare(x,u,g):
        if exact is not None:
            truth=_field(exact(x,g["points"]),shape,"manufactured solution")
            errors.append(np.abs(truth-u).max(axis=field_axes))
    compare(t[0],state,geom)
    active_transfer=op["active_wall"]
    for i,(now,dt) in enumerate(zip(t[1:],np.diff(t)),1):
        old=op
        if callable(stretch):
            geom=_geometry(axes,_call(stretch,now),scheme,radial)
        cfl=float(dt*(old["release"][~fixed]/old["mass"][~fixed]).max())
        if theta==0 and cfl>1+1e-12:
            raise ValueError(f"Explicit diffusion positivity CFL exceeded at t={now}: {cfl:g} > 1")
        if stationary:
            z=state.ravel()
            if theta==0:
                y=z+dt*op["rate"]/op["mass"]
                y[fixed]=op["known"][fixed]
            else:
                if dt not in solves:
                    if len(solves)==4:
                        solves.pop(next(iter(solves)))
                    matrix,_=_linearize(old,op,z,dt,theta,frame)
                    solves[dt]=factorized(matrix.tocsc())
                    factorizations+=1
                rhs=op["mass"]*z+dt*((1-theta)*old["rate"]+theta*op["load"])
                rhs[fixed]=op["known"][fixed]
                y=solves[dt](rhs)
            state=y.reshape(shape)
            op=_flux(op,y)
            res,storage=_residual(old,op,z,y,dt,theta,frame)
            scale=atol+rtol*np.maximum(np.abs(z),np.abs(y))
            update=float(np.max(np.abs(y-z)/scale))
            norm=float(np.max(np.abs(res/op["mass"])/scale))
            it=1
            if not np.isfinite(norm) or norm>1:
                raise ArithmeticError(f"Linear residual exceeds tolerance at t={now}, scaled residual {norm:g}")
        else:
            state,op,storage,res,it,update,norm=_advance(old,state,now,geom,dt,model,theta,frame,
                                                          solver,max_iter,rtol,atol,relaxation,groups)
        active_transfer=active_transfer or op["active_wall"]
        def integral(key):
            return dt*total((1-theta)*old[key]+theta*op[key])
        flux=integral("exchange")
        reaction=integral("source")
        change=total(storage)
        accumulated+=change
        expected+=flux+reaction
        inventory=total(op["mass"]*state.ravel())
        extrema.append(state.min(axis=field_axes))
        maxima.append(state.max(axis=field_axes))
        compare(now,state,geom)
        balances.append(dict(time=float(now),dt=float(dt),iterations=it,explicit_cfl=cfl,
                             scaled_residual=norm,scaled_last_change=update,
                             max_local=np.abs(res.reshape(shape)).max(axis=field_axes),
                             storage=change,inward=flux,source=reaction,balance=change-flux-reaction,
                             cumulative=accumulated-expected,inventory=inventory,
                             storage_vs_inventory=accumulated-(inventory-initial_amount)))
        if i%record_every==0 or i==len(t)-1:
            at.append(now)
            coords.append(geom["nodes"])
            snapshots.append(state.copy())
    lo=np.min(extrema,axis=0)
    return dict(method=scheme,theta=float(theta),frame=frame,solver=solver,radial=radial,units=units,
                active_wall=active_transfer,reused_operator=stationary,static_factorizations=factorizations,
                time=np.array(at),state=np.stack(snapshots),coordinates=coords,steps=balances,
                minimum=lo,maximum=np.max(maxima,axis=0),negative={k:lo[k] for k in nonnegative if lo[k]<0},
                initial_inventory=initial_amount,integrated_source_and_inflow=expected,
                errors=np.array(errors) if errors else None,active=active,
                scope="Volume integrals per unit suppressed length or solid angle, FD free nodes only. "
                      "Material storage differs from inventory when volume or capacity changes. "
                      "A small discrete residual does not certify the physical model.")


def heat_mode(intervals, *, length, horizon, steps, diffusivity=1., modes=None, scheme="fd", theta=.5):
    """Independent exponential sine mode check with zero Dirichlet walls.

    Returns the error at the actual final time and worst error over all
    supplied output times. FV samples cell centers, FD samples nodes.
    """
    if (not isinstance(intervals,(list,tuple)) or len(intervals) not in (1,2)
            or len(length)!=len(intervals) or any(type(n) is not int or n<3 for n in intervals)
            or type(steps) is not int or steps<=0 or min(_real(horizon),_real(diffusivity))<=0
            or any(_real(x)<=0 for x in length)):
        raise ValueError("Use positive sizes, coefficients and resolution")
    modes=[1]*len(intervals) if modes is None else modes
    if len(modes)!=len(length) or any(type(m) is not int or not 0<m<n for m,n in zip(modes,intervals)):
        raise ValueError("Use positive, resolved integer modes")
    grids=[np.linspace(0,d,n+1) for d,n in zip(length,intervals)]
    freq=[np.pi*m/d for d,m in zip(length,modes)]
    def theory(t,p):
        amplitude=math.exp(-diffusivity*t*sum(q*q for q in freq))
        return amplitude*np.prod([np.sin(x*q) for x,q in zip(p,freq)],axis=0)
    walls={d+s:("dirichlet",0) for d in "xy"[:len(length)] for s in "-+"}
    sol=diffusion(grids,np.linspace(0,horizon,steps+1),lambda p:theory(0,p),boundaries=[walls],
                  conductivity=diffusivity,scheme=scheme,theta=theta,exact=theory,record_every=steps,
                  units={"space":"m","time":"s","fields":["1"]})
    return dict(final_time=float(sol["time"][-1]),final_max_error=float(sol["errors"][-1,0]),
                worst_max_error=float(sol["errors"].max()),steps=len(sol["steps"]),
                max_discrete_balance=float(max(abs(it["cumulative"][0]) for it in sol["steps"])),
                explicit_cfl=max(it["explicit_cfl"] for it in sol["steps"]),modes=list(modes))


def wave(grid,time,displacement,velocity,*,speed,force=0.,ends=(0.,0.)):
    """Centered 1D wave equation u_tt = speed^2 u_xx + force.

    Uniform nodes, explicit centered leapfrog with second-order Taylor start.
    ends gives left and right displacements as constants or functions of t.
    Half-step energy is a conserved diagnostic only for the unforced string
    with fixed ends. Strict CFL slack is recommended for accuracy.
    """
    x,t=_grid(grid),_grid(time)
    dx,dt=x[1]-x[0],t[1]-t[0]
    if not (np.allclose(np.diff(x),dx,rtol=1e-10,atol=0)
            and np.allclose(np.diff(t),dt,rtol=1e-10,atol=0)):
        raise ValueError("A centered leapfrog stencil needs a uniform time and space grid")
    cfl=_real(speed)*dt/dx
    if not 0<cfl<=1+1e-12:
        raise ValueError("Wave CFL requires 0 < c dt/dx <= 1")
    z=np.empty((len(t),len(x)))
    z[0]=_field(_call(displacement,x),x.shape,"displacement")
    v=_field(_call(velocity,x),x.shape,"velocity")
    if len(ends)!=2 or any(not math.isclose(z[0,j],_real(_call(d,t[0])),rel_tol=1e-10,abs_tol=1e-13)
                           for j,d in zip((0,-1),ends)):
        raise ValueError("Check both ends at the initial time")
    for j,d in zip((0,-1),ends):
        z[:,j]=[_real(_call(d,q)) for q in t]
        if not callable(d) and abs(v[j])>1e-12:
            raise ValueError("A fixed endpoint cannot have a nonzero initial velocity")
    for k in range(len(t)-1):
        acc=cfl*cfl*np.diff(z[k],n=2)+dt*dt*_field(_call(force,t[k],x),x.shape,"force")[1:-1]
        z[k+1,1:-1]=(z[0,1:-1]+v[1:-1]*dt+acc/2 if not k
                       else 2*z[k,1:-1]-z[k-1,1:-1]+acc)
    slope=np.diff(z,axis=1)/dx
    energy=.5*dx*((np.diff(z[:,1:-1],axis=0)/dt)**2).sum(axis=1)
    energy+=.5*dx*speed**2*(slope[:-1]*slope[1:]).sum(axis=1)
    if not np.isfinite(energy).all():
        raise ArithmeticError("Nonfinite wave solution")
    return dict(time=t,state=z,grid=x,cfl=float(cfl),energy_time=(t[1:]+t[:-1])/2,energy=energy)


def advection_gain(cx, cy, *, theta_x, theta_y, scheme):
    """One Fourier mode of a periodic, uniform, constant-velocity 2D stencil.

    cx=v_x*dt/dx, cy=v_y*dt/dy. LF uses the 4-neighbor mean.
    A growing mode disproves stability; favorable probes do not prove it.
    """
    x,y,a,b=map(_real,(theta_x,theta_y,cx,cy))
    phi=a*math.sin(x)+b*math.sin(y)
    if scheme=="lax_friedrichs":
        real=(math.cos(x)+math.cos(y))/2
    elif scheme=="lax_wendroff":
        real=(1+a*a*(math.cos(x)-1)+b*b*(math.cos(y)-1)
              -a*b*math.sin(x)*math.sin(y))
    elif scheme=="upwind":
        real=1+abs(a)*(math.cos(x)-1)+abs(b)*(math.cos(y)-1)
    else:
        raise ValueError("Specify the actual stencil")
    amp=math.hypot(real,phi)
    return dict(real=real,imag=-phi,modulus=amp,counterexample=amp>1+1e-12)
