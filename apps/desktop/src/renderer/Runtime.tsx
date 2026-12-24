import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Activity, CircleCheck, CircleAlert, RefreshCw, Square, Wrench } from 'lucide-react'
import type { PythonConfig, RuntimeDiagnostic } from '@modus/shared'
import { useModus } from './ui'
import { useAction, useSnapshot } from './management'

const sources = ['auto', 'system', 'bundled', 'uv', 'custom'] as const
const mirrors = ['pypi', 'tsinghua', 'aliyun', 'ustc', 'custom'] as const

// A uv setup belongs to the application and can outlive the settings panel.
const listeners = new Set<() => void>()
type SetupProgress = { installing: boolean; log: string; percent?: number | undefined; diagnostics?: RuntimeDiagnostic[] }
const idle: SetupProgress = { installing: false, log: '' }
let progress = idle
const readDiagnostics = () => progress.installing ? Promise.resolve([]) : window.modus.runtime.doctor()
function publish(next: typeof progress) {
  progress = next
  listeners.forEach(listener => listener())
}
function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}
export function usePythonSetup() {
  return useSyncExternalStore(subscribe, () => progress)
}

export async function install(action: 'initialize' | 'repair', config?: PythonConfig) {
  if (progress.installing) return
  publish({ ...idle, installing: true })
  const off = window.modus.on('runtime.progress', ({ message, percent }) => {
    publish({ installing: true, log: (progress.log + message.trimEnd() + '\n').slice(-32768), percent })
  })
  try {
    if (config) await window.modus.runtime.configure(config)
    const diagnostics = await window.modus.runtime.setup(action)
    publish({ ...progress, diagnostics, installing: false })
  }
  finally {
    off()
    if (progress.installing) publish({ ...progress, installing: false })
  }
}

function Report({ items }: { items: RuntimeDiagnostic[] }) {
  const { l, t } = useModus()
  const status = {
    ready: l('可用', 'Ready'), missing: l('未检测到', 'Missing'), outdated: t('plugins.outdated'), error: l('异常', 'Error'),
  }
  const tex = l('安装带有 XeLaTeX 的 TeX 发行版，并添加到 PATH。', 'Install a TeX distribution with XeLaTeX on PATH.')
  const guide: Record<RuntimeDiagnostic['component'], [string, string]> = {
    texlive: ['TeX Live', tex], mactex: ['MacTeX', tex], miktex: ['MiKTeX', tex],
    mathagent: ['mma doctor', l('确认 Python 与依赖齐全后重新体检。', 'Check Python and dependencies, then run diagnostics again.')],
    node: ['Node.js', l('重新安装桌面应用或配置 Node.js。', 'Reinstall the app or configure Node.js.')],
    python: ['Python', l('选择 Python 3.11+ 或用 uv 初始化环境。', 'Select Python 3.11+ or initialize with uv.')],
    uv: ['uv', l('将 uv 添加到 PATH，重启应用。', 'Add uv to PATH and restart the app.')],
    pandoc: ['Pandoc', l('安装 Pandoc 并添加到 PATH。', 'Install Pandoc on PATH.')],
    drawio: ['Draw.io', l('安装 draw.io 桌面端以导出图示。', 'Install draw.io Desktop for diagram export.')],
    playwright: ['Playwright', l('修复 Python 环境以安装 Playwright。', 'Repair the Python environment to install Playwright.')],
    chrome: ['Chrome', l('安装 Chrome 或 Edge 以渲染网页。', 'Install Chrome or Edge for HTML rendering.')],
    edge: ['Edge', l('安装 Edge 或 Chrome 以渲染网页。', 'Install Edge or Chrome for HTML rendering.')],
  }
  return <div className="mg-list">
    {items.map(({ component, status: state, version, message, path, details }) => {
      const [title, hint] = guide[component]
      const ready = state === 'ready'
      const missing = Array.isArray(details?.missing) ? details.missing : []
      return <div className="mg-item" key={component}>
        <div className="row">
          {ready ? <CircleCheck className="success" size={17}/> : <CircleAlert className="mg-warning" size={17}/>}
          <strong>{title}</strong>
          <small className="muted flex-1 truncate" title={version}>{version}</small>
          <small className={ready ? 'success' : 'mg-warning'}>{status[state]}</small>
        </div>
        <div className="text-sm muted break-words">
          {path && <p>{path}</p>}
          {message && <p className="error">{message}</p>}
          {!ready && <p>{hint}</p>}
          {missing.length > 0 && <p className="mg-warning">{l('缺少依赖', 'Missing packages')} · {missing.join(', ')}</p>}
        </div>
        {details && <details><summary>{t('common.details')}</summary><pre className="mg-code">{JSON.stringify(details, null, 2)}</pre></details>}
      </div>
    })}
  </div>
}

export function Runtime({ diagnosticsOnly = false }: { diagnosticsOnly?: boolean }) {
  const { t, l, settings, report, toast } = useModus()
  const { busy: saving, run } = useAction()
  const { installing, log, percent, diagnostics } = usePythonSetup()
  const busy = installing || saving
  const { value, accept, refresh, loading } = useSnapshot(readDiagnostics)
  const [source, setSource] = useState(settings.python.source)
  const [mirror, setMirror] = useState(settings.python.mirror === 'official' ? 'pypi' : settings.python.mirror)
  const [customMirrorUrl, setUrl] = useState(settings.python.customMirrorUrl ?? '')
  const [executable, setExecutable] = useState(settings.python.executable ?? '')
  const output = useRef<HTMLPreElement>(null)
  const previous = useRef(installing)
  useEffect(() => {
    setMirror(settings.python.mirror === 'official' ? 'pypi' : settings.python.mirror)
  }, [settings.python.mirror])
  useEffect(() => {
    if (previous.current && !installing) {
      if (diagnostics) {
        setSource('uv')
        accept(diagnostics)
      } else void refresh()
    }
    previous.current = installing
  }, [installing, accept, refresh, diagnostics])
  useEffect(() => {
    if (output.current) output.current.scrollTop = output.current.scrollHeight
  }, [log])
  async function apply(action: string | null | undefined) {
    const config: PythonConfig = {
      source, mirror,
      ...(source === 'custom' && { executable: executable.trim() }),
      ...(mirror === 'custom' && { customMirrorUrl: customMirrorUrl.trim() }),
    }
    publish(idle)
    const current = settings.python
    if (action !== 'initialize' && action !== 'repair') {
      accept(await window.modus.runtime.configure(config))
    } else {
      if (current.source !== source || current.mirror !== mirror || current.executable !== config.executable
          || current.customMirrorUrl !== config.customMirrorUrl) {
        accept(await window.modus.runtime.configure(config))
      }
      await install(action)
    }
    toast(t('common.success'))
  }
  return <>
    {!diagnosticsOnly && <form className="card stack" onSubmit={e => {
      e.preventDefault()
      void run(() => apply((e.nativeEvent as SubmitEvent).submitter?.getAttribute('name')))
    }}>
      <div className="grid2">
        <label>Python 3.11+
          <select disabled={busy} value={source} onChange={e => setSource(e.target.value as PythonConfig['source'])}>
            {sources.map(key => <option key={key} value={key}>{t(`runtime.${key}`)}{key === 'bundled' && ' · runtime/python'}</option>)}
          </select>
        </label>
        <label>{t('runtime.mirror')}
          <select disabled={busy} value={mirror} onChange={e => setMirror(e.target.value as typeof mirror)}>
            {mirrors.map(key => <option key={key} value={key}>{t(`mirror.${key}`)}</option>)}
          </select>
        </label>
      </div>
      {source === 'custom' && <label>{t('runtime.custom')}<input required disabled={busy} value={executable} onChange={e => setExecutable(e.target.value)}/></label>}
      {mirror === 'custom' && <label>{t('mirror.custom')}<input required type="url" disabled={busy} value={customMirrorUrl} onChange={e => setUrl(e.target.value)}/></label>}
      <div className="row flex-wrap">
        <button disabled={busy}>{t('common.save')}</button>
        <button className="primary" disabled={busy} name="initialize"><Wrench size={16}/>{t('runtime.initialize')}</button>
        <button disabled={busy} name="repair"><RefreshCw size={16}/>{t('runtime.repair')}</button>
        {installing && <button type="button" className="danger" onClick={() => window.modus.runtime.abort().catch(report)}><Square size={14}/>{t('agent.stop')}</button>}
      </div>
      {busy && <progress max={100} value={percent} aria-label={t('common.loading')}/>}
      {log && <pre className="mg-code" ref={output} role="log">{log}</pre>}
    </form>}
    <div className="card stack">
      <div className="row flex-wrap">
        <h3 className="flex-1">{t('plugins.components')}</h3>
        <button disabled={loading || busy} onClick={refresh}><Activity size={16}/>{loading ? t('common.loading') : t('runtime.doctor')}</button>
      </div>
      {value && <Report items={value}/>}
    </div>
  </>
}
