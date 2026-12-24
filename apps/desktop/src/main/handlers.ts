import { randomUUID } from 'node:crypto'
import { mkdirSync, statSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { approvalReason, guardArguments, WorkspaceInspector, type InstalledCli, type ModusHarness } from '@modus/harness-core'
import {
  KIT_TOOLS, type AgentSession, type AppInfo, type IpcHandlers, type McpToolDefinition, type RunFilter, type RunRecord,
} from '@modus/shared'
import { DesktopExtensions } from './extensions'
import type { DesktopHost } from './host'
import { checkModel, checkThinking, settings, settingsHandlers } from './settings'
import { Attachments, Workspaces } from './workspaces'

export function desktopRun(record: RunRecord): RunRecord {
  const { source, input } = record
  return source === 'mcp' && !record.sessionId && input && typeof input === 'object' &&
    'transport' in input && ['stdio', 'http', 'sse'].includes(String(input.transport))
    ? { ...record, source: 'external-mcp' } : record
}

function report(records: RunRecord[], format: 'json' | 'markdown') {
  if (format === 'json') return JSON.stringify(records, null, 2) + '\n'
  return '# MODUS · Run history\n\n' + records.map(record => {
    const details = JSON.stringify(record, null, 2).replace(/^/gm, '    ')
    return '## ' + record.startedAt + ' · ' + record.status + '\n\n' + details + '\n'
  }).join('\n')
}

export async function createDesktopHandlers(harness: ModusHarness, host: DesktopHost) {
  const { ctx } = harness
  const { storage, bridge, agent, mcpHub } = ctx
  const workspaces = new Workspaces(ctx, host)
  const attachments = new Attachments(ctx)
  const extensions = new DesktopExtensions(harness, host)
  await extensions.restore()
  const unsubscribe = harness.onEvent(event => {
    if (event.type !== 'mcp.event' || event.payload.type !== 'workspace-changed') return
    const workspaceId = storage.getRun(event.payload.runId)?.workspaceId
    if (workspaceId) {
      ctx.publish('workspace.files', { workspaceId, relativePath: '.' })
      workspaces.scheduleProgress(workspaceId)
    }
  })
  const active = new Map<string, AbortController>()
  const scratch = join(ctx.options.dataDir, 'scratch')
  mkdirSync(scratch, { recursive: true, mode: 0o700 })
  const assets = new WorkspaceInspector(scratch)
  let schemas: McpToolDefinition[] | undefined

  let cli: InstalledCli[] = []
  let detecting: Promise<void> | undefined
  function info(): AppInfo { return { ...host.info(), cli } }
  function appChanged() { ctx.publish('app.changed', info()) }
  function detectCli() {
    return detecting ??= ctx.cli.detect().then(found => {
      cli = found
      appChanged()
    }).finally(() => { detecting = undefined })
  }

  const getRun = (id: string) => {
    const record = storage.getRun(id)
    if (!record) throw new Error('Unknown run')
    return desktopRun(record)
  }
  const listRuns = (filter: RunFilter = {}) => {
    const { source, ...rest } = filter
    if (source !== 'external-mcp' && source !== 'mcp') return storage.listRuns(filter).map(desktopRun)
    return storage.listRuns(rest).map(desktopRun).filter(run => run.source === source)
  }
  const handlers: IpcHandlers = {
    ...settingsHandlers(ctx, host),
    ...extensions.handlers(),
    'app.info': async () => info(),
    'app.window': action => host.window(action),
    'app.copyText': value => host.copyText(value),
    'app.openHelp': () => host.openHelp(),

    'workspace.list': async () => storage.listWorkspaces(),
    'workspace.defaultDir': async () => workspaces.defaultDir(),
    'workspace.chooseDirectory': () => workspaces.choose(),
    'workspace.open': path => workspaces.open(path),
    'workspace.initialize': (path, intake) => workspaces.open(path, intake),
    'workspace.pin': async (id, pinned) => {
      storage.pinWorkspace(id, pinned)
      ctx.publish('workspace.changed', storage.getWorkspace(id)!)
    },
    'workspace.removeRecent': async id => workspaces.removeRecent(id),
    'workspace.reveal': async (id, relativePath) => {
      const path = workspaces.inspect(id).path(relativePath ?? '.')
      return host.reveal(path, statSync(path).isFile())
    },
    'workspace.openTerminal': async id => host.terminal(workspaces.inspect(id).root),
    'workspace.progress': async id => workspaces.progress(id),
    'workspace.entries': async (id, path) => workspaces.inspect(id).entries(path),
    'workspace.preview': async file => workspaces.inspect(file.workspaceId).preview(file.relativePath),
    'workspace.writeText': async (file, text, mode) => {
      if (!['create', 'replace', 'append'].includes(mode) || typeof text !== 'string') throw new Error('Invalid write request')
      const ws = workspaces.inspect(file.workspaceId)
      if (settings(ctx).executionPolicy === 'strict') await host.authorize('execution', ws.path(file.relativePath))
      ws.writeText(file.relativePath, text, mode)
      ctx.publish('workspace.files', file)
    },

    'attachments.choose': async () => attachments.choose(await host.chooseFiles()),
    'attachments.add': async input => attachments.add(input),
    'attachments.import': async (id, attachmentId) => attachments.import(workspaces.inspect(id), id, attachmentId),
    'attachments.remove': async id => attachments.remove(id),

    'kit.tools': async () => {
      const tools = await bridge.listTools()
      schemas = tools
      return tools
    },
    'kit.presets': () => bridge.presets({ telemetry: false }),
    'kit.checklist': answers => bridge.checklist(answers, { telemetry: false }),
    'kit.call': async ({ name, workspaceId, runId, arguments: input }) => {
      if (!KIT_TOOLS.includes(name)) throw new Error('Unknown kit tool')
      if (!runId || active.has(runId) || storage.getRun(runId)) throw new Error('Expected a unique run ID')
      const controller = new AbortController()
      const { signal } = controller
      active.set(runId, controller)
      try {
        const ws = workspaceId ? workspaces.inspect(workspaceId) : assets
        const tools = schemas ??= await bridge.listTools({ signal })
        const schema = tools.find(item => item.name === name)?.inputSchema
        if (!schema) throw new Error('Missing kit tool definition')
        const studioProject = name === 'figure_studio' && input.action !== 'menu' && input.action !== 'sample'
        if (!workspaceId && (input.workspace || studioProject || Array.isArray(schema.required) && schema.required.includes('workspace'))) {
          throw new Error('Select a workspace for this tool')
        }
        const args = guardArguments(ws, name, input, workspaceId ? schema : undefined)
        const reason = approvalReason(settings(ctx).executionPolicy, name, args)
        if (reason) await host.authorize('execution', name + '\n' + JSON.stringify(args, null, 2).slice(0, 1600))
        signal.throwIfAborted()
        const result = await bridge.callTool(name, args, {
          signal, telemetry: { runId, ...(workspaceId && { workspaceId }) },
        })
        if (workspaceId) {
          ctx.publish('workspace.files', { workspaceId, relativePath: '.' })
          if (name === 'report_progress' || name === 'run_quality_gate') workspaces.scheduleProgress(workspaceId)
        }
        return result
      } finally {
        active.delete(runId)
      }
    },

    'agent.list': async id => storage.listSessions(id),
    'agent.create': async ({ model, workspaceId, title }) => {
      checkModel(model)
      if (!workspaceId) workspaceId = (await workspaces.create(title)).id
      else workspaces.inspect(workspaceId)
      const prefs = settings(ctx)
      const now = new Date().toISOString()
      const session: AgentSession = {
        id: randomUUID(), workspaceId, model, title: title || (prefs.locale === 'zh-CN' ? '新建模任务' : 'New modeling task'),
        createdAt: now, updatedAt: now, policy: prefs.executionPolicy, status: 'idle',
      }
      storage.saveSession(session)
      ctx.publish('agent.session', session)
      return session
    },
    'agent.messages': async id => storage.listMessages(id),
    'agent.send': async ({ sessionId, text, attachmentIds = [], model, thinking }) => {
      const session = storage.getSession(sessionId)
      if (!session?.workspaceId) throw new Error('Session workspace not found')
      const { workspaceId } = session
      const ws = workspaces.inspect(workspaceId)
      checkModel(model ?? session.model)
      checkThinking(thinking)
      await agent.send({
        sessionId, workspace: ws.root, workspaceId, text, model: model ?? session.model, ...(thinking && { thinking }),
        policy: settings(ctx).executionPolicy,
        attachments: attachmentIds.map(id => attachments.forMessage(ws, workspaceId, id)),
      })
    },
    'agent.respond': async response => agent.respond(response),
    'agent.abort': async id => agent.abort(id),

    'mcp.status': () => mcpHub.status(),
    'mcp.configure': (options, token) => mcpHub.configure(options, token),
    'mcp.connectors': async () => {
      const [items] = await Promise.all([mcpHub.connectors(), detectCli()])
      return items.map(item => {
        const executable = cli.find(c => c.agent === item.agent)
        return executable ? { ...item, cli: executable } : item
      })
    },
    'mcp.connect': (id, action) => mcpHub.connect(id, action),
    'mcp.snippet': (format, transport) => mcpHub.snippet(format, transport),

    'runs.list': async filter => listRuns(filter),
    'runs.get': async id => getRun(id),
    'runs.abort': async id => {
      const controller = active.get(id)
      if (controller) return controller.abort()
      const run = getRun(id)
      if (run.status !== 'running') return
      if (run.sessionId) return agent.abort(run.sessionId)
      if (run.source === 'cli') return ctx.cli.abort(id)
      throw new Error('This run must be cancelled by its originating client')
    },
    'runs.export': async (filter, format) => {
      const path = await host.saveReport(format)
      if (!path) return null
      writeFileSync(path, report(listRuns(filter), format), { mode: 0o600 })
      return path
    },
  }
  return {
    handlers, appChanged, detectCli, extensionList: () => extensions.list(),
    async dispose() {
      unsubscribe()
      workspaces.dispose()
      for (const task of active.values()) task.abort()
      await extensions.dispose()
    },
  }
}
