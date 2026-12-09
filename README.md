<div align="center">

# MathAgent Modeling Kit

**数学建模竞赛通用 Agent 开源套件 · Antigravity / DSH / Claude Code / Codex / Cursor 通用**

[![Release](https://img.shields.io/github/v/release/Wuyanqiao/mathagent-modeling-kit-universal?label=release)](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Agents](https://img.shields.io/badge/agents-Antigravity%20%7C%20DSH%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-blue)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

<br />

<img src="assets/logo.png" width="260" alt="MathAgent Modeling Kit Logo" />

<br />

**[Supported Agents](#supported-agents)** &nbsp;·&nbsp; **[一句话安装 Prompt](#一句话安装-prompt)** &nbsp;·&nbsp; **[Download](#download)** &nbsp;·&nbsp; **[Features](#features)** &nbsp;·&nbsp; **[常用命令](#常用命令)** &nbsp;·&nbsp; **[Developing](#developing)**

</div>

---

## Supported Agents

开箱自动探测本机已安装的通用编码 Agent，先备份原配置再幂等注入 **23 套竞赛 Skills + 33 个 MCP 工具 + 全局 `mma` CLI**；无 MCP 时全量 `mma` 命令 100% 等价运行：

<p>
  <kbd><img src="assets/icons/antigravity.svg" width="15" valign="middle" /> Antigravity</kbd> &nbsp;
  <kbd><img src="assets/icons/dsh.svg" width="15" valign="middle" /> DeepSeek Harness (DSH)</kbd> &nbsp;
  <kbd><img src="assets/icons/claude.svg" width="15" valign="middle" /> Claude Code</kbd> &nbsp;
  <kbd><img src="assets/icons/codex.svg" width="15" valign="middle" /> Codex CLI</kbd> &nbsp;
  <kbd><img src="assets/icons/cursor.svg" width="15" valign="middle" /> Cursor</kbd> &nbsp;
  <kbd><img src="assets/icons/agents.svg" width="15" valign="middle" /> ~/.agents/skills</kbd> &nbsp;
  <kbd>+ any MCP / CLI Agent</kbd>
</p>

---

## 一句话安装 Prompt

复制下面这句发给你的 Agent（Antigravity / DSH / Claude Code / Codex / Cursor 均可）：

```text
请帮我下载并安装以下仓库的最新 Release 套件：
https://github.com/Wuyanqiao/mathagent-modeling-kit-universal
并按仓库 README 完成配置与自检后汇报给我。
```

> 安装完重启 Agent，在比赛目录发送：**「请使用 `math-modeling-orchestrator` 开始数学建模，赛题与数据在 `./data/`。」**

---

## Download

### 方式 A：下载最新 Release 压缩包（推荐）

| 发行文件 | 大小 | 说明 |
|---|---|---|
| [`mathagent-modeling-kit-universal-v1.0.4.zip`](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v1.0.4/mathagent-modeling-kit-universal-v1.0.4.zip) | ~276 MB | v1.0.4 全量套件（96 方法库 + 32 算法 + 33 MCP + 274 配方 + 13,048 CNS + 48 项 pytest） |
| [`mathagent-modeling-kit-universal-v1.0.4.zip.sha256`](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v1.0.4/mathagent-modeling-kit-universal-v1.0.4.zip.sha256) | 111 B | SHA-256：`47a4956fe097bd4472a94b6fa1e97297412033485a278e9d3af45627cd3595b3` |

### 方式 B：直接克隆开源代码仓库

```bash
git clone https://github.com/Wuyanqiao/mathagent-modeling-kit-universal.git
cd mathagent-modeling-kit-universal
```

### 3 步完成配置与自检

1. **安装 Python 依赖**（需要 Python 3.11+，建议目录路径不含空格）：
   ```bash
   pip install -r requirements.txt
   ```
2. **一键全端配置**（自动备份原配置 `*.before-mathagent-YYYYMMDD.bak`，注册全局 `mma` 与 MCP）：
   ```powershell
   # Windows
   .\setup.cmd
   ```
   ```bash
   # macOS / Linux（支持 --install-deps 自动引导依赖）
   chmod +x setup.sh mma.sh && ./setup.sh --install-deps
   ```
3. **体检并重启 Agent**：运行 `mma setup --check` 与 `mma doctor` 确认各端与引擎就绪后重启客户端。

<details>
<summary>查看 SHA-256 校验命令与各 Agent 写入路径</summary>

```powershell
# Windows
Get-FileHash .\mathagent-modeling-kit-universal-v1.0.4.zip -Algorithm SHA256
```
```bash
# macOS / Linux
shasum -a 256 -c mathagent-modeling-kit-universal-v1.0.4.zip.sha256
```

| Agent | Skills 目录 | MCP 配置 |
|---|---|---|
| Antigravity | `~/.gemini/config/skills/` | `~/.gemini/config/mcp_config.json` |
| DSH (DeepSeek Harness) | `~/.dsh/skills/` | `~/.dsh/profiles/*/cordis.patch.yml` |
| Claude Code | `~/.claude/skills/` | `~/.claude.json` |
| Codex CLI | `~/.codex/skills/` | `~/.codex/config.toml` |
| Cursor | `~/.cursor/skills-cursor/` | `~/.cursor/mcp.json` |
| 通用标准目录 | `~/.agents/skills/` | — |

</details>

---

## Features

把通用编码 Agent 从“能写零散脚本的对话助手”，升级为**赛制强约束、建模有方法论与算法底座、数值与文献 100% 可溯源、制图达出版级、全阶段硬门禁验收**的端到端数学建模工程流水线。

### 六阶段闭环与 Tier-A 精准质量门禁

以 `math-modeling-orchestrator` 为总控，开赛前通过交互表单锁定 **23 套 2025–2026 官方赛制规则**、弹性备选图池与跨宿主子代理模式（`off | auto | parallel`），按六个可验证落盘阶段推进，每阶段均有确定性硬门禁把关。

<p align="center">
  <img src="assets/fig_workflow.png" width="100%" alt="六阶段竞赛闭环与 Tier-A 门禁流水线" />
</p>

### 96 套方法知识库 × 32 个纯 Python 算法 × 确定性验证闭环

内置覆盖 8 大数学建模领域的 **96 张结构化方法卡** 与 **32 个零额外依赖纯 Python 算法**（初始化自动同步至工作区 `_utils/algorithms/`），串联编码前 6 维风险探测、SymPy 量纲/守恒校验、Human Gate 决策审批、Baseline → Improved 同口径实验擂台、论文断言双向溯源与 100 分 6 维自动评测。

<p align="center">
  <img src="assets/fig_modeling_core.png" width="100%" alt="建模知识库、纯 Python 算法与验证闭环" />
</p>

### 出版级科研制图、CNS 图谱与弹性备选图池

内置 **274 套全代码** Matplotlib 配方（含 `#41–#44` 三联证据板与 8 刊精确版宽）、**13,048 条** 全学科 CNS 顶刊图谱与 **19 套** WCAG/灰度审计色板、**188 套** HTML/DrawIO 竞赛模板（支持 Playwright 矢量 PDF 与原生 `.pptx` / 分层 3D 机制图导出）及 **2,535 张** 语义+拓扑参考图，并支持 `n ≤ m ≤ n+5` 弹性备选加分图池与三协议 AI 生图。

<p align="center">
  <img src="assets/fig_visual_engine.png" width="100%" alt="出版级科研制图与多协议可视化" />
</p>

### 四层松耦合架构与跨端无缝接力

采用 **「Skills 契约 × 双通道协议 × 共享内核 × 落盘真源」** 四层解耦设计，不绑定单一客户端；通过 **33 个高内聚 MCP 工具 + `mma` CLI** 防止上下文膨胀，配合严格隔离的 4 项可选凭据本，跳过外部 API Key 时自动零报错切至离线/免费通道。

<p align="center">
  <img src="assets/fig_architecture.png" width="100%" alt="四层松耦合系统架构" />
</p>

<p align="center">
  <img src="assets/fig_ecosystem.png" width="100%" alt="双通道防膨胀、跨端接力与可选凭据隔离" />
</p>

**Also in the box:**

- **23 套 2025–2026 官方赛制规则库**：覆盖国赛、美赛、华为杯、MathorCup、亚太杯、统计建模、数维杯、电工杯、五一、长三角、东北三省、华数杯、华中杯等，硬检页数、16,000 字符、20MB、匿名、AI 声明与电子版禁合入承诺书。
- **双模排版与免 `npm` Word 公式引擎**：支持 **19 套 LaTeX 模板** 自动引擎编译，以及内置 `docx-cn-engine`（Temml → OMML 原生可编辑 Word 公式 + `.docx` 模板占位回填）。
- **双主题静默成果展示台**：Warm Paper 浅色 / Ink Slate 深色双主题，默认静默监听 `http://127.0.0.1:18765/` 不抢弹窗，支持在线阅读 PDF/Word/Markdown/公式、决策审批、A/B 架构与备选图采纳、单文件直下与 ZIP 一键打包。
- **全链路修改牵连审计**：修改参数、模型、代码或图表后运行 `mma impact check`，自动列出下游受影响清单并拦截断引、孤儿核心图与摘要-正文数值脱节。
- **真学术文献防伪溯源**：聚合 OpenAlex / CrossRef / DBLP / Semantic Scholar / AMiner / arXiv 拉取真 BibTeX 并由确定性校验拦截编造文献。

<details>
<summary>查看全部 33 个高内聚 MCP 工具与对应 mma CLI 速查表</summary>

| 能力 | CLI 命令（所有 Agent 通用） | 对应 MCP 工具（`mathagent-modeling`） |
|---|---|---|
| 一键全端安装 / 检查 | `setup.cmd` / `mma setup --check` | — |
| 可选账号密码本（4 项凭据） | `mma config list` / `set` / `disable` | `get_credential_guide` |
| 工作区初始化（23 官方预设） | `mma init ./contest --preset cumcm` | `init_workspace` / `get_contest_spec` |
| 96 方法库 & 32 算法契约 | `mma model catalog` / `recommend` / `algo-spec` | `recommend_modeling_methods` |
| 6 维风险探测 & SymPy 校验 | `mma model probe` / `mma model sanity` | `probe_modeling_risks` |
| Human Gate 决策审批 | `mma decide list` / `propose` / `choose` | `record_modeling_decision` |
| Baseline/Improved 实验台账 | `mma exp log` / `list` / `compare` / `promote` | `manage_experiments` |
| 断言双向溯源 & 100 分评测 | `mma verify claims` / `mma eval run` | `verify_claim_trace` |
| 科学计算 Python 执行 | `mma python code/solve.py` | `run_python_script` |
| 双主题静默成果展示台 | `mma preview . --port 18765 --background` | `start_live_preview` |
| 6 阶段进度与事件上报 | `mma progress set` / `mma status .` | `report_progress` |
| 修改牵连与一致性审计 | `mma impact snapshot` / `mma impact check` | `check_change_impact` |
| 弹性备选图池（`n ≤ m ≤ n+5`） | `mma figure list-optional` / `adopt-optional` | `manage_optional_figures` |
| 一站式配图路由 | `mma figure recommend "多目标优化" --scene 国赛` | `plan_figure_pack` |
| 274 套全代码数据图配方 | `mma recipe search "三联 预测"` / `get` | `search_figure_recipes` / `get_figure_recipe` |
| 13,048 条 CNS 图谱 & 色卡 | `mma cns search "能源" --contact-sheet` / `palettes` | `search_cns_references` / `get_cns_palette` |
| 188 套竞赛图示模板 & A/B | `mma figure search "总览"` / `pick-ab` | `search_figure_templates` / `get_figure_template` / `select_ab_figure` |
| HTML 架构图 → 原生 PPTX | `mma figure export-pptx figures/a.html` | `export_figure_pptx` |
| 分层可编辑 3D 机制图 | `mma figure grid-overlay` / `build-3d-overlay` | `prepare_3d_grid_overlay` / `build_3d_mechanism_overlay` |
| 2,535 语义+拓扑参考图 | `mma ref candidates fig_arch --layout twin_streams` | `pick_reference_figures` / `use_reference_figure` |
| 真实学术文献与 BibTeX | `mma scholar bibtex "..."` / `mma arxiv search` | `search_literature` |
| Word 预检 / 导出 / 填模板 | `mma docx precheck` / `export` / `fill` | `export_docx` |
| LaTeX 编译（自动引擎） | `mma compile .` | `compile_paper` |
| Tier-A 精准铁血质量门禁 | `mma gate modeling\|code\|figures\|writing\|compile\|all` | `run_quality_gate` |
| 视觉看图质检账本 | `mma vision check data\|drawio\|tikz ...` | `vision_check_figure` |
| 异步防超时外部审稿 | `mma review start ...` → `mma review status <id>` | `review_start` / `review_status` |

</details>

---

## 常用命令

```bash
# 安装、可选凭据本与环境体检
mma setup --check                       # 检查各 Agent 的 Skills/MCP/运行时
mma config list                         # 查看 4 项可选 API 凭据状态
mma doctor                              # 体检科学库/方法库/算法/PDF/Word/CNS
mma setup --uninstall                   # 干净卸载已注入的 Skills 与 MCP

# 竞赛初始化、建模路由、风险探测与实验擂台
mma presets                             # 列出全部 23 种 2025–2026 官方预设
mma init ./contest --preset cumcm       # 初始化工作区并同步 32 个算法模块
mma model catalog                       # 浏览 8 大领域 96 套方法论目录
mma model recommend "双目标路径优化"    # 6 维分面精准推荐方法与算法契约
mma model probe --workspace .           # 编码前 6 维风险探测
mma model sanity --workspace .          # SymPy 物理量纲与守恒约束校验
mma decide list --workspace .           # 查看 Human Gate 决策审批记录
mma exp compare q1 --workspace .        # Baseline vs Improved 同口径对比

# 制图路由、弹性图池、展示台与 3D/PPTX 导出
mma preview . --port 18765 --background # 启动双主题静默成果展示台
mma figure recommend "多目标优化"       # 一站式配图路由(三件套+配方+色卡)
mma figure list-optional --workspace .  # 查看 _optional/ 弹性备选加分图池
mma recipe search "三联 预测"           # 检索 274 套全代码科研数据图配方
mma cns search "能源" --contact-sheet   # 检索 13,048 CNS 构图与 3×2 拼图
mma figure export-pptx figures/a.html   # HTML 架构图转原生可编辑 PPTX
mma scholar bibtex "topic" --max 5      # 获取真实学术 BibTeX

# 溯源核验、牵连审计、Tier-A 门禁与 100 分自评
mma verify claims --workspace .         # 论文断言 ↔ 实验台账双向溯源校验
mma impact check --workspace .          # 全链路修改牵连与一致性审计
mma gate all --workspace .              # 运行 Tier-A 全阶段确定性硬门禁
mma eval run --workspace .              # 运行 6 维 100 分建模质量自动评测
mma compile .                           # 编译 LaTeX 论文并自动调用 bibtex
mma docx precheck paper/main.md         # Word 导出前格式自检
```

---

## Developing

### 仓库目录结构

```text
mathagent-modeling-kit-universal/
├── src/mathagent_kit/    # mma CLI、33 MCP、方法路由、审批、实验台账与展示台
├── skills/               # 23 套 Agent Skills（core 6+figures 5+writing 12）
├── vendor/
│   ├── algorithms/       # 32 个零额外依赖纯 Python 数学建模核心算法
│   ├── shared-scripts/   # 116 个确定性校验、风险探测、量纲审计与绘图脚本
│   └── tools/            # 32 项专用工具（Word OMML / Playwright / 三协议生图）
├── assets/               # 96 方法库、274 配方、13,048 CNS、188 模板、23 规则
├── benchmarks/           # 6 领域建模评测基准与检索黄金测试集
├── templates/            # 19 套竞赛 LaTeX 模板、提示词与样式对照
├── tests/                # 10 个测试文件 · 48 项端到端 pytest 回归套件
├── scripts/              # 离线方法论索引构建脚本
├── bin/                  # 跨平台 CLI / MCP 启动入口
└── pyproject.toml        # 包清单与依赖声明（MIT License）
```

### 运行本地测试与检索评测

```bash
pip install -r requirements.txt pytest
pytest tests -q --tb=short              # 运行全部 48 项端到端回归测试
mma eval retrieval                      # 验证 96 套方法库检索 Top-K 召回质量
```

### License

本项目源码与工程框架基于 [MIT License](LICENSE) 开源；内置学术文献索引及期刊图谱遵循对应学术出版商及 `CC BY 4.0` 原始论文署名规范。
