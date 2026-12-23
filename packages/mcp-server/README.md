# @modus/mcp-server

Run `pnpm --filter @modus/mcp-server build` from the repository root. The build bundles the stdio server and its JavaScript dependencies into `dist/cli.js`. It needs Node and a Python 3.11+ interpreter with the kit's dependencies. The desktop can stay closed.

Use the absolute path of `bin/modus-mcp.cmd` on Windows or `bin/modus-mcp` on macOS and Linux as the MCP command. Direct invocation with `node packages/mcp-server/dist/cli.js` also works. Diagnostics go to stderr.

| Option | Environment | Default |
| --- | --- | --- |
| `--kit-root` | `MODUS_KIT_ROOT` | Sibling `mathagent-kit` directory |
| `--data-dir` | `MODUS_DATA_DIR` | `~/.modus` |
| `--python` | `MODUS_PYTHON` | Search the data directory's venv, configured or bundled offline runtimes, and host Python |
| `--config-path` | `MATHAGENT_CONFIG` | `~/.mathagent/config.toml`, including `[runtime].dir` |
| `--server-name` | | `modus-mcp` |

Flags override environment variables. Agent configs use the server key `mathagent-modeling` for compatibility. Set `MODUS_NODE` to override the wrapper's Node executable.

For desktop packaging, place `bin/` and `dist/` inside `resources/mcp-server/` and the complete kit in `resources/mathagent-kit/`, outside the Electron archive. Preserve the executable bit on the shell launcher. The wrappers can use a bundled Node runtime or the Modus executable with Electron's RunAsNode fuse enabled.

## Desktop service

`createDesktopHarness()` in `apps/desktop` registers the Cordis plugin. Other hosts can call `await harness.enablePlugin(mcpHubPlugin)`. The service at `harness.ctx.mcpHub` implements `ModusApi['mcp']`. Supply an `ElectronSecretStore` through the harness `secretStore` option when using Electron safeStorage.

HTTP is off by default. Enable it with `configure({ enabled: true, host: '127.0.0.1', port: 17420, path: '/mcp' }, change)`. The optional secret change takes `{ action: 'set', value }` or `{ action: 'clear' }`. Omit it to keep the saved credential. Replace `<YOUR_TOKEN>` in protected HTTP snippets locally. Use a token on shared machines because kit tools can execute Python.

Streamable HTTP uses `/mcp`. Legacy SSE starts with `GET /sse` and announces the message endpoint. Clients must use the bound IPv4 address and port. Browser origins must match that exact origin. The service allows 16 simultaneous sessions and reclaims idle sessions after 30 minutes. Streamable HTTP clients can send `DELETE /mcp` with their session ID to release a worker immediately.

Each tool call writes local metadata to `mcp-events.jsonl`. The active file and one rotated file are capped at 1 MiB each. The hub replays retained events on startup and publishes `mcp.event` and `runs.changed`. Offline calls older than both retained files cannot be imported.

## Connecting agents

Use `connectors()` or `connect(agent, 'check')` to inspect local installations. Use `connect`, `update` or `disconnect` to change the agent config and synchronize the bundled orchestrator skill. The legacy actions `install`, `upgrade` and `uninstall` remain supported.

Modus keeps the first pre-edit copy of each config for the day as `<file>.before-modus-YYYYMMDD.bak`. It stores replaced skill folders under `_modus_backups` outside the agent's skill discovery directory. Disconnect restores a pre-existing custom skill after the last Modus registration is removed. Codex and the generic `agents-skills` connector share `~/.agents/skills`. The dsh connector targets existing profile directories.

Run `pnpm --filter @modus/mcp-server test` to rebuild and run the isolated Vitest suite.
