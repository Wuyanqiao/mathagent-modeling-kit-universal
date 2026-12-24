import type { LlmProvider, ProviderConfig } from './agent'

export type ModelInputType = 'text' | 'image' | 'pdf'
export interface ReasoningTier {
  level: string
  apiValue: string
}
export interface ModelReasoningConfig {
  enabled: boolean
  defaultLevel?: string
  tiers: ReasoningTier[]
}
export interface ModelProfile {
  id: string
  displayName: string
  contextWindow: number
  maxOutputTokens: number
  inputTypes: ModelInputType[]
  reasoning: ModelReasoningConfig
}
export type DiscoveredModel = ModelProfile
export interface ThinkingSelection {
  enabled: boolean
  level?: string
}

const K = 1024
const M = K * K
function validCount(value: number) {
  return Number.isSafeInteger(value) && value > 0
}

/** K and M use binary units. Reject partial parses and fractional tokens. */
export function parseTokenCount(value: string | number): number {
  const match = /^(\d+(?:\.\d+)?)\s*([km]?)$/i.exec(String(value).trim())
  if (!match) throw new TypeError('Expected a token count such as 8192, 128K or 1M')
  const unit = match[2]?.toUpperCase()
  const tokens = Number(match[1]) * (unit === 'M' ? M : unit === 'K' ? K : 1)
  if (!validCount(tokens)) throw new RangeError('Token count must be a positive safe integer')
  return tokens
}

export function formatTokenCount(tokens: number): string {
  if (!validCount(tokens)) throw new RangeError('Token count must be a positive safe integer')
  if (tokens % M === 0) return tokens / M + 'M'
  if (tokens % K === 0) return tokens / K + 'K'
  return String(tokens)
}

function reasoning(levels: string[], defaultLevel: string, values = levels): ModelReasoningConfig {
  return { enabled: true, defaultLevel, tiers: levels.map((level, i) => ({ level, apiValue: values[i]! })) }
}

/** Editable starting points, also used for saved providers that predate per-model profiles. */
export function inferDefaultModelProfile(provider: LlmProvider, modelId: string): ModelProfile {
  const id = modelId.trim()
  const name = id.toLowerCase().split('/').at(-1)!
  const profile: ModelProfile = {
    id, displayName: id, contextWindow: 128 * K, maxOutputTokens: 8 * K,
    inputTypes: ['text'], reasoning: { enabled: false, tiers: [] },
  }
  const multimodal: ModelInputType[] = ['text', 'image', 'pdf']
  const standard = ['low', 'medium', 'high']
  if (provider === 'deepseek' || /deepseek|^r1\b/.test(name)) {
    const v4 = /v4\b/.test(name)
    if (v4 || /reasoner|r1\b/.test(name)) {
      profile.contextWindow = v4 ? M : 128 * K
      profile.maxOutputTokens = 64 * K
      profile.reasoning = v4 ? reasoning(['high', 'max'], 'high') : reasoning(['on'], 'on', ['enabled'])
    }
    if (/vl|vision/.test(name)) profile.inputTypes.push('image')
  } else if (provider === 'gemini' || /^gemini/.test(name)) {
    profile.inputTypes = multimodal
    profile.contextWindow = M
    if (/gemini-(?:2\.5|[3-9])/.test(name)) {
      profile.maxOutputTokens = 64 * K
      profile.reasoning = /gemini-2\.5/.test(name)
        ? reasoning(standard, 'medium', ['4096', '10000', '24000'])
        : reasoning(/pro/.test(name) ? ['low', 'high'] : standard, 'high')
    }
  } else if (provider.startsWith('anthropic') || /claude/.test(name)) {
    profile.inputTypes = multimodal
    profile.contextWindow = 200 * K
    if (/3[.-]7|[4-9]\b|sonnet|opus/.test(name)) {
      profile.maxOutputTokens = 64 * K
      profile.reasoning = reasoning([...standard, 'xhigh'], 'medium')
    }
  } else if (/^(?:gpt-[5-9]|o[134])\b/.test(name)) {
    profile.contextWindow = name.startsWith('gpt-') ? 400 * K : 200 * K
    profile.maxOutputTokens = 64 * K
    profile.inputTypes = multimodal
    profile.reasoning = reasoning(/^gpt-(?:5\.[2-9]|[6-9])/.test(name) ? [...standard, 'xhigh'] : standard, 'medium')
  } else if (/qwen|qwq/.test(name)) {
    if (/vl|vision|omni/.test(name)) profile.inputTypes.push('image')
    if (/qwen3|qwq|thinking/.test(name)) {
      profile.maxOutputTokens = 32 * K
      profile.reasoning = reasoning(['on'], 'on', ['enabled'])
    }
  } else if (provider === 'openai' || /^gpt-4/.test(name)) {
    profile.inputTypes = multimodal
    if (/^gpt-4\.1/.test(name)) profile.contextWindow = M
  } else if (/vision|llava|[-:]vl\b/.test(name)) {
    profile.inputTypes.push('image')
  }
  if (provider === 'ollama') profile.inputTypes = profile.inputTypes.filter(type => type !== 'pdf')
  return profile
}

export const defaultModelProfile = inferDefaultModelProfile

type Models = Pick<ProviderConfig, 'provider' | 'models' | 'modelProfiles'>

function normalizedProfile(provider: LlmProvider, id: string, saved?: ModelProfile): ModelProfile {
  const fallback = inferDefaultModelProfile(provider, id)
  if (!saved) return fallback
  const inputs = new Set<ModelInputType>(['text'])
  for (const type of saved.inputTypes ?? []) {
    if (type === 'image' || type === 'pdf') inputs.add(type)
  }
  const config = saved.reasoning ?? fallback.reasoning
  const tiers = new Map<string, string>()
  for (const tier of config.tiers ?? []) {
    const level = tier.level.trim()
    const apiValue = tier.apiValue.trim()
    if (level && apiValue) tiers.set(level, apiValue)
  }
  const level = config.defaultLevel?.trim()
  const defaultLevel = level && tiers.has(level) ? level : tiers.keys().next().value
  return {
    id, displayName: saved.displayName?.trim() || id,
    contextWindow: validCount(saved.contextWindow) ? saved.contextWindow : fallback.contextWindow,
    maxOutputTokens: validCount(saved.maxOutputTokens) ? saved.maxOutputTokens : fallback.maxOutputTokens,
    inputTypes: saved.inputTypes ? [...inputs] : fallback.inputTypes,
    reasoning: {
      enabled: config.enabled === true, ...(defaultLevel && { defaultLevel }),
      tiers: Array.from(tiers, ([level, apiValue]) => ({ level, apiValue })),
    },
  }
}

/** Keep legacy order, merge overrides by ID and include newly discovered profiles. Never mutate SQLite data. */
export function normalizeModelProfiles(config: Models): ModelProfile[] {
  const profiles = new Map(config.modelProfiles?.map(profile => [profile.id.trim(), profile]))
  const ids = new Set([...config.models.map(id => id.trim()), ...profiles.keys()])
  ids.delete('')
  return Array.from(ids, id => normalizedProfile(config.provider, id, profiles.get(id)))
}

/** Only persist configuration fields, even if the editor passed back a ProviderStatus. */
export function normalizeProviderConfig(config: ProviderConfig) {
  const { id, name, provider, baseUrl, enabled, openaiApi } = config
  const modelProfiles = normalizeModelProfiles(config)
  return {
    id, name, provider, baseUrl, enabled, ...(openaiApi && { openaiApi }),
    models: modelProfiles.map(p => p.id), modelProfiles,
  }
}
