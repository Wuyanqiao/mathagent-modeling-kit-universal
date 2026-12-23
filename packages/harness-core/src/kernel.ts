import { Context, type Fiber } from 'cordis'
import { homedir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  installLifecycle, type HarnessEvent, type HarnessOptions, type HarnessPlugin,
} from './plugin'
import { storagePlugin } from './plugins/storage'
import { pythonRuntimePlugin } from './plugins/python-runtime'
import { mathagentBridgePlugin } from './plugins/mathagent-bridge'
import { llmProvidersPlugin } from './plugins/llm-providers'
import { cliBridgePlugin } from './plugins/cli-bridge'
import { extensionsPlugin } from './plugins/extensions'
import { agentRuntimePlugin } from './plugins/agent-runtime'
import { updaterPlugin } from './plugins/updater'

export const corePlugins = [
  storagePlugin, pythonRuntimePlugin, mathagentBridgePlugin, llmProvidersPlugin, cliBridgePlugin,
  extensionsPlugin, agentRuntimePlugin, updaterPlugin,
] as const

export function createHarnessContext(options: HarnessOptions = {}) {
  const ctx = new Context()
  installLifecycle(ctx)
  ctx.provide('options', {
    ...options,
    dataDir: resolve(options.dataDir ?? join(homedir(), '.modus')),
    kitDir: resolve(options.kitDir ?? fileURLToPath(new URL('../../mathagent-kit/', import.meta.url))),
    configPath: resolve(options.configPath ?? join(homedir(), '.mathagent', 'config.toml')),
  })
  const publish: Context['publish'] = (type, payload) => {
    ctx.emit('harness.event', { type, payload: structuredClone(payload), timestamp: new Date().toISOString() } as HarnessEvent)
  }
  ctx.provide('publish', publish)
  return ctx
}

export class ModusHarness {
  readonly ctx: Context
  private readonly plugins = new Map<string, HarnessPlugin>()
  private readonly active = new Map<string, Fiber>()
  private readonly disabled = new Set<string>()
  private queue = Promise.resolve()
  private closed = false

  constructor(options: HarnessOptions = {}) {
    this.ctx = createHarnessContext(options)
    for (const plugin of corePlugins) this.plugins.set(plugin.name, plugin)
  }

  static async create(options: HarnessOptions = {}) {
    const harness = new ModusHarness(options)
    try {
      await harness.start()
      return harness
    } catch (error) {
      await harness.dispose()
      throw error
    }
  }

  onEvent(listener: (event: HarnessEvent) => void) {
    return this.ctx.on('harness.event', listener)
  }

  listPlugins() {
    return Array.from(this.plugins, ([id, plugin]) => ({
      id, service: plugin.service, requires: [...plugin.requires],
      enabled: !this.disabled.has(id), active: this.active.has(id),
    }))
  }

  private enqueue(fn: () => Promise<void>) {
    const result = this.queue.then(fn)
    this.queue = result.catch(() => {})
    return result
  }

  // Stop consumers first so pending operations can finish using their providers.
  private async stop(id: string) {
    const fiber = this.active.get(id)
    if (!fiber) return
    await fiber.dispose()
    this.active.delete(id)
    this.ctx.publish('plugin.changed', { id, active: false })
  }

  private async reconcile() {
    if (this.closed) throw new Error('Harness disposed')
    const ready = new Set<string>()
    const ordered: HarnessPlugin[] = []
    const pending = [...this.plugins.values()].filter(p => !this.disabled.has(p.name))
    while (pending.length) {
      const index = pending.findIndex(p => p.requires.every(key => ready.has(key)))
      if (index < 0) break
      const plugin = pending.splice(index, 1)[0]!
      ready.add(plugin.service)
      ordered.push(plugin)
    }
    for (const id of [...this.active.keys()].reverse()) {
      if (!ready.has(this.plugins.get(id)!.service)) await this.stop(id)
    }
    for (const plugin of ordered) {
      if (this.active.has(plugin.name)) continue
      const fiber = this.ctx.plugin(plugin)
      try {
        this.active.set(plugin.name, await fiber)
      } catch (error) {
        await fiber.dispose()
        throw error
      }
      this.ctx.publish('plugin.changed', { id: plugin.name, active: true })
    }
  }

  start() { return this.enqueue(() => this.reconcile()) }

  enablePlugin(id: string | HarnessPlugin) {
    return this.enqueue(async () => {
      if (typeof id !== 'string') {
        const { service } = id
        if (this.plugins.has(id.name) || [...this.plugins.values()].some(p => p.service === service)) {
          throw new Error('Duplicate plugin or service')
        }
        this.plugins.set(id.name, id)
        id = id.name
      }
      if (!this.plugins.has(id)) throw new Error('Unknown plugin ' + id)
      this.disabled.delete(id)
      await this.reconcile()
    })
  }

  disablePlugin(id: string) {
    return this.enqueue(async () => {
      if (!this.plugins.has(id)) throw new Error('Unknown plugin ' + id)
      this.disabled.add(id)
      await this.reconcile()
    })
  }

  dispose() {
    return this.enqueue(async () => {
      if (this.closed) return
      this.closed = true
      try {
        for (const id of [...this.active.keys()].reverse()) await this.stop(id)
      } finally {
        await this.ctx.fiber.dispose()
        this.active.clear()
      }
    })
  }
}
