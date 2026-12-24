// @vitest-environment node
import { EventEmitter } from 'node:events'
import type { NotificationConstructorOptions } from 'electron'
import { afterEach, expect, it, vi } from 'vitest'
import type { HarnessEvent } from '@modus/harness-core'
import type { McpHttpConfig, McpHubStatus, UpdaterState } from '@modus/shared'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  vi.doUnmock('electron')
})

type Item = { label?: string; enabled?: boolean; click(): void }

async function setup(platform = 'win32') {
  vi.resetModules()
  vi.stubGlobal('process', Object.create(process, { platform: { value: platform } }))
  const app = { getAppPath: () => 'Modus', quit: vi.fn() }
  const icon = { isEmpty: () => false, setTemplateImage: vi.fn() }
  const createFromPath = vi.fn(() => icon)
  const showErrorBox = vi.fn()
  const notes: Notification[] = []
  class Notification extends EventEmitter {
    static isSupported = vi.fn(() => true)
    constructor(readonly options: NotificationConstructorOptions) { super() }
    show() { notes.push(this) }
    close = vi.fn()
  }
  let tray!: Tray
  class Tray extends EventEmitter {
    constructor() { super(); tray = this }
    destroy = vi.fn()
    setToolTip = vi.fn()
    setContextMenu = vi.fn((items: Item[]) => { this.items = items })
    items: Item[] = []
  }
  vi.doMock('electron', () => ({
    app, Tray, Notification, Menu: { buildFromTemplate: (items: Item[]) => items },
    dialog: { showErrorBox }, nativeImage: { createFromPath },
  }))
  const win = {
    isDestroyed: () => false, isVisible: vi.fn(() => true), isMinimized: vi.fn(() => false),
    isFocused: vi.fn(() => true), hide: vi.fn(),
  }
  const open = vi.fn()
  const status: McpHubStatus = {
    stdioCommand: 'modus-mcp', activeClients: 0,
    http: { host: '127.0.0.1', port: 17420, path: '/mcp', enabled: false, running: false, hasBearerToken: true },
  }
  const configure = vi.fn(async (config: McpHttpConfig) => ({
    ...status, http: { ...status.http, ...config, running: config.enabled },
  }))
  const check = vi.fn(async (): Promise<UpdaterState> => ({ status: 'checking' }))
  const install = vi.fn(async () => {})
  const { createTray } = await import('../main/tray')
  const controller = await createTray({
    'mcp.status': async () => status, 'mcp.configure': configure,
    'updater.state': async () => ({ status: 'idle' }), 'updater.check': check, 'updater.install': install,
  }, 'zh-CN', () => win, open)
  const publish = (type: HarnessEvent['type'], payload: unknown) => controller.onEvent({ type, payload } as HarnessEvent)
  return {
    win, tray, controller, notes, open, publish, icon, createFromPath, app, configure, check, install, status,
    showErrorBox, supported: Notification.isSupported,
  }
}

it('uses the macOS template image, opens tasks and rebuilds menu labels when the locale changes', async () => {
  const { tray, open, icon, createFromPath, publish, app } = await setup('darwin')
  expect(createFromPath).toHaveBeenCalledWith(expect.stringMatching(/tray-icon-macTemplate\.png$/))
  expect(icon.setTemplateImage).toHaveBeenCalledWith(true)
  expect(tray.items.map(item => item.label)).toEqual([
    '打开 MODUS', '+ 新建模任务', undefined, '本地 MCP 服务：已停用', '检查更新', undefined, '彻底退出 MODUS',
  ])
  tray.items[0]!.click()
  expect(open).toHaveBeenCalledWith()
  tray.items[1]!.click()
  expect(open).toHaveBeenCalledWith({ page: 'new-task' })
  publish('settings.changed', { locale: 'en-US' })
  expect(tray.items[0]!.label).toBe('Open MODUS')
  expect(tray.items[6]!.label).toBe('Quit MODUS')
  tray.items[6]!.click()
  expect(app.quit).toHaveBeenCalledOnce()
})

it('toggles the current local MCP endpoint without changing the bearer token and reports failures', async () => {
  const { tray, configure, status, publish, showErrorBox } = await setup()
  tray.items[3]!.click()
  expect(tray.items[3]!.enabled).toBe(false)
  expect(configure).toHaveBeenCalledWith({ host: '127.0.0.1', port: 17420, path: '/mcp', enabled: true })
  await vi.waitFor(() => expect(tray.items[3]!.label).toBe('本地 MCP 服务：运行中 (127.0.0.1:17420)'))
  publish('mcp.status', { ...status, http: { ...status.http, port: 17421, enabled: true, running: true } })
  expect(tray.items[3]!.label).toContain('127.0.0.1:17421')
  tray.items[3]!.click()
  expect(configure).toHaveBeenLastCalledWith({ host: '127.0.0.1', port: 17421, path: '/mcp', enabled: false })
  await vi.waitFor(() => expect(tray.items[3]!.label).toContain('已停用'))
  configure.mockRejectedValueOnce(new Error('Port unavailable'))
  tray.items[3]!.click()
  await vi.waitFor(() => expect(showErrorBox).toHaveBeenCalledWith('MODUS', 'Port unavailable'))
  expect(tray.items[3]!.enabled).toBe(true)
})

it('enables installation only for a verified download and opens updates from its notification', async () => {
  const { tray, check, install, publish, notes, open, win } = await setup()
  tray.items[4]!.click()
  expect(check).toHaveBeenCalledOnce()
  expect(open).toHaveBeenCalledWith({ page: 'updates' })
  open.mockClear()
  win.isVisible.mockReturnValue(false)
  publish('updater.changed', { status: 'downloading' })
  const menus = tray.setContextMenu.mock.calls.length
  publish('updater.changed', { status: 'downloading', downloadedBytes: 42 })
  expect(tray.setContextMenu).toHaveBeenCalledTimes(menus)
  expect(tray.items[4]!.enabled).toBe(false)
  const ready = { status: 'ready', manifest: { version: 'v1.2.3' }, verified: true }
  publish('updater.changed', { ...ready, verified: false })
  expect(tray.items[4]!.label).toBe('检查更新')
  expect(notes).toHaveLength(0)
  publish('updater.changed', ready)
  publish('updater.changed', ready)
  expect(tray.items[4]!.label).toBe('安装更新 v1.2.3 并重启')
  expect(notes).toHaveLength(1)
  expect(notes[0]!.options.body).toContain('v1.2.3')
  notes[0]!.emit('click')
  expect(open).toHaveBeenCalledWith({ page: 'updates' })
  expect(install).not.toHaveBeenCalled()
  tray.items[4]!.click()
  expect(install).toHaveBeenCalledOnce()
  publish('updater.changed', { status: 'error' })
  expect(tray.items[4]!.label).toBe('检查更新')
})

it('restores from the Windows tray and shows the background hint only on the first close', async () => {
  const { win, tray, controller, notes, open, createFromPath, icon } = await setup()
  expect(createFromPath).toHaveBeenCalledWith(expect.stringMatching(/tray-icon\.png$/))
  expect(icon.setTemplateImage).not.toHaveBeenCalled()
  tray.emit('click')
  expect(open).toHaveBeenCalledOnce()
  controller.hide(win)
  controller.hide(win)
  expect(win.hide).toHaveBeenCalledTimes(2)
  expect(notes.map(note => note.options.body)).toEqual(['MODUS 已在状态栏后台运行'])
  expect(notes[0]!.options.silent).toBe(true)
  notes[0]!.emit('click')
  expect(open).toHaveBeenCalledTimes(2)
})

it('notifies only in the background, targets each session and closes outstanding notifications on quit', async () => {
  const { win, tray, controller, notes, publish, open, supported } = await setup()
  const session = { id: 'one', title: 'Study', status: 'awaiting-approval' }
  publish('agent.session', session)
  expect(notes).toHaveLength(0)
  win.isFocused.mockReturnValue(false)
  publish('agent.session', session)
  expect(notes[0]!.options.body).toContain('需要确认')
  notes[0]!.emit('click')
  expect(open).toHaveBeenCalledWith({ page: 'session', sessionId: 'one' })
  win.isFocused.mockReturnValue(true)
  win.isMinimized.mockReturnValue(true)
  publish('settings.changed', { locale: 'en-US' })
  publish('agent.session', { ...session, status: 'running' })
  publish('agent.session', { ...session, id: 'two', status: 'completed' })
  expect(notes[1]!.options.body).toContain('Modeling task completed')
  notes[1]!.emit('click')
  expect(open).toHaveBeenCalledWith({ page: 'session', sessionId: 'two' })
  publish('agent.session', { ...session, status: 'failed' })
  expect(notes[2]!.options.body).toMatch(/failed/i)
  supported.mockReturnValue(false)
  publish('agent.session', session)
  expect(notes).toHaveLength(3)
  controller.dispose()
  expect(notes[2]!.close).toHaveBeenCalledOnce()
  expect(tray.destroy).toHaveBeenCalledOnce()
  notes[2]!.emit('click')
  expect(open).toHaveBeenCalledTimes(2)
})

it('keeps the tray usable when native notifications are unavailable', async () => {
  const { win, tray, controller, supported, open } = await setup()
  const warning = vi.spyOn(console, 'warn').mockImplementation(() => {})
  supported.mockImplementation(() => { throw new Error('Notifications blocked') })
  controller.hide(win)
  expect(warning).toHaveBeenCalledOnce()
  tray.emit('click')
  expect(open).toHaveBeenCalledOnce()
})
