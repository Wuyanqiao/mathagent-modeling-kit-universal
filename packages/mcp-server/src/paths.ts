import { existsSync } from 'node:fs'
import { homedir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const packageRoot = fileURLToPath(new URL('../', import.meta.url))
export const launcherName = process.platform === 'win32' ? 'modus-mcp.cmd' : 'modus-mcp'

/** Electron extraResources live outside app.asar. The CLI also runs under standalone Node. */
export function locateMcpFiles(resourcesPath = (process as NodeJS.Process & { resourcesPath?: string }).resourcesPath) {
  const roots = [
    ...(resourcesPath ? [resourcesPath, join(resourcesPath, 'packages')] : []),
    resolve(packageRoot, '..'), packageRoot,
  ]
  const kitRoot = roots.map(dir => join(dir, 'mathagent-kit'))
    .find(dir => existsSync(join(dir, 'bin', 'mcp_entry.py'))) ?? resolve(packageRoot, '../mathagent-kit')
  const launcherPath = roots.map(dir => join(dir, 'mcp-server', 'bin', launcherName))
    .find(existsSync) ?? join(packageRoot, 'bin', launcherName)
  return { kitRoot, launcherPath }
}

export function resolveCliOptions(values: Record<string, string | undefined>, env = process.env) {
  const kitDir = resolve(values['kit-root'] ?? env.MODUS_KIT_ROOT ?? locateMcpFiles().kitRoot)
  if (!existsSync(join(kitDir, 'bin', 'mcp_entry.py'))) {
    throw new Error(`Missing bin/mcp_entry.py under ${kitDir}. Set --kit-root or MODUS_KIT_ROOT.`)
  }
  const python = values.python ?? env.MODUS_PYTHON
  const configDir = env.MATHAGENT_CONFIG_DIR ?? join(homedir(), '.mathagent')
  return {
    kitDir,
    dataDir: resolve(values['data-dir'] ?? env.MODUS_DATA_DIR ?? join(homedir(), '.modus')),
    configPath: resolve(values['config-path'] ?? env.MATHAGENT_CONFIG ?? join(configDir, 'config.toml')),
    nodePath: process.execPath,
    ...(python && { pythonPath: /[\\/]/.test(python) ? resolve(python) : python }),
  }
}
