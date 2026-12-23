"""Auditable, offline mathematical structure cues for candidate generation.

Rules use independent cues for an observable and a requested operation.
They propose hypotheses, never invent boundary values or certify assumptions.
Explicit exclusions are separate from ordinary ranking evidence.
"""
from __future__ import annotations

import re
from collections import defaultdict


# The leading condition matters. A temperature forecast is not by itself a PDE,
# a calendar year is not sample size, and repeated records alone do not identify a policy.
_RULES = [
    ("扩散与空间梯度", {"mech_pde_fdm":30,"mech_ode_fit":5},
     (r"温度|导热|温变|温差|降温|升温|湿度|含[水湿]|热量|传递|传导|浓度|"
      r"temperature|thermal|heat\b|moisture|hydration|concentration",
      r"分层|芯部|内[部层]|表面|外[部壁层]|厚度|界面|孔隙|断面|深度|[内外]径|梯度|剖面|"
      r"boundary|surface|inner|outer|interior|centre|center|depth|thick|profile|gradient"),
     "是否有空间分辨的观测、尺寸与边界激励？先比较内部均匀的集总极限。"),
    ("平流与扩散", {"mech_adr_pde":34,"mech_pde_fdm":6},
     (r"下游|流速|随流|随风|流向|输运|风向|平流|冲刷|流动|downstream|advec|transported|wind[- ]borne",
      r"扩散|弥散|浓度|物质|颗粒|悬浮|迁移|污染|混合|传播|泄漏|tracer|plume|concentration|dispers|diffus|particles?"),
     "边界相对于介质以什么速度移动？在纯平移极限核前沿和总量。"),
    ("过程反演", {"mech_ode_fit":23},
     (r"反推|辨识|反演|测得|测量|测到|响应|轨迹|观测|observ|trajectory|recorded|infer",
      r"初值|参数|系数|常数|速率|动力学|衰减|反应率|rate constant|kinetic|parameter|initial state|decay"),
     "哪些参数只能合并出现？改变一次外部激励，能否区分两套同样拟合的解释？"),
    ("库存与通量", {"mech_sd":25},
     (r"库存|存量|蓄水|结余|余额|净流|inventory|balance|storage",
      r"入库|到货|出库|流入|流出|排出|进出|收支|消耗|累积|inflow|outflow|accumulat"),
     "谁在流入和流出？核对首末存量差与实际时间区间内的净流积分。"),
    ("排队与等待", {"mech_queue_des":32},
     (r"到达|客流|抵达|进入|[候等]待|排队|排多久|arrival|arriv|queue|wait",
      r"窗口|服务|工位|处理能力|通道|办理|[闸站]台|排队|server|counter|checkout|service"),
     "谁会离开或被拒绝？在同一观测期核队长积分与累计等待。"),
    ("工序与互斥", {"opt_jobshop":34},
     (r"工序|工件|工位|加工|作业|产线|流水线|加工站|operation|workpiece|job[s ]|assembly",
      r"机台|设备|流水|机器|次序|[先顺]序|同时|互斥|完工|占用|[依轮]次|machine|precedence|overlap|makespan"),
     "给出同一资源不可重叠的区间、先后关系和释放时间，核负载下界。"),
    ("带窗访问", {"opt_vrptw":35,"opt_tsp_aco":4},
     (r"车辆|货车|车队|配送|快递|车场|运力|货运|单车|vehicle|truck|fleet|vans?\b|courier|deliver",
      r"时[段窗]|预约|限定时间|到达|装载|[容运]量|载重|期限|送达|服务时|time window|capacity|"
      r"earliest|latest|deadline|opening hours"),
     "窗限制开始服务还是完成服务？逐车重放等待、载重与回场。"),
    ("全网连通", {"gs_mst_steiner":32},
     (r"连通|联通|接通|连接|接[在到]|铺设|布线|联网|通达|connect|spanning|link all",
      r"全[体部]|所有|各点|各站|最[小低少]|[造费]价|成本|省钱|最低|all\b|each|every|cost|cheapest"),
     "必须接入哪些端点？可否新增中继？逐边交换检查成本与并列。"),
    ("联合违约", {"opt_chance":34,"opt_stochastic":7},
     (r"概率|风险上限|[可保]靠度|概率质量|confidence|probabilit|chance|reliabilit",
      r"不超过|低于|至少|不足|超限|超载|[缺断]货|满足率|达标|违约|不大于|不低于|at most|at least|"
      r"exceed|shortfall|violation|stockout"),
     "是一条约束的概率还是所有约束同时满足？复核原始情景中失败事件的并集。"),
    ("有界不确定", {"opt_robust":30},
     (r"上下[限界]|范围|区间|最坏|不确定集|偏差|扰动|涨幅|bounded|worst[ -]case|uncertainty set",
      r"不超|承受|可行|保证|鲁棒|保障|最多|预算|最坏|优化|feasible|robust|guarantee|budget"),
     "哪些冲击可同时发生？构造预算用尽的反例，不能从区间推出事件概率。"),
    ("揭晓后补救", {"opt_stochastic":35},
     (r"事前|预定|承诺|提前|先[选做定]|一阶段|before|commit|in advance|first.stage",
      r"补救|补[购货]|追加|情[景形]|实际需求|揭晓|调整|应急|二阶段|recourse|emergency|"
      r"after|scenario|adjust|second.stage"),
     "何时能观察到情景？第一阶段不得因未揭晓的结果而改变。"),
    ("状态反馈决策", {"opt_dp":31,"opt_mpc":6},
     (r"每天|各期|每[期轮周月年步]|当前|阶段|逐[步日月]|at each|every day|current|per period",
      r"剩余|余量|余额|库存|蓄量|状态|余下|state|remaining|inventory|stock",
      r"决策|选择|决定|决定是否|何时|策略|订货|补货|调度|action|decide|order|policy|optimal"),
     "能否只根据当前状态决策？比较两段同终态、不同历史的后续分布。"),
    ("效率前沿", {"eval_dea_ccr":34},
     (r"投入|人工|人力|工时|成本|经费|耗能|消耗|原材?料|inputs?|staff|resources?|labou?r",
      r"产[量出能]|交付|服务量|服务人数|业务量|数量|达成|完成量|产[品值]|output|deliver|throughput",
      r"效率|不变|同比例|压缩|节省|效益|产出率|资源浪费|利用率|划算|同等|efficien|reduce|without reducing"),
     "能否假定共同技术集合？核参照组合、比例收缩和剩余松弛。"),
    ("成对比例", {"eval_ahp":32,"eval_bwm":6},
     (r"两两|成对|判断矩阵|相互比较|比较矩阵|pairwise|reciprocal|pairs? of criteria",
      r"重要|权[重值]|一致|相对|偏好|准则|优先|矛盾|importan|weight|prefer|priority|consisten"),
     "判断由谁给出？查互反、传递循环和意见扰动，避免拟造专家权重。"),
    ("多等级合成", {"eval_fuzzy":29},
     (r"等级|分档|评语|级别|类别|grades?|ratings?|membership",
      r"隶属|部分属于|多个|模糊|多层|分层|合成|投票|支持度|partial|memberships?|fuzzy|hierarch"),
     "隶属程度和票数份额的解释是否一致？合成后是否应该相加为一？"),
    ("邻域估值", {"gs_kriging_idw":31},
     (r"空间|观测站|测点|站点|监测点|仪器|坐标|位置|采样点|经纬度|经度|纬度|邻近|station|sensor|coordinate|sites?|spatial",
      r"插值|未[测采知]|无[测站]|空白|未知[处点]|没[有放]|其[他余]位置|补全|推算|"
      r"unmeasured|unobserved|missing site|unsampled|estimate elsewhere|interpolat"),
     "测点是否同一距离尺度？比较留单点和留整区，明确屏障和外推范围。"),
    ("局部异质", {"gs_gwr":29},
     (r"空间|区域|地[区点理]|位置|邻域|坐标|地带|local|geograph|region|location|neighbou?rhood",
      r"斜率|异质|影响程度|系数|作用强度|边际效应|varying|heterogen|slope|coefficient"),
     "局部是否有独立变化？用同一空间块比较全域斜率与局部拟合。"),
    ("网络分群", {"gs_community":31},
     (r"联系|交互|[交往]来|连边|互访|协作|联络|网络|连接|关系|edge|network|ties|links|connect",
      r"社[区群]|内部密|圈[层子]|团体|密集|子群|组团|划分|[群聚]集|communit|densely|partition|groups"),
     "权重代表强度还是长度？看跨随机种子同群关系。"),
    ("空间相关", {"gs_moran":26,"gs_slm_sem":5},
     (r"近邻|相邻|邻[近居接]|周边|地理|相隔|空间|相[距隔]|adjacent|nearby|neighbor|neighbour|spatial",
      r"相似|相[关系]|集聚|聚集|扎堆|成[片团]|随机分布|[高低][高低]|相像|趋同|simil|cluster|random|correlat"),
     "邻接定义来自过程还是结果？去除共同趋势后再检查标签交换性。"),
    ("按时点外推", {"fc_linear_ridge":12,"fc_arima":9,"fc_ets":8},
     (r"预测|预报|外推|forecast|predict|extrapolat",
      r"未来|时序|往后|下(?:周|月|季|年|一期)|接下来|未来值|future|next (?:month|week|day|hour|year)|time.series"),
     "请确定预测起点、发布延迟、周期和步长。先回放最后值和季节朴素预测，短序列只做能比较的模型。"),
    ("转移概率", {"fc_markov":27},
     (r"状态|等级|品牌|类别|分档|state[s ]|statuses|categories|stages?",
      r"转[换移]|去向|流转|下一[期步季轮月年]|退出|留存|吸收|长期占比|transition|switch|next period|retain"),
     "同一状态是否依赖停留时长？不能把不同对象的首末记录拼成转移。"),
    ("波动聚集", {"fc_garch":30},
     (r"波动|误差|方差|振幅|收益率|波幅|returns?\b|volatility|variance|shock|dispersion",
      r"连续|聚集|聚簇|变大|成簇|波动率|时变|一阵|条件方差|cluster|persistent|conditional variance|clump"),
     "要预测平均量还是误差尺度？先检查去除均值后平方残差的结构。"),
    ("区间校准", {"fc_conformal":27},
     (r"覆盖|区间|下[限界]|范围|coverage|interval|bands?",
      r"校准|分布无关|分布假设|交换|有限样本|名义|distribution.free|conformal|calibrat"),
     "校准样本与预测目标可否交换？核有限样本下可达的覆盖秩。"),
    ("预测组合", {"fc_ensemble":29},
     (r"预测|预报|估计器|模型输出|forecast|predictions?|predictors?",
      r"组合|融合|[多各]个模型|加权|权重|[多各]种方法|stack|combin|ensembl|weights?|blending"),
     "确定每个预测首次出具的时刻，二层训练只能用已有真值的历史外推。"),
    ("随访截尾", {"cs_survival":35},
     (r"随访|寿命|生存|报废|在用|失效|故障|终点|复发|surviv|lifetim|failure|time.to.event",
      r"未[知发到结]|仍[在然]|删失|截止|截至|失访|还[没在]|观察期末|censor|still|ongoing|not yet"),
     "起点相同吗？截止时仍未发生终点者如何进入风险集？"),
    ("分批干预", {"cs_staggered_did":42},
     (r"政策|干预|试点|处理组|改革|补贴|实施|实行|生效|试行|新规|推[出行广]|开通|treatment|policy|reform|adopt|rollout|intervention",
      r"分[批期步]|陆续|先后|错[峰位]|交错|各自.{0,4}(?:时间|年份)|不同(?:的)?[年时]|[年时]点?份?不同|"
      r"stagger|successive|different (?:years?|dates?|times?)|phased|cohort"),
     "每批次有哪些从未或尚未接受干预的对象？已干预者不能直接作对照。"),
    ("门槛分配", {"cs_rdd":32},
     (r"分数|得分|排名|资格|规定|分界|阈值|分数线|score|cutoff|cut.off|threshold|eligib",
      r"两[侧旁]|附近|刚[好过]|以上才|补[助贴]|获批|入选|资格|获[得奖]|资助|near|either side|eligible|"
      r"grant|scholarship|qualif"),
     "阈值处是否有操纵、多个政策同时触发或处理概率没有跳变？"),
    ("条件分位", {"cs_quantile":28},
     (r"给定|条件[分均]|回归|关系|影响|不同人群|covariat|regress|given|conditional|effect",
      r"分位|百分位|高耗|尾部|最[高低].?成|[上下]尾|quantile|percentile|upper tail|lower tail"),
     "要的是条件分位还是总体尾部？核局部尾样本和分位交叉。"),
    ("预测归因", {"ml_shap":20,"ml_pdp_perm":17},
     (r"分类器|训练好|预测器|风险评分|黑[箱盒]|预测模型|trained|classif|predictor|black.box|predictions?",
      r"归因|解释|贡献|为什么|驱动|重要|哪些[列变特]|explain|contribut|driver|feature importan|why"),
     "冻结预测器。用什么背景定义缺失特征？预测归因不是干预效果。"),
    ("特征置换", {"ml_pdp_perm":38},
     (r"打乱|重排|置换|洗牌|随机[互替换]|shuffl|randomly|permut|reassign",
      r"特征|列|准确|预测|损失|精度|变量|feature|column|loss|accuracy|predict"),
     "按什么单位和相关块置换？报告分布外组合比例和相同评价样本。"),
    ("稠密连通", {"ml_dbscan":30},
     (r"邻域|半径|密度|邻居|周围|距离内|nearby|radius|density|neighbou?r",
      r"稀疏|孤立|分[群簇块]|[成聚]团|成群|聚类|噪[声点]|[多几]群|outlier|isolated|cluster|noise"),
     "半径在哪个量尺上定义？兼报噪声比例和共同指派的稳定度。"),
    ("联盟分摊", {"game_shapley":36},
     (r"联盟|成员|子集|共同|联合|参与者|合作|coalition|subset|joint|participants?|players?",
      r"分摊|分成|利益分配|收益分配|分配收益|边际贡献|搭便车|退盟|分担|split|shar(e|ing)|divide|marginal cost"),
     "是否有每个子联盟的反事实价值？分摊闭合后再核联盟能否自行改善。"),
    ("可观察承诺", {"game_stackelberg":31,"opt_bilevel":12},
     (r"先[行动公][动开]?|先由|率先|承诺|领导[方者]|commit|leader|moves first",
      r"对手|对方|另一方|跟随|乙|最优回应|反应|follower|respond|best response|other player"),
     "承诺能否观察和执行？跟随者收益并列时分别核最有利与最不利结果。"),
    ("同时决策", {"game_nash":34},
     (r"同时|互为最优|单边|各自独立|同时期策略|simultaneous|unilateral|best responses?",
      r"策略|博弈|均衡|竞争|偏离|参与方|玩家|定价|payoff|player|equilibri|strateg|competing"),
     "每一方单独改变选择能否获益？保留所有并列反应。"),
    ("尾部损失最小化", {"opt_portfolio_cvar":33},
     (r"尾部|尾[部端]?损|下行风险|最差.{0,5}(?:%|成)|极端损失|cvar|expected shortfall|tail risk|tail loss",
      r"最小化|配置|决策|组合|最优|优化|降低损失|portfolio|minimi[zs]|optimi[zs]|allocat"),
     "给定损失的方向和尾质量，核对并列分位点的质量分配。"),
    ("二元判别", {"ml_logistic_ridge":23,"ml_rf":18,"ml_gbdt":15,"ml_svm":10},
     (r"分类|判别|判定|二选一|筛查|预警|预测是否|classif|predict whether|distinguish",
      r"两[组类]|是否|高[低危风]|二元|二[类分]|标签|正负|准确率|误报|风险|binary|positive|negative|two class| vs\.? |false positive"),
     "独立单位是什么？在训练之外定阈值并逐组核对误报和漏报。"),
    ("方差归因", {"game_sobol":37},
     (r"方差|全局灵敏|全局敏感|总效应|variance|total effect|global sensitivity",
      r"输入|参数|[各分]项|交互|贡献|[主总]效应|input|parameter|interaction|attribut"),
     "输入是否独立且可联合实现？先以加性极限核对交互是否为零。"),
]


# Explicit, falsifiable incompatibilities. Missing evidence is a question,
# not a reason to assume that a resource is absent.
_EXCLUDE = [
    (r"只有横截面|无面板|[没无][有法]?(?:追踪|追溯)同一|单一横截面|cross.section(?:al)? only|no panel",
     "cs_did cs_twfe cs_staggered_did cs_psm_did","没有同一单位的多期记录，此处的面板实现不能使用。"),
    (r"无对照组|没有对照|no (?:comparison|control) group",
     "cs_did cs_psm_did","缺少可观察对照组，不能调用现有组间双差。"),
    (r"无标签|未标[注记]|没有(?:结果|类别)?标签|没有因变量|unlabel[l]?ed|no labels",
     "ml_logistic_ridge ml_rf ml_gbdt ml_svm ml_mlp","无监督标签，不能训练这里的监督基准。"),
    (r"不等[间步]|非[等规]则?间隔|采样不[等规]|irregular(?:ly)? (?:spaced|sampled)|uneven time",
     "fc_arima fc_ets fc_gm11 fc_garch fc_kalman fc_var_vecm","采样不规则，先建模观测间隔或论证重采样。"),
    (r"零值与负值|[含有]负值|零或负|非正观测|negative observations?|zero.values",
     "fc_gm11","标准正值 GM 的定义域不成立。"),
    (r"输入.{0,6}(?:并非独立|不能独立|不独立|强相关|彼此依赖)|correlated inputs|dependent parameters",
     "game_sobol","独立均匀输入的方差分解会改变联合律。"),
    (r"只有[一1](?:次观测|个时点)|single snapshot|no temporal observations",
     "fc_linear_ridge fc_arima fc_gm11 fc_ets fc_garch fc_lstm_tft fc_kalman fc_var_vecm",
     "单时点不能验证时间外推。"),
]

_OMITTED = re.compile(
    r"(?:不(?:可|要|必|需|想|用|再|得)?|排除|避免|禁用|拒绝|无需|不允许)(?:再|采用|考虑|使用|讨论|套用|引入|做|假设|包含|用|的|\s){0,8}$"
    r"|\b(?:no|not|without|exclude|avoid|never|do not|don't)(?: (?:use|assume|include|a|an|the))? +$",re.I)


def _matches(text, pattern):
    for m in re.finditer(pattern,text,re.I):
        if not _OMITTED.search(text[max(0,m.start()-35):m.start()]):
            return m.group(0)
    return ""


def extract(query, conditions=None):
    """Return structural leads with triggers and alternative checks, not verdicts."""
    text = (query or "").lower().strip()
    evidence, exclusions, boosts = [], {}, defaultdict(float)
    def add(label,terms,weights,question,status="candidate"):
        for method, value in weights.items():
            boosts[method] = max(boosts[method],value)
        evidence.append(dict(tag=label,cues=list(dict.fromkeys(terms)),status=status,
                             methods=list(weights),question=question))

    for label,weights,patterns,question in _RULES:
        terms=[_matches(text,p) for p in patterns]
        if all(terms) and len(set(terms))>1:
            add(label,terms,weights,question)
    for pattern,keys,reason in _EXCLUDE:
        if re.search(pattern,text,re.I):
            exclusions.update({key:reason for key in keys.split()})
    labels={row["tag"] for row in evidence}
    if "分批干预" in labels:
        exclusions.update({key:"干预时点不同，不能把各批次强制合并到同一事后期。"
                           for key in ["cs_did","cs_psm_did"]})
    if "扩散与空间梯度" in labels or "平流与扩散" in labels:
        tc=_matches(text,r"温[度变差]|热|thermal|temperature|heat")
        mc=_matches(text,r"含水|湿[度分]|蒸发|干[燥湿]|水分|moisture|drying|humidity")
        tags=[
            ("非稳态传递",r"时[刻间]|升温|降温|持续|变化|变温|温变|昼夜|多久|冷却|transient|time|delay|var(y|ies)|drop",
             "哪一个尺度控制变化？用特征时间和观测频率检验准稳态近似。"),
            ("非线性耦合",r"耦合|双向影响|非线性|反馈|coupl|nonlinear|feedback",
             "单向驱动是否已充分解释？把交叉项置零后重新比较独立观测。"),
            ("状态依赖参数",r"变系数|可变物性|随.{1,6}而变|系数.{0,6}依赖|state.dependent|variable coefficient",
             "是否有独立观测支持系数随状态改变？先核常系数极限。"),
            ("移动边界",r"收缩|膨胀|厚度变化|变薄|缩小|界面移动|边界移动|缩[径短]|moving|shrink|swell|reced",
             "几何变化是否可忽略？区分材料边界与库存相对流入。"),
            ("守恒方程",r"守恒|收支|流入|通量|平衡方程|flux|conservation|balance",
             "说明控制体边界和体源，内面通量是否相消？"),
            ("初边值问题",r"边界|初[始值]|壁[面温]|外[部壁]|表面|initial|surface|ambient|boundary",
             "初始场和界面条件有哪些实测依据？"),
            ("逆问题",r"反演|反求|辨识|拟合|反推|反算|校准|calibrat|infer|inverse",
             "若需反演，哪些观测可以辨别两套竞争参数？若只求正向响应可跳过。"),
            ("参数可辨识性",r"等价参数|可辨识|能否区分|唯一确定|identifia|distinguish",
             "是否存在给出相同输出的参数合体？若存在，报告合体或增加观测。"),
        ]
        for label,pattern,question in tags:
            hit=_matches(text,pattern)
            if not hit and (label=="移动边界" or label in ("非线性耦合","状态依赖参数") and not(tc and mc)):
                continue
            if re.search(r"纯稳态|无需时间|steady.state only",text) and label=="非稳态传递":
                continue
            add(label,[hit] if hit else [],{},question,"mentioned" if hit else "check_if_applicable")
    conditions = {} if conditions is None else conditions
    guards = {
        "regular_time":("fc_arima fc_ets fc_gm11 fc_garch fc_kalman fc_var_vecm","用户已确认时间不规则。"),
        "common_treatment_date":("cs_did cs_psm_did","没有统一干预时点。"),
        "independent_inputs":("game_sobol","输入不独立。"),
        "positive_series":("fc_gm11","观测不全为正。"),
        "observed_labels":("ml_rf ml_gbdt ml_svm ml_mlp ml_logistic_ridge","没有可用的监督标签。"),
        "panel_ids":("cs_twfe cs_did cs_psm_did cs_staggered_did","缺跨期单位标识。"),
        "exchangeable_scores":("fc_conformal","分数不满足现有分割保形的交换性条件。"),
        "single_depot":("opt_vrptw","内置车辆路径只支持单车场。"),
    }
    if (not isinstance(conditions,dict) or set(conditions)-set(guards)
            or not all(isinstance(v,bool) for v in conditions.values())):
        raise ValueError("Use explicit boolean conditions: "+", ".join(guards))
    for key,value in conditions.items():
        if value is False:
            ids,reason=guards[key]
            exclusions.update({mid:reason for mid in ids.split()})
    for a in evidence:
        a["methods"]=[m for m in a["methods"] if m not in exclusions]
    return dict(evidence=evidence,excluded=exclusions,boosts={k:v for k,v in boosts.items() if k not in exclusions},
                stated_conditions=conditions,
                notes="结构线索只触发候选和反例。题面提及、待核假设、任务已确认条件分开记录。")


# Strip only an explicit opt-out's object before positive scoring. Keep
# statements such as "not enough data", "no labels" and "no control group"
# intact for negative checks. "Not only" and "不但" do not express exclusions.
_SKIP = re.compile(
    r"(?:不(?:要|再|用|必|做|需(?:要)?|允许)(?!仅)|禁止|无需|(?<![\u4e00-\u9fff])别|避免|不(?:考虑|使用|采用|涉及|讨论|研究))"
    r"(?:再|进行|采用|考虑|使用|讨论|引入|包含|计算|做|用|的|[ \t]){0,6}"
    r"(?P<zh>[^，。；！？,;:\n]{1,48}?)(?=[，。；！？,;:\n]|而是|只(?:需|要|想)|改(?:用|为)|$)"
    r"|\b(?:do not use|don't use|do not need|avoid|exclude|without using|rather than|no need for)\s+"
    r"(?P<en>[^,.;:!?\n]{1,80}?)(?=[,.;:!?\n]|\b(?:but|instead|just|only)\b|$)",re.I)


def requested_text(query):
    skipped=[]
    def keep(match):
        skipped.append((match.group("zh") or match.group("en")).strip().lower())
        return " "
    positive=_SKIP.sub(keep,query or "")
    return positive.strip(),skipped
