import { execFileSync } from 'node:child_process'
import { access, chmod } from 'node:fs/promises'
import { join } from 'node:path'

/** @param {import('electron-builder').AfterPackContext} context */
export default async function afterPack({ appOutDir, electronPlatformName }) {
  const mac = electronPlatformName === 'darwin'
  if (!mac && electronPlatformName !== 'win32') return

  const app = join(appOutDir, 'Modus.app')
  const resources = mac ? join(app, 'Contents/Resources') : join(appOutDir, 'resources')
  const launcher = mac ? 'mcp-server/bin/modus-mcp' : 'mcp-server/bin/modus-mcp.cmd'
  for (const file of [
    launcher, 'mcp-server/dist/cli.js', 'mcp-server/dist/package.json',
    'mathagent-kit/bin/mcp_entry.py', 'mathagent-kit/vendor/tools/docx-cn-engine/node_modules/docx/dist/index.cjs',
  ]) {
    await access(join(resources, file))
  }
  if (mac) {
    for (const script of [launcher, 'mathagent-kit/mma.sh', 'mathagent-kit/setup.sh']) {
      await chmod(join(resources, script), 0o755)
    }
    // Finish all bundle mutations before sealing the two architecture-specific apps.
    execFileSync('codesign', ['--force', '--deep', '--sign', '-', app], { stdio: 'inherit' })
    execFileSync('codesign', ['--verify', '--deep', '--strict', app], { stdio: 'inherit' })
  }
}
