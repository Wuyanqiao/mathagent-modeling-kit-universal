import { isAbsolute, relative } from 'node:path'
import type {
  ApprovalCard, ExecutionPolicy, JsonObject, JsonValue, McpToolDefinition, McpToolResult,
} from '@modus/shared'
import { WorkspaceBoundaryError, type WorkspaceInspector } from '../workspace'

export type ApprovalReason = Extract<ApprovalCard, { kind: 'execution' }>['reason']

export const fileTools: McpToolDefinition[] = [
  {
    name: 'read_file', description: 'Read UTF-8 text in this workspace.',
    inputSchema: { type: 'object', properties: { path: { type: 'string' } }, required: ['path'] },
  },
  {
    name: 'list_files', description: 'List workspace files and directories.',
    inputSchema: { type: 'object', properties: { path: { type: 'string' } } },
  },
  {
    name: 'write_file', description: 'Write a workspace text file. Defaults to creation only.',
    inputSchema: {
      type: 'object', required: ['path', 'content'],
      properties: { path: { type: 'string' }, content: { type: 'string' }, mode: { enum: ['create', 'replace', 'append'], type: 'string' } },
    },
  },
]

export const imageTool: McpToolDefinition = {
  name: 'generate_image', description: 'Generate one concept illustration through the configured paid image service.',
  inputSchema: {
    type: 'object', required: ['prompt', 'output'], additionalProperties: false,
    properties: { prompt: { type: 'string' }, output: { type: 'string', description: 'Workspace PNG path' } },
  },
}

export function textResult(text: string, isError = false): McpToolResult {
  return { content: [{ type: 'text', text }], isError }
}

export function fileTool(ws: WorkspaceInspector, name: string, args: JsonObject) {
  if (name === 'list_files') return textResult(JSON.stringify(ws.entries(String(args.path ?? '.'))))
  if (typeof args.path !== 'string') throw new Error('Expected a file path')
  if (name === 'read_file') return textResult(ws.text(args.path))
  if (typeof args.content !== 'string') throw new Error('Expected file content')
  const mode = args.mode ?? 'create'
  if (mode !== 'replace' && mode !== 'append' && mode !== 'create') throw new Error('Invalid write mode')
  ws.writeText(args.path, args.content, mode)
  return textResult('Saved ' + args.path)
}

const readOnly = new Set([
  'read_file', 'list_files', 'get_startup_checklist', 'get_contest_spec', 'get_credential_guide',
  'browse_capabilities', 'browse_figure_gallery', 'get_figure_recipe', 'get_figure_template',
  'search_figure_templates', 'search_figure_recipes', 'get_cns_palette', 'inspect_visual', 'review_status',
  'recommend_modeling_methods',
])

export function approvalReason(
  policy: ExecutionPolicy, name: string, args: JsonObject,
): ApprovalReason | undefined {
  if (policy === 'sprint') return
  if (name.startsWith('mcp__')) return 'external-tool'
  if (name === 'review_start' || name === 'vision_check_figure' && args.mode && args.mode !== 'status'
    || name === 'manage_evidence' && args.action === 'blind_review'
    || name === imageTool.name
    || name === 'figure_studio' && /ai-schematic|external_if_configured|generate_image|"image_api"/i.test(JSON.stringify(args))) {
    return 'paid-service'
  }
  if (policy !== 'strict' || readOnly.has(name)) return
  if (name === 'run_python_script') return 'python'
  if (['record_modeling_decision', 'manage_experiments'].includes(name) && (!args.action || args.action === 'list')) return
  if (name === 'figure_studio' && (args.action === 'menu' || args.action === 'sample')) return
  if (name === 'select_figure_variant' && !args.figure_name) return
  if (name === 'search_cns_references' && !args.include_contact_sheet) return
  return 'write'
}

const paths = /(?:^|_)(?:path|paths|path_list|dir|directory|files?|script|main|profile|output|input|source|reference_image|review_doc|output_html|history_from|writing_reference|rules_documents|changed|artifacts?|data|image|pdf|workspace)$/
const fromKitCwd = new Set(['reference_image', 'data_source', 'history_from', 'rules_documents', 'template_path', 'thread_file', 'review_doc'])

/** Keep workspace-relative kit fields relative. Resolve inputs read from the worker's own cwd. */
export function guardArguments(ws: WorkspaceInspector, name: string, input: JsonObject, schema?: JsonObject) {
  const args = structuredClone(input)
  const visit = (value: JsonValue, key: string): JsonValue => {
    if (Array.isArray(value)) return value.map(item => visit(item, key))
    if (value && typeof value === 'object') {
      for (const [k, item] of Object.entries(value)) value[k] = visit(item, k)
    } else if (typeof value === 'string' && value) {
      if (key === 'workspace') {
        if (ws.path(value) !== ws.root) throw new WorkspaceBoundaryError(value)
        return ws.root
      }
      if (key === 'data_source' && /^(none|pasted|workspace_data)$/i.test(value)) return value
      if (paths.test(key) || key === 'args' || /^(?:[a-z]:[\\/]|\\\\|\/|\.\.[\\/])/i.test(value)
        && !['content', 'text', 'prompt', 'description', 'system', 'query'].includes(key)) {
        const part = key === 'args' ? value.replace(/^--?[^=]+=/, '') : value
        if (!part) return value
        const full = ws.path(part)
        if (fromKitCwd.has(key)) return full
        if (isAbsolute(part) && key !== 'args') return full
      }
    }
    return value
  }
  visit(args, '')
  const props = schema?.properties
  if (props && typeof props === 'object' && 'workspace' in props) args.workspace = ws.root
  if (name === 'write_file') {
    const path = relative(ws.root, ws.path(String(args.path ?? ''))).replaceAll('\\', '/')
    if (/^(?:DECISION_LOG\.md|\.mh\/(?:writing_spec|decisions|figure_variants)\.json)$/i.test(path)) {
      throw new Error('Use the intake, decision or selection tool for managed workspace state')
    }
  }
  if (name === imageTool.name) {
    if (typeof args.prompt !== 'string' || !args.prompt.trim() ||
      typeof args.output !== 'string' || !/\.png$/i.test(args.output)) throw new Error('Expected prompt and PNG path')
    ws.path(args.output.replace(/\.png$/i, '.pdf'))
  }
  if (name === 'compile_paper') {
    if (args.engine && !['xelatex', 'pdflatex', 'lualatex'].includes(String(args.engine))) throw new Error('Unsupported TeX engine')
    args.async_mode = false
    const main = ws.path(String(args.main || 'paper/main.tex'))
    ws.path(main.replace(/\.tex$/i, '.pdf'))
  }
  if (name === 'record_modeling_decision') ws.path('.mh/decisions.json.part')
  if (name === 'select_figure_variant' && args.figure_name) {
    const target = String(args.figure_name)
    if (!/^[a-z0-9][a-z0-9_-]{0,119}$/i.test(target)) throw new WorkspaceBoundaryError(target)
    ws.path('figures/_variants/' + target + '/meta.json')
    for (const ext of ['png', 'jpeg', 'jpg', 'webp', 'pdf', 'svg', 'html', 'pptx', 'drawio', 'tex']) {
      ws.path('figures/' + target + '.' + ext)
    }
  }
  if (name === 'export_docx') {
    ws.path('paper/main.md')
    ws.path('paper/main.docx')
  }
  if (name === 'review_status' && !/^[\w-]+$/.test(String(args.job_id))) throw new Error('Invalid review job')
  if (!name.startsWith('mcp__') && !fileTools.some(d => d.name === name)) {
    // Some kit output names are implicit and therefore absent from the MCP schema.
    for (const path of [
      '.mh', 'data', 'paper', 'code', 'figures', 'tables', 'results', 'PROGRESS.md', 'DECISION_LOG.md',
      'EXPERIMENT_LEDGER.jsonl', 'CLAIM_TRACE.md', 'MODEL_RISK_PROBE.json', '.mh/writing_spec.json',
      '.mh/progress.json', '.mh/decisions.json', '.mh/figure_variants.json', 'figures/_variants',
    ]) ws.path(path)
  }
  return args
}
