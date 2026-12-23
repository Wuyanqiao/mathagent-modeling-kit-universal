import type { InstallerAsset, ReleaseAsset, ReleaseManifest, UpdaterState } from '@modus/shared'
import { definePlugin } from '../plugin'
import { ReleaseClient } from '../updater/client'
import { downloadFile, verifyFile } from '../updater/files'
import { findRelease, type UpdaterOptions } from '../updater/releases'

export type { UpdaterOptions }

export type InstallAction =
  | { kind: 'launch-installer'; path: string }
  | { kind: 'open-dmg'; path: string; guidance: string }

export interface PortableDownload {
  asset: Extract<ReleaseAsset, { kind: 'portable' }>
  path: string
  verified: true
}

interface UpdaterContext {
  options: { updater?: UpdaterOptions; dataDir: string }
  publish(event: 'updater.changed', state: UpdaterState): void
}

function installer(manifest: ReleaseManifest, options: UpdaterOptions): InstallerAsset {
  const platform = options.platform ?? process.platform
  const arch = options.arch ?? process.arch
  const matches = manifest.assets.filter((asset): asset is InstallerAsset =>
    asset.platform === platform && asset.arch === arch && (asset.kind === 'nsis' || asset.kind === 'dmg'))
  if (matches.length !== 1) throw new Error(`Expected one installer for ${platform}-${arch}`)
  return matches[0]!
}

function message(error: unknown) {
  return error instanceof Error ? error.message : 'Update failed'
}

export class Updater {
  private options: UpdaterOptions
  private current: UpdaterState = { status: 'idle' }
  private active: { cancel: AbortController; task: Promise<unknown>; background: boolean } | undefined
  private disposed = false

  constructor(private readonly ctx: UpdaterContext) {
    this.options = { ...ctx.options.updater }
  }

  configure(options: UpdaterOptions) {
    this.prepareOperation()
    this.options = { ...options }
    this.set({ status: 'idle' })
  }

  state(): UpdaterState {
    return structuredClone(this.current)
  }

  private set(state: UpdaterState) {
    this.current = state
    this.ctx.publish('updater.changed', this.state())
    return this.state()
  }

  private prepareOperation() {
    if (this.disposed) throw new Error('Updater disposed')
    // A manual check or a new mirror takes precedence over silent startup discovery.
    if (this.active?.background) this.active.cancel.abort()
    else if (this.active) throw new Error('Update operation already in progress')
  }

  private async run<T>(operation: (signal: AbortSignal) => Promise<T>, background = false): Promise<T> {
    this.prepareOperation()
    const cancel = new AbortController()
    const task = Promise.resolve().then(() => operation(cancel.signal))
    this.active = { cancel, task, background }
    try {
      return await task
    } finally {
      if (this.active?.task === task) this.active = undefined
    }
  }

  private async online<T>(signal: AbortSignal, operation: (client: ReleaseClient) => Promise<T>) {
    signal.throwIfAborted()
    const client = new ReleaseClient(this.options, signal)
    try { return await operation(client) } finally { await client.close() }
  }

  check({ background = false } = {}): Promise<UpdaterState> {
    if (background && (this.disposed || this.active || this.current.status !== 'idle')) {
      return Promise.resolve(this.state())
    }
    return this.run(async signal => {
      if (!background) this.set({ status: 'checking' })
      try {
        const manifest = await this.online(signal, client => findRelease(client, this.options))
        signal.throwIfAborted()
        if (!manifest && background) return this.state()
        if (!manifest) return this.set({ status: 'up-to-date', checkedAt: new Date().toISOString() })
        return this.set({ status: 'available', manifest, asset: installer(manifest, this.options) })
      } catch (error) {
        if (background) return this.state()
        if (signal.aborted) return this.set({ status: 'idle' })
        return this.set({ status: 'error', phase: 'check', message: message(error) })
      }
    }, background)
  }

  download(): Promise<UpdaterState> {
    return this.run(async signal => {
      const available = this.current
      if (available.status !== 'available') throw new Error('Check for an available update before downloading')
      const { manifest, asset } = available
      let phase: 'download' | 'verify' = 'download'
      try {
        const path = await this.online(signal, client => downloadFile(
          client, this.ctx.options.dataDir, asset, signal,
          (downloadedBytes, totalBytes) => this.set({ status: 'downloading', manifest, asset, downloadedBytes, totalBytes }),
          () => {
            phase = 'verify'
            this.set({ status: 'verifying', manifest, asset })
          },
        ))
        signal.throwIfAborted()
        return this.set({ status: 'ready', manifest, asset, path, verified: true })
      } catch (error) {
        if (signal.aborted) return this.set(available)
        return this.set({ status: 'error', phase, message: message(error) })
      }
    })
  }

  /** A portable ZIP never enters the installer's ready/launch state. */
  downloadPortable(onProgress?: (downloadedBytes: number, totalBytes: number) => void): Promise<PortableDownload> {
    return this.run(signal => this.online(signal, async client => {
      if ((this.options.platform ?? process.platform) !== 'win32' || (this.options.arch ?? process.arch) !== 'x64') {
        throw new Error('Portable updates require Windows x64')
      }
      const manifest = 'manifest' in this.current ? this.current.manifest : await findRelease(client, this.options)
      const matches = manifest?.assets.filter(asset => asset.kind === 'portable')
      if (matches?.length !== 1) throw new Error('Expected one portable update')
      const asset = matches[0]!
      const path = await downloadFile(client, this.ctx.options.dataDir, asset, signal,
        (size, total) => onProgress?.(size, total), () => {})
      return { asset: structuredClone(asset), path, verified: true as const }
    }))
  }

  /** The Electron host executes this action only after the user's install request. */
  install(): Promise<InstallAction> {
    return this.run(async signal => {
      const ready = this.current
      if (ready.status !== 'ready') throw new Error('No verified installer is ready')
      try {
        await verifyFile(ready.path, ready.asset, signal)
        signal.throwIfAborted()
        this.set({ ...ready, status: 'installing' })
        if (ready.asset.kind === 'nsis') return { kind: 'launch-installer', path: ready.path }
        return {
          kind: 'open-dmg', path: ready.path,
          guidance: 'Drag Modus.app to Applications. For a trusted unsigned copy, run xattr -cr /Applications/Modus.app',
        }
      } catch (error) {
        if (!signal.aborted) this.set({ status: 'error', phase: 'install', message: message(error) })
        throw error
      }
    })
  }

  async abort() {
    const active = this.active
    if (!active) return
    active.cancel.abort()
    await active.task.catch(() => {})
  }

  async dispose() {
    this.disposed = true
    await this.abort()
  }
}

export const updaterPlugin = definePlugin('plugin-updater', 'updater', [], ctx => new Updater(ctx))
