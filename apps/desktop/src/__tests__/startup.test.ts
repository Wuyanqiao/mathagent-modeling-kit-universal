// @vitest-environment node
import { EventEmitter } from 'node:events'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { SecretStore } from '@modus/harness-core'

let home: string
beforeEach(() => { home = mkdtempSync(join(tmpdir(), 'modus-boot-')) })

afterEach(() => {
  vi.unstubAllEnvs()
  vi.doUnmock('electron')
  vi.doUnmock('../index')
  vi.doUnmock('../main/handlers')
  rmSync(home, { recursive: true, force: true })
})

// Exercise the production entrypoint with controllable OS bindings and no network.
async function boot(options: { legacy?: boolean; optOut?: boolean } = {}) {
  vi.resetModules()
  vi.stubEnv('MODUS_DATA_DIR', home)
  const app = Object.assign(new EventEmitter(), {
    whenReady: async () => {}, setName: vi.fn(), enableSandbox: vi.fn(), getAppPath: () => home,
    exit: vi.fn(), quit: vi.fn(),
  })
  const contents = Object.assign(new EventEmitter(), {
    mainFrame: { url: 'modus://app/index.html' }, setWindowOpenHandler: vi.fn(),
  })
  const destroyed = vi.fn(() => false)
  class BrowserWindow extends EventEmitter {
    webContents = contents
    isDestroyed = destroyed
    async loadURL() {}
  }
  const probe = vi.fn(async () => true)
  const syncProbe = vi.fn(() => true)
  const decrypt = vi.fn(async () => ({ result: JSON.stringify([['id', 'stored']]) }))
  const routes = new Map<string, (event: unknown) => Promise<unknown>>()
  vi.doMock('electron', () => ({
    app, BrowserWindow, nativeTheme: new EventEmitter(), clipboard: {}, shell: {}, dialog: {}, net: {},
    safeStorage: {
      isEncryptionAvailable: syncProbe, getSelectedStorageBackend: () => 'keychain',
      decryptString: () => JSON.stringify([['id', 'legacy']]),
      ...(!options.legacy && { isAsyncEncryptionAvailable: probe, decryptStringAsync: decrypt }),
    },
    ipcMain: { handle: routes.set.bind(routes) },
    protocol: { registerSchemesAsPrivileged: vi.fn(), handle: vi.fn() },
    session: { defaultSession: { setPermissionRequestHandler: vi.fn(), setPermissionCheckHandler: vi.fn() } },
    screen: { getPrimaryDisplay: () => ({ workAreaSize: { width: 1280, height: 800 } }) },
  }))
  const check = vi.fn(async () => ({ status: 'idle' }))
  const doctor = vi.fn<() => Promise<unknown>>()
  const detectCli = vi.fn(async () => {})
  let secrets!: SecretStore
  vi.doMock('../index', () => ({
    createDesktopHarness: async ({ secretStore }: { secretStore: SecretStore }) => {
      secrets = secretStore
      return {
        ctx: {
          storage: { getConfig: () => options.optOut ? { updates: { autoCheck: false } } : undefined },
          python: { config: {} }, updater: { check },
        },
        onEvent: vi.fn(), dispose: vi.fn(),
      }
    },
  }))
  vi.doMock('../main/handlers', () => ({
    createDesktopHandlers: async () => ({ handlers: { 'runtime.doctor': doctor }, detectCli, dispose: vi.fn() }),
  }))
  await import('../main/index')
  await vi.waitFor(() => expect(detectCli).toHaveBeenCalledOnce())
  const request = () => routes.get('modus:runtime.doctor')!({ sender: contents, senderFrame: contents.mainFrame })
  return { check, request, doctor, destroyed, probe, syncProbe, decrypt, secrets, app }
}

it('probes once with the async API and silently checks for updates on a normal start', async () => {
  const { secrets, probe, syncProbe, decrypt, check } = await boot()
  writeFileSync(join(home, 'modus.secrets'), 'encrypted fixture')
  expect(await secrets.getAsync!('id')).toBe('stored')
  expect(await secrets.getAsync!('id')).toBe('stored')
  expect(decrypt).toHaveBeenCalledTimes(2)
  expect(probe).toHaveBeenCalledOnce()
  expect(syncProbe).not.toHaveBeenCalled()
  expect(check).toHaveBeenCalledExactlyOnceWith({ background: true })
})

it('caches the legacy probe on older Electron and respects the saved opt-out', async () => {
  const { secrets, probe, syncProbe, check } = await boot({ legacy: true, optOut: true })
  writeFileSync(join(home, 'modus.secrets'), 'encrypted fixture')
  expect(await secrets.getAsync!('id')).toBe('legacy')
  expect(secrets.get('id')).toBe('legacy')
  expect(syncProbe).toHaveBeenCalledOnce()
  expect(probe).not.toHaveBeenCalled()
  expect(check).not.toHaveBeenCalled()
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
