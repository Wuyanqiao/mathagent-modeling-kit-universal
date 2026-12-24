import { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, ChevronRight, FileUp, FolderOpen, Paperclip, SlidersHorizontal, X } from 'lucide-react'
import { intakeAnswerLabel, intakeChoiceLabel, intakeDetailsLabel } from '@modus/shared'
import type {
  Attachment, ConfirmedIntake, ContestPreset, ExecutionPolicy, IntakeAnswers, IntakeChecklist, IntakeField,
  IntakeQuestion, TranslationKey, Workspace,
} from '@modus/shared'
import { Modal, useModus, type UI } from './ui'
import './intake.css'

export type WizardDetails = {
  intake: ConfirmedIntake
  policy: ExecutionPolicy
  files: Attachment[]
  problem: string
  contest?: string
  style?: string
}

type Pair = [zh: string, en: string]
type PresetInfo = { name: Pair; summary: Pair }

// Brief hints from the kit's bundled presets. The current edition's rules take priority.
const featured = ['cumcm', 'mcm', 'huawei', 'mathorcup', 'apmcm', 'stats']
const contests: Record<string, PresetInfo> = {
  cumcm: { name: ['国赛 CUMCM', 'CUMCM'], summary: ['正文 ≤ 30 页，摘要独占首页', 'Up to 30 body pages, abstract on page 1'] },
  mcm: { name: ['美赛 MCM/ICM', 'MCM/ICM'], summary: ['总计 ≤ 25 页，含摘要、目录和附录', '25 pages including summary, contents and appendices'] },
  huawei: { name: ['华为杯', 'Huawei Cup'], summary: ['摘要 ≤ 2 页，全文匿名、无页眉', 'Up to 2 summary pages, anonymous, no header'] },
  mathorcup: { name: ['MathorCup', 'MathorCup'], summary: ['正文 ≤ 30 页，第 2 页为目录', 'Up to 30 body pages, contents on page 2'] },
  apmcm: { name: ['亚太杯 APMCM', 'APMCM'], summary: ['正文 ≤ 20 页，另设摘要页和目录', 'Up to 20 body pages, separate summary and contents'] },
  stats: { name: ['统计建模', 'Statistical modeling'], summary: ['论文 ≤ 16,000 字，摘要 ≤ 1 页', '16,000 characters, one-page abstract'] },
}

const otherLimits: Record<string, number> = {
  'mathorcup-bigdata': 30, 'apmcm-zh': 20, diangongbei: 25, wuyi: 20, changsanjiao: 30, dongsansheng: 30,
  huashubei: 20, huazhong: 30, 'default-zh': 30,
}

function presetInfo(p: ContestPreset, { settings, l }: UI) {
  const info = contests[p.id.replace(/-docx$/, '')]
  if (info) return { name: l(...info.name), summary: l(...info.summary) }
  const label = intakeChoiceLabel(settings.locale, 'preset', p.id, { [p.id]: p.name })
  const name = label.replace(/（(?:中文|英文)(?:LaTeX|Word)）$| · (?:English|Chinese) · (?:LaTeX|Word)$/, '')
  const limit = otherLimits[p.id]
  const summary = limit ? l('正文 ≤ ' + limit + ' 页，摘要 ≤ 1 页', 'Up to ' + limit + ' body pages, one-page abstract')
    : ['shuweibei', 'default-en'].includes(p.id) ? l('总计 ≤ 25 页，含目录', '25 pages including contents')
    : (p.scene || name).replaceAll('_', ' ')
  return { name, summary }
}

function projectPath(directory: string, title: string) {
  const sep = directory.includes('\\') ? '\\' : '/'
  const clean = title.trim().replace(/[<>:"/\\|?*\x00-\x1f]+/g, '-').replace(/^\.+/, '').trim()
  const name = Array.from(clean).slice(0, 60).join('').replace(/[ .]+$/, '') || 'Modus'
  const reserved = /^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)/i.test(name)
  return directory.replace(/[/\\]+$/, '') + sep + (reserved ? '-' : '') + name
}

function Presets({ presets, selected, select }: {
  presets: ContestPreset[]; selected: string | undefined; select: (id: string) => void
}) {
  const ui = useModus()
  const { t, l, settings } = ui
  const [expanded, setExpanded] = useState(false)
  const [query, setQuery] = useState('')
  const [word, setWord] = useState(selected?.endsWith('-docx') ?? false)
  const format = (p: ContestPreset) => p.mode.toLowerCase() === 'docx' || p.id.endsWith('-docx') ? 'Word' : 'LaTeX'
  const language = (p: ContestPreset) => p.lang === 'zh' ? l('中文', 'Chinese') : p.lang === 'en' ? l('英文', 'English') : p.lang
  const main: ContestPreset[] = []
  for (const id of featured) {
    const match = presets.find(p => p.id === (word ? id + '-docx' : id)) ?? presets.find(p => p.id === id || p.id === id + '-docx')
    if (match) main.push(match)
  }
  const more = presets.filter(p => !main.includes(p))
  const results = more.filter(p =>
    [p.name, p.scene, p.id, language(p), format(p), intakeChoiceLabel(settings.locale, 'preset', p.id)]
      .join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  const card = (p: ContestPreset) => {
    const { name, summary } = presetInfo(p, ui)
    return <button key={p.id} data-preset={p.id} className="quick-card" aria-pressed={selected === p.id}
      onClick={() => { select(p.id); setWord(format(p) === 'Word') }}>
      <b>{name}</b>
      <span className="quick-format">{language(p)} · {format(p)}</span>
      <small>{summary}</small>
    </button>
  }
  return <section className="quick-section">
    <div className="quick-header">
      <h3><span>1</span>{l('选择竞赛或场景', 'Choose a contest or project')}</h3>
      <small>{l('参考内置规范，请以当届通知为准。', 'Preset guidelines. Check this year’s rules before submitting.')}</small>
      {presets.some(p => p.id.endsWith('-docx')) && <div className="quick-formats">
        {['LaTeX', 'Word'].map((name, i) => <button key={name} aria-pressed={word === !!i} onClick={() => {
          setWord(!!i)
          const id = (selected ?? '').replace(/-docx$/, '') + (i ? '-docx' : '')
          if (presets.some(p => p.id === id)) select(id)
        }}>{name}</button>)}
      </div>}
      {!!main.length && !!more.length && <button className="quick-toggle" aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}>{l('更多赛制', 'More contests')}<ChevronDown/></button>}
    </div>
    {!!main.length && <div className="quick-grid">{main.map(card)}</div>}
    {(expanded || !main.length) && <div className="quick-section">
      <input type="search" aria-label={t('common.search')} placeholder={l('搜索其他竞赛、语言或格式', 'Find other contests, languages or formats')}
        value={query} onChange={e => setQuery(e.target.value)}/>
      <div className="quick-catalog">
        {[...new Set(results.map(language))].map(lang => <section key={lang}>
          <h3>{lang}</h3>
          <div className="quick-grid">{results.filter(p => language(p) === lang).map(card)}</div>
        </section>)}
        {!results.length && <small>{t('common.noResults')}</small>}
      </div>
    </div>}
    {!expanded && !!main.length && more.filter(p => p.id === selected).map(card)}
  </section>
}

const modes = [
  { id: 'sprint', symbol: '🚀', name: ['全自动模式（推荐冲刺）', 'Fully automatic (recommended)'],
    description: ['从读题、建模、写代码、求解、制图到写作、编译和质检，在工作区内自动推进。', 'Read the problem, build models, run code, plot, write, compile and check the paper automatically in your workspace.'],
    checkpoints: 'milestone_summary', run: 'auto' },
  { id: 'balanced', symbol: '⚖️', name: ['关键节点确认（平衡）', 'Confirm key decisions (balanced)'],
    description: ['自动计算和制图，确定核心模型、定稿图表和使用付费服务前先问你。', 'Automate calculations and plots. Check with you before choosing a model, finalizing figures or using paid services.'],
    checkpoints: 'key_decisions', run: 'auto' },
  { id: 'strict', symbol: '💬', name: ['逐步共创对话（严格）', 'Work step by step (strict)'],
    description: ['每一步推导、写入文件和运行脚本前，先与你讨论并确认。', 'Discuss and confirm each derivation, file change and script run with you first.'],
    checkpoints: 'every_stage', run: 'checkpoint' },
] as const

const styles = [
  { id: 'academic', name: ['顶刊自动推荐', 'Automatic journal style'], palette: 'auto_cns', colors: ['#2b77db', '#ee9960', '#36a9a9'] },
  { id: 'soft_grid', name: ['柔和网格学术风', 'Soft academic grid'], palette: 'elegant', colors: ['#6899c1', '#e8ad78', '#99c8e2'] },
  { id: 'nature', name: ['Nature 极简顶刊风', 'Minimal Nature style'], palette: 'nature', colors: ['#164367', '#ce6650', '#298e92'] },
  { id: 'clean_open', name: ['清晰无框现代风', 'Modern open axes'], palette: 'tableau', colors: ['#4778ab', '#e58535', '#5faa64'] },
  { id: 'crisp_dark', name: ['深色高对比风', 'Dark high contrast'], palette: 'vivid_bold', colors: ['#142542', '#dc4f35', '#345dbe'] },
] as const

function ChartSample({ style }: { style: typeof styles[number] }) {
  const [a, b, c] = style.colors
  const dark = style.id === 'crisp_dark', minimal = style.id === 'nature'
  return <svg className="quick-sample" viewBox="0 0 146 76" aria-hidden="true">
    {style.id === 'soft_grid' && [20, 35, 50].map(y => <path key={y} d={'M12 ' + y + 'h124'} stroke="#d5deea"/>)}
    <path d={dark ? 'M12 10H136V65H12Z' : 'M12 10V65H136'} stroke={dark ? a : '#76849b'} fill="none" strokeWidth={dark ? 2 : 1}/>
    {style.id === 'academic' || style.id === 'clean_open'
      ? [18, 31, 26, 45, 38].map((v, i) => <g key={i} transform={'translate(' + (19 + i * 24) + ' 65)'}>
        <rect y={-v} width="7" height={v} fill={a}/><rect x="8" y={-v + 7} width="7" height={v - 7} fill={c}/>
      </g>)
      : <path d="M18 51L41 47L63 51L85 37L108 41L130 30" stroke={a} strokeWidth={minimal ? 1.5 : 2.5} fill="none"/>}
    <polyline points="18,43 41,31 63,37 85,20 108,27 130,14" fill="none" stroke={b} strokeWidth={dark ? 3 : 1.7}/>
    {[[18,43],[41,31],[63,37],[85,20],[108,27],[130,14]].map(([x, y]) =>
      <circle key={x} cx={x} cy={y} r={minimal ? 1.8 : 2.6} fill={b}/>)}
  </svg>
}

const defaultMode = modes[0]
const defaultStyle = styles[0]

export function Wizard({ onCreated, onClose }: {
  onCreated: (ws: Workspace, details: WizardDetails) => void | Promise<void>
  onClose: () => void
}) {
  const ui = useModus()
  const { t, l, settings, report } = ui
  const [presets, setPresets] = useState<ContestPreset[]>()
  const [directory, setDirectory] = useState('')
  const [second, setSecond] = useState(false)
  const [advanced, setAdvanced] = useState(false)
  const [mode, setMode] = useState<typeof modes[number]>(defaultMode)
  const [problem, setProblem] = useState('')
  const [files, setFiles] = useState<Attachment[]>([])
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState<Workspace>()
  const drawer = useRef<HTMLDivElement>(null)
  const staged = useRef(new Set<string>())
  const imported = useRef<Attachment[]>([])
  const mounted = useRef(false)
  const form = useIntake({
    use_defaults: true, control_mode: 'recommended', title: '', problem_scope: 'all', data_source: 'none',
    figure_style: defaultStyle.id, figure_palette: defaultStyle.palette,
    run_mode: defaultMode.run, decision_checkpoints: defaultMode.checkpoints,
  }, second && advanced)
  const { answers, setAnswers, error, setError } = form
  const preset = presets?.find(p => p.id === answers.preset)
  const title = answers.title?.trim() ?? ''
  const path = directory && projectPath(directory, title || l('赛题名称', 'Project title'))
  const style = styles.find(s => s.id === answers.figure_style && s.palette === answers.figure_palette)
  const { attachments, workspace, kit } = window.modus
  const showDrawer = advanced && second && !!form.check
  useEffect(() => {
    if (showDrawer) drawer.current?.scrollIntoView?.({ block: 'start' })
  }, [showDrawer])

  useEffect(() => {
    let active = true
    kit.presets().then(list => {
      if (!active) return
      setPresets(list)
      const first = list.find(p => p.id === 'cumcm') ?? list[0]
      if (first) setAnswers(current => ({ ...current, preset: first.id }))
    }, e => { if (active) setError(String(e)) })
    workspace.defaultDir().then(dir => {
      if (active) setDirectory(current => current || dir)
    }, e => { if (active) setError(String(e)) })
    return () => { active = false }
  }, [kit, workspace, setAnswers, setError])

  useEffect(() => {
    mounted.current = true
    const pending = staged.current
    return () => {
      mounted.current = false
      for (const id of pending) void attachments.remove(id).catch(report)
      pending.clear()
    }
  }, [attachments, report])

  async function addFiles(dropped?: File[]) {
    setBusy(true)
    setError('')
    try {
      const append = (items: Attachment[]) => {
        if (!mounted.current) {
          for (const item of items) void attachments.remove(item.id).catch(report)
          return
        }
        for (const item of items) staged.current.add(item.id)
        setFiles(current => [...current, ...items])
      }
      if (!dropped) append(await attachments.choose())
      else for (const file of dropped) {
        if (!mounted.current) return
        if (file.size > 32 * 1024 * 1024) throw new Error(l('单个附件不得超过 32 MiB', 'Each file must be at most 32 MiB'))
        append([await attachments.add({ name: file.name, mimeType: file.type, bytes: new Uint8Array(await file.arrayBuffer()) })])
      }
    } catch (e) { setError(String(e)) } finally { setBusy(false) }
  }

  function next() {
    setError('')
    setAnswers({ ...answers, title, data_source: files.length ? 'workspace_data' : problem.trim() ? 'pasted' : 'none' })
    setSecond(true)
  }

  async function start() {
    if (!preset || !title || !directory || busy) return
    setBusy(true)
    setError('')
    try {
      const intake = { ...answers, preset: preset.id, title, problem_scope: answers.problem_scope || 'all',
        data_source: answers.data_source || 'none', confirmed: true, use_defaults: true } satisfies ConfirmedIntake
      if (!created && !await form.validate(intake)) { setAdvanced(true); return }
      // Imports consume their staged IDs, so retry from the first failed step.
      const ws = created ?? await workspace.initialize(path, intake)
      setCreated(ws)
      for (const file of files) {
        if (!staged.current.has(file.id)) continue
        imported.current.push(await attachments.import(ws.id, file.id))
        staged.current.delete(file.id)
      }
      await window.modus.settings.update({ executionPolicy: mode.id })
      await onCreated(ws, {
        intake, policy: mode.id, files: imported.current, problem: problem.trim(),
        contest: presetInfo(preset, ui).name,
        style: style ? l(style.name[0], style.name[1]) : intakeChoiceLabel(settings.locale, 'figure_style', intake.figure_style ?? 'academic'),
      })
    } catch (e) { setError(String(e)) } finally { setBusy(false) }
  }

  const ready = !!preset && !!title && !!path
  const startLabel = l('立即开工', 'Start now')
  return <Modal wide title={l('极速开工（新手推荐）', 'Quick start (recommended for beginners)')} onClose={() => { if (!busy) onClose() }}>
    <div className="quick-start">
      <fieldset className="quick-body" key={Number(second)} disabled={busy || !!created}>
        {!second ? <>
          {!presets ? !error && <p>{t('common.loading')}</p> : !presets.length ? <p>{t('common.noResults')}</p>
            : <Presets presets={presets} selected={answers.preset} select={preset => setAnswers({ ...answers, preset })}/>}
          <section className="quick-section">
            <div className="quick-header">
              <h3><span>2</span>{l('赛题与保存位置', 'Problem and location')}</h3>
              <small>{l('附件将复制到项目的 data/ 目录。', 'Files will be copied into the project’s data/ folder.')}</small>
            </div>
            <input aria-label={l('赛题名称', 'Problem title')} placeholder={l('赛题名称，例如「光伏储能优化调度」', 'Problem title, e.g. Solar storage scheduling')}
              maxLength={200} value={answers.title ?? ''} onChange={e => setAnswers({ ...answers, title: e.target.value })}/>
            <div className="quick-sources">
              <button className={'quick-drop' + (dragging ? ' drag' : '')} onClick={() => addFiles()} aria-label={t('home.addAttachment')}
                onDragOver={e => { e.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)}
                onDrop={e => { e.preventDefault(); setDragging(false); if (!busy) void addFiles(Array.from(e.dataTransfer.files)) }}>
                <FileUp/><b>{l('拖放或点击添加赛题与数据', 'Drop files here or click to browse')}</b>
                <small>PDF · Word (DOCX) · {l('图片', 'Images')} · CSV · XLSX</small>
              </button>
              <textarea rows={3} value={problem} aria-label={l('赛题正文', 'Problem text')} onChange={e => setProblem(e.target.value)}
                placeholder={l('也可以直接在这里粘贴题目或数据…', 'Or paste the problem or data here…')}/>
            </div>
            {!!files.length && <div className="row quick-files">{files.map(file => <button key={file.id}
              aria-label={l('移除 ', 'Remove ') + file.name} onClick={() => {
                staged.current.delete(file.id)
                setFiles(list => list.filter(item => item.id !== file.id))
                void attachments.remove(file.id).catch(report)
              }}><Paperclip/>{file.name}<X/></button>)}</div>}
            <div className="row quick-path"><FolderOpen/><span title={path}>{path || l('选择保存位置', 'Select a destination')}</span>
              <button onClick={() => workspace.chooseDirectory().then(dir => {
                if (dir) { setDirectory(dir); setError('') }
              }, report)}>{l('更改位置', 'Change location')}</button>
            </div>
          </section>
        </> : <>
          <section className="quick-section">
            <div className="quick-header"><h3><span>3</span>{l('选择运行模式', 'Choose how to work')}</h3>
              <small>{l('开工后可在对话框中切换。', 'You can switch modes in chat.')}</small>
            </div>
            <div className="quick-grid">{modes.map(item => <button key={item.id} className="quick-card quick-mode" aria-pressed={mode === item}
              onClick={() => { setMode(item); setAnswers({ ...answers, run_mode: item.run, decision_checkpoints: item.checkpoints }) }}>
              <span aria-hidden="true">{item.symbol}</span><b>{l(item.name[0], item.name[1])}</b>
              <small>{l(item.description[0], item.description[1])}</small>
            </button>)}</div>
          </section>
          <section className="quick-section">
            <div className="quick-header"><h3><span>4</span>{l('选择图表风格', 'Choose a chart style')}</h3>
              <small>{l('默认自动匹配顶刊配色与学术版式。', 'Journal colors and academic layout are matched automatically.')}</small>
            </div>
            <div className="quick-grid quick-styles">{styles.map(item => <button className="quick-card" key={item.id} aria-pressed={style === item}
              onClick={() => {
                const next = { ...answers, figure_style: item.id, figure_palette: item.palette }
                delete next.figure_style_family
                delete next.figure_colors
                setAnswers(next)
              }}><ChartSample style={item}/><b>{l(item.name[0], item.name[1])}</b></button>)}</div>
          </section>
          <div className="quick-section" ref={drawer}>
            <button className="quick-advanced" data-wizard-advanced aria-expanded={advanced} onClick={() => setAdvanced(!advanced)}>
              <SlidersHorizontal/>{l('高级专业设置（选填）', 'Advanced settings (optional)')}<ChevronDown/>
            </button>
            {advanced && <IntakeEditor form={form} wizard/>}
          </div>
        </>}
      </fieldset>
      <footer className="wizard-footer">
        {error && <p role="alert" className="error">{error}</p>}
        {second && form.invalid && !advanced && <p role="alert" className="error">
          {l('请展开高级专业设置，修正格式错误。', 'Open advanced settings to fix the highlighted format error.')}
        </p>}
        <div className="row">
          <small>{second ? l('第 2 步，共 2 步', 'Step 2 of 2') : l('第 1 步，共 2 步', 'Step 1 of 2')}</small>
          <small className="quick-picked">{preset && intakeChoiceLabel(settings.locale, 'preset', preset.id, { [preset.id]: preset.name })}{second && ' · ' + title}</small>
          {second ? <>
            <button disabled={busy || !!created} onClick={() => { setError(''); setSecond(false) }}>{t('common.back')}</button>
            <button className="primary" disabled={busy || !ready || form.invalid || (advanced && form.validating)}
              aria-label={created && !busy ? t('common.retry') : startLabel} onClick={start}>
              {busy ? t('common.loading') : created ? t('common.retry') : '🚀 ' + startLabel}
            </button>
          </> : <button className="primary" data-wizard-next disabled={!ready || busy} onClick={next}>{t('common.next')}<ChevronRight/></button>}
        </div>
      </footer>
    </div>
  </Modal>
}

const display = (v: unknown) => v == null ? '' : Array.isArray(v) ? v.join(', ') : typeof v === 'object' ? JSON.stringify(v) : String(v)

const hints: Partial<Record<IntakeField, TranslationKey>> = {
  data_source: 'intake.dataHint', data_copy_policy: 'intake.copyHint', decision_checkpoints: 'intake.checkpointHint',
  figure_style_family: 'intake.styleHint', template_path: 'intake.templateHint',
}

function normalize(q: IntakeQuestion, raw: string) {
  switch (q.type) {
    case 'boolean': return raw === 'true'
    case 'integer': return Number(raw)
    case 'string_list': return raw.split(/[,，\n]/).map(s => s.trim()).filter(Boolean)
    case 'object': return JSON.parse(raw)
    case 'path_or_object': return raw.trim().startsWith('{') ? JSON.parse(raw) : raw
    default: return raw
  }
}

function useIntake(initial: IntakeAnswers, live: boolean) {
  const { t } = useModus()
  const [answers, setAnswers] = useState<IntakeAnswers>({ ...initial, confirmed: false, use_defaults: initial.use_defaults ?? true })
  const [check, setCheck] = useState<IntakeChecklist>()
  const [index, setIndex] = useState(0)
  const [drafts, setDrafts] = useState<Partial<Record<IntakeField, string>>>({})
  const [invalidFields, setInvalid] = useState<Partial<Record<IntakeField, boolean>>>({})
  const [validating, setValidating] = useState(false)
  const [error, setError] = useState('')
  const kit = window.modus.kit
  const request = useRef(0)
  useEffect(() => {
    if (!live) return
    const id = ++request.current
    setValidating(true)
    const timer = setTimeout(() => {
      kit.checklist(answers).then(data => {
        if (id === request.current) { setCheck(data); setValidating(false) }
      }, e => {
        if (id === request.current) { setError(String(e)); setValidating(false) }
      })
    }, 180)
    return () => { ++request.current; clearTimeout(timer) }
  }, [live, answers, kit])

  function edit(q: IntakeQuestion, value: string) {
    setError('')
    setDrafts(prev => ({ ...prev, [q.key]: value }))
    const next = { ...answers }
    try {
      if (!value) delete next[q.key]
      else Object.assign(next, { [q.key]: normalize(q, value) })
      if (q.key === 'figure_style') delete next.figure_style_family
      if (q.key === 'figure_palette' && value !== 'custom') delete next.figure_colors
      if (q.key === 'template_mode' && value === 'preset') delete next.template_path
      if (q.key === 'control_mode' && value !== 'history') delete next.history_from
      setInvalid(prev => ({ ...prev, [q.key]: false }))
      setAnswers(next)
    } catch { setInvalid(prev => ({ ...prev, [q.key]: true })) }
  }

  async function validate(intake: ConfirmedIntake) {
    ++request.current
    setValidating(false)
    const data = await kit.checklist(intake)
    if (data.ready && !data.errors.length) return true
    setCheck(data)
    const group = data.groups.findIndex(g => g.question_keys.some(key =>
      data.missing.includes(key) || data.errors.some(e => e.field === key)))
    setIndex(Math.max(0, group))
    setError(t('intake.invalid'))
    return false
  }

  const invalid = Object.values(invalidFields).some(Boolean)
  const questions = check?.questions.filter(q => q.applicable !== false) ?? []
  const missing = check?.missing.filter(key => String(key) !== 'confirmed') ?? []
  const errors = check?.errors.filter(e => e.field !== 'confirmed') ?? []
  const blocked = validating || missing.length > 0 || errors.length > 0 || invalid
  return { answers, setAnswers, check, index, setIndex, drafts, invalidFields, validating, error, setError,
    edit, validate, questions, missing, errors, invalid, blocked }
}

type Form = ReturnType<typeof useIntake>
const wizardFields = new Set<IntakeField>(['preset', 'title', 'data_source', 'run_mode', 'decision_checkpoints'])
const specialChoices: Partial<Record<IntakeField, string[]>> = {
  problem_scope: ['all', '1,2'], data_source: ['workspace_data', 'pasted', 'none'], contest_year: ['preset'],
}

function IntakeInput({ q, form }: { q: IntakeQuestion; form: Form }) {
  const { t, l, settings } = useModus()
  const [custom, setCustom] = useState(false)
  const answer = (value: unknown) => intakeAnswerLabel(settings.locale, q, value)
  const choice = (value: string) => intakeChoiceLabel(settings.locale, q.key, value, q.choice_labels)
  const label = t(`intake.field.${q.key}`)
  const edit = (value: string) => form.edit(q, value)
  const current = form.answers[q.key] ?? q.value
  const value = display(current)
  const attrs = { value, 'aria-label': label,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => edit(e.target.value) }
  const choices = q.type === 'boolean' ? ['true', 'false'] : q.choices?.map(String)
  const special = specialChoices[q.key]
  if (q.type === 'string_list' && choices?.length) {
    const selected = Array.isArray(current) ? current : []
    return <div className="intake-options" role="group" aria-label={label}>
      {choices.map(key => <label key={key}>
        <input type="checkbox" checked={selected.includes(key)} onChange={e =>
          edit((e.target.checked ? [...selected, key] : selected.filter(item => item !== key)).join(','))}/>
        {choice(key)}
      </label>)}
    </div>
  }
  if (choices && (q.type === 'enum' || q.type === 'boolean')) return <select {...attrs}>
    <option value="">{answer(q.default) || '—'}</option>
    {choices.map(key => <option value={key} key={key}>{choice(key)}</option>)}
  </select>
  if (special) {
    const keys = [...new Set([...special, ...Object.keys(q.choice_labels ?? {})])]
    const free = custom || (!!value && !keys.includes(value))
    return <>
      <select aria-label={label} value={free ? 'custom' : value} onChange={e => {
        const other = e.target.value === 'custom'
        setCustom(other)
        edit(other ? '' : e.target.value)
      }}>
        <option value="">—</option>
        {keys.map(key => <option value={key} key={key}>{choice(key)}</option>)}
        <option value="custom">{l('自行填写', 'Custom value')}</option>
      </select>
      {free && <input {...attrs} aria-label={l('自行填写', 'Custom') + ' · ' + label} value={keys.includes(value) ? '' : value}/>}
    </>
  }
  if (q.type === 'object' || q.type === 'path_or_object') {
    return <>
      {current && typeof current === 'object' && Object.keys(current).length > 0 && <small>{answer(current)}</small>}
      <textarea {...attrs} rows={2} value={form.drafts[q.key] ?? (typeof current === 'string' ? current : '')}
        placeholder={q.type === 'object' ? l('可选，使用 JSON 格式', 'Optional JSON settings') : l('文件路径或 JSON', 'File path or JSON')}/>
    </>
  }
  return <input {...attrs} value={form.drafts[q.key] ?? value} type={q.type === 'integer' ? 'number' : 'text'}
    placeholder={answer(q.default) || (q.type === 'string_list' ? l('多项请用逗号分隔', 'Separate items with commas') : '')}/>
}

function IntakeEditor({ form, wizard = false }: { form: Form; wizard?: boolean }) {
  const { t, l, settings, report } = useModus()
  const { answers, check, index, setIndex, questions, missing, errors, invalidFields } = form
  if (!check) return form.error ? <button onClick={() => {
    form.setError(''); form.setAnswers({ ...answers })
  }}>{t('common.retry')}</button> : <p>{t('common.loading')}</p>
  const group = check.groups[index]
  const message = (text: string) => /\w_\w/.test(text) || (settings.locale === 'en-US' && /\p{Script=Han}/u.test(text))
    ? l('请检查这项设置是否与其他选择相符。', 'Check that this setting is compatible with your other choices.') : text
  const visible = questions.filter(q => q.group === group?.id && !(wizard && wizardFields.has(q.key)))
  return <div className="stack">
    <div className="intake-grid">
      <nav className="stack" data-wizard-groups aria-label={t('intake.title')}>{check.groups.map((g, i) => {
        const count = g.question_keys.filter(key => missing.includes(key) || invalidFields[key] || errors.some(e => e.field === key)).length
        return <button key={g.id} className={i === index ? 'active' : ''} aria-pressed={i === index} onClick={() => setIndex(i)}>
          <span>{i + 1} · {t(`intake.group.${g.id}`)}</span>
          {count ? <small className="error">{count}</small> : <Check/>}
        </button>
      })}</nav>
      <section className="stack intake-fields" key={index}>
        {visible.sort((a,b) => Number(!!b.required_without_default) - Number(!!a.required_without_default)).map(q => {
          const hint = hints[q.key]
          const problem = errors.find(e => e.field === q.key)
          const recommended = intakeAnswerLabel(settings.locale, q, q.default)
          return <div className="intake-field" key={q.key}>
            <b>{t(`intake.field.${q.key}`)}{q.required_without_default && ' *'}</b>
            {hint && <small>{t(hint)}</small>}
            <IntakeInput q={q} form={form}/>
            {q.key === 'data_source' && <button onClick={() =>
              window.modus.workspace.chooseDirectory().then(p => { if (p) form.edit(q, p) }, report)}>
              <FolderOpen/>{t('common.open')}</button>}
            {invalidFields[q.key] ? <small className="error">{l('请输入有效的 JSON', 'Enter valid JSON')}</small>
              : problem ? <small className="error">{message(problem.message)}</small>
              : missing.includes(q.key) ? <small className="error">{l('请填写此项', 'Complete this field')}</small>
              : recommended && recommended !== '—' && <small>{l('推荐', 'Suggested')} · {recommended}</small>}
          </div>
        })}
        {answers.control_mode === 'history' && index === 0 && <button onClick={() => window.modus.workspace.chooseDirectory().then(path => {
          if (path) form.setAnswers({ ...answers, history_from: path })
        }, report)}>{answers.history_from ?? t('intake.history')}</button>}
        {!visible.length && <small>{l('当前项目无需额外设置。', 'No additional settings for this project.')}</small>}
      </section>
    </div>
    {errors.filter(e => !questions.some(q => q.key === e.field) || (wizard && wizardFields.has(e.field as IntakeField)))
      .map((e, i) => <small className="error" key={i}>{message(e.message)}</small>)}
  </div>
}

export function Intake({ initial, onBack, confirm, approval = false }: {
  initial: IntakeAnswers; onBack: () => void; confirm: (value: ConfirmedIntake) => Promise<void>; approval?: boolean
}) {
  const { t, settings } = useModus()
  const [review, setReview] = useState(false)
  const [busy, setBusy] = useState(false)
  const form = useIntake(initial, !review)
  const { check, answers, setAnswers, questions, index, setIndex, setError } = form
  async function submit() {
    setBusy(true)
    setError('')
    try {
      const intake = { ...answers, confirmed: true } as ConfirmedIntake
      if (await form.validate(intake)) await confirm(intake)
      else setReview(false)
    } catch (e) { setError(String(e)) } finally { setBusy(false) }
  }
  return <div className="stack">
    {review && check ? <section className="intake-review">
      <h3>{t('intake.review')}</h3>
      {check.groups.map(g => <div key={g.id}>
        <h3>{t(`intake.group.${g.id}`)}</h3>
        {questions.filter(q => q.group === g.id).map(q => <p key={q.key}>
          <span>{t(`intake.field.${q.key}`)}</span>
          <b>{intakeAnswerLabel(settings.locale, q, q.value ?? answers[q.key]) || '—'}</b>
        </p>)}
      </div>)}
      {check.official_rules && <details><summary>{t('intake.field.contest_context')}</summary>
        <pre>{intakeDetailsLabel(settings.locale, check.official_rules)}</pre></details>}
    </section> : <>
      <IntakeEditor form={form}/>
      <div className="row">
        <label><input type="checkbox" checked={!!answers.use_defaults} onChange={e => setAnswers({ ...answers, use_defaults: e.target.checked })}/>{t('intake.defaults')}</label>
        <label><input type="checkbox" checked={!!answers.allow_reinit} onChange={e => setAnswers({ ...answers, allow_reinit: e.target.checked })}/>{t('intake.reinitialize')}</label>
      </div>
    </>}
    {form.error && <p className="error">{form.error}</p>}
    <div className="row justify-end">
      <button disabled={busy} onClick={() => review ? setReview(false) : index ? setIndex(index - 1) : onBack()}>{t('common.back')}</button>
      {!review && check && index < check.groups.length - 1 && <button onClick={() => setIndex(index + 1)}>{t('common.next')}</button>}
      {review ? <button className="primary" disabled={busy} onClick={submit}>{t(busy ? 'common.loading' : approval ? 'agent.approve' : 'intake.confirm')}</button>
        : <button className="primary" disabled={!check || form.blocked || !!form.error} onClick={() => setReview(true)}>{t('intake.review')}</button>}
    </div>
  </div>
}
