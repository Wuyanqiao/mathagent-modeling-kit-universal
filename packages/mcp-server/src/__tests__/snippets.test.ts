import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { parse as parseToml } from 'smol-toml'
import { parse as parseYaml } from 'yaml'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { MemorySecretStore, ModusHarness } from '@modus/harness-core'
import { MCP_COMPATIBILITY_ALIAS, type ModusApi } from '@modus/shared'
import { createMcpHubPlugin, locateMcpFiles } from '../index'

const token = 'sensitive-placeholder-test'
const http = { enabled: false, host: '127.0.0.1', port: 17420, path: '/mcp' } as const
let home: string
let harness: ModusHarness
let api: ModusApi['mcp']
let launcherPath: string

beforeEach(async () => {
  home = mkdtempSync(join(tmpdir(), 'modus-snippet-'))
  launcherPath = join(home, "应用 Modus's", 'bin', 'modus-mcp')
  harness = await ModusHarness.create({
    dataDir: join(home, 'profile'), configPath: join(home, '.mathagent/config.toml'), secretStore: new MemorySecretStore(),
  })
  await harness.enablePlugin(createMcpHubPlugin({ homeDir: home, launcherPath }))
  api = harness.ctx.mcpHub
})

afterEach(async () => {
  await harness?.dispose()
  if (dirname(home) === tmpdir() && basename(home).startsWith('modus-snippet-')) {
    rmSync(home, { recursive: true, force: true, maxRetries: 3 })
  }
})

describe.each(['json', 'toml', 'yaml'] as const)('%s', format => {
  async function entry(transport: 'http' | 'stdio') {
    const text = await api.snippet(format, transport)
    expect(text).not.toContain(token)
    const config = format === 'toml' ? parseToml(text) : format === 'yaml' ? parseYaml(text) : JSON.parse(text)
    return config[format === 'toml' ? 'mcp_servers' : 'mcpServers'][MCP_COMPATIBILITY_ALIAS]
  }
  it('round-trips stdio paths and arguments without credentials', async () => {
    await api.configure(http, { action: 'set', value: token })
    expect(await entry('stdio')).toEqual({ command: launcherPath, args: ['--data-dir', join(home, 'profile')] })
  })
  it('adds a copyable HTTP placeholder only when authentication is enabled', async () => {
    const url = 'http://127.0.0.1:17420/mcp'
    const key = format === 'toml' ? 'http_headers' : 'headers'
    expect(await entry('http')).toMatchObject({ url })
    expect(await entry('http')).not.toHaveProperty(key)
    await api.configure(http, { action: 'set', value: token })
    expect(await entry('http')).toMatchObject({ url, [key]: { Authorization: 'Bearer <YOUR_TOKEN>' } })
    await api.configure(http, { action: 'clear' })
    expect(await entry('http')).not.toHaveProperty(key)
  })
})

it('uses the same command for one-click setup and installs the real embedded skill', async () => {
  mkdirSync(join(home, '.cursor'))
  const agents = await api.connectors()
  expect(agents.find(row => row.agent === 'cursor')).toMatchObject({ detected: true, status: 'not_connected' })
  const { connector } = await api.connect('cursor', 'connect')
  expect(connector.status).toBe('connected')
  expect(JSON.parse(readFileSync(connector.configPath!, 'utf8'))).toEqual(JSON.parse(await api.snippet('json', 'stdio')))
  const skill = join(locateMcpFiles().kitRoot, 'skills/pack-modeling-core/math-modeling-orchestrator')
  expect(readFileSync(join(connector.skillPath!, 'SKILL.md'))).toEqual(readFileSync(join(skill, 'SKILL.md')))
  expect((await api.connect('cursor', 'disconnect')).connector.status).toBe('not_connected')
})
