---
name: math-modeling-orchestrator
description: 数学建模通用套件。处理完整竞赛或单独审题、建模求解、科研绘图、图示、论文写作、审稿、编译交付。仅在明确的数学建模或指定本套件的任务中使用。
---

<!-- MMA2:BEGIN -->
## MathAgent 通用执行约定

| 任务 | 适用需求 | 按需读取 |
|---|---|---|
| full | 完整竞赛或继续已有项目 | `references/full-workflow.md` |
| analysis | 审题、统计选题、方法推荐 | `comp-prob-analysis`、`comp-stats-topic`、`comp-modeling` |
| solve | 数据处理、编程求解、独立验证 | `comp-code`、`comp-modeling`、`comp-stats-analysis` |
| plot | 独立绘图、配色、Nature 数据图 | `paper-figure`、`nature-figure` |
| diagram | 流程图、架构图、插画、三维机制图 | `paper-figure-html`、`paper-figure-drawio`、`mermaid-diagram` |
| writing | 撰写论文及套用模板 | `comp-paper-zh`、`comp-paper-en`、`comp-paper-huawei-zh`、`comp-paper-zh-docx`、`comp-paper-en-docx`、`comp-paper-huawei-zh-docx`、`format-profile`、`docx-template-map` |
| review | 独立审稿、校验论文、检查证据 | `quality-check`、`docx-format-check` |
| compile | 编译、格式检查和交付 | `comp-compile-zh`、`comp-compile-en`、`docx-format-check`、`format-profile` |

- 新竞赛先用 get_startup_checklist(summary=true)、get_credential_guide、browse_capabilities。先选分组、集中、专业或历史模式。按 confirmation.ask_next 核对 赛题与规则 → 数据与授权 → 建模与验证 → 资源与协作 → 数据图 → 图示与插画 → 论文写作 → 服务、验收与交付。说明 preflight 只读抽样、指定文件、仿真与逐问 subproblem_plans。允许展开、示例、返回。回显每项来源、警告、待定条件与外部授权。仅经同意填 accepted_groups 或 accepted_fields。等最终确认再建项目。未经允许不联网、不传数据、不付费。
- 选题、文献、逐问共创、仿真和导出按阶段读 references/project-options.md。续跑 manage_execution status，按 ready 和读写范围 claim，凭 owner 与 lease 提交 complete。上游只读，需批准时等用户。中断用 handoff / takeover。数据、实验、断言用 manage_evidence 登记。先核来源再冻结研究设计，按 references/evidence-workflow.md 查细节。
- 按 references/research.md 用 recommend_modeling_methods 的 research_strategy 找强参照和反例。深入推导先核 MODEL_DESIGN.json，用 design、diagnose、compare 区分假设与贡献。逐问读 references/verification.md，查 help，再用 verify。预测隔离未来数据，物理查量纲守恒收敛，优化回代全部约束，证明检查论域与反例，仿真明示边界。保留负结果。不能拿最终留出挑模型。
- 绘图需求组主动用 figure_studio menu 展示版式、色卡、original_examples。browse_figure_gallery 和 inspect_visual 查全库和参考图。sample 只用合成数据。确认读者问题、单位、印刷宽度、参考偏好、组别颜色。按 .mh/figure_plan.json 和 figures 逐图确认 variants、types，默认只出一种。多个版本等用户选择。仅 triplet_required 或 triplet_plus_eda 要求三角色。
- 核心图先读 references/original-figures.md、references/figure-selection.md。按数据字典核实角色和分母，在实表上 consult，查 evidence、discovery、support_checks 和 inventions。复算反例，比较表格或不画的价值。按 references/figure-studio.md 用 render 或 mathagent_kit.author.draw 创作。独立绘图走 standalone，已有项目外部成图可用 proof。实看彩色与灰度，重绘后再 accept，figure review 绑定依据。编译后用 page 看入稿效果。看不到就保留待审。TikZ 读 references/tikz.md。
- 写作交付读 references/publication.md。bind 与 render 关联正文数值。独立审稿与 AI 说明读 references/review.md，另开隔离会话，冻结意见再揭盲。交付前 quality、workflow audit 核对 unmet 与 evidence，package 后查依赖。严禁虚构结果、引用、证明或审阅，工程分不能代替数学评价。
<!-- MMA2:END -->

# 数学建模总控

先确定交付范围。用户只需调用本入口，内部指南不单独注册。所有路径相对本文件，指南内的配套文件相对各自指南。只读当前步骤需要的指南，不要一次加载全部文件。用 `mma doctor` 排查环境。

- 完整竞赛按 full 执行。已有工作区先核对 `.mh/writing_spec.json` 中的 `intake.confirmed`，沿用已确认的决策。
- 独立任务用 `browse_capabilities(section="routes")` 或 `mma capabilities routes` 选择任务。多项需求取相关字段的并集。用 `get_startup_checklist` 或 `mma intake --json` 查问题与可选值，只问对应 `parameters.fields` 中适用且未确定的事项，不套用完整竞赛必填项。先确认输入、输出、限制与选项摘要，再执行。无需新建竞赛工作区，不要求运行其他阶段。若操作依赖已有项目，先确认项目路径。
- 表中模块名对应 `modules/<模块名>/GUIDE.md`。写作按照比赛、语言和格式只选匹配的指南。绘图先选版式引擎，图示按编辑格式选引擎。指南中的工作区规则仅适用于已有项目。未经授权不调用付费服务、不上传数据。只询问信息时直接回答。


## 摘要与决策页

摘要和决策简报只能从已核验正文抽取。需要五要素摘要或 Memo / Letter 时，先读 \`references/editorial.md\`，再用 manage_evidence 的 editorial 操作。先 sources，再 synopsis 或 proof。看完彩印、灰印和可编辑文件后才 accept。正文、单位或证据变化要重新出样。
