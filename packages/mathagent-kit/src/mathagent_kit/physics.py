"""Independent transient replay for a linear lumped thermal network."""
from __future__ import annotations

import math


def example():
    # Synthetic two-node case, mean and half-difference have decay rates 1 and 3.
    return dict(kind="physical_replay", capacity_J_K=[1, 1], links_W_K=[[0, 1, 1]],
                boundary_W_K=[1, 1], time_s=[0, 1, 3], initial_K=[302, 300],
                ambient_K=[[300, 300], [305, 305]], power_W=[[2, 0], [0, 3]],
                reported_K=[[302, 300], [301.3665247122452, 300.6334752877548],
                            [305.25780384221525, 306.25350804218203]],
                max_temperature_error_K=1e-6, max_energy_error_J=1e-5,
                holdout=[{"step": 1, "node": 0, "observed_K": 301.4},
                         {"step": 2, "node": 1, "observed_K": 306.3}],
                max_holdout_rmse_K=.1)


def guide():
    return {
        "example": example(),
        "guide": [
            "用于固定热容、线性热导的多节点瞬态模型。每个节点满足 Cᵢ dTᵢ/dt = "
            "Σ Gᵢⱼ(Tⱼ−Tᵢ) + Hᵢ(T环境ᵢ−Tᵢ) + Pᵢ。不可直接外推到相变、辐射或移动边界。",
            "capacity_J_K 和 boundary_W_K 按节点列热容 C 与外界热导 H。"
            "links_W_K 每条为 [i,j,G]，节点从 0 起，无向边只填一次。"
            "initial_K 单独给出初温，reported_K 每个时刻一行，含初始行。",
            "time_s 严格递增。ambient_K 与 power_W 每个时间区间一行，按节点给出分段常值环境温度和净热源功率。"
            "温度用开尔文，移除的热量用负功率。支持 2 至 64 个节点，最多 4096 个区间。",
            "使用 NumPy 作对称特征分解，独立计算连续时间解和热流积分。"
            "事先按测量精度和离散误差确定温度、能量阈值，逐节点、逐段全局和全程净能量均须通过。",
            "有未用于校准的观测时，一并给出 holdout 及 max_holdout_rmse_K。"
            "step 是 time_s 的下标，初始时刻不可作验证。没有观测时省略两项，仅作数值核验。"
            "示例为合成数据。正式证据还需绑定原始边界、参数与独立观测文件。",
        ],
    }


def _number(v):
    if type(v) not in (int, float) or not -1e50 <= v <= 1e50:
        raise ValueError("须提供有限数值。数值量级过大时请检查单位。")
    return float(v)


def _positive(v):
    x = _number(v)
    if x <= 0:
        raise ValueError("热容、热导边权和误差上限须为正。")
    return x


def _vector(values, n, nonnegative=False):
    if type(values) is not list or len(values) != n:
        raise ValueError(f"预期 {n} 个按序对齐的数值。")
    row = [_number(v) for v in values]
    if nonnegative and min(row) < 0:
        raise ValueError("绝对温度和外界热导不得为负。")
    return row


def _index(i, n):
    if type(i) is not int or not 0 <= i < n:
        raise ValueError("节点或时刻下标超出范围。")
    return i


def _laplacian(np, n, links):
    if type(links) is not list or not 1 <= len(links) <= n*(n-1)//2:
        raise ValueError("至少指定一条传热边，各无向边仅登记一次。")
    matrix = np.zeros((n, n))
    for edge in links:
        if type(edge) is not list or len(edge) != 3:
            raise ValueError("热导边格式为 [i,j,G]。")
        i, j = _index(edge[0], n), _index(edge[1], n)
        if i == j or matrix[i, j]:
            raise ValueError("传热边不能自连或重复。")
        g = _positive(edge[2])
        matrix[i, i] += g
        matrix[j, j] += g
        matrix[i, j] = matrix[j, i] = -g
    return matrix


def _replay(np, times, initial, capacity, laplace, h, ambient, power):
    # With z = sqrt(C) T, the homogeneous operator becomes symmetric. Each mode
    # satisfies z'' = -lambda z' within one forcing interval. Integrate z' once
    # for the endpoint and twice for the temperature integral used in heat flux.
    root = np.sqrt(capacity)
    operator = (laplace + np.diag(h)) / np.outer(root, root)
    rates, vectors = np.linalg.eigh(operator)
    if (not np.isfinite(rates).all() or not np.isfinite(vectors).all()
            or np.max(abs(rates))*(times[-1]-times[0])*np.finfo(float).eps > 1e-6):
        raise ValueError("时间跨度与最快热模态相差过大，双精度复算不可靠。请分段或重新缩放。")
    rates = np.maximum(rates, 0.)  # Conductance Laplacian is positive semidefinite.
    computed = np.empty((len(times), len(root)))
    computed[0] = initial
    boundary = np.empty_like(power)
    internal = np.empty_like(power)
    for k, dt in enumerate(np.diff(times)):
        start = computed[k]
        forcing = power[k] + h*(ambient[k]-start) - laplace @ start
        speed = vectors.T @ (forcing / root)
        u = rates*dt
        first = np.divide(-np.expm1(-u), u, out=np.ones_like(u), where=u > 0)
        # Both kernels have removable singularities at zero, including the
        # uniform mode of an insulated network. Avoid cancellation near zero.
        small = u < 1e-3
        second = np.divide(1-first, u, out=np.empty_like(u), where=~small)
        v = u[small]
        second[small] = .5-v/6+v*v/24-v**3/120+v**4/720
        computed[k+1] = start + dt*(vectors @ (speed*first))/root
        average = start + dt*(vectors @ (speed*second))/root
        boundary[k] = dt*h*(ambient[k]-average)
        internal[k] = -dt*(laplace @ average)
    if any(not np.isfinite(a).all() for a in (computed, boundary, internal)):
        raise ValueError("独立复算出现非有限值，请检查尺度与边界条件。")
    return computed, boundary, internal


def _validation(p, reported, replay):
    if "holdout" not in p and "max_holdout_rmse_K" not in p:
        return dict(status="not_supplied", count=0)
    samples = p.get("holdout")
    if type(samples) is not list or not 1 <= len(samples) <= 10000 or "max_holdout_rmse_K" not in p:
        raise ValueError("请同时提供 1 至 10000 条留出观测与 max_holdout_rmse_K。")
    limit = _positive(p["max_holdout_rmse_K"])
    seen, errors, replay_errors = set(), [], []
    for row in samples:
        if type(row) is not dict or set(row) != {"step", "node", "observed_K"}:
            raise ValueError("每条留出观测须给 step、node 和 observed_K。")
        k, i = _index(row["step"], len(reported)), _index(row["node"], reported.shape[1])
        obs = _number(row["observed_K"])
        if (k, i) in seen or k == 0 or obs < 0:
            raise ValueError("留出观测不可重复、使用初始值或违反绝对温标。")
        seen.add((k, i))
        errors.append(float(reported[k, i])-obs)
        replay_errors.append(float(replay[k, i])-obs)
    rmse = math.hypot(*errors)/math.sqrt(len(samples))
    independent = math.hypot(*replay_errors)/math.sqrt(len(samples))
    return dict(status="passed" if max(rmse, independent) <= limit else "failed", count=len(samples),
                reported_rmse_K=rmse, replay_rmse_K=independent, max_holdout_rmse_K=limit)


def _check(p, np):
    required = {"kind", "time_s", "initial_K", "capacity_J_K", "boundary_W_K", "links_W_K",
                "ambient_K", "power_W", "reported_K", "max_temperature_error_K", "max_energy_error_J"}
    if type(p) is not dict or p.get("kind") != "physical_replay":
        raise ValueError("请指定 kind=physical_replay。")
    if required - p.keys() or p.keys() - required - {"holdout", "max_holdout_rmse_K"}:
        raise ValueError("请核对传热核验字段。必填项为 " + ", ".join(sorted(required)))
    if type(p["capacity_J_K"]) is not list or not 2 <= len(p["capacity_J_K"]) <= 64:
        raise ValueError("请指定 2 至 64 个节点的热容。")
    if type(p["time_s"]) is not list or not 2 <= len(p["time_s"]) <= 4097:
        raise ValueError("请指定 1 至 4096 个时间区间。")
    n, m = len(p["capacity_J_K"]), len(p["time_s"])
    times = np.array(_vector(p["time_s"], m))
    if np.any(np.diff(times) <= 0):
        raise ValueError("时刻须严格递增。")
    capacity = np.array([_positive(v) for v in p["capacity_J_K"]])
    initial = np.array(_vector(p["initial_K"], n, True))
    h = np.array(_vector(p["boundary_W_K"], n, True))
    laplace = _laplacian(np, n, p["links_W_K"])
    t_limit, e_limit = _positive(p["max_temperature_error_K"]), _positive(p["max_energy_error_J"])

    def matrix(key, rows):
        a = p[key]
        if type(a) is not list or len(a) != rows:
            raise ValueError(f"{key} 需要 {rows} 行。")
        return np.array([_vector(row, n, key != "power_W") for row in a])

    ambient = matrix("ambient_K", m-1)
    power = matrix("power_W", m-1)
    reported = matrix("reported_K", m)
    replay, boundary, internal = _replay(np, times, initial, capacity, laplace, h, ambient, power)
    temp_error = np.abs(reported - replay)
    t_step, t_node = map(int, np.unravel_index(temp_error.argmax(), temp_error.shape))
    source = np.diff(times)[:, None] * power
    net = np.diff(reported, axis=0)*capacity - source - boundary
    local = np.abs(net - internal)
    e_step, e_node = map(int, np.unravel_index(local.argmax(), local.shape))
    global_step = np.abs(net.sum(axis=1))
    total = float((reported[-1]-initial) @ capacity - (source+boundary).sum())
    energy = max(float(local.max()), float(global_step.max()), abs(total))
    if not all(math.isfinite(float(x)) for x in (temp_error.max(), local.max(), global_step.max(), total)):
        raise ValueError("能量或温度残差出现非有限值。")
    holdout = _validation(p, reported, replay)
    issues = []
    if replay.min() < 0:
        issues.append("独立解在采样时刻出现负绝对温度，须检查热源和物理适用区间。")
    if temp_error.max() > t_limit:
        issues.append("提交温度与独立连续时间解的差异超过阈值。")
    if energy > e_limit:
        issues.append("逐节点、逐时间段或全程能量残差超过阈值。")
    if holdout["status"] == "failed":
        issues.append("留出观测误差超限。须重新审查边界、热容、热导及模型假设。")
    return dict(kind="physical_replay", ok=not issues, status="failed" if issues else "passed",
                issues=issues, nodes=n, intervals=m-1, holdout=holdout,
                max_temperature_error_K=float(temp_error.max()), temperature_limit_K=t_limit,
                worst_temperature=dict(step=t_step, node=t_node, reported_K=float(reported[t_step, t_node]),
                                       replay_K=float(replay[t_step, t_node])),
                max_node_residual_J=float(local.max()), worst_energy=dict(interval=e_step, node=e_node),
                max_global_residual_J=float(global_step.max()), net_residual_J=total, energy_limit_J=e_limit,
                source_J=float(source.sum()), boundary_J=float(boundary.sum()),
                warnings=[] if holdout["count"] else ["未提供留出观测。仅完成数值核对，不能宣称实测验证。"],
                scope="固定热容与热导、分段常值热源和环境温度。温度只核对给定时刻，热流按独立解积分。"
                      "未核实参数来源、观测真伪、留出独立性或线性假设。")


def check(p):
    try:
        import numpy as np
    except ImportError as exc:
        raise ValueError("多节点传热独立核验需要 NumPy。") from exc
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            return _check(p, np)
    except (FloatingPointError, OverflowError, np.linalg.LinAlgError) as exc:
        raise ValueError("传热系统数值尺度不可靠，无法独立求解。") from exc
