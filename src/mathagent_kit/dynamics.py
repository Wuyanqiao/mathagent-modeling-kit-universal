"""Finite-volume balances, inverse calibration, event replay and storage dispatch.

Only submitted JSON data are consumed. No project functions are imported.
"""
from __future__ import annotations

from bisect import bisect_right
import math


def examples():
    return {
        "inverse_fit": dict(
            kind="inverse_fit", formula="a*exp(-k*t)", initial={"a": 3, "k": .5},
            bounds={"a": [.01, 8], "k": [.01, 2]}, fit_count=4, max_holdout_rmse=.05,
            observations=[dict(inputs=dict(t=i), y=y, sigma=.01)
                          for i, y in enumerate([4, 2, 1, .5, .25, .125])]),
        "moving_balance": dict(
            kind="moving_balance", dimension=1, time=[0, 1, 2],
            faces=[[0, 1, 2], [0, .75, 1.5], [0, .5, 1]],
            density=[[1, 1], [4/3, 4/3], [2, 2]],
            face_density=[[1, 1, 1], [4/3, 4/3, 4/3]],
            eulerian_flux=[[0, -.25, -.5], [0, -1/3, -2/3]], source=[[0, 0], [0, 0]]),
        "mission_replay": dict(
            kind="mission_replay", deadline=10, max_speed=1, detection_radius=2, action_radius=.25,
            reported_rate=.5, case_ids=["s1", "s2"],
            episodes=[dict(case_id=name, targets={"a": {"xy": [4, 0]}, "b": {"xy": [8, 0]}},
                           path=[[0, 0, 0], [9, 9, 0]],
                           events=[dict(target="a", observed_at=2, decided_at=3, acted_at=4),
                                   dict(target="b", observed_at=6, decided_at=7, acted_at=t)])
                      for name, t in (("s1", 8), ("s2", 9))]),
        "storage_dispatch": dict(
            kind="storage_dispatch", start_tick=23, expected_steps=2, step_hours=1,
            capacity=5, min_soc=0, initial_soc=2, terminal_soc=2, max_charge=2, max_discharge=2,
            eta_charge=.9, eta_discharge=.9, max_import=4, max_export=4,
            throughput_cost=.1, reported_cost=4.371,
            steps=[dict(tick=23, available_until=23, demand=2, generation=1, grid=2,
                        charge=1, discharge=0, soc_start=2, soc_end=2.9, buy=1, sell=.4),
                   dict(tick=24, available_until=24, demand=2.54, generation=1, grid=.73,
                        charge=0, discharge=.81, soc_start=2.9, soc_end=2, buy=3, sell=.4)]),
    }


def _num(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("每项须为有限数值。")
    return float(x)


def _numbers(row, n):
    if not isinstance(row, list) or len(row) != n:
        raise ValueError(f"需要长度为 {n} 的数组。")
    return [_num(v) for v in row]


def _positive(x):
    x = _num(x)
    if x <= 0:
        raise ValueError("精度、时长、速度、半径和效率必须为正。")
    return x


def _count(n, minimum=1):
    if type(n) is not int or n < minimum:
        raise ValueError(f"数量须为不小于 {minimum} 的整数。")
    return n


def _inverse(p, tol):
    """Weighted least squares on the ordered calibration prefix, independent holdout."""
    from .research import _expression, _value
    try:
        import numpy as np
        from scipy.optimize import least_squares
    except ImportError as exc:
        raise ValueError("参数反演需要本机安装 NumPy 和 SciPy。") from exc

    tree = _expression(p["formula"])
    initial = p["initial"]
    if not isinstance(initial, dict) or not 1 <= len(initial) <= 12 or set(initial) != set(p["bounds"]):
        raise ValueError("initial 和 bounds 须指定相同的 1–12 个参数。")
    names = sorted(initial)
    if not all(k.isidentifier() for k in names):
        raise ValueError("参数名应为公式中的变量名。")
    lo, hi = zip(*[_numbers(p["bounds"][name], 2) for name in names])
    x0 = [_num(initial[k]) for k in names]
    if any(not a < b or not a <= x <= b for x, a, b in zip(x0, lo, hi)):
        raise ValueError("参数须有非退化上下界且初值在范围内。")
    samples = p["observations"]
    count = _count(p["fit_count"], len(names)+1)
    if not isinstance(samples, list) or not count < len(samples) <= 10000:
        raise ValueError("校准观测应多于参数个数，另留独立验证数据。最多 10000 条。")
    points = []
    for row in samples:
        inputs = row["inputs"]
        if not isinstance(inputs, dict) or set(inputs).intersection(names):
            raise ValueError("观测输入不能覆盖待估参数。")
        points.append(({k:_num(v) for k,v in inputs.items()}, _num(row["y"]), _positive(row["sigma"])))
    limit = _num(p["max_holdout_rmse"])
    if limit < 0:
        raise ValueError("留出误差阈值不得为负。")

    from . import laboratory
    # Before the optimizer, try to refute injectivity on the whole polynomial
    # input domain. Non-polynomial laws are not evidence of uniqueness.
    inputs = sorted(points[0][0])
    if any(set(args) != set(inputs) for args, _, _ in points):
        raise ValueError("观测算子的自变量名须在所有观测上一致。")
    dimensioned = "units" in p or "output_unit" in p
    if dimensioned and not ("units" in p and "output_unit" in p):
        raise ValueError("物理量须同时给 units 和 output_unit。")
    parameters = {k: {"value":x, "bounds":[a,b]} for k,x,a,b in zip(names,x0,lo,hi)}
    try:
        structure = laboratory.function("identifiability.structural")(
            [{"formula":p["formula"],"unit":p.get("output_unit",{})}],
            inputs, parameters, units=p.get("units",{k:{} for k in names+inputs}),
            proposals=p.get("proposals",[]), measurements=p.get("measurements",[]))
        structure["unit_scope"] = "declared" if dimensioned else "not_supplied"
    except ValueError as exc:
        if dimensioned or p.get("measurements") or p.get("proposals"):
            raise
        structure = {"status":"not_established","reason":str(exc)}
    # Only calibration observations enter this preflight. Do not treat sigma as
    # a hard error budget, or adapt the model using final holdout responses.
    hard="calibration_tolerance" in p
    band=_num(p.get("calibration_tolerance",0))
    if band<0:
        raise ValueError("校准绝对容差不能为负。")
    try:
        screening=laboratory.function("range_bound.screen")(
            p["formula"],p["bounds"],[dict(inputs=a,y=y) for a,y,_ in points[:count]],
            band,str(p.get("output_unit","response")))
        screening.update(hard_limit=hard,scope="calibration_only")
    except ValueError as exc:
        screening=dict(status="not_available",reason=str(exc),hard_limit=hard,scope="calibration_only")
    if hard and screening["status"]=="refuted":
        return dict(ok=False,structural=structure,range_check=screening,
                    optimizer="not_started",calibration_count=count,
                    warnings=["给定参数范围无法满足校准硬容差。先复查单位、测量口径和模型结构。"],
                    scope="有理区间外包已排除达标可能性。留出响应未用于建模。")
    def residual(x, rows):
        params = dict(zip(names, map(float,x)))
        return np.array([(_value(tree, args | params)-y)/sigma for args, y, sigma in rows])

    # Evaluate a diagnostic fit even if there is an exact witness, so that
    # excellent predictions and a failed *parameter* claim remain distinguishable.
    detail = {}
    if structure["status"] != "structural_counterexample" and len(points)*len(names) <= 10000:
        detail = laboratory.function("identifiability.bounded_fit")(
            lambda params: [_value(tree, a | params) for a, _, _ in points[:count]],
            [y for _, y, _ in points[:count]], [s for _, _, s in points[:count]], parameters,
            starts=4, profile_points=5, max_evaluations=80,
        )
        if detail.get("estimate"):
            x0 = [detail["estimate"][name] for name in names]
    result = least_squares(residual, x0, bounds=(lo, hi), args=(points[:count],),
                           jac="3-point", max_nfev=300, x_scale="jac")
    # Scale by the allowed parameter span before computing the information spectrum.
    span = np.asarray(hi)-np.asarray(lo)
    scaled = result.jac * span
    if not np.all(np.isfinite(scaled)):
        raise ValueError("灵敏度估计非有限，请检查试验设计和数值尺度。")
    try:
        _, singular, vt = np.linalg.svd(scaled, full_matrices=False)
    except np.linalg.LinAlgError as exc:
        raise ValueError("灵敏度矩阵分解失败，请核对数值尺度。") from exc
    rank = int(np.sum(singular > singular[0]*1e-8))
    independent = rank == len(names)
    condition = _num(float(singular[0]/singular[-1])**2) if independent else None
    # Linearized marginal standard errors for supplied measurement noise.
    # A well-conditioned but uniformly insensitive experiment is still weak.
    standard_errors = {}
    weak_parameters = []
    if independent:
        normalized_sd = np.linalg.norm(vt.T / singular, axis=1)
        for k,sd,width in zip(names,normalized_sd,span):
            standard_errors[k] = _num(float(sd*width))
            if sd>=1:
                weak_parameters.append(k)
    errors = residual(result.x, points[count:]) * np.array([s for _,_,s in points[count:]])
    rmse = _num(float(np.sqrt(np.mean(errors**2))))
    estimates = {k:_num(float(v)) for k,v in zip(names,result.x)}
    warnings = []
    if structure["status"] == "structural_counterexample":
        warnings.append("存在完全等价的不同参数。仅可作示例预测，须合并参数或加入可区分的独立观测。")
    if detail.get("status") == "sample_resolution_insufficient":
        warnings.append("多起点或剖面似然揭示当前样本的区分能力不足。")
    if not detail and structure["status"] != "structural_counterexample":
        warnings.append("大规模剖面未运行。请在本地显式运行 bounded_fit 后再讨论参数区分度。")
    if not independent:
        warnings.append("局部灵敏度矩阵降秩，参数不可独立识别。改变工况或合并参数后重估。")
    elif condition > 1e8:
        warnings.append("缩放 Fisher 信息矩阵病态，检查参数相关性并补充观测。")
    if weak_parameters:
        warnings.append("部分参数的局部标准误不小于给定范围，当前测量噪声下缺乏区分能力。")
    calibration = {(frozenset(args.items()), y) for args,y,_ in points[:count]}
    if any((frozenset(args.items()), y) in calibration for args,y,_ in points[count:]):
        warnings.append("校准和留出集有完全相同的记录。需核对独立重复与样本重用。")
    if any(result.active_mask):
        warnings.append("估计抵达参数边界，需核对边界是否由外部证据约束。")
    calibration_pass=None
    if hard:
        calibration_pass=bool(all(abs(_value(tree,args|estimates)-y)<=band for args,y,_ in points[:count]))
        if not calibration_pass:
            warnings.append("当前估计超出校准硬容差。这不证明其余参数也不可能达标。")
    if screening["status"]=="refuted" and not hard:
        warnings.append("部分校准点无法精确通过。未设硬容差，请按噪声假设解释误差下界。")
    if rmse > limit:
        warnings.append("留出集误差超过预设上限，不能用校准误差代替预测能力。")
    if not result.success:
        warnings.append("在计算预算内未收敛。")
    parameter_ok = (structure["status"]!="structural_counterexample"
                    and detail.get("status")=="local_fit_only")
    return dict(ok=bool(result.success and independent and not weak_parameters and rmse<=limit and parameter_ok
                        and calibration_pass is not False),
                range_check=screening,calibration_meets_limit=calibration_pass,
                estimates=estimates, structural=structure, numerical=detail,
                predictions_meet_limit=bool(result.success and rmse<=limit),
                calibration_count=count, holdout_count=len(errors), holdout_rmse=rmse,
                worst_holdout_index=count+int(np.argmax(np.abs(errors))),
                reduced_chi_square=_num(float(2*result.cost/(count-len(names)))),
                sensitivity_rank=rank, scaled_fisher_condition=condition,
                local_standard_errors=standard_errors, weak_parameters=weak_parameters,
                warnings=warnings, scope="前 fit_count 条以独立误差标准差 sigma 加权。灵敏度按参数范围缩放，"
                "相对奇异值阈值 1e-8。局部满秩不能证明全局可辨识或方程真实。")


def _moving(p, tol):
    """Check ALE conservation of a cell-averaged volumetric density in 1D or radial cells."""
    d = _count(p["dimension"])
    if d > 3:
        raise ValueError("dimension 为平板、圆柱径向、球径向的 1、2、3。")
    n = _count(len(p["time"]), 2)
    time = _numbers(p["time"], n)
    m = _count(len(p["faces"][0]), 2)-1

    def matrix(name, rows, cols):
        if not isinstance(p[name],list) or len(p[name]) != rows:
            raise ValueError(f"{name} 需要 {rows} 行。")
        return [_numbers(row, cols) for row in p[name]]

    faces = matrix("faces", n, m+1)
    if any((d>1 and row[0]<0) or any(a>=b for a,b in zip(row,row[1:])) for row in faces):
        raise ValueError("单元面不得交叉或重合，径向坐标须非负。")
    volumes = [[_num(x**d/d) for x in row] for row in faces]
    density = matrix("density", n, m)
    mass = [[_num((b-a)*rho) for a,b,rho in zip(row,row[1:],r)] for row,r in zip(volumes,density)]
    flux = matrix("eulerian_flux", n-1, m+1)
    interface = matrix("face_density",n-1,m+1)
    source = matrix("source",n-1,m)
    worst = (0.,0,0)
    global_errors = []
    for i,(a,b) in enumerate(zip(time,time[1:])):
        dt = _positive(b-a)
        through = [_num(dt*q - c*(right-left)) for q,c,left,right in
                   zip(flux[i],interface[i],volumes[i],volumes[i+1])]
        residuals = [_num(mass[i+1][j]-mass[i][j]-through[j]+through[j+1]-source[i][j])
                     for j in range(m)]
        worst = max(worst, max((abs(x), i, j) for j,x in enumerate(residuals)))
        global_errors.append(_num(math.fsum(residuals)))
    drift = _num(math.fsum(global_errors))
    global_max = max(map(abs,global_errors))
    return dict(ok=max(worst[0],global_max,abs(drift))<=tol, max_cell_error=worst[0],
                worst_interval=worst[1], worst_cell=worst[2], max_interval_error=global_max, drift=drift,
                scope="体积坐标 x^dimension/dimension，按单位横截面或单位角度。density 是单位体积存量，"
                "eulerian_flux 为朝坐标正向、含面积的区间平均流率，face_density 为扫掠体积平均，"
                "source 为单元区间源项积分。另核对通量实现、干基换算和观测。")


def _mission(p, tol):
    """Replay piecewise-linear motion, directional detection and completed actions."""
    deadline = _positive(p["deadline"])
    speed = _positive(p["max_speed"])
    detect, act = _positive(p["detection_radius"]), _positive(p["action_radius"])
    cases = p["case_ids"]
    episodes = p["episodes"]
    if (not isinstance(cases,list) or not cases or any(not isinstance(k,str) or not k.strip() for k in cases)
            or len(set(cases)) != len(cases) or not isinstance(episodes,list)
            or len(episodes)!=len(cases) or {r["case_id"] for r in episodes}!=set(cases)):
        raise ValueError("场景清单须非空、无重复，与回放日志逐案对应。")
    failures, completed, violations, misses = [], [], [], []
    for row in episodes:
        case, targets = row["case_id"], row["targets"]
        if not isinstance(targets,dict) or not targets or not isinstance(row["events"],list):
            raise ValueError("每个场景需要非空目标表和事件日志。")
        coords = {k:_numbers(v["xy"], 2) for k,v in targets.items()}
        path = [_numbers(point, 3) for point in row["path"]]
        times = [q[0] for q in path]
        if len(path)<2 or times[0]!=0 or any(a>=b for a,b in zip(times,times[1:])):
            raise ValueError("轨迹按 [时间,x,y] 列出，从零严格递增。")
        if any(math.dist(a[1:],b[1:])>speed*(b[0]-a[0])+tol for a,b in zip(path,path[1:])):
            violations.append([case,"speed"])

        def position(t):
            i = min(bisect_right(times,t)-1,len(path)-2)
            ratio = (t-times[i])/(times[i+1]-times[i])
            return [a+(b-a)*ratio for a,b in zip(path[i][1:],path[i+1][1:])]

        done = {}
        for event in row["events"]:
            key = event["target"]
            x,y = coords[key]
            seen, decision, end = [_num(event[k]) for k in ("observed_at","decided_at","acted_at")]
            if not 0<=seen<=decision<=end<=times[-1]:
                violations.append([case,"event_time"])
                continue
            obs = position(seen)
            visible = math.dist(obs,(x,y))<=detect+tol
            target = targets[key]
            if "heading_deg" in target or "half_angle_deg" in target:
                half = _num(target["half_angle_deg"])
                if not 0<=half<=180:
                    raise ValueError("定向可见扇区半角应在 0 到 180 度之间。")
                bearing = math.degrees(math.atan2(obs[1]-y,obs[0]-x))
                angle = abs((bearing-_num(target["heading_deg"])+180)%360-180)
                visible &= angle <= half or obs==[x,y]
            if visible and math.dist(position(end),(x,y))<=act+tol and end<=deadline:
                done[key] = min(done.get(key,end),end)
        if len(done)==len(targets):
            completed.append(max(done.values()))
        else:
            failures.append(case)
            if len(misses)<10:
                misses.append(dict(case_id=case, unfinished=sorted(set(targets)-done.keys())[:10]))
    rate = len(completed)/len(cases)
    return dict(ok=not violations and abs(_num(p["reported_rate"])-rate)<=tol,
                n=len(cases), success_rate=rate, failures=failures, misses=misses, source="local",
                violations=violations[:10], slowest_success=max(completed,default=None),
                scope="按静态目标、匀速分段轨迹、观测扇区与执行距离核对截止前全目标完成率。"
                "未证明轨迹由在线策略生成，未包含隐含传感器协议，不能替代正式平台成绩。")


def _storage(p,tol):
    """Replay a given uniformly sampled storage schedule and external settlement."""
    start = p["start_tick"]
    n, dt = _count(p["expected_steps"]), _positive(p["step_hours"])
    if type(start) is not int or not isinstance(p["steps"],list) or len(p["steps"])!=n:
        raise ValueError("start_tick 须为整数，完整轨迹行数须等于 expected_steps。")
    low, cap, init, terminal, ch, dis, eta, out, buy, sell, wear = (
        _num(p[k]) for k in ("min_soc","capacity","initial_soc","terminal_soc","max_charge",
                             "max_discharge","eta_charge","eta_discharge","max_import","max_export",
                             "throughput_cost"))
    if not (0<=low<cap and low<=init<=cap and low<=terminal<=cap and 0<eta<=1 and 0<out<=1
            and min(ch,dis,buy,sell,wear)>=0):
        raise ValueError("储能上下界、端点、功率、效率或吞吐成本不符合物理范围。")
    state, previous = init, init
    errors = {}
    charges, ageing = [], []
    settlement = p.get("settlement","spot")
    if settlement not in ("spot","two_stage"):
        raise ValueError("settlement 应为 spot 或 two_stage。")

    def violation(name, amount):
        if _num(amount)>tol and amount>errors.get(name,{}).get("magnitude",0):
            errors[name] = dict(tick=tick,magnitude=amount)

    for i,row in enumerate(p["steps"]):
        tick = start+i
        if type(row["tick"]) is not int or row["tick"]!=tick:
            raise ValueError(f"时段 {tick} 缺失、重复或乱序。")
        demand, gen, grid, c, d, x0, x1, bid, ask = (
            _num(row[k]) for k in ("demand","generation","grid","charge","discharge",
                                   "soc_start","soc_end","buy","sell"))
        if _num(row["available_until"])>tick:
            errors.setdefault("future_input",dict(tick=tick))
        violation("negative_power", -min(demand,gen,c,d))
        violation("power_limit",max(c-ch,d-dis,grid-buy,-grid-sell))
        violation("simultaneous",min(c,d))
        violation("balance",abs(gen+grid+d-c-demand))
        violation("reset",abs(previous-x0))
        change = _num(dt*(eta*c-d/out))
        state = _num(state+change)
        violation("state_equation",max(abs(x1-x0-change),abs(x1-state)))
        violation("soc_limit",max(max(state,x1,x0)-cap,low-min(state,x1,x0)))
        previous = x1
        # Positive grid means imports. The remainder is settled at buy/sell tariffs.
        committed, contract = 0.,0.
        if settlement=="two_stage":
            committed = _num(row["commitment"])
            contract = committed*_num(row["contract_price"])
            if not _num(row["commitment_available_until"])<=_num(row["committed_at"])<=tick:
                errors.setdefault("future_commitment",dict(tick=tick))
        elif set(row).intersection(("commitment","contract_price","committed_at","commitment_available_until")):
            raise ValueError("提供了合同电量，须选择 two_stage 并登记对应时间与价格。")
        deviation = grid-committed
        cost = _num(dt*(contract + deviation*(bid if deviation>=0 else ask)))
        loss = _num(dt*wear*(c+d))
        charges.append(cost)
        ageing.append(loss)
        if "cost" in row:
            violation("step_cost",abs(_num(row["cost"])-cost-loss))
    violation("terminal_soc",max(abs(state-terminal),abs(previous-terminal)))
    total = _num(math.fsum(charges)+math.fsum(ageing))
    violation("reported_cost",abs(_num(p["reported_cost"])-total))
    return dict(ok=not errors, violations=errors, n=n, start_tick=start,end_tick=start+n-1,
                final_soc=state, total_cost=total, external_cost=math.fsum(charges), throughput_cost=math.fsum(ageing),
                scope="等长时段，功率乘 step_hours 得能量。正向购电，负向售电，双阶段模式按合同与偏差结算。"
                "只复算指定时域的执行轨迹和费用，另核对原始计量、信息来源、合约规则和最优性。")


def _dispatch(p, tol):
    if "scenarios" not in p:
        return _storage(p, tol)
    scenarios = p["scenarios"]
    if "steps" in p or "reported_cost" in p or not isinstance(scenarios, dict) or len(scenarios)<2:
        raise ValueError("联合回放需要至少两个场景，steps 和 reported_cost 分别填写在每个场景内。")
    alpha = _num(p["alpha"])
    if not 0 < alpha < 1:
        raise ValueError("尾部成本的置信水平 alpha 应位于 (0,1)。")

    # Intern observation prefixes. Distinct earlier information cannot be erased by
    # identical observations later. The policy is deterministic given the prefix.
    nodes, actions, costs, invalid = {}, {}, {}, {}
    observation_keys, signing_schedule = {}, {}
    first_conflict = None
    conflict_count = 0
    for name, case in scenarios.items():
        if not isinstance(name, str) or not name.strip() or set(case) != {"steps","reported_cost"}:
            raise ValueError("每条场景轨迹填写 steps 与 reported_cost，物理约束使用同一组设置。")
        actual = _storage(dict(p,**case),tol)
        costs[name] = actual["total_cost"]
        if not actual["ok"] and len(invalid)<10:
            invalid[name] = actual["violations"]
        prefix = [0]
        for row in case["steps"]:
            tick = row["tick"]
            observable = row["information"]
            if not isinstance(observable,dict) or not observable:
                raise ValueError("逐步登记真实可用观测 information，各变量为 [数值,发布时间]。")
            if observation_keys.setdefault(tick,set(observable)) != set(observable):
                raise ValueError(f"时段 {tick} 的各场景须使用同一组观测变量。")
            current = []
            for key,pair in sorted(observable.items()):
                value, release = _numbers(pair,2)
                if release>row["available_until"]:
                    raise ValueError(f"{name} 第 {tick} 步 {key} 实际发布迟于申报信息截止时间。")
                current.append((key,value,release))
            node = nodes.setdefault((prefix[-1], tuple(current)),len(nodes)+1)
            prefix.append(node)
            controls = [(node, "charge"),(node, "discharge")]
            if p.get("settlement")=="two_stage":
                # A day-ahead decision must only use the prefix that existed at commitment.
                if signing_schedule.setdefault(tick,row["committed_at"]) != row["committed_at"]:
                    raise ValueError(f"时段 {tick} 的承诺时点在不同场景间不一致。")
                index = max(0,math.floor(row["committed_at"])-p["start_tick"]+1)
                controls.append((prefix[min(index, len(prefix)-1)],"commitment"))
            for group, field in controls:
                reference, value = actions.setdefault((tick,group,field), (name,row[field]))
                if abs(value-row[field])>tol:
                    conflict_count += 1
                    if first_conflict is None:
                        first_conflict = dict(tick=tick, control=field, cases=[reference,name],
                                              values=[value,row[field]])
    # Exact empirical upper-tail mean with fractional weight at the quantile atom.
    ordered = sorted(costs.values(), reverse=True)
    mass = (1-alpha)*len(ordered)
    whole = int(mass)
    atom = (mass-whole)*ordered[whole] if whole<len(ordered) else 0
    tail = _num((math.fsum(ordered[:whole])+atom)/mass)
    return dict(ok=not invalid and not conflict_count, invalid_cases=invalid,
                nonanticipativity_conflicts=conflict_count, first_conflict=first_conflict,
                scenario_count=len(costs), mean_cost=_num(math.fsum(ordered)/len(ordered)),
                worst_case=max(costs,key=costs.get), worst_cost=ordered[0], alpha=alpha, empirical_cvar=tail,
                scope="各场景等权，按逐时刻已发布的完整信息前缀核对确定性控制，合同按承诺时的信息核对。"
                "不通过的轨迹只供排错。另核实信息内容及抽样代表性，不代表概率分布已知。")


_CHECKS = {"inverse_fit": _inverse, "moving_balance": _moving,
           "mission_replay": _mission, "storage_dispatch": _dispatch}
KINDS = tuple(_CHECKS)


def check(p):
    tol = _num(p.get("atol",1e-7))
    if not 0 <= tol <= .01:
        raise ValueError("atol 应在 0 和 0.01 之间。")
    return dict(kind=p["kind"], **_CHECKS[p["kind"]](p,tol))
