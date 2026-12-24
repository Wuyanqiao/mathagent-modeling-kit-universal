import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Bot, Check, ChevronDown, ChevronRight, Folder, Image, PanelRight, Paperclip,
  Play, Plus, Settings, Sparkles, Square, Terminal, Trophy, X,
} from 'lucide-react'
import {
  normalizeModelProfiles, type AgentMessage, type AgentSession, type AgentStreamEvent, type Attachment,
  type ExecutionPolicy, type ModelTarget, type ProviderStatus, type ThinkingSelection, type Workspace,
} from '@modus/shared'
import mascot from '../../resources/branding/chameleon-blue.png'
import { useModus } from './ui'
import { Wizard, type WizardDetails } from './Intake'
import { install, usePythonSetup } from './Runtime'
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

function kickoffPrompt({ intake, files, problem, policy, contest, style }: WizardDetails, l: (zh: string, en: string) => string) {
  const modes = {
    sprint: l('全自动模式。自行选择模型和图表并记录依据，持续推进到最终质检。', 'Full auto. Choose and document models and figures, continuing through final checks.'),
    balanced: l('平衡模式。自动计算与制图，在关键模型选择、图表定稿和付费服务前请我确认。', 'Balanced. Compute and plot automatically. Ask before key model choices, final figures or paid services.'),
    strict: l('严格模式。关键推导、写文件与运行脚本前先请我确认。', 'Strict. Ask before key derivations, file writes and scripts.'),
  }
  return [
    '## ' + (contest || intake.preset) + ' · ' + intake.title,
    l('工作区已初始化，沿用已确认的开工设置，无需重新初始化。', 'Use the confirmed project settings. The workspace is already initialized.'),
    modes[policy],
    style && l('图表风格 · ', 'Figure style · ') + style,
    files.length && l('赛题与数据 · ', 'Problem and data · ') + files.map(f => f.relativePath ?? f.name).join(', '),
    l('请立即开始，使用工作区内的工具执行以下步骤。', 'Start now and use the workspace tools to complete these steps.'),
    l('1. 阅读赛题与附件，检查数据质量，梳理每个子问题和约束。', '1. Read the problem and attachments. Check data quality, subproblems and constraints.'),
    l('2. 建模、说明假设，编写并运行 Python 求解代码，完成验证和灵敏度分析。', '2. Model and state assumptions. Write and run Python, validate results and check sensitivity.'),
    l('3. 用真实结果制作科研图表，按赛制撰写论文，编译或导出成稿。', '3. Plot actual results, write the paper to contest rules and compile or export it.'),
    l('4. 逐阶段记录进度、运行质量门禁并修复问题。列出交付文件路径与未解决的阻碍，缺少依据时不要编造结果。', '4. Record progress, run quality gates and fix issues. List deliverable paths and unresolved blockers. Never invent results.'),
    problem && l('## 赛题正文\n', '## Problem statement\n') + problem,
  ].filter(Boolean).join('\n\n')
}

function firstModel(models: ProviderStatus[]): ModelTarget | undefined {
  const provider = models.find(p => p.enabled && p.models.length)
  if (provider) return { kind: 'llm', providerId: provider.id, model: provider.models[0]! }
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
  const { installing } = usePythonSetup()
  const [dismiss, setDismiss] = useState(false)
  const [models, setModels] = useState<ProviderStatus[]>([])
  const [selected, setSelected] = useState<ModelTarget>()
  const [thinking, setThinking] = useState<ThinkingSelection>()
  const [pendingProject, setPendingProject] = useState('')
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
  const pending = !!ws && pendingProject === ws.id
  const model = selected ?? session?.model ?? settings.defaultModel ?? (pending ? firstModel(models) : undefined)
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
    if (ws || !visible || installing) return
    let current = true
    runtime.doctor().then(results => current && setPythonMissing(results.some(r =>
      (r.component === 'python' || r.component === 'mathagent') &&
        (r.status !== 'ready' || (Array.isArray(r.details?.missing) && r.details.missing.length > 0))
    )), () => current && setPythonMissing(true))
    return () => { current = false }
  }, [ws?.id, runtime, settings.python.source, settings.python.executable, visible, installing])
  const switchSession = useCallback(async (next: string) => {
    current.current = next
    setId(next)
    setMessages([])
    setSelected(undefined)
    setThinking(undefined)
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
  function kickoff(created: Workspace, details: WizardDetails) {
    setWizard(false)
    setInspect(true)
    const text = kickoffPrompt(details, l)
    for (const item of files) void attachments.remove(item.id).catch(report)
    const chosen = model ?? firstModel(models)
    if (!chosen) {
      show(created, '')
      setPendingProject(created.id)
      setDraft(text)
      setFiles(details.files)
      return
    }
    void send({ workspace: created, text, files: details.files, model: chosen })
  }
  async function send(start?: { workspace: Workspace; text: string; files: Attachment[]; model: ModelTarget }) {
    if (starting || running || (!start && !draft.trim() && !files.length)) return
    const choice = start?.model ?? model
    if (!choice) { configure('providers'); return }
    setStarting(true)
    setError('')
    const text = start?.text || draft.trim() || l('请分析所附赛题与数据。', 'Analyze the attached problem and data.')
    const attached = start?.files ?? files
    const project = start?.workspace ?? ws
    let sessionId = ''
    try {
      const next = session ?? await agent.create({
        model: choice, title: start?.workspace.name ?? (pending ? ws!.name : text.slice(0, 60)),
        ...(project && { workspaceId: project.id }),
      })
      sessionId = next.id
      setSending(ids => [...ids, next.id])
      if (!ws) {
        const created = project ?? (await window.modus.workspace.list()).find(w => w.id === next.workspaceId)
        if (!created) throw new Error(l('未找到新工作区', 'New workspace was not found'))
        show(created, next.id)
      }
      current.current = next.id
      setStarting(false)
      setId(next.id)
      setSessions(list => upsert(list, next))
      setPendingProject('')
      setDraft('')
      staged.current = []
      setFiles([])
      autoScroll.current = true
      setMessages(list => [...(session ? list : []), {
        id: crypto.randomUUID(), role: 'user', content: text, sessionId: next.id, attachments: attached, createdAt: new Date().toISOString(),
      }])
      await agent.send({
        sessionId: next.id, text, model: choice, attachmentIds: attached.map(f => f.id),
        ...(choice.kind === 'llm' && thinking && { thinking }),
      })
    } catch (e) {
      if (start && !sessionId) {
        show(start.workspace, '')
        setPendingProject(start.workspace.id)
        setDraft(text)
        setFiles(attached)
      }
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
      setStarting(false)
    }
  }
  const composer = <Composer {...{ draft, setDraft, model, files, setFiles, models, setSelected, reloadModels, thinking, setThinking }}
    placeholder={ws ? l('补充要求、提问或拖入附件…', 'Ask a question, add instructions or drop files…') : t('home.prompt')}
    send={() => void send()}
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
          {pending && !model
            ? <button className="primary" onClick={() => configure('providers')}><Settings/>{l('去配置模型即可开工', 'Set up a model to start')}</button>
            : <button onClick={() => attachments.choose().then(items => setFiles([...files, ...items]), report)}><Paperclip/>{t('home.addAttachment')}</button>}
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
        <button onClick={() => {
          configure(pythonMissing ? 'runtime' : 'providers')
          if (pythonMissing && !installing) void install('initialize', { source: 'auto', mirror: 'tsinghua' }).catch(report)
        }}><Settings/>
          {pythonMissing ? installing ? l('查看 Python 配置进度', 'View Python setup') :
            l('使用清华镜像一键配置 Python 环境', 'Set up Python with the Tsinghua mirror') : l('配置模型以开始对话', 'Set up a model to start chatting')}<ChevronRight/>
        </button>
        <button className="icon" aria-label={t('common.close')} onClick={() => setDismiss(true)}><X/></button>
      </div>}
    </section>
    {wizard && <Wizard onClose={() => setWizard(false)} onCreated={kickoff}/>}
  </div>
}

function Composer({ draft, setDraft, placeholder, model, files, setFiles, models, setSelected, reloadModels, thinking, setThinking, send, stop }: {
  draft: string; setDraft: (s: string) => void; placeholder: string; model: ModelTarget | undefined; files: Attachment[]
  setFiles: React.Dispatch<React.SetStateAction<Attachment[]>>; models: ProviderStatus[]
  setSelected: (m: ModelTarget) => void; reloadModels: () => void; send: () => void; stop: (() => void) | undefined
  thinking: ThinkingSelection | undefined; setThinking: (thinking?: ThinkingSelection) => void
}) {
  const { t, l, info, report, configure, settings, update } = useModus()
  const [menu, setMenu] = useState(false)
  const [drag, setDrag] = useState(false)
  const picker = useRef<HTMLDivElement>(null)
  const attachments = window.modus.attachments
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!picker.current?.contains(e.target as Node)) setMenu(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  const select = (target: ModelTarget) => { setSelected(target); setThinking(); setMenu(false) }
  const provider = model?.kind === 'llm' && models.find(p => p.id === model.providerId)
  const profile = provider ? normalizeModelProfiles(provider).find(p => p.id === model?.model) : undefined
  const name = model?.kind === 'cli' ? t(`connector.${model.agent}`) : profile?.displayName ?? model?.model
  const preference = thinking ?? (model?.kind === 'llm' ? model.thinking : undefined)
  const enabled = preference?.enabled ?? profile?.reasoning.enabled ?? false
  const tiers = profile?.reasoning.tiers ?? []
  const level = tiers.find(t => t.level === preference?.level)?.level ?? profile?.reasoning.defaultLevel ?? tiers[0]?.level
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
    <textarea value={draft} onChange={e => setDraft(e.target.value)} aria-label={placeholder}
      placeholder={placeholder} onKeyDown={e => {
        if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() }
      }}/>
    {!!files.length && <div className="chips row">{files.map(file => <button key={file.id} title={file.name}
      onClick={() => attachments.remove(file.id).then(() => setFiles(list => list.filter(f => f.id !== file.id)), report)}>
      <Paperclip/>{file.name}<X/>
    </button>)}</div>}
    <div className="compose-bar">
      <button aria-label={t('home.addAttachment')} title={t('home.addAttachment')}
        onClick={() => attachments.choose().then(items => setFiles(list => [...list, ...items]), report)}>
        <Paperclip/><span>{t('home.addAttachment')}</span>
      </button>
      <div className="model-picker" ref={picker}>
        <button onClick={() => { reloadModels(); setMenu(!menu) }} aria-expanded={menu}><Sparkles/><span>{name ?? t('home.selectModel')}</span><ChevronDown/></button>
        {menu && <div className="popover models stack">
          {models.filter(p => p.enabled).map(p => <div key={p.id}>
            <h3>{p.name}</h3>
            {normalizeModelProfiles(p).map(({ id, displayName }) => <button key={id} title={id} onClick={() => select({ kind: 'llm', providerId: p.id, model: id })}>
              <Bot/>{displayName}{model?.kind === 'llm' && model.providerId === p.id && model.model === id && <Check/>}
            </button>)}
          </div>)}
          {!!info.cli?.length && <div><h3>{t('settings.cli')}</h3>{info.cli.map(cli =>
            <button key={cli.agent} title={cli.executable} onClick={() => select({ kind: 'cli', agent: cli.agent })}>
              <Terminal/>{t(`connector.${cli.agent}`)}{model?.kind === 'cli' && model.agent === cli.agent && <Check/>}
            </button>)}</div>}
          <button onClick={() => { setMenu(false); configure('providers') }}><Settings/>{t('settings.providers')}</button>
        </div>}
      </div>
      {model?.kind === 'llm' && <div className="thinking-pill">
        <button aria-pressed={enabled} onClick={() => setThinking(enabled ? { enabled: false } : { enabled: true, ...(level && { level }) })}>
          {enabled ? l('思考：开', 'Thinking on') : l('思考：关', 'Thinking off')}
        </button>
        {enabled && !!tiers.length && <select value={level} aria-label={t('thinking.level')}
          onChange={e => setThinking({ enabled: true, level: e.target.value })}>
          {tiers.map(tier => <option key={tier.level} value={tier.level}>{tier.level}</option>)}
        </select>}
      </div>}
      <select className="policy-pill" aria-label={l('运行模式', 'Execution mode')} title={t(`policy.${settings.executionPolicy}Hint`)}
        value={settings.executionPolicy} onChange={e => update({ executionPolicy: e.target.value as ExecutionPolicy })}>
        <option value="sprint">🚀 {l('全自动', 'Auto')}</option>
        <option value="balanced">⚖️ {l('平衡', 'Balanced')}</option>
        <option value="strict">🛡️ {l('严格', 'Strict')}</option>
      </select>
      <button className="primary send" title={t(stop ? 'agent.stop' : 'home.send')} aria-label={t(stop ? 'agent.stop' : 'home.send')}
        onClick={stop ?? send}>{stop ? <Square/> : <Play/>}</button>
    </div>
  </div>
}

