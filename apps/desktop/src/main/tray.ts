import { join } from 'node:path'
import { app, dialog, Menu, nativeImage, Notification, Tray, type BrowserWindow } from 'electron'
import type { HarnessEvent } from '@modus/harness-core'
import { t, type IpcHandlers, type Locale, type ModusEvents, type TranslationKey, type UpdaterState } from '@modus/shared'

type TrayHandlers = Pick<IpcHandlers, 'mcp.status' | 'mcp.configure' | 'updater.state' | 'updater.check' | 'updater.install'>
type Destination = ModusEvents['app.navigate']
type TrayWindow = Pick<BrowserWindow, 'isDestroyed' | 'isVisible' | 'isMinimized' | 'isFocused' | 'hide'>

function readyVersion(state: UpdaterState) {
  return state.status === 'ready' && state.verified ? state.manifest.version : undefined
}

export async function createTray(
  handlers: TrayHandlers, locale: Locale, current: () => TrayWindow | undefined, open: (target?: Destination) => void,
) {
  const [mcp, initial] = await Promise.all([handlers['mcp.status'](), handlers['updater.state']()])
  let http = mcp.http
  let update = initial
  let toggling = false
  let announced = false
  let disposed = false
  const mac = process.platform === 'darwin'
  const name = mac ? 'tray-icon-macTemplate.png' : 'tray-icon.png'
  const icon = nativeImage.createFromPath(join(app.getAppPath(), 'resources/branding', name))
  if (icon.isEmpty()) throw new Error('Missing MODUS tray icon')
  if (mac) icon.setTemplateImage(true)
  const tray = new Tray(icon)
  const label = (key: TranslationKey) => t(locale, key)
  const notifications = new Set<Notification>()

  function notify(body: string, target?: Destination) {
    const win = current()
    if (target && win && !win.isDestroyed() && win.isVisible() && !win.isMinimized() && win.isFocused()) return
    // OS notification failures must not interrupt task and update events destined for the renderer.
    let note: Notification | undefined
    const release = () => note && notifications.delete(note)
    try {
      if (!Notification.isSupported()) return
      note = new Notification({ title: 'MODUS', body, silent: !target })
      note.once('close', release)
      note.once('failed', release)
      note.once('click', () => {
        release()
        if (!disposed) open(target)
      })
      notifications.add(note)
      note.show()
    } catch (error) {
      release()
      console.warn('MODUS notification unavailable', error)
    }
  }

  function report(error: unknown) {
    if (!disposed) dialog.showErrorBox('MODUS', error instanceof Error ? error.message : String(error))
  }

  async function toggleMcp() {
    if (toggling) return
    toggling = true
    refresh()
    try {
      const { host, port, path, running } = http
      // Omit the credential argument so the hub keeps its existing bearer token.
      const status = await handlers['mcp.configure']({ host, port, path, enabled: !running })
      http = status.http
      if (http.error) report(http.error)
    } finally {
      toggling = false
      refresh()
    }
  }

  function refresh() {
    if (disposed) return
    const version = readyVersion(update)
    const busy = ['checking', 'downloading', 'verifying', 'installing'].includes(update.status)
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: label('tray.open'), click: () => open() },
      { label: '+ ' + label('tray.newTask'), click: () => open({ page: 'new-task' }) },
      { type: 'separator' },
      {
        label: http.running ? label('tray.mcpRunning') + ' (' + http.host + ':' + http.port + ')' : label('tray.mcpStopped'),
        enabled: !toggling, click: () => { void toggleMcp().catch(report) },
      },
      {
        label: version ? label('tray.installRestart').replace('{version}', version) : label('tray.checkUpdates'),
        enabled: !busy,
        click: () => {
          open({ page: 'updates' })
          if (version) void handlers['updater.install']().catch(report)
          else void handlers['updater.check']().catch(report)
        },
      },
      { type: 'separator' },
      { label: label('tray.quit'), click: () => app.quit() },
    ]))
  }

  try {
    tray.setToolTip('MODUS')
    // On macOS the primary click opens the menu itself.
    if (!mac) tray.on('click', () => open())
    refresh()
  } catch (error) {
    tray.destroy()
    throw error
  }

  return {
    hide(win: TrayWindow) {
      win.hide()
      if (!announced) {
        announced = true
        notify(label('tray.background'))
      }
    },
    onEvent(event: HarnessEvent) {
      if (disposed) return
      if (event.type === 'settings.changed' && locale !== event.payload.locale) {
        locale = event.payload.locale
        refresh()
      } else if (event.type === 'mcp.status') {
        const previous = http
        http = event.payload.http
        if (!toggling && (previous.running !== http.running || previous.port !== http.port)) refresh()
      } else if (event.type === 'updater.changed') {
        const previous = update
        update = event.payload
        const version = readyVersion(update)
        if (previous.status !== update.status || readyVersion(previous) !== version) {
          refresh()
          if (version) notify(label('tray.updateReady') + ' · ' + version, { page: 'updates' })
        }
      } else if (event.type === 'agent.session') {
        const { id, title, status } = event.payload
        const message = status === 'completed' ? 'tray.taskComplete'
          : status === 'awaiting-approval' ? 'tray.approval' : status === 'failed' ? 'tray.taskFailed' : undefined
        if (message) notify(label(message) + ' · ' + title, { page: 'session', sessionId: id })
      }
    },
    dispose() {
      if (disposed) return
      disposed = true
      try { for (const note of notifications) note.close() }
      finally {
        notifications.clear()
        tray.destroy()
      }
    },
  }
}
