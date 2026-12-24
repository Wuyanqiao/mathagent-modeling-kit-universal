import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdtemp, readdir, readFile, realpath, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { GITHUB_REPO, MODUS_SEMVER, MODUS_VERSION } from '@modus/shared'
import { Updater } from '../plugins/updater'
import { ReleaseClient, UpdateHttpError } from '../updater/client'

const script = fileURLToPath(new URL('../../../../scripts/build-release-manifest.mjs', import.meta.url))
const windows = `Modus-Setup-${MODUS_SEMVER}-win-x64.exe`
const portable = `Modus-${MODUS_SEMVER}-win-x64-portable.zip`
const macIntel = `Modus-${MODUS_SEMVER}-mac-x64.dmg`
const macArm = `Modus-${MODUS_SEMVER}-mac-arm64.dmg`
const companion = `mathagent-modeling-kit-universal-${MODUS_VERSION}.zip`
const files = new Map([
  [windows, Buffer.alloc(150_000, 0xe0)],
  [portable, Buffer.from('Portable ZIP')],
  [macIntel, Buffer.from('Intel DMG')],
  [macArm, Buffer.from('Apple Silicon DMG')],
  [companion, Buffer.from('Companion ZIP')],
])
const notes = '# Modus\n\n更新说明'
let dir: string

beforeEach(async () => {
  dir = await mkdtemp(join(await realpath(tmpdir()), 'modus release-'))
  for (const [name, content] of files) await writeFile(join(dir, name), content)
  await writeFile(join(dir, 'notes.md'), notes + '\n')
})

afterEach(async () => {
  vi.restoreAllMocks()
  await rm(dir, { recursive: true, force: true })
})

function build(...flags: string[]) {
  execFileSync(process.execPath, [script, '--dir', dir, ...flags], {
    cwd: dir, windowsHide: true, stdio: 'pipe',
  })
}

it('writes sorted checksums and an exact five-asset manifest from actual bytes', async () => {
  const repo = 'example/modeling'
  await writeFile(join(dir, companion + '.sha256'), 'stale checksum')
  await writeFile(join(dir, 'Modus-Setup-0.0.0-win-x64.exe'), 'old build')
  build('--version', MODUS_VERSION, '--semver', MODUS_SEMVER, '--repo', repo, '--tag', MODUS_VERSION,
    '--notes-file', 'notes.md')
  const manifest = JSON.parse(await readFile(join(dir, 'latest.json'), 'utf8'))
  const assets = [...files.keys()].sort().map(name => {
    const bytes = files.get(name)!
    return {
      name, size: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex'),
      url: `https://github.com/${repo}/releases/download/${MODUS_VERSION}/${name}`,
    }
  })
  expect(manifest).toMatchObject({ version: MODUS_VERSION, semver: MODUS_SEMVER, releaseNotes: notes, assets })
  expect(manifest.assets).toContainEqual(expect.objectContaining({
    name: companion, kind: 'companion', platform: 'universal', arch: 'any',
  }))
  expect(new Date(manifest.publishedAt).toISOString()).toBe(manifest.publishedAt)
  expect(await readFile(join(dir, 'SHA256SUMS.txt'), 'utf8')).toBe(
    assets.map(file => `${file.sha256}  ${file.name}\n`).join(''),
  )
})

it.each([
  ['--semver', '0.0.0', 'mismatched'],
  ['--tag', 'v0.0.0', '--tag must match'],
  ['--repo', 'owner/../repo', 'Invalid GitHub repository'],
])('rejects incompatible %s before writing metadata', async (key, value, error) => {
  expect(() => build(key, value)).toThrow(error)
  expect(await readdir(dir)).not.toContain('latest.json')
})

it('requires every asset to be present and nonempty', async () => {
  await rm(join(dir, macArm))
  expect(() => build()).toThrow(`Missing release asset: ${macArm}`)
  await writeFile(join(dir, macArm), '')
  expect(() => build()).toThrow(`Invalid release asset size: ${macArm}`)
  expect(await readdir(dir)).not.toContain('SHA256SUMS.txt')
})

// Only the transport is replaced. Exercise release discovery, parsing, selection and verification.
function localRelease(metadata: 'latest.json' | 'SHA256SUMS.txt') {
  const base = `https://github.com/${GITHUB_REPO}/releases/download/${MODUS_VERSION}/`
  const assets = [...files].map(([name, content]) => ({
    name, size: content.length, browser_download_url: base + name,
  }))
  vi.spyOn(ReleaseClient.prototype, 'bytes').mockImplementation(async function* (url) {
    if (url.endsWith('/releases/latest/download/latest.json')) throw new UpdateHttpError('No stable release')
    if (url === `https://api.github.com/repos/${GITHUB_REPO}/releases?per_page=100`) {
      yield Buffer.from(JSON.stringify([
        { tag_name: 'v2.0.1rc1', prerelease: true, assets: [{ name: 'mathagent-modeling-kit-universal-v2.0.1rc1.zip' }] },
        { tag_name: MODUS_VERSION, prerelease: true, assets: [...assets, { name: metadata }] },
      ]))
      return
    }
    const name = url.slice(base.length)
    if (!url.startsWith(base) || (name !== metadata && !files.has(name))) throw new Error(`Unexpected URL ${url}`)
    yield await readFile(join(dir, name))
  })
}

it.each([
  ['win32', 'x64', 'nsis', windows],
  ['darwin', 'x64', 'dmg', macIntel],
  ['darwin', 'arm64', 'dmg', macArm],
] as const)('selects and verifies the %s %s installer through the updater', async (platform, arch, kind, name) => {
  build()
  const changelog = await readFile(new URL('../../../../CHANGELOG.md', import.meta.url), 'utf8')
  localRelease('latest.json')
  const updater = new Updater({
    options: { dataDir: dir, updater: { platform, arch, currentVersion: '0.0.0', includePrereleases: true } },
    publish() {},
  })
  try {
    expect(await updater.check()).toMatchObject({
      status: 'available', asset: { name, platform, arch, kind },
      manifest: { version: MODUS_VERSION, semver: MODUS_SEMVER, releaseNotes: changelog.trim() },
    })
    expect(await updater.download()).toMatchObject({ status: 'ready', verified: true, asset: { name } })
    if (platform === 'win32') {
      expect(await updater.downloadPortable()).toMatchObject({ verified: true, asset: { name: portable } })
    }
  } finally {
    await updater.dispose()
  }
})

it('uses generated checksum fallback and rejects same-size tampering', async () => {
  build()
  localRelease('SHA256SUMS.txt')
  const updater = new Updater({
    options: { dataDir: dir, updater: { platform: 'win32', arch: 'x64', currentVersion: '0.0.0', includePrereleases: true } },
    publish() {},
  })
  try {
    expect(await updater.check({ autoDownload: false })).toMatchObject({ status: 'available', asset: { name: windows } })
    await writeFile(join(dir, windows), Buffer.alloc(files.get(windows)!.length))
    expect(await updater.download()).toMatchObject({
      status: 'error', phase: 'verify', message: expect.stringContaining('SHA-256 mismatch'),
    })
  } finally {
    await updater.dispose()
  }
})
