import { useEffect, useState } from 'react'
import { Blocks, BookMarked, Download, PlugZap, Plus, Puzzle, RefreshCw } from 'lucide-react'
import type { ExtensionManifest, ExtensionStatus, ExternalMcpServer, SecretChange } from '@modus/shared'
import { Modal, useModus } from './ui'
import { KeyringNotice, SecretField, useAction, useSnapshot } from './management'

export function Extensions() {
  const { t, l, toast } = useModus()
  const { value, accept, refresh, loading } = useSnapshot(window.modus.extensions.list)
  const { busy, run } = useAction()
  const [adding, setAdding] = useState(false)
  const [removing, setRemoving] = useState<ExtensionManifest>()
  const api = window.modus.extensions
  useEffect(() => window.modus.on('extensions.changed', accept), [accept])
  const core = value?.filter(item => item.builtin) ?? []
  const local = value?.filter(item => !item.builtin) ?? []
  const importLocal = (kind: 'skill' | 'cordis') => run(async () => {
    const result = await api.importLocal(kind)
    if (!result) return
    await refresh()
    toast(t('common.success') + ' · ' + result.manifest.name)
  })
  const stateLabel = {
    active: l('运行中', 'Active'), loading: t('common.loading'), inactive: l('未运行', 'Inactive'), error: l('异常', 'Error'),
  }
  const groups = [
    { kind: 'mcp-server', icon: PlugZap, name: t('plugins.mcp'), action: () => setAdding(true), text: t('common.add') + ' MCP',
      detail: l('通过标准输入输出、HTTP 或 SSE 接入服务。', 'Connect over stdio, HTTP or SSE.') },
    { kind: 'skill', icon: BookMarked, name: t('plugins.skills'), action: () => importLocal('skill'), text: t('common.import') + ' SKILL.md',
      detail: l('导入带有 name 和 description 的技能文件。', 'Choose a skill with name and description metadata.') },
    { kind: 'cordis', icon: Puzzle, name: t('plugins.cordis'), action: () => importLocal('cordis'), text: t('common.import') + ' JSON',
      detail: l('仅导入可信清单，插件在主进程执行。', 'Import trusted manifests only. Plugins run in the main process.') },
  ]
  return <>
    <div className="row justify-between">
      <h2>{l('扩展管理', 'Manage extensions')}</h2>
      <button disabled={busy || loading} onClick={refresh}><RefreshCw size={16}/>{t('common.refresh')}</button>
    </div>
    {groups.map(({ kind, icon: Icon, name, action, text, detail }) => <section className="card stack" key={kind}>
      <div className="row flex-wrap">
        <span className="mg-symbol"><Icon size={21}/></span>
        <div className="flex-1"><h3>{name}</h3><small className="muted">{detail}</small></div>
        <button disabled={busy || !value} className={kind === 'mcp-server' ? 'primary' : ''} onClick={action}>
          {kind === 'mcp-server' ? <Plus size={16}/> : <Download size={16}/>}{text}
        </button>
      </div>
      <div className="mg-list">
        {local.filter(item => item.manifest.kind === kind).map(({ manifest, enabled, status, error }) => <div key={manifest.id} className="mg-item">
          <div className="row flex-wrap">
            <strong>{manifest.name}</strong>
            <span className="badge">{manifest.kind === 'mcp-server' ? manifest.server.transport : manifest.version}</span>
            <small className={status === 'active' ? 'success' : status === 'error' ? 'error' : 'muted'}>{stateLabel[status]}</small>
            <button className="ml-auto" disabled={busy} onClick={() => run(async () => {
              try { await api.enable(manifest.id, !enabled) } finally { await refresh() }
            })}>{t(enabled ? 'common.disable' : 'common.enable')}</button>
            <button className="danger" disabled={busy} onClick={() => setRemoving(manifest)}>{t('plugins.uninstall')}</button>
          </div>
          <small className="muted break-all">{manifest.entry}</small>
          {manifest.description && <p>{manifest.description}</p>}
          {error && <p className="error break-all">{error}</p>}
        </div>)}
      </div>
    </section>)}
    <section className="card stack">
      <h3 className="row"><Blocks size={18}/>{l('内核插件', 'Core plugins')} · {core.length}</h3>
      <div className="mg-list">
        {core.map(({ manifest, status }) => <div className="mg-item row flex-wrap" key={manifest.id}>
          <code>{manifest.name}</code>
          <small className="muted flex-1">{manifest.version} · {manifest.entry}</small>
          <small className={status === 'active' ? 'success' : 'muted'}>{stateLabel[status]}</small>
        </div>)}
      </div>
    </section>
    {adding && <ServerEditor close={() => setAdding(false)} items={local} refresh={refresh}/>}
    {removing && <Modal title={t('plugins.uninstall') + ' · ' + removing.name} onClose={() => setRemoving(undefined)}>
      <div className="stack">
        <p className="break-all">{removing.entry}</p>
        <div className="row justify-end">
          <button onClick={() => setRemoving(undefined)}>{t('common.cancel')}</button>
          <button className="danger" disabled={busy} onClick={() => run(async () => {
            await api.uninstall(removing.id)
            setRemoving(undefined)
            await refresh()
          })}>{t('common.confirm')}</button>
        </div>
      </div>
    </Modal>}
  </>
}

function ServerEditor({ items, close, refresh }: {
  items: ExtensionStatus[]; close: () => void; refresh: () => Promise<void>
}) {
  const { t, l } = useModus()
  const { busy, run } = useAction()
  const [transport, setTransport] = useState<ExternalMcpServer['transport']>('stdio')
  const [change, setChange] = useState<SecretChange>()
  async function submit(data: FormData) {
    const id = String(data.get('id')).trim()
    if (items.some(item => item.manifest.id === 'mcp:' + id)) {
      throw new Error(l('服务 ID 已存在。', 'A server with this ID already exists.'))
    }
    const entry = String(data.get('entry')).trim()
    if (!entry) throw new Error(t('common.required'))
    const args = String(data.get('args') ?? '').split(/\r?\n/).filter(line => line.length > 0)
    const server: ExternalMcpServer = transport === 'stdio'
      ? { transport, command: entry, args }
      : { transport, url: entry, hasBearerToken: change?.action === 'set' }
    try {
      await window.modus.extensions.install({
        id: 'mcp:' + id, kind: 'mcp-server', name: id, version: 'local', entry, server,
      }, transport === 'stdio' ? undefined : change)
      close()
    } finally { await refresh() }
  }
  return <Modal title={t('common.add') + ' MCP'} onClose={close}>
    <form className="stack" onSubmit={e => {
      e.preventDefault()
      const data = new FormData(e.currentTarget)
      void run(() => submit(data))
    }}>
      <div className="grid2">
        <label>{l('服务 ID', 'Server ID')}<input name="id" required maxLength={32} pattern="[A-Za-z0-9\-]{1,32}" placeholder="my-server"/></label>
        <label>{l('传输方式', 'Transport')}
          <select value={transport} onChange={e => { setTransport(e.target.value as typeof transport); setChange(undefined) }}>
            <option value="stdio">stdio</option><option value="http">Streamable HTTP</option><option value="sse">SSE</option>
          </select>
        </label>
      </div>
      {transport === 'stdio' ? <>
        <label>{l('可执行命令', 'Executable')}<input name="entry" required placeholder="node"/></label>
        <label>{l('命令参数，每行一个', 'Arguments, one per line')}<textarea name="args" rows={4} placeholder="/path/to/server.js"/></label>
        <small className="mg-warning">{l('仅运行可信命令。请勿把令牌或密码写入参数。', 'Run trusted commands only. Keep tokens and passwords out of arguments.')}</small>
      </> : <>
        <label>URL<input name="entry" type="url" required placeholder="https://…/mcp"/></label>
        <SecretField saved={false} change={change} onChange={setChange} bearer/>
        <KeyringNotice/>
      </>}
      <div className="row justify-end">
        <button type="button" onClick={close}>{t('common.cancel')}</button>
        <button className="primary" disabled={busy}>{busy ? t('common.loading') : t('common.add')}</button>
      </div>
    </form>
  </Modal>
}
