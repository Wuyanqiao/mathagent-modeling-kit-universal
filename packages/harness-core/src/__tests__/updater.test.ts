import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { link, mkdir, mkdtemp, readFile, readdir, realpath, rm, symlink, utimes, writeFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import type { ServerResponse } from 'node:http'
import { connect } from 'node:net'
import { tmpdir } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { GITHUB_REPO } from '@modus/shared'
import type { ReleaseManifest, UpdaterState } from '@modus/shared'
import { Updater, updaterPlugin } from '../plugins/updater'
import type { UpdaterOptions } from '../plugins/updater'

const bytes = Buffer.from('test installer contents')
const sha256 = createHash('sha256').update(bytes).digest('hex')
const tag = 'v0.0.1rc10'
const latest = `https://github.com/${GITHUB_REPO}/releases/latest/download/latest.json`
const releases = `https://api.github.com/repos/${GITHUB_REPO}/releases`
const list = releases + '?per_page=100'
const base = `https://github.com/${GITHUB_REPO}/releases/download/${tag}/`
const windows = 'Modus-Setup-0.0.1-rc.10-win-x64.exe'
const portable = 'Modus-Portable-0.0.1-rc.10-win-x64.zip'
const appleArm = 'Modus-0.0.1-rc.10-mac-arm64.dmg'
const appleIntel = 'Modus-0.0.1-rc.10-mac-x64.dmg'

function manifest(): ReleaseManifest {
  function file(name: string) {
    return { name, size: bytes.length, sha256, url: base + name }
  }
  return {
    version: tag, semver: '0.0.1-rc.10', publishedAt: '2026-01-01T00:00:00Z', releaseNotes: 'Test release',
    assets: [
      { ...file(appleArm), kind: 'dmg', platform: 'darwin', arch: 'arm64' },
      { ...file(portable), kind: 'portable', platform: 'win32', arch: 'x64' },
      { ...file(windows), kind: 'nsis', platform: 'win32', arch: 'x64' },
      { ...file(appleIntel), kind: 'dmg', platform: 'darwin', arch: 'x64' },
    ],
  }
}

let mirrorUrl: string
let dataDir: string
let updater: Updater
let states: UpdaterState[]
let requested: string[]
const handlers = new Map<string, (response: ServerResponse) => void>()
const server = createServer((request, response) => {
  const path = request.url ?? ''
  requested.push(path)
  const handler = handlers.get(path.slice('/mirror/'.length))
  if (handler) handler(response)
  else response.writeHead(404).end()
})

function reply(path: string, data: unknown) {
  handlers.set(path, response => response.end(typeof data === 'string' || Buffer.isBuffer(data) ? data : JSON.stringify(data)))
}

function options(overrides: UpdaterOptions = {}): UpdaterOptions {
  return { platform: 'win32', arch: 'x64', mirrorUrl, ...overrides }
}

beforeAll(async () => {
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const address = server.address()
  if (!address || typeof address === 'string') throw new Error('Missing HTTP server address')
  mirrorUrl = `http://127.0.0.1:${address.port}/mirror`
})

afterAll(async () => {
  const closed = once(server, 'close')
  server.close()
  server.closeAllConnections()
  await closed
})

beforeEach(async () => {
  dataDir = await mkdtemp(join(tmpdir(), 'modus-updater-'))
  states = []
  requested = []
  handlers.clear()
  reply(latest, manifest())
  reply(list, [])
  for (const file of manifest().assets) reply(file.url, bytes)
  updater = new Updater({
    options: { updater: options(), dataDir },
    publish(event, state) {
      expect(event).toBe('updater.changed')
      states.push(state)
    },
  })
})

afterEach(async () => {
  await updater.dispose()
  vi.useRealTimers()
  vi.restoreAllMocks()
  if (dirname(dataDir) === resolve(tmpdir()) && basename(dataDir).startsWith('modus-updater-')) {
    await rm(dataDir, { force: true, recursive: true })
  }
})

describe('GitHub release discovery', () => {
  it('announces only a newer release during a background check', async () => {
    await expect(updater.check({ background: true, autoDownload: false })).resolves.toMatchObject({ status: 'available' })
    expect(states.map(s => s.status)).toEqual(['available'])
  })

  it('leaves the bell and panel idle on an offline startup while reporting manual failures', async () => {
    handlers.clear()
    await expect(updater.check({ background: true })).resolves.toEqual({ status: 'idle' })
    expect(states).toEqual([])
    await expect(updater.check()).resolves.toMatchObject({ status: 'error', phase: 'check' })
    expect(states.map(s => s.status)).toEqual(['checking', 'error'])
  })

  it('does not publish a no-update notification on startup', async () => {
    handlers.delete(latest)
    await updater.check({ background: true })
    expect(states).toEqual([])
    expect(updater.state()).toEqual({ status: 'idle' })
  })

  it('gives a foreground request priority over an unfinished background check', async () => {
    const startup = updater.check({ background: true })
    const manual = updater.check({ autoDownload: false })
    await startup
    await expect(updater.check()).rejects.toThrow('already in progress')
    await expect(manual).resolves.toMatchObject({ status: 'available' })
    expect(states.map(s => s.status)).toEqual(['checking', 'available'])
  })

  it('routes metadata and downloads through the configured HTTP proxy', async () => {
    const proxy = createServer()
    const destination = new URL(mirrorUrl)
    const tunnels: string[] = []
    proxy.on('connect', (request, socket, head) => {
      tunnels.push(request.url ?? '')
      if (request.url !== destination.host) {
        socket.destroy()
        return
      }
      const target = connect(Number(destination.port), destination.hostname, () => {
        socket.write('HTTP/1.1 200 Connection Established\r\n\r\n')
        if (head.length) target.write(head)
        socket.pipe(target).pipe(socket)
      })
      socket.on('error', () => target.destroy())
      socket.on('close', () => target.destroy())
      target.on('error', () => socket.destroy())
    })
    proxy.listen(0, '127.0.0.1')
    await once(proxy, 'listening')
    try {
      const address = proxy.address()
      if (!address || typeof address === 'string') throw new Error('Missing proxy address')
      updater.configure(options({ proxyUrl: 'http://127.0.0.1:' + address.port }))
      expect(await updater.check()).toMatchObject({ status: 'available' })
      expect(await updater.download()).toMatchObject({ status: 'ready' })
      expect(tunnels.length).toBeGreaterThanOrEqual(2)
      expect(new Set(tunnels)).toEqual(new Set([destination.host]))
    } finally {
      proxy.close()
    }
  })

  it('checks RC releases numerically, ignores drafts and companion tags, and follows a release-specific manifest', async () => {
    expect(updaterPlugin).toMatchObject({ name: 'plugin-updater', service: 'updater' })
    handlers.delete(latest)
    reply(list, [
      { tag_name: 'v0.0.1rc2', prerelease: true },
      { tag_name: 'mathagent-modeling-kit-universal-v9.0.0' },
      { tag_name: 'v1.0.0', draft: true },
      { tag_name: tag, prerelease: true, assets: [{ name: 'latest.json', browser_download_url: base + 'latest.json' }] },
      { tag_name: 'v0.0.1rc3', prerelease: true },
    ])
    reply(base + 'latest.json', manifest())
    expect(await updater.check({ autoDownload: false })).toMatchObject({
      status: 'available', manifest: { version: tag }, asset: { name: windows },
    })
    expect(states.map(state => state.status)).toEqual(['checking', 'available'])
    expect(requested).toEqual([latest, list, base + 'latest.json'].map(path => '/mirror/' + path))
  })

  it('normalizes the installed SemVer and never offers a downgrade or RC on a stable channel', async () => {
    updater.configure(options({ currentVersion: '0.0.1-rc.10' }))
    expect(await updater.check()).toMatchObject({ status: 'up-to-date' })
    updater.configure(options({ currentVersion: '0.0.2' }))
    reply(releases + '/latest', { tag_name: 'v0.0.1' })
    expect(await updater.check()).toMatchObject({ status: 'up-to-date' })
    expect(requested.at(-1)).toBe('/mirror/' + releases + '/latest')
  })

  it('supports custom repositories and falls back to release checksums on the latest API', async () => {
    const repo = 'example/modeling'
    const fallback = `https://github.com/${repo}/releases/download/v0.1.0/`
    updater.configure(options({ repo, currentVersion: '0.0.1', mirrorUrl: mirrorUrl + '/' }))
    reply(`https://api.github.com/repos/${repo}/releases/latest`, {
      tag_name: 'v0.1.0', body: 'Release notes', published_at: '2026-01-01T00:00:00Z',
      assets: ['SHA256SUMS.txt', appleArm, windows, portable, appleIntel].map(name => ({
        name, size: bytes.length, browser_download_url: fallback + name,
      })),
    })
    reply(fallback + 'SHA256SUMS.txt', [windows, portable, appleArm, appleIntel].map(name => `${sha256.toUpperCase()} *${name}`).join('\r\n'))
    reply(fallback + windows, bytes)
    expect(await updater.check()).toMatchObject({
      status: 'available', manifest: { version: 'v0.1.0', releaseNotes: 'Release notes' },
      asset: { name: windows, sha256, url: fallback + windows },
    })
    expect(await updater.download()).toMatchObject({ status: 'ready', verified: true })
    expect(requested.at(-1)).toBe('/mirror/' + fallback + windows)
  })

  it('rejects releases without checksums or with ambiguous checksum entries', async () => {
    handlers.delete(latest)
    const assets = [{ name: windows, size: bytes.length }]
    reply(list, [{ tag_name: tag, assets }])
    expect(await updater.check()).toMatchObject({ status: 'error', phase: 'check', message: expect.stringContaining('SHA256SUMS') })
    reply(list, [{ tag_name: tag, assets: [...assets, { name: 'SHA256SUMS.txt' }] }])
    reply(base + 'SHA256SUMS.txt', `${sha256}  ${windows}\n${sha256}  ${windows}`)
    expect(await updater.check()).toMatchObject({ status: 'error', phase: 'check', message: expect.stringContaining('Ambiguous') })
  })

  it('refuses cross-origin mirror redirects and inconsistent release metadata', async () => {
    handlers.set(latest, response => response.writeHead(302, { location: 'https://example.test/download' }).end())
    expect(await updater.check()).toMatchObject({ status: 'error', phase: 'check', message: 'Unsafe update redirect' })
    reply(latest, { ...manifest(), semver: '0.0.2' })
    expect(await updater.check()).toMatchObject({ status: 'error', phase: 'check', message: expect.stringContaining('version') })
  })

  it.each([
    { name: '../escape.exe' }, { name: 'A:\\outside.exe' }, { name: 'NUL.exe' },
    { url: 'https://other.test/untrusted.exe' }, { size: -1 }, { sha256: 'bad' },
  ])('rejects unsafe asset metadata %j', async bad => {
    const data = manifest()
    Object.assign(data.assets[2]!, bad)
    reply(latest, data)
    expect(await updater.check()).toMatchObject({ status: 'error', phase: 'check' })
    await expect(updater.download()).rejects.toThrow('Check')
    expect(requested).toHaveLength(1)
  })
})

describe('automatic checks and downloads', () => {
  it('checks immediately and every six hours, silently retries offline, and stops on disposal', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const check = vi.spyOn(updater, 'check')
    handlers.clear()
    updater.startAutoCheck()
    expect(check).toHaveBeenCalledExactlyOnceWith({ background: true })
    await check.mock.results[0]!.value
    expect(states).toEqual([])

    reply(latest, manifest())
    reply(list, [])
    reply(base + windows, bytes)
    const sixHours = 6 * 60 * 60 * 1000
    vi.advanceTimersByTime(sixHours - 1)
    expect(check).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(1)
    await check.mock.results[1]!.value
    await vi.waitFor(() => expect(updater.state()).toMatchObject({ status: 'ready', verified: true }))
    expect(states.map(state => state.status)).not.toContain('checking')
    const count = states.length
    vi.advanceTimersByTime(sixHours)
    await check.mock.results[2]!.value
    expect(states).toHaveLength(count)
    expect(requested.filter(url => url.endsWith(windows))).toHaveLength(1)
    await updater.dispose()
    vi.advanceTimersByTime(sixHours * 2)
    expect(check).toHaveBeenCalledTimes(3)
    expect(() => updater.startAutoCheck()).toThrow('disposed')
  })

  it('replaces the previous interval, supports stopping and respects the configured opt-out', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const check = vi.spyOn(updater, 'check')
    updater.configure(options({ autoDownload: false }))
    expect(() => updater.startAutoCheck(0)).toThrow('interval')
    updater.startAutoCheck(1000)
    await check.mock.results[0]!.value
    updater.startAutoCheck(2000)
    await check.mock.results[1]!.value
    vi.advanceTimersByTime(2000)
    await check.mock.results[2]!.value
    updater.stopAutoCheck()
    vi.advanceTimersByTime(4000)
    expect(check).toHaveBeenCalledTimes(3)
    expect(states.map(state => state.status)).toEqual(['idle', 'available'])
    expect(requested.some(url => url.endsWith(windows))).toBe(false)
    await updater.check({ autoDownload: true })
    await vi.waitFor(() => expect(updater.state().status).toBe('ready'))
  })

  it('returns before the default background download completes and joins a manual request', async () => {
    let finish!: () => void
    handlers.set(base + windows, response => {
      response.write(bytes.subarray(0, 4))
      finish = () => response.end(bytes.subarray(4))
    })
    expect(await updater.check({ background: true })).toMatchObject({ status: 'available' })
    await vi.waitFor(() => expect(updater.state()).toMatchObject({ status: 'downloading', downloadedBytes: 4 }))
    const manual = updater.download()
    expect(await updater.check({ background: true })).toMatchObject({ status: 'downloading' })
    finish()
    expect(await manual).toMatchObject({ status: 'ready', verified: true })
    expect(states.map(state => state.status).slice(-2)).toEqual(['verifying', 'ready'])
    expect(requested.filter(path => path.endsWith(windows))).toHaveLength(1)
  })

  it('reports an automatic verification failure without launching or leaving a partial file', async () => {
    reply(base + windows, Buffer.alloc(bytes.length))
    await updater.check({ background: true })
    await vi.waitFor(() => expect(updater.state()).toMatchObject({ status: 'error', phase: 'verify' }))
    expect(await readdir(join(dataDir, 'updates'))).toEqual([])
    await expect(updater.install()).rejects.toThrow('No verified installer')
  })

  it('aborts and removes a stalled automatic download without publishing after disposal', async () => {
    handlers.set(base + windows, response => { response.write(bytes.subarray(0, 4)) })
    updater.startAutoCheck()
    await vi.waitFor(() => expect(updater.state()).toMatchObject({ status: 'downloading', downloadedBytes: 4 }))
    const count = states.length
    await updater.dispose()
    expect(states).toHaveLength(count)
    expect(await readdir(join(dataDir, 'updates'))).toEqual([])
  })
})

describe('installer cache', () => {
  it('reuses a verified installer across restarts, then re-downloads same-size corruption', async () => {
    await updater.check()
    const first = await updater.download()
    if (first.status !== 'ready') throw new Error('Expected a verified installer')
    await updater.dispose()
    updater = new Updater({ options: { updater: options(), dataDir }, publish: (_, state) => states.push(state) })
    states = []
    await updater.check({ background: true })
    await vi.waitFor(() => expect(updater.state()).toMatchObject({ status: 'ready', path: first.path }))
    expect(states.map(state => state.status)).toEqual(['available', 'verifying', 'ready'])
    expect(requested.filter(path => path.endsWith(windows))).toHaveLength(1)

    await writeFile(first.path, Buffer.alloc(bytes.length))
    expect(await updater.check({ background: true })).toMatchObject({ status: 'available' })
    const second = await updater.download()
    if (second.status !== 'ready') throw new Error('Expected a replacement installer')
    expect(second.path).not.toBe(first.path)
    expect(await readFile(second.path)).toEqual(bytes)
    expect(requested.filter(path => path.endsWith(windows))).toHaveLength(2)
    await expect(readFile(first.path)).rejects.toMatchObject({ code: 'ENOENT' })
  })

  it('cleans old installers and abandoned parts only after verifying the replacement', async () => {
    const root = join(dataDir, 'updates')
    const old = join(root, 'release-123456')
    await mkdir(old, { recursive: true })
    const previous = join(old, 'Modus-Setup-0.0.1-rc.1-win-x64.exe')
    const directPrevious = join(root, 'Modus-Setup-0.0.1-rc.2-win-x64.exe')
    const newer = join(old, 'Modus-Setup-0.0.1-rc.11-win-x64.exe')
    const part = join(old, 'download.part')
    await writeFile(previous, bytes)
    await writeFile(directPrevious, bytes)
    await writeFile(newer, bytes)
    await writeFile(part, bytes)
    await utimes(part, new Date(0), new Date(0))
    await writeFile(join(old, portable), bytes)
    await writeFile(join(old, 'notes.txt'), 'keep')
    reply(base + windows, Buffer.alloc(bytes.length))
    await updater.check()
    expect(await updater.download()).toMatchObject({ status: 'error', phase: 'verify' })
    expect(await readFile(previous)).toEqual(bytes)
    const direct = join(root, windows)
    await writeFile(direct, bytes)
    await updater.check()
    expect(await updater.download()).toMatchObject({ status: 'ready', path: await realpath(direct) })
    await expect(readFile(directPrevious)).rejects.toMatchObject({ code: 'ENOENT' })
    expect((await readdir(old)).sort()).toEqual([portable, 'Modus-Setup-0.0.1-rc.11-win-x64.exe', 'notes.txt'])
    expect(requested.filter(path => path.endsWith(windows))).toHaveLength(1)
  })

  it('does not reuse or remove linked files or follow a linked cache directory', async () => {
    const outside = join(dataDir, 'outside')
    const root = join(dataDir, 'updates')
    await mkdir(outside)
    await mkdir(root)
    await writeFile(join(outside, windows), bytes)
    await symlink(outside, join(root, 'release-abcdef'), process.platform === 'win32' ? 'junction' : 'dir')
    await writeFile(join(outside, 'hardlink'), bytes)
    await link(join(outside, 'hardlink'), join(root, windows))
    await updater.check()
    const ready = await updater.download()
    expect(ready).toMatchObject({ status: 'ready' })
    expect(requested.filter(path => path.endsWith(windows))).toHaveLength(1)
    expect(await readFile(join(outside, windows))).toEqual(bytes)
    expect(await readFile(join(root, windows))).toEqual(bytes)
  })
})

describe('verified downloads and installation actions', () => {
  it('reports byte progress, verifies on disk, and prepares a Windows installer action', async () => {
    handlers.set(base + windows, async response => {
      response.write(bytes.subarray(0, 4))
      await delay(30)
      response.end(bytes.subarray(4))
    })
    const result = await updater.check({ autoDownload: false })
    if (result.status !== 'available') throw new Error('Expected Windows target')
    result.asset.url = 'https://other.test/changed.exe'
    const ready = await updater.download()
    if (ready.status !== 'ready') throw new Error(JSON.stringify(ready))
    expect(await readFile(ready.path)).toEqual(bytes)
    expect(basename(ready.path)).toBe(windows)
    expect(states).toContainEqual(expect.objectContaining({ status: 'downloading', downloadedBytes: 4, totalBytes: bytes.length }))
    expect(states.at(-2)).toMatchObject({ status: 'verifying' })
    const path = ready.path
    ready.path = join(dataDir, 'fake.exe')
    expect(await updater.install()).toEqual({ kind: 'launch-installer', path, args: [] })
    expect(updater.state()).toMatchObject({ status: 'installing', verified: true, path })
  })

  it('preserves an installed Windows path including spaces as the final NSIS argument', async () => {
    const currentInstallDir = 'D:\\Program Files\\数学建模\\Modus'
    updater.configure(options({ currentInstallDir }))
    await updater.check()
    const ready = await updater.download()
    if (ready.status !== 'ready') throw new Error('Expected Windows installer')
    expect(await updater.install()).toEqual({
      kind: 'launch-installer', path: ready.path, currentInstallDir, args: ['/D=' + currentInstallDir],
    })
  })

  it('rejects an invalid Windows path before entering the installing state', async () => {
    updater.configure(options({ currentInstallDir: 'C:\\Modus"\r\n/S' }))
    await updater.check()
    await updater.download()
    await expect(updater.install()).rejects.toThrow('Invalid Windows installation directory')
    expect(updater.state()).toMatchObject({ status: 'error', phase: 'install' })
    expect(states.some(state => state.status === 'installing')).toBe(false)
  })

  it.each([
    ['/Applications/Modus.app', 'replace-mac-app'],
    ['/Volumes/Modus/Modus.app', 'open-dmg'],
  ])('prepares an appropriate action for a Mac copy at %s', async (currentInstallDir, kind) => {
    updater.configure(options({ platform: 'darwin', currentInstallDir }))
    await updater.check()
    await updater.download()
    const action = await updater.install()
    expect(action).toMatchObject({ kind, path: expect.stringContaining(appleIntel), guidance: expect.any(String) })
    if (kind === 'replace-mac-app') expect(action).toMatchObject({ currentInstallDir, sha256 })
    updater.resumeAfterHandoff()
    expect(updater.state()).toMatchObject({ status: 'ready', verified: true })
  })

  it.each([['arm64', appleArm], ['x64', appleIntel]] as const)('matches %s DMGs with unsigned app instructions', async (arch, name) => {
    updater.configure(options({ platform: 'darwin', arch }))
    expect(await updater.check()).toMatchObject({ status: 'available', asset: { name, arch, kind: 'dmg' } })
    expect(await updater.download()).toMatchObject({ status: 'ready', verified: true })
    expect(await updater.install()).toMatchObject({
      kind: 'open-dmg', path: expect.stringContaining(name), guidance: expect.stringContaining('xattr -cr /Applications/Modus.app'),
    })
    await expect(updater.downloadPortable()).rejects.toThrow('Windows x64')
  })

  it('keeps the portable ZIP outside of installer state and requires the same integrity checks', async () => {
    await updater.check({ autoDownload: false })
    const progress: number[] = []
    const result = await updater.downloadPortable(size => progress.push(size))
    expect(result).toMatchObject({ verified: true, asset: { name: portable, kind: 'portable' } })
    expect(await readFile(result.path)).toEqual(bytes)
    expect(progress.at(-1)).toBe(bytes.length)
    expect(updater.state()).toMatchObject({ status: 'available', asset: { kind: 'nsis' } })
    await expect(updater.install()).rejects.toThrow('No verified installer')
    reply(base + portable, Buffer.alloc(bytes.length))
    await expect(updater.downloadPortable()).rejects.toThrow('SHA-256 mismatch')
  })

  it('removes partial files and rejects a checksum mismatch even with the correct size', async () => {
    await updater.check({ autoDownload: false })
    reply(base + windows, Buffer.alloc(bytes.length))
    expect(await updater.download()).toMatchObject({ status: 'error', phase: 'verify', message: expect.stringContaining('SHA-256') })
    expect(await readdir(join(dataDir, 'updates'))).toEqual([])
    expect(states.some(state => state.status === 'ready')).toBe(false)
    await expect(updater.install()).rejects.toThrow('No verified installer')
  })

  it('rejects files modified after verification and before launching', async () => {
    await updater.check()
    const ready = await updater.download()
    if (ready.status !== 'ready') throw new Error('Expected verified installer')
    await writeFile(ready.path, Buffer.alloc(bytes.length))
    await expect(updater.install()).rejects.toThrow('SHA-256 mismatch')
    expect(updater.state()).toMatchObject({ status: 'error', phase: 'install' })
  })

  it('rejects unsupported architectures and oversized downloads', async () => {
    updater.configure(options({ arch: 'arm64' }))
    expect(await updater.check()).toMatchObject({ status: 'error', phase: 'check' })
    updater.configure(options())
    await updater.check({ autoDownload: false })
    reply(base + windows, Buffer.alloc(bytes.length + 1))
    expect(await updater.download()).toMatchObject({ status: 'error', phase: 'download' })
    expect(await readdir(join(dataDir, 'updates'))).toEqual([])
  })

  it('aborts a stalled transfer, cleans up and allows a retry', async () => {
    await updater.check({ autoDownload: false })
    let started!: () => void
    const streaming = new Promise<void>(resolve => { started = resolve })
    handlers.set(base + windows, response => {
      response.write(bytes.subarray(0, 4))
      started()
    })
    const download = updater.download()
    await streaming
    await expect(updater.check()).rejects.toThrow('already in progress')
    await updater.abort()
    expect(await download).toMatchObject({ status: 'available' })
    expect(await readdir(join(dataDir, 'updates'))).toEqual([])
    reply(base + windows, bytes)
    expect(await updater.download()).toMatchObject({ status: 'ready' })
  })
})
