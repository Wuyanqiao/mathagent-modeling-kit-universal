<div align="center">

# MathAgent Modeling Kit

**数学建模竞赛通用 Agent 套件 · Antigravity / DSH / Claude Code / Codex / Cursor 通用**

[![Release](https://img.shields.io/github/v/release/Wuyanqiao/mathagent-modeling-kit-universal?label=release)](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/latest)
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

## 下载 Zip 包与一键安装

| 发行文件 | 大小 | 说明 |
|---|---|---|
| [`mathagent-modeling-kit-universal-v1.0.2.zip`](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v1.0.2/mathagent-modeling-kit-universal-v1.0.2.zip) | ~276 MB | v1.0.2 通用全量套件（23 技能 + 25 MCP 工具 + 274 配方 + 13,048 CNS 图谱 + 原生 PPTX/3D 机制图 + 30 项 pytest） |
| [`mathagent-modeling-kit-universal-v1.0.2.zip.sha256`](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v1.0.2/mathagent-modeling-kit-universal-v1.0.2.zip.sha256) | 111 B | SHA-256：`370f636812407733f2de5f3d468034334fb4a6483fd98057a10d570369652233` |

1. **下载并解压**：解压到不含空格的路径（例如 `D:\Tools\mathagent-modeling-kit` 或 `~/tools/mathagent-modeling-kit`）。
2. **安装 Python 依赖**（需要 Python 3.11+）：
   ```bash
   pip install -r requirements.txt
   ```
3. **一键全端配置**：自动备份原配置（`*.before-mathagent-YYYYMMDD.bak`），注册全局 `ma` / `mathagent-mcp` 命令，并向本机已安装的 Agent 幂等注入 Skills 与 MCP：
   ```powershell
   # Windows
   .\setup.cmd
   ```
   ```bash
   # macOS / Linux（支持 --install-deps 自动引导依赖）
   chmod +x setup.sh ma.sh && ./setup.sh --install-deps
   ```
4. **验证与启动**：运行 `ma setup --check` 与 `ma doctor` 确认各端与引擎就绪后重启 Agent。

<details>
<summary>查看 SHA-256 校验方法与各 Agent 写入位置</summary>

```powershell
# Windows
Get-FileHash .\mathagent-modeling-kit-universal-v1.0.2.zip -Algorithm SHA256
```
```bash
# macOS / Linux
shasum -a 256 -c mathagent-modeling-kit-universal-v1.0.2.zip.sha256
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

## v1.0.2 核心升级亮点

- **274 套全代码数据图配方 + 证据链三件套门禁 + 一站式配图路由**：新增 `advanced` `#36–#40` Rougier 高阶饰件及 `#41–#44` 预测/优化/评价/机理**三联证据板**（`[RESULT+COMPARE+VALIDATE]`）；提供 `plan_figure_pack` / `ma figure recommend` 一站式配图路由、`figure_evidence_triplet_check.py` 证据链闭环校验（`modeling` 软告警、`figures` 硬阻断）与 `next_actions` 行动建议；`plot_utils.py` 内置 8 大 SCI 期刊精确版宽、WCAG/灰度对比度与统计诚实性审计（`palette_audit.py`、`honesty_code_check.py`）。
- **13,048 条全学科 CNS 顶刊图谱与 19 套实测色卡**：内置全学科 CNS 顶刊图谱离线索引（含 `10,797` 条图注、`3,638` 条解析多面板结构、`7,257` 条 `CC BY` 安全标记）与 19 套 `cns_*` 审计色板，支持 `ma cns search --contact-sheet` 3×2 视觉拼图与纯离线版式检索。
- **HTML → 原生可编辑 `.pptx` & 分层可编辑 3D 科研机制图**：HTML+CSS 模板支持 Playwright 导出矢量 PDF 后直接生成原生可编辑 `.pptx`（支持底层图与化学式 `<sub>`/`<sup>` 真上下标）；新增 `--style paper-3d-clean-base` 无字 3D 剖面底图 → `ma figure grid-overlay` 坐标标尺 → `ma figure build-3d-overlay` 声明式矢量箭头/化学式/图例叠加，以及 `ma figure gen-image --auto-refine` 分级打分自动重绘闭环。
- **语义+拓扑参考召回、A/B 选优与 25 个 MCP 工具**：`ref_pick.py` 升级 `--query` + `--layout` Top-30 召回；预览台 `dashboard.py` 支持 `mtime` 缓存增量刷新与核心架构图 **A/B 等宽选优**；MCP 扩展至 **25 个高内聚工具**，全套回归扩展至 **30 项 `pytest` 用例**且全部通过。

---

## 套件的能力

> 把通用编码 Agent 从“能写零散脚本的对话助手”，升级为**赛制强约束、数值与文献 100% 可溯源、制图达出版级、全阶段强制门禁验收**的端到端数学建模工程流水线。

<p align="center">
  <img src="assets/fig_capabilities.png" width="100%" alt="MathAgent Modeling Kit v1.0.2 套件能力总览（Nature 风格多面板图示）" />
</p>

- **启动契约与六阶段闭环（23 套 Skills）**：`math-modeling-orchestrator` 开赛前锁定 **23 种竞赛预设**、数据路径、数据图风格（`academic` / `nature`）、架构图引擎（`html` / `drawio` / `tikz` / `ai-schematic`）、执行模式（`auto` / `checkpoint`）与预览策略，支持多 Subagent 并行求解编排，依次推进 `analysis → modeling → code → figures → writing → compile`。
- **零幻觉与诚实性审计**：论文数值源自 `ma python` 实算落盘文件并经 `facts_audit` 与 `honesty_code_check` 核验；文献经 `search_literature` 聚合 OpenAlex / CrossRef / DBLP / Semantic Scholar / AMiner / arXiv 拉取真 BibTeX 并由 `bib_authenticity_check` 拦截伪造。
- **出版级可视化资产、CNS 图谱与 3D/PPTX 导出**：内置 **274 套全代码** Matplotlib 配方（含三联证据板）、**13,048 条** CNS 顶刊图谱与 **19 套** `cns_*` 色板、**188 套** HTML/DrawIO 竞赛模板（可导出单页矢量 PDF 与原生 `.pptx`）、分层可编辑 3D 机制图管线及 **2,535 张**语义+拓扑检索参考图，配合 `vision_check_figure` 账本防文字遮挡错位。
- **双模排版、确定性门禁与实时预览**：支持 **23 套预设 / 19 套 LaTeX 模板**及免 `npm` 的 **`docx-cn-engine`**（Temml→OMML 原生可编辑公式，含 `.docx` 模板占位回填）；`ma gate` 拦截硬伤并生成 `next_actions`；零依赖 Web 预览台（`127.0.0.1:18765`，支持 `mtime` 增量刷新、离线 Temml、Word 预览与核心图 A/B 选优）及异步外审（`review_start`）全程可控。*(建模、制图、排版与本地质检均离线可用；仅外审/视觉/AI 生图需在 `~/.mathagent/config.toml` 可选填 API Key。)*

---

## 套件的架构

> 采用 **「标准流程契约 × 双通道协议适配 × 共享确定性内核 × 工作区落盘状态」** 四层松耦合架构——不绑定单一客户端，支持跨 Agent 无缝接力。

<p align="center">
  <img src="assets/fig_architecture.png" width="100%" alt="MathAgent Modeling Kit v1.0.2 四层松耦合系统架构（Nature 风格图示）" />
</p>

1. **轻量 MCP（25 工具）+ `ma` CLI 双通道，避免工具膨胀**：把图像回传（配方缩略图、3×2 拼图）、配图路由、CNS/配色检索、PPTX/3D 机制图导出、工作区初始化、受控运行、编译导出与异步外审收敛为 **25 个高内聚 MCP 工具**；重计算与批量脚本走 `ma` CLI。两者共享 `mathagent_kit` 内核，无 MCP 时 CLI 可 100% 等价替代。
2. **Skills 三包渐进式加载**：按 `core (6)` / `figures (5)` / `writing (12)` 拆解，各阶段按需读取对应 `SKILL.md`，减少单轮 Prompt 噪声。
3. **比赛工作区作为唯一事实来源**：`ma init` 在竞赛目录生成 `AGENTS.md`、`CLAUDE.md`、`_utils/`、`_templates/` 与 `.mh/` 状态账本（`writing_spec.json` / `progress.json` / `events.jsonl`）；Web 预览台以 `mtime` 增量只读磁盘快照，换用任意 Agent 打开同目录即可接着跑。
4. **幂等跨端部署**：`setup_all.py` 先备份原配置再以标记块注入 Antigravity / DSH / Claude Code / Codex / Cursor，支持 `ma setup --check` 巡检与 `--uninstall` 干净回滚。

---

## 常用命令

```bash
# 安装、环境巡检与卸载
ma setup --check                      # 检查各 Agent 的 Skills/MCP/运行时
ma doctor                             # 体检科学库/Word/PDF/LaTeX/CNS/PPTX
ma setup --uninstall                  # 干净卸载已注入的 Skills 与 MCP

# 竞赛初始化、进度与实时预览台
ma presets                            # 列出全部 23 种竞赛预设
ma init ./contest --preset cumcm      # 初始化标准比赛工作区
ma preview . --background --open      # 启动实时 Web 成果预览台 (:18765)
ma preview . --stop                   # 停止当前工作区预览台进程
ma status .                           # 终端查看六阶段进度与产出快照

# 建模计算、图库、CNS 与 3D/PPTX 导出
ma python code/solve.py               # 使用套件科学计算环境运行脚本
ma figure recommend "多目标优化"      # 一站式配图路由(三件套+配方+色卡)
ma recipe search "三联 预测"          # 检索 274 套全代码科研数据图配方
ma cns search "能源" --contact-sheet  # 检索 13,048 条 CNS 构图与 3×2 拼图
ma figure export-pptx figures/a.html  # HTML 架构图转原生可编辑 PPTX
ma figure grid-overlay base.png       # 为 3D 无字底图生成坐标标尺参考
ma ref candidates fig_arch --layout twin_streams  # 拓扑+语义抽取 6 宫格
ma scholar bibtex "topic" --max 5     # 获取真实学术 BibTeX

# 质量门禁、编译与 Word 导出
ma gate all --workspace .             # 运行全阶段确定性质量门禁
ma compile .                          # 编译 LaTeX 论文并自动调用 bibtex
ma docx precheck paper/main.md        # Word 导出前格式自检
```
