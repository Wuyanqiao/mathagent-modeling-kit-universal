import { useEffect, useState } from 'react'
import {
  Bot, CheckCircle2, Download, FolderOpen, Gauge, KeyRound, Laptop, MonitorCog, Moon, Palette, RefreshCw, ShieldCheck,
  ShieldQuestion, Sun, Terminal, Zap,
} from 'lucide-react'
import { EXECUTION_POLICIES, LOCALES, MODUS_VERSION, type Locale } from '@modus/shared'
import { useModus, Copy } from './ui'
import { useAction, useSnapshot } from './management'
import { Credentials, Providers } from './Models'
import { Runtime } from './Runtime'

const sections = {
  providers: [Bot, Providers],
  credentials: [KeyRound, Credentials],
  runtime: [Terminal, Runtime],
  policy: [ShieldCheck, Policy],
  appearance: [Palette, Appearance],
  updates: [RefreshCw, Updates],
} as const
type Section = keyof typeof sections

export function Settings({ initialTab }: { initialTab?: string }) {
  const { t } = useModus()
  const [tab, setTab] = useState<Section>(initialTab && Object.hasOwn(sections, initialTab) ? initialTab as Section : 'providers')
  const Panel = sections[tab][1]
  return <div className="page">
    <h1>{t('nav.settings')}</h1>
    <div className="settings-layout">
      <nav className="settings-nav" aria-label={t('nav.settings')}>
        {(Object.keys(sections) as Section[]).map(key => {
          const Icon = sections[key][0]
          return <button key={key} aria-current={tab === key ? 'page' : undefined} onClick={() => setTab(key)}>
            <Icon size={18}/>{t(`settings.${key}`)}
          </button>
        })}
      </nav>
      <section className="stack min-w-0">
        <h2>{t(`settings.${tab}`)}</h2>
        <Panel/>
      </section>
    </div>
  </div>
}

function Policy() {
  const { settings, update, t, l } = useModus()
  const { run, busy } = useAction()
  const icons = { balanced: Gauge, strict: ShieldQuestion, sprint: Zap }
  return <div className="stack">
    {EXECUTION_POLICIES.map(executionPolicy => {
      const Icon = icons[executionPolicy]
      return <button disabled={busy} className="mg-choice card" key={executionPolicy}
        aria-pressed={executionPolicy === settings.executionPolicy} onClick={() => run(() => update({ executionPolicy }))}>
        <span className="mg-symbol"><Icon size={23}/></span>
        <div className="flex-1">
          <strong>{t(`policy.${executionPolicy}`)}</strong>
          {executionPolicy === 'balanced' && <small className="badge ml-2">{l('默认', 'Default')}</small>}
          <p className="muted mt-1">{t(`policy.${executionPolicy}Hint`)}</p>
        </div>
        {executionPolicy === settings.executionPolicy && <CheckCircle2 size={19}/>}
      </button>
    })}
  </div>
}

function Appearance() {
  const { settings, update, t, l, info } = useModus()
  const { value: directory } = useSnapshot(window.modus.workspace.defaultDir)
  const { run, busy } = useAction()
  const icons = { light: Sun, dark: Moon, system: Laptop }
  return <><div className="card stack">
    <h3>{t('settings.theme')}</h3>
    <div className="grid3">
      {(['light', 'dark', 'system'] as const).map(theme => {
        const Icon = icons[theme]
        return <button key={theme} disabled={busy} className="mg-choice mg-theme" aria-pressed={theme === settings.theme}
          onClick={() => run(() => update({ theme }))}>
          <span className={`theme-sample ${theme}`}/>
          <span className="row"><Icon size={17}/>{t(`theme.${theme}`)}</span>
        </button>
      })}
    </div>
    <label>{t('settings.language')}
      <select disabled={busy} value={settings.locale} onChange={e => run(() => update({ locale: e.target.value as Locale }))}>
        {LOCALES.map(locale => <option value={locale} key={locale}>{locale === 'zh-CN' ? '简体中文' : 'English'}</option>)}
      </select>
    </label>
  </div>
  <div className="card stack">
    <h3>{t('settings.defaultWorkspaceDir')}</h3>
    <div className="row">
      <input readOnly className="flex-1" aria-label={t('settings.defaultWorkspaceDir')}
        value={settings.defaultWorkspaceDir ?? directory ?? ''} title={settings.defaultWorkspaceDir ?? directory}/>
      <button disabled={busy} onClick={() => run(async () => {
        const defaultWorkspaceDir = await window.modus.workspace.chooseDirectory()
        if (defaultWorkspaceDir) await update({ defaultWorkspaceDir })
      })}><FolderOpen/>{l('更改位置', 'Change folder')}</button>
    </div>
    {info.platform !== 'linux' && (['closeToTray', 'launchAtLogin'] as const).map(key =>
      <label className="row" key={key}>
        <input type="checkbox" disabled={busy} checked={settings[key]}
          onChange={e => run(() => update({ [key]: e.target.checked }))}/>
        {t(`settings.${key}`)}
      </label>)}
  </div></>
}

const dmgCommand = 'xattr -cr /Applications/Modus.app'
const mb = (bytes: number) => (bytes / 1048576).toFixed(1) + ' MiB'

function Updates() {
  const { settings, info, t, l, toast, report } = useModus()
  const { value: state, accept, refresh } = useSnapshot(window.modus.updater.state)
  const { busy, run } = useAction()
  const [autoCheck, setAutoCheck] = useState(settings.updates.autoCheck)
  const [autoDownload, setAutoDownload] = useState(settings.updates.autoDownload)
  const [mirrorUrl, setMirror] = useState(settings.updates.mirrorUrl ?? '')
  const [proxyUrl, setProxy] = useState(settings.updates.proxyUrl ?? '')
  useEffect(() => window.modus.on('updater.changed', accept), [accept])
  const save = async () => {
    if (mirrorUrl.trim() === (settings.updates.mirrorUrl ?? '') && proxyUrl.trim() === (settings.updates.proxyUrl ?? '')
        && autoCheck === settings.updates.autoCheck && autoDownload === settings.updates.autoDownload) return
    await window.modus.settings.update({ updates: {
      autoCheck, autoDownload,
      ...(mirrorUrl.trim() && { mirrorUrl: mirrorUrl.trim() }), ...(proxyUrl.trim() && { proxyUrl: proxyUrl.trim() }),
    } })
  }
  const cancellable = state && ['checking', 'downloading', 'verifying'].includes(state.status)
  const locked = busy || cancellable || state?.status === 'installing'
  const mac = info.platform === 'darwin'
  return <>
    <div className="card stack">
      <div className="row flex-wrap">
        <span className="mg-symbol"><MonitorCog size={22}/></span>
        <div className="flex-1">
          <h3>{t('updater.current')} · {info.version || MODUS_VERSION}</h3>
          <small className="muted">{mac ? 'macOS' : 'Windows'} · {info.arch}</small>
        </div>
        {cancellable
          ? <button onClick={() => window.modus.updater.cancel().catch(report)}>{t('common.cancel')}</button>
          : <button disabled={locked} form="update-settings" name="check" className="primary"><RefreshCw size={16}/>{t('updater.check')}</button>}
      </div>
      {state && <div className="row" role="status">
        <strong className={state.status === 'error' ? 'error' : ''}>{t(`updater.${state.status}`)}</strong>
        {state.status === 'up-to-date' && <small>{new Date(state.checkedAt).toLocaleString(settings.locale)}</small>}
        {'manifest' in state && <span className="badge">{state.manifest.version}</span>}
      </div>}
      {state?.status === 'error' && <div className="error break-all">
        {state.phase === 'verify' && <p>{t('updater.checksumError')}</p>}{state.message}
      </div>}
      {state && 'asset' in state && <>
        <details open><summary>{t('updater.notes')}</summary><p className="whitespace-pre-wrap">{state.manifest.releaseNotes}</p></details>
        <div className="mg-panel">
          <p>{state.asset.name} · {mb(state.asset.size)}</p>
          <small className="break-all">SHA-256 · {state.asset.sha256}</small>
          {'path' in state && <p className="break-all">{state.path}</p>}
        </div>
        {state.status === 'downloading' && <>
          <progress value={state.downloadedBytes} max={state.totalBytes || 1} aria-label={t('updater.downloading')}/>
          <small>{mb(state.downloadedBytes)} / {mb(state.totalBytes)}</small>
        </>}
        {state.status === 'available' && <button className="primary self-start" disabled={busy}
          onClick={() => run(async () => { await window.modus.updater.download(); await refresh() })}>
          <Download size={16}/>{t('updater.download')}
        </button>}
        {state.status === 'ready' && state.verified && <button className="primary self-start" disabled={busy}
          onClick={() => run(window.modus.updater.install)}><RefreshCw size={16}/>{t('updater.overwrite')}</button>}
      </>}
      <small className="mg-warning">{t('updater.unsigned')}</small>
      {mac && <div className="mg-panel">
        <p>{l('若无法自动覆盖，请将 Modus.app 拖到「应用程序」。确认来源可信后，如系统仍阻止打开，可在终端执行以下命令。', 'If automatic replacement is unavailable, drag Modus.app to Applications. If macOS blocks a trusted copy, run this in Terminal.')}</p>
        <div className="row"><code>{dmgCommand}</code><Copy text={dmgCommand}/></div>
      </div>}
    </div>
    <form className="card stack" id="update-settings" onSubmit={e => {
      e.preventDefault()
      const check = (e.nativeEvent as SubmitEvent).submitter?.getAttribute('name') === 'check'
      void run(async () => {
        await save()
        if (check) {
          await window.modus.updater.check()
          await refresh()
        }
        else toast(t('common.success'))
      })
    }}>
      <label className="row"><input disabled={locked} type="checkbox" checked={autoCheck} onChange={e => setAutoCheck(e.target.checked)}/>{t('updater.autoCheck')}</label>
      <label className="row"><input disabled={locked} type="checkbox" checked={autoDownload} onChange={e => setAutoDownload(e.target.checked)}/>{t('updater.autoDownload')}</label>
      <div className="grid2">
        <label>{t('updater.mirror')}<input type="url" disabled={locked} value={mirrorUrl} onChange={e => setMirror(e.target.value)} placeholder="https://…"/></label>
        <label>{t('updater.proxy')}<input type="url" disabled={locked} value={proxyUrl} onChange={e => setProxy(e.target.value)} placeholder="http://127.0.0.1:7890"/></label>
      </div>
      <button className="self-start" disabled={locked}>{t('common.save')}</button>
    </form>
  </>
}
