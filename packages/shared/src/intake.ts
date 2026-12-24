import type { JsonObject, JsonValue } from './kit'

/** Kit IDs are persisted in confirmation receipts and accepted_groups. */
export const INTAKE_GROUPS = [
  'task_and_deliverables',
  'data_and_ingest',
  'modeling_and_validation',
  'execution_and_compute',
  'figures_and_visualization',
  'diagrams',
  'writing',
  'qa_and_compilation',
] as const
export type IntakeGroupId = (typeof INTAKE_GROUPS)[number]

export type Deliverable =
  | 'paper' | 'code' | 'figures' | 'tables' | 'slides_pptx' | 'submission_data' | 'support_zip'
type StyleFamily =
  | 'clean_open' | 'soft_grid' | 'framed_journal' | 'minimal_bare' | 'bold_edge' | 'crisp_dark'

/** All 89 questionnaire fields. The kit decides applicability and validates dynamic gallery IDs. */
export interface IntakeFields {
  // Task and rules
  control_mode: 'recommended' | 'grouped' | 'expert' | 'history'
  execution_rhythm: 'integrated' | 'subproblem_co_research'
  contest_year: string
  contest_context: {
    mode?: 'practice' | 'research' | 'official'
    year?: string | number
    rules?: JsonObject[]
    division?: string
    language?: string
    team?: string
    problem?: string
    ai_used?: boolean
    independent_work?: boolean
    independent_review?: boolean
    human_verified?: boolean
  }
  rules_documents: string[]
  preset: string
  title: string
  problem_scope: string

  // Data and permissions
  simulation_mode: 'none' | 'local' | 'official_live' | 'local_surrogate' | 'archived' | 'official'
  simulation_contract: JsonObject
  cleaning_policy: 'traceable' | 'inspect_only' | 'provided'
  missing_policy: 'diagnose' | 'keep' | 'drop' | 'impute'
  additional_data: 'provided_only' | 'ask' | 'public'
  data_source: string
  data_copy_policy: 'copy_to_data' | 'reference_only'
  stats_data_fallback: 'provided_only' | 'public_only' | 'simulation_only' | 'public_then_simulation'

  // Modeling and validation
  model_depth: 'compact' | 'balanced' | 'advanced'
  subproblem_plans: Record<string, JsonObject>
  method_ids: string[]
  algorithm_ids: string[]
  prior_strategy: 'scout' | 'matrix' | 'provided_only'
  model_preference: 'auto_hmml' | 'interpretable_first' | 'optimization_first' | 'ml_hybrid'
    | 'statistical_causal' | 'classic' | 'mechanistic' | 'innovation' | 'ensemble' | 'efficient'
  baseline_strategy: 'adaptive' | 'strict_arena' | 'multi_candidate_arena'
  risk_and_sanity: 'strict_both' | 'strict_with_critic'
  validation_plan: 'adaptive' | 'cv_and_diagnostics' | 'comprehensive' | 'mechanistic_conservation'
  sensitivity_mode: 'oat_and_l4' | 'global_sobol_mc'
  decision_checkpoints: 'key_decisions' | 'every_stage' | 'milestone_summary'

  // Execution and compute
  solver_stack: 'auto' | 'python' | 'scipy_highs' | 'ortools' | 'gurobi' | 'matlab' | 'r'
  deadline: string
  budget_minutes: number
  max_parallel: number
  compute_budget: 'economy' | 'balanced' | 'full'
  run_mode: 'auto' | 'checkpoint'
  subagent_mode: 'off' | 'auto' | 'parallel'
  fast_mode: boolean
  bigdata: boolean

  // Figures
  default_variants: number
  figures: Record<string, JsonObject>
  plot_bridge: 'python_only' | 'tables' | 'matlab_script' | 'origin_bundle' | 'both'
  figure_style: 'academic' | 'nature' | StyleFamily
  figure_roles: 'purpose_driven' | 'evidence_first' | 'triplet_required' | 'triplet_plus_eda'
  figure_types: string[]
  figure_variants: number
  variant_targets: string[]
  figure_palette: string
  figure_language: 'follow_preset' | 'zh' | 'en'
  figure_layout: 'single_and_multipanel' | 'multipanel_first' | 'single_panel_only' | 'twocolumn_aware'
  figure_reference: 'offline_gallery' | 'cns_contact_sheet' | 'none'
  figure_format: 'preset_auto' | 'pdf_and_png' | 'png_only' | 'svg_and_pdf'
  figure_style_family: 'auto' | StyleFamily
  figure_style_custom: JsonObject
  figure_colors: string[]
  journal_profile: string
  visual_profile: JsonObject
  figure_purposes: string[]
  figure_groups: string[]
  figure_recipes: string[]
  reference_domain: 'auto' | 'ai' | 'cns'
  reference_ids: string[]

  // Diagrams
  diagram_engine: 'html' | 'drawio' | 'tikz' | 'ai-schematic'
  diagram_style: 'warm_brown' | 'indigo' | 'mono'
  flow_per_problem: boolean
  editable_pptx: boolean
  figure_3d_mode: 'off' | 'layered_overlay'
  diagram_palette: 'auto' | 'ink' | 'blue' | 'mist' | 'print'
  diagram_templates: string[]
  illustration_style: 'auto' | 'rich' | 'clean' | 'journal' | 'inkline' | 'flatshape' | 'technical'

  // Writing
  writing_style: 'preset' | 'personal_cumcm' | 'personal_mcm' | 'derivation'
    | 'data' | 'engineering' | 'international' | 'reference'
  writing_reference: string | JsonObject
  decision_page: JsonObject
  paper_sections: string[]
  citation_style: 'preset' | 'numeric' | 'author_year'
  template_mode: 'preset' | 'custom_latex' | 'custom_docx'
  template_path: string
  stats_en_abstract: boolean

  // Quality, services and delivery
  code_delivery: 'click_to_run' | 'workspace'
  submission_channel: 'electronic' | 'paper' | 'both' | 'research'
  submission_files: string[]
  ai_disclosure: 'record' | 'template' | 'verify'
  deliverables: Deliverable[]
  submission_check: 'official_strict' | 'official_plus_support_zip'
  literature_mode: 'free_public' | 'aminer_if_configured' | 'offline_provided'
  ai_diagram_opt_in: 'offline_vector' | 'external_if_configured'
  vision_qc_mode: 'host_and_deterministic' | 'external_if_configured' | 'deterministic_only'
  reviewer_mode: 'host_self_review' | 'independent_host' | 'external_if_configured'
  qa_gate_mode: 'strict_stage_gates' | 'strict_plus_eval_judge'
  impact_audit: 'snapshot_and_check' | 'continuous_strict'
  claim_trace: 'strict_l1_l4' | 'strict_plus_deliverables_audit'
  compile_mode: 'preset_auto' | 'compile_and_compliance'
}

export type IntakeField = keyof IntakeFields
export type IntakeAnswers = Partial<IntakeFields> & {
  confirmed?: boolean
  use_defaults?: boolean
  allow_reinit?: boolean
  accepted_groups?: IntakeGroupId[]
  accepted_fields?: IntakeField[]
  history_from?: string
}

export type ConfirmedIntake = IntakeAnswers &
  Pick<IntakeFields, 'preset' | 'title' | 'problem_scope' | 'data_source'> & { confirmed: true }

export interface IntakeGroup {
  id: IntakeGroupId
  title: string
  description?: string
  question_keys: IntakeField[]
  applicable_keys?: IntakeField[]
  supplied_keys?: IntakeField[]
  defaulted_keys?: IntakeField[]
  missing_keys?: IntakeField[]
}

export interface IntakeQuestion {
  key: IntakeField
  group: IntakeGroupId
  label: string
  prompt: string
  type: 'string' | 'enum' | 'string_list' | 'integer' | 'boolean' | 'object' | 'path_or_object'
  required: boolean
  required_when?: string | null
  required_without_default?: boolean
  status: 'error' | 'supplied' | 'defaulted' | 'conditional' | 'missing'
  applicable?: boolean
  choices: (string | boolean)[] | null
  choice_labels?: Record<string, string>
  default: JsonValue
  value: JsonValue
  notes?: string
}

export interface IntakeChecklist {
  ok: boolean
  ready: boolean
  confirmed: boolean
  use_defaults: boolean
  allow_reinit: boolean
  missing: IntakeField[]
  supplied: IntakeField[]
  defaulted: IntakeField[]
  core_required_fields: IntakeField[]
  groups: IntakeGroup[]
  questions: IntakeQuestion[]
  answers: IntakeAnswers
  errors: { field: string; code: string; message: string }[]
  confirmation: JsonObject
  preset_info: JsonObject | null
  official_rules: JsonObject | null
  summary: string
  next_action: string
  qa_prompt_markdown?: string
  schema_version: number
}
