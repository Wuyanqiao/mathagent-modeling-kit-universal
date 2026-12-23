import { randomUUID } from 'node:crypto'
import type { JsonObject, JsonValue, TokenUsage } from '@modus/shared'
import type { LlmStreamEvent, LlmToolCall, Protocol } from './types'

function isObject(value: unknown): value is JsonObject {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function object(value: unknown): JsonObject { return isObject(value) ? value : {} }
function objects(value: unknown): JsonObject[] { return Array.isArray(value) ? value.filter(isObject) : [] }
function text(value: unknown) { return typeof value === 'string' ? value : '' }
function count(value: unknown) { return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 ? value : 0 }

function toolParts(value: unknown): JsonObject[] {
  if (value == null) return []
  if (!Array.isArray(value) || !value.every(isObject)) throw new Error('Malformed tool call list')
  return value
}

function argumentsObject(value: unknown) {
  if (typeof value === 'string') {
    try { value = JSON.parse(value) } catch { throw new Error('Invalid tool arguments from model') }
  }
  if (!isObject(value)) throw new Error('Model tool arguments must be a JSON object')
  return value
}

interface PendingCall {
  id: string
  name: string
  args: JsonValue | undefined
}

function tokenUsage(format: Protocol, usage: JsonObject): TokenUsage {
  const result: TokenUsage = { inputTokens: 0, outputTokens: 0 }
  if (format === 'ollama') {
    result.inputTokens = count(usage.prompt_eval_count)
    result.outputTokens = count(usage.eval_count)
  } else if (format === 'gemini') {
    result.inputTokens = count(usage.promptTokenCount) + count(usage.toolUsePromptTokenCount)
    result.outputTokens = count(usage.candidatesTokenCount) + count(usage.thoughtsTokenCount)
    if (usage.thoughtsTokenCount !== undefined) result.reasoningTokens = count(usage.thoughtsTokenCount)
    if (usage.cachedContentTokenCount !== undefined) result.cachedTokens = count(usage.cachedContentTokenCount)
  } else if (format === 'claude') {
    result.inputTokens = count(usage.input_tokens) + count(usage.cache_read_input_tokens) + count(usage.cache_creation_input_tokens)
    result.outputTokens = count(usage.output_tokens)
    if (usage.cache_read_input_tokens !== undefined) result.cachedTokens = count(usage.cache_read_input_tokens)
  } else {
    result.inputTokens = count(usage.input_tokens ?? usage.prompt_tokens)
    result.outputTokens = count(usage.output_tokens ?? usage.completion_tokens)
    const reasoning = object(usage.output_tokens_details ?? usage.completion_tokens_details).reasoning_tokens
    const cached = object(usage.input_tokens_details ?? usage.prompt_tokens_details).cached_tokens ?? usage.prompt_cache_hit_tokens
    if (reasoning !== undefined) result.reasoningTokens = count(reasoning)
    if (cached !== undefined) result.cachedTokens = count(cached)
  }
  return result
}

/** One decoder per request. Tool calls are withheld until the entire turn is valid. */
export class ResponseDecoder {
  private readonly usage: JsonObject = {}
  private readonly calls = new Map<number, PendingCall>()
  private readonly blocks = new Map<number, JsonObject>()
  private readonly streamed = new Set<string>()
  private completed = false
  private truncated = false
  private hasOutput = false

  constructor(private readonly format: Protocol) {}

  *consume(frame: JsonObject | null): Generator<LlmStreamEvent> {
    if (frame === null) {
      if (this.format === 'chat') this.completed = true
      return
    }
    if (frame.error || frame.type === 'error') throw new Error('Provider reported an error in the response')
    switch (this.format) {
      case 'chat': yield* this.chat(frame); break
      case 'responses': yield* this.responses(frame); break
      case 'claude': yield* this.claude(frame); break
      case 'gemini': yield* this.gemini(frame); break
      case 'ollama': yield* this.ollama(frame); break
    }
  }

  private *emit(type: 'text' | 'reasoning', value: unknown): Generator<LlmStreamEvent> {
    const delta = text(value)
    if (delta) {
      this.hasOutput = true
      yield { type, delta }
    }
  }

  private finishReason(reason: string) {
    if (!reason) return
    if (['length', 'max_tokens', 'MAX_TOKENS', 'model_context_window_exceeded'].includes(reason)) {
      this.truncated = true
    } else if (!['stop', 'tool_calls', 'STOP', 'end_turn', 'tool_use', 'stop_sequence', 'unload'].includes(reason)) {
      throw new Error('Model response was blocked or ended unexpectedly')
    }
    this.completed = true
  }

  private *chat(frame: JsonObject) {
    Object.assign(this.usage, object(frame.usage))
    const choice = objects(frame.choices).find(item => !item.index)
    if (!choice) return
    const delta = object(choice.delta ?? choice.message)
    yield* this.emit('reasoning', delta.reasoning_content ?? delta.reasoning)
    yield* this.emit('text', delta.content ?? delta.refusal)
    for (const [index, part] of toolParts(delta.tool_calls).entries()) {
      if (part.index !== undefined && count(part.index) !== part.index) throw new Error('Invalid tool call index')
      const slot = count(part.index ?? index)
      const fn = object(part.function)
      const call = this.calls.get(slot) ?? { id: '', name: '', args: '' }
      call.id ||= text(part.id)
      call.name += text(fn.name)
      if (typeof fn.arguments === 'string') call.args = text(call.args) + fn.arguments
      else if (fn.arguments !== undefined) call.args = fn.arguments
      this.calls.set(slot, call)
    }
    this.finishReason(text(choice.finish_reason))
    if (choice.message) this.completed = true
  }

  private *responseItem(index: number, item: JsonObject, done: boolean) {
    if (item.type === 'function_call') {
      const call = this.calls.get(index) ?? { id: '', name: '', args: '' }
      call.id ||= text(item.call_id)
      call.name ||= text(item.name)
      if (item.arguments) call.args = item.arguments
      this.calls.set(index, call)
    } else if (done && (item.type === 'message' || item.type === 'reasoning')) {
      const reasoning = item.type === 'reasoning'
      if (reasoning && item.encrypted_content) this.blocks.set(index, item)
      const key = `${index}:${item.type}`
      if (this.streamed.has(key)) return
      for (const part of objects(reasoning ? item.summary : item.content)) {
        yield* this.emit(reasoning ? 'reasoning' : 'text', part.text ?? part.refusal)
      }
      this.streamed.add(key)
    }
  }

  private *responses(frame: JsonObject) {
    const index = count(frame.output_index)
    const type = text(frame.type)
    if (['response.output_text.delta', 'response.refusal.delta'].includes(type)) {
      this.streamed.add(`${index}:message`)
      yield* this.emit('text', frame.delta)
    } else if (['response.reasoning_summary_text.delta', 'response.reasoning_text.delta'].includes(type)) {
      this.streamed.add(`${index}:reasoning`)
      yield* this.emit('reasoning', frame.delta)
    } else if (type === 'response.output_item.added' || type === 'response.output_item.done') {
      yield* this.responseItem(index, object(frame.item), type.endsWith('.done'))
    } else if (type === 'response.function_call_arguments.delta' || type === 'response.function_call_arguments.done') {
      const call = this.calls.get(index)
      if (!call) throw new Error('Unexpected function arguments without a matching tool call')
      call.args = type.endsWith('.delta') ? text(call.args) + text(frame.delta) : frame.arguments ?? call.args
    } else if (type === 'response.failed' || type === 'response.cancelled') {
      throw new Error('Model provider failed to complete the response')
    } else if (type === 'response.completed' || type === 'response.incomplete' || Array.isArray(frame.output)) {
      const response = object(frame.response ?? frame)
      if (response.error || ['failed', 'cancelled'].includes(text(response.status))) {
        throw new Error('Model provider failed to complete the response')
      }
      for (const [slot, item] of objects(response.output).entries()) yield* this.responseItem(slot, item, true)
      Object.assign(this.usage, object(response.usage))
      this.completed = true
      this.truncated = type === 'response.incomplete' || response.status === 'incomplete'
    }
  }

  private *claudeBlock(index: number, block: JsonObject) {
    this.blocks.set(index, block)
    if (block.type === 'tool_use') {
      this.calls.set(index, { id: text(block.id), name: text(block.name), args: block.input })
    } else if (block.type === 'thinking') yield* this.emit('reasoning', block.thinking)
    else if (block.type === 'text') yield* this.emit('text', block.text)
  }

  private *claude(frame: JsonObject) {
    const index = count(frame.index)
    const delta = object(frame.delta)
    if (frame.type === 'message_start') Object.assign(this.usage, object(object(frame.message).usage))
    if (frame.type === 'message' || frame.type === 'message_delta') {
      Object.assign(this.usage, object(frame.usage))
      this.finishReason(text(frame.stop_reason ?? delta.stop_reason))
      for (const [slot, block] of objects(frame.content).entries()) yield* this.claudeBlock(slot, block)
    } else if (frame.type === 'content_block_start') {
      yield* this.claudeBlock(index, object(frame.content_block))
    } else if (frame.type === 'content_block_delta') {
      const block = this.blocks.get(index)
      if (!block) throw new Error('Claude sent a delta before the associated content block')
      if (delta.type === 'input_json_delta') {
        const call = this.calls.get(index)
        if (!call) throw new Error('Unexpected tool input from Claude')
        if (delta.partial_json) call.args = text(call.args) + text(delta.partial_json)
      } else if (delta.type === 'signature_delta') {
        block.signature = text(block.signature) + text(delta.signature)
      } else if (delta.type === 'thinking_delta') {
        block.thinking = text(block.thinking) + text(delta.thinking)
        yield* this.emit('reasoning', delta.thinking)
      } else if (delta.type === 'text_delta') {
        block.text = text(block.text) + text(delta.text)
        yield* this.emit('text', delta.text)
      }
    } else if (frame.type === 'message_stop') this.completed = true
  }

  private *gemini(frame: JsonObject) {
    if (object(frame.promptFeedback).blockReason) throw new Error('Gemini blocked the prompt')
    Object.assign(this.usage, object(frame.usageMetadata))
    const candidate = objects(frame.candidates).find(item => !item.index)
    if (!candidate) return
    for (const part of objects(object(candidate.content).parts)) {
      this.blocks.set(this.blocks.size, part)
      yield* this.emit(part.thought ? 'reasoning' : 'text', part.text)
      if (part.functionCall) {
        const call = object(part.functionCall)
        this.calls.set(this.calls.size, {
          id: text(call.id) || `local_${randomUUID()}`, name: text(call.name), args: call.args === undefined ? {} : call.args,
        })
      }
    }
    this.finishReason(text(candidate.finishReason))
  }

  private *ollama(frame: JsonObject) {
    const message = object(frame.message)
    yield* this.emit('reasoning', message.thinking)
    yield* this.emit('text', message.content)
    for (const part of toolParts(message.tool_calls)) {
      const fn = object(part.function)
      this.calls.set(this.calls.size, {
        id: text(part.id) || `local_${randomUUID()}`, name: text(fn.name), args: fn.arguments,
      })
    }
    if (frame.done) {
      this.finishReason(text(frame.done_reason) || 'stop')
      if (frame.prompt_eval_count !== undefined || frame.eval_count !== undefined) {
        this.usage.prompt_eval_count = count(frame.prompt_eval_count)
        this.usage.eval_count = count(frame.eval_count)
      }
    }
  }

  *finish(probe = false): Generator<LlmStreamEvent> {
    if (!this.completed) throw new Error('Model stream ended before completion')
    if (this.truncated && !probe) throw new Error('Model response exceeded the token limit')
    if (!this.hasOutput && !this.calls.size && !(probe && this.truncated)) throw new Error('Empty model response')

    const ids = new Set<string>()
    const calls: LlmToolCall[] = []
    for (const [index, call] of [...this.calls].sort(([a], [b]) => a - b)) {
      if (!call.id || !call.name || ids.has(call.id)) throw new Error('Invalid or duplicate tool call')
      ids.add(call.id)
      const args = argumentsObject(call.args)
      const block = this.blocks.get(index)
      if (this.format === 'claude' && block) block.input = args
      calls.push({ id: call.id, name: call.name, arguments: args })
    }
    const blocks = [...this.blocks.values()]
    if (calls[0] && (this.format === 'gemini' || blocks.some(block =>
      block.encrypted_content || block.type === 'thinking' || block.type === 'redacted_thinking'))) {
      calls[0].providerState = { [this.format]: blocks }
    }
    for (const call of calls) yield { type: 'tool', call }
    if (Object.keys(this.usage).length) yield { type: 'usage', usage: tokenUsage(this.format, this.usage) }
  }
}
