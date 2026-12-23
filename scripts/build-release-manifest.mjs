import { createHash } from 'node:crypto'
import { createReadStream } from 'node:fs'
import { mkdtemp, readdir, readFile, rename, rm, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'

const root = fileURLToPath(new URL('../', import.meta.url))
const pkg = JSON.parse(await readFile(join(root, 'package.json'), 'utf8'))
const { values } = parseArgs({
  options: {
    dir: { type: 'string', default: join(root, 'dist', 'release') },
    version: { type: 'string', default: pkg.displayVersion },
    semver: { type: 'string', default: pkg.version },
    repo: { type: 'string', default: pkg.repository.replace(/^github:/, '') },
    tag: { type: 'string' },
    'notes-file': { type: 'string', default: join(root, 'CHANGELOG.md') },
    help: { type: 'boolean', short: 'h' },
  },
})

if (values.help) {
  console.log('Usage: node scripts/build-release-manifest.mjs [--dir dist/release] ' +
    '[--version ' + pkg.displayVersion + '] [--semver ' + pkg.version + '] ' +
    '[--repo owner/repository] [--tag ' + pkg.displayVersion + '] [--notes-file CHANGELOG.md]')
  process.exit(0)
}

const { dir, version, semver, repo, tag = version } = values
// The updater checks each download URL against the manifest version and GitHub tag.
if (!/^[\w-]+\/[\w.-]+$/.test(repo) || /\/\.{1,2}$/.test(repo)) throw new Error('Invalid GitHub repository')
if (tag !== version) throw new Error('--tag must match --version')
const compact = /^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:(alpha|beta|rc)(0|[1-9]\d*))?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$/
const normalized = version.slice(1).replace(/^(\d+\.\d+\.\d+)(alpha|beta|rc)(\d+)/, '$1-$2.$3')
if (!compact.test(version) || normalized !== semver) {
  throw new Error('Invalid or mismatched --version and --semver')
}

const targets = [
  { name: `Modus-Setup-${semver}-win-x64.exe`, platform: 'win32', arch: 'x64', kind: 'nsis' },
  { name: `Modus-${semver}-win-x64-portable.zip`, platform: 'win32', arch: 'x64', kind: 'portable' },
  { name: `Modus-${semver}-mac-x64.dmg`, platform: 'darwin', arch: 'x64', kind: 'dmg' },
  { name: `Modus-${semver}-mac-arm64.dmg`, platform: 'darwin', arch: 'arm64', kind: 'dmg' },
  { name: `mathagent-modeling-kit-universal-${version}.zip`, platform: 'universal', arch: 'any', kind: 'companion' },
]
targets.sort((a, b) => a.name < b.name ? -1 : a.name > b.name ? 1 : 0)

// Match case exactly even on Windows. Ignore sidecars, old releases and build intermediates.
const entries = await readdir(dir, { withFileTypes: true })
const files = new Set(entries.filter(entry => entry.isFile()).map(entry => entry.name))
for (const { name } of targets) {
  if (name.length > 200) throw new Error(`Release filename too long: ${name}`)
  if (!files.has(name)) throw new Error(`Missing release asset: ${name}`)
}
const releaseNotes = (await readFile(values['notes-file'], 'utf8')).trim()
const assets = []
for (const target of targets) {
  const hash = createHash('sha256')
  let size = 0
  for await (const chunk of createReadStream(join(dir, target.name))) {
    size += chunk.length
    hash.update(chunk)
  }
  if (!size || !Number.isSafeInteger(size)) throw new Error(`Invalid release asset size: ${target.name}`)
  const url = `https://github.com/${repo}/releases/download/${tag}/${target.name}`
  assets.push({ ...target, size, url, sha256: hash.digest('hex') })
}

const manifest = { version, semver, publishedAt: new Date().toISOString(), releaseNotes, assets }
const checksums = assets.map(asset => `${asset.sha256}  ${asset.name}\n`).join('')
const temp = await mkdtemp(join(dir, '.manifest-'))
try {
  await writeFile(join(temp, 'SHA256SUMS.txt'), checksums)
  await writeFile(join(temp, 'latest.json'), JSON.stringify(manifest, null, 2) + '\n')
  for (const name of ['SHA256SUMS.txt', 'latest.json']) await rename(join(temp, name), join(dir, name))
  console.log(`Wrote SHA256SUMS.txt and latest.json for ${version} (${assets.length} assets) in ${dir}`)
} finally {
  await rm(temp, { recursive: true, force: true })
}
