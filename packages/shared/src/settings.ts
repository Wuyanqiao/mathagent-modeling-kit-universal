import type { CliAgent, ExecutionPolicy, ModelTarget } from './agent'
import type { Locale } from './i18n'
import type { JsonObject } from './kit'

export const CREDENTIAL_KINDS = ['image', 'vision', 'reviewer', 'scholar'] as const
export type CredentialKind = (typeof CREDENTIAL_KINDS)[number]

/** Transient write requests only. Leave out the change to keep the existing secret. */
export type SecretChange = { action: 'set'; value: string } | { action: 'clear' }

interface CredentialOptions {
  image: {
    model: string
    protocol: 'auto' | 'openai-images' | 'gemini' | 'openai-chat'
    maxAttemptsPerFigure?: number
    maxFiguresPerProject?: number
    minVisionScore?: number
  }
  vision: { model: string; inheritFromReviewer: boolean }
  reviewer: { model: string; timeoutSeconds?: number }
  scholar: { provider: 'aminer' }
}

export type CredentialConfig = {
  [K in CredentialKind]: CredentialOptions[K] & { kind: K; enabled: boolean; baseUrl: string }
}[CredentialKind]
export type CredentialStatus = CredentialConfig & { hasApiKey: boolean }

export type Theme = 'light' | 'dark' | 'system'
export type PyPiMirror = 'pypi' | 'official' | 'tsinghua' | 'aliyun' | 'ustc' | 'custom'
export interface PythonConfig {
  source: 'auto' | 'system' | 'uv' | 'bundled' | 'custom'
  executable?: string
  mirror: PyPiMirror
  customMirrorUrl?: string
}

export interface RuntimeDiagnostic {
  component: 'python' | 'uv' | 'texlive' | 'mactex' | 'drawio' | 'pandoc' | 'playwright' | 'mathagent'
    | 'node' | 'miktex' | 'chrome' | 'edge'
  status: 'ready' | 'missing' | 'outdated' | 'error'
  version?: string
  path?: string
  message?: string
  details?: JsonObject
}

export interface AppSettings {
  locale: Locale
  theme: Theme
  executionPolicy: ExecutionPolicy
  defaultModel?: ModelTarget
  closeToTray: boolean
  launchAtLogin: boolean
  defaultWorkspaceDir?: string
  python: PythonConfig
  updates: { autoCheck: boolean; autoDownload: boolean; mirrorUrl?: string; proxyUrl?: string }
}

export const MCP_HTTP_HOST = '127.0.0.1'
export const MCP_HTTP_PORT = 17420
export const MCP_HTTP_PATH = '/mcp'
export const MCP_SERVER_NAME = 'modus-mcp'
export const MCP_COMPATIBILITY_ALIAS = 'mathagent-modeling'

export interface McpHttpConfig {
  enabled: boolean
  host: typeof MCP_HTTP_HOST
  port: number
  path: typeof MCP_HTTP_PATH
}

export interface McpHubStatus {
  stdioCommand: string
  http: McpHttpConfig & { running: boolean; hasBearerToken: boolean; error?: string }
  activeClients: number
}

export const EXTERNAL_AGENTS = [
  'codex', 'claude-code', 'antigravity', 'dsh', 'cursor', 'agents-skills',
] as const
export type ExternalAgent = (typeof EXTERNAL_AGENTS)[number]
export type ConnectorAction = 'connect' | 'update' | 'disconnect' | 'check' | 'install' | 'upgrade' | 'uninstall'
export type ConfigFormat = 'json' | 'toml' | 'yaml'

export interface AgentConnector {
  agent: ExternalAgent
  detected: boolean
  status: 'connected' | 'outdated' | 'not_connected' | 'not_installed' | 'disconnected'
  installedVersion?: string
  configPath?: string
  skillPath?: string
  cli?: { agent: CliAgent; executable: string; version?: string }
}

export interface McpBridgeEvent {
  id: string
  runId: string
  timestamp: string
  transport: 'stdio' | 'http' | 'sse'
  type: 'start' | 'complete' | 'error' | 'progress' | 'workspace-changed'
  tool: string
  workspace?: string
  data?: JsonObject
}

export const CORE_PLUGINS = [
  'plugin-storage', 'plugin-python-runtime', 'plugin-mathagent-bridge', 'plugin-llm-providers',
  'plugin-cli-bridge', 'plugin-agent-runtime', 'plugin-mcp-hub', 'plugin-extensions', 'plugin-updater',
] as const
export type CorePluginId = (typeof CORE_PLUGINS)[number]

export interface PluginManifest {
  id: string
  name: string
  version: string
  description?: string
  author?: string
  entry: string
  requires?: string[]
  provides?: string[]
}

export type ExternalMcpServer =
  | { transport: 'stdio'; command: string; args: string[]; envKeys?: string[] }
  | { transport: 'http' | 'sse'; url: string; hasBearerToken: boolean }

export type ExtensionManifest = PluginManifest & (
  | { kind: 'contest-preset'; presetId: string }
  | { kind: 'paper-template'; format: 'latex' | 'docx' }
  | { kind: 'mcp-server'; server: ExternalMcpServer }
  | { kind: 'skill' }
  | { kind: 'cordis'; configSchema?: JsonObject }
)

export interface ExtensionStatus {
  manifest: ExtensionManifest
  builtin: boolean
  enabled: boolean
  status: 'inactive' | 'loading' | 'active' | 'error'
  error?: string
}
