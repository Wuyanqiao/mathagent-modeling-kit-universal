import { useEffect, useMemo, useState } from 'react'
import { ChevronLeft, File, Folder, FolderOpen, Maximize2, Terminal, ZoomIn, ZoomOut } from 'lucide-react'
import type { FilePreview, JsonObject, KitToolName, McpToolResult, Pipeline, PipelineStage, Workspace, WorkspaceEntry } from '@modus/shared'
import { callTool, CodeBlock, Markdown, Modal, Result, useModus } from './ui'

export function Inspector({ workspace }: { workspace: Workspace }) {
  const { t, l, report } = useModus()
  const [tab, setTab] = useState(0)
  const [pipeline, setPipeline] = useState<Pipeline | undefined>(workspace.pipeline)
  const [html, setHtml] = useState('')
  const [revision, setRevision] = useState(0)
  const [stage, setStage] = useState<PipelineStage>()
  const [tasks, setTasks] = useState<McpToolResult>()
  const { workspace: files, on } = window.modus
  const { id } = workspace
  useEffect(() => {
    let valid = true
    files.progress(id).then(data => { if (valid) setPipeline(data) }, report)
    const off = [
      on('workspace.progress', e => { if (e.workspaceId === id) { valid = false; setPipeline(e.pipeline) } }),
      on('workspace.files', e => { if (e.workspaceId === id) setRevision(n => n + 1) }),
    ]
    return () => { valid = false; off.forEach(fn => fn()) }
  }, [id, files, on, report])
  return <aside className="inspector stack">
    <div className="tabs">{[l('进度', 'Progress'), l('文件', 'Files'), l('交付', 'Delivery')].map((name, i) =>
      <button key={name} className={i === tab ? 'active' : ''} onClick={() => setTab(i)}>{name}</button>)}</div>
    {tab === 0 && <div className="stack">
      <h3>{t('workspace.progress')} · {pipeline?.overall_percent ?? 0}%</h3>
      <progress max="100" value={pipeline?.overall_percent ?? 0}/>
      <ol className="stages">{pipeline?.stages.map(s => <li key={s.id} data-status={s.status}>
        <button className="stage-edit" title={t('common.edit')} onClick={() => setStage(s)}>{t(`stage.${s.id}`)}</button>
        <p>{t(`stageStatus.${s.status}`)} · {s.percent}%</p>
        {s.note && <small>{s.note}</small>}
      </li>)}</ol>
      <button onClick={() => callTool(id, 'manage_execution', { action: 'status' }).then(setTasks, report)}>{l('查看执行队列', 'View task queue')}</button>
      {tasks && <Result result={tasks}/>}
      {stage && <StageUpdate id={id} stage={stage} close={() => setStage(undefined)}/>}
    </div>}
    <div hidden={tab !== 1}><Files id={id} revision={revision} pick={setHtml}/></div>
    <div hidden={tab !== 2}><Delivery id={id} html={html} setHtml={setHtml}/></div>
    <div className="row mt-auto">
      <button onClick={() => files.reveal(id).catch(report)}><FolderOpen/>{t('workspace.openFolder')}</button>
      <button onClick={() => files.openTerminal(id).catch(report)}><Terminal/>{t('workspace.openTerminal')}</button>
    </div>
  </aside>
}

function StageUpdate({ id, stage, close }: { id: string; stage: PipelineStage; close: () => void }) {
  const { t, report } = useModus()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<McpToolResult>()
  return <Modal title={t('workspace.progress') + ' · ' + t(`stage.${stage.id}`)} onClose={close}>
    <form className="stack" onSubmit={async event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      setBusy(true)
      try {
        const result = await callTool(id, 'report_progress', {
          stage: stage.id, status: String(data.get('status')), percent: Number(data.get('percent')), note: String(data.get('note')),
        })
        if (result.isError) setError(result)
        else {
          await window.modus.workspace.progress(id)
          close()
        }
      } catch (e) { report(e) } finally { setBusy(false) }
    }}>
      <label>{t('runs.status')}<select name="status" defaultValue={stage.status}>
        {(['pending','running','passed','failed','skipped'] as const).map(s => <option value={s} key={s}>{t(`stageStatus.${s}`)}</option>)}
      </select></label>
      <label>{t('workspace.progress')} (%)<input name="percent" type="number" min={0} max={100} required defaultValue={stage.percent}/></label>
      <label>{t('agent.note')}<textarea name="note" defaultValue={stage.note}/></label>
      {error && <Result result={error}/>}
      <button className="primary" disabled={busy}>{t('common.save')}</button>
    </form>
  </Modal>
}

function Delivery({ id, html, setHtml }: { id: string; html: string; setHtml: (value: string) => void }) {
  const { t, l, report } = useModus()
  const [result, setResult] = useState<McpToolResult>()
  const [running, setRunning] = useState('')
  async function run(tool: KitToolName, args: JsonObject = {}) {
    setRunning(tool)
    setResult(undefined)
    try { setResult(await callTool(id, tool, args)) } catch (e) { report(e) } finally { setRunning('') }
  }
  return <div className="stack">
    <button disabled={!!running} onClick={() => run('compile_paper')}>{t('workspace.compile')}</button>
    <button disabled={!!running} onClick={() => run('export_docx')}>{t('workspace.exportWord')} · OMML</button>
    <label>{l('工作区内的图示路径', 'Diagram path in workspace')}
      <input placeholder="figures/diagram.html" value={html} onChange={e => setHtml(e.target.value)}/></label>
    <button disabled={!!running || !html} onClick={() => run('export_figure_pptx', { html_file: html })}>{t('workspace.exportPptx')}</button>
    <button disabled={!!running} onClick={() => run('run_quality_gate', { stage: 'all' })}>{t('workspace.gateAll')}</button>
    <button disabled={!!running} onClick={() => run('probe_modeling_risks')}>{t('research.risks')}</button>
    {running && <p>{running} · {t('stageStatus.running')}</p>}
    {result && <Result result={result}/>}
  </div>
}

function Files({ id, revision, pick }: { id: string; revision: number; pick: (path: string) => void }) {
  const { t, report } = useModus()
  const files = window.modus.workspace
  const [dir, setDir] = useState('')
  const [entries, setEntries] = useState<WorkspaceEntry[]>([])
  const [file, setFile] = useState('')
  const [wide, setWide] = useState(false)
  useEffect(() => {
    let valid = true
    files.entries(id, dir || '.').then(rows => { if (valid) setEntries(rows) }, report)
    return () => { valid = false }
  }, [id, dir, revision, files, report])
  return <div className="stack">
    <div className="file-list">
      {dir && <button onClick={() => setDir(dir.split(/[\\/]/).slice(0, -1).join('/'))}><ChevronLeft/>{dir}</button>}
      {entries.map(item => <button key={item.relativePath} onClick={() => {
        if (item.kind === 'directory') setDir(item.relativePath)
        else {
          setFile(item.relativePath)
          if (/\.html?$/i.test(item.name)) pick(item.relativePath)
        }
      }}>{item.kind === 'file' ? <File/> : <Folder/>}{item.name}</button>)}
      {!entries.length && <p className="muted">{t('common.noResults')}</p>}
    </div>
    {file && <>
      <div className="row"><b className="break-all">{file}</b>
        <button className="icon" title={t('workspace.preview')} onClick={() => setWide(true)}><Maximize2/></button>
        <button className="icon" title={t('workspace.openFolder')} onClick={() => files.reveal(id, file).catch(report)}><FolderOpen/></button>
      </div>
      <Preview workspaceId={id} path={file} key={file + revision}/>
      {wide && <Modal wide title={file} onClose={() => setWide(false)}><Preview workspaceId={id} path={file}/></Modal>}
    </>}
  </div>
}

export function Preview({ workspaceId, path, compact }: { workspaceId: string; path: string; compact?: boolean }) {
  const { t, l } = useModus()
  const [file, setFile] = useState<FilePreview>()
  const [url, setUrl] = useState('')
  const [error, setError] = useState('')
  const [zoom, setZoom] = useState(1)
  useEffect(() => {
    let valid = true
    let src = ''
    window.modus.workspace.preview({ workspaceId, relativePath: path }).then(data => {
      if (!valid) return
      if (data.kind === 'image' || data.kind === 'pdf') {
        src = URL.createObjectURL(new Blob([new Uint8Array(data.bytes)], { type: data.mimeType }))
        setUrl(src)
      }
      setFile(data)
    }).catch(e => { if (valid) setError(String(e)) })
    return () => { valid = false; if (src) URL.revokeObjectURL(src) }
  }, [workspaceId, path])
  if (error) return <p className="error">{error}</p>
  if (!file) return <p>{t('common.loading')}</p>
  if (file.kind === 'unsupported') return <p>{t('workspace.noPreview')}</p>
  if (file.kind === 'image') return <div className="preview">
    {!compact && <div className="row">
      <button className="icon" title="−" onClick={() => setZoom(Math.max(.25, zoom - .25))}><ZoomOut/></button>
      {Math.round(zoom * 100)}%
      <button className="icon" title="+" onClick={() => setZoom(Math.min(6, zoom + .25))}><ZoomIn/></button>
    </div>}
    <div className="overflow-auto"><img style={{ width: zoom * 100 + '%', maxWidth: 'none' }} alt={path} src={url}/></div>
  </div>
  if (file.kind === 'pdf') return <iframe title={path} src={url}/>
  if (!('text' in file)) return null
  return <div className="preview">
    {file.truncated && <small>{l('内容已截断', 'Truncated preview')}</small>}
    {file.kind === 'csv' ? <Csv text={file.text}/> : file.kind === 'html'
      ? <iframe title={path} sandbox="" srcDoc={file.text}/>
      : /\.md$/i.test(path) ? <Markdown text={file.text}/> : <CodeBlock text={file.text}/>}
  </div>
}

// CSV fields may contain escaped quotes, delimiters and embedded line breaks.
export function csvRows(text: string) {
  const rows: string[][] = []
  let row: string[] = [], value = '', quoted = false
  for (let i = 0; i < text.length; i++) {
    const ch = text[i]
    if (ch === '"') {
      if (quoted && text[i + 1] === '"') { value += ch; i++ }
      else quoted = !quoted
    } else if (!quoted && (ch === ',' || ch === '\n' || ch === '\r')) {
      row.push(value)
      value = ''
      if (ch !== ',') {
        rows.push(row)
        row = []
        if (ch === '\r' && text[i + 1] === '\n') i++
      }
    } else value += ch
  }
  if (row.length || value) rows.push([...row, value])
  return rows
}

function Csv({ text }: { text: string }) {
  const { t } = useModus()
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState({ col: -1, sign: 1 })
  const [page, setPage] = useState(0)
  const [head, ...rows] = useMemo(() => csvRows(text), [text])
  const filtered = rows.filter(r => !query || r.join(' ').toLowerCase().includes(query.toLowerCase()))
  if (sort.col >= 0) filtered.sort((a, b) => sort.sign * (a[sort.col] ?? '').localeCompare(b[sort.col] ?? '', undefined, { numeric: true }))
  return <div className="stack">
    <input type="search" placeholder={t('common.search')} value={query} onChange={e => { setQuery(e.target.value); setPage(0) }}/>
    <div className="overflow-auto"><table><thead><tr>{head?.map((name, col) =>
      <th key={col}><button onClick={() => setSort({ col, sign: col === sort.col ? -sort.sign : 1 })}>{name} ↕</button></th>)}</tr></thead>
      <tbody>{filtered.slice(page * 50, page * 50 + 50).map((row, i) =>
        <tr key={i}>{row.map((s, j) => <td key={j}>{s}</td>)}</tr>)}</tbody></table></div>
    <div className="row"><button disabled={!page} onClick={() => setPage(page - 1)}>←</button>
      {page + 1} / {Math.max(1, Math.ceil(filtered.length / 50))}
      <button disabled={(page + 1) * 50 >= filtered.length} onClick={() => setPage(page + 1)}>→</button></div>
  </div>
}

