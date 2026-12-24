import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import {
  Bell, CircleHelp, Clock, Ellipsis, Folder, FolderOpen, History, Languages, Layers,
  LayoutGrid, Minus, Moon, Pin, PinOff, Plus, Puzzle, Settings as Gear, Sigma, Square, Sun, X, Copy as Restore,
} from 'lucide-react'
import { t as translate, type AppInfo, type AppSettings, type Workspace, type TranslationKey, type McpToolResult } from '@modus/shared'
import brand from '../../resources/branding/modus-wordmark.png'
import { ModusContext, Modal, Result, useModus, type UI } from './ui'
import { useAction } from './management'
import { Workbench } from './Workbench'
import { Gallery } from './Gallery'
import { Studio } from './Studio'
import { Settings } from './Settings'
import { Runs } from './Runs'
import { Plugins } from './Plugins'
import { Research } from './Research'

const pages = { workbench: LayoutGrid, research: Layers, gallery: Sigma, plugins: Puzzle, runs: Clock, settings: Gear }
type Page = keyof typeof pages
type Notice = { id: string; text: string; goto: Page; sessionId?: string }

export function App() {
  const { app, settings, workspace: files, on } = window.modus
  const [page, navigate] = useState<Page>('workbench')
  const [info, setInfo] = useState<AppInfo>()
  const [prefs, setPrefs] = useState<AppSettings>()
  const [tab, setTab] = useState('providers')
  const [settingsVisit, visit] = useState(0)
  const [workspaces, setWorkspaces] = useState<Workspace[]>([])
  const [workspace, setWorkspace] = useState<Workspace>()
  const [recipe, setRecipe] = useState<string>()
  const [active, setActive] = useState(false)
  const [draft, setDraft] = useState('')
  const [target, setTarget] = useState<string>()
  const [generation, reset] = useState(0)
  const [message, setMessage] = useState('')
  const [fatal, setFatal] = useState('')
  const toast = useCallback((text: string) => setMessage(text), [])
  const report = useCallback((error: unknown) => toast(error instanceof Error ? error.message : String(error)), [toast])
  const refresh = useCallback(() => files.list().then(setWorkspaces, report), [files, report])
  const configure = useCallback((key: string) => {
    setTab(key)
    visit(n => n + 1)
    navigate('settings')
  }, [])
  const show = useCallback((ws: Workspace, sessionId?: string) => {
    setWorkspace(ws)
    setActive(true)
    setTarget(sessionId)
    setRecipe(undefined)
    setDraft('')
    navigate('workbench')
    void refresh()
  }, [refresh])
  const home = useCallback(() => {
    navigate('workbench')
    setRecipe(undefined)
    setActive(false)
    setDraft('')
    setTarget(undefined)
    reset(i => i + 1)
  }, [])
  const openSession = useCallback(async (sessionId: string) => {
    const [sessions, projects] = await Promise.all([window.modus.agent.list(), files.list()])
    const session = sessions.find(item => item.id === sessionId)
    const ws = projects.find(item => item.id === session?.workspaceId)
    if (ws) show(ws, sessionId)
  }, [files, show])

  useEffect(() => {
    if (!message) return
    const id = setTimeout(() => setMessage(''), 5500)
    return () => clearTimeout(id)
  }, [message])
  useEffect(() => {
    Promise.all([app.info(), settings.get()]).then(([user, config]) => {
      setInfo(user)
      setPrefs(config)
    }).catch(error => setFatal(String(error)))
    void refresh()
    const off = [
      on('app.changed', setInfo), on('settings.changed', setPrefs),
      on('app.navigate', target => {
        if (target.page === 'session') void openSession(target.sessionId).catch(report)
        else if (target.page === 'new-task') home()
        else configure('updates')
      }),
      on('workspace.changed', ws => {
        void refresh()
        setWorkspace(current => current?.id === ws.id ? ws : current)
      }),
    ]
    return () => off.forEach(fn => fn())
  }, [app, settings, on, refresh, configure, home, openSession, report])

  const dark = prefs?.theme === 'system' ? info?.prefersDark : prefs?.theme === 'dark'
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    document.documentElement.lang = prefs?.locale ?? 'zh-CN'
  }, [dark, prefs?.locale])

  const openWorkspace = useCallback(async (path?: string) => {
    try {
      const dir = path ?? await files.chooseDirectory()
      if (!dir) return
      const ws = await files.open(dir)
      setWorkspace(ws)
      setActive(true)
      setTarget(undefined)
      void refresh()
      return ws
    } catch (e) { report(e) }
  }, [files, refresh, report])

  const update = useCallback(async (patch: Partial<AppSettings>) => {
    try { setPrefs(await settings.update(patch)) } catch (e) { report(e) }
  }, [settings, report])

  if (fatal) return <main role="alert" className="card">{fatal}</main>
  if (!prefs || !info) return <main className="launch"><img src={brand} alt="MODUS"/></main>
  const t = (key: TranslationKey) => translate(prefs.locale, key)
  const l = (zh: string, en: string) => prefs.locale === 'zh-CN' ? zh : en
  const context: UI = {
    info, t, l, settings: prefs, update, workspace, workspaces, openWorkspace, toast, report, home,
    configure,
    studio: (id = '') => { navigate('workbench'); setRecipe(id) },
    compose: (text, opened) => { navigate('workbench'); setRecipe(undefined); setDraft(text); setActive(!!(opened ?? workspace)) },
  }
  const go = (key: Page) => {
    if (key === 'settings') setTab('providers')
    if (key === 'workbench') setRecipe(undefined)
    navigate(key)
  }
  async function viewNotice(item: Notice) {
    if (item.sessionId) return openSession(item.sessionId)
    if (item.goto === 'settings') context.configure('updates')
    else go(item.goto)
  }
  return <ModusContext.Provider value={context}>
    <div className="shell" data-ready="true" data-platform={info.platform}>
      <Sidebar page={page} go={go} select={show} refresh={refresh} clear={id => {
        if (id === workspace?.id) { setWorkspace(undefined); setActive(false) }
      }}/>
      <Chrome dark={!!dark} view={item => viewNotice(item).catch(report)}/>
      <main className="canvas">
        <div className="workbench" hidden={page !== 'workbench' || recipe !== undefined}>
          <Workbench key={generation} visible={page === 'workbench' && recipe === undefined}
            active={active} show={show} target={target} draft={draft} setDraft={setDraft}/>
        </div>
        {page === 'workbench' && recipe !== undefined && <Studio recipe={recipe}/>}
        {page === 'research' && <Research/>}
        {page === 'gallery' && <Gallery/>}
        {page === 'settings' && <Settings key={tab + settingsVisit} initialTab={tab}/>}
        {page === 'plugins' && <Plugins/>}
        {page === 'runs' && <Runs/>}
      </main>
      {message && <div className="toast row" role="status">{message}<button className="icon" onClick={() => setMessage('')} aria-label={t('common.close')}><X/></button></div>}
    </div>
  </ModusContext.Provider>
}

function Sidebar({ page, go, refresh, select, clear }: {
  page: Page; go: (key: Page) => void; refresh: () => Promise<void>; select: (ws: Workspace) => void; clear: (id: string) => void
}) {
  const { t, home, workspace, workspaces, openWorkspace, report } = useModus()
  const [more, setMore] = useState(false)
  const [search, setSearch] = useState('')
  const [actions, setActions] = useState('')
  const files = window.modus.workspace

  function recent(ws: Workspace) {
    return <div className={'recent row' + (actions === ws.id ? ' reveal' : '')} key={ws.id}
      onContextMenu={e => { e.preventDefault(); setActions(ws.id) }}
      onMouseLeave={() => setActions('')}>
      <button className={workspace?.id === ws.id ? 'current' : ''} title={ws.path}
        onClick={async () => {
          const opened = await openWorkspace(ws.path)
          if (opened) { select(opened); setMore(false) }
        }}>{ws.pinned ? <Pin/> : <Folder/>}<span>{ws.name}</span></button>
      <div className="recent-controls">
        <Icon label={t(ws.pinned ? 'workspace.unpin' : 'workspace.pin')} onClick={() => files.pin(ws.id, !ws.pinned).then(refresh, report)}>{ws.pinned ? <PinOff/> : <Pin/>}</Icon>
        <Icon label={t('workspace.openFolder')} onClick={() => files.reveal(ws.id).catch(report)}><FolderOpen/></Icon>
        <Icon label={t('workspace.removeRecent')} onClick={() => files.removeRecent(ws.id).then(() => { clear(ws.id); void refresh() }, report)}><X/></Icon>
      </div>
    </div>
  }
  return <aside className="sidebar">
    <div className="drag-space"/>
    <img className="brand" src={brand} alt="MODUS · Math Modeling Harness"/>
    <button className="new-task primary" onClick={home}><Plus/>{t('nav.newTask')}</button>
    <nav>{(Object.keys(pages) as Page[]).map(key => {
      const Glyph = pages[key]
      return <button key={key} data-nav={key} aria-current={page === key ? 'page' : undefined}
        onClick={() => go(key)}><Glyph/>{t(`nav.${key}`)}</button>
    })}</nav>
    <div className="recents">
      <h3><History/>{t('workspace.recent')}</h3>
      {workspaces.slice(0, 5).map(recent)}
      <button className="more" onClick={() => { setMore(true); setSearch('') }}><Ellipsis/>{t('workspace.more')}</button>
    </div>
    {more && <Modal title={t('workspace.more')} onClose={() => setMore(false)}>
      <input aria-label={t('workspace.search')} placeholder={t('workspace.search')} value={search} onChange={e => setSearch(e.target.value)}/>
      {workspaces.filter(w => (w.name + w.path).toLowerCase().includes(search.toLowerCase())).map(recent)}
      <button className="mt-4" onClick={async () => {
        const ws = await openWorkspace()
        if (ws) { select(ws); setMore(false) }
      }}><FolderOpen/>{t('home.openWorkspace')}</button>
    </Modal>}
  </aside>
}

function Icon({ label, children, onClick }: { label: string; children: ReactNode; onClick: () => void }) {
  return <button className="icon" title={label} aria-label={label} onClick={onClick}>{children}</button>
}

function Chrome({ dark, view }: { dark: boolean; view: (item: Notice) => void }) {
  const { t, l, info, settings, update, report } = useModus()
  const { app, on } = window.modus
  const [help, setHelp] = useState(false)
  const [guide, setGuide] = useState<McpToolResult>()
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<Notice[]>([])
  const [unread, setUnread] = useState(false)
  const [ready, setReady] = useState('')
  const [dismissed, dismiss] = useState('')
  const { run, busy } = useAction()
  const bell = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let active = true
    function add(item: Notice, remove = false) {
      setItems(list => [...(remove ? [] : [item]), ...list.filter(i => i.id !== item.id)].slice(0, 40))
      if (!remove) setUnread(true)
    }
    const updateNotice = (state: Awaited<ReturnType<typeof window.modus.updater.state>>) => {
      if (!active) return
      setReady(state.status === 'ready' && state.verified ? state.manifest.version : '')
      add({ id: 'update', goto: 'settings', text: translate(settings.locale, `updater.${state.status}`) },
        !['error', 'available', 'ready'].includes(state.status))
    }
    // A release can be announced while the initial state request is in flight.
    let receivedUpdate = false
    const off = [
      on('updater.changed', state => { receivedUpdate = true; updateNotice(state) }),
      on('mcp.event', e => add({ id: e.runId, goto: 'runs', text: e.transport.toUpperCase() + '  ·  ' + e.tool + '  ·  ' + e.type })),
      on('agent.stream', event => {
        if (event.type === 'approval') add({
          id: event.card.id, sessionId: event.sessionId, goto: 'workbench',
          text: translate(settings.locale, `approval.${event.card.kind}`) + '  ·  ' + event.card.title,
        }, event.card.status !== 'pending')
      }),
    ]
    void window.modus.updater.state().then(state => {
      if (!receivedUpdate) updateNotice(state)
    }, report)
    function outside(e: MouseEvent) { if (!bell.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', outside)
    return () => { active = false; off.forEach(fn => fn()); document.removeEventListener('mousedown', outside) }
  }, [on, settings.locale, report])
  return <><header className="chrome">
    <button className="icon" title={t('settings.language')} aria-label={t('settings.language')}
      onClick={() => update({ locale: settings.locale === 'zh-CN' ? 'en-US' : 'zh-CN' })}><Languages/></button>
    <button className="icon" data-theme-toggle="" title={t('settings.theme')} aria-label={t('settings.theme')}
      onClick={() => update({ theme: dark ? 'light' : 'dark' })}>{dark ? <Sun/> : <Moon/>}</button>
    <div className="relative" ref={bell}>
      <Icon label={t('app.notifications')} onClick={() => { setOpen(!open); setUnread(false) }}><Bell/>{unread && items.length > 0 && <i/>}</Icon>
      {open && <div className="popover notices stack">
        <h3>{t('app.notifications')}</h3>
        {!items.length && <p className="muted">{l('暂无新通知', 'No new notifications')}</p>}
        {items.map(item => <button key={item.id} onClick={() => { setOpen(false); view(item) }}>{item.text}</button>)}
      </div>}
    </div>
    <Icon label={t('app.help')} onClick={() => setHelp(true)}><CircleHelp/></Icon>
    {info.platform === 'win32' && <div className="window-actions">
      <Icon label={t('window.minimize')} onClick={() => app.window('minimize').catch(report)}><Minus/></Icon>
      <Icon label={t(info.isMaximized ? 'window.restore' : 'window.maximize')} onClick={() => app.window('toggle-maximize').catch(report)}>{info.isMaximized ? <Restore/> : <Square/>}</Icon>
      <Icon label={t('window.close')} onClick={() => app.window('close').catch(report)}><X/></Icon>
    </div>}
    {help && <Modal title={t('app.help') + ' · ' + t('app.about')} onClose={() => setHelp(false)}>
      <div className="stack">
        <img className="brand" src={brand} alt="MODUS"/>
        <p>{info.version} · {info.platform} · {info.arch}</p>
        <p>{l('选择赛制并核对开工确认单，或打开已有目录。通过右侧检查器查看建模进度、项目文件和交付结果。', 'Choose a contest and confirm the project setup, or open an existing directory. Use the inspector to track stages, preview files and export results.')}</p>
        <p className="muted">{l('Enter 发送，Shift + Enter 换行。可直接拖入赛题与数据。', 'Enter sends. Shift + Enter adds a new line. Drop files into the message box to attach them.')}</p>
        <div className="row">
          <button onClick={() => app.openHelp().catch(report)}>{l('查看项目文档', 'Open documentation')}</button>
          <button onClick={() => window.modus.kit.call({ runId: crypto.randomUUID(), name: 'browse_capabilities',
            arguments: { section: 'overview', check: true } }).then(setGuide, report)}>{l('本地能力审计', 'Audit local tools')}</button>
          <button onClick={() => window.modus.kit.call({ runId: crypto.randomUUID(), name: 'get_credential_guide',
            arguments: {} }).then(setGuide, report)}>{l('可选凭证指南', 'Credential guide')}</button>
        </div>
        {guide && <Result result={guide}/>}
      </div>
    </Modal>}
  </header>
  {ready && ready !== dismissed && <div className="update-banner" role="status">
    <span>MODUS {ready} · {t('tray.updateReady')}</span>
    <button disabled={busy} onClick={() => run(window.modus.updater.install)}>{t('updater.overwrite')}</button>
    <Icon label={l('关闭更新提示', 'Dismiss update')} onClick={() => dismiss(ready)}><X/></Icon>
  </div>}</>
}

