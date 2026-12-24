/**
 * Run the three production bundles unchanged, using Electron's Node engine.
 * This integration check exercises IPC and the DOM without a display. It cannot
 * verify Chromium layout, native dialogs, safeStorage or renderer sandboxing.
 */
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { EventEmitter } from 'node:events'
import { mkdir, readFile, realpath } from 'node:fs/promises'
import { join } from 'node:path'
import { createRequire } from 'node:module'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { runInNewContext } from 'node:vm'
import { JSDOM, VirtualConsole } from 'jsdom'

if (!process.versions.electron) {
  const electron = createRequire(import.meta.url)('electron')
  const env = { ...process.env, ELECTRON_RUN_AS_NODE: '1' }
  // Never use the user's Modus profile or operate on the user's project.
  for (const key of ['MODUS_DATA_DIR', 'MODUS_SCREENSHOTS', 'MATHAGENT_CONFIG', 'MATHAGENT_CONFIG_DIR']) delete env[key]
  const child = spawnSync(electron, [fileURLToPath(import.meta.url), '--smoke-test'], {
    cwd: import.meta.dirname, env, windowsHide: true, stdio: 'inherit', timeout: 120_000,
  })
  if (child.error) throw child.error
  process.exit(child.status ?? 1)
}

const { registerHooks } = await import('node:module')
const isPackaged = process.argv.includes('--packaged')
const appPath = isPackaged ? join(process.resourcesPath, 'app.asar') : import.meta.dirname
// Ordinary GUI processes do not inherit this switch. DOCX must set it on its own child.
delete process.env.ELECTRON_RUN_AS_NODE
const routes = new Map()
const listeners = new EventEmitter()
const ipcMain = { handle: (key, fn) => routes.set(key, fn) }
let serve
let dom
let sandbox = false
let home
const app = Object.assign(new EventEmitter(), {
  isPackaged,
  getAppPath: () => appPath,
  getPath(name) { assert.equal(name, 'exe'); return process.execPath },
  setName() {}, setPath(name, path) { if (name === 'userData') home = path }, disableHardwareAcceleration() {},
  enableSandbox() { sandbox = true },
  whenReady: async () => {},
  quit() { app.emit('before-quit', { preventDefault() {} }) },
  exit(code) {
    app.emit('quit')
    dom?.window.close()
    process.exitCode = code
    clearTimeout(deadline)
    if (code === 0) console.log('Built bundles passed in Electron Node + JSDOM (native window simulated)')
  },
})

async function waitFor(check) {
  for (let attempt = 0; attempt < 300; attempt++) {
    if (check()) return
    await delay(100)
  }
  const error = dom.window.document.querySelector('.toast, .error, [role=alert]')?.textContent
  throw new Error('DOM condition timed out: ' + check + (error ? '\n' + error : ''))
}

async function exercise(window, contents) {
  const { document, modus } = window
  const find = selector => document.querySelector(selector)
  assert.deepEqual(Object.keys(window).filter(k => ['ipcRenderer', 'require', 'process'].includes(k)), [])
  assert.equal(contents.popup().action, 'deny')
  await assert.rejects(routes.get('modus:app.info')({ sender: contents, senderFrame: {} }), /Untrusted/)
  await waitFor(() => find('[data-ready]'))
  assert.equal((await modus.app.info()).keyring, 'local')
  assert.equal((await modus.settings.get()).updates.autoCheck, true)
  assert.equal((await modus.settings.get()).updates.autoDownload, true)
  assert.equal((await modus.updater.state()).status, 'idle')
  assert.equal((await modus.kit.tools()).length, 38)
  assert.equal((await modus.kit.presets()).length, 23)
  // Exercise both wizard pages against a temporary project root, never ~/Documents.
  const projects = join(home, 'competition')
  await modus.settings.update({ defaultWorkspaceDir: projects })
  const button = label => [...document.querySelectorAll('button')].find(b => b.textContent === label)
  const enter = (name, value) => {
    const el = find('input[aria-label="' + name + '"]')
    Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set.call(el, value)
    el.dispatchEvent(new window.Event('input', { bubbles: true }))
  }
  find('.quick').click()
  await waitFor(() => find('[data-preset=cumcm]'))
  find('[data-preset=cumcm]').click()
  enter('赛题名称', 'Smoke project')
  await waitFor(() => find('[data-wizard-next]')?.disabled === false)
  find('[data-wizard-next]').click()
  await waitFor(() => find('[data-wizard-advanced]'))
  find('[data-wizard-advanced]').click()
  await waitFor(() => document.querySelectorAll('[data-wizard-groups] button').length === 8)
  for (const group of document.querySelectorAll('[data-wizard-groups] button')) {
    group.click()
    await waitFor(() => group.getAttribute('aria-pressed') === 'true')
    const raw = /follow_preset|single_and_multipanel|offline_gallery|auto_cns|preset_auto|workspace_data/
    assert.doesNotMatch(find('.modal').textContent, raw)
    for (const input of document.querySelectorAll('.intake-fields input[type=text], .intake-fields textarea')) {
      assert.doesNotMatch(input.value, raw)
      assert.doesNotMatch(input.placeholder, raw)
    }
  }
  assert.equal((await modus.workspace.list()).length, 0)
  await waitFor(() => find('button[aria-label="立即开工"]')?.disabled === false)
  find('button[aria-label="立即开工"]').click()
  await waitFor(() => document.querySelectorAll('.stages li').length === 6)
  assert.equal((await modus.workspace.list()).length, 1)
  assert.equal((await modus.workspace.list())[0].path, await realpath(join(projects, 'Smoke project')))
  assert.equal((await modus.settings.get()).executionPolicy, 'sprint')
  assert.ok(button('去配置模型即可开工'))
  assert.match(find('.composer textarea').value, /Smoke project/)
  assert.equal(find('.toast')?.textContent, undefined)
  find('.new-task').click()
  await waitFor(() => find('.home'))
  console.log('Intake, workspace initialization and live pipeline OK')
  for (const theme of ['light', 'dark']) {
    if (theme === 'dark') find('[data-theme-toggle]').click()
    await waitFor(() => document.documentElement.dataset.theme === theme)
    for (const page of ['workbench', 'research', 'gallery', 'plugins', 'runs', 'settings']) {
      const selector = '[data-nav=' + page + ']'
      find(selector).click()
      await waitFor(() => find(selector)?.getAttribute('aria-current') === 'page')
      if (page === 'gallery') await waitFor(() => find('.fig-shelf .fig-tile'))
      if (page === 'plugins') await waitFor(() => find('.mg-tiles .agent-codex'))
      assert.ok(find('.canvas')?.textContent.trim())
      console.log(theme, page, 'OK')
    }
  }
  // Exercise context-bridge byte handling and dispatch the real Word tool.
  const { workspaceId } = await modus.agent.create({ model: { kind: 'cli', agent: 'codex' }, title: 'Bundle test' })
  const attachment = await modus.attachments.add({ name: 'a.txt', mimeType: 'text/plain', bytes: new Uint8Array([65]) })
  const { relativePath } = await modus.attachments.import(workspaceId, attachment.id)
  assert.equal((await modus.workspace.preview({ workspaceId, relativePath })).text, 'A')
  const file = { workspaceId, relativePath: 'paper/main.md' }
  await modus.workspace.writeText(file, '# Test\n\nThe objective is $f(x) = x^2 + 1$.\n', 'create')
  const result = await modus.kit.call({ runId: 'bundle-docx', workspaceId, name: 'export_docx', arguments: {} })
  assert.ok(!result.isError, JSON.stringify(result.structuredContent))
  assert.ok((await modus.workspace.entries(workspaceId, 'paper')).some(entry => entry.name === 'main.docx' && entry.size > 0))
  console.log('IPC, local kit and Electron-hosted DOCX OK')
}

class BrowserWindow extends EventEmitter {
  constructor(options) {
    super()
    this.options = options
    assert.ok(sandbox)
    const prefs = options.webPreferences
    assert.equal(prefs.nodeIntegration, false)
    assert.equal(prefs.sandbox, true)
    assert.equal(prefs.contextIsolation, true)
    this.webContents = Object.assign(new EventEmitter(), {
      mainFrame: {},
      setWindowOpenHandler(fn) { this.popup = fn },
      send(channel, payload) { listeners.emit(channel, {}, structuredClone(payload)) },
      getURL() { return this.mainFrame.url },
      executeJavaScript: source => dom.window.eval(source),
    })
  }
  isMaximized() { return false }
  isDestroyed() { return false }
  async loadURL(url) {
    const contents = this.webContents
    contents.mainFrame.url = url
    const response = await serve({ url, method: 'GET' })
    assert.match(response.headers.get('Content-Security-Policy'), /script-src 'self'/)
    assert.match(response.headers.get('Content-Type'), /text\/html/)
    const blocked = await serve({ url: 'modus://app/../main.mjs', method: 'GET' })
    assert.equal(blocked.status, 404)
    const errors = []
    const virtualConsole = new VirtualConsole()
    virtualConsole.on('jsdomError', error => errors.push(error))
    virtualConsole.on('error', error => errors.push(error))
    dom = new JSDOM(await response.text(), { url, virtualConsole, runScripts: 'outside-only', pretendToBeVisual: true })

    const ipcRenderer = Object.assign(listeners, {
      async invoke(channel, ...args) {
        const origin = { sender: contents, senderFrame: contents.mainFrame }
        return structuredClone(await routes.get(channel)(origin, ...structuredClone(args)))
      },
    })
    const contextBridge = { exposeInMainWorld(name, api) { assert.equal(name, 'modus'); dom.window[name] = api } }
    runInNewContext(await readFile(this.options.webPreferences.preload, 'utf8'), {
      process: { isMainFrame: true },
      require(name) { assert.equal(name, 'electron'); return { ipcRenderer, contextBridge } },
    })

    // Load Vite's module graph through the same origin and MIME checks as the real app.
    const { document, HTMLElement, DOMParser, Node } = dom.window
    const entry = document.querySelector('script[type=module]').src
    const modules = new Map()
    for (const url of [entry, ...Array.from(document.querySelectorAll('link[rel=modulepreload]'), link => link.href)]) {
      const script = await serve({ url, method: 'GET' })
      assert.match(script.headers.get('Content-Type'), /text\/javascript/)
      modules.set(url, await script.text())
    }
    const hooks = registerHooks({
      resolve(specifier, context, next) {
        if (specifier !== entry && !modules.has(context.parentURL)) return next(specifier, context)
        const url = new URL(specifier, context.parentURL).href
        assert.ok(modules.has(url), 'Unexpected renderer dependency: ' + url)
        return { url, shortCircuit: true }
      },
      load(url, context, next) {
        if (!modules.has(url)) return next(url, context)
        return { format: 'module', source: modules.get(url), shortCircuit: true }
      },
    })
    Object.assign(globalThis, { window: dom.window, document, HTMLElement, DOMParser, Node })
    try {
      await import(entry)
      await exercise(dom.window, contents)
    } finally {
      hooks.deregister()
      if (errors.length) throw new AggregateError(errors, 'Renderer errors')
    }
  }
}

// Replace only the native Electron binding. The shipped main module dispatches
// requests via its actual origin checks, preload methods and Cordis services.
globalThis.native = {
  app, BrowserWindow, ipcMain, clipboard: {}, shell: {}, Menu: null, Tray: null, Notification: null, nativeImage: null,
  dialog: {
    async showOpenDialog() {
      const path = join(home, 'competition')
      await mkdir(path, { recursive: true })
      return { filePaths: [path] }
    },
  },
  nativeTheme: new EventEmitter(), safeStorage: {
    isAsyncEncryptionAvailable: async () => false,
    isEncryptionAvailable() { throw new Error('Unexpected legacy safeStorage probe') },
  },
  protocol: { registerSchemesAsPrivileged() {}, handle(_scheme, fn) { serve = fn } },
  session: { defaultSession: { setPermissionRequestHandler() {}, setPermissionCheckHandler() {} } },
  screen: { getPrimaryDisplay: () => ({ workAreaSize: { width: 1400, height: 960 } }) },
  net: { fetch: async url => new Response(await readFile(fileURLToPath(url))) },
}
const fixture = 'export const { ' + Object.keys(globalThis.native).join(',') + ' } = globalThis.native'
registerHooks({
  resolve(specifier, context, next) {
    return specifier === 'electron' ? { url: 'data:text/javascript,' + encodeURIComponent(fixture), shortCircuit: true }
      : next(specifier, context)
  },
})
const deadline = setTimeout(() => { throw new Error('Main did not complete smoke shutdown') }, 110_000)
console.log(`Testing ${appPath} under Electron ${process.versions.electron} (window simulated)`)
await import(pathToFileURL(join(appPath, 'dist/main.mjs')).href)
