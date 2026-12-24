// @vitest-environment jsdom
import { writeFile } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { createContext, runInContext } from 'node:vm'
import type { BrowserWindow } from 'electron'
import { beforeEach, expect, it, vi } from 'vitest'
import { smokeTest } from '../main/smoke'

vi.mock('node:fs/promises', () => {
  const fs = { mkdir: vi.fn(), writeFile: vi.fn() }
  return { default: fs, ...fs }
})
beforeEach(() => { vi.clearAllMocks() })

const directory = resolve('screenshots')
const pages = {
  workbench: '<div class="workbench"><div class="home-body"></div></div>',
  research: '<div class="page research"></div>',
  gallery: '<div class="fig-shelf"><div class="fig-tile"></div></div>',
  plugins: '<div class="mg-tiles"><div class="agent-codex"></div></div>',
  runs: '<div class="run-kpis"></div>',
  settings: '<div class="settings-layout"><div class="mg-list"></div></div>',
}

function hiddenWindow(toolCount = 38) {
  const doc = document.implementation.createHTMLDocument()
  const root = doc.documentElement
  root.dataset.theme = 'dark'
  doc.body.innerHTML = '<img data-ready><button data-theme-toggle></button><main></main>'
  doc.querySelector('button')!.onclick = () => {
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark'
  }
  Object.defineProperty(doc, 'fonts', { value: { ready: Promise.resolve() } })
  doc.getAnimations = () => []
  let frames = 0
  doc.images[0]!.decode = async () => { frames = 0 }
  const main = doc.querySelector('main')!
  for (const [page, html] of Object.entries(pages)) {
    const button = doc.createElement('button')
    button.dataset.nav = page
    button.onclick = () => {
      doc.querySelector('[aria-current]')?.removeAttribute('aria-current')
      button.setAttribute('aria-current', 'page')
      main.innerHTML = html
      for (const element of main.querySelectorAll('*')) element.checkVisibility = () => true
      frames = -1
    }
    doc.body.append(button)
  }
  const save = vi.fn()
  const modus = {
    app: { info: vi.fn() }, settings: { get: vi.fn() }, mcp: { status: vi.fn() },
    providers: { save },
    kit: { tools: async () => Array.from({ length: toolCount }) },
  }
  const renderer = createContext({
    document: doc, window: { modus }, HTMLInputElement, Event,
    requestAnimationFrame: (callback: FrameRequestCallback) => queueMicrotask(() => callback(++frames)),
  })
  let pending = ''
  let surface = 'splash'
  const invalidate = vi.fn(() => {
    expect(frames).toBeGreaterThanOrEqual(2)
    pending = doc.querySelector('[aria-current]')!.getAttribute('data-nav') + '-' + root.dataset.theme
  })
  const capturePage = vi.fn(async () => {
    // The first readback after each switch still contains the previous page.
    const captured = surface
    surface = pending
    return { isEmpty: () => !captured, toPNG: () => Buffer.from(captured) }
  })
  const webContents = { on: vi.fn(), executeJavaScript: (script: string) => runInContext(script, renderer), invalidate, capturePage }
  const win = { loadURL: vi.fn(), webContents } as unknown as BrowserWindow
  return { win, root, capturePage, invalidate, save }
}

it('saves the painted page and theme under every filename despite one stale readback', async () => {
  const { win, capturePage, invalidate } = hiddenWindow()
  await smokeTest(win, 'modus://app/index.html', directory)
  expect(invalidate).toHaveBeenCalledTimes(12)
  expect(capturePage).toHaveBeenCalledTimes(24)
  expect(writeFile).toHaveBeenCalledTimes(12)
  for (const theme of ['light', 'dark']) {
    for (const page of Object.keys(pages)) {
      const name = page + '-' + theme
      expect(writeFile).toHaveBeenCalledWith(join(directory, name + '.png'), Buffer.from(name))
    }
  }
})

it.each(['theme', 'page', 'content'])('rejects a %s change during readback before writing a screenshot', async change => {
  const { win, root, capturePage } = hiddenWindow()
  capturePage.mockImplementationOnce(async () => {
    if (change === 'theme') root.dataset.theme = 'dark'
    if (change === 'page') root.querySelector('[aria-current]')!.removeAttribute('aria-current')
    if (change === 'content') root.querySelector('.home-body')!.checkVisibility = () => false
    return { isEmpty: () => false, toPNG: () => Buffer.from('old') }
  })
  await expect(smokeTest(win, 'modus://app/index.html', directory)).rejects.toThrow('Page changed during capture: workbench-light.png')
  expect(writeFile).not.toHaveBeenCalled()
})

it('rejects an incomplete kit even when the renderer is ready', async () => {
  const { win } = hiddenWindow(37)
  await expect(smokeTest(win, 'modus://app/index.html')).rejects.toThrow('Expected 38 MathAgent tools, found 37')
})

it('leaves the compositor alone when screenshots are disabled', async () => {
  const { win, invalidate, capturePage } = hiddenWindow()
  await smokeTest(win, 'modus://app/index.html')
  expect(invalidate).not.toHaveBeenCalled()
  expect(capturePage).not.toHaveBeenCalled()
})

it('captures both quick-start pages, the advanced groups and a model editor after the standard pages', async () => {
  const { win, root, save, invalidate } = hiddenWindow()
  const doc = root.ownerDocument
  const main = doc.querySelector('main')!
  function show(html: string) {
    main.insertAdjacentHTML('beforeend', html)
    for (const el of main.querySelectorAll('*')) {
      el.checkVisibility = () => true
      el.scrollIntoView = vi.fn()
    }
  }
  doc.addEventListener('click', e => {
    const target = e.target as HTMLElement
    if (target.matches('[data-nav=workbench]')) show('<div class="home"><button class="quick"></button></div>')
    if (target.matches('.quick')) show('<div class="quick-start"><button data-preset="cumcm"></button><input aria-label="赛题名称"><button data-wizard-next></button></div>')
    if (target.matches('[data-wizard-next]')) show('<button data-wizard-advanced></button>')
    if (target.matches('[data-wizard-advanced]')) {
      show('<nav data-wizard-groups>' + '<button></button>'.repeat(8) + '</nav><div class="modal-title"><button></button></div>')
    }
    if (target.matches('[data-wizard-groups] button')) target.setAttribute('aria-pressed', 'true')
    if (target.matches('[data-nav=settings]')) show('<div class="provider-card"><button class="model-expand"></button></div>')
    if (target.matches('.model-expand')) show('<div class="provider-card"><input name="contextWindow"></div>')
  })
  await smokeTest(win, 'modus://app/index.html', directory, true)
  expect(save).toHaveBeenCalledOnce()
  expect(invalidate).toHaveBeenCalledTimes(20)
  for (const theme of ['light', 'dark']) {
    for (const page of ['wizard-quick', 'wizard-style', 'wizard-advanced', 'model-editor']) {
      expect(writeFile).toHaveBeenCalledWith(join(directory, page + '-' + theme + '.png'), expect.any(Buffer))
    }
  }
}, 15_000)
