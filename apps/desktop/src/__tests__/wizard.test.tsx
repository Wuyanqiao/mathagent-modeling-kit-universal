// @vitest-environment jsdom
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import {
  INTAKE_GROUPS, t, type Attachment, type ContestPreset, type IntakeAnswers, type IntakeChecklist,
  type IntakeField, type IntakeQuestion, type Locale, type Workspace,
} from '@modus/shared'
import { Intake, Wizard } from '../renderer/Intake'
import { ModusContext, type UI } from '../renderer/ui'
import { mockApi } from './mock'

const project: Workspace = { id: 'w', path: 'D:\\Projects\\Water', name: 'Water', pinned: false, createdAt: '', lastOpenedAt: '' }
const pdf: Attachment = { id: 'pdf', name: 'problem.pdf', mimeType: 'application/pdf', size: 3 }
const csv: Attachment = { id: 'csv', name: 'observations.csv', mimeType: 'text/csv', size: 3 }
const contests: ContestPreset[] = ['mcm', 'cumcm', 'cumcm-docx', 'huawei', 'mathorcup', 'stats', 'apmcm', 'default-zh'].map(id => ({
  id, name: id === 'default-zh' ? '通用中文论文' : id, scene: 'Practice', mode: id.endsWith('-docx') ? 'docx' : 'latex',
  lang: ['mcm', 'apmcm'].includes(id) ? 'en' : 'zh', recommended_skills: [], recommended_modules: [],
}))
function checklist(answers: IntakeAnswers): IntakeChecklist {
  function field(key: IntakeField, group: number, type: IntakeQuestion['type'], value: IntakeQuestion['value'],
    choices: string[] | null = null): IntakeQuestion {
    return {
      key, group: INTAKE_GROUPS[group]!, type, value: answers[key] ?? value, default: value, choices,
      label: key, prompt: 'No raw follow_preset or auto_cns', status: 'defaulted', required: true,
      choice_labels: Object.fromEntries((choices ?? []).map(key => [key, key])),
    }
  }
  const questions = [
    field('title', 0, 'string', null),
    field('control_mode', 0, 'enum', 'recommended', ['recommended', 'grouped']),
    field('problem_scope', 0, 'string', 'all'),
    field('deliverables', 0, 'string_list', ['paper', 'support_zip'], ['paper', 'support_zip']),
    field('data_source', 1, 'string', null),
    field('solver_stack', 3, 'enum', 'auto', ['auto', 'scipy_highs']),
    field('figure_language', 4, 'enum', 'follow_preset', ['follow_preset', 'en']),
    field('figure_layout', 4, 'enum', 'single_and_multipanel', ['single_and_multipanel', 'multipanel_first']),
    field('figure_reference', 4, 'enum', 'offline_gallery', ['offline_gallery', 'none']),
    field('figure_palette', 4, 'enum', 'auto_cns', ['auto_cns', 'soft']),
    field('visual_profile', 4, 'object', { no_in_figure_suptitle: true }),
  ]
  return {
    answers, questions, missing: [], supplied: [], defaulted: [], core_required_fields: [], ok: true, ready: !!answers.confirmed,
    confirmed: !!answers.confirmed, use_defaults: !!answers.use_defaults, allow_reinit: false, confirmation: {},
    groups: INTAKE_GROUPS.map(id => ({ id, title: id, question_keys: questions.filter(q => q.group === id).map(q => q.key) })),
    preset_info: null, official_rules: { ai_disclosure: 'required_exempt_from_page_limit' }, summary: '', next_action: '',
    schema_version: 1, errors: [],
  }
}

const button = (name: string | RegExp) => screen.getByRole('button', { name })
const click = (name: string | RegExp) => fireEvent.click(button(name))
const enter = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
async function setup(locale: Locale = 'zh-CN', approval = false) {
  const api = mockApi()
  const settings = { ...await api.settings.get(), locale }
  const ui: UI = {
    info: await api.app.info(), settings, t: key => t(locale, key), l: (zh, en) => locale === 'zh-CN' ? zh : en,
    toast: vi.fn(), report: vi.fn(), update: vi.fn(), workspace: undefined, workspaces: [],
    openWorkspace: vi.fn(), studio: vi.fn(), compose: vi.fn(), home: vi.fn(), configure: vi.fn(),
  }
  vi.mocked(api.workspace.defaultDir).mockResolvedValue('D:\\Projects\\')
  vi.mocked(api.workspace.initialize).mockResolvedValue(project)
  vi.mocked(api.kit.presets).mockResolvedValue(contests)
  vi.mocked(api.kit.checklist).mockImplementation(async answers => checklist(answers))
  vi.mocked(api.attachments.choose).mockResolvedValue([pdf])
  vi.mocked(api.attachments.import).mockImplementation(async (_, id) => {
    const file = id === pdf.id ? pdf : csv
    return { ...file, relativePath: 'data/' + file.name }
  })
  const onCreated = vi.fn(), onClose = vi.fn()
  const initial = { preset: 'cumcm', title: 'My_project', problem_scope: 'all', data_source: 'workspace_data' }
  const view = render(<ModusContext.Provider value={ui}>
    {approval ? <Intake approval initial={initial} onBack={onClose} confirm={onCreated}/>
      : <Wizard onClose={onClose} onCreated={onCreated}/>}
  </ModusContext.Provider>)
  if (!approval) await screen.findByText(locale === 'zh-CN' ? '国赛 CUMCM' : 'CUMCM')
  return { api, onCreated, onClose, view, ui }
}

describe('two-page quick start', () => {
  it('offers featured contests, accepts a pasted problem, and starts with recommended settings in a safe child folder', async () => {
    const { api, onCreated } = await setup()
    for (const name of ['国赛 CUMCM', '美赛 MCM/ICM', '华为杯', 'MathorCup', '亚太杯 APMCM', '统计建模']) {
      expect(screen.getByText(name)).toBeVisible()
    }
    expect(button(/国赛 CUMCM/)).toHaveAttribute('aria-pressed', 'true')
    expect(button(/美赛/)).toHaveTextContent(/英文 · LaTeX.*25 页/)
    expect(button('下一步')).toBeDisabled()
    enter('赛题名称', '  ../Water: supply?  ')
    enter('赛题正文', '  Compare costs.  ')
    expect(screen.getByText('D:\\Projects\\-Water- supply-')).toBeVisible()
    click('下一步')
    expect(button(/全自动模式/)).toHaveAttribute('aria-pressed', 'true')
    expect(button('顶刊自动推荐')).toHaveAttribute('aria-pressed', 'true')
    expect(document.querySelectorAll('.quick-sample')).toHaveLength(5)
    expect(button('高级专业设置（选填）')).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText(/请完成必填项/)).toBeNull()
    expect(api.kit.checklist).not.toHaveBeenCalled()
    click('立即开工')
    await waitFor(() => expect(onCreated).toHaveBeenCalledTimes(1))
    const intake = expect.objectContaining({
      preset: 'cumcm', title: '../Water: supply?', problem_scope: 'all', data_source: 'pasted',
      figure_style: 'academic', figure_palette: 'auto_cns', decision_checkpoints: 'milestone_summary', run_mode: 'auto',
      use_defaults: true, confirmed: true,
    })
    expect(api.workspace.initialize).toHaveBeenCalledWith('D:\\Projects\\-Water- supply-', intake)
    expect(api.workspace.chooseDirectory).not.toHaveBeenCalled()
    expect(api.settings.update).toHaveBeenCalledWith({ executionPolicy: 'sprint' })
    expect(onCreated).toHaveBeenCalledWith(project, expect.objectContaining({
      policy: 'sprint', problem: 'Compare costs.', files: [], intake, contest: '国赛 CUMCM', style: '顶刊自动推荐',
    }))
  })

  it('keeps format, location, clicked and dropped attachments through navigation, including an interrupted import', async () => {
    const { api, onCreated, view } = await setup()
    vi.mocked(api.workspace.chooseDirectory).mockResolvedValue('/Users/test/Projects/')
    vi.mocked(api.attachments.add).mockResolvedValue(csv)
    click('Word')
    expect(button(/国赛 CUMCM/)).toHaveTextContent('中文 · Word')
    click('更改位置')
    enter('赛题名称', 'CON')
    await screen.findByText('/Users/test/Projects/-CON')
    click('添加附件')
    await screen.findByText('problem.pdf')
    const file = { name: csv.name, type: csv.mimeType, size: 3, arrayBuffer: async () => new Uint8Array([1,2,3]).buffer }
    fireEvent.drop(button('添加附件'), { dataTransfer: { files: [file] } })
    await screen.findByText('observations.csv')
    expect(api.attachments.add).toHaveBeenCalledWith({ name: csv.name, mimeType: csv.mimeType, bytes: new Uint8Array([1,2,3]) })
    click('下一步')
    click(/关键节点确认/)
    click('Nature 极简顶刊风')
    click('返回')
    expect(screen.getByText('observations.csv')).toBeVisible()
    click('下一步')
    vi.mocked(api.attachments.import)
      .mockResolvedValueOnce({ ...pdf, relativePath: 'data/problem.pdf' })
      .mockRejectedValueOnce(new Error('Out of space'))
    click('立即开工')
    await screen.findByText(/Out of space/)
    expect(api.settings.update).not.toHaveBeenCalled()
    expect(onCreated).not.toHaveBeenCalled()
    click('重试')
    await waitFor(() => expect(onCreated).toHaveBeenCalledTimes(1))
    expect(api.workspace.initialize).toHaveBeenCalledTimes(1)
    expect(api.workspace.initialize).toHaveBeenCalledWith('/Users/test/Projects/-CON', expect.objectContaining({
      preset: 'cumcm-docx', title: 'CON', data_source: 'workspace_data', figure_style: 'nature', figure_palette: 'nature',
      decision_checkpoints: 'key_decisions', run_mode: 'auto',
    }))
    expect(vi.mocked(api.attachments.import).mock.calls).toEqual([['w', 'pdf'], ['w', 'csv'], ['w', 'csv']])
    expect(api.settings.update).toHaveBeenCalledWith({ executionPolicy: 'balanced' })
    expect(onCreated).toHaveBeenCalledWith(project, expect.objectContaining({
      files: [{ ...pdf, relativePath: 'data/problem.pdf' }, { ...csv, relativePath: 'data/observations.csv' }],
    }))
    view.unmount()
    expect(api.attachments.remove).not.toHaveBeenCalled()
  })

  it('searches additional presets and releases only unused attachments', async () => {
    const { api, view } = await setup()
    click('更多赛制')
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'default-zh' } })
    click(/通用中文论文/)
    click('更多赛制')
    expect(button(/通用中文论文/)).toHaveAttribute('aria-pressed', 'true')
    vi.mocked(api.attachments.choose).mockResolvedValue([pdf, csv])
    click('添加附件')
    await screen.findByText(csv.name)
    click('移除 problem.pdf')
    expect(api.attachments.remove).toHaveBeenCalledWith('pdf')
    view.unmount()
    expect(api.attachments.remove).toHaveBeenCalledWith('csv')
    expect(api.attachments.remove).toHaveBeenCalledTimes(2)
    expect(api.workspace.initialize).not.toHaveBeenCalled()
  })

  it('exposes the eight groups only on demand and saves localized multiselect, solver and strict mode choices', async () => {
    const { api, onCreated } = await setup()
    enter('赛题名称', 'Water')
    click('下一步')
    click(/逐步共创对话/)
    click('柔和网格学术风')
    click('高级专业设置（选填）')
    const nav = within(await screen.findByRole('navigation'))
    expect(nav.getAllByRole('button')).toHaveLength(8)
    expect(screen.getByText('全部子问题')).toBeVisible()
    fireEvent.click(screen.getByLabelText('支撑材料压缩包'))
    click(/资源与协作/)
    enter('求解工具', 'scipy_highs')
    click(/5 · 数据图/)
    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveTextContent('跟随赛制默认语言（推荐）')
    expect(dialog).toHaveTextContent('单图与多面板组合自动搭配')
    expect(dialog).not.toHaveTextContent(/follow_preset|single_and_multipanel|offline_gallery|auto_cns|no_in_figure_suptitle/)
    enter('纸面版式约束', '{')
    expect(button('立即开工')).toBeDisabled()
    enter('纸面版式约束', '{}')
    click('高级专业设置（选填）')
    click('立即开工')
    await waitFor(() => expect(onCreated).toHaveBeenCalled())
    expect(api.settings.update).toHaveBeenCalledWith({ executionPolicy: 'strict' })
    expect(api.workspace.initialize).toHaveBeenCalledWith('D:\\Projects\\Water', expect.objectContaining({
      data_source: 'none', solver_stack: 'scipy_highs', decision_checkpoints: 'every_stage', run_mode: 'checkpoint',
      figure_style: 'soft_grid', figure_palette: 'elegant', deliverables: ['paper'], visual_profile: {},
    }))
  })

  it('opens the affected group on failed validation without creating a workspace or changing the policy', async () => {
    const { api } = await setup()
    vi.mocked(api.kit.checklist).mockImplementation(async answers => ({
      ...checklist(answers), ready: false, errors: [{ field: 'solver_stack', code: 'invalid', message: 'Unsupported solver_stack' }],
    }))
    enter('赛题名称', 'Water')
    click('下一步')
    click('立即开工')
    expect(await screen.findByLabelText('求解工具')).toBeVisible()
    expect(screen.getByRole('dialog')).not.toHaveTextContent('solver_stack')
    expect(api.workspace.initialize).not.toHaveBeenCalled()
    expect(api.settings.update).not.toHaveBeenCalled()
  })

  it.each(['zh-CN', 'en-US'] as const)('localizes agent intake review in %s without changing paths or submitted values', async locale => {
    const { ui, onCreated } = await setup(locale, true)
    await screen.findByRole('navigation')
    click(/5 · /)
    const layout = screen.getByLabelText(ui.t('intake.field.figure_layout'))
    expect(layout).toHaveValue('single_and_multipanel')
    expect(layout).not.toHaveTextContent('_')
    fireEvent.change(layout, { target: { value: 'multipanel_first' } })
    await waitFor(() => expect(button(ui.t('intake.review'))).toBeEnabled())
    click(ui.t('intake.review'))
    const review = document.querySelector('.intake-review')
    expect(review).toHaveTextContent('My_project')
    expect(review).toHaveTextContent(ui.l('优先多面板组合图', 'Prefer multi-panel figures'))
    expect(review).toHaveTextContent(ui.l('声明页不计入页数', 'excluded from the page limit'))
    expect(review).not.toHaveTextContent(/multipanel_first|single_and_multipanel|workspace_data|support_zip|ai_disclosure|required_exempt/)
    click(ui.t('agent.approve'))
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(expect.objectContaining({
      title: 'My_project', data_source: 'workspace_data', figure_layout: 'multipanel_first', confirmed: true, use_defaults: true,
    })))
  })
})
