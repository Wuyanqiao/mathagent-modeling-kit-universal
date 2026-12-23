import { join } from 'node:path'
import { ModusHarness, type HarnessOptions } from '@modus/harness-core'
import { createMcpHubPlugin, locateMcpFiles, type McpHubOptions } from '@modus/mcp-server'

export { MODUS_VERSION } from '@modus/shared'

/** Desktop composition root. Keep harness-core usable without a listening MCP service. */
export async function createDesktopHarness(options: HarnessOptions & { mcp?: McpHubOptions } = {}) {
  const { mcp, ...harnessOptions } = options
  const kitDir = mcp?.kitRoot ?? options.kitDir ?? process.env.MODUS_KIT_ROOT ?? locateMcpFiles().kitRoot
  const dataDir = options.dataDir ?? (mcp?.homeDir ? join(mcp.homeDir, '.modus') : process.env.MODUS_DATA_DIR)
  const configPath = options.configPath ?? (mcp?.homeDir ? join(mcp.homeDir, '.mathagent/config.toml') : process.env.MATHAGENT_CONFIG)
  const pythonPath = options.pythonPath ?? process.env.MODUS_PYTHON
  const harness = await ModusHarness.create({
    ...harnessOptions, kitDir, ...(configPath && { configPath }), ...(dataDir && { dataDir }), ...(pythonPath && { pythonPath }),
  })
  try {
    await harness.enablePlugin(createMcpHubPlugin(mcp))
    harness.ctx.options.cliMcp ??= harness.ctx.mcpHub.stdio()
    return harness
  } catch (error) {
    await harness.dispose()
    throw error
  }
}
