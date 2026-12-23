import {
  appendFileSync, closeSync, lstatSync, mkdirSync, openSync, readSync, renameSync,
  unlinkSync, watch, writeFileSync, type FSWatcher,
} from 'node:fs'
import { join, relative } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import type { HarnessContext } from '@modus/harness-core'
import type { JsonObject, McpBridgeEvent, RunRecord } from '@modus/shared'

const fileName = 'mcp-events.jsonl'
const maxBytes = 1024 * 1024
const checkpoint = 'mcp:last-event-id'

function isObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function isDate(value: unknown): value is string {
  return typeof value === 'string' && value.length <= 64 &&
    /^\d{4}-\d\d-\d\dT[\d:.Z+-]+$/.test(value) && Number.isFinite(Date.parse(value))
}

function safeText(text: string, limit: number) {
  if (/\b(?:bearer|basic)\s+|\bsk-[\w-]{8,}|(?:token|password|api[_-]?key|secret|authorization)["']?\s*[:=]|:\/\/[^/\s]*@/i.test(text)) {
    return '[redacted]'
  }
  return text.replace(/[\x00-\x1f]/g, ' ').slice(0, limit)
}

// Use the same allowlist on both sides of the file boundary. Never serialize tool
// arguments, raw results, headers or other client-supplied metadata.
function asEvent(raw: unknown): McpBridgeEvent | undefined {
  if (!isObject(raw)) return
  const { id, runId, timestamp, transport, type, tool, workspace, data } = raw
  const identifier = (value: unknown): value is string =>
    typeof value === 'string' && /^[\w.:-]{1,160}$/.test(value) && safeText(value, 160) === value
  if (!identifier(id) || !identifier(runId) || !identifier(tool) || !isDate(timestamp) ||
      (transport !== 'stdio' && transport !== 'http' && transport !== 'sse') ||
      (type !== 'start' && type !== 'progress' && type !== 'complete' && type !== 'error' && type !== 'workspace-changed')) return
  const event: McpBridgeEvent = { id, runId, timestamp, transport, type, tool }
  if (typeof workspace === 'string' && workspace && safeText(workspace, 4096) === workspace) event.workspace = workspace
  if (!isObject(data)) return event
  const clean: JsonObject = {}
  const { client, startedAt, durationMs, summary, error, cancelled } = data
  if (isObject(client) && typeof client.name === 'string') {
    clean.client = {
      name: safeText(client.name, 128),
      ...(typeof client.version === 'string' && { version: safeText(client.version, 64) }),
    }
  }
  if (isDate(startedAt)) clean.startedAt = startedAt
  if (typeof durationMs === 'number' && durationMs >= 0 && Number.isFinite(durationMs)) clean.durationMs = durationMs
  if (typeof summary === 'string') clean.summary = safeText(summary, 512)
  if (typeof error === 'string') clean.error = safeText(error, 512)
  if (typeof cancelled === 'boolean') clean.cancelled = cancelled
  if (Object.keys(clean).length) event.data = clean
  return event
}

function regularFile(path: string) {
  const stat = lstatSync(path, { throwIfNoEntry: false })
  if (stat && (!stat.isFile() || stat.nlink !== 1)) throw new Error('Expected a private MCP event file')
  return stat
}

function readTail(path: string, size: number, limit: number) {
  const fd = openSync(path, 'r')
  try {
    const bytes = Buffer.alloc(Math.min(size, limit))
    let offset = 0
    while (offset < bytes.length) {
      const length = readSync(fd, bytes, offset, bytes.length - offset, size - bytes.length + offset)
      if (!length) break
      offset += length
    }
    return bytes.subarray(0, offset)
  } finally {
    closeSync(fd)
  }
}

function readLog(path: string, size: number) {
  const bytes = readTail(path, size, maxBytes)
  return size > maxBytes ? bytes.subarray(bytes.indexOf(10) + 1) : bytes
}

// Recover from a writer that exited while holding the lock. Never evict a live
// writer on a slow filesystem. Give a newly-created empty lock time to get its PID.
function recoverLock(path: string) {
  try {
    const stat = regularFile(path)
    if (!stat || Date.now() - stat.mtimeMs < 200) return
    const owner = Number(readTail(path, stat.size, 16))
    if (Number.isSafeInteger(owner) && owner > 0 && owner <= 0x7fffffff) {
      try { process.kill(owner, 0); return } catch (error) {
        if ((error as NodeJS.ErrnoException).code !== 'ESRCH') return
      }
    }
    const current = regularFile(path)
    if (current?.ino === stat.ino && current.ctimeMs === stat.ctimeMs) unlinkSync(path)
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error
  }
}

// Serialize rotation and append across independent stdio/HTTP processes. The
// critical section contains only synchronous local file operations.
export async function appendMcpEvent(dataDir: string, event: McpBridgeEvent): Promise<void> {
  const clean = asEvent(event)
  if (!clean) throw new Error('Invalid MCP event')
  const path = join(dataDir, fileName)
  const lock = path + '.lock'
  mkdirSync(dataDir, { recursive: true, mode: 0o700 })
  const deadline = Date.now() + 5000
  for (;;) {
    try {
      writeFileSync(lock, String(process.pid), { flag: 'wx', mode: 0o600 })
      break
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== 'EEXIST' || Date.now() >= deadline) throw error
      recoverLock(lock)
      await delay(10 + Math.random() * 20)
    }
  }
  try {
    const size = regularFile(path)?.size ?? 0
    let line = JSON.stringify(clean) + '\n'
    // Separate an interrupted write from the next complete event.
    if (size && readTail(path, size, 1)[0] !== 10) line = '\n' + line
    if (size + Buffer.byteLength(line) > maxBytes) {
      regularFile(path + '.1')
      renameSync(path, path + '.1')
      // A pre-existing log from another writer may already exceed the cap.
      if (size > maxBytes) writeFileSync(path + '.1', readLog(path + '.1', size))
    }
    appendFileSync(path, line, { mode: 0o600 })
  } finally {
    unlinkSync(lock)
  }
}

interface Snapshot {
  key: string
  bytes: Buffer
}

function readEvents(path: string, previous: Snapshot | undefined, events: McpBridgeEvent[]): Snapshot | undefined {
  const stat = regularFile(path)
  if (!stat) return
  const key = [stat.dev, stat.ino, stat.size, stat.mtimeMs, stat.ctimeMs].join(':')
  if (previous?.key === key) return previous
  const log = readLog(path, stat.size)
  const bytes = log.subarray(0, log.lastIndexOf(10) + 1)
  // Only advance over complete records, including when a UTF-8 character spans writes.
  const offset = previous && bytes.subarray(0, previous.bytes.length).equals(previous.bytes) ? previous.bytes.length : 0
  for (const line of bytes.toString('utf8', offset).split('\n')) {
    if (!line || line.length > 32_768) continue
    try {
      const event = asEvent(JSON.parse(line))
      if (event) events.push(event)
    } catch { /* Ignore a damaged line and continue with the next event. */ }
  }
  return { key, bytes }
}

export class McpEventWatcher {
  private readonly ctx: HarnessContext
  private readonly path: string
  private readonly seen = new Set<string>()
  private snapshots: (Snapshot | undefined)[] = []
  private watcher?: FSWatcher
  private timer?: NodeJS.Timeout
  private pending?: NodeJS.Timeout
  private latest?: string
  private failed = false
  private disposed = false

  constructor(ctx: HarnessContext) {
    this.ctx = ctx
    this.path = join(ctx.options.dataDir, fileName)
  }

  async start(): Promise<void> {
    if (this.timer || this.disposed) return
    const dir = this.ctx.options.dataDir
    mkdirSync(dir, { recursive: true, mode: 0o700 })
    try {
      this.watcher = watch(dir, { persistent: false }, (_, name) => {
        if (name && name !== fileName && name !== fileName + '.1') return
        if (!this.disposed && !this.pending) {
          this.pending = setTimeout(() => {
            delete this.pending
            this.scan()
          }, 20).unref()
        }
      })
      this.watcher.on('error', () => this.watcher?.close())
    } catch { /* Polling also covers missed notifications and unsupported file systems. */ }
    this.timer = setInterval(() => this.scan(), 1000).unref()
    this.scan()
  }

  async dispose(): Promise<void> {
    if (this.disposed) return
    this.disposed = true
    this.watcher?.close()
    clearInterval(this.timer)
    clearTimeout(this.pending)
    if (this.timer) this.scan()
  }

  private scan() {
    try {
      this.importEvents()
      this.failed = false
    } catch {
      // Keep the previous snapshots for retry if the store is temporarily busy.
      if (!this.failed) this.ctx.publish('bridge.stderr', { message: 'Could not synchronize MCP events' })
      this.failed = true
    }
  }

  private importEvents() {
    const events: McpBridgeEvent[] = []
    const next = [this.path + '.1', this.path].map((path, index) => {
      try { return readEvents(path, this.snapshots[index], events) }
      catch { return this.snapshots[index] }
    })
    if (events.length) {
      const { storage } = this.ctx
      const last = this.snapshots.length ? undefined : storage.getConfig<string>(checkpoint)
      const cursor = events.findIndex(event => event.id === last)
      for (const [i, event] of events.entries()) {
        if (this.seen.has(event.id)) continue
        if (i > cursor) {
          this.saveRun(event)
          this.ctx.publish('mcp.event', event)
          this.latest = event.id
        }
        this.seen.add(event.id)
        // More IDs than can fit in the two bounded JSONL files.
        if (this.seen.size > 32_768) this.seen.delete(this.seen.values().next().value!)
      }
    }
    if (this.latest) {
      this.ctx.storage.saveConfig(checkpoint, this.latest)
      delete this.latest
    }
    this.snapshots = next
  }

  private saveRun(event: McpBridgeEvent) {
    if (event.type === 'workspace-changed') return
    const { storage } = this.ctx
    const { runId, timestamp, workspace, data } = event
    const old = storage.getRun(runId)
    if (old && (old.source !== 'mcp' || old.status !== 'running' || event.type === 'start')) return
    const workspaceId = old?.workspaceId ?? (workspace && storage.listWorkspaces().find(
      item => item.id === workspace || relative(item.path, workspace) === '',
    )?.id)
    const run: RunRecord = {
      id: runId, source: 'mcp', name: event.tool, status: 'running',
      startedAt: old?.startedAt ?? (typeof data?.startedAt === 'string' ? data.startedAt : timestamp),
      ...(workspaceId && { workspaceId }),
      input: {
        ...(isObject(old?.input) && old.input), transport: event.transport,
        ...(workspace && { workspace }), ...(data?.client && { client: data.client }),
      },
    }
    if (typeof data?.summary === 'string') run.output = data.summary
    if (event.type === 'complete' || event.type === 'error') {
      run.status = data?.cancelled ? 'aborted' : event.type === 'error' ? 'failed' : 'succeeded'
      run.finishedAt = timestamp
      if (typeof data?.durationMs === 'number') run.durationMs = data.durationMs
      if (typeof data?.error === 'string') run.error = data.error
    }
    // The storage plugin publishes runs.changed after saving.
    storage.saveRun(run)
  }
}
