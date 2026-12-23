import { randomUUID } from 'node:crypto'
import { basename } from 'node:path'
import {
  DEFAULT_EXECUTION_POLICY, type AgentMessage, type AgentSession, type AgentStreamEvent,
  type ApprovalCard, type ApprovalResponse, type Attachment, type ExecutionPolicy, type IntakeAnswers,
  type JsonObject, type JsonValue, type McpToolDefinition, type McpToolResult, type ModelTarget,
  type ProviderConfig, type RunRecord, type TokenUsage, type ToolCall,
} from '@modus/shared'
import { definePlugin, type HarnessContext } from '../plugin'
import { WorkspaceBoundaryError, WorkspaceInspector } from '../workspace'
import { Approvals, cardEvents, decisionOptions, Denied } from '../agent/approvals'
import { addUsage, contextWindow, history, instructions } from '../agent/context'
import { extractAttachment, runWorkspacePython } from '../agent/python'
import { approvalReason, fileTool, fileTools, guardArguments, imageTool, textResult } from '../agent/policy'
import { runSource } from '../telemetry'
import type { LlmAttachment, LlmConfig, LlmMessage, LlmToolCall } from './llm-providers'

export interface AgentRequest {
  workspace: string
  workspaceId?: string
  sessionId?: string
  text: string
  config: LlmConfig
  providerId?: string
  policy?: ExecutionPolicy
  attachments?: Attachment[]
  signal?: AbortSignal
  maxTurns?: number
  contextTokens?: number
}

export type ModelRequest = Omit<AgentRequest, 'config' | 'providerId'> & { model: ModelTarget }
type CliRequest = ModelRequest & { model: Extract<ModelTarget, { kind: 'cli' }> }

type Assistant = Extract<AgentMessage, { role: 'assistant' }>
type StreamData<T> = T extends unknown ? Omit<T, 'messageId' | 'sessionId'> : never
const now = () => new Date().toISOString()

function output(result: McpToolResult) {
  return result.content.map(c => c.type === 'text' ? c.text
    : c.type === 'resource' ? JSON.stringify(c.resource) : '[image ' + c.mimeType + ']').join('\n')
    || JSON.stringify(result.structuredContent ?? {})
}

interface Turn {
  session: AgentSession
  message: Assistant
  workspace: WorkspaceInspector
  signal: AbortSignal
}

export class AgentRuntime {
  private readonly approvals
  private readonly active = new Map<string, { controller: AbortController; task: Promise<Assistant> }>()
  private closed = false

  constructor(private readonly ctx: HarnessContext) {
    this.approvals = new Approvals(ctx)
  }

  respond(response: ApprovalResponse) { this.approvals.respond(response) }
  abort(sessionId: string) { this.active.get(sessionId)?.controller.abort() }

  async dispose() {
    this.closed = true
    for (const item of this.active.values()) item.controller.abort()
    await Promise.allSettled(Array.from(this.active.values(), item => item.task))
  }

  /** IPC-facing model selection. Credentials stay in the main process. */
  send(request: ModelRequest) {
    const { model, ...rest } = request
    if (model.kind === 'cli') return this.run({ ...rest, model })
    const key = 'provider:' + model.providerId
    const config = this.ctx.storage.getConfig<ProviderConfig>(key)
    if (!config?.enabled || !config.models.includes(model.model)) throw new Error('Model is unavailable')
    return this.run({
      ...rest, providerId: model.providerId,
      config: {
        provider: config.provider, baseUrl: config.baseUrl, openaiApi: config.openaiApi,
        apiKey: this.ctx.storage.secrets.get(key), model: model.model,
      },
    })
  }

  run(request: AgentRequest | CliRequest): Promise<Assistant> {
    if (this.closed) throw new Error('Agent disposed')
    const id = request.sessionId ?? randomUUID()
    if (this.active.has(id)) throw new Error('Session already running')
    const controller = new AbortController()
    const signal = request.signal ? AbortSignal.any([request.signal, controller.signal]) : controller.signal
    const task = Promise.resolve().then(() => this.execute(id, request, signal)).finally(() => this.active.delete(id))
    this.active.set(id, { controller, task })
    return task
  }

  private status(session: AgentSession, status: AgentSession['status']) {
    session.status = status
    session.updatedAt = now()
    this.ctx.storage.saveSession(session)
    this.ctx.publish('agent.session', { ...session })
  }

  private stream(turn: Turn, data: StreamData<AgentStreamEvent>) {
    this.ctx.publish('agent.stream', { sessionId: turn.session.id, messageId: turn.message.id, ...data })
  }

  private async execute(id: string, request: AgentRequest | CliRequest, signal: AbortSignal) {
    const { storage, bridge, extensions, providers } = this.ctx
    const workspace = new WorkspaceInspector(request.workspace)
    const existing = storage.getSession(id)
    const start = now()
    const known = storage.listWorkspaces().find(w => w.path === workspace.root)
    const workspaceId = request.workspaceId ?? known?.id ?? workspace.root
    const saved = storage.getWorkspace(workspaceId)
    if (existing?.workspaceId && existing.workspaceId !== workspaceId || saved && saved.path !== workspace.root) {
      throw new Error('Session or workspace path mismatch')
    }
    storage.saveWorkspace({
      id: workspaceId, name: basename(workspace.root), path: workspace.root, pinned: false,
      createdAt: start, ...saved, lastOpenedAt: start,
    })
    const model: ModelTarget = 'model' in request ? request.model : {
      kind: 'llm', providerId: request.providerId ?? request.config.provider, model: request.config.model,
    }
    const session: AgentSession = {
      id, model, workspaceId, title: existing?.title ?? request.text.slice(0, 100),
      createdAt: existing?.createdAt ?? start, updatedAt: start, status: 'running',
      policy: request.policy ?? existing?.policy ?? DEFAULT_EXECUTION_POLICY,
    }
    const run: RunRecord = {
      id: randomUUID(), source: 'agent', name: 'modeling', sessionId: id, workspaceId, model,
      input: request.text, startedAt: start, status: 'running',
    }
    const usage: TokenUsage = { inputTokens: 0, outputTokens: 0 }
    const turn: Turn = {
      session, workspace, signal, message: {
        role: 'assistant', content: '', id: randomUUID(), sessionId: id, createdAt: start, approvals: [],
      },
    }
    this.status(session, 'running')
    storage.saveRun(run)
    try {
      signal.throwIfAborted()
      const past = history(storage.listMessages(id))
      const user: AgentMessage = {
        sessionId: id, id: randomUUID(), createdAt: now(), role: 'user', content: request.text,
        ...(request.attachments && { attachments: request.attachments }),
      }
      storage.saveMessage(user)
      if ('model' in request) {
        const cli = this.ctx.get('cli')
        if (!cli) throw new Error('CLI bridge disabled')
        const paths = request.attachments?.map(file => workspace.path(file.relativePath ?? '')) ?? []
        const { agent, model: cliModel } = request.model
        const prompt = [request.text, ...paths].join('\n')
        if (session.policy === 'strict') {
          await this.approvals.request(id, run.id, {
            kind: 'execution', title: agent, reason: 'external-tool', tool: agent,
            description: 'Run local CLI agent in the workspace', arguments: { prompt },
          }, signal, card => this.card(turn, card))
        }
        const result = await cli.run(agent, prompt, {
          signal, workspace: workspace.root, workspaceId, sessionId: id, ...(cliModel && { model: cliModel }),
          onStdout: delta => {
            turn.message.content += delta
            this.stream(turn, { type: 'text', delta })
          },
        })
        if (result.code !== 0) throw new Error(result.stderr || 'Local CLI failed')
        turn.message.content = result.stdout
        storage.saveMessage(turn.message)
        run.output = result.stdout
        run.status = 'succeeded'
        this.stream(turn, { type: 'complete', message: turn.message })
        this.status(session, 'completed')
        return turn.message
      }
      const attachments: LlmAttachment[] = []
      for (const file of request.attachments ?? []) {
        const attachment = await extractAttachment(this.ctx, workspace, file, signal)
        if (attachment.data && request.config.provider === 'deepseek') {
          attachment.text = 'Image available in the workspace at ' + file.relativePath
        }
        attachments.push(attachment)
      }
      const messages: LlmMessage[] = [
        { role: 'system', content: instructions(this.ctx, workspace) }, ...past,
        { role: 'user', content: request.text, attachments },
      ]
      const builtins = await bridge.listTools({ signal })
      for (let i = 0; i < (request.maxTurns ?? 40); i++) {
        signal.throwIfAborted()
        const message: Assistant = {
          role: 'assistant', sessionId: id, id: randomUUID(), createdAt: now(), content: '',
          toolCalls: [], approvals: [],
        }
        turn.message = message
        const tools = [...builtins, ...fileTools, imageTool, ...extensions.listTools()]
        const reserve = Math.ceil(Buffer.byteLength(JSON.stringify(tools)) / 3)
        const compact = contextWindow(messages, Math.max(512, (request.contextTokens ?? 128000) - reserve), past.length + 1)
        if (compact.removed) this.ctx.publish('agent.compacted', { sessionId: id, removed: compact.removed })
        const calls: LlmToolCall[] = []
        for await (const part of providers.stream(request.config, compact.messages, tools, signal)) {
          signal.throwIfAborted()
          if (part.type === 'usage') {
            message.usage = part.usage
          } else if (part.type === 'tool') {
            calls.push(part.call)
          } else {
            if (part.type === 'text') message.content += part.delta
            else message.reasoning = (message.reasoning ?? '') + part.delta
            this.stream(turn, part)
          }
        }
        signal.throwIfAborted()
        if (message.usage) addUsage(usage, message.usage)
        storage.saveMessage(message)
        if (!calls.length) {
          run.output = message.content
          run.status = 'succeeded'
          this.stream(turn, { type: 'complete', message })
          this.status(session, 'completed')
          return message
        }
        messages.push({
          role: 'assistant', content: message.content, toolCalls: calls,
          ...(message.reasoning && { reasoning: message.reasoning }),
        })
        const previews: LlmAttachment[] = []
        for (const call of calls) {
          signal.throwIfAborted()
          const result = await this.tool(turn, call, tools.find(t => t.name === call.name))
          for (const block of result.content) {
            if (block.type === 'image' && previews.length < 4 && request.config.provider !== 'deepseek') {
              previews.push({ name: call.name, mimeType: block.mimeType, data: block.data })
            }
          }
          messages.push({
            role: 'tool', toolCallId: call.id, name: call.name,
            content: output(result), isError: result.isError ?? false,
          })
        }
        if (previews.length) messages.push({ role: 'user', content: 'Tool previews', attachments: previews })
      }
      throw new Error('Agent turn limit reached')
    } catch (error) {
      run.status = signal.aborted ? 'aborted' : 'failed'
      run.error = String(error)
      if (turn.message.content || turn.message.reasoning) storage.saveMessage(turn.message)
      this.status(session, run.status)
      this.stream(turn, signal.aborted ? { type: 'aborted' } : { type: 'error', message: String(error) })
      throw error
    } finally {
      storage.saveRun({ ...run, usage, finishedAt: now() })
    }
  }

  private card(turn: Turn, card: ApprovalCard) {
    const cards = turn.message.approvals!
    const index = cards.findIndex(c => c.id === card.id)
    if (index < 0) cards.push(card)
    else cards[index] = card
    this.ctx.storage.saveMessage(turn.message)
    this.status(turn.session, card.status === 'pending' ? 'awaiting-approval' : 'running')
    this.stream(turn, { type: 'approval', card })
    this.ctx.publish('agent.card', { kind: cardEvents[card.kind], card })
  }

  private async tool(turn: Turn, request: LlmToolCall, definition?: McpToolDefinition) {
    const { session, signal, message } = turn
    const { storage } = this.ctx
    const { name } = request
    const run: RunRecord = {
      id: randomUUID(), source: runSource(name, 'agent'), name, sessionId: session.id, workspaceId: session.workspaceId!,
      startedAt: now(), status: 'running', input: request.arguments,
    }
    const base = {
      id: randomUUID(), name, arguments: request.arguments, runId: run.id, sessionId: session.id, startedAt: run.startedAt,
    }
    const calls = message.toolCalls!
    const position = calls.length
    const record = (call: ToolCall) => {
      calls[position] = call
      storage.saveMessage(message)
      this.stream(turn, { type: 'tool', call })
    }
    storage.saveRun(run)
    record({ ...base, status: 'pending' })
    let result: McpToolResult
    try {
      if (!definition) throw new Error('Unknown tool ' + name)
      const args = await this.authorize(turn, base.id, request, definition)
      signal.throwIfAborted()
      run.input = args
      record({ ...base, arguments: args, status: 'running' })
      result = await this.invoke(turn, name, args)
      signal.throwIfAborted()
      if (result.isError) throw new Error(output(result))
      if (name === 'init_workspace') {
        const workspace = storage.getWorkspace(session.workspaceId!)
        const preset = (args.intake as IntakeAnswers).preset
        if (workspace && preset) {
          const updated = { ...workspace, preset }
          storage.saveWorkspace(updated)
          this.ctx.publish('workspace.changed', updated)
        }
      }
      run.output = result as unknown as JsonValue
      run.status = 'succeeded'
      record({ ...base, arguments: args, status: 'succeeded', result, finishedAt: now() })
    } catch (error) {
      run.status = signal.aborted ? 'aborted' : 'failed'
      run.error = String(error)
      const failed = { ...base, finishedAt: now() }
      if (signal.aborted || error instanceof Denied) record({ ...failed, status: signal.aborted ? 'aborted' : 'denied' })
      else record({ ...failed, status: 'failed', error: run.error })
      signal.throwIfAborted()
      result = textResult(run.error, true)
    } finally {
      storage.saveRun({ ...run, finishedAt: now() })
    }
    storage.saveMessage({
      id: randomUUID(), sessionId: session.id, role: 'tool', toolCallId: base.id,
      createdAt: now(), content: output(result), isError: result.isError ?? false,
    })
    if (!result.isError && (['figure_studio', 'run_python_script', 'write_file'].includes(name) ||
      name === 'select_figure_variant' && !request.arguments.figure_name)) {
      await this.pickVariants(turn)
    }
    return result
  }

  private async authorize(turn: Turn, id: string, request: LlmToolCall, definition: McpToolDefinition) {
    const { signal, session, workspace: ws } = turn
    const { name } = request
    const update = (card: ApprovalCard) => this.card(turn, card)
    const approval = (reason: Extract<ApprovalCard, { kind: 'execution' }>['reason'], args: JsonObject) =>
      this.approvals.request(session.id, id, {
        kind: 'execution', title: name, description: reason, reason, tool: name, arguments: args,
      }, signal, update)
    let args: JsonObject
    try {
      args = guardArguments(ws, name, request.arguments, definition.inputSchema)
    } catch (error) {
      if (error instanceof WorkspaceBoundaryError && session.policy !== 'sprint') {
        await approval('outside-workspace', request.arguments)
      }
      throw error
    }

    if (name === 'init_workspace') {
      const intake = (args.intake ?? {}) as IntakeAnswers
      const checklist = await this.ctx.bridge.checklist({ ...intake, confirmed: false }, { signal })
      const answer = await this.approvals.request(session.id, id, {
        kind: 'intake', title: 'Confirm workspace intake', description: checklist.summary, checklist,
      }, signal, update)
      args = { workspace: ws.root, intake: { ...answer.intake, confirmed: true } }
    }
    if (name === 'record_modeling_decision' && args.action && args.action !== 'list') {
      if (session.policy !== 'sprint') {
        const options = decisionOptions(args.options)
        if (!options.length) {
          const data = ws.inspect().state['decisions.json'] as JsonObject | undefined
          const previous = Array.isArray(data?.decisions) && data.decisions.find(entry =>
            entry && typeof entry === 'object' && 'id' in entry && entry.id === args.decision_id)
          if (previous) options.push(...decisionOptions((previous as JsonObject).options))
        }
        const proposed = String(args.chosen_option ?? args.chosen ?? args.recommended ?? '')
        if (!options.length && proposed) options.push({ id: proposed, label: proposed, description: '' })
        if (!options.length) throw new Error('Decision options required')
        const answer = await this.approvals.request(session.id, id, {
          kind: 'human-gate', decisionId: String(args.decision_id ?? ''), title: String(args.title ?? 'Decision'),
          description: String(args.question ?? ''), options,
        }, signal, update)
        delete args.chosen
        args = { ...args, action: 'choose', chosen_option: answer.optionId, actor: 'user', rationale: answer.note ?? '' }
      } else args.actor = 'agent'
    }
    if (name === 'select_figure_variant' && args.figure_name && session.policy !== 'sprint') {
      const target = String(args.figure_name)
      const candidates = ws.variants()[target] ?? []
      if (!candidates.length) throw new Error('No variant previews')
      const answer = await this.approvals.request(session.id, id, {
        kind: 'figure-selection', target, title: target, description: 'Select a figure', candidates,
      }, signal, update)
      args.choice = answer.optionId
    }
    const reason = approvalReason(session.policy, name, args)
    if (reason) await approval(reason, args)
    return guardArguments(ws, name, args, definition.inputSchema)
  }

  private async pickVariants(turn: Turn) {
    if (turn.session.policy === 'sprint') return
    const { variants, state } = turn.workspace.inspect()
    const ledger = state['figure_variants.json'] as JsonObject | undefined
    const selected = (ledger?.selections ?? {}) as JsonObject
    for (const [figure_name, candidates] of Object.entries(variants)) {
      if (candidates.length < 2 || selected[figure_name]) continue
      await this.tool(turn, {
        id: randomUUID(), name: 'select_figure_variant', arguments: { workspace: turn.workspace.root, figure_name },
      }, { name: 'select_figure_variant', description: '', inputSchema: {} })
    }
  }

  private async invoke({ workspace, signal }: Turn, name: string, args: JsonObject) {
    if (fileTools.some(d => d.name === name)) return fileTool(workspace, name, args)
    if (name === 'run_python_script') return runWorkspacePython(this.ctx, workspace, args, signal)
    if (name === imageTool.name) {
      const result = await this.ctx.bridge.mma([
        'figure', 'gen-image', '--', '--workspace', workspace.root,
        '--prompt=' + args.prompt, '--output=' + workspace.path(String(args.output)),
      ], { cwd: workspace.root, signal })
      return textResult(result.stdout + result.stderr, result.code !== 0)
    }
    if (name.startsWith('mcp__')) return this.ctx.extensions.callTool(name, args, { signal })
    return this.ctx.bridge.callTool(name, args, { signal, telemetry: false })
  }
}

export const agentRuntimePlugin = definePlugin('plugin-agent-runtime', 'agent',
  ['storage', 'python', 'bridge', 'providers', 'extensions'], ctx => new AgentRuntime(ctx))

