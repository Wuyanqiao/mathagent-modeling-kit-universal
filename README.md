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

</div>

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

## 下载 Release 或从源码安装

### 方式 A：下载最新 Release 压缩包（推荐）

| 发行文件 | 大小 | 说明 |
|---|---|---|
| [`mathagent-modeling-kit-universal-v1.0.3.zip`](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v1.0.3/mathagent-modeling-kit-universal-v1.0.3.zip) | ~276 MB | v1.0.3 开源全量套件（23 技能 + 28 MCP 工具 + 274 配方 + 13,048 CNS + 三协议生图 + Tier-A 门禁 + 38 项 pytest） |
| [`mathagent-modeling-kit-universal-v1.0.3.zip.sha256`](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v1.0.3/mathagent-modeling-kit-universal-v1.0.3.zip.sha256) | 111 B | SHA-256：`ae0a26e9c38891270e18645c4d683db6ce5efea3a97766260c5cd4f897e6f929` |

### 方式 B：直接克隆 Git 开源仓库

```bash
git clone https://github.com/Wuyanqiao/mathagent-modeling-kit-universal.git
cd mathagent-modeling-kit-universal
```

### 一键配置与自检（4 步完成）

1. **准备目录**：使用 Release 解压目录（建议不含空格，如 `D:\Tools\mathagent-modeling-kit` 或 `~/tools/mathagent-modeling-kit`）或克隆得到的源码根目录。
2. **安装 Python 依赖**（需要 Python 3.11+）：
   ```bash
   pip install -r requirements.txt
   ```
3. **一键全端配置**：自动备份原配置（`*.before-mathagent-YYYYMMDD.bak`），注册全局 `mma` / `mathagent` / `mathagent-mcp` 命令，并向本机已安装的 Agent 幂等注入 Skills 与 MCP：
   ```powershell
   # Windows
   .\setup.cmd
   ```
   ```bash
   # macOS / Linux（支持 --install-deps 自动引导依赖）
   chmod +x setup.sh mma.sh && ./setup.sh --install-deps
   ```
4. **验证与启动**：运行 `mma setup --check` 与 `mma doctor` 确认各端与引擎就绪后重启 Agent。

<details>
<summary>查看 SHA-256 校验方法与各 Agent 写入位置</summary>

```powershell
# Windows
Get-FileHash .\mathagent-modeling-kit-universal-v1.0.3.zip -Algorithm SHA256
```
```bash
# macOS / Linux
shasum -a 256 -c mathagent-modeling-kit-universal-v1.0.3.zip.sha256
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

## v1.0.3 核心升级亮点

- **全局 CLI 升级 `mma` & 可选账号密码本（4 项凭据严格隔离）**：入口命令全面统一为 `mma`（`mma.cmd` / `mma.sh`）；新增 `mma config list / set / disable`（MCP `get_credential_guide`）清晰管理 `[image]`、`[vision]`、`[reviewer]`、`[scholar]` 4 项可选凭据，跳过或禁用时严格隔离、零报错自动切入离线/免费兜底。
- **全链路修改牵连审计 + Tier-A 精准铁血门禁**：新增 `mma impact snapshot / check`（MCP `check_change_impact`），修改参数、模型、代码或图表后自动列出全部下游牵连并硬拦截断引、孤儿核心图与摘要-正文数值脱节；内置 **23 套 2025–2026 官方赛制规则库**（`assets/contest_rules/presets_official.json`），硬核验页数 / 16,000 字符 / 20MB / 匿名 / AI 声明 / 电子版禁合入承诺书、`claim_code_check --strict`、柱图零基线诚实性及 `< 3.0:1` 对比度。
- **弹性备选加分图池（`n ≤ m ≤ n+5`）& 三协议 AI 生图**：规划 `n` 张核心图的同时允许额外产出 1–5 张备选加分图放入 `figures/_optional/`（`mma figure list-optional / adopt-optional`，MCP `manage_optional_figures`），由用户在展示台预览挑选后再编入正文；`[image]` 同时支持 `openai-images`、`gemini` 原生 `generateContent` 与 `openai-chat` 三种协议及 `auto` 识别。
- **简约双主题静默展示台 & 跨宿主子代理（28 MCP 工具 + 38 pytest）**：重设计 Warm Paper 浅色 / Ink Slate 深色双主题成果展示台，默认静默监听 `http://127.0.0.1:18765/` 不强制弹窗，支持单文件直下（`/api/download`）与 ZIP 一键打包（`/api/download-bundle`）；支持 `off | auto | parallel` 跨宿主子代理编排（Antigravity / Codex / Claude Code / DSH / Cursor）。

---

## 套件的能力

> 把通用编码 Agent 从“能写零散脚本的对话助手”，升级为**赛制强约束、数值与文献 100% 可溯源、制图达出版级、全阶段强制门禁验收**的端到端数学建模工程流水线。

<p align="center">
  <img src="assets/fig_capabilities.png" width="100%" alt="MathAgent Modeling Kit v1.0.3 套件能力总览（Nature 风格多面板图示）" />
</p>

- **启动契约与六阶段闭环（23 套 Skills + 子代理编排）**：`math-modeling-orchestrator` 开赛前锁定 **23 种 2025–2026 官方赛制预设**、数据路径、数据图风格与弹性图池（`n ≤ m ≤ n+5`）、子代理模式（`off | auto | parallel`）、静默展示台端口及 4 项可选凭据本，依次推进 `analysis → modeling → code → figures → writing → compile`。
- **零幻觉溯源与牵连审计**：论文数值源自 `mma python` 实算落盘文件并经 `facts_audit` 与 `claim_code_check --strict` 核验一致；变更后通过 `mma impact check` 检测全链路下游一致性；文献经 `search_literature` 聚合 OpenAlex / CrossRef / DBLP / Semantic Scholar / AMiner / arXiv 拉取真 BibTeX 并由 `bib_authenticity_check` 拦截伪造。
- **出版级制图、CNS 图谱与 3D/PPTX/三协议生图**：内置 **274 套全代码** Matplotlib 配方（含 `#41–#44` 三联证据板）、**13,048 条** CNS 顶刊图谱与 **19 套** `cns_*` 审计色板、**188 套** HTML/DrawIO 竞赛模板（可导出单页矢量 PDF 与原生 `.pptx`）、分层可编辑 3D 机制图管线及 **2,535 张**语义+拓扑检索参考图。
- **双模排版、Tier-A 门禁与双主题静默展示台**：支持 **23 套预设 / 19 套 LaTeX 模板**及免 `npm` 的 **`docx-cn-engine`**（Temml→OMML 原生公式，含 `.docx` 模板回填）；`mma gate` 强约束官方赛制与视觉规范；Warm Paper / Ink Slate 双主题展示台（`127.0.0.1:18765`）静默提供在线阅读、下载打包、A/B 选优与备选图采纳。*(建模、制图、排版与本地质检均离线可用；仅可选外审/视觉/生图/AMiner 凭据按需填写。)*

---

## 套件的架构

> 采用 **「标准流程契约 × 双通道协议适配 × 共享确定性内核 × 工作区落盘状态」** 四层松耦合架构——不绑定单一客户端，支持跨 Agent 无缝接力。

<p align="center">
  <img src="assets/fig_architecture.png" width="100%" alt="MathAgent Modeling Kit v1.0.3 四层松耦合系统架构（Nature 风格图示）" />
</p>

1. **轻量 MCP（28 工具）+ `mma` CLI 双通道，避免工具膨胀**：把图像回传、配图路由、CNS/配色检索、PPTX/3D 机制图导出、影响牵连审计、弹性备选图池、凭据引导、工作区初始化、受控运行、编译导出与异步外审收敛为 **28 个高内聚 MCP 工具**；重计算与批量脚本走 `mma` CLI。两者共享 `mathagent_kit` 内核，无 MCP 时 CLI 可 100% 等价替代。
2. **Skills 三包渐进式加载**：按 `core (6)` / `figures (5)` / `writing (12)` 拆解，各阶段按需读取对应 `SKILL.md`，减少单轮 Prompt 噪声。
3. **比赛工作区作为唯一事实来源**：`mma init` 在竞赛目录生成 `AGENTS.md`、`CLAUDE.md`、`_utils/`、`_templates/` 与 `.mh/` 状态账本（`writing_spec.json` / `impact_baseline.json` / `progress.json` / `events.jsonl`），换用任意 Agent 打开同目录即可无缝续跑。
4. **幂等跨端部署**：`setup_all.py` 先备份原配置再以标记块注入 Antigravity / DSH / Claude Code / Codex / Cursor，支持 `mma setup --check` 巡检与 `--uninstall` 干净回滚。

---

## 开源目录结构

```text
mathagent-modeling-kit-universal/
├── src/mathagent_kit/    # mma CLI、28 MCP、双主题展示台、门禁与内核
├── skills/               # 23 套 Agent Skills（core 6+figures 5+writing 12）
├── vendor/
│   ├── shared-scripts/   # 112 个确定性校验、绘图辅助与影响审计脚本
│   └── tools/            # 32 项专用工具（Word OMML / Playwright / 生图等）
├── assets/               # 274 配方、13,048 CNS、188 模板、2,535 参考、23 规则
├── templates/            # 19 套竞赛 LaTeX 模板、提示词与样式对照
├── tests/                # 38 项端到端 pytest 回归测试套件
├── bin/                  # 跨平台 CLI / MCP 启动入口
├── setup.cmd / setup.sh  # Windows / macOS / Linux 一键安装脚本
└── pyproject.toml        # 包清单与依赖声明（MIT License）
```

---

## 28 个高内聚 MCP 工具 & `mma` CLI 速查

| 能力 | CLI 命令（所有 Agent 通用） | 对应 MCP 工具（`mathagent-modeling`） |
|---|---|---|
| 一键全端安装 / 检查 | `setup.cmd` / `mma setup --check` | — |
| 可选账号密码本（4 项凭据） | `mma config list` / `set` / `disable` | `get_credential_guide` |
| 工作区初始化（23 官方预设） | `mma init ./contest --preset cumcm` | `init_workspace` / `get_contest_spec` |
| 科学计算 Python 执行 | `mma python code/solve.py` | `run_python_script` |
| 静默成果展示台（双主题+下载） | `mma preview . --port 18765 --background` | `start_live_preview` |
| 6 阶段进度与事件上报 | `mma progress set` / `mma status .` | `report_progress` |
| 修改牵连与一致性审计 | `mma impact snapshot` / `mma impact check` | `check_change_impact` |
| 弹性备选图池（`n ≤ m ≤ n+5`） | `mma figure list-optional` / `adopt-optional` | `manage_optional_figures` |
| 一站式配图路由（三件套+配方+色卡） | `mma figure recommend "多目标优化" --scene 国赛` | `plan_figure_pack` |
| 274 套全代码数据图配方（含三联板） | `mma recipe search "三联 预测"` / `get` | `search_figure_recipes` / `get_figure_recipe` |
| 13,048 条 CNS 构图剧本 & 审计色卡 | `mma cns search "能源" --contact-sheet` / `palettes` | `search_cns_references` / `get_cns_palette` |
| 188 套竞赛图示模板 & A/B 选优 | `mma figure search "总览"` / `pick-ab` | `search_figure_templates` / `get_figure_template` / `select_ab_figure` |
| HTML 架构图 → 原生可编辑 PPTX | `mma figure export-pptx figures/a.html` | `export_figure_pptx` |
| 可编辑分层 3D 科研机制图 | `mma figure grid-overlay` / `build-3d-overlay` | `prepare_3d_grid_overlay` / `build_3d_mechanism_overlay` |
| 2,535 AI + CC-BY CNS 语义/拓扑参考 | `mma ref candidates fig_arch --layout twin_streams` | `pick_reference_figures` / `use_reference_figure` |
| 真实学术文献与 BibTeX | `mma scholar bibtex "..."` / `mma arxiv search` | `search_literature` |
| Word 预检 / 导出 / 填模板 | `mma docx precheck` / `export` / `fill` | `export_docx` |
| LaTeX 编译（自动引擎） | `mma compile .` | `compile_paper` |
| Tier-A 精准铁血质量门禁 | `mma gate modeling\|code\|figures\|writing\|compile\|all` | `run_quality_gate` |
| 视觉看图质检账本 | `mma vision check data\|drawio\|tikz ...` | `vision_check_figure` |
| 异步防超时外部审稿 | `mma review start ...` → `mma review status <id>` | `review_start` / `review_status` |

---

## 常用命令

```bash
# 安装、可选凭据本与环境体检
mma setup --check                       # 检查各 Agent 的 Skills/MCP/运行时
mma config list                         # 查看 4 项可选 API 凭据状态
mma doctor                              # 体检科学库/Word/PDF/LaTeX/CNS/PPTX
mma setup --uninstall                   # 干净卸载已注入的 Skills 与 MCP

# 竞赛初始化、进度与静默成果展示台
mma presets                             # 列出全部 23 种 2025–2026 官方预设
mma init ./contest --preset cumcm       # 初始化标准比赛工作区
mma preview . --port 18765 --background # 启动双主题静默成果展示台
mma preview . --stop                    # 停止当前工作区展示台进程
mma status .                            # 终端查看六阶段进度与产出快照

# 建模计算、图库路由、弹性图池与 3D/PPTX 导出
mma python code/solve.py                # 使用套件科学计算环境运行脚本
mma figure recommend "多目标优化"      # 一站式配图路由(三件套+配方+色卡)
mma figure list-optional --workspace . # 查看 _optional/ 弹性备选加分图池
mma recipe search "三联 预测"          # 检索 274 套全代码科研数据图配方
mma cns search "能源" --contact-sheet  # 检索 13,048 CNS 构图与 3×2 拼图
mma figure export-pptx figures/a.html  # HTML 架构图转原生可编辑 PPTX
mma figure grid-overlay base.png       # 为 3D 无字底图生成坐标标尺参考
mma ref candidates fig_arch --layout twin_streams  # 拓扑+语义 6 宫格
mma scholar bibtex "topic" --max 5     # 获取真实学术 BibTeX

# 变更牵连审计、Tier-A 门禁与双模编译
mma impact check --workspace .          # 全链路修改牵连与一致性审计
mma gate all --workspace .              # 运行 Tier-A 全阶段确定性硬门禁
mma compile .                           # 编译 LaTeX 论文并自动调用 bibtex
mma docx precheck paper/main.md         # Word 导出前格式自检
```

---

## 开源许可

本项目代码与工程框架采用 [MIT License](LICENSE) 开源；内置学术文献索引及期刊图谱遵循对应学术出版商及 `CC BY 4.0` 原始论文署名与合规限制。
