# 从研究证据到正式送审

## 先确定适用条款

启动确认单登记 `contest_context`。示例为练习任务，队伍编号与签名留空。

```json
{"year":2031,"language":"en","mode":"practice","division":"open","problem":"D","ai_used":true,
 "rules":[{"year":2031,"kind":"problem","problem":"D","source":"data/task.pdf","locator":"p.3",
 "clauses":{"documents":["two-page memo for the board"],"require_toc":true,"total_page_limit":22}}]}
```

按赛事、年份、语言、组别、题号核对原文。只录真实可定位条款。勘误优先于当届通知，其次依次为题面、规则、模板、指南。遇到专项条款对通则有例外，核对限定词和生效日期。不得用过期指南覆盖专项要求，也不得将来源类型改高以压过冲突。读 `.mh/writing_spec.json` 中的 `official_rules`，逐项报告来源 `sources`、冲突 `conflicts`、未决 `unresolved` 和排除来源 `ignored_sources`。来源由用户或 Agent 提供时，必须另核原文真伪和完整性。若缺当前原文，列出待核事项，练习草稿可继续，正式验收不可声称已核准。

`practice` 为演练，`research` 为内部研究，`official` 为正式任务。正式任务必须确认真实授权的队号、题号、允许 AI 参与的工作范围、是否使用 AI、哪些工作由参赛队独立完成或主导及如何人工复核。不得代签、替团队勾选或隐瞒工具使用。若规则不允许代做核心任务，停止该项并说明允许的协助范围。按当届要求完成文内、文后、单独文件或支撑包披露，包括适用的版本、用途、交互、采纳修改及人工核验情况。披露不能补救违规代作。

## 以读者可以复核的证据分配篇幅

读取 `paper_audit` 的 `outline`。从题面必答项推导展示顺序，识别哪些证据改变最终结论，哪些可以复用。按证据量和影响调整篇幅。共享定义只写一次。优先补足推导、原始依据和最具挑战性的反例。抛开预设章节数、示例排版比例和固定文献数量。

- 交代决策者或研究对象、可观测量、目标和适用场景。区分给定、估计、借用、假设和情景参数。写明量纲、分母、参照期、估计过程、引用页码和变动范围。
- 从约束或机制导出关系。每个关键变换说明适用条件。推导区分等价、松弛和近似，写清误差、边界与无法推出的命题。代码输出不能代替证明。对反例、负结果、未识别效应或无优势结果给出造成差异的原因及处置。
- 预测说明时间切分和信息集。优化说明可行性、最优性或差距。理论给证明与边界。政策或情景分析说明识别目标和反转条件。读者应能在同一口径下重算主比较，并区分样本内表现、数值一致和外部证据。
- 原始输入、决策参数、关键中间量和替代方案若决定判断，应提供精简可复算表。单份论文须自足。注明随机算法、版本、种子、重复数及抽样规则。不要让评委去查本地日志。参考文献回到原文逐条核查支持关系。记录只放内部证据目录。
- 让摘要、正文、图表、结论、信函回答同一问题。分别检查正负号、单位、百分比和百分点、绝对损益和相对变化、抽样胜率和真实概率。面向指定受众写清动作、成本、适用条件及何时暂缓。免责声明后给能执行的检验、补充数据或保守方案。

## 成稿与支撑材料

按真实渲染页逐页检查首页、目录、正文、文种、文献和附录。分别报告总页和计入范围。附录或 AI 报告仅在规则明确允许时豁免。对照最终缩放的图中文字、图例、边界、公式、引用和链接。宏动态构造路径、文字转曲、栅格页或双阅读器结果不一致时，回看最终页面。Word 刷新字段并另导 PDF 复核实际分页。单独交的附档和压缩包内 PDF 同样需要核查。

将正式别名文件放在 `submission/`，按规定文件名从已审稿复制。另存研究证据和获准提供的支撑材料。列明平台、依赖版本、执行顺序、输入权限、随机性及留存限制，确认附录与实际源程序匹配。不要将临时命令、评审记录、缓存、凭据或未授权数据混入。通过 `mma evidence replay --workspace . --payload replay.json` 做静态核对。最小载荷为 `{"mode":"static","archive":"support_materials.zip"}`。

已核读且获准在本机执行的脚本可以改用下列载荷，在上述命令追加 `--trust-workspace`。仅在本地 CLI 使用。临时解包目录无法隔离文件、网络或恶意代码。不要执行陌生脚本。

```json
{"mode":"full","archive":"support_materials.zip","scripts":["code/solve.py"],"inputs":["scenario.json"],
 "expected":{"results/a.json":{"atol":1e-7,"rtol":1e-6}},"timeout":120}
```

先给出数值容差理由，按实际核实范围登记 `full` 全量、`cached` 利用缓存、`replay` 仅结果重放。列出执行脚本、返回码、未复现步骤和不一致输出。核实脚本实际行为，不能仅凭声明模式认定完整重训。

## 盲审与揭盲

确定性核查、数学复算、作者自审、独立评委和揭盲复盘分别登记。运行 `mma evidence blind_review --workspace . --payload review.json`。示例展示字段，替换为真实材料、会话与型号。

```json
{"id":"round1","op":"prepare","files":["paper/main.pdf","data/problem.pdf"],"questions":["q1"],
 "reviewers":["A","B"],"author_session":"actual-writer-session","models":{"A":"approved-a","B":"approved-b"}}
```

1. 确认匿名材料和年度规则完整。可设置 `weights` 和 `weight_source`。无官方数值采用明确标注的模拟量表。命令只生成资料包，需宿主为每位评委启动独立新上下文，只提供返回的 packet，禁止附解题日志、其他评语或目标分数。先确认用户对模型、成本和材料外发的授权。
2. 收取真实评审。以相同 id 和 `op=receipt` 登记 reviewer、digest、status=reviewed、fresh=true、session、model、questions（各问定位及完成度）、recalculation、counterexample、alternatives、validity、limitations、eligibility、report、deductions。每项扣分含 cause、dimension、evidence 和 points。一个根因合并一次，保留证据和分歧。评委不可用时仅登记 reviewer、digest、status=unavailable 和 reason。不可静默换模型。
3. `op=status` 核对缺席及材料变动，收齐回执后 `op=freeze`，再用 `op=debrief` 附 analysis。不得按目标分重抽。任何材料变化须核对旧评审有效范围，再审说明 revision_reason。冻结结果仍可能缺评或过期，以 complete 为准。宿主须独立核实模型身份、会话隔离及真实复算。流程通过不代表学术结论成立。
