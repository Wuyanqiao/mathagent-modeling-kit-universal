import { createContext, isValidElement, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkMath from 'remark-math'
import remarkGfm from 'remark-gfm'
import rehypeKatex from 'rehype-katex'
import { Check, Copy as CopyIcon, X } from 'lucide-react'
import type { ModusApi, AppInfo, AppSettings, Workspace, TranslationKey, McpToolResult, JsonObject, KitToolName } from '@modus/shared'

declare global {
  interface Window { modus: ModusApi }
}

export type UI = {
  t: (key: TranslationKey) => string
  l: (zh: string, en: string) => string
  info: AppInfo
  settings: AppSettings
  update: (patch: Partial<AppSettings>) => Promise<void>
  toast: (message: string) => void
  report: (error: unknown) => void
  workspace: Workspace | undefined
  workspaces: Workspace[]
  openWorkspace: (path?: string) => Promise<Workspace | undefined>
  studio: (recipe?: string) => void
  compose: (text: string, opened?: Workspace) => void
  home: () => void
  configure: (tab: string) => void
}

export const ModusContext = createContext<UI | null>(null)
export function useModus() {
  const ui = useContext(ModusContext)
  if (!ui) throw new Error('Missing Modus context')
  return ui
}

export function Modal({ title, onClose, children, wide }: {
  title: string; onClose: () => void; children: ReactNode; wide?: boolean
}) {
  const { t } = useModus()
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const previous = document.activeElement
    box.current?.focus()
    return () => { if (previous instanceof HTMLElement) previous.focus() }
  }, [])
  return <div className="modal-shade" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
    <div className={'modal' + (wide ? ' wide' : '')} ref={box} tabIndex={-1} role="dialog" aria-modal="true"
      aria-label={title} onKeyDown={e => {
        if (e.key === 'Escape') { e.stopPropagation(); onClose() }
        if (e.key !== 'Tab') return
        const nodes = e.currentTarget.querySelectorAll<HTMLElement>('button:enabled,input:enabled,select:enabled,textarea:enabled,summary')
        const first = nodes[0], last = nodes[nodes.length - 1]
        if (e.shiftKey && (document.activeElement === first || document.activeElement === box.current)) {
          e.preventDefault(); last?.focus()
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault(); first?.focus()
        }
      }}>
      <div className="modal-title row"><h2>{title}</h2><button className="icon" onClick={onClose} aria-label={t('common.close')}><X/></button></div>
      <div className="modal-content">{children}</div>
    </div>
  </div>
}

export function Copy({ text }: { text: string }) {
  const { t, report } = useModus()
  const [done, setDone] = useState(false)
  useEffect(() => {
    if (done) { const id = setTimeout(() => setDone(false), 1500); return () => clearTimeout(id) }
  }, [done])
  const label = t(done ? 'common.copied' : 'common.copy')
  return <button className="icon" type="button" title={label} aria-label={label}
    onClick={() => window.modus.app.copyText(text).then(() => setDone(true), report)}>
    {done ? <Check/> : <CopyIcon/>}
  </button>
}

export function Markdown({ text }: { text: string }) {
  return <div className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]}
    rehypePlugins={[[rehypeKatex, { strict: false, trust: false }]]}
    components={{
      pre: ({ children }) => {
        const code = isValidElement<{ children?: string }>(children) ? String(children.props.children ?? '') : ''
        return <CodeBlock text={code}/>
      },
      a: ({ href, children }) => <span title={href} className="link-text">{children}{href && <Copy text={href}/>}</span>,
      img: ({ alt }) => <span>{alt}</span>,
    }}>{text}</ReactMarkdown></div>
}

// Tokenize into React text nodes, keeping HTML in model output inert.
const tokens = /(#.*|\/\/.*|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|\b(?:import|from|export|return|try|catch|except|finally|def|class|function|const|let|as|if|else|elif|for|while|in|of|async|await|raise|with|lambda|True|False|None|true|false|null|\d+(?:\.\d+)?)\b)/g
export function CodeBlock({ text }: { text: string }) {
  return <div className="code-block"><Copy text={text}/><pre><code>
    {text.length > 64_000 ? text : text.split(tokens).map((s, i) => {
      if (i % 2 === 0) return s
      const color = /^[#/]/.test(s) ? 'var(--muted)' : /^["'\d]/.test(s) ? 'var(--success)' : 'var(--accent)'
      return <span style={{ color }} key={i}>{s}</span>
    })}
  </code></pre></div>
}

export function Result({ result }: { result: McpToolResult }) {
  const { t } = useModus()
  const data = result.structuredContent
  const fields = Object.entries(data ?? {}).filter(([, v]) => typeof v === 'number' || typeof v === 'boolean' ||
    typeof v === 'string' && v.length < 300 && v.trim()).slice(0, 12)
  const blocks = result.content.filter(block => block.type !== 'image')
  const output = blocks.map((part, i) => {
    const text = part.type === 'text' ? part.text : JSON.stringify(part.resource, null, 2)
    let formatted = text
    try { formatted = JSON.stringify(JSON.parse(text), null, 2) } catch { /* text block */ }
    return <pre key={i}>{formatted}</pre>
  })
  if (!blocks.length && data) output.push(<pre key="json">{JSON.stringify(data, null, 2)}</pre>)
  return <div className={'result stack' + (result.isError ? ' error' : '')}>
    {result.content.map((part, i) => part.type === 'image' &&
      <img alt={t('workspace.preview')} key={i} src={'data:' + part.mimeType + ';base64,' + part.data}/>)}
    {fields.length ? <>
      <dl className="result-fields">{fields.map(([k,v]) => <div key={k}>
        <dt>{k.replaceAll('_', ' ')}</dt><dd>{String(v)}</dd>
      </div>)}</dl>
      <details open={result.isError || fields.every(([k]) => k === 'ok')}>
        <summary>{t('common.details')} · JSON</summary>{output}
      </details>
    </> : output}
  </div>
}

export function callTool(workspaceId: string, name: KitToolName, args: JsonObject = {}) {
  return window.modus.kit.call({ name, arguments: args, runId: crypto.randomUUID(), workspaceId })
}

