<div align="center">

<img src="apps/desktop/resources/branding/modus-wordmark.png" width="344" alt="MODUS">

# MODUS — Math Modeling Harness

[![Release candidate](https://img.shields.io/badge/MODUS-v0.0.1rc2-0B63F6)](CHANGELOG.md)
![Desktop](https://img.shields.io/badge/Desktop-Windows%20%7C%20macOS-344566)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
[![MCP](https://img.shields.io/badge/MCP-38%20tools-096C73)](packages/shared/src/kit.ts)
[![MIT](https://img.shields.io/badge/License-MIT-247348)](LICENSE)

[English](README.md) · **简体中文**

[下载安装](#下载安装) · [上手体验](#上手体验) · [接入本机-agent](#接入本机-agent) · [独立套件](#mathagent-modeling-kit) · [开发与构建](#开发与构建)

</div>

MODUS 是面向数学建模竞赛与科研的开源桌面智能体。在同一份本地项目里，你可以从赛题和附表出发，比较新模型与基线的表现，再从论文中的数字回查实验记录和计算结果。

如果只想画一张图，可以直接打开**作图工坊**。如果已有常用 Agent，可以通过模型上下文协议（MCP）调用同一套 **38 个 MathAgent 工具**。

## 下载安装

在 [GitHub Releases](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases) 找到 **MODUS v0.0.1rc2**，下载对应平台的文件和 `SHA256SUMS.txt`。公开发布前，可在 [GitHub Actions](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/actions) 中打开 `modus-release` 分支上成功完成的 **Release Modus** 构建，下载并解压 `modus-release-bundle`。

| 平台 | 文件 | 校验通过后的操作 |
| --- | --- | --- |
| Windows x64 安装版 | `Modus-Setup-0.0.1-rc.2-win-x64.exe` | 运行 NSIS 安装程序。 |
| Windows x64 便携版 | `Modus-0.0.1-rc.2-win-x64-portable.zip` | 完整解压到固定目录，打开 `Modus.exe`。 |
| macOS · Apple 芯片 | `Modus-0.0.1-rc.2-mac-arm64.dmg` | 打开 DMG，将 `Modus.app` 拖入「应用程序」。 |
| macOS · Intel | `Modus-0.0.1-rc.2-mac-x64.dmg` | 打开 DMG，将 `Modus.app` 拖入「应用程序」。 |

**本版未经发布者签名。** Windows 版本未签名，macOS 版本仅使用临时签名（ad hoc），未经 Apple 公证。请先确认下载文件和校验清单来自本仓库的同一版本。在下载目录中运行对应命令，按实际下载的文件名替换示例。将完整 SHA-256 与 `SHA256SUMS.txt` 中的同名条目逐位比对。若不一致，请停止安装。校验值可用于验证文件完整性，无法证明发布者身份。

```powershell
Get-FileHash -Algorithm SHA256 .\Modus-Setup-0.0.1-rc.2-win-x64.exe
```

```sh
shasum -a 256 Modus-0.0.1-rc.2-mac-arm64.dmg
```

Windows 可能提示发布者未知。请仅在来源可信且校验通过后继续。macOS 上，如已确认来源可信、校验通过且已将应用拖入「应用程序」，系统仍然阻止打开时，可在终端执行 `xattr -cr /Applications/Modus.app`。这条命令会递归清除该应用的扩展属性，包括隔离标记。

**更新中心**位于**设置 → 软件更新**。应用默认在启动时及之后每六小时检查 GitHub Releases，在后台下载可用的安装包并校验 SHA-256。可关闭自动检查、手动检查或设置镜像及 HTTP 代理。请在查看更新说明后再启动 Windows 安装程序或打开 macOS 磁盘映像。如需继续使用 Windows 便携版，请手动下载新版便携 ZIP。

## 上手体验

界面默认使用简体中文。可在**设置 → 外观与语言 → 语言**切换到 English。

1. **检查 Python 环境。** 在**设置 → Python 与依赖环境**运行「环境体检」。可选用已安装[科学计算依赖](packages/mathagent-kit/requirements.txt)的 Python 3.11 及以上版本，复用已有的 `runtime/python`，或安装 `uv` 后点击「创建隔离环境」。安装依赖可能需要联网。编译 LaTeX 还需要 TeX Live、MiKTeX 或 MacTeX 等发行版。
2. **先用示例数据画一张图，无需 API 密钥。** 在首页依次选择「只做一张图 → 载入示例 → 生成候选图」，按提示选择工作区。并排比较后，选定一张导出为 PDF、PNG、SVG 或 PPTX。脚本、设置和草稿保存在工作区的 `studio/` 中。也可以粘贴表格或导入 CSV、Excel。
3. **为建模任务选择引擎。** 按下表配置任一方式，然后在工作台点击「选择模型」。
4. **开始一场比赛**或**打开已有工作区**。新建比赛项目时，先选赛制预设，逐组核对八组开工设置，确认后创建工作区。正式参赛前，请核实当届组别规则，特别是 AI 使用和披露要求。

| 引擎 | 配置方式 |
| --- | --- |
| 内置 Agent · 自备密钥（BYOK） | 打开**设置 → 大模型配置 → 添加模型服务**。可选 OpenAI（Responses 或 Chat Completions）、Anthropic Claude、DeepSeek、Gemini、OpenAI 或 Anthropic 兼容服务，以及本机 Ollama。按需填写模型 ID 和密钥，保存并测试连接。 |
| 本机 CLI Agent | 安装并登录 Codex CLI、Claude Code 或 DeepSeek Harness（`dsh`）。MODUS 检测命令后，调用时会传入工作区和 MCP 配置。CLI 使用自身的模型服务和权限设置。 |

例如，附上按月统计的客流量表，先和 Agent 商定如何公平比较两个模型。

> 留出最后 12 个月作为测试集，用季节性朴素预测做基线，另选一个模型，在相同月份比较误差。先给我看时间划分和误差指标，等我确认再运行。保存逐月预测结果，画出残差图，标出基线表现更好的月份。

## 六大模块

| 模块 | 常用操作 |
| --- | --- |
| **工作台** | 添加附件、确认决策、预览文件，跟踪赛题分析、数学建模、编程求解、科研制图、论文撰写和编译交付六个阶段。可编译 LaTeX，或导出含原生公式的 Word 文档。 |
| **研究档案** | 在 `EXPERIMENT_LEDGER.jsonl` 中比较指标，查阅 `DECISION_LOG.md`，溯源论文数字，审计 L1–L4 参数，运行质量门禁，将文献检索结果写入 `paper/refs.bib`。 |
| **图库与公式** | 在 102 个图型组中搜索 274 条绘图配方，比较色卡，浏览 188 套 HTML 图示模板，查询 96 份方法卡、32 个算法和 115 项专项复算。 |
| **插件市场** | 接入本机 Agent，浏览 23 套赛制预设和 19 套 LaTeX 模板，预览 Word 样式，管理外部 MCP 服务、技能和本地 Cordis 插件。 |
| **运行记录** | 按来源和状态筛选 Agent、MCP、求解及导出任务，查看耗时和可用的 Token 统计，导出 JSON 或 Markdown 审计报告。 |
| **设置** | 管理模型、凭证、Python 环境和软件更新。切换中英文界面，选择浅色、深色或跟随系统。 |

作图工坊可直接生成八种图型。需要按特定配方绘图时，可将配方发送到工作台，交给 Agent 适配数据。快速绘制的数据图以图片形式导出到 PowerPoint，HTML 图示模板则支持导出可编辑的 PowerPoint 形状。还可以先查看套件提供的[色卡样张](packages/mathagent-kit/assets/gallery_guides/palettes_v2.png)和[版式总览](packages/mathagent-kit/assets/gallery_guides/styles_v2.png)。

## 接入本机 Agent

打开**插件市场 → 本机 Agent 接入**，检测 **Codex、Claude Code、Antigravity、DeepSeek Harness（`dsh`）或 Cursor**。使用 `dsh` 时请先创建配置。点击对应的「安装」，即可一键接入 MCP 并同步 [`math-modeling-orchestrator` 建模技能](packages/mathagent-kit/skills/pack-modeling-core/math-modeling-orchestrator/SKILL.md)。MODUS 修改已有配置前会自动备份。重启客户端使配置生效。可在原处升级、卸载，或只将通用技能安装到 `~/.agents/skills/`。

| 传输方式 | 接入方法 |
| --- | --- |
| **stdio** | 复制客户端适用的 JSON、TOML 或 YAML 配置片段。Windows 使用 `modus-mcp.cmd`，macOS 使用 `modus-mcp`。即使桌面端已退出，客户端仍可按需启动服务。 |
| **Streamable HTTP** | 启用「本地 HTTP / SSE 服务」并保持 MODUS 运行。默认地址为 `http://127.0.0.1:17420/mcp`。 |
| **传统 SSE** | 启用同一服务后，连接 `http://127.0.0.1:17420/sse`。如修改过端口，请使用实际端口。 |

HTTP 和 SSE 默认关闭，仅绑定本机回环地址。可设置 Bearer 访问令牌，限制其他本机进程调用。启用令牌后，请在客户端本地配置中替换 `<YOUR_TOKEN>`。仅向可信客户端开放运行 Python 和写入项目文件的权限。

如果客户端使用 `mcpServers` 格式的 JSON，可将下方条目合并到现有配置中，手动接入 stdio。示例假设 macOS 版已安装到「应用程序」。Windows 用户请在 `Modus.exe` 所在目录下找到 `resources\mcp-server\bin\modus-mcp.cmd`，将 `command` 改为该文件的绝对路径。在 JSON 中，每个反斜杠要写成 `\\`。

```json
{
  "mcpServers": {
    "mathagent-modeling": {
      "command": "/Applications/Modus.app/Contents/Resources/mcp-server/bin/modus-mcp",
      "args": []
    }
  }
}
```

服务保留 `mathagent-modeling` 兼容别名。接入后，让客户端列出工具，并以 `{"check":true}` 调用 `browse_capabilities`，然后在**运行记录**查看该次调用。如果 stdio 未识别正确的环境，可在客户端的服务配置里，将环境变量 `MODUS_PYTHON` 设为已安装套件依赖的 Python 可执行文件绝对路径。

<details>
<summary>展开查看全部 12 组、38 个 MCP 工具</summary>

| 分组 | 工具名 |
| --- | --- |
| 开工与赛制 | `get_startup_checklist`、`init_workspace`、`get_contest_spec` |
| 建模方法与算法 | `recommend_modeling_methods` |
| 模型风险 | `probe_modeling_risks` |
| 建模决策 | `record_modeling_decision` |
| 实验管理 | `manage_experiments` |
| 证据与溯源 | `manage_evidence`、`verify_claim_trace`、`check_change_impact` |
| 科研制图与构图参考 | `browse_figure_gallery`、`figure_studio`、`inspect_visual`、`search_figure_recipes`、`get_figure_recipe`、`search_figure_templates`、`get_figure_template`、`pick_reference_figures`、`use_reference_figure`、`search_cns_references`、`plan_figure_pack`、`get_cns_palette`、`select_figure_variant` |
| PPTX 与分层机制图 | `export_figure_pptx`、`prepare_3d_grid_overlay`、`build_3d_mechanism_overlay` |
| 文献检索 | `search_literature` |
| 求解与成稿 | `run_python_script`、`compile_paper`、`export_docx` |
| 质检与外部审稿 | `run_quality_gate`、`vision_check_figure`、`review_start`、`review_status` |
| 执行进度与配置 | `manage_execution`、`report_progress`、`browse_capabilities`、`get_credential_guide` |

</details>

## 隐私与执行权限

- **本地记录。** 数据、代码和论文保存在工作区。MODUS 默认将会话和运行记录写入 `~/.modus/modus.sqlite`，将本机 MCP 事件摘要写入 `~/.modus/mcp-events.jsonl`，不上传使用情况遥测。分享导出的报告前，请检查是否包含敏感输入。
- **凭证存储。** Electron 的 `safeStorage` 使用 Windows DPAPI 或 macOS 钥匙串保护已保存的密钥。系统加密不可用时，设置页会提示，应用改用本机密钥文件加密。请妥善保护整个 `~/.modus/` 目录。生图 `[image]`、视觉质检 `[vision]`、外部审稿 `[reviewer]` 和文献增强 `[scholar]` 四项凭证均可留空。主动同步到 `~/.mathagent/config.toml` 时，对应密钥会以明文写入。
- **联网范围。** 远程模型、CLI Agent、文献检索和外部服务可能将提示词、附件或查询发给服务商，并产生费用。离线工作时，请提前准备好依赖与模型，关闭自动更新检查，使用本地工具或本机 Ollama。
- **执行审批。** 内置 Agent 默认使用**平衡模式**，自动处理工作区内的常规任务，关键决策和付费工具需确认。**严格逐步确认模式**会额外询问脚本执行和文件写入。**全自动模式**在开工确认后连续执行，自主完成模型决策、图表选稿、编译和质检。已配置的外部工具可能产生费用，调用前不再逐次确认。外部客户端的权限需单独设置。

## MathAgent Modeling Kit

[独立套件](packages/mathagent-kit/) 无需 Electron，可在 Windows、macOS 和 Linux 使用。从同一[发行页](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases)下载 `mathagent-modeling-kit-universal-v0.0.1rc2.zip` 和配套的 `.sha256` 文件。校验完成后解压到单独的新文件夹。压缩包沿用 MODUS 的发布标签，包内 Python 套件独立显示自身版本 `2.0.1rc1`。

激活 Python 3.11 及以上版本的环境后，在包含 `requirements.txt` 的目录中运行以下命令检查套件。

```sh
python -m pip install -r requirements.txt
python bin/mma_entry.py capabilities --check
python bin/mma_entry.py doctor
```

只接入 **stdio MCP** 时，将客户端的启动命令设为该环境的 Python 可执行文件，参数填入 `bin/mcp_entry.py` 的绝对路径。如需注册 **`mma`** 命令、配置检测到的客户端并安装**建模技能**，Windows 下执行 `.\setup.cmd`，macOS 或 Linux 下执行 `chmod +x setup.sh mma.sh && ./setup.sh`。新开终端，运行 `mma setup --check` 和 `mma doctor` 检查结果。

[套件说明](packages/mathagent-kit/README.md) · [能力目录](packages/mathagent-kit/CAPABILITIES.md) · [完整工作流](packages/mathagent-kit/WORKFLOW.md)

## 架构

[Electron 桌面端](apps/desktop/) 采用 React 19、TypeScript、Vite、Tailwind CSS 和 KaTeX。渲染进程运行在沙箱内，经预加载脚本提供的接口与主进程通信，双方使用[共享 IPC 类型](packages/shared/)。

借鉴 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 的设计，MODUS 以 [Cordis 插件内核](packages/harness-core/src/kernel.ts)管理服务依赖、事件和资源释放。八个核心插件分别负责存储、Python 环境、MathAgent 桥接、模型服务、CLI 桥接、Agent 执行、扩展和更新。桌面端还加载 [MCP 接入中心](packages/mcp-server/)。常驻 Python 工作进程通过 JSON-RPC 2.0 接入内嵌套件，每个外部 MCP 会话使用独立的工作进程。

## 开发与构建

准备 Node.js 24、pnpm 10.33.2 和 Python 3.11 及以上版本的虚拟环境。在仓库根目录安装依赖并启动桌面端。

```sh
pnpm install --frozen-lockfile
python -m pip install -r packages/mathagent-kit/requirements.txt pytest sympy "ortools>=9.15" "pymoo>=0.6" arch xlrd
pnpm --dir apps/desktop dev
```

在同一目录运行检查。[桌面端说明](apps/desktop/README.md)另有原生窗口冒烟测试和截图方法。

```sh
pnpm -r build
pnpm typecheck
pnpm test
pnpm --filter @modus/desktop test:bundle
pnpm test:assets
pnpm test:kit
python packages/mathagent-kit/bin/mma_entry.py capabilities --check
```

### 发布打包

请在对应操作系统上构建桌面安装包。打包命令会重新构建桌面端和 MCP 服务，产物统一输出到**仓库根目录的 `dist/release/`**。

| 命令 | 结果 |
| --- | --- |
| `pnpm package:win` | Windows x64 NSIS 安装程序和便携 ZIP |
| `pnpm package:win:dir` | 用于测试的 Windows 应用目录 |
| `pnpm package:mac` | Apple 芯片与 Intel 两种架构的 DMG |
| `pnpm package:mac:arm64` / `pnpm package:mac:x64` | 单一架构的 macOS 安装包 |
| `pnpm verify:packaged` | 对当前平台已打包的应用做冒烟测试，经内置 stdio 入口核对全部 38 个工具名 |
| `pnpm build:companion` | 独立套件 ZIP 和 SHA-256 校验文件 |
| `pnpm build:manifest` | 将四个桌面端文件和独立套件 ZIP 集中到 `dist/release/` 后，生成 `latest.json` 和 `SHA256SUMS.txt` |

推送到 `modus-release` 分支或手动触发[发布工作流](.github/workflows/release-modus.yml)时，构建产物会上传至 GitHub Actions。推送匹配的 `v0.0.1rc2` 标签还会发布 GitHub 预发行版。npm 和 electron-builder 使用 `0.0.1-rc.2`。详见[构建说明](scripts/README.md)和[更新日志](CHANGELOG.md)。

[MIT 许可证](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md) · [反馈问题](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/issues)
