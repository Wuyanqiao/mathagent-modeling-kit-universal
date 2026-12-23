import { randomUUID } from 'node:crypto'
import { realpathSync, statSync, unlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import type { CliAgent, ModelTarget, RunRecord } from '@modus/shared'
import { definePlugin, type HarnessContext } from '../plugin'
import { findExecutables, runProcess, type ProcessOptions, type ProcessResult } from '../process'

const commands: Record<CliAgent, string> = { codex: 'codex', 'claude-code': 'claude', dsh: 'dsh' }

export interface InstalledCli {
  agent: CliAgent
  executable: string
  version?: string
}

export interface CliRunOptions extends Pick<ProcessOptions, 'signal' | 'timeoutMs' | 'onStdout' | 'onStderr'> {
  workspace: string
  workspaceId?: string
  runId?: string
  sessionId?: string
  model?: string
  mcp?: { command: string; args: string[] }
}

function tomlLiteral(value: string) {
  if (/['\r\n]/.test(value)) throw new Error('Invalid Codex MCP argument')
  return "'" + value + "'"
}

function launchArgs(agent: CliAgent, options: CliRunOptions, temporary: (data: object) => string): string[] {
  const { model, mcp } = options
  const selected = model ? ['--model', model] : []
  switch (agent) {
    case 'codex': {
      const server = 'mcp_servers.modus-mcp'
      const config = mcp ? [
        '-c', `${server}.command=${tomlLiteral(mcp.command)}`,
        '-c', `${server}.args=[${mcp.args.map(tomlLiteral).join(',')}]`,
      ] : []
      return ['exec', '--skip-git-repo-check', '--sandbox', 'workspace-write', ...config, ...selected, '-']
    }
    case 'claude-code': {
      const config = mcp ? ['--mcp-config', temporary({ mcpServers: { 'modus-mcp': mcp } })] : []
      return ['--print', ...selected, ...config]
    }
    case 'dsh': {
      const operations = [
        ...(model ? [{ id: 'agent-default-model', config: { model } }] : []),
        ...(mcp ? [{ insert: [{
          id: 'modus-mcp', name: '@deepseek-ai/dsh-mcp-client',
          config: { serverName: 'modus-mcp', transport: 'stdio', ...mcp, toolCallTimeoutMs: 300_000, failOnStartupError: false },
        }] }] : []),
      ]
      const patch = operations.length ? ['--patch', temporary(operations)] : []
      return ['headless', ...patch, '--permission-mode', 'workspace-write', '-']
    }
  }
}

export class CliBridge {
  private readonly lifetime = new AbortController()
  private readonly active = new Map<string, { cancel: AbortController; task: Promise<ProcessResult> }>()

  constructor(private readonly ctx: HarnessContext) {}

  async detect(): Promise<InstalledCli[]> {
    const { signal } = this.lifetime
    const installed = await Promise.all((Object.keys(commands) as CliAgent[]).map(async agent => {
      for (const executable of findExecutables(commands[agent])) {
        try {
          const { stdout, stderr, code } = await runProcess(executable, ['--version'], { timeoutMs: 8000, signal })
          if (!code) return { agent, executable, version: (stdout || stderr).trim().split(/\r?\n/)[0]! }
        } catch {
          signal.throwIfAborted()
        }
      }
      return undefined
    }))
    return installed.filter(item => item !== undefined)
  }

  async targets(): Promise<Extract<ModelTarget, { kind: 'cli' }>[]> {
    return (await this.detect()).map(({ agent }) => ({ kind: 'cli', agent }))
  }

  async run(agent: CliAgent, prompt: string, options: CliRunOptions): Promise<ProcessResult> {
    this.lifetime.signal.throwIfAborted()
    if (!Object.hasOwn(commands, agent)) throw new Error('Unknown CLI agent')
    if (!options.mcp && this.ctx.options.cliMcp) options = { ...options, mcp: this.ctx.options.cliMcp }
    const runId = options.runId ?? randomUUID()
    if (this.active.has(runId)) throw new Error('CLI run already active')
    const cancel = new AbortController()
    const signals = [this.lifetime.signal, cancel.signal]
    if (options.signal) signals.push(options.signal)
    const signal = AbortSignal.any(signals)
    const task = Promise.resolve().then(() => this.execute(runId, agent, prompt, options, signal))
    this.active.set(runId, { cancel, task })
    try {
      return await task
    } finally {
      this.active.delete(runId)
    }
  }

  private async execute(
    runId: string, agent: CliAgent, prompt: string, options: CliRunOptions, signal: AbortSignal,
  ): Promise<ProcessResult> {
    const { kitDir, dataDir } = this.ctx.options
    const record: RunRecord = {
      id: runId, name: agent, source: 'cli', input: { prompt, workspace: options.workspace },
      model: { kind: 'cli', agent, ...(options.model && { model: options.model }) },
      ...(options.workspaceId && { workspaceId: options.workspaceId }),
      ...(options.sessionId && { sessionId: options.sessionId }),
      status: 'running', startedAt: new Date().toISOString(),
    }
    this.ctx.storage.saveRun(record)
    const output = { stdout: '', stderr: '' }
    const streamTo = (stream: 'stdout' | 'stderr') => (delta: string) => {
      output[stream] += delta
      this.ctx.publish('cli.output', { runId, stream, delta })
      if (stream === 'stdout') options.onStdout?.(delta)
      else options.onStderr?.(delta)
    }
    const files: string[] = []
    const temporary = (data: object) => {
      const path = join(dataDir, `cli-${randomUUID()}.${agent === 'dsh' ? 'yml' : 'json'}`)
      writeFileSync(path, JSON.stringify(data), { flag: 'wx', mode: 0o600 })
      files.push(path)
      return path
    }
    try {
      signal.throwIfAborted()
      const cwd = realpathSync(options.workspace)
      if (!statSync(cwd).isDirectory()) throw new Error('CLI workspace must be a directory')
      const executable = findExecutables(commands[agent])[0]
      if (!executable) throw new Error(`CLI unavailable: ${agent}`)
      const args = launchArgs(agent, options, temporary)
      const instructions = [
        `Modus workspace: ${cwd}`,
        `Use the embedded skill in ${join(kitDir, 'skills/pack-modeling-core/math-modeling-orchestrator/SKILL.md')}.`,
        `Keep project changes inside the workspace. Respect intake confirmation and human decisions.`,
        ...(options.mcp ? [`Modus MCP (stdio): ${JSON.stringify(options.mcp)}`] : []),
      ].join('\n')
      const result = await runProcess(executable, args, {
        cwd, input: instructions + '\n\n' + prompt + '\n', signal, timeoutMs: options.timeoutMs ?? 1_800_000,
        env: { MODUS_WORKSPACE: cwd, MATHAGENT_KIT_ROOT: kitDir, MATHAGENT_CONFIG: this.ctx.options.configPath },
        onStdout: streamTo('stdout'), onStderr: streamTo('stderr'),
      })
      this.ctx.storage.saveRun({
        ...record, status: result.code === 0 ? 'succeeded' : 'failed', output: { ...result },
        ...(result.code && { error: result.stderr || `CLI exited ${result.code}` }),
        finishedAt: new Date().toISOString(),
      })
      return result
    } catch (error) {
      this.ctx.storage.saveRun({
        ...record, status: signal.aborted ? 'aborted' : 'failed', output,
        error: String(error), finishedAt: new Date().toISOString(),
      })
      throw error
    } finally {
      for (const path of files) unlinkSync(path)
    }
  }

  abort(runId: string) { this.active.get(runId)?.cancel.abort() }

  async dispose() {
    this.lifetime.abort()
    await Promise.allSettled([...this.active.values()].map(item => item.task))
  }
}

export const cliBridgePlugin = definePlugin('plugin-cli-bridge', 'cli', ['storage'], ctx => new CliBridge(ctx))
