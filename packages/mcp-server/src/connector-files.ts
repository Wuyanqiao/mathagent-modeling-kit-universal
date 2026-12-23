import { randomUUID } from 'node:crypto'
import { link, lstat, mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises'
import { dirname, isAbsolute, join, relative, sep } from 'node:path'

/** Do not follow a symlink or a Windows junction out of the selected home. */
export async function inspectPath(root: string, path: string) {
  const rel = relative(root, path)
  if (isAbsolute(rel) || rel.split(sep).includes('..')) throw new Error('Invalid connector path')
  let current = root
  let stat
  for (const part of rel.split(sep)) {
    current = join(current, part)
    try { stat = await lstat(current) } catch (error) {
      if ((error as NodeJS.ErrnoException).code === 'ENOENT') return undefined
      throw error
    }
    if (stat.isSymbolicLink()) throw new Error('Refusing to follow a connector symlink')
  }
  return stat
}

export async function readOptional(root: string, path: string) {
  const stat = await inspectPath(root, path)
  if (!stat) return undefined
  if (!stat.isFile()) throw new Error('Expected a regular connector file')
  return readFile(path)
}

export function backupName(path: string) {
  const today = new Date()
  const stamp = [today.getFullYear(), today.getMonth() + 1, today.getDate()]
    .map(n => String(n).padStart(2, '0')).join('')
  return path + '.before-modus-' + stamp + '.bak'
}

/** Publish only complete files. An exclusive link keeps the first backup of the day intact. */
export async function atomicWrite(path: string, data: Buffer | string, backup = false) {
  await mkdir(dirname(path), { recursive: true, mode: 0o700 })
  const temp = path + '.' + randomUUID() + '.tmp'
  try {
    await writeFile(temp, data, { flag: 'wx', mode: 0o600, flush: true })
    if (backup) {
      try { await link(temp, path) } catch (error) {
        if ((error as NodeJS.ErrnoException).code !== 'EEXIST' || !(await lstat(path)).isFile()) throw error
      }
    } else {
      await rename(temp, path)
    }
  } finally {
    await rm(temp, { force: true })
  }
}
