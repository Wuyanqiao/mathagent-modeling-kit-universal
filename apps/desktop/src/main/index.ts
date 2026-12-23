import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { homedir, tmpdir } from 'node:os'
import { extname, join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { app, BrowserWindow, dialog, ipcMain, nativeTheme, net, protocol, safeStorage, screen, session } from 'electron'
import { ElectronSecretStore, LocalSecretStore, type ModusHarness } from '@modus/harness-core'
import { locateMcpFiles } from '@modus/mcp-server'
import type { IpcChannel } from '@modus/shared'
import { createDesktopHarness } from '../index'
import { events } from '../preload/api'
import { createDesktopHandlers, desktopRun } from './handlers'
import { nativeHost } from './native'
import { settings } from './settings'
import { smokeTest } from './smoke'

const uri = 'modus://app/index.html'
const smoke = process.argv.includes('--smoke-test')
const smokeHome = smoke ? mkdtempSync(join(tmpdir(), 'modus-smoke-')) : undefined
if (smokeHome) {
  app.setPath('userData', smokeHome)
  app.setPath('sessionData', smokeHome)
  app.disableHardwareAcceleration()
}
app.setName('Modus')
app.enableSandbox()
protocol.registerSchemesAsPrivileged([{
  scheme: 'modus', privileges: { secure: true, standard: true, supportFetchAPI: true, corsEnabled: true },
}])

// A dedicated origin limits renderer reads to the built application. User files are
// available only through workspace.preview and isolated, sandboxed preview frames.
const csp = [
  "default-src 'none'", "script-src 'self'", "style-src 'self' 'unsafe-inline'",
  "font-src 'self' data:", "img-src 'self' data: blob:", "frame-src 'self' blob: data:",
  "object-src blob: data:", "connect-src 'self'", "base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'",
].join('; ')
const mime: Record<string, string> = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.png': 'image/png', '.svg': 'image/svg+xml', '.woff': 'font/woff', '.woff2': 'font/woff2', '.ttf': 'font/ttf',
}

function registerProtocol() {
  session.defaultSession.setPermissionRequestHandler((_wc, _permission, callback) => callback(false))
  session.defaultSession.setPermissionCheckHandler(() => false)
  protocol.handle('modus', async request => {
    const url = new URL(request.url)
    if (url.host !== 'app' || request.method !== 'GET' || !/^\/(?:index\.html|assets\/[\w-][\w.-]+)$/.test(url.pathname)) {
      return new Response(null, { status: 404 })
    }
    const path = join(import.meta.dirname, 'renderer', url.pathname.slice(1))
    if (!existsSync(path)) return new Response(null, { status: 404 })
    const response = await net.fetch(pathToFileURL(path).href)
    const headers = new Headers(response.headers)
    const type = mime[extname(path)]
    if (type) headers.set('Content-Type', type)
    headers.set('Content-Security-Policy', csp)
    headers.set('X-Content-Type-Options', 'nosniff')
    return new Response(response.body, { headers })
  })
}

let window: BrowserWindow | undefined
let harness: ModusHarness | undefined
let desktop: Awaited<ReturnType<typeof createDesktopHandlers>> | undefined
let closing = false
let exitCode = 0

function getWindow() {
  if (!window || window.isDestroyed()) throw new Error('No active Modus window')
  return window
}

function registerIpc(kernel: ModusHarness, api: NonNullable<typeof desktop>) {
  for (const key of Object.keys(api.handlers) as IpcChannel[]) {
    const handler = api.handlers[key] as (...args: unknown[]) => Promise<unknown>
    ipcMain.handle('modus:' + key, async (event, ...args) => {
      const owner = window
      if (closing || !owner || owner.isDestroyed()) return
      const sender = owner.webContents
      if (event.sender !== sender || event.senderFrame !== sender.mainFrame || event.senderFrame.url !== uri) {
        throw new Error('Untrusted IPC sender')
      }
      try {
        return await handler(...args)
      } catch (error) {
        // Disposal cancels outstanding work. A replacement window cannot receive this reply.
        if ((closing || owner.isDestroyed()) && (error as Error | null)?.name === 'AbortError') return
        throw error
      }
    })
  }

  kernel.onEvent(event => {
    const { type } = event
    if (!Object.hasOwn(events, type) || !window || window.isDestroyed() || closing) return
    const target = window.webContents
    if (target.getURL() !== uri) return
    const payload = type === 'extensions.changed' ? api.extensionList()
      : type === 'runs.changed' ? desktopRun(event.payload) : event.payload
    target.send('modus:event:' + type, payload)
  })
}

async function openWindow() {
  const { width, height } = screen.getPrimaryDisplay().workAreaSize
  const mac = process.platform === 'darwin'
  const win = new BrowserWindow({
    title: 'MODUS · Math Modeling Harness', show: false, autoHideMenuBar: true,
    width: Math.min(1400, width), height: Math.min(960, height),
    minWidth: Math.min(960, width), minHeight: Math.min(640, height),
    backgroundColor: nativeTheme.shouldUseDarkColors ? '#10182a' : '#f7f9fe',
    icon: join(app.getAppPath(), 'resources/branding/app-icon.png'),
    frame: process.platform !== 'win32',
    ...(mac && { titleBarStyle: 'hiddenInset', trafficLightPosition: { x: 18, y: 17 } }),
    webPreferences: {
      preload: join(import.meta.dirname, 'preload.cjs'), sandbox: true, contextIsolation: true,
      nodeIntegration: false, webSecurity: true, webviewTag: false, devTools: !app.isPackaged,
      backgroundThrottling: !smoke,
    },
  })
  window = win
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('will-navigate', event => event.preventDefault())
  win.webContents.on('will-attach-webview', event => event.preventDefault())
  const changed = () => { if (!closing && !win.isDestroyed()) desktop?.appChanged() }
  win.on('maximize', changed)
  win.on('unmaximize', changed)
  nativeTheme.on('updated', changed)
  win.once('closed', () => {
    nativeTheme.removeListener('updated', changed)
    window = undefined
  })
  if (smoke) {
    await smokeTest(win, uri, process.env.MODUS_SCREENSHOTS)
    app.quit()
  } else {
    win.once('ready-to-show', () => win.show())
    await win.loadURL(uri)
    void desktop?.detectCli().catch(() => {})
  }
}

async function start() {
  registerProtocol()
  const { kitRoot, launcherPath } = locateMcpFiles(app.isPackaged ? process.resourcesPath : resolve(import.meta.dirname, '../../../packages'))
  const dataDir = resolve(process.env.MODUS_DATA_DIR ?? join(smokeHome ?? homedir(), '.modus'))
  const encryptionAvailable = typeof safeStorage.isAsyncEncryptionAvailable === 'function'
    ? await safeStorage.isAsyncEncryptionAvailable()
    : safeStorage.isEncryptionAvailable()
  const system = encryptionAvailable &&
    (process.platform !== 'linux' || safeStorage.getSelectedStorageBackend() !== 'basic_text')
  const secretStore = system ? new ElectronSecretStore(dataDir, {
    isEncryptionAvailable: () => encryptionAvailable,
    encryptString: text => safeStorage.encryptString(text),
    decryptString: bytes => safeStorage.decryptString(bytes),
    ...(typeof safeStorage.decryptStringAsync === 'function' && {
      decryptStringAsync: (bytes: Buffer) => safeStorage.decryptStringAsync(bytes),
    }),
    ...(process.platform === 'linux' && { getSelectedStorageBackend: () => safeStorage.getSelectedStorageBackend() }),
  }) : new LocalSecretStore(dataDir)
  const kernel = harness = await createDesktopHarness({
    dataDir, secretStore, kitDir: process.env.MODUS_KIT_ROOT ?? kitRoot, nodePath: process.execPath,
    mcp: { launcherPath, ...(smokeHome && { homeDir: smokeHome }) },
  })
  const host = nativeHost(getWindow, system ? 'system' : 'local', () => settings(kernel.ctx).locale === 'zh-CN')
  desktop = await createDesktopHandlers(kernel, host)
  registerIpc(kernel, desktop)
  await openWindow()
  // Only the application entrypoint initiates network discovery. Handler tests stay offline.
  if (!smoke && !closing && settings(kernel.ctx).updates.autoCheck) {
    void kernel.ctx.updater.check({ background: true })
  }
}

function failed(error: unknown) {
  console.error(error)
  exitCode = 1
  if (!smoke) dialog.showErrorBox('MODUS', String(error))
  app.quit()
}

app.on('activate', () => {
  if (!window && desktop && !closing && !smoke) void openWindow().catch(failed)
})
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin' || smoke) app.quit()
})
app.on('before-quit', event => {
  event.preventDefault()
  if (closing) return
  closing = true
  const dispose = async () => {
    try { await desktop?.dispose() } finally { await harness?.dispose() }
  }
  void dispose().catch(error => { console.error(error); exitCode = 1 }).finally(() => app.exit(exitCode))
})
app.on('quit', () => {
  if (smokeHome) {
    try { rmSync(smokeHome, { recursive: true, force: true, maxRetries: 2 }) } catch { /* Chromium may retain a cache handle. */ }
  }
})

void app.whenReady().then(start).catch(failed)
