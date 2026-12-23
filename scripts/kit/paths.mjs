import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

export const root = fileURLToPath(new URL('../../', import.meta.url))
export const embedded = join(root, 'packages', 'mathagent-kit')
export const workspace = 'src/mathagent_kit/workspace.py'

// Keep the upstream no-overwrite and symlink guards for virtual files too.
// Reverse this one change when exporting the standalone distribution.
const upstream = `    for item in src.rglob("*"):
        if item.is_dir() or "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        rel = item.relative_to(src)`
const pooled = `    from .template_fonts import template_files
    for item, rel in template_files(paths.LATEX_TEMPLATES_DIR, src):`

export function workspaceSource(kit, { standalone = false } = {}) {
  const code = readFileSync(join(kit, workspace), 'utf8')
  const newline = code.includes('\r\n') ? '\r\n' : '\n'
  const [before, after] = (standalone ? [pooled, upstream] : [upstream, pooled])
    .map(block => block.replaceAll('\n', newline))
  if (!code.includes(before) || code.indexOf(before) !== code.lastIndexOf(before)) {
    throw new Error('Unexpected workspace template copy implementation. Review the font integration.')
  }
  return code.replace(before, after)
}
