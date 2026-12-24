import type { JsonObject, McpToolDefinition } from '@modus/shared'
import { chatThinking, claudeThinking, geminiThinking, ollamaThinking, resolveThinking, responsesThinking } from './reasoning'
import type { LlmAttachment, LlmConfig, LlmMessage, LlmToolCall, Protocol } from './types'

function textPart(text: string, format: Protocol): JsonObject {
  if (format === 'gemini' || format === 'ollama') return { text }
  return { type: format === 'responses' ? 'input_text' : 'text', text }
}

function attachment(file: LlmAttachment, format: Protocol, config: LlmConfig): JsonObject {
  const mime = file.mimeType.split(';')[0]!.toLowerCase().trim()
  const image = mime.startsWith('image/')
  const pdf = mime === 'application/pdf'
  const base64 = file.data ?? (file.bytes && Buffer.from(file.bytes).toString('base64'))
  const inputs = config.profile?.inputTypes
  const legacyBinary = config.provider !== 'deepseek'
  const binary = image ? inputs?.includes('image') ?? legacyBinary
    : pdf ? format !== 'ollama' && (inputs?.includes('pdf') ?? legacyBinary)
    : !inputs && format === 'responses' && file.text === undefined
  const plain = mime.startsWith('text/') || mime === 'application/json' || /\.(csv|tsv|txt|md|json|jsonl)$/i.test(file.name)
  if (plain || !binary || !base64) {
    const body = file.text ?? (plain && base64 ? Buffer.from(base64, 'base64').toString('utf8') : undefined)
    if (body === undefined) throw new Error('Attachment requires extracted text or a supported binary format')
    return textPart(`[${file.name}]\n${body}`, format)
  }
  const url = `data:${mime};base64,${base64}`
  switch (format) {
    case 'chat':
      return image ? { type: 'image_url', image_url: { url } }
        : { type: 'file', file: { filename: file.name, file_data: url } }
    case 'responses':
      return image ? { type: 'input_image', image_url: url }
        : { type: 'input_file', filename: file.name, file_data: url }
    case 'claude':
      return { type: image ? 'image' : 'document', source: { type: 'base64', media_type: mime, data: base64 } }
    case 'gemini': return { inlineData: { mimeType: mime, data: base64 } }
    case 'ollama': return { image: base64 }
  }
}

function userParts(message: LlmMessage, format: Protocol, config: LlmConfig) {
  const parts = (message.attachments ?? []).map(file => attachment(file, format, config))
  if (message.content) parts.unshift(textPart(message.content, format))
  return parts
}

function toolName(messages: readonly LlmMessage[], message: LlmMessage) {
  if (message.name) return message.name
  const name = messages.flatMap(item => item.toolCalls ?? []).find(call => call.id === message.toolCallId)?.name
  if (!name) throw new Error('Tool result has no matching function name')
  return name
}

function chatMessages(config: LlmConfig, messages: readonly LlmMessage[], format: 'chat' | 'ollama') {
  const local = format === 'ollama'
  return messages.map(message => {
    const { role, content, reasoning, toolCalls } = message
    if (role === 'user') {
      if (!message.attachments?.length) return { role, content }
      const parts = userParts(message, format, config)
      if (!local && (config.provider !== 'deepseek' || parts.some(part => part.type !== 'text'))) {
        return { role, content: parts }
      }
      const images = parts.filter(part => part.image).map(part => part.image)
      return {
        role, content: parts.filter(part => part.text).map(part => part.text).join('\n\n'),
        images: images.length ? images : undefined,
      }
    }
    if (role === 'tool') return local
      ? { role, content, tool_name: toolName(messages, message) }
      : { role, content, tool_call_id: message.toolCallId }
    if (role === 'system') return { role, content }
    const tools = toolCalls?.map(call => ({
      id: local ? undefined : call.id, type: 'function',
      function: { name: call.name, arguments: local ? call.arguments : JSON.stringify(call.arguments) },
    }))
    return {
      role, content: content || (local ? '' : null), tool_calls: tools?.length ? tools : undefined,
      reasoning_content: config.provider === 'deepseek' || config.provider === 'openai-compatible' ? reasoning : undefined,
      thinking: local ? reasoning : undefined,
    }
  })
}

function responseInput(messages: readonly LlmMessage[], config: LlmConfig) {
  const input: unknown[] = []
  for (const message of messages) {
    const { role, content, toolCalls } = message
    if (role === 'user') input.push({ role, content: message.attachments?.length ? userParts(message, 'responses', config) : content })
    else if (role === 'tool') input.push({ type: 'function_call_output', call_id: message.toolCallId, output: content })
    else {
      const reasoning = toolCalls?.[0]?.providerState?.responses
      if (Array.isArray(reasoning)) input.push(...reasoning)
      if (content) input.push({ role, content })
      for (const call of toolCalls ?? []) {
        input.push({ type: 'function_call', call_id: call.id, name: call.name, arguments: JSON.stringify(call.arguments) })
      }
    }
  }
  return input
}

function assistantBlocks(format: 'claude' | 'gemini', content: string, toolCalls: LlmToolCall[] = []) {
  const original = toolCalls[0]?.providerState?.[format]
  if (Array.isArray(original)) return original
  const blocks: JsonObject[] = []
  if (content) blocks.push(format === 'gemini' ? { text: content } : { type: 'text', text: content })
  for (const call of toolCalls) {
    blocks.push(format === 'gemini'
      ? { functionCall: { id: call.id, name: call.name, args: call.arguments } }
      : { type: 'tool_use', id: call.id, name: call.name, input: call.arguments })
  }
  return blocks
}

// Both APIs expect parallel tool results together in a single turn.
function turns(messages: readonly LlmMessage[], format: 'claude' | 'gemini', config: LlmConfig) {
  const items: Array<{ role: string; blocks: unknown[] }> = []
  for (const message of messages) {
    if (message.role === 'system') continue
    const role = message.role !== 'assistant' ? 'user' : format === 'gemini' ? 'model' : 'assistant'
    let turn = items.at(-1)
    if (turn?.role !== role) {
      turn = { role, blocks: [] }
      items.push(turn)
    }
    if (message.role === 'assistant') {
      turn.blocks.push(...assistantBlocks(format, message.content, message.toolCalls))
    } else if (message.role === 'user') {
      turn.blocks.push(...userParts(message, format, config))
    } else if (format === 'claude') {
      turn.blocks.push({
        type: 'tool_result', tool_use_id: message.toolCallId, content: message.content, is_error: !!message.isError,
      })
    } else {
      turn.blocks.push({ functionResponse: {
        id: message.toolCallId?.startsWith('local_') ? undefined : message.toolCallId,
        name: toolName(messages, message),
        response: message.isError ? { error: message.content } : { output: message.content },
      } })
    }
  }
  return items.map(({ role, blocks }) => format === 'gemini' ? { role, parts: blocks } : { role, content: blocks })
}

export function requestBody(
  format: Protocol, config: LlmConfig, messages: readonly LlmMessage[], definitions: readonly McpToolDefinition[],
) {
  const { model, stream = true } = config
  const maxTokens = config.profile?.maxOutputTokens ?? config.maxTokens
  const thinking = resolveThinking(config)
  const system = messages.filter(item => item.role === 'system').map(item => item.content).join('\n\n')
  const tools = definitions.length ? definitions : undefined
  const functions = tools?.map(({ name, description, inputSchema }) => ({ name, description, parameters: inputSchema }))
  switch (format) {
    case 'chat':
      return {
        ...chatThinking(config, thinking),
        model, stream, messages: chatMessages(config, messages, format),
        tools: functions?.map(fn => ({ type: 'function', function: fn })),
        stream_options: stream ? { include_usage: true } : undefined,
        max_completion_tokens: config.provider === 'openai' ? maxTokens : undefined,
        max_tokens: config.provider === 'openai' ? undefined : maxTokens,
      }
    case 'responses':
      return {
        model, stream, store: false, input: responseInput(messages, config), max_output_tokens: maxTokens,
        reasoning: responsesThinking(config, thinking),
        tools: functions?.map(fn => ({ type: 'function', ...fn, strict: false })),
      }
    case 'claude':
      return {
        model, stream, messages: turns(messages, format, config), system: system || undefined,
        thinking: claudeThinking(config, thinking, maxTokens ?? 8192), max_tokens: maxTokens ?? 8192,
        tools: tools?.map(({ name, description, inputSchema }) => ({ name, description, input_schema: inputSchema })),
      }
    case 'gemini':
      return {
        systemInstruction: system ? { parts: [{ text: system }] } : undefined, contents: turns(messages, format, config),
        tools: tools && [{ functionDeclarations: tools.map(({ name, description, inputSchema }) =>
          ({ name, description, parametersJsonSchema: inputSchema })) }],
        generationConfig: {
          maxOutputTokens: maxTokens, thinkingConfig: geminiThinking(config, thinking),
        },
      }
    case 'ollama':
      return {
        model, stream, messages: chatMessages(config, messages, format), think: ollamaThinking(thinking),
        tools: functions?.map(fn => ({ type: 'function', function: fn })),
        options: maxTokens ? { num_predict: maxTokens } : undefined,
      }
  }
}
