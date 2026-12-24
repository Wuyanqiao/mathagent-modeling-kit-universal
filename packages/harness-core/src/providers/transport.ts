import type { JsonObject, LlmProvider } from '@modus/shared'
import type { LlmConfig, Protocol } from './types'

const defaults: Partial<Record<LlmProvider, string>> = {
  openai: 'https://api.openai.com/v1',
  anthropic: 'https://api.anthropic.com/v1',
  deepseek: 'https://api.deepseek.com',
  gemini: 'https://generativelanguage.googleapis.com/v1beta',
  ollama: 'http://127.0.0.1:11434',
}

function providerUrl(provider: LlmProvider, baseUrl?: string) {
  const base = baseUrl?.trim() || defaults[provider]
  if (!base || !URL.canParse(base)) throw new Error('A valid model provider base URL is required')
  const url = new URL(base)
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.hash) {
    throw new Error('Provider URL must use HTTP(S) and contain no credentials or fragment')
  }
  return url
}

/** Compare the same normalized origins that fetch will use, including provider defaults. */
export function providerOrigin(provider: LlmProvider, baseUrl?: string) {
  return providerUrl(provider, baseUrl).origin
}

function endpoint(config: LlmConfig, format: Protocol, discovery: boolean, cursor?: string) {
  const url = providerUrl(config.provider, config.baseUrl)
  let path = url.pathname.replace(/\/+$/, '')
  if (format === 'ollama') {
    path = path.replace(/\/(?:v1|api(?:\/(?:chat|tags))?)$/, '')
    url.pathname = `${path}/api/${discovery ? 'tags' : 'chat'}`
  } else if (format === 'gemini') {
    path = path.replace(/\/models(?:\/[^/]+:(?:streamGenerateContent|generateContent))?$/, '') || '/v1beta'
    if (discovery) {
      url.pathname = path + '/models'
      url.searchParams.delete('alt')
      if (config.apiKey?.trim()) url.searchParams.set('key', config.apiKey.trim())
      if (cursor) url.searchParams.set('pageToken', cursor)
      return url
    }
    const model = config.model.replace(/^models\//, '')
    if (!model) throw new Error('A Gemini model ID is required')
    const method = config.stream === false ? 'generateContent' : 'streamGenerateContent'
    url.pathname = `${path}/models/${encodeURIComponent(model)}:${method}`
    if (config.stream !== false) url.searchParams.set('alt', 'sse')
    else url.searchParams.delete('alt')
  } else {
    const suffix = discovery ? '/models' : { chat: '/chat/completions', responses: '/responses', claude: '/messages' }[format]
    path = path.replace(/\/(?:chat\/completions|responses|messages|models)$/, '').replace(/(?:\/v1){2,}$/, '/v1')
    if (!path && ['openai', 'anthropic'].includes(config.provider)) path = '/v1'
    url.pathname = path + suffix
    if (cursor && format === 'claude') url.searchParams.set('after_id', cursor)
  }
  return url
}

function requestHeaders(config: LlmConfig, format: Protocol, discovery: boolean) {
  try {
    const headers = new Headers()
    if (!discovery) headers.set('content-type', 'application/json')
    headers.set('accept', discovery || config.stream === false ? 'application/json'
      : format === 'ollama' ? 'application/x-ndjson' : 'text/event-stream')
    if (format === 'claude') headers.set('anthropic-version', '2023-06-01')
    const key = config.apiKey?.trim()
    if (key && !(format === 'gemini' && discovery)) {
      if (format === 'claude') headers.set('x-api-key', key)
      else if (format === 'gemini') headers.set('x-goog-api-key', key)
      else headers.set('authorization', `Bearer ${key}`)
    }
    for (const [name, value] of Object.entries(config.headers ?? {})) headers.set(name, value)
    return headers
  } catch {
    // Native Headers errors may include the offending credential verbatim.
    throw new Error('Invalid provider credentials or custom headers')
  }
}

function httpError(status: number) {
  const hint: Record<number, string> = {
    400: 'check model and request parameters', 401: 'check the API key',
    402: 'insufficient balance', 403: 'access denied', 404: 'check base URL and model ID',
    413: 'input too large', 429: 'rate limit or quota exceeded', 503: 'service unavailable',
  }
  return new Error(`Provider HTTP ${status}: ${hint[status] ?? 'request failed'}`)
}

const maxFrame = 16 * 1024 * 1024

function parse(text: string): JsonObject {
  try {
    const value: unknown = JSON.parse(text)
    if (value && typeof value === 'object' && !Array.isArray(value)) return value as JsonObject
  } catch {
    // JSON.parse errors can contain parts of user prompts, tool arguments, or echoed keys.
  }
  throw new Error('Invalid JSON from model provider')
}

async function* lines(chunks: AsyncIterable<string>) {
  let buffer = ''
  let scan = 0
  for await (const chunk of chunks) {
    buffer += chunk
    let start = 0
    for (let index = scan; index < buffer.length; index++) {
      const char = buffer[index]
      if (char !== '\n' && char !== '\r') continue
      if (char === '\r' && index === buffer.length - 1) break
      yield buffer.slice(start, index)
      if (char === '\r' && buffer[index + 1] === '\n') index++
      start = index + 1
    }
    buffer = buffer.slice(start)
    scan = buffer.endsWith('\r') ? buffer.length - 1 : buffer.length
    if (buffer.length > maxFrame) throw new Error('Model response line too large')
  }
  if (buffer) yield buffer.replace(/\r$/, '')
  yield ''
}

async function* events(chunks: AsyncIterable<string>, ndjson: boolean) {
  let data = ''
  let event = ''
  for await (const line of lines(chunks)) {
    if (ndjson) {
      if (line.trim()) yield parse(line)
    } else if (line === '') {
      if (event === 'error') throw new Error('Provider reported a streaming error')
      if (data.trim() === '[DONE]') {
        yield null
        return
      }
      if (data.trim()) {
        const frame = parse(data)
        if (event && frame.type === undefined) frame.type = event
        yield frame
      }
      data = ''
      event = ''
    } else if (line.startsWith('event:')) {
      event = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      data += line.slice(5).replace(/^ /, '') + '\n'
      if (data.length > maxFrame) throw new Error('Model event too large')
    }
  }
}

/** A timeout covers each period of network inactivity, including the initial connection. */
export async function* request(
  format: Protocol, config: LlmConfig, signal: AbortSignal, body?: object, cursor?: string,
): AsyncGenerator<JsonObject | null> {
  signal.throwIfAborted()
  const discovery = body === undefined
  const url = endpoint(config, format, discovery, cursor)
  const headers = requestHeaders(config, format, discovery)
  const controller = new AbortController()
  const combined = AbortSignal.any([controller.signal, signal])
  const timer = setTimeout(() => controller.abort(), config.timeoutMs ?? 120_000)
  timer.unref()
  try {
    const response = await fetch(url, {
      method: discovery ? 'GET' : 'POST', headers, signal: combined, redirect: 'error',
      ...(body && { body: JSON.stringify(body) }),
    }).catch(() => { throw new Error('Unable to reach model provider. Check URL and network connection') })
    if (!response.ok) throw httpError(response.status)
    if (!response.body) throw new Error('Empty model response')
    const reader = response.body.getReader()
    async function* chunks() {
      const decoder = new TextDecoder('utf-8', { fatal: true })
      while (true) {
        timer.refresh()
        const { value, done } = await reader.read()
        combined.throwIfAborted()
        if (done) break
        yield decoder.decode(value, { stream: true })
      }
      yield decoder.decode()
    }
    const type = response.headers.get('content-type')?.split(';')[0]?.trim().toLowerCase()
    if (type === 'text/event-stream') yield* events(chunks(), false)
    else if (type === 'application/x-ndjson' || type === 'application/ndjson') yield* events(chunks(), true)
    else if (discovery || config.stream === false || type === 'application/json') {
      let json = ''
      for await (const chunk of chunks()) {
        json += chunk
        if (json.length > maxFrame) throw new Error('Model response too large')
      }
      yield parse(json)
    } else yield* events(chunks(), format === 'ollama')
  } catch (error) {
    signal.throwIfAborted()
    if (controller.signal.aborted) throw new Error('Model provider timed out')
    throw error
  } finally {
    clearTimeout(timer)
    controller.abort()
  }
}
