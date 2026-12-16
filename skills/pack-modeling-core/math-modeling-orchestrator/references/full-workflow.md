# 数学建模竞赛全流程总控（MathAgent Modeling Kit）

面向通用 Agent（Antigravity / DSH / Claude Code / Codex CLI / Cursor）的端到端数学建模工作流总入口。  
任务目标：**$ARGUMENTS**

## 0. 启动前必做：通用确认门禁与分批问答协议（绝不可跳过）

### 0.1 先区分「已初始化续跑项目」与「全新任务」

- **已初始化续跑项目**：若目标工作区已存在 `.mh/writing_spec.json` 且其中 `intake.confirmed == true`（且用户未显式要求重新初始化或修改配置），**直接尊重并沿用已保存计划**（包括 `preset`、`problem_scope`、`figure_style`、`diagram_engine`、`figure_types`、`figure_variants`、`variant_targets` 及外部服务授权等），不得从头重复发问；仅在用户主动提出更改或进入新决策点时针对变更项确认。
- **全新建模 / 绘图 / 写作任务**（无论通过本总控还是由总控选择模块进入）：**硬禁令——在全部缺失适用项问清、冲突澄清、并展示最终摘要获得用户显式确认（`confirmed: true`）之前，禁止执行任何实质性工作**（不得创建目录或写任何工作区文件、不得调用 `mma init` / `init_workspace`、不得写或跑分析/绘图脚本、不得调用外部生图/看图/审稿/检索 API）。

### 0.2 只读探测权威清单与本机外部服务状态（零副作用）

在向用户提问前，先执行以下两项**只读、零写盘**查询：

1. **读取启动清单**。调用 MCP `get_startup_checklist(answers=..., full=true)` 或 CLI `mma intake --answers - --json`（通过标准输入传入已有答案，空表用 `{}`）。以返回的 `missing`、`errors`、`questions`、`groups` 和各选项说明为准。使用用户已经提供的信息，按适用条件提问。后续逐批校验时可用精简输出。
2. **只读查询可选外部服务配置状态**：调用 MCP `get_credential_guide` 或 CLI `mma config list`，向用户如实报告 `~/.mathagent/config.toml` 中 4 项可选外部服务（`[image]`、`[vision]`、`[reviewer]`、`[scholar]`）当前是**已配置 / 未配置 / 已禁用**以及离线/免费兜底方式。
   - **安全铁律**：**绝不要求用户在聊天框中粘贴 API Key、Token 或任何凭据！** 若用户希望后续启用某项未配置服务，只提示其自行在本地终端运行 `mma config set <section> ...` 写入 `~/.mathagent/config.toml`；在启动清单里仅确认**本次任务是否授权启用**（配置状态 ≠ 本次授权）。

### 0.3 提问规则、冲突处理、默认接受与跨宿主分批策略

1. **不重复追问**：用户已经明确给出的项直接保留并回显确认，只问 `missing` 中的适用项。
2. **主动拦截并澄清冲突**：若 `describe_intake` 报告 `errors` 或用户描述存在矛盾，必须在确认前当面澄清，例如：
   - `figure_variants > 1` 但未指定无后缀目标图名 `variant_targets`，或 `figure_variants == 1` 却填写了非空 `variant_targets`；
   - `figure_types` 把 `"auto"` 与具体图表类型混写，或存在重复图型名；
   - `diagram_engine == "ai-schematic"` 却将 `ai_diagram_opt_in` 设为 `"offline_vector"`；
   - 希望调用外部 `[image]`/`[vision]`/`[reviewer]`/`[scholar]` 但本机未配置（说明将自动回退离线/免费/宿主兜底，或等待用户在终端另行配置）。
3. **显式接受展示默认值（`use_defaults: true`）**：向用户完整展示各组推荐默认值后，若用户**明确回复**「除已给项外，其余全部采用展示的推荐默认值」，可设置 `use_defaults: true` 自动填充非核心项，但以下字段仍必须由用户显式给出、不可静默默认：
   - **4 个核心必填项**：`preset`、`title`、`problem_scope`、`data_source`；
   - **条件必填项**。自定义模板要提供 `template_path`。当 `figure_variants > 1` 时必须指定 `variant_targets`。请用户描述目标，例如“第一问结果图”，由 Agent 映射到 `["fig_q1_result"]` 并回显核对。
   - **严禁静默默认**：若用户仅部分回复且未明确同意推荐默认值，绝不可私自补齐缺失项；应继续追问剩余未答项。
4. **跨宿主分轮继续**。用最新的 `confirmation.ask_next` 决定下一轮。若受宿主题数限制，在同一组内继续。发送 `answers` 时保留用户原有选择、历史来源和明确接受的推荐项。收到更改后重新检查 `missing`、`errors` 和条件项。展示完整确认单，最后单独取得开工同意。

### 0.4 八组问卷的交互参考

以实时问卷的分组和适用条件为准。下文是可按需展开的说明。每组都可选择接受本组推荐、仅改几项、展开全部参数、查看示例或回到上一组。不得把未回答视为同意。历史模式需提供旧工作区路径并核对差异，外部服务逐项重新授权。

#### 交互参考 · 任务目标、23 套官方赛制预设、交付物与数据范围（组 1–2）
- **自定义模板**。选择 `custom_latex` 或 `custom_docx` 后确认主文件路径 `template_path`（`.tex` 或 `.docx` / `.dotx`），核对是否匹配当前赛制的输出格式。启动后先检查模板再写作，保留原件。
- **仅统计建模**。确认 `stats_en_abstract` 是否同时写英文摘要和关键词，以及 `stats_data_fallback` 如何处理数据缺口。可选仅用已有数据并反馈缺口、允许查找公开数据、仅允许模拟演示、或先查公开数据再考虑模拟。默认仅用已提供的数据。模拟结果要明确标注，遵循赛题规则，不得用作真实观测结论。
- **`preset`（核心必填，共 23 套 2025–2026 官方规则预设，决定中英文、LaTeX/Word 格式与页数/字符/20MB/匿名/AI 声明红线）**：
  - `cumcm`（国赛中文 LaTeX）/ `cumcm-docx`（国赛中文 Word）
  - `mcm`（美赛英文 LaTeX，≤25 页，文末 AI Report 不计页数）/ `mcm-docx`（美赛英文 Word）
  - `huawei`（华为杯研究生 LaTeX，必写 AI 声明）/ `huawei-docx`（华为杯 Word）
  - `mathorcup` / `mathorcup-docx` / `mathorcup-bigdata`（MathorCup 及大数据专项）
  - `apmcm` / `apmcm-docx` / `apmcm-zh`（亚太杯英文 / 中文）
  - `stats`（统计建模 LaTeX，正文 ≤16,000 字）/ `stats-docx`（统计建模 Word）
  - `shuweibei`（数维杯）/ `diangongbei`（电工杯）/ `wuyi`（五一）/ `changsanjiao`（长三角）/ `dongsansheng`（东北三省）/ `huashubei`（华数杯）/ `huazhong`（华中杯，必写 AI 声明）
  - `default-zh`（通用中文 LaTeX）/ `default-en`（通用英文 LaTeX）
  - 可用 `get_contest_spec` / `mma presets` 查看各赛项完整官方规则。
- **`title`（核心必填）**：赛题简名或项目标题（单行，1–200 字）。
- **`problem_scope`（核心必填）**：求解范围——`"all"`（全部子问题）或逗号分隔子问题编号（如 `"1,2"`、`"q1,q2"`）。
- **`data_source`（核心必填）** 与 **`data_copy_policy`**：赛题及附件本地路径（如 `./raw_data/`），或显式填写 `"pasted"`（对话粘贴）/ `"none"`（无外部数据）/ `"workspace_data"`（已在 `data/` 中）；本地路径默认 `copy_to_data`（不覆盖复制到 `data/`），或选 `reference_only` 原地引用。
- **`deliverables`**（默认 `["paper","code","figures"]`，可增选 `tables`、`slides_pptx`、`submission_data`、`support_zip`）、**`template_mode`**（`preset` 官方模板 / `custom_latex` 自定义 LaTeX / `custom_docx` 自定义 Word 模板）、**`submission_check`**（`official_strict` 官方硬红线 / `official_plus_support_zip` 含支撑材料清单与体积核查）。

#### 交互参考 · 建模方法库、风险/数学检验、实验对比、人工决策点与并行节奏（组 3–4）
- **`model_preference`**（基于 96 套 HMML-Lite 方法卡 + 32 个已验证纯 Python 核心算法）：`auto_hmml`（按 6 维分面自动路由，推荐）/ `interpretable_first`（机理与白盒优先）/ `optimization_first`（运筹优化与帕累托优先）/ `ml_hybrid`（经典基线 + 可解释 ML）/ `statistical_causal`（因果计量优先）。
- **`baseline_strategy`**：`strict_arena`（每核心问至少 1 个可行 Baseline + 1 个诊断驱动 Improved/Final 同口径 Arena 对比，推荐）/ `multi_candidate_arena`（Baseline + ≥2 类不同算法族横向对比）。
- **`risk_and_sanity`**：`strict_both`（编码前 6 维风险探测 `MODEL_RISK_PROBE.json` + SymPy 量纲/守恒校验 `MATH_SANITY_SPEC.json`，推荐）/ `strict_with_critic`（额外派发只读批判审查查假设漏洞与公式-代码偏差）。
- **`validation_plan`**（`cv_and_diagnostics` 去泄漏 CV+诊断+可行性 / `comprehensive` 含 Bootstrap·MC·消融 / `mechanistic_conservation` 机理守恒与边界验证）与 **`sensitivity_mode`**（`oat_and_l4` OAT 龙卷风+全部 L4 假定参数扫描 / `global_sobol_mc` 全局 Sobol-Saltelli+蒙特卡洛压力测试）。
- **`decision_checkpoints`**（Human Gate `DECISION_LOG.md`）：`key_decisions`（审题歧义与主模型定型处暂停确认，推荐）/ `every_stage`（每阶段确认）/ `milestone_summary`（全程落盘记录，仅遇高风险歧义/门禁阻断暂停）。
- **`run_mode`**（`auto` 六阶段连续推进+门禁 / `checkpoint` 每阶段暂停确认）、**`subagent_mode`**（`off` 单代理 / `auto` 独立子问题≥3 或独立图表≥8 自动并行 / `parallel` 最大化并行）、**`fast_mode`**（`false` 标准深度 / `true` 快速出稿）、**`bigdata`**（`false` 常规 / `true` 分块流式+抽样透明披露，`mathorcup-bigdata` 默认 `true`）。

#### 交互参考 · 精细化绘图、按需多图型对比、架构引擎、离线参考库与 3D/PPTX（组 5–6）
- **图表用途与证据**。询问哪些图只需定稿，哪些图要比较不同表达。按 `figure_roles` 选择结果、对比、验证和路线总览（`triplet_required`），或加上探索图（`triplet_plus_eda`）。仅按确认的用途出图。
- **流程图与架构图**。单独确认 `diagram_style` 的暖棕（`warm_brown`）、靛蓝（`indigo`）或黑白（`mono`），以及 `flow_per_problem` 是否在总览之外为每问单独画流程图。默认黑白，仅画总览。
- **主动展现图库能力**。开工前先调用 `browse_figure_gallery(section="overview")` 或 `mma figure catalog`，向用户说明全部适用目录，分批确认。可选择按建议匹配、按编号指定、展开任一类别或返回修改。推荐项不能替代完整目录入口。已经明确给出的选项只回显核对。
- **先看两张编号图**。依次调用 `browse_figure_gallery(section="styles", include_images=true)` 和 `browse_figure_gallery(section="palettes", include_images=true, limit=54)`，把两张离线样图直接展示给用户。CLI 用 `mma figure catalog styles` 与 `mma figure catalog palettes --limit 54` 返回的 `guide_path`（纯文本输出显示图片路径）。版式每排 2 项，色卡每排 3 套，均从 01 起逐行自左向右编号。支持回答名称、编号、行列。色卡第 6 排第 1 套即 16 号。按原始 `number` 匹配 `id` 并回显核对，不按筛选后的顺序重编。无法展示图片时给出本地文件链接及编号名称。启动前只读内置样例，不联网、不用赛题数据生成候选。
- **展开与翻页**。用 `mma figure catalog <目录名> --json` 或 `browse_figure_gallery(section=...)`。可用 `query`、`fit`、`group`、`category` 筛选，CLI 参数加 `--`。需要看缩略图时用 `include_images=true, limit=4`。沿用筛选条件，把 `next_offset` 传入 `offset` 继续翻页。遇到无样图的条目说明现有资料，不能拿别的风格代替。由 Agent 负责把选择写入对应字段，最终确认前复核 `missing` 和 `errors`。

| 目录 | 用户可选择的范围 | 写入启动问卷 |
|---|---|---|
| `styles` | 01–06 简洁开放、柔和网格、传统期刊、极简留白、强化轮廓、深色轴框，07 Nature。也可按工作区自动匹配 | 读取条目中的 `figure_style` 和 `figure_style_family`。01–06 属于 `academic`，07 为 `nature` 并使用 `auto` 版式族 |
| `custom` | 边框、网格、线宽、字号、图例、背景，可只改指定维度。Nature 仅网格、线宽 | `figure_style_custom` 对象使用 `frame/grid/lw/font/legend/bg`，按目录允许值填写，空对象沿用所选版式 |
| `palettes` | 35 套常规和 19 套 CNS 色板，共 54 套。另可选学科匹配、随机、自定义 | `figure_palette` 用完整色板 ID、`auto_cns`、`random` 或 `custom`。自定义还需 `figure_colors`，按顺序提供至少两个不同的 `#RRGGBB` |
| `publishers` | 跟随比赛模板，或从 8 家出版方的 23 项栏宽中选择，回显毫米数及对版面的影响 | `journal_profile` 用 `preset_auto` 或精确 ID，例如 `nature_single` |
| `purposes`、`groups`、`recipes` | 10 类表达目的、102 个图型组、274 份带缩略图的配方。先问要说明什么，再看适合该问题的数据图 | 分别用 `figure_purposes`、`figure_groups`、`figure_recipes` 列表。指定配方用完整 ID，如 `journal #15`。空列表为自动匹配。多选不增加出图数量 |
| `templates`、`diagram_palettes` | 188 套图示模板。可用 `palette` 切换墨白、期刊蓝、雾蓝灰、黑白打印，确认模板具备所选引擎的源文件 | `diagram_templates` 为模板 ID 列表，`diagram_palette` 为 `ink/blue/mist/print`。选 `auto` 时才按 `diagram_style` 映射 |
| `illustrations` | 丰满插画、简洁线稿、期刊扁平、线描点彩、块面剪影、工程线图或自动 | `illustration_style` 用 `rich/clean/journal/inkline/flatshape/technical/auto`，另行确认外部生图授权 |
| `ai`、`cns` | 2,535 个 AI 顶会图例和 13,048 条 CNS 离线索引。可查图注与来源，按条目标识指定参考 | `reference_domain` 用 `auto/ai/cns`，`reference_ids` 用完整 ID 列表。选择 `figure_reference=none` 时跳过参考图；仅 `cns_contact_sheet` 且用户要求时才联网获取参考图 |

开工确认后用 `plan_figure_pack(workspace=...)` 核对 `rendering_plan` 和 `selected_references`。若 `ok=false`，解释 `unresolved_selections` 指出的冲突，先确认调整再继续。不得自行放宽已选目的、图型组、模板或配色。
- 优先逐图配置 `figures`。例如第一问比较 3 种、第二问比较 2 种、其余直接定稿。分别核对图名、`variants`、`types`、数据源、目的和论文位置。逐图配置时统一参数保持 `["auto"]`、1、空列表。
- **兼容模式的 `figure_types`**。结合题目的数据结构，举出适用图型并解释各自能看出什么。用户可以指定图型或选择 `["auto"]` 交给 Agent 匹配。多图型比较时，显式指定的不同图型数量必须正好等于 `figure_variants`，不能混入 `"auto"`。若真实数据不适合某种画法，先说明原因并重新确认。
- **`figure_variants`** 与 **`variant_targets`**（**按需多图型对比，默认仅 1 张**）：
  - `figure_variants`：正整数 ≥ 1（默认 `1` = 不生成对比变体，每张图直接产出 1 张定稿图；设为 `≥ 2` 表示**含第 1 种在内的总不同图型数**，无固定上限，例如设为 `3` 即对每个目标图用同一数据产出 3 种真正不同的图表类型供本地预览挑选）。
  - `variant_targets`：当 `figure_variants > 1` 时**必填**，仅列出需生成多图型变体的无后缀图名（如 `["fig_q1_result"]`，禁止带 `.png`/`.pdf` 或路径），**严禁**为未列出的图额外生成变体；当 `figure_variants == 1` 时必须为 `[]`。
- **`figure_language`**（`follow_preset` 随预设 / `zh` / `en`）、**`figure_layout`**（`single_and_multipanel` 混排单图与多面板 / `multipanel_first` 优先 `#41–#44` 三联板 / `single_panel_only` 仅单面板 / `twocolumn_aware` 双栏栏宽感知）、**`figure_format`**（`preset_auto` LaTeX 矢量 PDF+高清 PNG 复核、DOCX ≥350 DPI PNG / `pdf_and_png` / `png_only` / `svg_and_pdf`）。
- **`diagram_engine`**（`html` HTML+CSS 矢量 PDF，默认推荐 / `drawio` / `tikz` / `ai-schematic` 仅概念与 3D 底图）、**`figure_reference`**（`offline_gallery` 离线 274 配方缩略图 + 188 模板缩略图 + 2,535 AI 参考 + 13,048 CNS 剧本，推荐 / `cns_contact_sheet` 含按需 3×2 CNS 接触表 / `none`）、**`editable_pptx`**（`false` / `true` 同步导出原生可编辑 `.pptx`）、**`figure_3d_mode`**（`off` / `layered_overlay` 分层可编辑 3D 科研机制图）。

#### 交互参考 · 真实文献、可选外部 AI 授权与门禁 / 溯源 / 牵连 / 编译（组 7–8）
- 从项目工作区调用命令，跨目录调用时显式传入 CLI `--workspace` 或 MCP `workspace`。无授权时跳过相应服务，不能转用其他联网工具规避用户选择。仅在用户确认需要联网参考图时请求 CNS 接触表。
- **先回显本机 4 项可选凭据的配置状态**（来自 `mma config list` / `get_credential_guide`，绝不索要密钥），再确认本次任务的显式授权：
  - **`literature_mode`**：`free_public`（OpenAlex / CrossRef / DBLP / Semantic Scholar / arXiv 五大免费公开源，推荐）/ `aminer_if_configured`（叠加已配置的 AMiner）/ `offline_provided`（仅用本地提供文献）。严禁编造参考文献或假 DOI。
  - **`ai_diagram_opt_in`**：`offline_vector`（仅离线矢量图，零外部调用，推荐）/ `external_if_configured`（允许为概念图或 3D 无字底图调用已配置的 `[image]` 模型，严禁用于定量数据图；选择 `diagram_engine="ai-schematic"` 时必须选此项）。
  - **`vision_qc_mode`**：`host_and_deterministic`（当前多模态宿主看图 + 本地确定性 PDF/几何/对比度质检，推荐）/ `external_if_configured`（叠加已配置外部 `[vision]` 模型）/ `deterministic_only`（仅本地确定性检查）。
  - **`reviewer_mode`**：`host_self_review`（主 Agent / 独立批判子代理自审 + 确定性门禁，推荐）/ `external_if_configured`（额外启动已配置外部 `[reviewer]` 异步审稿）。
- **质量保障、溯源、牵连审计与编译（官方规则与硬门禁不可绕过）**：
  - **`qa_gate_mode`**：`strict_stage_gates`（每阶段 Tier-A 确定性硬门禁，推荐）/ `strict_plus_eval_judge`（硬门禁 + 终审 ModelingJudge 100 分 6 维评审）。
  - **`impact_audit`**：`snapshot_and_check`（里程碑快照 + 改后必跑 `mma impact check`，推荐）/ `continuous_strict`（每阶段与每次编译前均强校验）。
  - **`claim_trace`**：`strict_l1_l4`（`PARAMETER_SOURCES.json` L1–L4 + `EXPERIMENT_LEDGER.jsonl` + `CLAIM_TRACE.md` 双向溯源，推荐）/ `strict_plus_deliverables_audit`（含 `DELIVERABLES.json` 与抽样透明核对）。
  - **`compile_mode`**：`preset_auto`（按预设自动 XeLaTeX/PDFLaTeX 或原生 OMML Word 导出，推荐）/ `compile_and_compliance`（编译后立即串行执行官方赛制与交付合规终检）。

### 0.5 最终汇总、用户显式确认与工作区初始化

1. 将全部收集到的答案送入 `get_startup_checklist(answers=...)`（或 `mma intake --answers <draft.json> --json`），核实 `ok == true` 且 `missing` 仅剩 `["confirmed"]`。
2. 向用户呈现简洁清晰的**最终启动配置汇总表**（区分用户指定项与已接受的默认项、以及将执行的官方赛制红线），请用户回复确认（如「确认开始」）。
3. **仅在用户明确回复确认后**，将 `confirmed: true` 写入最终 intake JSON，再执行工作区初始化：
   - **CLI**：将确认后的 JSON 写入文件（或经 stdin `-` 传入）执行：
     ```bash
     mma intake --answers intake.json --json   # 核验 ready == true
     mma init <工作区路径> --intake intake.json
     ```
   - **MCP**：调用 `init_workspace(workspace="<工作区路径>", intake=<已确认 JSON 对象>)`。
   - 初始化会将完整 `intake`（以及顶层 `figure_types`、`figure_variants`、`variant_targets`）持久化写入 `.mh/writing_spec.json`，并同步生成 `AGENTS.md`、`CLAUDE.md`、`PROGRESS.md`、`_utils/` 与 `_templates/`。若 `intake` 缺失字段或 `confirmed != true`，`init_workspace` 与 `mma init` 会返回 `{ok: false, error, intake}` 且**零文件写入**。

---

## 1. 发挥 100% 效能的六条铁律

1. **所有建模/求解/绘图脚本一律用 `mma python`**  
   不要裸跑可能缺包的系统 `python`；直接用 `mma python code/solve_q1.py`、`mma python figures/gen_fig_1.py`，自动使用内置 254+ 包科学计算 Python 3.11（含 `numpy`/`scipy`/`pandas`/`sympy`/`matplotlib`/`seaborn`/`scikit-learn`/`pulp`/`cvxpy`/`ortools`/`pymoo`/`statsmodels`/`networkx`/`torch`/`lightgbm`/`xgboost`/`catboost`/`python-docx`/`PyMuPDF`/`playwright`）。
2. **本地实时进度与确定性硬门禁（无后台端口、绝不弹窗）**  
   - 阶段开始：`mma progress set <stage> running --workspace <ws> --note "正在做的具体动作"`（或 MCP `report_progress`），实时刷新 `PROGRESS.md` 与 `.mh/progress.json`，随时可用 `mma status <ws>` 查看进度快照。
   - 阶段结束：**必跑** `mma gate <stage> --workspace <ws>`（或 MCP `run_quality_gate`），Tier-A 精准硬门禁会阻断任何客观缺陷并给出 `next_actions`。
3. **CLI 与轻量 MCP 双通道互补**  
   - 重计算、批量脚本与底层调试走 `mma` CLI；
   - 启动清单与初始化（`get_startup_checklist`、`init_workspace`、`get_contest_spec`）、建模业务内核五大工具（`recommend_modeling_methods`、`probe_modeling_risks`、`record_modeling_decision`、`manage_experiments`、`verify_claim_trace`）、开工图库目录（`browse_figure_gallery`）与配图路由（`plan_figure_pack`）、274 套配方 / 188 模板 / 13,048 条 CNS 剧本与审计色卡 / 2,535+ 构图参考图、按需变体选择（`select_figure_variant`）、原生可编辑 PPTX 导出、分层 3D 科研机制图、账号密码本只读查询（`get_credential_guide`）、修改牵连审计（`check_change_impact`）、真实 BibTeX 检索、门禁、编译导出、受控 Python 执行、进度上报与异步审稿均可通过 `mathagent-modeling` MCP 调用；未挂 MCP 时同名 `mma` 子命令完全等价。
4. **改一处必查牵连（Full-Chain Change-Impact Sync Protocol）**  
   - 每完成里程碑写入后运行 `mma impact snapshot --workspace .` 记录产物指纹。
   - **凡后续修改了任意参数、假设、模型公式、代码结果、图表或论文某章节**：必须立刻执行 `mma impact check --workspace .`（或 MCP `check_change_impact`），按输出的下游牵连清单逐项复核并同步更新：**摘要（核心指标与方法名）↔ 符号表 ↔ 正文各问公式/表格 ↔ 图表与编号 ↔ 灵敏度分析 ↔ 优缺点与结论**，最后重跑 `mma gate writing` 与 `mma gate compile` 确保 0 断引、0 孤儿核心图、0 摘要数值脱节。
5. **确定性作图与按需多图型变体对比协议（默认 1 张，不额外堆图）**  
   - 每个核心子问题按确认规划覆盖 `[RESULT] + [COMPARE] + [VALIDATE]`，只把定稿图写入 `figures/`。从 `plan_figure_pack` 的 `rendering_plan` 读取已确认的图型、比较目标和数量，用 `setup_style()` 和 `save_fig` 落实配色、语言与输出格式。
   - **该图仅需一种图型时**：每张规划图直接产出 1 个最清晰、最契合数据语义的定稿图至 `figures/<figure_name>.*`。
   - **按需多图型对比（逐图 `variants >= 2`，或兼容模式下明确指定多图型目标时）**：
     - 对每个指定目标，基于同一组真实计算数据，按确认的数量绘制不同图型。仅改配色或边框不算新图型。保存为 `figures/_variants/<figure_name>/1.<ext>`、`2.<ext>` 等，同一编号允许多格式，如 `1.png` 和 `1.pdf`。在该目录的 `meta.json` 逐项标注图型，如 `{"1": {"label": "折线图"}, "2": {"label": "分组柱状图"}, "3": {"label": "点图"}}`。用户指定了图型时依照其顺序和原名填写。
     - **直接在对话中向用户展示这些本地变体图文件**（配合 `mma figure list-variants --workspace .` 或 MCP `select_figure_variant(workspace=...)` 清单），请用户挑选 1 个编号。
     - 用户确认后执行 `mma figure pick-variant <figure_name> <index> --workspace .`（或 MCP `select_figure_variant(workspace=..., figure_name=..., choice=...)`）原子晋升所选编号至 `figures/<figure_name>.*` 并落盘选型记录（`.mh/figure_variants.json`）。
     - **最终论文仅嵌入晋升后的 `figures/<figure_name>.*`**，严禁将 `figures/_variants/` 中未选中的候选项编入正文。
6. **遵守本次任务的外部服务选择**
   - 对照问卷和配置状态，只有用户允许且本地可用时才调用外部生图、看图、审稿或 AMiner。其余情况使用本地矢量图、确定性检查和宿主自审，说明跳过了哪些检查。文献模式为 `free_public` 时可查公开源，`offline_provided` 时只核对已有资料。定量图始终来自实际求解数据。

---

## 2. 六阶段标准流水线与强制门禁

| 阶段 ID | 对应技能（按需读取对应 `GUIDE.md`） | 必调工具 / 能力触发点 | 核心产出 | 阶段结束必跑命令 |
|---|---|---|---|---|
| `analysis` | `comp-prob-analysis`（统计建模用 `comp-stats-topic`） | `recommend_modeling_methods`（查 96 套 HMML-Lite 方法卡+数据预风险）、`plan_figure_pack` / `search_cns_references` / `get_cns_palette`、`record_modeling_decision`（审题歧义 Human Gate） | `PROBLEM_ANALYSIS.md`、`SUBPROBLEM_DAG.json`、`PARAMETER_SOURCES.json`（L1–L4）、`PROBLEM_FACTS.json`、`CAPABILITY_CHECKLIST.json`、`DATA_PROFILE.json` | `mma progress set analysis passed --workspace . --note "完成赛题拆解、DAG 与数据建档"` |
| `modeling` | `comp-modeling` | `recommend_modeling_methods`、`record_modeling_decision`（候选方案权衡与定稿→`DECISION_LOG.md`）、`probe_modeling_risks`（6 维风险探测+SymPy 量纲校验）、`search_literature`（真实 BibTeX） | `MODELING_REPORT.md`、`DECISION_LOG.md`、`MODEL_RISK_PROBE.json`、`MATH_SANITY_SPEC.json`、`CROSS_PROBLEM_LEDGER.json` | `mma gate modeling --workspace .`（含 `model_risk_probe` + SymPy `math_sanity_check` + `figure_evidence_triplet` 预检 + `next_actions`） |
| `code` | `comp-code`（统计建模用 `comp-stats-analysis`） | `run_python_script` / `mma python`（复用 `_utils/algorithms/` 32 个纯 Python 核心算法）、`manage_experiments`（Baseline Gate → 诊断 → Improved/Final Arena 对比与晋升） | `code/problem*.py`、`code/main.py`、`EXPERIMENT_LEDGER.jsonl`、`figures/problem_*_results.json`、`figures/problem_*_arena.json`、`RESULTS.md`、`DELIVERABLES.json` | `mma gate code --workspace .`（常规模式 `baseline_arena_check` 硬阻断、`fast_mode` 下 WARN；+ SymPy `math_sanity_check`） |
| `figures` | `paper-figure` / `nature-figure` / `paper-figure-html` / `paper-figure-drawio` / `mermaid-diagram` | `get_figure_recipe`（274 套含 `#41–#44` 三联板）、`pick_reference_figures`（`--query`/`--layout`）、`select_figure_variant`（仅当 `variant_targets` 非空）、`export_figure_pptx`、`prepare_3d_grid_overlay` / `build_3d_mechanism_overlay`、`vision_check_figure` | `figures/fig_*.{pdf,png,pptx}`、`FIGURE_REPORT.md`、`figures/FIGURE_SOURCES.json`（按需 `figures/_variants/` 与 `.mh/figure_variants.json`） | `mma gate figures --workspace .`（`figure_evidence_triplet_check` 硬阻断 + `palette_audit` + `honesty_code_check` + `html_pdf_check`） |
| `writing` | `comp-paper-zh` / `comp-paper-en` / `comp-paper-huawei-zh` 或对应 `*-docx` | `search_literature`、`verify_claim_trace`（核对 `CLAIM_TRACE.md` 与 `PARAMETER_SOURCES.json` L2/L4 合规）、`check_change_impact` | `paper/main.tex` 或 `paper/main.md`、`CLAIM_TRACE.md` | `mma gate writing --workspace .`（含 `claim_trace_check`：常规模式硬阻断、`fast_mode` 下 WARN） |
| `compile` | `comp-compile-zh` / `comp-compile-en` / `docx-format-check` / `quality-check` | `compile_paper` / `export_docx` / `verify_claim_trace(mode="eval_judge")`（ModelingJudge 100 分评审）/ `review_start` / `export_figure_pptx` | `paper/main.pdf` 或 `paper/main.docx` | `mma gate compile --workspace .` + `mma eval run --workspace .` |

---

## 3. 跨宿主子代理协作协议（兼容 Antigravity / Codex / Claude Code / DSH / Cursor）

严格尊重用户在 `.mh/writing_spec.json` 中确认的 `subagent_mode`：
- **`off`**：全程由主 Agent 顺序执行，严禁擅自派发子代理。
- **`auto` / `parallel`**：当赛题包含 **≥ 3 个可解耦子问题** 或 **≥ 8 张独立图表**（或用户选 `parallel`）时，自动适配当前宿主的原生多代理接口，采用 **「串行签合同 + 并行写专属文件 + 主协调者汇总跑硬门禁」** 架构：

| 宿主 Agent | 原生子代理调度方式 | 注意事项 |
|---|---|---|
| **Antigravity** | 常规分片优先用 `invoke_subagent`（`self` / `research`）；仅当用户显式启动 `/swarm` 时用原生 Swarm 共享白板（`swarm add`） | 绝不擅自未授权发起 Swarm；给每个子代理声明独占写入文件清单 |
| **Codex CLI** | 使用原生 Codex Subagents / 并行代理委派 | 子代理在独立上下文执行后返回文件路径与关键指标摘要 |
| **Claude Code** | 使用原生 `Agent` / `Task` tool 并发派发子代理 | 显式声明只读合同文件与独占输出文件，避免并发写冲突 |
| **DSH / Cursor / 其他通用 Agent** | 若宿主具备子代理工具则按原生接口调用；否则无感降级为主代理按 DAG 顺序推进 | 同样产出完全一致的目录与产物，绝不因缺子代理工具报错 |

**文件所有权硬锁（防并发写踩踏）**：
1. **串行筑底（主协调者独占）**：`analysis` 与 `modeling` 由主 Agent 串行完成，冻结只读上游合同：`PROBLEM_ANALYSIS.md`、`PROBLEM_FACTS.json`、`CAPABILITY_CHECKLIST.json`、`MODELING_REPORT.md`、`CROSS_PROBLEM_LEDGER.json`，并运行 `mma impact snapshot --workspace .`。
2. **并行求解（`code` 阶段分片）**：若 Q1..Qn 无强顺序依赖（或先跑完共享 `code/data_prep.py`），每个子代理**只读上游合同 + 仅写独占文件**（如 `code/problem{N}.py` 与 `figures/problem_{N}_results.json`），严禁互相编辑对方文件或共写 `RESULTS.md`。全部完成后主 Agent 汇总 `code/main.py`、`RESULTS.md` 并统一跑 `mma gate code --workspace .`。
3. **并行制图（`figures` 阶段分片）**：按「数据图组 / 架构图组 / 指定多图型变体组（仅指定的多图型目标，独占写入 `figures/_variants/<stem>/`）」分片并发，各自仅写分配的文件；主 Agent 汇总 `figures/FIGURE_SOURCES.json` 与 `figures/latex_includes.tex`，若有 `variant_targets` 先在对话中向用户展示本地变体文件并完成 `pick-variant` 晋升，再统一跑 `mma gate figures --workspace .`。
4. **模型与代码复审**。仅在 `subagent_mode` 为 `auto` 或 `parallel` 时派发只读复审子代理。若用户选择 `off`，即使启用 `strict_with_critic`，也由主 Agent 串行复查假设、量纲、论文公式与代码的一致性，说明复核方式。

---

## 4. 核心差异化武器库速查

- **启动前只读清单与确认初始化**：`mma intake [--answers draft.json] --json` → 用户确认设 `confirmed: true` → `mma init <ws> --intake intake.json`（MCP `get_startup_checklist` / `init_workspace`）
- **96 套 HMML-Lite 方法知识库（L1 目录 + 6 维分面路由）& 32 个纯 Python 算法 API 契约（Phase M1）**：先用 `mma model catalog`（MCP `recommend_modeling_methods(mode="catalog")`）一眼通览全库，再用 `mma model recommend "<题面>" --task-family ... --objective-count ... --data-structure ... --workspace .` 精准路由，调用算法前用 `mma model algo-spec <函数名>`（`mode="algorithm_spec"`）查看实时反射签名、精确 `return_keys` 与示例；增改库后跑 `mma eval retrieval` 守住 Recall@3/MRR 红线
- **6 维风险探测 & SymPy 量纲/守恒校验（Phase M2/M3）**：`mma model probe --workspace .`（输出 `MODEL_RISK_PROBE.json`）/ `mma model sanity --workspace .`（MCP `probe_modeling_risks`）
- **Human Gate 建模决策审批（Phase M2）**：`mma decide propose q1_model --title "..." --options-json '[...]'` → `mma decide choose q1_model opt_a --rationale "..."`（MCP `record_modeling_decision`），自动维护 `DECISION_LOG.md`
- **Baseline Gate → 诊断 → Improved/Final Arena 实验台账（Phase M3）**：`mma exp log q1 baseline ...` → `mma exp log q1 improved ...` → `mma exp compare q1` → `mma exp promote <run_id>`（MCP `manage_experiments`）
- **论文断言双向溯源 & ModelingJudge 100 分评审（Phase M4）**：`mma verify claims --workspace .` / `mma eval run --workspace .` / `mma eval list`（MCP `verify_claim_trace`）
- **一站式配图路由（强烈建议赛题分析阶段先调）**：`mma figure recommend "多目标优化 碳排放" --scene 国赛 --workspace .`（MCP `plan_figure_pack`）——一次返回三件套蓝图、推荐配方、CNS 多面板剧本、架构模板与审计色卡
- **274 套全代码数据图配方（含 156 套 journal + `#36–#40` 高阶饰件 + `#41–#44` 三联证据板，含离线缩略图）**：`mma recipe search "关键词" --workspace . --code-only` → `mma recipe get <category> <num>`
- **13,048 条离线 CNS 顶刊多面板剧本 & 19 套 WCAG 审计色卡（仅授权且明确要求时生成 3×2 接触表）**：`mma cns search "能源 空间演化" --panels 3 --contact-sheet --workspace .` / `mma cns palettes --colorblind-only`（MCP `search_cns_references` / `get_cns_palette`）
- **188 套离线竞赛图示模板（HTML/DrawIO，含离线缩略图）**：`mma figure search "总览" --scene 国赛 --workspace .` → `mma figure get <id> --workspace .`（MCP `search_figure_templates` / `get_figure_template`）
- **按需多图型变体列举与原子晋升（仅用于多图型目标）**：`mma figure list-variants --workspace .` → 在对话直接展示本地变体文件供用户挑选 → `mma figure pick-variant <figure_name> <index> --workspace .`（MCP `select_figure_variant`）
- **HTML 矢量 PDF + 原生可编辑 PowerPoint (.pptx) 导出**：`mma python _utils/screenshot_capture.py --file figures/fig_roadmap.html --out figures/fig_roadmap.pdf --format pdf --render-math`；`mma figure export-pptx figures/fig_roadmap.html`（MCP `export_figure_pptx`）
- **可编辑分层 3D 科研机制图（矢量 PDF + 原生 PPTX）**：`mma figure gen-image --style paper-3d-clean-base ...`（仅在授权 `ai_diagram_opt_in=external_if_configured` 时）→ `mma figure grid-overlay base.png` → `mma figure build-3d-overlay spec.json --export-pdf --export-pptx`（MCP `prepare_3d_grid_overlay` / `build_3d_mechanism_overlay`）
- **DrawIO 导出高清图**：`mma figure export-drawio figures/fig_arch.drawio --format png --scale 4`
- **2,535 AI + CC-BY CNS 构图参考图（语义+拓扑 Top-30 去重）**：`mma ref candidates fig_arch_overview --workspace . --kind architecture --query "双流 架构" --layout twin_streams` → `mma ref use fig_arch_overview <ref_id>`
- **真实学术文献与 BibTeX（严禁编造）**：`mma scholar bibtex "<主题>" --max 5` / `mma arxiv search "<主题>"`（MCP `search_literature`）
- **Word 导出工作流**：`mma docx precheck paper/main.md` → `mma docx export --source paper/main.md --output paper/main.docx --profile competition_zh.json --workspace .`（MCP `export_docx`）
- **账号密码本只读查询与本地配置（4 项可选凭据，绝不在对话索要密钥）**：`mma config list` / `mma config set image --protocol auto --base-url ... --api-key ... --model ...` / `mma config disable image`（MCP `get_credential_guide`）
- **修改牵连与全链路一致性审计**：`mma impact snapshot --workspace .` → 修改内容后必跑 `mma impact check --workspace .`（MCP `check_change_impact`）
- **本地阶段进度上报与终端看板**：`mma progress set <stage> <status> --note "..."` / `mma status .`（MCP `report_progress`）
- **异构外部审稿（仅在已配置且授权 `reviewer_mode=external_if_configured` 时）**：`mma review start --prompt-file ...` → `mma review status <job_id>`（MCP `review_start` / `review_status`）

---

## 5. 不可妥协的红线（Tier-A 确定性质量门禁）

1. **数字 100% 溯源与改后同步**：论文正文、表格与图表中出现的每个数值必须来自 `mma python` 实际运行结果；凡修改任意内容后必须跑 `mma impact check` 核对摘要/符号表/表格/图表/结论联动，零断引、零孤儿核心图、零摘要数值脱节。
2. **门禁硬阻断不可绕过**：`mma gate` 在 Tier-A 模式下对以下客观违规全部 **HARD FAIL**：6 维高风险建模缺陷（`model_risk_probe`）、SymPy 量纲不齐或代数守恒违背（`math_sanity_check`）、核心子问题缺少同口径可行 Baseline + Improved/Final 对比（`baseline_arena_check`，`fast_mode` 降级为 WARN，纯理论问可标 `[EXEMPT_BASELINE]`）、论文核心结论未溯源至 `EXPERIMENT_LEDGER.jsonl` 或 L4 假定参数未做敏感性扫描（`claim_trace_check`，`fast_mode` 降级为 WARN）、裸 `read_excel`、参数虚构、结果对账矛盾、逻辑探针反号、声称方法未在代码实现（`claim_code_check --strict`）、三件套缺项、柱图截断 y 轴或静默 `fillna(0)`（`honesty_code_check`）、色板对比度 `< 3.0:1`、PDF 印刷字号/留白缺陷、图内长句超标、TeX/Markdown 格式违规、假 DOI/假文献、DOCX 缺图缺公式、23 套赛项官方页数/字符数/20MB/匿名/AI 声明/禁止封面合并红线。
3. **图表必过视觉与规范检查、变体选定后再入稿**：使用 `_utils/plot_utils.py` 统一样式，出图后结合当前宿主多模态看图（或已授权外部 `mma vision check`）与确定性门禁消除文字重叠/截断/乱码；凡需比较多种图型的目标图，必须先在对话中展示 `figures/_variants/<name>/` 本地文件供用户选定，再执行 `mma figure pick-variant`（`select_figure_variant`）晋升至 `figures/<name>.*`，最终论文仅允许嵌入晋升后的定稿图。
4. **赛制合规与匿名**：严禁在匿名盲审赛项正文中出现校名、队号或队员姓名；按 2025–2026 官方要求生成 AI 使用声明（`mma script run build_ai_disclosure`）。
