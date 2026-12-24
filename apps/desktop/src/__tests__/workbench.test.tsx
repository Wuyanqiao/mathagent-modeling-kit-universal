// @vitest-environment jsdom
/// <reference lib="es2024.promise" />
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import {
  INTAKE_GROUPS, t, type AgentSession, type ApprovalCard, type IntakeAnswers,
  type IntakeChecklist, type IntakeField, type IntakeQuestion, type Workspace,
} from '@modus/shared'
import { App } from '../renderer/App'
import { csvRows } from '../renderer/Inspector'
import { mockApi, pipeline } from './mock'

const project: Workspace = {
  id: 'ws', name: 'Water supply', path: 'D:/Water supply', pinned: false, createdAt: '', lastOpenedAt: '',
}
const session: AgentSession = {
  id: 's', workspaceId: 'ws', model: { kind: 'cli', agent: 'codex' }, policy: 'balanced', title: 'Audit', createdAt: '', updatedAt: '', status: 'running',
}
const button = (name: string) => screen.getByRole('button', { name })
const click = (name: string) => fireEvent.click(button(name))

async function mount() {
  const api = mockApi()
  vi.mocked(api.workspace.chooseDirectory).mockResolvedValue(project.path)
  vi.mocked(api.workspace.open).mockResolvedValue(project)
  vi.mocked(api.kit.call).mockResolvedValue({ content: [], structuredContent: { items: [], total: 0 } })
  render(<App/>)
  await screen.findByText('开始一场比赛')
  return api
}

describe('desktop shell and home', () => {
  it('keeps a release badge when a stale initial snapshot resolves after the announcement', async () => {
    const api = mockApi()
    const snapshot = Promise.withResolvers<{ status: 'idle' }>()
    vi.mocked(api.updater.state).mockReturnValueOnce(snapshot.promise)
    render(<App/>)
    await waitFor(() => expect(api.updater.state).toHaveBeenCalled())
    const asset = { kind: 'nsis', platform: 'win32', arch: 'x64', name: 'Modus.exe', size: 100,
      url: 'https://example.test/Modus.exe', sha256: 'a'.repeat(64) } as const
    await act(async () => {
      api.emit('updater.changed', { status: 'available', asset, manifest: {
        version: 'v0.0.2', semver: '0.0.2', releaseNotes: 'New release', publishedAt: '', assets: [asset],
      } })
      snapshot.resolve({ status: 'idle' })
    })
    expect(button('通知').querySelector('i')).toBeTruthy()
    click('通知')
    click(t('zh-CN', 'updater.available'))
    await screen.findByText('检查更新')
  })

  it('renders the branded composer, quick starts and every page in order', async () => {
    await mount()
    expect(screen.getByAltText('MODUS')).toBeVisible()
    expect(screen.getByRole('textbox')).toHaveAttribute('placeholder', t('zh-CN', 'home.prompt'))
    for (const name of ['新建模任务', '添加附件', '选择模型', '发送', '打开已有工作区', '只做一张图']) expect(screen.queryByText(name, { exact: true }) || button(name)).toBeTruthy()
    const nav = within(screen.getByRole('navigation'))
    const tabs = ['工作台', '研究档案', '图库与公式', '插件市场', '运行记录', '设置']
    expect(nav.getAllByRole('button').map(el => el.textContent)).toEqual(tabs)
    for (const name of tabs.slice(1)) {
      fireEvent.click(nav.getByRole('button', { name }))
      expect(await screen.findByRole('heading', { name, level: 1 })).toBeVisible()
    }
    fireEvent.click(nav.getByRole('button', { name: '工作台' }))
    click('只做一张图')
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('作图工坊')
  })

  it('switches languages and applies native system theme changes, help and window state', async () => {
    const api = await mount()
    click('主题')
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('dark'))
    click('语言')
    expect(await screen.findByText('Start a competition')).toBeVisible()
    click('Help')
    expect(screen.getByRole('dialog')).toHaveTextContent('v0.0.1rc1')
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' })
    click('Maximize')
    expect(api.app.window).toHaveBeenCalledWith('toggle-maximize')
    const info = await api.app.info()
    await act(async () => {
      await api.settings.update({ theme: 'system' })
      api.emit('app.changed', { ...info, isMaximized: true, prefersDark: false })
    })
    expect(button('Restore')).toBeVisible()
    expect(document.documentElement.dataset.theme).toBe('light')
    act(() => api.emit('app.changed', { ...info, platform: 'darwin', prefersDark: true }))
    expect(screen.queryByRole('button', { name: 'Restore' })).toBeNull()
    expect(document.documentElement.dataset.theme).toBe('dark')
    click('Language')
    expect(await screen.findByText('开始一场比赛')).toBeVisible()
  })

  it('sends the chosen model and staged attachment into a new project, with native stop', async () => {
    const api = await mount()
    vi.mocked(api.providers.list).mockResolvedValue([{ id: 'deep', name: 'DeepSeek', provider: 'deepseek',
      models: ['deepseek-chat'], enabled: true, baseUrl: '', capabilities: ['tools'], hasApiKey: true }])
    vi.mocked(api.attachments.choose).mockResolvedValue([{ id: 'csv', mimeType: 'text/csv', size: 20, name: 'points.csv' }])
    vi.mocked(api.workspace.list).mockResolvedValue([project])
    vi.mocked(api.agent.create).mockResolvedValue(session)
    vi.mocked(api.agent.list).mockResolvedValue([session])
    click('添加附件')
    await screen.findByText('points.csv')
    click('选择模型')
    fireEvent.click(await screen.findByText('deepseek-chat'))
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Estimate' } })
    click('发送')
    await waitFor(() => expect(api.agent.send).toHaveBeenCalledWith({
      sessionId: session.id, text: 'Estimate', model: { kind: 'llm', providerId: 'deep', model: 'deepseek-chat' }, attachmentIds: ['csv'],
    }))
    click('停止执行')
    expect(api.agent.abort).toHaveBeenCalledWith('s')
  })
})

function checklist(answers: IntakeAnswers): IntakeChecklist {
  const fields: IntakeField[] = ['preset', 'title', 'problem_scope', 'data_source']
  const questions: IntakeQuestion[] = fields.map(key => ({
    key, type: 'string', group: INTAKE_GROUPS[key === 'data_source' ? 1 : 0]!, required: true,
    label: key, prompt: '', status: answers[key] ? 'supplied' : 'missing', default: null, value: answers[key] ?? null, choices: null,
  }))
  const missing = fields.filter(key => !answers[key])
  return {
    answers, questions, missing, supplied: [], defaulted: [], core_required_fields: fields, ok: true, ready: !missing.length && !!answers.confirmed,
    confirmed: !!answers.confirmed, use_defaults: !!answers.use_defaults, allow_reinit: false, confirmation: {},
    groups: INTAKE_GROUPS.map(id => ({ id, title: id, question_keys: questions.filter(q => q.group === id).map(q => q.key) })),
    preset_info: null, official_rules: null, summary: '', next_action: '', schema_version: 1,
    errors: answers.title === 'invalid' ? [{ field: 'title', code: 'invalid', message: 'Invalid title' }] : [],
  }
}

describe('intake and workspace', () => {
  it('validates a grouped checklist, accepts defaults and requires final confirmation before initialization', async () => {
    const api = await mount()
    vi.mocked(api.kit.presets).mockResolvedValue(Array.from({ length: 23 }, (_, i) => ({
      name: 'Competition ' + i, id: 'p' + i, scene: 'Applied', lang: i > 10 ? 'en' : 'zh', mode: 'latex', recommended_modules: [], recommended_skills: [],
    })))
    vi.mocked(api.kit.checklist).mockImplementation(async answers => checklist(answers))
    vi.mocked(api.workspace.initialize).mockResolvedValue(project)
    click('开始一场比赛')
    expect(await screen.findAllByText(/^Competition /)).toHaveLength(23)
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'p22' } })
    fireEvent.click(screen.getByText('Competition 22'))
    const title = await screen.findByLabelText('赛题或项目标题')
    expect(screen.getByRole('dialog').querySelectorAll('nav button')).toHaveLength(8)
    fireEvent.change(title, { target: { value: 'invalid' } })
    await screen.findAllByText('Invalid title')
    expect(button('核对开工确认单')).toBeDisabled()
    fireEvent.change(title, { target: { value: 'Water' } })
    fireEvent.change(screen.getByLabelText('求解子问题范围'), { target: { value: 'all' } })
    click('下一步')
    fireEvent.change(screen.getByLabelText('赛题与附件数据位置'), { target: { value: 'none' } })
    fireEvent.click(screen.getByLabelText('采用已展示的推荐设置'))
    await waitFor(() => expect(button('核对开工确认单')).toBeEnabled())
    click('核对开工确认单')
    expect(api.workspace.initialize).not.toHaveBeenCalled()
    click('确认并创建工作区')
    await waitFor(() => expect(api.workspace.initialize).toHaveBeenCalledWith(project.path, {
      preset: 'p22', title: 'Water', problem_scope: 'all', data_source: 'none', use_defaults: true, confirmed: true,
    }))
    expect(await screen.findByText('建模进度', { exact: false })).toBeVisible()
  })

  it('restores sessions and handles reasoning, KaTeX, code, tools, human decisions and alerts', async () => {
    const api = await mount()
    vi.mocked(api.agent.list).mockResolvedValue([session])
    click('打开已有工作区')
    await waitFor(() => expect(api.agent.messages).toHaveBeenCalledWith('s'))
    const ids = { sessionId: 's', messageId: 'a' }
    const approval: ApprovalCard = {
      kind: 'human-gate', status: 'pending', id: 'choose', decisionId: 'd1', createdAt: '', sessionId: 's',
      title: 'Choice', description: 'Fit', options: [{ id: 'a', label: 'Linear' }, { id: 'b', label: 'Quadratic' }],
    }
    act(() => {
      api.emit('agent.stream', { ...ids, type: 'reasoning', delta: 'Check units' })
      api.emit('agent.stream', { ...ids, type: 'text', delta: '$x^2$\n\n~~~python\nprint(1)\n~~~' })
      api.emit('agent.stream', { ...ids, type: 'tool', call: { id: 'test', sessionId: 's', name: 'visual', arguments: { color: 'blue' }, status: 'succeeded',
        runId: 'r', startedAt: '', finishedAt: '', result: { content: [{ type: 'image', mimeType: 'image/png', data: 'xyz' }] } } })
      api.emit('agent.stream', { ...ids, type: 'approval', card: approval })
    })
    expect(document.querySelector('.katex')).toBeTruthy()
    fireEvent.click(screen.getByText('推理过程'))
    expect(screen.getByText('Check units')).toBeVisible()
    expect(screen.getByAltText('预览')).toHaveAttribute('src', 'data:image/png;base64,xyz')
    click('复制')
    expect(api.app.copyText).toHaveBeenCalledWith(expect.stringContaining('print(1)'))
    expect(button('同意')).toBeDisabled()
    click('Linear')
    click('同意')
    expect(api.agent.respond).toHaveBeenCalledWith({ cardId: 'choose', approved: true, kind: 'human-gate', optionId: 'a', note: '' })
    act(() => api.emit('mcp.event', { id: 'x', runId: 'm', timestamp: '', transport: 'http', type: 'start', tool: 'external-tool' }))
    click('通知')
    expect(screen.getByText(/external-tool/)).toBeVisible()
  })

  it('browses files, sorts quoted CSV and dispatches delivery tools', async () => {
    expect(csvRows('a,b\r\n"a""b","c,d"\n"two\nlines",1')).toEqual([['a','b'],['a"b','c,d'],['two\nlines','1']])
    const api = await mount()
    vi.mocked(api.workspace.entries).mockResolvedValue([{ kind: 'file', name: 'a.csv', relativePath: 'a.csv', modifiedAt: '' }])
    vi.mocked(api.workspace.preview).mockResolvedValue({ kind: 'csv', text: 'x,y\n2,second\n1,first', truncated: false })
    click('打开已有工作区')
    fireEvent.click(await screen.findByText('文件'))
    fireEvent.click(await screen.findByText('a.csv'))
    fireEvent.click(await screen.findByText('x ↕'))
    expect(screen.getAllByRole('cell')[0]).toHaveTextContent('1')
    click('交付')
    click('运行全部质量门禁')
    await waitFor(() => expect(api.kit.call).toHaveBeenCalledWith(expect.objectContaining({ workspaceId: 'ws', name: 'run_quality_gate', arguments: { stage: 'all' } })))
  })
})

it('uses the selected project for real ledger fields and appends only the selected bibliography entry', async () => {
  const api = await mount()
  vi.mocked(api.kit.call).mockImplementation(async ({ name }) => {
    if (name === 'manage_experiments') return { content: [], structuredContent: { items: [
      { run_id: '1', method_id: 'Base', subproblem: 'q1', model_role: 'baseline', metrics: { loss: 4 } },
      { run_id: '2', method_id: 'Best', subproblem: 'q1', model_role: 'improved', metrics: { loss: 2 } },
    ] } }
    return { content: [], structuredContent: { stdout: JSON.stringify([{ title: 'Genuine title', bibtex: '@article{source}' }]) } }
  })
  click('打开已有工作区')
  await screen.findByText('进度')
  click('研究档案')
  expect(await screen.findByText('最佳方案')).toBeVisible()
  click('对比基线')
  expect(api.kit.call).toHaveBeenCalledWith(expect.objectContaining({ name: 'manage_experiments', arguments: expect.objectContaining({ action: 'compare' }) }))
  for (const tab of ['决策日志', '证据链', '风险探测', '文献检索']) click(tab)
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'modeling' } })
  click('搜索')
  await screen.findByText('Genuine title')
  click('paper/refs.bib')
  expect(api.workspace.writeText).toHaveBeenCalledWith({ workspaceId: 'ws', relativePath: 'paper/refs.bib' }, '\n@article{source}\n', 'append')
})


it('receives live pipeline updates and uses an explicit root when browsing a project', async () => {
  const api = await mount()
  click('打开已有工作区')
  await screen.findByText('赛题分析')
  expect(api.workspace.entries).toHaveBeenCalledWith('ws', '.')
  const progress = pipeline()
  progress.overall_percent = 65
  progress.stages[3].status = 'running'
  progress.stages[3].note = 'Drawing variants'
  act(() => api.emit('workspace.progress', { workspaceId: 'ws', pipeline: progress }))
  expect(screen.getByText('Drawing variants')).toBeVisible()
  expect(screen.getByRole('progressbar')).toHaveAttribute('value', '65')
  click('科研制图')
  fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '30' } })
  click('保存')
  await waitFor(() => expect(api.kit.call).toHaveBeenCalledWith(expect.objectContaining({
    name: 'report_progress', workspaceId: 'ws', arguments: { stage: 'figures', status: 'running', note: 'Drawing variants', percent: 30 },
  })))
})

it('imports dropped bytes, removes drafts and routes live notifications', async () => {
  const api = await mount()
  const file = { id: 'a', name: 'test.csv', mimeType: 'text/csv', size: 2 }
  vi.mocked(api.attachments.add).mockResolvedValue(file)
  fireEvent.drop(screen.getByRole('textbox'), { dataTransfer: { files: [
    { name: file.name, type: file.mimeType, arrayBuffer: async () => new Uint8Array([55,57]).buffer },
  ] } })
  fireEvent.click(await screen.findByText(file.name))
  expect(api.attachments.add).toHaveBeenCalledWith({ name: file.name, mimeType: file.mimeType, bytes: new Uint8Array([55,57]) })
  expect(api.attachments.remove).toHaveBeenCalledWith('a')
  act(() => api.emit('updater.changed', { status: 'error', phase: 'check', message: 'offline' }))
  click('通知')
  click('更新失败')
  await screen.findByText('检查更新')
})

it('handles execution denial and figure selection separately from intake approval', async () => {
  const api = await mount()
  vi.mocked(api.agent.list).mockResolvedValue([session])
  vi.mocked(api.workspace.preview).mockResolvedValue({ kind: 'unsupported', mimeType: 'application/pdf' })
  vi.mocked(api.kit.checklist).mockImplementation(async answers => checklist(answers))
  click('打开已有工作区')
  await waitFor(() => expect(api.agent.messages).toHaveBeenCalledWith('s'))
  const event = { sessionId: 's', messageId: 'm', type: 'approval' } as const
  const card = { createdAt: '', sessionId: 's', status: 'pending', description: 'Review this request', title: 'Analysis' } as const
  act(() => api.emit('agent.stream', { ...event, card: {
    ...card, kind: 'execution', reason: 'python', id: 'exec', tool: 'run_python_script', arguments: { script: 'solve.py' },
  } }))
  click('拒绝')
  expect(api.agent.respond).toHaveBeenCalledWith({ cardId: 'exec', approved: false, note: '' })
  act(() => api.emit('agent.stream', { ...event, card: {
    ...card, kind: 'figure-selection', id: 'figure', target: 'data', candidates: [{ id: '1', label: 'Plot A', previewPath: 'a.png' }],
  } }))
  fireEvent.click(await screen.findByText('Plot A'))
  click('选用此图')
  expect(api.agent.respond).toHaveBeenCalledWith({ cardId: 'figure', approved: true, kind: 'figure-selection', optionId: '1', note: '' })
  const values = { title: 'Water', preset: 'cumcm', problem_scope: 'all', data_source: 'pasted', use_defaults: true }
  act(() => api.emit('agent.stream', { ...event, card: {
    ...card, kind: 'intake', id: 'intake', checklist: checklist(values),
  } }))
  click('核对开工确认单')
  const modal = within(await screen.findByRole('dialog'))
  fireEvent.click(await modal.findByRole('button', { name: '核对开工确认单' }))
  fireEvent.click(modal.getByRole('button', { name: '同意' }))
  await waitFor(() => expect(api.agent.respond).toHaveBeenCalledWith({
    cardId: 'intake', kind: 'intake', approved: true, note: '', intake: { ...values, confirmed: true },
  }))
})
