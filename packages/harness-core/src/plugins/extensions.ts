import { createHash } from 'node:crypto'
import { join, resolve } from 'node:path'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { parse } from 'yaml'
import { z } from 'zod'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import type { Transport } from '@modelcontextprotocol/sdk/shared/transport.js'
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js'
import { SSEClientTransport } from '@modelcontextprotocol/sdk/client/sse.js'
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import {
  MODUS_SEMVER, type ExtensionStatus, type ExternalMcpServer, type JsonObject, type McpToolDefinition, type McpToolResult,
} from '@modus/shared'
import { definePlugin, type HarnessContext } from '../plugin'

export type ServerConfig = ExternalMcpServer & { id: string; enabled?: boolean; timeoutMs?: number }
export type LocalSkill = {
  path: string; name: string; description: string; instructions: string; enabled: boolean
}

const frontmatter = z.object({ name: z.string().trim().min(1), description: z.string().default('') })

export function readSkill(path: string): LocalSkill {
  const file = resolve(statSync(path).isDirectory() ? join(path, 'SKILL.md') : path)
  if (statSync(file).size > 1_048_576) throw new Error('Skill exceeds 1 MiB')
  const text = readFileSync(file, 'utf8').replace(/^\uFEFF/, '')
  const match = /^---[ \t]*\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/.exec(text)
  if (!match) throw new Error('Missing SKILL.md frontmatter')
  const metadata = frontmatter.parse(parse(match[1]!, { maxAliasCount: 20 }))
  return { ...metadata, path: file, enabled: true, instructions: text.slice(match[0].length).trim() }
}

interface Connection {
  client: Client
  tools: Map<string, { original: string; definition: McpToolDefinition }>
  stop: AbortController
}

function toolName(id: string, original: string) {
  const prefix = 'mcp__' + id + '__'
  if (/^[\w-]+$/.test(original) && prefix.length + original.length <= 64) return prefix + original
  const suffix = createHash('sha256').update(original).digest('hex').slice(0, 12)
  return prefix + original.replace(/[^\w-]/g, '_').slice(0, 51 - prefix.length) + '_' + suffix
}

export class Extensions {
  private readonly connections = new Map<string, Connection>()
  private readonly errors = new Map<string, string>()
  private readonly skills = new Map<string, LocalSkill>()
  private readonly storage
  private closed = false

  private constructor(private readonly ctx: HarnessContext) {
    this.storage = ctx.storage
  }

  static async open(ctx: HarnessContext) {
    const service = new Extensions(ctx)
    for (const { path, enabled } of Object.values(service.storage.listConfigs<LocalSkill>('skill:'))) {
      try {
        const skill = readSkill(path)
        service.skills.set(skill.name, { ...skill, enabled })
      } catch (err) { service.errors.set(path, String(err)) }
    }
    await Promise.all(service.servers().filter(s => s.enabled).map(async s => {
      try { await service.connect(s) } catch (err) { service.errors.set(s.id, String(err)) }
    }))
    return service
  }

  private async transport(server: ServerConfig) {
    if (server.transport === 'stdio') {
      const env: Record<string, string> = {}
      for (const key of server.envKeys ?? []) {
        const value = await this.storage.readSecret('mcp:' + server.id + ':' + key)
        if (value !== undefined) env[key] = value
      }
      const transport = new StdioClientTransport({
        command: server.command, args: server.args, env, stderr: 'pipe',
      })
      transport.stderr?.on('data', () => {}) // Drain the pipe without persisting server secrets.
      return transport
    }
    const url = new URL(server.url)
    const token = server.hasBearerToken && await this.storage.readSecret('mcp:' + server.id)
    if (server.hasBearerToken && !token) throw new Error('Missing MCP bearer token')
    const requestInit = { headers: token ? { Authorization: 'Bearer ' + token } : {} }
    return server.transport === 'http'
      ? new StreamableHTTPClientTransport(url, { requestInit })
      : new SSEClientTransport(url, { requestInit })
  }

  private async connect(server: ServerConfig) {
    if (this.closed) throw new Error('Extensions disposed')
    const { id, timeoutMs = 15000 } = server
    const client = new Client({ name: 'modus', version: MODUS_SEMVER })
    const stop = new AbortController()
    const connection: Connection = { client, tools: new Map(), stop }
    this.connections.set(id, connection)
    const cleanup = () => {
      if (this.connections.get(id) === connection) this.connections.delete(id)
    }
    client.onclose = cleanup
    const timer = setTimeout(() => stop.abort(new Error('MCP discovery timed out')), timeoutMs)
    try {
      const opts = { signal: stop.signal, timeout: timeoutMs }
      const transport = await this.transport(server)
      stop.signal.throwIfAborted()
      const discover = async () => {
        // SDK's HTTP sessionId getter explicitly returns undefined until initialization.
        await client.connect(transport as Transport, opts)
        let cursor: string | undefined
        do {
          const page = await client.listTools(cursor ? { cursor } : {}, opts)
          for (const { name: original, description, inputSchema } of page.tools) {
            const name = toolName(id, original)
            if (connection.tools.has(name)) throw new Error('Duplicate tool ' + name)
            connection.tools.set(name, {
              original, definition: { name, description: description ?? original, inputSchema: inputSchema as JsonObject },
            })
          }
          cursor = page.nextCursor
        } while (cursor)
      }
      await Promise.race([discover(), new Promise<never>((_, reject) => {
        stop.signal.addEventListener('abort', () => reject(stop.signal.reason), { once: true })
      })])
      this.errors.delete(id)
    } catch (err) {
      cleanup()
      this.errors.set(id, String(err))
      await client.close()
      throw err
    } finally { clearTimeout(timer) }
  }

  servers() {
    return Object.values(this.storage.listConfigs<ServerConfig>('mcp:')).map(config => ({
      ...config, active: this.connections.has(config.id), error: this.errors.get(config.id),
    }))
  }

  list(): ExtensionStatus[] {
    const skills = this.listSkills().map<ExtensionStatus>(skill => ({
      builtin: false, enabled: skill.enabled, status: skill.enabled ? 'active' : 'inactive',
      manifest: {
        kind: 'skill', id: 'skill:' + skill.name, name: skill.name, description: skill.description,
        version: 'local', entry: skill.path,
      },
    }))
    const servers = this.servers().map<ExtensionStatus>(({ id, enabled, active, error, timeoutMs, ...server }) => ({
      builtin: false, enabled: !!enabled,
      status: !enabled ? 'inactive' : error ? 'error' : active ? 'active' : 'inactive',
      ...(error && { error }),
      manifest: {
        kind: 'mcp-server', id: 'mcp:' + id, name: id, version: 'local', server,
        entry: server.transport === 'stdio' ? server.command : server.url,
      },
    }))
    return [...skills, ...servers]
  }

  private changed() {
    this.ctx.publish('extensions.changed', this.list())
  }

  /** Store bearer tokens as mcp:<id>, and environment overrides as mcp:<id>:<key> in SecretStore. */
  async addServer(config: ServerConfig) {
    if (!/^[a-zA-Z0-9-]{1,32}$/.test(config.id)) throw new Error('Invalid MCP server ID')
    if (config.transport !== 'stdio') {
      const url = new URL(config.url)
      if (!/^https?:$/.test(url.protocol) || url.username || url.password || url.search) {
        throw new Error('Use an HTTP(S) URL without inline credentials or query parameters')
      }
    }
    await this.disconnect(config.id)
    const entry = { enabled: true, ...config }
    this.storage.saveConfig('mcp:' + config.id, entry)
    try {
      if (entry.enabled) await this.connect(entry)
      else this.errors.delete(config.id)
    } finally {
      this.changed()
    }
  }

  async enableServer(id: string, enabled = true) {
    const server = this.storage.getConfig<ServerConfig>('mcp:' + id)
    if (!server) throw new Error('Unknown server ' + id)
    await this.addServer({ ...server, enabled })
  }

  private async disconnect(id: string) {
    const connection = this.connections.get(id)
    if (!connection) return
    this.connections.delete(id)
    connection.stop.abort()
    await connection.client.close()
  }

  async removeServer(id: string) {
    await this.disconnect(id)
    const key = 'mcp:' + id
    const server = this.storage.getConfig<ServerConfig>(key)
    if (server?.transport === 'stdio') {
      for (const k of server.envKeys ?? []) await this.storage.changeSecret(key + ':' + k, { action: 'clear' })
    }
    await this.storage.changeSecret(key, { action: 'clear' })
    this.storage.deleteConfig(key)
    this.errors.delete(id)
    this.changed()
  }

  listTools(): McpToolDefinition[] {
    return [...this.connections.values()].flatMap(c => Array.from(c.tools.values(), item => item.definition))
  }

  async callTool(name: string, args: JsonObject = {}, options: { signal?: AbortSignal; timeoutMs?: number } = {}) {
    for (const { tools, client, stop } of this.connections.values()) {
      const item = tools.get(name)
      if (!item) continue
      const signal = options.signal ? AbortSignal.any([options.signal, stop.signal]) : stop.signal
      signal.throwIfAborted()
      const result = await client.callTool({ name: item.original, arguments: args }, undefined,
        { signal, timeout: options.timeoutMs ?? 120_000 })
      if (!Array.isArray(result.content)) throw new Error('Invalid MCP result')
      return result as McpToolResult
    }
    throw new Error('Unavailable MCP tool ' + name)
  }

  scanSkills(dir: string): LocalSkill[] {
    const queue = [resolve(dir)]
    const found: LocalSkill[] = []
    while (queue.length) {
      const path = queue.pop()!
      for (const entry of readdirSync(path, { withFileTypes: true })) {
        if (entry.isDirectory() && !entry.name.startsWith('.') && entry.name !== 'node_modules') {
          queue.push(join(path, entry.name))
        }
        if (entry.isFile() && entry.name === 'SKILL.md') found.push(readSkill(path))
      }
    }
    return found
  }

  importSkill(path: string, enabled = true) {
    const skill = { ...readSkill(path), enabled }
    this.storage.saveConfig('skill:' + skill.name, { path: skill.path, enabled })
    this.skills.set(skill.name, skill)
    this.changed()
    return skill
  }

  listSkills() { return [...this.skills.values()] }

  enableSkill(name: string, enabled = true) {
    const skill = this.skills.get(name)
    if (!skill) throw new Error('Unknown skill ' + name)
    this.storage.saveConfig('skill:' + name, { path: skill.path, enabled })
    this.skills.set(name, { ...skill, enabled })
    this.changed()
  }

  removeSkill(name: string) {
    this.skills.delete(name)
    this.storage.deleteConfig('skill:' + name)
    this.changed()
  }

  presets() { return this.ctx.bridge.presets() }
  preset(id: string) { return this.ctx.bridge.contestSpec({ preset: id }) }

  templates(format: 'latex' | 'docx' = 'latex') {
    const base = this.ctx.options.kitDir
    const root = join(base, 'templates/latex')
    if (format === 'docx') {
      const dir = join(base, 'vendor/tools/docx_style_profiles')
      return readdirSync(dir).filter(id => id.endsWith('.json')).map(id => ({ id, path: join(dir, id), format }))
    }
    return ['en', 'zh'].flatMap(lang => readdirSync(join(root, lang), { withFileTypes: true })
      .filter(d => d.isDirectory()).map(d => ({
        id: lang + '/' + d.name, path: join(root, lang, d.name, 'main.tex'), format,
      })))
  }

  template(id: string) {
    const item = [...this.templates(), ...this.templates('docx')].find(t => t.id === id)
    if (!item) throw new Error('Unknown paper template ' + id)
    return { ...item, content: readFileSync(item.path, 'utf8') }
  }

  async dispose() {
    this.closed = true
    await Promise.all([...this.connections.keys()].map(id => this.disconnect(id)))
    this.skills.clear()
  }
}

export const extensionsPlugin = definePlugin('plugin-extensions', 'extensions', ['storage', 'bridge'], Extensions.open)

