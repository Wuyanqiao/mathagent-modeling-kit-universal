<p align="center"><img src="assets/logo.png" width="178" alt="MathAgent Modeling Kit"></p>

# MathAgent Modeling Kit · 2.0.0rc1

在 Codex、Claude Code、Antigravity、DeepSeek Harness 和 Cursor 中用一个入口完成数学建模。安装后本套件只注册 **`math-modeling-orchestrator`**。总控按任务读取 22 份内部指南，支持完整竞赛，也可以只做一张图、一次审稿或一段模型分析。

[下载 2.0.0rc1 预发布包](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v2.0.0rc1/mathagent-modeling-kit-universal-v2.0.0rc1.zip) · [SHA-256 校验文件](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v2.0.0rc1/mathagent-modeling-kit-universal-v2.0.0rc1.zip.sha256) · [历史发行版](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases) · [MIT 许可](LICENSE)

## 从一个入口开始

直接对 Agent 说明需求，也可以显式指定技能。

> `$math-modeling-orchestrator` 请只根据附件画图。先给我看可选版式和配色。第一问的分布给我三种图型，第二问的相关性给我两种，其余各出一张。

> `$math-modeling-orchestrator` 只审阅这篇论文，核对摘要中的数值和实验记录，列出无法追溯的结论。

`mma capabilities routes` 可查看八类任务的指南与适用字段。完整竞赛按八组确认需求，单项任务只确认相关事项。用户确认前不运行赛题脚本，不额外生成结果图。支持逐图指定候选总数与类型，在对话中选择定稿，无需常驻服务。

| 入口内的能力 | 如何查看 |
|---|---|
| 74 个启动字段、23 套赛制预设、96 份方法卡、32 个核心算法 | [完整能力目录](CAPABILITIES.md) · [开工与验收实例](WORKFLOW.md) |
| 6 种学术版式和 Nature、54 套固定色板、274 份独立可运行配方及缩略图 | `mma figure catalog` 或 `browse_figure_gallery` |
| 37 个 MCP 工具及本地 CLI | `mma capabilities --check` · `mma doctor` |
| 任务恢复、证据核验和交付 | [历史赛题回归范围](benchmarks/contest_cases/README.md) |

## 一、安装和升级

### 1. 获取套件

下载上方 ZIP 和同名校验文件。Windows 可用 `Get-FileHash .\mathagent-modeling-kit-universal-v2.0.0rc1.zip -Algorithm SHA256` 比对，macOS / Linux 可用 `shasum -a 256 -c mathagent-modeling-kit-universal-v2.0.0rc1.zip.sha256`。Windows 建议解压到较短的路径，例如 `D:\Tools`。解压后进入 `mathagent-modeling-kit`。也可克隆指定版本。

```bash
git clone --branch v2.0.0rc1 https://github.com/Wuyanqiao/mathagent-modeling-kit-universal.git mathagent-modeling-kit
```

### 2. 准备环境

发行包和源码仓库包含脚本、模板、图库和 Word 导出组件，未打包完整 Python 或 TeX 发行版。在套件目录使用 Python 3.11 及以上版本运行 `python -m pip install -r requirements.txt`。已有独立的 Windows 便携运行库时可放在 `runtime/`，启动器会优先使用。原生 Word 公式需要 Node.js，PDF 编译需要 MiKTeX 或 TeX Live。

使用 `mma compile`、MCP 编译工具或工作流编译论文时，先尝试本地宏包。遇到缺少的发行版文件，再由 MiKTeX 按需安装，或用 TeX Live 的 `tlmgr` 查询并安装所属宏包。仅调用发行版包管理器，不自动提升权限。安装需要联网和写权限。缺失的章节、图片和文献库需由作者提供。查看 JSON 中的 `package_repairs` 可了解处理结果。设置环境变量 `MATHAGENT_OFFLINE=1` 或 `MATHAGENT_TEX_AUTO_INSTALL=0` 可关闭在线补包。

### 3. 安装到检测到的 Agent

**Windows（CMD / PowerShell）**：
```powershell
cd mathagent-modeling-kit
.\setup.cmd
```

**macOS / Linux**：
```bash
cd mathagent-modeling-kit
chmod +x setup.sh mma.sh
./setup.sh --install-deps
```

这条命令会**全自动、幂等、先备份原配置再合并**，一次性完成：
1. **全局 CLI 注册**：注册 `mma`、`mathagent`、`mathagent-mcp` 命令，任何终端与 Agent Shell 随手可调。
2. **本地可选凭据文件**。在 `~/.mathagent/config.toml` 中可配置概念生图、外部看图、外部审稿和 AMiner。密钥只在本地通过 `mma config set` 维护。即使已有密钥，也要单独确认本项目可使用哪些服务。未授权时用本地图表、确定性检查和宿主自审。文献选择 `offline_provided` 时仅使用已有资料。
3. **自动探测并接入本机全部通用 Agent（单个总控技能 + `mathagent-modeling` MCP）**：
   - **Antigravity**：写入 `~/.gemini/config/skills/` + 合并 `mcpServers["mathagent-modeling"]` 到 `~/.gemini/config/mcp_config.json`
   - **DSH（DeepSeek Harness）**：写入 `~/.dsh/skills/` + 合并 `@deepseek-ai/dsh-mcp-client` 到 `~/.dsh/profiles/*/cordis.patch.yml`
   - **Claude Code**：写入 `~/.claude/skills/` + 合并 `mcpServers["mathagent-modeling"]` 到 `~/.claude.json`
   - **Codex CLI**：写入 `~/.agents/skills/` + 合并 `[mcp_servers.mathagent-modeling]` 到 `~/.codex/config.toml`
   - **Cursor**：写入 `~/.cursor/skills-cursor/` + 合并 `mcpServers["mathagent-modeling"]` 到 `~/.cursor/mcp.json`
   - **通用标准目录**：与 Codex 共用一个入口，位于 `~/.agents/skills/`

> 安装完成后，**重启一次你的 Agent 客户端（Antigravity / DSH / Claude Code / Codex / Cursor）**即可生效！

### 从 1.x 升级

先用 `mma setup --check` 检查本机，或用 `mma install-skills --target codex --dry-run --json` 查看单个客户端的迁移范围。旧版 `--packs core,writing,figures` 参数仍可用，任何选择都安装完整总控。安装器比较已发布的原始指南指纹，已知旧目录移到技能扫描目录旁的 `_mathagent_backups/`，自定义的其他同名技能保留并列入 `preserved`。未标记的同名总控先备份。套件管理的总控目录会被更新，个人修改请另存。重启客户端后确认本套件仅有一个入口，`SKILL.md current` 应为 `1/1`。

旧项目没有已确认的启动记录时，先补齐清单。更改配置前展示差异并取得用户同意。使用 `allow_reinit: true` 重新初始化并同步工具时，套件会检查 `_utils` 中的绘图引擎、插画工具、五份绘图配方和两份指南。仅升级内容与已知原件完全一致的旧文件，备份到该项目的 `.mh/gallery-backup-*`。自定义或无法识别的副本会保留并提示。结果中的 `gallery_migration` 列出实际更新、备份和保留项。

常用维护命令：
```powershell
mma setup --check       # 查看本机所有 Agent 的 Skills / MCP / 运行时就绪状态
mma doctor              # 深度体检 Python 科学库、Word 公式引擎、HTML->PDF、LaTeX、DrawIO 与资产库
mma setup --uninstall   # 干净卸载所有 Agent 中的技能与 MCP 注入（保留原配置备份）
```

---

## 二、内置竞赛资产与核心能力

- **统一启动前确认门禁（`mma intake` / `get_startup_checklist`）**：完整竞赛任务在创建工作区、运行脚本、画图或调用外部服务前，先只读检查缺失项并分批向用户确认全部适用选择（赛制预设、交付格式、数据位置、建模与验证策略、执行与子代理并行节奏、精细化绘图与多图型变体、真实文献与外部服务授权、质量门禁与牵连审计），**仅在用户显式确认（`confirmed: true`）后**才调用 `mma init <ws> --intake <path>`（MCP `init_workspace`）落盘；已初始化项目续跑则自动沿用 `.mh/writing_spec.json` 中的已确认计划，无静默建库。
- **96 套 HMML-Lite 建模方法论知识库 + 32 个已验证纯 Python 核心算法库（Phase M1）**：覆盖运筹优化、时序预测、综合评价、机理微分方程、因果计量、可解释机器学习、图论空间与博弈不确定性 8 大领域 96 张结构化方法卡（含数学形式、前提陷阱、Baseline 配对与三件套配方映射），以及 `vendor/algorithms/` 32 个纯 Python 零额外依赖可复用算法（自动同步至工作区 `_utils/algorithms/`），涵盖 AHP（含 Saaty CR<0.10）、熵权/CRITIC/博弈组合赋权、TOPSIS/RSR/GRA/DEA-CCR、Pareto 膝点/ε-约束/MILP/NSGA-II、GM(1,1)/去泄漏滚动 CV/共形区间、SEIR+ODE 雅可比参数反演、TWFE-DID/平行趋势/安慰剂/PSM、OAT 龙卷风/Sobol-Saltelli/蒙卡 VaR·CVaR、Moran's I/网络中心性/IDW-LOOCV。
- **6 维风险探测 + SymPy 量纲/守恒校验 + Human Gate 决策审批（Phase M2–M3）**：编码前自动运行 6 维确定性风险探测（`mma model probe` → `MODEL_RISK_PROBE.json`）拦截小样本硬套深度模型、超大规模整数规划无备选、未归一化多目标与 L4 假定无扫描区间；SymPy 符号引擎核查核心方程物理量纲齐次性与代数守恒/单纯形约束（`mma model sanity`）；关键建模分歧通过 `mma decide`（MCP `record_modeling_decision`）完成 Human Gate 确认并沉淀为 `DECISION_LOG.md`。
- **Baseline→Improved Arena 实验台账 + 论文断言双向溯源 + ModelingJudge 100 分评测（Phase M3–M4）**：以不可变台账 `EXPERIMENT_LEDGER.jsonl` 记录各问 `baseline / improved / final / ablation / sensitivity` 实验，自动生成同口径对比 `figures/problem_*_arena.json`（常规竞赛模式 `baseline_arena_check` 硬阻断、`fast_mode` 下 WARN，纯理论问可标 `[EXEMPT_BASELINE]`）；写作与编译阶段强制核验 `CLAIM_TRACE.md`（论文核心数字 ↔ `run_id` ↔ JSON 键位）及 `PARAMETER_SOURCES.json` L1–L4 合规（`claim_trace_check`）；内置 6 领域 `ModelingBench-Mini` 基准与 6 维 100 分 `ModelingJudge`（`mma eval run`）。
- **23 套 2025–2026 官方赛制规则预设 + 内置 Word 原生公式引擎**：涵盖国赛（`cumcm` / `cumcm-docx`）、美赛（`mcm` / `mcm-docx`）、华为杯（`huawei` / `huawei-docx`）、MathorCup（`mathorcup` / `mathorcup-docx` / `mathorcup-bigdata`）、亚太杯（`apmcm` / `apmcm-docx` / `apmcm-zh`）、统计建模（`stats` / `stats-docx`）、数维杯（`shuweibei`）、电工杯（`diangongbei`）、五一（`wuyi`）、长三角（`changsanjiao`）、东北三省（`dongsansheng`）、华数杯（`huashubei`）、华中杯（`huazhong`）及通用中英文模板（`default-zh` / `default-en`），附核定官方规则库（`assets/contest_rules/presets_official.json`）与合规硬门禁。
- **274 套全代码数据图配方 + 确定性规划与按需多图型变体对比（默认 1 张）**：配合 `plan_figure_pack` 一站式路由与 `#41–#44` 三联证据板，按 `[RESULT] + [COMPARE] + [VALIDATE]` 产出规划图表；默认 `figure_variants = 1` 直接落盘 `figures/<name>.*`，不额外生成备选图池或强制双稿。仅当用户明确为某个目标图指定 `figures[图名].variants >= 2` 或用旧版 `figure_variants` 和 `variant_targets` 指定该图时，基于同一数据在 `figures/_variants/<name>/1.*`, `2.*`, … 与 `meta.json` 生成多种真正不同的图表类型，直接在对话中展示本地文件供用户挑选，随后用 `mma figure pick-variant`（MCP `select_figure_variant`）原子晋升所选编号至 `figures/<name>.*` 并仅将选定版本编入正文。
- **13,048 条全学科 CNS 顶刊图谱与实测色卡（离线可用 + 按需 3×2 接触表）**：内置全学科 CNS 顶刊图谱离线索引（含 10,797 条顶刊图注与 3,638 条解析多面板结构）与 19 套经 WCAG/灰度审计的 `cns_*` 角色色板，支持 Matplotlib/HTML 离线供色、多面板版式剧本、离线模板缩略图与按需 3×2 视觉接触表（`mma cns search --contact-sheet` / `mma cns palettes`）以及 2,535+ 离线/CC-BY 构图参考检索。
- **188 套离线图示模板 + 原生可编辑 PPTX + 分层可编辑 3D 机制图 + 授权式 AI 概念图**：支持 HTML+CSS 矢量 PDF / DrawIO / TikZ 离线绘制架构与技术路线图，一键导出原生可编辑 `.pptx`（`mma figure export-pptx`），支持无字 3D 底图 + 网格坐标锚点 + 矢量标注层的分层 3D 科研机制图；外部 `[image]`（兼容 `openai-images` / `gemini` / `openai-chat` 三协议）仅在用户配置且于本次任务显式授权 `ai_diagram_opt_in=external_if_configured` 时用于概念图/3D 无字底图，严禁用于定量数据图。
- **全链路修改牵连审计 + 本地进度台账 + Tier-A 确定性质量门禁**：全程通过 `PROGRESS.md` / `.mh/progress.json`（`mma progress` / `mma status`）记录六阶段状态，无后台服务器与弹窗；修改任意参数、模型、代码、图表或论文章节后运行 `mma impact check`（MCP `check_change_impact`）列出全部下游牵连清单并硬拦截断引、孤儿核心图与摘要-正文数值脱节；`mma gate` 严格校验 23 套官方赛制红线、柱图零基线诚实性、色板 `< 3.0:1` 对比度与声称-代码一致性。

---

## 三、给通用 Agent 的标准起手指令与 CLI 用法

重启 Antigravity / DSH / Claude Code / Codex / Cursor 后，在你的比赛目录直接发一句：

> 「请使用 `math-modeling-orchestrator` 技能开始一场数学建模竞赛。赛题和附件在 `./raw_data/`，请先按启动确认清单向我分批确认竞赛预设、建模与验证方案、绘图类型及是否需要指定目标图的多图型对比、运行与并行节奏、以及外部服务授权；待我确认汇总后再初始化工作区并按六阶段推进。」

Agent 默认按八组问题分批提问。已提供的信息只需核对。八组分别为赛题与规则、数据与授权、建模与验证、资源与协作、数据图、图示与插画、论文写作、服务与交付。每组可接受推荐、局部修改、查看示例或返回重选。统计建模会另外问是否需要英文摘要，以及缺少数据时可以采用哪些来源。使用自定义模板时，要提供与交付格式匹配的 `.tex`、`.docx` 或 `.dotx` 主文件路径。

### 开工前看样图、选版式和配色

Agent 在绘图问答时主动展示 [7 种版式样图](assets/gallery_guides/styles.png) 和 [54 套配色色卡](assets/gallery_guides/palettes.png)。两张都是随包提供的离线示例。版式图每排两项，色卡每排三套，从左上角 01 开始，逐行从左到右。可直接报编号、行列或名称。Agent 会回显选项供核对，并把名称转换成配置所需的 ID。

例如，“版式 02，色卡第 6 排第 1 套，流程图用现代靛蓝。第 1 问结果图让我从折线图、分组柱状图和点图中选一种，其他图直接定稿。” 对应柔和网格 `soft_grid`、16 号海洋色板 `ocean` 和靛蓝流程图。候选总数三种，包含最终选中的一种。同一图的 PDF 和 PNG 计作一种。

| 需要选择的内容 | `mma figure catalog` 后的目录名 | 选择范围 |
|---|---|---|
| 数据图版式与细节 | `styles`、`custom` | 01–06 为标准学术版式，可调整边框、网格、线宽、字号、图例和背景。07 为 Nature，仅微调网格和线宽。 |
| 数据图配色 | `palettes` | 35 套常规色板和 19 套 CNS 色板。还可选学科匹配、随机或自定义。自定义时给出至少两个不同的 `#RRGGBB` 色值。 |
| 论文栏宽 | `publishers` | 默认跟随比赛模板，也可以从 Nature、Science、Cell、PLOS、Elsevier、IEEE、BMC 和 ACS 的 23 项栏宽记录中选择。 |
| 数据图的表达方式 | `purposes`、`groups`、`recipes` | 从 10 类目的查找 102 个图型组和 274 份带缩略图的代码配方。可指定多个偏好，也可自动匹配。 |
| 流程图与架构图 | `templates`、`diagram_palettes` | 188 套 HTML 模板分为 9 类，其中 169 套另有可编辑的 DrawIO 源文件。可独立选墨白、期刊蓝、雾蓝灰或黑白打印。 |
| 科研插画 | `illustrations` | 丰满插画、简洁线稿、期刊扁平、线描点彩、块面剪影、工程线图。另行确认是否授权外部生图。 |
| 构图参考 | `ai`、`cns` | 2,535 个 AI 顶会图例和 13,048 条 CNS 索引。可按题材自动匹配，或限定来源并指定条目。 |

```bash
mma figure catalog
mma figure catalog palettes --limit 54
mma figure catalog groups --fit "看分布"
mma figure catalog recipes --group violin --category journal --limit 3 --offset 0 --json
mma figure catalog templates --engine drawio --palette mist --query "总览"
mma figure catalog templates --engine image
mma figure catalog publishers --category ieee
mma figure catalog cns --query "energy" --limit 5
```

MCP 调用 `browse_figure_gallery(section="styles", include_images=true)` 和 `browse_figure_gallery(section="palettes", include_images=true)` 获取编号图。其他目录沿用同一工具。一般每页 20 项，单页上限 100 项。色板默认全部列出。配方、模板和 AI 参考图等逐条附图时每页最多 4 项。下一页沿用筛选条件，将 `offset` 设为上页返回的 `next_offset`。按条目的 `number` 和 `id` 对照，筛选后仍使用原目录编号。

模板目录用 `engine=drawio` 只看可编辑源文件，用 `engine=image` 查看 14 套模板的 18 个插画范例。现有范例均为丰满插画，其余五种画法提供文字说明，可在获准生图时应用。离线选择风格和生成配置文件不调用付费服务。

浏览目录只读取本地资产。选中参考域、配方或模板不会自动增加成品图数。选择 `figure_reference=none` 时跳过参考检索。仅在 `cns_contact_sheet` 获准且明确请求时，才按需联网获取参考图。

### 从用户确认到选中定稿

以下 `intake.json` 示例适用于题面已粘贴、用户已看过并同意其余推荐项且已确认开始的情况。若用户只回答了部分问题，保留未答项，继续提问。查看完整选项和说明可用 `mma intake` 或 MCP `get_startup_checklist(full=true)`。

```json
{
  "preset": "cumcm",
  "title": "城市客流趋势分析",
  "problem_scope": "all",
  "data_source": "pasted",
  "figure_style": "academic",
  "figure_style_family": "soft_grid",
  "figure_palette": "ocean",
  "diagram_style": "indigo",
  "control_mode": "grouped",
  "figures": {
    "fig_q1_result": {"variants": 3, "types": ["折线图", "分组柱状图", "点图"]},
    "fig_q2_corr": {"variants": 2, "types": ["相关矩阵热图", "气泡热图"]},
    "fig_q3_prediction": {"variants": 1, "types": ["预测区间折线图"]}
  },
  "use_defaults": true,
  "confirmed": true
}
```

从命令行核对清单和选择图表时，可按下面的顺序操作。初始化仅保存计划。待求解完成后，由 Agent 使用相同的真实结果绘制所选图型，在对话中展示候选并等待选择。

```bash
# 1. 只读查看全部启动配置项与校验草稿（不创建任何文件）
mma intake --json
mma intake --answers intake_draft.json --json

# 2. 用户显式确认汇总后（intake.json 中 confirmed: true），初始化工作区
mma init ./contest --intake intake.json

# 3. 待 Agent 绘制好指定图的三种候选后，列出可选项
mma figure list-variants --workspace ./contest
# 4. 仅在用户选定编号 2 后执行
mma figure pick-variant fig_q1_result 2 --workspace ./contest
```

项目命令请在工作区中执行。跨目录调用检索、外部生图、看图或审稿时，CLI 传入 `--workspace ./contest`，MCP 传入 `workspace`，以便读取该项目的授权。单独运行第三方脚本不受这些入口管理。

---

## 四、核心命令 & MCP 工具速查

当前共提供 37 个 MCP 工具。开工前可直接使用只读目录和问卷。

| 能力 | CLI 命令（所有 Agent 通用） | 对应 MCP 工具（`mathagent-modeling`） |
|---|---|---|
| 一键全端安装 / 检查 / 体检 | `setup.cmd` / `mma setup --check` / `mma doctor` | — |
| 能力检索与覆盖检查 | `mma capabilities` / `mma capabilities --check` | `browse_capabilities` |
| 配色、参考图与数据适配 | `mma figure inspect --payload visual.json` | `inspect_visual` |
| 任务调度与验收 | `mma workflow status` / `mma workflow audit` | `manage_execution` |
| 模型对照、正文和图表溯源 | `mma evidence help` / `mma evidence audit` | `manage_evidence` |
| 启动前确认清单（只读、零副作用） | `mma intake [--answers PATH] [--json]` | `get_startup_checklist` |
| 离线图库与编号样图 | `mma figure catalog [section] --limit 20 --offset 0 --json` | `browse_figure_gallery` |
| 工作区初始化（需已确认 intake） | `mma init ./contest --intake intake.json` / `mma presets` | `init_workspace` / `get_contest_spec` |
| 本地可选凭据状态（4 项，绝不对话索钥） | `mma config list` / `mma config set <section> ...` / `disable` | `get_credential_guide` |
| 96 方法库（L1 目录+6 维分面）& 32 算法契约 | `mma model catalog` / `recommend "..." --objective-count multi` / `algo-spec <fn>` | `recommend_modeling_methods` |
| 6 维风险探测 & SymPy 量纲/守恒校验 | `mma model probe --workspace .` / `mma model sanity --workspace .` | `probe_modeling_risks` |
| Human Gate 决策审批（`DECISION_LOG.md`） | `mma decide list` / `propose` / `choose <id> <opt>` | `record_modeling_decision` |
| Baseline/Improved 实验台账 & Arena | `mma exp log` / `list` / `compare q1` / `promote <run_id>` | `manage_experiments` |
| 论文断言溯源 & ModelingJudge / 检索评测 | `mma verify claims` / `mma eval run` / `mma eval retrieval` | `verify_claim_trace` |
| 科学计算 Python 执行 | `mma python code/solve.py` | `run_python_script` |
| 本地 6 阶段进度与状态看板 | `mma progress set <stage> running --note "..."` / `mma status .` | `report_progress` |
| 修改牵连与全链路一致性审计 | `mma impact snapshot` / `mma impact check --workspace .` | `check_change_impact` |
| 一站式配图路由（三件套+配方+色卡） | `mma figure recommend "多目标优化 碳排放" --scene 国赛` | `plan_figure_pack` |
| 274 套全代码数据图配方（含三联板与缩略图） | `mma recipe search "三联 预测"` / `mma recipe get advanced 41` | `search_figure_recipes` / `get_figure_recipe` |
| 13,048 条 CNS 构图剧本 & 审计色卡 | `mma cns search "能源 空间演化" --panels 3 --contact-sheet` / `mma cns palettes` | `search_cns_references` / `get_cns_palette` |
| 188 套离线竞赛图示模板（HTML/DrawIO） | `mma figure search "总览" --scene 国赛` / `mma figure get <id>` | `search_figure_templates` / `get_figure_template` |
| 按需多图型变体列举与原子晋升 | `mma figure list-variants` / `mma figure pick-variant <fig> <idx> --workspace .` | `select_figure_variant` |
| HTML 架构图 → 原生可编辑 PPTX | `mma figure export-pptx figures/fig_roadmap.html` | `export_figure_pptx` |
| 可编辑分层 3D 科研机制图 | `mma figure grid-overlay base.png` / `mma figure build-3d-overlay spec.json --export-pdf --export-pptx` | `prepare_3d_grid_overlay` / `build_3d_mechanism_overlay` |
| 2,535 AI + CC-BY CNS 语义/拓扑参考 | `mma ref candidates fig_arch --query "双流" --layout twin_streams` | `pick_reference_figures` / `use_reference_figure` |
| 真实学术文献与 BibTeX | `mma scholar bibtex "..."` / `mma arxiv search "..."` | `search_literature` |
| DrawIO 高清导出 | `mma figure export-drawio figures/a.drawio --format png` | — |
| Word 预检 / 导出 / 填模板 | `mma docx precheck` / `mma docx export` / `mma docx fill` | `export_docx` |
| LaTeX 编译（自动引擎） | `mma compile .` | `compile_paper` |
| Tier-A 确定性质量门禁 | `mma gate modeling\|code\|figures\|writing\|compile\|all` | `run_quality_gate` |
| 视觉看图质检账本 | `mma vision check data\|drawio\|tikz ...` / `mma vision status` | `vision_check_figure` |
| 异步外部审稿（授权且已配置时） | `mma review start ...` → `mma review status <id>` | `review_start` / `review_status` |

## 五、开发与复验

从套件根目录运行下面的命令。绘图使用演示数据和离屏画布，加 `--publication` 会调用正式导出函数并重新打开输出文件。模板检查在临时目录为缺失正文填充短示例，关闭在线补包后连续编译两轮并解析 PDF。测试通过只能说明示例与模板可用，实际论文需另行做数据、引用与版式核验。

```bash
python -m pip install pytest
python -m pytest -q tests
python benchmarks/render_gallery.py
python benchmarks/render_gallery.py --publication
python benchmarks/compile_templates.py
python scripts/build_capabilities.py
mma capabilities --check
```

本版重写了曾共用 19 个基础示例的 117 条配方，并补改了 15 条使用固定条件分支的示例。每条示例分别定义数据、绘图逻辑与布局，可复用数值和几何工具。测试会忽略演示随机种子与输出文件名比较代码，并检查缩略图是否存在。需要重新生成缩略图时运行 `python benchmarks/render_gallery.py --thumbnails 新目录`。
