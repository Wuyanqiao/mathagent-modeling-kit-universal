import { randomUUID } from 'node:crypto'
import { resolve } from 'node:path'
import { Server } from '@modelcontextprotocol/sdk/server/index.js'
import {
  CallToolRequestSchema, InitializeRequestSchema, ListResourcesRequestSchema, ListToolsRequestSchema,
  ReadResourceRequestSchema, LATEST_PROTOCOL_VERSION, SUPPORTED_PROTOCOL_VERSIONS,
  type CallToolResult, type InitializeResult, type ServerResult,
} from '@modelcontextprotocol/sdk/types.js'
import { KitWorker } from '@modus/harness-core/kit'
import { MCP_SERVER_NAME, MODUS_SEMVER, type JsonObject, type McpBridgeEvent } from '@modus/shared'
import { appendMcpEvent } from './events'

type SessionContext = ConstructorParameters<typeof KitWorker>[0]

/** Keep raw arguments, result text, embedded images and credentials out of the event file. */
function describe(result: CallToolResult): JsonObject {
  if (result.isError) {
    const text = result.content.find(item => item.type === 'text')?.text
    if (text) {
      try {
        const detail = JSON.parse(text)?.error
        if (typeof detail === 'string' && !/key|password|secret|token|bearer|authorization/i.test(detail)) {
          return { error: detail.slice(0, 300) }
        }
      } catch { /* Non-JSON tool errors may contain arbitrary user output. */ }
    }
    return { error: 'MathAgent tool returned an error' }
  }
  const images = result.content.filter(item => item.type === 'image').length
  return { summary: `${result.content.length} content blocks, ${images} images` }
}

/** One serial Python worker per MCP connection. Its lifetime belongs to the transport. */
export function createMcpSession(
  ctx: SessionContext, transport: McpBridgeEvent['transport'], serverName = MCP_SERVER_NAME,
) {
  const worker = new KitWorker(ctx)
  const server = new Server({ name: serverName, version: MODUS_SEMVER }, {
    capabilities: { tools: { listChanged: false }, resources: { subscribe: false, listChanged: false } },
  })
  let client: JsonObject | undefined
  const calls = new Set<Promise<CallToolResult>>()

  // Keep the kit's version, instructions and capabilities, including its resources.
  server.setRequestHandler(InitializeRequestSchema, async ({ params }, { signal }) => {
    const protocolVersion = SUPPORTED_PROTOCOL_VERSIONS.includes(params.protocolVersion)
      ? params.protocolVersion : LATEST_PROTOCOL_VERSION
    const info = await worker.request('initialize', { ...params, protocolVersion } as JsonObject, { signal }) as InitializeResult
    client = { name: params.clientInfo.name.slice(0, 128), version: params.clientInfo.version.slice(0, 64) }
    return { ...info, serverInfo: { ...info.serverInfo, name: serverName } }
  })
  for (const schema of [ListToolsRequestSchema, ListResourcesRequestSchema, ReadResourceRequestSchema]) {
    server.setRequestHandler(schema, ({ method, params }, { signal }) =>
      worker.request(method, (params ?? {}) as JsonObject, { signal }) as Promise<ServerResult>)
  }

  server.setRequestHandler(CallToolRequestSchema, ({ params }, { signal, sendNotification }) => {
    const startedAt = new Date().toISOString()
    const start = performance.now()
    const workspace = params.arguments?.workspace
    const common = {
      runId: randomUUID(), transport, tool: params.name,
      ...(typeof workspace === 'string' && workspace && { workspace: resolve(ctx.options.kitDir, workspace) }),
    }
    async function emit(type: McpBridgeEvent['type'], data: JsonObject = {}) {
      try {
        await appendMcpEvent(ctx.options.dataDir, {
          ...common, id: randomUUID(), timestamp: new Date().toISOString(), type,
          data: { startedAt, ...(client && { client }), ...data },
        })
      } catch {
        // A failed telemetry write must never invite a retry of an already executed tool.
        ctx.publish('bridge.stderr', { message: 'Could not append MCP telemetry' })
      }
    }

    const elapsed = () => Math.round(performance.now() - start)
    async function invoke() {
      await emit('start')
      let dispatch: Promise<void> | undefined
      function onDispatch() {
        dispatch = emit('progress', { summary: 'Running', durationMs: elapsed() })
      }
      try {
        // Give stdio clients time to process progress while Python runs. The SDK
        // can retire the token first if both messages arrive in the same read.
        const progressToken = params._meta?.progressToken
        if (progressToken !== undefined) {
          await sendNotification({
            method: 'notifications/progress', params: { progressToken, progress: 0, message: 'Running ' + params.name },
          }).catch(() => {})
        }
        const result = await worker.request('tools/call', params as JsonObject, {
          signal, onDispatch, timeoutMs: params.name === 'compile_paper' ? 7_230_000 : 330_000,
        }) as CallToolResult
        await dispatch
        await emit(result.isError ? 'error' : 'complete', { durationMs: elapsed(), ...describe(result) })
        if (common.workspace && !result.isError) await emit('workspace-changed')
        return result
      } catch (error) {
        await dispatch
        await emit('error', {
          durationMs: elapsed(), cancelled: signal.aborted,
          error: signal.aborted ? 'Cancelled by client' : 'MathAgent RPC failed',
        })
        throw error
      }
    }
    const call = invoke()
    calls.add(call)
    return call.finally(() => calls.delete(call))
  })

  return {
    server,
    async dispose() {
      await worker.dispose()
      await Promise.allSettled(calls)
    },
  }
}
