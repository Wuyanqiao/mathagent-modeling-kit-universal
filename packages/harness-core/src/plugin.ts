import type { Context, Plugin } from 'cordis'
import type { ApprovalCard, ModusEvents } from '@modus/shared'
import type { cardEvents } from './agent/approvals'
import type { Storage, SecretStore } from './plugins/storage'
import type { PythonRuntime } from './plugins/python-runtime'
import type { MathAgentBridge } from './plugins/mathagent-bridge'
import type { LlmProviders } from './plugins/llm-providers'
import type { CliBridge } from './plugins/cli-bridge'
import type { Extensions } from './plugins/extensions'
import type { AgentRuntime } from './plugins/agent-runtime'
import type { Updater, UpdaterOptions } from './plugins/updater'

export interface HarnessOptions {
  dataDir?: string
  configPath?: string
  secretStore?: SecretStore
  kitDir?: string
  pythonPath?: string
  venvDir?: string
  nodePath?: string
  cliMcp?: { command: string; args: string[] }
  uvPath?: string
  updater?: UpdaterOptions
}

export interface HarnessServices {
  storage: Storage
  python: PythonRuntime
  bridge: MathAgentBridge
  providers: LlmProviders
  cli: CliBridge
  extensions: Extensions
  agent: AgentRuntime
  updater: Updater
}

export interface HarnessChannels extends ModusEvents {
  'bridge.stderr': { message: string }
  'cli.output': { runId: string; stream: 'stdout' | 'stderr'; delta: string }
  'plugin.changed': { id: string; active: boolean }
  'agent.compacted': { sessionId: string; removed: number }
  'agent.card': { kind: (typeof cardEvents)[ApprovalCard['kind']]; card: ApprovalCard }
}

export type HarnessEvent = {
  [K in keyof HarnessChannels]: { type: K; payload: HarnessChannels[K]; timestamp: string }
}[keyof HarnessChannels]

declare module 'cordis' {
  interface Context extends HarnessServices {
    options: HarnessOptions & { dataDir: string; configPath: string; kitDir: string }
    publish<K extends keyof HarnessChannels>(type: K, payload: HarnessChannels[K]): void
  }

  interface Events {
    'harness.event'(event: HarnessEvent): void
    dispose(): void | Promise<void>
  }
}

export type HarnessContext = Context

/** Cordis 4 uses fiber effects for cleanup. Bind each dispose listener to its owning fiber. */
export function installLifecycle(root: Context) {
  root.on('internal/listener', function (this: Context, name, listener) {
    if (name !== 'dispose') return
    let active = true
    this.fiber.effect(() => async () => {
      if (active) await listener()
      active = false
    })
    return () => {
      const wasActive = active
      active = false
      return wasActive
    }
  })
}

export interface HarnessPlugin {
  name: string
  service: string
  requires: string[]
  inject: string[]
  apply(ctx: Context): Promise<void>
}

/** A plain Cordis object plugin, also usable with ctx.plugin() outside the bootstrapper. */
export function definePlugin<K extends string, T extends (K extends keyof HarnessServices ? HarnessServices[K] : object)>(
  name: string, service: K, requires: string[], create: (ctx: Context) => T | Promise<T>,
): HarnessPlugin {
  return {
    name, service, requires, inject: ['options', 'publish', ...requires],
    async apply(ctx: Context) {
      const instance = await create(ctx)
      if ('dispose' in instance && typeof instance.dispose === 'function') {
        const dispose = instance.dispose.bind(instance)
        ctx.on('dispose', () => dispose())
      }
      ctx.provide(service, instance)
    },
  } satisfies Plugin & HarnessPlugin
}
