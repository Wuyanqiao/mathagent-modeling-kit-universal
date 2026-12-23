# 复核每一问

先明确要反驳的结论以及怎样才能反驳。检查独立性，防止验证程序从求解器读取一个布尔标记就宣布成功。优先用手算小例子、解析界、独立实现或未参与调参的实测数据。对上游结果做一次有意的扰动，确认复核能发现错误。只在临时副本上扰动。

需要评估套件跨题型能力时，读取 [L1–L6 题族隔离盲测](blind-exam.md)。题族划分、同预算对照、真人读图和 L6 论文材料门禁与普通工作区的工程回归分开统计。

在已确认工作区运行 **mma evidence help** 查看实时格式。复制 verification_inputs 中适用类型的结构，使用本题的实际观测、单位与精度，保存到结果目录。下面是传给 manage_evidence 的 verify 操作的 payload 结构，文件名随项目调整。

~~~json
{
  "id": "checkQ1",
  "subproblem": "q1",
  "path": "results/check_q1.json",
  "inputs": ["data/observations.csv", "code/problem1.py"]
}
~~~

将上述对象保存为 verify.json 后运行 `mma evidence verify --payload verify.json`。需多个检查时使用不同编号，换数据或脚本后用 trace 核对失效范围。

## 分层核对研究结论

自适应设计先按 [研究设计](research.md) 冻结。verify 的 id 与预登记 checks 一致，inputs 包含该问 data 的路径。先看 verification_status 与 limits。计算可复核、结构成立、数据适用、结论得到支持、决策稳健属于不同层次。证据回执的 ok 仅表明执行成功。即使有反例，也要保留结果。

| 检验 | 实际检查及限制 |
|---|---|
| sample_summary | 按样本复算统计量，核对来源表和样本代表性 |
| heldout、alert_coverage | 独立留出及覆盖率、告警与错分交叉，另核对校准样本、分组、发布时间和漂移 |
| zero_change | 输入相同时变化量应为零。还应提供真实变化的外部参照 |
| common_support | 检查组间支撑域、删减样本的描述性差异，另查选择机制与因果路径 |
| indicator_stability、allocation_rounding | 有效权重、重复指标、删项排名、取整膨胀、保底失活及最大余数并列结果范围 |
| decision_stress | 对照每个方案的预算和信息等条件，计算机会成本、次优间隙和排序反转。固定因素与联合风险分开核对 |
| structural_sensitivity | 对照每行实际变化与 vary 登记，找出跨阈值的扰动，检查关键因素漏测 |
| derivation | 保留逐步证明、边界及反例检索，须由独立读者复核。可形式化时用 proof_certificate |

在 `results/validation.json` 的 `subproblems.qN.research` 给出 status、result（结论文件的相对路径）、claim（该文件中的原句）、boundary、evidence（全部预登记核验编号）。status 可用 supported、negative、partial、inconclusive。部分或证据不足的结果写 missing。核验结果与论文数字用 bind、claim 绑定，明确哪些仅是局部现象、建议性试验或需要人工核实的假设。交付前用 design 的 final 模式复验，只报告系统实际检查的范围。

| 任务 | 适用的复核 | 审稿人仍需核对 |
|---|---|---|| 灵敏度与稳健性 | sensitivity 必须提供 OAT 或全局指标，并在正式交付启用 strict 门禁时同时登记条件扰动、逐期删除或等价压力结果。逐年删留出只表示评分样本删除，必须写清后续历史是否仍可用 | 删除规则、发布时点、修订值、阈值来源和是否重新估计参数。一个最小值不能替代逐期结果表 |

| 反演 | inverse_fit 对前 fit_count 条观测按 sigma 加权，在参数边界内拟合，剩余观测只验证。需要 NumPy 和 SciPy | 灵敏度矩阵病态、测量噪声及物理边界。局部可识别性无法保证全局唯一 |
| 移动控制体 | moving_balance 以 x^dimension/dimension 为体积坐标，逐格核对扫掠量、面通量与源项 | 确认通量方向、参考系、时间积分及绝对物理体积的比例常数 |
| 在线搜索 | mission_replay 回放移动、扇区观测、行动与截止条件，核对全部目标 | 仅限本地几何场景。不得代替协议执行或平台日志 |
| 储能及跨期调度 | storage_dispatch 按正购负售约定复算功率、效率、跨期库存、最终费用。scenarios 下检查相同信息历史的动作和等权经验尾部成本 | 核对信息发布时间、场景相关性与覆盖期。抽样日须说明外推条件 |
| 因素影响分解 | factorial_replay 对齐 2 至 8 个开关的全部组合，逐例核对编号，报告平均贡献、两两交互和反转场景 | 必须实际执行全部组合，保留场景级输出。差额分解不提供因果识别 |
| 热、质、能量传递 | continuous_system 按区间核对状态与净变化。mesh_refinement 固定同一物理量，用至少三层等比网格核对观测阶和外推误差 | 温标、参数量纲、移动边界的通量和几何项。单独改变空间与时间步长。检查非单调收敛及实测外部验证 |
| 连续区域覆盖 | rectangle_coverage 核对静态闭圆并集覆盖矩形。未覆盖返回反例，细分预算耗尽仍不确定就保留未证结论 | 曲线运动、遮挡、噪声和时延另证。网格命中不能推出连续保证 |
| 控制协议与仿真 | simulation 核对全体 episode。正式或归档用 source=official，inputs 绑定真实日志，逐案核对 case_id、success 和 run_id 或 receipt_id | 区分定位、执行与完整任务成功，保留超时、失败分母和平台限制。正式测试及不可解析的归档须由用户核对原始回执。按返回的 decision_id 记录复核依据，Agent 不得代签 |
| 在线预测与调度 | temporal_holdout 检查拟合、发布时间和决策边界。paired_forecast 用同一批目标回算模型、对照和末值预测的 MAE | 特征真实生成时刻、未来泄漏、训练区间和滚动更新。抽样日无法单独证明全周期表现。分开检查预测误差、调度代价、储能边界和跨日衔接 |
| 线性与整数规划 | optimization 核对方向、可行域、整数性和目标值。提供 alternative_x 复核其他可行解。需要时用 solve 调用本机 SciPy HiGHS | 最优界、停止原因、间隙和多解性。局部可行、求解成功均不足以声称唯一 |
| 综合评价 | evaluation 回算给定归一化指标的加权得分和排序 | 正负向、权重来源、并列和权重扰动下的排名稳定性 |
| 精确证书 | proof_certificate 核对多项式恒等式、限定的非负与严格正性、线性规划最优性或不可行性。详见 help 的 proofs | 只接受 proved。反例、尚未证出、无效输入分开处理。附上题意映射，检查定义域是否被悄悄缩小 |
| 结构搜索与强参照 | model_discovery 和 baseline_arena 分阶段操作，读 [研究设计](research.md) | 选择阶段不可见最终测试结果，完整核对使用 depends_on 关联已冻结的本问前序证据 |
| 非稳态热网络 | physical_replay 对固定热容、线性导热、分段常值边界作独立推进，逐节点积分热流 | 复算误差与独立观测误差分列。无观测时只能报告数值一致性，不能外推到相变或非线性辐射 |
| 证明题 | 逐问给出前提、推导与反例搜索。在 results/validation.json 的 subproblems.q1 等项登记 proof 和 boundary_cases | 必要与充分条件、退化和等号情形。纯证明路线需列全题号，每问 validation=proof 或 proof_certificate，另填 baseline=exempt 并写明 reason，保留论证和独立复核两份报告 |

按 evidence help 中的 formula_probe 记录 PROBLEM_FACTS.json 的 derived_formulas 和实际工况探针，代入两个以上不同输入复算公式。另按 science_trace 记录结论对应的原始证据、时间窗与限制。核对脚本实际使用的变量、系数和单位。数值抽检不能确证模型结构。

## 从结果写入论文

- bind 指向真实 JSON、字段指针、求解脚本和有效小数位。例如结果文件 results/q1.json 的 cost 字段用 /cost，登记 id 为 cost。登记其他上游输入或 depends_on，单位写在正文。
- LaTeX 在导言区载入 \input{_generated/vars.tex}，正文写 \maVar{cost}。Markdown 在 paper/main.md.in 写 {{cost}}。调用 render 生成值。保留模板及脚本，不手改生成文件。
- 对摘要、正文和结论用 claim 登记实际原句、章节和依据。对百分比改进，通过 compare 的同批样本结果复算，零基线用绝对差。讨论失效情形，避免把实验相关写成因果。读回最终页面核对精度和单位。

### 证明证书与原题的对应

选择 proof_certificate 时在建模阶段预先把 formal_statement 写入 MODEL_DESIGN.json 的对应题号。它包含证书的 kind、method、变量、表达式及适用的 bounds、relation 或线性规划数据。去掉 terms、probes、margin 和对偶向量 y。证明某一原始解最优时保留 x。使用精确的整数或分数字符串，不能以近似小数替代。

用 verify 登记证书后，在 results/validation.json 的 subproblems.qN 中填写 certificate 证据 ID、相同的 formal_statement、bridge 题意与变量映射、proof 独立推导和 boundary_cases 边界核对。纯理论题还须将 RESULTS.md 和复核报告按依赖次序登记成两条 report。只有全部条件对应，才可把已证命题用于正文。人工证明路线同样要复核关键推导和边界，程序无法代读一般性证明。
