import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  AgentMessage, AgentSession, ApprovalCard, ApprovalResponse, RunRecord, ToolCall, Workspace,
} from '@modus/shared'
import {
  ElectronSecretStore, KitConfig, LocalSecretStore, MemorySecretStore, SCHEMA_VERSION, Storage,
} from '../plugins/storage'
import { migrate } from '../storage/schema'
import { writePrivate } from '../storage/private-files'

let dataDir: string
let configPath: string
let stores: Storage[]
beforeEach(() => {
  dataDir = mkdtempSync(join(tmpdir(), 'modus-storage-'))
  configPath = join(dataDir, 'config.toml')
  stores = []
})
afterEach(() => {
  for (const store of stores) store.dispose()
  if (dirname(dataDir) === tmpdir() && basename(dataDir).startsWith('modus-storage-')) {
    rmSync(dataDir, { recursive: true, force: true })
  }
})

async function open(onRun?: (run: RunRecord) => void) {
  const store = await Storage.open({ dataDir, configPath }, onRun)
  stores.push(store)
  return store
}

const startedAt = '2026-01-01T00:00:00.000Z'
const finishedAt = '2026-01-01T00:00:03.125Z'
const workspace: Workspace = {
  id: 'A', path: '/A', name: '竞赛 A', pinned: false, createdAt: startedAt, lastOpenedAt: startedAt,
}
const session: AgentSession = {
  id: 's', workspaceId: 'A', title: '分析', model: { kind: 'cli', agent: 'codex' }, policy: 'balanced',
  status: 'awaiting-approval', createdAt: startedAt, updatedAt: finishedAt,
}
const call: ToolCall = {
  id: 't', sessionId: 's', runId: 'r', name: 'solve', arguments: { x: 1 }, status: 'pending', startedAt,
}
const card: ApprovalCard = {
  id: 'a', sessionId: 's', toolCallId: 't', kind: 'execution', reason: 'python', tool: 'solve',
  arguments: { x: 1 }, title: '执行脚本', description: 'Python', status: 'pending', createdAt: startedAt,
}
const usage = {
  inputTokens: 342, outputTokens: 123, reasoningTokens: 25, cachedTokens: 10,
  estimatedCost: { amount: 0.002, currency: 'CNY' },
}
const message: AgentMessage = {
  id: 'm', role: 'assistant', sessionId: 's', createdAt: startedAt, content: '运行',
  reasoning: '数值验证', toolCalls: [call], approvals: [card], usage,
}

describe('SQLite storage', () => {
  it('upgrades v1 without losing workspaces and refuses to downgrade a newer database', async () => {
    const path = join(dataDir, 'modus.sqlite')
    const old = new DatabaseSync(path)
    migrate(old, 1)
    old.prepare('INSERT INTO workspaces(id, payload) VALUES(?, ?)').run(workspace.id, JSON.stringify(workspace))
    old.prepare('INSERT INTO messages(id, payload) VALUES(?, ?)').run(message.id, JSON.stringify(message))
    old.close()
    const db = await open()
    expect(db.getWorkspace('A')).toEqual(workspace)
    expect(db.getMessage(message.id)).toEqual(message)
    expect(db.getApproval('a')).toEqual(card)
    expect(db.getToolCall('t')).toEqual(call)
    db.dispose()
    const current = new DatabaseSync(path)
    expect(current.prepare('PRAGMA user_version').get()?.user_version).toBe(SCHEMA_VERSION)
    current.exec(`PRAGMA user_version = ${SCHEMA_VERSION + 1}`)
    current.close()
    await expect(open()).rejects.toThrow('Unsupported SQLite schema')
    const future = new DatabaseSync(path)
    expect(future.prepare('PRAGMA user_version').get()?.user_version).toBe(SCHEMA_VERSION + 1)
    future.close()
  })

  it('rolls back an interrupted migration including the version counter', () => {
    const db = new DatabaseSync(':memory:')
    db.exec('CREATE TABLE configs (legacy TEXT)')
    expect(() => migrate(db)).toThrow()
    expect(db.prepare('PRAGMA user_version').get()?.user_version).toBe(0)
    expect(db.prepare("SELECT name FROM sqlite_master WHERE type='table'").all()).toEqual([{ name: 'configs' }])
    db.close()
  })

  it('commits every save, sorts pinned workspaces first and keeps history when removing recents', async () => {
    const writer = await open()
    writer.saveWorkspace(workspace)
    writer.saveWorkspace({ ...workspace, id: 'B', path: '/B', lastOpenedAt: finishedAt })
    writer.saveSession(session)
    writer.saveSession({ ...session, id: 's2', workspaceId: 'B', updatedAt: startedAt })
    const reader = await open()
    expect(reader.listWorkspaces().map(item => item.id)).toEqual(['B', 'A'])
    writer.pinWorkspace('A', true)
    expect(reader.listWorkspaces().map(item => item.id)).toEqual(['A', 'B'])
    writer.deleteWorkspace('A')
    expect(reader.getWorkspace('A')).toBeUndefined()
    expect(reader.listSessions('A')).toEqual([session])
    expect(reader.listSessions().map(item => item.id)).toEqual(['s', 's2'])
    expect(reader.listSessions("' OR 1=1 --")).toEqual([])
    expect(() => writer.pinWorkspace('missing', true)).toThrow()
  })

  it('reconstructs ordered messages, attachments, reasoning, tool calls and approval outcomes after restart', async () => {
    const user: AgentMessage = {
      id: 'user', sessionId: 's', role: 'user', createdAt: startedAt, content: '题目',
      attachments: [{ id: 'pdf', name: '题目.pdf', mimeType: 'application/pdf', size: 2000 }],
    }
    const db = await open()
    db.saveSession(session)
    db.saveMessage(user)
    db.saveApproval(card)
    db.saveMessage(message)
    expect(db.listApprovals('s', 'pending')).toEqual([card])
    const response: ApprovalResponse = { cardId: 'a', kind: 'execution', approved: true, note: 'OK' }
    db.saveApproval(card, response)
    db.saveApproval({ ...card, status: 'approved' })
    const success: ToolCall = { ...call, status: 'succeeded', result: { content: [] }, finishedAt }
    db.saveToolCall(success)
    db.saveMessage({ ...message, content: '完成' })
    db.dispose()
    const reopened = await open()
    expect(reopened.getSession('s')).toEqual(session)
    expect(reopened.getToolCall('t')).toEqual(success)
    expect(reopened.listToolCalls('s')).toEqual([success])
    expect(reopened.listApprovals('s', 'pending')).toEqual([])
    expect(reopened.getApprovalResponse('a')).toEqual(response)
    expect(reopened.listMessages('s')).toEqual([user, {
      ...message, content: '完成', toolCalls: [success], approvals: [{ ...card, status: 'approved' }],
    }])
    reopened.deleteMessage('m')
    expect(reopened.getToolCall('t')).toBeUndefined()
    expect(reopened.getApproval('a')).toBeUndefined()
    reopened.deleteSession('s')
    expect(reopened.listMessages('s')).toEqual([])
    expect(reopened.getSession('s')).toBeUndefined()
  })

  it('rolls back partial message changes when a child belongs to another session', async () => {
    const db = await open()
    db.saveMessage(message)
    expect(() => db.saveMessage({
      ...message, content: 'bogus', toolCalls: [], approvals: [{ ...card, sessionId: 'other' }],
    })).toThrow()
    expect(() => db.saveMessage({ ...message, approvals: [card, card] })).toThrow()
    expect(db.getMessage('m')).toEqual(message)
    expect(() => db.saveApproval(card, { approved: false, cardId: 'other' })).toThrow()
    db.saveApproval(card, { approved: false, cardId: 'a' })
    expect(db.listApprovals(undefined, 'rejected')).toHaveLength(1)
    db.deleteApproval('a')
    db.deleteToolCall('t')
    expect(db.getMessage('m')).toEqual({ ...message, approvals: [], toolCalls: [] })
  })

  it('emits saved run updates and filters by source, time, session, workspace and status', async () => {
    const onRun = vi.fn()
    const db = await open(onRun)
    const run: RunRecord = {
      id: 'r', source: 'mcp', name: 'solve', sessionId: 's', workspaceId: 'A', input: { x: 1 }, status: 'running', startedAt,
    }
    db.saveRun(run)
    db.saveRun({ ...run, id: 'g', source: 'gate', startedAt: finishedAt })
    const completed: RunRecord = { ...run, status: 'succeeded', output: 'yes', finishedAt, usage }
    db.saveRun(completed)
    expect(onRun).toHaveBeenLastCalledWith({ ...completed, durationMs: 3125 })
    expect(db.getRun('r')).toEqual({ ...completed, durationMs: 3125 })
    expect(db.listRuns().map(item => item.id)).toEqual(['g', 'r'])
    expect(db.listRuns({ source: 'mcp', workspaceId: 'A', sessionId: 's', status: 'succeeded', until: startedAt })).toHaveLength(1)
    expect(db.listRuns({ from: finishedAt })).toHaveLength(1)
    expect(db.listRuns({ sessionId: 'other' })).toHaveLength(0)
    expect(db.listRuns({ query: ' YES ' }).map(item => item.id)).toEqual(['r'])
    expect(db.listRuns({ query: 'yes', source: 'gate' })).toEqual([])
    expect(db.listRuns({ query: 'solve', source: 'gate' }).map(item => item.id)).toEqual(['g'])
    db.deleteRun('r')
    expect(db.getRun('r')).toBeUndefined()
  })

  it('persists plugin and MCP settings but rejects nested credential fields', async () => {
    const db = await open()
    const server = { transport: 'http', url: 'http://127.0.0.1:17420', hasBearerToken: true }
    db.saveConfig('mcp:s', server)
    db.saveConfig('plugin:p', { enabled: true })
    expect(db.listConfigs('mcp:')).toEqual({ 'mcp:s': server })
    expect(() => db.saveConfig('plugin:p', { headers: { Authorization: 'private' } })).toThrow('SecretStore')
    expect(() => db.saveConfig('plugin:p', { apiKey: 'private' })).toThrow('SecretStore')
    expect(db.getConfig('plugin:p')).toEqual({ enabled: true })
    db.deleteConfig('plugin:p')
    expect(db.getConfig('plugin:p')).toBeUndefined()
  })
})

describe('private paths under a dotfiles repository', () => {
  let home: string
  beforeEach(() => {
    home = join(dataDir, 'home')
    mkdirSync(join(home, '.git'), { recursive: true })
  })

  it.each([
    '.mathagent/config.toml', '.modus/modus.secrets', 'AppData/Roaming/Modus/modus.secrets',
    'AppData/Local/Modus/modus.key', 'Library/Application Support/Modus/modus.secrets', '.config/Modus/config.toml',
  ])('allows first write and replacement at %s', file => {
    const target = join(home, file)
    writePrivate(target, 'initial', home)
    writePrivate(target, 'updated', home)
    expect(readFileSync(target, 'utf8')).toBe('updated')
  })

  it.each(['projects/demo', '.modus', '.mathagent', 'AppData/Roaming/Modus', '.config/Modus'])(
    'rejects a nested repository at %s for both direct and descendant files', directory => {
      const repo = join(home, directory)
      mkdirSync(join(repo, '.git'), { recursive: true })
      expect(() => writePrivate(join(repo, 'modus.secrets'), 'blocked', home)).toThrow(/Git repository/)
      expect(() => writePrivate(join(repo, 'sub/config.toml'), 'blocked', home)).toThrow(/Git repository/)
      expect(readdirSync(repo)).toEqual(['.git'])
    },
  )

  it.each(['projects/demo', '.modus-backup', '.config2', 'AppData/LocalLow', 'Library/Application Support Old'])(
    'still honors the home Git marker outside private roots at %s', directory => {
      expect(() => writePrivate(join(home, directory, 'config.toml'), 'blocked', home)).toThrow(/Git repository/)
    },
  )

  it.each(['.modus', '.', '..'])('rejects a modeling marker at home/%s', directory => {
    mkdirSync(join(home, directory, '.mh'), { recursive: true })
    const path = join(home, '.modus/nested/modus.secrets')
    expect(() => writePrivate(path, 'blocked', home)).toThrow(/modeling workspace/)
    expect(existsSync(dirname(path))).toBe(false)
  })

  it('checks workspace markers above the OS temp directory even under a home Git repository', () => {
    const temp = join(home, 'scratch/temp')
    mkdirSync(temp, { recursive: true })
    try {
      for (const name of ['TMPDIR', 'TEMP', 'TMP']) vi.stubEnv(name, temp)
      const file = join(tmpdir(), 'modus.secrets')
      writePrivate(file, 'original', home)
      mkdirSync(join(home, 'scratch/.mh'))
      expect(() => writePrivate(file, 'blocked', home)).toThrow(/modeling workspace/)
      expect(readFileSync(file, 'utf8')).toBe('original')
    } finally {
      vi.unstubAllEnvs()
    }
  })

  it('checks a redirected private directory against the physical repository too', () => {
    const project = join(dataDir, 'repo')
    mkdirSync(project)
    writeFileSync(join(project, '.git'), 'gitdir: worktree')
    symlinkSync(project, join(home, '.modus'), 'junction')
    expect(() => writePrivate(join(home, '.modus/new/modus.secrets'), 'blocked', home)).toThrow(/Git repository/)
    expect(existsSync(join(project, 'new'))).toBe(false)
  })
})

describe('private credentials', () => {
  it('preserves the destination and cleans temporary files if atomic replacement fails', () => {
    const destination = join(dataDir, 'in-use')
    mkdirSync(destination)
    writeFileSync(join(destination, 'original'), 'unchanged')
    expect(() => writePrivate(destination, 'replacement')).toThrow()
    expect(readFileSync(join(destination, 'original'), 'utf8')).toBe('unchanged')
    expect(readdirSync(dataDir)).toEqual(['in-use'])
  })

  it('rejects a modeling workspace containing the private data directory', async () => {
    const storage = await open()
    expect(() => storage.saveWorkspace({ ...workspace, path: dataDir })).toThrow(/outside modeling workspaces/)
  })

  it('supports an injected, disk-free secret store', async () => {
    const secretStore = new MemorySecretStore()
    const db = await Storage.open({ dataDir, configPath, secretStore })
    stores.push(db)
    db.secrets.set('image', 'test-only')
    expect(secretStore.get('image')).toBe('test-only')
    expect(readdirSync(dataDir)).toEqual(['modus.sqlite'])
  })

  it('uses Electron safeStorage and fails closed on unavailable or plaintext backends', () => {
    const backend = {
      isEncryptionAvailable: vi.fn(() => true),
      getSelectedStorageBackend: vi.fn(() => 'keychain'),
      encryptString: vi.fn((text: string) => Buffer.from(text).reverse()),
      decryptString: vi.fn((data: Buffer) => data.reverse().toString()),
    }
    const store = new ElectronSecretStore(dataDir, backend)
    store.set('k', 'private')
    expect(backend.encryptString).toHaveBeenCalledOnce()
    expect(store.get('k')).toBe('private')
    expect(backend.decryptString).toHaveBeenCalledOnce()
    backend.isEncryptionAvailable.mockReturnValue(false)
    expect(() => store.get('k')).toThrow('unavailable')
    backend.isEncryptionAvailable.mockReturnValue(true)
    backend.getSelectedStorageBackend.mockReturnValue('basic_text')
    expect(() => store.set('k', 'x')).toThrow('unavailable')
  })

  it.each(['buffer', 'wrapped'])('serializes async Electron writes and deletes with %s encryption results', async format => {
    const legacy = vi.fn(() => { throw new Error('Unexpected synchronous safeStorage call') })
    const backend = {
      isEncryptionAvailable: () => true,
      encryptString: legacy, decryptString: legacy,
      encryptStringAsync: vi.fn(async (text: string) => {
        const result = Buffer.from(text).reverse()
        return format === 'wrapped' ? { result } : result
      }),
      decryptStringAsync: vi.fn(async (data: Buffer) => ({ result: data.reverse().toString() })),
    }
    const store = new ElectronSecretStore(dataDir, backend)
    await Promise.all([store.setAsync('a', 'first'), store.setAsync('b', 'second')])
    expect(await store.getAsync('a')).toBe('first')
    expect(await store.getAsync('b')).toBe('second')
    const second = new ElectronSecretStore(dataDir, backend)
    await Promise.all([store.deleteAsync('a'), second.setAsync('c', 'third')])
    await store.deleteAsync('missing')
    const reader = new ElectronSecretStore(dataDir, backend)
    expect(await reader.getAsync('a')).toBeUndefined()
    expect(await reader.getAsync('b')).toBe('second')
    expect(await reader.getAsync('c')).toBe('third')
    expect(backend.encryptStringAsync).toHaveBeenCalledTimes(4)
    expect(backend.decryptStringAsync).toHaveBeenCalled()
    expect(legacy).not.toHaveBeenCalled()
  })

  it('reports failed async encryption without replacing credentials or blocking later writes', async () => {
    const backend = {
      isEncryptionAvailable: () => true,
      getSelectedStorageBackend: vi.fn(() => 'keychain'),
      encryptString: vi.fn((text: string) => Buffer.from(text).reverse()),
      decryptString: (data: Buffer) => data.reverse().toString(),
      encryptStringAsync: vi.fn(async (text: string) => Buffer.from(text).reverse()),
    }
    const store = new ElectronSecretStore(dataDir, backend)
    await store.setAsync('a', 'first')
    backend.encryptStringAsync.mockRejectedValueOnce(new Error('Keychain locked'))
    const failed = store.setAsync('a', 'replacement')
    const next = store.setAsync('b', 'next')
    await expect(failed).rejects.toThrow('Keychain locked')
    await next
    expect(backend.encryptString).not.toHaveBeenCalled()
    expect(await store.getAsync('a')).toBe('first')
    expect(await store.getAsync('b')).toBe('next')
    backend.getSelectedStorageBackend.mockReturnValue('basic_text')
    await expect(store.deleteAsync('a')).rejects.toThrow('unavailable')
    await expect(store.getAsync('a')).rejects.toThrow('unavailable')
  })

  it('uses async secret methods for provider changes and both kit sync directions', async () => {
    const entries = new Map<string, string>()
    const legacy = vi.fn(() => { throw new Error('Unexpected synchronous credential access') })
    const secretStore = {
      get: legacy, set: legacy, delete: legacy,
      getAsync: async (id: string) => entries.get(id),
      setAsync: async (id: string, value: string) => { entries.set(id, value) },
      deleteAsync: async (id: string) => { entries.delete(id) },
    }
    const db = await Storage.open({ dataDir, configPath, secretStore })
    stores.push(db)
    const config = await db.saveProviderAsync({
      id: 'demo', name: 'Demo', provider: 'openai', enabled: true, baseUrl: 'https://example.test', models: ['model'],
    }, { action: 'set', value: 'test-key' })
    expect(await db.readSecret('provider:demo')).toBe('test-key')
    await db.saveProviderAsync(config, { action: 'clear' })
    expect(await db.readSecret('provider:demo')).toBeUndefined()
    db.config.write({ vision: { api_key: 'test-vision' }, reviewer: { api_key: '' } })
    await db.syncConfigAsync('from-kit')
    expect(await db.readSecret('kit:vision')).toBe('test-vision')
    db.config.write({ vision: { api_key: '' } })
    await db.syncConfigAsync('to-kit')
    expect(db.config.read().vision?.api_key).toBe('test-vision')
    expect(legacy).not.toHaveBeenCalled()
  })

  it('round-trips encrypted local credentials, deletes independently and rejects tampering', () => {
    const store = new LocalSecretStore(dataDir)
    store.set('a', 'private-α-value')
    store.set('b', 'private-β-value')
    const file = join(dataDir, 'modus.secrets.local')
    expect(readFileSync(file).includes('private-')).toBe(false)
    const reader = new LocalSecretStore(dataDir)
    expect(reader.get('b')).toBe('private-β-value')
    reader.delete('a')
    expect(store.get('a')).toBeUndefined()
    const invalid = readFileSync(file)
    invalid[0] = invalid[0]! ^ 1
    writeFileSync(file, invalid)
    expect(() => store.set('other', 'value')).toThrow()
    expect(readFileSync(file)).toEqual(invalid)
  })

  it.each(['.mh', '.git'])('refuses to write secrets below a %s marker', marker => {
    mkdirSync(join(dataDir, marker))
    const child = join(dataDir, 'nested')
    expect(() => new LocalSecretStore(child).set('provider', 'fake-key')).toThrow(/workspace/)
    expect(() => new KitConfig(join(child, 'config.toml')).write({ image: { api_key: 'fake-key' } })).toThrow(/workspace/)
    expect(existsSync(child)).toBe(false)
  })
})

describe('MathAgent config.toml', () => {
  it('works offline with absent and empty files without creating credentials', async () => {
    const db = await open()
    expect(db.config.read()).toEqual({})
    db.syncConfig('from-kit')
    db.syncConfig('to-kit')
    expect(existsSync(configPath)).toBe(false)
    writeFileSync(configPath, '')
    db.syncConfig('from-kit')
    expect(db.listConfigs()).toEqual({})
    expect(db.secrets.get('kit:image')).toBeUndefined()
  })

  it('imports and exports all six kit tables, keeping secrets out of SQLite', async () => {
    const db = await open()
    const example = readFileSync(new URL('../../../mathagent-kit/config.example.toml', import.meta.url))
    writeFileSync(configPath, example)
    db.config.write({
      image: { api_key: 'private-image', enabled: false }, reviewer: { api_key: 'private-reviewer' },
      vision: { api_key: 'private-vision' }, scholar: { aminer_api_key: 'private-scholar' },
    })
    db.syncConfig('from-kit')
    expect(Object.keys(db.listConfigs('kit:'))).toEqual([
      'kit:defaults', 'kit:image', 'kit:reviewer', 'kit:runtime', 'kit:scholar', 'kit:vision',
    ])
    for (const section of ['image', 'vision', 'reviewer', 'scholar']) {
      expect(db.secrets.get('kit:' + section)).toBe('private-' + section)
    }
    expect(readFileSync(db.databasePath).includes('private-')).toBe(false)
    db.secrets.delete('kit:vision')
    db.saveConfig('kit:defaults', { figure_lang: 'en' })
    db.saveConfig('kit:runtime', { dir: 'D:\\My runtime', prefer_runtime_python_for_compute: false })
    db.syncConfig('to-kit')
    const current = db.config.read()
    expect(current.image?.enabled).toBe(false)
    expect(current.vision?.api_key).toBe('')
    expect(current.reviewer?.api_key).toBe('private-reviewer')
    expect(current.scholar?.aminer_api_key).toBe('private-scholar')
    expect(current.defaults?.figure_lang).toBe('en')
    expect(current.runtime?.dir).toBe('D:\\My runtime')
    expect(current.runtime?.prefer_runtime_python_for_compute).toBe(false)
    db.config.write({ reviewer: { api_key: '' } })
    db.syncConfig('from-kit')
    expect(db.secrets.get('kit:reviewer')).toBeUndefined()
  })

  it('edits only scalar values and retains comments, CRLF, extra tables, arrays and multiline strings', () => {
    const config = new KitConfig(configPath)
    const extra = ['[other]', 'text = """', '[image]', 'model = "example"', '"""', 'list = [', '  1, # retain', '  2,', ']'].join('\r\n')
    const input = ['# Header', '[image] # note', "  model = 'old # value'  # comment", 'extra = 0x2A', extra].join('\r\n')
    writeFileSync(configPath, input)
    config.write({ image: { model: 'new # value', enabled: true }, vision: { inherit_from_reviewer: false } })
    const result = readFileSync(configPath, 'utf8')
    expect(result).toContain('# Header\r\n[image] # note\r\n  model = "new # value"  # comment\r\nextra = 0x2A')
    expect(result).toContain(extra)
    expect(config.read()).toEqual({
      image: { model: 'new # value', enabled: true, extra: 42 }, vision: { inherit_from_reviewer: false },
    })
  })

  it('leaves broken TOML untouched and does not include secrets in diagnostics', () => {
    const config = new KitConfig(configPath)
    const broken = '[image]\napi_key = "private'
    writeFileSync(configPath, broken)
    expect(() => config.write({ image: { enabled: true } })).toThrow(/^Invalid MathAgent config.toml$/)
    expect(readFileSync(configPath, 'utf8')).toBe(broken)
  })
})
