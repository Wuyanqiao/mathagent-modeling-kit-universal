import { readdir, rm } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import {
  EXTERNAL_AGENTS, type AgentConnector, type ConfigFormat, type ConnectorAction, type ExternalAgent, type ModusApi,
} from '@modus/shared'
import { inspectConfig, type Launcher } from './connector-config'
import { atomicWrite, backupName, inspectPath, readOptional } from './connector-files'
import { inspectSkill, loadSkill, skillName } from './connector-skill'

type ConnectorApi = Pick<ModusApi['mcp'], 'connectors' | 'connect'>
type Result = Awaited<ReturnType<ConnectorApi['connect']>>
interface ConnectorOptions { homeDir: string; launcherPath: string; launcherArgs?: string[]; kitRoot: string }
interface Location { roots: string[]; skills: string; config?: string; format?: ConfigFormat }
const shared = '.agents/skills'
const locations: Record<ExternalAgent, Location> = {
  codex: { roots: ['.codex'], skills: shared, config: '.codex/config.toml', format: 'toml' },
  'claude-code': { roots: ['.claude'], skills: '.claude/skills', config: '.claude.json', format: 'json' },
  antigravity: {
    roots: ['.gemini/config', '.gemini/antigravity'], skills: '.gemini/config/skills',
    config: '.gemini/config/mcp_config.json', format: 'json',
  },
  dsh: { roots: ['.dsh'], skills: '.dsh/skills', format: 'yaml' },
  cursor: { roots: ['.cursor'], skills: '.cursor/skills-cursor', config: '.cursor/mcp.json', format: 'json' },
  'agents-skills': { roots: [], skills: shared },
}

async function profiles(home: string) {
  const root = join(home, '.dsh/profiles')
  if (!(await inspectPath(home, root))?.isDirectory()) return []
  return (await readdir(root, { withFileTypes: true }))
    .filter(dir => dir.isDirectory())
    .map(dir => join(root, dir.name, 'cordis.patch.yml')).sort()
}

interface Edit { path: string; before: Buffer | undefined; after: string }

async function commit(home: string, edits: Edit[], syncSkill: () => Promise<string | undefined>) {
  let firstBackup
  for (const { path, before } of edits) {
    if (!before) continue
    const backup = backupName(path)
    await atomicWrite(backup, before, true)
    firstBackup ??= backup
  }
  const written: Edit[] = []
  try {
    for (const edit of edits) {
      const latest = await readOptional(home, edit.path)
      if (edit.before ? !latest?.equals(edit.before) : latest) throw new Error('Agent configuration changed during setup')
      await atomicWrite(edit.path, edit.after)
      written.push(edit)
    }
    const skillBackup = await syncSkill()
    return firstBackup ?? skillBackup
  } catch (error) {
    for (const { path, before, after } of written.reverse()) {
      // Roll back only our writes. A user or the agent may have saved another edit concurrently.
      if ((await readOptional(home, path))?.equals(Buffer.from(after))) {
        if (before) await atomicWrite(path, before)
        else await rm(path)
      }
    }
    throw error
  }
}

export class AgentConnectors implements ConnectorApi {
  private readonly home: string
  private readonly kit: string
  private readonly launcher: Launcher
  private pending = Promise.resolve()

  constructor({ homeDir, kitRoot, launcherPath, launcherArgs = [] }: ConnectorOptions) {
    this.home = resolve(homeDir)
    this.kit = resolve(kitRoot)
    this.launcher = { command: launcherPath, args: [...launcherArgs] }
  }

  async connectors(): Promise<AgentConnector[]> {
    await this.pending
    let source: ReturnType<typeof loadSkill> | undefined
    const readSkill = () => source ??= loadSkill(this.kit)
    return Promise.all(EXTERNAL_AGENTS.map(async agent => (await this.run(agent, 'check', readSkill)).connector))
  }

  async connect(agent: ExternalAgent, action: ConnectorAction): Promise<Result> {
    if (!EXTERNAL_AGENTS.includes(agent) ||
      !['check', 'connect', 'update', 'disconnect', 'install', 'upgrade', 'uninstall'].includes(action)) {
      throw new Error('Invalid agent or connection action')
    }
    // Serialize changes to the shared skill directory, including requests from different windows.
    const request = this.pending.then(() => {
      let source: ReturnType<typeof loadSkill> | undefined
      return this.run(agent, action, () => source ??= loadSkill(this.kit))
    })
    this.pending = request.then(() => {}, () => {})
    return request
  }

  private async run(agent: ExternalAgent, action: ConnectorAction, readSkill: () => ReturnType<typeof loadSkill>): Promise<Result> {
    const { roots, skills, config, format } = locations[agent]
    const home = this.home
    const skillPath = join(home, skills, skillName)
    const connector: AgentConnector = { agent, detected: false, status: 'not_installed', skillPath }
    try {
      connector.detected = !roots.length || (await Promise.all(roots.map(async path =>
        (await inspectPath(home, join(home, path)))?.isDirectory()))).some(Boolean)
      if (!connector.detected && agent === 'claude-code') {
        connector.detected = !!(await inspectPath(home, join(home, '.claude.json')))?.isFile()
      }
      const files = config ? [join(home, config)] : agent === 'dsh' ? await profiles(home) : []
      if (files[0]) connector.configPath = files[0]
      if (!connector.detected) return { connector }
      const remove = action === 'disconnect' || action === 'uninstall'
      // Do not invent a profile. A previous dsh install can still be released after its profiles disappear.
      const missingProfiles = agent === 'dsh' && !files.length
      if (missingProfiles && !remove && action !== 'check') return this.run(agent, 'check', readSkill)
      const edits: Edit[] = []
      let present = false
      let current = !missingProfiles
      for (const path of files) {
        const before = await readOptional(home, path)
        const text = before ? new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(before) : ''
        const state = inspectConfig(format!, text, this.launcher)
        present ||= state.present
        current &&= state.current
        if (action !== 'check' && (remove ? state.present : !state.current)) {
          edits.push({ path, before, after: state.render(remove) })
        }
      }
      const existing = await inspectPath(home, skillPath)
      const source = remove || (action === 'check' && !existing) ? undefined : await readSkill()
      const skill = await inspectSkill(home, skillPath, agent, source)
      if (action === 'check') {
        if (skill.version) connector.installedVersion = skill.version
        const partial = present || skill.claimed || (agent === 'agents-skills' && skill.present)
        connector.status = current && skill.current ? 'connected' : partial ? 'outdated' : 'not_connected'
        return { connector }
      }
      const backupPath = await commit(home, edits, () => skill.apply(remove))
      const result = await this.run(agent, 'check', readSkill)
      if (backupPath) result.backupPath = backupPath
      return result
    } catch (error) {
      if (action !== 'check') throw error
      // One malformed local file must not hide the other connectors or leak parser diagnostics.
      return { connector: { ...connector, status: 'outdated' } }
    }
  }
}
