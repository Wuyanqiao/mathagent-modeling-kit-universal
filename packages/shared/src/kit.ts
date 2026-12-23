export type JsonValue = string | number | boolean | null | JsonObject | JsonValue[]
export interface JsonObject { [key: string]: JsonValue }

/** Preserve the IDs used by .mh/progress.json, report_progress and run_quality_gate. */
export const PIPELINE_STAGES = ['analysis', 'modeling', 'code', 'figures', 'writing', 'compile'] as const
export type StageId = (typeof PIPELINE_STAGES)[number]
export type StageStatus = 'pending' | 'running' | 'passed' | 'failed' | 'skipped'

export interface PipelineStage<Id extends StageId = StageId> {
  id: Id
  order: string
  name: string
  en: string
  key_output: string
  status: StageStatus
  percent: number
  note: string
  inferred_present: boolean
  started_at: string | null
  finished_at: string | null
  updated_at: string | null
  gate: JsonObject | null
}

type StageList<T extends readonly StageId[]> = { [I in keyof T]: PipelineStage<T[I]> }

export interface Pipeline {
  current_stage: StageId
  overall_percent: number
  updated_at: string
  stages: StageList<typeof PIPELINE_STAGES>
}

export interface Workspace {
  id: string
  path: string
  name: string
  preset?: string
  pinned: boolean
  createdAt: string
  lastOpenedAt: string
  pipeline?: Pipeline
}

export interface WorkspaceEntry {
  name: string
  relativePath: string
  kind: 'file' | 'directory'
  size?: number
  modifiedAt: string
}

export type FilePreview =
  | { kind: 'text' | 'code' | 'csv' | 'html'; text: string; truncated: boolean }
  | { kind: 'image' | 'pdf'; mimeType: string; bytes: Uint8Array }
  | { kind: 'unsupported'; mimeType: string }

export interface ContestPreset {
  id: string
  name: string
  scene: string
  lang: string
  mode: string
  tex_engine?: string | null
  latex_template?: string | null
  docx_profile?: string | null
  recommended_skills: string[]
  recommended_modules: string[]
}

export const KIT_CAPABILITIES = {
  startup: ['get_startup_checklist', 'init_workspace', 'get_contest_spec'],
  methods: ['recommend_modeling_methods'],
  risks: ['probe_modeling_risks'],
  decisions: ['record_modeling_decision'],
  experiments: ['manage_experiments'],
  evidence: ['manage_evidence', 'verify_claim_trace', 'check_change_impact'],
  figures: [
    'browse_figure_gallery', 'figure_studio', 'inspect_visual', 'search_figure_recipes',
    'get_figure_recipe', 'search_figure_templates', 'get_figure_template', 'pick_reference_figures',
    'use_reference_figure', 'search_cns_references', 'plan_figure_pack', 'get_cns_palette',
    'select_figure_variant',
  ],
  diagrams: ['export_figure_pptx', 'prepare_3d_grid_overlay', 'build_3d_mechanism_overlay'],
  literature: ['search_literature'],
  compute: ['run_python_script', 'compile_paper', 'export_docx'],
  quality: ['run_quality_gate', 'vision_check_figure', 'review_start', 'review_status'],
  execution: ['manage_execution', 'report_progress', 'browse_capabilities', 'get_credential_guide'],
} as const

export type KitCapability = keyof typeof KIT_CAPABILITIES
export type KitToolName = (typeof KIT_CAPABILITIES)[KitCapability][number]
export const KIT_TOOLS: readonly KitToolName[] = Object.values(KIT_CAPABILITIES).flat()

export interface McpToolDefinition<Name extends string = string> {
  name: Name
  description: string
  inputSchema: JsonObject
}

export interface McpToolResult {
  content: Array<
    | { type: 'text'; text: string }
    | { type: 'image'; mimeType: string; data: string }
    | { type: 'resource'; resource: JsonObject }
  >
  isError?: boolean
  structuredContent?: JsonObject
}
