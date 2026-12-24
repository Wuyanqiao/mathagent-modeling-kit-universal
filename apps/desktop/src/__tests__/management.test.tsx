// @vitest-environment jsdom
/// <reference lib="es2024.promise" />
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { ReactNode } from 'react'
import {
  t, type AgentConnector, type AppInfo, type AppSettings, type ExtensionStatus, type InstallerAsset,
  type ReleaseManifest, type RunRecord, type RuntimeDiagnostic,
} from '@modus/shared'
import { Plugins } from '../renderer/Plugins'
import { Runs } from '../renderer/Runs'
import { Settings } from '../renderer/Settings'
import { ModusContext, type UI } from '../renderer/ui'
import { mockApi } from './mock'

async function setup(infoPatch: Partial<AppInfo> = {}) {
  const api = mockApi()
  const info = { ...await api.app.info(), ...infoPatch }
  const settings = await api.settings.get()
  const ui: UI = {
    info, settings, t: key => t(settings.locale, key), l: zh => zh,
    toast: vi.fn(), report: vi.fn(), update: async (patch: Partial<AppSettings>) => { await api.settings.update(patch) },
    workspace: undefined, workspaces: [], openWorkspace: vi.fn(), studio: vi.fn(), compose: vi.fn(), home: vi.fn(), configure: vi.fn(),
  }
  return { api, ui, show: (node: ReactNode) => render(<ModusContext.Provider value={ui}>{node}</ModusContext.Provider>) }
}

const button = (name: string | RegExp) => screen.getByRole('button', { name })
const click = (name: string | RegExp) => fireEvent.click(button(name))
const enter = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

describe('settings', () => {
  it('adds a BYOK provider without putting its secret in the config, tests the selected model and sets defaults', async () => {
    const { api, show } = await setup({ cli: [{ agent: 'codex', executable: 'C:/bin/codex.cmd' }] })
    vi.mocked(api.providers.save).mockImplementation(async config => {
      const item = { ...config, hasApiKey: true, capabilities: [] }
      vi.mocked(api.providers.list).mockResolvedValue([item])
      return item
    })
    vi.mocked(api.providers.test).mockResolvedValue({ ok: true, latencyMs: 37 })
    show(<Settings/>)
    await screen.findByText('使用自己的模型')
    click('设为默认')
    expect(api.settings.update).toHaveBeenCalledWith({ defaultModel: { kind: 'cli', agent: 'codex' } })
    click('添加模型服务')
    enter(/模型厂商/, 'deepseek')
    enter('API 密钥', 'unit-test-key')
    click('保存')
    await screen.findByText('已保存密钥')
    const [config, secret] = vi.mocked(api.providers.save).mock.calls[0]!
    expect(config.models).toEqual(['deepseek-chat', 'deepseek-reasoner'])
    expect(secret).toEqual({ action: 'set', value: 'unit-test-key' })
    expect(JSON.stringify(config)).not.toContain('unit-test-key')
    enter('测试模型', 'deepseek-reasoner')
    click('测试连接')
    await screen.findByText(/37 ms/)
    expect(api.providers.test).toHaveBeenCalledWith(config.id, 'deepseek-reasoner')
    fireEvent.click(within(screen.getByRole('article', { name: 'deepseek-reasoner' })).getByRole('button', { name: '设为默认' }))
    expect(api.settings.update).toHaveBeenCalledWith({ defaultModel: { kind: 'llm', providerId: config.id, model: 'deepseek-reasoner' } })
    click('编辑 DeepSeek')
    expect(screen.getByLabelText('API 密钥')).toHaveValue('')
    click('保存')
    await waitFor(() => expect(api.providers.save).toHaveBeenCalledWith(config, undefined))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    click('移除 DeepSeek')
    click('移除')
    await waitFor(() => expect(api.providers.remove).toHaveBeenCalledWith(config.id))
  })

  it('isolates the four credentials and requires explicit sync to write plain-text TOML', async () => {
    const { api, show } = await setup()
    vi.mocked(api.credentials.save).mockImplementation(async (config, secret) => ({ ...config, hasApiKey: secret?.action === 'set' }))
    show(<Settings initialTab="credentials"/>)
    await screen.findByText('[image]')
    for (const kind of ['image', 'vision', 'reviewer', 'scholar']) expect(screen.getByText('[' + kind + ']')).toBeInTheDocument()
    click('编辑 AI 概念底图')
    enter('API 密钥', 'image-only')
    enter('视觉评分下限', '8.5')
    click('保存')
    await screen.findByText('已保存密钥')
    expect(api.credentials.save).toHaveBeenCalledWith(expect.objectContaining({ kind: 'image', minVisionScore: 8.5 }), { action: 'set', value: 'image-only' })
    click('编辑 AI 概念底图')
    fireEvent.click(screen.getByLabelText('清除密钥'))
    click('保存')
    await waitFor(() => expect(api.credentials.save).toHaveBeenLastCalledWith(expect.objectContaining({ kind: 'image' }), { action: 'clear' }))
    click('同步至 MathAgent 配置')
    expect(screen.getByText(/明文/)).toBeInTheDocument()
    expect(api.credentials.sync).not.toHaveBeenCalled()
    click('确认')
    await waitFor(() => expect(api.credentials.sync).toHaveBeenCalledWith('to-kit'))
    click('从 MathAgent 配置导入')
    click('确认')
    await waitFor(() => expect(api.credentials.sync).toHaveBeenCalledWith('from-kit'))
  })

  it('applies Python and mirror choices, streams uv output, aborts and shows package diagnostics', async () => {
    const { api, show } = await setup()
    const operation = Promise.withResolvers<RuntimeDiagnostic[]>()
    vi.mocked(api.runtime.setup).mockReturnValue(operation.promise)
    show(<Settings initialTab="runtime"/>)
    await waitFor(() => expect(button('环境体检')).toBeEnabled())
    enter(/Python 3.11/, 'bundled')
    enter(/PyPI 镜像/, 'ustc')
    click('修复环境')
    await waitFor(() => expect(api.runtime.setup).toHaveBeenCalledWith('repair'))
    expect(api.runtime.configure).toHaveBeenCalledWith({ source: 'bundled', mirror: 'ustc' })
    act(() => api.emit('runtime.progress', { message: 'Checking Python', percent: 50 }))
    expect(screen.getByRole('log')).toHaveTextContent('Checking Python')
    click('执行安全策略')
    click('Python 与依赖环境')
    expect(screen.getByRole('log')).toHaveTextContent('Checking Python')
    expect(button('修复环境')).toBeDisabled()
    click('停止执行')
    expect(api.runtime.abort).toHaveBeenCalled()
    operation.resolve([{ component: 'python', status: 'ready', details: { missing: ['sympy'] } }])
    await screen.findByText(/缺少依赖/)
  })

  it('persists policy, theme and locale through settings IPC', async () => {
    const { api, show } = await setup()
    show(<Settings initialTab="policy"/>)
    click(/严格逐步确认模式/)
    expect(api.settings.update).toHaveBeenCalledWith({ executionPolicy: 'strict' })
    click('外观与语言')
    click('跟随系统')
    expect(api.settings.update).toHaveBeenCalledWith({ theme: 'system' })
    await waitFor(() => expect(button('跟随系统')).toBeEnabled())
    enter(/语言/, 'en-US')
    expect(api.settings.update).toHaveBeenCalledWith({ locale: 'en-US' })
  })

  it('only offers installation after SHA-256 verification and supports DMG guidance', async () => {
    const { api, show } = await setup({ platform: 'darwin' })
    const asset: InstallerAsset = { name: 'Modus.dmg', size: 218, sha256: 'f'.repeat(64), url: 'https://example.test/Modus.dmg', kind: 'dmg', platform: 'darwin', arch: 'arm64' }
    const manifest: ReleaseManifest = { version: 'v0.0.2', semver: '0.0.2', publishedAt: '', releaseNotes: 'Test update', assets: [asset] }
    vi.mocked(api.updater.check).mockImplementation(async () => {
      vi.mocked(api.updater.state).mockResolvedValue({ status: 'available', manifest, asset })
      return { status: 'available', manifest, asset }
    })
    show(<Settings initialTab="updates"/>)
    await screen.findByText('尚未检查')
    expect(screen.getByText(/v0.0.1rc2/)).toBeInTheDocument()
    expect(screen.getByText(/xattr -cr/)).toBeInTheDocument()
    enter('GitHub 镜像', 'https://example.test/mirror')
    expect(screen.getByLabelText('自动检查更新')).toBeChecked()
    fireEvent.click(screen.getByLabelText('自动检查更新'))
    click('检查更新')
    await screen.findByText('Test update')
    expect(api.settings.update).toHaveBeenCalledWith({ updates: { mirrorUrl: 'https://example.test/mirror', autoCheck: false, autoDownload: true } })
    act(() => api.emit('updater.changed', { status: 'downloading', manifest, asset, downloadedBytes: 109, totalBytes: 218 }))
    expect(screen.getByRole('progressbar')).toHaveAttribute('value', '109')
    act(() => api.emit('updater.changed', { status: 'error', phase: 'verify', message: 'Mismatch' }))
    expect(screen.getByText(/文件校验失败/)).toBeInTheDocument()
    expect(screen.queryByText('打开磁盘映像')).toBeNull()
    act(() => api.emit('updater.changed', { status: 'ready', path: '/Modus.dmg', verified: true, manifest, asset }))
    click('立即安装并覆盖重启')
    await waitFor(() => expect(api.updater.install).toHaveBeenCalled())
  })
})

describe('plugin marketplace', () => {
  it('installs a connector with backup feedback and copies every snippet format for both transports', async () => {
    const { api, ui, show } = await setup()
    const codex: AgentConnector = { agent: 'codex', detected: true, status: 'not_connected', configPath: 'codex.toml' }
    const installed: AgentConnector = { ...codex, status: 'connected' }
    vi.mocked(api.mcp.connectors).mockResolvedValueOnce([codex]).mockResolvedValue([installed])
    vi.mocked(api.mcp.connect).mockResolvedValue({ connector: installed, backupPath: 'codex.toml.bak' })
    vi.mocked(api.mcp.snippet).mockImplementation(async (format, transport) => transport + '-' + format)
    show(<Plugins/>)
    await screen.findByText('Codex')
    click('安装')
    await screen.findByText('已接入')
    expect(api.mcp.connect).toHaveBeenCalledWith('codex', 'install')
    expect(ui.toast).toHaveBeenCalledWith(expect.stringContaining('codex.toml.bak'))
    for (const transport of ['stdio', 'http']) {
      enter('传输方式', transport)
      for (const format of ['json', 'toml', 'yaml']) {
        click(format.toUpperCase())
        await waitFor(() => expect(api.app.copyText).toHaveBeenCalledWith(transport + '-' + format))
      }
    }
  })

  it('keeps HTTP bound to loopback and submits the bearer token separately from public status', async () => {
    const { api, show } = await setup()
    const status = await api.mcp.status()
    vi.mocked(api.mcp.configure).mockResolvedValue({
      ...status, http: { ...status.http, port: 17425, enabled: true, running: true, hasBearerToken: true },
    })
    show(<Plugins/>)
    await screen.findByText('http://127.0.0.1:17420/mcp')
    enter('端口', '17425')
    enter('访问令牌', 'token-for-test')
    click('启用')
    await screen.findByText('http://127.0.0.1:17425/mcp')
    expect(api.mcp.configure).toHaveBeenCalledWith({ enabled: true, port: 17425, path: '/mcp', host: '127.0.0.1' }, { action: 'set', value: 'token-for-test' })
    expect(screen.getByLabelText('访问令牌')).toHaveValue('')
    fireEvent.click(screen.getByLabelText('清除令牌'))
    click('保存')
    await waitFor(() => expect(api.mcp.configure).toHaveBeenLastCalledWith(expect.objectContaining({ port: 17425 }), { action: 'clear' }))
  })

  it('reads contest rules and associated LaTeX and Word templates from the kit', async () => {
    const { api, show } = await setup()
    const tex = { id: 'zh/cumcm', format: 'latex' as const, path: 'zh/cumcm/main.tex' }
    const word = { id: 'competition_zh.json', format: 'docx' as const, path: 'profiles/competition_zh.json' }
    vi.mocked(api.kit.presets).mockResolvedValue([{ id: 'cumcm', name: 'CUMCM', mode: 'latex', lang: 'zh', scene: '国赛',
      latex_template: tex.id, docx_profile: word.id, recommended_modules: [], recommended_skills: [] }])
    vi.mocked(api.kit.call).mockResolvedValue({ content: [], structuredContent: { official_rules: { body_page_limit: 30 } } })
    vi.mocked(api.extensions.templates).mockResolvedValue([tex, word])
    vi.mocked(api.extensions.template)
      .mockResolvedValueOnce({ ...tex, content: '\\documentclass{cumcmthesis}\n\\input{sections/1_restatement}' })
      .mockResolvedValueOnce({ ...word, content: JSON.stringify({ profile_name: 'Test Word style', title: { font_size_pt: 22 } }) })
    show(<Plugins/>)
    click('竞赛预设与组件')
    await screen.findByText('CUMCM')
    click(/CUMCM/)
    await screen.findByText('正文页数上限')
    expect(api.kit.call).toHaveBeenCalledWith(expect.objectContaining({ name: 'get_contest_spec', arguments: { preset: 'cumcm' } }))
    expect(button('预览 · Word')).toBeEnabled()
    click('预览 · LaTeX')
    await screen.findByText(/documentclass/)
    expect(screen.getByText('1 restatement')).toBeInTheDocument()
    expect(api.extensions.template).toHaveBeenCalledWith('zh/cumcm')
    click('关闭')
    click('Word · 1')
    click(/competition zh/)
    const heading = await screen.findByRole('heading', { name: 'Test Word style' })
    expect(heading.style.fontSize).toBe('22pt')
  })

  it.each(['stdio', 'http'] as const)('mounts, disables and uninstalls an external %s server', async transport => {
    const { api, show } = await setup()
    let local: ExtensionStatus[] = []
    vi.mocked(api.extensions.list).mockImplementation(async () => local)
    vi.mocked(api.extensions.install).mockImplementation(async manifest => {
      const item: ExtensionStatus = { builtin: false, enabled: true, status: 'active', manifest }
      local = [item]
      return item
    })
    vi.mocked(api.extensions.enable).mockImplementation(async (_, enabled) => {
      const item: ExtensionStatus = { ...local[0]!, enabled, status: 'inactive' }
      local = [item]
      return item
    })
    show(<Plugins/>)
    click('外部 MCP 与插件')
    await waitFor(() => expect(button('添加 MCP')).toBeEnabled())
    click('添加 MCP')
    enter('服务 ID', 'alpha')
    enter(/传输方式/, transport)
    if (transport === 'stdio') {
      enter('可执行命令', 'node')
      enter(/命令参数/, 'C:/Some Path/tool.js\n--flag')
    } else {
      enter('URL', 'https://example.test/mcp')
      enter('访问令牌', 'example-token')
    }
    click('添加')
    await screen.findByText('alpha')
    const server = transport === 'stdio'
      ? { transport, command: 'node', args: ['C:/Some Path/tool.js', '--flag'] }
      : { transport, url: 'https://example.test/mcp', hasBearerToken: true }
    expect(api.extensions.install).toHaveBeenCalledWith(expect.objectContaining({ id: 'mcp:alpha', server }),
      transport === 'stdio' ? undefined : { action: 'set', value: 'example-token' })
    click('停用')
    await screen.findByText('未运行')
    expect(api.extensions.enable).toHaveBeenCalledWith('mcp:alpha', false)
    click('卸载')
    click('确认')
    await waitFor(() => expect(api.extensions.uninstall).toHaveBeenCalledWith('mcp:alpha'))
  })

  it('imports local skills and Cordis manifests and shows live kernel state', async () => {
    const { api, show } = await setup()
    vi.mocked(api.extensions.importLocal).mockResolvedValue(null)
    show(<Plugins/>)
    click('外部 MCP 与插件')
    await waitFor(() => expect(button('导入 SKILL.md')).toBeEnabled())
    click('导入 SKILL.md')
    await waitFor(() => expect(button('导入 JSON')).toBeEnabled())
    click('导入 JSON')
    expect(api.extensions.importLocal).toHaveBeenCalledWith('skill')
    expect(api.extensions.importLocal).toHaveBeenCalledWith('cordis')
    act(() => api.emit('extensions.changed', [{
      builtin: true, enabled: true, status: 'active',
      manifest: { id: 'core', kind: 'cordis', version: '1', name: 'plugin-core', entry: 'core' },
    }]))
    await screen.findByText('plugin-core')
    expect(screen.queryByRole('button', { name: '卸载' })).toBeNull()
  })
})

describe('run history', () => {
  const solving: RunRecord = {
    id: 'solve', startedAt: '2026-01-02T11:00:00Z', source: 'python', name: 'run_python_script', status: 'running', input: { script: 'solve.py' },
  }
  it('preserves events racing the initial snapshot and updates the open drawer without duplicates', async () => {
    const { api, show } = await setup()
    const snapshot = Promise.withResolvers<RunRecord[]>()
    vi.mocked(api.runs.list).mockReturnValue(snapshot.promise)
    show(<Runs/>)
    await waitFor(() => expect(api.runs.list).toHaveBeenCalled())
    act(() => api.emit('runs.changed', solving))
    click(/run_python_script/)
    expect(screen.getByText(/solve\.py/)).toBeInTheDocument()
    click('停止执行')
    expect(api.runs.abort).toHaveBeenCalledWith('solve')
    act(() => api.emit('runs.changed', {
      ...solving, status: 'succeeded', durationMs: 1324, output: { result: 42 },
      usage: { inputTokens: 24, outputTokens: 5, estimatedCost: { amount: 0.003, currency: 'USD' } },
    }))
    snapshot.resolve([solving])
    const drawer = within(screen.getByRole('dialog'))
    await drawer.findByText('0.003 USD')
    expect(drawer.getByText(/"result": 42/)).toBeInTheDocument()
    expect(drawer.queryByRole('button', { name: '停止执行' })).toBeNull()
    click('关闭')
    expect(screen.getAllByText('run_python_script')).toHaveLength(1)
    expect(screen.getAllByText('29')).toHaveLength(2)
  })

  it('shows the success rate of finished runs and averages only recorded durations', async () => {
    const { api, show } = await setup()
    vi.mocked(api.runs.list).mockResolvedValue([
      solving,
      { ...solving, id: 'first', name: 'trial', status: 'succeeded', durationMs: 2000 },
      { ...solving, id: 'second', name: 'trial', status: 'failed', finishedAt: '2026-01-02T11:00:04Z' },
      { ...solving, id: 'other', name: 'interrupted', status: 'aborted' },
    ])
    show(<Runs/>)
    const kpi = (name: string) => screen.getByText(name).parentElement!
    await screen.findByText('33.3%')
    expect(kpi('运行次数')).toHaveTextContent('4')
    expect(kpi('平均耗时')).toHaveTextContent('3.0 s')
    enter('搜索', 'trial')
    expect(kpi('成功率')).toHaveTextContent('50%')
    expect(kpi('运行次数')).toHaveTextContent('2')
    enter('搜索', 'python')
    expect(kpi('成功率')).toHaveTextContent('—')
    expect(kpi('平均耗时')).toHaveTextContent('—')
  })

  it('matches native paths and live outputs and updates the visible totals', async () => {
    const { api, show } = await setup()
    const path = 'C:\\demo\\report.tex'
    const paper: RunRecord = {
      ...solving, id: 'paper', name: 'compile_paper', source: 'compile', input: { files: [path] },
      usage: { inputTokens: 120, outputTokens: 15 },
    }
    vi.mocked(api.runs.list).mockResolvedValue([solving, paper])
    show(<Runs/>)
    await screen.findByText(solving.name)
    enter('搜索', path)
    expect(screen.queryByText(solving.name)).toBeNull()
    expect(screen.getByText(paper.name)).toBeInTheDocument()
    enter('搜索', '  SOLVE.py ')
    expect(screen.getByText(solving.name)).toBeInTheDocument()
    expect(screen.queryByText(paper.name)).toBeNull()
    expect(screen.queryByText('135')).toBeNull()
    enter('搜索', '编译成功')
    expect(screen.getByText('没有符合条件的结果')).toBeInTheDocument()
    expect(button('JSON')).toBeDisabled()
    act(() => api.emit('runs.changed', { ...paper, status: 'succeeded', output: { summary: '编译成功' } }))
    expect(screen.getAllByText('135')).toHaveLength(2)
    enter('搜索', '')
    expect(screen.getByText(solving.name)).toBeInTheDocument()
  })

  it('recovers missed MCP notifications and exports exactly the active query, status and source filters', async () => {
    const { api, show, ui } = await setup()
    const external: RunRecord = { id: 'external', name: 'browse_capabilities', source: 'external-mcp', startedAt: solving.startedAt, status: 'failed', error: 'worker unavailable' }
    vi.mocked(api.runs.list).mockResolvedValue([solving])
    vi.mocked(api.runs.get).mockResolvedValue(external)
    vi.mocked(api.runs.export).mockResolvedValue('audit.json')
    show(<Runs/>)
    await screen.findByText(solving.name)
    act(() => api.emit('mcp.event', { id: 'event', transport: 'stdio', runId: external.id, type: 'error', tool: external.name, timestamp: solving.startedAt }))
    await screen.findByText(external.name)
    enter(/来源/, 'external-mcp')
    enter(/状态/, 'failed')
    enter('搜索', '  Worker  ')
    expect(screen.queryByText(solving.name)).toBeNull()
    click(/browse_capabilities/)
    expect(screen.getByRole('alert')).toHaveTextContent('worker unavailable')
    click('关闭')
    click('JSON')
    await waitFor(() => expect(ui.toast).toHaveBeenCalledWith(expect.stringContaining('audit.json')))
    click('Markdown')
    const filter = { source: 'external-mcp', status: 'failed', query: 'Worker' }
    expect(api.runs.export).toHaveBeenCalledWith(filter, 'json')
    expect(api.runs.export).toHaveBeenCalledWith(filter, 'markdown')
    await waitFor(() => expect(button('Markdown')).toBeEnabled())
  })
})
