import { createServer } from 'node:http'
import { once } from 'node:events'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { setImmediate } from 'node:timers/promises'
import type { IncomingHttpHeaders, ServerResponse } from 'node:http'
import {
  inferDefaultModelProfile, type LlmProvider, type McpToolDefinition, type ModelProfile,
} from '@modus/shared'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { ModusHarness } from '../kernel'
import { discoverModels, LlmProviders, llmProvidersPlugin, maskApiKey, providerOrigin } from '../plugins/llm-providers'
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

const chatReply = { choices: [{ message: { content: 'OK' } }] }
const responsesReply = { output: [{ type: 'message', content: [{ type: 'output_text', text: 'OK' }] }] }
const claudeReply = { type: 'message', content: [{ type: 'text', text: 'OK' }], stop_reason: 'end_turn' }
const geminiReply = { candidates: [{ content: { parts: [{ text: 'OK' }] }, finishReason: 'STOP' }] }
const ollamaReply = { done: true, message: { content: 'OK' } }

describe('provider discovery and unsaved diagnostics', () => {
  const routes = [
    ['openai', '/', '/v1/models', '/v1/chat/completions', chatReply],
    ['openai-compatible', '/proxy/v1///', '/proxy/v1/models', '/proxy/v1/chat/completions', chatReply],
    ['deepseek', '/', '/models', '/chat/completions', chatReply],
    ['anthropic', '/v1/', '/v1/models', '/v1/messages', claudeReply],
    ['anthropic-compatible', '/relay/v1/messages/', '/relay/v1/models', '/relay/v1/messages', claudeReply],
    ['gemini', '/v1beta/models/', '/v1beta/models?key=draft%2Bkey', '/v1beta/models/demo:generateContent', geminiReply],
    ['ollama', '/api/', '/api/tags', '/api/tags', { models: [{ name: 'demo:latest' }] }],
  ] as const

  it.each(routes)('discovers and probes %s without saving', async (provider, path, listPath, probePath, reply) => {
    const apiKey = { action: 'set', value: 'draft+key' } as const
    const draft = { provider, baseUrl: url + path, apiKey }
    const model = provider === 'gemini'
      ? { name: 'models/demo', displayName: 'Demo', inputTokenLimit: 65000, outputTokenLimit: 8000 }
      : { id: 'demo', display_name: 'Demo', context_length: 65000, max_output_tokens: '8000' }
    if (provider === 'ollama') json({ models: [{ name: 'demo:latest' }, { model: 'demo:latest' }] })
    else json({ [provider === 'gemini' ? 'models' : 'data']: [null, {}, model, model] })
    const result = await client.discover(draft)
    expect(result).toEqual([provider === 'ollama'
      ? inferDefaultModelProfile(provider, 'demo:latest')
      : { ...inferDefaultModelProfile(provider, 'demo'), displayName: 'Demo', contextWindow: 65000, maxOutputTokens: 8000 }])
    expect(requests[0]).toMatchObject({ method: 'GET', url: listPath, body: null })
    json(reply)
    expect(await client.testDraft({ ...draft, model: 'demo' })).toMatchObject({ ok: true, latencyMs: expect.any(Number) })
    expect(requests[1]).toMatchObject({ method: provider === 'ollama' ? 'GET' : 'POST', url: probePath })
    for (const [index, request] of requests.entries()) {
      if (provider.startsWith('anthropic')) {
        expect(request.headers).toMatchObject({ 'x-api-key': 'draft+key', 'anthropic-version': '2023-06-01' })
      } else if (provider === 'gemini') {
        expect(request.headers['x-goog-api-key']).toBe(index ? 'draft+key' : undefined)
        expect(request.headers.authorization).toBeUndefined()
      } else expect(request.headers.authorization).toBe('Bearer draft+key')
      expect(JSON.stringify(request.body)).not.toContain('draft+key')
    }
  })

  it('uses Responses for drafts and caps diagnostics independently of configured output limits', async () => {
    json(responsesReply)
    const draft = { provider: 'openai-compatible', baseUrl: url + '/v1/v1/responses', model: 'demo', openaiApi: 'responses' } as const
    expect(await client.testDraft(draft)).toMatchObject({ ok: true })
    const profile = inferDefaultModelProfile('openai', 'gpt-5')
    expect(await client.testConnection({ ...draft, profile })).toMatchObject({ ok: true })
    for (const request of requests) {
      expect(request).toMatchObject({ method: 'POST', url: '/v1/responses', body: { stream: false, max_output_tokens: 32 } })
      expect(request.body).not.toHaveProperty('reasoning')
    }
  })

  it('returns inferred profiles for absent or invalid metadata and retains known nested limits', async () => {
    json({ data: [
      { id: 'deepseek-reasoner', context_length: -1, max_output_tokens: 0 },
      { id: 'relay', metadata: { context_length: '78900', max_output_tokens: 5000 } },
      { id: 'gateway', top_provider: { context_length: 64000, max_completion_tokens: 3200 } },
      { id: 'custom', context_window: 'unknown', contextWindow: '512K', maxOutputTokens: '16K' },
      { id: '  ' }, { id: 2 }, null,
    ] })
    expect(await discoverModels({ provider: 'deepseek', baseUrl: url + '/v1/' })).toEqual([
      inferDefaultModelProfile('deepseek', 'deepseek-reasoner'),
      { ...inferDefaultModelProfile('deepseek', 'relay'), contextWindow: 78900, maxOutputTokens: 5000 },
      { ...inferDefaultModelProfile('deepseek', 'gateway'), contextWindow: 64000, maxOutputTokens: 3200 },
      { ...inferDefaultModelProfile('deepseek', 'custom'), contextWindow: 524288, maxOutputTokens: 16384 },
    ])
    expect(requests[0]?.url).toBe('/v1/models')
  })

  it.each(['gemini', 'anthropic'] as const)('follows %s pages, deduplicates IDs and bounds repeated cursors', async provider => {
    const first = provider === 'gemini'
      ? { models: [{ name: 'models/a' }], nextPageToken: 'page/+2' }
      : { data: [{ id: 'a' }], has_more: true, last_id: 'page/+2' }
    const last = provider === 'gemini'
      ? { models: [{ name: 'models/a' }, { name: 'models/b' }] }
      : { data: [{ id: 'a' }, { id: 'b' }] }
    respond = response => response.end(JSON.stringify(requests.length === 1 ? first : last))
    const draft = { provider, baseUrl: url }
    expect((await client.discover(draft)).map(profile => profile.id)).toEqual(['a', 'b'])
    expect(requests[1]?.url).toBe(provider === 'gemini'
      ? '/v1beta/models?pageToken=page%2F%2B2' : '/v1/models?after_id=page%2F%2B2')
    json(first)
    await expect(client.discover(draft)).rejects.toThrow('pagination')
    expect(requests).toHaveLength(4)
  })

  it('keeps previews masked, including short keys and absent credentials', () => {
    expect(maskApiKey()).toBeUndefined()
    expect(maskApiKey('  ')).toBeUndefined()
    expect(maskApiKey('1234567890')).toBe('••••••••')
    expect(maskApiKey(' sk-abcd1234xyz ')).toBe('sk-a••••••••4xyz')
    expect(providerOrigin('openai', '')).toBe('https://api.openai.com')
    expect(providerOrigin('openai', 'https://EXAMPLE.test:443/v1')).toBe('https://example.test')
  })

  it('resolves encrypted keys after storage reload and leaves saved credentials unchanged during draft edits', async () => {
    const draft = { provider: 'openai', baseUrl: url + '/v1/', providerId: 'provider-a' } as const
    const dataDir = mkdtempSync(join(tmpdir(), 'modus-providers-'))
    const harness = new ModusHarness({ dataDir, configPath: join(dataDir, 'config.toml') })
    try {
      await harness.start()
      client = harness.ctx.providers
      const saved = harness.ctx.storage.saveProvider({
        provider: draft.provider, baseUrl: url, id: draft.providerId, name: 'Test', models: ['demo'], enabled: true,
      }, { action: 'set', value: 'stored-key' })
      await harness.disablePlugin('plugin-storage')
      await expect(client.discover(draft)).rejects.toThrow('Unknown')
      await harness.enablePlugin('plugin-storage')
      json({ data: [{ id: 'demo' }] })
      await client.discover(draft)
      json(chatReply)
      expect(await client.testDraft({ ...draft, model: 'demo' })).toMatchObject({ ok: true })
      expect(await client.testDraft({ ...draft, model: 'demo', apiKey: { action: 'set', value: 'new-key' } })).toMatchObject({ ok: true })
      json({ data: [] })
      await client.discover({ ...draft, apiKey: { action: 'clear' } })
      expect(requests.map(r => r.headers.authorization)).toEqual(['Bearer stored-key', 'Bearer stored-key', 'Bearer new-key', undefined])
      const changed = { ...draft, baseUrl: url.replace('127.0.0.1', 'localhost') }
      await expect(client.discover(changed)).rejects.toThrow('Re-enter')
      expect(await client.testDraft({ ...changed, model: 'demo' })).toMatchObject({ ok: false, message: expect.stringContaining('Re-enter') })
      await expect(client.discover({ ...draft, provider: 'gemini' })).rejects.toThrow('Re-enter')
      await expect(client.discover({ ...draft, providerId: 'unknown' })).rejects.toThrow('Unknown')
      expect(await harness.ctx.storage.readSecret('provider:provider-a')).toBe('stored-key')
      expect(harness.ctx.storage.getConfig('provider:provider-a')).toEqual(saved)
      expect(requests).toHaveLength(4)
      harness.ctx.storage.saveProvider({ ...saved, id: 'keyless', baseUrl: changed.baseUrl })
      await client.discover({ ...draft, providerId: 'keyless' })
      expect(requests[4]?.headers.authorization).toBeUndefined()
    } finally {
      await harness.dispose()
      if (dirname(dataDir) === tmpdir() && basename(dataDir).startsWith('modus-providers-')) {
        rmSync(dataDir, { recursive: true, force: true })
      }
    }
  })

  it('never exposes credentials in a model list, provider errors or malformed responses', async () => {
    const value = 'secret-abcdef'
    const draft = { provider: 'gemini', baseUrl: url, apiKey: { action: 'set', value } } as const
    json({ models: [{ name: 'models/demo', displayName: value }, { name: 'models/' + value }] })
    expect(await client.discover(draft)).toEqual([inferDefaultModelProfile('gemini', 'demo')])
    respond = response => response.writeHead(403).end(value)
    await expect(client.discover(draft)).rejects.toThrow('Provider HTTP 403: access denied')
    const rejected = await client.testDraft({ ...draft, model: 'demo' })
    expect(rejected.ok).toBe(false)
    expect(JSON.stringify(rejected)).not.toContain(value)
    respond = response => response.end('{"key":"' + value)
    await expect(client.discover(draft)).rejects.toThrow('Invalid JSON from model provider')
    await expect(client.discover({ ...draft, baseUrl: url + '?key=' + value })).rejects.toThrow('base URL')
    await expect(client.discover({ ...draft, apiKey: { action: 'set', value: '  ' } })).rejects.toThrow('credential')
    await expect(client.discover(draft, AbortSignal.abort())).rejects.toMatchObject({ name: 'AbortError' })
    client.dispose()
    await expect(client.discover(draft)).rejects.toMatchObject({ name: 'AbortError' })
    expect(requests).toHaveLength(4)
  })
})

describe('per-model request settings over HTTP', () => {
  function configured(provider: LlmProvider, apiValue: string, model = 'demo', limit = 52000): LlmConfig & { profile: ModelProfile } {
    return {
      ...config, provider, model, maxTokens: 7,
      profile: {
        ...inferDefaultModelProfile(provider, model),
        maxOutputTokens: limit,
        reasoning: {
          enabled: true, defaultLevel: 'custom',
          tiers: [{ level: 'quick', apiValue: 'low' }, { level: 'custom', apiValue }],
        },
      },
    }
  }

  const protocols = [
    ['openai', 'responses', responsesReply, 'xhigh', 'max_output_tokens', 'reasoning.effort', 'xhigh', undefined],
    ['openai-compatible', 'responses', responsesReply, 'custom-effort', 'max_output_tokens', 'reasoning.effort', 'custom-effort', undefined],
    ['openai', 'chat-completions', chatReply, 'medium', 'max_completion_tokens', 'reasoning_effort', 'medium', undefined],
    ['openai-compatible', 'chat-completions', chatReply, 'max', 'max_tokens', 'reasoning_effort', 'max', undefined],
    ['deepseek', undefined, chatReply, 'high', 'max_tokens', 'reasoning_effort', 'high', undefined],
    ['anthropic', undefined, claudeReply, 'xhigh', 'max_tokens', 'thinking.budget_tokens', 48000, undefined],
    ['anthropic-compatible', undefined, claudeReply, '3789', 'max_tokens', 'thinking.budget_tokens', 3789, undefined],
    ['gemini', undefined, geminiReply, '8192', 'generationConfig.maxOutputTokens', 'generationConfig.thinkingConfig.thinkingBudget', 8192, 0],
    ['ollama', undefined, ollamaReply, 'enabled', 'options.num_predict', 'think', true, false],
  ] as const

  it.each(protocols)('sends output, tier overrides and gated inputs to %s %s',
    async (provider, openaiApi, reply, apiValue, outputField, thinkingField, on, off) => {
      json(reply)
      const options = { ...configured(provider, apiValue), openaiApi }
      const message: LlmMessage = { ...prompt, attachments: [
        { ...user.attachments![0]!, text: 'image transcript' }, { ...user.attachments![1]!, text: 'PDF transcript' },
      ] }
      options.profile.inputTypes = ['text']
      await read(client.stream(options, [message]))
      await read(client.stream({ ...options, thinking: { enabled: true, level: 'quick' } }, [message]))
      await read(client.stream({ ...options, thinking: { enabled: false, level: 'custom' } }, [message]))
      for (const { body } of requests) {
        expect(body).toHaveProperty(outputField, 52000)
        expect(JSON.stringify(body)).toContain('image transcript')
        expect(JSON.stringify(body)).toContain('PDF transcript')
        expect(JSON.stringify(body)).not.toMatch(/YWJj|ZGVm|image_url|inlineData|file_data/)
      }
      expect(requests[0]?.body).toHaveProperty(thinkingField, on)
      if (provider === 'gemini') {
        expect(requests[1]?.body).toHaveProperty('generationConfig.thinkingConfig.thinkingLevel', 'low')
        expect(requests[1]?.body).not.toHaveProperty(thinkingField)
      } else {
        expect(requests[1]?.body).toHaveProperty(thinkingField, provider.startsWith('anthropic') ? 4096 : 'low')
      }
      if (off === undefined) expect(requests[2]?.body).not.toHaveProperty(thinkingField)
      else expect(requests[2]?.body).toHaveProperty(thinkingField, off)
      if (provider === 'deepseek' || provider.startsWith('anthropic')) {
        expect(requests[0]?.body).toHaveProperty('thinking.type', 'enabled')
      }
      if (provider === 'deepseek') expect(requests[2]?.body).toHaveProperty('thinking.type', 'disabled')
      if (provider.startsWith('anthropic')) expect(requests[2]?.body).not.toHaveProperty('thinking')
      if (openaiApi === 'responses') expect(requests[2]?.body).not.toHaveProperty('reasoning')
    })

  it.each(['enabled', 'true', '{"type":"enabled"}', '{"thinking":{"type":"enabled"}}'])(
    'supports compatible chat toggle mapping %s', async value => {
      json(chatReply)
      const options = configured('openai-compatible', value)
      await read(client.stream(options, [prompt]))
      await read(client.stream({ ...options, thinking: { enabled: false } }, [prompt]))
      expect(requests[0]?.body).toMatchObject({ thinking: { type: 'enabled' } })
      expect(requests[0]?.body).not.toHaveProperty('reasoning_effort')
      expect(requests[1]?.body).toMatchObject({ thinking: { type: 'disabled' } })
      expect(requests[1]?.body).not.toHaveProperty('reasoning_effort')
    })

  it.each([
    ['openai', 'gpt-5', responsesReply, 'reasoning', undefined],
    ['anthropic', 'claude-sonnet-4-6', claudeReply, 'thinking', undefined],
    ['deepseek', 'deepseek-v4-pro', chatReply, 'thinking', { type: 'disabled' }],
    ['gemini', 'gemini-2.5-flash', geminiReply, 'generationConfig.thinkingConfig', { thinkingBudget: 0 }],
    ['ollama', 'qwq', ollamaReply, 'think', false],
  ] as const)('respects disabled %s profiles with no tiers, overriding legacy defaults', async (provider, model, reply, field, expected) => {
    json(reply)
    const options = configured(provider, 'enabled', model)
    if (provider === 'openai') options.openaiApi = 'responses'
    options.profile.reasoning = { enabled: false, tiers: [] }
    await read(client.stream(options, [prompt]))
    if (expected === undefined) expect(requests[0]?.body).not.toHaveProperty(field)
    else expect(requests[0]?.body).toHaveProperty(field, expected)
  })

  it('allows custom chat JSON while retaining control of model, output limit, stream and messages', async () => {
    json(chatReply)
    const value = JSON.stringify({
      chat_template_kwargs: { enable_thinking: true }, enable_thinking: true, reasoning_effort: 'high',
      model: 'other', max_tokens: 99, messages: [], stream: false,
    })
    const options = configured('openai-compatible', value)
    await read(client.stream(options, [prompt]))
    expect(requests[0]?.body).toMatchObject({
      chat_template_kwargs: { enable_thinking: true }, model: 'demo', max_tokens: 52000, messages: [prompt], stream: true,
    })
    await read(client.stream({ ...options, thinking: { enabled: false } }, [prompt]))
    expect(requests[1]?.body).toMatchObject({ chat_template_kwargs: { enable_thinking: false }, enable_thinking: false })
    expect(requests[1]?.body).not.toHaveProperty('reasoning_effort')
    await expect(read(client.stream(configured('openai-compatible', '{bad'), [prompt]))).rejects.toThrow('Invalid JSON')
    expect(requests).toHaveLength(2)
  })

  it('sends a DeepSeek switch without leaking an enabled string into effort', async () => {
    json(chatReply)
    const options = configured('deepseek', 'enabled', 'deepseek-reasoner')
    await read(client.stream(options, [prompt]))
    await read(client.stream({ ...options, thinking: false }, [prompt]))
    expect(requests[0]?.body).toMatchObject({ thinking: { type: 'enabled' } })
    expect(requests[1]?.body).toMatchObject({ thinking: { type: 'disabled' } })
    for (const { body } of requests) expect(body).not.toHaveProperty('reasoning_effort')
  })

  it.each([
    ['low', 52000, 4096], ['medium', 52000, 10000], ['high', 52000, 24000], ['xhigh', 52000, 48000],
    ['48000', 8192, 8191], ['1024', 1025, 1024], ['100', 8192, 1024],
  ] as const)('bounds Claude thinking %s under %i tokens', async (value, limit, expected) => {
    json(claudeReply)
    const options = configured('anthropic', value, 'claude-sonnet-4-6', limit)
    await read(client.stream(options, [prompt]))
    expect(requests[0]?.body).toMatchObject({ max_tokens: limit, thinking: { type: 'enabled', budget_tokens: expected } })
  })

  it('rejects impossible output and thinking budgets before connecting', async () => {
    for (const limit of [0, -1, 0.2, 1024]) {
      const options = configured('anthropic', 'low', 'demo', limit)
      await expect(read(client.stream(options, [prompt]))).rejects.toThrow(/token limit|greater than 1024/)
    }
    expect(requests).toHaveLength(0)
  })

  it.each([
    ['models/gemini-2.5-pro', { thinkingBudget: 128 }],
    ['gemini-2.5-flash', { thinkingBudget: 0 }],
    ['gemini-3-pro-preview', { thinkingLevel: 'low' }],
    ['gemini-3.1-flash-lite', { thinkingLevel: 'minimal' }],
  ] as const)('uses the supported minimum when disabling %s', async (model, expected) => {
    json(geminiReply)
    const options = configured('gemini', 'high', model)
    await read(client.stream({ ...options, thinking: { enabled: false } }, [prompt]))
    expect(requests[0]?.body).toHaveProperty('generationConfig.thinkingConfig', expected)
  })

  it('handles independent image and PDF permissions, including a binary-only attachment with no fallback', async () => {
    const options = { ...configured('openai', 'high'), openaiApi: 'responses' } as const
    const message = { ...prompt, attachments: [
      { ...user.attachments![0]!, text: 'image transcript' }, { ...user.attachments![1]!, text: 'PDF transcript' },
    ] }
    json(responsesReply)
    options.profile.inputTypes = ['text', 'image']
    await read(client.stream(options, [message]))
    expect(requests[0]?.body).toMatchObject({ input: [{ content: [
      { type: 'input_text' }, { type: 'input_image' }, { type: 'input_text', text: '[题.pdf]\nPDF transcript' },
    ] }] })
    options.profile.inputTypes = ['text', 'pdf']
    await read(client.stream(options, [message]))
    expect(requests[1]?.body).toMatchObject({ input: [{ content: [
      { type: 'input_text' }, { type: 'input_text', text: '[图.png]\nimage transcript' }, { type: 'input_file' },
    ] }] })
    await expect(read(client.stream(options, [user]))).rejects.toThrow('extracted text')
    expect(requests).toHaveLength(2)
  })
})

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
