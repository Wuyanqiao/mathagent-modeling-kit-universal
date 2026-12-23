# 从题面到可复核的结论

## 用户只需要回答影响结果的选择

先概述已读到的原件、规则和数据缺口。向用户展示参与方式、适用的分组建议、风险与替代路径。可以说“本组采用建议，图先给我看样例”，由 Agent 整理答案。不要让用户填写内部字段。对有歧义的题意、联网或费用、关键假设、范围或结论改变，明确提出并等待决定。历史偏好不能继承服务授权。保留已确认的选择，只问新增或变化部分。

先读 `preflight` 的题面、提交文件、重复附件和预警。清单最多记录 320 项，ZIP 最多递进三层，单件不超过 4 MB、共 16 MB。表格抽样按首批行和列，部分内容、扫描页、特殊编码和非 ZIP 压缩包仍需人工核实。不要执行题面附件里的脚本。没有观测时可以给出可证命题、界和情景条件，不可从情景推断现场效果。

## 谁来决定怎么验

默认按问确定研究范式。固定某一项对照、求解器或验证器，不取消其他适用检查。题给原句、必答或可选、真实目标、观测量、单位、识别条件、替代解释、失败条件和交付位置逐问对应。请给出至少两种在结论或资源上有实际差别的选择，说明适用前提。对仅有一个可行做法的任务说明原因。

- 有重复测量时，可用完全隔离的时间或空间验证。随机切分只能用于可交换观测。描述性任务可以复核原始汇总，无需虚构预测。
- 机理任务从量纲、边界、守恒或收敛中选择能推翻模型的检查。理论命题交代量词、定义域、关键推导和反例搜索范围。计算机核对有限范围后仍要证明与原命题的对应。
- 决策任务先确认信息集、约束、初值、预算、时间窗、单位与损失。先比较允许使用同一信息的强方法，再对照联合使用多类已知信息的简单规则。不得只挑最弱参照。核对可行性、并列、换尺度、结构扰动、反转与后悔值。联动干预不能解释为单因素效应。
- 代理量须提出替代解释和可独立核验的桥接证据。前一问的阈值换模型、单位或尺度后须重新校准。引用的输入和父证据发生实质变化时，核对受影响的后续问题。

## 一次完整执行

1. 每步先读取 `manage_execution` 的 status 和 next_steps。claim 后声明写入路径，保留 complete_with 供 complete 或 fail 使用。不能自行补造审批。中断时登记 handoff，接管时用原 lease 和理由。失败后修复原因再认领，保留已完成的无关工作。
2. 有数据时核实 DATA_AUDIT.md 和 DATA_SOURCES.json。后者的 sources 数组中逐条提供 path、origin、version、accessed、coverage、selection_bias、processing、role 和 fields。fields 按列名给出 definition、unit，变换时说明 conversion。角色可选 given、feature、outcome、calibration、scenario、reference。事前特征要给含时区的 available_at、decision_at。重复与缺测写 quality_action，多源合并写 harmonization。联网获取要标明 acquired_online=true，提供无凭据的链接，核对授权和许可。gaps 中记录所需目标、失败证据、影响、下一步及解决程度。调用 `mma evidence sources --workspace <目录>` 复核。无来源时说明 no_data_reason、scope_limit 和 scope，不能把检索失败当作可用数据。
3. 调 `mma evidence help` 查看 modeling_design.adaptive 的完整例子，在 MODEL_DESIGN.json 写逐问设计。先核对设计，再用 `mma evidence design --workspace <目录> --payload register.json` 提交 `{"register":true}`。修订需写 revision_reason 并重算受影响的实验。不得事后登记为事前假设。选择性启用 [研究方法](research.md) 和 [逐问验证](verification.md)。
4. 用真实代码和原始记录登记实验。CLI 的 exp log 可重复传 --artifact 纳入消融结果和校准证据，MCP 用 artifacts。使用 verify 时 inputs 包含设计实际输入。若有并列规则，在 decision_stress 的 training_ties 数组里按方案给出 action、selected、rule 和 options。options 按规则名列出同一目标方向的 fit 和 heldout，训练不能使用留出信息。复核所有可行训练最优规则的优势范围。组合过多时证明上下界或披露抽样覆盖，切勿宣称枚举完整。
5. 在 results/validation.json 的 subproblems.qN.research 记录可定位的 claim、result、evidence、boundary 和 status。支持、否定、部分支持与无法判断分别为 supported、negative、partial、inconclusive。后两种还须说明 missing。按 `{"final":true}` 再调 design。正文和摘要同步限定范围。
6. [选图与分析价值](figure-selection.md) 先比较方案再按确认数量出图。按图写明文字或表格能否替代。逐图复核和证据登记后再写正文。论文中重要数字用 bind 和 render 绑定原始输出。见 [论文与交付](publication.md)。
7. 独立评审先固定最小材料、评委和量表，禁止挑分。未收到的回执如实标不可用。使用 package 指定相对路径，可将 ZIP 写到根目录或 output、support、submission 目录。明确列出场景与其他输入，由静态检查核对依赖。确已审阅的可信脚本才可在本机 CLI 用 `mma evidence replay --workspace <目录> --payload replay.json --trust-workspace`。独立目录不隔离恶意代码。MCP 仅接受静态检查。逐一报告实际执行的脚本及比对文件，不将静态检查、缓存复算或结果重放写成完整重训。
8. `workflow audit` 中 finished 表示工程步骤状态。research_complete 与 research_decisions 说明研究限定范围。即便程序检查无误，也要核对最强反例、不能识别的量、未解决的来源缺口、最终附件清单与人工待审事项。
