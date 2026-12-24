import type {
  AgentMessage, AgentSession, AgentStreamEvent, ApprovalResponse, Attachment, CliAgent, ModelTarget,
  LlmProvider, ProviderConfig, ProviderStatus, RunFilter, RunRecord,
} from './agent'
import type { DiscoveredModel, ThinkingSelection } from './models'
import type { ConfirmedIntake, IntakeAnswers, IntakeChecklist } from './intake'
import type {
  ContestPreset, FilePreview, JsonObject, KitToolName, McpToolDefinition, McpToolResult, Pipeline,
  Workspace, WorkspaceEntry,
} from './kit'
import type { UpdaterState } from './release'
import type {
  AgentConnector, AppSettings, ConfigFormat, ConnectorAction, CredentialConfig, CredentialStatus,
  ExtensionManifest, ExtensionStatus, ExternalAgent, McpBridgeEvent, McpHttpConfig, McpHubStatus,
  PythonConfig, RuntimeDiagnostic, SecretChange,
} from './settings'

export interface AppInfo {
  version: string
  semver: string
  platform: 'win32' | 'darwin' | 'linux'
  arch: 'x64' | 'arm64'
  isMaximized: boolean
  prefersDark: boolean
  keyring?: 'system' | 'local'
  cli?: { agent: CliAgent; executable: string; version?: string }[]
}

export type PaperTemplate = { id: string; format: 'latex' | 'docx'; path: string }
export type WorkspaceFile = { workspaceId: string; relativePath: string }
export type ConnectionTest = { ok: boolean; latencyMs: number; message?: string }

export interface DiscoverModelsInput {
  providerId?: string
  provider: LlmProvider
  baseUrl: string
  apiKey?: SecretChange
}
export interface TestDraftInput extends DiscoverModelsInput {
  model: string
  openaiApi?: 'responses' | 'chat-completions'
}

/** Main-to-renderer notifications. Listeners receive only the payload, never an Electron event. */
export interface ModusEvents {
  'app.changed': AppInfo
  'app.navigate': { page: 'new-task' | 'updates' } | { page: 'session'; sessionId: string }
  'settings.changed': AppSettings
  'workspace.changed': Workspace
  'workspace.files': WorkspaceFile
  'workspace.progress': { workspaceId: string; pipeline: Pipeline }
  'agent.session': AgentSession
  'agent.stream': AgentStreamEvent
  'runtime.progress': { message: string; percent?: number }
  'mcp.status': McpHubStatus
  'mcp.event': McpBridgeEvent
  'extensions.changed': ExtensionStatus[]
  'runs.changed': RunRecord
  'updater.changed': UpdaterState
}

export type IpcEventChannel = keyof ModusEvents

/** Request channels follow the same group.method spelling as the preload surface. */
export interface ModusApi {
  app: {
    info(): Promise<AppInfo>
    window(action: 'minimize' | 'toggle-maximize' | 'close'): Promise<void>
    copyText(text: string): Promise<void>
    openHelp(): Promise<void>
  }

  workspace: {
    list(): Promise<Workspace[]>
    defaultDir(): Promise<string>
    chooseDirectory(): Promise<string | null>
    open(path: string): Promise<Workspace>
    initialize(path: string, intake: ConfirmedIntake): Promise<Workspace>
    pin(workspaceId: string, pinned: boolean): Promise<void>
    removeRecent(workspaceId: string): Promise<void>
    reveal(workspaceId: string, relativePath?: string): Promise<void>
    openTerminal(workspaceId: string): Promise<void>
    progress(workspaceId: string): Promise<Pipeline>
    entries(workspaceId: string, relativePath?: string): Promise<WorkspaceEntry[]>
    preview(file: WorkspaceFile): Promise<FilePreview>
    writeText(file: WorkspaceFile, text: string, mode: 'create' | 'replace' | 'append'): Promise<void>
  }

  attachments: {
    choose(): Promise<Attachment[]>
    add(input: { name: string; mimeType: string; bytes: Uint8Array }): Promise<Attachment>
    import(workspaceId: string, attachmentId: string): Promise<Attachment & { relativePath: string }>
    remove(attachmentId: string): Promise<void>
  }

  kit: {
    presets(): Promise<ContestPreset[]>
    checklist(answers: IntakeAnswers): Promise<IntakeChecklist>
    tools(): Promise<McpToolDefinition<KitToolName>[]>
    call(request: {
      runId: string
      name: KitToolName
      workspaceId?: string
      arguments: JsonObject
    }): Promise<McpToolResult>
  }

  agent: {
    list(workspaceId?: string): Promise<AgentSession[]>
    create(input: { model: ModelTarget; title?: string; workspaceId?: string }): Promise<AgentSession>
    messages(sessionId: string): Promise<AgentMessage[]>
    send(input: {
      sessionId: string; text: string; attachmentIds?: string[]; model?: ModelTarget; thinking?: ThinkingSelection
    }): Promise<void>
    respond(response: ApprovalResponse): Promise<void>
    abort(sessionId: string): Promise<void>
  }

  providers: {
    list(): Promise<ProviderStatus[]>
    discover(input: DiscoverModelsInput): Promise<DiscoveredModel[]>
    testDraft(input: TestDraftInput): Promise<ConnectionTest>
    save(config: ProviderConfig, apiKey?: SecretChange): Promise<ProviderStatus>
    remove(providerId: string): Promise<void>
    test(providerId: string, model: string): Promise<ConnectionTest>
  }

  credentials: {
    list(): Promise<CredentialStatus[]>
    save(config: CredentialConfig, apiKey?: SecretChange): Promise<CredentialStatus>
    sync(direction: 'from-kit' | 'to-kit'): Promise<CredentialStatus[]>
  }

  settings: {
    get(): Promise<AppSettings>
    update(patch: Partial<AppSettings>): Promise<AppSettings>
  }

  runtime: {
    doctor(): Promise<RuntimeDiagnostic[]>
    configure(config: PythonConfig): Promise<RuntimeDiagnostic[]>
    setup(action: 'initialize' | 'repair'): Promise<RuntimeDiagnostic[]>
    abort(): Promise<void>
  }

  mcp: {
    status(): Promise<McpHubStatus>
    configure(config: McpHttpConfig, token?: SecretChange): Promise<McpHubStatus>
    connectors(): Promise<AgentConnector[]>
    connect(agent: ExternalAgent, action: ConnectorAction): Promise<{
      connector: AgentConnector
      backupPath?: string
    }>
    snippet(format: ConfigFormat, transport: 'stdio' | 'http'): Promise<string>
  }

  extensions: {
    list(): Promise<ExtensionStatus[]>
    templates(): Promise<PaperTemplate[]>
    template(id: string): Promise<PaperTemplate & { content: string }>
    install(manifest: ExtensionManifest, token?: SecretChange): Promise<ExtensionStatus>
    importLocal(kind: 'skill' | 'cordis'): Promise<ExtensionStatus | null>
    enable(id: string, enabled: boolean): Promise<ExtensionStatus>
    uninstall(id: string): Promise<void>
  }

  runs: {
    list(filter?: RunFilter): Promise<RunRecord[]>
    get(id: string): Promise<RunRecord>
    abort(id: string): Promise<void>
    export(filter: RunFilter, format: 'json' | 'markdown'): Promise<string | null>
  }

  updater: {
    state(): Promise<UpdaterState>
    check(): Promise<UpdaterState>
    download(): Promise<void>
    cancel(): Promise<void>
    install(): Promise<void>
  }

  on<K extends IpcEventChannel>(event: K, listener: (payload: ModusEvents[K]) => void): () => void
}

type Services = Omit<ModusApi, 'on'>
export type IpcChannel = {
  [Group in keyof Services]: `${Group}.${keyof Services[Group] & string}`
}[keyof Services]

type Handler<C extends IpcChannel> =
  C extends `${infer Group extends keyof Services}.${infer Method}`
    ? Method extends keyof Services[Group] ? Services[Group][Method] : never
    : never

export type IpcArgs<C extends IpcChannel> = Parameters<Handler<C>>
export type IpcResult<C extends IpcChannel> = Awaited<ReturnType<Handler<C>>>
export type IpcHandlers = { [C in IpcChannel]: Handler<C> }
