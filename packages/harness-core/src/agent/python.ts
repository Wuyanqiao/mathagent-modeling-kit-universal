import { mkdirSync, statSync } from 'node:fs'
import { delimiter, dirname, extname } from 'node:path'
import type { Attachment, JsonObject, McpToolResult } from '@modus/shared'
import type { HarnessContext } from '../plugin'
import { runProcess } from '../process'
import type { LlmAttachment } from '../plugins/llm-providers'
import type { WorkspaceInspector } from '../workspace'

const extract = String.raw`
import sys, itertools
path, kind = sys.argv[1:]
if kind == ".pdf":
    import fitz
    with fitz.open(path) as doc:
        for page in itertools.islice(doc, 20):
            print(page.get_text()[:4000])
elif kind == ".docx":
    from docx import Document
    doc = Document(path)
    for p in doc.paragraphs[:500]:
        print(p.text[:500])
    for table in doc.tables[:5]:
        for row in table.rows[:25]:
            print("\t".join(c.text[:120] for c in row.cells[:20]))
elif kind == ".xls":
    import xlrd
    for sheet in xlrd.open_workbook(path).sheets()[:5]:
        print(sheet.name)
        for i in range(min(sheet.nrows, 30)):
            print("\t".join(str(v)[:120] for v in sheet.row_values(i)[:20]))
else:
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    for sheet in book.worksheets[:5]:
        print(sheet.title)
        for row in sheet.iter_rows(max_row=30, max_col=20, values_only=True):
            print("\t".join(str(v)[:120] if v is not None else "" for v in row).rstrip())
    book.close()
`

/** Extract from a confined file. Do not pass provider credentials to document readers. */
export async function extractAttachment(
  ctx: HarnessContext, ws: WorkspaceInspector, attachment: Attachment, signal: AbortSignal,
): Promise<LlmAttachment> {
  const { relativePath, mimeType, name } = attachment
  if (!relativePath) throw new Error('Attachment has no workspace path')
  const path = ws.path(relativePath)
  const stat = statSync(path)
  if (!stat.isFile() || stat.size > 32 * 1024 * 1024) throw new Error('Invalid or oversized attachment')
  const suffix = extname(path).toLowerCase()
  if (/^image\/(png|jpeg|gif|webp)$/.test(mimeType)) {
    return { name, mimeType, data: ws.read(path, 20 * 1024 * 1024).bytes.toString('base64') }
  }
  if (['.xlsx', '.xls', '.xlsm', '.pdf', '.docx'].includes(suffix)) {
    const python = await ctx.python.resolve(signal)
    const result = await runProcess(python, ['-I', '-B', '-X', 'utf8', '-c', extract, path, suffix], {
      cwd: ws.root, signal, timeoutMs: 30_000, maxBytes: 2_000_000,
      env: pythonEnvironment(python, ws), inheritEnv: false,
    })
    if (result.code) throw new Error('Cannot extract ' + name + '\n' + result.stderr.slice(-1000))
    return { name, mimeType, text: result.stdout.slice(0, 24_000) }
  }
  const text = ws.text(path, 24_000)
  if (text.includes('\0')) throw new Error('Unsupported binary attachment ' + name)
  return { name, mimeType, text: suffix === '.csv' ? text.split(/\r?\n/).slice(0, 51).join('\n') : text }
}

function pythonEnvironment(python: string, ws: WorkspaceInspector) {
  const dir = ws.path('.mh/tmp')
  mkdirSync(dir, { recursive: true })
  const env: NodeJS.ProcessEnv = {
    HOME: dir, USERPROFILE: dir, TMP: dir, TEMP: dir, TMPDIR: dir, MPLCONFIGDIR: dir,
    PATH: [dirname(python), dirname(python) + '/Library/bin'].join(delimiter),
  }
  for (const name of ['SystemRoot', 'WINDIR', 'LANG', 'LC_ALL']) {
    if (process.env[name]) env[name] = process.env[name]
  }
  return env
}

// Secondary guard for CPython file operations. The host must provide OS isolation
// before running adversarial native code. Python audit events cannot mediate native extensions.
const guard = String.raw`
import sys, os, runpy
from pathlib import Path
root = Path.cwd().resolve()
runtime = [Path(p).resolve() for p in sys.path if p and Path(p).is_dir()]
runtime += [Path(sys.executable).resolve().parent / 'DLLs']
def check(path, write=False):
    if path is None or isinstance(path, int):
        return
    p = Path(os.fsdecode(path)).resolve()
    if not write and (any(p.is_relative_to(r) for r in runtime) or str(p) == os.devnull):
        return
    if p.is_relative_to(root):
        if not any(s.lower() in ('.git','.env') or s.lower().startswith(('.env.', 'modus.key', 'modus.secrets', 'modus.sqlite')) for s in p.relative_to(root).parts):
            if not (p.is_file() and p.stat().st_nlink > 1):
                return
    raise PermissionError('Outside workspace: ' + str(p))
def audit(event, args):
    if event == 'open':
        check(args[0], (args[2] or 0) & (os.O_CREAT|os.O_RDWR|os.O_WRONLY|os.O_APPEND|os.O_TRUNC))
    elif event in ('os.listdir', 'os.scandir'):
        check(args[0])
    elif event in ('os.chdir','os.remove','os.rmdir','os.mkdir','os.chmod','os.truncate','os.utime','os.chown','sqlite3.connect'):
        check(args[0], True)
    elif event == 'os.rename':
        check(args[0],True)
        check(args[1],True)
    elif event in ('os.system','os.exec','os.fork','os.posix_spawn','os.spawn','os.startfile','os.link','os.symlink','subprocess.Popen','_winapi.CreateProcess','socket.connect','socket.bind'):
        raise PermissionError('Disallowed workspace operation: ' + event)
sys.addaudithook(audit)
sys.argv = sys.argv[1:]
check(sys.argv[0], True)
sys.path.extend([os.path.dirname(sys.argv[0]), str(root)])
runpy.run_path(sys.argv[0], run_name='__main__')
`

export async function runWorkspacePython(
  ctx: HarnessContext, ws: WorkspaceInspector, args: JsonObject, signal: AbortSignal,
): Promise<McpToolResult> {
  const python = await ctx.python.resolve(signal)
  const script = ws.path(String(args.script ?? ''))
  if (extname(script).toLowerCase() !== '.py' || !statSync(script).isFile()) throw new Error('Expected a Python file')
  const argv = args.args ?? []
  if (!Array.isArray(argv) || !argv.every(v => typeof v === 'string')) throw new Error('Expected string arguments')
  const timeout = Number(args.timeout_seconds ?? 120)
  if (!Number.isFinite(timeout)) throw new Error('Invalid script timeout')
  const output = await runProcess(python, ['-I', '-B', '-X', 'utf8', '-c', guard, script, ...argv], {
    cwd: ws.root, inheritEnv: false, env: pythonEnvironment(python, ws), signal,
    timeoutMs: Math.min(300, Math.max(1, timeout)) * 1000,
  })
  const data = {
    ok: output.code === 0, script, returncode: output.code,
    stdout: output.stdout.slice(-16000), stderr: output.stderr.slice(-4000),
  }
  return { content: [{ type: 'text', text: JSON.stringify(data) }], structuredContent: data, isError: !data.ok }
}
