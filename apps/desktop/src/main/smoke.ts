import { mkdir, writeFile } from 'node:fs/promises'
import { isAbsolute, join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import type { BrowserWindow } from 'electron'

const pages = {
  workbench: '.workbench .home-body',
  research: '.page.research',
  gallery: '.fig-shelf .fig-tile',
  plugins: '.mg-tiles .agent-codex',
  runs: '.run-kpis',
  settings: '.settings-layout .mg-list',
}

async function waitForPaint(contents: BrowserWindow['webContents'], name: string) {
  const controller = new AbortController()
  try {
    const painted = await Promise.race([
      contents.executeJavaScript(`(async () => {
        await Promise.all([document.fonts.ready, ...Array.from(document.images, img => img.decode())])
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
        return true
      })()`),
      delay(10_000, false, { signal: controller.signal }),
    ])
    if (!painted) throw new Error('Renderer paint timed out: ' + name)
  } finally {
    controller.abort()
  }
}

export async function smokeTest(win: BrowserWindow, uri: string, directory?: string) {
  const contents = win.webContents
  const errors: string[] = []
  contents.on('console-message', event => {
    if (event.level === 'error') errors.push(event.message + ' at ' + event.sourceId + ':' + event.lineNumber)
  })
  contents.on('preload-error', (_, path, error) => errors.push(path + ' ' + error))
  contents.on('render-process-gone', (_, { reason }) => errors.push(reason))

  function verify() {
    if (errors.length) throw new Error(errors.join('\n'))
  }
  async function until(condition: string) {
    const deadline = Date.now() + 30_000
    while (!(await contents.executeJavaScript('Boolean(' + condition + ')'))) {
      verify()
      if (Date.now() > deadline) throw new Error('Renderer timed out: ' + condition)
      await delay(100)
    }
  }
  await win.loadURL(uri)
  await until('document.querySelector("[data-ready]") && window.modus && !window.require && !window.process')
  const [, , , tools] = await contents.executeJavaScript(
    'Promise.all([window.modus.app.info(), window.modus.settings.get(), window.modus.mcp.status(), window.modus.kit.tools()])',
  )
  if (tools.length !== 38) throw new Error(`Expected 38 MathAgent tools, found ${tools.length}`)
  if (directory) {
    if (!isAbsolute(directory)) throw new Error('MODUS_SCREENSHOTS must be absolute')
    await mkdir(directory, { recursive: true })
    for (const theme of ['light', 'dark']) {
      if (await contents.executeJavaScript('document.documentElement.dataset.theme') !== theme) {
        await contents.executeJavaScript('document.querySelector("[data-theme-toggle]").click()')
      }
      const themed = 'document.documentElement.dataset.theme === "' + theme + '"'
      await until(themed)
      for (const [page, marker] of Object.entries(pages)) {
        const name = page + '-' + theme + '.png'
        const selector = '[data-nav=' + page + ']'
        await contents.executeJavaScript('document.querySelector("' + selector + '").click()')
        const ready = `${themed} && document.querySelector("${selector}[aria-current=page]") &&
          document.querySelector("${marker}")?.checkVisibility({ opacityProperty: true, visibilityProperty: true }) &&
          !document.querySelector("[aria-busy=true]") &&
          !document.getAnimations().some(a => a.playState === "running" && a.effect?.getComputedTiming().endTime !== Infinity)`
        await until(ready)
        await waitForPaint(contents, name)
        verify()
        // Hidden Windows software rendering can return the previous surface on the first readback.
        contents.invalidate()
        await delay(100)
        await contents.capturePage()
        const image = await contents.capturePage()
        if (image.isEmpty()) throw new Error('Empty capture: ' + name)
        if (!await contents.executeJavaScript('Boolean(' + ready + ')')) throw new Error('Page changed during capture: ' + name)
        verify()
        await writeFile(join(directory, name), image.toPNG())
      }
    }
  }
  verify()
  if (process.type === 'browser') console.log('MODUS Electron smoke passed')
}
