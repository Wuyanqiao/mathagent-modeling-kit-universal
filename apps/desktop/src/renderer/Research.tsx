import { useCallback, useEffect, useState } from 'react'
import { BookOpen, ClipboardCheck, FlaskConical, FolderOpen, GitBranch, Link, Plus, Trophy } from 'lucide-react'
import type { JsonObject, KitToolName, McpToolResult, Workspace } from '@modus/shared'
import { callTool, Copy, Modal, Result, useModus } from './ui'

const panels = [
  ['research.experiments', FlaskConical, Experiments],
  ['research.decisions', GitBranch, Decisions],
  ['research.evidence', Link, Evidence],
  ['research.risks', ClipboardCheck, Reviews],
  ['research.literature', BookOpen, Literature],
] as const

export function Research() {
  const { t, l, workspace, workspaces, openWorkspace } = useModus()
  const [tab, setTab] = useState(0)
  const Panel = panels[tab]![2]
  return <div className="page research">
    <div className="row">
      <h1 className="mr-auto">{t('nav.research')}</h1>
      {!!workspaces.length && <select aria-label={t('workspace.recent')} className="max-w-72" value={workspace?.id ?? ''} onChange={e => {
        const selected = workspaces.find(ws => ws.id === e.target.value)
        if (selected) void openWorkspace(selected.path)
      }}>
        <option value="" disabled>{t('workspace.recent')}</option>
        {workspaces.map(ws => <option value={ws.id} key={ws.id}>{ws.name}</option>)}
      </select>}
      <button onClick={() => openWorkspace()}><FolderOpen/>{t('workspace.openFolder')}</button>
    </div>
    <div className="tabs">{panels.map(([key, Icon], i) =>
      <button key={key} onClick={() => setTab(i)} className={tab === i ? 'active' : ''}><Icon/>{t(key)}</button>)}</div>
    {workspace ? <Panel key={workspace.id} ws={workspace}/> : <section className="card stack items-center py-16 text-center">
      <div className="quick-icon"><FolderOpen/></div>
      <h2>{t(panels[tab]![0])}</h2>
      <p className="muted max-w-lg text-balance">{[
        l('选择工作区，查看实验台账、比较基线与改进模型，或记录新的实验。', 'Select a workspace to log trials and compare improved models against their baselines.'),
        l('选择工作区查看待决方案，并将选择依据保存到决策日志。', 'Select a workspace to review pending decisions and record your rationale.'),
        l('选择工作区以追溯论文数据，核查 L1–L4 参数与修改影响。', 'Select a workspace to trace claims, check L1–L4 parameters and assess the impact of edits.'),
        l('从工作区加载模型与论文，运行风险探测、质量门禁及评审。', 'Open a project to run model risk probes, quality gates and paper reviews.'),
        l('选择工作区以应用该项目的联网权限，并将文献保存到 paper/refs.bib。', 'Select a workspace to respect its network permissions and save citations to paper/refs.bib.'),
      ][tab]}</p>
      <button className="primary" onClick={() => openWorkspace()}><FolderOpen/>{t('home.openWorkspace')}</button>
    </section>}
  </div>
}

type Props = { ws: Workspace }

function useResearch(ws: Workspace) {
  const { report } = useModus()
  const [result, setResult] = useState<McpToolResult>()
  const [busy, setBusy] = useState(false)
  const run = useCallback(async (name: KitToolName, args: JsonObject = {}) => {
    setBusy(true)
    setResult(undefined)
    try {
      const r = await callTool(ws.id, name, args)
      setResult(r)
      if (r.isError || r.structuredContent?.ok === false) return
      return r.structuredContent ?? {}
    } catch (e) { report(e) } finally { setBusy(false) }
  }, [ws.id, report])
  return { result, busy, run }
}

function useRecords<T>(ws: Workspace, tool: 'manage_experiments' | 'record_modeling_decision') {
  const { report } = useModus()
  const [rows, setRows] = useState<T[]>([])
  const [version, setVersion] = useState(0)
  const [loading, setLoading] = useState(true)
  const refresh = () => setVersion(n => n + 1)
  useEffect(() => {
    let valid = true
    setLoading(true)
    callTool(ws.id, tool, { action: 'list' }).then(r => {
      const data = r.structuredContent
      if (!valid) return
      if (r.isError) report(data?.error ?? r.content[0])
      else if (Array.isArray(data?.items)) setRows(data.items as T[])
    }, report).finally(() => { if (valid) setLoading(false) })
    return () => { valid = false }
  }, [ws.id, tool, report, version])
  useEffect(() => {
    const off = [
      window.modus.on('mcp.event', e => {
        if (e.tool === tool && (e.type === 'complete' || e.type === 'workspace-changed')) refresh()
      }),
      window.modus.on('workspace.files', e => {
        if (e.workspaceId === ws.id && /EXPERIMENT_LEDGER|decisions\.json|DECISION_LOG/.test(e.relativePath)) refresh()
      }),
      window.modus.on('runs.changed', r => {
        if (r.source === 'agent' && r.workspaceId === ws.id && r.status === 'succeeded' && r.name === tool) refresh()
      }),
    ]
    return () => off.forEach(fn => fn())
  }, [ws.id, tool])
  return { rows, loading, refresh }
}

type Trial = { run_id: string; subproblem: string; model_role: string; method_id: string; metrics: Record<string, number>; constraints_ok: boolean }

function Experiments({ ws }: Props) {
  const { t, l, report } = useModus()
  const { rows, loading, refresh } = useRecords<Trial>(ws, 'manage_experiments')
  const { run, result, busy } = useResearch(ws)
  const [editing, edit] = useState(false)
  const [question, setQuestion] = useState('q1')
  const [metric, setMetric] = useState('')
  const [lower, setLower] = useState(true)
  const trials = rows.filter(row => row.subproblem === question)
  const metrics = [...new Set(trials.flatMap(row => Object.keys(row.metrics)))]
  const key = metric || metrics[0] || ''
  const valid = trials.filter(row => row.constraints_ok !== false && Number.isFinite(row.metrics[key]))
  const best = valid.sort((a, b) => (lower ? 1 : -1) * (a.metrics[key]! - b.metrics[key]!))[0]
  const compare = { subproblem: question, primary_metric: key, lower_is_better: lower }
  return <div className="stack">
    <section className="card stack">
      <div className="row"><h2 className="mr-auto">{t('research.baselines')}</h2>
        <button onClick={refresh}>{t('common.refresh')}</button>
        <button className="primary" onClick={() => edit(true)}><Plus/>{t('research.recordExperiment')}</button></div>
      <div className="row">
        <select value={question} aria-label={t('intake.field.problem_scope')} onChange={e => { setQuestion(e.target.value); setMetric('') }}>
          {[...new Set([question, 'q1', ...rows.map(r => r.subproblem)])].map(q => <option key={q}>{q}</option>)}
        </select>
        <select aria-label={t('research.metrics')} value={key} onChange={e => setMetric(e.target.value)}>
          {!metrics.length && <option value="">{t('research.metrics')}</option>}
          {metrics.map(name => <option key={name}>{name}</option>)}
        </select>
        <select value={lower ? 'min' : 'max'} onChange={e => setLower(e.target.value === 'min')}>
          <option value="min">{l('越低越好', 'Minimize')}</option><option value="max">{l('越高越好', 'Maximize')}</option>
        </select>
        <button disabled={busy || !trials.length} onClick={() => run('manage_experiments', { ...compare, action: 'compare' })}>{l('对比基线', 'Compare baseline')}</button>
      </div>
      {best && <div className="row"><span className="badge"><Trophy/>{t('research.best')}</span>{best.method_id} · {key} {best.metrics[key]}</div>}
      {trials.length ? <div className="overflow-auto"><table>
        <thead><tr><th>ID</th><th>{l('模型角色', 'Role')}</th><th>{l('方法', 'Method')}</th>{metrics.map(name => <th key={name}>{name}</th>)}<th/></tr></thead>
        <tbody>{trials.map(row => <tr key={row.run_id}>
          <td>{row.run_id}</td><td>{row.model_role}</td><td>{row.method_id}</td>
          {metrics.map(name => <td key={name} className={row === best && name === key ? 'success font-bold' : ''}>{row.metrics[name] ?? '—'}</td>)}
          <td>{row.model_role !== 'final' && <button disabled={busy || row.constraints_ok === false} onClick={async () => {
            if (await run('manage_experiments', { ...compare, action: 'promote', run_id: row.run_id })) refresh()
          }}>{l('选为最终方案', 'Promote')}</button>}</td>
        </tr>)}</tbody></table></div> : <p className="muted">{t(loading ? 'common.loading' : 'common.noResults')}</p>}
    </section>
    {!editing && result && <Result result={result}/>}
    {editing && <Modal title={t('research.recordExperiment')} onClose={() => edit(false)}>
      <form className="stack" onSubmit={async e => {
        e.preventDefault()
        const form = new FormData(e.currentTarget)
        const value = (name: string) => String(form.get(name) ?? '').trim()
        try {
          const metrics = JSON.parse(value('metrics'))
          if (!metrics || Array.isArray(metrics) || typeof metrics !== 'object' || !Object.values(metrics).every(Number.isFinite)) throw new Error(t('research.metrics') + ' · JSON')
          if (await run('manage_experiments', {
            action: 'log', metrics, subproblem: value('subproblem'), model_role: value('role'), method_id: value('method'),
            code_file: value('code'), data_file: value('data'), notes: value('notes'), constraints_ok: form.has('feasible'),
            artifacts: value('artifacts').split(',').map(s => s.trim()).filter(Boolean),
          })) { setQuestion(value('subproblem')); setMetric(''); refresh(); edit(false) }
        } catch (error) { report(error) }
      }}>
        <div className="grid2"><label>{l('子问题', 'Subproblem')}<input name="subproblem" required defaultValue={question}/></label>
          <label>{l('角色', 'Role')}<select name="role">{['baseline', 'improved', 'candidate', 'ablation', 'sensitivity', 'observation', 'scenario', 'diagnostic'].map(role => <option key={role}>{role}</option>)}</select></label></div>
        <label>{l('方法', 'Method')}<input name="method" required/></label>
        <label>{t('research.metrics')} · JSON<textarea name="metrics" required placeholder={'{"RMSE": 0.25}'}/></label>
        <div className="grid2"><label>{l('代码路径', 'Code path')}<input name="code"/></label><label>{l('数据路径', 'Data path')}<input name="data"/></label></div>
        <label>{l('产物路径，逗号分隔', 'Artifact paths, comma separated')}<input name="artifacts"/></label>
        <label>{t('agent.note')}<input name="notes"/></label>
        <label><input name="feasible" type="checkbox" defaultChecked/>{l('满足约束', 'Constraints satisfied')}</label>
        {result?.isError && <Result result={result}/>}
        <button className="primary" disabled={busy}>{t('common.save')}</button>
      </form>
    </Modal>}
  </div>
}

type Decision = { id: string; status: string; title: string; question: string; options: {id:string; label:string}[]; chosen?: string; rationale: string; recommended: string }
function Decisions({ ws }: Props) {
  const { t, l } = useModus()
  const { rows, refresh, loading } = useRecords<Decision>(ws, 'record_modeling_decision')
  const { run, result, busy } = useResearch(ws)
  return <div className="stack">
    <form className="card stack" onSubmit={async e => {
      e.preventDefault()
      const form = e.currentTarget
      const data = new FormData(form)
      const options = String(data.get('options')).split('\n').map(v => v.trim()).filter(Boolean).map((label, i) => ({ id: 'opt' + (i + 1), label }))
      if (await run('record_modeling_decision', { action: 'propose', decision_id: String(data.get('id')), title: String(data.get('title')), question: String(data.get('question')), options })) {
        refresh(); form.reset()
      }
    }}>
      <h2>Human Gate · {l('提出决策', 'Propose a decision')}</h2>
      <div className="grid2"><label>ID<input name="id" required placeholder="q1_model"/></label>
        <label>{l('标题', 'Title')}<input name="title" required/></label></div>
      <label>{l('问题', 'Question')}<input name="question" required/></label>
      <label>{l('候选方案，每行一项，首项为建议方案', 'One option per line, recommended option first')}<textarea name="options" required/></label>
      <button className="primary self-start" disabled={busy}>{t('common.add')}</button>
    </form>
    {result?.isError && <Result result={result}/>}
    {!rows.length && <p className="muted">{t(loading ? 'common.loading' : 'common.noResults')}</p>}
    {rows.slice().reverse().map(d => <form key={d.id} className="card stack border-l-4" onSubmit={async e => {
      e.preventDefault()
      const form = new FormData(e.currentTarget)
      if (await run('record_modeling_decision', { action: 'choose', decision_id: d.id, chosen_option: String(form.get('option')), rationale: String(form.get('note')), actor: 'user' })) refresh()
    }}>
      <h3>{d.title} · {d.id}</h3><p>{d.question}</p>
      {d.status === 'decided' ? <p className="success">{d.options.find(o => o.id === d.chosen)?.label ?? d.chosen} · {d.rationale}</p> : <>
        <select name="option" required defaultValue={d.recommended}>{d.options.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}</select>
        <input name="note" required placeholder={l('选择依据', 'Rationale')}/>
        <button disabled={busy}>{t('common.confirm')}</button>
      </>}
    </form>)}
  </div>
}

function Evidence({ ws }: Props) {
  const { t, l } = useModus()
  const { run, result, busy } = useResearch(ws)
  const [changed, setChanged] = useState('')
  const data = result?.structuredContent
  return <div className="stack">
    <section className="card stack">
      <h2>{t('research.evidence')} · {t('research.claims')}</h2>
      <div className="row">
        <button disabled={busy} className="primary" onClick={() => run('manage_evidence', { action: 'audit' })}>{t('research.audit')}</button>
        <button disabled={busy} onClick={() => run('verify_claim_trace', { mode: 'claims' })}>{t('research.claims')}</button>
        <button disabled={busy} onClick={() => run('check_change_impact', { mode: 'consistency' })}>{l('一致性检查', 'Consistency')}</button>
        <button disabled={busy} onClick={() => run('check_change_impact', { mode: 'snapshot' })}>{l('保存快照', 'Save snapshot')}</button>
      </div>
      <div className="row"><div className="flex-1"><input placeholder={l('变更文件路径，逗号分隔', 'Changed paths, comma separated')} value={changed} onChange={e => setChanged(e.target.value)}/></div>
        <button disabled={busy} onClick={() => run('check_change_impact', { mode: 'impact', changed: changed.split(',').map(s => s.trim()).filter(Boolean) })}>{t('research.impact')}</button>
      </div>
    </section>
    {busy && <progress/>}
    {data && <div className="row">{Object.entries(data).map(([key, value]) =>
      typeof value === 'number' || Array.isArray(value) || typeof value === 'boolean'
        ? <span className="badge" key={key}>{key} · {Array.isArray(value) ? value.length : String(value)}</span> : null)}</div>}
    {result && <Result result={result}/>}
  </div>
}

function Reviews({ ws }: Props) {
  const { t, l } = useModus()
  const { run, result, busy } = useResearch(ws)
  const [prompt, setPrompt] = useState('')
  const [job, setJob] = useState(() => sessionStorage.getItem('review.' + ws.id) ?? '')
  const [polling, poll] = useState(false)
  useEffect(() => {
    if (!polling || !job || busy) return
    const timer = setTimeout(async () => {
      const state = await run('review_status', { job_id: job })
      if (state?.status !== 'running') poll(false)
    }, 2500)
    return () => clearTimeout(timer)
  }, [job, busy, polling, run])
  return <div className="stack">
    <section className="card stack">
      <h2>{t('research.quality')}</h2>
      <div className="row">
        <button disabled={busy} onClick={() => run('probe_modeling_risks')}>{t('research.risks')}</button>
        <button disabled={busy} onClick={() => run('run_quality_gate', { stage: 'all' })}>{t('workspace.gateAll')}</button>
        <button disabled={busy} onClick={() => run('vision_check_figure', { mode: 'status' })}>{t('credential.vision')}</button>
        <button disabled={busy} onClick={() => run('verify_claim_trace', { mode: 'eval_judge' })}>{t('research.judge')}</button>
      </div>
    </section>
    <section className="card stack">
      <h2>{t('research.externalReview')}</h2>
      <textarea rows={4} placeholder={l('输入要发送给外部审稿服务的文本与要求，可能产生费用。', 'Enter text and instructions to send to the external reviewer. Charges may apply.')} value={prompt} onChange={e => setPrompt(e.target.value)}/>
      <div className="row">
        <button className="primary" disabled={busy || polling || !prompt.trim()} onClick={async () => {
          const data = await run('review_start', { prompt })
          if (typeof data?.job_id === 'string') {
            setJob(data.job_id); sessionStorage.setItem('review.' + ws.id, data.job_id); poll(true)
          }
        }}>{t('research.externalReview')}</button>
        <div className="flex-1"><input placeholder="Job ID" value={job} disabled={polling} onChange={e => setJob(e.target.value)}/></div>
        <button disabled={busy || !job} onClick={() => polling ? poll(false) : run('review_status', { job_id: job })}>{polling ? l('暂停追踪', 'Pause monitoring') : t('common.refresh')}</button>
      </div>
    </section>
    {busy && <progress/>}{result && <Result result={result}/>}
  </div>
}

type Paper = { title: string; bibtex?: string; authors?: string[]; year?: number; venue?: string; doi?: string; arxiv_id?: string; source?: string }
const sources = { openalex: 'OpenAlex', arxiv: 'arXiv', crossref: 'Crossref', dblp: 'DBLP', semantic_scholar: 'Semantic Scholar', aminer: 'AMiner' }
function citation(paper: Paper, index: number) {
  if (paper.bibtex) return paper.bibtex
  const fields = { title: paper.title, author: paper.authors?.join(' and '), year: paper.year, doi: paper.doi, journal: paper.venue, eprint: paper.arxiv_id }
  const key = (paper.doi || paper.arxiv_id || paper.title).replace(/[^a-zA-Z0-9]/g, '').slice(0, 36) || 'ref' + index
  return '@' + (paper.venue ? 'article' : 'misc') + '{' + key + ',\n' +
    Object.entries(fields).filter(([, value]) => value).map(([name, value]) =>
      '  ' + name + ' = {' + String(value).replace(/[{}]/g, '').replace(/[&%#$&_]/g, c => '\\' + c) + '}').join(',\n') + '\n}'
}

function Literature({ ws }: Props) {
  const { t, l, toast, report } = useModus()
  const { run, result, busy } = useResearch(ws)
  const [query, setQuery] = useState('')
  const [source, setSource] = useState('')
  const [papers, setPapers] = useState<Paper[]>([])
  return <div className="stack">
    <form className="card row" onSubmit={async e => {
      e.preventDefault()
      setPapers([])
      const data = await run('search_literature', { query, max_results: 10, ...(source ? { mode: 'search', providers: [source] } : { mode: 'bibtex' }) })
      if (!data) return
      try {
        const rows = data.items ?? data.results ?? JSON.parse(String(data.stdout))
        if (Array.isArray(rows)) setPapers(rows.filter(p => p?.title))
      } catch { /* Show the original provider diagnostics below. */ }
    }}>
      <div className="flex-1"><input type="search" required value={query} onChange={e => setQuery(e.target.value)} placeholder={l('论文标题或关键词', 'Paper title or keywords')}/></div>
      <select value={source} aria-label={t('runs.source')} onChange={e => setSource(e.target.value)}>
        <option value="">{t('common.all')}</option>
        {Object.entries(sources).map(([id, name]) => <option value={id} key={id}>{name}</option>)}
      </select>
      <button className="primary" disabled={busy}>{t(busy ? 'common.loading' : 'common.search')}</button>
    </form>
    {papers.map((paper, i) => {
      const bibtex = citation(paper, i)
      return <section className="card stack" key={i}>
        <h3>{paper.title}</h3><p>{[paper.authors?.join(', '), paper.year, paper.venue, paper.doi, paper.source].filter(Boolean).join(' · ')}</p>
        <div className="row">BibTeX <Copy text={bibtex}/>
          <button onClick={() => window.modus.workspace.writeText({ workspaceId: ws.id, relativePath: 'paper/refs.bib' }, '\n' + bibtex + '\n', 'append').then(() => toast(t('common.success')), report)}>
            <Plus/>paper/refs.bib
          </button></div>
        <details><summary>{t('common.details')}</summary><pre>{bibtex}</pre></details>
      </section>
    })}
    {result && !papers.length && <><p className="muted">{t('common.noResults')}</p><Result result={result}/></>}
  </div>
}
