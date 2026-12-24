// @vitest-environment node
import { EventEmitter } from 'node:events'
import { spawn } from 'node:child_process'
import { access, lstat } from 'node:fs/promises'
import { app, dialog, shell, type BrowserWindow } from 'electron'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { launchMacUpdate, macUpdateArgs } from '../main/mac-updater'
import { nativeHost } from '../main/native'

vi.mock('electron', () => ({
  app: { quit: vi.fn(), getPath: () => 'C:\\Portable\\Modus.exe', isPackaged: false }, clipboard: {}, nativeTheme: {},
  shell: { openPath: vi.fn(async () => ''), showItemInFolder: vi.fn() }, dialog: { showMessageBox: vi.fn() },
}))
vi.mock('node:child_process', () => ({ spawn: vi.fn() }))
vi.mock('node:fs/promises', () => ({ access: vi.fn(), lstat: vi.fn() }))

const bundle = '/Applications/Modus.app'
const action = {
  kind: 'replace-mac-app', currentInstallDir: bundle, path: "/Users/Student's Lab/$(echo test) update.dmg",
  sha256: 'f'.repeat(64), guidance: 'Drag to Applications',
} as const
const host = nativeHost(() => ({} as BrowserWindow), 'local', () => true)
const child = Object.assign(new EventEmitter(), { unref: vi.fn() })

beforeEach(() => {
  vi.resetAllMocks()
  child.removeAllListeners()
  vi.mocked(lstat).mockResolvedValue({
    isDirectory: () => true, isSymbolicLink: () => false,
  } as Awaited<ReturnType<typeof lstat>>)
  vi.mocked(access).mockResolvedValue(undefined)
  vi.mocked(spawn).mockImplementation(() => {
    queueMicrotask(() => child.emit('spawn'))
    return child as unknown as ReturnType<typeof spawn>
  })
})

describe('verified macOS handoff', () => {
  it('passes paths as data and validates each copy before touching the installed app', () => {
    const args = macUpdateArgs(action, 123)
    expect(args).toEqual(['-c', expect.any(String), 'modus-update', '123', action.path, bundle, action.sha256])
    const script = args[1]!
    expect(script).not.toContain(action.path)
    expect(script).not.toMatch(/\beval\b/)
    let index = -1
    for (const token of ['kill -0 "$pid"', 'trap cleanup EXIT', 'valid_bundle "$target"', 'mktemp -d /Applications/',
      'shasum -a 256', 'hdiutil attach -nobrowse -quiet -readonly', 'valid_bundle "$source"', 'ditto "$source"',
      'valid_bundle "$base/new.app"', 'xattr -cr "$base/new.app"', 'mv "$target" "$base/previous.app"',
      'mv "$base/new.app" "$target"', 'open -a "$target"', 'done_install=yes']) {
      const next = script.indexOf(token, index + 1)
      expect(next, token).toBeGreaterThan(index)
      index = next
    }
    expect(script).toContain('Print :CFBundleIdentifier')
    expect(script).toContain('io.github.wuyanqiao.modus')
    expect(script).toContain('hdiutil detach -quiet "$base/volume"')
    expect(script).toContain('mv "$base/previous.app" "$target"')
    expect(script).not.toContain('rm -rf "$target"')
    expect(() => macUpdateArgs(action, 0)).toThrow()
    expect(() => macUpdateArgs({ ...action, sha256: 'fake' }, 123)).toThrow()
    expect(() => macUpdateArgs({ ...action, path: 'relative.dmg' }, 123)).toThrow()
  })

  it('checks the app and Applications directory, detaches, then quits', async () => {
    await host.install(action)
    expect(vi.mocked(access).mock.calls.map(call => call[0])).toEqual([bundle, '/Applications'])
    expect(spawn).toHaveBeenCalledWith('/bin/sh', macUpdateArgs(action, process.pid),
      expect.objectContaining({ shell: false, detached: true, stdio: 'ignore' }))
    expect(child.unref).toHaveBeenCalledBefore(vi.mocked(app.quit))
    expect(shell.openPath).not.toHaveBeenCalled()
  })

  it.each([1, 2])('opens the DMG and guides the user on permission failure at check %i', async check => {
    if (check === 2) vi.mocked(access).mockResolvedValueOnce(undefined)
    vi.mocked(access).mockRejectedValueOnce(new Error('EACCES'))
    expect(await host.install(action)).toBe('manual')
    expect(spawn).not.toHaveBeenCalled()
    expect(shell.openPath).toHaveBeenCalledWith(action.path)
    expect(dialog.showMessageBox).toHaveBeenCalledWith({}, expect.objectContaining({ message: expect.stringContaining('拖至') }))
    expect(app.quit).not.toHaveBeenCalled()
  })

  it('avoids linked, nonstandard and unavailable targets and recovers from a failed helper spawn', async () => {
    const launch = vi.fn()
    expect(await launchMacUpdate({ ...action, currentInstallDir: '/Volumes/Modus.app' }, launch)).toBe(false)
    vi.mocked(lstat).mockResolvedValueOnce({
      isDirectory: () => true, isSymbolicLink: () => true,
    } as Awaited<ReturnType<typeof lstat>>)
    expect(await launchMacUpdate(action, launch)).toBe(false)
    expect(launch).not.toHaveBeenCalled()
    expect(await launchMacUpdate(action, async () => { throw new Error('spawn failed') })).toBe(false)
    await host.install({ kind: 'open-dmg', path: action.path, guidance: action.guidance })
    expect(shell.openPath).toHaveBeenCalledWith(action.path)
    expect(app.quit).not.toHaveBeenCalled()
  })
})

describe('Windows NSIS handoff', () => {
  const path = 'C:\\Modus Builds\\Modus Setup.exe'
  const dir = '/D=C:\\Program Files\\Modus'
  it('lets portable users locate the running copy without spawning or quitting', async () => {
    const platform = process.platform
    try {
      Object.defineProperty(process, 'platform', { configurable: true, value: 'win32' })
      Object.assign(app, { isPackaged: true })
      vi.mocked(dialog.showMessageBox).mockResolvedValue({ response: 1, checkboxChecked: false })
      expect(await host.install({ kind: 'launch-installer', path, args: [] })).toBe('manual')
      expect(shell.showItemInFolder).toHaveBeenCalledWith(app.getPath('exe'))
      expect(app.quit).not.toHaveBeenCalled()
      expect(spawn).not.toHaveBeenCalled()
    } finally {
      Object.assign(app, { isPackaged: false })
      Object.defineProperty(process, 'platform', { configurable: true, value: platform })
    }
  })
  it('keeps the install path last, unquoted and verbatim, and only quits after a successful spawn', async () => {
    await host.install({ kind: 'launch-installer', path, args: [dir, '/test'] })
    expect(spawn).toHaveBeenCalledWith(path, ['/test', dir],
      expect.objectContaining({ detached: true, windowsVerbatimArguments: true, shell: false }))
    expect(child.unref).toHaveBeenCalledBefore(vi.mocked(app.quit))
  })
  it('retains normal escaping without /D and leaves Modus running if launch fails', async () => {
    vi.mocked(spawn).mockImplementationOnce(() => {
      queueMicrotask(() => child.emit('error', new Error('launch failed')))
      return child as unknown as ReturnType<typeof spawn>
    })
    await expect(host.install({ kind: 'launch-installer', path, args: [] })).rejects.toThrow('launch failed')
    expect(spawn).toHaveBeenCalledWith(path, [], expect.objectContaining({ windowsVerbatimArguments: false }))
    expect(app.quit).not.toHaveBeenCalled()
  })
})
