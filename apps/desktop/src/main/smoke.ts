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

export async function smokeTest(win: BrowserWindow, uri: string, directory?: string, extra = process.env.MODUS_SCREENSHOTS_EXTRA === '1') {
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
    async function capture(name: string, ready: string) {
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
      await writeFile(join(directory!, name), image.toPNG())
    }
    const click = (selector: string) => contents.executeJavaScript('document.querySelector(' + JSON.stringify(selector) + ').click()')
    const changeTheme = async (theme: string) => {
      if (await contents.executeJavaScript('document.documentElement.dataset.theme') !== theme) {
        await click('[data-theme-toggle]')
      }
      const themed = 'document.documentElement.dataset.theme === "' + theme + '"'
      await until(themed)
      return themed
    }
    for (const theme of ['light', 'dark']) {
      const themed = await changeTheme(theme)
      for (const [page, marker] of Object.entries(pages)) {
        const name = page + '-' + theme + '.png'
        const selector = '[data-nav=' + page + ']'
        await click(selector)
        const ready = `${themed} && document.querySelector("${selector}[aria-current=page]") &&
          document.querySelector("${marker}")?.checkVisibility({ opacityProperty: true, visibilityProperty: true }) &&
          !document.querySelector("[aria-busy=true]") &&
          !document.getAnimations().some(a => a.playState === "running" && a.effect?.getComputedTiming().endTime !== Infinity)`
        await capture(name, ready)
      }
    }
    if (extra) {
      // Synthetic offline fixture, isolated in the disposable smoke profile.
      await contents.executeJavaScript(`window.modus.providers.save({
        id: 'smoke-provider', provider: 'openai-compatible', name: 'DeepSeek', enabled: true,
        baseUrl: 'https://example.invalid/v1', models: ['DeepSeek-V4.1-Flash-1214'],
        modelProfiles: [{ id: 'DeepSeek-V4.1-Flash-1214', displayName: 'DeepSeek V4.1 Flash',
          contextWindow: 524288, maxOutputTokens: 65536, inputTypes: ['text', 'image'],
          reasoning: { enabled: true, defaultLevel: 'medium',
            tiers: ['low', 'medium', 'high'].map(level => ({level, apiValue: level})) } }]
      }, { action: 'set', value: 'demo-placeholder-only' })`)
      for (const theme of ['light', 'dark']) {
        const themed = await changeTheme(theme)
        const shot = (page: string, selector: string) => capture(page + '-' + theme + '.png',
          themed + ' && document.querySelector(' + JSON.stringify(selector) + ')?.checkVisibility()')
        await click('[data-nav=workbench]')
        await until('document.querySelector(".home .quick")?.checkVisibility()')
        await click('.home .quick')
        await until('document.querySelector("[data-preset=cumcm]")')
        await contents.executeJavaScript(`{
          const input = document.querySelector('.quick-start input[aria-label="赛题名称"]')
          Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, '城市能源调度优化')
          input.dispatchEvent(new Event('input', { bubbles: true }))
        }`)
        await shot('wizard-quick', '[data-wizard-next]:enabled')
        await click('[data-wizard-next]')
        await shot('wizard-style', '[data-wizard-advanced]')
        await click('[data-wizard-advanced]')
        await until('document.querySelectorAll("[data-wizard-groups] button").length === 8')
        await contents.executeJavaScript('document.querySelector("[data-wizard-groups] button:nth-child(5)").click()')
        await until('document.querySelector("[data-wizard-groups] button:nth-child(5)[aria-pressed=true]")')
        await contents.executeJavaScript('document.querySelector("[data-wizard-advanced]").scrollIntoView()')
        await shot('wizard-advanced', '[data-wizard-groups]')
        await click('.modal-title button')
        await click('[data-nav=settings]')
        await until('document.querySelector(".provider-card .model-expand")')
        await click('.provider-card .model-expand')
        await contents.executeJavaScript('document.querySelector(".provider-card").scrollIntoView()')
        await shot('model-editor', '.provider-card input[name=contextWindow]')
      }
    }
  }
  verify()
  if (process.type === 'browser') console.log('MODUS Electron smoke passed')
}
