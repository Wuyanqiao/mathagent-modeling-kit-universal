import { createHash } from 'node:crypto'
import { constants } from 'node:fs'
import { lstat, mkdir, mkdtemp, open, readdir, realpath, rename, rmdir, unlink } from 'node:fs/promises'
import { basename, dirname, join, relative } from 'node:path'
import { compareModusVersions, type ReleaseAsset } from '@modus/shared'
import type { ReleaseClient } from './client'

export async function verifyFile(path: string, asset: ReleaseAsset, signal: AbortSignal) {
  signal.throwIfAborted()
  if (relative(path, await realpath(path)) || !(await lstat(path)).isFile()) {
    throw new Error('Update path changed or is not a regular file')
  }
  const file = await open(path, constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0))
  try {
    const stats = await file.stat()
    if (stats.size !== asset.size || !stats.isFile() || stats.nlink !== 1) throw new Error('Invalid update file or size')
    const hash = createHash('sha256')
    for await (const chunk of file.createReadStream({ autoClose: false, signal })) hash.update(chunk)
    signal.throwIfAborted()
    if (hash.digest('hex') !== asset.sha256) throw new Error('Update SHA-256 mismatch')
  } finally {
    await file.close()
  }
}

function installerVersion(name: string) {
  return /^Modus-(?:Setup-)?(v?\d+\.\d+\.\d+.*?)-(?:win-x64\.exe|mac-(?:arm64|x64)\.dmg)$/i.exec(name)?.[1]
}

/** Include the per-download directories created by earlier releases. Never recurse through links. */
async function installerCache(root: string, name: string, signal: AbortSignal) {
  const paths: string[] = []
  const directories = [root]
  const target = installerVersion(name)
  for (const directory of directories) {
    signal.throwIfAborted()
    if (directory !== root && await realpath(directory).catch(() => '') !== directory) continue
    for (const entry of await readdir(directory, { withFileTypes: true }).catch(() => [])) {
      const path = join(directory, entry.name)
      if (directory === root && entry.isDirectory() && /^release-[a-z0-9_-]+$/i.test(entry.name)) {
        directories.push(path)
      } else if (entry.isFile()) {
        if (entry.name === name || (directory !== root && entry.name === 'download.part')) {
          paths.push(path)
          continue
        }
        const version = installerVersion(entry.name)
        if (version && target) {
          try {
            if (compareModusVersions(version, target) < 0) paths.push(path)
          } catch { /* Keep unrecognized files. */ }
        }
      }
    }
  }
  return paths
}

/** A failed replacement must leave the last good installer intact. Only prune after verification. */
async function pruneCache(paths: string[], keep: string, root: string) {
  for (const path of paths) {
    if (path === keep) continue
    try {
      if (relative(path, await realpath(path))) continue
      const stats = await lstat(path)
      if (!stats.isFile() || stats.nlink !== 1) continue
      // Another instance may still be writing a partial download.
      if (basename(path) === 'download.part' && Date.now() - stats.mtimeMs < 24 * 60 * 60 * 1000) continue
      await unlink(path)
      if (dirname(path) !== root) await rmdir(dirname(path))
    } catch { /* In-use files and nonempty directories are safe to leave for the next check. */ }
  }
}

export async function downloadFile(
  client: ReleaseClient, dataDir: string, asset: ReleaseAsset, signal: AbortSignal,
  progress: (downloaded: number, total: number) => void, verifying: () => void,
) {
  const updates = join(dataDir, 'updates')
  await mkdir(updates, { mode: 0o700, recursive: true })
  if (!(await lstat(updates)).isDirectory()) throw new Error('Unsafe update directory')
  const root = await realpath(updates)
  const cache = asset.kind === 'portable' ? [] : await installerCache(root, asset.name, signal)
  for (const path of cache) {
    if (basename(path) !== asset.name) continue
    verifying()
    try {
      await verifyFile(path, asset, signal)
    } catch {
      signal.throwIfAborted()
      continue
    }
    await pruneCache(cache, path, root)
    return path
  }
  signal.throwIfAborted()
  const directory = await mkdtemp(join(root, 'release-'))
  const temp = join(directory, 'download.part')
  const path = join(directory, asset.name)
  try {
    const file = await open(temp, 'wx', 0o600)
    try {
      let size = 0
      let lastEvent = -Infinity
      progress(size, asset.size)
      for await (const chunk of client.bytes(asset.url, asset.size)) {
        await file.writeFile(chunk)
        size += chunk.byteLength
        // Limit IPC traffic to ten updates per second, plus the first and last chunks.
        const now = performance.now()
        if (now - lastEvent >= 100 || size === asset.size) {
          lastEvent = now
          progress(size, asset.size)
        }
      }
      await file.sync()
    } finally {
      await file.close()
    }
    verifying()
    await verifyFile(temp, asset, signal)
    signal.throwIfAborted()
    await rename(temp, path)
    await pruneCache(cache, path, root)
    return path
  } catch (error) {
    await unlink(temp).catch(() => {})
    await rmdir(directory).catch(() => {})
    throw error
  }
}
