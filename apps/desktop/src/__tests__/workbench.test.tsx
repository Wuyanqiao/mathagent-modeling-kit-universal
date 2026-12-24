// @vitest-environment jsdom
/// <reference lib="es2024.promise" />
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import {
  INTAKE_GROUPS, inferDefaultModelProfile, t, type AgentSession, type ApprovalCard, type IntakeAnswers,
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
    expect(screen.getByRole('dialog')).toHaveTextContent('v0.0.1rc2')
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
  it.each(['zh-CN', 'en-US'] as const)('renders localized options, suggestions and review values in %s', async locale => {
    const api = await mount()
    const label = (key: Parameters<typeof t>[1]) => t(locale, key)
    await act(async () => { await api.settings.update({ locale }) })
    vi.mocked(api.kit.presets).mockResolvedValue([
      { name: 'Contest', id: 'cumcm', scene: 'Applied', lang: 'zh', mode: 'latex', recommended_modules: [], recommended_skills: [] },
    ])
    vi.mocked(api.kit.checklist).mockImplementation(async answers => {
      const check = checklist({ ...answers, title: 'My_project', problem_scope: 'all', data_source: 'workspace_data' })
      check.official_rules = { ai_disclosure: 'required_exempt_from_page_limit', context: { mode: 'practice' } }
      check.questions.find(q => q.key === 'data_source')!.choice_labels = { workspace_data: 'workspace_data' }
      check.questions.push({
        key: 'figure_layout', group: INTAKE_GROUPS[0], type: 'enum', required: true, status: 'defaulted',
        label: '', prompt: '', choices: ['single_and_multipanel', 'multipanel_first'],
        default: 'single_and_multipanel', value: 'multipanel_first',
      })
      return check
    })
    click(label('home.startContest'))
    await screen.findByRole('button', { name: /CUMCM/ })
    fireEvent.change(screen.getByLabelText(locale === 'zh-CN' ? '赛题名称' : 'Problem title'), { target: { value: 'My_project' } })
    click(label('common.next'))
    click(locale === 'zh-CN' ? '高级专业设置（选填）' : 'Advanced settings (optional)')
    const select = await screen.findByRole('combobox', { name: label('intake.field.figure_layout') })
    expect(select).toHaveValue('multipanel_first')
    expect(select).not.toHaveTextContent('_')
    expect(select).toHaveTextContent(locale === 'zh-CN' ? '优先多面板组合图' : 'Prefer multi-panel figures')
    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveTextContent('My_project')
    expect(dialog).not.toHaveTextContent(/multipanel_first|single_and_multipanel|workspace_data|ai_disclosure|required_exempt/)
  })

  it('starts full-auto in a new workspace with the configured model and the imported problem exactly once', async () => {
    const api = await mount()
    const model = { kind: 'llm', providerId: 'deep', model: 'deepseek-chat' } as const
    await act(async () => { await api.settings.update({ defaultModel: model }) })
    vi.mocked(api.kit.presets).mockResolvedValue(Array.from({ length: 23 }, (_, i) => ({
      name: 'Competition ' + i, id: 'p' + i, scene: 'Applied', lang: i > 10 ? 'en' : 'zh', mode: 'latex', recommended_modules: [], recommended_skills: [],
    })))
    vi.mocked(api.kit.checklist).mockImplementation(async answers => checklist(answers))
    vi.mocked(api.workspace.initialize).mockResolvedValue(project)
    const problem = { id: 'pdf', name: 'question.pdf', mimeType: 'application/pdf', size: 123 }
    vi.mocked(api.attachments.choose).mockResolvedValue([problem])
    vi.mocked(api.attachments.import).mockResolvedValue({ ...problem, relativePath: 'data/question.pdf' })
    const started = { ...session, model, policy: 'sprint' } as const
    vi.mocked(api.agent.create).mockResolvedValue(started)
    vi.mocked(api.agent.list).mockResolvedValue([started])
    click('开始一场比赛')
    expect(await screen.findAllByRole('button', { name: /^Competition / })).toHaveLength(23)
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'p22' } })
    fireEvent.click(screen.getByText('Competition 22'))
    fireEvent.change(screen.getByLabelText('赛题名称'), { target: { value: 'Water supply' } })
    fireEvent.change(screen.getByLabelText('赛题正文'), { target: { value: 'Optimize water supply.' } })
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: '添加附件' }))
    await screen.findByText(problem.name)
    click('下一步')
    click('立即开工')
    await waitFor(() => expect(api.agent.send).toHaveBeenCalledOnce())
    expect(api.workspace.chooseDirectory).not.toHaveBeenCalled()
    expect(api.workspace.initialize).toHaveBeenCalledWith('D:/ModusProjects/Water supply', expect.objectContaining({
      preset: 'p22', title: 'Water supply', problem_scope: 'all', data_source: 'workspace_data', use_defaults: true, confirmed: true,
    }))
    expect(api.attachments.import).toHaveBeenCalledWith('ws', 'pdf')
    expect(api.settings.update).toHaveBeenLastCalledWith({ executionPolicy: 'sprint' })
    expect(api.agent.create).toHaveBeenCalledWith({ workspaceId: 'ws', title: project.name, model })
    expect(api.agent.send).toHaveBeenCalledWith({ sessionId: 's', text: expect.any(String), model, attachmentIds: ['pdf'] })
    const prompt = vi.mocked(api.agent.send).mock.calls[0]![0].text
    for (const fragment of ['全自动', 'data/question.pdf', 'Optimize water supply.', 'Python', '科研图表', '编译', '质量门禁']) {
      expect(prompt).toContain(fragment)
    }
    expect(await screen.findByText('建模进度', { exact: false })).toBeVisible()
    expect(screen.getByLabelText('运行模式')).toHaveValue('sprint')
  })

  it('preserves a ready kickoff through model setup and starts it only after Send', async () => {
    const api = await mount()
    vi.mocked(api.kit.presets).mockResolvedValue([
      { name: 'Contest', id: 'cumcm', scene: 'Applied', lang: 'zh', mode: 'latex', recommended_modules: [], recommended_skills: [] },
    ])
    vi.mocked(api.kit.checklist).mockImplementation(async answers => checklist(answers))
    vi.mocked(api.workspace.initialize).mockResolvedValue(project)
    click('开始一场比赛')
    await screen.findByText('国赛 CUMCM')
    fireEvent.change(screen.getByLabelText('赛题名称'), { target: { value: 'Reservoir' } })
    click('下一步')
    click('立即开工')
    const cta = await screen.findByRole('button', { name: '去配置模型即可开工' })
    expect(api.agent.create).not.toHaveBeenCalled()
    const text = (screen.getByRole('textbox') as HTMLTextAreaElement).value
    expect(text).toContain('Reservoir')
    fireEvent.click(cta)
    await screen.findByText('添加模型服务')
    vi.mocked(api.providers.list).mockResolvedValue([{ id: 'local', provider: 'ollama', name: 'Ollama', enabled: true,
      models: ['qwen3'], hasApiKey: false, baseUrl: 'http://localhost', capabilities: [] }])
    click('工作台')
    await screen.findByText('qwen3')
    expect(screen.getByRole('textbox')).toHaveValue(text)
    expect(api.agent.send).not.toHaveBeenCalled()
    vi.mocked(api.agent.create).mockResolvedValue(session)
    click('发送')
    await waitFor(() => expect(api.agent.send).toHaveBeenCalledWith({
      sessionId: 's', text, model: { kind: 'llm', providerId: 'local', model: 'qwen3' }, attachmentIds: [],
    }))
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
  await waitFor(() => expect(modal.getByRole('button', { name: '核对开工确认单' })).toBeEnabled())
  fireEvent.click(modal.getByRole('button', { name: '核对开工确认单' }))
  fireEvent.click(modal.getByRole('button', { name: '同意' }))
  await waitFor(() => expect(api.agent.respond).toHaveBeenCalledWith({
    cardId: 'intake', kind: 'intake', approved: true, note: '', intake: { ...values, confirmed: true },
  }))
})

it('applies the selected effort on Home and sends an explicit off override in the active session', async () => {
  const api = mockApi()
  const model = { kind: 'llm', providerId: 'remote', model: 'gpt-5.2' } as const
  const profile = inferDefaultModelProfile('openai', model.model)
  profile.displayName = 'Research'
  profile.reasoning.tiers.push({ level: 'custom', apiValue: '8192' })
  vi.mocked(api.providers.list).mockResolvedValue([{ id: 'remote', provider: 'openai', name: 'Test',
    enabled: true, hasApiKey: true, capabilities: ['reasoning'], baseUrl: '', models: [profile.id], modelProfiles: [profile] }])
  const active = { ...session, model, status: 'idle' } as const
  vi.mocked(api.workspace.list).mockResolvedValue([project])
  vi.mocked(api.agent.create).mockResolvedValue(active)
  vi.mocked(api.agent.list).mockResolvedValue([active])
  await api.settings.update({ defaultModel: model })
  render(<App/>)
  await screen.findByText('Research')
  expect(screen.getByLabelText('思考深度')).toHaveValue('medium')
  click('思考：开')
  expect(screen.queryByLabelText('思考深度')).toBeNull()
  click('思考：关')
  fireEvent.change(screen.getByLabelText('思考深度'), { target: { value: 'custom' } })
  fireEvent.change(screen.getByLabelText('运行模式'), { target: { value: 'sprint' } })
  await waitFor(() => expect(api.settings.update).toHaveBeenLastCalledWith({ executionPolicy: 'sprint' }))
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Analyze' } })
  click('发送')
  await waitFor(() => expect(api.agent.send).toHaveBeenCalledWith({
    sessionId: 's', text: 'Analyze', model, attachmentIds: [], thinking: { enabled: true, level: 'custom' },
  }))
  await screen.findByText('建模进度', { exact: false })
  expect(screen.getByLabelText('运行模式')).toHaveValue('sprint')
  expect(screen.getByLabelText('思考深度')).toHaveValue('custom')
  click('思考：开')
  fireEvent.change(screen.getByLabelText('运行模式'), { target: { value: 'strict' } })
  await waitFor(() => expect(api.settings.update).toHaveBeenLastCalledWith({ executionPolicy: 'strict' }))
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Next' } })
  click('发送')
  await waitFor(() => expect(api.agent.send).toHaveBeenLastCalledWith({
    sessionId: 's', text: 'Next', model, attachmentIds: [], thinking: { enabled: false },
  }))
  expect(api.agent.create).toHaveBeenCalledOnce()
})

it('shows the Python setup shortcut for missing packages, starts once and hides it after setup', async () => {
  const api = mockApi()
  vi.mocked(api.runtime.doctor).mockResolvedValueOnce([{ component: 'python', status: 'ready', details: { missing: ['numpy'] } }])
    .mockResolvedValue([{ component: 'python', status: 'ready', details: { missing: [] } }])
  const setup = Promise.withResolvers<[]>()
  vi.mocked(api.runtime.setup).mockReturnValue(setup.promise)
  render(<App/>)
  const label = '使用清华镜像一键配置 Python 环境'
  fireEvent.click(await screen.findByText(label))
  await waitFor(() => expect(api.runtime.setup).toHaveBeenCalledWith('initialize'))
  expect(api.runtime.configure).toHaveBeenCalledWith({ source: 'auto', mirror: 'tsinghua' })
  expect(screen.getByRole('heading', { name: 'Python 与依赖环境' })).toBeVisible()
  await act(async () => setup.resolve([]))
  click('工作台')
  await waitFor(() => expect(screen.queryByText(label)).toBeNull())
  expect(api.runtime.setup).toHaveBeenCalledOnce()
})

it('routes native tray clicks and notifications to the requested session, settings and a clean Home', async () => {
  const api = await mount()
  vi.mocked(api.agent.list).mockResolvedValue([session])
  vi.mocked(api.workspace.list).mockResolvedValue([project])
  act(() => api.emit('app.navigate', { page: 'session', sessionId: session.id }))
  await waitFor(() => expect(api.agent.messages).toHaveBeenCalledWith(session.id))
  expect(screen.getByLabelText('会话')).toHaveValue(session.id)
  expect(screen.queryByLabelText('思考深度')).toBeNull()
  act(() => api.emit('app.navigate', { page: 'updates' }))
  await screen.findByText('检查更新')
  act(() => api.emit('app.navigate', { page: 'new-task' }))
  expect(screen.getByText('开始一场比赛')).toBeVisible()
  expect(screen.getByRole('textbox')).toHaveValue('')
})

it('limits the global banner to verified updates and dismisses only the current version', async () => {
  const api = await mount()
  const asset = { kind: 'nsis', platform: 'win32', arch: 'x64', name: 'Modus.exe', size: 100,
    url: 'https://example.test/Modus.exe', sha256: 'b'.repeat(64) } as const
  const manifest = { version: 'v0.0.3', semver: '0.0.3', publishedAt: '', assets: [asset], releaseNotes: '' }
  const ready = { status: 'ready', verified: true, asset, manifest, path: 'Modus.exe' } as const
  act(() => api.emit('updater.changed', { status: 'verifying', asset, manifest }))
  expect(screen.queryByText('立即安装并覆盖重启')).toBeNull()
  act(() => api.emit('updater.changed', ready))
  expect(screen.getByText(/MODUS v0.0.3/)).toBeVisible()
  click('运行记录')
  click('立即安装并覆盖重启')
  await waitFor(() => expect(api.updater.install).toHaveBeenCalledOnce())
  click('关闭更新提示')
  act(() => api.emit('updater.changed', ready))
  expect(screen.queryByText('立即安装并覆盖重启')).toBeNull()
  act(() => api.emit('updater.changed', { ...ready, manifest: { ...manifest, version: 'v0.0.4' } }))
  expect(screen.getByText(/MODUS v0.0.4/)).toBeVisible()
})

it('persists the project root, tray and login behavior and update download preference', async () => {
  const api = await mount()
  click('设置')
  click('外观与语言')
  await screen.findByDisplayValue('D:/ModusProjects')
  click('更改位置')
  await screen.findByDisplayValue(project.path)
  expect(api.settings.update).toHaveBeenCalledWith({ defaultWorkspaceDir: project.path })
  fireEvent.click(screen.getByLabelText('关闭窗口时留在状态栏'))
  await waitFor(() => expect(screen.getByLabelText('开机自动启动')).toBeEnabled())
  fireEvent.click(screen.getByLabelText('开机自动启动'))
  await waitFor(() => expect(screen.getByLabelText('开机自动启动')).toBeChecked())
  expect(api.settings.update).toHaveBeenCalledWith({ closeToTray: false })
  expect(api.settings.update).toHaveBeenCalledWith({ launchAtLogin: true })
  click('软件更新')
  const toggle = await screen.findByLabelText('发现新版本后自动后台下载并校验')
  expect(toggle).toBeChecked()
  fireEvent.click(toggle)
  click('保存')
  await waitFor(() => expect(api.settings.update).toHaveBeenLastCalledWith({ updates: { autoCheck: true, autoDownload: false } }))
})
