# 从失败现象提出可验证的改进

按当前问题选择下列步骤。先回答题目要求的决策、预测、机制、证明或识别问题。不能把多个方法名当成创新理由。题目有多个目标时分问检索，不把所有问拼成一句检索词。具体操作可用 manage_evidence 或工作区内的 mma evidence。所有结构示例见 help。

## 先想什么现象会使方案失败

调用 recommend_modeling_methods，阅读 research_strategy 的问题、强对照、改动实验、反驳条件和可用检查。候选是待试的方法。核对实际假设与数据，若检索不合适，可明确指定 task_family 或选择库外方法。

- 机理模型先从积分守恒写到离散通量。解释材料、控制体、观测值分别是什么。比较解析退化解、时间和空间独立加密、独立实测三种误差。参数补偿时先考虑降维或补测。
- 几何与在线搜索先构造两个产生相同观测的状态。如果它们需要相反动作，判定规则就要补充信息。连续域证明给出余量或保留未证区域。与相同未知场景下的自适应策略同时计入探索、移动和执行成本。
- 随机控制分别列出承诺、信息揭示与补救的时点。规划者获得的未来信息不能免费交给在线控制器。用相同可见历史做回放，按实际执行状态结算。单独核对不可行场景、尾部损失和罕见高代价事件。
- 预测先锁定每个决策点真实可用的特征。将校准期和最终留出期分开。严禁用最终测试集寻找有利改法。统计因果任务另外列出识别假设、混杂路径及可实行的负对照。
- 证明题写清命题量词、必要与充分方向、边界取等、最小反例。证明与计算并存时分开设置每问的验证方法。

## 自适应研究设计

1. 从 `mma evidence help` 读取 `modeling_design.adaptive` 的可运行示例和各范式检验组。在 `MODEL_DESIGN.json` 按 q1、q2 分问。每问记录 `source` 的本地题面摘录、原句 `quote`、强制性 `requirement`（mandatory 或 optional）、问题 question、假设 assumption、方法 method、可推翻条件 falsifier、模型标识 model。可选项明确不做时写 omit_reason。不得把未答的必答项改为可选。
2. 逐问指定 paradigm、目标 target、实际观测 observed、输入路径列表 data 和范围 scope（sample、local、population、scenario、mathematical）。总体外推写 representativeness，代理变量须注明 proxy_rationale 和 counterexample，可用 proxy_check 引用目标独立验证。因果主张令 inference 为 causal，解释 selection、confounders、identification、alternative_explanation。预测增益与共同支撑仍不能单独识别因果。
3. 逐问登记 checks。键为独立证据编号，值列出 kind、target、unit、detects、cannot_establish。每项检验应直接支撑相应结论。需要独立程序时同时声明 solver 与 independent 的路径。两段实现仍需按不同数学路线独立核对。若任务有预警、按单元取整、变化检测，分别启用 alerts、integer_rounding、changes。决策任务指定 inference 为 decision，列全部可行 alternatives 及 strong_reference_reason。重复检查同一中间量无法代替决策验证。
4. 跨问依赖用 upstream 记录。每个前序题号映射到 input、model、score_scale 和 relation。仅传结果选 result，沿用模型选 reuse，替换模型选 replacement 并解释 reason。迁移模型必须明确 inherits_threshold，尺度或模型变化后先重新校准。只有下游明确使用否定结果且不再依赖被推翻的前提时，才用 result 并以 accepts_negative 说明如何使用。上游证据不足会影响所有依赖的结论。
5. 对动态、机理及情景问题，把参数按名称登记在 parameters 中。每条含 source_type、source（工作区内文件）、locator、unit、value、range、rationale、uncertainty、critical。文献数值必须附可定位 quote 和 quantitative 类型的 support，换算时附 conversion。实际没有数值参数时说明 no_parameters_reason。将关键固定结构、扰动时相和预算开关列为 structural_factors。单独改变每个关键因素，再按需联合扰动。未知量不能冒充观测，情景采样比例不能当作现实概率。
6. 没有合法基准时写 baseline_reason。比较有实际意义时先锁定可行强对照与等价条件。旧项目沿用已确认的验证和豁免。显式选择严格对照或消融的任务仍须完成对应协议。详见下节。
7. 先执行 `mma evidence design` 检查。把 `{"register":true}` 保存为 register.json 并执行 `mma evidence design --payload register.json` 冻结，在实验、正式验证前确认 frozen 为真。改变设计需新证据编号、写明 revision_reason 并重新登记。保留旧台账和失败结果，不用已经看过的最终留出做新确认试验。冻结保护本地登记先后次序，不能证明用户从未在别处看过数据。
8. 只运行适用的实际检查，按 [验证指南](verification.md) 写入证据。对照当前结论逐项核对遗漏及反例。最终检查 `{"final":true}` 的 research_complete、每问状态和具体边界。资料不足时如实报告部分结果和未验证条件。

## 有可比增益主张时

在 `modeling_design.example` 的字段外，采用自适应协议时还须登记 strong_reference_reason、metric_definition、metric_unit、objective（error、utility、constraint、cost 或 score）。在 compare 所用的验证文件中为每个运行提供 contracts，对照 target、unit、definition、budget、information、window、initial、constraints。误差比较提供 heldout 真值与逐例预测。相同算法在不同问题可以用相同的局部运行名，台账返回全局编号供正式引用。

声称单个组件的独立贡献时，先在开发数据上 diagnose，找到可反驳的残差原因。按 help 中的 innovation 格式预登记 protocol、ablation，以及不同于强参照时的 baseline_run。逐一保留基准、候选、消融和竞争参照的回执及校准文件，log 时同时登记 artifacts。若为 single_instance，按单个算例验证，不能外推到其他实例。诊断只支持假设，仍须用独立样本重验。
## 先问模型哪里会失效

向用户说明相关选项及成本，不要求用户替模型选择具体算法。书面承诺要验证哪一问、什么主指标、多少改进才值得换方法、哪些工况不能牺牲。数据尚未到手时保留未知。若用户同意推荐，由 Agent 解释取舍。拿到最终测试结果后禁止回头挑有利的阈值。

### 从一个异常现象推到一条新方程

1. 画清楚输入、状态、控制量和观测量之间的关系。找一个原模型解释不了的事实，如同等投入下边际回报不同。至少比较两种互相竞争的解释。列出二者预测方向相反或差异最大的可观测工况。
2. 如果是真实连续响应，先把同一人、同一设备或相邻时间段留在同一分区。分别封存拟合、校准和最终验证样本。用 `mma evidence help` 的 discovery 样例建开发文件。明确 1 到 4 个输入、原单位下的 minimum_gain 和至多三项的预算。through_origin、increasing、nonnegative 只有在题意支持时才设定。
3. 用 `mma evidence propose --payload proposal.json` 登记提案。payload 可写 `{"id":"shape","path":"development.json","subproblem":"q1"}`。不要传测试数据。搜索包含阈值、饱和、交互和由状态开启的响应项。在拟合分区调整阈值和半饱和尺度，校准分区在稳定可辨识的参照与候选中分别选式。核对 normalization、scales、terms、coefficients，还原具体单位、极限与退化情形。打印值不代替原系数。
4. 检查 alternatives 和 disagreement。这个点反映校准时两式的分歧，适合设计新实验。模型若与已知方程等价，只说明在这组数据上重新识别出该结构。若任务是几何、控制或机制推导，应从原约束或退化反例推演新规则，拒绝无物理根据的套式。
5. 冻结后再准备 `{"kind":"model_discovery","test":[...]}`，行元素为含 id、x、y 的对象。用 verify 登记 `{"id":"unseen","subproblem":"q1","path":"holdout.json","depends_on":["shape"]}`。原记录不可覆盖。报告 rmse、reference_rmse、worst_relative_case、by_range 和 drop_largest_contributor。检查 passes_stability_checks。域外退化、单点主导、重复样本均限制结论。换题号或换 ID 无法创造独立样本。
6. 复算与模型优劣分开。只有 ok 表示输入和回算符合条件。meets_threshold 才表示本次达到预先声明的点估计门槛。若出现不利结果，应解释原假设为何失效，给出仍可保留的结论和下一次可区分机制的实验。不要依据同一留出集再挑方案。

### 让竞争参照具备竞争力

- 预测与逐期独立备货先在校准前缀执行 verify，设 kind 为 baseline_arena、stage 为 select。仅提供 test_start−horizon+1 个观测。去掉 candidate、scenario_ids、selection_id。外部 references 按相同信息时点给出专业对照。把 selected 和 selection_id 登记到实验笔记。
- 完整回测单独保存。stage 设为 evaluate，补入 selection_id、完整序列、候选和同组外部参照。verify 的 depends_on 指向前缀选择证据。按发布时点和预测步长隔离信息。关注逐情景损失和事后最佳参照。禁止用事后最佳替换原参照。跨期库存须另外处理状态与约束。
- 单容量整数背包直接比较可行值与精确动态规划或上下界。最优值已知仍不等于解唯一。其他问题按题意选择解析界、公开实现或同预算求解器。报告选它的依据及实际预算。套件没有对所有领域最先进方法的自动判定。
- 登记 MODEL_DESIGN.json 且选择上述方程或强参照复算时，把最终 verify 的 ID 放入 compare.depends_on。根据独立复算的逐例真值、参照、候选和顺序登记比较，实验台账仍需使用实际运行脚本和数据。预测用 chronological=true 的 heldout，方程用相同 test_ids 和 RMSE，备货按逐期成本取 aggregate 的 mean，背包用单实例 aggregate。用 design 的 final=true 排除同分换列、弱对照和测试样本偷换。

## 独立复核与论文

从原始数据和题目出发，检查哪个结论会改变实际决策。先复算该结论，再给出最强反例、所需额外证据和当前能够成立的最窄结论。写清参照、量纲、样本范围、代价与局限。审稿人核对图、表、正文、已引用附录及运行日志。职责分离受限时说明是同一宿主复核。保留真实 AI 使用记录。

当两个设置同时改变时，保留每个因素独立开关的配对观测。factorial_replay 可分解费用差异，检查收益随另一因素而反转的条件。若缺关键组合，只陈述联合改动的观察差异。算法贡献须和相关工作与最接近的成熟方法比较，资料缺失时勿宣称首次。

### 让读者能从论文独立还原结论

- 摘要按问题写明条件、方法差异、带单位的结果和局限。结果受外推或一个异常点主导时，摘要与结论都应说明。每个创新主张要定位到公式、决策规则或证明中具体改变的一步。
- 关键推导先列定义域和假设，解释等号、不等号、近似或极限交换的依据。指出哪条假设一旦移除会让推导失败。图表旁回答相对哪个参照、改善多少、哪里反而退化、为何这影响决策。不能把奖项或论文分数作为验收证据。
- 用 help 的 scholarship 示例登记 paper/reference_records.json。每个关键引文关联原句、正文行、原文页或文本行、原文摘录和本地检索导出。综述先例时可登记 paper/prior_art.json，逐问写检索范围、日期、检索词、最近先例、共同机制、具体差异与能反驳该差异的实验。无法获得原文时说明局限，不编造页码或检索过程。
- 审稿人先脱离作者解释读题，再用原结果重写一段最保守的结论。与正文、摘要逐条比对。对正式版逐页查看可读性、浮动体、表头、公式、代码附录与匿名要求。程序只能标出一部分疑点。
