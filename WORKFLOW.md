# 从确认需求到交付

用户只需在对话里说出偏好。下面的字段和命令用于实现 Agent 对接、排查问题和在本地复现。Windows 解压目录可用 `.\mma.cmd` 替换 `mma`，已安装命令行入口时直接用 `mma`。

## 先看范围，再选参与程度

完整竞赛先取 `get_startup_checklist(summary=true)` 和 `get_credential_guide`，需要单项细节时用 `browse_capabilities` 或 `browse_figure_gallery`。命令行可使用以下只读命令。

```sh
mma intake --summary
mma intake --json
mma config list
mma capabilities modeling --limit 10
mma figure catalog palettes --limit 54
mma capabilities --check
```

| 模式 | 对话过程 |
|---|---|
| `recommended` 集中推荐 | 给出全部适用项目的推荐值和后果，用户确认后再接受 |
| `grouped` 分组配置 | 建议使用。每次只问当前组，允许展开、看示例、返回及只改几项 |
| `expert` 专业自定义 | 展开全部适用项，允许点名算法、配方和每张图的具体要求 |
| `history` 历史偏好 | 在 `history_from` 指定已确认的本地工作区。核对变化，重问赛题、数据、授权和图名 |

八组依次核对赛题与规则、数据与授权、建模与验证、资源与协作、数据图、图示与插画、论文写作、服务与交付。详细字段见[自动生成的能力目录](CAPABILITIES.md)。只有满足条件的字段才需要回答。

例如用户只说“建模这一组接受推荐，但我偏向经典模型”。把下列内容与已有答案合并，调用 `mma intake --answers answers.json --json` 或向 MCP 传 `answers`。

```json
{
  "control_mode": "grouped",
  "accepted_groups": ["modeling_and_validation"],
  "model_preference": "classic"
}
```

只同意某几个建议用 `accepted_fields`。每轮读取 `errors`、`missing` 和 `confirmation.ask_next`。切换赛制、交付形式或图型后重新核对条件项。保留用户主动指定的值，拒绝把沉默当成接受。只在用户听完剩余项目并同意全部推荐时使用 `use_defaults`。最后回显 `confirmation.items` 的值和来源、赛制固定项、后续判断条件和取得的授权。等用户明确同意后再置 `confirmed=true`，检查 `ready` 并执行 `mma init ./contest --intake answers.json`。不要把密钥写入答案或工作区。

## 逐图决定要比较几种表达

用 `mma figure studio menu` 查看选择，用 sample 把偏好应用于合成样本。确认后在真实表上 consult，比较研究价值与适用条件。内置设计可 render，原创建图用 proof。查看彩色与灰度实图后 accept，用户挑选后登记 figure review。编译后用 page 逐幅核对落版。完整载荷和检查要求见[科研制图实操](skills/pack-modeling-core/math-modeling-orchestrator/references/figure-studio.md)。


先看[新版版式总览](assets/gallery_guides/styles_v2.png)，需要放大比较时打开[逐张版式卡](assets/gallery_guides/style_cards_v2/)，再看[新版色卡](assets/gallery_guides/palettes_v2.png)，允许用名称、编号和行列选择。浏览图库不会绘制赛题数据。给已确认图名传入 [README 逐图示例](README.md#从用户确认到选中定稿)中的 `figures`。允许每张图指定 `purpose`、`data_source`、`paper_location`、`data_profile` 与 `series_count`。未点名的图始终只出一种。指定的总数包含最终选中的一种。多种格式共用一个编号。旧版 `figure_variants`、`variant_targets` 只在没有逐图计划时使用。

举例将以下参数存入 `visual.json`，执行 `mma figure inspect --payload visual.json`。返回配色对比度、灰度和色觉风险提示，以及数据与图型的适配建议。

```json
{
  "palette": "ocean",
  "series_count": 3,
  "data_profile": {"kind": "distribution", "min_group_n": 4},
  "chart_types": ["小提琴图", "箱线图"]
}
```

也可用 `reference_image` 给出用户选定的本地图片，核对建议的版式及颜色后写入问卷。低样本量、时间间距不规则等提示应由制图者结合数据处理。切换已选图型前先征得用户同意。使用 `mma figure recommend 趋势 --workspace ./contest --figure-name fig_q1_result --json` 查阅具体目标。用户选定后用 `mma figure pick-variant fig_q1_result 2 --workspace ./contest` 登记定稿。

### 读懂图库里的数量

274 条配方各有独立绘图示例和本地缩略图。选用多个候选时仍须根据真实数据区分图型、数据编码与表达目的。

期刊配方 `journal #149` 至 `journal #156` 分别演示空间点阵、国内投影、双层图和全球点位。世界地图可在工作区提供 `data/world_countries.geojson` 或 `data/world_land.geojson`。输入为经纬度坐标，分国着色需有匹配的 ISO_A3 等代码。缺少边界时显示带说明的经纬网和点位。示例点位和数值只用于演示，正式制图需使用已核对的地理数据及边界。

## 调度与恢复

进入项目目录。CLI 的 `--payload` 可读 JSON 文件或用 `-` 读标准输入。MCP 可用 `manage_execution` 传 `workspace`、`action` 和对象 `payload`。命令行示例依次为查看计划、认领、提交和核对。

```sh
mma workflow status
mma workflow claim --payload claim.json
mma workflow complete --payload complete.json
mma workflow audit
```

| 操作 | 参数与责任 |
|---|---|
| status | 查看 ready、上游依赖、验收要求、未完成原因和剩余预算 |
| claim | 如 `{"task":"analysis","owner":"lead","outputs":["SUBPROBLEM_DAG.json"]}`。用 inputs 指明只读文件，用 outputs 补充计划外的写入路径 |
| complete | 真正完成工作后提交 `{"task":"analysis","owner":"lead","lease":"领取时返回的值"}`。套件读取磁盘产物并验证 |
| approve | 只有用户确认当前结果后，才提交 task、confirmed 为 true 和 rationale |
| build | 编译阶段用 task 为 compile、owner 和 lease，在本机编译并验收 |
| fail | 用 task、owner、lease 和 reason 记录失败，保留重试历史 |
| handoff / takeover | 交接时给出 reason。接替运行中任务时给出 task、新 owner、previous_lease 和 reason |
| resume | 重新检查变动。当前状态丢失或损坏时从摘要校验通过的检查点恢复，原运行任务需要重新领取 |
| audit | 只读核对任务与各项要求，查阅 unmet、requirements 及 evidence 中的缺项 |

`.mh/confirmed_plan.md` 和同名 JSON 保存确认单。`execution_plan.json`、`task_graph.json` 和 `state.json` 分别记录验收规则、依赖关系和执行状态。`checkpoints/` 与 `handoff.md` 用于换人续跑。输入与产物的摘要变化会标记受影响任务。已失效的上游应先复核。工作流约束通过套件认领的任务，宿主仍负责执行脚本、分派代理及停止旧进程。文件系统没有被强制锁成只读。旧工作区需先核对已有确认单，再用 `mma workflow initialize` 建立兼容计划。更换配置前先确认差异。

## 逐问确定验证方式

新建项目默认按目标选择证据，参见 [可执行的步骤、输入字段和限制](skills/pack-modeling-core/math-modeling-orchestrator/references/evidence-workflow.md)。基准策略与验证方式都选用明确的旧选项、逐问未显式指定研究范式时沿用原协议。已有工作区按原确认单继续。

启动时提供用户给出的题面和数据目录。确认前只做有限的只读抽样，不能把 preflight 当成完整数据审计。检查题面识别出的提交文件、工作表及模拟条件。遇到扫描件、专有格式、规则版本不明等情况，把须核实的具体问题列给用户。给建议前先解释影响，明确采用后才能填入 accepted_groups 或 accepted_fields。

例如两问任务，可把以下片段合入已有答案。保留未解决的问题，展示最终确认单前不要设置 confirmed。

```json
{
  "problem_scope": "1,2",
  "subproblem_plans": {
    "q1": {"validation":"proof","baseline":"exempt","reason":"推导充分条件，需独立检查边界与反例"},
    "q2": {"validation":"paired_forecast","baseline":"strict_arena"}
  }
}
```

[总控步骤](skills/pack-modeling-core/math-modeling-orchestrator/references/full-workflow.md)说明开工、选图与恢复方式。[验算指南](skills/pack-modeling-core/math-modeling-orchestrator/references/verification.md)说明各类验证文件、正式测试日志和数值绑定。用 `mma evidence verify --payload verify.json` 在工作区复核。先看反例和警告，再决定能写到哪一步。同一组观测的误差比较无法证明模型普遍更好。

## 验证方案是否有独立贡献

问卷中 model_depth=advanced 表示预先逐问登记假设、对照和有实际意义的改进门槛。model_preference=innovation 还需核验消融和不利工况。混合题可在 subproblem_plans 下给单问指定 contribution 为 comparison 或 ablation。证明题可按已确认的理由免除基准。自适应流程要求预登记。只描述现象或纯证明时，说明基准不适用的原因并给出相符的反证或复核条件。

1. 先用 `mma model recommend` 取研究思路。看清假设、强参照和反例条件。必要时指定模型域，避免把问题中的一个词当成建模目标。
若选择精确证书，建模阶段锁定待证命题。选择模型发现或强参照回测时，先确认留出策略，开发数据完成选式后再提供最终观测。独立验证证据须与同一问的实际对照关联。正式模式下由用户核对原始回执，归档模式仅能检查现有日志。

2. 参考 [研究设计指南](skills/pack-modeling-core/math-modeling-orchestrator/references/research.md)，用校准集运行 `mma evidence diagnose --payload diagnose.json`，在 modeling 阶段用 `mma evidence design` 核对 MODEL_DESIGN.json。求解前固定主指标、对照与改动。
3. 按 `mma evidence help` 的 innovation 示例登记逐次输出，并在独立案例上 compare。提交给 design 的 payload 为 `{"final":true}` 时，将以完成的比较复查改进方向、对照编号和改进门槛。未达标也要保留实测结果。用 quality 检查论文主张。

## 从原始输入核对到论文

用 `mma evidence help` 查看可执行参数示例。对应 MCP 为 `manage_evidence`。登记时通过 `--payload` 提交各步骤的 JSON。

1. 用 artifact 登记原始文件、清洗过程、参数和结果，用 depends_on 关联上游。有比较任务的实验台账应记录每问的基准和候选、真实代码、数据文件和指标。
2. 用 compare 在同一组样本上复算比较。预测任务检查训练与测试划分，非预测任务可提供逐项数值及聚合方式。主张改进时补充实际消融结果。比较本身无法证明学术首创。
3. 用 artifact 登记正式图、来源、脚本、用途与引用位置。用 claim 登记摘要、正文或结论中的指标原句与计算关系。用 trace 查询依赖，数据变化后用 audit 检查过期记录。
4. 按 `.mh/writing_plan.json` 组织论文。参考范文仅读取结构，PDF 无书签等情形需人工核对。用 review 核对本地论文与文献记录，另行确认原文真实性、数学论证与赛制要求。
5. 交付前检查 `mma workflow audit`。缺失的比较、图表、审批、审稿或强制验收不能当成已完成。不要将未复核的数字或未经用户选择的候选写入最终稿。

开发者改动能力定义后，运行 `python scripts/build_capabilities.py` 更新目录和总控入口，再用 `mma capabilities --check` 核对。
