import { createHash } from 'node:crypto'
import { constants } from 'node:fs'
import { lstat, mkdir, mkdtemp, open, realpath, rename, rmdir, unlink } from 'node:fs/promises'
import { join, relative } from 'node:path'
import type { ReleaseAsset } from '@modus/shared'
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

export async function downloadFile(
  client: ReleaseClient, dataDir: string, asset: ReleaseAsset, signal: AbortSignal,
  progress: (downloaded: number, total: number) => void, verifying: () => void,
) {
  const root = join(dataDir, 'updates')
  await mkdir(root, { mode: 0o700, recursive: true })
  if (!(await lstat(root)).isDirectory()) throw new Error('Unsafe update directory')
  const directory = await mkdtemp(join(await realpath(root), 'release-'))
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
    return path
  } catch (error) {
    await unlink(temp).catch(() => {})
    await rmdir(directory).catch(() => {})
    throw error
  }
}
