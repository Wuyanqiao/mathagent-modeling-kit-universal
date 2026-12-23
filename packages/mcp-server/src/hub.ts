import { homedir } from 'node:os'
import { join, resolve } from 'node:path'
import { definePlugin, type HarnessContext } from '@modus/harness-core'
import {
  MCP_HTTP_HOST, MCP_HTTP_PATH, MCP_HTTP_PORT, type ConfigFormat, type ConnectorAction, type ExternalAgent,
  type McpHttpConfig, type McpHubStatus, type ModusApi, type SecretChange,
} from '@modus/shared'
import { AgentConnectors } from './connectors'
import { McpEventWatcher } from './events'
import { startMcpHttpServer } from './http'
import { locateMcpFiles } from './paths'
import { createMcpSession } from './session'
import { mcpSnippet } from './snippets'

declare module '@modus/harness-core' {
  interface HarnessServices { mcpHub: McpHub }
}

export interface McpHubOptions {
  homeDir?: string
  launcherPath?: string
  kitRoot?: string
}

const defaults: McpHttpConfig = { host: MCP_HTTP_HOST, path: MCP_HTTP_PATH, port: MCP_HTTP_PORT, enabled: false }
const configKey = 'mcpHub:http'
const tokenKey = 'mcpHub:bearer'
type Saved = McpHttpConfig & { requiresAuth?: boolean }

function validate({ enabled, host, port, path }: McpHttpConfig): McpHttpConfig {
  if (host !== MCP_HTTP_HOST || path !== MCP_HTTP_PATH) throw new Error('MCP HTTP requires 127.0.0.1 and /mcp')
  if (typeof enabled !== 'boolean' || !Number.isInteger(port) || port < 0 || port > 65535) {
    throw new Error('Invalid MCP HTTP settings')
  }
  return { enabled, host, port, path }
}

type McpApi = ModusApi['mcp']

export class McpHub implements McpApi {
  private readonly watcher: McpEventWatcher
  private readonly agents: AgentConnectors
  private readonly launcherPath: string
  private readonly args: string[] = []
  private config = defaults
  private requiresAuth = false
  private hasToken = false
  private error: string | undefined
  private endpoint: Awaited<ReturnType<typeof startMcpHttpServer>> | undefined
  private queue = Promise.resolve()
  private closed = false

  private constructor(private readonly ctx: HarnessContext, options: McpHubOptions) {
    this.watcher = new McpEventWatcher(ctx)
    const local = locateMcpFiles()
    const homeDir = resolve(options.homeDir ?? homedir())
    const { dataDir, pythonPath, configPath, kitDir } = ctx.options
    const kitRoot = resolve(options.kitRoot ?? kitDir)
    this.launcherPath = resolve(options.launcherPath ?? local.launcherPath)
    if (kitRoot !== local.kitRoot) this.args.push('--kit-root', kitRoot)
    if (dataDir !== join(homeDir, '.modus')) this.args.push('--data-dir', dataDir)
    if (configPath !== join(homeDir, '.mathagent', 'config.toml')) this.args.push('--config-path', configPath)
    if (pythonPath) this.args.push('--python', pythonPath)
    this.agents = new AgentConnectors({ homeDir, kitRoot, launcherPath: this.launcherPath, launcherArgs: this.args })
  }

  static async open(ctx: HarnessContext, options: McpHubOptions = {}) {
    const hub = new McpHub(ctx, options)
    const saved: Saved = ctx.storage.getConfig<Saved>(configKey) ?? defaults
    try {
      await hub.watcher.start()
      hub.config = validate(saved)
      hub.requiresAuth = !!saved.requiresAuth
      await hub.listen()
      return hub
    } catch (error) {
      await hub.dispose()
      throw error
    }
  }

  private snapshot(): McpHubStatus {
    return {
      stdioCommand: this.launcherPath,
      http: {
        ...this.config, port: this.endpoint?.port ?? this.config.port, running: !!this.endpoint,
        hasBearerToken: this.hasToken, ...(this.error && { error: this.error }),
      },
      activeClients: this.endpoint?.activeClients ?? 0,
    }
  }

  private publish() {
    if (!this.closed) this.ctx.publish('mcp.status', this.snapshot())
  }

  private async listen() {
    this.error = undefined
    this.hasToken = false
    try {
      const token = await this.ctx.storage.readSecret(tokenKey)
      if (this.requiresAuth && !token) throw new Error('Missing credential')
      this.hasToken = !!token
      this.requiresAuth = this.hasToken
      if (this.config.enabled) {
        this.endpoint = await startMcpHttpServer({
          host: this.config.host, port: this.config.port, ...(token && { token }),
          createSession: transport => createMcpSession(this.ctx, transport),
          onClientsChanged: () => this.publish(),
        })
      }
    } catch (error) {
      // A missing or locked secret must never downgrade the endpoint to unauthenticated access.
      this.error = (error as NodeJS.ErrnoException).code === 'EADDRINUSE'
        ? 'MCP HTTP port is in use' : 'MCP HTTP unavailable. Check the local port and credential store.'
    }
    this.publish()
  }

  async status() {
    await this.queue
    return this.snapshot()
  }

  stdio() {
    return { command: this.launcherPath, args: [...this.args] }
  }

  configure(config: McpHttpConfig, change?: SecretChange) {
    const task = this.queue.then(async () => {
      if (this.closed) throw new Error('MCP hub disposed')
      const next = validate(config)
      if (change && change.action !== 'set' && change.action !== 'clear') throw new Error('Invalid credential action')
      if (change?.action === 'set' && (typeof change.value !== 'string' || !/^[A-Za-z0-9._~+\/-]+=*$/.test(change.value))) {
        throw new Error('Invalid bearer token')
      }
      const { storage } = this.ctx
      const requiresAuth = change ? change.action === 'set' : this.requiresAuth
      await this.endpoint?.dispose()
      this.endpoint = undefined
      if (change?.action === 'set') storage.secrets.set(tokenKey, change.value)
      if (change?.action === 'clear') storage.secrets.delete(tokenKey)
      storage.saveConfig(configKey, { ...next, requiresAuth })
      this.config = next
      this.requiresAuth = requiresAuth
      await this.listen()
      return this.snapshot()
    })
    this.queue = task.then(() => {}, () => {})
    return task
  }

  connectors() { return this.agents.connectors() }

  connect(agent: ExternalAgent, action: ConnectorAction) {
    return this.agents.connect(agent, action)
  }

  async snippet(format: ConfigFormat, transport: 'stdio' | 'http') {
    return mcpSnippet(format, transport, await this.status(), this.args)
  }

  async dispose() {
    this.closed = true
    await this.queue
    try {
      await this.endpoint?.dispose()
      this.endpoint = undefined
    } finally {
      await this.watcher.dispose()
    }
  }
}

export function createMcpHubPlugin(options: McpHubOptions = {}) {
  return definePlugin('plugin-mcp-hub', 'mcpHub', ['storage', 'python'], ctx => McpHub.open(ctx, options))
}

export const mcpHubPlugin = createMcpHubPlugin()
