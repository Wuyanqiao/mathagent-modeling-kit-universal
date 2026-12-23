import {
  closeSync, fstatSync, lstatSync, mkdirSync, openSync, readSync, readdirSync,
  realpathSync, statSync, writeFileSync,
} from 'node:fs'
import { dirname, extname, isAbsolute, join, relative, resolve, sep, win32 } from 'node:path'
import type { ApprovalOption, FilePreview, JsonObject, WorkspaceEntry } from '@modus/shared'

export class WorkspaceBoundaryError extends Error {
  constructor(path: string) {
    super('Path outside workspace or unsafe link: ' + path)
  }
}

export type Variant = ApprovalOption & { previewPath: string }
const imageTypes: Record<string, string> = {
  '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
  '.gif': 'image/gif', '.svg': 'image/svg+xml',
}

export class WorkspaceInspector {
  readonly root: string

  constructor(root: string) {
    this.root = realpathSync.native(root)
    if (!statSync(this.root).isDirectory()) throw new Error('Workspace must be a directory')
  }

  /** Check every existing component, including dangling links and junctions on write paths. */
  path(input: string) {
    if (typeof input !== 'string' || !input || /[\0\r\n]/.test(input) ||
        (!isAbsolute(input) && win32.isAbsolute(input)) || /^\\\\[?.]\\/.test(input)) {
      throw new WorkspaceBoundaryError(input)
    }
    const normalized = input.replaceAll('\\', '/')
    if (normalized.split('/').includes('..')) throw new WorkspaceBoundaryError(input)
    const rel = relative(this.root, resolve(this.root, normalized))
    if (isAbsolute(rel) || rel === '..' || rel.startsWith('..' + sep)) throw new WorkspaceBoundaryError(input)
    let full = this.root
    for (const part of rel.split(sep).filter(Boolean)) {
      if (/^(?:\.git|\.env(?:\..*)?|modus\.(?:key|sqlite|secrets).*|(?:aux|con|nul|prn|com\d|lpt\d)(?:\..*)?)$/i.test(part)
        || /:|[ .]$/.test(part)) throw new WorkspaceBoundaryError(input)
      full = join(full, part)
      const stat = lstatSync(full, { throwIfNoEntry: false })
      if (stat && (stat.isSymbolicLink() || (!stat.isDirectory() && (!stat.isFile() || stat.nlink > 1)))) {
        throw new WorkspaceBoundaryError(input)
      }
    }
    return full
  }

  entries(folder = '.'): WorkspaceEntry[] {
    const path = this.path(folder)
    return readdirSync(path, { withFileTypes: true }).flatMap<WorkspaceEntry>(entry => {
      try {
        const full = this.path(join(path, entry.name))
        const stat = statSync(full)
        return [{
          name: entry.name, relativePath: relative(this.root, full).split(sep).join('/'),
          kind: stat.isDirectory() ? 'directory' : 'file', size: stat.size, modifiedAt: stat.mtime.toISOString(),
        }]
      } catch (error) {
        if (error instanceof WorkspaceBoundaryError) return []
        throw error
      }
    })
  }

  tree(folder = '.', maxEntries = 2000): WorkspaceEntry[] {
    const result: WorkspaceEntry[] = []
    const queue = [folder]
    while (queue.length && result.length < maxEntries) {
      for (const file of this.entries(queue.shift()!)) {
        result.push(file)
        if (result.length >= maxEntries) break
        if (file.kind === 'directory') queue.push(file.relativePath)
      }
    }
    return result
  }

  read(input: string, limit = 1_048_576, truncate = false) {
    const fd = openSync(this.path(input), 'r')
    try {
      const stat = fstatSync(fd)
      if (!stat.isFile() || stat.nlink > 1) throw new WorkspaceBoundaryError(input)
      if (stat.size > limit && !truncate) throw new RangeError('Workspace file too large')
      const data = Buffer.alloc(Math.min(limit, stat.size))
      let offset = 0
      while (offset < data.length) {
        const count = readSync(fd, data, offset, data.length - offset, null)
        if (!count) break
        offset += count
      }
      return { bytes: data.subarray(0, offset), truncated: stat.size > offset }
    } finally {
      closeSync(fd)
    }
  }

  text(file: string, max = 1_048_576) { return this.read(file, max, true).bytes.toString('utf8') }

  writeText(file: string, content: string, mode: 'create' | 'replace' | 'append' = 'create') {
    const full = this.path(file)
    mkdirSync(dirname(full), { recursive: true })
    writeFileSync(this.path(file), content, { flag: mode === 'create' ? 'wx' : mode === 'append' ? 'a' : 'w' })
  }

  preview(file: string): FilePreview {
    const ext = extname(file).toLowerCase()
    const mimeType = imageTypes[ext] ?? (ext === '.pdf' ? 'application/pdf' : undefined)
    if (mimeType) {
      return { kind: ext === '.pdf' ? 'pdf' : 'image', bytes: this.read(file, 32 * 1024 * 1024).bytes, mimeType }
    }
    const { bytes, truncated } = this.read(file, 512 * 1024, true)
    if (bytes.includes(0)) return { kind: 'unsupported', mimeType: 'application/octet-stream' }
    const kind = ext === '.csv' ? 'csv' : /^\.html?$/.test(ext) ? 'html'
      : /^\.(py|ts|js|jsonl?|tex|r|m|yaml|toml)$/.test(ext) ? 'code' : 'text'
    return { kind, text: bytes.toString('utf8'), truncated }
  }

  private optional(file: string) {
    return statSync(this.path(file), { throwIfNoEntry: false })?.isFile() ? this.text(file, 4_194_304) : undefined
  }

  variants(): Record<string, Variant[]> {
    const base = 'figures/_variants'
    const result: Record<string, Variant[]> = Object.create(null)
    if (!statSync(this.path(base), { throwIfNoEntry: false })?.isDirectory()) return result
    for (const folder of this.entries(base)) {
      if (folder.kind !== 'directory' || !/^[a-z0-9][a-z0-9_-]*$/i.test(folder.name)) continue
      let meta: Record<string, { label?: string }> = {}
      try { meta = JSON.parse(this.optional(folder.relativePath + '/meta.json') ?? '{}') ?? {} }
      catch (error) {
        if (!(error instanceof SyntaxError)) throw error
        // A renderer may still be writing the optional labels. Keep the numbered previews usable.
      }
      const choices = new Map<string, Variant>()
      for (const file of this.entries(folder.relativePath)) {
        const id = /^([1-9]\d*)\.(?:png|pdf|svg|jpe?g|webp)$/i.exec(file.name)?.[1]
        if (id && (!choices.has(id) || /\.png$/i.test(file.name))) {
          choices.set(id, { id, label: String(meta[id]?.label ?? id), previewPath: file.relativePath })
        }
      }
      result[folder.name] = [...choices.values()].sort((a, b) => Number(a.id) - Number(b.id))
    }
    return result
  }

  inspect() {
    const state: JsonObject = {}
    const errors: string[] = []
    if (statSync(this.path('.mh'), { throwIfNoEntry: false })?.isDirectory()) {
      for (const { name, relativePath } of this.entries('.mh')) {
        if (!name.endsWith('.json') || name.includes('credential')) continue
        try { state[name] = JSON.parse(this.text(relativePath, 4_194_304)) }
        catch { errors.push(relativePath) }
      }
    }
    const ledger: JsonObject[] = []
    this.optional('EXPERIMENT_LEDGER.jsonl')?.split(/\r?\n/).forEach((line, i) => {
      if (!line.trim()) return
      try { ledger.push(JSON.parse(line)) } catch { errors.push('EXPERIMENT_LEDGER.jsonl line ' + (i + 1)) }
    })
    let risks: JsonObject | undefined
    const risk = this.optional('MODEL_RISK_PROBE.json')
    if (risk) {
      try { risks = JSON.parse(risk) } catch { errors.push('MODEL_RISK_PROBE.json') }
    }
    return {
      state, progress: this.optional('PROGRESS.md'), decisions: this.optional('DECISION_LOG.md'),
      ledger, claims: this.optional('CLAIM_TRACE.md'), risks, variants: this.variants(), errors,
    }
  }
}
