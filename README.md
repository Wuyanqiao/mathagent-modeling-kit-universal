<div align="center">

<img src="apps/desktop/resources/branding/modus-wordmark.png" width="344" alt="MODUS">

# MODUS — Math Modeling Harness

[![Release candidate](https://img.shields.io/badge/MODUS-v0.0.1rc2-0B63F6)](CHANGELOG.md)
![Desktop](https://img.shields.io/badge/Desktop-Windows%20%7C%20macOS-344566)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
[![MCP](https://img.shields.io/badge/MCP-38%20tools-096C73)](packages/shared/src/kit.ts)
[![MIT](https://img.shields.io/badge/License-MIT-247348)](LICENSE)

**English** · [简体中文](README.zh.md)

[Install](#install) · [First project](#first-project) · [Connect an agent](#connect-an-agent) · [Standalone kit](#mathagent-modeling-kit) · [Build](#development)

</div>

MODUS is an open-source desktop agent for mathematical modeling competitions and research. Bring a problem statement and a spreadsheet, compare a model against a baseline, and follow the numbers in your paper back to the runs that produced them.

You can also open the **Figure studio** for a single chart, or give an existing agent access to the same **38 MathAgent tools** through the Model Context Protocol (MCP).

## Install

On [GitHub Releases](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases), look for **MODUS v0.0.1rc2** and download one asset plus `SHA256SUMS.txt`. For pre-publication testing, open a successful **Release Modus** [workflow run](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/actions) on `modus-release` and extract the `modus-release-bundle` artifact.

| Platform | Asset | After verification |
| --- | --- | --- |
| Windows x64 | `Modus-Setup-0.0.1-rc.2-win-x64.exe` | Run the NSIS installer. |
| Windows x64 portable | `Modus-0.0.1-rc.2-win-x64-portable.zip` | Extract the entire ZIP to a permanent folder and open `Modus.exe`. |
| macOS · Apple silicon | `Modus-0.0.1-rc.2-mac-arm64.dmg` | Open the DMG and drag `Modus.app` into Applications. |
| macOS · Intel | `Modus-0.0.1-rc.2-mac-x64.dmg` | Open the DMG and drag `Modus.app` into Applications. |

**These builds have no publisher signature.** Windows builds are unsigned. macOS builds are ad hoc signed and unnotarized. Check that the asset and checksum come from the intended repository and version. Run the appropriate command in the download folder, substituting your filename. Compare the full SHA-256 with the matching line in `SHA256SUMS.txt`. Stop if they differ. A matching digest verifies file integrity but cannot establish publisher identity.

```powershell
Get-FileHash -Algorithm SHA256 .\Modus-Setup-0.0.1-rc.2-win-x64.exe
```

```sh
shasum -a 256 Modus-0.0.1-rc.2-mac-arm64.dmg
```

Windows may show an unknown publisher warning. Proceed only if you trust the verified build. On macOS, if the system still blocks a trusted, verified copy after you move it to Applications, you can run `xattr -cr /Applications/Modus.app` in Terminal. This recursively clears extended attributes, including quarantine, from that app.

**Updates** are in **Settings → Software updates**. By default, MODUS checks GitHub Releases at startup and every six hours, downloads an available installer in the background and verifies its SHA-256. You can turn off automatic checks, check manually or set a mirror or HTTP proxy. Review the release notes before launching the Windows installer or opening the DMG. To stay portable on Windows, download the new portable ZIP manually.

## First project

The interface starts in Simplified Chinese. To switch to English, choose **设置 → 外观与语言 → 语言 → English**.

1. **Check Python.** In **Settings → Python & dependencies**, run **Check environment**. Use Python 3.11+ with the [scientific packages](packages/mathagent-kit/requirements.txt), reuse an existing `runtime/python` or install `uv` and choose **Create isolated environment**. Installing dependencies may require a network connection. LaTeX compilation also requires a TeX distribution such as TeX Live, MiKTeX or MacTeX.
2. **Try a plot without an API key.** Select **Create a single figure → Load example → Generate plots**. Choose a workspace if prompted, compare the candidates and export a PDF, PNG, SVG or PPTX. The script, settings and drafts live under `studio/`. You can also paste a table or load CSV or Excel data.
3. **Choose an engine for agent tasks.** Configure one of the two options below, then use **Select model** on the Workbench.
4. **Start a competition** or **Open an existing workspace**. For a new project, select a preset, review the eight setup groups and confirm before creation. Check the current organizer rules for your division, including AI use and disclosure.

| Engine | Setup |
| --- | --- |
| Built-in agent · bring your own key (BYOK) | Open **Settings → Model providers → Add provider**. Select OpenAI (Responses or Chat Completions), Anthropic Claude, DeepSeek, Gemini, an OpenAI- or Anthropic-compatible endpoint, or local Ollama. Enter the model ID and credentials as needed, save and test the connection. |
| Local CLI agent | Install and sign in to Codex CLI, Claude Code or DeepSeek Harness (`dsh`). MODUS detects the command and passes the workspace and MCP configuration to it. The CLI uses its own provider and permissions. |

For example, attach a file with monthly passenger counts and ask the agent to plan a fair comparison.

> Reserve the last 12 months for testing. Compare a seasonal naïve forecast with a model of your choice on those same months. Show me the split and error metric before running either model. Save the predictions, plot the residuals and identify any months where the baseline wins.

## Six modules

| Module | What you can do |
| --- | --- |
| **Workbench** | Attach files, approve decisions and preview workspace outputs through analysis, modeling, computation, figures, writing and final checks. Compile LaTeX or export Word with native equations. |
| **Research archive** | Compare metrics in `EXPERIMENT_LEDGER.jsonl`, review `DECISION_LOG.md`, trace claims, audit L1–L4 parameters, run quality gates and save literature results to `paper/refs.bib`. |
| **Figures & formulas** | Search 274 plot recipes in 102 chart families, compare palettes, explore 188 HTML diagram templates and look up 96 modeling methods, 32 algorithms and 115 specialized checks. |
| **Plugin marketplace** | Connect agents, browse 23 competition presets and 19 LaTeX templates, preview Word profiles and manage external MCP servers, Skills and local Cordis plugins. |
| **Run history** | Filter agent, MCP, solver and export runs by source or status. Inspect duration and available token usage, then export a JSON or Markdown report. |
| **Settings** | Manage models, credentials, Python and updates. Switch between English and Simplified Chinese and choose light, dark or system appearance. |

Figure studio renders eight chart families directly. Send a specialized recipe to the Workbench for adaptation. Quick plots export to PowerPoint as images. HTML diagram templates support editable PowerPoint shapes. The kit also includes [palette samples](packages/mathagent-kit/assets/gallery_guides/palettes_v2.png) and [figure layouts](packages/mathagent-kit/assets/gallery_guides/styles_v2.png).

## Connect an agent

In **Plugin marketplace → Local agent connections**, detect **Codex**, **Claude Code**, **Antigravity**, **DeepSeek Harness (`dsh`)** or **Cursor**. Create a profile in `dsh` first. Choose **Install** for one-click MCP and [`math-modeling-orchestrator` Skill](packages/mathagent-kit/skills/pack-modeling-core/math-modeling-orchestrator/SKILL.md) setup. MODUS backs up existing configurations before editing. Restart the client to load the changes. Return here to upgrade or uninstall, or install just the shared Skill under `~/.agents/skills/`.

| Transport | How to connect |
| --- | --- |
| **stdio** | Copy the generated JSON, TOML or YAML snippet for your client. It points to `modus-mcp.cmd` on Windows or `modus-mcp` on macOS. The client starts the server on demand, even when the desktop app is closed. |
| **Streamable HTTP** | Enable **Local HTTP / SSE server** and keep MODUS running. The default endpoint is `http://127.0.0.1:17420/mcp`. |
| **Legacy SSE** | With the same service enabled, connect to `http://127.0.0.1:17420/sse`. Use the configured port if you changed it. |

HTTP and SSE bind only to loopback and are off by default. Set a Bearer token to restrict access by other local processes. If enabled, replace `<YOUR_TOKEN>` in the client configuration privately. Only connect clients you trust to run Python and write project files.

For a manual stdio connection, merge this entry into a client that uses `mcpServers` JSON. The example assumes the macOS app lives in Applications. On Windows, use the absolute path to `resources\mcp-server\bin\modus-mcp.cmd` under the folder containing `Modus.exe`. Escape each backslash as `\\` in JSON.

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

The server keeps the `mathagent-modeling` compatibility alias. Verify the connection by listing tools and calling `browse_capabilities` with `{"check":true}`. Look for the call in **Run history**. If stdio cannot find the right environment, set `MODUS_PYTHON` in the client's server configuration to the absolute path of the Python executable with the kit dependencies.

<details>
<summary>All 38 MCP tools in 12 groups</summary>

| Group | Tool names |
| --- | --- |
| Competition setup | `get_startup_checklist`, `init_workspace`, `get_contest_spec` |
| Model selection | `recommend_modeling_methods` |
| Model risks | `probe_modeling_risks` |
| Decisions | `record_modeling_decision` |
| Experiments | `manage_experiments` |
| Evidence and claims | `manage_evidence`, `verify_claim_trace`, `check_change_impact` |
| Figures and references | `browse_figure_gallery`, `figure_studio`, `inspect_visual`, `search_figure_recipes`, `get_figure_recipe`, `search_figure_templates`, `get_figure_template`, `pick_reference_figures`, `use_reference_figure`, `search_cns_references`, `plan_figure_pack`, `get_cns_palette`, `select_figure_variant` |
| Slides and layered diagrams | `export_figure_pptx`, `prepare_3d_grid_overlay`, `build_3d_mechanism_overlay` |
| Literature | `search_literature` |
| Computation and publishing | `run_python_script`, `compile_paper`, `export_docx` |
| Checks and peer review | `run_quality_gate`, `vision_check_figure`, `review_start`, `review_status` |
| Progress and configuration | `manage_execution`, `report_progress`, `browse_capabilities`, `get_credential_guide` |

</details>

## Privacy and execution

- **Local records.** Your workspace contains the data, code and paper. MODUS stores sessions and runs in `~/.modus/modus.sqlite` and local MCP event summaries in `~/.modus/mcp-events.jsonl` by default. Review reports for sensitive inputs before sharing. MODUS sends no usage telemetry.
- **Credentials.** Electron `safeStorage` uses Windows DPAPI or macOS Keychain to protect saved keys. If unavailable, Settings shows a warning and MODUS encrypts secrets with a local key file. Protect the entire `~/.modus/` directory. The optional `[image]`, `[vision]`, `[reviewer]` and `[scholar]` services can stay unconfigured. Explicitly syncing them to `~/.mathagent/config.toml` writes their keys in plain text.
- **Network access.** Remote models, CLI agents, literature searches and external services may send prompts, attachments or queries to their providers and incur charges. For offline work, prepare dependencies and models in advance, turn off automatic update checks and use local tools or local Ollama.
- **Approvals.** The built-in agent defaults to **Balanced** for routine workspace tasks, with prompts for key decisions and paid tools. **Strict** adds confirmations for scripts and file writes. **Full auto** continues after startup confirmation, including model decisions, figure selection, compilation and quality checks. Configured external tools can incur charges without further prompts. Set permissions for external clients separately.

## MathAgent Modeling Kit

The [standalone companion](packages/mathagent-kit/) works without Electron on Windows, macOS and Linux. Download `mathagent-modeling-kit-universal-v0.0.1rc2.zip` and its `.sha256` file from the same [release](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/releases). Verify the digest and extract the ZIP into a new folder. The archive follows the MODUS release tag. The included Python kit reports its own version, `2.0.1rc1`.

Activate a Python 3.11+ environment. From the folder containing `requirements.txt`, run the CLI directly to inspect the kit.

```sh
python -m pip install -r requirements.txt
python bin/mma_entry.py capabilities --check
python bin/mma_entry.py doctor
```

For **stdio MCP** only, configure your client to run the environment's Python executable with the absolute path to `bin/mcp_entry.py` as its argument. To register **`mma`**, configure detected clients and install the **Skill**, run `.\setup.cmd` on Windows or `chmod +x setup.sh mma.sh && ./setup.sh` on macOS or Linux. Open a new terminal and run `mma setup --check` and `mma doctor`.

[Kit guide](packages/mathagent-kit/README.md) · [Capability catalog](packages/mathagent-kit/CAPABILITIES.md) · [Workflow](packages/mathagent-kit/WORKFLOW.md)

## Architecture

The [Electron desktop](apps/desktop/) uses React 19, TypeScript, Vite, Tailwind CSS and KaTeX. A sandboxed renderer calls the main process through a preload bridge with [shared IPC types](packages/shared/).

Inspired by [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness), the [Cordis plugin harness](packages/harness-core/src/kernel.ts) manages service dependencies, events and cleanup. The desktop combines eight core plugins for storage, Python, the MathAgent bridge, providers, CLI agents, agent execution, extensions and updates with the [MCP hub](packages/mcp-server/). A persistent Python worker speaks JSON-RPC 2.0 to the embedded kit. Each external MCP session has its own worker.

## Development

Use Node.js 24, pnpm 10.33.2 and a Python 3.11+ virtual environment. From the repository root, install the dependencies and start the desktop app.

```sh
pnpm install --frozen-lockfile
python -m pip install -r packages/mathagent-kit/requirements.txt pytest sympy "ortools>=9.15" "pymoo>=0.6" arch xlrd
pnpm --dir apps/desktop dev
```

Run the checks from the same directory. The [desktop guide](apps/desktop/README.md) covers the native smoke test and screenshots.

```sh
pnpm -r build
pnpm typecheck
pnpm test
pnpm --filter @modus/desktop test:bundle
pnpm test:assets
pnpm test:kit
python packages/mathagent-kit/bin/mma_entry.py capabilities --check
```

### Release builds

Build each desktop target on its own operating system. Packaging rebuilds the app and MCP server. Outputs go to **`dist/release/` at the repository root**.

| Command | Result |
| --- | --- |
| `pnpm package:win` | Windows x64 NSIS installer and portable ZIP |
| `pnpm package:win:dir` | Unpacked Windows app for testing |
| `pnpm package:mac` | Apple silicon and Intel DMGs |
| `pnpm package:mac:arm64` / `pnpm package:mac:x64` | A single macOS architecture |
| `pnpm verify:packaged` | Smoke-test the host platform's unpacked app and verify all 38 tool names through the bundled stdio launcher |
| `pnpm build:companion` | Standalone kit ZIP and SHA-256 sidecar |
| `pnpm build:manifest` | Generate `latest.json` and `SHA256SUMS.txt` after collecting all four desktop assets and the companion ZIP in `dist/release/` |

The [release workflow](.github/workflows/release-modus.yml) uploads artifacts for pushes to `modus-release` and manual runs. Pushing the matching tag `v0.0.1rc2` also publishes a GitHub prerelease. npm and electron-builder use `0.0.1-rc.2`. See the [build notes](scripts/README.md) and [changelog](CHANGELOG.md).

[MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Report an issue](https://github.com/Wuyanqiao/mathagent-modeling-kit-universal/issues)
