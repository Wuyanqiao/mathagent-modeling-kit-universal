import { useState } from 'react'
import { Check, ChevronDown, Cloud, Pencil, Plus, RefreshCw, Search, Terminal, Trash2, Wifi } from 'lucide-react'
import {
  CREDENTIAL_KINDS, LLM_PROVIDERS, formatTokenCount, inferDefaultModelProfile, normalizeModelProfiles,
  normalizeProviderConfig, parseTokenCount, type CliAgent, type ConnectionTest, type CredentialConfig,
  type CredentialStatus, type LlmProvider, type ModelProfile, type ModelReasoningConfig, type ModelTarget,
  type ProviderStatus, type ReasoningTier, type SecretChange,
} from '@modus/shared'
import { Modal, useModus } from './ui'
import { KeyBadge, KeyringNotice, SecretField, useAction, useSnapshot } from './management'
import './models.css'

const defaults: Record<LlmProvider, [string, ...string[]]> = {
  openai: ['https://api.openai.com/v1', 'gpt-5.4'],
  anthropic: ['https://api.anthropic.com/v1', 'claude-sonnet-4-6'],
  deepseek: ['https://api.deepseek.com', 'deepseek-chat', 'deepseek-reasoner'],
  gemini: ['https://generativelanguage.googleapis.com/v1beta', 'gemini-2.5-pro'],
  ollama: ['http://127.0.0.1:11434'],
  'openai-compatible': [''],
  'anthropic-compatible': [''],
}

// Preserve incomplete input while typing. Only validated numbers cross IPC.
type ModelDraft = Omit<ModelProfile, 'contextWindow' | 'maxOutputTokens'> & {
  key: string
  contextWindow: string
  maxOutputTokens: string
}

function draftModel(profile: ModelProfile, key: string = crypto.randomUUID()): ModelDraft {
  return {
    ...profile, key,
    contextWindow: formatTokenCount(profile.contextWindow),
    maxOutputTokens: formatTokenCount(profile.maxOutputTokens),
  }
}

function count(value: string) {
  try { return parseTokenCount(value) } catch { return undefined }
}

function DefaultModel({ model }: { model: ModelTarget }) {
  const { l, settings, update } = useModus()
  const { run, busy } = useAction()
  const active = settings.defaultModel
  const selected = active?.kind === 'llm' && model.kind === 'llm'
    ? active.providerId === model.providerId && active.model === model.model
    : active?.kind === 'cli' && model.kind === 'cli' && active.agent === model.agent
  return selected ? <span className="badge"><Check size={15}/>{l('默认模型', 'Default model')}</span>
    : <button type="button" disabled={busy} onClick={() => run(() => update({ defaultModel: model }))}>{l('设为默认', 'Make default')}</button>
}

function ThinkingEditor({ value, change }: {
  value: ModelReasoningConfig; change: (config: ModelReasoningConfig) => void
}) {
  const { t, l } = useModus()
  const { enabled, tiers, defaultLevel } = value
  const setTiers = (next: ReasoningTier[], preferred = defaultLevel) => {
    const level = next.find(tier => tier.level === preferred)?.level ?? next[0]?.level
    change({ enabled, tiers: next, ...(level !== undefined && { defaultLevel: level }) })
  }
  const edit = (index: number, patch: Partial<ReasoningTier>) => {
    const next = tiers.map((tier, i) => i === index ? { ...tier, ...patch } : tier)
    setTiers(next, tiers[index]?.level === defaultLevel ? next[index]?.level : defaultLevel)
  }
  const toggle = () => {
    if (!enabled && !tiers.length) {
      change({ enabled: true, defaultLevel: 'medium', tiers: ['low', 'medium', 'high'].map(level => ({ level, apiValue: level })) })
    } else change({ ...value, enabled: !enabled })
  }
  const levelLabel = l('档位', 'Level')
  return <div className="model-thinking stack">
    <div className="row justify-between">
      <strong>{l('推理等级', 'Thinking levels')}</strong>
      <button className="model-switch" type="button" role="switch" aria-checked={enabled}
        aria-label={t('thinking.toggle')} onClick={toggle}/>
    </div>
    {enabled && <>
      {tiers.length > 0 && <>
        <label className="model-level">{t('thinking.defaultLevel')}
          <select value={defaultLevel ?? ''} onChange={e => change({ ...value, defaultLevel: e.target.value })}>
            {tiers.map(({ level }, i) => <option key={i} value={level}>{level}</option>)}
          </select>
        </label>
        <div className="model-tier muted"><span>{levelLabel}</span><span>{t('thinking.apiValue')}</span></div>
        {tiers.map(({ level, apiValue }, i) => <div key={i} className="model-tier">
          <input aria-label={levelLabel + ' ' + (i + 1)} name="level" value={level}
            onChange={e => edit(i, { level: e.target.value })} placeholder="high"/>
          <input aria-label={t('thinking.apiValue') + ' ' + (i + 1)} name="apiValue" value={apiValue}
            onChange={e => edit(i, { apiValue: e.target.value })} placeholder="high / 4096"/>
          <button className="icon danger" type="button" aria-label={l('移除档位 ', 'Remove level ') + (i + 1)}
            onClick={() => setTiers(tiers.filter((_, index) => index !== i))}><Trash2 size={15}/></button>
        </div>)}
      </>}
      <button type="button" className="model-link" onClick={() => setTiers([...tiers, { level: '', apiValue: '' }])}>
        <Plus size={15}/>{l('添加档位', 'Add level')}
      </button>
    </>}
  </div>
}

function modelIssue(draft: ModelDraft, duplicate: boolean) {
  if (!draft.id.trim() || duplicate) return 'id'
  if (!count(draft.contextWindow) || !count(draft.maxOutputTokens)) return 'tokens'
  const { enabled, tiers } = draft.reasoning
  if (!enabled) return
  const levels = new Set(tiers.map(tier => tier.level.trim()))
  if (levels.size !== tiers.length || tiers.some(tier => !tier.level.trim() || !tier.apiValue.trim())) return 'tier'
}

function ModelCard({ draft, provider, duplicate, change, remove }: {
  draft: ModelDraft; provider: ProviderStatus | undefined; duplicate: boolean
  change: (patch: Partial<ModelDraft>) => void; remove: () => void
}) {
  const { t, l } = useModus()
  const [expanded, setExpanded] = useState(false)
  const { id, displayName, contextWindow, maxOutputTokens, inputTypes, reasoning } = draft
  const name = displayName.trim() || id || t('settings.model')
  const issue = modelIssue(draft, duplicate)
  return <article className="model-card stack" aria-label={name}>
    <div className="row model-card-head">
      <input name="modelId" aria-label={t('settings.model')} title={t('settings.model')} placeholder={t('settings.model')}
        value={id} aria-invalid={issue === 'id'} onChange={e => change({
          id: e.target.value, ...(displayName === id && { displayName: e.target.value }),
        })}/>
      <input name="displayName" aria-label={t('model.displayName')} title={t('model.displayName')}
        value={displayName} placeholder={id || t('model.displayName')} onChange={e => change({ displayName: e.target.value })}/>
      <button type="button" className="icon model-expand" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
        aria-label={(expanded ? l('收起模型 ', 'Collapse model ') : l('展开模型 ', 'Expand model ')) + name}>
        <ChevronDown size={16}/>
      </button>
      {provider?.enabled && provider.models.includes(id) && !duplicate &&
        <DefaultModel model={{ kind: 'llm', providerId: provider.id, model: id }}/>}
      <button type="button" className="icon danger" aria-label={l('移除模型 ', 'Remove model ') + id} onClick={remove}><Trash2 size={16}/></button>
    </div>
    {expanded && <>
      <div className="model-fields">
        <label>{t('model.contextWindow')}<input name="contextWindow" value={contextWindow} placeholder="128K / 1M"
          aria-invalid={!count(contextWindow)} onChange={e => change({ contextWindow: e.target.value })}/></label>
        <label>{l('最大输出 token 数', 'Maximum output tokens')}<input name="maxOutputTokens" value={maxOutputTokens} placeholder="8K / 65536"
          aria-invalid={!count(maxOutputTokens)} onChange={e => change({ maxOutputTokens: e.target.value })}/></label>
      </div>
      <div className="row model-inputs" role="group" aria-label={t('model.inputTypes')}>
        <span className="muted">{t('model.inputTypes')}</span>
        {(['text', 'image', 'pdf'] as const).map(type => <label key={type}>
          <input type="checkbox" disabled={type === 'text'} checked={inputTypes.includes(type)}
            onChange={e => change({ inputTypes: e.target.checked ? [...inputTypes, type] : inputTypes.filter(item => item !== type) })}/>
          {t(`model.${type}`)}
        </label>)}
      </div>
      <ThinkingEditor value={reasoning} change={reasoning => change({ reasoning })}/>
    </>}
    {issue === 'id' && <small role="alert" className="error">{l('模型 ID 不能为空或重复。', 'Model IDs must be unique and nonempty.')}</small>}
    {issue === 'tokens' && <small role="alert" className="error">{l('请输入正整数或 8K、128K、1M 等简写。', 'Enter a positive token count such as 8192, 128K or 1M.')}</small>}
    {issue === 'tier' && <small role="alert" className="error">{l('请填写档位和 API 参数值，档位名不能重复。', 'Enter a unique level and an API value for each row.')}</small>}
  </article>
}

function AvailableModels({ models, existing, add, close }: {
  models: ModelProfile[]; existing: Set<string>; add: (models: ModelProfile[]) => void; close: () => void
}) {
  const { t, l } = useModus()
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(new Set<string>())
  const search = query.trim().toLowerCase()
  const matches = models.filter(p => (p.id + ' ' + p.displayName).toLowerCase().includes(search))
  const toggle = (id: string) => {
    const next = new Set(selected)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setSelected(next)
  }
  return <Modal title={t('model.discover')} onClose={close}>
    <div className="stack">
      <div className="row model-search">
        <Search size={16}/>
        <input type="search" className="flex-1" aria-label={t('model.search')} placeholder={t('model.search')}
          value={query} onChange={e => setQuery(e.target.value)}/>
      </div>
      <div className="model-picker-list">
        {!matches.length && <p className="muted">{models.length ? t('common.noResults') : t('model.noResults')}</p>}
        {matches.map(({ id, displayName, contextWindow, maxOutputTokens, inputTypes, reasoning }) =>
          <label key={id}>
            <input type="checkbox" aria-label={id} checked={existing.has(id) || selected.has(id)}
              disabled={existing.has(id)} onChange={() => toggle(id)}/>
            <span className="flex-1 min-w-0">
              <strong>{displayName}</strong>{id !== displayName && <small>{id}</small>}
              <small>{t('model.contextWindow')} {formatTokenCount(contextWindow)} · {l('输出', 'Output')} {formatTokenCount(maxOutputTokens)}
                {' · '}{inputTypes.map(type => t(`model.${type}`)).join(' / ')}{reasoning.enabled && l(' · 推理', ' · Thinking')}</small>
            </span>
            {existing.has(id) && <small>{l('已添加', 'Added')}</small>}
          </label>)}
      </div>
      <div className="row justify-end">
        <small className="mr-auto">{l('已选', 'Selected')} {selected.size}</small>
        <button onClick={close}>{t('common.cancel')}</button>
        <button className="primary" disabled={!selected.size}
          onClick={() => add(models.filter(model => selected.has(model.id)))}>{t('model.addSelected')}</button>
      </div>
    </div>
  </Modal>
}

function ProviderPanel({ previous, saved, remove, close }: {
  previous?: ProviderStatus; saved: () => Promise<void>; remove?: () => void; close?: () => void
}) {
  const { t, l, settings } = useModus()
  const { busy, run } = useAction()
  const initial = (kind: LlmProvider) => {
    const [address, ...ids] = defaults[kind]
    const profiles = previous ? normalizeModelProfiles(previous) : ids.map(id => inferDefaultModelProfile(kind, id))
    return {
      kind, name: previous?.name ?? t(`provider.${kind}`), baseUrl: previous?.baseUrl ?? address,
      api: previous?.openaiApi ?? (kind === 'openai' ? 'responses' : 'chat-completions'),
      enabled: previous?.enabled ?? true, models: profiles.map(profile => draftModel(profile)),
    }
  }
  const [draft, setDraft] = useState(() => initial(previous?.provider ?? 'openai'))
  const [editing, setEditing] = useState(!previous)
  const [dirty, setDirty] = useState(false)
  const [editKey, setEditKey] = useState(false)
  const [change, setChange] = useState<SecretChange>()
  const [manual, setManual] = useState('')
  const [available, setAvailable] = useState<ModelProfile[]>()
  const [request, setRequest] = useState<'discover' | 'test' | 'save'>()
  const current = settings.defaultModel
  const [selected, setSelected] = useState(current?.kind === 'llm' && current.providerId === previous?.id ? current.model : '')
  const [test, setTest] = useState<ConnectionTest & { model: string }>()
  const { kind, models, api, name, enabled } = draft
  const baseUrl = draft.baseUrl.trim()
  const openai = kind === 'openai' || kind === 'openai-compatible'
  const apiOption = openai ? { openaiApi: api } : {}
  const endpoint = {
    provider: kind, baseUrl, ...(previous && { providerId: previous.id }), ...(change && { apiKey: change }),
  }

  const update = (patch: Partial<typeof draft>) => {
    setDraft({ ...draft, ...patch })
    setDirty(true)
    setTest(undefined)
  }
  const reset = (kind: LlmProvider) => {
    setDraft(initial(kind))
    setDirty(false)
    setChange(undefined)
    setEditKey(false)
    setManual('')
    setTest(undefined)
    setSelected('')
  }
  const cancel = () => {
    if (previous) {
      reset(previous.provider)
      setEditing(false)
    } else close?.()
  }
  const changeKey = (next?: SecretChange) => {
    setChange(next)
    setDirty(true)
    setTest(undefined)
  }
  const ids = new Set<string>()
  const duplicates = new Set<string>()
  for (const { id } of models) {
    if (ids.has(id.trim())) duplicates.add(id.trim())
    ids.add(id.trim())
  }
  const manualIds = [...new Set(manual.split(/[,，\n]/).map(id => id.trim()).filter(Boolean))]
  const pending = manualIds.filter(id => !ids.has(id)).map(id => inferDefaultModelProfile(kind, id))
  const addModels = (items: ModelProfile[]) => {
    update({ models: [...models, ...items.map(profile => draftModel(profile))] })
    setSelected(items[0]!.id)
    setAvailable(undefined)
  }
  const addManual = () => {
    if (pending.length) {
      addModels(pending)
      setManual('')
    }
  }
  const restore = () => {
    const restored = models.map(model => draftModel(inferDefaultModelProfile(kind, model.id), model.key))
    update({ models: restored.length ? restored : initial(kind).models })
  }
  const discover = () => run(async () => {
    setRequest('discover')
    setAvailable(await window.modus.providers.discover(endpoint))
  })
  const testModel = pending[0]?.id ?? (ids.has(selected) ? selected : models[0]?.id.trim())
  const probe = () => run(async () => {
    setRequest('test')
    setTest(undefined)
    const model = testModel || (await window.modus.providers.discover(endpoint))[0]?.id
    if (!model) throw new Error(l('未发现可用模型，请填写模型 ID 后重试。', 'No models found. Enter a model ID and try again.'))
    const result = previous && !editing && !dirty && !pending.length && testModel
      ? await window.modus.providers.test(previous.id, model)
      : await window.modus.providers.testDraft({ ...endpoint, ...apiOption, model })
    setTest({ ...result, model })
  })
  const invalid = models.some(model => modelIssue(model, duplicates.has(model.id.trim())))
  const canSave = !invalid && !!name.trim() && !!baseUrl && models.length + pending.length > 0
  const submit = () => run(async () => {
    setRequest('save')
    const modelProfiles = models.map(({ id, displayName, inputTypes, reasoning, contextWindow, maxOutputTokens }) => ({
      id: id.trim(), displayName, inputTypes, reasoning, contextWindow: parseTokenCount(contextWindow),
      maxOutputTokens: parseTokenCount(maxOutputTokens),
    })).concat(pending)
    const config = normalizeProviderConfig({
      id: previous?.id ?? crypto.randomUUID(), name: name.trim(), provider: kind, baseUrl, enabled,
      ...apiOption, models: modelProfiles.map(profile => profile.id), modelProfiles,
    })
    await window.modus.providers.save(config, change)
    cancel()
    await saved()
  })
  const key = previous?.apiKeyPreview ?? (previous?.hasApiKey ? l('已保存密钥', 'Key saved') : l('未设置密钥', 'No key'))
  const status = !previous?.enabled ? t('common.disabled')
    : !test ? t('common.enabled') : test.ok ? l('连接成功', 'Connected') : l('连接失败', 'Connection failed')
  const testButton = <button className="model-test" type="button" disabled={busy || !baseUrl} onClick={probe}>
    <Wifi size={15}/>{t(busy && request === 'test' ? 'common.loading' : 'settings.test')}
  </button>
  const form = <form className={editing ? 'provider-editor' : 'provider-inline'} onSubmit={e => {
    e.preventDefault()
    if (canSave && (editing || dirty || editKey || pending.length)) void submit()
  }}>
    <fieldset className="stack" disabled={busy}>
      {editing && <>
        <div className="model-fields">
          <label>{l('模型厂商', 'Provider')}
            <select value={kind} disabled={!!previous} onChange={e => reset(e.target.value as LlmProvider)}>
              {LLM_PROVIDERS.map(id => <option value={id} key={id}>{t(`provider.${id}`)}</option>)}
            </select>
          </label>
          <label>{l('服务名称', 'Provider name')}<input name="name" required value={name} onChange={e => update({ name: e.target.value })}/></label>
        </div>
        <div className="row provider-address">
          <label className="flex-1">{t('settings.baseUrl')}<input type="url" name="baseUrl" required value={draft.baseUrl}
            onChange={e => update({ baseUrl: e.target.value })}/></label>
          {openai && <label>API
            <select name="api" value={api} onChange={e => update({ api: e.target.value as typeof api })}>
              <option value="responses">Responses</option><option value="chat-completions">Chat Completions</option>
            </select>
          </label>}
        </div>
      </>}
      {(editing || editKey) ? <>
        {previous?.hasApiKey && <small className="provider-key">{key}</small>}
        <SecretField saved={!!previous?.hasApiKey} change={change} onChange={changeKey}/>
        {editing && <KeyringNotice/>}
      </> : <div className="row provider-secret">
        <span className="muted">{t('settings.apiKey')}</span>
        <span className="provider-key">{key}</span>
        <button type="button" className="icon" aria-label={l('编辑 API 密钥', 'Edit API key')} onClick={() => setEditKey(true)}><Pencil size={15}/></button>
        {previous?.hasApiKey && <button type="button" className="icon danger" aria-label={t('settings.clearKey')}
          onClick={() => { setEditKey(true); changeKey({ action: 'clear' }) }}><Trash2 size={15}/></button>}
      </div>}
      <div className="row model-tools">
        <strong>{l('模型', 'Models')} · {models.length}</strong>
        <button type="button" className="model-link mr-auto" onClick={restore} title={l('按当前模型 ID 恢复推荐参数', 'Reset parameters for the current IDs')}>
          {t('model.restoreDefaults')}
        </button>
        <button className="model-discover" type="button" onClick={discover} disabled={!baseUrl}>
          <RefreshCw size={15}/>{t(busy && request === 'discover' ? 'model.discovering' : 'model.discover')}
        </button>
      </div>
      <div className="row model-manual">
        <input name="manualModel" className="flex-1" aria-label={t('model.addManual')}
          placeholder={l('输入自定义模型 ID，多个用逗号分隔', 'Enter custom model IDs, separated by commas')}
          value={manual} onChange={e => { setManual(e.target.value); setTest(undefined) }}
          onKeyDown={e => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); addManual() } }}/>
        <button type="button" disabled={!pending.length} onClick={addManual}><Plus size={15}/>{t('model.addManual')}</button>
      </div>
      {manualIds.length > 0 && !pending.length && <small>{l('模型已在列表中。', 'Already in the list.')}</small>}
      <div className="row model-probe">
        <span className="muted">{l('测试模型', 'Test model')}</span>
        <select className="flex-1" name="testModel" aria-label={l('测试模型', 'Test model')} value={testModel ?? ''}
          onChange={e => { setSelected(e.target.value); setTest(undefined) }} disabled={!models.length || !!pending.length}>
          {!testModel && <option value="">{l('自动探测首个可用模型', 'Detect the first available model')}</option>}
          {pending.length > 0 && <option>{pending[0]!.id}</option>}
          {models.map(({ key, id }) => <option key={key}>{id.trim()}</option>)}
        </select>
        {editing && testButton}
      </div>
      {test && <small role="status" className={test.ok ? 'success' : 'error'}>
        {test.ok ? l('连接成功', 'Connected') : test.message || t('common.error')} · {test.latencyMs} ms · {test.model}
      </small>}
      {models.map(model => <ModelCard key={model.key} draft={model} provider={editing ? undefined : previous}
        duplicate={duplicates.has(model.id.trim())}
        change={patch => update({ models: models.map(item => item === model ? { ...item, ...patch } : item) })}
        remove={() => update({ models: models.filter(item => item !== model) })}/>)}
      {(editing || dirty || editKey || pending.length > 0) && <div className="row justify-end provider-footer">
        {editing && <label className="row mr-auto"><input type="checkbox" name="enabled" checked={enabled}
          onChange={e => update({ enabled: e.target.checked })}/>{t('common.enable')}</label>}
        {!models.length && !pending.length && <small>{l('请至少添加一个模型。', 'Add at least one model.')}</small>}
        <button type="button" onClick={cancel}>{t('common.cancel')}</button>
        <button className="primary" disabled={!canSave}>{t(busy && request === 'save' ? 'common.loading' : 'common.save')}</button>
      </div>}
    </fieldset>
  </form>

  return <>
    {previous && <section className="card stack provider-card">
      <div className="row provider-head">
        <h3 className="truncate">{previous.name}</h3>
        <span className="provider-kind" title={t(`provider.${previous.provider}`)}>
          {previous.provider.endsWith('-compatible') ? l('自定义', 'Custom') : t(`provider.${previous.provider}`)}
        </span>
        <span className={'provider-dot mr-auto' + (!previous.enabled ? ' disabled' : test?.ok === false ? ' failed' : '')}
          role="img" aria-label={status} title={status}/>
        {!previous.enabled && <small>{t('common.disabled')}</small>}
        {!editing && testButton}
        <button disabled={busy} aria-label={t('common.edit') + ' ' + previous.name} onClick={() => setEditing(true)}>
          <Pencil size={15}/>{t('common.edit')}
        </button>
        <button disabled={busy} className="icon danger" onClick={remove} aria-label={t('common.remove') + ' ' + previous.name}><Trash2 size={16}/></button>
      </div>
      <small title={previous.baseUrl} className="truncate">{previous.baseUrl}</small>
      {!editing && form}
    </section>}
    {editing && <Modal wide title={previous ? l('编辑模型服务', 'Edit provider') : l('添加模型服务', 'Add provider')}
      onClose={() => { if (!busy) cancel() }}>{form}</Modal>}
    {available && <AvailableModels models={available} existing={ids} add={addModels} close={() => setAvailable(undefined)}/>}
  </>
}

export function Providers() {
  const { t, l, info } = useModus()
  const { busy, run } = useAction()
  const { value, loading, refresh } = useSnapshot(window.modus.providers.list)
  const [adding, setAdding] = useState(false)
  const [deleting, setDeleting] = useState<ProviderStatus>()
  const agents: CliAgent[] = ['codex', 'claude-code', 'dsh']
  return <>
    <div className="row justify-between flex-wrap">
      <KeyringNotice/>
      <button className="primary" onClick={() => setAdding(true)}><Plus size={16}/>{l('添加模型服务', 'Add provider')}</button>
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
    {value?.map(item => <ProviderPanel key={JSON.stringify(item)} previous={item} saved={refresh} remove={() => setDeleting(item)}/>)}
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
    {adding && <ProviderPanel close={() => setAdding(false)} saved={refresh}/>}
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
