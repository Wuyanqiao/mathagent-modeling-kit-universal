---
name: math-modeling-orchestrator
description: "数学建模竞赛全流程总控（国赛 CUMCM / 美赛 MCM·ICM / 华为杯 / MathorCup / 统计建模 / 亚太杯 / 数维杯 / 东北三省 / 华数杯 / 华中杯等 23 套 2025–2026 官方规则预设），兼容 Antigravity（Subagent / Swarm）、Codex Subagent、Claude Code Subagents、DSH 与 Cursor。内置 96 套 HMML-Lite 数学建模方法论知识库、32 个已验证纯 Python 核心算法库、6 维风险探测与 SymPy 量纲/守恒检验、Human Gate 关键决策审批（DECISION_LOG.md）、Baseline→Improved 实验台账与 Arena 硬门禁、论文断言双向溯源（CLAIM_TRACE.md + L1–L4 参数分级）及 ModelingJudge 100 分评审；配合一站式配图路由、274 套全代码图库、13,048 条离线 CNS 剧本与审计色卡、33 个高内聚 MCP 工具、全链路修改牵连审计与静默双主题展示台完成端到端交付。Use when user starts a mathematical modeling competition project or asks for end-to-end modeling, coding, plotting, and paper writing."
argument-hint: [contest-type-and-problem]
---

# 数学建模竞赛全流程总控（MathAgent Modeling Kit）

面向通用 Agent（Antigravity / DSH / Claude Code / Codex CLI / Cursor）的端到端数学建模工作流总入口。  
任务目标：**$ARGUMENTS**

## 0. 启动前必做：项目初始化表单问答（向用户确认缺失项）

动手初始化工作区之前，必须先核对以下 **6 项参数**。对用户已在消息里明确给出的项直接采用、不要重复追问；对**尚未明确**的项，使用当前宿主最友好的提问方式（若宿主提供结构化选择题工具如 `ask_question` / `AskUserQuestion` 优先使用，否则用简洁编号选项一次问完，并标注推荐默认值）：

1. **竞赛预设与成稿格式（`--preset`，共 23 套 2025–2026 官方规则预设）**：
   - `cumcm`（国赛中文 LaTeX，推荐） / `cumcm-docx`（国赛中文 Word）
   - `mcm`（美赛英文 LaTeX，≤25 页且文末 AI Report 不计页数） / `mcm-docx`（美赛英文 Word）
   - `huawei`（华为杯研究生 LaTeX，必写 AI 声明） / `huawei-docx`（华为杯 Word）
   - `mathorcup` / `mathorcup-docx` / `mathorcup-bigdata` / `stats`（正文 ≤16,000 字） / `stats-docx` / `apmcm` / `apmcm-docx` / `apmcm-zh` / `shuweibei` / `diangongbei` / `wuyi` / `changsanjiao` / `dongsansheng` / `huashubei` / `huazhong`（必写 AI 声明） / `default-zh` / `default-en`
   - 可随时调 `get_contest_spec`（`mma presets`）查看该赛项完整官方字数/页数/匿名/AI 声明红线。
2. **赛题与数据所在位置（`--data-source`）**：
   - 赛题 PDF/文档及附件数据目录路径（例如 `./data/` 或指定绝对路径），或者由用户直接粘贴赛题文本。传入本地路径时 `mma init` 会自动复制附件进 `data/`。
3. **图表风格、架构图工具与弹性备选图偏好（`--figure-style` / `--diagram-engine`）**：
   - 数据图风格：`academic`（标准国赛/美赛学术配色，推荐）或 `nature`（Nature 顶刊极简风格）
   - 流程图/技术路线图工具：`html`（HTML+CSS+Temml 经 Playwright 转矢量 PDF + 原生 `.pptx`，推荐）、`drawio`、`tikz` 或 `ai-schematic`（若已配置 `[image]` 密钥）
   - **弹性作图与备选图池（`n ≤ m ≤ n+5`）**：默认除核心规划的 $n$ 张主图（落 `figures/`）外，AI 会额外产出 **1–5 张**高价值备选加分图落入 `figures/_optional/`，并在展示台呈现供用户挑选后再编入正文（也可按用户要求额外补画）。
4. **执行模式与子代理并行开关（`--run-mode` / `--subagent-mode`）**：
   - 执行节奏：`auto`（六阶段连续推进，每阶段自动跑铁血门禁）或 `checkpoint`（每阶段暂停确认）
   - **子代理并行模式（用户可选）**：
     - `off`：单代理顺序执行（稳妥省额度）
     - `auto`（推荐）：当独立子问题 ≥3 或图表 ≥8 张时自动使用宿主原生子代理分片加速
     - `parallel`：强制最大化并发（求解、制图、终审分片并行）
   - 可选：`--fast`（快速出稿）、`--bigdata`（大数据专项）、`--problem-scope 1,2`（仅做指定子问题）
5. **简约成果展示台本机端口（`--preview-port`，后台静默常驻，绝不自动弹窗）**：
   - 无需询问「是否打开预览台」，只需确认端口：使用**默认端口 `18765`**（`http://127.0.0.1:18765/`，推荐）还是**自定义本机端口**（如 `19000`）。
   - 初始化时传 `--preview-port <端口> --start-preview`（MCP `init_workspace` + `start_live_preview(open_browser=False)`），后台静默监听后直接把 URL 交给用户自行打开预览与一键下载（支持深/浅双主题与 ZIP 打包下载）。
6. **可选 API 账号密码本（4 项均 100% 可选；选跳过则全程离线/免费兜底、绝不报错降级）**：
   - 启动前先调用 `get_credential_guide`（或 `mma config list`）列出以下 4 项可选凭据及当前配置状态，询问用户是否需要填写其中任意项（回答「否 / 跳过」即直接跳过，不影响任何核心能力）：
     1. **`[image]` 生图模型**（支持 `openai-images` / `gemini` / `openai-chat` 三协议及 `auto` 自动识别）：仅 AI 精美插画/3D 机理无字底图需要；跳过时自动改用 HTML/SVG/Matplotlib/DrawIO/TikZ 离线矢量图。
     2. **`[vision]` 外部视觉复核模型**：跳过时直接由当前多模态宿主 Agent 亲自看图 + 确定性几何/PDF 质检兜底。
     3. **`[reviewer]` 外部异构审稿大模型**：跳过时改由主 Agent 或独立审查子代理做多轮自审。
     4. **`[scholar]` AMiner 学术 API Key**：跳过时 `mma scholar` 自动走 OpenAlex / CrossRef / DBLP / Semantic Scholar / arXiv 五大免费学术源获取真实 BibTeX。

> **快捷初始化命令（收齐答案后一次性写入 `.mh/writing_spec.json` + `AGENTS.md` + `CLAUDE.md` + `PROGRESS.md` + `_utils/` + `_templates/`）**：
> ```bash
> mma init <工作区路径> \
>   --preset <预设ID> \
>   --title "<赛题简名>" \
>   --data-source "<赛题与数据路径>" \
>   --figure-style <academic|nature> \
>   --diagram-engine <html|drawio|tikz|ai-schematic> \
>   --run-mode <auto|checkpoint> \
>   --subagent-mode <off|auto|parallel> \
>   --preview-port <18765或自定义端口> \
>   --start-preview
> ```
> （若已挂载 `mathagent-modeling` MCP，可直接调用 `init_workspace` 工具完成同等初始化。）

## 1. 发挥 100% 效能的六条铁律

1. **所有建模/求解/绘图脚本一律用 `mma python`**  
   不要裸跑可能缺包的系统 `python`；直接用 `mma python code/solve_q1.py`、`mma python figures/gen_fig_1.py`，自动使用内置 254+ 包科学计算 Python 3.11（含 `numpy`/`scipy`/`pandas`/`matplotlib`/`seaborn`/`scikit-learn`/`pulp`/`cvxpy`/`ortools`/`pymoo`/`statsmodels`/`networkx`/`torch`/`lightgbm`/`xgboost`/`catboost`/`python-docx`/`PyMuPDF`/`playwright`）。
2. **实时进度不断流 + 静默成果展示台**  
   - 阶段开始：`mma progress set <stage> running --workspace <ws> --note "正在做的具体动作"`（或 MCP `report_progress`）
   - 阶段结束：**必跑** `mma gate <stage> --workspace <ws>`（或 MCP `run_quality_gate`），Tier-A 精准铁血硬安检门会阻断任何客观硬缺陷，并自动刷新进度看板与静默展示台。
3. **CLI 与轻量 MCP 双通道互补（共 33 个 MCP 工具）**  
   - 重计算、批量脚本与底层调试走 `mma` CLI；
   - **建模业务内核 5 大高内聚工具**：96 套 HMML-Lite 方法知识库与 32 个纯 Python 算法路由（`recommend_modeling_methods`）、6 维风险探测与 SymPy 量纲/守恒校验（`probe_modeling_risks`）、Human Gate 关键建模审批日志（`record_modeling_decision`）、Baseline→Improved 实验台账与 Arena 对比（`manage_experiments`）、论文断言溯源与 ModelingJudge 100 分评审（`verify_claim_trace`）；
   - 以及一站式配图路由（`plan_figure_pack`）、274 套配方 / 188 模板 / 13,048 条 CNS 剧本与审计色卡 / 语义+拓扑顶会参考图、原生可编辑 PPTX 导出、A/B 选优、可编辑分层 3D 科研机制图、账号密码本查询（`get_credential_guide`）、修改牵连审计（`check_change_impact`）、弹性备选图管理（`manage_optional_figures`）、23 套官方赛制规则（`get_contest_spec`）、真实 BibTeX 检索、铁血门禁（附 `next_actions`）、编译导出、受控 Python 运行、进度上报、静默展示台与异步审稿均可直接调用 `mathagent-modeling` MCP（**33 个工具**）；未挂 MCP 时同名 `mma` 子命令完全等价。
4. **改一处必查牵连（Full-Chain Change-Impact Sync Protocol）**  
   - 每完成里程碑写入后运行 `mma impact snapshot --workspace .` 记录产物指纹。
   - **凡后续修改了任意参数、假设、模型公式、代码结果、图表或论文某章节**：必须立刻执行 `mma impact check --workspace .`（或 MCP `check_change_impact`），按输出的下游牵连清单逐项复核并同步更新：**摘要（核心指标与方法名）↔ 符号表 ↔ 正文各问公式/表格 ↔ 图表与编号 ↔ 灵敏度分析 ↔ 优缺点与结论**，最后重跑 `mma gate writing` 与 `mma gate compile` 确保 0 断引、0 孤儿图、0 摘要数值脱节。
5. **弹性作图与备选图挑选协议（`n ≤ m ≤ n+5`）**  
   - 每个核心建模子问题必须遵循 `[RESULT] + [COMPARE] + [VALIDATE]` 证据链三件套组图原则（核心规划 $n$ 张全部落盘至 `figures/`）。
   - 除核心 $n$ 张外，可产出 **1–5 张**高价值备选加分图（如补充灵敏度三维曲面、消融对比、替代架构视角、机制剖面等）放入 `figures/_optional/` 并用 `manage_optional_figures(action="register", ...)`（`mma figure register-optional`）登记标题、亮点与建议章节。
   - **编入正文前必询用户**：完成出图后明确提示用户打开展示台（`http://127.0.0.1:<port>/` →「图表画廊」→「备选加分图池」）对比预览，并**向用户提问确认要将哪些备选图「采纳进论文」**；对用户选中的图调用 `manage_optional_figures(action="adopt", name=...)`（`mma figure adopt-optional`）晋升至 `figures/` 并编入正文，再跑 `mma impact check` 核对图号与引用！
6. **可选 API 零阻断优雅降级铁律**  
   - 任何未填写或已 `disable` 的可选凭据（`[image]` / `[vision]` / `[reviewer]` / `[scholar]`）绝对不得阻塞工作流或降低既有免费/离线工具体验；生图脚本 `gpt_image.py` 严格禁止生成定量数据图，且自动执行单图重试上限与分辨率/白板离线质检。

## 2. 六阶段标准流水线与强制门禁

| 阶段 ID | 对应技能（按需读取对应 `SKILL.md`） | 必调工具 / 能力触发点 | 核心产出 | 阶段结束必跑命令 |
|---|---|---|---|---|
| `analysis` | `comp-prob-analysis`（统计建模用 `comp-stats-topic`） | `recommend_modeling_methods`（查 96 套 HMML-Lite 方法卡+数据预风险）、`plan_figure_pack` / `search_cns_references` / `get_cns_palette`、`record_modeling_decision`（审题歧义 Human Gate） | `PROBLEM_ANALYSIS.md`、`SUBPROBLEM_DAG.json`、`PARAMETER_SOURCES.json`（L1–L4）、`PROBLEM_FACTS.json`、`CAPABILITY_CHECKLIST.json`、`DATA_PROFILE.json` | `mma progress set analysis passed --workspace . --note "完成赛题拆解、DAG 与数据建档"` |
| `modeling` | `comp-modeling` | `recommend_modeling_methods`、`record_modeling_decision`（候选方案权衡与定稿→`DECISION_LOG.md`）、`probe_modeling_risks`（6 维风险探测+SymPy 量纲校验）、`search_literature`（真实 BibTeX） | `MODELING_REPORT.md`、`DECISION_LOG.md`、`MODEL_RISK_PROBE.json`、`MATH_SANITY_SPEC.json`、`CROSS_PROBLEM_LEDGER.json` | `mma gate modeling --workspace .`（含 `model_risk_probe` + SymPy `math_sanity_check` + `figure_evidence_triplet` 预检 + `next_actions`） |
| `code` | `comp-code`（统计建模用 `comp-stats-analysis`） | `run_python_script` / `mma python`（复用 `_utils/algorithms/` 32 个纯 Python 核心算法）、`manage_experiments`（Baseline Gate → 诊断 → Improved/Final Arena 对比与晋升） | `code/problem*.py`、`code/main.py`、`EXPERIMENT_LEDGER.jsonl`、`figures/problem_*_results.json`、`figures/problem_*_arena.json`、`RESULTS.md`、`DELIVERABLES.json` | `mma gate code --workspace .`（常规模式 `baseline_arena_check` 硬阻断、`fast_mode` 下 WARN；+ SymPy `math_sanity_check`） |
| `figures` | `paper-figure` / `nature-figure` / `paper-figure-html` / `paper-figure-drawio` / `mermaid-diagram` | `get_figure_recipe`（274套含 `#41–#44` 三联板）、`pick_reference_figures`（`--query`/`--layout`）、`select_ab_figure`、`export_figure_pptx`、`prepare_3d_grid_overlay` / `build_3d_mechanism_overlay`、`vision_check_figure` | `figures/fig_*.{pdf,png,pptx}`、`FIGURE_REPORT.md`、`figures/FIGURE_SOURCES.json` | `mma gate figures --workspace .`（`figure_evidence_triplet_check` 硬阻断 + `palette_audit` + `honesty_code_check` + `html_pdf_check`） |
| `writing` | `comp-paper-zh` / `comp-paper-en` / `comp-paper-huawei-zh` 或对应 `*-docx` | `search_literature`、`verify_claim_trace`（核对 `CLAIM_TRACE.md` 与 `PARAMETER_SOURCES.json` L2/L4 合规） | `paper/main.tex` 或 `paper/main.md`、`CLAIM_TRACE.md` | `mma gate writing --workspace .`（含 `claim_trace_check`：常规模式硬阻断、`fast_mode` 下 WARN） |
| `compile` | `comp-compile-zh` / `comp-compile-en` / `docx-format-check` / `quality-check` | `compile_paper` / `export_docx` / `verify_claim_trace(mode="eval_judge")`（ModelingJudge 100 分评审）/ `review_start` / `export_figure_pptx` | `paper/main.pdf` 或 `paper/main.docx` | `mma gate compile --workspace .` + `mma eval run --workspace .` |

## 3. 跨宿主子代理协作协议（兼容 Antigravity / Codex / Claude Code / DSH / Cursor）

严格尊重用户在 `.mh/writing_spec.json` 中选定的 `subagent_mode`：
- **`off`**：全程由主 Agent 顺序执行，严禁擅自派发子代理。
- **`auto` / `parallel`**：当赛题包含 **≥ 3 个可解耦子问题** 或 **≥ 8 张独立图表**（或用户选 `parallel`）时，自动适配当前宿主的原生多代理接口，采用 **「串行签合同 + 并行写专属文件 + 主协调者汇总跑铁血门禁」** 架构：

| 宿主 Agent | 原生子代理调度方式 | 注意事项 |
|---|---|---|
| **Antigravity** | 常规分片优先用 `invoke_subagent`（`self` / `research`）；仅当用户显式启动 `/swarm` 时用原生 Swarm 共享白板（`swarm add`） | 绝不擅自未授权发起 Swarm；给每个子代理声明独占写入文件清单 |
| **Codex CLI** | 使用原生 Codex Subagents / 并行代理委派 | 子代理在独立上下文执行后返回文件路径与关键指标摘要 |
| **Claude Code** | 使用原生 `Agent` / `Task` tool 并发派发子代理 | 显式声明只读合同文件与独占输出文件，避免并发写冲突 |
| **DSH / Cursor / 其他通用 Agent** | 若宿主具备子代理工具则按原生接口调用；否则无感降级为主代理按 DAG 顺序推进 | 同样产出完全一致的目录与产物，绝不因缺子代理工具报错 |

**文件所有权硬锁（防并发写踩踏）**：
1. **串行筑底（主协调者独占）**：`analysis` 与 `modeling` 由主 Agent 串行完成，冻结只读上游合同：`PROBLEM_ANALYSIS.md`、`PROBLEM_FACTS.json`、`CAPABILITY_CHECKLIST.json`、`MODELING_REPORT.md`、`CROSS_PROBLEM_LEDGER.json`，并运行 `mma impact snapshot --workspace .`。
2. **并行求解（`code` 阶段分片）**：若 Q1..Qn 无强顺序依赖（或先跑完共享 `code/data_prep.py`），每个子代理**只读上游合同 + 仅写独占文件**（如 `code/problem{N}.py` 与 `figures/problem_{N}_results.json`），严禁互相编辑对方文件或共写 `RESULTS.md`。全部完成后主 Agent 汇总 `code/main.py`、`RESULTS.md` 并统一跑 `mma gate code --workspace .`。
3. **并行制图（`figures` 阶段分片）**：按「数据图组 / 架构图组 / 备选加分图组（`figures/_optional/`）」分片并发，各自仅写分配的 `figures/fig_<id>.*`；主 Agent 合并 `figures/FIGURE_SOURCES.json` 与 `figures/latex_includes.tex` 后统一跑 `mma gate figures --workspace .`，再邀请用户挑选备选图。
4. **并行终审与独立批判官（Model / Formula-Code Critic）**：当 `subagent_mode` 为 `auto`/`parallel` 时，除编译并行终审外，可在 `modeling` 末与 `code` 末派发只读批判子代理（仅读 `MODELING_REPORT.md`、`MODEL_RISK_PROBE.json`、`code/`、`EXPERIMENT_LEDGER.jsonl`，不改文件）独立挑刺假设漏洞、量纲错位与“论文公式 ≠ 代码实现”偏差。

## 4. 核心差异化武器库速查

- **96 套 HMML-Lite 方法知识库（L1 目录 + 6 维分面路由）& 32 个纯 Python 算法 API 契约（Phase M1）**：先用 `mma model catalog`（MCP `recommend_modeling_methods(mode="catalog")`）一眼通览全库，再用 `mma model recommend "<题面>" --task-family ... --objective-count ... --data-structure ... --workspace .` 精准路由，调用算法前用 `mma model algo-spec <函数名>`（`mode="algorithm_spec"`）查看实时反射签名、精确 `return_keys` 与示例；增改库后跑 `mma eval retrieval` 守住 Recall@3/MRR 红线
- **6 维风险探测 & SymPy 量纲/守恒校验（Phase M2/M3）**：`mma model probe --workspace .`（输出 `MODEL_RISK_PROBE.json`）/ `mma model sanity --workspace .`（MCP `probe_modeling_risks`）
- **Human Gate 建模决策审批（同步至 Web 展示台，Phase M2）**：`mma decide propose q1_model --title "..." --options-json '[...]'` → `mma decide choose q1_model opt_a --rationale "..."`（MCP `record_modeling_decision`），自动维护 `DECISION_LOG.md`
- **Baseline Gate → 诊断 → Improved/Final Arena 实验台账（Phase M3）**：`mma exp log q1 baseline ...` → `mma exp log q1 improved ...` → `mma exp compare q1` → `mma exp promote <run_id>`（MCP `manage_experiments`）
- **论文断言双向溯源 & ModelingJudge 100 分评审（Phase M4）**：`mma verify claims --workspace .` / `mma eval run --workspace .` / `mma eval list`（MCP `verify_claim_trace`）

- **一站式配图路由（强烈建议赛题分析阶段先调）**：`mma figure recommend "多目标优化 碳排放" --scene 国赛`（MCP `plan_figure_pack`）——一次返回三件套蓝图、推荐配方、CNS 多面板剧本、架构模板与审计色卡
- **274 套全代码数据图配方（含 156 套 journal + `#36–#40` 高阶饰件 + `#41–#44` 三联证据板）**：`mma recipe search "关键词" --code-only` → `mma recipe get <category> <num>`
- **13,048 条离线 CNS 顶刊多面板剧本 & 19 套 WCAG 审计色卡**：`mma cns search "能源 空间演化" --panels 3 --contact-sheet --workspace .` / `mma cns palettes --colorblind-only`（MCP `search_cns_references` / `get_cns_palette`）
- **188 套竞赛图示模板（HTML/DrawIO）+ 核心主图 A/B 选优**：`mma figure search "总览" --scene 国赛` → `mma figure get <id>`；`mma figure pick-ab fig_roadmap B --workspace .`（MCP `select_ab_figure`）
- **HTML 矢量 PDF + 原生可编辑 PowerPoint (.pptx) 导出**：`mma python _utils/screenshot_capture.py --file figures/fig_roadmap.html --out figures/fig_roadmap.pdf --format pdf --render-math`；`mma figure export-pptx figures/fig_roadmap.html`（MCP `export_figure_pptx`）
- **可编辑分层 3D 科研机制图（矢量 PDF + 原生 PPTX）**：`mma figure gen-image --style paper-3d-clean-base ...` → `mma figure grid-overlay base.png` → `mma figure build-3d-overlay spec.json --export-pdf --export-pptx`（MCP `prepare_3d_grid_overlay` / `build_3d_mechanism_overlay`）
- **DrawIO 导出高清图**：`mma figure export-drawio figures/fig_arch.drawio --format png --scale 4`
- **2,535 AI + CC-BY CNS 构图参考图（语义+拓扑 Top-30 去重）**：`mma ref candidates fig_arch_overview --workspace . --kind architecture --query "双流 架构" --layout twin_streams` → `mma ref use fig_arch_overview <ref_id>`
- **真实学术文献与 BibTeX（严禁编造）**：`mma scholar bibtex "<主题>" --max 5` / `mma arxiv search "<主题>"`
- **Word 导出工作流**：`mma docx precheck paper/main.md` → `mma docx export --source paper/main.md --output paper/main.docx --profile competition_zh.json --workspace .`
- **账号密码本管理（4 项可选凭据）**：`mma config list` / `mma config set image --protocol auto --base-url ... --api-key ... --model ...` / `mma config disable image`（MCP `get_credential_guide`）
- **修改牵连与全链路一致性审计**：`mma impact snapshot --workspace .` → 修改内容后必跑 `mma impact check --workspace .`（MCP `check_change_impact`）
- **弹性备选图池（`n ≤ m ≤ n+5`）**：`mma figure list-optional --workspace .` / `mma figure register-optional <name> --title ... --reason ...` / `mma figure adopt-optional <name>`（MCP `manage_optional_figures`）
- **异构外部审稿（防超时）**：`mma review start --prompt-file ...` → `mma review status <job_id>`
- **静默成果展示台管理（不弹窗）**：`mma preview . --port 18765 --background` / `mma preview . --stop`

## 5. 不可妥协的铁血红线（Tier-A 精准铁血门禁）

1. **数字 100% 溯源与改后同步**：论文正文、表格与图表中出现的每个数值必须来自 `mma python` 实际运行结果；凡修改任意内容后必须跑 `mma impact check` 核对摘要/符号表/表格/图表/结论联动，零断引、零孤儿核心图、零摘要数值脱节。
2. **门禁硬阻断不可绕过**：`mma gate` 在 Tier-A 模式下对以下客观违规全部 **HARD FAIL**：6 维高风险建模缺陷（`model_risk_probe`）、SymPy 量纲不齐或代数守恒违背（`math_sanity_check`）、核心子问题缺少同口径可行 Baseline + Improved/Final 对比（`baseline_arena_check`，`fast_mode` 降级为 WARN，纯理论问可标 `[EXEMPT_BASELINE]`）、论文核心结论未溯源至 `EXPERIMENT_LEDGER.jsonl` 或 L4 假定参数未做敏感性扫描（`claim_trace_check`，`fast_mode` 降级为 WARN）、裸 `read_excel`、参数虚构、结果对账矛盾、逻辑探针反号、声称方法未在代码实现（`claim_code_check --strict`）、三件套缺项、图数越界（超出 `n ≤ m ≤ n+5`）、柱图截断 y 轴或静默 `fillna(0)`（`honesty_code_check`）、色板对比度 `< 3.0:1`、PDF 印刷字号/留白缺陷、图内长句超标、TeX/Markdown 格式违规、假 DOI/假文献、DOCX 缺图缺公式、23 套赛项官方页数/字符数/20MB/匿名/AI 声明/禁止封面合并红线。
3. **图表必过视觉与规范检查**：使用 `_utils/plot_utils.py` 统一样式，出图后结合多模态查看或 `mma vision check` 消除文字重叠/截断/乱码；备选图须经用户在展示台挑选确认后再编入正文。
4. **赛制合规与匿名**：严禁在匿名盲审赛项正文中出现校名、队号或队员姓名；按 2025–2026 官方要求生成 AI 使用声明（`mma script run build_ai_disclosure`）。
