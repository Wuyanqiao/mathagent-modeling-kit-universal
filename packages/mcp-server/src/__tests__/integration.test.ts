import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { setImmediate } from 'node:timers/promises'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { SSEClientTransport } from '@modelcontextprotocol/sdk/client/sse.js'
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js'
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { CallToolResultSchema } from '@modelcontextprotocol/sdk/types.js'
import type { Transport } from '@modelcontextprotocol/sdk/shared/transport.js'
import { MemorySecretStore, type ModusHarness, type HarnessEvent } from '@modus/harness-core'
import { KitWorker } from '@modus/harness-core/kit'
import { KIT_TOOLS, type McpBridgeEvent, type McpHttpConfig } from '@modus/shared'
import { createDesktopHarness } from '../../../../apps/desktop/src/index'
import { createMcpSession, locateMcpFiles } from '../index'

const { kitRoot, launcherPath } = locateMcpFiles()
const identity = { name: 'integration-client', version: '1.2.3' }
const http: McpHttpConfig = { host: '127.0.0.1', port: 0, path: '/mcp', enabled: true }
let harness: ModusHarness
let events: HarnessEvent[]
let home: string
let dataDir: string
let client: Client
let secrets: MemorySecretStore

beforeEach(async () => {
  home = mkdtempSync(join(tmpdir(), 'modus-mcp-'))
  dataDir = join(home, 'private data')
  secrets = new MemorySecretStore()
  harness = await createDesktopHarness({
    dataDir, configPath: join(home, 'config.toml'), secretStore: secrets,
    mcp: { homeDir: home, launcherPath, kitRoot },
    ...(process.env.MODUS_PYTHON && { pythonPath: process.env.MODUS_PYTHON }),
  })
  events = []
  harness.onEvent(event => events.push(event))
  client = new Client(identity)
})

afterEach(async () => {
  await client?.close()
  await harness?.dispose()
  if (dirname(home) === tmpdir() && basename(home).startsWith('modus-mcp-')) {
    rmSync(home, { recursive: true, force: true, maxRetries: 3 })
  }
}, 20_000)

function log(): McpBridgeEvent[] {
  return readFileSync(join(dataDir, 'mcp-events.jsonl'), 'utf8').trim().split('\n').map(line => JSON.parse(line))
}

function stdio() {
  // Exercise the installed OS wrapper from outside the repository, with conflicting overrides.
  return new StdioClientTransport({
    command: launcherPath, cwd: home,
    args: ['--data-dir', dataDir, '--kit-root', kitRoot, '--server-name', 'mathagent-modeling'],
    env: {
      HOME: home, USERPROFILE: home, MATHAGENT_CONFIG: join(home, 'config.toml'),
      MODUS_DATA_DIR: join(home, 'ignored'), MODUS_KIT_ROOT: home, MPLCONFIGDIR: join(home, 'mpl'),
      ...(process.env.MODUS_PYTHON && { MODUS_PYTHON: process.env.MODUS_PYTHON }),
    },
  })
}

it('runs the standalone launcher, proxies the live kit verbatim and imports runs while connected', async () => {
  const transport = stdio()
  await client.connect(transport)
  const pid = transport.pid!
  expect(client.getServerVersion()?.name).toBe('mathagent-modeling')
  expect(client.getInstructions()).toContain('math-modeling-orchestrator')
  const { tools } = await client.listTools()
  expect(tools).toHaveLength(38)
  expect(tools.map(tool => tool.name).sort()).toEqual([...KIT_TOOLS].sort())
  expect(tools).toEqual(await harness.ctx.bridge.listTools())
  expect((await client.listResources()).resources.length).toBeGreaterThan(0)
  const contest = await client.callTool({ name: 'get_contest_spec', arguments: { preset: 'cumcm' } })
  expect(contest.isError).toBe(false)
  expect(contest).toMatchObject({ content: [{ type: 'text', text: expect.stringContaining('xelatex') }] })
  const checklist = await client.callTool({ name: 'get_startup_checklist', arguments: { full: true } })
  expect(checklist.isError).toBe(false)
  expect(checklist).toMatchObject({ content: [{ type: 'text', text: expect.stringContaining('questions') }] })
  const gallery = await client.callTool({
    name: 'browse_figure_gallery', arguments: { section: 'recipes', limit: 1, include_images: true },
  })
  expect(gallery.isError).toBe(false)
  expect(CallToolResultSchema.parse(gallery).content.some(block => block.type === 'image' && block.data.length > 100)).toBe(true)
  const rejected = await client.callTool({ name: 'get_contest_spec', arguments: { preset: 'missing-preset' } })
  expect(rejected).toMatchObject({ isError: true, content: [{ type: 'text', text: expect.stringContaining('Unknown preset') }] })
  await expect(client.readResource({ uri: 'mathagent://prompt/../secret' })).rejects.toMatchObject({ code: -32603 })

  await vi.waitFor(() => expect(harness.ctx.storage.listRuns({ source: 'mcp', status: 'failed' })).toHaveLength(1))
  const records = log()
  expect(records.map(row => row.type)).toEqual([
    'start', 'progress', 'complete', 'start', 'progress', 'complete',
    'start', 'progress', 'complete', 'start', 'progress', 'error',
  ])
  expect(records.every(row => row.transport === 'stdio')).toBe(true)
  expect(JSON.stringify(records)).not.toContain('base64')
  expect(events.filter(event => event.type === 'mcp.event').map(event => event.payload)).toEqual(records)
  expect(harness.ctx.storage.listRuns({ source: 'mcp' })).toHaveLength(4)
  for (const row of records.filter(row => row.type === 'complete' || row.type === 'error')) {
    const run = harness.ctx.storage.getRun(row.runId)
    expect(run).toMatchObject({
      id: row.runId, name: row.tool, source: 'mcp', input: { client: identity, transport: 'stdio' },
      status: row.type === 'error' ? 'failed' : 'succeeded', durationMs: expect.any(Number),
    })
    expect(events).toContainEqual(expect.objectContaining({ type: 'runs.changed', payload: run }))
  }
  await client.close()
  await vi.waitFor(() => expect(() => process.kill(pid, 0)).toThrow())
  expect(existsSync(join(home, 'ignored'))).toBe(false)
}, 60_000)

it('awaits progress before dispatching fast tool calls and tolerates notification failures', async () => {
  const session = createMcpSession(harness.ctx, 'stdio')
  const [local, remote] = InMemoryTransport.createLinkedPair()
  try {
    await session.server.connect(remote)
    await client.connect(local)
    // The worker finishes immediately, but the transport takes another turn to send progress.
    const request = vi.spyOn(KitWorker.prototype, 'request').mockImplementation(async (_, params, options) => {
      options?.onDispatch?.()
      if (params.name === 'fail') throw new Error('Worker failed')
      return { content: [] }
    })
    const send = remote.send.bind(remote)
    let rejectProgress = false
    remote.send = async (message, options) => {
      if ('method' in message && message.method === 'notifications/progress') {
        await setImmediate()
        if (rejectProgress) throw new Error('Progress unavailable')
      }
      await send(message, options)
    }

    const onprogress = vi.fn()
    const call = (name: string) => client.callTool({ name }, undefined, { onprogress })
    await expect(call('get_contest_spec')).resolves.toMatchObject({ content: [] })
    expect(onprogress).toHaveBeenCalledWith(expect.objectContaining({ message: 'Running get_contest_spec' }))
    expect(onprogress).toHaveBeenCalledBefore(request)
    await expect(call('fail')).rejects.toThrow('Worker failed')
    expect(onprogress).toHaveBeenCalledWith(expect.objectContaining({ message: 'Running fail' }))
    rejectProgress = true
    await expect(call('get_contest_spec')).resolves.toMatchObject({ content: [] })
    expect(onprogress).toHaveBeenCalledTimes(2)
  } finally {
    vi.restoreAllMocks()
    await session.dispose()
  }
}, 30_000)

it('delivers stdio progress during a real Python task, cancels it and serves the next request', async () => {
  await client.connect(stdio())
  const workspace = join(home, 'workspace')
  mkdirSync(workspace)
  writeFileSync(join(workspace, 'sleep.py'),
    'import os, pathlib, time\npathlib.Path("nested.pid").write_text(str(os.getpid()))\ntime.sleep(60)')
  const controller = new AbortController()
  const onprogress = vi.fn()
  const result = client.callTool({ name: 'run_python_script', arguments: { workspace, script: 'sleep.py' } },
    undefined, { signal: controller.signal, onprogress }).catch((error: unknown) => error)
  const marker = join(workspace, 'nested.pid')
  // Keep the request open until the SDK has processed progress, even if the reader was paused.
  const pid = await vi.waitFor(() => {
    expect(onprogress).toHaveBeenCalledWith(expect.objectContaining({ message: 'Running run_python_script' }))
    const childPid = Number(readFileSync(marker, 'utf8'))
    expect(childPid).toBeGreaterThan(0)
    return childPid
  }, { timeout: 15_000 }).finally(() => controller.abort())
  expect(await result).toBeInstanceOf(Error)
  const next = await client.callTool({ name: 'get_contest_spec', arguments: { preset: 'cumcm' } })
  expect(next.isError).toBe(false)
  await vi.waitFor(() => expect(() => process.kill(pid, 0)).toThrow())
  await vi.waitFor(() => expect(harness.ctx.storage.listRuns({ source: 'mcp', status: 'aborted' })).toMatchObject([{
    name: 'run_python_script', input: { workspace, client: identity },
  }]))
  expect(log().find(row => row.type === 'error')).toMatchObject({ workspace, data: { cancelled: true } })
}, 60_000)

it('runs a detached resources copy without node_modules, passes Word the Node executable and releases the idle worker', async () => {
  const resources = join(home, 'Application Files', 'resources')
  const packageDir = join(resources, 'mcp-server')
  const kit = join(resources, 'mathagent-kit')
  for (const dir of ['bin', 'dist']) cpSync(join(dirname(launcherPath), '..', dir), join(packageDir, dir), { recursive: true })
  mkdirSync(join(kit, 'bin'), { recursive: true })
  writeFileSync(join(kit, 'bin/mcp_entry.py'), `
import json, os, sys
for line in sys.stdin:
    req = json.loads(line)
    if 'id' not in req: continue
    if req['method'] == 'initialize':
        result = dict(protocolVersion=req['params']['protocolVersion'], capabilities={'tools':{}}, serverInfo={'name':'kit','version':'1'})
    else:
        info = dict(pid=os.getpid(), node=os.environ['MH_NODE_EXE'], electron=os.getenv('ELECTRON_RUN_AS_NODE'),
                    kit=os.environ['MATHAGENT_KIT_ROOT'], python=sys.executable)
        result = dict(content=[dict(type='text', text=json.dumps(info))])
    print(json.dumps(dict(jsonrpc='2.0', id=req['id'], result=result)))
`)
  const files = locateMcpFiles(resources)
  expect(files.kitRoot).toBe(kit)
  const python = await harness.ctx.python.resolve()
  await harness.dispose()
  dataDir = join(home, 'standalone')
  const transport = new StdioClientTransport({
    command: files.launcherPath, cwd: home, args: ['--python', python],
    env: { MODUS_DATA_DIR: dataDir, MODUS_PYTHON: 'unavailable-python', MATHAGENT_CONFIG: join(home, 'config.toml') },
  })
  await client.connect(transport)
  expect(client.getServerVersion()?.name).toBe('modus-mcp')
  const { content } = CallToolResultSchema.parse(await client.callTool({ name: 'export_docx' }))
  const block = content[0]
  if (block?.type !== 'text') throw new Error('Kit omitted worker details')
  const info = JSON.parse(block.text)
  expect(info).toMatchObject({ node: process.execPath, kit, python, electron: '1' })
  expect(log().at(-1)).toMatchObject({ tool: 'export_docx', type: 'complete' })
  expect(existsSync(join(dataDir, 'modus.sqlite'))).toBe(false)
  await client.close()
  await vi.waitFor(() => expect(() => process.kill(info.pid, 0)).toThrow(), { timeout: 5000 })
}, 30_000)

it('serves authenticated Streamable HTTP, stores only secret references and shuts down on hot unload', async () => {
  const { mcpHub, storage } = harness.ctx
  const token = 'private-test-token'
  expect(await mcpHub.status()).toMatchObject({
    stdioCommand: launcherPath, http: { enabled: false, port: 17420, running: false, hasBearerToken: false },
  })
  await expect(mcpHub.configure({ ...http, host: '0.0.0.0' } as unknown as McpHttpConfig)).rejects.toThrow('127.0.0.1')
  const status = await mcpHub.configure(http, { action: 'set', value: token })
  expect(status.http).toMatchObject({ enabled: true, running: true, hasBearerToken: true })
  expect(status.http.port).toBeGreaterThan(0)
  const url = new URL(`http://127.0.0.1:${status.http.port}/mcp`)
  const authorization = 'Bearer ' + token
  expect((await fetch(url)).status).toBe(401)
  expect((await fetch(url, { headers: { authorization: 'Bearer invalid' } })).status).toBe(401)
  expect((await fetch(url, { headers: { authorization, origin: 'https://evil.invalid' } })).status).toBe(403)
  const transport = new StreamableHTTPClientTransport(url, { requestInit: { headers: { authorization } } })
  await client.connect(transport as Transport)
  expect((await client.listTools()).tools.map(tool => tool.name).sort()).toEqual([...KIT_TOOLS].sort())
  expect((await mcpHub.status()).activeClients).toBe(1)
  expect(await client.callTool({ name: 'get_contest_spec', arguments: { preset: 'cumcm' } }))
    .toMatchObject({ isError: false, content: [{ type: 'text', text: expect.stringContaining('xelatex') }] })
  await vi.waitFor(() => expect(storage.listRuns({ source: 'mcp' })).toMatchObject([{
    name: 'get_contest_spec', status: 'succeeded', input: { transport: 'http', client: identity },
  }]))
  expect(log().at(-1)).toMatchObject({ type: 'complete', transport: 'http' })
  expect([...secrets.values()]).toContain(token)
  expect(JSON.stringify([status, storage.listConfigs(), events, log()])).not.toContain(token)
  expect(readFileSync(storage.databasePath).includes(token)).toBe(false)
  await transport.terminateSession()
  await vi.waitFor(async () => expect((await mcpHub.status()).activeClients).toBe(0))
  await harness.disablePlugin('plugin-mcp-hub')
  await expect(fetch(url)).rejects.toThrow()
  await harness.enablePlugin('plugin-mcp-hub')
  const restored = await harness.ctx.mcpHub.status()
  expect(restored.http).toMatchObject({ running: true, hasBearerToken: true })
  const disabled = await harness.ctx.mcpHub.configure({ ...http, enabled: false }, { action: 'clear' })
  expect(disabled.http).toMatchObject({ running: false, hasBearerToken: false })
  expect(secrets.size).toBe(0)
}, 60_000)

it('serves legacy SSE with the real kit and exports an editable Word equation', async () => {
  const { mcpHub, python } = harness.ctx
  const { port } = (await mcpHub.configure(http)).http
  await client.connect(new SSEClientTransport(new URL(`http://127.0.0.1:${port}/sse`)))
  expect((await client.listTools()).tools).toHaveLength(38)
  const workspace = join(home, 'Word export')
  mkdirSync(join(workspace, 'paper'), { recursive: true })
  writeFileSync(join(workspace, 'paper/main.md'), '# Model\n\nThe objective is $f(x) = x^2 + 1$.\n')
  const result = await client.callTool({ name: 'export_docx', arguments: { workspace } })
  expect(result.isError, JSON.stringify(result)).toBe(false)
  const xml = execFileSync(await python.resolve(), [
    '-B', '-c', 'import sys,zipfile; sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read("word/document.xml"))',
    join(workspace, 'paper/main.docx'),
  ], { windowsHide: true, encoding: 'utf8' })
  expect(xml).toMatch(/<m:oMath[ >]/)
  expect(log().at(-1)).toMatchObject({ workspace, transport: 'sse', type: 'workspace-changed' })
  await client.close()
  await vi.waitFor(async () => expect((await mcpHub.status()).activeClients).toBe(0))
}, 60_000)

it('never downgrades an authenticated listener if the previously saved token goes missing', async () => {
  const { mcpHub } = harness.ctx
  await expect(mcpHub.configure(http, { action: 'set', value: '' })).rejects.toThrow('Invalid bearer')
  await mcpHub.configure(http, { action: 'set', value: 'saved-token' })
  await harness.disablePlugin('plugin-storage')
  secrets.clear()
  await harness.enablePlugin('plugin-storage')
  const restarted = harness.ctx.mcpHub
  expect((await restarted.status()).http).toMatchObject({ running: false, hasBearerToken: false, error: expect.any(String) })
  expect((await restarted.configure(http)).http.running).toBe(false)
  const reset = await restarted.configure(http, { action: 'clear' })
  expect(reset.http).toMatchObject({ running: true, hasBearerToken: false })
})
