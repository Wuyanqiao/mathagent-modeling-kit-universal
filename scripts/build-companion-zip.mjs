import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { createReadStream, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { embedded, root, workspaceSource } from './kit/paths.mjs'

const { displayVersion } = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))
const filename = `mathagent-modeling-kit-universal-${displayVersion}.zip`
const release = join(root, 'dist', 'release')
mkdirSync(release, { recursive: true })
const temp = mkdtempSync(join(release, '.companion-'))
try {
  // Use the kit's own Python release guard and stdlib ZIP implementation.
  const zip = join(temp, filename)
  const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')
  const result = spawnSync(python, ['-B', join(root, 'scripts/kit/companion.py'), embedded, zip], {
    input: workspaceSource(embedded, { standalone: true }),
    stdio: ['pipe', 'inherit', 'inherit'],
    windowsHide: true,
  })
  if (result.error) throw result.error
  if (result.status !== 0) throw new Error('Companion ZIP build failed')

  const hash = createHash('sha256')
  for await (const chunk of createReadStream(zip)) hash.update(chunk)
  const checksum = hash.digest('hex') + '  ' + filename + '\n'
  writeFileSync(zip + '.sha256', checksum)
  renameSync(zip, join(release, filename))
  renameSync(zip + '.sha256', join(release, filename + '.sha256'))
  console.log(checksum.trimEnd())
} finally {
  rmSync(temp, { recursive: true, force: true })
}
