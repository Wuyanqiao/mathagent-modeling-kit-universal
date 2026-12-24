import { randomUUID } from 'node:crypto'
import { existsSync, lstatSync, mkdirSync, readFileSync, realpathSync, statSync, watch, writeFileSync, type FSWatcher } from 'node:fs'
import { homedir } from 'node:os'
import { basename, dirname, extname, isAbsolute, join, relative, sep } from 'node:path'
import { guardArguments, WorkspaceInspector, type HarnessContext } from '@modus/harness-core'
import { PIPELINE_STAGES, type Attachment, type ConfirmedIntake, type Pipeline, type Workspace } from '@modus/shared'
import type { DesktopHost } from './host'
import { settings } from './settings'

const maxAttachment = 32 * 1024 * 1024
const mime: Record<string, string> = {
  '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp',
  '.pdf': 'application/pdf', '.csv': 'text/csv', '.txt': 'text/plain', '.md': 'text/markdown',
  '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', '.xls': 'application/vnd.ms-excel',
  '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
}

/** Keep pending imports out of the project until explicitly added or sent to a session. */
export class Attachments {
  private readonly staged = new Map<string, { meta: Attachment; bytes: Uint8Array }>()
  private readonly imported = new Map<string, { workspaceId: string; file: Attachment & { relativePath: string } }>()

  constructor(private readonly ctx: HarnessContext) {}

  add({ name, mimeType, bytes }: { name: string; mimeType: string; bytes: Uint8Array }): Attachment {
    if (!name || /[<>:"/\\|?*\x00-\x1f]|[ .]$/.test(name) || name.length > 240) throw new Error('Invalid filename')
    const total = [...this.staged.values()].reduce((sum, item) => sum + item.meta.size, 0)
    if (!(bytes instanceof Uint8Array) || bytes.byteLength > maxAttachment || bytes.byteLength + total > maxAttachment * 4) {
      throw new Error('Attachment limit: 32 MiB per file, 128 MiB total')
    }
    const type = mime[extname(name).toLowerCase()] ?? (mimeType || 'application/octet-stream')
    const meta = { id: randomUUID(), name, mimeType: type, size: bytes.byteLength }
    this.staged.set(meta.id, { meta, bytes })
    return meta
  }

  choose(paths: string[]) {
    const files: Attachment[] = []
    try {
      for (const path of paths) {
        const stat = statSync(path)
        if (!stat.isFile() || stat.size > maxAttachment) throw new Error('Select a file under 32 MiB')
        files.push(this.add({ name: basename(path), mimeType: '', bytes: readFileSync(path) }))
      }
      return files
    } catch (error) {
      for (const file of files) this.remove(file.id)
      throw error
    }
  }

  import(ws: WorkspaceInspector, workspaceId: string, id: string) {
    const item = this.staged.get(id)
    if (!item) throw new Error('Attachment not found')
    const { meta, bytes } = item
    mkdirSync(ws.path('data'), { recursive: true })
    let relativePath = 'data/' + meta.name
    if (existsSync(ws.path(relativePath))) relativePath = 'data/' + id.slice(0, 8) + '-' + meta.name
    writeFileSync(ws.path(relativePath), bytes, { flag: 'wx', mode: 0o600 })
    this.ctx.publish('workspace.files', { workspaceId, relativePath })
    this.staged.delete(id)
    const file = { ...meta, relativePath }
    this.imported.set(id, { workspaceId, file })
    return file
  }

  // The wizard imports before a session exists. Reuse its workspace-bound handle
  // once, including when the user had to configure a model before sending.
  forMessage(ws: WorkspaceInspector, workspaceId: string, id: string) {
    const prior = this.imported.get(id)
    if (prior && prior.workspaceId !== workspaceId) throw new Error('Attachment belongs to another workspace')
    const file = prior?.file ?? this.import(ws, workspaceId, id)
    ws.path(file.relativePath)
    this.imported.delete(id)
    return file
  }

  remove(id: string) {
    this.staged.delete(id)
    this.imported.delete(id)
  }
}

export class Workspaces {
  private readonly selected = new Set<string>()
  private watcher?: FSWatcher
  private pending?: NodeJS.Timeout
  private refresh?: NodeJS.Timeout
  private watchedId?: string
  private readonly scans = new Map<string, Promise<Pipeline>>()

  constructor(private readonly ctx: HarnessContext, private readonly host: DesktopHost) {}

  defaultDir() {
    return settings(this.ctx).defaultWorkspaceDir ?? join(homedir(), 'Documents', 'ModusProjects')
  }

  private createProjectFolder(path: string) {
    const parent = dirname(path)
    if (relative(this.defaultDir(), parent) !== '' && !this.selected.has(parent)) {
      throw new Error('Choose a project folder inside the default or selected directory')
    }
    if (path.replaceAll('\\', '/').split('/').includes('..') || /[<>:"/\\|?*]/.test(basename(path))) {
      throw new Error('Invalid project folder')
    }
    mkdirSync(parent, { recursive: true })
    if (lstatSync(parent).isSymbolicLink()) throw new Error('Project directory changed. Choose the folder again.')
    // Resolve Windows short names and the macOS /var alias before checking the child.
    const base = new WorkspaceInspector(parent)
    const child = base.path(basename(path))
    if (dirname(child) !== base.root || child === base.root) throw new Error('Invalid project folder')
    mkdirSync(child)
    this.selected.add(child)
  }

  async choose() {
    const path = await this.host.chooseDirectory()
    if (!path) return null
    const { root } = new WorkspaceInspector(path)
    this.selected.add(root)
    return root
  }

  inspect(id: string) {
    const workspace = this.ctx.storage.getWorkspace(id)
    if (!workspace) throw new Error('Workspace not found')
    const ws = new WorkspaceInspector(workspace.path)
    if (relative(workspace.path, ws.root)) throw new Error('Workspace path changed')
    return ws
  }

  async create(title?: string) {
    const path = join(this.ctx.options.dataDir, 'projects', randomUUID())
    mkdirSync(path, { recursive: true })
    const ws = new WorkspaceInspector(path)
    this.selected.add(ws.root)
    return this.open(ws.root, undefined, title)
  }

  private checkPrivateFiles(root: string) {
    const { databasePath, config } = this.ctx.storage
    for (const file of [databasePath, config.path]) {
      const local = relative(root, existsSync(file) ? realpathSync.native(file) : file)
      if (!isAbsolute(local) && local !== '..' && !local.startsWith('..' + sep)) {
        throw new Error('Choose a folder that does not contain private Modus data or kit credentials')
      }
    }
  }

  // Only these top-level inputs in the confirmed wizard can be external. The
  // agent and kit.call always pass every field through the workspace guard.
  private checkedIntake(ws: WorkspaceInspector, intake: ConfirmedIntake) {
    if (intake.confirmed !== true) throw new Error('Confirm the project intake before initializing')
    const fields: Record<string, unknown> = { ...intake }
    const sources: Record<string, string> = {}
    for (const key of ['data_source', 'history_from'] as const) {
      const value = intake[key]
      if (!value || !this.selected.has(value)) continue
      const source = new WorkspaceInspector(value)
      if (source.root !== value) throw new Error('Selected source changed. Choose the folder again.')
      this.checkPrivateFiles(source.root)
      if (key === 'history_from') source.path('.mh/writing_spec.json')
      sources[key] = source.root
      delete fields[key]
    }
    const args = guardArguments(ws, 'init_workspace', { intake: fields as ConfirmedIntake })
    return { ...args.intake as ConfirmedIntake, ...sources }
  }

  async open(path: string, intake?: ConfirmedIntake, title?: string) {
    if (!isAbsolute(path)) throw new Error('Choose a local directory')
    const { storage, bridge } = this.ctx
    if (intake?.confirmed === true && !existsSync(path)) this.createProjectFolder(path)
    const ws = new WorkspaceInspector(path)
    const old = storage.listWorkspaces().find(item => relative(item.path, ws.root) === '')
    if (!old && !this.selected.has(ws.root)) await this.host.authorize('workspace', ws.root)
    this.checkPrivateFiles(ws.root)
    const id = old?.id ?? randomUUID()
    const spec = ws.path('.mh/writing_spec.json')
    if (intake) {
      const result = await bridge.init(ws.root, this.checkedIntake(ws, intake), { telemetry: { workspaceId: id } })
      if (result.isError || result.structuredContent?.ok === false) {
        const error = result.content.find(item => item.type === 'text')?.text
        throw new Error(String(result.structuredContent?.error ?? error ?? 'Workspace initialization failed'))
      }
    }
    let preset = intake?.preset ?? old?.preset
    if (existsSync(spec)) {
      try {
        const data = JSON.parse(ws.text(spec))
        if (typeof data.preset === 'string') preset = data.preset
        if (typeof data.title === 'string') title = data.title
      } catch { /* A partially written spec should not block recovery in the workspace. */ }
    }
    const now = new Date().toISOString()
    const workspace: Workspace = {
      id, path: ws.root, name: title || intake?.title || old?.name || basename(ws.root) || ws.root,
      pinned: old?.pinned ?? false, createdAt: old?.createdAt ?? now, lastOpenedAt: now,
      ...(preset && { preset }),
    }
    storage.saveWorkspace(workspace)
    this.watch(workspace)
    this.ctx.publish('workspace.changed', workspace)
    return workspace
  }

  removeRecent(id: string) {
    if (this.watchedId === id) this.dispose()
    this.ctx.storage.deleteWorkspace(id)
  }

  private watch({ path, id }: Workspace) {
    this.dispose()
    this.watchedId = id
    try {
      this.watcher = watch(path, { recursive: true, persistent: false }, (_, name) => {
        const relativePath = name?.replaceAll('\\', '/') ?? '.'
        if (/(^|\/)(\.git|__pycache__|\.venv)(\/|$)/.test(relativePath)) return
        if (/^(?:\.mh\/|PROGRESS\.md|PROBLEM_ANALYSIS\.md|MODELING_REPORT\.md|code\/|figures\/|paper\/)/i.test(relativePath)) {
          this.scheduleProgress(id)
        }
        clearTimeout(this.pending)
        this.pending = setTimeout(() => {
          this.ctx.publish('workspace.files', { workspaceId: id, relativePath })
        }, 180)
      })
      this.watcher.on('error', () => this.dispose())
    } catch { /* Network volumes may not support native watch. Manual refresh still works. */ }
  }

  scheduleProgress(id: string) {
    if (this.watchedId !== id) return
    clearTimeout(this.refresh)
    this.refresh = setTimeout(async () => {
      try {
        // If a scan began before this change, its snapshot may already be stale.
        await this.scans.get(id)
        if (this.watchedId === id) await this.progress(id)
      } catch { /* An explicit refresh reports errors, including a missing interpreter. */ }
    }, 400)
  }

  /** Use the kit's read-only scanner so opening a project never rewrites PROGRESS.md. */
  progress(workspaceId: string) {
    const existing = this.scans.get(workspaceId)
    if (existing) return existing
    const ws = this.inspect(workspaceId)
    guardArguments(ws, 'report_progress', {})
    const task = this.ctx.bridge.mma(['progress', 'show', ws.root, '--json']).then(result => {
      if (result.code) throw new Error(result.stderr || 'Could not scan workspace progress')
      const { current_stage, overall_percent, updated_at, stages } = JSON.parse(result.stdout) as Pipeline
      if (stages.length !== 6 || !PIPELINE_STAGES.every((id, i) => stages[i]?.id === id)) {
        throw new Error('Invalid workspace pipeline')
      }
      const pipeline = { current_stage, overall_percent, updated_at, stages }
      this.ctx.publish('workspace.progress', { workspaceId, pipeline })
      return pipeline
    }).finally(() => this.scans.delete(workspaceId))
    this.scans.set(workspaceId, task)
    return task
  }

  dispose() {
    this.watcher?.close()
    delete this.watchedId
    clearTimeout(this.pending)
    clearTimeout(this.refresh)
  }
}
