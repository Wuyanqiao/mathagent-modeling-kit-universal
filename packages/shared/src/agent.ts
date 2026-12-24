import type { ConfirmedIntake, IntakeChecklist } from './intake'
import type { JsonObject, JsonValue, McpToolResult, StageId } from './kit'
import type { ModelProfile, ThinkingSelection } from './models'

export const EXECUTION_POLICIES = ['balanced', 'strict', 'sprint'] as const
export type ExecutionPolicy = (typeof EXECUTION_POLICIES)[number]
export const DEFAULT_EXECUTION_POLICY: ExecutionPolicy = 'balanced'

export const LLM_PROVIDERS = [
  'openai', 'anthropic', 'deepseek', 'gemini', 'openai-compatible', 'anthropic-compatible', 'ollama',
] as const
export type LlmProvider = (typeof LLM_PROVIDERS)[number]
export type CliAgent = 'codex' | 'claude-code' | 'dsh'
export type ModelTarget =
  | { kind: 'llm'; providerId: string; model: string; thinking?: ThinkingSelection }
  | { kind: 'cli'; agent: CliAgent; model?: string }

export interface ProviderConfig {
  id: string
  name: string
  provider: LlmProvider
  baseUrl: string
  models: string[]
  modelProfiles?: ModelProfile[]
  enabled: boolean
  openaiApi?: 'responses' | 'chat-completions'
}

export interface ProviderStatus extends ProviderConfig {
  hasApiKey: boolean
  apiKeyPreview?: string
  capabilities: ('streaming' | 'reasoning' | 'images' | 'pdf' | 'tools')[]
}

export interface Attachment {
  id: string
  name: string
  mimeType: string
  size: number
  relativePath?: string
}

export interface AgentSession {
  id: string
  workspaceId?: string
  title: string
  model: ModelTarget
  policy: ExecutionPolicy
  status: 'idle' | 'running' | 'awaiting-approval' | 'completed' | 'failed' | 'aborted'
  summary?: string
  createdAt: string
  updatedAt: string
}

export interface TokenUsage {
  inputTokens: number
  outputTokens: number
  reasoningTokens?: number
  cachedTokens?: number
  estimatedCost?: { amount: number; currency: string }
}

export type ToolCall = {
  id: string
  sessionId: string
  runId: string
  name: string
  arguments: JsonObject
  startedAt: string
} & (
  | { status: 'pending' | 'running' }
  | { status: 'succeeded'; result: McpToolResult; finishedAt: string }
  | { status: 'failed'; error: string; finishedAt: string }
  | { status: 'aborted' | 'denied'; finishedAt: string }
)

export interface ApprovalOption {
  id: string
  label: string
  description?: string
}

export type ApprovalCard = {
  id: string
  sessionId: string
  toolCallId?: string
  title: string
  description: string
  status: 'pending' | 'approved' | 'rejected' | 'cancelled'
  createdAt: string
} & (
  | { kind: 'intake'; checklist: IntakeChecklist }
  | { kind: 'human-gate'; decisionId: string; options: ApprovalOption[] }
  | {
      kind: 'execution'
      reason: 'write' | 'python' | 'external-tool' | 'paid-service' | 'outside-workspace'
      tool: string
      arguments: JsonObject
    }
  | {
      kind: 'figure-selection'
      target: string
      candidates: (ApprovalOption & { previewPath: string })[]
    }
)

export type ApprovalResponse = { cardId: string; note?: string } & (
  | { approved: false }
  | { approved: true; kind: 'intake'; intake: ConfirmedIntake }
  | { approved: true; kind: 'human-gate' | 'figure-selection'; optionId: string }
  | { approved: true; kind: 'execution' }
)

export type AgentMessage = {
  id: string
  sessionId: string
  createdAt: string
  content: string
} & (
  | { role: 'system' }
  | { role: 'user'; attachments?: Attachment[] }
  | {
      role: 'assistant'
      reasoning?: string
      toolCalls?: ToolCall[]
      approvals?: ApprovalCard[]
      usage?: TokenUsage
    }
  | { role: 'tool'; toolCallId: string; isError?: boolean }
)

export type AgentStreamEvent = { sessionId: string; messageId: string } & (
  | { type: 'text' | 'reasoning'; delta: string }
  | { type: 'tool'; call: ToolCall }
  | { type: 'approval'; card: ApprovalCard }
  | { type: 'complete'; message: AgentMessage }
  | { type: 'error'; message: string }
  | { type: 'aborted' }
)

export const RUN_SOURCES = ['agent', 'cli', 'mcp', 'python', 'compile', 'gate', 'external-mcp', 'solver', 'quality-gate'] as const
export type RunSource = (typeof RUN_SOURCES)[number]
export type RunStatus = 'running' | 'succeeded' | 'failed' | 'aborted'

export interface RunRecord {
  id: string
  source: RunSource
  name: string
  workspaceId?: string
  sessionId?: string
  stage?: StageId
  model?: ModelTarget
  status: RunStatus
  startedAt: string
  finishedAt?: string
  durationMs?: number
  input?: JsonValue
  output?: JsonValue
  error?: string
  usage?: TokenUsage
}

export interface RunFilter {
  query?: string
  workspaceId?: string
  sessionId?: string
  source?: RunSource
  status?: RunStatus
  from?: string
  until?: string
}

/** Use the same literal search for live records and saved audit reports. */
export function matchesRunQuery(record: RunRecord, query?: string) {
  const term = query?.trim().toLowerCase() ?? ''
  if (!term) return true
  // Match native strings so Windows paths and quotes stay searchable without JSON escaping.
  function contains(value: unknown): boolean {
    if (value == null) return false
    if (Array.isArray(value)) return value.some(contains)
    if (typeof value === 'object') {
      return Object.entries(value).some(([key, item]) => contains(key) || contains(item))
    }
    return String(value).toLowerCase().includes(term)
  }
  const { name, id, sessionId, workspaceId, stage, error, model, input, output } = record
  return [name, id, sessionId, workspaceId, stage, error, model, input, output].some(contains)
}
