import { fetch, ProxyAgent } from 'undici'

export interface UpdateNetwork {
  mirrorUrl?: string
  proxyUrl?: string
  timeoutMs?: number
}

export class UpdateHttpError extends Error {}

function mirrorPrefix(value?: string) {
  if (!value?.trim()) return ''
  const url = new URL(value.trim())
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
  if ((url.protocol !== 'https:' && !(local && url.protocol === 'http:')) ||
      url.search || url.hash || url.username || url.password) {
    throw new Error('Invalid GitHub mirror. Use an HTTPS URL prefix')
  }
  return url.href.replace(/\/+$/, '') + '/'
}

/** One scoped HTTP dispatcher per operation. Never change the app-wide fetch proxy. */
export class ReleaseClient {
  private readonly proxy?: ProxyAgent
  private readonly mirror: string

  constructor(private readonly options: UpdateNetwork, private readonly signal: AbortSignal) {
    this.mirror = mirrorPrefix(options.mirrorUrl)
    if (options.proxyUrl?.trim()) {
      const url = new URL(options.proxyUrl.trim())
      if (!['http:', 'https:'].includes(url.protocol)) throw new Error('Updates require an HTTP(S) proxy')
      this.proxy = new ProxyAgent(url.href)
    }
  }

  async close() {
    await this.proxy?.destroy()
  }

  private allowed(url: URL) {
    if (url.username || url.password) return false
    if (this.mirror && new URL(this.mirror).origin === url.origin) return true
    return url.protocol === 'https:' && (
      ['github.com', 'api.github.com'].includes(url.hostname) || url.hostname.endsWith('.githubusercontent.com')
    )
  }

  async *bytes(source: string, limit: number) {
    let url = new URL(this.mirror + source)
    const controller = new AbortController()
    const signal = AbortSignal.any([this.signal, controller.signal])
    const timer = setTimeout(() => controller.abort(), this.options.timeoutMs ?? 30_000)
    timer.unref()
    try {
      for (let redirects = 0; redirects <= 5; redirects++) {
        signal.throwIfAborted()
        if (!this.allowed(url)) throw new Error('Unsafe update redirect')
        const response = await fetch(url, {
          signal, redirect: 'manual',
          headers: { 'User-Agent': 'Modus-Updater', 'Accept-Encoding': 'identity' },
          ...(this.proxy && { dispatcher: this.proxy }),
        }).catch(() => { throw new UpdateHttpError('Unable to reach GitHub Releases') })
        if ([301, 302, 303, 307, 308].includes(response.status)) {
          const location = response.headers.get('location')
          await response.body?.cancel()
          if (!location) throw new Error('Update redirect is missing its location')
          url = new URL(location, url)
          continue
        }
        if (response.status !== 200 || !response.body) {
          throw new UpdateHttpError(`GitHub Releases HTTP ${response.status}`)
        }
        const reader = response.body.getReader()
        let size = 0
        while (true) {
          timer.refresh()
          const { value, done } = await reader.read()
          signal.throwIfAborted()
          if (done) return
          size += value.length
          if (size > limit) throw new Error('Release file exceeds expected size')
          yield value
        }
      }
      throw new Error('Too many GitHub redirects')
    } catch (error) {
      this.signal.throwIfAborted()
      if (controller.signal.aborted) throw new UpdateHttpError('GitHub Releases timed out')
      throw error
    } finally {
      clearTimeout(timer)
      controller.abort()
    }
  }

  async metadata(url: string) {
    const chunks: Uint8Array[] = []
    for await (const bytes of this.bytes(url, 8 * 1024 * 1024)) chunks.push(bytes)
    return Buffer.concat(chunks).toString('utf8').replace(/^\uFEFF/, '')
  }

  async json(url: string): Promise<unknown> {
    const raw = await this.metadata(url)
    try { return JSON.parse(raw) } catch { throw new Error('Invalid JSON release metadata') }
  }
}
