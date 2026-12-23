import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Bot, Check, ChevronDown, ChevronRight, Folder, Image, PanelRight, Paperclip,
  Play, Plus, Settings, Sparkles, Square, Terminal, Trophy, X,
} from 'lucide-react'
import type {
  AgentMessage, AgentSession, AgentStreamEvent, Attachment, ModelTarget, ProviderStatus, Workspace,
} from '@modus/shared'
import mascot from '../../resources/branding/chameleon-blue.png'
import { useModus } from './ui'
import { Wizard } from './Intake'
import { Message } from './Message'
import { Inspector } from './Inspector'

type Props = {
  draft: string
  setDraft: (text: string) => void
  visible: boolean
  active: boolean
  show: (ws: Workspace, session?: string) => void
  target: string | undefined
}

function upsert<T extends { id: string }>(list: T[], item: T) {
  return list.some(x => x.id === item.id) ? list.map(x => x.id === item.id ? item : x) : [...list, item]
}

export function stream(list: AgentMessage[], event: AgentStreamEvent): AgentMessage[] {
  if (event.type === 'complete') return upsert(list, event.message)
  if (event.type === 'aborted' || event.type === 'error') return list
  const prior = list.find(x => x.id === event.messageId)
  const item: Extract<AgentMessage, { role: 'assistant' }> = prior?.role === 'assistant'
    ? { ...prior } : { id: event.messageId, sessionId: event.sessionId, role: 'assistant', content: '', createdAt: new Date().toISOString() }
  switch (event.type) {
    case 'text': item.content += event.delta; break
    case 'reasoning': item.reasoning = (item.reasoning ?? '') + event.delta; break
    case 'tool': item.toolCalls = upsert(item.toolCalls ?? [], event.call); break
    case 'approval': item.approvals = upsert(item.approvals ?? [], event.card); break
  }
  return upsert(list, item)
}

function HomeAccent() {
  return <svg aria-hidden="true" className="wave" viewBox="0 0 760 258" preserveAspectRatio="none">
    <defs>
      <linearGradient id="ribbon" x1="20%" y1="85%" x2="76%" y2="0%">
        <stop stopColor="#97B9FF" stopOpacity="0"/><stop offset="1" stopColor="#97B9FF" stopOpacity=".35"/>
      </linearGradient>
      <linearGradient id="glow">
        <stop stopColor="#afbeff" stopOpacity="0"/><stop offset=".75" stopColor="#c2d7ff" stopOpacity=".34"/><stop offset="1" stopColor="#adbcff" stopOpacity="0"/>
      </linearGradient>
      <linearGradient id="fade"><stop stopColor="white"/><stop offset=".80" stopColor="white"/><stop offset="1" stopColor="white" stopOpacity="0"/></linearGradient>
      <mask id="edge"><rect width="760" height="258" fill="url(#fade)"/></mask>
    </defs>
    <g mask="url(#edge)">
      <path d="M52 177 C340 248 472 -103 760 53 L760 245 L0 252Z" fill="url(#ribbon)"/>
      <path d="M0 25 C300 140 431 174 760 62 L760 250 L0 250Z" fill="url(#glow)"/>
      <path d="M70 220 C620 226 493 -4 760 33 L760 253 L36 253Z" fill="url(#ribbon)"/>
    </g>
  </svg>
}

export function Workbench({ visible, draft, setDraft, active, show, target }: Props) {
  const { t, l, info, workspace, openWorkspace, settings, configure, report, studio } = useModus()
  const { providers, runtime, agent, on, attachments } = window.modus
  const ws = active ? workspace : undefined
  const [wizard, setWizard] = useState(false)
  const [pythonMissing, setPythonMissing] = useState(false)
  const [dismiss, setDismiss] = useState(false)
  const [models, setModels] = useState<ProviderStatus[]>([])
  const [selected, setSelected] = useState<ModelTarget>()
  const [sessions, setSessions] = useState<AgentSession[]>([])
  const [id, setId] = useState('')
  const session = sessions.find(s => s.id === id && s.workspaceId === ws?.id)
  const [messages, setMessages] = useState<AgentMessage[]>([])
  const [starting, setStarting] = useState(false)
  const [inspect, setInspect] = useState(true)
  const [files, setFiles] = useState<Attachment[]>([])
  const [error, setError] = useState('')
  const pane = useRef<HTMLDivElement>(null)
  const autoScroll = useRef(true)
  const current = useRef('')
  const [sending, setSending] = useState<string[]>([])
  const staged = useRef<Attachment[]>([])
  const running = sending.includes(id) || session?.status === 'running' || session?.status === 'awaiting-approval'
  const model = selected ?? session?.model ?? settings.defaultModel
  const reloadModels = useCallback(() => providers.list().then(setModels, report), [providers, report])
  useEffect(() => { staged.current = files }, [files])
  useEffect(() => () => {
    for (const item of staged.current) void attachments.remove(item.id).catch(report)
  }, [attachments, report])
  useEffect(() => {
    if (!visible) return
    void reloadModels()
  }, [visible, reloadModels])
  useEffect(() => {
    if (ws) return
    let current = true
    runtime.doctor().then(results => current && setPythonMissing(results.some(r =>
      (r.component === 'python' || r.component === 'mathagent') && r.status !== 'ready'
    )), () => current && setPythonMissing(true))
    return () => { current = false }
  }, [ws?.id, runtime, settings.python.source, settings.python.executable])
  const switchSession = useCallback(async (next: string) => {
    current.current = next
    setId(next)
    setMessages([])
    setSelected(undefined)
    setError('')
    autoScroll.current = true
    if (next) {
      try {
        const saved = await agent.messages(next)
        if (current.current === next) setMessages(live => live.reduce(upsert, saved))
      } catch (e) { report(e) }
    }
  }, [agent, report])
  useEffect(() => {
    if (!ws) return
    let valid = true
    agent.list(ws.id).then(list => {
      if (!valid) return
      setSessions(list)
      const next = target ?? list[0]?.id ?? ''
      if (next !== current.current) void switchSession(next)
    }, report)
    return () => { valid = false }
  }, [ws?.id, agent, target, switchSession, report])
  useEffect(() => {
    const off = [
      on('agent.session', s => {
        if (s.workspaceId === ws?.id || s.id === current.current) setSessions(list => upsert(list, s))
      }),
      on('agent.stream', event => {
        if (event.sessionId !== current.current) return
        if (event.type === 'error') setError(event.message)
        setMessages(list => stream(list, event))
      }),
    ]
    return () => off.forEach(fn => fn())
  }, [on, ws?.id])
  useEffect(() => {
    if (pane.current && autoScroll.current) pane.current.scrollTop = pane.current.scrollHeight
  }, [messages, error, visible])
  async function send() {
    if (starting || running || (!draft.trim() && !files.length)) return
    if (!model) { configure('providers'); return }
    setStarting(true)
    setError('')
    const text = draft.trim() || l('请分析所附赛题与数据。', 'Analyze the attached problem and data.')
    let sessionId = ''
    try {
      const next = session ?? await agent.create({ model, title: text.slice(0, 60), ...(ws && { workspaceId: ws.id }) })
      sessionId = next.id
      setSending(ids => [...ids, next.id])
      if (!ws) {
        const created = (await window.modus.workspace.list()).find(w => w.id === next.workspaceId)
        if (!created) throw new Error(l('未找到新工作区', 'New workspace was not found'))
        show(created, next.id)
      }
      current.current = next.id
      setStarting(false)
      setId(next.id)
      setSessions(list => upsert(list, next))
      setDraft('')
      staged.current = []
      setFiles([])
      autoScroll.current = true
      setMessages(list => [...(session ? list : []), {
        id: crypto.randomUUID(), role: 'user', content: text, sessionId: next.id, attachments: files, createdAt: new Date().toISOString(),
      }])
      await agent.send({ sessionId: next.id, text, model, attachmentIds: files.map(f => f.id) })
    } catch (e) {
      if (sessionId && current.current === sessionId) setError(String(e))
      else report(e)
    } finally {
      if (sessionId && current.current === sessionId) {
        try {
          const saved = await agent.messages(sessionId)
          if (saved.length && current.current === sessionId) setMessages(saved)
        } catch (e) { report(e) }
      }
      setSending(ids => ids.filter(value => value !== sessionId))
      if (!sessionId || !current.current) setStarting(false)
    }
  }
  const composer = <Composer {...{ draft, setDraft, model, files, setFiles, models, setSelected, reloadModels, send }}
    stop={running ? () => agent.abort(id).catch(report) : undefined}/>
  if (ws) return <div className="session-view">
    <section className="session-col">
      <div className="session-head row">
        <h2 title={ws.path}>{ws.name}</h2>
        <select aria-label={l('会话', 'Session')} value={id} onChange={e => void switchSession(e.target.value)}>
          <option value="">{t('nav.newTask')}</option>
          {sessions.filter(s => s.workspaceId === ws.id).map(s => <option key={s.id} value={s.id}>{s.title}</option>)}
        </select>
        <button className="icon" title={t('nav.newTask')} onClick={() => switchSession('')}><Plus/></button>
        <button className="icon" title={t('workspace.inspector')} aria-pressed={inspect} onClick={() => setInspect(!inspect)}><PanelRight/></button>
      </div>
      <div className="conversation" ref={pane}
        onScroll={e => { const box = e.currentTarget; autoScroll.current = box.scrollHeight - box.scrollTop - box.clientHeight < 85 }}>
        {!messages.length && <div className="empty-chat stack">
          <img src={mascot} alt="MODUS"/><h2>{ws.name}</h2><p className="muted">{ws.path}</p>
          <button onClick={() => attachments.choose().then(items => setFiles([...files, ...items]), report)}><Paperclip/>{t('home.addAttachment')}</button>
        </div>}
        {messages.filter(m => m.role !== 'tool' && m.sessionId === id).map(m => <Message key={m.id} message={m} workspaceId={ws.id}/>)}
        {(starting || running) && <p className="muted pulse">{session?.status === 'awaiting-approval' ? t('agent.waiting') : t('stageStatus.running')}…</p>}
        {error && <p className="error">{error}</p>}
      </div>
      {composer}
    </section>
    {inspect && <Inspector key={ws.id} workspace={ws}/>}
  </div>

  const needsModel = !models.some(p => p.enabled && p.models.length) && !info.cli?.length
  return <div className="home">
    <HomeAccent/>
    <section className="home-body">
      <img className="mascot" src={mascot} alt="MODUS"/>
      {composer}
      <div className="quick-actions">
        {([
          ['startContest', Trophy, () => setWizard(true)],
          ['openWorkspace', Folder, async () => { const opened = await openWorkspace(); if (opened) show(opened) }],
          ['singleFigure', Image, () => studio()],
        ] as const).map(([key, Glyph, click]) =>
          <button className="quick" aria-label={t(`home.${key}`)} key={key} onClick={click}>
            <span className="quick-icon"><Glyph/></span>
            <span><strong>{t(`home.${key}`)}</strong><small>{t(`home.${key}Hint`)}</small></span>
            <ChevronRight/>
          </button>)}
      </div>
      {!dismiss && (pythonMissing || needsModel) && <div className="onboard">
        <button onClick={() => configure(pythonMissing ? 'runtime' : 'providers')}><Settings/>
          {pythonMissing ? l('检查 Python 环境', 'Check Python setup') : l('配置模型以开始对话', 'Set up a model to start chatting')}<ChevronRight/>
        </button>
        <button className="icon" aria-label={t('common.close')} onClick={() => setDismiss(true)}><X/></button>
      </div>}
    </section>
    {wizard && <Wizard onClose={() => setWizard(false)} onCreated={created => { setWizard(false); show(created) }}/>}
  </div>
}

function Composer({ draft, setDraft, model, files, setFiles, models, setSelected, reloadModels, send, stop }: {
  draft: string; setDraft: (s: string) => void; model: ModelTarget | undefined; files: Attachment[]
  setFiles: React.Dispatch<React.SetStateAction<Attachment[]>>; models: ProviderStatus[]
  setSelected: (m: ModelTarget) => void; reloadModels: () => void; send: () => void; stop: (() => void) | undefined
}) {
  const { t, info, report, configure } = useModus()
  const [menu, setMenu] = useState(false)
  const [drag, setDrag] = useState(false)
  const picker = useRef<HTMLDivElement>(null)
  const attachments = window.modus.attachments
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!picker.current?.contains(e.target as Node)) setMenu(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  const select = (target: ModelTarget) => { setSelected(target); setMenu(false) }
  const name = model?.kind === 'cli' ? t(`connector.${model.agent}`) : model?.model
  return <div className={'composer' + (drag ? ' drag' : '')}
    onDragOver={e => { e.preventDefault(); setDrag(true) }}
    onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDrag(false) }}
    onDrop={async e => {
      e.preventDefault()
      setDrag(false)
      for (const file of Array.from(e.dataTransfer.files)) {
        try {
          const item = await attachments.add({ name: file.name, mimeType: file.type, bytes: new Uint8Array(await file.arrayBuffer()) })
          setFiles(list => [...list, item])
        } catch (error) { report(error) }
      }
    }}>
    <textarea value={draft} onChange={e => setDraft(e.target.value)} aria-label={t('home.prompt')}
      placeholder={t('home.prompt')} onKeyDown={e => {
        if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() }
      }}/>
    {!!files.length && <div className="chips row">{files.map(file => <button key={file.id} title={file.name}
      onClick={() => attachments.remove(file.id).then(() => setFiles(list => list.filter(f => f.id !== file.id)), report)}>
      <Paperclip/>{file.name}<X/>
    </button>)}</div>}
    <div className="compose-bar">
      <button onClick={() => attachments.choose().then(items => setFiles(list => [...list, ...items]), report)}><Paperclip/>{t('home.addAttachment')}</button>
      <div className="model-picker" ref={picker}>
        <button onClick={() => { reloadModels(); setMenu(!menu) }} aria-expanded={menu}><Sparkles/><span>{name ?? t('home.selectModel')}</span><ChevronDown/></button>
        {menu && <div className="popover models stack">
          {models.filter(p => p.enabled).map(p => <div key={p.id}>
            <h3>{p.name}</h3>
            {p.models.map(id => <button key={id} onClick={() => select({ kind: 'llm', providerId: p.id, model: id })}>
              <Bot/>{id}{model?.kind === 'llm' && model.providerId === p.id && model.model === id && <Check/>}
            </button>)}
          </div>)}
          {!!info.cli?.length && <div><h3>{t('settings.cli')}</h3>{info.cli.map(cli =>
            <button key={cli.agent} title={cli.executable} onClick={() => select({ kind: 'cli', agent: cli.agent })}>
              <Terminal/>{t(`connector.${cli.agent}`)}{model?.kind === 'cli' && model.agent === cli.agent && <Check/>}
            </button>)}</div>}
          <button onClick={() => { setMenu(false); configure('providers') }}><Settings/>{t('settings.providers')}</button>
        </div>}
      </div>
      <button className="primary send" title={t(stop ? 'agent.stop' : 'home.send')} aria-label={t(stop ? 'agent.stop' : 'home.send')}
        onClick={stop ?? send}>{stop ? <Square/> : <Play/>}</button>
    </div>
  </div>
}

