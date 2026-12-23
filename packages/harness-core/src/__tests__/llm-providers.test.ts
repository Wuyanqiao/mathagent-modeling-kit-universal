import { createServer } from 'node:http'
import { once } from 'node:events'
import { setImmediate } from 'node:timers/promises'
import type { IncomingHttpHeaders, ServerResponse } from 'node:http'
import type { McpToolDefinition } from '@modus/shared'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { LlmProviders, llmProvidersPlugin } from '../plugins/llm-providers'
import type { LlmConfig, LlmMessage, LlmStreamEvent } from '../plugins/llm-providers'

const user: LlmMessage = {
  role: 'user', content: '分析附件',
  attachments: [
    { name: '图.png', mimeType: 'image/png', bytes: Buffer.from('abc') },
    { name: '题.pdf', mimeType: 'application/pdf', data: 'ZGVm' },
    { name: '表.csv', mimeType: 'text/csv', bytes: Buffer.from('a,b\n1,2') },
  ],
}
const prompt: LlmMessage = { role: 'user', content: 'hello' }
const system: LlmMessage = { role: 'system', content: 'Model the data' }
const tools: McpToolDefinition[] = [{
  name: 'lookup', description: 'Get values',
  inputSchema: { type: 'object', properties: { key: { type: 'string' } } },
}]

let url: string
let client: LlmProviders
let config: LlmConfig
let requests: Array<{ url?: string | undefined; headers: IncomingHttpHeaders; body: unknown; method?: string | undefined }>
let respond: (response: ServerResponse) => void
const server = createServer(async (request, response) => {
  let body = ''
  request.setEncoding('utf8')
  for await (const chunk of request) body += chunk
  requests.push({ url: request.url, method: request.method, headers: request.headers, body: body ? JSON.parse(body) : null })
  respond(response)
})

beforeAll(async () => {
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const address = server.address()
  if (!address || typeof address === 'string') throw new Error('Failed to bind test server')
  url = `http://127.0.0.1:${address.port}`
})

afterAll(async () => {
  const closed = once(server, 'close')
  server.close()
  server.closeAllConnections()
  await closed
})

beforeEach(() => {
  client = new LlmProviders()
  config = { provider: 'openai', model: 'demo', baseUrl: url, apiKey: 'test-secret' }
  requests = []
  respond = response => response.writeHead(500).end()
})

function json(body: unknown) {
  respond = response => response.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(body))
}

function sse(...frames: unknown[]) {
  const payload = frames.map(frame => `data: ${typeof frame === 'string' ? frame : JSON.stringify(frame)}\r\n\r\n`).join('')
  respond = response => response.writeHead(200, { 'content-type': 'text/event-stream' }).end(payload)
}

async function read(stream: AsyncIterable<LlmStreamEvent>) {
  const events: LlmStreamEvent[] = []
  for await (const event of stream) events.push(event)
  return events
}

function followup(events: LlmStreamEvent[]): LlmMessage[] {
  const toolCalls = events.flatMap(event => event.type === 'tool' ? [event.call] : [])
  const reasoning = events.flatMap(event => event.type === 'reasoning' ? [event.delta] : []).join('')
  const content = events.flatMap(event => event.type === 'text' ? [event.delta] : []).join('')
  return [
    prompt, { role: 'assistant', content, reasoning, toolCalls },
    ...toolCalls.map(call => ({ role: 'tool' as const, content: '42', toolCallId: call.id })),
  ]
}

describe('LLM plugin', () => {
  it('applies caller-provided input, cached and output prices to actual usage', async () => {
    sse({ choices: [{ delta: { content: 'OK' }, finish_reason: 'stop' }],
      usage: { prompt_tokens: 100, completion_tokens: 50, prompt_tokens_details: { cached_tokens: 20 } } }, '[DONE]')
    const pricing = { input: 2, output: 4, cachedInput: 1, currency: 'CNY' }
    const events = await read(client.stream({ ...config, pricing }, [prompt]))
    expect(events.at(-1)).toMatchObject({ type: 'usage', usage: { estimatedCost: { amount: 0.00038, currency: 'CNY' } } })
  })

  it('provides the typed Cordis service', () => {
    expect(llmProvidersPlugin).toMatchObject({ name: 'plugin-llm-providers', service: 'providers', requires: [] })
  })

  it('decodes multiline SSE, split UTF-8 and split CRLF and yields before EOF', async () => {
    respond = async response => {
      response.writeHead(200, { 'content-type': 'text/event-stream; charset=utf-8' })
      const payload = Buffer.from(': ping\r\ndata: {"choices":\r\ndata: [{"delta":{"content":"数学"}}]}\r\n\r\n')
      const split = payload.indexOf('数') + 1
      response.write(payload.subarray(0, split))
      await setImmediate()
      response.write(payload.subarray(split, -1))
      await setImmediate()
      response.write('\n')
    }
    const controller = new AbortController()
    const stream = client.stream(config, [prompt], [], controller.signal)
    expect(await stream.next()).toEqual({ done: false, value: { type: 'text', delta: '数学' } })
    const pending = stream.next()
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('assembles interleaved Chat Completions calls by index and emits usage once', async () => {
    sse(
      { choices: [{ delta: { content: 'Hello' } }] },
      { choices: [{ delta: { tool_calls: [
        { index: 0, id: 'a', function: { name: 'look', arguments: '{"key":' } },
        { index: 1, id: 'b', function: { name: 'lookup', arguments: '{' } },
      ] } }] },
      { choices: [{ delta: { tool_calls: [
        { index: 1, function: { arguments: '}' } }, { index: 0, function: { name: 'up', arguments: '"x"}' } },
      ] }, finish_reason: 'tool_calls' }] },
      { choices: [], usage: { prompt_tokens: 8, completion_tokens: 4, prompt_tokens_details: { cached_tokens: 5 } } },
      '[DONE]',
    )
    const events = await read(client.stream({ ...config, maxTokens: 60 }, [system, user], tools))
    expect(events).toEqual([
      { type: 'text', delta: 'Hello' },
      { type: 'tool', call: { id: 'a', name: 'lookup', arguments: { key: 'x' } } },
      { type: 'tool', call: { id: 'b', name: 'lookup', arguments: {} } },
      { type: 'usage', usage: { inputTokens: 8, outputTokens: 4, cachedTokens: 5 } },
    ])
    expect(requests[0]).toMatchObject({
      method: 'POST', url: '/v1/chat/completions', headers: { authorization: 'Bearer test-secret' },
      body: {
        model: 'demo', stream: true, stream_options: { include_usage: true }, max_completion_tokens: 60,
        tools: [{ type: 'function', function: { name: 'lookup', parameters: tools[0]!.inputSchema } }],
        messages: [system, { role: 'user', content: [
          { type: 'text', text: '分析附件' },
          { type: 'image_url', image_url: { url: 'data:image/png;base64,YWJj' } },
          { type: 'file', file: { filename: '题.pdf', file_data: 'data:application/pdf;base64,ZGVm' } },
          { type: 'text', text: '[表.csv]\na,b\n1,2' },
        ] }],
      },
    })
    json({ choices: [{ message: { content: 'OK' } }] })
    await read(client.stream(config, followup(events), tools))
    expect(requests[1]?.body).toMatchObject({ messages: [
      prompt, { role: 'assistant', tool_calls: [{ id: 'a', function: { arguments: '{"key":"x"}' } }, { id: 'b' }] },
      { role: 'tool', tool_call_id: 'a', content: '42' }, { role: 'tool', tool_call_id: 'b', content: '42' },
    ] })
  })

  it('replays encrypted Responses reasoning and uses call_id for function outputs without duplicates', async () => {
    const responses: LlmConfig = { ...config, openaiApi: 'responses', thinking: true }
    const thought = { type: 'reasoning', summary: [{ text: 'summary' }], encrypted_content: 'cipher' }
    const item = { type: 'function_call', id: 'fc_1', call_id: 'call_1', name: 'lookup', arguments: '{}' }
    sse(
      { type: 'response.reasoning_summary_text.delta', output_index: 0, delta: 'summary' },
      { type: 'response.output_item.done', output_index: 0, item: thought },
      { type: 'response.output_text.delta', output_index: 1, delta: 'answer' },
      { type: 'response.output_item.added', output_index: 2, item: { ...item, arguments: '' } },
      { type: 'response.function_call_arguments.delta', output_index: 2, delta: '{' },
      { type: 'response.function_call_arguments.delta', output_index: 2, delta: '}' },
      { type: 'response.function_call_arguments.done', output_index: 2, arguments: '{}' },
      { type: 'response.output_item.done', output_index: 2, item },
      { type: 'response.completed', response: {
        output: [thought, { type: 'message', content: [{ text: 'answer' }] }, item],
        usage: { input_tokens: 9, output_tokens: 7, output_tokens_details: { reasoning_tokens: 4 } },
      } },
    )
    const events = await read(client.stream(responses, [system, user], tools))
    expect(events).toEqual([
      { type: 'reasoning', delta: 'summary' }, { type: 'text', delta: 'answer' },
      { type: 'tool', call: { id: 'call_1', name: 'lookup', arguments: {}, providerState: { responses: [thought] } } },
      { type: 'usage', usage: { inputTokens: 9, outputTokens: 7, reasoningTokens: 4 } },
    ])
    expect(requests[0]).toMatchObject({
      url: '/v1/responses', body: {
        store: false, reasoning: { summary: 'auto' }, tools: [{ name: 'lookup', type: 'function', strict: false }],
        input: [system, { content: [
          { type: 'input_text' }, { type: 'input_image', image_url: 'data:image/png;base64,YWJj' },
          { type: 'input_file', filename: '题.pdf', file_data: 'data:application/pdf;base64,ZGVm' }, { type: 'input_text' },
        ] }],
      },
    })
    json({ output: [{ type: 'message', content: [{ type: 'output_text', text: 'OK' }] }] })
    expect(await read(client.stream(responses, followup(events), tools))).toEqual([{ type: 'text', delta: 'OK' }])
    expect(requests[1]?.body).toMatchObject({ input: [
      prompt, thought, { role: 'assistant', content: 'answer' },
      { type: 'function_call', name: 'lookup', call_id: 'call_1', arguments: '{}' },
      { type: 'function_call_output', call_id: 'call_1', output: '42' },
    ] })
  })

  it('merges Claude cumulative usage and replays unmodified thinking signatures and parallel tool_use', async () => {
    const claude: LlmConfig = { ...config, provider: 'anthropic', model: 'claude-sonnet-4-5', thinking: true }
    const thinking = { type: 'thinking', thinking: 'consider', signature: 'signed' }
    const block = { type: 'tool_use', name: 'lookup', id: 'tool_1', input: {} }
    const second = { ...block, id: 'tool_2' }
    sse(
      { type: 'message_start', message: { usage: { input_tokens: 3, cache_read_input_tokens: 7, output_tokens: 1 } } },
      { type: 'content_block_start', index: 0, content_block: { type: 'thinking', thinking: '' } },
      { type: 'content_block_delta', index: 0, delta: { type: 'thinking_delta', thinking: 'consider' } },
      { type: 'content_block_delta', index: 0, delta: { type: 'signature_delta', signature: 'signed' } },
      { type: 'content_block_stop', index: 0 },
      { type: 'content_block_start', index: 1, content_block: { type: 'text', text: '' } },
      { type: 'content_block_delta', index: 1, delta: { type: 'text_delta', text: 'solve' } },
      { type: 'content_block_stop', index: 1 },
      { type: 'content_block_start', index: 2, content_block: block },
      { type: 'content_block_delta', index: 2, delta: { type: 'input_json_delta', partial_json: '{"ke' } },
      { type: 'content_block_delta', index: 2, delta: { type: 'input_json_delta', partial_json: 'y":"x"}' } },
      { type: 'content_block_stop', index: 2 },
      { type: 'content_block_start', index: 3, content_block: second },
      { type: 'content_block_delta', index: 3, delta: { type: 'input_json_delta', partial_json: '' } },
      { type: 'content_block_stop', index: 3 },
      { type: 'message_delta', delta: { stop_reason: 'tool_use' }, usage: { output_tokens: 5 } },
      { type: 'message_stop' },
    )
    const events = await read(client.stream(claude, [system, user], tools))
    expect(events).toMatchObject([
      { type: 'reasoning', delta: 'consider' }, { type: 'text', delta: 'solve' },
      { type: 'tool', call: { id: 'tool_1', arguments: { key: 'x' } } },
      { type: 'tool', call: { id: 'tool_2', arguments: {} } },
      { type: 'usage', usage: { inputTokens: 10, outputTokens: 5, cachedTokens: 7 } },
    ])
    expect(requests[0]).toMatchObject({
      url: '/v1/messages', headers: { 'anthropic-version': '2023-06-01', 'x-api-key': 'test-secret' },
      body: {
        system: system.content, thinking: { type: 'enabled', budget_tokens: 1024 },
        tools: [{ name: 'lookup', input_schema: tools[0]!.inputSchema }],
        messages: [{ role: 'user', content: [
          { type: 'text' }, { type: 'image', source: { type: 'base64', data: 'YWJj' } },
          { type: 'document', source: { media_type: 'application/pdf', data: 'ZGVm' } }, { type: 'text' },
        ] }],
      },
    })
    json({ type: 'message', content: [{ type: 'text', text: 'OK' }], stop_reason: 'end_turn' })
    await read(client.stream({ ...claude, provider: 'anthropic-compatible', baseUrl: url + '/custom/v1/' }, followup(events)))
    expect(requests[1]).toMatchObject({
      url: '/custom/v1/messages', body: { messages: [
        { role: 'user' },
        { role: 'assistant', content: [thinking, { type: 'text', text: 'solve' }, { ...block, input: { key: 'x' } }, second] },
        { role: 'user', content: [
          { type: 'tool_result', tool_use_id: 'tool_1', content: '42' },
          { type: 'tool_result', tool_use_id: 'tool_2', content: '42' },
        ] },
      ] },
    })
  })

  it('preserves DeepSeek reasoning_content in the follow-up and sends extracted table text', async () => {
    const deepseek: LlmConfig = { ...config, provider: 'deepseek', model: 'deepseek-reasoner' }
    sse(
      { choices: [{ delta: { reasoning_content: '推理' } }] },
      { choices: [{ delta: { tool_calls: [{ index: 0, id: 't', function: { name: 'lookup', arguments: '{}' } }] } }] },
      { choices: [{ finish_reason: 'tool_calls' }], usage: {
        prompt_tokens: 6, completion_tokens: 4, prompt_cache_hit_tokens: 1, completion_tokens_details: { reasoning_tokens: 3 },
      } },
      '[DONE]',
    )
    const message: LlmMessage = { ...prompt, attachments: [
      { name: 'wide.xlsx', mimeType: 'application/octet-stream', text: 'amount\n5' },
    ] }
    const events = await read(client.stream(deepseek, [message], tools))
    expect(events).toMatchObject([
      { type: 'reasoning', delta: '推理' }, { type: 'tool', call: { id: 't' } },
      { type: 'usage', usage: { inputTokens: 6, outputTokens: 4, cachedTokens: 1, reasoningTokens: 3 } },
    ])
    expect(requests[0]).toMatchObject({
      url: '/chat/completions', body: { model: 'deepseek-reasoner', messages: [{ content: 'hello\n\n[wide.xlsx]\namount\n5' }] },
    })
    json({ choices: [{ message: { content: 'OK' } }] })
    await read(client.stream(deepseek, followup(events), tools))
    expect(requests[1]?.body).toMatchObject({ messages: [
      prompt, { role: 'assistant', reasoning_content: '推理' }, { role: 'tool', tool_call_id: 't' },
    ] })
  })

  it('supports both Gemini endpoints, thought signatures, inlineData and functionResponse', async () => {
    const gemini: LlmConfig = { ...config, provider: 'gemini', model: 'models/gemini-2.5-pro' }
    const thought = { thought: true, text: 'consider' }
    const fn = { functionCall: { name: 'lookup', args: { key: 'a' } }, thoughtSignature: 'signed' }
    sse(
      { candidates: [{ content: { parts: [thought] } }] },
      { candidates: [{ content: { parts: [fn] }, finishReason: 'STOP' }],
        usageMetadata: { promptTokenCount: 9, candidatesTokenCount: 1, thoughtsTokenCount: 4 } },
    )
    const events = await read(client.stream(gemini, [system, user], tools))
    expect(events).toMatchObject([
      { type: 'reasoning', delta: 'consider' }, { type: 'tool', call: { name: 'lookup', arguments: { key: 'a' } } },
      { type: 'usage', usage: { inputTokens: 9, outputTokens: 5, reasoningTokens: 4 } },
    ])
    expect(requests[0]).toMatchObject({
      url: '/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse', headers: { 'x-goog-api-key': 'test-secret' },
      body: {
        systemInstruction: { parts: [{ text: system.content }] },
        tools: [{ functionDeclarations: [{ name: 'lookup', parametersJsonSchema: tools[0]!.inputSchema }] }],
        generationConfig: { thinkingConfig: { includeThoughts: true } },
        contents: [{ role: 'user', parts: [
          { text: '分析附件' }, { inlineData: { mimeType: 'image/png', data: 'YWJj' } },
          { inlineData: { mimeType: 'application/pdf', data: 'ZGVm' } }, { text: '[表.csv]\na,b\n1,2' },
        ] }],
      },
    })
    json({ candidates: [{ content: { parts: [{ text: 'OK' }] }, finishReason: 'STOP' }] })
    expect(await read(client.stream({ ...gemini, stream: false }, followup(events), tools))).toEqual([{ type: 'text', delta: 'OK' }])
    expect(requests[1]).toMatchObject({
      url: '/v1beta/models/gemini-2.5-pro:generateContent',
      body: { contents: [
        { role: 'user' }, { role: 'model', parts: [thought, fn] },
        { role: 'user', parts: [{ functionResponse: { name: 'lookup', response: { output: '42' } } }] },
      ] },
    })
    expect(JSON.stringify(requests[1])).not.toContain('local_')
  })

  it('reads Ollama NDJSON and maps image bytes, thinking and tool responses', async () => {
    const ollama: LlmConfig = { provider: 'ollama', model: 'local', baseUrl: url + '/api/' }
    respond = response => {
      response.writeHead(200, { 'content-type': 'application/x-ndjson' })
      response.write('{"message":{"thinking":"check"}}\n\n')
      response.write('{"message":{"content":"ack","tool_calls":[{"function":{"name":"lookup","arguments":{"key":"b"}}}]}}\n')
      response.end('{"done":true,"prompt_eval_count":12,"eval_count":3}')
    }
    const events = await read(client.stream(ollama, [{ ...user, attachments: [user.attachments![0]!] }], tools))
    expect(events).toMatchObject([
      { type: 'reasoning', delta: 'check' }, { type: 'text', delta: 'ack' },
      { type: 'tool', call: { name: 'lookup', arguments: { key: 'b' } } },
      { type: 'usage', usage: { inputTokens: 12, outputTokens: 3 } },
    ])
    expect(requests[0]).toMatchObject({
      url: '/api/chat', body: { model: 'local', stream: true, messages: [{ content: '分析附件', images: ['YWJj'] }] },
    })
    expect(requests[0]?.headers.authorization).toBeUndefined()
    json({ done: true, message: { content: 'OK' } })
    await read(client.stream(ollama, followup(events), tools))
    expect(requests[1]?.body).toMatchObject({ messages: [
      prompt, { role: 'assistant', thinking: 'check', tool_calls: [{ function: { name: 'lookup', arguments: { key: 'b' } } }] },
      { role: 'tool', tool_name: 'lookup', content: '42' },
    ] })
  })

  it('discovers Ollama models and diagnoses missing tags without loading a model', async () => {
    const ollama: LlmConfig = { provider: 'ollama', model: 'local', baseUrl: url }
    json({ models: [{ name: 'local:latest' }, { model: 'b:3b' }, { name: 'b:3b' }] })
    expect(await client.listOllamaModels(ollama)).toEqual(['local:latest', 'b:3b'])
    expect(await client.testConnection(ollama)).toMatchObject({ ok: true, latencyMs: expect.any(Number) })
    expect(await client.testConnection({ ...ollama, model: 'unknown' })).toMatchObject({
      ok: false, message: expect.stringContaining('not installed'),
    })
    expect(requests.map(req => [req.method, req.url])).toEqual(Array(3).fill(['GET', '/api/tags']))
    json({ notModels: [] })
    await expect(client.listOllamaModels(ollama)).rejects.toThrow('Invalid Ollama model list')
  })

  it('preserves an arbitrary relay path, model ID, custom headers and header overrides', async () => {
    const relay: LlmConfig = {
      ...config, provider: 'openai-compatible', baseUrl: url + '/proxy/v2/chat/completions/?version=2',
      model: 'team/solver', headers: { 'X-Tenant': 'team', Authorization: 'Custom token' },
    }
    sse({ choices: [{ delta: { reasoning: 'think', content: '42' } }] }, '[DONE]')
    expect(await read(client.stream(relay, [prompt]))).toEqual([
      { type: 'reasoning', delta: 'think' }, { type: 'text', delta: '42' },
    ])
    expect(requests[0]).toMatchObject({
      url: '/proxy/v2/chat/completions?version=2', headers: { 'x-tenant': 'team', authorization: 'Custom token' },
      body: { model: 'team/solver', stream: true },
    })
    await expect(read(client.stream({ ...relay, baseUrl: '' }, [prompt]))).rejects.toThrow('base URL')
  })

  it('bounds cloud diagnostics and never echoes provider errors, credentials or redirects', async () => {
    json({ choices: [{ message: { content: 'OK' }, finish_reason: 'stop' }] })
    expect(await client.testConnection(config)).toMatchObject({ ok: true, latencyMs: expect.any(Number) })
    expect(requests[0]?.body).toMatchObject({ model: 'demo', max_completion_tokens: 32, stream: false })
    respond = response => response.writeHead(401).end('Invalid secret test-secret')
    const denied = await client.testConnection(config)
    expect(denied).toMatchObject({ ok: false, message: expect.stringContaining('401') })
    expect(denied.message).not.toContain('test-secret')
    const invalid = await client.testConnection({ ...config, headers: { 'x-key': 'test-secret\n' + 'line2' } })
    expect(invalid.ok).toBe(false)
    expect(invalid.message).not.toContain('test-secret')
    respond = response => response.writeHead(307, { location: url + '/other' }).end()
    expect((await client.testConnection(config)).ok).toBe(false)
    expect(requests).toHaveLength(3)
  })

  it('rejects malformed or incomplete calls before yielding any parallel call', async () => {
    for (const [args, reason] of [['{"x":', 'tool_calls'], ['null', 'tool_calls'], ['[]', 'tool_calls'], ['{}', 'length']]) {
      sse({ choices: [{ delta: { tool_calls: [
        { id: 'a', function: { name: 'lookup', arguments: '{}' } },
        { id: 'b', function: { name: 'lookup', arguments: args } },
      ] }, finish_reason: reason }] }, '[DONE]')
      await expect(client.stream(config, [prompt], tools).next()).rejects.toThrow(/arguments|token limit/)
    }
    sse({ choices: [{ delta: { tool_calls: [{ id: 'a', function: { name: 'lookup', arguments: '{}' } }] } }] })
    await expect(client.stream(config, [prompt], tools).next()).rejects.toThrow('ended before completion')
  })

  it('treats SSE errors, bad JSON, empty streams and safety blocks as failures', async () => {
    sse({ error: { message: 'sensitive request payload' } })
    await expect(read(client.stream(config, [prompt]))).rejects.toThrow('Provider reported an error')
    sse('{bad}')
    await expect(read(client.stream(config, [prompt]))).rejects.toThrow('Invalid JSON')
    sse('[DONE]')
    await expect(read(client.stream(config, [prompt]))).rejects.toThrow('Empty model response')
    sse({ promptFeedback: { blockReason: 'SAFETY' } })
    await expect(read(client.stream({ ...config, provider: 'gemini' }, [prompt]))).rejects.toThrow('blocked')
    sse({ type: 'response.failed', response: { status: 'failed' } })
    await expect(read(client.stream({ ...config, openaiApi: 'responses' }, [prompt]))).rejects.toThrow('failed')
  })

  it('rejects malformed tool entries, duplicate IDs and invalid Gemini arguments', async () => {
    const first = { id: 'same', function: { name: 'lookup', arguments: '{}' } }
    for (const invalid of [null, first, { ...first, index: -1 }]) {
      sse({ choices: [{ delta: { tool_calls: [first, invalid] }, finish_reason: 'tool_calls' }] }, '[DONE]')
      await expect(client.stream(config, [prompt], tools).next()).rejects.toThrow(/tool call/)
    }
    const part = { functionCall: { name: 'lookup', args: null } }
    sse({ candidates: [{ content: { parts: [part] }, finishReason: 'STOP' }] })
    await expect(client.stream({ ...config, provider: 'gemini' }, [prompt], tools).next()).rejects.toThrow('JSON object')
  })

  it('handles pre-aborted calls, timeouts and plugin disposal without leaking requests', async () => {
    await expect(read(client.stream(config, [prompt], [], AbortSignal.abort()))).rejects.toMatchObject({ name: 'AbortError' })
    expect(requests).toHaveLength(0)
    respond = response => response.writeHead(200, { 'content-type': 'text/event-stream' }).write(': keepalive\n\n')
    expect(await client.testConnection({ ...config, timeoutMs: 100 })).toMatchObject({
      ok: false, message: expect.stringContaining('timed out'),
    })
    respond = response => response.writeHead(200, { 'content-type': 'text/event-stream' })
      .write('data: {"choices":[{"delta":{"content":"first"}}]}\n\n')
    const stream = client.stream(config, [prompt])
    expect((await stream.next()).value).toEqual({ type: 'text', delta: 'first' })
    client.dispose()
    await expect(stream.next()).rejects.toMatchObject({ name: 'AbortError' })
    await expect(read(client.stream(config, [prompt]))).rejects.toMatchObject({ name: 'AbortError' })
  })
})
