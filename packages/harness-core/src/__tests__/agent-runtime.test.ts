import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { once } from 'node:events'
import { createServer } from 'node:http'
import {
  existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import {
  KIT_TOOLS, inferDefaultModelProfile, type ApprovalCard, type Attachment, type ConfirmedIntake,
  type JsonObject, type McpToolResult, type ModelProfile,
} from '@modus/shared'
import {
  MemorySecretStore, ModusHarness, WorkspaceInspector, extractAttachment,
  type AgentRequest, type HarnessEvent, type LlmMessage, type LlmStreamEvent,
} from '../index'
import { runProcess } from '../process'
import { contextWindow } from '../agent/context'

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
    expect(vi.mocked(providers.stream).mock.calls[0]?.[0]).toMatchObject({
      model: 'demo', apiKey: 'private-test-key', profile: inferDefaultModelProfile('openai-compatible', 'demo'),
    })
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

  it('applies the saved profile to each tool round and isolates one-message thinking from the session', async () => {
    simulate([call('list_files', {})], [done], [done])
    const { storage, agent, providers } = harness.ctx
    const profile: ModelProfile = {
      id: 'demo', displayName: 'Custom', contextWindow: 98304, maxOutputTokens: 12345, inputTypes: ['text'],
      reasoning: { enabled: true, defaultLevel: 'deep', tiers: [{ level: 'deep', apiValue: '8192' }] },
    }
    const provider = {
      id: 'relay', name: 'Test', enabled: true, baseUrl: 'http://localhost/v1',
      provider: 'openai-compatible' as const, models: ['legacy'], modelProfiles: [profile],
    }
    storage.saveProvider(provider, { action: 'set', value: 'private-test-key' })
    const model = { kind: 'llm' as const, providerId: 'relay', model: 'demo', thinking: { enabled: true, level: 'deep' } }
    const task = { workspace, text: 'inspect data', sessionId: 'selected', model }
    await agent.send({ ...task, thinking: { enabled: false } })
    const calls = vi.mocked(providers.stream).mock.calls
    expect(calls).toHaveLength(2)
    for (const [config] of calls) {
      expect(config).toMatchObject({ profile, model: profile.id, thinking: { enabled: false }, apiKey: 'private-test-key' })
    }
    expect(storage.getSession(task.sessionId)?.model).toEqual(model)
    expect(storage.listRuns().find(r => r.name === 'modeling')?.model).toEqual({ ...model, thinking: { enabled: false } })
    await agent.send({ ...task, model: storage.getSession(task.sessionId)!.model })
    expect(calls[2]![0].thinking).toEqual(model.thinking)
    expect(JSON.stringify(events)).not.toContain('private-test-key')
    expect(() => agent.send({ ...task, model: { ...model, model: 'unknown' } })).toThrow('unavailable')
    storage.saveProvider({ ...provider, enabled: false })
    expect(() => agent.send(task)).toThrow('unavailable')
  })

  it('uses the active model window after a model switch and preserves the current prompt', async () => {
    simulate([done], [done], [done])
    const { storage, agent } = harness.ctx
    const profile = inferDefaultModelProfile('openai', 'wide')
    storage.saveProvider({
      id: 'custom', name: 'Demo', enabled: true, baseUrl: 'http://localhost/v1', provider: 'openai',
      models: ['wide', 'narrow'], modelProfiles: [profile, { ...profile, id: 'narrow', contextWindow: 8192 }],
    })
    const task = {
      workspace, sessionId: 'context', text: 'current',
      model: { kind: 'llm' as const, providerId: 'custom', model: 'wide' },
    }
    const text = '分析'.repeat(6000)
    await agent.send({ ...task, text })
    await agent.send(task)
    expect(turns[1]).toContainEqual({ role: 'user', content: text })
    expect(events.some(e => e.type === 'agent.compacted')).toBe(false)
    await agent.send({ ...task, model: { ...task.model, model: 'narrow' } })
    expect(events.some(e => e.type === 'agent.compacted')).toBe(true)
    expect(turns[2]).not.toContainEqual({ role: 'user', content: text })
    expect(turns[2]?.at(-1)).toMatchObject({ role: 'user', content: task.text })
    expect(storage.listMessages(task.sessionId)[0]?.content).toEqual(text)
  })

  it('counts tool definitions against 75% and removes a whole tool exchange including previews', () => {
    const request: LlmMessage = { role: 'user', content: 'current' }
    const messages: LlmMessage[] = [
      { role: 'system', content: 'instructions' }, request,
      { role: 'assistant', content: 'previous', toolCalls: [{ id: 'first', name: 'inspect_visual', arguments: {} }] },
      { role: 'tool', toolCallId: 'first', content: 'result' },
      { role: 'user', content: 'Tool previews' },
      { role: 'assistant', content: 'latest', toolCalls: [{ id: 'last', name: 'read_file', arguments: {} }] },
      { role: 'tool', toolCallId: 'last', content: 'result' },
    ]
    const cost = messages.reduce((sum, m) => sum + Math.ceil(Buffer.byteLength(JSON.stringify(m)) / 3), 0)
    expect(contextWindow(messages, 1000, 1, 750 - cost).removed).toBe(0)
    const compact = contextWindow(messages, 1000, 1, 751 - cost)
    expect(compact.removed).toBe(3)
    expect(compact.messages.slice(1)).toEqual([request, ...messages.slice(-2)])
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

  it('requires confirmation for an uninitialized sprint and ignores model-supplied confirmation', async () => {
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

  it('reuses confirmed intake through a sprint, finalizes decisions and promotes real Python output without cards', async () => {
    const { agent, bridge, storage } = harness.ctx
    const intake: ConfirmedIntake = {
      title: 'User project', preset: 'cumcm', data_source: 'pasted', problem_scope: 'all', confirmed: true,
      use_defaults: true, variant_targets: ['trend'], figure_variants: 2,
    }
    const init = await bridge.init(workspace, intake)
    expect(init.isError, JSON.stringify(init.content)).toBe(false)
    const spec = readFileSync(join(workspace, '.mh/writing_spec.json'), 'utf8')
    const callTool = bridge.callTool.bind(bridge)
    const kit = vi.spyOn(bridge, 'callTool').mockImplementation(async (name, args, options) => {
      if (['compile_paper', 'run_quality_gate', 'figure_studio'].includes(name)) {
        return { content: [{ type: 'text', text: 'ok' }] }
      }
      return callTool(name, args, options)
    })
    const script = [
      'from pathlib import Path',
      'from PIL import Image, ImageDraw',
      'import json',
      'data = [2, 3, 5]',
      'print(sum(data))',
      'folder = Path("figures/_variants/trend")',
      'folder.mkdir(parents=True, exist_ok=True)',
      'labels = {1: {"label": "Lines"}, 2: {"label": "Bars"}}',
      'for idx in labels:',
      '    im = Image.new("RGB", (120, 100), "white")',
      '    draw = ImageDraw.Draw(im)',
      '    points = [(20+i*40, 95-y*15) for i,y in enumerate(data)]',
      '    if idx == 1: draw.line(points, fill="blue", width=2)',
      '    else:',
      '        for x,y in points: draw.rectangle((x-5,y,x+5,95),fill="blue")',
      '    im.save(folder / f"{idx}.png")',
      '(folder / "meta.json").write_text(json.dumps(labels))',
    ].join('\n')
    simulate(
      [call('init_workspace', { intake: { ...intake, title: 'Model overwrite' }, allow_reinit: true }),
        call('read_file', { path: '.mh/writing_spec.json' })],
      [call('record_modeling_decision', {
        action: 'propose', decision_id: 'choice', actor: 'user', options: ['mean', 'sum'], recommended: 'opt_2',
        rationale: 'Additive values',
      })],
      [call('write_file', { path: 'code/solve.py', content: script }), call('run_python_script', { script: 'code/solve.py' })],
      [call('figure_studio', { action: 'render' }), call('select_figure_variant', { figure_name: 'trend', choice: '2' })],
      [call('write_file', { path: 'paper/main.tex', content: 'Total 10', mode: 'replace' })],
      [call('compile_paper', { engine: 'xelatex', async_mode: true }), call('run_quality_gate', { stage: 'all' })],
    )
    await agent.run({ ...input, policy: 'sprint' })
    expect(cards).toHaveLength(0)
    expect(events.some(e => e.type === 'agent.session' && e.payload.status === 'awaiting-approval')).toBe(false)
    expect(storage.getSession('session')).toMatchObject({ policy: 'sprint', status: 'completed' })
    expect(storage.listRuns({ status: 'failed' }).map(r => [r.name, r.error])).toEqual([])
    expect(turns[0]![0]!.content).toContain('Sprint mode')
    expect(turns[0]![0]!.content).toContain('intake is confirmed')
    expect(kit.mock.calls.map(([name]) => name)).not.toContain('init_workspace')
    expect(readFileSync(join(workspace, '.mh/writing_spec.json'), 'utf8')).toEqual(spec)
    const ws = new WorkspaceInspector(workspace)
    const { state } = ws.inspect()
    expect(state['decisions.json']).toMatchObject({
      decisions: [{ id: 'choice', status: 'decided', chosen: 'opt_2', actor: 'agent', rationale: 'Additive values' }],
    })
    expect(kit.mock.calls.filter(([name]) => name === 'select_figure_variant').map(([, args]) => args?.choice))
      .toEqual(['2'])
    expect(state['figure_variants.json']).toMatchObject({ selections: { trend: { choice: 2 } } })
    expect(readFileSync(join(workspace, 'figures/trend.png'))).toEqual(readFileSync(join(workspace, 'figures/_variants/trend/2.png')))
    expect(readFileSync(join(workspace, 'paper/main.tex'), 'utf8')).toBe('Total 10')
    expect(kit.mock.calls.find(([name]) => name === 'compile_paper')?.[1]).toMatchObject({ async_mode: false, workspace: ws.root })
    expect(kit.mock.calls.find(([name]) => name === 'run_quality_gate')?.[1]).toMatchObject({ stage: 'all', workspace: ws.root })
  }, 45_000)

  it('promotes only complete authorized sets left unselected at a sprint quality gate', async () => {
    const ws = new WorkspaceInspector(workspace)
    ws.writeText('.mh/writing_spec.json', JSON.stringify({
      intake: { confirmed: true, figures: { trend: { variants: 2 }, missing: { variants: 3 }, ready: { variants: 2 } } },
    }))
    ws.writeText('.mh/figure_variants.json', JSON.stringify({ selections: { ready: { choice: 2 } } }))
    for (const fig of ['trend', 'missing', 'ready', 'unplanned']) {
      for (const index of [1, 2]) ws.writeText('figures/_variants/' + fig + '/' + index + '.svg', '<svg/>')
    }
    simulate([call('figure_studio', { action: 'render' })], [call('run_quality_gate', { stage: 'figures' })])
    const kit = mockKit()
    await harness.ctx.agent.run({ ...input, policy: 'sprint' })
    expect(cards).toHaveLength(0)
    expect(kit.mock.calls.map(([name]) => name)).toEqual(['figure_studio', 'select_figure_variant', 'run_quality_gate'])
    expect(kit.mock.calls[1]![1]).toMatchObject({ workspace: ws.root, figure_name: 'trend', choice: '1' })
  })

  it('rejects nested and implicit escape paths after wizard confirmation without approving or invoking them', async () => {
    const ws = new WorkspaceInspector(workspace)
    ws.writeText('.mh/writing_spec.json', '{"intake":{"confirmed":true}}')
    mkdirSync(join(workspace, 'paper'))
    const outside = join(root, 'outside')
    writeFileSync(outside, 'unchanged')
    linkSync(outside, join(workspace, 'paper/main.pdf'))
    linkSync(outside, join(workspace, '.mh/decisions.json.part'))
    const attempts = [
      call('init_workspace', { intake: { confirmed: true, data_source: '../outside' } }),
      call('write_file', { path: '../outside', mode: 'replace', content: 'changed' }),
      call('run_python_script', { script: 'solver.py', args: ['--input=../outside'] }),
      call('figure_studio', { payload: { data: 'results/../../outside' } }),
      call('select_figure_variant', { figure_name: 'trend/../../outside', choice: '1' }),
      call('record_modeling_decision', { action: 'choose', decision_id: 'test', chosen: 'a' }),
      call('manage_experiments', { action: 'log', artifacts: ['data/../../outside'] }),
      call('compile_paper', {}),
      call('run_quality_gate', { workspace: root, stage: 'all' }),
    ]
    simulate(attempts)
    const kit = mockKit()
    await harness.ctx.agent.run({ ...input, policy: 'sprint' })
    expect(kit).not.toHaveBeenCalled()
    expect(cards).toHaveLength(0)
    const failed = harness.ctx.storage.listRuns({ status: 'failed' })
    expect(failed).toHaveLength(attempts.length)
    expect(failed.every(run => run.error?.includes('outside workspace'))).toBe(true)
    expect(readFileSync(outside, 'utf8')).toEqual('unchanged')
  })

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

  it('sends only enabled binary formats and extracts text from the other attachments and tool responses', async () => {
    const { agent, bridge, python } = harness.ctx
    const result = await runProcess(await python.resolve(), ['-I', '-B', '-c', [
      'from PIL import Image, PngImagePlugin',
      'import fitz',
      'info=PngImagePlugin.PngInfo()',
      'info.add_text("Description", "slope is 4")',
      'Image.new("RGB",(20,12),"white").save("plot.png",pnginfo=info)',
      'doc=fitz.open(); doc.new_page().insert_text((32,32),"proof"); doc.save("proof.pdf")',
    ].join('\n')], { cwd: workspace })
    expect(result.code, result.stderr).toBe(0)
    const attachments = ['plot.png', 'proof.pdf'].map(name => ({
      id: name, name, relativePath: name, size: 1, mimeType: 'application/octet-stream',
    }))
    const inspect = call('inspect_visual', {})
    simulate([inspect], [done], [inspect], [done], [inspect], [done])
    vi.spyOn(bridge, 'callTool').mockResolvedValue({
      content: [{ type: 'text', text: 'summary' }, { type: 'image', mimeType: 'image/png', data: 'AQI=' }],
    })
    const profile = inferDefaultModelProfile('openai', input.config.model)
    const run = (inputTypes: ModelProfile['inputTypes'], provider = input.config.provider) => agent.run({
      ...input, attachments, config: { ...input.config, provider, profile: { ...profile, inputTypes } },
    })
    await run(['text', 'pdf'])
    const first = turns[0]!.at(-1)!.attachments!
    expect(first[0]?.text).toContain('slope is 4')
    expect(first[0]?.data).toBeUndefined()
    expect(first[1]?.data).toEqual(readFileSync(join(workspace, 'proof.pdf')).toString('base64'))
    expect(turns[1]?.at(-1)).toMatchObject({ role: 'tool', content: expect.stringContaining('summary') })
    expect(JSON.stringify(turns[1])).not.toContain('AQI=')

    await run(['text', 'image'])
    const second = turns[2]!.at(-1)!.attachments!
    expect(second[0]?.data).toEqual(readFileSync(join(workspace, 'plot.png')).toString('base64'))
    expect(second[1]?.text).toContain('proof')
    expect(second[1]?.data).toBeUndefined()
    expect(turns[3]?.at(-1)).toMatchObject({ role: 'user', attachments: [{ mimeType: 'image/png', data: 'AQI=' }] })

    await run(['text', 'pdf'], 'ollama')
    const local = turns[4]!.at(-1)!.attachments!
    expect(local.every(a => !a.data && !a.bytes)).toBe(true)
    expect(local[0]?.text).toContain('slope is 4')
    expect(local[1]?.text).toContain('proof')
  }, 45_000)

  it('guards attachment paths before either text extraction or binary reads', async () => {
    const ws = new WorkspaceInspector(workspace)
    writeFileSync(join(root, 'outside.png'), 'secret')
    symlinkSync(root, join(workspace, 'escape'), 'junction')
    const file = { id: 'p', relativePath: 'escape/outside.png', name: 'p.png', size: 6, mimeType: 'image/png' }
    const resolve = vi.spyOn(harness.ctx.python, 'resolve')
    const signal = new AbortController().signal
    await expect(extractAttachment(harness.ctx, ws, file, signal, ['text'])).rejects.toThrow('outside workspace')
    await expect(extractAttachment(harness.ctx, ws, file, signal, ['text', 'image'])).rejects.toThrow('outside workspace')
    expect(resolve).not.toHaveBeenCalled()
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
