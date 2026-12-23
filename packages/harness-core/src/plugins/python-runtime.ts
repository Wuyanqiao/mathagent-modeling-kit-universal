import { existsSync, mkdirSync, readdirSync, statSync } from 'node:fs'
import { homedir } from 'node:os'
import { delimiter, dirname, join, resolve } from 'node:path'
import type { JsonObject, PythonConfig, RuntimeDiagnostic } from '@modus/shared'
import { definePlugin, type HarnessContext } from '../plugin'
import { KitConfig } from '../storage/config'
import { findExecutables, runProcess, type ProcessOptions, type ProcessResult } from '../process'

const windows = process.platform === 'win32'
const mac = process.platform === 'darwin'
const exe = (name: string) => windows ? name + '.exe' : name
const pythonAt = (dir: string) => join(dir, windows ? 'Scripts/python.exe' : 'bin/python')
const offlinePython = (root: string) => join(root, windows ? 'python/python.exe' : 'python/bin/python3')
function stat(path: string) {
  try { return statSync(path) } catch { return undefined }
}
const firstFile = (paths: string[]) => paths.find(file => stat(file)?.isFile())
const defaultConfig: PythonConfig = { source: 'auto', mirror: 'pypi' }

export const PYPI_MIRRORS = {
  pypi: 'https://pypi.org/simple',
  official: 'https://pypi.org/simple',
  tsinghua: 'https://pypi.tuna.tsinghua.edu.cn/simple',
  aliyun: 'https://mirrors.aliyun.com/pypi/simple',
  ustc: 'https://pypi.mirrors.ustc.edu.cn/simple',
} as const

export function mirrorUrl(config: PythonConfig): string {
  const value = config.mirror === 'custom' ? config.customMirrorUrl : PYPI_MIRRORS[config.mirror]
  if (!value) throw new Error('Missing PyPI mirror URL')
  const url = new URL(value)
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new Error('Use an HTTP(S) package index URL without credentials, query or fragment')
  }
  return url.href
}

// Import names for requirements.txt and the additional modeling dependencies in pyproject.toml.
const modules = [
  'numpy', 'scipy', 'pandas', 'matplotlib', 'seaborn', 'sklearn', 'statsmodels', 'networkx', 'pulp',
  'openpyxl', 'geopandas', 'libpysal', 'esda', 'lifelines', 'adjustText', 'docx', 'pptx', 'fitz',
  'PIL', 'playwright', 'psutil', 'sympy', 'ortools', 'pymoo', 'arch', 'xlrd',
]

interface Probe {
  path: string
  prefix: string
  version: string
  compatible: boolean
  packages: Record<string, boolean>
}

const probeScript = `
import importlib.util, json, sys
print(json.dumps(dict(path=sys.executable, prefix=sys.prefix, version=sys.version.split()[0],
    compatible=sys.version_info >= (3,11),
    packages={m:importlib.util.find_spec(m) is not None for m in sys.argv[1:]})))
`

type Component = RuntimeDiagnostic['component']
type Binary = { component: Component; path: string | undefined; checkVersion?: boolean }

// A standalone kit process needs discovery and execution, without the desktop database.
type RuntimeContext = Pick<HarnessContext, 'options' | 'publish'> & Partial<Pick<HarnessContext, 'storage'>>

export class PythonRuntime {
  private readonly lifetime = new AbortController()
  private readonly children = new Set<Promise<ProcessResult>>()
  private operation: AbortController | undefined
  private cache: { key: string; probe: Probe } | undefined
  private installed: Binary[] | undefined

  constructor(private readonly ctx: RuntimeContext) {}

  private async run(file: string, args: string[], options: ProcessOptions): Promise<ProcessResult> {
    this.lifetime.signal.throwIfAborted()
    const task = runProcess(file, args, options)
    this.children.add(task)
    try {
      return await task
    } finally {
      this.children.delete(task)
    }
  }

  get venvDir() {
    return this.ctx.options.venvDir ?? join(this.ctx.options.dataDir, 'venv')
  }

  get config() {
    return this.ctx.storage?.getConfig<PythonConfig>('python') ?? defaultConfig
  }

  /** Match the embedded kit's offline ZIP lookup without extracting or executing an archive. */
  portableZip() {
    const { kitDir } = this.ctx.options
    return firstFile([
      ...(process.env.MATHAGENT_PORTABLE_ZIP ? [process.env.MATHAGENT_PORTABLE_ZIP] : []),
      join(kitDir, 'mathagent-runtime-portable.zip'), join(dirname(kitDir), 'mathagent-runtime-portable.zip'),
    ])
  }

  private runtimeDirs(): string[] {
    const { kitDir } = this.ctx.options
    const config = this.ctx.storage?.config ?? new KitConfig(this.ctx.options.configPath)
    const configured = config.read().runtime?.dir
    const dirs = [
      process.env.MATHAGENT_RUNTIME_DIR, typeof configured === 'string' ? configured : undefined,
      join(kitDir, 'runtime'), join(dirname(kitDir), 'runtime'), join(dirname(kitDir), 'mathagent-runtime/runtime'),
    ]
    return dirs.filter((v): v is string => !!v?.trim())
      .map(dir => resolve(dir.replace(/^~(?=[\\/]|$)/, homedir())))
      .filter(dir => stat(dir)?.isDirectory())
  }

  private candidates(source: PythonConfig['source']): string[] {
    const { pythonPath } = this.ctx.options
    const custom = this.config.executable
    if (source === 'custom') return custom ? findExecutables(custom) : []
    if (source === 'auto' && pythonPath) return findExecutables(pythonPath)
    const isolated = [pythonAt(this.venvDir)]
    if (source === 'uv') return isolated
    const bundled = this.runtimeDirs().map(offlinePython)
    if (source === 'bundled') return bundled
    const system = [
      ...['python3', 'python', 'python3.14', 'python3.13', 'python3.12', 'python3.11'].flatMap(findExecutables),
      ...(mac ? ['/opt/homebrew/bin/python3', '/usr/local/bin/python3'] : []),
      ...(windows ? findExecutables('py') : []),
    ].filter(path => !/\\WindowsApps\\python(?:3)?\.exe$/i.test(path))
    return source === 'system' ? system : [...isolated, ...bundled, ...system]
  }

  private async probe(file: string, signal: AbortSignal): Promise<Probe> {
    const launcher = /[\\/]py\.exe$/i.test(file) ? ['-3'] : []
    const result = await this.run(file, [...launcher, '-B', '-X', 'utf8', '-c', probeScript, ...modules], {
      signal, timeoutMs: 12_000, cwd: this.ctx.options.kitDir,
    })
    if (result.code) throw new Error(result.stderr || 'Python probe failed')
    return JSON.parse(result.stdout) as Probe
  }

  private async detect(signal: AbortSignal, refresh = false): Promise<Probe> {
    signal.throwIfAborted()
    const key = JSON.stringify([this.config, this.runtimeDirs(), this.ctx.options.pythonPath, process.env.PATH])
    if (!refresh && this.cache?.key === key && existsSync(this.cache.probe.path)) return this.cache.probe
    const candidates = [...new Set(this.candidates(this.config.source))]
    let best: Probe | undefined
    let failure: unknown
    for (const file of candidates) {
      if (!existsSync(file)) continue
      try {
        const candidate = await this.probe(file, signal)
        if (!best || (!best.compatible && candidate.compatible)) best = candidate
        // The kit imports matplotlib.colors even for tools/list.
        if (candidate.compatible && candidate.packages.matplotlib) {
          best = candidate
          break
        }
      } catch (error) {
        signal.throwIfAborted()
        failure = error
      }
    }
    if (!best) throw failure ?? new Error('Python 3.11+ not found')
    this.cache = { key, probe: best }
    return best
  }

  async resolve(signal?: AbortSignal): Promise<string> {
    const probe = await this.detect(this.signal(signal))
    if (!probe.compatible) throw new Error(`Python 3.11+ required, found ${probe.version}`)
    return probe.path
  }

  private signal(signal?: AbortSignal) {
    return signal ? AbortSignal.any([signal, this.lifetime.signal]) : this.lifetime.signal
  }

  private binaries(): Binary[] {
    const roots = this.runtimeDirs()
    const bundled = (...entries: string[]) => roots.flatMap(root => entries.map(entry => join(root, entry)))
    const programs = [process.env.ProgramFiles, process.env['ProgramFiles(x86)'], process.env.LOCALAPPDATA]
      .filter((dir): dir is string => !!dir)
    const winApps = (name: string) => windows ? programs.map(dir => join(dir, name)) : []
    const tex = [
      ...bundled(...['windows', 'win32', 'universal-darwin', 'x86_64-linux']
        .map(dir => join('texlive/bin', dir, exe('xelatex')))),
      ...findExecutables('xelatex'), ...winApps('MiKTeX/miktex/bin/x64/xelatex.exe'),
      ...winApps('Programs/MiKTeX/miktex/bin/x64/xelatex.exe'),
    ]
    const programsMac = (name: string) => mac ? ['/Applications', join(homedir(), 'Applications')]
      .map(folder => join(folder, name + '.app/Contents/MacOS', name)) : []
    const { uvPath, nodePath } = this.ctx.options
    return [
      { component: 'uv', checkVersion: true, path: uvPath ?? firstFile([
        ...bundled(exe('uv'), join('uv', exe('uv')), join('uv/bin', exe('uv'))),
        join(this.ctx.options.kitDir, 'bin', exe('uv')), ...findExecutables('uv'),
        join(homedir(), '.local/bin', exe('uv')), '/opt/homebrew/bin/uv', '/usr/local/bin/uv',
      ]) },
      { component: 'node', checkVersion: true, path: nodePath ?? firstFile([
        ...bundled('node/node.exe', 'node/bin/node'), process.execPath, ...findExecutables('node'),
      ]) },
      { component: 'texlive', checkVersion: true, path: firstFile(tex.filter(path => !/miktex/i.test(path))) },
      { component: 'miktex', checkVersion: true, path: firstFile(tex.filter(path => /miktex/i.test(path))) },
      { component: 'mactex', checkVersion: true, path: firstFile(['/Library/TeX/texbin/xelatex']) },
      { component: 'pandoc', checkVersion: true, path: firstFile([
        ...bundled('pandoc/pandoc.exe', 'pandoc/pandoc'), ...findExecutables('pandoc'),
        ...winApps('Pandoc/pandoc.exe'), '/opt/homebrew/bin/pandoc', '/usr/local/bin/pandoc',
      ]) },
      // GUI binaries may open a visible window on --version.
      { component: 'drawio', path: firstFile([
        ...bundled('draw.io/draw.io.exe', 'draw.io/drawio'), ...findExecutables('draw.io'), ...findExecutables('drawio'),
        ...winApps('draw.io/draw.io.exe'), ...winApps('Programs/draw.io/draw.io.exe'), ...programsMac('draw.io'),
      ]) },
      { component: 'chrome', path: firstFile([
        ...winApps('Google/Chrome/Application/chrome.exe'), ...programsMac('Google Chrome'),
        ...['chrome', 'google-chrome', 'chromium', 'chromium-browser'].flatMap(findExecutables),
      ]) },
      { component: 'edge', path: firstFile([
        ...winApps('Microsoft/Edge/Application/msedge.exe'), ...programsMac('Microsoft Edge'),
        ...findExecutables('msedge'), ...findExecutables('microsoft-edge'),
      ]) },
    ]
  }

  /** Keep the worker, mma and its subprocesses on the same selected Python and kit. */
  environment(python: string, word = false): NodeJS.ProcessEnv {
    const { configPath, kitDir, dataDir } = this.ctx.options
    const binaries = this.installed ??= this.binaries()
    const node = binaries.find(item => item.component === 'node')?.path
    const roots = this.runtimeDirs()
    const runtime = roots.find(dir => offlinePython(dir) === python) ??
      roots.find(dir => !existsSync(offlinePython(dir)))
    // The kit otherwise silently prefers a mounted interpreter over the selected env.
    const runtimeDir = runtime ?? join(dataDir, 'runtime')
    mkdirSync(runtimeDir, { recursive: true })
    const path = binaries.flatMap(item => item.path ? [dirname(item.path)] : [])
    return {
      PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1', PYTHONIOENCODING: 'utf-8',
      MATHAGENT_KIT_ROOT: kitDir, MATHAGENT_ASSETS_DIR: join(kitDir, 'assets'),
      MATHAGENT_CONFIG: configPath, MATHAGENT_CONFIG_DIR: dirname(configPath),
      MATHAGENT_RUNTIME_DIR: runtimeDir, MH_NODE_EXE: node,
      ...(word ? { ELECTRON_RUN_AS_NODE: '1' } : {}),
      PATH: [dirname(python), ...new Set(path), process.env.PATH].join(delimiter),
    }
  }

  async mma(args: readonly string[], options: ProcessOptions = {}): Promise<ProcessResult> {
    const signal = this.signal(options.signal)
    const python = await this.resolve(signal)
    const { kitDir } = this.ctx.options
    return this.run(python, ['-B', '-X', 'utf8', join(kitDir, 'bin/mma_entry.py'), ...args], {
      cwd: kitDir, timeoutMs: 300_000, ...options, signal,
      env: { ...this.environment(python, args.some(arg => arg.includes('docx'))), ...options.env },
    })
  }

  private async inspectBinary({ component, path, checkVersion }: Binary, signal: AbortSignal): Promise<RuntimeDiagnostic> {
    if (!path) return { component, status: 'missing' }
    if (!checkVersion) return { component, path, status: 'ready' }
    try {
      const result = await this.run(path, ['--version'], {
        signal, timeoutMs: 10_000, env: component === 'node' ? { ELECTRON_RUN_AS_NODE: '1' } : {},
      })
      if (result.code) return { component, path, status: 'error', message: result.stderr }
      return { component, path, status: 'ready', version: (result.stdout || result.stderr).trim().split(/\r?\n/)[0]! }
    } catch (error) {
      signal.throwIfAborted()
      return { component, path, status: 'error', message: String(error) }
    }
  }

  async doctor(external?: AbortSignal): Promise<RuntimeDiagnostic[]> {
    const signal = this.signal(external)
    this.installed = this.binaries()
    const diagnostics: RuntimeDiagnostic[] = await Promise.all(this.installed.map(item => this.inspectBinary(item, signal)))
    let probe: Probe | undefined
    try {
      probe = await this.detect(signal, true)
      const { compatible, path, version, packages } = probe
      diagnostics.unshift({
        component: 'python', status: compatible ? 'ready' : 'outdated', version, path,
        details: { packages, missing: modules.filter(key => !packages[key]), portableZip: this.portableZip() ?? null },
      })
    } catch (error) {
      signal.throwIfAborted()
      diagnostics.unshift({
        component: 'python', status: 'missing', message: String(error),
        details: { portableZip: this.portableZip() ?? null },
      })
    }
    diagnostics.push({ component: 'playwright', status: probe?.packages.playwright ? 'ready' : 'missing' })
    try {
      if (!probe?.compatible) throw new Error('mma doctor requires Python 3.11+')
      const result = await this.mma(['doctor', '--json'], { signal, timeoutMs: 60_000 })
      if (result.code) throw new Error(result.stderr || result.stdout)
      const details = JSON.parse(result.stdout) as JsonObject
      diagnostics.push({ component: 'mathagent', status: 'ready', details })
    } catch (error) {
      signal.throwIfAborted()
      diagnostics.push({ component: 'mathagent', status: 'error', message: String(error) })
    }
    return diagnostics
  }

  async configure(config: PythonConfig): Promise<RuntimeDiagnostic[]> {
    if (!this.ctx.storage) throw new Error('Changing Python settings requires storage')
    mirrorUrl(config)
    if (config.source === 'custom' && !config.executable?.trim()) throw new Error('Python executable required')
    this.ctx.storage.saveConfig('python', config)
    this.cache = undefined
    return this.doctor()
  }

  async setup(action: 'initialize' | 'repair', external?: AbortSignal): Promise<RuntimeDiagnostic[]> {
    if (!this.ctx.storage) throw new Error('Python setup requires storage')
    if (this.operation) throw new Error('A Python setup operation is already running')
    const uv = this.binaries().find(item => item.component === 'uv')?.path
    if (!uv) throw new Error('uv not found in bundled runtime or PATH')
    const config = this.config
    const index = mirrorUrl(config)
    const dir = resolve(this.venvDir)
    const python = pythonAt(dir)
    const controller = new AbortController()
    const signal = this.signal(external ? AbortSignal.any([external, controller.signal]) : controller.signal)
    const progress = (message: string) => this.ctx.publish('runtime.progress', { message })
    const execute = async (file: string, args: string[]) => {
      const result = await this.run(file, args, {
        signal, timeoutMs: 1_800_000, onStdout: progress, onStderr: progress,
        env: { UV_VENV_CLEAR: '0', UV_INDEX: undefined, UV_EXTRA_INDEX_URL: undefined },
      })
      if (result.code) throw new Error(result.stderr || result.stdout || `Setup exited ${result.code}`)
    }
    this.operation = controller
    try {
      signal.throwIfAborted()
      if (existsSync(dir) && readdirSync(dir).length && !existsSync(join(dir, 'pyvenv.cfg'))) {
        throw new Error('Refusing to overwrite a non-virtual-environment directory')
      }
      if (!existsSync(python) || action === 'repair') {
        progress('Creating isolated Python environment')
        let base = '3.12'
        try {
          base = await this.resolve(signal)
        } catch {
          signal.throwIfAborted()
        }
        await execute(uv, ['venv', '--no-project', '--allow-existing', '--python', base, dir])
      }
      const probe = await this.probe(python, signal)
      if (!probe.compatible || resolve(probe.prefix) !== dir || !existsSync(join(dir, 'pyvenv.cfg'))) {
        throw new Error('Expected an isolated Python 3.11+ environment')
      }
      progress('Installing scientific packages')
      await execute(uv, [
        'pip', 'install', '--python', python, '--default-index', index,
        ...(action === 'repair' ? ['--reinstall'] : []),
        '-r', join(this.ctx.options.kitDir, 'requirements.txt'), 'sympy', 'ortools>=9.15', 'pymoo>=0.6', 'arch', 'xlrd',
      ])
      progress('Checking package imports')
      await execute(uv, ['pip', 'check', '--python', python])
      await execute(python, ['-B', '-X', 'utf8', '-c', 'import ' + modules.join(',')])
      this.ctx.storage.saveConfig('python', { ...config, source: 'uv' })
      this.cache = undefined
      this.ctx.publish('runtime.progress', { message: 'Python environment ready', percent: 100 })
      return await this.doctor(signal)
    } finally {
      this.operation = undefined
    }
  }

  abort() { this.operation?.abort() }

  async dispose() {
    this.lifetime.abort()
    await Promise.allSettled(this.children)
  }
}

export const pythonRuntimePlugin = definePlugin('plugin-python-runtime', 'python', ['storage'], ctx => new PythonRuntime(ctx))
