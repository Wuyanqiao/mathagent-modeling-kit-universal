import { useEffect, useState } from 'react'
import {
  ArrowUpCircle, BookOpen, Bot, Braces, CheckCircle2, CodeXml, Copy as CopyIcon, Download,
  FileText, Globe, Orbit, PlugZap, Puzzle, RefreshCw, SquareTerminal, Unplug,
} from 'lucide-react'
import {
  MCP_HTTP_HOST, MCP_HTTP_PATH, type AgentConnector, type ConfigFormat, type ConnectorAction,
  type ContestPreset, type McpHubStatus, type McpToolResult, type PaperTemplate, type SecretChange,
} from '@modus/shared'
import { Copy, Modal, Result, useModus } from './ui'
import { SecretField, useAction, useSnapshot } from './management'
import { Runtime } from './Runtime'
import { Extensions } from './Extensions'

export function Plugins() {
  const { t, l } = useModus()
  const [tab, setTab] = useState('agents')
  const tabs = [
    { id: 'agents', label: t('plugins.connectors'), icon: PlugZap },
    { id: 'assets', label: l('竞赛预设与组件', 'Presets & components'), icon: BookOpen },
    { id: 'extensions', label: l('外部 MCP 与插件', 'External MCP & plugins'), icon: Puzzle },
  ]
  return <div className="page">
    <h1>{t('nav.plugins')}</h1>
    <div className="tabs">{tabs.map(({ id, label, icon: Icon }) =>
      <button key={id} className={id === tab ? 'active' : ''} onClick={() => setTab(id)}><Icon size={16}/>{label}</button>
    )}</div>
    <div className="stack">
      {tab === 'agents' && <Agents/>}
      {tab === 'assets' && <Assets/>}
      {tab === 'extensions' && <Extensions/>}
    </div>
  </div>
}

const agentIcons = {
  codex: SquareTerminal, 'claude-code': CodeXml, antigravity: Orbit,
  dsh: Bot, cursor: Braces, 'agents-skills': BookOpen,
}

function Agents() {
  const { t, l, toast } = useModus()
  const { value, loading, refresh } = useSnapshot(window.modus.mcp.connectors)
  const { busy, run } = useAction()
  const [backup, setBackup] = useState('')
  const [transport, setTransport] = useState<'stdio' | 'http'>('stdio')
  const [snippet, setSnippet] = useState('')
  const connect = (agent: AgentConnector['agent'], action: ConnectorAction) => run(async () => {
    const { connector, backupPath } = await window.modus.mcp.connect(agent, action)
    await refresh()
    if (backupPath) setBackup(backupPath)
    toast(t(`connector.${agent}`) + ' · ' + t(`plugins.${connector.status}`) +
      (backupPath ? ' · ' + l('已备份至 ', 'Backup saved to ') + backupPath : ''))
  })
  const copy = (format: ConfigFormat) => run(async () => {
    const text = await window.modus.mcp.snippet(format, transport)
    setSnippet(text)
    await window.modus.app.copyText(text)
    toast(t('common.copied') + ' · ' + format.toUpperCase())
  })
  return <>
    <div className="row justify-between flex-wrap">
      <small className="muted">{l('接入会同步 MCP 和建模技能。修改原有配置前自动备份。', 'Connect MCP and modeling skills. Existing configurations are backed up before changes.')}</small>
      <button disabled={loading || busy} onClick={refresh}><RefreshCw size={15}/>{loading ? t('common.loading') : t('plugins.detect')}</button>
    </div>
    <div className="mg-tiles mg-connectors" aria-busy={loading}>
      {value?.map(item => {
        const { agent, status, detected, installedVersion, configPath, skillPath } = item
        const Icon = agentIcons[agent]
        const title = t(`connector.${agent}`)
        const installed = status === 'connected' || status === 'outdated'
        const missingProfile = agent === 'dsh' && detected && !configPath
        return <section className="card stack" key={agent} aria-label={title}>
          <div className="row">
            <span className={`mg-symbol agent-${agent}`}><Icon size={22}/></span>
            <div className="min-w-0 flex-1">
              <h3>{title}</h3>
              <small className={status === 'connected' ? 'success' : status === 'outdated' ? 'mg-warning' : 'muted'}>
                {t(`plugins.${status}`)} {installedVersion}
              </small>
            </div>
            <button className="icon" disabled={busy} aria-label={t('common.refresh') + ' ' + title} onClick={() => connect(agent, 'check')}><RefreshCw size={15}/></button>
          </div>
          <details><summary>{agent === 'agents-skills' ? '~/.agents/skills/' : 'MCP + Skill'}</summary>
            {[configPath, skillPath].filter(Boolean).map(path => <div className="row break-all text-sm" key={path}>{path}<Copy text={path!}/></div>)}
          </details>
          {missingProfile && <small className="mg-warning">{l('请先在 dsh 中创建配置。', 'Create a profile in dsh first.')}</small>}
          <div className="row mt-auto flex-wrap">
            {status !== 'connected' && <button disabled={!detected || busy || missingProfile}
              onClick={() => connect(agent, installed ? 'upgrade' : 'install')}>
              {installed ? <ArrowUpCircle size={15}/> : <Download size={15}/>}{t(installed ? 'plugins.upgrade' : 'plugins.install')}
            </button>}
            {status === 'connected' && <small className="row success"><CheckCircle2 size={15}/>{l('已同步', 'In sync')}</small>}
            {installed && <button className="danger ml-auto" disabled={busy} onClick={() => connect(agent, 'uninstall')}><Unplug size={14}/>{t('plugins.uninstall')}</button>}
          </div>
        </section>
      })}
    </div>
    {backup && <small className="row muted break-all">{l('最近备份', 'Latest backup')} · {backup}<Copy text={backup}/></small>}
    <section className="card stack">
      <div className="row flex-wrap">
        <h3 className="mr-auto">{t('plugins.snippet')}</h3>
        <select aria-label={l('传输方式', 'Transport')} className="mg-compact" disabled={busy} value={transport}
          onChange={e => { setTransport(e.target.value as typeof transport); setSnippet('') }}>
          <option value="stdio">stdio</option><option value="http">HTTP</option>
        </select>
        {(['json', 'toml', 'yaml'] as const).map(format =>
          <button key={format} disabled={busy} onClick={() => copy(format)}><CopyIcon size={15}/>{format.toUpperCase()}</button>)}
      </div>
      {snippet && <pre className="mg-code">{snippet}</pre>}
    </section>
    <HttpService onSave={() => setSnippet('')}/>
  </>
}

function HttpService({ onSave }: { onSave: () => void }) {
  const { value, accept } = useSnapshot(window.modus.mcp.status)
  useEffect(() => window.modus.on('mcp.status', accept), [accept])
  return value && <HttpConfig key={value.http.port} status={value} save={next => { accept(next); onSave() }}/>
}

function HttpConfig({ status, save }: { status: McpHubStatus; save: (next: McpHubStatus) => void }) {
  const { t, l, toast } = useModus()
  const { busy, run } = useAction()
  const { http, activeClients } = status
  const [port, setPort] = useState(String(http.port))
  const [change, setChange] = useState<SecretChange>()
  const endpoint = `http://${http.host}:${http.port}${http.path}`
  async function configure(enable: boolean) {
    const next = await window.modus.mcp.configure({ host: MCP_HTTP_HOST, path: MCP_HTTP_PATH, port: Number(port), enabled: enable }, change)
    save(next)
    setChange(undefined)
    if (!next.http.error) toast(t('common.success'))
  }
  return <form className="card stack" onSubmit={e => {
    e.preventDefault()
    void run(() => configure(http.enabled))
  }}>
    <div className="row flex-wrap">
      <Globe size={18}/><h3 className="mr-auto">{t('plugins.http')}</h3>
      <small className={http.running ? 'success' : 'muted'}>{http.running ? t('runStatus.running') : t('common.disabled')} · {activeClients} {l('连接', 'clients')}</small>
      <button type="button" disabled={busy} className={http.enabled ? '' : 'primary'} onClick={e => {
        if (e.currentTarget.form?.reportValidity()) void run(() => configure(!http.enabled))
      }}>{t(http.enabled ? 'common.disable' : 'common.enable')}</button>
    </div>
    <div className="row flex-wrap">
      <code>{endpoint}</code><Copy text={endpoint}/>
      <small className="muted">{http.hasBearerToken ? l('已设置 Bearer 令牌', 'Bearer token saved') : l('仅本机访问，未设置令牌', 'Loopback only, no token')}</small>
    </div>
    {http.error && <p className="error">{http.error}</p>}
    <div className="mg-http-fields">
      <label>{l('端口', 'Port')}<input required type="number" min="1" max="65535" value={port} onChange={e => setPort(e.target.value)}/></label>
      <SecretField saved={http.hasBearerToken} change={change} onChange={setChange} bearer/>
      <button disabled={busy}>{t('common.save')}</button>
    </div>
  </form>
}

function Assets() {
  const { t, l } = useModus()
  const { busy, run } = useAction()
  const presets = useSnapshot(window.modus.kit.presets)
  const templates = useSnapshot(window.modus.extensions.templates)
  const [format, setFormat] = useState<'preset' | 'latex' | 'docx' | 'doctor'>('preset')
  const [query, setQuery] = useState('')
  const [preview, setPreview] = useState<PaperTemplate & { content: string }>()
  const [rules, setRules] = useState<{ item: ContestPreset; result: McpToolResult }>()
  const groups = [
    ['preset', t('plugins.presets'), presets.value?.length],
    ['latex', 'LaTeX', templates.value?.filter(x => x.format === 'latex').length],
    ['docx', 'Word', templates.value?.filter(x => x.format === 'docx').length],
    ['doctor', t('plugins.components')],
  ] as const
  const keyword = query.trim().toLowerCase()
  const matches = presets.value?.filter(item => [item.id, item.name, item.scene, item.mode].join(' ').toLowerCase().includes(keyword))
  const papers = templates.value?.filter(item => item.format === format && item.id.toLowerCase().includes(keyword))
  const data = format === 'preset' ? presets : templates
  function openTemplate(id: string) {
    return run(async () => {
      setPreview(await window.modus.extensions.template(id))
      setRules(undefined)
    })
  }
  return <>
    <div className="row flex-wrap">
      {groups.map(([key, label, count]) => <button key={key} aria-pressed={format === key} className="mg-choice"
        onClick={() => { setFormat(key); setQuery('') }}>
        {label}{count !== undefined && ' · ' + count}
      </button>)}
      {format !== 'doctor' && <input className="flex-1 min-w-36" value={query} aria-label={t('common.search')}
        placeholder={t('common.search')} onChange={e => setQuery(e.target.value)}/>}
    </div>
    {format === 'doctor' ? <Runtime diagnosticsOnly/> : <>
      <h3>{format === 'preset' ? t('plugins.presets') : t('plugins.templates')}</h3>
      {data.loading && <p>{t('common.loading')}</p>}
      {!data.loading && !data.value && <button className="self-start" onClick={data.refresh}>{t('common.retry')}</button>}
      {(format === 'preset' ? matches : papers)?.length === 0 && <p className="muted">{t('common.noResults')}</p>}
      <div className="mg-tiles">
        {format === 'preset' ? matches?.map(item => <button className="card mg-asset" key={item.id} disabled={busy}
          onClick={() => run(async () => {
            const result = await window.modus.kit.call({ name: 'get_contest_spec', runId: crypto.randomUUID(), arguments: { preset: item.id } })
            setRules({ item, result })
          })}>
          <span className="row"><span className="badge">{item.id}</span><small className="muted uppercase">{item.mode} · {item.lang}</small></span>
          <strong>{item.name}</strong>
          <span className="muted text-sm">{item.scene} · {item.mode === 'latex' ? item.tex_engine : item.docx_profile}</span>
        </button>) : papers?.map(item => <button className="mg-asset card" disabled={busy} key={item.id} onClick={() => openTemplate(item.id)}>
          <span className="mg-symbol"><FileText size={20}/></span>
          <strong>{item.id.replace(/\.json$/, '').replaceAll('_', ' ')}</strong>
          <small className="muted">{item.format === 'latex' ? 'LaTeX · main.tex' : 'Word · JSON'} · {t('workspace.preview')}</small>
        </button>)}
      </div>
    </>}
    {preview && <Modal wide title={t('workspace.preview') + ' · ' + preview.id} onClose={() => setPreview(undefined)}>
      <div className="stack">
        <div className="row justify-between"><small className="muted break-all">{preview.path}</small><Copy text={preview.content}/></div>
        <PaperPreview template={preview}/>
      </div>
    </Modal>}
    {rules && <Modal wide title={rules.item.name} onClose={() => setRules(undefined)}>
      <div className="stack">
        <div className="row flex-wrap">
          <span className="badge">{rules.item.id}</span>
          {templates.value?.filter(item => item.id === rules.item.latex_template || item.id === rules.item.docx_profile)
            .map(item => <button disabled={busy} key={item.id} onClick={() => openTemplate(item.id)}>
              <FileText size={16}/>{t('workspace.preview')} · {item.format === 'latex' ? 'LaTeX' : 'Word'}
            </button>)}
        </div>
        <small className="muted">{l('预设仅供参考，请核对当届赛题和组别的正式要求。', 'Check these preset rules against the official requirements for your year and division.')}</small>
        <ContestRules result={rules.result}/>
      </div>
    </Modal>}
  </>
}

function ContestRules({ result }: { result: McpToolResult }) {
  const { l, t } = useModus()
  const rules = result.structuredContent?.official_rules
  if (!rules || typeof rules !== 'object' || Array.isArray(rules)) return <Result result={result}/>
  const labels: Record<string, string> = {
    organizer: l('主办方', 'Organizer'), official_site: l('官网', 'Official site'), checked_year: l('核对年份', 'Year checked'),
    body_page_limit: l('正文页数上限', 'Body page limit'), total_page_limit: l('总页数上限', 'Total page limit'),
    char_limit: l('字数上限', 'Character limit'), summary_max_pages: l('摘要页数上限', 'Summary page limit'),
    typography: l('排版要求', 'Formatting'), deliverables: l('交付物', 'Deliverables'),
    ai_disclosure: t('intake.field.ai_disclosure'), max_pdf_mb: l('论文上限 (MB)', 'PDF limit (MB)'),
    max_support_mb: l('支撑材料上限 (MB)', 'Support limit (MB)'),
  }
  return <>
    <dl className="mg-pairs">{Object.entries(labels).map(([key, label]) => {
      const value = rules[key]
      if (value == null) return null
      return <div key={key}><dt>{label}</dt><dd>{Array.isArray(value) ? value.join('\n') : String(value)}</dd></div>
    })}</dl>
    <details><summary>{t('common.details')}</summary><Result result={result}/></details>
  </>
}

type WordProfile = {
  profile_name?: string
  fonts?: { chinese_heading?: string; chinese_body?: string; latin?: string }
  title?: { font_family?: string; font_size_pt?: number; bold?: boolean; alignment?: string }
  headings?: { level1_alignment?: string; level1_pt?: number; bold?: boolean }
  body?: { font_size_pt?: number; line_spacing?: number; first_line_indent_chars?: number }
  page?: { size?: string; margin_left_cm?: number; margin_right_cm?: number }
}

function PaperPreview({ template }: { template: PaperTemplate & { content: string } }) {
  const { l } = useModus()
  const { content, format } = template
  let sample
  if (format === 'latex') {
    const source = content.replace(/%.*$/gm, '')
    const docClass = source.match(/\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}/)?.[1]
    const title = source.match(/\\title\{([^}]+)\}/)?.[1]
    const abstract = source.match(/\\begin\{abstract\}([\s\S]*?)\\end\{abstract\}/)?.[1]
      ?.replace(/\\keywords\{[\s\S]*?\}/g, '').replace(/\\textbf\{([^}]*)\}/g, '$1').trim()
    const sections = [...source.matchAll(/\\(?:input|section)\{([^}]+)\}/g)]
      .map(match => match[1]!.replace(/^sections\//, '').replaceAll('_', ' '))
    if (docClass || title || abstract || sections.length) sample = <div className="mg-paper">
      <small>LaTeX · {docClass}</small>
      <h2>{title ?? template.id}</h2>
      {abstract && <p>{abstract}</p>}
      {sections.length > 0 && <div className="mg-outline">{sections.map((section, index) =>
        <span key={index}>{section}</span>)}</div>}
    </div>
  } else {
    let profile: WordProfile | undefined
    try { profile = JSON.parse(content) } catch { /* Keep the original profile visible. */ }
    if (profile?.profile_name) {
      const { title, body, headings, fonts, page } = profile
      const align = (value?: string) => value === 'left' ? 'left' : 'center'
      sample = <div className="mg-paper">
        <small>{page?.size} · {l('左右页边距', 'Left & right margins')} {page?.margin_left_cm} / {page?.margin_right_cm} cm</small>
        <h2 style={{ textAlign: align(title?.alignment), fontFamily: title?.font_family,
          fontSize: title?.font_size_pt + 'pt', fontWeight: title?.bold ? 700 : 400 }}>{profile.profile_name}</h2>
        <h3 style={{ fontFamily: fonts?.chinese_heading, textAlign: align(headings?.level1_alignment),
          fontSize: headings?.level1_pt + 'pt', fontWeight: headings?.bold ? 700 : 400 }}>
          {l('一、问题分析', '1. Problem analysis')}
        </h3>
        <p style={{ fontFamily: [fonts?.latin, fonts?.chinese_body, 'serif'].filter(Boolean).join(','),
          fontSize: body?.font_size_pt + 'pt', lineHeight: body?.line_spacing, textIndent: body?.first_line_indent_chars + 'em' }}>
          {l('我们先给出变量与约束条件，再说明模型的适用范围，最后检验关键参数对结果的影响。', 'We define the variables and constraints, describe the scope of the model, and test the sensitivity of the results to key parameters.')}
        </p>
      </div>
    }
  }
  return <>
    {sample && <>
      <small className="muted">{format === 'latex' ? l('源文件结构预览', 'Source outline') : l('样式示例', 'Style sample')}</small>
      {sample}
    </>}
    <details open={!sample}><summary>{l('查看完整源文件', 'Full source')}</summary>
      <pre className="mg-code paper-source">{content}</pre>
    </details>
  </>
}
