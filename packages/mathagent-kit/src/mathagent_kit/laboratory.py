"""Closed set of offline, JSON-only numerical challenges.

A successful computation is not a verified paper statement. Verification
requires comparing an explicit, bounded claim with freshly recomputed data.
No project modules, function names or source strings are evaluated.
"""
from __future__ import annotations

from functools import lru_cache
import importlib.util
import inspect
import json

from . import paths

# Qualified names also describe directly importable helpers in a new workspace.
FUNCTIONS = {
    "mechanism_trial.signal_id": "在不读留出真值的情况下封存机理新增信息向量及其样本顺序。",
    "mechanism_trial.calibrate": "在已冻结的父模型预测上，按开发段增量和有效秩估计嵌套项系数。",
    "mechanism_trial.predict": "按已冻结的系数计算指定强度的新响应。",
    "mechanism_trial.assignments": "按组别和预定种子给出无重复的非恒等置换索引。",
    "mechanism_trial.replay": "固定父模型，独立复算退化极限与新增信号的组内打乱。",
    "policy_panel.group_time": "分批实施的组期双差，风险集、预期窗口及构成固定的事件比较",
    "estimation_templates.vector_lags": "T2 已发布等距序列 VAR(p)，伴随谱半径和独立递推。",
    "estimation_templates.saturation": "T2 已知上界范围的累计 Logistic，多起点核查拐点与局部雅可比。",
    "estimation_templates.stack": "T2 按历史发布时刻构建非负组合权重，单纯形间隙和等权参照。",
    "estimation_templates.two_way": "T2 双向固定效应斜率，哑变量与组内投影复核。",
    "estimation_templates.quantile": "T2 条件分位数线性回归，非对称损失对偶核验。",
    "estimation_templates.survival": "T2 右删失乘积极限估计。事件、删失同刻先核风险集。",
    "estimation_templates.geographic": "T2 投影坐标固定带宽局部回归，未获支撑处留空。",
    "estimation_templates.partition": "T2 K 均值、有限高斯混合和密度聚类，同一删组后重定标复算，呈现噪声和稳定性。",
    "estimation_templates.rarity": "T2 固定参照孤立森林，多随机种子筛查，禁止自动删点。",
    "planning_templates.constrained": "T2 SciPy SLSQP。逐起点检查原始等式和单边约束，局部解不替代全局界。",
    "planning_templates.tour": "T2 NetworkX 对称旅行商。完整距离表、同起点模拟退火、贪心和小例枚举。",
    "planning_templates.p_median": "T2 SciPy 无容量 p 中位。回算服务距离，保留客户可选择的并列设施。",
    "planning_templates.job_shop": "T2 OR-Tools 固定路线工序，逐机器回放占用，比较负载与最长作业下界。",
    "finite_decisions.backward": "有限期全可观测决策，保留并列动作，正向占用分布与逆推价值精确核对。",
    "finite_decisions.simultaneous": "双人同时行动，列出全部纯均衡与二乘二博弈的混合均衡见证。",
    "finite_decisions.commitment": "有限先后行动，计算跟随者并列时的乐观与悲观两种解。",
    "finite_decisions.shares": "精确边际贡献分摊，按收益和成本分别检验是否有联盟愿意脱离。",
    "allocation.budgeted": "预算鲁棒线性或整数规划。对各行以对偶扩展约束保护，再直接排序构造最坏扰动。",
    "allocation.recourse": "两阶段线性或整数规划。第一阶段共享决策，情景揭晓后补救，逐情景复核。",
    "allocation.joint_chance": "有限情景联合机会约束。由变量盒推算逐行 M，以实际违约情景并集核对精确概率。",
    "allocation.tail_plan": "上尾损失 CVaR 的线性化与分数质量回代，报告损失分布和并列风险情景。",
    "frontier.preference_intervals": "求全体线性权重的最优区间、临界并列与任何加权都选不到的非劣解。",
    "linear_proofs.priorities": "序贯目标规划。硬限制、不同优先级与原单位偏差分开复核，连续 LP 证书或整数求解状态，求最优面上各变量范围。",
    "statistics_lab.rolling_regression": "含外因的逐期回归，显式时点、冻结模型、基线与重启失败账。可选 RBF 核岭、神经网络、SVR、森林、KNN 和线性模型。",
    "finite_chain.analyse": "有限齐次马尔可夫链。分轨迹计数，精确核对周期、吸收权、初始分布是否有极限及时间平均。",
    "decision_analysis.prototypes": "按预设同一量尺和参照点分级，拒绝随样本单独归一。比较加权绝对与平方损失，精确检查测量误差盒内最坏反例。",
    "decision_analysis.rating_tree": "分层汇总归一票份额或非互斥隶属度，按声明合成，逐层核总量、并列等级与同源。",
    "eval_weights.dea_ccr_efficiency": "投入导向 CCR/BCC，径向分数、可改进松弛和原对偶残差分开。",
    "graph_spatial.network_centrality_summary": "分开边的长度与强度，指向被引用方，悬挂点均匀分流，检查 PageRank 残差。",
    "comparison.field_loss": "非等面积物理场对拍，分开域外与未知，追踪局部超限、连通片、误差抵消和振荡。",
    "block_design.audit": "独立核验每组配额、重复组、共现对、重复三元组、边际恒等式与凸计数下界。",
    "block_design.design": "为重复试验和人员配组构造配额区组，尝试循环轨道、完美匹配和直接求解，返回可独立回代的见证。",
    "multivariate.latent_response": "多响应回归，同折比较均值、OLS、PCR、PLS2 与 SIMPLS。固定总量看替代效应，时间数据按标签发布顺序回测。",
    "multivariate.components": "区分累计方差、各变量保留比例、方向锚点和重根，支持正交旋转并检验重构。",
    "multivariate.pcr": "固定维数主成分回归、OLS 和均值在相同独立单元比较，逐折重估坐标。分列拟合误差、残差尺度和留一误差。",
    "multivariate.scaling": "经典多维标度，保留零距离和负谱，量化截断误差、最大失真对与最近邻变化。",
    "multivariate.correspondence": "频数或非负质量表的对应分析，复核独立期望、相对偏离及二维图反向单元，禁止从行列点相近推断关联。",
    "multivariate.test_table": "根据统计量、自由度和尾向复算 p 值与临界值，对照论文表格并识别误列和零值。",
    "multivariate.canonical": "按实体对齐两组变量，联合白化求典型相关。分开组内解释与冗余，检查逐个删点、独立留出及全局置换。",
    "margin.bracket": "区分线性、二次与混合松弛罚。原对偶分别构造训练目标上下界，既可处理没有自由支持向量的情形，也可交由有理数证书独立核实。",
    "interpolation_lab.compare": "比较分段线性、保形、自然、非扭结和四点端斜率样条，核对完整支撑、连续极值、越界、积分与内点留一。",
    "interpolation_lab.scattered": "同连通平面区域的散点三角插值，标注原点、支撑权重、跨距过大和凸包外。",
    "range_bound.screen": "拟合前逐行包围所有参数可能的输出，求误差下界。分母、对数等不安全时保留未决。",
    "convex_flow.minimize": "带最小订单、启用费和递增边际成本的整数网络流，完整核对每种开关组合。",
    "convex_flow.check": "不用求解器，逐组合核对不可行割或残量价格与流量证明。",
    "project_network.schedule": "给定先后关系的工期、总时差、自由时差、全部关键路径条数、必经工序。",
    "project_network.crash": "无资源冲突、线性压缩费用的最小赶工成本，给出整数工序方案与匹配下界。",
    "project_network.check_crash": "以工期约束和路径价格流独立核对赶工下界与可行计划。",
    "project_network.scenarios": "在相同联合情景比较固定关键路径与每次重算，报告超期漏判、切换和分位数。",
    "discrete_risk.additive_tail": "精确卷积累加达标事件，区分单一路径和尾概率，比较独立、共同冲击、依赖未知时的外界。",
    "linear_proofs.recover": "从连续线性规划寻回有理原对偶证书、不可行乘子或无界射线，找不到时保留未决。",
    "network_lab.paths": "保留孤立点，区分可达点对和原始总体，Dijkstra 或 Bellman-Ford 与 Floyd 交叉复算。",
    "network_lab.forest": "最小生成森林与换边最优性检查。分开报告失联、等价最优和唯一性。",
    "network_lab.flow": "最大流割证书及指定流量的最小费用，核对节点平衡与残量网络。",
    "network_lab.check_flow": "独立回代每条弧的容量、费用、节点净流量和可改进负费用环。",
    "network_lab.communities": "按连接强度多次运行 Louvain，复算加权模块度，保留不同分区。",
    "network_lab.resilience": "原始节点对为分母，等冲击量随机与定向失效，按路径负载重分配模拟同步级联。",
    "allocation.audit_linear": "按交付数值的十进制原文核对原单位约束、整数性、边界和目标。",
    "allocation.linear": "HiGHS 线性及混合整数规划，分开报告限时、最优间隙和实际可行性。",
    "allocation.staff_shifts": "按资格、跨日时钟、最短休息、最小与最大工时求解固定班次排班。",
    "allocation.check_shifts": "独立核对岗位覆盖、个人工时、休息时间与实际成本。",
    "allocation.euclidean_routes": "按车辆数优先、距离次序，用有理平方根双向夹逼核对时间窗与里程有效位数。",
    "allocation.vrptw": "单仓异构车辆路径，分别约束服务开始、载重与回库，路程成本与耗时分开。",
    "allocation.check_routes": "逐站复算到达、等待、服务、余量、回库和成本，核对漏访与重访。",
    "frontier.pareto": "给定可行点与固定参照，核对混合方向双目标非支配集、并列和超体积。",
    "frontier.enumerate_program": "穷举小型双目标整数规划，保留相同结果的决策重数。",
    "frontier.epsilon_program": "分两次字典序优化并收紧整数 ε，未搜尽时禁止宣称前沿完整。",
    "frontier.nsga2": "PyMOO 双目标整数或连续有约束 NSGA-II，逐代保存累计超体积。",
    "frontier.compare_program": "多个随机种子和完整枚举逐一对照，记录漏点、被支配点和超体积差。",
    "recurrence.affine": "线性差分的固定点类型、单位模态、数值谱半径和瞬态放大。",
    "recurrence.saturating_feedback": "非负线性转移叠加饱和反馈。分零与非零分支，区分传播矩阵和雅可比，复步核对。",
    "evolution.turning_points": "光滑初值问题搜索导数换号，纳入端点、周期证据，另一积分器缩步核对。",
    "evolution.boundary_trials": "两点边值与未知参数，多组初猜比较，在独立网格核查微分残差与边界。",
    "evolution.ode": "改进 Euler、RK4、Radau 与 BDF。按真实时刻观测，保留内部步长，另核非负和不变量。",
    "evolution.linear_ode": "与独立增广矩阵指数对拍，指出显式积分在衰减模态上的数值放大。",
    "evolution.bisect_grid": "如实拆分每个区间，保留输入切换点、不等步长和短尾段。",
    "evolution.refinement": "实际网格嵌套、渐近阶、Richardson 外推、交付表读回与有效位风险。",
    "transport.diffusion": "1D/2D 非线性多场扩散反应，差分或有限体积，移动材料域，三种边界与局部整体平衡。",
    "transport.heat_mode": "以解析特征模态核对离散传递算子、实际终点及误差。",
    "transport.wave": "均匀弦的二阶起步和蛙跳格式。核查 CFL 及半步能量。",
    "transport.advection_gain": "按实际空间格式计算周期二维常系数对流的模态放大因子，反驳误用的稳定性条件。",
    "comparison.constraints": "从每个场景的原单位两侧量复算约束、容差和最坏场景，支持逻辑与或组合。",
    "comparison.statistic_range": "按定义检查统计量的可行区间，区分百分数、原始量与缩放量。",
    "comparison.contrast": "分开复算多因素总差与单因素对照，核查分母、定义、起止事件、变化与控制项。",
    "comparison.field_event": "逐空间位置求不等步长分段交集，分开非严格首次接触、严格下确界、实际报告和误差余量。",
    "statistics_lab.group_means": "按预先指定的主分析并列经典与 Welch 的组间总体检验，检查结论对方差假设是否敏感。",
    "statistics_lab.linear_intervals": "同一查询给出平均响应和个体预测的两种区间，核对对象及设计凸包外推。",
    "statistics_lab.factorial": "完整平衡交叉试验，显式选择独立重复、完全区组或无重复，核对交互与误差自由度。",
    "statistics_lab.gaussian_check": "正态拟合诊断，重估样本参数、模拟读数舍入、考虑经验分布两侧跳差。",
    "resampling.empirical": "按独立实测单元计算重抽样分位数。小样本枚举、中位数精确计数、模拟尾部精度。",
    "forecast_suite.gm11_forecast": "正值等时距灰色预测，后验差比只诊断样本内残差，预测值不计为实测样本。",
    "statistics_lab.quality_profile": "核对记录单元、来源时间、缺失、重复、标签副本与跨集污染。",
    "statistics_lab.regression_review": "逐点留一、杠杆值、VIF、HC3、残差、稳健回归及同一外部验证集的配对比较。",
    "statistics_lab.binary_score": "核对分类阈值、双向错误代价、平均精确率、概率校准与混淆矩阵方向。",
    "statistics_lab.binary_challenge": "逻辑回归、朴素贝叶斯、判别分析、近邻、随机森林、线性与径向基核支持向量机。开发集内按实体分层、内折概率校准和外折代价选阈值，独立留出只报告冻结方案。",
    "forecast_lab.diagnostics": "按已发布窗口做单位根/平稳性检验、ACF/PACF、分解与变点筛查。",
    "forecast_lab.order_grid": "列出非季节和季节阶数的全部笛卡尔积。",
    "forecast_lab.trend_baselines": "按事先确定的跨度列出漂移、末次增量和窗口中位增量外推，需确认物理上允许延续趋势。",
    "forecast_lab.rolling_search": "滚动比较趋势基线、滞后乘积递推、ARIMA/SARIMA、ETS、GARCH、状态空间和两个朴素基线。记录失败与全任务误差。",
    "forecast_lab.support_audit": "按先验物理上下界定位越界的点预测、区间端点和空交集，不静默截断。",
    "forecast_lab.score_trials": "从搜索台账重建共同窗口、全任务及分步误差，核对缺项和信息准则。",
    "forecast_lab.challenge": "开发段按预先选择的损失挑选规格，随后冻结规格进入独立尾段滚动检验。",
    "observation_graph.snapshot": "按预测时刻选择已发布的记录版本，并检查变换、先验边界和权重依赖。",
    "observation_graph.guarded_join": "复制右表记录挑战合表，核对单位、匹配、拆分份额与质量。",
    "observation_graph.difference": "在原始时刻上差分，保留缺失、结构不存在和模型补值的依赖。",
    "observation_graph.integrate": "按实际采样时刻积分，拒绝拼接时钟、越界和静默跨缺口。",
    "identifiability.structural": "检查量纲与物理界限，找给出相同输入输出的不同参数和新观测。",
    "identifiability.bounded_fit": "有界多起点、数据灵敏度和剖面似然。预测器由题意给出。",
    "decision_analysis.evaluate": "原表、指标定义、权重依据与稿件数字，逐列计算保持首名的区间。",
}

OPERATORS = {
    "cohort_controls": "policy_panel.group_time",
    "policy_replay": "finite_decisions.backward",
    "nash_response": "finite_decisions.simultaneous",
    "follower_ties": "finite_decisions.commitment",
    "coalition_split": "finite_decisions.shares",
    "weight_switch":"frontier.preference_intervals",
    "goal_program":"linear_proofs.priorities",
    "conditional_forecast": "statistics_lab.rolling_regression",
    "state_transition": "finite_chain.analyse",
    "prototype_grade": "decision_analysis.prototypes",
    "stationary_rank": "graph_spatial.network_centrality_summary",
    "frontier_efficiency": "eval_weights.dea_ccr_efficiency",
    "grade_aggregation": "decision_analysis.rating_tree",
    "field_accuracy": "comparison.field_loss",
    "incidence_balance": "block_design.audit",
    "block_prediction": "multivariate.latent_response",
    "ordination": "multivariate.components",
    "latent_regression": "multivariate.pcr",
    "distance_map": "multivariate.scaling",
    "table_geometry": "multivariate.correspondence",
    "reference_test": "multivariate.test_table",
    "two_blocks": "multivariate.canonical",
    "margin_bracket": "margin.bracket",
    "interpolant_audit": "interpolation_lab.compare",
    "planar_support": "interpolation_lab.scattered",
    "response_range": "range_bound.screen",
    "convex_flow": "convex_flow.minimize",
    "activity_schedule": "project_network.schedule",
    "crash_cost": "project_network.crash",
    "path_switch": "project_network.scenarios",
    "event_tail": "discrete_risk.additive_tail",
    "lp_certificate": "linear_proofs.recover",
    "network_paths": "network_lab.paths",
    "network_flow": "network_lab.flow",
    "spanning_forest": "network_lab.forest",
    "linear_feasibility": "allocation.audit_linear",
    "shift_roster": "allocation.check_shifts",
    "route_audit": "allocation.check_routes",
    "pareto_reference": "frontier.enumerate_program",
    "pareto_set": "frontier.pareto",
    "discrete_response": "recurrence.affine",
    "saturation_state": "recurrence.saturating_feedback",
    "linear_response": "evolution.linear_ode",
    "grid_accuracy": "evolution.refinement",
    "heat_equation": "transport.heat_mode",
    "scenario_constraints": "comparison.constraints",
    "controlled_contrast": "comparison.contrast",
    "passage": "comparison.field_event",
    "variance_assumption": "statistics_lab.group_means",
    "response_intervals": "statistics_lab.linear_intervals",
    "crossed_design": "statistics_lab.factorial",
    "fitted_gaussian": "statistics_lab.gaussian_check",
    "resampling_law": "resampling.empirical",
    "case_sensitivity": "statistics_lab.regression_review",
    "probability_audit": "statistics_lab.binary_score",
    "classification_trials": "statistics_lab.binary_challenge",
    "forecast_trials": "forecast_lab.rolling_search",
    "at_origin": "observation_graph.snapshot",
    "join_balance": "observation_graph.guarded_join",
    "rate_support": "observation_graph.difference",
    "integral_support": "observation_graph.integrate",
    "parameter_equivalence": "identifiability.structural",
    "decision_boundary": "decision_analysis.evaluate",
}


@lru_cache(maxsize=32)
def _load(module):
    root = paths.VENDOR_ALGORITHMS_DIR
    source = root / (module + ".py")
    if (not module.isidentifier() or source.is_symlink() or not source.is_file()
            or source.resolve().parent != root.resolve()):
        raise ValueError("Missing bundled calculation module")
    desc = importlib.util.spec_from_file_location("_kit_lab_" + module, source)
    obj = importlib.util.module_from_spec(desc)
    desc.loader.exec_module(obj)
    return obj


def function(ref):
    if ref not in FUNCTIONS:
        raise ValueError(f"Use one of {list(FUNCTIONS)}")
    mod, name = ref.split(".")
    return getattr(_load(mod), name)


def catalog(ref=None):
    result = {"ok": True, "operators": OPERATORS, "functions": FUNCTIONS,
              "guide": "用 mma model examine --payload input.json 试算。在已确认工作区以 evidence verify 登记可重算判断。"
                       "本地 Python 函数可在求解脚本中按需调用，不会把工作区代码交给 MCP 执行。"}
    if ref:
        f = function(ref)
        examples_by_kind = examples()
        matches = [k for k,v in OPERATORS.items() if v==ref]
        result.update(operators={k:ref for k in matches}, functions={ref:FUNCTIONS[ref]},
                      examples={k:dict(kind=k,inputs=examples_by_kind[k]) for k in matches if k in examples_by_kind},
                      claim_keys={k:DISCRETE_CLAIMS[k] for k in matches if k in DISCRETE_CLAIMS})
        result.update(ref=ref, signature=str(inspect.signature(f)), help=inspect.getdoc(f),
                      python="from _utils.algorithms." + ref.replace(".", " import "))
    return result


def examples():
    def tiny(start, n, t):
        return dict(x=[[i / 5, (i * 7) % 13] for i in range(start, start+n)],
                    y=[int(i % 3 == 0) for i in range(start, start+n)],
                    ids=[f"p{i}" for i in range(start, start+n)], available_at=[[t-1, t-1] for _ in range(n)],
                    decision_time=[t]*n, label_available_at=[t+1]*n)
    base = dict(metric="duration",unit="min",population="batch",period="cycle 1",
                start="valve open",endpoint="all observations below limit")
    return {
        "conditional_forecast": dict(data=dict(x=[[i] for i in range(7)],y=[2,3,4,4,6,9,10],
                   ids=list("abcdefg"),decision_time=list(range(7)),available_at=[[i] for i in range(7)],
                   label_available_at=list(range(1,8))),names=["x"],target="height",unit="mm",
                   development=["e","f"],holdout=["g"],candidates=[dict(model="ridge",name="slope",alpha=.5)]),
        "policy_replay": dict(states=["a","b"],initial=[1,0],
            stages=[{"a":[dict(id="s",value=1,transition=["1/2","1/2"]),dict(id="t",value=2,transition=[1,0])],
                     "b":[dict(id="u",value=1,transition=[0,1])]}],
            terminal=[0,2],sense="max",discount=1,unit="points"),
        "nash_response": dict(row_payoff=[[1,-1],[-1,1]],column_payoff=[[-1,1],[1,-1]],units=["p","p"]),
        "follower_ties": dict(leader_payoff=[[4,0],[2,1]],follower_payoff=[[1,1],[3,2]],units=["p","p"]),
        "coalition_split": dict(players=["a","b"],unit="credits",interpretation="gain",
            coalitions=[dict(members=m,value=v) for m,v in [([],0),(["a"],3),(["b"],5),(["a","b"],6)]]),
        "cohort_controls": dict(outcomes=[[2,4,9,12,15],[3,5,11,14,17],[2,4,6,10,13],[3,5,7,10,14],
                                       [4,6,8,10,12],[1,3,5,7,9]],
                             exposed=[[0,0,1,1,1]]*2+[[0,0,0,1,1]]*2+[[0]*5]*2,
                             units=list("abcdef"),periods=list(range(5)),events=[-2,0,1],
                             controls="not_yet",anticipation=0,independent_units=True,outcome_unit="kg"),
        "weight_switch": dict(points=[[1,3],[2,2.5],[3,1]],senses=["min","min"],scales=[1,1],units=["min","kg"]),
        "goal_program": dict(variables=["a","b"],upper=[4,5],integer=False,
            requirements=[dict(id="hours",unit="h",relation="<=",coefficients=[1,1],limit=6)],
            goals=[dict(id="target",unit="kg",target=8,coefficients=[1,1],under=1,over=0,scale=1,priority=1)]),
        "state_transition": dict(states=["r","s","t"],initial=[1,0,0],steps=3,
                 transition=[["1/3","2/3",0],[0,0,1],[0,1,0]]),
        "stationary_rank": dict(nodes=list("abc"),edges=[["a","b"],["b","c"]],directed=True),
        "frontier_efficiency": dict(inputs=[[1,2],[1,1],[2,3]],outputs=[[1],[1],[1]]),
        "grade_aggregation": dict(grades=["a","b"],basis="shares",rule="weighted_sum",
                  weight_basis="equally valued",tree=dict(name="all",weights=["1/2","1/2"],
                  children=[dict(name="p",source="audit",values=["1/4","3/4"]),
                            dict(name="q",source="audit",values=["3/4","1/4"])])),
        "field_accuracy": dict(reference=[[1,3],[4,None]],estimate=[[2,1],[4,None]],
                  domain=[[True,True],[True,False]],x_edges=[0,1,2],y_edges=[0,1,4],
                  length_unit="m",value_unit="K",threshold=2),
        "incidence_balance": dict(groups={"pool":dict(members=list("abcd"),take=2)},blocks=[["a","c"],["b","d"]]),
        "block_prediction": dict(matrix=[[1,2],[2,1],[3,7],[2,5],[4,2],[5,2]],
                       response=[[2,1],[1,3],[3,2],[4,5],[6,2],[4,1]],columns=list("ab"),targets=list("cd"),
                       units=["min","m"],ids=list("abcdef"),components=1,evaluation={"mode":"independent"}),
        "ordination": dict(matrix=[[1,3,4],[2,1,3],[3,4,5],[4,2,9],[1,6,5]],columns=list("abc"),
                             retain=2,scale="correlation",rotation=True),
        "latent_regression": dict(matrix=[[1,3],[2,1],[3,4],[4,2],[1,6],[3,8]],response=[1,3,4,6,2,3],
                         columns=list("ab"),ids=list("abcdef"),components=1,independent=True,unit="g",
                         scale="correlation"),
        "distance_map": dict(distances=[[0,1,3],[1,0,1],[3,1,0]],labels=list("abc"),unit="km",dimensions=1),
        "table_geometry": dict(matrix=[[1,2,4],[4,2,1],[3,2,3]],rows=list("abc"),columns=list("xyz"),basis="counts"),
        "prototype_grade": dict(observations=[dict(id="x",values=[6,5],half_width=[1,2])],
                     levels=[dict(id="l",values=[2,8]),dict(id="h",values=[9,2])],
                     criteria=[dict(name="mass",scale=7,weight=3,unit="g"),dict(name="duration",scale=6,weight=1,unit="s")],
                     weight_basis="raw material loss costs three times the delay",reference_basis="two operating modes"),
        "reference_test": dict(alpha=.05,records=[dict(distribution="chi2",df=[2],tail="upper",
                                 statistic=2.,reported=dict(p=.3679,critical=5.9915,digits=4,reject=False))]),
        "two_blocks": dict(left={str(i):[i,(2*i+3)%7] for i in range(12)},
                      right={str(i):[(5*i+3)%11] for i in range(12)},delete_one=True),
        "margin_bracket": dict(x=[[-1],[1]],y=[-1,1],linear="1/2",squared="1/2"),
        "variance_assumption": dict(groups={"a":[1,2,1],"b":[2,4,7,5],"c":[4,3,5]},unit="m",
                                    independent_units=True,primary="welch"),
        "discrete_response": dict(matrix=[[.8,3],[0,.3]],initial=[0,1],steps=10),
        "saturation_state": dict(matrix=[[0,0],[.4,0]],injection=[1,0],weights=[0,4],capacity=10),
        "response_intervals": dict(x=[[1],[2],[3],[4]],y=[3,3,5,8],queries=[[2],[5]],target="individual",unit="g"),
        "crossed_design": dict(values=[[[1,3],[5,4]],[[3,3],[4,2]]],names=["dose","time"],replication="independent"),
        "fitted_gaussian": dict(values=[10,9,11,10,12,8,10,13],resolution=1,samples=999),
        "resampling_law": dict(values=[1,2,6,6],sources=["observed"]*4,ids=list("abcd"),statistic="median",
                               unit="g",independent_units=True),
        "interpolant_audit": dict(x=[0,1,2,3],y=[0,1,1,0],x_unit="h",y_unit="g/h",
            regime="one batch",max_gap=2,limits=[0,1],queries=[0,1,1.5,2,3]),
        "planar_support": dict(points=[[0,0],[1,0],[0,1]],values=[1,2,3],queries=[[0,0],[.2,.3],[2,2]],
            coordinate_unit="m",value_unit="K",max_edge=2,region="plate"),
        "response_range": dict(formula="v/(1+k*x)",bounds=dict(k=[0,3]),
            observations=[dict(inputs=dict(x=3,v=4),y=5)],tolerance=".25",unit="m/s"),
        "convex_flow": dict(supply=dict(a=4,b=-4),arcs=[
            dict(id="direct",tail="a",head="b",capacity=5,minimum=3,first=1,step=2),
            dict(id="regular",tail="a",head="b",capacity=3,first=4)]),
        "activity_schedule": dict(tasks=dict(a=dict(duration=2),b=dict(duration=2),
            c=dict(after=["a","b"],duration=1)),unit="day",deadline=4),
        "crash_cost": dict(tasks=dict(a=dict(duration=3),b=dict(duration=2,after=["a"])),
            compress=dict(a=dict(minimum=1,unit_cost=3)),unit="h",deadline=4,cost_unit="credits"),
        "path_switch": dict(tasks=dict(a=dict(duration=3),b=dict(duration=2)),unit="h",deadline=4,
            cases=[dict(durations=dict(a=3,b=5)),dict(durations=dict(a=3,b=1))],basis="equal stress weights"),
        "event_tail": dict(components=[[[0,"2/3"],[1,"1/3"]],[[0,"1/4"],[1,"3/4"]]],
                           threshold=1,unit="deliveries",dependence="independent",rationale="test assumption"),
        "lp_certificate": dict(A=[[5,1],[1,4]],b=[17,9],c=[1,1]),
        "network_paths": dict(nodes=list("abcd"),edges=[["a","b",1],["b","c",2]],origin="a",target="c"),
        "network_flow": dict(nodes=list("abc"),edges=[["a","b",3,2],["b","c",1,4],["a","c",2,5]],
                             source="a",sink="c",amount=2),
        "spanning_forest": dict(nodes=list("abc"),edges=[["a","b",1],["b","c",2],["a","c",2]]),
        "linear_feasibility": dict(model=dict(sense="max",unit="score",cost={"a":3,"b":4},
            variables=[dict(id=k,kind="binary",unit="1",lower=0,upper=1,tolerance=0) for k in "ab"],
            rows=[dict(id="load",coef=dict(a=3,b=2),unit="kg",lower=None,upper=4,tolerance=0)]),
            solution=dict(a=0,b=1),claimed=4),
        "shift_roster": dict(workers=[dict(id="w",min_work=0,max_work=8,rest=8)],
                             shifts=[dict(id="n",start=20,end=28,need=1,cost=dict(w=10))],assignment=dict(n=["w"])),
        "route_audit": dict(customers=[dict(id="a",open=4,close=5,service=1,demand=2)],
                            vehicles=[dict(id="t",start=0,end=10,capacity=2,fixed_cost=3)],
                            travel=[[0,3],[2,0]],cost=[[0,4],[2,0]],routes=dict(t=["a"])),
        "pareto_reference": dict(bounds=[[0,3],[0,2]],objectives=[[1,3],[2,1]],
                                 constraints=[dict(coef=[1,1],lower=1,upper=3)],
                                 senses=["max","min"],reference=[-1,9]),
        "pareto_set": dict(points=[[5,4],[4,3],[2,3],[5,4]],senses=["max","min"],reference=[0,6]),
        "linear_response": dict(matrix=[[-1,0],[1,0]],initial=[1,0],times=[0,.5,1],
                                max_step=.05,invariants=[[1,1]],nonnegative=[0,1]),
        "grid_accuracy": dict(axis="x",order=2,tolerance=1e-5,decimals=3,unit="m",delivered=[3.75],
                              levels=[dict(grids={"t":[0,1],"x":[i/n for i in range(n+1)]},
                                           ids=["peak_at_1s"],controls={"velocity":1},values=[3.75+1/n**2])
                                      for n in (2,4,8)]),
        "heat_equation": dict(intervals=[12,16],length=[1,2],horizon=.1,steps=10,theta=.5,scheme="fd"),
        "scenario_constraints": dict(cases=["open","restricted"],
            rules=[{"id":"C1","unit":"m","op":"<=","tolerance":.001,"basis":"sensor resolution"}],
            rows=[{"case":k,"rule":"C1","lhs":a,"rhs":10,"unit":"m"} for k,a in [("open",9),("restricted",10.1)]]),
        "controlled_contrast": dict(reference=dict(base,value=90,factors=dict(dose=1,rate=2)),
                                    alternative=dict(base,value=81,factors=dict(dose=2,rate=2)),
                                    frozen=["rate"],changed=["dose"],isolate="dose",scope="same batch in cycle 1"),
        "passage": dict(snapshots=[dict(time=t,values=[a,b],state=["computed","observed"],report=True)
                                   for t,a,b in [(0,5,2),(2,3,3),(3,2,2),(3.5,1,2)]],
                        threshold=3,unit="mg/L",time_unit="h"),
        "case_sensitivity": dict(
            development=dict(x=[[i] for i in range(8)], y=[0,2,4,7,9,10,12,2], ids=list("abcdefgh")),
            names=["exposure"], case={"id":"h","kind":"unresolved"},
            holdout=dict(x=[[.5],[3.5],[6.5]],y=[1,7,14],ids=list("ijk"))),
        "probability_audit": dict(y=[1,0,0,1,1], probability=[.1,.6,.1,.7,.9], fn_cost=2),
        "classification_trials": dict(development=tiny(0,30,1), holdout=tiny(30,9,4),
                                      names=["x","z"],label="failure",exchangeable_units=True,
                                      folds=3,inner_folds=2,candidates=["logit","gaussian_nb"]),
        "forecast_trials": dict(series=[3,7,3,8,3,7,4,8,4,8,5,6,5,7,6,8],period=2,horizon=2,
                                released=list(range(16)),origins=[12,14],candidates=[{"model":"arima","order":[0,1,0]}]),
        "at_origin": {"origin":3,"observations":[dict(id="m1",entity="A",variable="cost",unit="credits",
                        event_at=1,available_at=2,value=7,valid=True)],
                        "consumers":[{"operation":"set_bounds","ids":["m1"]}]},
        "join_balance": dict(left=[{"station":"p","mass":5}],right=[{"station":"p","group":"x"}],
                             keys=["station"],mass="mass",left_units={"mass":"kg"},right_units={}),
        "rate_support": dict(time=[0,1,2,4,5,7,11],values=[0,1,4,None,25,49,121],unit="m",time_unit="s"),
        "integral_support": dict(time=[0,1,3],values=[0,2,6],evaluated_at=[0,1,3]),
        "parameter_equivalence": {
            "inputs": ["x"], "laws": [{"formula": "a*b*x", "unit": {}}],
            "parameters": {k: {"value": 2, "bounds": [1,4]} for k in ("a","b")},
            "units": {"x":{},"a":{},"b":{}}, "proposals": [{"a":1}],
            "measurements": [{"name":"separate_a","formula":"a","cost":1,"unit":{}}],
        },
        "decision_boundary": {
            "matrix": [[2,1],[3,5],[5,2]], "labels":["A","B","C"],
            "criteria": [dict(name="service",unit="h",direction="benefit",source="service log",rationale="uptime"),
                         dict(name="delay",unit="min",direction="cost",source="schedule",rationale="wait")],
            "weights": [2,1], "weight_basis":"A specified trade-off before observing the offers.",
        },
    }


def _limit(kind, inputs):
    if kind=="policy_replay" and (len(inputs["states"])>20 or len(inputs["stages"])>30):
        raise ValueError("Use local scripts for larger finite decision problems")
    if kind=="coalition_split" and len(inputs["players"])>10:
        raise ValueError("Use a local script for larger coalition games")
    if kind=="goal_program" and (len(inputs["variables"])>10 or len(inputs["goals"])>12 or
               len(inputs["requirements"])>18 or (inputs["integer"] and inputs.get("seconds",30)>30)):
        raise ValueError("Use a local script for larger goal programs")
    if kind=="conditional_forecast":
        n,p=len(inputs["data"]["x"]),len(inputs["names"])
        specs=inputs["candidates"]
        fits=sum(len(a.get("seeds",[None])) for a in specs)*(len(inputs["development"])+len(inputs["holdout"]))
        if (n>500 or p>64 or fits>480 or n*p*fits>300000 or len(specs)>40 or
                any(a.get("iterations",0)>1000 or a.get("width",0)>20 or a.get("trees",0)>200 for a in specs)):
            raise ValueError("Use a local script for larger regression trials")
    if kind=="prototype_grade" and (len(inputs["levels"])>30 or
            len(inputs["criteria"])*len(inputs["observations"])*len(inputs["levels"])**2>30000):
        raise ValueError("Use local scripts for larger grade uncertainty studies")
    if kind=="stationary_rank" and (len(inputs.get("nodes") or [])>200 or len(inputs["edges"])>500):
        raise ValueError("Use local scripts for larger graphs")
    if kind=="frontier_efficiency" and (len(inputs["inputs"])>50 or
             len(inputs["inputs"][0])+len(inputs["outputs"][0])>24):
        raise ValueError("Use local scripts for larger production frontiers")
    if kind=="field_accuracy" and len(inputs["x_edges"])*len(inputs["y_edges"])>10000:
        raise ValueError("Use local scripts for larger fields")
    if kind=="incidence_balance" and (sum(len(x["members"]) for x in inputs["groups"].values())>80
                or sum(x["take"] for x in inputs["groups"].values())>10 or len(inputs["blocks"])>800):
        raise ValueError("Use local scripts for larger designs")
    if kind=="block_prediction":
        n,p,q=len(inputs["matrix"]),len(inputs["matrix"][0]),len(inputs["response"][0])
        if (n>300 or p+q>40 or n*(p+q)>1800 or n*p*inputs["components"]>8000):
            raise ValueError("Use local scripts for larger multiresponse backtests")
    if kind=="distance_map" and len(inputs["distances"])>220:
        raise ValueError("Use local scripts for larger dissimilarity matrices")
    if kind in ("ordination","latent_regression","table_geometry"):
        n,p=len(inputs["matrix"]),len(inputs["matrix"][0])
        if (max(n,p)>3000 or p>64 or n*p>25000 or inputs.get("retain",0)>20 or
                (kind=="latent_regression" and (n>500 or n*p>3200))):
            raise ValueError("Use local scripts for larger matrix computations")
    if kind=="two_blocks":
        left,right=inputs["left"],inputs["right"]
        n=len(left)
        p=sum(len(next(iter(r.values()),())) for r in (left,right))
        tries=inputs.get("permutations",0)
        if (n>2000 or p>64 or tries>50000 or
                n*p*p*(1+tries+(n if inputs.get("delete_one") else 0))>60_000_000):
            raise ValueError("Use local scripts for larger covariance matrices and resampling")
    if kind=="reference_test" and len(inputs["records"])>200:
        raise ValueError("Use local scripts for long statistical tables")
    if kind in ("saturation_state","discrete_response") and (len(inputs["matrix"])>20
            or inputs.get("horizon",inputs.get("steps",16))>500):
        raise ValueError("Use local scripts for larger discrete evolution models")
    if kind=="response_intervals" and (len(inputs["y"])>1000 or len(inputs["queries"])>100
                                      or len(inputs["x"][0])>40):
        raise ValueError("Use local scripts for large designs")
    if kind=="resampling_law" and (len(inputs["values"])>2000 or (inputs.get("repetitions") or 0)>100000):
        raise ValueError("Use local scripts for large resampling plans")
    if kind=="fitted_gaussian" and inputs.get("samples",4999)*len(inputs["values"])>5_000_000:
        raise ValueError("Use local scripts for large simulations")
    if len(json.dumps(inputs, allow_nan=False))>2_000_000:
        raise ValueError("Large replay inputs should run in a local Python solve script")
    if kind=="convex_flow":
        arcs=inputs["arcs"]
        choices=sum(bool(e.get("setup") or e.get("minimum",0)>1) and not e.get("required") for e in arcs)
        if (len(inputs["supply"])>200 or len(arcs)>2000 or choices>9 or
                (len(inputs["supply"])+len(arcs))*2**choices>100000):
            raise ValueError("Use local scripts for large certificate sets")
    if kind in ("network_paths","spanning_forest","network_flow"):
        if len(inputs["nodes"])>160 or len(inputs["edges"])>2000:
            raise ValueError("Use local scripts for larger graphs")
    if kind=="linear_feasibility":
        if len(inputs["model"]["variables"])+len(inputs["model"]["rows"])>3000:
            raise ValueError("Use a local script for large LP or MILP backchecks")
    if kind=="shift_roster" and len(inputs["workers"])*len(inputs["shifts"])>200000:
        raise ValueError("Use a local script for a large roster")
    if kind=="pareto_reference":
        import math
        if len(inputs["bounds"])>64:
            raise ValueError("Use local code for high dimensions")
        size=math.prod(b-a+1 for a,b in inputs["bounds"])
        if size>50000 or size*len(inputs["bounds"])*(2+len(inputs["constraints"]))>2000000:
            raise ValueError("Use local code for larger integer boxes")
    if kind=="linear_response":
        if (len(inputs["initial"])>32 or len(inputs["times"])>2000
                or inputs.get("rtol",1e-8)<1.e-11 or inputs.get("atol",1e-10)<1.e-14
                or (inputs["times"][-1]-inputs["times"][0])/inputs.get("max_step",1)>12000):
            raise ValueError("Use a local script for large systems, long runs or tight tolerances")
    if kind=="heat_equation":
        import math
        if (len(inputs["intervals"]) not in (1,2) or inputs["steps"]>500
                or math.prod(n+1 for n in inputs["intervals"])*inputs["steps"]>300000
                or math.prod(n+1 for n in inputs["intervals"])>10000):
            raise ValueError("Use a local script for large grids")
    if kind=="scenario_constraints" and "require" in inputs:
        if len(inputs["cases"])*len(json.dumps(inputs["require"]))>4_000_000:
            raise ValueError("Reduce the scenario count or simplify the Boolean test")
    if kind=="passage":
        n = len(inputs["snapshots"])
        if n>8000 or n*n*len(inputs["snapshots"][0]["values"])>2_000_000 and inputs.get("time_error"):
            raise ValueError("Use the local helper for long time series or wide uncertainty bands")
    if kind in ("classification_trials","case_sensitivity"):
        n = len(inputs["development"]["y"])
        h = len((inputs.get("holdout") or {}).get("y",[]))
        if (max(n,h)>5000 or len(inputs["names"])>80 or inputs.get("samples",999)>5000
                or inputs.get("samples",999)*h>2_000_000
                or inputs.get("folds",4)*inputs.get("inner_folds",3)*len(inputs.get("candidates",[0]*4))>64):
            raise ValueError("Use the local interface for larger samples or deeper cross-validation")
    if kind=="forecast_trials":
        plans=inputs["candidates"]
        period=inputs["period"]
        if (len(inputs["series"])>4000 or inputs["horizon"]>64 or period>24
                or len(inputs["origins"])*(len(plans)+2)>64 or any(
                    s.get("iterations",120)>200 or sum(s.get("order",[]))+period*sum(s.get("seasonal",[]))>32
                    for s in plans)):
            raise ValueError("Use the local Python interface for large search spaces.")
    if kind == "rate_support" and len(inputs["time"])*(1+len(inputs.get("queries",[])))>150000:
        raise ValueError("Use local scripts for large interpolation requests.")
    if kind == "decision_boundary":
        n, m = len(inputs["matrix"]),len(inputs["criteria"])
        if n>200 or m>20 or n*m>1200 or len(inputs.get("round_after_normalization",[]))>10:
            raise ValueError("Use the standalone helper for larger sensitivity studies")


DISCRETE_CLAIMS = {
    "cohort_controls": ["cells","balanced","available","supported_post_cells"],
    "policy_replay": ["states","unit","sense","value","policy","first_tie_occupancy","discounted_contributions"],
    "nash_response": ["units","pure","mixed_witnesses","best_row","best_column","scope"],
    "follower_ties": ["units","follower_best","optimistic","pessimistic","tied_response_matters"],
    "coalition_split": ["unit","interpretation","grand_total","allocation","in_core","blocking_count","largest_violation","witness"],
    "weight_switch":["units","scales","senses","options","boundaries"],
    "goal_program":["domain","status","variables","solution","losses","evaluated","unique","coordinate_bounds"],
    "conditional_forecast":["protocol","protocol_sha256","scores","cautions"],
    "state_transition":["states","counts","transition","steps","distribution","classes","transient",
        "expected_steps_to_closed","unique_stationary","power_converges","common_limit","cesaro","limit"],
    "prototype_grade":["scales","weights","units","observations"],
    "stationary_rank":["directed","damping","weight_meaning","top_nodes","dangling","pagerank_l1_residual"],
    "frontier_efficiency":["efficiency","efficient_count","radial_count","units","returns","tolerance"],
    "grade_aggregation":["grades","basis","rule","nodes","final","shared_sources","weight_basis"],
    "field_accuracy":["shape","length_unit","value_unit","n_outside","paired","paired_area","missing_reference",
             "missing_estimate","coverage","complete","mae","rmse","bias","exact_match","dynamic_range","psnr_db",
             "threshold","uncertainty","false_high","missed_high","worst","spectrum"],
    "incidence_balance":["size","width","load_by_member","pair_strata","intersection_histogram",
                         "balanced_loads","pair_collisions","pair_lower_bound","pair_bound_attained","repeated_triples"],
    "block_prediction":["columns","targets","units","components","mode","composition_total","full_fit","validation"],
    "ordination":["columns","rank","scale","eigenvalues","retained","per_column","orientation","split_tied_block"],
    "latent_regression":["unit","scale","ols","pcr","mean"],
    "distance_map":["unit","rank_negative","dimensions","retained_absolute_spectrum","boundary_tie",
                    "stress","worst","nearest_changed","zero_pairs"],
    "table_geometry":["basis","rank","axes","inertia","represented","chi2","ratio","changed_sign"],
    "reference_test":["alpha","tests","readback","discrepancies"],
    "two_blocks":["dimensions","correlations","alpha","perfect_to_precision","near_tied","x","y",
                  "sequential","global_null","holdout"],
    "variance_assumption":["labels","unit","primary","alpha","tests","decision_sensitive","primary_available"],
    "discrete_response":["values","rank","fixed_point_type","fixed_point","transition"],
    "saturation_state":["gain","near_threshold","states"],
    "response_intervals":["target","unit","alpha","df","rows","outside"],
    "crossed_design":["replication","order","terms","error","blocks","total_ss","tests_unavailable"],
    "fitted_gaussian":["n","step","statistic","seed","samples","degenerate","p","p_range"],
    "resampling_law":["n","unit","size","statistic","method","alpha","seed","draw_sequences",
                      "sampling","simulation","percentiles","resample_sd"],
    "interpolant_audit": ["regime","interval","x_unit","y_unit","any_violation","interior_tested",
                         "interior_unsupported","integral_range"],
    "planar_support": ["region","coordinate_unit","value_unit","counts"],
    "response_range": ["status","unit","tolerance","sse_floor","disjoint","unresolved"],
    "convex_flow": ["feasible","optimum","choices","optimal_activations","certified"],
    "activity_schedule": ["duration","unit","critical_path_count","mandatory","deadline_slack"],
    "crash_cost": ["feasible","cost","cost_unit","optimal","lower_bound"],
    "path_switch": ["unit","deadline","probability_by_deadline","fixed_path_probability","false_assurance",
                    "strict_path_switch","quantile_95","basis"],
    "event_tail": ["dependence","unit","threshold","confidence","marginal_outer_bounds","probability",
                   "guaranteed_value","marginal_mean","variance","largest_path","event_paths"],
    "network_paths": ["reachable","denominator","total","route"],
    "spanning_forest": ["connected","total","components","unique_to_tolerance"],
    "network_flow": ["feasible","amount","maximum","cost","cut_capacity"],
    "linear_feasibility": ["feasible","failed","objective_exact","unit"],
    "shift_roster": ["feasible","violations","cost","work"],
    "route_audit": ["feasible","violations","cost","visits"],
    "pareto_reference": ["count","feasible_count","front","hypervolume_exact"],
    "pareto_set": ["indices","unique","hypervolume_exact","senses","reference"],
}


def run(p, *, verify=False):
    kind = p["kind"]
    if kind not in OPERATORS or set(p)-{"kind","inputs","claim"} or not isinstance(p["inputs"],dict):
        raise ValueError("Supply a listed kind, structured inputs and an optional claim")
    opts = p["inputs"]
    _limit(kind,opts)
    r = function(OPERATORS[kind])(**opts)
    claim = p.get("claim")
    if not verify and claim is None:
        return {"kind": kind, "ok": True, "computed": r, "verified": False}
    if not isinstance(claim,dict):
        raise ValueError("A computed result alone does not verify a claim")
    if kind=="margin_bracket":
        from . import proofs
        proof = proofs.check(r["certificate"]) if r["certificate"] else None
        ok = bool(proof and proof["ok"] and claim=={k:proof[k] for k in ("lower","upper","gap")})
        note = "精确核验训练问题上下界。非零间隙仍需保留，未核对泛化误差。"
    elif kind=="lp_certificate":
        from . import proofs
        proof=proofs.check(r["certificate"]) if r["certificate"] else None
        ok=(bool(proof and proof["ok"]) and claim=={"status":r["status"],"value":r["value"]})
        note="精确核验所给标准形的最优值、不可行或无界。另核变量定义、整数条件及原约束到标准形的变换。"
    elif kind in DISCRETE_CLAIMS:
        # Keep booleans distinct from counts even in nested values.
        expected = {k:r[k] for k in DISCRETE_CLAIMS[kind]}
        ok = json.dumps(claim,sort_keys=True,allow_nan=False)==json.dumps(expected,sort_keys=True,allow_nan=False)
        if kind=="network_paths":
            ok=ok and r["floyd_checked"]
        if kind=="linear_feasibility":
            ok=ok and r["matches"] is not False
        note="核对声明范围内的原始输入，保留不可行或并列结果。排班、路径计划与线性约束回代只能判可行性和代价，不能证明全局最优。"
        if kind=="policy_replay":
            note="核对有限期给定转移与终值，正向重放取第一个并列动作。需另证状态信息充分。"
        if kind=="nash_response":
            note="混合策略仅核二乘二下的代表点。没有纯均衡不等于没有均衡。"
        if kind=="follower_ties":
            note="只核可观察的纯承诺。若结论依赖并列选择须声明行为假设。"
        if kind=="coalition_split":
            note="核指定联盟函数与可转移分摊。分配不在核心不代表核心为空。"
        if kind=="cohort_controls":
            note="仅核已声明队列、固定比较期与对照构成下的双差。平行趋势、无干扰和外推须另证。"
        if kind=="weight_switch":
            note="仅核给定可行集、物理标度和两个目标的线性偏好。不能据此确定权重，注意零权与不可支持解。"
        if kind=="goal_program":
            from . import proofs
            ok=ok and r["status"]=="optimal"
            if ok and not opts["integer"]:
                certs=[s["certificate"] for s in r["stages"]]
                certs.extend(d["certificate"] for pair in r["ranges"] for d in pair)
                ok=all(proofs.check(c)["ok"] for c in certs)
            note="连续问题核各级对偶证书。整数问题只复核求解器状态与精确代价，不宣称独立最优证明。各坐标极值不保证同时可取。"
        if kind=="state_transition":
            note="仅核给定齐次链和初始分布。时间平均与逐步极限须区分，另核采样间隔与无记忆假设。"
        if kind=="conditional_forecast":
            for fold in r["development"]+r["holdout"]:
                for trial in fold["runs"].values():
                    for repetition in trial.get("repeats",()):
                        repetition.pop("elapsed_s",None)
            note="仅核逐期误差与冻结规格。须独立核查时间戳、代理变量和盲测封存，单次胜出不推出稳定优势。"
        if kind in ("ordination","latent_regression","block_prediction"):
            note="只验样本投影与指定模型数值。原单位还原、逐折重估和维度敏感性须分别核查，不足以证明选模后仍有外部优势。"
        if kind in ("table_geometry","distance_map"):
            note="只核有观测的表内关联或距离与投影误差。跨类点距离不代表关联强度，不能凭二维图确定分类或效应。"
        if kind=="frontier_efficiency":
            note="只验给定样本、投入产出划分与规模假设下的数值效率与松弛。单位可比性和生产假设另审。"
        if kind=="grade_aggregation":
            note="核实输入和各层合成，检查并列与份额分母。同源评价不等于独立证据。"
        if kind=="stationary_rank":
            note="核给定图、方向和边权口径下的数值排名。名次不代表因果贡献，接近的值需核误差。"
        if kind=="field_accuracy":
            note="仅核对指定格点上共同有值区域的面积加权误差和阈值翻转。另查缺失区域、边界、配准、量纲及物理闭合。"
        if kind=="incidence_balance":
            note="只核对给定分层配额的组合均衡及成对重复下界。三人重复会计入三对，不能推出所有重叠指标最小或实际结果公平。"
        if kind=="prototype_grade":
            note="核验指定共用刻度、权重和有限点参照的区间判别。必须另核计量单位与等级定义，不能替代规范中的阈值或否决条件。"
        if kind=="reference_test":
            note="按给定统计量核对检验表与差错数。若有差错须回到稿件订正。没有核实抽样设计、近似分布与多重比较。"
        if kind=="two_blocks":
            note="按成对实体复算典型相关与组间冗余。顺序检验依赖独立同分布正态假设，整体置换只检验两组独立，不支持逐个分量或因果。"
        if kind=="variance_assumption":
            note="并列给定独立组的经典与异方差总体检验，主分析需在看结果前确定。不能证明任意两组均有差异。"
        if kind in ("saturation_state","discrete_response"):
            note="核对给定离散映射与数值谱。必须比较线性化而非冻结传播矩阵，单位圆附近需另证，未核实全局稳定。"
        if kind=="response_intervals":
            note="只核对给定线性模型在固定协变量处的逐点区间。个体预测多含一次独立误差，凸包外、选模后或误差非独立需要另审。"
        if kind=="crossed_design":
            note="只核对指定平衡设计的分解。省略交互并入误差，整体 F 检验不证明每一对水平有差异或存在因果。"
        if kind=="fitted_gaussian":
            note="固定种子重拟合检验，仅是近似诊断。未拒绝不证明正态，退化模拟只给边界。"
        if kind=="resampling_law":
            note="仅在声明的实测独立单位和给定经验分布下核对，尾部分辨率不能保证总体覆盖，不能认定过程受控。"
        if kind in ("activity_schedule","crash_cost","path_switch"):
            note="只核对无资源冲突的给定工序图、线性成本或给定联合情景，不推断实际分布。"
        if kind=="convex_flow":
            note="精确核验给定整数成本单位和开关条件下的可行性与最优值，最优启用组合唯一不代表流量唯一。"
        if kind in ("interpolant_audit","planar_support"):
            note="依赖声明的同一工况与支撑半径。插值差异不构成统计置信区间，几何凸包也不保证没有物理障碍。"
        if kind=="response_range":
            note="量纲和尺度须另核。仅在所给参数盒、输入范围和绝对容差下可反驳，未反驳不保证存在同一组拟合参数。"
        if kind=="event_tail":
            note="仅在指定的边际分布和依赖假设下成立。未知依赖只给外界，单条实现路径不能代替事件概率。"
        if kind.startswith("pareto_"):
            note="仅确认给定可行点集或枚举盒内的非支配性与固定参照下的超体积。不能证明偏好或范围设定合理。"
    elif kind=="grid_accuracy":
        expected={k:r[k] for k in ("method","uncertain_digits","delivered_mismatch","numerically_supported")}
        ok=(claim==expected and claim["numerically_supported"] is r["numerically_supported"]
            and opts.get("delivered") is not None)
        note="核对已交付输出在所列网格变化、附加误差和舍入下的稳定性或不稳定性。不能证明输入误差或模型偏差足够小。"
    elif kind in ("linear_response","heat_equation"):
        import math
        actual=max(r["max_abs_error"]) if kind=="linear_response" else r["worst_max_error"]
        ok=(set(claim)=={"max_error","steps"} and type(claim["steps"]) is int and claim["steps"]==r["steps"]
            and type(claim["max_error"]) in (int,float) and claim["max_error"]>=0
            and math.isclose(claim["max_error"],actual,rel_tol=1e-7,abs_tol=1e-13))
        note="只核对指定时间网格、方程及参照解的误差与实际步数，包括未达要求的结果。未验证原问题的参数与边界。"
    elif kind=="scenario_constraints":
        expected={"feasible":r["feasible"],"failed_cases":r["failed_cases"],
                  "worst":{k:[v["case"],v["residual"],v["unit"]] for k,v in r["worst"].items()}}
        ok=(claim==expected and type(claim["feasible"]) is bool and
            all(type(v[1]) in (int,float) for v in claim["worst"].values()))
        note = "核对所列情景的可行性或不可行性及分项最坏原单位残差。尚须回代模型本身核实两侧量的来源。"
    elif kind=="controlled_contrast":
        fields = ("exact","unit","statistic","denominator","changed","frozen","isolated")
        ok = (set(claim)==set(fields) and all(claim[k]==r[k] for k in fields)
              and type(claim["denominator"]) is not bool)
        note = "核对差异的分母和控制项。仅在指定范围内按列出的变化解释，不能排除未列明的混杂因素。"
    elif kind=="passage":
        rep = r["first_checked_report"]
        expected = {"first_non_strict":r["first_non_strict"], "strict_infimum":r["strict_infimum"],
                    "first_report":rep["time"] if rep else None, "first_with_margin":r["first_with_margin"]}
        ok = (claim==expected and all(type(v) is not bool for v in claim.values())
              and not r["model_dependent"] and rep is not None and rep["first_among_declared"]
              and r["strict_infimum"] is not None)
        note = "按已声明的时空采样点及其线性插值复算。严格阈值的下确界可能取不到，时刻误差要求双侧仍成立。"
    elif kind=="case_sensitivity":
        import math
        actual = {k:v["external"]["mae"] for k,v in r["models"].items() if "external" in v}
        ok = (set(claim)=={"external_mae","case_id"} and bool(r["review"])
              and claim["case_id"]==r["review"]["case"]["id"]
              and all(v["status"]=="ok" for v in r["models"].values())
              and not r["profile"]["matching_rows"]
              and set(claim["external_mae"])==set(actual)==set(r["models"])
              and all(type(a) in (float,int) and math.isclose(v,a,rel_tol=1e-8,abs_tol=1e-10)
                      for k,v in actual.items() for a in [claim["external_mae"][k]]))
        note = "按同一外部样本核对所有分支的 MAE。删点为反事实比较，另查纠错来源、抽样独立性与时序。"
    elif kind in ("classification_trials","probability_audit"):
        import math
        if kind=="classification_trials":
            for row in r["trials"]:
                row.pop("elapsed_s",None)
            actual=(r["external"] or {}).get("score")
            extra={"frozen_sha256":r.get("frozen_sha256")}
        else:
            actual=r
            extra={}
        ok = (bool(actual) and set(claim)=={"matrix","average_cost","brier",*extra}
              and all(claim[k]==v for k,v in extra.items())
              and json.dumps(claim["matrix"])==json.dumps(actual["matrix"])
              and all(type(claim[k]) in (int,float) and math.isclose(claim[k],actual[k],rel_tol=1e-8,abs_tol=1e-10)
                      for k in ("average_cost","brier")))
        note = "仅核对给定样本的混淆矩阵、平均代价和 Brier 分数。另审样本来源与部署条件。"
    elif kind=="forecast_trials":
        import math
        r["timing"]="omitted_for_replay"
        for row in r["trials"]:
            row.pop("elapsed_s",None)
        results=r["scores"]["models"]
        actual={k:(v["full"]["mae"] if v["full"] else None) for k,v in results.items()}
        ok=(set(claim)=={"counts","full_mae"} and r["release_assumption"]=="given"
            and json.dumps(claim["counts"],sort_keys=True)==json.dumps({k:v["counts"] for k,v in results.items()},sort_keys=True)
            and set(claim["full_mae"])==set(actual)
            and actual["naive"] is not None
            and (r["period"]==1 or actual["seasonal_naive"] is not None)
            and all((v is None and a is None) or (v is not None and type(a) in (int,float)
                     and math.isclose(a,v,rel_tol=1e-8,abs_tol=1e-10))
                    for k,v in actual.items() for a in [claim["full_mae"][k]]))
        note = "只核对各候选在列明窗口的成功失败计数和全任务 MAE。另核数据修订、预注册时点与推广范围。"
    elif kind=="at_origin":
        ok = (r["usable"] and claim=={"ids":r["ids"]} and bool(opts.get("consumers")))
        note = "仅认可已登记处理步骤使用的记录，在指定时刻可得。另查未登记的拟合步骤。"
    elif kind=="join_balance":
        fields = ("before_mass","after_mass","unique_left","unique_after","unmatched_left","unused_right")
        ok = (claim == {k:r[k] for k in fields} and r["duplication_probe"] is not None)
        note = "按声明的关联键与拆分份额检查。名称相同不证明是同一实体。"
    elif kind=="rate_support":
        ok = (claim=={"source_counts":r["source_counts"],"rate_counts":r["rate_counts"],
                      "computable":[a["index"] for a in r["rates"] if a["status"]=="computable"]})
        note = "只确认能直接计算的位置。导数是否等于目标量还要检查其余源项。"
    elif kind=="integral_support":
        import math
        ok = (set(claim)=={"integral","model_dependent"} and type(claim["integral"]) in (float,int)
              and math.isclose(claim["integral"],r["integral"],rel_tol=1e-9,abs_tol=1e-10)
              and claim["model_dependent"] is r["model_dependent"])
        note = "只核对给定时刻的分段线性积分，不保证积分函数已由测量确定。"
    elif kind=="parameter_equivalence":
        ok = claim == {"global_injectivity": False} and bool(r["witnesses"])
        note = "只能证明指定可行域内存在反例。未找到反例不能证明全局唯一。"
    elif kind=="decision_boundary":
        ok = (set(claim)=={"ranks","scope"} and claim["scope"]=="given_weights_and_objects"
              and not r["undefined"] and all(v.get("matches") is True for v in r["scores"])
              and all(type(a) is int for a in claim["ranks"].values())
              and claim["ranks"]=={v["label"]:v["rank"] for v in r["scores"]})
        note = "仅认可原表、所给对象和权重下的名次及读回值。仍需论证指标选择和容许的扰动。"
    else:
        raise ValueError("No registered evidence contract for this computation")
    return {"kind":kind,"ok":ok,"computed":r,"scope":note,"verified":ok}


def examine(data):
    try:
        return run(data)
    except (KeyError, ValueError, TypeError, ArithmeticError, ImportError, IndexError, AttributeError) as exc:
        return {"ok":False,"error":str(exc)}
