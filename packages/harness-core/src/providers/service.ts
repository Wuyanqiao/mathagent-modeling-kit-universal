import type { ConnectionTest, McpToolDefinition } from '@modus/shared'
import { requestBody } from './request'
import { ResponseDecoder } from './response'
import { request } from './transport'
import { protocol } from './types'
import type { LlmConfig, LlmMessage, LlmStreamEvent } from './types'

export class LlmProviders {
  private readonly shutdown = new AbortController()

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
    if (config.maxTokens !== undefined && (!Number.isSafeInteger(config.maxTokens) || config.maxTokens < 1)) {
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

  async listOllamaModels(config: Partial<LlmConfig> = {}, signal?: AbortSignal): Promise<string[]> {
    const options: LlmConfig = { ...config, provider: 'ollama', model: '', stream: false }
    for await (const frame of request('ollama', options, this.signal(signal))) {
      if (!Array.isArray(frame?.models)) break
      const names = new Set<string>()
      for (const item of frame.models) {
        if (!item || typeof item !== 'object' || Array.isArray(item)) continue
        const name = item.name ?? item.model
        if (typeof name === 'string' && name) names.add(name)
      }
      return [...names]
    }
    throw new Error('Invalid Ollama model list')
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
        const options = { ...config, stream: false, maxTokens: 32, thinking: false, timeoutMs }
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
