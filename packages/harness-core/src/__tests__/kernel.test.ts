import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { join, dirname, basename } from 'node:path'
import { tmpdir } from 'node:os'
import { mkdtempSync, rmSync } from 'node:fs'
import { Context, ModusHarness, definePlugin, type HarnessEvent } from '../index'

let folder: string
let harness: ModusHarness
beforeEach(async () => {
  folder = mkdtempSync(join(tmpdir(), 'modus-kernel-'))
  harness = await ModusHarness.create({ dataDir: folder, configPath: join(folder, 'config.toml') })
})

afterEach(async () => {
  await harness?.dispose()
  if (dirname(folder) === tmpdir() && basename(folder).startsWith('modus-kernel-')) {
    rmSync(folder, { recursive: true, force: true })
  }
})

describe('Cordis kernel', () => {
  it('boots all eight typed services without starting Python, and disposes idempotently', async () => {
    const ctx = harness.ctx
    expect(Context.is(ctx)).toBe(true)
    expect(ctx.registry.size).toBe(8)
    for (const plugin of harness.listPlugins()) {
      expect(plugin.active).toBe(true)
      expect(ctx.get(plugin.service)).toBeDefined()
    }
    expect(ctx.bridge.workerPid).toBeUndefined()
    const received: HarnessEvent[] = []
    const off = harness.onEvent(event => received.push(event))
    ctx.publish('runtime.progress', { message: 'test' })
    off()
    ctx.publish('runtime.progress', { message: 'ignored' })
    expect(received).toMatchObject([{ type: 'runtime.progress', payload: { message: 'test' } }])
    await harness.dispose()
    await harness.dispose()
    expect(ctx.get('storage')).toBeUndefined()
    expect(harness.listPlugins().every(p => !p.active)).toBe(true)
    await expect(harness.start()).rejects.toThrow(/disposed/)
  })

  it('suspends dependents during hot unload, restores in order and keeps explicit disables', async () => {
    const { ctx } = harness
    const first = ctx.storage
    first.saveConfig('setting', 33)
    await harness.disablePlugin('plugin-cli-bridge')
    await harness.disablePlugin('plugin-storage')
    expect(ctx.get('agent')).toBeUndefined()
    expect(ctx.get('python')).toBeUndefined()
    expect(ctx.get('bridge')).toBeUndefined()
    expect(ctx.get('providers')).toBeDefined()
    await harness.enablePlugin('plugin-storage')
    expect(ctx.storage).not.toBe(first)
    expect(ctx.storage.getConfig('setting')).toBe(33)
    expect(ctx.agent).toBeDefined()
    expect(ctx.get('cli')).toBeUndefined()
    await Promise.all([harness.enablePlugin('plugin-cli-bridge'), harness.enablePlugin('plugin-cli-bridge')])
    expect(harness.listPlugins().filter(p => p.active)).toHaveLength(8)
    await expect(harness.enablePlugin('unknown')).rejects.toThrow(/Unknown/)
  })

  it('tracks custom plugins and releases event listeners and asynchronous resources exactly once', async () => {
    const dispose = vi.fn(async () => { await Promise.resolve() })
    const listener = vi.fn()
    const plugin = definePlugin('custom', 'custom', ['storage'], ctx => {
      ctx.on('harness.event', listener)
      return { value: ctx.storage.listSessions().length, dispose }
    })
    await harness.enablePlugin(plugin)
    expect(harness.ctx.get('custom').value).toBe(0)
    await expect(harness.enablePlugin(plugin)).rejects.toThrow(/Duplicate/)
    await harness.disablePlugin('custom')
    expect(dispose).toHaveBeenCalledTimes(1)
    listener.mockClear()
    harness.ctx.publish('runtime.progress', { message: 'next' })
    expect(listener).not.toHaveBeenCalled()
    await harness.enablePlugin('custom')
    await harness.dispose()
    expect(dispose).toHaveBeenCalledTimes(2)
  })
})
