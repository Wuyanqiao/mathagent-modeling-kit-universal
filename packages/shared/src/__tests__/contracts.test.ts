import { describe, expect, expectTypeOf, it } from 'vitest'
import {
  CORE_PLUGINS, CREDENTIAL_KINDS, DEFAULT_EXECUTION_POLICY, EXECUTION_POLICIES, EXTERNAL_AGENTS,
  INTAKE_GROUPS, KIT_CAPABILITIES, KIT_TOOLS, MCP_COMPATIBILITY_ALIAS, MCP_HTTP_HOST,
  MCP_HTTP_PATH, MCP_HTTP_PORT, MCP_SERVER_NAME, PIPELINE_STAGES,
} from '../index'
import type {
  AgentStreamEvent, ConfirmedIntake, CredentialStatus, IntakeAnswers, IntakeChecklist,
  IpcArgs, IpcChannel, IpcHandlers, IpcResult, McpToolResult, ModusApi, ModusEvents, Pipeline,
  ProviderStatus, UpdaterState, Workspace,
} from '../index'

describe('Python kit contract', () => {
  it('maps each tool exactly once across the twelve capability groups', () => {
    expect(Object.keys(KIT_CAPABILITIES)).toHaveLength(12)
    expect(KIT_TOOLS).toHaveLength(38)
    expect(new Set(KIT_TOOLS).size).toBe(38)
    expect(KIT_CAPABILITIES.startup).toContain('init_workspace')
    expect(KIT_CAPABILITIES.compute).toContain('run_python_script')
    expect(KIT_CAPABILITIES.quality).toContain('run_quality_gate')
  })

  it('matches the persisted stage and intake identifiers in their display order', () => {
    expect(PIPELINE_STAGES).toEqual(['analysis', 'modeling', 'code', 'figures', 'writing', 'compile'])
    expect(INTAKE_GROUPS).toEqual([
      'task_and_deliverables', 'data_and_ingest', 'modeling_and_validation', 'execution_and_compute',
      'figures_and_visualization', 'diagrams', 'writing', 'qa_and_compilation',
    ])
    expectTypeOf<Pipeline['stages']['length']>().toEqualTypeOf<6>()
    expectTypeOf<Pipeline['stages'][2]['id']>().toEqualTypeOf<'code'>()
  })

  it('accepts partial checklists and requires explicit confirmation before initialization', () => {
    expectTypeOf<IpcArgs<'kit.checklist'>>().toEqualTypeOf<[IntakeAnswers]>()
    expectTypeOf<IpcResult<'kit.checklist'>>().toEqualTypeOf<IntakeChecklist>()
    expectTypeOf<IpcArgs<'workspace.initialize'>>().toEqualTypeOf<[string, ConfirmedIntake]>()
    expectTypeOf<ConfirmedIntake['confirmed']>().toEqualTypeOf<true>()
    expectTypeOf<IntakeAnswers>().not.toExtend<ConfirmedIntake>()
    expectTypeOf<{ confirmed: true; use_defaults: true }>().not.toExtend<ConfirmedIntake>()
    expectTypeOf<{
      preset: string
      title: string
      problem_scope: string
      data_source: string
      confirmed: true
    }>().toExtend<ConfirmedIntake>()
  })
})

describe('IPC and local settings', () => {
  it('preserves paired request and response types for each channel', () => {
    expectTypeOf<IpcHandlers['workspace.open']>().toEqualTypeOf<ModusApi['workspace']['open']>()
    expectTypeOf<IpcArgs<'workspace.open'>>().toEqualTypeOf<[string]>()
    expectTypeOf<IpcResult<'workspace.open'>>().toEqualTypeOf<Workspace>()
    expectTypeOf<IpcResult<'kit.call'>>().toEqualTypeOf<McpToolResult>()
    expectTypeOf<IpcResult<'updater.check'>>().toEqualTypeOf<UpdaterState>()
    expectTypeOf<ModusEvents['agent.stream']>().toEqualTypeOf<AgentStreamEvent>()
    expectTypeOf<ReturnType<ModusApi['on']>>().toEqualTypeOf<() => void>()
    expectTypeOf<'agent.stream'>().not.toExtend<IpcChannel>()
    expectTypeOf<'shell.execute'>().not.toExtend<IpcChannel>()
  })

  it('exposes credential availability without secret values', () => {
    expect(CREDENTIAL_KINDS).toEqual(['image', 'vision', 'reviewer', 'scholar'])
    expectTypeOf<IpcResult<'providers.list'>>().toEqualTypeOf<ProviderStatus[]>()
    expectTypeOf<IpcResult<'credentials.list'>>().toEqualTypeOf<CredentialStatus[]>()
    expectTypeOf<'apiKey'>().not.toExtend<keyof ProviderStatus>()
    expectTypeOf<'apiKey'>().not.toExtend<keyof CredentialStatus>()
    expectTypeOf<IpcResult<'mcp.status'>['http']>().not.toHaveProperty('token')
  })

  it('limits the HTTP server configuration to loopback and keeps the stdio alias', () => {
    expect(`http://${MCP_HTTP_HOST}:${MCP_HTTP_PORT}${MCP_HTTP_PATH}`).toBe('http://127.0.0.1:17420/mcp')
    expect(MCP_SERVER_NAME).toBe('modus-mcp')
    expect(MCP_COMPATIBILITY_ALIAS).toBe('mathagent-modeling')
    expectTypeOf<IpcArgs<'mcp.configure'>[0]['host']>().toEqualTypeOf<'127.0.0.1'>()
  })

  it('includes the three policies, core plugins and local agent targets', () => {
    expect(DEFAULT_EXECUTION_POLICY).toBe('balanced')
    expect(EXECUTION_POLICIES).toEqual(['balanced', 'strict', 'sprint'])
    expect(new Set(CORE_PLUGINS).size).toBe(9)
    expect(EXTERNAL_AGENTS).toEqual(['codex', 'claude-code', 'antigravity', 'dsh', 'cursor', 'agents-skills'])
  })

  it('only exposes verified desktop assets to the install step', () => {
    type Ready = Extract<UpdaterState, { status: 'ready' | 'installing' }>
    expectTypeOf<Ready['verified']>().toEqualTypeOf<true>()
    expectTypeOf<Ready['asset']['kind']>().toEqualTypeOf<'nsis' | 'dmg'>()
    expectTypeOf<IpcArgs<'updater.install'>>().toEqualTypeOf<[]>()
  })
})
