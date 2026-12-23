import { useEffect, useMemo, useRef, useState } from 'react'
import { CheckCircle2, ChevronRight, Clock, Coins, Download, History, ListChecks, RefreshCw, Square } from 'lucide-react'
import { matchesRunQuery, RUN_SOURCES, type RunFilter, type RunRecord, type RunSource, type RunStatus } from '@modus/shared'
import { Copy, Modal, useModus } from './ui'
import { useAction } from './management'

const statuses: RunStatus[] = ['running', 'succeeded', 'failed', 'aborted']

function elapsed(record: RunRecord, now = NaN) {
  if (record.durationMs !== undefined) return record.durationMs
  const end = record.finishedAt ? Date.parse(record.finishedAt) : record.status === 'running' ? now : NaN
  return Math.max(0, end - Date.parse(record.startedAt))
}

function duration(ms: number) {
  if (!Number.isFinite(ms)) return '—'
  if (ms < 1000) return ms + ' ms'
  if (ms < 60_000) return (ms / 1000).toFixed(1) + ' s'
  const hours = Math.floor(ms / 3600000)
  return (hours ? hours + ' h ' : '') + Math.floor(ms / 60000 % 60) + ' m ' + Math.floor(ms / 1000 % 60) + ' s'
}

function tokens({ usage }: RunRecord) {
  return usage ? usage.inputTokens + usage.outputTokens : 0
}

function useTimeline() {
  const { report } = useModus()
  const [records, setRecords] = useState(new Map<string, RunRecord>())
  const [loading, setLoading] = useState(true)
  const [request, setRequest] = useState(0)
  const latest = useRef(new Map<string, RunRecord>())
  useEffect(() => {
    let closed = false
    let pending = true
    const changes = new Map<string, RunRecord>()
    const api = window.modus
    function upsert(record: RunRecord) {
      if (closed) return
      const previous = latest.current.get(record.id)
      if (previous && previous.status !== 'running' && record.status === 'running') return
      if (pending) changes.set(record.id, record)
      latest.current = new Map(latest.current).set(record.id, record)
      setRecords(latest.current)
    }
    const offRun = api.on('runs.changed', upsert)
    const offMcp = api.on('mcp.event', event => {
      // The watcher normally publishes runs.changed first. Recover a missed notification by ID.
      if (event.type === 'workspace-changed') return
      const current = latest.current.get(event.runId)
      if (!current || (current.status === 'running' && (event.type === 'complete' || event.type === 'error'))) {
        void api.runs.get(event.runId).then(upsert, report)
      }
    })
    setLoading(true)
    void api.runs.list().then(list => {
      if (closed) return
      // Events arriving while the SQLite snapshot is in flight take priority.
      const snapshot = new Map(list.map(record => [record.id, record]))
      changes.forEach((record, id) => snapshot.set(id, record))
      latest.current = snapshot
      setRecords(snapshot)
    }, report).finally(() => {
      pending = false
      changes.clear()
      if (!closed) setLoading(false)
    })
    return () => { closed = true; offRun(); offMcp() }
  }, [report, request])
  return { records, loading, refresh: () => setRequest(n => n + 1) }
}

export function Runs() {
  const { t, l, workspaces, settings, toast } = useModus()
  const { busy, run } = useAction()
  const { records, loading, refresh } = useTimeline()
  const [source, setSource] = useState<RunSource | ''>('')
  const [status, setStatus] = useState<RunStatus | ''>('')
  const [workspaceId, setWorkspace] = useState('')
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState('')
  const [limit, setLimit] = useState(60)
  const [now, setNow] = useState(Date.now)
  const detail = records.get(selected)
  const filter: RunFilter = {
    ...(source && { source }), ...(status && { status }), ...(workspaceId && { workspaceId }),
    ...(query.trim() && { query: query.trim() }),
  }
  const list = useMemo(() => [...records.values()]
    .filter(record => (!source || record.source === source) && (!status || record.status === status) &&
      (!workspaceId || record.workspaceId === workspaceId) && matchesRunQuery(record, query))
    .sort((a, b) => Date.parse(b.startedAt) - Date.parse(a.startedAt)), [records, source, status, workspaceId, query])
  const metrics = useMemo(() => {
    let succeeded = 0, finished = 0, totalTokens = 0, timed = 0, totalMs = 0
    for (const record of list) {
      totalTokens += tokens(record)
      if (record.status === 'running') continue
      finished++
      if (record.status === 'succeeded') succeeded++
      const ms = elapsed(record)
      if (Number.isFinite(ms)) {
        timed++
        totalMs += ms
      }
    }
    return { succeeded, finished, totalTokens, averageMs: timed ? Math.round(totalMs / timed) : NaN }
  }, [list])
  const running = list.length - metrics.finished
  const ticking = running > 0 || detail?.status === 'running'
  useEffect(() => {
    if (!ticking) return
    setNow(Date.now())
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [ticking])
  const exportRuns = (format: 'json' | 'markdown') => run(async () => {
    const path = await window.modus.runs.export(filter, format)
    if (path) toast(l('报告已导出至 ', 'Report exported to ') + path)
  })
  const number = (n: number) => n.toLocaleString(settings.locale)
  const rate = metrics.finished ? (metrics.succeeded / metrics.finished).toLocaleString(settings.locale, {
    style: 'percent', maximumFractionDigits: 1,
  }) : '—'
  const totals = [
    { label: l('运行次数', 'Runs'), value: number(list.length), icon: ListChecks },
    { label: l('成功率', 'Success rate'), value: rate, icon: CheckCircle2,
      hint: l('已成功次数占已结束次数的比例（含中止）', 'Succeeded runs as a share of finished runs, including aborted runs') },
    { label: t('runs.tokens'), value: number(metrics.totalTokens), icon: Coins },
    { label: l('平均耗时', 'Average duration'), value: duration(metrics.averageMs), icon: Clock,
      hint: l('仅统计有耗时记录的已结束任务', 'Finished runs with a recorded duration') },
  ]
  return <div className="page">
    <div className="row justify-between flex-wrap">
      <div className="row"><h1>{t('nav.runs')}</h1>
        {running > 0 && <span className="badge">{t('runStatus.running')} · {number(running)}</span>}
      </div>
      <div className="row" role="group" aria-label={t('runs.export')}>
        <button className="icon" aria-label={t('common.refresh')} disabled={loading} onClick={refresh}><RefreshCw size={16}/></button>
        {(['json', 'markdown'] as const).map(format => <button key={format} disabled={busy || loading || !list.length}
          title={t('runs.export')} onClick={() => exportRuns(format)}><Download size={15}/>{format === 'json' ? 'JSON' : 'Markdown'}</button>)}
      </div>
    </div>
    <div className="run-kpis card">
      {totals.map(({ label, icon: Icon, value, hint }) => <div key={label} title={hint}>
        <div className="row muted"><Icon size={16}/>{label}</div>
        <strong>{value}</strong>
      </div>)}
    </div>
    <section className="card stack">
      <div className="mg-run-filters">
        <label>{t('common.search')}
          <input type="search" value={query} placeholder={l('任务、模型、输入输出或错误', 'Task, model, input, output or error')}
            onChange={e => setQuery(e.target.value)}/>
        </label>
        <label>{t('runs.source')}
          <select value={source} onChange={e => setSource(e.target.value as typeof source)}>
            <option value="">{t('common.all')}</option>
            {RUN_SOURCES.map(id => <option key={id} value={id}>{t(`runSource.${id}`)}</option>)}
          </select>
        </label>
        <label>{t('runs.status')}
          <select value={status} onChange={e => setStatus(e.target.value as typeof status)}>
            <option value="">{t('common.all')}</option>
            {statuses.map(id => <option key={id} value={id}>{t(`runStatus.${id}`)}</option>)}
          </select>
        </label>
        <label>{l('工作区', 'Workspace')}
          <select value={workspaceId} onChange={e => setWorkspace(e.target.value)}>
            <option value="">{t('common.all')}</option>
            {workspaces.map(ws => <option key={ws.id} value={ws.id}>{ws.name}</option>)}
          </select>
        </label>
      </div>
      {!list.length ? <div className="mg-empty">
        <span className="mg-symbol"><History size={24}/></span>
        <strong>{loading ? t('common.loading') : records.size ? t('common.noResults') : t('runs.empty')}</strong>
        {!loading && !records.size && <p className="muted">{l('在工作台执行任务或通过 MCP 调用工具后，记录会自动出现在这里。', 'Runs appear here automatically when you use the workbench or call a tool over MCP.')}</p>}
      </div> : <div className="run-table">
        <div className="run-columns muted">
          <span>{l('任务与开始时间', 'Task & start time')}</span><span>{t('runs.source')}</span>
          <span>{t('runs.status')}</span><span>{t('runs.duration')}</span><span>Tokens</span><span/>
        </div>
        {list.slice(0, limit).map(record => <button key={record.id} className="run-columns" onClick={() => setSelected(record.id)}>
          <span className="min-w-0">
            <strong className="truncate block" title={record.name}>{record.name}</strong>
            <small className="muted">{new Date(record.startedAt).toLocaleString(settings.locale)}</small>
          </span>
          <span>{t(`runSource.${record.source}`)}</span>
          <span className={`run-status ${record.status}`}>{t(`runStatus.${record.status}`)}</span>
          <span>{duration(elapsed(record, now))}</span>
          <span>{record.usage ? number(tokens(record)) : '—'}</span>
          <ChevronRight className="muted" size={16}/>
        </button>)}
        {list.length > limit && <button className="mt-3" onClick={() => setLimit(n => n + 60)}>{l('加载更多', 'Show more')}</button>}
      </div>}
    </section>
    {detail && <RunDetails record={detail} now={now} close={() => setSelected('')}/>}
  </div>
}

function RunDetails({ record, now, close }: { record: RunRecord; now: number; close: () => void }) {
  const { t, l, workspaces, settings } = useModus()
  const { busy, run } = useAction()
  const { usage, model, workspaceId, sessionId, stage, startedAt, finishedAt } = record
  const workspace = workspaces.find(ws => ws.id === workspaceId)
  const money = usage?.estimatedCost
  const values = [
    ['ID', record.id],
    [t('runs.source'), t(`runSource.${record.source}`)],
    [t('runs.status'), t(`runStatus.${record.status}`)],
    [l('开始时间', 'Started'), new Date(startedAt).toLocaleString(settings.locale)],
    [l('结束时间', 'Finished'), finishedAt && new Date(finishedAt).toLocaleString(settings.locale)],
    [t('runs.duration'), duration(elapsed(record, now))],
    [l('工作区', 'Workspace'), workspace?.path ?? workspaceId],
    [l('会话', 'Session'), sessionId],
    [l('阶段', 'Stage'), stage && t(`stage.${stage}`)],
    [t('settings.model'), model?.kind === 'cli' ? model.agent + ' ' + (model.model ?? '') : model?.model],
    [t('runs.tokens'), usage && `${tokens(record)} · ${t('runs.input')} ${usage.inputTokens} / ${t('runs.output')} ${usage.outputTokens}`],
    [l('推理 Token', 'Reasoning tokens'), usage?.reasoningTokens],
    [l('缓存 Token', 'Cached tokens'), usage?.cachedTokens],
    [t('runs.cost'), money ? money.amount.toLocaleString(settings.locale, { maximumFractionDigits: 8 }) + ' ' + money.currency : '—'],
  ] as const
  return <div className="mg-drawer">
    <Modal title={record.name} onClose={close}>
      <div className="stack">
        {record.status === 'running' && (record.source === 'external-mcp'
          ? <small className="muted">{l('请在发起调用的客户端中止运行。', 'Cancel this run from the originating client.')}</small>
          : <button disabled={busy} className="danger self-start" onClick={() => run(() => window.modus.runs.abort(record.id))}>
            <Square size={15}/>{t('agent.stop')}</button>)}
        <dl className="mg-pairs">{values.map(([label, value]) => value != null &&
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        {record.error && <pre className="mg-code error" role="alert">{record.error}</pre>}
        {(['input', 'output'] as const).map(key => {
          const text = JSON.stringify(record[key], null, 2)
          return <section key={key}>
            <div className="row justify-between"><h3>{t(`runs.${key}`)}</h3>{text && <Copy text={text}/>}</div>
            <pre className="mg-code">{text ?? '—'}</pre>
          </section>
        })}
      </div>
    </Modal>
  </div>
}
