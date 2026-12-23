import { stringify as toml } from 'smol-toml'
import { stringify as yaml } from 'yaml'
import { MCP_COMPATIBILITY_ALIAS as name, type ConfigFormat, type McpHubStatus } from '@modus/shared'

/** The formatter only accepts public status, never a SecretStore or the live credential. */
export function mcpSnippet(
  format: ConfigFormat, transport: 'stdio' | 'http', status: McpHubStatus, args: string[] = [],
) {
  const { http, stdioCommand: command } = status
  const url = `http://${http.host}:${http.port}${http.path}`
  const headers = { Authorization: 'Bearer <YOUR_TOKEN>' }
  const stdio = { command, args }
  if (format === 'toml') {
    const entry = transport === 'stdio' ? stdio : { url, ...(http.hasBearerToken && { http_headers: headers }) }
    return toml({ mcp_servers: { [name]: entry } })
  }
  const entry = transport === 'stdio' ? stdio : { type: 'http', url, ...(http.hasBearerToken && { headers }) }
  const config = { mcpServers: { [name]: entry } }
  return format === 'yaml' ? yaml(config, { lineWidth: 0 }) : JSON.stringify(config, null, 2) + '\n'
}
