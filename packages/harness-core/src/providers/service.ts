import {
  LLM_PROVIDERS, type ConnectionTest, type DiscoverModelsInput, type McpToolDefinition, type ProviderConfig,
  type TestDraftInput,
} from '@modus/shared'
import type { Storage } from '../plugins/storage'
import { discoverModels } from './discovery'
import { requestBody } from './request'
import { ResponseDecoder } from './response'
import { providerOrigin, request } from './transport'
import { protocol } from './types'
import type { LlmConfig, LlmMessage, LlmStreamEvent } from './types'

export function maskApiKey(key?: string) {
  const value = key?.trim()
  if (!value) return undefined
  const mask = '••••••••'
  return value.length <= 10 ? mask : value.slice(0, 4) + mask + value.slice(-4)
}

export class LlmProviders {
  private readonly shutdown = new AbortController()

  // Storage can be hot-reloaded independently of an active model stream.
  constructor(private readonly storage?: () => Pick<Storage, 'readSecret' | 'getConfig'> | undefined) {}

  dispose() {
    this.shutdown.abort()
  }

  private signal(signal?: AbortSignal) {
    return signal ? AbortSignal.any([this.shutdown.signal, signal]) : this.shutdown.signal
  }

  stream(
    config: LlmConfig, messages: readonly LlmMessage[], tools: readonly McpToolDefinition[] = [], signal?: AbortSignal,
  ): AsyncGenerator<LlmStreamEvent> {
    return this.generate(config, messages, tools, this.signal(signal), false)
  }

  private async *generate(
    config: LlmConfig, messages: readonly LlmMessage[], tools: readonly McpToolDefinition[],
    signal: AbortSignal, probe: boolean,
  ): AsyncGenerator<LlmStreamEvent> {
    signal.throwIfAborted()
    if (!config.model.trim()) throw new Error('A model ID is required')
    if (!messages.length) throw new Error('At least one message is required')
    const limit = config.profile?.maxOutputTokens ?? config.maxTokens
    if (limit !== undefined && (!Number.isSafeInteger(limit) || limit < 1)) {
      throw new Error('Invalid model output token limit')
    }
    const format = protocol(config)
    const decoder = new ResponseDecoder(format)
    const body = requestBody(format, config, messages, tools)
    for await (const frame of request(format, config, signal, body)) {
      for (const event of decoder.consume(frame)) {
        signal.throwIfAborted()
        yield event
      }
    }
    signal.throwIfAborted()
    for (const event of decoder.finish(probe)) {
      signal.throwIfAborted()
      if (event.type === 'usage' && config.pricing) {
        const { input, output, cachedInput = input, currency } = config.pricing
        const { inputTokens, outputTokens, cachedTokens = 0 } = event.usage
        const cached = Math.min(inputTokens, cachedTokens)
        const amount = ((inputTokens - cached) * input + cached * cachedInput + outputTokens * output) / 1e6
        event.usage.estimatedCost = { amount, currency }
      }
      yield event
    }
  }

  private async draft({ provider, baseUrl, providerId, apiKey }: DiscoverModelsInput) {
    this.shutdown.signal.throwIfAborted()
    if (!LLM_PROVIDERS.includes(provider) || typeof baseUrl !== 'string' || /[?#]/.test(baseUrl)
      || (providerId !== undefined && (typeof providerId !== 'string' || !providerId.trim()))) {
      throw new Error('Invalid model provider or base URL')
    }
    const origin = providerOrigin(provider, baseUrl)
    const options: LlmConfig = { provider, baseUrl, model: '' }
    if (apiKey !== undefined) {
      if (apiKey?.action === 'clear') return options
      if (apiKey?.action !== 'set' || typeof apiKey.value !== 'string' || !apiKey.value.trim()) {
        throw new Error('Invalid credential change')
      }
      options.apiKey = apiKey.value.trim()
    } else if (providerId !== undefined) {
      const storage = this.storage?.()
      const id = 'provider:' + providerId
      const saved = storage?.getConfig<ProviderConfig>(id)
      if (!storage || !saved) throw new Error('Unknown model provider')
      try {
        options.apiKey = await storage.readSecret(id)
      } catch {
        throw new Error('Unable to read saved provider credentials')
      }
      if (options.apiKey && (saved.provider !== provider || providerOrigin(saved.provider, saved.baseUrl) !== origin)) {
        throw new Error('Re-enter or clear the API key when changing the provider or server')
      }
    }
    return options
  }

  async discover(input: DiscoverModelsInput, signal?: AbortSignal) {
    return discoverModels(await this.draft(input), this.signal(signal))
  }

  async testDraft(input: TestDraftInput, signal?: AbortSignal): Promise<ConnectionTest> {
    try {
      const { model, openaiApi } = input
      if (typeof model !== 'string' || !model.trim()) throw new Error('A model ID is required')
      if (openaiApi !== undefined && openaiApi !== 'responses' && openaiApi !== 'chat-completions') {
        throw new Error('Invalid OpenAI API selection')
      }
      const config = await this.draft(input)
      return this.testConnection({ ...config, model: model.trim(), openaiApi }, signal)
    } catch (error) {
      return { ok: false, latencyMs: 0, message: error instanceof Error ? error.message : 'Connection test failed' }
    }
  }

  async listOllamaModels(config: Partial<LlmConfig> = {}, signal?: AbortSignal): Promise<string[]> {
    const models = await discoverModels({ ...config, provider: 'ollama' }, this.signal(signal))
    return models.map(model => model.id)
  }

  async testConnection(config: LlmConfig, signal?: AbortSignal): Promise<ConnectionTest> {
    const start = performance.now()
    const elapsed = () => Math.round(performance.now() - start)
    const timeoutMs = config.timeoutMs ?? 20_000
    try {
      if (config.provider === 'ollama') {
        const models = await this.listOllamaModels({ ...config, timeoutMs }, signal)
        if (config.model && !models.some(model => model === config.model || model === config.model + ':latest')) {
          throw new Error('Ollama is reachable but the requested model is not installed')
        }
      } else {
        // Diagnostics consume a bounded number of tokens even with a large saved output limit.
        const { profile, ...connection } = config
        const options = { ...connection, stream: false, maxTokens: 32, thinking: false, timeoutMs }
        const prompt: LlmMessage = { role: 'user', content: 'Reply OK.' }
        for await (const event of this.generate(options, [prompt], [], this.signal(signal), true)) {
          if (event.type === 'tool') throw new Error('Unexpected tool call in provider diagnostic')
        }
      }
      return { ok: true, latencyMs: elapsed() }
    } catch (error) {
      const message = this.shutdown.signal.aborted || signal?.aborted
        ? 'Connection test cancelled' : error instanceof Error ? error.message : 'Connection test failed'
      return { ok: false, latencyMs: elapsed(), message }
    }
  }
}
