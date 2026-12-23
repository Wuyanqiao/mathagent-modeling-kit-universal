import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, Check, FolderOpen, ImageUp, Send, WandSparkles, ZoomIn } from 'lucide-react'
import type { Workspace } from '@modus/shared'
import { Modal, Result, useModus } from './ui'
import { importFile, queryKit, saveText, useAction, useCatalogue, useQuery, type Recipe } from './figures'
import { RecipeDetail } from './Gallery'
import { StyleSample, useStyle } from './Palettes'
import script from './plot.py?raw'
import './figures.css'

const chartTypes = {
  line: ['折线图', 'Line'], bar: ['分组柱状图', 'Grouped bar'], scatter: ['散点图', 'Scatter'],
  area: ['面积图', 'Area'], lollipop: ['棒棒糖图', 'Lollipop'], heatmap: ['热力图', 'Heatmap'],
  box: ['箱线图', 'Box'], violin: ['小提琴图', 'Violin'],
} as const
type Chart = keyof typeof chartTypes
type Candidate = { index: number; label: string; files: Record<string, string> }
type Group = { figure: string; authorized: boolean; valid: boolean; variants: Candidate[]; selected?: number; errors: string[] }
type Draft = {
  ws: Workspace; path: string; source: string; variants: Candidate[]; columns: { x: string; y: string[]; rows: number }
}
interface Advice {
  questions: string[]
  candidates: { id: string; eligible: boolean; reason: string; caveat: string; panels: string[] }[]
}

function Consultation({ draft, goal, close }: { draft: Draft; goal:string; close: () => void }) {
  const { l, t } = useModus()
  const [y, setY] = useState(draft.columns.y[0]!)
  const { value, status } = useQuery(draft.path + y, () => queryKit<Advice>('figure_studio', {
    action:'consult', include_images:true, payload:{
      data:draft.source, figure:'fig_' + draft.path.split('/').at(-1),
      brief:{ x:draft.columns.x, y, ...(goal && { goal }) },
    },
  },draft.ws))
  return <Modal title={l('数据适用性检查','Check chart suitability')} wide onClose={close}>
    <div className="stack">
      <div className="row">
        <strong>X · {draft.columns.x}</strong>
        <label>{l('检查 Y 列','Check Y column')}
          <select value={y} onChange={e => setY(e.target.value)}>
            {draft.columns.y.map(v => <option key={v}>{v}</option>)}
          </select>
        </label>
      </div>
      {status || value && <>
        {value.data.questions.map(note => <p key={note}>{note}</p>)}
        <div className="grid2">
          {value.data.candidates.filter(item => item.eligible).map(item => <article key={item.id} className="card stack">
            <h3>{item.id}</h3><p>{item.reason}</p><p>{item.panels.join(' · ')}</p><small>{item.caveat}</small>
          </article>)}
        </div>
        {!!value.images.length && <>
          <h3>{l('套件示意图，使用模拟数据', 'Kit examples using synthetic data')}</h3>
          <div className="fig-shelf">{value.images.map((src,i) => <img className="fig-preview" src={src} alt={l('示意图','Example') + ' ' + (i+1)} key={i}/>)}</div>
        </>}
        <details><summary>{t('common.details')}</summary><Result result={value.result}/></details>
      </>}
    </div>
  </Modal>
}
const sampleData = 'Year,Series A,Series B\n2021,15,18\n2022,21,19\n2023,24,28\n2024,29,26\n2025,38,32'

function FigurePreview({ ws, path, label }: { ws: Workspace; path: string; label: string }) {
  const { l } = useModus()
  const [zoom, enlarge] = useState(false)
  const [url, setUrl] = useState('')
  const { value, status } = useQuery(ws.id + path, async () => {
    const content = await window.modus.workspace.preview({ workspaceId: ws.id, relativePath: path })
    if (content.kind !== 'image' && content.kind !== 'pdf') throw new Error(path)
    return content
  })
  useEffect(() => {
    if (!value) return
    const next = URL.createObjectURL(new Blob([new Uint8Array(value.bytes)], { type: value.mimeType }))
    setUrl(next)
    return () => URL.revokeObjectURL(next)
  }, [value])
  const image = value?.kind === 'pdf' ? <iframe className="fig-frame" title={label} src={url}/> :
    <img className="fig-preview" src={url || undefined} alt={label}/>
  return status || <>
    {image}<button className="icon fig-zoom" aria-label={l('放大', 'Enlarge')} onClick={() => enlarge(true)}><ZoomIn size={16}/></button>
    {zoom && <Modal wide title={label} onClose={() => enlarge(false)}>{image}</Modal>}
  </>
}

function Candidates({ variants, selected, ws, select, disabled }: {
  variants: Candidate[]; selected: number; ws: Workspace; select: (index: number) => void; disabled: boolean
}) {
  const { t, l } = useModus()
  return <div className="fig-candidates">{variants.map(({ index, label, files }) => {
    const path = files.png || files.svg || files.jpg || files.jpeg || files.webp || files.pdf
    return <article key={index} className={'stack card fig-candidate' + (selected === index ? ' chosen' : '')}>
      <h3>{index} · {label}</h3>
      {path ? <FigurePreview ws={ws} path={path} label={label}/> : <span>{l('无可用预览', 'Preview unavailable')}</span>}
      <button aria-pressed={selected === index} disabled={disabled || !path}
        className={selected === index ? 'primary' : ''} onClick={() => select(index)}>
        {selected === index ? <><Check size={14}/>{l('已选用', 'Selected')}</> : t('agent.selectCandidate')}
      </button>
    </article>
  })}</div>
}

function ProjectCandidates({ ws }: { ws: Workspace }) {
  const { t, l, toast } = useModus()
  const { run, busy } = useAction()
  const [revision, refresh] = useState(0)
  const { value, status } = useQuery(ws.id + revision, () => queryKit<{ groups: Group[] }>('select_figure_variant', {}, ws))
  const groups = value?.data.groups.filter(g => g.authorized) ?? []
  async function promote(group: Group, index: number) {
    const res = await queryKit<{ promoted_files: string[] }>('select_figure_variant',
      { figure_name: group.figure, choice: String(index) }, ws)
    toast(res.data.promoted_files.join(' · '))
    refresh(revision + 1)
  }
  return <div className="stack">
    <div className="row"><span className="muted">{l('仅列出确认单授权的图。选稿会更新 figures 内的同名文件。', 'Only authorized figures are listed. Choosing a variant updates the corresponding files in figures.')}</span>
      <button disabled={busy} onClick={() => refresh(revision + 1)}>{t('common.refresh')}</button>
    </div>
    {status || (!groups.length && t('common.noResults'))}
    {groups.map(group => <div className="stack" key={group.figure}>
      <h3>{group.figure}</h3>
      {group.errors.map(message => <span key={message} className="error">{message}</span>)}
      <Candidates variants={group.variants} selected={group.selected ?? 0} ws={ws}
        disabled={busy || !group.valid} select={index => void run(() => promote(group,index))}/>
    </div>)}
  </div>
}

async function execute(ws: Workspace, path: string, args: string[]) {
  const { data } = await queryKit<{ stdout: string }>('run_python_script', {
    script: path + '/plot.py', args, timeout_seconds: 120,
  }, ws)
  return data.stdout.trim()
}

export function Studio({ recipe }: { recipe: string }) {
  const { t, l, workspace, openWorkspace, compose, home, toast, report } = useModus()
  const { controls, layout, colors, palette, persist } = useStyle()
  const { run, busy } = useAction()
  const [mode, switchMode] = useState<'quick'|'project'>('quick')
  const [file, setFile] = useState<File>()
  const input = useRef<HTMLInputElement>(null)
  const [paste, setPaste] = useState('')
  const [title, setTitle] = useState('')
  const [x, setX] = useState('')
  const [y, setY] = useState('')
  const recipes = useCatalogue<Recipe>('recipes')
  const [id, setId] = useState(recipe)
  const current = recipes.value?.find(item => item.id === id)
  const [details, view] = useState(false)
  const [types, setTypes] = useState<Chart[]>()
  const base = current?.group && Object.hasOwn(chartTypes, current.group) ? current.group as Chart : undefined
  const recommended: Chart[] = base ? [base, base === 'line' ? 'bar' : 'line'] : ['line', 'bar', 'scatter']
  const charts = types ?? recommended
  const [draft, setDraft] = useState<Draft>()
  const [advice, consult] = useState(false)
  const [example, preview] = useState(false)
  const imported = useRef<{ file:File; workspaceId:string; source:string } | undefined>(undefined)
  const [chosen, select] = useState(0)
  const [exports, setExports] = useState<Record<string,string>>({})
  const hasData = Boolean(file || paste.trim())
  const chartLabel = (kind: Chart) => l(chartTypes[kind][0], chartTypes[kind][1])
  const config = { recipe: id, title, x: x.trim(), y: y.split(/[,，]/).map(v => v.trim()).filter(Boolean), layout, palette, colors, charts }
  async function generate(agent: boolean) {
    const ws = workspace ?? await openWorkspace()
    if (!ws) return
    persist()
    const path = 'studio/chart_' + crypto.randomUUID().slice(0, 12)
    let source: string
    if (file) {
      source = imported.current?.file === file && imported.current.workspaceId === ws.id
        ? imported.current.source : await importFile(ws,file)
      imported.current = { file, workspaceId:ws.id, source }
    } else {
      source = path + (paste.split(/\r?\n/,1)[0]?.includes('\t') ? '/data.tsv' : '/data.csv')
      await saveText(ws,source,paste)
    }
    if (agent) {
      compose(l('请核对数据列及适用条件，按以下配置作图。如指定配方，请先用 get_figure_recipe 获取完整实现并据实适配。',
        'Validate the data columns and assumptions. Plot with these settings. If a recipe is specified, fetch its full implementation with get_figure_recipe and adapt it to the data.') +
        '\n' + JSON.stringify({ source, ...config }, null, 2), ws)
      return
    }
    await saveText(ws, path + '/plot.json', JSON.stringify({ source, ...config }, null, 2))
    await saveText(ws, path + '/plot.py', script)
    const columns = JSON.parse(await execute(ws,path,['render'])) as Draft['columns']
    const variants = charts.map((chart, index) => ({ index:index+1, label:chartLabel(chart), files:{ png:path + '/' + (index+1) + '.png' } }))
    setDraft({ ws, path, source, variants, columns })
    select(0)
    setExports({})
  }
  async function save(format: string) {
    if (!draft || !chosen) return
    const key = chosen + format
    const saved = exports[key] || await execute(draft.ws,draft.path,['export',String(chosen),format])
    setExports({ ...exports, [key]: saved })
    toast(saved)
    await window.modus.workspace.reveal(draft.ws.id, saved)
  }
  function clearDraft() { setDraft(undefined); select(0) }
  return <div className="page figures">
    <div className="row fig-heading">
      <div className="row"><button className="icon" onClick={home} aria-label={t('common.back')}><ArrowLeft size={17}/></button><h1>{t('gallery.studio')}</h1></div>
      <button disabled={busy} title={workspace?.path} onClick={() => { clearDraft(); void openWorkspace() }}><FolderOpen size={16}/>{workspace?.name || t('home.openWorkspace')}</button>
    </div>
    <div className="tabs">
      <button className={mode === 'quick' ? 'active' : ''} onClick={() => switchMode('quick')}>{t('home.singleFigure')}</button>
      <button className={mode === 'project' ? 'active' : ''} onClick={() => switchMode('project')}>{l('项目候选图选稿','Project variants')}</button>
    </div>
    {mode === 'project' ? workspace ? <ProjectCandidates ws={workspace}/> : <button onClick={() => openWorkspace()}>{t('home.openWorkspace')}</button> :
      <div className="stack">
        <fieldset className="grid2 fig-form" disabled={busy} onChange={clearDraft}>
          <div className="card stack">
            <div className="row"><h2>01 · {t('common.import')}</h2>
              <input type="file" hidden ref={input} accept=".csv,.xlsx,.xls,.xlsm" onChange={e => {
                if (e.target.files?.[0]) setFile(e.target.files[0])
                e.target.value = ''
              }}/>
              <button onClick={() => input.current?.click()}><ImageUp size={15}/>CSV / Excel</button>
              <button onClick={() => { clearDraft(); setFile(undefined); setPaste(sampleData) }}>{l('载入示例', 'Load example')}</button>
            </div>
            {file ? <div className="row"><strong>{file.name}</strong><button onClick={() => { clearDraft(); setFile(undefined) }}>{t('common.remove')}</button></div> :
              <label>{t('gallery.paste')}<textarea className="fig-data" rows={6} spellCheck={false} value={paste}
                onChange={e => setPaste(e.target.value)} placeholder={sampleData}/></label>}
            <span className="muted">{l('首行为列名，支持逗号或制表符。Excel 读取第一张表，留空时使用首列 X 和其余数值列 Y。',
              'Include headers. Use CSV, tab-separated text or the first Excel sheet. Defaults to the first X column and all other numeric Y columns.')}</span>
            <div className="grid2">
              <label>{l('X 列名', 'X column')}<input value={x} onChange={e => setX(e.target.value)}/></label>
              <label>{l('Y 列名，逗号分隔', 'Y columns, comma-separated')}<input value={y} onChange={e => setY(e.target.value)}/></label>
            </div>
            <label>{l('图标题', 'Chart title')}<input value={title} onChange={e => setTitle(e.target.value)}/></label>
          </div>
          <div className="card stack">
            <div className="row fig-heading">
              <h2>02 · {t('gallery.layouts')} · {t('gallery.palettes')}</h2>
              <button disabled={!colors.length} onClick={() => preview(true)}>{l('预览样图','Preview style')}</button>
            </div>
            {controls}
            {recipes.status}
            <label>{t('gallery.recipes')}<select value={id} onChange={e => { setId(e.target.value); setTypes(undefined) }}>
              <option value="">{l('按列快速作图', 'Quick plot by column')}</option>
              {recipes.value?.map(item => <option key={item.id} value={item.id}>{item.id} · {l(item.name, item.en)}</option>)}
            </select></label>
            {current && <div className="row"><span className="muted">{current.needs}</span><button onClick={() => view(true)}>{t('gallery.code')}</button></div>}
            <h3>{t('gallery.compare')}</h3>
            <div className="row">{(Object.keys(chartTypes) as Chart[]).map(kind =>
              <button key={kind} className={charts.includes(kind) ? 'fig-picked' : ''} aria-pressed={charts.includes(kind)}
                onClick={() => { clearDraft(); setTypes(charts.includes(kind) ? charts.filter(c => c !== kind) : [...charts, kind]) }}>
                {chartLabel(kind)}
              </button>)}</div>
            <p className="muted">{l('快速作图只使用上方选中的基础图型。完整配方和专用统计图可发送至工作台适配。',
              'Quick plots use the chart types selected above. Send full recipes and specialized statistical plots to the workbench for adaptation.')}</p>
          </div>
        </fieldset>
        <div className="row fig-actions">
          <span className="muted">{l('数据、脚本与草稿保存到工作区 studio 文件夹', 'Inputs, script and drafts are saved under studio in the workspace')}</span>
          <button disabled={busy || !hasData || !colors.length} onClick={() => run(() => generate(true))}><Send size={15}/>{t('gallery.send')}</button>
          <button className="primary" disabled={busy || !hasData || !charts.length || !colors.length} onClick={() => run(() => generate(false))}>
            <WandSparkles size={16}/>{busy ? t('common.loading') : l('生成候选图', 'Generate plots')}
          </button>
        </div>
        {draft && workspace?.id === draft.ws.id && <>
          <div className="row">
            <h2>03 · {t('gallery.compare')}</h2>
            <span className="muted">{draft.columns.rows} {l('行','rows')} · X = {draft.columns.x} · Y = {draft.columns.y.join(', ')}</span>
            <button onClick={() => consult(true)}>{l('数据适用性检查','Check chart suitability')}</button>
            <button className="icon" title={draft.path} onClick={() => window.modus.workspace.reveal(draft.ws.id, draft.path).catch(report)}><FolderOpen size={15}/></button>
          </div>
          <Candidates variants={draft.variants} ws={draft.ws} selected={chosen} select={select} disabled={busy}/>
          {advice && <Consultation draft={draft} goal={title || current?.when || ''} close={() => consult(false)}/>}
          <div className="row fig-actions">
            <span>{chosen ? t('common.export') + ' · ' + chosen : t('agent.selectCandidate')}</span>
            {['pdf', 'png', 'svg', 'pptx'].map(format =>
              <button key={format} disabled={busy || !chosen} onClick={() => run(() => save(format))}>
                {exports[chosen + format] && <Check size={14}/>}{format.toUpperCase()}
              </button>)}
            <small className="muted">{l('PPTX 保留整图为高清图像。', 'PPTX embeds the high-resolution plot as a picture.')}</small>
          </div>
        </>}
        {current && details && <RecipeDetail recipe={current} close={() => view(false)}/>}
        {example && <Modal title={l('预览样图','Preview style')} onClose={() => preview(false)}>
          <div className="stack"><StyleSample layout={layout} colors={colors} palette={palette}/></div>
        </Modal>}
      </div>}
  </div>
}
