import { inferDefaultModelProfile, type JsonObject } from '@modus/shared'
import type { LlmConfig } from './types'

/** Resolve the UI level before translating the API value for a specific protocol. */
export function resolveThinking({ profile, thinking, provider, model }: LlmConfig) {
  const override = typeof thinking === 'boolean' ? { enabled: thinking } : thinking
  const options = profile?.reasoning ?? (typeof thinking === 'object'
    ? inferDefaultModelProfile(provider, model).reasoning : undefined)
  const tiers = options?.tiers ?? []
  const tier = tiers.find(item => item.level === override?.level)
    ?? tiers.find(item => item.level === options?.defaultLevel) ?? tiers[0]
  const enabled = override?.enabled ?? options?.enabled
  return { enabled, value: tier?.apiValue.trim() }
}

type Thinking = ReturnType<typeof resolveThinking>

function toggle(value?: string) {
  return value === 'enabled' || value === 'true'
}

function chatParameters(value: string, enabled: boolean): JsonObject {
  let params: JsonObject
  try {
    params = JSON.parse(value)
  } catch {
    if (!enabled) return {}
    throw new Error('Invalid JSON in model thinking parameters')
  }
  // A short { "type": "enabled" } form denotes the thinking object itself.
  if (params.type) params = { thinking: params }
  if (enabled) return params

  // Never replay an enabled mapping on an off turn. Only invert recognized switches.
  const off: JsonObject = {}
  if ('thinking' in params) off.thinking = typeof params.thinking === 'boolean' ? false : { type: 'disabled' }
  if ('enable_thinking' in params) off.enable_thinking = false
  const template = params.chat_template_kwargs
  if (template && typeof template === 'object' && 'enable_thinking' in template) {
    off.chat_template_kwargs = { enable_thinking: false }
  }
  return off
}

export function chatThinking(config: LlmConfig, { enabled, value }: Thinking) {
  const deepseek = config.provider === 'deepseek'
    || (config.provider === 'openai-compatible' && /deepseek/i.test(config.model))
  if (enabled === undefined) return {}
  if (!enabled && (deepseek || toggle(value))) return { thinking: { type: 'disabled' } }
  if (value?.startsWith('{')) return chatParameters(value, enabled)
  if (!enabled) return {}
  if (toggle(value)) return { thinking: { type: 'enabled' } }
  return {
    thinking: deepseek ? { type: 'enabled' } : undefined,
    reasoning_effort: value,
  }
}

export function responsesThinking(config: LlmConfig, { enabled, value }: Thinking) {
  const summaries = enabled ?? (config.provider === 'openai' && /^(o[1-9]|gpt-[5-9])\b/.test(config.model))
  if (enabled && value && config.provider === 'openai-compatible') return { effort: value }
  if (summaries) return { summary: 'auto', effort: value }
}

const budgets = new Map([['low', 4096], ['medium', 10000], ['high', 24000], ['xhigh', 48000], ['max', 48000]])

export function claudeThinking(config: LlmConfig, { enabled, value }: Thinking, limit: number) {
  if (enabled === false) return
  if (!value && /claude-(?:opus|sonnet|haiku)-(?:4-[6-9]|[5-9])\b/.test(config.model)
      && (enabled || config.provider === 'anthropic')) return { type: 'adaptive' }
  if (!enabled) return
  if (limit <= 1024) throw new Error('Claude thinking requires maxTokens greater than 1024')
  const budget = !value || toggle(value) ? 1024 : budgets.get(value) ?? Number(value)
  if (!Number.isSafeInteger(budget) || budget < 0) throw new Error('Invalid Claude thinking budget')
  return { type: 'enabled', budget_tokens: Math.min(limit - 1, Math.max(1024, budget)) }
}

export function geminiThinking(config: LlmConfig, { enabled, value }: Thinking) {
  const model = config.model.replace(/^models\//, '').toLowerCase()
  const pro = /^gemini-2\.5-pro\b/.test(model)
  const levelModel = /^gemini-[3-9]\b/.test(model)
  if (enabled === false || value === '0') {
    // Gemini 2.5 Pro and 3.x require thinking. Use the least costly supported setting.
    if (levelModel) return { thinkingLevel: model.includes('flash') ? 'minimal' : 'low' }
    if (pro) return (config.profile?.maxOutputTokens ?? config.maxTokens ?? Infinity) > 128 ? { thinkingBudget: 128 } : undefined
    if (enabled === false && /^gemini-(?:1|2\.0)\b/.test(model)) return
    return { thinkingBudget: 0 }
  }
  if (!(enabled ?? /^gemini-(?:2\.5|[3-9])/.test(model))) return
  if (!value || toggle(value)) return { includeThoughts: true }
  if (/^(?:-1|\d+)$/.test(value)) {
    const budget = Number(value)
    if (!Number.isSafeInteger(budget)) throw new Error('Invalid Gemini thinking budget')
    return { includeThoughts: true, thinkingBudget: budget }
  }
  return { includeThoughts: true, thinkingLevel: value }
}

export function ollamaThinking({ enabled, value }: Thinking) {
  return enabled && value && !toggle(value) ? value : enabled
}
