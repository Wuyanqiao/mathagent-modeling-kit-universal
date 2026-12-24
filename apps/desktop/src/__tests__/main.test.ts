// @vitest-environment node
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { homedir, tmpdir } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'
import { approvalReason, type HarnessEvent, type ModusHarness } from '@modus/harness-core'
import { MODUS_SEMVER, MODUS_VERSION, type ModusApi, type ProviderConfig } from '@modus/shared'
import { createDesktopHarness } from '../index'
import { createDesktopHandlers } from '../main/handlers'
import type { DesktopHost } from '../main/host'
import { createRendererApi } from '../preload/api'

const home = mkdtempSync(join(tmpdir(), 'modus-desktop-'))
const project = join(home, '能源调度')
const skill = join(home, 'SKILL.md')
const manifest = join(home, 'plugin.json')
const host: DesktopHost = {
  info: () => ({
    version: MODUS_VERSION, semver: MODUS_SEMVER, platform: 'win32', arch: 'x64',
    isMaximized: false, prefersDark: false, keyring: 'local',
  }),
  theme: vi.fn(), window: vi.fn(), openHelp: vi.fn(), copyText: vi.fn(), authorize: vi.fn(),
  reveal: vi.fn(), terminal: vi.fn(), install: vi.fn(),
  chooseFiles: async () => [join(home, 'series.csv')],
  chooseDirectory: async () => project,
  chooseExtension: async kind => kind === 'skill' ? skill : manifest,
  saveReport: async format => join(home, 'audit.' + format),
}
let kernel: ModusHarness
let desktop: Awaited<ReturnType<typeof createDesktopHandlers>>
let api: ModusApi
const events: HarnessEvent[] = []
const taken = (type: HarnessEvent['type']) => events.filter(item => item.type === type)

beforeAll(async () => {
  mkdirSync(project)
  kernel = await createDesktopHarness({ mcp: { homeDir: home }, nodePath: process.execPath })
  kernel.onEvent(event => events.push(event))
  desktop = await createDesktopHandlers(kernel, host)
  api = createRendererApi(async (channel, args) => {
    const handle = desktop.handlers[channel] as (...args: unknown[]) => Promise<unknown>
    return structuredClone(await handle(...structuredClone(args)))
  }, (event, listener) => kernel.onEvent(item => {
    if (item.type === event) listener(item.payload as never)
  }))
})

afterAll(async () => {
  await desktop?.dispose()
  await kernel?.dispose()
  if (dirname(home) === tmpdir() && basename(home).startsWith('modus-desktop-')) {
    rmSync(home, { recursive: true, force: true, maxRetries: 3 })
  }
})

describe('desktop preload → main → Cordis', () => {
  it('maps each renderer method exactly once and never exposes arbitrary event names', async () => {
    const channels = Object.entries(api).flatMap(([group, methods]) =>
      Object.keys(methods).map(name => group + '.' + name))
    expect(channels.sort()).toEqual(Object.keys(desktop.handlers).sort())
    expect(() => api.on('bridge.stderr' as never, vi.fn())).toThrow()
    expect(() => api.on('constructor' as never, vi.fn())).toThrow()
    expect(await api.app.info()).toMatchObject({ version: MODUS_VERSION, keyring: 'local' })
    await api.app.window('minimize')
    expect(host.window).toHaveBeenCalledWith('minimize')
    await api.app.copyText('abc')
    expect(host.copyText).toHaveBeenCalledWith('abc')
    await api.app.openHelp()
    expect(host.openHelp).toHaveBeenCalled()
    expect(kernel.ctx.options.cliMcp?.command).toBe((await api.mcp.status()).stdioCommand)
  })

  it('persists user preferences and emits removable subscriptions', async () => {
    const listener = vi.fn()
    const off = api.on('settings.changed', listener)
    expect(await api.settings.get()).toMatchObject({ locale: 'zh-CN', theme: 'light', executionPolicy: 'balanced' })
    await api.settings.update({ locale: 'en-US', theme: 'dark' })
    expect(host.theme).toHaveBeenLastCalledWith('dark')
    expect(listener).toHaveBeenCalledWith(expect.objectContaining({ locale: 'en-US', theme: 'dark' }))
    off()
    await api.settings.update({ locale: 'zh-CN', theme: 'system' })
    expect(listener).toHaveBeenCalledTimes(1)
    await expect(api.settings.update({ theme: 'bogus' as never })).rejects.toThrow()
  })

  it('defaults to automatic checks without doing network I/O on IPC registration and preserves opt-out', async () => {
    expect(await api.settings.get()).toMatchObject({
      closeToTray: true, launchAtLogin: false, updates: { autoCheck: true, autoDownload: true },
    })
    expect(await api.updater.state()).toEqual({ status: 'idle' })
    expect(taken('updater.changed').map(event => event.payload)).toEqual([{ status: 'idle' }])
    await api.settings.update({ updates: { autoCheck: false, autoDownload: false } })
    await api.settings.update({ theme: 'light' })
    expect((await api.settings.get()).updates).toEqual({ autoCheck: false, autoDownload: false })
  })

  it('keeps optional secrets private and explicitly synchronizes kit TOML', async () => {
    expect(await api.credentials.list()).toHaveLength(4)
    const config = { kind: 'vision', baseUrl: 'https://example.org', model: 'local', enabled: true, inheritFromReviewer: false } as const
    const status = await api.credentials.save(config, { action: 'set', value: 'vision-test-only' })
    expect(status.hasApiKey).toBe(true)
    expect(JSON.stringify(await api.credentials.list())).not.toContain('vision-test-only')
    expect(existsSync(kernel.ctx.storage.config.path)).toBe(false)
    await api.credentials.sync('to-kit')
    expect(kernel.ctx.storage.config.read().vision?.api_key).toBe('vision-test-only')
    await api.credentials.save(config, { action: 'clear' })
    expect(await api.credentials.sync('from-kit')).toContainEqual({ ...config, hasApiKey: true })
    expect(readFileSync(kernel.ctx.storage.databasePath).includes('vision-test-only')).toBe(false)
    await api.credentials.save({ ...config, enabled: false }, { action: 'clear' })
    await api.credentials.sync('to-kit')
  })

  it('reads rc1 settings and provider IDs from SQLite and preserves profile edits through a legacy save', async () => {
    const { storage } = kernel.ctx
    const old = await api.settings.get()
    const legacy: ProviderConfig = {
      id: 'rc1', provider: 'openai', name: 'Remote', enabled: true, models: ['gpt-5', 'legacy'],
      baseUrl: 'https://example.test/v1',
    }
    const key = 'provider:rc1'
    const secret = 'sk-a-never-render-this-xyz9'
    try {
      storage.saveConfig('settings', { updates: { autoCheck: false, mirrorUrl: 'https://mirror.test' } })
      expect(await api.settings.get()).toMatchObject({
        closeToTray: true, launchAtLogin: false, updates: { autoCheck: false, autoDownload: true, mirrorUrl: 'https://mirror.test' },
      })
      expect(await api.workspace.defaultDir()).toBe(join(homedir(), 'Documents', 'ModusProjects'))
      await api.settings.update({ defaultWorkspaceDir: home, closeToTray: false, launchAtLogin: true })
      expect(await api.workspace.defaultDir()).toBe(home)
      await expect(api.settings.update({ defaultWorkspaceDir: '../invalid' })).rejects.toThrow()
      storage.saveConfig(key, legacy)
      storage.secrets.set(key, secret)
      const loaded = (await api.providers.list()).find(item => item.id === legacy.id)!
      expect(loaded.modelProfiles?.map(p => p.id)).toEqual(legacy.models)
      expect(loaded.apiKeyPreview).toBe('sk-a••••••••xyz9')
      expect(JSON.stringify(loaded)).not.toContain(secret)
      const profile = { ...loaded.modelProfiles![0]!, displayName: 'Selected', maxOutputTokens: 1234 }
      const saved = await api.providers.save({ ...loaded, models: [], modelProfiles: [profile] })
      expect(saved.models).toEqual(['gpt-5'])
      expect(storage.getConfig(key)).not.toHaveProperty('apiKeyPreview')
      const edited = await api.providers.save({ ...legacy, models: ['gpt-5', 'new'] })
      expect(edited.modelProfiles?.[0]).toEqual(profile)
      expect(edited.modelProfiles?.map(p => p.id)).toEqual(['gpt-5', 'new'])
      expect(storage.getConfig(key)).toMatchObject({ models: edited.models, modelProfiles: edited.modelProfiles })
      await expect(api.providers.save({ ...edited, baseUrl: 'https://other.test' })).rejects.toThrow('Re-enter')
      const cleared = await api.providers.save(edited, { action: 'clear' })
      expect(cleared.hasApiKey).toBe(false)
      expect(cleared).not.toHaveProperty('apiKeyPreview')
    } finally {
      storage.saveConfig('settings', old)
      await api.providers.remove(legacy.id)
    }
  })

  it('discovers the real embedded tools, initializes the workspace, and scans all six stages', async () => {
    expect(await api.kit.tools()).toHaveLength(38)
    expect(await api.kit.presets()).toHaveLength(23)
    const intake = {
      preset: 'cumcm', title: '能源调度', problem_scope: 'all', data_source: 'pasted', use_defaults: true, confirmed: true,
    } as const
    expect((await api.kit.checklist(intake)).groups).toHaveLength(8)
    const path = await api.workspace.chooseDirectory()
    expect(path).toBeTruthy()
    await expect(api.workspace.initialize(path!, { ...intake, confirmed: false as never })).rejects.toThrow()
    const ws = await api.workspace.initialize(path!, intake)
    expect(ws).toMatchObject({ preset: 'cumcm', name: '能源调度' })
    expect((await api.workspace.open(path!)).id).toBe(ws.id)
    await api.workspace.pin(ws.id, true)
    expect((await api.workspace.list())[0]?.pinned).toBe(true)
    expect((await api.workspace.entries(ws.id)).some(item => item.name === '.mh')).toBe(true)
    const result = await api.kit.call({
      runId: 'update-stage', workspaceId: ws.id, name: 'report_progress', arguments: { stage: 'analysis', status: 'passed' },
    })
    expect(result.isError).toBeFalsy()
    const progress = await api.workspace.progress(ws.id)
    expect(progress.stages).toHaveLength(6)
    expect(progress.stages[0]).toMatchObject({ id: 'analysis', status: 'passed' })
    expect(taken('workspace.progress').length).toBeGreaterThan(0)
    expect((await api.runs.get('update-stage')).workspaceId).toBe(ws.id)
  }, 60_000)

  it('allows only exact picker selections as external data and history in a confirmed human intake', async () => {
    const source = join(home, 'source')
    const history = join(home, 'history')
    const target = join(home, 'new-project')
    mkdirSync(source)
    mkdirSync(join(history, '.mh'), { recursive: true })
    mkdirSync(target)
    writeFileSync(join(source, 'measurements.csv'), 'a,b\n1,2')
    writeFileSync(join(history, '.mh/confirmed_plan.json'), JSON.stringify({
      answers: { confirmed: true, preset: 'cumcm', title: 'Past project', problem_scope: 'all' },
    }))
    const choose = vi.spyOn(host, 'chooseDirectory')
    choose.mockResolvedValueOnce(source).mockResolvedValueOnce(history).mockResolvedValueOnce(target)
    const data_source = (await api.workspace.chooseDirectory())!
    const history_from = (await api.workspace.chooseDirectory())!
    const path = (await api.workspace.chooseDirectory())!
    choose.mockRestore()
    const intake = {
      preset: 'cumcm', title: 'External source', problem_scope: 'all', data_source, control_mode: 'history', history_from,
      use_defaults: true, confirmed: true,
    } as const
    await expect(api.workspace.initialize(path, { ...intake, data_source: home })).rejects.toThrow(/outside workspace/i)
    await expect(api.workspace.initialize(path, { ...intake, history_from: home })).rejects.toThrow(/outside workspace/i)
    const opened = await api.workspace.open(path)
    await expect(api.kit.call({
      name: 'init_workspace', workspaceId: opened.id, runId: 'outside-init', arguments: { intake },
    })).rejects.toThrow(/outside workspace/i)
    const created = await api.workspace.initialize(path, intake)
    expect(readFileSync(join(created.path, 'data/measurements.csv'), 'utf8')).toBe('a,b\n1,2')
    const changed = vi.fn()
    const off = api.on('workspace.progress', changed)
    writeFileSync(join(path, '.mh/progress.json'), JSON.stringify({
      current_stage: 'modeling', stages: { modeling: { status: 'running', percent: 61 } },
    }))
    await vi.waitFor(() => expect(changed).toHaveBeenCalledWith(expect.objectContaining({
      workspaceId: created.id, pipeline: expect.objectContaining({ current_stage: 'modeling' }),
    })), { timeout: 15_000 })
    off()
  }, 60_000)

  it('creates one confirmed project below the default directory without a picker and rejects other missing roots', async () => {
    const old = await api.settings.get()
    const directory = join(home, 'new folder', 'ModusProjects')
    const intake = { confirmed: true, use_defaults: true, preset: 'cumcm', title: 'Water',
      problem_scope: 'all', data_source: 'workspace_data', run_mode: 'auto', decision_checkpoints: 'milestone_summary',
      figure_style: 'academic', figure_palette: 'auto_cns' } as const
    const approve = vi.mocked(host.authorize)
    approve.mockClear()
    try {
      await api.settings.update({ defaultWorkspaceDir: directory })
      const target = join(directory, 'Water')
      await expect(api.workspace.initialize(target, { ...intake, confirmed: false as never })).rejects.toThrow()
      await expect(api.workspace.initialize(join(directory, 'nested', 'child'), intake)).rejects.toThrow()
      await expect(api.workspace.initialize(join(directory, '..', 'escape'), intake)).rejects.toThrow()
      expect(existsSync(directory)).toBe(false)
      const ws = await api.workspace.initialize(target, intake)
      expect(approve).not.toHaveBeenCalled()
      expect(existsSync(join(target, '.mh', 'writing_spec.json'))).toBe(true)
      expect(ws).toMatchObject({ name: 'Water', preset: 'cumcm' })
      await api.workspace.removeRecent(ws.id)
    } finally {
      kernel.ctx.storage.saveConfig('settings', old)
    }
  }, 60_000)

  it('confines previews, file operations, terminal paths, and tool inputs', async () => {
    const { id, path } = await api.workspace.open(project)
    const file = { workspaceId: id, relativePath: 'reports/notes.md' }
    await api.workspace.writeText(file, 'one', 'create')
    await api.workspace.writeText(file, ' two', 'append')
    await expect(api.workspace.writeText(file, 'changed', 'create')).rejects.toThrow()
    expect(await api.workspace.preview(file)).toMatchObject({ text: 'one two' })
    expect(taken('workspace.files').length).toBeGreaterThan(0)
    await api.workspace.reveal(id, file.relativePath)
    expect(host.reveal).toHaveBeenCalledWith(join(path, file.relativePath), true)
    await api.workspace.openTerminal(id)
    expect(host.terminal).toHaveBeenCalledWith(path)
    const outside = { ...file, relativePath: '../.modus/modus.sqlite' }
    await expect(api.workspace.preview(outside)).rejects.toThrow()
    await expect(api.workspace.writeText(outside, 'x', 'replace')).rejects.toThrow()
    await expect(api.kit.call({
      runId: 'bad', name: 'run_python_script', workspaceId: id, arguments: { script: '../outside.py' },
    })).rejects.toThrow()
    await expect(api.kit.call({
      runId: 'bad', name: 'report_progress', arguments: { workspace: home },
    })).rejects.toThrow()
    expect(approvalReason('strict', 'recommend_modeling_methods', { mode: 'catalog' })).toBeUndefined()
    expect(approvalReason('strict', 'figure_studio', { action: 'sample' })).toBeUndefined()
    expect(approvalReason('strict', 'select_figure_variant', { figure_name: 'diagram' })).toBe('write')
  })

  it('imports binary data once, renders candidates via the real plotting script and exports SVG', async () => {
    const { id: workspaceId } = await api.workspace.open(project)
    writeFileSync(join(home, 'series.csv'), 'a,b\n1,2\n2,3\n')
    const [csv] = await api.attachments.choose()
    const { relativePath: source } = await api.attachments.import(workspaceId, csv!.id)
    await api.attachments.remove(csv!.id)
    await expect(api.attachments.import(workspaceId, csv!.id)).rejects.toThrow()
    await expect(api.attachments.add({ name: '../file', mimeType: '', bytes: new Uint8Array() })).rejects.toThrow()
    const folder = 'studio/chart_1234/'
    const script = folder + 'plot.py'
    await api.workspace.writeText({ workspaceId, relativePath: script },
      readFileSync(resolve(import.meta.dirname, '../renderer/plot.py'), 'utf8'), 'create')
    await api.workspace.writeText({ workspaceId, relativePath: folder + 'plot.json' }, JSON.stringify({
      charts: ['bar', 'line'], x: '', y: [], source, colors: ['#095A78', '#f25859'], layout: 'soft_grid', title: 'Test',
    }), 'create')
    for (const args of [['render'], ['export', '1', 'svg']]) {
      const result = await api.kit.call({ workspaceId, runId: args[0]!, name: 'run_python_script', arguments: { script, args } })
      expect(result.isError, JSON.stringify(result.structuredContent)).toBeFalsy()
    }
    expect(await api.workspace.preview({ workspaceId, relativePath: folder + '2.png' })).toMatchObject({ kind: 'image' })
    expect(existsSync(join(project, 'figures/fig_chart_1234_1.svg'))).toBe(true)
    const python = (await api.runtime.doctor()).find(item => item.component === 'python')
    if ((python?.details?.packages as Record<string, boolean>)?.pptx) {
      const result = await api.kit.call({
        workspaceId, runId: 'pptx', name: 'run_python_script', arguments: { script, args: ['export', '1', 'pptx'] },
      })
      expect(result.isError, JSON.stringify(result.structuredContent)).toBeFalsy()
      expect(existsSync(join(project, 'figures/fig_chart_1234_1.pptx'))).toBe(true)
    }
  }, 60_000)

  it('streams a real HTTP provider into a stored session with user data and model override', async () => {
    let body = ''
    const server = createServer((request, response) => {
      request.on('data', chunk => { body += chunk })
      if (request.url === '/api/tags') return response.end(JSON.stringify({ models: [{ name: 'fixture' }] }))
      response.writeHead(200, { 'Content-Type': 'application/x-ndjson' })
      response.end(JSON.stringify({ message: { role: 'assistant', content: '完成' }, done: true }) + '\n')
    })
    await new Promise<void>(done => server.listen(0, '127.0.0.1', done))
    try {
      const address = server.address()
      if (!address || typeof address === 'string') throw new Error('Missing HTTP fixture')
      const config = {
        id: 'demo', provider: 'ollama', name: 'Local', models: ['fixture'], enabled: true,
        baseUrl: 'http://127.0.0.1:' + address.port,
      } as const
      const draft = { provider: config.provider, baseUrl: config.baseUrl }
      const profiles = await api.providers.discover(draft)
      expect(profiles.map(p => p.id)).toEqual(['fixture'])
      expect((await api.providers.testDraft({ ...draft, model: 'fixture' })).ok).toBe(true)
      expect(kernel.ctx.storage.getConfig('provider:demo')).toBeUndefined()
      const saved = await api.providers.save({ ...config, models: [...config.models], modelProfiles: profiles }, { action: 'set', value: 'test-only' })
      expect(saved.hasApiKey).toBe(true)
      expect(saved.apiKeyPreview).toBe('••••••••')
      expect(JSON.stringify(await api.providers.list())).not.toContain('test-only')
      expect((await api.providers.test(saved.id, 'fixture')).ok).toBe(true)
      const model = { kind: 'llm', providerId: saved.id, model: 'fixture', thinking: { enabled: true } } as const
      await api.settings.update({ defaultModel: model })
      const session = await api.agent.create({ model: { kind: 'cli', agent: 'codex' }, title: 'Demo project' })
      const attachment = await api.attachments.add({
        name: 'a.txt', mimeType: 'text/plain', bytes: new TextEncoder().encode('input'),
      })
      const imported = await api.attachments.import(session.workspaceId!, attachment.id)
      const other = await api.agent.create({ model, workspaceId: (await api.workspace.open(project)).id })
      await expect(api.agent.send({ sessionId: other.id, text: 'Wrong workspace', attachmentIds: [attachment.id] }))
        .rejects.toThrow('another workspace')
      await api.agent.send({ sessionId: session.id, text: '研究问题', model, thinking: { enabled: false }, attachmentIds: [attachment.id] })
      expect((await api.workspace.entries(session.workspaceId!, 'data')).map(f => f.name)).toEqual(['a.txt'])
      expect((await api.agent.messages(session.id))[0]).toMatchObject({ attachments: [imported] })
      await expect(api.agent.send({ sessionId: session.id, text: 'Already sent', attachmentIds: [attachment.id] }))
        .rejects.toThrow('Attachment not found')
      expect(JSON.parse(body)).toMatchObject({ think: false, options: { num_predict: profiles[0]!.maxOutputTokens } })
      expect((await api.agent.list(session.workspaceId))[0]).toMatchObject({ status: 'completed', model })
      expect((await api.agent.messages(session.id)).at(-1)?.content).toBe('完成')
      expect(taken('agent.stream').length).toBeGreaterThan(0)
      await api.providers.remove(saved.id)
      expect((await api.settings.get()).defaultModel).toBeUndefined()
      await api.workspace.removeRecent(session.workspaceId!)
      expect(await api.workspace.list()).not.toContainEqual(expect.objectContaining({ id: session.workspaceId }))
    } finally { server.close() }
  })

  it('rejects and aborts strict CLI tasks at the approval card before launching a process', async () => {
    const policy = (await api.settings.get()).executionPolicy
    await api.settings.update({ executionPolicy: 'strict' })
    const { id: workspaceId } = await api.workspace.open(project)
    const { id: sessionId } = await api.agent.create({ workspaceId, model: { kind: 'cli', agent: 'codex' } })
    const launch = vi.spyOn(kernel.ctx.cli, 'run')
    try {
      for (const action of ['deny', 'abort']) {
        const rejected = expect(api.agent.send({ sessionId, text: 'strict approval' })).rejects.toThrow()
        await vi.waitFor(() => expect(kernel.ctx.storage.listApprovals(sessionId, 'pending')).toHaveLength(1))
        const pending = kernel.ctx.storage.listApprovals(sessionId, 'pending')[0]!
        if (action === 'deny') await api.agent.respond({ cardId: pending.id, approved: false })
        else {
          const [run] = await api.runs.list({ sessionId, status: 'running' })
          await api.runs.abort(run!.id)
        }
        await rejected
      }
      expect(launch).not.toHaveBeenCalled()
      expect((await api.agent.list(workspaceId)).find(s => s.id === sessionId)?.status).toBe('aborted')
    } finally {
      launch.mockRestore()
      await api.settings.update({ executionPolicy: policy })
    }
  })

  it('manages local skills, Cordis fibers and embedded template previews', async () => {
    expect((await api.extensions.list()).filter(item => item.builtin)).toHaveLength(9)
    const templates = await api.extensions.templates()
    expect(templates.some(t => t.format === 'latex')).toBe(true)
    expect(templates.some(t => t.format === 'docx')).toBe(true)
    expect((await api.extensions.template(templates[0]!.id)).content).toBeTruthy()
    writeFileSync(skill, '---\nname: test-skill\ndescription: Demo\n---\nRun analysis')
    writeFileSync(manifest, JSON.stringify({ id: 'example', name: 'Example', version: '1', entry: './plugin.mjs' }))
    writeFileSync(join(home, 'plugin.mjs'), 'export default { apply(ctx) { ctx.provide("fixture", { ready: true }) } }')
    for (const kind of ['skill', 'cordis'] as const) {
      const result = await api.extensions.importLocal(kind)
      const id = result!.manifest.id
      expect(result?.status).toBe('active')
      if (kind === 'cordis') expect(kernel.ctx.get('fixture')).toMatchObject({ ready: true })
      expect((await api.extensions.enable(id, false)).status).toBe('inactive')
      expect((await api.extensions.enable(id, true)).status).toBe('active')
      await api.extensions.uninstall(id)
    }
    expect(kernel.ctx.get('fixture')).toBeUndefined()
    expect(taken('extensions.changed').length).toBeGreaterThan(0)
  })

  it('connects an external MCP client to the local endpoint and records its activity', async () => {
    const status = await api.mcp.configure({ enabled: true, host: '127.0.0.1', path: '/mcp', port: 0 })
    expect(status.http.running).toBe(true)
    const url = 'http://127.0.0.1:' + status.http.port + '/mcp'
    expect(await api.mcp.snippet('json', 'http')).toContain(url)
    const result = await api.extensions.install({
      name: 'Fixture', id: 'live', entry: url, version: 'local', kind: 'mcp-server',
      server: { transport: 'http', hasBearerToken: false, url },
    })
    expect(result.status).toBe('active')
    expect(kernel.ctx.extensions.listTools()).toHaveLength(38)
    await kernel.ctx.extensions.callTool('mcp__live__get_contest_spec', { preset: 'cumcm' })
    await vi.waitFor(async () => expect((await api.runs.list({ source: 'external-mcp' }))[0]?.status).toBe('succeeded'))
    expect(taken('mcp.event').length).toBeGreaterThan(0)
    await api.extensions.uninstall(result.manifest.id)
    await api.mcp.configure({ enabled: false, host: '127.0.0.1', path: '/mcp', port: 17420 })
    expect((await api.mcp.connect('agents-skills', 'check')).connector.status).toBe('not_connected')
  }, 60_000)

  it('checks the interpreter and exports both run report formats', async () => {
    const diagnostics = await api.runtime.configure({ source: 'auto', mirror: 'pypi' })
    expect(diagnostics.find(item => item.component === 'python')?.status).toBe('ready')
    expect(diagnostics.find(item => item.component === 'node')?.status).toBe('ready')
    await api.runtime.abort()
    expect((await api.updater.state()).status).toBe('idle')
    await expect(api.updater.install()).rejects.toThrow()
    expect(host.install).not.toHaveBeenCalled()
    await api.updater.cancel()
    kernel.ctx.storage.saveRun({ id: 'audit', source: 'compile', status: 'succeeded', startedAt: new Date().toISOString(), name: 'demo' })
    for (const format of ['json', 'markdown'] as const) {
      const path = await api.runs.export({ source: 'compile' }, format)
      expect(readFileSync(path!, 'utf8')).toContain('"audit"')
    }
  }, 60_000)

  it('applies the same run search to IPC lists, JSON and Markdown reports', async () => {
    const record = {
      source: 'mcp' as const, name: 'tool', startedAt: new Date().toISOString(), status: 'failed' as const,
      input: { transport: 'stdio' }, error: 'Sample matching error',
    }
    kernel.ctx.storage.saveRun({ ...record, id: 'included' })
    kernel.ctx.storage.saveRun({ ...record, id: 'other-query', error: 'Other error' })
    kernel.ctx.storage.saveRun({ ...record, id: 'other-source', source: 'python' })
    const filter = { source: 'external-mcp' as const, query: ' SAMPLE MATCHING ', status: 'failed' as const }
    expect((await api.runs.list(filter)).map(item => item.id)).toEqual(['included'])
    for (const format of ['json', 'markdown'] as const) {
      const path = await api.runs.export(filter, format)
      const content = readFileSync(path!, 'utf8')
      expect(content).toContain('"included"')
      expect(content).not.toContain('other-query')
      expect(content).not.toContain('other-source')
    }
  })
})
