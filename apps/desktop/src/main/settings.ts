import {
  CREDENTIAL_KINDS, DEFAULT_EXECUTION_POLICY, DEFAULT_LOCALE, EXECUTION_POLICIES, LLM_PROVIDERS, LOCALES,
  type AppSettings, type CredentialConfig, type CredentialKind, type CredentialStatus, type IpcHandlers,
  type ModelTarget, type ProviderConfig, type ProviderStatus, type SecretChange,
} from '@modus/shared'
import { mirrorUrl, type HarnessContext } from '@modus/harness-core'
import type { DesktopHost } from './host'

const defaults: Omit<AppSettings, 'python'> = {
  locale: DEFAULT_LOCALE, theme: 'light', executionPolicy: DEFAULT_EXECUTION_POLICY, updates: { autoCheck: true },
}

export function settings(ctx: HarnessContext): AppSettings {
  return { ...defaults, ...ctx.storage.getConfig<AppSettings>('settings'), python: ctx.python.config }
}

export function checkModel(model: ModelTarget) {
  if (model.kind === 'cli' && ['codex', 'claude-code', 'dsh'].includes(model.agent)) return
  if (model.kind === 'llm' && model.providerId?.trim() && model.model?.trim()) return
  throw new Error('Invalid model selection')
}

function checkUrl(value?: string) {
  if (!value) return
  const url = URL.canParse(value) && new URL(value)
  if (!url || !['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new Error('Use an HTTP(S) URL without credentials, query or fragment')
  }
}

function checkKey(key?: SecretChange) {
  if (!key || key.action === 'clear' || key.action === 'set' && typeof key.value === 'string' && key.value.trim()) return
  throw new Error('Invalid credential change')
}

// Only the kit uses snake_case. Keep secret values out of the settings tables and all list results.
function credentialFields(config: CredentialConfig) {
  const values: Record<string, unknown> = { enabled: config.enabled }
  if (config.kind === 'scholar') return { ...values, aminer_base_url: config.baseUrl }
  values.base_url = config.baseUrl
  values.model = config.model
  if (config.kind === 'image') {
    values.protocol = config.protocol
    values.max_attempts_per_figure = config.maxAttemptsPerFigure
    values.max_figures_per_project = config.maxFiguresPerProject
    values.min_vision_score = config.minVisionScore
  }
  if (config.kind === 'vision') values.inherit_from_reviewer = config.inheritFromReviewer
  if (config.kind === 'reviewer') values.timeout_seconds = config.timeoutSeconds
  return values
}

type Group = 'settings' | 'providers' | 'credentials' | 'runtime' | 'updater'

export function settingsHandlers(ctx: HarnessContext, host: DesktopHost):
  Pick<IpcHandlers, Extract<keyof IpcHandlers, `${Group}.${string}`>> {
  const { storage, python, updater } = ctx
  const announce = () => {
    const state = settings(ctx)
    ctx.publish('settings.changed', state)
    return state
  }

  function configureUpdates({ mirrorUrl, proxyUrl }: AppSettings['updates']) {
    checkUrl(mirrorUrl)
    checkUrl(proxyUrl)
    updater.configure({ ...ctx.options.updater, ...(mirrorUrl && { mirrorUrl }), ...(proxyUrl && { proxyUrl }) })
  }

  const initial = settings(ctx)
  host.theme(initial.theme)
  configureUpdates(initial.updates)

  function update(patch: Partial<AppSettings>) {
    const old = settings(ctx)
    const { python: next, ...value } = { ...old, ...patch }
    if (!LOCALES.includes(value.locale) || !EXECUTION_POLICIES.includes(value.executionPolicy) ||
        !['light', 'dark', 'system'].includes(value.theme) || typeof value.updates.autoCheck !== 'boolean') {
      throw new Error('Invalid settings')
    }
    if (value.defaultModel) checkModel(value.defaultModel)
    mirrorUrl(next)
    if (next.source === 'custom' && !next.executable?.trim()) throw new Error('Python executable required')
    if (old.updates.mirrorUrl !== value.updates.mirrorUrl || old.updates.proxyUrl !== value.updates.proxyUrl) {
      configureUpdates(value.updates)
    }
    if (patch.python) storage.saveConfig('python', next)
    storage.saveConfig('settings', value)
    if (old.theme !== value.theme) host.theme(value.theme)
    return announce()
  }

  function clearDefault(id: string, config?: ProviderConfig) {
    const state = settings(ctx)
    const selected = state.defaultModel
    if (selected?.kind === 'llm' && selected.providerId === id &&
        (!config?.enabled || !config.models.includes(selected.model))) {
      delete state.defaultModel
      storage.saveConfig('settings', state)
      announce()
    }
  }

  async function provider(config: ProviderConfig): Promise<ProviderStatus> {
    const capabilities: ProviderStatus['capabilities'] = ['streaming', 'reasoning', 'tools']
    if (config.provider !== 'deepseek') capabilities.push('images')
    if (['anthropic', 'anthropic-compatible', 'gemini'].includes(config.provider) || config.openaiApi === 'responses') {
      capabilities.push('pdf')
    }
    return { ...config, hasApiKey: !!await storage.readSecret('provider:' + config.id), capabilities }
  }

  function credential(kind: CredentialKind): CredentialStatus {
    const id = 'kit:' + kind
    const data = storage.getConfig<Record<string, unknown>>(id) ?? {}
    const common = { enabled: data.enabled === true, hasApiKey: !!storage.secrets.get(id) }
    const baseUrl = String(data.base_url ?? '')
    const model = String(data.model ?? '')
    switch (kind) {
      case 'scholar': return { ...common, kind, provider: 'aminer', baseUrl: String(data.aminer_base_url ?? '') }
      case 'vision': return { ...common, kind, baseUrl, model, inheritFromReviewer: data.inherit_from_reviewer === true }
      case 'reviewer': return {
        ...common, kind, baseUrl, model, ...(typeof data.timeout_seconds === 'number' && { timeoutSeconds: data.timeout_seconds }),
      }
      case 'image': return {
        ...common, kind, baseUrl, model,
        protocol: data.protocol === 'gemini' || data.protocol === 'openai-chat' || data.protocol === 'openai-images'
          ? data.protocol : 'auto',
        ...(typeof data.max_attempts_per_figure === 'number' && { maxAttemptsPerFigure: data.max_attempts_per_figure }),
        ...(typeof data.max_figures_per_project === 'number' && { maxFiguresPerProject: data.max_figures_per_project }),
        ...(typeof data.min_vision_score === 'number' && { minVisionScore: data.min_vision_score }),
      }
    }
  }
  return {
    'settings.get': async () => settings(ctx),
    'settings.update': async patch => update(patch),

    'providers.list': () => Promise.all(Object.values(storage.listConfigs<ProviderConfig>('provider:')).map(provider)),
    'providers.save': async (input, key) => {
      const { id, name, provider: kind, baseUrl, models, openaiApi, enabled } = input
      if (!id?.trim() || !name?.trim() || !LLM_PROVIDERS.includes(kind) || typeof enabled !== 'boolean' ||
          !Array.isArray(models) || !models.length || !models.every(m => typeof m === 'string' && m.trim())) {
        throw new Error('Invalid model provider')
      }
      checkUrl(baseUrl)
      checkKey(key)
      const config = { id, name, provider: kind, baseUrl, models, enabled, ...(openaiApi && { openaiApi }) }
      storage.saveProvider(config, key)
      clearDefault(id, config)
      return provider(config)
    },
    'providers.remove': async id => {
      storage.secrets.delete('provider:' + id)
      storage.deleteConfig('provider:' + id)
      clearDefault(id)
    },
    'providers.test': async (id, model) => {
      const config = storage.getConfig<ProviderConfig>('provider:' + id)
      if (!config) throw new Error('Unknown model provider')
      return ctx.providers.testConnection({ ...config, model, apiKey: await storage.readSecret('provider:' + id) })
    },

    'credentials.list': async () => CREDENTIAL_KINDS.map(credential),
    'credentials.save': async (config, key) => {
      if (!CREDENTIAL_KINDS.includes(config.kind)) throw new Error('Invalid credential kind')
      checkUrl(config.baseUrl)
      checkKey(key)
      const id = 'kit:' + config.kind
      storage.saveConfig(id, credentialFields(config))
      if (key?.action === 'set') storage.secrets.set(id, key.value)
      if (key?.action === 'clear') storage.secrets.delete(id)
      return credential(config.kind)
    },
    'credentials.sync': async direction => {
      if (direction !== 'from-kit' && direction !== 'to-kit') throw new Error('Invalid sync direction')
      storage.syncConfig(direction)
      return CREDENTIAL_KINDS.map(credential)
    },

    'runtime.doctor': () => python.doctor(),
    'runtime.configure': config => python.configure(config).finally(announce),
    'runtime.setup': action => python.setup(action).finally(announce),
    'runtime.abort': async () => python.abort(),

    'updater.state': async () => updater.state(),
    'updater.check': () => updater.check(),
    'updater.download': async () => { await updater.download() },
    'updater.cancel': () => updater.abort(),
    'updater.install': async () => host.install(await updater.install()),
  }
}
