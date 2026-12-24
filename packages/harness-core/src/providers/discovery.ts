import { inferDefaultModelProfile, parseTokenCount, type DiscoveredModel, type JsonObject } from '@modus/shared'
import { request } from './transport'
import { protocol, type LlmConfig } from './types'

type DiscoveryConfig = Pick<LlmConfig, 'provider' | 'baseUrl' | 'apiKey' | 'headers' | 'timeoutMs'>

function text(value: unknown) {
  return typeof value === 'string' ? value.trim() : ''
}

function fields(value: unknown): JsonObject {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as JsonObject : {}
}

function tokens(...values: unknown[]) {
  for (const value of values) {
    if (typeof value !== 'number' && typeof value !== 'string') continue
    try { return parseTokenCount(value) } catch { /* Ignore malformed hints and try the next field. */ }
  }
}

function profile(config: DiscoveryConfig, item: JsonObject): DiscoveredModel | undefined {
  const { provider } = config
  const id = provider === 'ollama' ? text(item.name) || text(item.model)
    : provider === 'gemini' ? text(item.name).replace(/^models\//, '') : text(item.id)
  // Copy only model fields. Some relays echo authorization data even with HTTP 200.
  const key = config.apiKey?.trim()
  if (!id || key && id.includes(key)) return
  const model = inferDefaultModelProfile(provider, id)
  const name = text(item.display_name) || text(item.displayName) || (provider !== 'gemini' && text(item.name))
  if (name && !(key && name.includes(key))) model.displayName = name
  const metadata = fields(item.metadata)
  const top = fields(item.top_provider)
  model.contextWindow = tokens(
    item.inputTokenLimit, item.context_length, item.context_window, item.contextWindow, item.max_input_tokens,
    metadata.context_length, metadata.context_window, top.context_length,
  ) ?? model.contextWindow
  model.maxOutputTokens = tokens(
    item.outputTokenLimit, item.max_output_tokens, item.maxOutputTokens, item.max_completion_tokens, item.max_tokens,
    metadata.max_output_tokens, top.max_completion_tokens,
  ) ?? model.maxOutputTokens
  return model
}

/** List models using a transient credential. Never reads or changes any stored provider. */
export async function discoverModels(config: DiscoveryConfig, signal = new AbortController().signal): Promise<DiscoveredModel[]> {
  const options: LlmConfig = { timeoutMs: 20_000, ...config, model: '', stream: false }
  const format = protocol(options)
  const profiles = new Map<string, DiscoveredModel>()
  const seen = new Set<string>()
  let cursor: string | undefined
  do {
    let page: JsonObject | null = null
    for await (const frame of request(format, options, signal, undefined, cursor)) {
      page = frame
      break
    }
    const items = format === 'gemini' || format === 'ollama' ? page?.models : page?.data
    if (!page || page.error || !Array.isArray(items)) {
      throw new Error(format === 'ollama' ? 'Invalid Ollama model list' : 'Invalid provider model list')
    }
    for (const item of items) {
      if (!item || typeof item !== 'object' || Array.isArray(item)) continue
      const model = profile(options, item)
      if (model && !profiles.has(model.id)) profiles.set(model.id, model)
    }
    cursor = format === 'gemini' ? text(page.nextPageToken)
      : format === 'claude' && page.has_more === true ? text(page.last_id) : undefined
    if (cursor) {
      if (seen.has(cursor) || seen.size >= 100) throw new Error('Invalid provider model pagination')
      seen.add(cursor)
    }
  } while (cursor)
  return [...profiles.values()]
}
