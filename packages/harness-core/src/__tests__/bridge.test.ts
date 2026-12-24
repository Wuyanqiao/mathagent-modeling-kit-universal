import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Context } from 'cordis'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { INTAKE_GROUPS, KIT_TOOLS, LOCALES, intakeAnswerLabel, intakeChoiceLabel, type ConfirmedIntake } from '@modus/shared'
import { installLifecycle } from '../plugin'
import { mathagentBridgePlugin } from '../plugins/mathagent-bridge'
import { mirrorUrl, pythonRuntimePlugin } from '../plugins/python-runtime'
import { storagePlugin } from '../plugins/storage'
import * as subprocess from '../process'

const kitDir = fileURLToPath(new URL('../../../mathagent-kit/', import.meta.url))
const intake: ConfirmedIntake = {
  preset: 'cumcm', title: '光伏储能优化调度', problem_scope: 'all', data_source: 'pasted',
  use_defaults: true, confirmed: true,
}
let ctx: Context
let root: string
let workspace: string
const publish = vi.fn()

beforeEach(async () => {
  root = mkdtempSync(join(tmpdir(), 'modus-kit-'))
  workspace = join(root, '竞赛 A')
  const dataDir = join(root, 'local')
  const configPath = join(root, 'config.toml')
  ctx = new Context()
  installLifecycle(ctx)
  ctx.provide('options', {
    dataDir, kitDir, configPath, ...(process.env.MODUS_PYTHON && { pythonPath: process.env.MODUS_PYTHON }),
  })
  ctx.provide('publish', publish)
  await ctx.plugin(storagePlugin)
  await ctx.plugin(pythonRuntimePlugin)
  await ctx.plugin(mathagentBridgePlugin)
})

afterEach(async () => {
  await ctx.fiber.dispose()
  vi.restoreAllMocks()
  publish.mockClear()
  if (dirname(root) === tmpdir() && basename(root).startsWith('modus-kit-')) {
    rmSync(root, { recursive: true, force: true, maxRetries: 3 })
  }
})

describe('live embedded MathAgent kit', () => {
  it('requests full notes and labels and translates every choice in all 89 questions', async () => {
    const call = vi.spyOn(ctx.bridge, 'callTool')
    const { questions } = await ctx.bridge.checklist(intake)
    expect(call).toHaveBeenCalledWith('get_startup_checklist', { answers: intake, full: true }, undefined)
    expect(new Set(questions.map(q => q.key)).size).toBe(89)
    expect(questions.find(q => q.key === 'preset')?.notes).toBeTruthy()
    let count = 0
    for (const q of questions) {
      expect(q.choice_labels).toBeDefined()
      const choices = new Set([...(q.choices ?? []).map(String), ...Object.keys(q.choice_labels!)])
      for (const value of choices) {
        count++
        for (const locale of LOCALES) {
          const label = intakeChoiceLabel(locale, q.key, value)
          const key = [locale, q.key, value].join(' ')
          expect(label.trim(), key).not.toBe('')
          expect(label, key).not.toMatch(/_/)
          expect(label, key).not.toBe(value)
          expect(label, key).toMatch(locale === 'zh-CN' ? /[\u4e00-\u9fff]/ : /^[^\u4e00-\u9fff]+$/)
          expect(intakeChoiceLabel(locale, q.key, value, q.choice_labels), key).toBe(label)
          expect(intakeAnswerLabel(locale, q, q.type === 'string_list' ? [value] : value), key).toBe(label)
        }
      }
    }
    expect(count).toBe(318)
  }, 35_000)

  it('discovers the real 38 schemas, validates intake, browses assets and initializes a project', async () => {
    const bridge = ctx.bridge
    const tools = await bridge.listTools()
    expect(tools).toHaveLength(38)
    expect(tools.map(tool => tool.name).sort()).toEqual([...KIT_TOOLS].sort())
    expect(tools.every(tool => tool.description && tool.inputSchema.type === 'object')).toBe(true)
    const pid = bridge.workerPid
    expect(pid).toBeGreaterThan(0)
    const checklist = await bridge.checklist({ ...intake, confirmed: false })
    expect(checklist.groups.map(group => group.id)).toEqual(INTAKE_GROUPS)
    expect(checklist.questions).toHaveLength(89)
    expect(checklist.ready).toBe(false)
    const rejected = await bridge.callTool('init_workspace', { workspace, intake: { ...intake, confirmed: false } })
    expect(rejected.isError).toBe(true)
    expect(existsSync(workspace)).toBe(false)
    const [spec, presets, recipes, methods] = await Promise.all([
      bridge.contestSpec({ preset: 'cumcm' }),
      bridge.presets(),
      bridge.gallery({ section: 'recipes', include_images: true, limit: 2 }),
      bridge.methods({ query: '负荷时序预测', sample_size: 20, limit: 2 }),
    ])
    expect(spec.structuredContent).toMatchObject({ preset: 'cumcm', tex_engine: 'xelatex' })
    expect(presets).toHaveLength(23)
    expect(recipes.structuredContent?.items).toHaveLength(2)
    expect(recipes.content.some(block => block.type === 'image' && block.data.length)).toBe(true)
    expect(methods.structuredContent?.primary_candidates).toHaveLength(2)
    const result = await bridge.init(workspace, intake)
    expect(result.isError, String(result.structuredContent?.error)).toBe(false)
    expect(result.structuredContent).toMatchObject({ ok: true, preset: 'cumcm' })
    for (const file of ['AGENTS.md', 'PROGRESS.md', '.mh/writing_spec.json']) {
      expect(existsSync(join(workspace, file))).toBe(true)
    }
    expect(bridge.workerPid).toBe(pid)
  }, 60_000)

  it('runs mma doctor and checks the selected Python, packages and renderer diagnostics', async () => {
    const stats = await ctx.python.doctor()
    const doctor = stats.find(item => item.component === 'mathagent')
    expect(doctor?.status, doctor?.message).toBe('ready')
    expect(doctor?.details?.active_compute_python).toBe(await ctx.python.resolve())
    expect(doctor?.details?.assets).toHaveProperty('model_library.exists', true)
    expect(doctor?.details?.active_packages).toHaveProperty('matplotlib', true)
    expect(stats.map(item => item.component)).toEqual(expect.arrayContaining([
      'python', 'uv', 'texlive', 'miktex', 'mactex', 'node', 'drawio', 'pandoc', 'chrome', 'edge', 'playwright',
    ]))
    const json = await ctx.bridge.mma(['presets', '--json'])
    expect(Object.keys(JSON.parse(json.stdout))).toHaveLength(23)
  }, 60_000)

  it('recovers after an idle crash and correlates direct MCP calls with caller telemetry', async () => {
    const { bridge, storage } = ctx
    await bridge.listTools()
    const initial = bridge.workerPid!
    process.kill(initial, 'SIGKILL')
    await vi.waitFor(() => expect(bridge.workerPid).toBeUndefined(), { timeout: 10_000 })
    const result = await bridge.contestSpec({ preset: 'cumcm' }, {
      telemetry: { runId: 'from-mcp', workspaceId: 'demo' },
    })
    expect(bridge.workerPid).not.toBe(initial)
    expect(result.isError).toBe(false)
    expect(storage.getRun('from-mcp')).toMatchObject({
      name: 'get_contest_spec', source: 'mcp', status: 'succeeded', durationMs: expect.any(Number), workspaceId: 'demo',
    })
    expect(storage.listRuns()).toHaveLength(1)
  }, 35_000)

  it('terminates the worker and nested solver, keeping queued calls available on a fresh worker', async () => {
    const { bridge } = ctx
    mkdirSync(workspace)
    const script = 'sleep.py'
    writeFileSync(join(workspace, script), 'import os,time,pathlib\npathlib.Path("child.pid").write_text(str(os.getpid()))\ntime.sleep(60)')
    await bridge.listTools()
    const worker = bridge.workerPid!
    const controller = new AbortController()
    const running = bridge.runPython({ workspace, script }, { signal: controller.signal })
    const aborted = expect(running).rejects.toHaveProperty('name', 'AbortError')
    const queued = bridge.contestSpec({ preset: 'cumcm' })
    const marker = join(workspace, 'child.pid')
    await vi.waitFor(() => expect(existsSync(marker)).toBe(true), { timeout: 10_000 })
    const child = Number(readFileSync(marker, 'utf8'))
    controller.abort()
    await aborted
    expect((await queued).isError).toBe(false)
    expect(bridge.workerPid).not.toBe(worker)
    await vi.waitFor(() => expect(() => process.kill(child, 0)).toThrow())
    await expect(bridge.runPython({ workspace, script }, { timeoutMs: 200 })).rejects.toHaveProperty('name', 'TimeoutError')
    expect((await bridge.listTools()).length).toBe(38)
  }, 60_000)
})

it('maps mirrors and rejects embedded credentials', () => {
  const hosts = {
    official: 'pypi.org', pypi: 'pypi.org', aliyun: 'mirrors.aliyun.com',
    tsinghua: 'pypi.tuna.tsinghua.edu.cn', ustc: 'pypi.mirrors.ustc.edu.cn',
  } as const
  for (const mirror of Object.keys(hosts) as (keyof typeof hosts)[]) {
    expect(new URL(mirrorUrl({ source: 'auto', mirror })).hostname).toBe(hosts[mirror])
  }
  const config = { source: 'uv', mirror: 'custom' } as const
  expect(mirrorUrl({ ...config, customMirrorUrl: 'https://example.org/simple' })).toBe('https://example.org/simple')
  expect(() => mirrorUrl({ ...config, customMirrorUrl: 'https://user:key@example.org/simple' })).toThrow()
})

it('detects an offline portable archive without extracting it', () => {
  const archive = join(root, 'mathagent-runtime-portable.zip')
  writeFileSync(archive, '')
  vi.stubEnv('MATHAGENT_PORTABLE_ZIP', archive)
  try {
    expect(ctx.python.portableZip()).toBe(archive)
    expect(existsSync(join(root, 'runtime'))).toBe(false)
  } finally {
    vi.unstubAllEnvs()
  }
})

it('initializes and repairs an isolated uv environment, validates imports and streams progress', async () => {
  const dir = ctx.python.venvDir
  const python = join(dir, process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
  const uv = join(root, 'uv')
  ctx.options.uvPath = uv
  vi.spyOn(ctx.python, 'doctor').mockResolvedValue([])
  vi.spyOn(ctx.python, 'resolve').mockResolvedValue('base-python')
  await ctx.python.configure({ source: 'auto', mirror: 'tsinghua' })
  const command = vi.spyOn(subprocess, 'runProcess').mockImplementation(async (file, args, options) => {
    if (file === uv && args[0] === 'venv') {
      mkdirSync(dirname(python), { recursive: true })
      writeFileSync(python, '')
      writeFileSync(join(dir, 'pyvenv.cfg'), 'home = base-python')
    }
    if (args.includes('install')) options?.onStderr?.('Installing numpy')
    return { code: 0, stdout: JSON.stringify({ compatible: true, prefix: dir }), stderr: '' }
  })
  await ctx.python.setup('initialize')
  expect(ctx.python.config.source).toBe('uv')
  await ctx.python.setup('repair')
  const calls = command.mock.calls
  expect(calls.filter(([, args]) => args.includes('venv'))).toHaveLength(2)
  const installs = calls.filter(([, args]) => args.includes('install'))
  expect(installs).toHaveLength(2)
  for (const [file, args] of installs) {
    expect(file).toBe(uv)
    expect(args).toEqual(expect.arrayContaining([
      '--python', python, '--default-index', 'https://pypi.tuna.tsinghua.edu.cn/simple',
      '-r', join(kitDir, 'requirements.txt'), 'sympy', 'xlrd',
    ]))
  }
  expect(installs[0]![1]).not.toContain('--reinstall')
  expect(installs[1]![1]).toContain('--reinstall')
  expect(calls.filter(([, args]) => args.includes('check'))).toHaveLength(2)
  expect(calls.at(-1)?.[0]).toBe(python)
  expect(calls.at(-1)?.[1].at(-1)).toMatch(/import numpy,scipy,pandas,matplotlib.*docx,pptx,fitz,PIL.*psutil/)
  expect(publish).toHaveBeenCalledWith('runtime.progress', { message: 'Installing numpy' })
  expect(publish).toHaveBeenCalledWith('runtime.progress', expect.objectContaining({ percent: 100 }))
})

it('keeps the previous Python selection when an isolated environment cannot be verified', async () => {
  ctx.options.uvPath = join(root, 'uv')
  vi.spyOn(ctx.python, 'resolve').mockResolvedValue('base-python')
  const command = vi.spyOn(subprocess, 'runProcess').mockResolvedValue({
    code: 0, stdout: JSON.stringify({ compatible: true, prefix: root }), stderr: '',
  })
  await expect(ctx.python.setup('initialize')).rejects.toThrow('isolated Python')
  expect(ctx.python.config.source).toBe('auto')
  expect(command.mock.calls.some(([, args]) => args.includes('install'))).toBe(false)
})
