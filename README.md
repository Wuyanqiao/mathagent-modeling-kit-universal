<div align="center">

# MathAgent Modeling Kit

**给通用 Agent 用的数学建模竞赛套件**

[![版本](https://img.shields.io/badge/version-2.0.1rc1-2563eb)](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/tag/v2.0.1rc1)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab)
![平台](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-555)
[![许可证](https://img.shields.io/badge/license-MIT-22863a)](LICENSE)

<img src="assets/logo.png" width="320" alt="MathAgent 蓝色变色龙">

</div>

## Supported Agents

安装脚本可自动配置 **Claude Code、Codex、Cursor、DeepSeek Harness 和 Antigravity**。其他能执行终端命令的 Agent 可以通过 `mma` 调用套件。

<p>
  <a href="https://docs.anthropic.com/claude/docs/claude-code"><kbd><img src="https://github.com/stablyai/orca/raw/main/docs/assets/claude-logo.svg" width="16" height="16" alt=""> Claude Code</kbd></a> &nbsp;
  <a href="https://github.com/openai/codex"><kbd><img src="https://www.google.com/s2/favicons?domain=openai.com&amp;sz=64" width="16" height="16" alt=""> Codex</kbd></a> &nbsp;
  <a href="https://x.ai/cli"><kbd><img src="https://www.google.com/s2/favicons?domain=x.ai&amp;sz=64" width="16" height="16" alt=""> Grok</kbd></a> &nbsp;
  <a href="https://cursor.com/cli"><kbd><img src="https://www.google.com/s2/favicons?domain=cursor.com&amp;sz=64" width="16" height="16" alt=""> Cursor</kbd></a> &nbsp;
  <a href="https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli"><kbd><img src="https://www.google.com/s2/favicons?domain=github.com&amp;sz=64" width="16" height="16" alt=""> GitHub Copilot</kbd></a> &nbsp;
  <a href="https://dev.meta.ai/docs/muse-code"><kbd><img src="https://github.com/stablyai/orca/raw/main/src/shared/agent-icons/muse.png" width="16" height="16" alt=""> Muse</kbd></a> &nbsp;
  <a href="https://deepseek-harness.github.io/deepseek-harness/"><kbd><img src="https://github.com/stablyai/orca/raw/main/src/shared/agent-icons/dsh.png" width="16" height="16" alt=""> DeepSeek Harness</kbd></a> &nbsp;
  <a href="https://zcode.z.ai/en/docs"><kbd><img src="https://github.com/stablyai/orca/raw/main/src/shared/agent-icons/zcode.png" width="16" height="16" alt=""> ZCode</kbd></a> &nbsp;
  <a href="https://opencode.ai/docs/cli/"><kbd><img src="https://www.google.com/s2/favicons?domain=opencode.ai&amp;sz=64" width="16" height="16" alt=""> OpenCode</kbd></a> &nbsp;
  <a href="https://mimo.xiaomi.com/coder"><kbd><img src="https://www.google.com/s2/favicons?domain=mimo.xiaomi.com&amp;sz=64" width="16" height="16" alt=""> MiMo Code</kbd></a> &nbsp;
  <a href="https://ampcode.com/manual#install"><kbd><img src="https://www.google.com/s2/favicons?domain=ampcode.com&amp;sz=64" width="16" height="16" alt=""> Amp</kbd></a> &nbsp;
  <a href="https://openclaude.gitlawb.com/"><kbd><img src="https://github.com/stablyai/orca/raw/main/resources/openclaude-logo.png" width="16" height="16" alt=""> OpenClaude</kbd></a> &nbsp;
  <a href="https://antigravity.google/docs/getting-started?tab=cli"><kbd><img src="https://www.google.com/s2/favicons?domain=antigravity.google&amp;sz=64" width="16" height="16" alt=""> Antigravity</kbd></a> &nbsp;
  <a href="https://pi.dev/"><kbd><img src="https://pi.dev/favicon.svg" width="16" height="16" alt=""> Pi</kbd></a> &nbsp;
  <a href="https://omp.sh/"><kbd><img src="https://omp.sh/favicon.svg" width="16" height="16" alt=""> oh-my-pi</kbd></a> &nbsp;
  <a href="https://hermes-agent.nousresearch.com/docs/"><kbd><img src="https://www.google.com/s2/favicons?domain=nousresearch.com&amp;sz=64" width="16" height="16" alt=""> Hermes Agent</kbd></a> &nbsp;
  <a href="https://devin.ai/cli"><kbd><img src="https://www.google.com/s2/favicons?domain=devin.ai&amp;sz=64" width="16" height="16" alt=""> Devin</kbd></a> &nbsp;
  <a href="https://goose-docs.ai/docs/quickstart/"><kbd><img src="https://www.google.com/s2/favicons?domain=goose-docs.ai&amp;sz=64" width="16" height="16" alt=""> Goose</kbd></a> &nbsp;
  <a href="https://docs.augmentcode.com/cli/overview"><kbd><img src="https://www.google.com/s2/favicons?domain=augmentcode.com&amp;sz=64" width="16" height="16" alt=""> Auggie</kbd></a> &nbsp;
  <a href="https://github.com/autohandai/code-cli"><kbd><img src="https://www.google.com/s2/favicons?domain=autohand.ai&amp;sz=64" width="16" height="16" alt=""> Autohand Code</kbd></a> &nbsp;
  <a href="https://github.com/charmbracelet/crush"><kbd><img src="https://www.google.com/s2/favicons?domain=charm.sh&amp;sz=64" width="16" height="16" alt=""> Charm</kbd></a> &nbsp;
  <a href="https://docs.cline.bot/cline-cli/overview"><kbd><img src="https://www.google.com/s2/favicons?domain=cline.bot&amp;sz=64" width="16" height="16" alt=""> Cline</kbd></a> &nbsp;
  <a href="https://www.codebuddy.ai/cli"><kbd><img src="https://www.google.com/s2/favicons?domain=codebuddy.ai&amp;sz=64" width="16" height="16" alt=""> CodeBuddy</kbd></a> &nbsp;
  <a href="https://www.codebuff.com/docs/help/quick-start"><kbd><img src="https://www.google.com/s2/favicons?domain=codebuff.com&amp;sz=64" width="16" height="16" alt=""> Codebuff</kbd></a> &nbsp;
  <a href="https://freebuff.com/"><kbd><img src="https://github.com/stablyai/orca/raw/main/src/shared/agent-icons/freebuff.png" width="16" height="16" alt=""> Freebuff</kbd></a> &nbsp;
  <a href="https://commandcode.ai/docs/quickstart"><kbd><img src="https://www.google.com/s2/favicons?domain=commandcode.ai&amp;sz=64" width="16" height="16" alt=""> Command Code</kbd></a> &nbsp;
  <a href="https://docs.continue.dev/cli/quickstart"><kbd><img src="https://www.google.com/s2/favicons?domain=continue.dev&amp;sz=64" width="16" height="16" alt=""> Continue</kbd></a> &nbsp;
  <a href="https://docs.factory.ai/cli/getting-started/quickstart"><kbd><img src="https://github.com/stablyai/orca/raw/main/docs/assets/droid-logo.svg" width="16" height="16" alt=""> Droid</kbd></a> &nbsp;
  <a href="https://kilo.ai/docs/cli"><kbd><img src="https://raw.githubusercontent.com/Kilo-Org/kilocode/main/packages/kilo-vscode/assets/icons/kilo-light.svg" width="16" height="16" alt=""> Kilocode</kbd></a> &nbsp;
  <a href="https://www.kimi.com/code/docs/en/kimi-code-cli/getting-started.html"><kbd><img src="https://www.google.com/s2/favicons?domain=moonshot.cn&amp;sz=64" width="16" height="16" alt=""> Kimi</kbd></a> &nbsp;
  <a href="https://kiro.dev/docs/cli/"><kbd><img src="https://www.google.com/s2/favicons?domain=kiro.dev&amp;sz=64" width="16" height="16" alt=""> Kiro</kbd></a> &nbsp;
  <a href="https://github.com/mistralai/mistral-vibe"><kbd><img src="https://www.google.com/s2/favicons?domain=mistral.ai&amp;sz=64" width="16" height="16" alt=""> Mistral Vibe</kbd></a> &nbsp;
  <a href="https://github.com/QwenLM/qwen-code"><kbd><img src="https://www.google.com/s2/favicons?domain=qwenlm.github.io&amp;sz=64" width="16" height="16" alt=""> Qwen Code</kbd></a> &nbsp;
  <a href="https://support.atlassian.com/rovo/docs/install-and-run-rovo-dev-cli-on-your-device/"><kbd><img src="https://www.google.com/s2/favicons?domain=atlassian.com&amp;sz=64" width="16" height="16" alt=""> Rovo Dev</kbd></a> &nbsp;
  <kbd>+ any CLI agent</kbd>
</p>

[下载 v2.0.1rc1](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v2.0.1rc1/mathagent-modeling-kit-universal-v2.0.1rc1.zip) · [SHA-256](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v2.0.1rc1/mathagent-modeling-kit-universal-v2.0.1rc1.zip.sha256) · [研究设计](skills/pack-modeling-core/math-modeling-orchestrator/references/research.md) · [完整工作流](WORKFLOW.md) · [v2.0.1rc1 版本说明](docs/releases/v2.0.1rc1.md) · [v2.0.0rc3 历史说明](docs/releases/v2.0.0rc3.md) · [v2.0.0rc2 历史说明](docs/releases/v2.0.0rc2.md) · [GitHub 发行页](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases) · [MIT 许可](LICENSE)

安装后，技能列表里只会多出一个 `math-modeling-orchestrator`。你可以把整道赛题交给它，也可以只让它分析某一问、画图或检查论文。

## 一句话安装

把下面这段话发给能操作本机终端的 Agent。

> 请使用我提供的 MathAgent Modeling Kit 2.0.1rc1 文件夹，或先校验同版 ZIP 的 SHA-256 并解压到独立目录。按 README 检查依赖和本机 Agent 配置，保留已有自定义内容。最后运行 `mma --version`、`mma setup --check` 和 `mma doctor`，告诉我哪些功能还缺依赖。

## 使用示例

### 从研究问题开始设计一张核心图

> $math-modeling-orchestrator 先给我看可以解释预测误差的例图和完整色卡，用相同的模拟数据试一下我选的配色。最想知道平均误差会不会掩盖某些区间的系统性高估。先讨论证据、已知条件和备选方案，确认后只画一版。放进论文后，按实际大小检查灰度可读性。

[科研制图实操](skills/pack-modeling-core/math-modeling-orchestrator/references/figure-studio.md) · [新版版式总览](assets/gallery_guides/styles_v2.png) · [逐张版式卡](assets/gallery_guides/style_cards_v2/) · [新版完整色卡](assets/gallery_guides/palettes_v2.png) · [分析设计样例](assets/gallery_guides/designs/) · [定制绘图代码](benchmarks/figure_design/)

![预测误差的方向和分布，模拟示例](assets/gallery_guides/designs/calibration.png)

**从模型和反例推导一张原创图**

> `$math-modeling-orchestrator` 附表有原始观测和复算数据。请先分清两种口径，检查同一判断在哪些条件下会改变。普通图会遗漏关键差异时，按模型关系自行构图。只出一张中文正文图，请保留可重算代码和黑白校样。

可以先看[临界点与行动切换](assets/gallery_guides/arguments/boundary.png)和[绝对量与占比](assets/gallery_guides/arguments/identity.png)两幅模拟示例。总控从实际列、单位和观察范围出发，比较证据后再决定是否需要定制。独立绘图可直接做校样和登记，详见[原创图推导与实绘](skills/pack-modeling-core/math-modeling-orchestrator/references/original-figures.md)。


**先确认哪些结论可以验证**

> `$math-modeling-orchestrator` 请先识别题面、附表与规则年份，按问题说明可用数据、强参照和能推翻结论的反例。逐组让我选，汇总后等我确认再开始。核心图先比较表达方式，每图默认只出一版。遇到反转请保留证据并告诉我适用范围。

本地开发版在开工时区分研究问题与执行选项。Agent 负责整理字段、冻结逐问设计和登记真实实验。交付时分别说明哪些步骤做完了，哪些研究结论仍然受限。详见 [来源与研究核验](skills/pack-modeling-core/math-modeling-orchestrator/references/evidence-workflow.md) 和 [论文及正式材料](skills/pack-modeling-core/math-modeling-orchestrator/references/publication.md)。


**拿到题目，先讨论思路**

> `$math-modeling-orchestrator` 读一下附件里的题目和数据字典。先说说三问之间的关系，列出第二问可以用的两种模型、各自需要的数据和验证方法。暂时不用写代码。

**对一个新模型做独立核验**

启动时可按题号选方程搜索、强基线回测、精确证明证书和热网络独立复算。先让 Agent 说明哪些输入可用、怎样推翻假设、何时放弃改动。用户确认后，开发数据与最终留出分开。请看 [研究设计与复算方法](skills/pack-modeling-core/math-modeling-orchestrator/references/research.md) 和 [逐问验证指南](skills/pack-modeling-core/math-modeling-orchestrator/references/verification.md)。

> `$math-modeling-orchestrator` 请先读题和数据字典。逐问说明能否验证我的假设、哪一种强参照最可能推翻它，以及哪些信息必须等计算后才能确定。先给我开工确认单。独立复算后保留不利结果，论文中区分发现、猜测和已经证明的命题。

**已有结果，只想改图**

> 用 `results.csv` 画各城市的月客流量。先给我看版式样图和色卡。第一问想比较折线图和热力图，第二问只要一张带预测区间的折线图。

每张图默认出一版。上例的第一问共出两版，选定后再放进论文。[查看新版版式总览](assets/gallery_guides/styles_v2.png) · [查看逐张版式卡](assets/gallery_guides/style_cards_v2/) · [查看新版全部色卡](assets/gallery_guides/palettes_v2.png)

**论文交稿前，核对数字**

> 帮我查一下摘要里的“误差降低 12.68%”。找到两次实验的原始结果，确认测试集是否相同，再复算这个百分比。找不到依据的地方请标出页码和原句。

## 安装和升级

### 获取套件

以下发行版链接用于获取已发布版本。当前源码的新增能力须连同源码、运行入口、资产和技能一起验证。在测试目录升级时使用独立路径与显式 `install-skills --dest <测试目录>`。切勿直接覆盖正在使用的技能或旧工程。安装后核对 `mma capabilities --check`、`mma doctor` 和 MCP 启动根目录。

下载 [`mathagent-modeling-kit-universal-v2.0.1rc1.zip`](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v2.0.1rc1/mathagent-modeling-kit-universal-v2.0.1rc1.zip) 和[校验文件](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases/download/v2.0.1rc1/mathagent-modeling-kit-universal-v2.0.1rc1.zip.sha256)，核对后解压进入 `mathagent-modeling-kit`。已有源码目录可直接使用。Windows 建议用较短的路径，例如 `D:\Tools`。安装后运行 `mma --version` 核对版本。

<details>
<summary>如何校验下载的 ZIP</summary>

把 ZIP 和 `.sha256` 放在同一目录。Windows PowerShell 用户可将下面命令的输出与校验文件中的第一串字符比对。

```powershell
Get-FileHash .\mathagent-modeling-kit-universal-v2.0.1rc1.zip -Algorithm SHA256
```

macOS 和 Linux 用户可以直接校验。

```bash
shasum -a 256 -c mathagent-modeling-kit-universal-v2.0.1rc1.zip.sha256
```

</details>

### 准备环境

使用 Python 3.11 或更高版本，在套件根目录执行以下命令。建议使用独立的虚拟环境。

```bash
python -m pip install -r requirements.txt
```

发行包不含完整的 Python 和 TeX 发行版。已有 Windows 便携环境时，启动器会优先使用 `runtime/python`。

| 要做的事 | 还需要准备什么 |
|---|---|
| 编译 LaTeX 论文 | MiKTeX 或 TeX Live，中文模板通常使用 XeLaTeX |
| 导出含原生公式的 Word 文档 | Node.js |
| 将 HTML 图示导出为 PDF | 本机 Chrome、Edge 或 Playwright 浏览器 |
| 调用外部生图、看图或审稿服务 | 用 `mma config list` 查看配置，按项目授权。仅使用本地功能时可跳过 |

默认使用本地 TeX 宏包。仅在获准联网、安装且本机具备写入权限时才设置 `MATHAGENT_TEX_AUTO_INSTALL=1`。设置 `MATHAGENT_OFFLINE=1` 会禁止在线补包。缺失的正文章节、图片和参考文献文件仍需自行提供。

### 安装到检测到的 Agent

安装脚本会注册 `mma` 命令，安装总控技能，并将 MCP 服务写入各客户端的现有配置。只想安装技能时，可用 `python bin/mma_entry.py install-skills --target codex` 指定目标。

**Windows PowerShell**

```powershell
.\setup.cmd
```

**macOS / Linux**

```bash
chmod +x setup.sh mma.sh
./setup.sh
```

重启客户端，打开新终端检查安装结果。

```bash
mma setup --check
mma doctor
```

对应客户端显示 `SKILL.md current=1/1` 时，说明总控和内部指南已与当前套件同步。Codex 和通用安装共用 `~/.agents/skills/`。

### 从 1.x 升级

保留旧目录，将新版解压到新目录。先查看迁移范围，再运行上面的安装脚本。以 Codex 为例，在新版目录中执行 `python bin/mma_entry.py install-skills --target codex --dry-run --json`。

安装器会把能确认来源的旧技能移到技能目录旁的 `_mathagent_backups/`。无法识别的其他同名技能会保留在原处，列入 `preserved`。如果改过套件管理的总控目录，请提前另存修改。

已有项目可以继续使用。需要同步旧项目的 `_utils` 时，先检查差异，确认后再使用 `allow_reinit=true`。套件只更新能匹配已知版本的原件，旧文件备份在项目的 `.mh/gallery-backup-*` 下。

## 内置竞赛资产与核心能力

| 任务 | 可用资料和工具 |
|---|---|
| 读题与选赛制 | 23 套预设，含国赛、美赛、华为杯等。提交前请核对当届主办方通知 |
| 选择模型 | 96 份方法卡、32 个核心算法，可按问题类型检索并比较实验结果 |
| 绘制数据图 | 274 条绘图配方、102 个图型组、6 种学术版式和 Nature 风格、54 套固定配色 |
| 绘制流程图与架构图 | 188 套 HTML 模板，其中 169 套附可编辑的 DrawIO 源文件 |
| 查找构图参考 | 2,535 张科研图例和 13,048 条 CNS 参考索引 |
| 写作与交付 | 19 套 LaTeX 模板、Word 导出、论文数字溯源、匿名与格式检查 |

[完整能力目录](CAPABILITIES.md) · [工作区操作示例](WORKFLOW.md)

## 给通用 Agent 的起手指令与 CLI 用法

完整参赛时，可以把下面这段话和附件一起发给 Agent。

> `$math-modeling-orchestrator` 这次参加国赛，题目和附件在 `./raw_data/`。请先看题面和文件清单，分组问清楚求解范围、数据处理、模型验证、可用时间、作图、论文格式和交付要求。需要联网或使用外部服务的地方请单独说明。等我确认汇总后再建工作区。

已有工作区时，告诉 Agent 项目路径和本次要改的内容。想知道上次做到哪一步，可以在工作区运行 `mma workflow status`。

### 对一个新模型做独立核验

启动时可按题号选方程搜索、强基线回测、精确证明证书和热网络独立复算。先让 Agent 说明哪些输入可用、怎样推翻假设、何时放弃改动。用户确认后，开发数据与最终留出分开。请看 [研究设计与复算方法](skills/pack-modeling-core/math-modeling-orchestrator/references/research.md) 和 [逐问验证指南](skills/pack-modeling-core/math-modeling-orchestrator/references/verification.md)。

> \`$math-modeling-orchestrator\` 请先读题和数据字典。逐问说明能否验证我的假设、哪一种强参照最可能推翻它，以及哪些信息必须等计算后才能确定。先给我开工确认单。独立复算后保留不利结果，论文中区分发现、猜测和已经证明的命题。

### 让摘要和决策页回查实算证据

正文写定并登记 \`evidence\` 后，可使用 \`evidence editorial\` 的 \`sources\`、\`synopsis\`、\`proof\`、\`accept\`、\`audit\` 操作。它只允许引用正文同段已登记的数字和独立复算结果，强制写出研究问题、方法、发现、检验和边界。确认了 Memo、Letter 或政策简报后，PDF、可编辑 Word 和 PowerPoint 共用同一版面坐标，并在正式交付前读回彩印、灰印、数值和退路。该页不替代论文和独立评阅。

### 确定每一问怎么验

例如“第一问要证明界限，第二问做滚动预测，附件只有部分时段，不能上传”。先列出需要证明的边界、可见的历史信息、对照方法及数据缺口。确认后再运行。预测时核对各变量的实际发布时间，按同一批目标比较误差。若对照更好，保留这一结果。对尚未完成的全周期实验标明范围。

详见[按题型复核与数值绑定](skills/pack-modeling-core/math-modeling-orchestrator/references/verification.md)。命令行用 `mma evidence help` 查看参数，运行 `mma evidence quality` 核对论文与实验范围。`mma workflow audit` 核对交付缺项。上述检查都不能替代独立的数学与学术评审。

### 先查选项，再建项目

```bash
mma presets
mma intake --summary
mma intake --json
mma figure catalog styles
mma figure catalog palettes --limit 54
mma figure catalog groups --fit "看分布"
mma recipe search "预测区间"
```

<details>
<summary>示例 · 为三问分别指定 3 种、2 种和 1 种图型</summary>

这里假设题面已经粘贴到对话，用户同意其余推荐项并确认开工。请根据实际回答填写 `intake.json`。仍有选项待确认时，不要把 `confirmed` 设为 `true`。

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

初始化只保存计划。等 Agent 根据求解结果画出候选图后，再选择定稿。

```bash
# 1. 只读查看全部启动配置项与校验草稿（不创建任何文件）
mma intake --answers intake.json --json

# 2. 用户显式确认汇总后（intake.json 中 confirmed: true），初始化工作区
mma init ./contest --intake intake.json

# 3. 待 Agent 绘制好指定图的三种候选后，列出可选项
mma figure list-variants --workspace ./contest
# 4. 仅在用户选定编号 2 后执行
mma figure pick-variant fig_q1_result 2 --workspace ./contest
```

</details>

## 核心命令与 MCP 工具速查

MCP 服务名为 `mathagent-modeling`。在终端里可以用 `mma <子命令> --help` 查看参数。

| 任务 | CLI | MCP |
|---|---|---|
| 分轮确认 / 全部启动项 | `mma intake --summary` / `mma intake --json` | `get_startup_checklist(summary=true)` / `get_startup_checklist(full=true)` |
| 赛制与初始化 | `mma init ./contest --intake intake.json` / `mma presets` | `init_workspace` / `get_contest_spec` |
| 模型推荐 | `mma model recommend "客流预测"` | `recommend_modeling_methods` |
| 浏览图库 | `mma figure catalog` | `browse_figure_gallery` |
| 查找绘图配方 | `mma recipe search "三联 预测"` / `mma recipe get advanced 41` | `search_figure_recipes` / `get_figure_recipe` |
| 选择定稿 | `mma figure pick-variant fig_q1_result 2` | `select_figure_variant` |
| 编译LaTeX | `mma compile .` | `compile_paper` |
| 质量检查 | `mma gate all` | `run_quality_gate` |

<details>
<summary>更多命令 · 实验、绘图、审稿与工作区管理</summary>

| 任务 | CLI | MCP |
|---|---|---|
| 安装与体检 | `mma doctor` | — |
| 能力目录 | `mma capabilities` / `mma capabilities --check` | `browse_capabilities` |
| 配色与数据适配 | `mma figure inspect --payload visual.json` | `inspect_visual` |
| 任务进度与验收 | `mma workflow status` / `mma workflow audit` | `manage_execution` |
| 论文数字溯源 | `mma evidence help` / `mma evidence audit` | `manage_evidence` |
| 外部服务配置 | `mma config list` | `get_credential_guide` |
| 模型风险与量纲检查 | `mma model probe --workspace .` / `mma model sanity --workspace .` | `probe_modeling_risks` |
| 记录方案选择 | `mma decide list` | `record_modeling_decision` |
| 比较实验 | `mma exp list` | `manage_experiments` |
| 核对论文断言 | `mma verify claims` | `verify_claim_trace` |
| 运行求解脚本 | `mma python code/solve.py` | `run_python_script` |
| 记录进度 | `mma status .` | `report_progress` |
| 检查修改影响 | `mma impact check --workspace .` | `check_change_impact` |
| 推荐图型 | `mma figure recommend "多目标优化 碳排放" --scene 国赛` | `plan_figure_pack` |
| 查询期刊配色 | `mma cns palettes` | `search_cns_references` / `get_cns_palette` |
| 查找图示模板 | `mma figure search "总览" --scene 国赛` / `mma figure get <id>` | `search_figure_templates` / `get_figure_template` |
| 导出可编辑幻灯片 | `mma figure export-pptx figures/fig_roadmap.html` | `export_figure_pptx` |
| 制作三维机制图 | `mma figure grid-overlay base.png` / `mma figure build-3d-overlay spec.json --export-pdf --export-pptx` | `prepare_3d_grid_overlay` / `build_3d_mechanism_overlay` |
| 查找构图参考 | `mma ref candidates fig_arch --query "双流"` | `pick_reference_figures` / `use_reference_figure` |
| 检索文献 | `mma arxiv search "time series"` | `search_literature` |
| 导出DrawIO | `mma figure export-drawio figures/a.drawio --format png` | — |
| 检查与导出Word | `mma docx precheck` / `mma docx export` / `mma docx fill` | `export_docx` |
| 检查图片 | `mma vision status` | `vision_check_figure` |
| 外部审稿 | `mma review status <id>` | `review_start` / `review_status` |

</details>

## Developing

在独立开发副本使用 Python 3.11 及依赖，运行 `python -B scripts/build_capabilities.py`、`python -B -m pytest -q tests`。研究反例、字段与恢复、图表设计、论文与解包检查分别见 test_adaptive_research.py、test_integrated_upgrade.py、test_figure_research.py、test_publication_workflow.py。历史题目、凭据和本机配置均不属于测试夹具。

欢迎把你在真实赛题中遇到的问题带到 [Issues](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/issues)。如果某张图的标注总被裁掉，一小段脱敏数据、配方编号和一张截图，通常比整个工作区更方便复现。安装问题请附操作系统、Agent 名称、Python 版本和报错信息。请删去密钥、个人信息和未公开的赛题材料。

也欢迎提交 [Pull Request](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/pulls)。请说明改动解决了什么问题、如何验证，以及是否影响旧项目。新增算法时附上输入、输出和一个能复算的例子。新增绘图配方时请一起提交示例代码、缩略图和适用数据说明。

更新能力目录或总控指令后，运行 `python scripts/build_capabilities.py`，再用 `mma capabilities --check` 检查入口是否完整。
