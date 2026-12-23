import { useState } from 'react'
import { Bot, Check, Cloud, Pencil, Plus, RefreshCw, Terminal, Trash2, Wifi } from 'lucide-react'
import {
  CREDENTIAL_KINDS, LLM_PROVIDERS, type CliAgent, type ConnectionTest, type CredentialConfig, type CredentialStatus,
  type LlmProvider, type ModelTarget, type ProviderConfig, type ProviderStatus, type SecretChange,
} from '@modus/shared'
import { Modal, useModus } from './ui'
import { KeyBadge, KeyringNotice, SecretField, useAction, useSnapshot } from './management'

const defaults: Record<LlmProvider, [string, string]> = {
  openai: ['https://api.openai.com/v1', 'gpt-5.4'],
  anthropic: ['https://api.anthropic.com/v1', 'claude-sonnet-4-6'],
  deepseek: ['https://api.deepseek.com', 'deepseek-chat, deepseek-reasoner'],
  gemini: ['https://generativelanguage.googleapis.com/v1beta', 'gemini-2.5-pro'],
  ollama: ['http://127.0.0.1:11434', ''],
  'openai-compatible': ['', ''],
  'anthropic-compatible': ['', ''],
}

function ProviderEditor({ original, saved, close }: {
  original: ProviderStatus | 'new'; saved: () => Promise<void>; close: () => void
}) {
  const { t, l } = useModus()
  const { busy, run } = useAction()
  const previous = original === 'new' ? undefined : original
  const [kind, setKind] = useState<LlmProvider>(previous?.provider ?? 'openai')
  const [change, setChange] = useState<SecretChange>()
  const [address, models] = defaults[kind]
  const openai = kind === 'openai' || kind === 'openai-compatible'
  const submit = async (data: FormData) => {
    const config: ProviderConfig = {
      id: previous?.id ?? crypto.randomUUID(),
      name: String(data.get('name')).trim(),
      provider: kind,
      baseUrl: String(data.get('baseUrl')).trim(),
      models: [...new Set(String(data.get('models')).split(/[\n,，]/).map(id => id.trim()).filter(Boolean))],
      enabled: data.has('enabled'),
      ...(openai && { openaiApi: data.get('api') === 'responses' ? 'responses' : 'chat-completions' }),
    }
    if (!config.models.length || !config.name) throw new Error(l('请填写名称和模型 ID。', 'Enter a name and model ID.'))
    await window.modus.providers.save(config, change)
    await saved()
    close()
  }
  return <Modal title={previous ? l('编辑模型服务', 'Edit provider') : l('添加模型服务', 'Add provider')} onClose={close}>
    <form className="stack" onSubmit={e => {
      e.preventDefault()
      const data = new FormData(e.currentTarget)
      void run(() => submit(data))
    }}>
      <label>{l('模型厂商', 'Provider')}
        <select value={kind} disabled={!!previous} onChange={e => { setKind(e.target.value as LlmProvider); setChange(undefined) }}>
          {LLM_PROVIDERS.map(id => <option value={id} key={id}>{t(`provider.${id}`)}</option>)}
        </select>
      </label>
      <div key={kind} className="stack">
        <div className={openai ? 'grid2' : ''}>
          <label>{l('显示名称', 'Display name')}<input required name="name" defaultValue={previous?.name ?? t(`provider.${kind}`)}/></label>
          {openai && <label>API
            <select name="api" defaultValue={previous?.openaiApi ?? (kind === 'openai' ? 'responses' : 'chat-completions')}>
              <option value="responses">Responses</option><option value="chat-completions">Chat Completions</option>
            </select>
          </label>}
        </div>
        <label>{t('settings.baseUrl')}<input type="url" required name="baseUrl" defaultValue={previous?.baseUrl ?? address}/></label>
        <label>{t('settings.model')} · {l('逗号或换行分隔', 'Separate with commas or new lines')}
          <textarea rows={2} required name="models" defaultValue={previous?.models.join(', ') ?? models}/>
        </label>
      </div>
      <SecretField saved={!!previous?.hasApiKey} change={change} onChange={setChange}/>
      <KeyringNotice/>
      <div className="row">
        <label className="row mr-auto"><input type="checkbox" name="enabled" defaultChecked={previous?.enabled ?? true}/>{t('common.enable')}</label>
        <button type="button" onClick={close}>{t('common.cancel')}</button>
        <button className="primary" disabled={busy}>{t('common.save')}</button>
      </div>
    </form>
  </Modal>
}

function DefaultModel({ model }: { model: ModelTarget }) {
  const { l, settings, update } = useModus()
  const { run, busy } = useAction()
  const active = settings.defaultModel
  const selected = active?.kind === 'llm' && model.kind === 'llm'
    ? active.providerId === model.providerId && active.model === model.model
    : active?.kind === 'cli' && model.kind === 'cli' && active.agent === model.agent
  return selected ? <span className="badge"><Check size={15}/>{l('默认模型', 'Default model')}</span>
    : <button disabled={busy} onClick={() => run(() => update({ defaultModel: model }))}>{l('设为默认', 'Make default')}</button>
}

function ProviderRow({ provider, edit, remove }: {
  provider: ProviderStatus; edit: () => void; remove: () => void
}) {
  const { id, name, models, baseUrl, enabled, hasApiKey } = provider
  const { t, l, settings } = useModus()
  const { busy, run } = useAction()
  const current = settings.defaultModel
  const [selected, setSelected] = useState(current?.kind === 'llm' && current.providerId === id ? current.model : '')
  const [test, setTest] = useState<ConnectionTest>()
  const model = models.includes(selected) ? selected : models[0]
  return <section className="card stack">
    <div className="row flex-wrap">
      <span className="mg-symbol"><Bot size={21}/></span>
      <div className="flex-1 min-w-0">
        <h3 className="truncate">{name}</h3>
        <p className="truncate text-sm muted" title={baseUrl}>{baseUrl}</p>
      </div>
      <KeyBadge saved={hasApiKey}/>
      {!enabled && <span className="badge">{t('common.disabled')}</span>}
      <button className="icon" onClick={edit} aria-label={t('common.edit') + ' ' + name}><Pencil size={15}/></button>
      <button className="icon danger" onClick={remove} aria-label={t('common.remove') + ' ' + name}><Trash2 size={15}/></button>
    </div>
    <div className="row flex-wrap">
      <select className="flex-1" aria-label={t('settings.model')} disabled={busy} value={model}
        onChange={e => { setSelected(e.target.value); setTest(undefined) }}>
        {models.map(item => <option key={item}>{item}</option>)}
      </select>
      {enabled && model && <DefaultModel model={{ kind: 'llm', providerId: id, model }}/>}
      <button disabled={busy || !model} onClick={() => model && run(async () => setTest(await window.modus.providers.test(id, model)))}>
        <Wifi size={15}/>{busy ? t('common.loading') : t('settings.test')}
      </button>
    </div>
    {test && <small role="status" className={test.ok ? 'success' : 'error'}>{test.ok ? l('连接成功', 'Connected') : test.message || t('common.error')} · {test.latencyMs} ms</small>}
  </section>
}

export function Providers() {
  const { t, l, info } = useModus()
  const { busy, run } = useAction()
  const { value, loading, refresh } = useSnapshot(window.modus.providers.list)
  const [editing, setEditing] = useState<ProviderStatus | 'new'>()
  const [deleting, setDeleting] = useState<ProviderStatus>()
  const agents: CliAgent[] = ['codex', 'claude-code', 'dsh']
  return <>
    <div className="row justify-between flex-wrap">
      <KeyringNotice/>
      <button className="primary" onClick={() => setEditing('new')}><Plus size={16}/>{l('添加模型服务', 'Add provider')}</button>
    </div>
    {loading && <p className="muted">{t('common.loading')}</p>}
    {value?.length === 0 && <div className="card stack">
      <div className="row"><span className="mg-symbol"><Cloud size={22}/></span>
        <div><h3>{l('使用自己的模型', 'Bring your own model')}</h3>
          <small className="muted">{l('选择服务并填写模型 ID，也可以使用下方的本机 CLI。', 'Choose a provider and model ID, or use a local CLI below.')}</small>
        </div>
      </div>
      <div className="row flex-wrap">{LLM_PROVIDERS.map(id => <span className="badge" key={id}>{t(`provider.${id}`)}</span>)}</div>
    </div>}
    {value?.map(item => <ProviderRow key={JSON.stringify(item)} provider={item} edit={() => setEditing(item)} remove={() => setDeleting(item)}/>)}
    <section className="card stack">
      <div className="row justify-between">
        <h3>{t('settings.cli')}</h3>
        <button disabled={busy} onClick={() => run(window.modus.mcp.connectors)}><RefreshCw size={15}/>{t('plugins.detect')}</button>
      </div>
      <div className="mg-list">{agents.map(id => {
        const cli = info.cli?.find(item => item.agent === id)
        return <div className="mg-item row" key={id}>
          <Terminal size={18} className="muted"/>
          <div className="flex-1 min-w-0">
            <strong>{t(`connector.${id}`)}</strong> <small className="muted">{cli?.version}</small>
            {cli && <p title={cli.executable} className="muted text-sm truncate">{cli.executable}</p>}
          </div>
          {cli ? <DefaultModel model={{ kind: 'cli', agent: id }}/> : <small className="muted">{l('未检测到', 'Not detected')}</small>}
        </div>
      })}</div>
    </section>
    {editing && <ProviderEditor original={editing} close={() => setEditing(undefined)} saved={refresh}/>}
    {deleting && <Modal title={t('common.remove') + ' · ' + deleting.name} onClose={() => setDeleting(undefined)}>
      <div className="stack">
        <p>{l('同时移除此服务已保存的密钥。', 'This also removes the key saved for this provider.')}</p>
        <div className="row justify-end">
          <button onClick={() => setDeleting(undefined)}>{t('common.cancel')}</button>
          <button className="danger" disabled={busy} onClick={() => run(async () => {
            await window.modus.providers.remove(deleting.id)
            setDeleting(undefined)
            await refresh()
          })}>{t('common.remove')}</button>
        </div>
      </div>
    </Modal>}
  </>
}

const initialCredentials: CredentialStatus[] = [
  { kind: 'image', enabled: false, hasApiKey: false, baseUrl: '', model: 'gpt-image-1', protocol: 'auto' },
  { kind: 'vision', enabled: false, hasApiKey: false, baseUrl: '', model: 'gpt-4o', inheritFromReviewer: false },
  { kind: 'reviewer', enabled: false, hasApiKey: false, baseUrl: 'https://api.openai.com/v1', model: 'gpt-5.4' },
  { kind: 'scholar', enabled: false, hasApiKey: false, baseUrl: 'https://datacenter.aminer.cn', provider: 'aminer' },
]

function credentialConfig(kind: CredentialStatus['kind'], data: FormData): CredentialConfig {
  const common = { baseUrl: String(data.get('baseUrl')).trim(), enabled: data.has('enabled') }
  const model = String(data.get('model') ?? '').trim()
  switch (kind) {
    case 'image': return {
      kind, ...common, model,
      protocol: data.get('protocol') as Extract<CredentialConfig, { kind: 'image' }>['protocol'],
      ...(data.get('attempts') && { maxAttemptsPerFigure: Number(data.get('attempts')) }),
      ...(data.get('limit') && { maxFiguresPerProject: Number(data.get('limit')) }),
      ...(data.get('score') && { minVisionScore: Number(data.get('score')) }),
    }
    case 'vision': return { kind, ...common, model, inheritFromReviewer: data.has('inherit') }
    case 'reviewer': return { kind, ...common, model, ...(data.get('timeout') && { timeoutSeconds: Number(data.get('timeout')) }) }
    case 'scholar': return { kind, ...common, provider: 'aminer' }
  }
}

function CredentialEditor({ item, close, saved }: {
  item: CredentialStatus; close: () => void; saved: (status: CredentialStatus) => void
}) {
  const { t, l } = useModus()
  const { busy, run } = useAction()
  const [change, setChange] = useState<SecretChange>()
  return <Modal title={t(`credential.${item.kind}`)} onClose={close}>
    <form className="stack" onSubmit={e => {
      e.preventDefault()
      const config = credentialConfig(item.kind, new FormData(e.currentTarget))
      void run(async () => {
        saved(await window.modus.credentials.save(config, change))
        close()
      })
    }}>
      <label>{t('settings.baseUrl')}<input type="url" name="baseUrl" defaultValue={item.baseUrl}/></label>
      {item.kind !== 'scholar' && <label>{t('settings.model')}<input name="model" defaultValue={item.model}/></label>}
      {item.kind === 'image' && <>
        <label>{l('生图协议', 'Image protocol')}
          <select name="protocol" defaultValue={item.protocol}>
            {['auto', 'openai-images', 'gemini', 'openai-chat'].map(protocol => <option key={protocol}>{protocol}</option>)}
          </select>
        </label>
        <div className="grid3">
          <label>{l('每图尝试上限', 'Attempts per figure')}<input type="number" name="attempts" min="1" defaultValue={item.maxAttemptsPerFigure}/></label>
          <label>{l('每项目图数上限', 'Figures per project')}<input type="number" name="limit" min="0" defaultValue={item.maxFiguresPerProject}/></label>
          <label>{l('视觉评分下限', 'Minimum score')}<input type="number" name="score" min="0" max="10" step="0.1" defaultValue={item.minVisionScore}/></label>
        </div>
      </>}
      {item.kind === 'vision' && <label className="row"><input type="checkbox" name="inherit" defaultChecked={item.inheritFromReviewer}/>
        {l('复用审稿服务的地址与密钥', 'Reuse the reviewer URL and key')}</label>}
      {item.kind === 'reviewer' && <label>{l('超时秒数', 'Timeout in seconds')}
        <input type="number" name="timeout" min="1" defaultValue={item.timeoutSeconds}/></label>}
      <SecretField saved={item.hasApiKey} change={change} onChange={setChange}/>
      <KeyringNotice/>
      <div className="row">
        <label className="row mr-auto"><input type="checkbox" name="enabled" defaultChecked={item.enabled}/>{t('common.enable')}</label>
        <button type="button" onClick={close}>{t('common.cancel')}</button>
        <button className="primary" disabled={busy}>{t('common.save')}</button>
      </div>
    </form>
  </Modal>
}

export function Credentials() {
  const { t, l, toast } = useModus()
  const { value, accept, loading, refresh } = useSnapshot(window.modus.credentials.list)
  const { busy, run } = useAction()
  const [editing, setEditing] = useState<CredentialStatus>()
  const [sync, setSync] = useState<'to-kit' | 'from-kit'>()
  return <>
    <p className="muted">{t('settings.offline')}</p>
    <div className="grid2">
      {value && CREDENTIAL_KINDS.map((kind, index) => {
        const item = value.find(credential => credential.kind === kind) ?? initialCredentials[index]!
        return <div className="card stack" key={kind}>
          <div className="row justify-between">
            <code className="badge">[{kind}]</code>
            <small className={item.enabled ? 'success' : 'muted'}>{t(item.enabled ? 'common.enabled' : 'common.disabled')}</small>
          </div>
          <h3>{t(`credential.${kind}`)}</h3>
          <p className="muted text-sm truncate">{kind === 'scholar' ? 'AMiner' : 'model' in item && item.model || '—'}</p>
          <div className="row justify-between">
            <KeyBadge saved={item.hasApiKey}/>
            <button disabled={busy} aria-label={t('common.edit') + ' ' + t(`credential.${kind}`)} onClick={() => setEditing(item)}>
              <Pencil size={14}/>{t('common.edit')}
            </button>
          </div>
        </div>
      })}
    </div>
    {!value && (loading ? <p>{t('common.loading')}</p> : <button onClick={refresh}>{t('common.retry')}</button>)}
    <div className="card stack">
      <code>~/.mathagent/config.toml</code>
      <div className="row flex-wrap">
        <button disabled={busy || !value} onClick={() => setSync('from-kit')}>{t('settings.importKit')}</button>
        <button disabled={busy || !value} onClick={() => setSync('to-kit')}>{t('settings.exportKit')}</button>
      </div>
    </div>
    {editing && <CredentialEditor item={editing} close={() => setEditing(undefined)}
      saved={next => accept([...(value ?? []).filter(item => item.kind !== next.kind), next])}/>}
    {sync && <Modal title={t(sync === 'to-kit' ? 'settings.exportKit' : 'settings.importKit')} onClose={() => setSync(undefined)}>
      <div className="stack">
        <p>{sync === 'to-kit'
          ? l('同步会覆盖配置中的对应项，并在 ~/.mathagent/config.toml 中以明文保存密钥。', 'Sync replaces matching settings and writes plain-text keys to ~/.mathagent/config.toml.')
          : l('导入会用 MathAgent 配置覆盖对应的本机设置和密钥。', 'Import replaces matching local settings and keys with the MathAgent configuration.')}</p>
        <div className="row justify-end">
          <button onClick={() => setSync(undefined)}>{t('common.cancel')}</button>
          <button className="primary" disabled={busy} onClick={() => run(async () => {
            accept(await window.modus.credentials.sync(sync))
            toast(t('common.success'))
            setSync(undefined)
          })}>{t('common.confirm')}</button>
        </div>
      </div>
    </Modal>}
  </>
}
