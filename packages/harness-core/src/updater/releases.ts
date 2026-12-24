import { compareModusVersions, GITHUB_REPO, MODUS_VERSION } from '@modus/shared'
import type { ReleaseAsset, ReleaseManifest } from '@modus/shared'
import { ReleaseClient, UpdateHttpError } from './client'
import type { UpdateNetwork } from './client'

export interface UpdaterOptions extends UpdateNetwork {
  repo?: string
  currentVersion?: string
  platform?: NodeJS.Platform
  arch?: string
  /** Defaults to true for installations already on a prerelease. */
  includePrereleases?: boolean
  /** Download matching installers after a successful check. Defaults to true. */
  autoDownload?: boolean
  /** Supplied by the host for installed copies only. On macOS this is the full .app path. */
  currentInstallDir?: string
}

type Raw = Record<string, unknown>

function record(value: unknown): Raw {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('Invalid release metadata')
  return value as Raw
}

function semver(tag: string) {
  return tag.replace(/^v/, '').replace(/^(\d+\.\d+\.\d+)(alpha|beta|rc)(\d+)(?=\+|$)/, '$1-$2.$3')
}

function validVersion(tag: unknown): tag is string {
  if (typeof tag !== 'string' || tag !== tag.trim()) return false
  try { return compareModusVersions(tag, tag) === 0 } catch { return false }
}

function eligible(tag: string, prereleases: boolean) {
  return prereleases || !semver(tag).split('+')[0]!.includes('-')
}

function assetUrl(repo: string, tag: string, name: string, supplied?: unknown) {
  if (!/^[a-z0-9][a-z0-9.+_-]{0,199}$/i.test(name) ||
      /^(?:con|prn|aux|nul|com\d|lpt\d)\./i.test(name)) throw new Error('Unsafe release filename')
  const base = `https://github.com/${repo}/releases/download/${tag}/${name}`
  if (supplied !== undefined && (typeof supplied !== 'string' || supplied.replace(/%2B/gi, '+') !== base)) {
    throw new Error('Release URL does not match the configured GitHub repository, tag and filename')
  }
  return base
}

function parseAsset(repo: string, tag: string, item: Raw): ReleaseAsset {
  const { name, size, sha256, platform, arch, kind } = item
  if (typeof name !== 'string' || typeof size !== 'number' || !Number.isSafeInteger(size) || size <= 0) {
    throw new Error('Invalid release filename or size')
  }
  if (typeof sha256 !== 'string' || !/^[0-9a-f]{64}$/i.test(sha256)) throw new Error('Missing or invalid SHA-256')
  const url = assetUrl(repo, tag, name, item.url)
  const asset = { name, size, url, sha256: sha256.toLowerCase() }
  if (platform === 'win32' && arch === 'x64') {
    if (kind === 'nsis' && /\.exe$/i.test(name)) return { ...asset, platform, arch, kind }
    if (kind === 'portable' && /\.zip$/i.test(name)) return { ...asset, platform, arch, kind }
  } else if (platform === 'darwin' && (arch === 'x64' || arch === 'arm64') && kind === 'dmg' && /\.dmg$/i.test(name)) {
    return { ...asset, platform, arch, kind }
  } else if (platform === 'universal' && arch === 'any' && kind === 'companion' && /\.zip$/i.test(name)) {
    return { ...asset, platform, arch, kind }
  }
  throw new Error('Release file type does not match its platform')
}

function parseManifest(repo: string, input: unknown, tag?: string): ReleaseManifest {
  const { version, publishedAt, releaseNotes, assets, semver: packageVersion } = record(input)
  if (!validVersion(version) || (tag && version !== tag) ||
      (packageVersion !== undefined && (!validVersion(packageVersion) || compareModusVersions(packageVersion, version)))) {
    throw new Error('Invalid or mismatched release version')
  }
  if (!Array.isArray(assets) || !assets.length) throw new Error('Release has no assets')
  const files = assets.map(asset => parseAsset(repo, version, record(asset)))
  if (new Set(files.map(file => file.name.toLowerCase())).size !== files.length) throw new Error('Duplicate release asset')
  return {
    version, semver: semver(version), assets: files,
    publishedAt: typeof publishedAt === 'string' ? publishedAt : '',
    releaseNotes: typeof releaseNotes === 'string' ? releaseNotes : '',
  }
}

function inferTarget(name: string) {
  if (/^mathagent-modeling-kit-universal-.*\.zip$/i.test(name)) {
    return { platform: 'universal', arch: 'any', kind: 'companion' }
  }
  if (!/^modus[-_.]/i.test(name)) return
  if (/\.dmg$/i.test(name)) {
    if (/arm64|aarch64/i.test(name)) return { platform: 'darwin', arch: 'arm64', kind: 'dmg' }
    if (/x64|amd64|x86_64/i.test(name)) return { platform: 'darwin', arch: 'x64', kind: 'dmg' }
  }
  if (/arm64|aarch64|ia32|win32-x86/i.test(name)) return
  if (/\.exe$/i.test(name) && !/portable/i.test(name)) return { platform: 'win32', arch: 'x64', kind: 'nsis' }
  if (/portable.*\.zip$/i.test(name)) return { platform: 'win32', arch: 'x64', kind: 'portable' }
}

function parseChecksums(raw: string) {
  const checksums = new Map<string, string>()
  for (const line of raw.split(/\r?\n/)) {
    const match = /^([0-9a-f]{64})\s+\*?(.+)$/i.exec(line.trim())
    if (!match) continue
    const name = match[2]!.replace(/^\.\//, '')
    if (checksums.has(name)) throw new Error('Ambiguous SHA-256 entry')
    checksums.set(name, match[1]!)
  }
  return checksums
}

async function apiManifest(client: ReleaseClient, repo: string, release: Raw, tag: string) {
  if (!Array.isArray(release.assets)) throw new Error('GitHub release has no assets')
  const files = release.assets.map(record)
  const manifest = files.find(asset => asset.name === 'latest.json')
  if (manifest) {
    const url = assetUrl(repo, tag, 'latest.json', manifest.browser_download_url)
    try { return parseManifest(repo, await client.json(url), tag) } catch (error) {
      if (!(error instanceof UpdateHttpError)) throw error
    }
  }
  const sums = files.find(asset => asset.name === 'SHA256SUMS.txt')
  if (!sums) throw new Error('Release has no latest.json or SHA256SUMS.txt')
  const url = assetUrl(repo, tag, 'SHA256SUMS.txt', sums.browser_download_url)
  const hashes = parseChecksums(await client.metadata(url))
  const assets = files.flatMap(file => {
    if (typeof file.name !== 'string') return []
    const target = inferTarget(file.name)
    if (!target) return []
    return [{
      ...target, name: file.name, size: file.size, url: file.browser_download_url, sha256: hashes.get(file.name),
    }]
  })
  return parseManifest(repo, { version: tag, releaseNotes: release.body, publishedAt: release.published_at, assets })
}

export async function findRelease(client: ReleaseClient, options: UpdaterOptions): Promise<ReleaseManifest | undefined> {
  const repo = options.repo ?? GITHUB_REPO
  if (!/^[\w-]+\/[\w.-]+$/.test(repo) || /\/\.{1,2}$/.test(repo)) throw new Error('Invalid GitHub repository')
  const current = options.currentVersion ?? MODUS_VERSION
  if (!validVersion(current)) throw new Error('Invalid installed version')
  const prereleases = options.includePrereleases ?? !eligible(current, false)
  const api = `https://api.github.com/repos/${repo}/releases`
  let manifest: ReleaseManifest | undefined
  try {
    const raw = await client.json(`https://github.com/${repo}/releases/latest/download/latest.json`)
    const parsed = parseManifest(repo, raw)
    if (eligible(parsed.version, prereleases)) manifest = parsed
  } catch (error) {
    if (!(error instanceof UpdateHttpError)) throw error
  }

  // GitHub's latest URL excludes prereleases, so an RC install must check the list too.
  if (!manifest || prereleases) {
    let raw: unknown
    try {
      raw = await client.json(prereleases ? api + '?per_page=100' : api + '/latest')
    } catch (error) {
      if (!(error instanceof UpdateHttpError)) throw error
      if (!manifest) raw = await client.json(prereleases ? api + '/latest' : api + '?per_page=100')
    }
    let best: { tag: string; release: Raw } | undefined
    for (const item of Array.isArray(raw) ? raw : raw ? [raw] : []) {
      const release = record(item)
      const tag = release.tag_name
      if (release.draft || (!prereleases && release.prerelease) || !validVersion(tag) || !eligible(tag, prereleases)) continue
      // Older standalone MathAgent releases use higher v2 tags in the same repository.
      // Rank only releases that could supply a desktop manifest or installer.
      if (Array.isArray(release.assets) && !release.assets.some(file => {
        const { name } = record(file)
        return name === 'latest.json' || (typeof name === 'string' && /^modus[-_.]/i.test(name))
      })) continue
      if (compareModusVersions(tag, best?.tag ?? manifest?.version ?? current) > 0) best = { tag, release }
    }
    if (best && compareModusVersions(best.tag, current) > 0) {
      manifest = await apiManifest(client, repo, best.release, best.tag)
    }
  }
  if (manifest && compareModusVersions(manifest.version, current) > 0) return manifest
}
