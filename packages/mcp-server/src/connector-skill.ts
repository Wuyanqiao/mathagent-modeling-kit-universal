import { mkdir, mkdtemp, readFile, readdir, rename, rm, writeFile } from 'node:fs/promises'
import { basename, dirname, join } from 'node:path'
import { EXTERNAL_AGENTS, MODUS_VERSION, type ExternalAgent } from '@modus/shared'
import { atomicWrite, backupName, inspectPath, readOptional } from './connector-files'

export const skillName = 'math-modeling-orchestrator'
const pack = 'pack-modeling-core'
const marker = '.mathagent-kit-owned.json'

export async function loadSkill(kitRoot: string) {
  const source = join(kitRoot, 'skills', pack, skillName)
  if (!(await inspectPath(kitRoot, source))?.isDirectory()) throw new Error('Missing modeling skill')
  const files = new Map<string, Buffer>()
  async function visit(folder: string): Promise<void> {
    const entries = await readdir(join(source, folder), { withFileTypes: true })
    await Promise.all(entries.map(async entry => {
      if (entry.name === '__pycache__' || entry.name.endsWith('.pyc') || entry.name === marker) return
      const path = join(folder, entry.name)
      if (entry.isDirectory()) return visit(path)
      if (!entry.isFile()) throw new Error('Unexpected file in modeling skill')
      files.set(path, await readFile(join(source, path)))
    }))
  }
  await visit('')
  if (!files.has('SKILL.md')) throw new Error('Missing modeling skill document')
  return files
}

type SkillFiles = Awaited<ReturnType<typeof loadSkill>>
interface Registration { agents: ExternalAgent[]; version: string; restore?: string }

function registration(data: Buffer | undefined): Registration | undefined {
  if (!data) return
  try {
    const record = JSON.parse(data.toString('utf8'))
    if (record.owner === 'mathagent-modeling-kit' && record.skill === skillName && record.managedBy === 'modus' &&
      (record.restore === undefined || typeof record.restore === 'string') &&
      typeof record.version === 'string' && Array.isArray(record.agents) &&
      record.agents.every((a: ExternalAgent) => EXTERNAL_AGENTS.includes(a))) return record
  } catch { /* A malformed ownership marker does not authorize removal. */ }
}

export async function inspectSkill(home: string, dest: string, agent: ExternalAgent, source?: SkillFiles) {
  const existing = await inspectPath(home, dest)
  if (existing && !existing.isDirectory()) throw new Error('Expected a skill directory')
  const owner = existing && registration(await readOptional(dest, join(dest, marker)))
  const claimed = !!owner?.agents.includes(agent)
  const current = !!existing && !!source && (!owner || owner.version === MODUS_VERSION) &&
    (await Promise.all([...source].map(async ([name, data]) =>
      (await readOptional(dest, join(dest, name)))?.equals(data)))).every(Boolean)

  async function apply(remove: boolean) {
    if (remove && !claimed) return
    const agents = new Set(owner?.agents)
    if (remove) agents.delete(agent)
    else agents.add(agent)
    const root = dirname(dest)
    const backups = join(dirname(root), '_modus_backups', basename(root))
    const original = owner?.restore
    const restore = original && /^math-modeling-orchestrator\.before-modus-\d{8}\.bak(?:-\d+)?$/.test(original)
      ? join(backups, original) : undefined
    const metadata = (previous?: string) => JSON.stringify({
      owner: 'mathagent-modeling-kit', skill: skillName, pack, managedBy: 'modus',
      version: remove ? owner?.version : MODUS_VERSION, agents: [...agents], restore: previous,
    }, null, 2) + '\n'

    // Codex and the universal connector share one directory. Release it only on the last disconnect.
    if (remove ? agents.size > 0 : current) {
      if (owner && (remove || !claimed)) await atomicWrite(join(dest, marker), metadata(owner.restore))
      return
    }
    if (!remove && !source) throw new Error('Missing modeling skill')
    if (remove && restore && !(await inspectPath(home, restore))?.isDirectory()) {
      throw new Error('Missing backup of the original modeling skill')
    }
    let backup
    if (existing) {
      const base = backupName(join(backups, skillName))
      backup = base
      let index = 1
      while (await inspectPath(home, backup)) backup = base + '-' + index++
      await mkdir(backups, { recursive: true, mode: 0o700 })
    }
    // Stage outside the discovery root. Never recursively delete an existing user directory.
    await mkdir(root, { recursive: true, mode: 0o700 })
    const stage = remove ? undefined : await mkdtemp(join(dirname(root), '.modus-skill-'))
    try {
      if (stage && source) {
        for (const [name, data] of source) {
          const file = join(stage, name)
          await mkdir(dirname(file), { recursive: true })
          await writeFile(file, data, { flag: 'wx' })
        }
        const previous = !owner && backup ? basename(backup) : owner?.restore
        await writeFile(join(stage, marker), metadata(previous), { flag: 'wx' })
      }
      if (backup) await rename(dest, backup)
      try {
        if (stage) await rename(stage, dest)
        else if (restore) await rename(restore, dest)
      } catch (error) {
        if (backup) await rename(backup, dest)
        throw error
      }
      return backup
    } finally {
      if (stage) await rm(stage, { recursive: true, force: true })
    }
  }

  return { current, claimed, present: !!existing, version: owner?.version, apply }
}
