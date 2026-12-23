import { once } from 'node:events'
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { createServer, type Server, type ServerResponse } from 'node:http'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Context, type Fiber } from 'cordis'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { installLifecycle } from '../plugin'
import { extensionsPlugin, readSkill } from '../plugins/extensions'
import { mathagentBridgePlugin } from '../plugins/mathagent-bridge'
import { pythonRuntimePlugin } from '../plugins/python-runtime'
import { MemorySecretStore, storagePlugin } from '../plugins/storage'

const kitDir = fileURLToPath(new URL('../../../mathagent-kit/', import.meta.url))
let root: string
let ctx: Context
let extension: Fiber
let server: Server | undefined

beforeEach(async () => {
  root = mkdtempSync(join(tmpdir(), 'modus-extensions-'))
  ctx = new Context()
  installLifecycle(ctx)
  ctx.provide('options', {
    kitDir, dataDir: join(root, 'data'), configPath: join(root, 'config.toml'),
    secretStore: new MemorySecretStore(), ...(process.env.MODUS_PYTHON && { pythonPath: process.env.MODUS_PYTHON }),
  })
  ctx.provide('publish', () => {})
  await ctx.plugin(storagePlugin)
  await ctx.plugin(pythonRuntimePlugin)
  await ctx.plugin(mathagentBridgePlugin)
  extension = await ctx.plugin(extensionsPlugin)
})

afterEach(async () => {
  await ctx.fiber.dispose()
  if (server?.listening) {
    const stopped = once(server, 'close')
    server.close()
    server.closeAllConnections()
    await stopped
  }
  server = undefined
  if (dirname(root) === tmpdir() && basename(root).startsWith('modus-extensions-')) {
    rmSync(root, { recursive: true, force: true, maxRetries: 3 })
  }
})

async function reload() {
  await extension.dispose()
  extension = await ctx.plugin(extensionsPlugin)
}

// A separate Node process speaks newline-delimited JSON-RPC to the real SDK client.
function stdioServer(id: string) {
  const path = join(root, '测试 MCP.cjs')
  writeFileSync(path, `
    const reader = require('node:readline').createInterface({ input: process.stdin })
    const tool = name => ({ name, inputSchema: { type: 'object' } })
    reader.on('line', line => {
      const { id, method, params } = JSON.parse(line)
      if (id === undefined) return
      let result
      if (method === 'initialize') {
        result = { protocolVersion: params.protocolVersion, capabilities: { tools: {} },
          serverInfo: { name: 'stdio-test', version: '1.0.0' } }
      } else if (method === 'tools/list') {
        result = params.cursor === 'two'
          ? { tools: [tool('pause'), tool('long'.repeat(18))] }
          : { tools: [tool('echo')], nextCursor: 'two' }
      } else if (method === 'tools/call') {
        if (params.name === 'pause') return
        const authenticated = process.env.MODUS_TEST_AUTH === 'fixture-key'
        const text = [params.name, params.arguments.message, authenticated].join('/')
        result = { content: [{ type: 'text', text }] }
      }
      console.log(JSON.stringify({ jsonrpc: '2.0', id, result }))
    })
  `)
  return { id, transport: 'stdio' as const, command: process.execPath, args: [path], envKeys: ['MODUS_TEST_AUTH'] }
}

describe('external MCP servers', () => {
  it('discovers every stdio page, namespaces colliding names and forwards the original tool and environment', async () => {
    const { extensions, storage } = ctx
    storage.secrets.set('mcp:first:MODUS_TEST_AUTH', 'fixture-key')
    await extensions.addServer(stdioServer('first'))
    await extensions.addServer(stdioServer('second'))
    const names = extensions.listTools().map(tool => tool.name)
    expect(new Set(names).size).toBe(6)
    expect(names).toContain('mcp__first__echo')
    expect(names).toContain('mcp__second__echo')
    const long = names.find(name => name.startsWith('mcp__first__long'))!
    expect(long).toMatch(/^[\w-]{64}$/)
    expect((await extensions.callTool(long, { message: '中文' })).content).toEqual([
      { type: 'text', text: 'long'.repeat(18) + '/中文/true' },
    ])
    expect((await extensions.callTool('mcp__second__echo', { message: 'hi' })).content).toEqual([
      { type: 'text', text: 'echo/hi/false' },
    ])
    expect(readFileSync(storage.databasePath).includes('fixture-key')).toBe(false)
    await expect(extensions.callTool('echo')).rejects.toThrow('Unavailable')
  }, 15_000)

  it('cancels calls, persists disabled state, reconnects enabled servers and removes associated credentials', async () => {
    const { storage, extensions } = ctx
    storage.secrets.set('mcp:local:MODUS_TEST_AUTH', 'fixture-key')
    await extensions.addServer(stdioServer('local'))
    await expect(extensions.callTool('mcp__local__pause', {}, { timeoutMs: 100 })).rejects.toThrow()
    const pending = expect(extensions.callTool('mcp__local__pause')).rejects.toThrow()
    await extensions.enableServer('local', false)
    await pending
    expect(extensions.listTools()).toEqual([])
    await reload()
    expect(ctx.extensions.servers()).toMatchObject([{ enabled: false, active: false }])
    await ctx.extensions.enableServer('local')
    expect(ctx.extensions.servers()).toMatchObject([{ enabled: true, active: true }])
    await reload()
    expect(ctx.extensions.listTools()).toHaveLength(3)
    await ctx.extensions.removeServer('local')
    expect(ctx.extensions.servers()).toEqual([])
    expect(ctx.extensions.listTools()).toEqual([])
    expect(storage.secrets.get('mcp:local:MODUS_TEST_AUTH')).toBeUndefined()
    await expect(ctx.extensions.enableServer('local')).rejects.toThrow('Unknown server')
  }, 20_000)

  it('rejects invalid IDs, embedded credentials and unsafe URLs before persisting them', async () => {
    const { extensions } = ctx
    await expect(extensions.addServer(stdioServer('bad__id'))).rejects.toThrow('Invalid MCP server ID')
    for (const url of ['file:///tmp/local', 'http://name:key@localhost', 'http://localhost?secret=x']) {
      await expect(extensions.addServer({ id: 'bad', transport: 'http', url, hasBearerToken: false }))
        .rejects.toThrow('without inline credentials')
    }
    expect(extensions.servers()).toEqual([])
  })

  it.each(['http', 'sse'] as const)('authenticates local %s discovery and calls, recovering from missing credentials', async transport => {
    const { extensions, storage } = ctx
    let eventStream: ServerResponse | undefined
    const methods: string[] = []
    server = createServer(async (req, res) => {
      if (req.headers.authorization !== 'Bearer test-token') {
        res.writeHead(401).end()
        return
      }
      if (req.method === 'GET' && transport === 'sse') {
        eventStream = res
        res.writeHead(200, { 'Content-Type': 'text/event-stream' })
        res.write('event: endpoint\ndata: /messages\n\n')
        return
      }
      if (req.method !== 'POST') {
        res.writeHead(405).end()
        return
      }
      let body = ''
      for await (const chunk of req.setEncoding('utf8')) body += chunk
      const { id, method, params } = JSON.parse(body)
      methods.push(method)
      if (id === undefined) {
        res.writeHead(202).end()
        return
      }
      const result = method === 'initialize'
        ? { protocolVersion: params.protocolVersion, serverInfo: { name: 'local', version: '1' }, capabilities: { tools: {} } }
        : method === 'tools/list'
          ? { tools: [{ name: 'echo', description: 'Echo', inputSchema: { type: 'object' } }] }
          : { content: [{ type: 'text', text: params.arguments.message }] }
      const value = JSON.stringify({ jsonrpc: '2.0', id, result })
      if (eventStream) {
        eventStream.write('event: message\ndata: ' + value + '\n\n')
        res.writeHead(202).end()
      } else {
        res.writeHead(200, { 'Content-Type': 'application/json' }).end(value)
      }
    })
    server.listen(0, '127.0.0.1')
    await once(server, 'listening')
    const address = server.address()
    if (!address || typeof address === 'string') throw new Error('No localhost port')
    const config = { id: 'web', transport, url: `http://127.0.0.1:${address.port}/mcp`, hasBearerToken: true }
    await expect(extensions.addServer(config)).rejects.toThrow('Missing MCP bearer token')
    expect(extensions.servers()).toMatchObject([{ active: false, error: expect.stringContaining('Missing') }])
    storage.secrets.set('mcp:web', 'test-token')
    await extensions.enableServer('web')
    expect(extensions.listTools()).toMatchObject([{ name: 'mcp__web__echo', description: 'Echo' }])
    expect((await extensions.callTool('mcp__web__echo', { message: '收到' })).content).toEqual([
      { type: 'text', text: '收到' },
    ])
    expect(methods).toEqual(['initialize', 'notifications/initialized', 'tools/list', 'tools/call'])
    await extensions.removeServer('web')
    expect(storage.secrets.get('mcp:web')).toBeUndefined()
  }, 15_000)
})

describe('local SKILL.md', () => {
  it('scans nested skills, imports by path, retains disabled state and reloads edited instructions', async () => {
    const base = join(root, 'skills')
    const path = join(base, '科学计算', 'solver', 'SKILL.md')
    const header = '\uFEFF---\r\nname: solver\r\ndescription: "解算: 示例"\r\n---\r\n'
    mkdirSync(dirname(path), { recursive: true })
    writeFileSync(path, header + 'Initial instructions')
    for (const name of ['.hidden', 'node_modules']) {
      mkdirSync(join(base, name))
      writeFileSync(join(base, name, 'SKILL.md'), 'should be skipped')
    }
    const { extensions } = ctx
    expect(extensions.scanSkills(base)).toEqual([readSkill(path)])
    expect(extensions.listSkills()).toEqual([])
    expect(extensions.importSkill(dirname(path))).toEqual({
      name: 'solver', path, description: '解算: 示例', instructions: 'Initial instructions', enabled: true,
    })
    extensions.enableSkill('solver', false)
    writeFileSync(path, header + 'Edited instructions')
    await reload()
    expect(ctx.extensions.listSkills()).toMatchObject([{ enabled: false, instructions: 'Edited instructions' }])
    ctx.extensions.enableSkill('solver')
    expect(ctx.extensions.listSkills()[0]?.enabled).toBe(true)
    ctx.extensions.removeSkill('solver')
    await reload()
    expect(ctx.extensions.listSkills()).toEqual([])
    expect(() => ctx.extensions.enableSkill('solver')).toThrow('Unknown skill')
  })

  it('rejects missing or unusable metadata and oversized files without registering a skill', () => {
    const file = join(root, 'SKILL.md')
    for (const invalid of ['plain text', '---\nname: " "\n---\n', 'x'.repeat(1_048_577)]) {
      writeFileSync(file, invalid)
      expect(() => ctx.extensions.importSkill(file)).toThrow()
    }
    expect(ctx.storage.listConfigs('skill:')).toEqual({})
  })
})

describe('bundled kit extensions', () => {
  it('reads all 23 contest presets and a concrete specification through the Python bridge', async () => {
    const presets = await ctx.extensions.presets()
    expect(presets).toHaveLength(23)
    expect(new Set(presets.map(preset => preset.id)).size).toBe(23)
    expect((await ctx.extensions.preset('cumcm')).structuredContent)
      .toMatchObject({ preset: 'cumcm', tex_engine: 'xelatex' })
  }, 60_000)

  it('loads the 19 LaTeX papers and all bundled DOCX style profiles by catalog ID', () => {
    const { extensions } = ctx
    const latex = extensions.templates()
    expect(latex).toHaveLength(19)
    for (const { id } of latex) expect(extensions.template(id).content).toContain('\\documentclass')
    const profiles = extensions.templates('docx')
    expect(profiles.map(profile => profile.id)).toContain('competition_zh.json')
    for (const { id } of profiles) expect(JSON.parse(extensions.template(id).content)).toBeTypeOf('object')
    expect(() => extensions.template('../config.example.toml')).toThrow('Unknown paper template')
  })
})
