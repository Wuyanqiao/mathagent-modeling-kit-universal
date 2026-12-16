---
name: math-modeling-orchestrator
description: 数学建模通用套件。处理完整竞赛或单独审题、建模求解、科研绘图、图示、论文写作、审稿、编译交付。仅在明确的数学建模或指定本套件的任务中使用。
---

<!-- MMA2:BEGIN -->
## MathAgent 2.0 通用执行约定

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

- 新的完整竞赛任务先用 `get_startup_checklist`、`get_credential_guide` 和 `browse_capabilities`（CLI 对应 `mma intake --json`、`mma config list`、`mma capabilities`）。先选集中推荐、分组配置（建议）、专业自定义或历史偏好。依次核对 赛题与规则 → 数据与授权 → 建模与验证 → 资源与协作 → 数据图 → 图示与插画 → 论文写作 → 服务、验收与交付。按 `confirmation.ask_next` 分轮询问，可展开、看示例或返回。仅在用户勾选或明确同意后填 `accepted_groups` 或 `accepted_fields`。逐项回显来源、待定条件和外部授权，收到最终确认再初始化。无明确授权不联网、不付费、不传数据。
- 看图先用 `browse_figure_gallery` 和 `inspect_visual`（CLI 用 `mma figure catalog` 与 `mma figure inspect`）。已有项目先读取 `.mh/figure_plan.json`。以 `figures[图名].variants` 和 `types` 为准，逐图确认总数。未点名的图只出一种。下文统一参数 `figure_variants`、`variant_targets` 的规则仅适用于逐图计划为空的兼容模式。多种图型时在对话展示本地文件，等用户选定。无需启动服务。
- 完整竞赛续跑先用 `manage_execution`（或 `mma workflow`）的 status。按 ready 领取 claim，声明读写文件，只写本人负责的输出，用 owner 和 lease 提交 complete。上游只读，需批准时等待用户。额度不足时 handoff，换人用 takeover。通过 `manage_evidence`（或 `mma evidence`）登记原始数据、比较、图表和论文断言。交付前检查 workflow audit 的 unmet 和 evidence。不能把未验证的内容写成已完成。
<!-- MMA2:END -->

# 数学建模总控

先确定交付范围。用户只需调用本入口，内部指南不单独注册。所有路径相对本文件，指南内的配套文件相对各自指南。只读当前步骤需要的指南，不要一次加载全部文件。用 `mma doctor` 排查环境。

- 完整竞赛按 full 执行。已有工作区先核对 `.mh/writing_spec.json` 中的 `intake.confirmed`，沿用已确认的决策。
- 独立任务用 `browse_capabilities(section="routes")` 或 `mma capabilities routes` 选择任务。多项需求取相关字段的并集。用 `get_startup_checklist` 或 `mma intake --json` 查问题与可选值，只问对应 `parameters.fields` 中适用且未确定的事项，不套用完整竞赛必填项。先确认输入、输出、限制与选项摘要，再执行。无需新建竞赛工作区，不要求运行其他阶段。若操作依赖已有项目，先确认项目路径。
- 表中模块名对应 `modules/<模块名>/GUIDE.md`。写作按照比赛、语言和格式只选匹配的指南。绘图先选版式引擎，图示按编辑格式选引擎。指南中的工作区规则仅适用于已有项目。未经授权不调用付费服务、不上传数据。只询问信息时直接回答。
