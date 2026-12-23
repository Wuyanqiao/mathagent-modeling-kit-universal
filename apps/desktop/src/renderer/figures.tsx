import { useEffect, useEffectEvent, useState } from 'react'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import type { JsonObject, KitToolName, Workspace } from '@modus/shared'
import { useModus } from './ui'

/** Kit MCP responses contain JSON text followed by optional inline images. */
export async function queryKit<T>(name: KitToolName, args: JsonObject, workspace?: Workspace) {
  const result = await window.modus.kit.call({
    runId: crypto.randomUUID(), name, arguments: args, ...(workspace && { workspaceId: workspace.id }),
  })
  const text = result.content.find(block => block.type === 'text')?.text ?? ''
  let data = result.structuredContent
  if (!data) {
    try { data = JSON.parse(text) as JsonObject }
    catch { throw new Error(text || name) }
  }
  if (result.isError || data.ok === false) throw new Error(String(data.error || data.stderr || data.message || text || name))
  const images = result.content.flatMap(block => block.type === 'image' ? ['data:' + block.mimeType + ';base64,' + block.data] : [])
  return { data: data as T, images, result }
}

/** Keep the latest query only. The shared worker runs requests sequentially. */
export function useQuery<T>(key: string, get: () => Promise<T>, delay = 0) {
  const [state, setState] = useState<{ key: string; value?: T; error?: string }>()
  const [attempt, setAttempt] = useState(0)
  const read = useEffectEvent(get)
  const { t } = useModus()
  useEffect(() => {
    let active = true
    const timer = setTimeout(() => {
      void read().then(value => { if (active) setState({ key, value }) })
        .catch(error => { if (active) setState({ key, error: String(error) }) })
    }, delay)
    return () => { clearTimeout(timer); active = false }
  }, [key, attempt, delay])
  const current = state?.key === key ? state : undefined
  const status = current?.error
    ? <div role="alert" className="row error">{current.error}<button onClick={() => { setState(undefined); setAttempt(attempt + 1) }}>{t('common.retry')}</button></div>
    : current ? null : <div role="status" className="muted">{t('common.loading')}</div>
  return { value: current?.value, status }
}

export function useAction() {
  const { report } = useModus()
  const [busy, setBusy] = useState(false)
  async function run(action: () => Promise<void>) {
    if (busy) return
    setBusy(true)
    try { await action() } catch (error) { report(error) } finally { setBusy(false) }
  }
  return { busy, run }
}

export interface Item { id: string; name: string }
export interface Recipe extends Item {
  fit: string; group: string; category: string; category_name: string; en: string
  when: string; needs: string; caution: string
}
export interface Palette extends Item { colors: string[]; category: string }
export interface GalleryPage<T> {
  items: T[]; total: number; next_offset?: number | null; categories?: Item[]; image_ids?: string[]
}

export function browse<T extends Item>(section: string, args: JsonObject = {}) {
  return queryKit<GalleryPage<T>>('browse_figure_gallery', { section, limit: 100, ...args })
}

export function useCatalogue<T extends Item = Item>(section: string) {
  return useQuery(section, async () => {
    const rows: T[] = []
    let offset = 0
    while (true) {
      const { data } = await browse<T>(section, { offset })
      rows.push(...data.items)
      if (!data.next_offset || data.next_offset <= offset) return rows
      offset = data.next_offset
    }
  })
}

const pageSize = 12

/** Images are limited to four per request, and missing ones must not shift later captions. */
export function useShelf<T extends Item>(section: string, filters: JsonObject) {
  const [offset, setOffset] = useState(0)
  const key = JSON.stringify([section, filters])
  const [last, setLast] = useState(key)
  if (last !== key) { setLast(key); setOffset(0) }
  const { value, status } = useQuery(key + offset, async () => {
    const batch = (start: number) => browse<T>(section, {
      ...filters, offset: start, limit: section === 'cns' ? pageSize : 4, include_images: section !== 'cns',
    })
    const pages = [await batch(offset)]
    const { total, categories } = pages[0]!.data
    const next = pages[0]!.data.next_offset
    if (next != null && next < offset + pageSize) {
      const offsets = [next, next + 4].filter(n => n < total)
      pages.push(...await Promise.all(offsets.map(batch)))
    }
    const thumbs = new Map<string, string>()
    for (const { data, images } of pages) {
      data.image_ids?.forEach((id, index) => { if (images[index]) thumbs.set(id, images[index]) })
    }
    return { items: pages.flatMap(page => page.data.items), total, categories, thumbs }
  }, filters.query ? 240 : 0)
  const { t, l } = useModus()
  const total = value?.total ?? 0
  const pager = status || (total ? <div className="row fig-pages">
    <span className="muted">{offset + 1}–{Math.min(total, offset + pageSize)} / {total.toLocaleString()}</span>
    <button aria-label={l('上一页', 'Previous page')} disabled={!offset} onClick={() => setOffset(offset - pageSize)}><ChevronLeft size={15}/></button>
    <button aria-label={l('下一页', 'Next page')} disabled={offset + pageSize >= total} onClick={() => setOffset(offset + pageSize)}><ChevronRight size={15}/></button>
  </div> : <div className="muted">{t('common.noResults')}</div>)
  return { pager, items: value?.items ?? [], thumbs: value?.thumbs, categories: value?.categories }
}

type FilterProps = { value: string; change: (v: string) => void; label: string }
export function SearchBox({ value, change, label }: FilterProps) {
  return <div className="fig-search"><Search size={16}/><input type="search" aria-label={label} value={value} placeholder={label} onChange={e => change(e.target.value)}/></div>
}
export function Filter({ value, change, label, options }: FilterProps & { options: Item[] }) {
  return <select value={value} aria-label={label} onChange={e => change(e.target.value)}>
    <option value="">{label}</option>
    {value && !options.some(x => x.id === value) && <option value={value}>{value}</option>}
    {options.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
  </select>
}

export async function saveText(workspace: Workspace, relativePath: string, text: string) {
  await window.modus.workspace.writeText({ workspaceId: workspace.id, relativePath }, text, 'create')
}
export async function importFile(workspace: Workspace, file: File) {
  const { attachments } = window.modus
  const attachment = await attachments.add({ name: file.name, mimeType: file.type, bytes: new Uint8Array(await file.arrayBuffer()) })
  try { return (await attachments.import(workspace.id, attachment.id)).relativePath }
  finally { await attachments.remove(attachment.id) }
}
