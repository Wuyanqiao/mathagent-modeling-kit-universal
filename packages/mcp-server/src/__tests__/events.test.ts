import { execFile } from 'node:child_process'
import {
  appendFileSync, existsSync, linkSync, mkdtempSync, readFileSync, rmSync, statSync, utimesSync, writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { promisify } from 'node:util'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createHarnessContext, storagePlugin, type HarnessContext, type HarnessEvent } from '@modus/harness-core'
import type { McpBridgeEvent } from '@modus/shared'
import { appendMcpEvent, McpEventWatcher } from '../events'

const startedAt = '2026-01-01T00:00:00.000Z'
const finishedAt = '2026-01-01T00:00:03.125Z'
const client = { name: 'test-client', version: '1.0' }
const start: McpBridgeEvent = {
  id: 'open', runId: 'R', timestamp: startedAt, transport: 'stdio', type: 'start',
  tool: 'report_progress', data: { client },
}
let dir: string
let file: string
let ctx: HarnessContext
let watcher: McpEventWatcher
let published: HarnessEvent[]

beforeEach(async () => {
  dir = mkdtempSync(join(tmpdir(), 'modus-mcp-events-'))
  ctx = createHarnessContext({ dataDir: join(dir, 'state'), configPath: join(dir, 'config.toml'), kitDir: join(dir, 'kit') })
  file = join(ctx.options.dataDir, 'mcp-events.jsonl')
  await ctx.plugin(storagePlugin)
  published = []
  ctx.on('harness.event', event => { published.push(event) })
  watcher = new McpEventWatcher(ctx)
})

afterEach(async () => {
  vi.restoreAllMocks()
  await watcher.dispose()
  await ctx.fiber.dispose()
  if (dirname(dir) === tmpdir() && basename(dir).startsWith('modus-mcp-events-')) {
    rmSync(dir, { recursive: true, force: true })
  }
})

function eventIds() {
  return published.filter(event => event.type === 'mcp.event').map(event => event.payload.id)
}

it('imports offline runs, resumes after restart and never reopens completed runs', async () => {
  const { dataDir } = ctx.options
  const workspace = join(dir, '竞赛')
  ctx.storage.saveWorkspace({
    id: 'W', path: workspace, name: 'Test', pinned: false, createdAt: startedAt, lastOpenedAt: startedAt,
  })
  await appendMcpEvent(dataDir, { ...start, workspace })
  await appendMcpEvent(dataDir, { ...start, id: 'progress', type: 'progress', data: { summary: 'Working' } })
  await appendMcpEvent(dataDir, { ...start, id: 'files', type: 'workspace-changed', runId: 'other' })
  await appendMcpEvent(dataDir, start)
  await watcher.start()
  expect(eventIds()).toEqual(['open', 'progress', 'files'])
  expect(ctx.storage.listRuns()).toMatchObject([{
    id: 'R', status: 'running', name: start.tool, source: 'mcp', workspaceId: 'W',
    startedAt, input: { client, workspace, transport: 'stdio' }, output: 'Working',
  }])
  await watcher.dispose()
  published.length = 0
  await appendMcpEvent(dataDir, {
    ...start, type: 'complete', id: 'end', timestamp: finishedAt, data: { summary: 'Done' },
  })
  await appendMcpEvent(dataDir, { ...start, id: 'late' })
  watcher = new McpEventWatcher(ctx)
  await watcher.start()
  expect(eventIds()).toEqual(['end', 'late'])
  expect(published.filter(event => event.type === 'runs.changed')).toHaveLength(1)
  expect(ctx.storage.listRuns()).toMatchObject([{
    id: 'R', status: 'succeeded', workspaceId: 'W', input: { client, workspace },
    startedAt, finishedAt, durationMs: 3125, output: 'Done',
  }])
})

it('follows partial UTF-8 lines, skips malformed records, handles replacement and stops on dispose', async () => {
  const line = Buffer.from(JSON.stringify({ ...start, data: { summary: '建模' } }) + '\n')
  const split = line.indexOf('建') + 1
  writeFileSync(file, 'invalid\nnull\n{}\n' + JSON.stringify({ ...start, type: 'alien' }) + '\n')
  appendFileSync(file, line.subarray(0, split))
  await watcher.start()
  expect(published).toEqual([])
  appendFileSync(file, line.subarray(split))
  await vi.waitFor(() => expect(ctx.storage.getRun('R')?.output).toBe('建模'), { timeout: 3000 })
  writeFileSync(file, JSON.stringify({ ...start, id: 'e', type: 'error', data: { error: 'Failed' } }) + '\n')
  await vi.waitFor(() => expect(ctx.storage.getRun('R')).toMatchObject({ status: 'failed', error: 'Failed' }), { timeout: 3000 })
  await watcher.dispose()
  await appendMcpEvent(ctx.options.dataDir, { ...start, runId: 'new', id: 'new' })
  expect(eventIds()).toEqual(['open', 'e'])
})

it('handles orphan completions, avoids overwriting unrelated runs and filters credentials on both boundaries', async () => {
  const { dataDir } = ctx.options
  ctx.storage.saveRun({ id: 'other', source: 'agent', name: 'existing', startedAt, status: 'running' })
  writeFileSync(file, JSON.stringify({
    ...start, id: 'collision', runId: 'other', data: { arguments: { key: 'PRIVATE' }, summary: 'api_key=PRIVATE' },
  }) + '\n{"broken":')
  await appendMcpEvent(dataDir, {
    ...start, type: 'error', timestamp: finishedAt, transport: 'http',
    data: {
      startedAt, durationMs: 123, cancelled: true, error: 'Bearer PRIVATE', token: 'PRIVATE',
      client: { ...client, apiKey: 'PRIVATE' }, arguments: { raw: 'PRIVATE' },
    },
  })
  expect(readFileSync(file, 'utf8').split('\n').at(-2)).not.toContain('PRIVATE')
  await watcher.start()
  expect(eventIds()).toEqual(['collision', 'open'])
  expect(ctx.storage.getRun('other')).toMatchObject({ source: 'agent', name: 'existing' })
  expect(ctx.storage.getRun('R')).toMatchObject({
    status: 'aborted', error: '[redacted]', startedAt, finishedAt, durationMs: 123, input: { client, transport: 'http' },
  })
  expect(JSON.stringify(published)).not.toContain('PRIVATE')
})

it('rotates under concurrent process writers and replays the retained files in order', async () => {
  const { dataDir } = ctx.options
  writeFileSync(file, 'x'.repeat(1024 * 1024 - 4096) + '\n')
  writeFileSync(file + '.lock', '')
  utimesSync(file + '.lock', 1, 1)
  await appendMcpEvent(dataDir, start)
  const url = new URL('../events.ts', import.meta.url).href
  const worker = [
    'import { appendMcpEvent } from ' + JSON.stringify(url),
    'const start = ' + JSON.stringify(start),
    'for (let i = 0; i < 30; i++) {',
    '  const id = process.argv[2] + "-" + i',
    '  await appendMcpEvent(process.argv[1], { ...start, id, runId: id, type: "complete" })',
    '}',
  ].join('\n')
  await Promise.all(['a', 'b', 'c'].map(name => promisify(execFile)(process.execPath, [
    '--experimental-strip-types', '--input-type=module', '-e', worker, dataDir, name,
  ])))
  expect(statSync(file + '.1').size).toBeLessThanOrEqual(1024 * 1024)
  expect(statSync(file).size).toBeLessThanOrEqual(1024 * 1024)
  await watcher.start()
  expect(eventIds()[0]).toBe('open')
  expect(new Set(eventIds()).size).toBe(91)
  expect(ctx.storage.listRuns({ source: 'mcp', status: 'succeeded' })).toHaveLength(90)
}, 15_000)

it('refuses to append to or follow a shared file', async () => {
  const outside = join(dir, 'unrelated')
  const content = JSON.stringify(start) + '\n'
  writeFileSync(outside, content)
  linkSync(outside, file)
  await expect(appendMcpEvent(ctx.options.dataDir, start)).rejects.toThrow('private MCP event file')
  await watcher.start()
  expect(published).toEqual([])
  expect(readFileSync(outside, 'utf8')).toBe(content)
})

it('recovers a recent lock left by a dead writer and respects a live writer', async () => {
  const lock = file + '.lock'
  const { stdout } = await promisify(execFile)(process.execPath, ['-p', 'process.pid'])
  writeFileSync(lock, stdout.trim())
  await appendMcpEvent(ctx.options.dataDir, start)
  expect(existsSync(lock)).toBe(false)
  writeFileSync(lock, String(process.pid))
  utimesSync(lock, 1, 1)
  const writing = appendMcpEvent(ctx.options.dataDir, { ...start, id: 'done', type: 'complete' })
  await new Promise(resolve => setTimeout(resolve, 60))
  expect(existsSync(lock)).toBe(true)
  rmSync(lock)
  await writing
  expect(readFileSync(file, 'utf8').trim().split('\n')).toHaveLength(2)
})

it('retains a bounded tail of oversized logs and retries a failed database write', async () => {
  const { dataDir } = ctx.options
  writeFileSync(file, 'x'.repeat(1024 * 1024 + 4096) + '\n' + JSON.stringify(start) + '\n')
  await appendMcpEvent(dataDir, { ...start, id: 'closed', type: 'complete', timestamp: finishedAt })
  expect(readFileSync(file + '.1', 'utf8')).toBe(JSON.stringify(start) + '\n')
  vi.spyOn(ctx.storage, 'saveRun').mockImplementationOnce(() => { throw new Error('Busy') })
  await watcher.start()
  expect(eventIds()).toEqual([])
  await appendMcpEvent(dataDir, { ...start, id: 'notify', type: 'workspace-changed' })
  await vi.waitFor(() => expect(eventIds()).toEqual(['open', 'closed', 'notify']), { timeout: 3000 })
  expect(ctx.storage.getRun('R')?.status).toBe('succeeded')
})
