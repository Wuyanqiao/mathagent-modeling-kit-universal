import { execFile, spawn, type ChildProcess, type ChildProcessWithoutNullStreams } from 'node:child_process'
import { accessSync, constants, statSync } from 'node:fs'
import { delimiter, isAbsolute, join } from 'node:path'
import { promisify } from 'node:util'

const windows = process.platform === 'win32'

/** Ignore implicit current-directory lookups. A workspace may contain an untrusted executable. */
export function findExecutables(command: string): string[] {
  const paths = isAbsolute(command)
    ? [command]
    : (process.env.PATH ?? '').split(delimiter)
      .map(dir => dir.replace(/^"|"$/g, ''))
      .filter(isAbsolute)
      .map(dir => join(dir, command))
  const suffixes = windows && !/\.(exe|com|cmd|bat)$/i.test(command) ? ['.exe', '.com', '.cmd', '.bat'] : ['']
  const files = new Set<string>()
  for (const path of paths) {
    for (const ext of suffixes) {
      const file = path + ext
      try {
        accessSync(file, constants.X_OK)
        if (statSync(file).isFile()) files.add(file)
      } catch {
        // Continue to the next PATH entry.
      }
    }
  }
  return [...files]
}

export interface ProcessOptions {
  cwd?: string
  env?: NodeJS.ProcessEnv
  inheritEnv?: boolean
  input?: string | Uint8Array
  signal?: AbortSignal
  timeoutMs?: number
  maxBytes?: number
  onStdout?: (chunk: string) => void
  onStderr?: (chunk: string) => void
}

export interface ProcessResult {
  code: number
  stdout: string
  stderr: string
}

const cmdExe = (name: string) => join(process.env.SystemRoot ?? 'C:\\Windows', 'System32', name)

/** Long-lived protocols own their pipes and cancellation. The launch options only affect spawn. */
export function spawnProcess(
  command: string, args: readonly string[], options: Pick<ProcessOptions, 'cwd' | 'env' | 'inheritEnv'> = {},
): ChildProcessWithoutNullStreams {
  const env = options.inheritEnv === false ? options.env ?? {} : { ...process.env, ...options.env }
  const launch = { cwd: options.cwd, env, windowsHide: true, detached: !windows }
  if (windows && /\.(cmd|bat)$/i.test(command)) {
    // Windows npm wrappers require cmd.exe. Keep free-form input on stdin.
    const parts = [command, ...args]
    if (parts.some(part => /["%!^&|<>\r\n]/.test(part))) {
      throw new TypeError('Unsafe Windows batch argument. Use a native executable or pass input on stdin.')
    }
    const line = '"' + parts.map(part => '"' + part + '"').join(' ') + '"'
    return spawn(cmdExe('cmd.exe'), ['/d', '/v:off', '/s', '/c', line], {
      ...launch, windowsVerbatimArguments: true,
    })
  }
  return spawn(command, args, launch)
}

const execute = promisify(execFile)

// Some Windows hosts disallow the WMI query used by taskkill. PowerShell 7 can
// still follow the parent handles of our own subprocesses without WMI.
async function killWindowsChildren(pid: number) {
  const pwsh = join(process.env.ProgramFiles ?? 'C:\\Program Files', 'PowerShell/7/pwsh.exe')
  const { stdout } = await execute(pwsh, [
    '-NoProfile', '-NonInteractive', '-Command',
    'Get-Process | ForEach-Object { $parentId = $_.Parent.Id; if ($parentId) { "$($_.Id) $parentId" } }',
  ], { windowsHide: true, timeout: 5000 })
  const children = new Map<number, number[]>()
  for (const match of stdout.matchAll(/^(\d+) (\d+)\r?$/gm)) {
    const parent = Number(match[2])
    children.set(parent, [...(children.get(parent) ?? []), Number(match[1])])
  }
  const descendants = new Set([pid])
  for (const parent of descendants) {
    for (const child of children.get(parent) ?? []) descendants.add(child)
  }
  descendants.delete(pid)
  for (const child of [...descendants].reverse()) {
    try { process.kill(child, 'SIGKILL') } catch { /* Already exited. */ }
  }
}

/** POSIX children inherit our new process group. On Windows taskkill walks descendant PIDs. */
export async function killProcessTree(child: ChildProcess): Promise<void> {
  const { pid } = child
  if (!pid) return
  const exited = child.exitCode !== null || child.signalCode !== null
    ? Promise.resolve()
    : new Promise<void>(resolve => child.once('exit', () => resolve()))
  if (!windows) {
    try {
      process.kill(-pid, 'SIGKILL')
    } catch {
      if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL')
    }
    return exited
  }
  if (child.exitCode !== null || child.signalCode !== null) return
  try {
    await execute(cmdExe('taskkill.exe'), ['/PID', String(pid), '/T', '/F'], {
      windowsHide: true, timeout: 5000,
    })
  } catch {
    if (child.exitCode !== null || child.signalCode !== null) return
    await killWindowsChildren(pid).catch(() => {})
    if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL')
  }
  await exited
}

/** Resolve non-zero exits so callers can still inspect structured error output. */
export async function runProcess(
  command: string, args: readonly string[], options: ProcessOptions = {},
): Promise<ProcessResult> {
  const { signal, timeoutMs, maxBytes = 32 * 1024 * 1024 } = options
  signal?.throwIfAborted()
  const child = spawnProcess(command, args, options)
  return new Promise<ProcessResult>((resolve, reject) => {
    let termination: Promise<void> | undefined
    let outputBytes = 0
    const result = { stdout: '', stderr: '' }
    const stop = (reason: unknown) => {
      termination ??= killProcessTree(child).then(() => reject(reason), reject)
    }
    const abort = () => stop(signal?.reason)
    signal?.addEventListener('abort', abort, { once: true })
    const timer = timeoutMs && setTimeout(() => {
      stop(new DOMException(`Process timed out after ${timeoutMs} ms`, 'TimeoutError'))
    }, timeoutMs)
    for (const stream of ['stdout', 'stderr'] as const) {
      const onData = stream === 'stdout' ? options.onStdout : options.onStderr
      child[stream].setEncoding('utf8').on('data', (chunk: string) => {
        if (termination) return
        outputBytes += Buffer.byteLength(chunk)
        if (outputBytes > maxBytes) return stop(new RangeError('Process output limit exceeded'))
        result[stream] += chunk
        try {
          onData?.(chunk)
        } catch (error) {
          stop(error)
        }
      })
      child[stream].on('error', stop)
    }
    child.once('error', stop)
    child.once('close', (code, exitSignal) => {
      if (timer) clearTimeout(timer)
      signal?.removeEventListener('abort', abort)
      if (termination) return
      if (code === null) reject(new Error(`Process terminated by ${exitSignal}`))
      else resolve({ ...result, code })
    })
    child.stdin.on('error', (error: NodeJS.ErrnoException) => {
      if (error.code !== 'EPIPE') stop(error)
    })
    child.stdin.end(options.input)
  })
}
