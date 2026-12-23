import { randomUUID } from 'node:crypto'
import type {
  ConfirmedIntake, ContestPreset, IntakeAnswers, IntakeChecklist, JsonObject, KitToolName, McpToolDefinition,
  McpToolResult, RunRecord, StageId, StageStatus,
} from '@modus/shared'
import { definePlugin, type HarnessContext } from '../plugin'
import type { ProcessOptions } from '../process'
import { WorkspaceInspector } from '../workspace'
import { runSource } from '../telemetry'
import { KitWorker, type KitCallOptions } from './kit-worker'

export { KitRpcError, type KitCallOptions } from './kit-worker'

type Project = { workspace: string }
type Query = { query?: string; limit?: number; workspace?: string }
type TargetFigure = Project & { figure_name: string }
type GallerySection = 'overview' | 'designs' | 'styles' | 'custom' | 'palettes' | 'publishers' | 'purposes'
  | 'groups' | 'recipes' | 'templates' | 'diagram_palettes' | 'illustrations' | 'ai' | 'cns'
type StudioAction = 'menu' | 'sample' | 'consult' | 'render' | 'proof' | 'accept' | 'page'
type MethodMode = 'recommend' | 'search' | 'get' | 'catalog' | 'algorithms' | 'algorithm_spec'
  | 'topic_triage' | 'laboratory'

export type SingleFigure = {
  figure: string
  data: string
  brief: JsonObject & { goal: string }
  standalone?: { variants?: number; types?: string[] }
  preferences?: JsonObject
}

function isObject(value: unknown): value is JsonObject {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

// The Python server sends JSON as text alongside optional images. Keep every original block.
function withStructuredContent(result: McpToolResult): McpToolResult {
  if (result.structuredContent) return result
  const first = result.content.find(block => block.type === 'text')
  if (!first) return result
  try {
    const payload: unknown = JSON.parse(first.text)
    if (isObject(payload)) return { ...result, structuredContent: payload }
  } catch {
    // Plain text is also valid MCP content.
  }
  return result
}

export class MathAgentBridge {
  private readonly worker: KitWorker

  constructor(private readonly ctx: HarnessContext) {
    this.worker = new KitWorker(ctx)
  }

  get workerPid() { return this.worker.pid }
  dispose() { return this.worker.dispose() }

  workspace(path: string) { return new WorkspaceInspector(path) }

  mma(args: readonly string[], options?: ProcessOptions) {
    return this.ctx.python.mma(args, options)
  }

  async listTools(options?: KitCallOptions): Promise<McpToolDefinition<KitToolName>[]> {
    const response = await this.worker.request('tools/list', {}, options)
    if (!isObject(response) || !Array.isArray(response.tools) ||
        !response.tools.every(tool => isObject(tool) && typeof tool.name === 'string' && isObject(tool.inputSchema))) {
      throw new Error('Invalid MathAgent tools/list result')
    }
    return response.tools as unknown as McpToolDefinition<KitToolName>[]
  }

  async callTool(name: string, args: JsonObject = {}, options: KitCallOptions = {}): Promise<McpToolResult> {
    if (options.telemetry === false) return this.invoke(name, args, options)
    const { runId, ...ids } = options.telemetry ?? {}
    const record: RunRecord = {
      ...ids, id: runId ?? randomUUID(), name, source: runSource(name, 'mcp'), input: args,
      status: 'running', startedAt: new Date().toISOString(),
    }
    this.ctx.storage.saveRun(record)
    try {
      const result = await this.invoke(name, args, options)
      record.status = result.isError ? 'failed' : 'succeeded'
      record.output = { ...result }
      if (result.isError) record.error = result.content.find(item => item.type === 'text')?.text ?? 'Kit tool failed'
      return result
    } catch (error) {
      record.status = options.signal?.aborted || (error instanceof Error && error.name === 'AbortError') ? 'aborted' : 'failed'
      record.error = String(error)
      throw error
    } finally {
      this.ctx.storage.saveRun({ ...record, finishedAt: new Date().toISOString() })
    }
  }

  private async invoke(name: string, args: JsonObject, options: KitCallOptions): Promise<McpToolResult> {
    const timeoutMs = name === 'compile_paper' ? 7_230_000 : 330_000
    const result = await this.worker.request('tools/call', { name, arguments: args }, { timeoutMs, ...options })
    if (!isObject(result) || !Array.isArray(result.content)) throw new Error('Invalid MathAgent tools/call result')
    return withStructuredContent(result as unknown as McpToolResult)
  }

  private tool<Input extends JsonObject>(name: KitToolName) {
    return (args: Input, options?: KitCallOptions) => this.callTool(name, args, options)
  }

  async checklist(answers: IntakeAnswers = {}, options?: KitCallOptions): Promise<IntakeChecklist> {
    const result = await this.callTool('get_startup_checklist', { answers, full: true }, options)
    const data = result.structuredContent
    if (result.isError || !data || !Array.isArray(data.groups) || !Array.isArray(data.questions)) {
      throw new Error(String(data?.error ?? 'Invalid intake response'))
    }
    return data as unknown as IntakeChecklist
  }

  init(workspace: string, intake: ConfirmedIntake, options?: KitCallOptions) {
    return this.callTool('init_workspace', { workspace, intake }, options)
  }

  readonly contestSpec = this.tool<{ preset?: string }>('get_contest_spec')

  async presets(options?: KitCallOptions): Promise<ContestPreset[]> {
    const { structuredContent } = await this.contestSpec({}, options)
    const presets = structuredContent?.presets
    if (!isObject(presets)) throw new Error('Invalid contest preset response')
    return Object.entries(presets).map(([id, spec]) => {
      if (!isObject(spec)) throw new Error('Invalid contest preset')
      return { ...spec, id } as unknown as ContestPreset
    })
  }

  readonly methods = this.tool<Query & JsonObject & {
    mode?: MethodMode; method_id?: string; algo_ref?: string; topics?: JsonObject[]; data_profile?: JsonObject
  }>('recommend_modeling_methods')
  readonly risks = this.tool<Project & {
    mode?: 'both' | 'risk_probe' | 'math_sanity'; write_report?: boolean
  }>('probe_modeling_risks')
  readonly decision = this.tool<Project & JsonObject & {
    action?: 'list' | 'propose' | 'choose' | 'decide'; decision_id?: string; stage?: StageId; chosen_option?: string
  }>('record_modeling_decision')
  readonly experiments = this.tool<Project & JsonObject & {
    action?: 'list' | 'log' | 'compare' | 'promote' | 'check_arena'; subproblem?: string; metrics?: JsonObject
  }>('manage_experiments')
  readonly evidence = this.tool<Project & JsonObject & {
    action: string; payload?: JsonObject
  }>('manage_evidence')
  readonly claims = this.tool<{
    workspace?: string; mode?: 'claims' | 'eval_judge' | 'benchmarks' | 'retrieval_eval'
  }>('verify_claim_trace')
  readonly impact = this.tool<Project & {
    mode?: 'impact' | 'snapshot' | 'consistency'; changed?: string[]
  }>('check_change_impact')

  readonly gallery = this.tool<Query & {
    section?: GallerySection; offset?: number; include_images?: boolean; category?: string; fit?: string
    engine?: 'html' | 'drawio' | 'image'; group?: string; palette?: string
  }>('browse_figure_gallery')
  readonly figureStudio = this.tool<{
    workspace?: string; action: StudioAction; payload?: JsonObject; include_images?: boolean
  }>('figure_studio')

  /** Start a standalone consultation without initializing a contest or accepting a design. */
  singleFigure(workspace: string, figure: SingleFigure, options?: KitCallOptions) {
    return this.figureStudio({
      workspace, action: 'consult',
      payload: { ...figure, standalone: figure.standalone ?? { variants: 1, types: ['auto'] } },
    }, options)
  }

  readonly inspectVisual = this.tool<JsonObject & {
    reference_image?: string; palette?: string; colors?: string[]; chart_types?: string[]
  }>('inspect_visual')
  readonly recipes = this.tool<Query & {
    category?: string; fit?: string; group?: string; code_only?: boolean
  }>('search_figure_recipes')
  readonly recipe = this.tool<{ category: string; number: number }>('get_figure_recipe')
  readonly templates = this.tool<Query & {
    scene?: string; category?: string; palette?: string
  }>('search_figure_templates')
  readonly template = this.tool<{
    template_id: string; workspace?: string; palette?: string; include_source?: boolean; include_preview_image?: boolean
  }>('get_figure_template')
  readonly pickReferences = this.tool<TargetFigure & JsonObject & {
    kind?: 'architecture' | 'method'; shape?: 'wide' | 'square'
  }>('pick_reference_figures')
  readonly useReference = this.tool<TargetFigure & { ref_id: string; license_policy?: string }>('use_reference_figure')
  readonly cnsReferences = this.tool<Query & JsonObject & {
    section?: 'all' | 'hero' | 'results'; discipline?: string; include_contact_sheet?: boolean
  }>('search_cns_references')
  readonly planFigures = this.tool<Query & JsonObject & {
    query: string; figure_name?: string; task_type?: string
  }>('plan_figure_pack')
  readonly cnsPalette = this.tool<{
    palette_id?: string; discipline?: string; tier?: string; colorblind_only?: boolean
  }>('get_cns_palette')
  readonly selectVariant = this.tool<Project & { figure_name?: string; choice?: string | number }>('select_figure_variant')

  readonly exportPptx = this.tool<Project & {
    html_file: string; output?: string; render_math?: boolean; math_fallback?: 'png' | 'text'; width_in?: number
  }>('export_figure_pptx')
  readonly gridOverlay = this.tool<Project & {
    image_path: string; output_path?: string; step?: number
  }>('prepare_3d_grid_overlay')
  readonly mechanismOverlay = this.tool<Project & {
    output_html: string; spec?: JsonObject; spec_file?: string; export_pdf?: boolean; export_pptx?: boolean
    math_fallback?: 'png' | 'text'
  }>('build_3d_mechanism_overlay')
  readonly literature = this.tool<{
    query: string; workspace?: string; mode?: 'search' | 'bibtex' | 'bibtex-doi' | 'arxiv' | 'scout'
    domain_query?: string; question?: string; providers?: string[]; refresh?: boolean; max_results?: number
  }>('search_literature')
  readonly runPython = this.tool<Project & {
    script: string; args?: string[]; timeout_seconds?: number
  }>('run_python_script')
  readonly compile = this.tool<Project & {
    main?: string; engine?: 'xelatex' | 'pdflatex' | 'lualatex'; async_mode?: boolean; timeout_seconds?: number
  }>('compile_paper')
  readonly exportWord = this.tool<Project & {
    source?: string; output?: string; profile?: string; run_precheck?: boolean
  }>('export_docx')
  readonly qualityGate = this.tool<Project & { stage: StageId | 'all'; sync_utils?: boolean }>('run_quality_gate')
  readonly vision = this.tool<Project & {
    mode?: 'status' | 'data' | 'drawio' | 'tikz'; kind?: string; files?: string[]
  }>('vision_check_figure')
  readonly reviewStart = this.tool<Project & {
    blind?: { id: string; reviewer: string; digest: string; consent: boolean }
    prompt?: string; system?: string; thread_file?: string; review_doc?: string; timeout?: number
  }>('review_start')
  readonly reviewStatus = this.tool<{ job_id: string }>('review_status')
  readonly execution = this.tool<Project & JsonObject & { action: string; payload?: JsonObject }>('manage_execution')
  readonly progress = this.tool<Project & {
    stage: StageId; status: StageStatus; note?: string; percent?: number; event_type?: string
  }>('report_progress')
  readonly capabilities = this.tool<Query & { section?: string; offset?: number; check?: boolean }>('browse_capabilities')
  credentialGuide(options?: KitCallOptions) { return this.callTool('get_credential_guide', {}, options) }
}

export const mathagentBridgePlugin = definePlugin('plugin-mathagent-bridge', 'bridge', ['python', 'storage'],
  ctx => new MathAgentBridge(ctx))
