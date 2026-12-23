import { createHash } from 'node:crypto'
import { readFileSync, statSync } from 'node:fs'
import { dirname } from 'node:path'
import { pathToFileURL } from 'node:url'
import { WorkspaceInspector, type ModusHarness } from '@modus/harness-core'
import { MODUS_SEMVER, type ExtensionManifest, type ExtensionStatus, type IpcHandlers } from '@modus/shared'
import type { DesktopHost } from './host'

type LocalPlugin = { manifest: Extract<ExtensionManifest, { kind: 'cordis' }>; enabled: boolean; digest: string }
type Fiber = Awaited<ReturnType<ModusHarness['ctx']['plugin']>>
const digest = (path: string) => createHash('sha256').update(readFileSync(path)).digest('hex')

export class DesktopExtensions {
  private readonly active = new Map<string, Fiber>()
  private readonly failures = new Map<string, string>()

  constructor(private readonly harness: ModusHarness, private readonly host: DesktopHost) {}

  private plugins() {
    return Object.values(this.harness.ctx.storage.listConfigs<LocalPlugin>('cordis:'))
  }

  list(): ExtensionStatus[] {
    const core = this.harness.listPlugins().map<ExtensionStatus>(plugin => ({
      builtin: true, enabled: plugin.enabled, status: plugin.active ? 'active' : 'inactive',
      manifest: {
        id: plugin.id, kind: 'cordis', version: MODUS_SEMVER, name: plugin.id, entry: plugin.service,
        requires: plugin.requires, provides: [plugin.service],
      },
    }))
    const local = this.plugins().map<ExtensionStatus>(({ manifest, enabled }) => {
      const error = this.failures.get(manifest.id)
      return {
        builtin: false, enabled, manifest, ...(error && { error }),
        status: error ? 'error' : this.active.has(manifest.id) ? 'active' : 'inactive',
      }
    })
    return [...core, ...local, ...this.harness.ctx.extensions.list()]
  }

  private status(id: string) {
    const result = this.list().find(item => item.manifest.id === id)
    if (!result || result.builtin) throw new Error('Unknown local extension')
    return result
  }

  private async load(plugin: LocalPlugin) {
    const { id, entry } = plugin.manifest
    if (this.active.has(id)) return
    if (digest(entry) !== plugin.digest) throw new Error('Plugin entry changed. Re-import to review it.')
    const module = await import(/* @vite-ignore */ pathToFileURL(entry).href + '?digest=' + plugin.digest)
    const fiber = this.harness.ctx.plugin(module.default ?? module)
    try {
      this.active.set(id, await fiber)
      this.failures.delete(id)
    } catch (error) {
      await fiber.dispose()
      throw error
    }
  }

  private async unload(id: string) {
    await this.active.get(id)?.dispose()
    this.active.delete(id)
    this.failures.delete(id)
  }

  async restore() {
    for (const plugin of this.plugins()) {
      if (!plugin.enabled) continue
      try { await this.load(plugin) } catch (error) { this.failures.set(plugin.manifest.id, String(error)) }
    }
  }

  async dispose() {
    for (const id of [...this.active.keys()].reverse()) await this.unload(id)
  }

  handlers(): Pick<IpcHandlers,
    'extensions.list' | 'extensions.template' | 'extensions.templates' | 'extensions.install' |
    'extensions.importLocal' | 'extensions.enable' | 'extensions.uninstall'> {
    const { ctx } = this.harness
    const { storage, extensions } = ctx
    const changed = () => ctx.publish('extensions.changed', this.list())
    return {
      'extensions.list': async () => this.list(),
      'extensions.templates': async () => [...extensions.templates(), ...extensions.templates('docx')],
      'extensions.template': async id => extensions.template(id),
      'extensions.install': async (manifest, token) => {
        if (manifest.kind !== 'mcp-server') throw new Error('Use the local file picker for skills and Cordis plugins')
        const id = manifest.id.replace(/^mcp:/, '')
        if (!/^[a-zA-Z0-9-]{1,32}$/.test(id)) throw new Error('Invalid MCP server ID')
        const key = 'mcp:' + id
        if (storage.getConfig(key)) throw new Error('An MCP server with this ID already exists')
        const server = manifest.server
        if (server.transport === 'stdio') {
          await this.host.authorize('extension', [server.command, ...server.args].join(' '))
        } else {
          if (token?.action === 'set') storage.secrets.set(key, token.value)
          if (token?.action === 'clear') storage.secrets.delete(key)
        }
        const config = server.transport === 'stdio'
          ? { ...server, id } : { ...server, id, hasBearerToken: !!storage.secrets.get(key) }
        await extensions.addServer(config)
        return this.status(key)
      },
      'extensions.importLocal': async kind => {
        const path = await this.host.chooseExtension(kind)
        if (!path) return null
        if (kind === 'skill') return this.status('skill:' + extensions.importSkill(path).name)
        if (statSync(path).size > 1_048_576) throw new Error('Plugin manifest too large')
        const raw = JSON.parse(readFileSync(path, 'utf8').replace(/^\uFEFF/, ''))
        if (!/^[a-zA-Z0-9._-]{1,80}$/.test(raw.id ?? '') || !raw.name || !raw.version ||
            typeof raw.entry !== 'string' || !/\.[cm]?js$/.test(raw.entry)) {
          throw new Error('Expected a plugin manifest with id, name, version and JavaScript entry')
        }
        const id = 'cordis:' + raw.id
        const entry = new WorkspaceInspector(dirname(path)).path(raw.entry)
        const manifest: LocalPlugin['manifest'] = { ...raw, kind: 'cordis', entry, id }
        await this.host.authorize('extension', raw.name + '\n' + entry)
        const plugin = { enabled: true, manifest, digest: digest(entry) }
        await this.unload(id)
        await this.load(plugin)
        storage.saveConfig(id, plugin)
        changed()
        return this.status(id)
      },
      'extensions.enable': async (id, enabled) => {
        const { manifest } = this.status(id)
        if (manifest.kind === 'skill') extensions.enableSkill(id.slice(6), enabled)
        else if (manifest.kind === 'mcp-server') await extensions.enableServer(id.slice(4), enabled)
        else {
          const plugin = storage.getConfig<LocalPlugin>(id)!
          if (enabled) await this.load(plugin)
          else await this.unload(id)
          storage.saveConfig(id, { ...plugin, enabled })
          changed()
        }
        return this.status(id)
      },
      'extensions.uninstall': async id => {
        const { manifest } = this.status(id)
        if (manifest.kind === 'skill') extensions.removeSkill(id.slice(6))
        else if (manifest.kind === 'mcp-server') await extensions.removeServer(id.slice(4))
        else {
          await this.unload(id)
          storage.deleteConfig(id)
          changed()
        }
      },
    }
  }
}
