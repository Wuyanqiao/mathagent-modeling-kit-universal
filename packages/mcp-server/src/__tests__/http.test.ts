import { get } from 'node:http'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { SSEClientTransport } from '@modelcontextprotocol/sdk/client/sse.js'
import { Server } from '@modelcontextprotocol/sdk/server/index.js'
import { InitializeRequestSchema, PingRequestSchema } from '@modelcontextprotocol/sdk/types.js'
import { describe, expect, it, vi } from 'vitest'
import { startMcpHttpServer } from '../http'

const headers = { accept: 'application/json, text/event-stream', 'content-type': 'application/json' }
const initialize = JSON.stringify({
  jsonrpc: '2.0', id: 1, method: 'initialize',
  params: { protocolVersion: '2025-03-26', capabilities: {}, clientInfo: { name: 'test', version: '1' } },
})

function createServer() {
  return new Server({ name: 'test', version: '1' })
}

async function listen(token = '', serverFactory = createServer) {
  const dispose = vi.fn(async () => {})
  const createSession = vi.fn((_transport: 'http' | 'sse') => ({ server: serverFactory(), dispose }))
  const onClientsChanged = vi.fn()
  const endpoint = await startMcpHttpServer({ port: 0, token, createSession, onClientsChanged })
  const base = `http://127.0.0.1:${endpoint.port}`
  return { endpoint, base, dispose, createSession, onClientsChanged }
}

describe('loopback MCP HTTP', () => {
  it('restricts bind, Host, Origin and bearer authentication before allocating a session', async ({ onTestFinished }) => {
    await expect(startMcpHttpServer({
      host: '0.0.0.0', port: 0, createSession: vi.fn(),
    })).rejects.toThrow('127.0.0.1')
    const { endpoint, base, createSession } = await listen('local-only')
    onTestFinished(() => endpoint.dispose())
    const hostStatus = await new Promise((resolve, reject) => {
      get(base + '/sse', { headers: { host: 'untrusted.example' } }, res => {
        res.resume()
        resolve(res.statusCode)
      }).on('error', reject)
    })
    expect(hostStatus).toBe(403)
    expect((await fetch(base + '/sse', { headers: { 'sec-fetch-site': 'cross-site' } })).status).toBe(403)
    for (const origin of ['null', 'https://untrusted.example', 'http://127.0.0.1:1']) {
      expect((await fetch(base + '/mcp', { headers: { origin } })).status).toBe(403)
    }
    for (const path of ['/mcp', '/sse', '/messages?sessionId=x']) {
      const res = await fetch(base + path, { headers: { authorization: 'Bearer wrong-token' } })
      expect(res.status).toBe(401)
      expect(res.headers.get('www-authenticate')).toBe('Bearer')
      expect(await res.text()).not.toMatch(/wrong-token|local-only/)
    }
    expect(createSession).not.toHaveBeenCalled()
  })

  it('serves legacy SSE and releases the session when its event stream disconnects', async ({ onTestFinished }) => {
    const { base, endpoint, createSession, dispose, onClientsChanged } = await listen('secret')
    const client = new Client({ name: 'test', version: '1' })
    onTestFinished(async () => {
      await client.close()
      await endpoint.dispose()
    })
    await client.connect(new SSEClientTransport(new URL(base + '/sse'), {
      requestInit: { headers: { authorization: 'Bearer secret', origin: base } },
    }))
    expect(await client.ping()).toEqual({})
    expect(createSession).toHaveBeenCalledWith('sse')
    expect(endpoint.activeClients).toBe(1)
    await client.close()
    await vi.waitFor(() => expect(dispose).toHaveBeenCalledTimes(1))
    expect(endpoint.activeClients).toBe(0)
    expect(onClientsChanged).toHaveBeenCalledTimes(2)
  })

  it('isolates transport IDs and requires authentication even for session deletion', async ({ onTestFinished }) => {
    const { base, endpoint, dispose } = await listen('secret')
    onTestFinished(() => endpoint.dispose())
    const url = base + '/mcp'
    const auth = { ...headers, authorization: 'Bearer secret' }
    const init = await fetch(url, { method: 'POST', headers: auth, body: initialize })
    const id = init.headers.get('mcp-session-id')!
    await init.text()
    expect(id).toBeTruthy()
    const legacy = await fetch(base + '/messages?sessionId=' + id, { method: 'POST', headers: auth, body: initialize })
    expect(legacy.status).toBe(404)
    const session = { 'mcp-session-id': id }
    expect((await fetch(url, { method: 'DELETE', headers: session })).status).toBe(401)
    expect(endpoint.activeClients).toBe(1)
    const end = { method: 'DELETE', headers: { ...auth, ...session } }
    expect((await fetch(url, end)).status).toBe(200)
    expect((await fetch(url, end)).status).toBe(404)
    expect(endpoint.activeClients).toBe(0)
    expect(dispose).toHaveBeenCalledTimes(1)
  })

  it('reclaims rejected handshakes and bounds live sessions across transports', async ({ onTestFinished }) => {
    const { base, endpoint, createSession, dispose } = await listen()
    onTestFinished(() => endpoint.dispose())
    const url = base + '/mcp'
    const post = { method: 'POST', headers, body: initialize }
    for (const body of ['{', '{}', '{"jsonrpc":"2.0","id":1,"method":"ping"}']) {
      expect((await fetch(url, { ...post, body })).status).toBe(400)
    }
    expect((await fetch(url, { ...post, headers: { 'content-type': 'text/plain' } })).status).toBe(415)
    expect((await fetch(url, { ...post, body: ' '.repeat(4 * 1024 * 1024 + 1) })).status).toBe(413)
    expect(createSession).not.toHaveBeenCalled()
    const failed = await fetch(url, { ...post, headers: { ...headers, accept: 'text/html' } })
    expect(failed.status).toBe(406)
    expect(endpoint.activeClients).toBe(0)
    for (let i = 0; i < 16; i++) {
      const res = await fetch(url, post)
      expect(res.status).toBe(200)
      expect(res.headers.get('mcp-session-id')).toBeTruthy()
      await res.text()
    }
    expect((await fetch(base + '/sse')).status).toBe(503)
    expect(endpoint.activeClients).toBe(16)
    await Promise.all([endpoint.dispose(), endpoint.dispose()])
    expect(dispose).toHaveBeenCalledTimes(createSession.mock.calls.length)
    expect(endpoint.activeClients).toBe(0)
  })

  it('releases a failed RPC initialization and awaits pending cleanup on shutdown', async ({ onTestFinished }) => {
    const { base, endpoint, dispose } = await listen('', () => {
      const server = createServer()
      server.setRequestHandler(InitializeRequestSchema, () => { throw new Error('Initialization failed') })
      return server
    })
    let finish!: () => void
    const cleanup = new Promise<void>(resolve => { finish = resolve })
    dispose.mockReturnValue(cleanup)
    onTestFinished(async () => {
      finish()
      await endpoint.dispose()
    })
    const res = await fetch(base + '/mcp', { method: 'POST', headers, body: initialize })
    expect(await res.text()).toContain('Initialization failed')
    expect(endpoint.activeClients).toBe(0)
    expect(dispose).toHaveBeenCalledTimes(1)
    const closed = vi.fn()
    const shutdown = endpoint.dispose().then(closed)
    await new Promise(resolve => setImmediate(resolve))
    expect(closed).not.toHaveBeenCalled()
    finish()
    await shutdown
    expect(dispose).toHaveBeenCalledTimes(1)
  })

  it('keeps long-running work alive and expires the idle session after completion', async ({ onTestFinished }) => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    onTestFinished(() => { vi.useRealTimers() })
    let finish!: () => void
    const work = new Promise<void>(resolve => { finish = resolve })
    let started!: () => void
    const running = new Promise<void>(resolve => { started = resolve })
    const { base, endpoint, dispose } = await listen('', () => {
      const server = createServer()
      server.setRequestHandler(PingRequestSchema, async () => {
        started()
        await work
        return {}
      })
      return server
    })
    onTestFinished(() => endpoint.dispose())
    const url = base + '/mcp'
    const init = await fetch(url, { method: 'POST', headers, body: initialize })
    await init.text()
    const session = { ...headers, 'mcp-session-id': init.headers.get('mcp-session-id')! }
    const ping = fetch(url, {
      method: 'POST', headers: session, body: JSON.stringify({ jsonrpc: '2.0', method: 'ping', id: 2 }),
    })
    await running
    vi.advanceTimersByTime(31 * 60_000)
    expect(endpoint.activeClients).toBe(1)
    finish()
    expect(await (await ping).text()).toContain('"result":{}')
    await vi.advanceTimersByTimeAsync(31 * 60_000)
    expect(dispose).toHaveBeenCalledTimes(1)
    expect(endpoint.activeClients).toBe(0)
    expect((await fetch(url, { method: 'DELETE', headers: session })).status).toBe(404)
  })
})
