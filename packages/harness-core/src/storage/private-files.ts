import { randomUUID } from 'node:crypto'
import {
  existsSync, lstatSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, statSync, writeFileSync,
} from 'node:fs'
import { homedir, tmpdir } from 'node:os'
import { dirname, isAbsolute, relative, resolve, sep } from 'node:path'

export function readOptional(path: string): Buffer | undefined {
  try {
    return readFileSync(path)
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return undefined
    throw error
  }
}

const privateRoots = [
  '.modus', '.mathagent', 'AppData/Roaming', 'AppData/Local', 'Library/Application Support', '.config',
]

function contains(root: string, path: string): boolean {
  const part = relative(root, path)
  return !isAbsolute(part) && part !== '..' && !part.startsWith('..' + sep)
}

function sameDirectory(a: string, b: string): boolean {
  if (relative(a, b) === '') return true
  // Windows TEMP can use a short (8.3) spelling of the profile directory.
  const left = statSync(a, { bigint: true, throwIfNoEntry: false })
  const right = statSync(b, { bigint: true, throwIfNoEntry: false })
  return !!left?.ino && left.ino === right?.ino && left.dev === right.dev
}

function isHomeDotfilesRepo(repo: string, parent: string, homeDir: string): boolean {
  if (privateRoots.some(root => contains(resolve(repo, root), parent)) && sameDirectory(repo, homeDir)) {
    return true
  }
  // A temporary home below the system temp root must still enforce its own Git boundaries.
  const temp = tmpdir()
  return contains(repo, temp) && contains(temp, parent) &&
    (sameDirectory(repo, homeDir) || sameDirectory(repo, homedir()))
}

/** Check the logical path and the destination of any junction, including directories yet to be created. */
export function ensurePrivatePath(path: string, homeDir = homedir()): void {
  if (lstatSync(path, { throwIfNoEntry: false })?.isSymbolicLink()) {
    throw new Error('Refusing to use a symlink as a private file')
  }
  const parent = dirname(resolve(path))
  let existing = parent
  while (!existsSync(existing) && existing !== dirname(existing)) existing = dirname(existing)
  const physical = resolve(realpathSync(existing), relative(existing, parent))
  for (const start of new Set([parent, physical])) {
    for (let dir = start; ; dir = dirname(dir)) {
      if (existsSync(resolve(dir, '.mh')) ||
        (existsSync(resolve(dir, '.git')) && !isHomeDotfilesRepo(dir, start, homeDir))) {
        throw new Error('Private files cannot be stored inside a Git repository or modeling workspace')
      }
      if (dir === dirname(dir)) break
    }
  }
  mkdirSync(parent, { recursive: true, mode: 0o700 })
}

/** A crash leaves either the complete old file or the complete replacement. */
export function writePrivate(path: string, data: string | Uint8Array, homeDir?: string): void {
  ensurePrivatePath(path, homeDir)
  const temporary = path + '.' + randomUUID() + '.tmp'
  try {
    writeFileSync(temporary, data, { flag: 'wx', mode: 0o600, flush: true })
    renameSync(temporary, path)
  } finally {
    rmSync(temporary, { force: true })
  }
}
