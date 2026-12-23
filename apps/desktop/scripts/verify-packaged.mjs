import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { access, mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { verifyStdio } from '../../../packages/mcp-server/scripts/verify-stdio.mjs'

const { values } = parseArgs({ options: { dir: { type: 'string' } } })
const release = resolve(values.dir ?? join(import.meta.dirname, '../../../dist/release'))
const mac = process.platform === 'darwin'
if (!mac && process.platform !== 'win32') throw new Error('Run on Windows or macOS')
const app = mac
  ? join(release, process.arch === 'arm64' ? 'mac-arm64' : 'mac', 'Modus.app')
  : join(release, 'win-unpacked')
const executable = join(app, mac ? 'Contents/MacOS/Modus' : 'Modus.exe')
const resources = join(app, mac ? 'Contents/Resources' : 'resources')
const launcher = join(resources, 'mcp-server/bin', mac ? 'modus-mcp' : 'modus-mcp.cmd')
for (const file of [executable, launcher, join(resources, 'app.asar'), join(resources, 'mathagent-kit/bin/mcp_entry.py')]) {
  await access(file)
}

if (mac) {
  execFileSync('codesign', ['--verify', '--deep', '--strict', app], { stdio: 'inherit' })
  const signature = spawnSync('codesign', ['--display', '--verbose=4', app], { encoding: 'utf8' })
  assert.equal(signature.status, 0, signature.stderr)
  assert.match(signature.stderr, /Signature=adhoc/)
}

const home = await mkdtemp(join(tmpdir(), 'modus-packaged-'))
try {
  const env = { ...process.env }
  for (const key of ['ELECTRON_RUN_AS_NODE', 'MODUS_KIT_ROOT', 'MODUS_NODE', 'MODUS_DATA_DIR', 'MODUS_SCREENSHOTS',
    'MATHAGENT_CONFIG', 'MATHAGENT_CONFIG_DIR', 'MATHAGENT_KIT_ROOT', 'NODE_PATH', 'NODE_OPTIONS', 'PYTHONPATH']) {
    delete env[key]
  }
  const options = { cwd: home, windowsHide: true, timeout: 120_000, stdio: 'inherit' }
  // Exercise the actual ASAR and resource paths under Electron's Node engine
  // before the independent stdio and native Chromium checks.
  execFileSync(executable, [join(import.meta.dirname, '../test-bundle.mjs'), '--packaged', '--smoke-test'], {
    ...options, env: { ...env, ELECTRON_RUN_AS_NODE: '1' },
  })
  await verifyStdio(launcher, home)
  execFileSync(executable, ['--smoke-test'], { ...options, env })
  console.log(`Packaged Modus smoke passed (${executable})`)
} finally {
  await rm(home, { recursive: true, force: true, maxRetries: 3 })
}
