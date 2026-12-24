# @modus/harness-core

This package is the main-process and headless host for Modus. It exports TypeScript from `src/index.ts`. Use Node 22.13 or newer with `node:sqlite` enabled. The Windows verification runtime was Node 24.22.3. Older Node builds may label SQLite experimental.

## Boot and teardown

```ts
import { ModusHarness } from '@modus/harness-core'

const host = await ModusHarness.create()
const off = host.onEvent(({ type, payload }) => {
  if (type === 'agent.stream' && payload.type === 'text') process.stdout.write(payload.delta)
})
try {
  const tools = await host.ctx.bridge.listTools()
  console.log(tools.map(tool => tool.name))
  const checklist = await host.ctx.bridge.checklist({ preset: 'cumcm' })
  console.log(checklist.groups.map(group => group.title))
} finally {
  off()
  await host.dispose()
}
```

Use `new ModusHarness(options)`, subscribe and then `await host.start()` to observe startup events too.
`kitDir` defaults to the sibling `mathagent-kit`. A packaged host should pass its unpacked kit directory and the desired `nodePath`, `pythonPath`, `uvPath` or `venvDir` overrides. No interpreter is started until needed.

| Cordis service | Responsibilities |
| --- | --- |
| `ctx.storage` | SQLite workspaces, conversations, tool calls, approvals, run history, settings, secrets and kit TOML |
| `ctx.python` | Interpreter discovery, portable runtime detection, doctor report, isolated uv setup and repair |
| `ctx.bridge` | Persistent Python MCP worker, all kit tool schemas and typed wrappers, CLI and workspace inspection |
| `ctx.providers` | Streaming, connection tests, model discovery and provider-specific tool replay |
| `ctx.cli` | Local CLI detection, dropdown targets, workspace execution, output streams and process cancellation |
| `ctx.extensions` | External stdio, Streamable HTTP and SSE clients, local skills, presets and templates |
| `ctx.agent` | Modeling orchestrator, attachments, compaction, approvals, streaming and run accounting |
| `ctx.updater` | GitHub release discovery, mirror and proxy support, verified downloads and install actions |

Each plugin is a Cordis object plugin with a declared injection list. `definePlugin(name, service, requires, factory)` accepts service names as dependencies. Pass the result to `await host.enablePlugin(plugin)`. The factory can register `ctx.on('dispose', callback)` and return a service whose own `dispose()` is automatically awaited. The Cordis 4 fiber owns those effects. `createHarnessContext()` sets up the same lifecycle for hosts that register plugins individually.

`listPlugins()` distinguishes the requested enabled state from the current active state. Disabling a provider suspends consumers in reverse dependency order. Re-enabling restores eligible plugins. Use `ctx.get('bridge')` to check availability when a plugin may have been disabled. Plugin IDs have the `plugin-` prefix. The desktop UI and standalone MCP server are separate milestones.

## Integrating a host

- `host.onEvent(listener)` returns an unsubscribe function. The Cordis event `harness.event` carries the same discriminated `HarnessEvent`. Forward only the channels a consumer needs. Run inputs, tool outputs, messages and previews may contain private project data.
- `ctx.bridge.callTool(name, args, { signal, timeoutMs, telemetry: { runId, workspaceId } })` returns the original MCP blocks and decoded JSON when available. Direct calls record telemetry. Callers recording the operation themselves can pass `telemetry: false`. A failed or cancelled operation is never replayed. The next request starts a fresh worker.
- `ctx.bridge.workspace(path)` returns a confined `WorkspaceInspector`. Use `entries()`, `tree()`, `preview()`, `variants()` and `inspect()`. Treat HTML and SVG preview content as untrusted. The direct bridge is a trusted host API. Route model-generated requests through the agent.
- `ctx.storage.saveProvider(config, { action: 'set', value })` stores the key separately. Use `ctx.agent.send({ workspace, text, model })` with a shared `ModelTarget`, including a choice from `await ctx.cli.targets()`. For a request-scoped LLM configuration, use `ctx.agent.run({ workspace, text, config, signal })`. Optional `config.pricing` supplies input, cached input and output prices per million tokens. Cloud connection tests make a small inference request that may be billed.
- `ctx.providers.discover(input)` returns editable profiles. `ctx.providers.testDraft(input)` probes a model before saving. Omit `apiKey` and pass a `providerId` to reuse the stored key on the same provider and origin. A draft key change is transient. Legacy model IDs get inferred profiles. To override the session's thinking selection for a single request, pass `thinking` alongside `model` in `ctx.agent.send()`.
- Respond to pending cards on `agent.card` or `agent.stream` via `ctx.agent.respond(response)` using the shared `ApprovalResponse` union. Use one subscription for responses to avoid double handling. Call `ctx.agent.abort(sessionId)` to stop a session. Balanced mode asks for decisions, variant choices, paid services and external tools. Strict mode additionally prompts for writes and execution. Sprint mode reuses a confirmed intake, records agent decisions and selects figures autonomously. Paths outside the workspace remain blocked in all three modes.
- Local CLI agents and external MCP servers run with their own permissions. Install only trusted commands and skills. The Python runner checks paths, reduces inherited environment variables and guards audited CPython operations. Native code can bypass Python-level hooks. Use an OS sandbox for hostile inputs.
- `ctx.extensions.addServer({id, transport: 'stdio', command, args})` and `ctx.extensions.addServer({id, transport: 'http', url, hasBearerToken})` register servers. Legacy SSE uses `transport: 'sse'`. Put bearer credentials in SecretStore under `mcp:<id>`, or each stdio environment value under `mcp:<id>:<key>` and list the keys in `envKeys`. Tool names start with `mcp__<id>__`. Local skills are imported by reference with `importSkill(path)`.
- `ctx.updater.startAutoCheck()` checks immediately and every six hours until `stopAutoCheck()` or disposal. A successful `check()` with an available update starts a background download unless `autoDownload` is false. Subscribe to `updater.changed` for progress and readiness. The updater verifies cached installers before reuse. `downloadPortable(onProgress)` returns the verified Windows archive separately. `abort()` cancels an operation. `install()` rechecks the artifact and returns an action for the host. Unsigned releases require a trusted metadata source and mirror.

## Persistence and tests

Keep `dataDir` (default `~/.modus`) and `configPath` (default `~/.mathagent/config.toml`) outside project repositories and modeling workspaces. A dotfiles repository at the home directory is supported for these defaults, standard OS configuration directories and the system temp directory. Keep private files excluded from dotfiles tracking. Any `.mh` ancestor or nested repository still blocks private writes.

SQLite uses schema migrations, transactions and full synchronous commits. The TOML and encrypted store use flushed temporary files and same-directory replacement. Prefer `new ElectronSecretStore(dataDir, safeStorage)` in Electron. The local fallback stores its encryption key alongside the ciphertext and depends on account filesystem permissions. Tests can inject `new MemorySecretStore()`.

`storage.syncConfig('from-kit')` imports settings and credentials. An explicit `storage.syncConfig('to-kit')` exports the kit-compatible TOML, including plaintext API keys needed by the Python kit. Blank credentials are supported. The raw TOML reader is for trusted local code only.

Run `pnpm install`, `pnpm -r typecheck` and `pnpm -r test` from the workspace root. The live tests require Python 3.11+ with the kit scientific and document dependencies. Set `MODUS_PYTHON` to an absolute interpreter path to override automatic discovery in the tests. Provider, CLI, uv installation and release-network tests use controlled fixtures. See [third-party notices](../../THIRD_PARTY_NOTICES.md) for the offline Cordis distribution.
