import { randomUUID, timingSafeEqual } from 'node:crypto'
import { createServer, type IncomingMessage, type ServerResponse } from 'node:http'
import type { Server } from '@modelcontextprotocol/sdk/server/index.js'
import { SSEServerTransport } from '@modelcontextprotocol/sdk/server/sse.js'
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js'
import { isJsonContentType } from '@modelcontextprotocol/sdk/shared/mediaType.js'
import type { Transport } from '@modelcontextprotocol/sdk/shared/transport.js'
import { isInitializeRequest, isJSONRPCRequest, type RequestId } from '@modelcontextprotocol/sdk/types.js'
import { MCP_HTTP_HOST, MCP_HTTP_PATH, MCP_HTTP_PORT } from '@modus/shared'

const MAX_SESSIONS = 16
const MAX_BODY_BYTES = 4 * 1024 * 1024
const IDLE_MS = 30 * 60_000
const routes = new Map([
  [MCP_HTTP_PATH, ['GET', 'POST', 'DELETE']],
  ['/sse', ['GET']],
  ['/messages', ['POST']],
])

interface Session {
  server: Server
  dispose(): Promise<void>
}

export interface McpHttpServerOptions {
  host?: string
  port?: number
  token?: string
  createSession(transport: 'http' | 'sse'): Session
  onClientsChanged?(): void
}

type HttpTransport = StreamableHTTPServerTransport | SSEServerTransport

function reject(res: ServerResponse, status: number, message: string, code = -32000) {
  res.writeHead(status, { 'Content-Type': 'application/json' })
  res.end(JSON.stringify({ jsonrpc: '2.0', error: { code, message }, id: null }))
}

function authorized(req: IncomingMessage, expected: Buffer) {
  const bearer = /^Bearer (.+)$/i.exec(req.headers.authorization ?? '')
  const actual = Buffer.from(bearer?.[1] ?? '')
  return actual.length === expected.length && timingSafeEqual(actual, expected)
}

async function readJson(req: IncomingMessage, res: ServerResponse): Promise<unknown> {
  const chunks: Buffer[] = []
  let size = 0
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    size += chunk.length
    if (size > MAX_BODY_BYTES) {
      res.setHeader('Connection', 'close')
      return reject(res, 413, 'Request body too large')
    }
    chunks.push(chunk)
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'))
  } catch {
    return reject(res, 400, 'Invalid JSON', -32700)
  }
}

// Both SSE and Streamable HTTP may acknowledge a POST before its tool finishes.
// Track the actual RPCs until a result, error or cancellation arrives.
function watchActivity(transport: Transport, close: () => void) {
  const pending = new Map<RequestId, string>()
  const idle = setTimeout(() => {
    if (pending.size) idle.refresh()
    else close()
  }, IDLE_MS).unref()
  transport.onmessage = message => {
    idle.refresh()
    if (!('method' in message)) return
    if ('id' in message) pending.set(message.id, message.method)
    else if (message.method === 'notifications/cancelled') {
      const id = message.params?.requestId
      if (typeof id === 'number' || typeof id === 'string') pending.delete(id)
    }
  }
  const send = transport.send.bind(transport)
  transport.send = async (message, options) => {
    try {
      await send(message, options)
    } finally {
      idle.refresh()
      if (!('method' in message) && message.id !== undefined) {
        // An RPC initialization failure may still have an HTTP 200 status.
        if ('error' in message && pending.get(message.id) === 'initialize') close()
        pending.delete(message.id)
      }
    }
  }
  return idle
}

export async function startMcpHttpServer(options: McpHttpServerOptions) {
  const { host = MCP_HTTP_HOST, port = MCP_HTTP_PORT } = options
  if (host !== MCP_HTTP_HOST) throw new Error('MCP HTTP must bind to 127.0.0.1')
  if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error('Invalid MCP HTTP port')
  const token = options.token ? Buffer.from(options.token) : undefined
  const clients = new Map<string, { session: Session, transport: HttpTransport, idle: NodeJS.Timeout }>()
  const closing = new Set<Promise<void>>()

  function remove(id: string) {
    const client = clients.get(id)
    if (!client) return
    clients.delete(id)
    clearTimeout(client.idle)
    // Let the SDK finish detaching the transport when it initiated the close.
    const cleanup = Promise.resolve()
      .then(() => client.session.server.close())
      .finally(() => client.session.dispose())
    closing.add(cleanup)
    const done = () => closing.delete(cleanup)
    void cleanup.then(done, done)
    options.onClientsChanged?.()
  }

  async function open(req: IncomingMessage, res: ServerResponse, body?: unknown) {
    if (!listener.listening || res.destroyed) return
    if (clients.size + closing.size >= MAX_SESSIONS) return reject(res, 503, 'Session limit reached')
    const sse = req.method === 'GET'
    const id = randomUUID()
    const transport = sse
      ? new SSEServerTransport('/messages', res)
      : new StreamableHTTPServerTransport({ sessionIdGenerator: () => id })
    const key = transport.sessionId ?? id
    const session = options.createSession(sse ? 'sse' : 'http')
    const close = () => remove(key)
    transport.onclose = close
    const idle = watchActivity(transport as Transport, close)
    clients.set(key, { session, transport, idle })
    try {
      options.onClientsChanged?.()
      await session.server.connect(transport as Transport)
      if (transport instanceof StreamableHTTPServerTransport) {
        res.once('close', () => {
          if (!res.writableFinished || res.statusCode !== 200) close()
        })
        await transport.handleRequest(req, res, body)
        if (!transport.sessionId) close()
      }
    } catch (error) {
      close()
      throw error
    }
  }

  async function handle(req: IncomingMessage, res: ServerResponse) {
    const { origin, 'sec-fetch-site': site } = req.headers
    // Browsers can omit Origin on GETs, including cross-site loads of /sse.
    if (req.headers.host !== authority || (origin !== undefined && origin !== `http://${authority}`) ||
        site === 'cross-site' || site === 'same-site') {
      return reject(res, 403, 'Forbidden')
    }
    if (token && !authorized(req, token)) {
      res.setHeader('WWW-Authenticate', 'Bearer')
      return reject(res, 401, 'Unauthorized')
    }
    const [path, query] = (req.url ?? '').split('?', 2)
    const methods = routes.get(path ?? '')
    if (!methods) return reject(res, 404, 'Not found')
    if (!methods.includes(req.method ?? '')) {
      res.setHeader('Allow', methods.join(', '))
      return reject(res, 405, 'Method not allowed')
    }
    if (path === '/sse') return open(req, res)
    if (req.method === 'POST' && !isJsonContentType(req.headers['content-type'])) {
      return reject(res, 415, 'Expected application/json')
    }
    const id = path === '/messages'
      ? new URLSearchParams(query).get('sessionId')
      : req.headers['mcp-session-id']
    if (id == null) {
      if (path !== MCP_HTTP_PATH || req.method !== 'POST') return reject(res, 400, 'Missing session ID')
      const body = await readJson(req, res)
      if (res.writableEnded) return
      if (!isJSONRPCRequest(body) || !isInitializeRequest(body)) return reject(res, 400, 'Initialize first')
      return open(req, res, body)
    }
    const client = typeof id === 'string' && clients.get(id)
    if (!client || (path === '/messages') !== (client.transport instanceof SSEServerTransport)) {
      return reject(res, 404, 'Session not found', -32001)
    }
    if (client.transport instanceof SSEServerTransport) return client.transport.handlePostMessage(req, res)
    const body = req.method === 'POST' ? await readJson(req, res) : undefined
    if (!res.writableEnded) await client.transport.handleRequest(req, res, body)
  }

  const listener = createServer({ joinDuplicateHeaders: true }, (req, res) => {
    void handle(req, res).catch(() => {
      if (!res.headersSent) reject(res, 500, 'Internal server error', -32603)
      else if (!res.writableEnded) res.destroy()
    })
  })
  await new Promise<void>((resolve, reject) => {
    listener.once('error', reject)
    listener.listen(port, host, () => {
      listener.off('error', reject)
      resolve()
    })
  })
  const address = listener.address()
  if (!address || typeof address === 'string') throw new Error('MCP HTTP did not bind a TCP port')
  const authority = address.port === 80 ? host : `${host}:${address.port}`

  async function shutdown() {
    const stopped = new Promise<void>(resolve => listener.close(() => resolve()))
    listener.closeAllConnections()
    for (const id of clients.keys()) remove(id)
    const results = await Promise.allSettled([stopped, ...closing])
    const failed = results.find(result => result.status === 'rejected')
    if (failed) throw failed.reason
  }
  let shutdownPromise: Promise<void> | undefined
  return {
    port: address.port,
    get activeClients() { return clients.size },
    dispose() { return shutdownPromise ??= shutdown() },
  }
}
