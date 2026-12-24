import { vi } from 'vitest'
import { MODUS_VERSION, MODUS_SEMVER, type AppSettings, type ModusApi, type ModusEvents, type IpcEventChannel, type Pipeline, type StageId, type PipelineStage } from '@modus/shared'

function stage<T extends StageId>(id: T): PipelineStage<T> {
  return { id, order: '', name: id, en: id, key_output: '', status: 'pending', percent: 0, note: '', inferred_present: false,
    started_at: null, finished_at: null, updated_at: null, gate: null }
}
export function pipeline(): Pipeline {
  return {
    current_stage: 'analysis', overall_percent: 0, updated_at: '',
    stages: [stage('analysis'), stage('modeling'), stage('code'), stage('figures'), stage('writing'), stage('compile')],
  }
}

export function mockApi() {
  let settings: AppSettings = {
    locale: 'zh-CN', theme: 'light', executionPolicy: 'balanced', python: { source: 'auto', mirror: 'pypi' },
    closeToTray: true, launchAtLogin: false, updates: { autoCheck: true, autoDownload: true },
  }
  const listeners = new Map<string, Set<(data: never) => void>>()
  function emit<K extends IpcEventChannel>(event: K, data: ModusEvents[K]) {
    listeners.get(event)?.forEach(fn => fn(data as never))
  }
  const empty = () => vi.fn(async () => [])
  const ok = () => vi.fn(async () => {})
  const status = {
    stdioCommand: 'modus-mcp', activeClients: 0,
    http: { enabled: false, running: false, hasBearerToken: false, port: 17420, host: '127.0.0.1', path: '/mcp' },
  }
  const api = {
    emit,
    on(event, fn) {
      const set = listeners.get(event) ?? new Set()
      set.add(fn)
      listeners.set(event, set)
      return () => { set.delete(fn) }
    },
    app: {
      info: vi.fn(async () => ({ version: MODUS_VERSION, semver: MODUS_SEMVER, platform: 'win32', arch: 'x64', isMaximized: false, prefersDark: false, keyring: 'system', cli: [] })),
      window: ok(), copyText: ok(), openHelp: ok(),
    },
    settings: { get: vi.fn(async () => settings), update: vi.fn(async (patch: Partial<AppSettings>) => {
      settings = { ...settings, ...patch }
      emit('settings.changed', settings)
      return settings
    }) },
    providers: { list: empty(), discover: empty(), testDraft: vi.fn(), save: vi.fn(), test: vi.fn(), remove: ok() },
    workspace: { list: empty(), defaultDir: vi.fn(async () => 'D:/ModusProjects'), chooseDirectory: vi.fn(async () => null), initialize: vi.fn(), open: vi.fn(), reveal: ok(),
      removeRecent: ok(), pin: ok(), preview: vi.fn(), progress: vi.fn(async () => pipeline()), entries: empty(), writeText: ok(), openTerminal: ok() },
    kit: { presets: empty(), checklist: vi.fn(), tools: empty(), call: vi.fn(async () => ({ content: [], structuredContent: {} })) },
    attachments: { choose: empty(), add: vi.fn(), remove: ok(), import: vi.fn() },
    agent: { list: empty(), create: vi.fn(), messages: empty(), send: ok(), respond: ok(), abort: ok() },
    credentials: { list: empty(), save: vi.fn(), sync: empty() },
    runtime: { doctor: empty(), setup: empty(), configure: empty(), abort: ok() },
    mcp: { status: vi.fn(async () => status), configure: vi.fn(), snippet: vi.fn(async () => '{}'), connect: vi.fn(), connectors: empty() },
    extensions: { list: empty(), templates: empty(), template: vi.fn(), enable: vi.fn(), importLocal: vi.fn(), install: vi.fn(), uninstall: ok() },
    updater: { state: vi.fn(async () => ({ status: 'idle' })), check: vi.fn(), cancel: ok(), download: ok(), install: ok() },
    runs: { list: empty(), get: vi.fn(), abort: ok(), export: vi.fn(async () => null) },
  } as ModusApi & { emit: typeof emit }
  window.modus = api
  return api
}


