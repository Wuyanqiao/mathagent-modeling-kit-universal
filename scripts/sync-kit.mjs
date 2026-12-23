import { createHash } from 'node:crypto'
import {
  copyFileSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync,
  readdirSync, realpathSync, renameSync, rmSync, writeFileSync,
} from 'node:fs'
import { extname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { embedded, root, workspace, workspaceSource } from './kit/paths.mjs'

const source = realpathSync(resolve(process.argv[2] ?? join(root, '../mathagent-MCP/mathagent-modeling-kit')))
const packages = join(root, 'packages')
mkdirSync(packages, { recursive: true })
function contains(parent, child) {
  const path = relative(parent, child)
  return !isAbsolute(path) && path !== '..' && !path.startsWith('..' + sep)
}

if (realpathSync(packages) !== packages || (existsSync(embedded) && lstatSync(embedded).isSymbolicLink())
    || contains(source, packages) || contains(packages, source)) {
  throw new Error('Source and destination must be separate, non-overlapping directories.')
}

const ignored = new Set([
  'runtime', '.git', '.pytest_cache', '.playwright-cli', '__pycache__', '.mh',
  '.venv', 'venv', '.ruff_cache', '.mypy_cache', '.DS_Store', 'Thumbs.db', 'desktop.ini',
  'external_kb', 'local_kb', 'private_kb', 'engineering-archive', 'config.toml',
  'credentials.json', 'secrets.json', '.env',
])
const latex = 'templates/latex/'
const fonts = new Map()
let files = 0

function copyKit(stage, directory = '') {
  for (const entry of readdirSync(join(source, directory), { withFileTypes: true })) {
    const name = entry.name
    const path = directory + name
    if (ignored.has(name) || name.startsWith('.env.') || /\.(py[co]|egg-info)$/.test(name)
        || path === 'vendor/archive' || path === 'build' || path === 'dist'
        || name.includes('.local-kb.') || path.endsWith('support/private')) continue
    const from = join(source, path)
    const to = join(stage, path)
    if (entry.isDirectory()) {
      mkdirSync(to)
      copyKit(stage, path + '/')
    } else if (entry.isFile()) {
      files++
      if (path.startsWith(latex) && /\.(tt[fc]|ot[fc])$/i.test(name)) {
        const hash = createHash('sha256').update(readFileSync(from)).digest('hex')
        if (!fonts.has(hash)) fonts.set(hash, [])
        fonts.get(hash).push(path.slice(latex.length))
      } else {
        copyFileSync(from, to)
      }
    } else {
      throw new Error('Refusing to follow a link or special file: ' + path)
    }
  }
}

function poolFonts(stage) {
  const pool = join(stage, latex, '_shared_fonts')
  mkdirSync(pool)
  const manifest = {}
  let saved = 0
  let shared = 0
  for (const sha256 of [...fonts.keys()].sort()) {
    const names = fonts.get(sha256)
    names.sort()
    const original = join(source, latex, names[0])
    if (names.length === 1) {
      copyFileSync(original, join(stage, latex, names[0]))
      continue
    }
    const filename = sha256 + extname(names[0]).toLowerCase()
    copyFileSync(original, join(pool, filename))
    for (const name of names) manifest[name] = { sha256, filename }
    saved += (names.length - 1) * lstatSync(original).size
    shared++
  }
  writeFileSync(join(pool, 'font_manifest.json'), JSON.stringify(manifest, null, 2) + '\n')
  return { files, fontPaths: Object.keys(manifest).length, sharedFonts: shared, bytesSaved: saved }
}

// Build beside the target. A failed copy or an upstream change leaves the last kit intact.
const patched = workspaceSource(source)
const temp = mkdtempSync(join(packages, '.sync-kit-'))
const stage = join(temp, 'new')
const backup = join(temp, 'previous')
let keepBackup = false
try {
  mkdirSync(stage)
  copyKit(stage)
  const stats = poolFonts(stage)
  writeFileSync(join(stage, workspace), patched)
  copyFileSync(new URL('./kit/template_fonts.py', import.meta.url), join(stage, 'src/mathagent_kit/template_fonts.py'))
  if (existsSync(embedded)) renameSync(embedded, backup)
  try {
    renameSync(stage, embedded)
  } catch (error) {
    if (existsSync(backup)) {
      keepBackup = true
      renameSync(backup, embedded)
      keepBackup = false
    }
    throw error
  }
  console.log(JSON.stringify(stats, null, 2))
} finally {
  if (!keepBackup) rmSync(temp, { recursive: true, force: true, maxRetries: 3 })
}
