import {
  existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, symlinkSync, writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { parse as toml } from 'smol-toml'
import { parse as yaml } from 'yaml'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { EXTERNAL_AGENTS, MODUS_VERSION } from '@modus/shared'
import { AgentConnectors } from '../connectors'

const server = 'mathagent-modeling'
const skill = 'math-modeling-orchestrator'
const guide = 'modules/analysis/GUIDE.md'
let root: string, home: string, kit: string, source: string, command: string
let service: AgentConnectors

function write(path: string, text: string) {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, text)
  return path
}
function read(path: string) { return readFileSync(path, 'utf8') }
function backups(path: string) {
  return readdirSync(dirname(path)).filter(f => f.startsWith(basename(path) + '.before-modus-'))
}

beforeEach(() => {
  root = mkdtempSync(join(tmpdir(), 'modus-connectors-'))
  home = join(root, 'home')
  mkdirSync(home)
  kit = join(root, 'fixture')
  source = join(kit, 'skills/pack-modeling-core', skill)
  write(join(source, 'SKILL.md'), 'entry')
  write(join(source, guide), 'analysis')
  write(join(source, 'references/full-workflow.md'), 'full')
  command = join(root, "应用 Modus's", 'modus-mcp')
  service = new AgentConnectors({ homeDir: home, kitRoot: kit, launcherPath: command })
})
afterEach(() => {
  if (dirname(root) === tmpdir() && basename(root).startsWith('modus-connectors-')) {
    rmSync(root, { recursive: true, force: true })
  }
})

it('detects each agent without writing and never creates an absent agent home', async () => {
  const initial = await service.connectors()
  expect(initial.map(x => x.agent)).toEqual(EXTERNAL_AGENTS)
  expect(initial.filter(x => x.detected).map(x => x.agent)).toEqual(['agents-skills'])
  for (const agent of EXTERNAL_AGENTS) {
    const { connector } = await service.connect(agent, agent === 'agents-skills' ? 'check' : 'connect')
    expect(connector.status).toBe(agent === 'agents-skills' ? 'not_connected' : 'not_installed')
  }
  expect(readdirSync(home)).toEqual([])
  for (const folder of ['.codex', '.claude', '.gemini/antigravity', '.cursor', '.dsh']) {
    mkdirSync(join(home, folder), { recursive: true })
  }
  const before = readdirSync(home, { recursive: true })
  expect((await service.connectors()).every(x => x.detected && x.status === 'not_connected')).toBe(true)
  await service.connect('dsh', 'connect')
  expect(readdirSync(home, { recursive: true })).toEqual(before)
})

describe.each([
  ['claude-code', '.claude.json', '.claude/skills'],
  ['antigravity', '.gemini/config/mcp_config.json', '.gemini/config/skills'],
  ['cursor', '.cursor/mcp.json', '.cursor/skills-cursor'],
] as const)('%s JSON', (agent, file, skills) => {
  it('preserves unrelated data, keeps the first backup and avoids redundant changes', async () => {
    const original = { projects: { demo: true }, mcpServers: { other: { command: 'custom' } } }
    const bytes = '\uFEFF' + JSON.stringify(original) + '\r\n'
    const path = write(join(home, file), bytes)
    const sibling = write(join(home, skills, 'mine/SKILL.md'), 'mine')
    const parse = () => JSON.parse(read(path).slice(1))
    const { connector, backupPath } = await service.connect(agent, 'connect')
    expect(connector).toMatchObject({
      agent, detected: true, status: 'connected', installedVersion: MODUS_VERSION,
      configPath: path, skillPath: join(home, skills, skill),
    })
    expect(backupPath).toMatch(/\.before-modus-\d{8}\.bak$/)
    expect(read(backupPath!)).toBe(bytes)
    expect(read(path)).toContain('\r\n')
    expect(parse()).toMatchObject(original)
    expect(parse().mcpServers[server]).toEqual({ command, args: [] })
    expect(read(join(connector.skillPath!, guide))).toBe('analysis')
    const modified = () => [statSync(path).mtimeMs, statSync(join(connector.skillPath!, 'SKILL.md')).mtimeMs]
    const saved = modified()
    for (const action of ['check', 'connect', 'update'] as const) {
      expect(await service.connect(agent, action)).toEqual({ connector })
      expect(modified()).toEqual(saved)
    }
    expect((await service.connect(agent, 'disconnect')).connector.status).toBe('not_connected')
    expect(parse()).toEqual(original)
    expect(backups(path)).toEqual([basename(backupPath!)])
    expect(read(backupPath!)).toBe(bytes)
    expect(read(sibling)).toBe('mine')
    expect(existsSync(connector.skillPath!)).toBe(false)
    expect((await service.connect(agent, 'disconnect')).backupPath).toBeUndefined()
  })
})

it('detects launcher, argument and nested skill drift independently, and supports legacy actions', async () => {
  mkdirSync(join(home, '.claude'))
  const { connector: initial } = await service.connect('claude-code', 'install')
  const path = initial.configPath!
  expect(backups(path)).toEqual([])
  const check = async () => (await service.connect('claude-code', 'check')).connector.status
  for (const patch of [{ command: 'old' }, { args: ['stale'] }, { disabled: true }]) {
    const data = JSON.parse(read(path))
    Object.assign(data.mcpServers[server], patch)
    write(path, JSON.stringify(data))
    expect(await check()).toBe('outdated')
    expect((await service.connect('claude-code', 'upgrade')).connector.status).toBe('connected')
  }
  write(join(initial.skillPath!, guide), 'local edit')
  expect(await check()).toBe('outdated')
  const saved = statSync(path).mtimeMs
  const { backupPath } = await service.connect('claude-code', 'update')
  expect(read(join(backupPath!, guide))).toBe('local edit')
  expect(read(join(initial.skillPath!, guide))).toBe('analysis')
  expect(statSync(path).mtimeMs).toBe(saved)
  rmSync(join(initial.skillPath!, 'SKILL.md'))
  expect(await check()).toBe('outdated')
  await service.connect('claude-code', 'update')
  expect(await check()).toBe('connected')
  expect((await service.connect('claude-code', 'uninstall')).connector.status).toBe('not_connected')
})

it('upgrades the Codex kit block without touching multiline strings, neighbouring tables or comments', async () => {
  const prefix = [
    '# personal settings', 'prompt = """', '[mcp_servers.mathagent-modeling]', 'keep this text', '"""',
    '[mcp_servers.mine]', 'command = "mine" # saved', '',
  ].join('\n')
  const suffix = '[projects.demo]\ntrust_level = "trusted"\n'
  const old = [
    '# BEGIN mathagent-modeling MCP', '[mcp_servers."mathagent-modeling"]', 'command = "python"',
    'args = [', '  "old.py",', ']', '[mcp_servers.mathagent-modeling.env]', 'PYTHONPATH = "old"',
    '# END mathagent-modeling MCP', '',
  ].join('\n')
  const config = write(join(home, '.codex/config.toml'), prefix + old + suffix)
  const args = ['--kit-root', kit]
  service = new AgentConnectors({ homeDir: home, launcherPath: command, launcherArgs: args, kitRoot: kit })
  expect((await service.connect('codex', 'check')).connector.status).toBe('outdated')
  const { connector, backupPath } = await service.connect('codex', 'update')
  expect(connector).toMatchObject({ status: 'connected', skillPath: join(home, '.agents/skills', skill) })
  expect(read(backupPath!)).toBe(prefix + old + suffix)
  expect(read(config)).toContain(prefix + suffix)
  expect(toml(read(config)).mcp_servers).toEqual({
    mine: { command: 'mine' }, [server]: { command, args, tool_timeout_sec: 300 },
  })
  await service.connect('codex', 'disconnect')
  expect(read(config)).toBe(prefix + suffix)
})

it.each([
  'mcp_servers = { mine = { command = "mine" }, mathagent-modeling = { command = "old#1" } } # keep',
  '[mcp_servers]\nmine = { command = "mine" }\nmathagent-modeling.command = "old#2" # keep',
  'mcp_servers.mine.command = "mine"\nmcp_servers.mathagent-modeling.command = "old#3" # keep',
])('recognizes inline and dotted TOML registrations in %s', async text => {
  const path = write(join(home, '.codex/config.toml'), text + '\n')
  await service.connect('codex', 'connect')
  expect(toml(read(path)).mcp_servers).toMatchObject({ [server]: { command }, mine: { command: 'mine' } })
  await service.connect('codex', 'disconnect')
  expect(toml(read(path)).mcp_servers).toEqual({ mine: { command: 'mine' } })
  expect(read(path)).toContain('# keep')
})

it('shares a single skill between Codex and the explicit universal registration', async () => {
  mkdirSync(join(home, '.codex'))
  const [universal, codex] = await Promise.all([
    service.connect('agents-skills', 'connect'), service.connect('codex', 'connect'),
  ])
  expect(universal.connector.skillPath).toBe(codex.connector.skillPath)
  expect(universal.connector.configPath).toBeUndefined()
  await service.connect('codex', 'disconnect')
  expect((await service.connect('agents-skills', 'check')).connector.status).toBe('connected')
  expect(read(join(codex.connector.skillPath!, 'SKILL.md'))).toBe('entry')
  await service.connect('agents-skills', 'disconnect')
  expect(existsSync(codex.connector.skillPath!)).toBe(false)
})

it('backs up and restores a same-name custom skill outside the discovery directory', async () => {
  const dest = join(home, '.agents/skills', skill)
  const custom = write(join(dest, 'SKILL.md'), 'personal')
  write(join(dest, '.mathagent-kit-owned.json'), '{invalid')
  await service.connect('agents-skills', 'disconnect')
  expect(read(custom)).toBe('personal')
  const { backupPath } = await service.connect('agents-skills', 'connect')
  expect(read(join(backupPath!, 'SKILL.md'))).toBe('personal')
  expect(readdirSync(dirname(dest))).toEqual([skill])
  write(join(source, 'SKILL.md'), 'next release')
  await service.connect('agents-skills', 'update')
  expect(read(custom)).toBe('next release')
  await service.connect('agents-skills', 'disconnect')
  expect(read(custom)).toBe('personal')
})

it('patches every existing dsh profile, removing only the matching plugin inside a shared insert', async () => {
  const a = '# my profile\n- insert:\n    - id: keep # my plugin\n    - id: mathagent-modeling-mcp\n      name: old\n'
  const first = write(join(home, '.dsh/profiles/desktop/cordis.patch.yml'), a)
  const second = write(join(home, '.dsh/profiles/unusual/cordis.patch.yml'), '')
  const third = write(join(home, '.dsh/profiles/acp/cordis.patch.yml'), '[]\n')
  const missing = join(home, '.dsh/profiles/web/cordis.patch.yml')
  mkdirSync(dirname(missing))
  const { connector } = await service.connect('dsh', 'connect')
  expect(connector.status).toBe('connected')
  expect(backups(missing)).toHaveLength(0)
  expect(yaml(read(missing))[0].insert[0].config.command).toBe(command)
  for (const file of [first, second, third]) {
    expect(backups(file)).toHaveLength(1)
    expect(yaml(read(file))[0].insert.at(-1)).toMatchObject({
      id: 'mathagent-modeling-mcp', name: '@deepseek-ai/dsh-mcp-client',
      config: { serverName: server, command, args: [], transport: 'stdio' },
    })
  }
  expect((await service.connect('dsh', 'connect')).backupPath).toBeUndefined()
  write(second, '[]')
  expect((await service.connect('dsh', 'check')).connector.status).toBe('outdated')
  await service.connect('dsh', 'update')
  await service.connect('dsh', 'disconnect')
  expect(yaml(read(first))).toEqual([{ insert: [{ id: 'keep' }] }])
  expect(read(first)).toContain('# my profile')
  expect(read(first)).toContain('# my plugin')
  expect(yaml(read(second))).toEqual([])
  expect(yaml(read(third))).toEqual([])
})

it('migrates kit YAML markers while preserving the user header and cleans up after removed profiles', async () => {
  const path = write(join(home, '.dsh/profiles/tui/cordis.patch.yml'), [
    '# my settings', '# BEGIN mathagent-modeling MCP', '- insert:', '    - id: mathagent-modeling-mcp',
    '      name: old', '# END mathagent-modeling MCP', '',
  ].join('\n'))
  await service.connect('dsh', 'update')
  await service.connect('dsh', 'disconnect')
  expect(read(path)).toContain('# my settings')
  expect(read(path)).not.toContain(server)
  const { connector } = await service.connect('dsh', 'connect')
  rmSync(path)
  expect((await service.connect('dsh', 'check')).connector.status).toBe('outdated')
  await service.connect('dsh', 'disconnect')
  expect(existsSync(connector.skillPath!)).toBe(false)
  expect(existsSync(path)).toBe(false)
})

it('rolls back earlier profile changes when the skill cannot be installed', async () => {
  const first = write(join(home, '.dsh/profiles/a/cordis.patch.yml'), '[]')
  const second = write(join(home, '.dsh/profiles/b/cordis.patch.yml'), '# notes\n[]')
  const dest = write(join(home, '.dsh/skills', skill, 'SKILL.md'), 'custom')
  write(join(home, '.dsh/_modus_backups'), 'occupied')
  await expect(service.connect('dsh', 'connect')).rejects.toThrow()
  expect(read(first)).toBe('[]')
  expect(read(second)).toBe('# notes\n[]')
  expect(read(dest)).toBe('custom')
  expect(readdirSync(home, { recursive: true, encoding: 'utf8' }).some(name => name.endsWith('.tmp'))).toBe(false)
})

it('preflights every profile and fails closed without exposing invalid configuration text', async () => {
  const first = write(join(home, '.dsh/profiles/a/cordis.patch.yml'), '[]')
  const last = write(join(home, '.dsh/profiles/z/cordis.patch.yml'), '- [sensitive-value')
  const cursor = write(join(home, '.cursor/mcp.json'), '{"mcpServers": ["sensitive-value"]}')
  const codex = write(join(home, '.codex/config.toml'), 'key = "sensitive-value')
  for (const agent of ['codex', 'cursor', 'dsh'] as const) {
    expect((await service.connect(agent, 'check')).connector.status).toBe('outdated')
    await expect(service.connect(agent, 'connect')).rejects.toThrow(/^Invalid (json|toml|yaml) agent configuration$/)
  }
  for (const file of [first, last, cursor, codex]) expect(backups(file)).toEqual([])
  expect(read(first)).toBe('[]')
  expect(existsSync(join(home, '.dsh/skills'))).toBe(false)
  expect(await service.connectors()).toHaveLength(EXTERNAL_AGENTS.length)
})

it('refuses a skill junction and will not write through a configuration symlink', async () => {
  const path = write(join(home, '.cursor/mcp.json'), '{}')
  const other = join(root, 'other')
  mkdirSync(other)
  symlinkSync(other, join(home, '.cursor/skills-cursor'), 'junction')
  symlinkSync(other, join(home, '.codex'), 'junction')
  for (const agent of ['cursor', 'codex'] as const) {
    await expect(service.connect(agent, 'connect')).rejects.toThrow(/symlink/)
  }
  expect(readdirSync(other)).toEqual([])
  expect(read(path)).toBe('{}')
})
