import { mkdirSync, mkdtempSync, readdirSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, delimiter, dirname, join } from 'node:path'
import { Context } from 'cordis'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { installLifecycle } from '../plugin'
import { cliBridgePlugin } from '../plugins/cli-bridge'
import { storagePlugin } from '../plugins/storage'
import { runProcess } from '../process'

const fixture = `
const {readFileSync} = require('node:fs')
const args = process.argv.slice(2)
if (args[0] === '--version') {
  console.log('fixture 1.0')
} else {
  const prompt = readFileSync(0, 'utf8')
  const config = args.findIndex(arg => ['--patch', '--mcp-config'].includes(arg))
  console.error('diagnostics')
  console.log(JSON.stringify({
    cwd: process.cwd(), workspace: process.env.MODUS_WORKSPACE, args, prompt,
    ...(config >= 0 && { config: JSON.parse(readFileSync(args[config+1], 'utf8')) }),
  }))
  if (prompt.includes('bad exit')) process.exitCode = 2
  if (prompt.includes('wait here')) setTimeout(() => {}, 60_000)
}
`
const publish = vi.fn()
let root: string
let workspace: string
let ctx: Context

beforeEach(async () => {
  root = mkdtempSync(join(tmpdir(), 'modus-cli-'))
  workspace = join(root, 'local project')
  const bin = join(root, 'cli wrappers')
  mkdirSync(workspace)
  mkdirSync(bin)
  const windows = process.platform === 'win32'
  const script = join(bin, 'fixture.cjs')
  writeFileSync(script, fixture)
  for (const name of ['codex', 'claude', 'dsh']) {
    const wrapper = windows ? `@echo off\r\n"${process.execPath}" "${script}" %*\r\n`
      : `#!/bin/sh\nexec "${process.execPath}" "${script}" "$@"\n`
    writeFileSync(join(bin, name + (windows ? '.cmd' : '')), wrapper, { mode: 0o700 })
  }
  vi.stubEnv('PATH', bin + delimiter + process.env.PATH)
  ctx = new Context()
  installLifecycle(ctx)
  ctx.provide('options', { dataDir: root, kitDir: root, configPath: join(root, 'config.toml') })
  ctx.provide('publish', publish)
  await ctx.plugin(storagePlugin)
  await ctx.plugin(cliBridgePlugin)
})

afterEach(async () => {
  await ctx.fiber.dispose()
  vi.unstubAllEnvs()
  publish.mockClear()
  if (dirname(root) === tmpdir() && basename(root).startsWith('modus-cli-')) {
    rmSync(root, { recursive: true, force: true, maxRetries: 3 })
  }
})

it('detects local CLI wrappers, sends literal prompts over stdin and records workspace runs', async () => {
  const installed = await ctx.cli.detect()
  expect(installed.map(item => item.agent)).toEqual(['codex', 'claude-code', 'dsh'])
  expect(installed.every(item => item.version === 'fixture 1.0')).toBe(true)
  const prompt = '输入数据 %PATH% ^ ! " & echo unsafe < >\n完成回归分析'
  const mcp = { command: 'python', args: ['bin/mcp_entry.py'] }
  for (const { agent } of installed) {
    const onStdout = vi.fn()
    const result = await ctx.cli.run(agent, prompt, {
      workspace, runId: agent, model: 'selected-model', sessionId: 'session', workspaceId: 'project', onStdout, mcp,
    })
    expect(result.code, result.stderr).toBe(0)
    const received = JSON.parse(result.stdout)
    expect(received.workspace).toBe(realpathSync(workspace))
    expect(realpathSync(received.cwd)).toBe(realpathSync(workspace))
    expect(received.prompt).toContain(prompt)
    if (agent === 'claude-code') expect(received.config.mcpServers['modus-mcp']).toEqual(mcp)
    if (agent === 'dsh') expect(received.config[0].config.model).toBe('selected-model')
    if (agent === 'codex') expect(received.args).toContain("mcp_servers.modus-mcp.command='python'")
    expect(onStdout).toHaveBeenCalled()
    expect(publish).toHaveBeenCalledWith('cli.output', expect.objectContaining({
      runId: agent, stream: 'stderr', delta: expect.stringContaining('diagnostics'),
    }))
    expect(ctx.storage.getRun(agent)).toMatchObject({
      source: 'cli', workspaceId: 'project', sessionId: 'session', status: 'succeeded',
      durationMs: expect.any(Number), output: { code: 0 },
    })
  }
  expect(readdirSync(workspace)).toEqual([])
  expect(readdirSync(root).filter(path => path.startsWith('cli-'))).toEqual([])
}, 20_000)

it('records non-zero and cancelled CLI calls with partial output', async () => {
  const failed = await ctx.cli.run('codex', 'bad exit', { workspace, runId: 'failed' })
  expect(failed.code).toBe(2)
  expect(ctx.storage.getRun('failed')?.status).toBe('failed')
  const running = ctx.cli.run('codex', 'wait here', {
    workspace, runId: 'cancelled', onStdout: () => ctx.cli.abort('cancelled'),
  })
  await expect(running).rejects.toHaveProperty('name', 'AbortError')
  expect(ctx.storage.getRun('cancelled')).toMatchObject({
    status: 'aborted', output: { stdout: expect.stringContaining('wait here') },
  })
}, 15_000)

it('rejects process timeouts, launch failures, pre-aborted signals and oversized output', async () => {
  const controller = new AbortController()
  controller.abort()
  await expect(runProcess(process.execPath, [], { signal: controller.signal })).rejects.toHaveProperty('name', 'AbortError')
  await expect(runProcess(join(root, 'nonexistent'), [])).rejects.toHaveProperty('code', 'ENOENT')
  await expect(runProcess(process.execPath, ['-e', 'setTimeout(()=>{}, 5000)'], { timeoutMs: 100 }))
    .rejects.toHaveProperty('name', 'TimeoutError')
  await expect(runProcess(process.execPath, ['-e', 'console.log("large")'], { maxBytes: 2 }))
    .rejects.toThrow('output limit')
}, 15_000)
