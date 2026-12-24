import { mkdirSync } from 'node:fs'
import { homedir } from 'node:os'
import { isAbsolute, join, relative, sep } from 'node:path'
import { DatabaseSync, type SQLInputValue } from 'node:sqlite'
import { matchesRunQuery, normalizeProviderConfig } from '@modus/shared'
import type {
  AgentMessage, AgentSession, ApprovalCard, ApprovalResponse, ProviderConfig, RunFilter, RunRecord,
  SecretChange, ToolCall, Workspace,
} from '@modus/shared'
import { definePlugin } from '../plugin'
import { KitConfig, syncKitConfig, syncKitConfigAsync } from '../storage/config'
import { migrate, transaction } from '../storage/schema'
import { LocalSecretStore, type SecretStore } from '../storage/secrets'

export * from '../storage/config'
export { SCHEMA_VERSION } from '../storage/schema'
export * from '../storage/secrets'

export interface StorageOptions {
  dataDir: string
  configPath?: string
  secretStore?: SecretStore
}

type Table = 'workspaces' | 'sessions' | 'messages' | 'tool_calls' | 'approvals' | 'runs' | 'configs'

function decode<T>(payload: unknown): T {
  return JSON.parse(String(payload)) as T
}

// Reject credential-shaped fields even deep in third-party plugin configuration.
function checkConfig(key: string, value: unknown): unknown {
  if (/^(?:.*[_-])?(?:api[_-]?key|(?:access|bearer|refresh|auth)[_-]?token|token|authorization|(?:client[_-]?)?secret|password)$/i.test(key)) {
    throw new Error('Use SecretStore for credentials')
  }
  return value
}

export class Storage {
  readonly config: KitConfig
  readonly secrets: SecretStore
  readonly databasePath: string
  private readonly db: DatabaseSync
  private disposed = false

  static async open(options: StorageOptions, onRun?: (run: RunRecord) => void): Promise<Storage> {
    return new Storage(options, onRun)
  }

  async readSecret(id: string): Promise<string | undefined> {
    return this.secrets.getAsync ? this.secrets.getAsync(id) : this.secrets.get(id)
  }

  async changeSecret(id: string, change: SecretChange): Promise<void> {
    if (change.action === 'set') {
      if (this.secrets.setAsync) return this.secrets.setAsync(id, change.value)
      this.secrets.set(id, change.value)
    } else {
      if (this.secrets.deleteAsync) return this.secrets.deleteAsync(id)
      this.secrets.delete(id)
    }
  }

  private constructor(options: StorageOptions, private readonly onRun?: (run: RunRecord) => void) {
    this.config = new KitConfig(options.configPath ?? join(homedir(), '.mathagent', 'config.toml'))
    this.secrets = options.secretStore ?? new LocalSecretStore(options.dataDir)
    this.databasePath = join(options.dataDir, 'modus.sqlite')
    mkdirSync(options.dataDir, { recursive: true, mode: 0o700 })
    this.db = new DatabaseSync(this.databasePath)
    try {
      this.db.exec('PRAGMA busy_timeout = 5000; PRAGMA foreign_keys = ON; PRAGMA synchronous = FULL')
      migrate(this.db)
    } catch (error) {
      this.db.close()
      throw error
    }
  }

  dispose(): void {
    if (!this.disposed) this.db.close()
    this.disposed = true
  }

  private save(table: Table, id: string, data: unknown): void {
    const payload = JSON.stringify(data, table === 'configs' ? checkConfig : undefined)
    if (payload === undefined) throw new Error('Expected a JSON value')
    this.db.prepare(`INSERT INTO ${table}(id, payload) VALUES (?, ?)
      ON CONFLICT(id) DO UPDATE SET payload = excluded.payload`).run(id, payload)
  }

  private get<T>(table: Table, id: string): T | undefined {
    const row = this.db.prepare(`SELECT payload FROM ${table} WHERE id = ?`).get(id)
    return row && decode<T>(row.payload)
  }

  private list<T>(table: Table, clause: string, ...args: SQLInputValue[]): T[] {
    return this.db.prepare(`SELECT payload FROM ${table} ${clause}`).all(...args).map(row => decode<T>(row.payload))
  }

  private delete(table: Table, id: string): void {
    this.db.prepare(`DELETE FROM ${table} WHERE id = ?`).run(id)
  }

  saveWorkspace(workspace: Workspace): void {
    for (const path of [this.databasePath, this.config.path]) {
      const local = relative(workspace.path, path)
      if (!isAbsolute(local) && local !== '..' && !local.startsWith('..' + sep)) {
        throw new Error('Keep Modus private data and kit credentials outside modeling workspaces')
      }
    }
    this.save('workspaces', workspace.id, workspace)
  }
  getWorkspace(id: string): Workspace | undefined { return this.get('workspaces', id) }
  deleteWorkspace(id: string): void { this.delete('workspaces', id) }

  listWorkspaces(): Workspace[] {
    return this.list('workspaces', "ORDER BY payload ->> 'pinned' DESC, payload ->> 'lastOpenedAt' DESC, rowid DESC")
  }

  pinWorkspace(id: string, pinned: boolean): void {
    const workspace = this.getWorkspace(id)
    if (!workspace) throw new Error('Workspace not found')
    this.saveWorkspace({ ...workspace, pinned })
  }

  saveSession(session: AgentSession): void { this.save('sessions', session.id, session) }
  getSession(id: string): AgentSession | undefined { return this.get('sessions', id) }

  listSessions(workspaceId?: string): AgentSession[] {
    const order = "ORDER BY payload ->> 'updatedAt' DESC, rowid DESC"
    return workspaceId === undefined ? this.list('sessions', order)
      : this.list('sessions', "WHERE payload ->> 'workspaceId' = ? " + order, workspaceId)
  }

  deleteSession(id: string): void {
    transaction(this.db, () => {
      for (const table of ['approvals', 'tool_calls', 'messages']) {
        this.db.prepare(`DELETE FROM ${table} WHERE payload ->> 'sessionId' = ?`).run(id)
      }
      this.delete('sessions', id)
    })
  }

  saveMessage(message: AgentMessage): void {
    if (message.role !== 'assistant') return this.save('messages', message.id, message)
    // Keep optional-array presence in the envelope. Child records remain independently
    // updatable as pending tools and interactive approvals finish after the stream.
    transaction(this.db, () => {
      const { toolCalls, approvals, ...body } = message
      this.save('messages', message.id, {
        ...body, ...(toolCalls && { toolCalls: [] }), ...(approvals && { approvals: [] }),
      })
      this.replaceChildren('tool_calls', message, toolCalls ?? [])
      this.replaceChildren('approvals', message, approvals ?? [])
    })
  }

  private replaceChildren(table: 'tool_calls' | 'approvals', message: AgentMessage, children: (ToolCall | ApprovalCard)[]): void {
    this.db.prepare(`UPDATE ${table} SET position = NULL WHERE message_id = ?`).run(message.id)
    const put = this.db.prepare(`INSERT INTO ${table}(id, payload, message_id, position) VALUES (?, ?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET message_id = excluded.message_id, position = excluded.position,
        payload = CASE WHEN payload ->> 'status' IN ('pending','running') THEN excluded.payload ELSE payload END
      WHERE (message_id IS NULL OR (message_id = excluded.message_id AND position IS NULL))
        AND payload ->> 'sessionId' = excluded.payload ->> 'sessionId'`)
    children.forEach((child, index) => {
      if (child.sessionId !== message.sessionId ||
        !put.run(child.id, JSON.stringify(child), message.id, index).changes) {
        throw new Error('Invalid message child reference')
      }
    })
    this.db.prepare(`DELETE FROM ${table} WHERE message_id = ? AND position IS NULL`).run(message.id)
  }

  private messages(where: string, id: string): AgentMessage[] {
    const rows = this.db.prepare(`SELECT payload,
      (SELECT json_group_array(json(payload) ORDER BY position) FROM tool_calls WHERE message_id = messages.id) AS calls,
      (SELECT json_group_array(json(payload) ORDER BY position) FROM approvals WHERE message_id = messages.id) AS cards
      FROM messages WHERE ${where} ORDER BY payload ->> 'createdAt', rowid`).all(id)
    return rows.map(row => {
      const message = decode<AgentMessage>(row.payload)
      if (message.role === 'assistant') {
        if (message.toolCalls) message.toolCalls = decode(row.calls)
        if (message.approvals) message.approvals = decode(row.cards)
      }
      return message
    })
  }

  getMessage(id: string): AgentMessage | undefined { return this.messages('id = ?', id)[0] }
  listMessages(sessionId: string): AgentMessage[] { return this.messages("payload ->> 'sessionId' = ?", sessionId) }
  deleteMessage(id: string): void { this.delete('messages', id) }

  saveToolCall(call: ToolCall): void { this.save('tool_calls', call.id, call) }
  getToolCall(id: string): ToolCall | undefined { return this.get('tool_calls', id) }
  deleteToolCall(id: string): void { this.delete('tool_calls', id) }

  listToolCalls(sessionId: string): ToolCall[] {
    return this.list('tool_calls', "WHERE payload ->> 'sessionId' = ? ORDER BY payload ->> 'startedAt', rowid", sessionId)
  }

  saveApproval(card: ApprovalCard, response?: ApprovalResponse): void {
    if (response && (response.cardId !== card.id || (response.approved && response.kind !== card.kind))) {
      throw new Error('Approval response does not match the card')
    }
    const status = response ? (response.approved ? 'approved' : 'rejected') : card.status
    this.db.prepare(`INSERT INTO approvals(id, payload, response) VALUES (?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET payload = excluded.payload,
        response = CASE WHEN payload ->> 'status' = excluded.payload ->> 'status'
          THEN coalesce(excluded.response, response) ELSE excluded.response END`)
      .run(card.id, JSON.stringify({ ...card, status }), response ? JSON.stringify(response) : null)
  }

  getApproval(id: string): ApprovalCard | undefined { return this.get('approvals', id) }
  deleteApproval(id: string): void { this.delete('approvals', id) }

  getApprovalResponse(id: string): ApprovalResponse | undefined {
    const value = this.db.prepare('SELECT response FROM approvals WHERE id = ?').get(id)?.response
    return value == null ? undefined : decode(value)
  }

  listApprovals(sessionId?: string, status?: ApprovalCard['status']): ApprovalCard[] {
    return this.list('approvals', `WHERE (? IS NULL OR payload ->> 'sessionId' = ?)
      AND (? IS NULL OR payload ->> 'status' = ?) ORDER BY payload ->> 'createdAt', rowid`,
      sessionId ?? null, sessionId ?? null, status ?? null, status ?? null)
  }

  saveRun(record: RunRecord): void {
    const duration = record.finishedAt ? Date.parse(record.finishedAt) - Date.parse(record.startedAt) : NaN
    const run = record.durationMs === undefined && duration >= 0 ? { ...record, durationMs: duration } : record
    this.save('runs', run.id, run)
    this.onRun?.(run)
  }

  getRun(id: string): RunRecord | undefined { return this.get('runs', id) }
  deleteRun(id: string): void { this.delete('runs', id) }

  listRuns(filter: RunFilter = {}): RunRecord[] {
    const conditions: string[] = []
    const args: string[] = []
    for (const field of ['workspaceId', 'sessionId', 'source', 'status'] as const) {
      if (filter[field] !== undefined) {
        conditions.push(`payload ->> '${field}' = ?`)
        args.push(filter[field])
      }
    }
    for (const field of ['from', 'until'] as const) {
      if (filter[field] !== undefined) {
        conditions.push(`payload ->> 'startedAt' ${field === 'from' ? '>=' : '<='} ?`)
        args.push(filter[field])
      }
    }
    const where = conditions.length ? 'WHERE ' + conditions.join(' AND ') : ''
    const runs = this.list<RunRecord>('runs', where + " ORDER BY payload ->> 'startedAt' DESC, rowid DESC", ...args)
    return filter.query ? runs.filter(run => matchesRunQuery(run, filter.query)) : runs
  }

  saveConfig(id: string, value: unknown): void { this.save('configs', id, value) }
  getConfig<T>(id: string): T | undefined { return this.get('configs', id) }

  private prepareProvider(config: ProviderConfig) {
    const id = 'provider:' + config.id
    // Editors from rc1 only send model IDs. Preserve edits for IDs they kept.
    if (!config.modelProfiles) {
      const previous = this.getConfig<ProviderConfig>(id)
      if (previous?.provider === config.provider && previous.modelProfiles) {
        const ids = new Set(config.models.map(model => model.trim()))
        config = { ...config, modelProfiles: previous.modelProfiles.filter(p => ids.has(p.id)) }
      }
    }
    const normalized = normalizeProviderConfig(config)
    if (!normalized.models.length) throw new Error('At least one model is required')
    return { id, normalized }
  }

  saveProvider(config: ProviderConfig, key?: SecretChange) {
    const { id, normalized } = this.prepareProvider(config)
    if (key?.action === 'set') this.secrets.set(id, key.value)
    if (key?.action === 'clear') this.secrets.delete(id)
    this.saveConfig(id, normalized)
    return normalized
  }

  async saveProviderAsync(config: ProviderConfig, key?: SecretChange) {
    const { id, normalized } = this.prepareProvider(config)
    if (key) await this.changeSecret(id, key)
    this.saveConfig(id, normalized)
    return normalized
  }

  deleteConfig(id: string): void { this.delete('configs', id) }

  listConfigs<T>(prefix = ''): Record<string, T> {
    const rows = this.db.prepare('SELECT id, payload FROM configs WHERE instr(id, ?) = 1 ORDER BY id').all(prefix)
    return Object.fromEntries(rows.map(row => [String(row.id), decode<T>(row.payload)]))
  }

  syncConfig(direction: 'from-kit' | 'to-kit'): void {
    syncKitConfig(this, direction)
  }

  syncConfigAsync(direction: 'from-kit' | 'to-kit'): Promise<void> {
    return syncKitConfigAsync(this, direction)
  }
}

export const storagePlugin = definePlugin('plugin-storage', 'storage', [], ctx =>
  Storage.open(ctx.options, run => ctx.publish('runs.changed', run)))
