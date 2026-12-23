import type { ChildProcessWithoutNullStreams } from 'node:child_process'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { MODUS_SEMVER, type JsonObject } from '@modus/shared'
import type { HarnessContext } from '../plugin'
import { killProcessTree, spawnProcess } from '../process'

export interface KitCallOptions {
  timeoutMs?: number
  signal?: AbortSignal
  onDispatch?: () => void
  /** A caller already recording this call can opt out of duplicate telemetry. */
  telemetry?: false | { runId?: string; workspaceId?: string; sessionId?: string }
}

interface Worker {
  process: ChildProcessWithoutNullStreams
  key: string
  stderr: string
  initialization?: unknown
  pending?: {
    id: number
    resolve(value: unknown): void
    reject(reason: unknown): void
  }
}

export class KitRpcError extends Error {
  constructor(readonly code: number, message: string, readonly data?: unknown) {
    super(message)
    this.name = 'KitRpcError'
  }
}

/**
 * The kit reads one request at a time and cannot interrupt Python synchronously.
 * Queue here so killing an active request never kills another caller's work.
 * A fresh worker handles the next request. Never replay a possibly mutating call.
 */
export class KitWorker {
  private active: Worker | undefined
  private sequence = 0
  private queue = Promise.resolve()
  private readonly lifetime = new AbortController()

  constructor(private readonly ctx: Pick<HarnessContext, 'options' | 'publish' | 'python'>) {}

  get pid() { return this.active?.process.pid }

  async request(method: string, params: JsonObject, options: KitCallOptions = {}): Promise<unknown> {
    const signals = [this.lifetime.signal]
    if (options.signal) signals.push(options.signal)
    const timeout = options.timeoutMs ?? 300_000
    if (timeout > 0) signals.push(AbortSignal.timeout(timeout))
    const signal = AbortSignal.any(signals)
    signal.throwIfAborted()
    let started = false
    const task = this.queue.then(async () => {
      started = true
      signal.throwIfAborted()
      const worker = await this.connect(signal, params.name === 'export_docx', method === 'initialize' ? params : undefined)
      if (method === 'initialize') return worker.initialization
      options.onDispatch?.()
      return this.exchange(worker, method, params, signal)
    })
    this.queue = task.then(() => {}, () => {})
    // Even queued callers can cancel immediately.
    return new Promise((resolve, reject) => {
      const abort = () => { if (!started) reject(signal.reason) }
      signal.addEventListener('abort', abort, { once: true })
      void task.then(resolve, reject).finally(() => signal.removeEventListener('abort', abort))
    })
  }

  private async connect(signal: AbortSignal, word: boolean, initialize?: JsonObject): Promise<Worker> {
    const { kitDir } = this.ctx.options
    const python = await this.ctx.python.resolve(signal)
    const env = this.ctx.python.environment(python, word)
    const key = JSON.stringify([python, env])
    signal.throwIfAborted()
    if (this.active?.key === key && this.active.process.exitCode === null && !this.active.process.signalCode) {
      return this.active
    }
    if (this.active) await this.stop(this.active, new Error('Python environment changed'))
    signal.throwIfAborted()
    const child = spawnProcess(python, ['-B', '-u', '-X', 'utf8', join(kitDir, 'bin/mcp_entry.py')], {
      cwd: kitDir, env,
    })
    const worker: Worker = { process: child, key, stderr: '' }
    this.active = worker
    const fail = (error: Error) => { void this.stop(worker, error) }
    child.once('error', fail)
    child.stdin.on('error', fail)
    child.stdout.on('error', fail)
    child.stderr.on('error', fail)
    child.stderr.setEncoding('utf8').on('data', (message: string) => {
      worker.stderr = (worker.stderr + message).slice(-4096)
      this.ctx.publish('bridge.stderr', { message })
    })
    child.once('close', (code, exitSignal) => {
      fail(new Error(`MathAgent worker exited (${code ?? exitSignal}) ${worker.stderr.trim()}`))
    })
    const lines = createInterface({ input: child.stdout, crlfDelay: Infinity })
    lines.on('error', fail)
    lines.on('line', line => {
      if (!line.trim() || this.active !== worker) return
      try {
        const response = JSON.parse(line)
        if (response.jsonrpc !== '2.0') throw new Error('Invalid JSON-RPC version')
        if (response.method && response.id === undefined) return
        const pending = worker.pending
        if (!pending || pending.id !== response.id) throw new Error('Unexpected JSON-RPC response ID')
        if (response.error) pending.reject(new KitRpcError(response.error.code, response.error.message, response.error.data))
        else if ('result' in response) pending.resolve(response.result)
        else throw new Error('JSON-RPC result missing')
      } catch (error) {
        fail(new Error('Invalid MathAgent response', { cause: error }))
      }
    })
    try {
      worker.initialization = await this.exchange(worker, 'initialize', initialize ?? {
        protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'Modus', version: MODUS_SEMVER },
      }, signal)
      child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n')
      return worker
    } catch (error) {
      await this.stop(worker, error)
      throw error
    }
  }

  private async exchange(worker: Worker, method: string, params: JsonObject, signal: AbortSignal): Promise<unknown> {
    signal.throwIfAborted()
    if (this.active !== worker) throw new Error('MathAgent worker disconnected')
    const id = ++this.sequence
    const abort = () => { void this.stop(worker, signal.reason) }
    signal.addEventListener('abort', abort, { once: true })
    try {
      return await new Promise((resolve, reject) => {
        worker.pending = { id, resolve, reject }
        worker.process.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n')
      })
    } finally {
      signal.removeEventListener('abort', abort)
      delete worker.pending
    }
  }

  private async stop(worker: Worker, reason: unknown): Promise<void> {
    if (this.active !== worker) return
    this.active = undefined
    const child = worker.process
    if (!worker.pending && child.exitCode === null && child.signalCode === null && child.stdin.writable) {
      // Between requests, EOF lets the kit close normally without invoking taskkill.
      await new Promise<void>(resolve => {
        const timer = setTimeout(resolve, 1000)
        child.once('exit', () => { clearTimeout(timer); resolve() })
        child.stdin.end()
      })
    }
    try {
      if (child.exitCode === null && child.signalCode === null) await killProcessTree(child)
    } finally {
      worker.pending?.reject(reason)
    }
  }

  async dispose() {
    this.lifetime.abort()
    if (this.active) await this.stop(this.active, this.lifetime.signal.reason)
    await this.queue
  }
}
