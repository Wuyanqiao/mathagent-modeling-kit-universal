# MODUS — Math Modeling Harness

## v0.0.1rc2

- Discover models and test connections before saving. Model profiles control reasoning, token limits, attachment formats and context compaction.
- Review all 89 project settings in Chinese or English. Full-auto mode runs through quality checks after project confirmation and keeps file access inside the workspace.
- Updates download in the background by default. MODUS verifies SHA-256 before reusing a cached installer or preparing an upgrade.

- 支持保存前发现模型和测试连接。每个模型可独立设置思考档位、令牌上限和附件格式，上下文按模型容量自动压缩。
- 89 项开工设置均提供中英文选项说明。确认项目后，全自动模式可连续推进至质量检查，文件访问仍限于工作区。
- 默认在后台下载更新。复用缓存安装包和准备覆盖升级前均核验 SHA-256。

## v0.0.1rc1

First desktop release candidate for Windows x64 and macOS on Apple silicon and Intel.

- Start a competition with one of 23 presets, reopen a local project or compare plots from a spreadsheet.
- Use your own model provider, local Ollama, Codex CLI, Claude Code or DeepSeek Harness (dsh).
- Compare experiments, record decisions and trace numbers in a paper back to computed results. Export LaTeX papers, Word documents and editable PowerPoint diagrams.
- Connect external agents to all 38 MathAgent tools over stdio or local HTTP/SSE. The standalone MathAgent Modeling Kit ZIP includes the mma CLI, MCP server and modeling Skill.

These builds have no publisher signature. Check the download source and SHA-256 before installation. Modeling tools require Python 3.11+ and scientific packages.

首个桌面候选版，支持 Windows x64 和 macOS（Apple 芯片或 Intel）。

- 从 23 套预设开始比赛，继续本地项目，或用一张数据表比较多种图形。
- 可接入自备密钥的模型服务、本机 Ollama、Codex CLI、Claude Code 或 DeepSeek Harness（dsh）。
- 对比实验、记录决策，从论文数字追溯到计算结果。支持 LaTeX 编译、Word 导出和可编辑的 PowerPoint 图示。
- 外部 Agent 可通过 stdio 或本机 HTTP/SSE 调用全部 38 个 MathAgent 工具。独立套件 ZIP 包含 mma 命令行、MCP 服务和建模技能。

安装包未经发布者签名。安装前请确认来源并核对 SHA-256。建模工具需要 Python 3.11 及以上版本和科学计算依赖。
