// @vitest-environment node
import { EventEmitter } from 'node:events'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { HarnessOptions, SecretStore } from '@modus/harness-core'
import type { ModusEvents } from '@modus/shared'

let home: string
beforeEach(() => { home = mkdtempSync(join(tmpdir(), 'modus-boot-')) })

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.doUnmock('electron')
  vi.doUnmock('../index')
  vi.doUnmock('../main/handlers')
  vi.doUnmock('../main/tray')
  vi.doUnmock('../main/smoke')
  rmSync(home, { recursive: true, force: true })
})

// Exercise the production entrypoint with controllable OS bindings and no network.
async function boot(options: {
  legacy?: boolean; optOut?: boolean; packaged?: boolean; smoke?: boolean; trayError?: boolean
  platform?: 'win32' | 'darwin' | 'linux'
} = {}) {
  vi.resetModules()
  vi.stubEnv('MODUS_DATA_DIR', home)
  if (options.smoke || options.platform) vi.stubGlobal('process', Object.create(process, {
    argv: { value: options.smoke ? [...process.argv, '--smoke-test'] : process.argv },
    platform: { value: options.platform ?? process.platform },
  }))
  const exe = options.platform === 'darwin' ? join(home, 'Modus.app/Contents/MacOS/Modus') : join(home, 'Modus.exe')
  const app = Object.assign(new EventEmitter(), {
    whenReady: async () => {}, setName: vi.fn(), enableSandbox: vi.fn(), getAppPath: () => home,
    isPackaged: !!options.packaged, getPath: () => exe, setPath: vi.fn(), disableHardwareAcceleration: vi.fn(),
    setLoginItemSettings: vi.fn(), setAppUserModelId: vi.fn(), exit: vi.fn(), quit: vi.fn(),
  })
  app.quit.mockImplementation(() => app.emit('before-quit', { preventDefault: vi.fn() }))
  app.exit.mockImplementation(() => app.emit('quit'))
  const contents = Object.assign(new EventEmitter(), {
    mainFrame: { url: 'modus://app/index.html' }, setWindowOpenHandler: vi.fn(),
    getURL: () => 'modus://app/index.html', send: vi.fn(),
  })
  const destroyed = vi.fn(() => false)
  const windows: BrowserWindow[] = []
  class BrowserWindow extends EventEmitter {
    constructor() { super(); windows.push(this) }
    webContents = contents
    isDestroyed = destroyed
    isMinimized = vi.fn(() => false)
    restore = vi.fn()
    show = vi.fn()
    focus = vi.fn()
    async loadURL() {}
  }
  const probe = vi.fn(async () => true)
  const syncProbe = vi.fn(() => true)
  const encrypt = vi.fn(async (text: string) => Buffer.from(text).reverse())
  const decrypt = vi.fn(async (data: Buffer) => ({ result: data.reverse().toString() }))
  const syncEncrypt = vi.fn((text: string) => {
    if (!options.legacy) throw new Error('Unexpected synchronous encryption')
    return Buffer.from(text).reverse()
  })
  const syncDecrypt = vi.fn((data: Buffer) => {
    if (!options.legacy) throw new Error('Unexpected synchronous decryption')
    return data.reverse().toString()
  })
  const routes = new Map<string, (event: unknown) => Promise<unknown>>()
  vi.doMock('electron', () => ({
    app, BrowserWindow, nativeTheme: new EventEmitter(), clipboard: {}, shell: {}, dialog: {}, net: {},
    safeStorage: {
      isEncryptionAvailable: syncProbe, getSelectedStorageBackend: () => 'keychain',
      encryptString: syncEncrypt, decryptString: syncDecrypt,
      ...(!options.legacy && { isAsyncEncryptionAvailable: probe, encryptStringAsync: encrypt, decryptStringAsync: decrypt }),
    },
    ipcMain: { handle: routes.set.bind(routes) },
    protocol: { registerSchemesAsPrivileged: vi.fn(), handle: vi.fn() },
    session: { defaultSession: { setPermissionRequestHandler: vi.fn(), setPermissionCheckHandler: vi.fn() } },
    screen: { getPrimaryDisplay: () => ({ workAreaSize: { width: 1280, height: 800 } }) },
  }))
  const check = vi.fn()
  const doctor = vi.fn<() => Promise<unknown>>()
  const detectCli = vi.fn(async () => {})
  const dispose = vi.fn()
  const desktopDispose = vi.fn()
  const events = new EventEmitter()
  const prefs = { locale: 'zh-CN', launchAtLogin: false, closeToTray: true, updates: { autoCheck: !options.optOut } }
  const change = (patch: Partial<typeof prefs>) => {
    Object.assign(prefs, patch)
    events.emit('event', { type: 'settings.changed', payload: structuredClone(prefs) })
  }
  let secrets!: SecretStore
  let config!: HarnessOptions
  vi.doMock('../index', () => ({
    createDesktopHarness: async (input: HarnessOptions) => {
      config = input
      secrets = input.secretStore!
      return {
        ctx: {
          storage: { getConfig: () => prefs },
          python: { config: {} }, updater: { startAutoCheck: check, stopAutoCheck: vi.fn() },
        },
        onEvent: (listener: () => void) => events.on('event', listener), dispose,
      }
    },
  }))
  vi.doMock('../main/handlers', () => ({
    createDesktopHandlers: async () => ({ handlers: { 'runtime.doctor': doctor }, detectCli, dispose: desktopDispose }),
  }))
  const tray = { hide: vi.fn(), dispose: vi.fn(), onEvent: vi.fn() }
  const createTray = vi.fn(async (_handlers, _locale, _current, _open: (target?: ModusEvents['app.navigate']) => void) => tray)
  if (options.trayError) createTray.mockRejectedValueOnce(new Error('OS tray unavailable'))
  vi.doMock('../main/tray', () => ({ createTray }))
  vi.doMock('../main/smoke', () => ({ smokeTest: vi.fn() }))
  await import('../main/index')
  await vi.waitFor(() => expect(options.smoke ? app.exit : detectCli).toHaveBeenCalledOnce())
  const request = () => routes.get('modus:runtime.doctor')!({ sender: contents, senderFrame: contents.mainFrame })
  return {
    check, request, doctor, destroyed, probe, syncProbe, encrypt, decrypt, syncEncrypt, syncDecrypt, secrets, app, windows, contents,
    config, tray, createTray, change, dispose, desktopDispose,
  }
}

it('probes once with the async API and silently checks for updates on a normal start', async () => {
  const { secrets, probe, syncProbe, decrypt, check } = await boot()
  writeFileSync(join(home, 'modus.secrets'), Buffer.from(JSON.stringify([['id', 'stored']])).reverse())
  expect(await secrets.getAsync!('id')).toBe('stored')
  expect(await secrets.getAsync!('id')).toBe('stored')
  expect(decrypt).toHaveBeenCalledTimes(2)
  expect(probe).toHaveBeenCalledOnce()
  expect(syncProbe).not.toHaveBeenCalled()
  expect(check).toHaveBeenCalledOnce()
})

it('uses asynchronous safeStorage throughout concurrent saves, reads and deletion', async () => {
  const { secrets, encrypt, decrypt, syncEncrypt, syncDecrypt, probe, syncProbe } = await boot()
  await Promise.all([secrets.setAsync!('a', 'first'), secrets.setAsync!('b', 'second')])
  expect(await secrets.getAsync!('a')).toBe('first')
  await secrets.deleteAsync!('a')
  expect(await secrets.getAsync!('a')).toBeUndefined()
  expect(await secrets.getAsync!('b')).toBe('second')
  expect(encrypt).toHaveBeenCalledTimes(3)
  expect(decrypt).toHaveBeenCalled()
  expect(probe).toHaveBeenCalledOnce()
  expect(syncProbe).not.toHaveBeenCalled()
  expect(syncEncrypt).not.toHaveBeenCalled()
  expect(syncDecrypt).not.toHaveBeenCalled()
})

it('caches the legacy probe on older Electron and respects the saved opt-out', async () => {
  const { secrets, probe, syncProbe, check } = await boot({ legacy: true, optOut: true })
  await secrets.setAsync!('id', 'legacy')
  expect(await secrets.getAsync!('id')).toBe('legacy')
  expect(secrets.get('id')).toBe('legacy')
  await secrets.deleteAsync!('id')
  expect(await secrets.getAsync!('id')).toBeUndefined()
  expect(syncProbe).toHaveBeenCalledOnce()
  expect(probe).not.toHaveBeenCalled()
  expect(check).not.toHaveBeenCalled()
})

it('hides on close, restores a minimized window, and recreates a missing window before navigating', async () => {
  const { windows, contents, createTray, tray, app, change, desktopDispose, dispose } = await boot({ platform: 'win32' })
  const first = windows[0]!
  const preventDefault = vi.fn()
  first.emit('close', { preventDefault })
  expect(preventDefault).toHaveBeenCalledOnce()
  expect(tray.hide).toHaveBeenCalledWith(first)
  expect(app.quit).not.toHaveBeenCalled()
  first.isMinimized.mockReturnValue(true)
  app.emit('activate')
  await vi.waitFor(() => expect(first.focus).toHaveBeenCalledOnce())
  expect(first.restore).toHaveBeenCalledOnce()
  expect(first.show).toHaveBeenCalledOnce()
  expect(windows).toHaveLength(1)

  first.emit('closed')
  const open = createTray.mock.calls[0]![3]
  open({ page: 'session', sessionId: 'session-1' })
  await vi.waitFor(() => expect(contents.send).toHaveBeenCalledWith('modus:event:app.navigate', {
    page: 'session', sessionId: 'session-1',
  }))
  expect(windows[1]!.focus).toHaveBeenCalledOnce()
  change({ closeToTray: false, launchAtLogin: true })
  expect(app.setLoginItemSettings).not.toHaveBeenCalled()
  windows[1]!.emit('close', { preventDefault })
  expect(app.quit).toHaveBeenCalledOnce()
  app.quit()
  await vi.waitFor(() => expect(app.exit).toHaveBeenCalledWith(0))
  expect(tray.hide).toHaveBeenCalledOnce()
  expect(tray.dispose).toHaveBeenCalledOnce()
  expect(desktopDispose).toHaveBeenCalledOnce()
  expect(dispose).toHaveBeenCalledOnce()
})

it.each(['win32', 'darwin'] as const)('applies login changes only when needed in packaged %s', async platform => {
  const { app, change, config } = await boot({ packaged: true, platform })
  if (platform === 'win32') expect(app.setAppUserModelId).toHaveBeenCalledWith('io.github.wuyanqiao.modus')
  else expect(config.updater?.currentInstallDir).toBe(join(home, 'Modus.app'))
  change({ launchAtLogin: true })
  change({ locale: 'en-US' })
  change({ launchAtLogin: false })
  expect(app.setLoginItemSettings.mock.calls).toEqual([
    [{ openAtLogin: false }], [{ openAtLogin: true }], [{ openAtLogin: false }],
  ])
})

it('isolates packaged smoke runs from the real profile, tray, login and updater', async () => {
  const { app, createTray, config, check } = await boot({ packaged: true, platform: 'win32', smoke: true })
  const smokeHome = app.setPath.mock.calls[0]![1]
  expect(config.dataDir).toBe(join(smokeHome, '.modus'))
  expect(config.dataDir).not.toBe(home)
  expect(createTray).not.toHaveBeenCalled()
  expect(app.setLoginItemSettings).not.toHaveBeenCalled()
  expect(app.setAppUserModelId).not.toHaveBeenCalled()
  expect(check).not.toHaveBeenCalled()
})

it.each(['linux', 'darwin'] as const)('quits on close if the tray is unsupported or unavailable on %s', async platform => {
  const warning = vi.spyOn(console, 'warn').mockImplementation(() => {})
  const { app, windows, createTray } = await boot({ packaged: true, platform, trayError: true })
  if (platform === 'linux') {
    expect(createTray).not.toHaveBeenCalled()
    expect(app.setLoginItemSettings).not.toHaveBeenCalled()
  } else {
    expect(createTray).toHaveBeenCalledOnce()
    expect(warning).toHaveBeenCalledOnce()
  }
  windows[0]!.emit('close', { preventDefault: vi.fn() })
  await vi.waitFor(() => expect(app.exit).toHaveBeenCalledWith(0))
})

it.each(['quit', 'window destruction'])('absorbs only in-flight cancellation during %s', async phase => {
  const { app, request, doctor, destroyed } = await boot()
  const abort = new DOMException('This operation was aborted', 'AbortError')
  doctor.mockRejectedValueOnce(abort)
  await expect(request()).rejects.toBe(abort)

  let cancel!: (reason: Error) => void
  doctor.mockImplementationOnce(() => new Promise((_, reject) => { cancel = reject }))
  const pending = request()
  const failure = new Error('Diagnostic failed')
  doctor.mockRejectedValueOnce(failure)
  const failed = request()
  if (phase === 'quit') app.emit('before-quit', { preventDefault: vi.fn() })
  else destroyed.mockReturnValue(true)
  cancel(abort)
  await expect(pending).resolves.toBeUndefined()
  await expect(failed).rejects.toBe(failure)
  await expect(request()).resolves.toBeUndefined()
  expect(doctor).toHaveBeenCalledTimes(3)
})
