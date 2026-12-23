import type { RunSource } from '@modus/shared'

export function runSource(name: string, fallback: RunSource): RunSource {
  if (name === 'run_python_script') return 'python'
  if (['compile_paper', 'export_docx', 'export_figure_pptx'].includes(name)) return 'compile'
  if (['run_quality_gate', 'verify_claim_trace'].includes(name)) return 'gate'
  return name.startsWith('mcp__') ? 'mcp' : fallback
}
