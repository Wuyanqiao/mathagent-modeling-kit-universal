import type { JsonObject, LlmProvider, ModelProfile, ProviderConfig, ThinkingSelection, TokenUsage } from '@modus/shared'

/** Request-scoped configuration. Never persist this object with the session. */
export interface LlmConfig {
  provider: LlmProvider
  model: string
  baseUrl?: string
  apiKey?: string | undefined
  headers?: Record<string, string>
  openaiApi?: ProviderConfig['openaiApi']
  profile?: ModelProfile
  maxTokens?: number
  thinking?: boolean | ThinkingSelection | undefined
  stream?: boolean
  timeoutMs?: number
  /** Caller-supplied cost per million tokens. No rates are guessed. */
  pricing?: { input: number; output: number; cachedInput?: number; currency: string }
}

/** Binary data is supplied by the workspace guard. No path is opened by the provider. */
export interface LlmAttachment {
  name: string
  mimeType: string
  bytes?: Uint8Array
  /** Raw base64, without a data URI prefix. */
  data?: string
  /** Extracted text for tables, documents, and text-only models. */
  text?: string
}

export interface LlmToolCall {
  id: string
  name: string
  arguments: JsonObject
  /** Replay the original signed reasoning alongside tool results, without modifying it. */
  providerState?: JsonObject
}

export interface LlmMessage {
  role: 'system' | 'assistant' | 'user' | 'tool'
  content: string
  reasoning?: string
  toolCalls?: LlmToolCall[]
  toolCallId?: string
  name?: string
  isError?: boolean
  attachments?: LlmAttachment[]
}

export type LlmStreamEvent =
  | { type: 'text' | 'reasoning'; delta: string }
  | { type: 'tool'; call: LlmToolCall }
  | { type: 'usage'; usage: TokenUsage }

export type Protocol = 'chat' | 'responses' | 'claude' | 'gemini' | 'ollama'

export function protocol(config: LlmConfig): Protocol {
  switch (config.provider) {
    case 'anthropic':
    case 'anthropic-compatible': return 'claude'
    case 'gemini':
    case 'ollama': return config.provider
    case 'deepseek': return 'chat'
    case 'openai':
    case 'openai-compatible': return config.openaiApi === 'responses' ? 'responses' : 'chat'
    default: throw new Error('Unknown language model provider')
  }
}
