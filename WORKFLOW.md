# 从确认需求到交付

用户只需在对话里说出偏好。下面的字段和命令用于实现 Agent 对接、排查问题和在本地复现。Windows 解压目录可用 `.\mma.cmd` 替换 `mma`，已安装命令行入口时直接用 `mma`。

## 先看范围，再选参与程度

新任务先取 `get_startup_checklist` 和 `get_credential_guide`，需要单项细节时用 `browse_capabilities` 或 `browse_figure_gallery`。命令行可使用以下只读命令。

```sh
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

先看[版式样例](assets/gallery_guides/styles.png)与[色卡](assets/gallery_guides/palettes.png)，允许用名称、编号和行列选择。浏览图库不会绘制赛题数据。给已确认图名传入 [README 逐图示例](README.md#从用户确认到选中定稿)中的 `figures`。允许每张图指定 `purpose`、`data_source`、`paper_location`、`data_profile` 与 `series_count`。未点名的图始终只出一种。指定的总数包含最终选中的一种。多种格式共用一个编号。旧版 `figure_variants`、`variant_targets` 只在没有逐图计划时使用。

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

274 条配方各有独立绘图示例和本地缩略图。运行 `python benchmarks/render_gallery.py` 可逐条用演示数据绘制并检查非空画布。追加 `--thumbnails 新目录` 可重新导出全部 WebP。测试还会忽略随机种子和导出文件名比较语法树。选用多个候选时仍须根据真实数据区分图型、数据编码与表达目的。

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

## 从原始输入核对到论文

用 `mma evidence help` 查看可执行参数示例。对应 MCP 为 `manage_evidence`。登记时通过 `--payload` 提交各步骤的 JSON。

1. 用 artifact 登记原始文件、清洗过程、参数和结果，用 depends_on 关联上游。实验台账应记录每问的基准和候选、真实代码、数据文件和指标。
2. 用 compare 在同一组样本上复算比较。预测任务检查训练与测试划分，非预测任务可提供逐项数值及聚合方式。主张改进时补充实际消融结果。比较本身无法证明学术首创。
3. 用 artifact 登记正式图、来源、脚本、用途与引用位置。用 claim 登记摘要、正文或结论中的指标原句与计算关系。用 trace 查询依赖，数据变化后用 audit 检查过期记录。
4. 按 `.mh/writing_plan.json` 组织论文。参考范文仅读取结构，PDF 无书签等情形需人工核对。用 review 核对本地论文与文献记录，另行确认原文真实性、数学论证与赛制要求。
5. 交付前检查 `mma workflow audit`。缺失的比较、图表、审批、审稿或强制验收不能当成已完成。不要将未复核的数字或未经用户选择的候选写入最终稿。

开发者改动能力定义后，运行 `python scripts/build_capabilities.py` 更新目录和 总控入口中的任务表和公共约定，再用 `mma capabilities --check` 和 `python -m pytest -q tests` 验证。历史赛题验证范围见[离线回归说明](benchmarks/contest_cases/README.md)。

## 怎样复验

在解压目录运行下面的命令。整库渲染只运行套件内置示例，需具备完整的绘图依赖与中文字体。

```powershell
.\mma.cmd capabilities --check
.\runtime\python\python.exe -B -m pytest -q tests
.\runtime\python\python.exe -B benchmarks/render_gallery.py
.\mma.cmd setup --check
```

| 验收范围 | 判定依据 |
|---|---|
| 接口一致 | 启动字段、CLI、MCP 参数、图库、技能说明和生成目录之间的缺口列表为空 |
| 全库绘图 | 逐项读取代码，使用本地绘图函数完成小尺寸 Agg 渲染，输出非空画面。独立核对缩略图格式、解码和尺寸。印刷尺寸、文字避让和投稿规范需另验 |
| 写入权限 | 只有被点名的图允许多个图型，旧凭据不可提交，未授权的外部操作和跨任务写入在对应测试中应被拒绝 |
| 离线预测 | [代码交付测试](tests/test_offline_delivery_v2.py) 从八期合成序列的前五期预测后三期，独立复算基准和改进误差，走完所选阶段。改动原始文件后原交付应失效 |
| 案例和文档 | [历史题测试](tests/test_contest_cases_v2.py) 覆盖两道第一问。[统计与科学计算测试](tests/test_science_cases_v2.py) 使用可核对数据。[编译测试](tests/test_document_delivery_v2.py) 编译中英文短样稿并读回 PDF。实际论文另需安装相应模板依赖 |

复核一条配方可用 `python benchmarks/render_gallery.py "journal #79"`。加 `--thumbnails 新目录` 可以另存示例缩略图。更新随包缩略图时调用 `scripts.build_recipe_thumbnails.refresh_index()` 同步目录版本与图像尺寸，再运行 `tests/test_recipe_thumbnails.py`。这些命令不会向竞赛项目写入候选图。
