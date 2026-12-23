import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import type { ServerResponse } from 'node:http'
import { connect } from 'node:net'
import { tmpdir } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest'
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
  if (dirname(dataDir) === resolve(tmpdir()) && basename(dataDir).startsWith('modus-updater-')) {
    await rm(dataDir, { force: true, recursive: true })
  }
})

describe('GitHub release discovery', () => {
  it('announces only a newer release during a background check', async () => {
    await expect(updater.check({ background: true })).resolves.toMatchObject({ status: 'available' })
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
    const manual = updater.check()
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
    expect(await updater.check()).toMatchObject({ status: 'available', manifest: { version: tag }, asset: { name: windows } })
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

describe('verified downloads and installation actions', () => {
  it('reports byte progress, verifies on disk, and prepares a Windows installer action', async () => {
    handlers.set(base + windows, async response => {
      response.write(bytes.subarray(0, 4))
      await delay(30)
      response.end(bytes.subarray(4))
    })
    const result = await updater.check()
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
    expect(await updater.install()).toEqual({ kind: 'launch-installer', path })
    expect(updater.state()).toMatchObject({ status: 'installing', verified: true, path })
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
    await updater.check()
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
    await updater.check()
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
    await updater.check()
    reply(base + windows, Buffer.alloc(bytes.length + 1))
    expect(await updater.download()).toMatchObject({ status: 'error', phase: 'download' })
    expect(await readdir(join(dataDir, 'updates'))).toEqual([])
  })

  it('aborts a stalled transfer, cleans up and allows a retry', async () => {
    await updater.check()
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
