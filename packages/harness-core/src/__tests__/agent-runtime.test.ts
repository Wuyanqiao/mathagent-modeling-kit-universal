import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { once } from 'node:events'
import { createServer } from 'node:http'
import {
  existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import {
  KIT_TOOLS, type ApprovalCard, type Attachment, type ConfirmedIntake, type JsonObject, type McpToolResult,
} from '@modus/shared'
import {
  MemorySecretStore, ModusHarness, WorkspaceInspector, extractAttachment,
  type AgentRequest, type HarnessEvent, type LlmMessage, type LlmStreamEvent,
} from '../index'
import { runProcess } from '../process'

let root: string
let workspace: string
let harness: ModusHarness
let input: AgentRequest
let events: HarnessEvent[]
let cards: ApprovalCard[]
let turns: LlmMessage[][]

beforeEach(async () => {
  root = mkdtempSync(join(tmpdir(), 'modus-agent-'))
  workspace = join(root, 'project')
  mkdirSync(workspace)
  harness = await ModusHarness.create({
    dataDir: join(root, 'data'), configPath: join(root, 'config.toml'), secretStore: new MemorySecretStore(),
    ...(process.env.MODUS_PYTHON && { pythonPath: process.env.MODUS_PYTHON }),
  })
  input = {
    sessionId: 'session', workspace, text: 'build a model',
    config: { provider: 'openai', model: 'test', apiKey: 'never-persist' },
  }
  events = []
  cards = []
  turns = []
  harness.onEvent(event => {
    events.push(event)
    if (event.type === 'agent.card' && event.payload.card.status === 'pending') cards.push(event.payload.card)
  })
})

afterEach(async () => {
  vi.restoreAllMocks()
  await harness.dispose()
  if (dirname(root) === tmpdir() && basename(root).startsWith('modus-agent-')) {
    rmSync(root, { recursive: true, force: true, maxRetries: 3 })
  }
})

const call = (name: string, args: JsonObject): LlmStreamEvent =>
  ({ type: 'tool', call: { name, arguments: args, id: 'original_' + name } })
const done: LlmStreamEvent = { type: 'text', delta: 'done' }
const usage: LlmStreamEvent = {
  type: 'usage', usage: { inputTokens: 10, outputTokens: 5, reasoningTokens: 2 },
}

function simulate(...responses: LlmStreamEvent[][]) {
  vi.spyOn(harness.ctx.bridge, 'listTools').mockResolvedValue(KIT_TOOLS.map(name => ({
    name, description: name, inputSchema: { type: 'object', properties: { workspace: { type: 'string' } } },
  })))
  vi.spyOn(harness.ctx.providers, 'stream').mockImplementation(async function* (_, messages) {
    turns.push([...messages])
    yield* responses.shift() ?? [done, usage]
  })
}

function mockKit() {
  return vi.spyOn(harness.ctx.bridge, 'callTool').mockImplementation(async (): Promise<McpToolResult> =>
    ({ content: [{ type: 'text', text: 'ok' }] }))
}

const write = call('write_file', { path: 'results/table.csv', content: 'value\n42' })

describe('modeling loop', () => {
  it('routes a saved model through SecretStore and a selected CLI through the same session API', async () => {
    simulate([done])
    const { storage, agent, providers, cli } = harness.ctx
    storage.saveProvider({
      id: 'relay', name: 'Test', enabled: true, baseUrl: 'http://localhost/v1',
      provider: 'openai-compatible', models: ['demo'],
    }, { action: 'set', value: 'private-test-key' })
    const task = { workspace, text: 'inspect data', sessionId: 'selected' }
    await agent.send({ ...task, model: { kind: 'llm', providerId: 'relay', model: 'demo' } })
    expect(vi.mocked(providers.stream).mock.calls[0]?.[0]).toMatchObject({ model: 'demo', apiKey: 'private-test-key' })
    const local = vi.spyOn(cli, 'run').mockImplementation(async (_, __, opts) => {
      opts.onStdout?.('local answer')
      return { code: 0, stdout: 'local answer', stderr: '' }
    })
    const result = await agent.send({ ...task, model: { kind: 'cli', agent: 'codex', model: 'local' } })
    expect(result.content).toBe('local answer')
    expect(local).toHaveBeenCalledWith('codex', task.text, expect.objectContaining({ model: 'local' }))
    expect(storage.getSession('selected')?.model.kind).toBe('cli')
    expect(JSON.stringify(events)).not.toContain('private-test-key')
    expect(readFileSync(storage.databasePath).includes('private-test-key')).toBe(false)
  })

  it('asks before a paid image and skips the CLI when declined', async () => {
    simulate([call('generate_image', { prompt: 'illustration', output: 'figure.png' })])
    const mma = vi.spyOn(harness.ctx.bridge, 'mma')
    const pending = harness.ctx.agent.run(input)
    await vi.waitFor(() => expect(cards[0]).toMatchObject({ reason: 'paid-service' }))
    harness.ctx.agent.respond({ cardId: cards[0]!.id, approved: false })
    await pending
    expect(mma).not.toHaveBeenCalled()
  })

  it('requires explicit Python approval in strict mode and runs the approved workspace script', async () => {
    writeFileSync(join(workspace, 'sum.py'), 'import numpy as np\nprint(np.arange(10).sum())')
    simulate([call('run_python_script', { script: 'sum.py' })])
    const pending = harness.ctx.agent.run({ ...input, policy: 'strict' })
    await vi.waitFor(() => expect(cards[0]).toMatchObject({ kind: 'execution', reason: 'python' }))
    harness.ctx.agent.respond({ cardId: cards[0]!.id, approved: true, kind: 'execution' })
    await pending
    const run = harness.ctx.storage.listRuns({ source: 'python' })[0]
    expect(run?.status, run?.error).toBe('succeeded')
    expect(run?.output).toMatchObject({ structuredContent: { stdout: expect.stringContaining('45') } })
  }, 25_000)

  it('streams reasoning, executes multiple tools, replays original IDs, persists tokens and compacts prior turns', async () => {
    const { agent, storage, extensions } = harness.ctx
    writeFileSync(join(root, 'SKILL.md'), '---\nname: skill\ndescription: test\n---\nInclude variance.')
    extensions.importSkill(root)
    simulate([{ type: 'reasoning', delta: 'inspect' }, write, usage],
      [call('read_file', { path: 'results/table.csv' }), usage])
    const answer = await agent.run({ ...input, contextTokens: 1500 })
    expect(answer.content).toBe('done')
    expect(cards).toHaveLength(0)
    expect(turns[0]![0]!.content).toContain('Include variance.')
    expect(turns[0]![0]!.content).toContain('math-modeling-orchestrator')
    expect(turns[1]!.at(-1)).toMatchObject({ role: 'tool', toolCallId: 'original_write_file' })
    expect(turns[2]!.at(-1)).toMatchObject({ content: 'value\n42' })
    expect(events.some(e => e.type === 'agent.compacted')).toBe(true)
    expect(events.some(e => e.type === 'agent.stream' && e.payload.type === 'reasoning')).toBe(true)
    expect(storage.listMessages('session')[1]).toMatchObject({ reasoning: 'inspect', toolCalls: [{ status: 'succeeded' }] })
    const runs = storage.listRuns({ status: 'succeeded' })
    expect(runs).toHaveLength(3)
    expect(runs.find(r => r.name === 'modeling')?.usage).toEqual({ inputTokens: 30, outputTokens: 15, reasoningTokens: 6 })
    expect(runs.every(r => r.durationMs! >= 0)).toBe(true)
    expect(JSON.stringify(runs)).not.toContain('never-persist')
  })

  it('blocks strict writes, validates card IDs, records rejection and resumes with an error result', async () => {
    simulate([write])
    const { agent, storage } = harness.ctx
    const pending = agent.run({ ...input, policy: 'strict' })
    await vi.waitFor(() => expect(cards).toHaveLength(1))
    const cardId = cards[0]!.id
    expect(storage.getSession('session')?.status).toBe('awaiting-approval')
    expect(storage.getApproval(cardId)?.status).toBe('pending')
    expect(() => agent.respond({ cardId: 'bad', approved: false })).toThrow()
    expect(() => agent.respond({ cardId, approved: true, kind: 'human-gate', optionId: 'yes' })).toThrow()
    agent.respond({ cardId, approved: false })
    await pending
    expect(storage.getApprovalResponse(cardId)?.approved).toBe(false)
    expect(storage.listToolCalls('session')[0]?.status).toBe('denied')
    expect(turns[1]!.at(-1)?.isError).toBe(true)
    expect(existsSync(join(workspace, 'results/table.csv'))).toBe(false)
  })

  it('approves paid services in balanced mode and passes the bound workspace', async () => {
    simulate([call('review_start', { prompt: 'review' }), call('vision_check_figure', { mode: 'data' })])
    const kit = mockKit()
    const { agent } = harness.ctx
    const result = agent.run(input)
    for (let i = 0; i < 2; i++) {
      await vi.waitFor(() => expect(cards).toHaveLength(i + 1))
      expect(cards[i]).toMatchObject({ kind: 'execution', reason: 'paid-service' })
      expect(kit).toHaveBeenCalledTimes(i)
      agent.respond({ cardId: cards[i]!.id, approved: true, kind: 'execution' })
    }
    await result
    expect(kit.mock.calls[0]![1]!.workspace).toEqual(new WorkspaceInspector(workspace).root)
    expect(harness.ctx.storage.listApprovals('session', 'approved')).toHaveLength(2)
  })

  it('always requires eight-group confirmation even in sprint and ignores model-supplied confirmation', async () => {
    const intake: ConfirmedIntake = {
      title: 'Confirmed', preset: 'cumcm', data_source: 'pasted', problem_scope: 'all', confirmed: true, use_defaults: true,
    }
    simulate([call('init_workspace', { intake: { ...intake, title: 'model proposal' }, allow_reinit: true }), write])
    const { agent } = harness.ctx
    const pending = agent.run({ ...input, policy: 'sprint' })
    await vi.waitFor(() => expect(cards[0]?.kind).toBe('intake'), { timeout: 25_000 })
    const card = cards[0]!
    if (card.kind !== 'intake') throw new Error('Expected intake')
    expect(card.checklist.groups).toHaveLength(8)
    expect(card.checklist.confirmed).toBe(false)
    expect(existsSync(join(workspace, '.mh/writing_spec.json'))).toBe(false)
    agent.respond({ cardId: card.id, approved: true, kind: 'intake', intake })
    await pending
    expect(cards).toHaveLength(1)
    expect(readFileSync(join(workspace, '.mh/writing_spec.json'), 'utf8')).toContain('Confirmed')
    expect(existsSync(join(workspace, 'results/table.csv'))).toBe(true)
  }, 40_000)

  it('uses the approved decision and variant instead of a model choice', async () => {
    const dir = join(workspace, 'figures/_variants/trend')
    mkdirSync(dir, { recursive: true })
    for (const file of ['1.png', '1.pdf', '2.jpg']) writeFileSync(join(dir, file), 'preview')
    writeFileSync(join(dir, 'meta.json'), JSON.stringify({ 1: { label: 'Lines' }, 2: { label: 'Bars' } }))
    simulate([call('record_modeling_decision', {
      action: 'propose', decision_id: 'design', options: ['first', 'second'], recommended: 'opt_1',
    }), call('figure_studio', { action: 'render' })])
    const kit = mockKit()
    const { agent } = harness.ctx
    const result = agent.run(input)
    await vi.waitFor(() => expect(cards[0]?.kind).toBe('human-gate'))
    agent.respond({ cardId: cards[0]!.id, approved: true, kind: 'human-gate', optionId: 'opt_2' })
    await vi.waitFor(() => expect(cards[1]?.kind).toBe('figure-selection'))
    expect(cards[1]).toMatchObject({ candidates: [{ id: '1', label: 'Lines' }, { id: '2', label: 'Bars' }] })
    agent.respond({ cardId: cards[1]!.id, approved: true, kind: 'figure-selection', optionId: '2' })
    await result
    expect(kit.mock.calls[0]![1]).toMatchObject({ action: 'choose', chosen_option: 'opt_2' })
    expect(kit.mock.calls[2]![1]).toMatchObject({ choice: '2', figure_name: 'trend' })
  })

  it('refuses escapes even after acknowledgement and rejects nested file arguments in sprint', async () => {
    simulate([call('write_file', { path: '../lost', content: 'no' })],
      [done], [call('figure_studio', { payload: { data: '../lost' } })])
    const kit = mockKit()
    const { agent } = harness.ctx
    const pending = agent.run(input)
    await vi.waitFor(() => expect(cards[0]).toMatchObject({ reason: 'outside-workspace' }))
    agent.respond({ cardId: cards[0]!.id, approved: true, kind: 'execution' })
    await pending
    await agent.run({ ...input, policy: 'sprint' })
    expect(cards).toHaveLength(1)
    expect(kit).not.toHaveBeenCalled()
    expect(existsSync(join(root, 'lost'))).toBe(false)
    expect(harness.ctx.storage.listRuns({ status: 'failed' })).toHaveLength(2)
  })

  it('aborts a waiting card on hot unload and leaves no running telemetry', async () => {
    simulate([write])
    const { agent, storage } = harness.ctx
    const pending = agent.run({ ...input, policy: 'strict' })
    const rejected = expect(pending).rejects.toMatchObject({ name: 'AbortError' })
    await vi.waitFor(() => expect(cards).toHaveLength(1))
    await harness.disablePlugin('plugin-agent-runtime')
    await rejected
    expect(storage.listApprovals('session')[0]?.status).toBe('cancelled')
    expect(storage.listRuns({ status: 'aborted' })).toHaveLength(2)
    expect(storage.getSession('session')?.status).toBe('aborted')
  })

  it('interrupts an actual in-flight SSE fetch on an external AbortSignal', async () => {
    const abort = new AbortController()
    const server = createServer((request, response) => {
      request.resume()
      response.writeHead(200, { 'Content-Type': 'text/event-stream' })
      response.write('data: {"choices":[{"delta":{"content":"started"}}]}\n\n')
    })
    server.listen(0, '127.0.0.1')
    await once(server, 'listening')
    const addr = server.address()
    if (!addr || typeof addr === 'string') throw new Error('No local server')
    harness.onEvent(event => {
      if (event.type === 'agent.stream' && event.payload.type === 'text') abort.abort()
    })
    vi.spyOn(harness.ctx.bridge, 'listTools').mockResolvedValue([])
    try {
      const config = { ...input.config, baseUrl: 'http://127.0.0.1:' + addr.port }
      await expect(harness.ctx.agent.run({ ...input, config, signal: abort.signal })).rejects.toThrow()
      expect(harness.ctx.storage.getSession('session')?.status).toBe('aborted')
    } finally {
      server.closeAllConnections()
      await new Promise<void>(resolve => server.close(() => resolve()))
    }
  })

  it('confines Python script paths and guards Python file operations beyond the project', async () => {
    writeFileSync(join(workspace, 'solve.py'), 'from pathlib import Path\nPath("safe").write_text("ok")\nPath("../lost").write_text("no")')
    simulate([call('run_python_script', { script: 'solve.py' })])
    await harness.ctx.agent.run(input)
    expect(readFileSync(join(workspace, 'safe'), 'utf8')).toBe('ok')
    expect(existsSync(join(root, 'lost'))).toBe(false)
    expect(harness.ctx.storage.listRuns({ source: 'python' })[0]?.error).toContain('Outside workspace')
  }, 25_000)

  it('stops the live Python process and persists both aborts', async () => {
    writeFileSync(join(workspace, 'wait.py'), 'import os,time\nopen("pid","w").write(str(os.getpid()))\ntime.sleep(60)')
    simulate([call('run_python_script', { script: 'wait.py' })])
    const { agent } = harness.ctx
    const failed = expect(agent.run(input)).rejects.toThrow()
    await vi.waitFor(() => expect(existsSync(join(workspace, 'pid'))).toBe(true), { timeout: 15_000 })
    const pid = Number(readFileSync(join(workspace, 'pid'), 'utf8'))
    agent.abort('session')
    await failed
    expect(() => process.kill(pid, 0)).toThrow()
    expect(harness.ctx.storage.listRuns({ status: 'aborted' })).toHaveLength(2)
  }, 30_000)

  it('inspects bounded previews, ledgers, state, variants and rejects links through the file tree', () => {
    const ws = new WorkspaceInspector(workspace)
    ws.writeText('.mh/progress.json', '{"stage":"figures"}')
    ws.writeText('EXPERIMENT_LEDGER.jsonl', '{"id":1}\n{"id":2}\n')
    ws.writeText('MODEL_RISK_PROBE.json', '{"score":7}')
    ws.writeText('PROGRESS.md', 'progress')
    ws.writeText('table.csv', 'x'.repeat(600000))
    expect(ws.inspect()).toMatchObject({ state: { 'progress.json': { stage: 'figures' } },
      progress: 'progress', ledger: [{ id: 1 }, { id: 2 }], risks: { score: 7 } })
    expect(ws.preview('table.csv')).toMatchObject({ kind: 'csv', truncated: true })
    expect(ws.tree().map(e => e.relativePath)).toContain('.mh/progress.json')
    symlinkSync(root, join(workspace, 'escape'), 'junction')
    linkSync(join(workspace, 'PROGRESS.md'), join(root, 'outside'))
    for (const path of ['..\\escape', '../escape', 'escape/file', 'PROGRESS.md', '.git/config', 'file:stream']) {
      expect(() => ws.writeText(path, 'bad', 'replace')).toThrow(/outside workspace/)
    }
  })

  it('extracts real DOCX, XLSX, PDF text and bounded CSV or image attachments', async () => {
    const ctx = harness.ctx
    const python = await ctx.python.resolve()
    const result = await runProcess(python, ['-I', '-B', '-c', [
      'import fitz,openpyxl,docx',
      'd=fitz.open(); d.new_page().insert_text((32,32),"proof"); d.save("test.pdf")',
      'w=openpyxl.Workbook(); w.active.append(["sales",3]); w.save("test.xlsx")',
      'p=docx.Document(); p.add_paragraph("paragraph"); p.save("test.docx")',
    ].join('\n')], { cwd: workspace })
    expect(result.code, result.stderr).toBe(0)
    writeFileSync(join(workspace, 'test.csv'), 'x,y\n1,2')
    writeFileSync(join(workspace, 'test.png'), Buffer.from([1, 2]))
    const ws = new WorkspaceInspector(workspace)
    for (const [ext, expected] of Object.entries({ csv: 'x,y', docx: 'paragraph', xlsx: 'sales', pdf: 'proof', png: 'AQI=' })) {
      const name = 'test.' + ext
      const file: Attachment = { id: ext, relativePath: name, name, mimeType: ext === 'png' ? 'image/png' : 'application/octet-stream', size: 1 }
      const preview = await extractAttachment(ctx, ws, file, new AbortController().signal)
      expect(preview.text ?? preview.data).toContain(expected)
    }
  }, 40_000)
})
