import { mkdirSync, statSync } from 'node:fs'
import { delimiter, dirname, extname } from 'node:path'
import type { Attachment, JsonObject, McpToolResult, ModelInputType } from '@modus/shared'
import type { HarnessContext } from '../plugin'
import { runProcess } from '../process'
import type { LlmAttachment } from '../plugins/llm-providers'
import type { WorkspaceInspector } from '../workspace'

const extract = String.raw`
import sys, itertools, os
from pathlib import Path
path, kind = sys.argv[1:]

# Only use installed, local OCR data. Never launch a program from the workspace.
def ocr_data():
    for folder in (os.environ.get('TESSDATA_PREFIX'), Path(sys.prefix) / "share/tessdata",
                   Path(sys.prefix) / "Library/share/tessdata", "/usr/share/tesseract-ocr/5/tessdata",
                   "/opt/homebrew/share/tessdata", "/usr/local/share/tessdata",
                   "C:/Program Files/Tesseract-OCR/tessdata"):
        if folder and Path(folder).is_absolute():
            languages = [lang for lang in ("chi_sim", "eng") if (Path(folder) / (lang + ".traineddata")).is_file()]
            if languages:
                return dict(tessdata=str(folder), language="+".join(languages))

if kind == "image":
    from PIL import Image
    with Image.open(path, formats=("PNG", "JPEG", "GIF", "WEBP", "BMP", "TIFF")) as image:
        print(image.format, image.width, "x", image.height)
        for key, value in image.info.items():
            if key.lower() in ("title", "description", "comment", "caption", "alt", "text") and isinstance(value, str):
                print(value[:4000])
        description = image.getexif().get(270)
        if isinstance(description, str):
            print(description[:4000])
        options = ocr_data()
        if options and image.width * image.height <= 16000000:
            import fitz
            pixmap = fitz.Pixmap(fitz.csRGB, image.width, image.height, image.convert("RGB").tobytes(), False)
            with fitz.open("pdf", pixmap.pdfocr_tobytes(**options)) as doc:
                print(doc[0].get_text()[:16000])
elif kind == ".pdf":
    import fitz
    options = ocr_data()
    with fitz.open(path) as doc:
        for page in itertools.islice(doc, 20):
            text = page.get_text()
            if not text.strip() and options:
                try:
                    text = page.get_text(textpage=page.get_textpage_ocr(**options))
                except Exception:
                    pass
            print(text[:4000])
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
  inputTypes: readonly ModelInputType[] = ['text', 'image'],
): Promise<LlmAttachment> {
  signal.throwIfAborted()
  const { relativePath, name } = attachment
  if (!relativePath) throw new Error('Attachment has no workspace path')
  const path = ws.path(relativePath)
  const stat = statSync(path)
  if (!stat.isFile() || stat.size > 32 * 1024 * 1024) throw new Error('Invalid or oversized attachment')
  const suffix = extname(path).toLowerCase()
  const images: Record<string, string> = {
    '.png': 'image/png', '.jpeg': 'image/jpeg', '.jpg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp',
  }
  const mime = attachment.mimeType.split(';')[0]!.trim().toLowerCase()
  const mimeType = suffix === '.pdf' ? 'application/pdf' : images[suffix] ?? mime
  const image = /^image\/(png|jpeg|gif|webp)$/.test(mimeType)
  const pdf = mimeType === 'application/pdf'
  if ((image && inputTypes.includes('image')) || (pdf && inputTypes.includes('pdf'))) {
    return { name, mimeType, data: ws.read(path, (image ? 20 : 32) * 1024 * 1024).bytes.toString('base64') }
  }
  if (image || pdf || ['.xlsx', '.xls', '.xlsm', '.docx'].includes(suffix)) {
    const python = await ctx.python.resolve(signal)
    const kind = image ? 'image' : pdf ? '.pdf' : suffix
    const env = pythonEnvironment(python, ws)
    if (process.env.TESSDATA_PREFIX) env.TESSDATA_PREFIX = process.env.TESSDATA_PREFIX
    const result = await runProcess(python, ['-I', '-B', '-X', 'utf8', '-c', extract, ws.path(path), kind], {
      cwd: ws.root, signal, timeoutMs: 30_000, maxBytes: 2_000_000,
      env, inheritEnv: false,
    })
    const text = result.stdout.slice(0, 24_000).trim()
    if (image) return { name, mimeType, text: 'Workspace image: ' + relativePath + '\n' + (text || 'No text extracted.') }
    if (result.code) throw new Error('Cannot extract ' + name + '\n' + result.stderr.slice(-1000))
    return { name, mimeType, text: text || 'No text extracted from ' + relativePath }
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
