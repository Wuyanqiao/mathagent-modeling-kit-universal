import { useState } from 'react'
import { Box, Download, Plus, Trash2 } from 'lucide-react'
import type { McpToolResult } from '@modus/shared'
import { Copy, Modal, Result, useModus } from './ui'
import { Filter, importFile, queryKit, saveText, SearchBox, useAction, useCatalogue, useQuery, useShelf, type Item } from './figures'

export interface Template extends Item { engines: string[]; use: string; category: string }
interface TemplateData { html_source: string; drawio_source?: string }
type Point = [number, number]
type Mark = { text: string; pos: Point; box: boolean } | { from: Point; to: Point; style: string; label: string }

function Mechanism({ close }: { close: () => void }) {
  const { t, l, workspace, openWorkspace } = useModus()
  const { run, busy } = useAction()
  const [image, setImage] = useState('')
  const [step, setStep] = useState(10)
  const [grid, setGrid] = useState('')
  const [mode, setMode] = useState('text')
  const [label, setLabel] = useState('')
  const [start, setStart] = useState<Point>()
  const [marks, setMarks] = useState<Mark[]>([])
  const [result, setResult] = useState<McpToolResult>()
  const [pptx, setPptx] = useState(true)
  const [pdf, setPdf] = useState(true)
  function reset() { setGrid(''); setMarks([]); setStart(undefined); setResult(undefined) }
  async function prepare(file?: File) {
    const ws = workspace ?? await openWorkspace()
    if (!ws) return
    const path = file ? await importFile(ws,file) : image.trim()
    setImage(path)
    setGrid('')
    const response = await queryKit('prepare_3d_grid_overlay', { image_path: path, step }, ws)
    setGrid(response.images[0] || '')
  }
  function mark(point: Point) {
    if (mode === 'text') {
      if (!label.trim()) return
      setMarks([...marks, { text: label, pos: point, box: true }])
    } else if (!start) { setStart(point); return }
    else setMarks([...marks, { from:start, to:point, style:mode, label }])
    setStart(undefined)
    setResult(undefined)
    setLabel('')
  }
  async function build() {
    if (!workspace) return
    const output_html = 'figures/fig_mechanism_' + crypto.randomUUID().slice(0,8) + '.html'
    const spec = {
      base_image: image, labels: marks.filter(m => 'text' in m), arrows: marks.filter(m => 'from' in m),
    }
    const response = await queryKit('build_3d_mechanism_overlay', {
      spec, output_html, export_pdf: pdf, export_pptx: pptx,
    }, workspace)
    setResult(response.result)
  }
  return <Modal title={t('gallery.mechanism')} wide onClose={close}>
    <div className="stack">
      <label>{l('导入无字底图', 'Import an unlabeled base image')}<input disabled={busy} type="file" accept="image/png,image/jpeg,image/webp"
        onChange={e => { const file = e.target.files?.[0]; if (file) { reset(); void run(() => prepare(file)) } }}/></label>
      <div className="row">
        <input className="fig-grow" value={image} placeholder={l('或输入工作区图片路径','Or enter workspace image path')} onChange={e => { reset(); setImage(e.target.value) }}/>
        <label>{l('网格间隔','Grid spacing')}<select value={step} onChange={e => { setStep(+e.target.value); setGrid('') }}>
          {[5,10,15,20,25].map(v => <option key={v} value={v}>{v}%</option>)}</select></label>
        <button disabled={busy || !image} onClick={() => run(() => prepare())}>{l('叠加标尺', 'Overlay grid')}</button>
      </div>
      {grid && <>
        <div className="row">
          <select aria-label={l('标注类型', 'Annotation')} value={mode} onChange={e => { setMode(e.target.value); setStart(undefined) }}>
            {['text','solid','dashed','dotted','double','curved'].map((v,i) =>
              <option key={v} value={v}>{l(['文字框','实线箭头','虚线箭头','点线箭头','双线箭头','曲线箭头'][i]!,v)}</option>)}
          </select>
          <input className="fig-grow" aria-label={l('标注文字','Label')} value={label} onChange={e => setLabel(e.target.value)}
            placeholder={mode === 'text' ? l('输入标注文字，再点击网格', 'Enter text, then click the grid') : l('可选文字，依次点击起点和终点','Optional text. Click start and end points')}/>
          {start && <button onClick={() => setStart(undefined)}>{start.join(', ')} ×</button>}
        </div>
        <div className="fig-grid-image" onClick={e => {
          const rect = e.currentTarget.getBoundingClientRect()
          mark([Math.round(1000*(e.clientX-rect.left)/rect.width)/10, Math.round(1000*(e.clientY-rect.top)/rect.height)/10])
        }}>
          <img alt={image} src={grid}/>
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
            {marks.map((m,i) => 'from' in m && <line key={i} x1={m.from[0]} y1={m.from[1]} x2={m.to[0]} y2={m.to[1]} stroke="currentColor" strokeWidth=".4"/>)}
          </svg>
          {marks.map((m,i) => { const [x,y] = 'pos' in m ? m.pos : m.to
            return <span key={i} style={{ left:x+'%', top:y+'%' }}>{i+1} · {'text' in m ? m.text : m.label || '➜'}</span> })}
        </div>
        {marks.map((m,i) => <div key={i} className="row">
          <button className="icon" aria-label={t('common.remove')} onClick={() => { setMarks(marks.filter((_,j) => j !== i)); setResult(undefined) }}><Trash2 size={15}/></button>
          {i+1} · {'text' in m ? m.text + ' (' + m.pos + ')' : m.label + ' · ' + m.style + ' (' + m.from + ') → (' + m.to + ')'}
        </div>)}
        <div className="row">
          <label><input type="checkbox" checked={pdf} onChange={e => setPdf(e.target.checked)}/>PDF</label>
          <label><input type="checkbox" checked={pptx} onChange={e => setPptx(e.target.checked)}/>PPTX</label>
          <button className="primary" disabled={busy || !marks.length} onClick={() => run(build)}>{l('合成矢量标注并导出', 'Build and export vector overlay')}</button>
        </div>
      </>}
      {busy && t('common.loading')}
      {result && <Result result={result}/>}
    </div>
  </Modal>
}

export function TemplateDetail({ item, initial, palettes, close }: {
  item: Template; initial: string; palettes: Item[]; close: () => void
}) {
  const { t, l, workspace, openWorkspace, toast } = useModus()
  const [palette, setPalette] = useState(initial)
  const [zoom, setZoom] = useState(80)
  const [source, setSource] = useState('html')
  const { run, busy } = useAction()
  const { value, status } = useQuery(item.id + palette, () => queryKit<TemplateData>('get_figure_template', {
    template_id:item.id, palette, include_source:true, include_preview_image:false,
  }))
  const html = value?.data.html_source
  const drawio = value?.data.drawio_source
  const code = source === 'drawio' ? drawio : html
  async function save(pptx: boolean) {
    const text = pptx ? html : code
    if (!text) return
    const ws = workspace ?? await openWorkspace()
    if (!ws) return
    const path = 'figures/fig_' + item.id + '_' + palette + '_' + crypto.randomUUID().slice(0,8) + (pptx ? '.html' : '.' + source)
    await saveText(ws,path,text)
    if (pptx) await queryKit('export_figure_pptx', { html_file:path }, ws)
    const output = pptx ? path.replace(/\.html$/, '.pptx') : path
    toast(output)
    await window.modus.workspace.reveal(ws.id,output)
  }
  return <Modal wide title={item.name} onClose={close}>
    <div className="stack">
      <div className="row">
        <select value={palette} aria-label={t('gallery.palettes')} onChange={e => setPalette(e.target.value)}>
          {palettes.map(p => <option key={p.id} value={p.id}>{l(p.name,p.id)}</option>)}
        </select>
        <input aria-label={l('缩放','Zoom')} type="range" min={25} max={160} step={5} value={zoom} onChange={e => setZoom(+e.target.value)}/>{zoom}%
        <button className="primary" disabled={busy || !html} onClick={() => run(() => save(true))}><Download size={15}/>{busy ? t('common.loading') : l('导出可编辑 PPTX','Export editable PPTX')}</button>
      </div>
      {status || html && <iframe title={item.name} className="fig-frame" sandbox="" srcDoc={html.replace('</head>', '<style>html{zoom:' + zoom + '%}</style></head>')}/>}
      {item.use}
      <div className="row">
        <select aria-label={l('模板源码','Template source')} value={source} onChange={e => setSource(e.target.value)}>
          <option value="html">HTML</option>{drawio && <option value="drawio">DrawIO</option>}
        </select>
        <Copy text={code || ''}/>
        <button disabled={busy || !code} onClick={() => run(() => save(false))}>{t('common.save')}</button>
      </div>
      <details><summary>{l('查看源码','View source')}</summary><pre>{code}</pre></details>
    </div>
  </Modal>
}

export function Templates() {
  const { t, l } = useModus()
  const palettes = useCatalogue('diagram_palettes')
  const [engine, setEngine] = useState('')
  const [category, setCategory] = useState('')
  const [palette, setPalette] = useState('ink')
  const [query, search] = useState('')
  const [selected, select] = useState<Template>()
  const [mechanism, show] = useState(false)
  const { pager, items, thumbs, categories } = useShelf<Template>('templates', {
    query: query.trim(), category, palette, ...(engine && { engine }),
  })
  return <div className="stack">
    <div className="row fig-controls">
      <SearchBox label={l('按名称、关键词或赛制搜索','Search by name, keyword or contest')} value={query} change={search}/>
      <Filter label={l('全部分类','Categories')} value={category} change={setCategory} options={categories?.map(c => ({ ...c, name:l(c.name,c.id) })) ?? []}/>
      <Filter label={l('全部格式','Formats')} value={engine} change={setEngine}
        options={[{ id:'html', name:'HTML' }, { id:'drawio', name:'DrawIO' }, { id:'image', name:l('插画','Illustrations') }]}/>
      <select value={palette} aria-label={t('gallery.palettes')} onChange={e => setPalette(e.target.value)}>
        {palettes.value?.map(p => <option key={p.id} value={p.id}>{l(p.name,p.id)}</option>)}
      </select>
      <button onClick={() => show(true)}><Box size={15}/>{t('gallery.mechanism')}</button>{pager}
    </div>
    {palettes.status}
    <div className="fig-shelf">{items.map(item => <article className="card fig-tile" key={item.id}>
      <button className="fig-thumb" onClick={() => select(item)} aria-label={item.name}>
        {thumbs?.get(item.id) ? <img alt="" src={thumbs.get(item.id)}/> : <Box/>}
      </button>
      <div className="fig-content">
        <h3>{l(item.name,item.id.replaceAll('-',' '))}</h3><span className="muted">{item.engines.join(' · ')}</span>
        <p className="fig-summary" title={item.use}>{item.use}</p>
        <button onClick={() => select(item)}>{l('实时预览与导出', 'Live preview & export')}</button>
      </div>
    </article>)}</div>
    {selected && <TemplateDetail item={selected} initial={palette} palettes={palettes.value ?? []} close={() => select(undefined)}/>}
    {mechanism && <Mechanism close={() => show(false)}/>}
  </div>
}

interface Reference extends Item {
  category: string; year: string; journal?: string; source?: string; doi?: string; caption?: string
  license?: string; cc_by?: boolean; pattern?: string; layout?: string
}
type Candidate = { index: string; ref_id: string; summary: string }
type Contact = { candidates: Candidate[]; fallback_note?: string }
type Papers = { items: { id:string; title:string; layout_notes:string; caption_playbook:string; panel_count:number; license:string; cc_by_safe:boolean }[] }

export function References() {
  const { t, l, workspace, openWorkspace, compose, toast } = useModus()
  const { run, busy } = useAction()
  const [section, switchTo] = useState('ai')
  const [query, search] = useState('')
  const [category, setCategory] = useState('')
  const [collection, setCollection] = useState<Item[]>([])
  const [target, setTarget] = useState('fig_overview')
  const [contact, setContact] = useState<{ data: Contact; images: string[] }>()
  const [papers, setPapers] = useState<Papers>()
  const [zoom, show] = useState<Reference>()
  const { items, pager, thumbs } = useShelf<Reference>(section, { query:query.trim(), category })
  const ai = section === 'ai'
  function collect({ id, name }: Item) {
    const added = collection.some(v => v.id === id)
    return <button onClick={() => setCollection(added ? collection.filter(v => v.id !== id) : [...collection, { id,name }])}>
      {added ? t('common.remove') : <><Plus size={14}/>{l('收集','Collect')}</>}
    </button>
  }
  async function pick() {
    const ws = workspace ?? await openWorkspace()
    if (ws) setContact(await queryKit<Contact>('pick_reference_figures', {
      figure_name:target, query:query.trim(), domain:'ai', license_policy:'cc-by',
    }, ws))
  }
  async function save() {
    const ws = workspace ?? await openWorkspace()
    if (!ws) return
    const remaining = [...collection]
    for (const item of collection) {
      await queryKit('use_reference_figure', { figure_name:target, ref_id:item.id, license_policy:'cc-by' }, ws)
      remaining.shift()
      setCollection([...remaining])
    }
    toast(t('common.success') + ' · _mcm_ai/refs/')
  }
  async function playbooks() {
    const result = await queryKit<Papers>('search_cns_references', { query:query.trim(), discipline:category, include_contact_sheet:false })
    setPapers(result.data)
  }
  return <div className="stack">
    <div className="row">
      {['ai','cns'].map(id => <button className={section === id ? 'primary' : ''} key={id} onClick={() => { switchTo(id); setCategory(''); search('') }}>
        {id === 'ai' ? l('AI 顶会图例','AI conferences') : l('CNS 索引','CNS index')}</button>)}
      <SearchBox label={l('标题、领域、图注或编号','Title, field, caption or ID')} value={query} change={search}/>
      {!ai && <Filter label={l('学科','Discipline')} value={category} change={setCategory}
        options={['bio-med','phys-eng','energy-env','mat-chem','ai-comp','inter-soc'].map(id => ({ id,name:id }))}/>}
      {pager}
    </div>
    <div className="row">
      <input aria-label={l('目标图名','Target figure')} value={target} onChange={e => setTarget(e.target.value)}/>
      {ai ? <button disabled={busy || !/^fig_[\w-]+$/.test(target)} onClick={() => run(pick)}>{l('抽取 6 张参考图','Pick 6 references')}</button> :
        <button disabled={busy} onClick={() => run(playbooks)}>{l('检索构图指南','Search layout notes')}</button>}
      {busy && t('common.loading')}
    </div>
    {!!collection.length && <div className="stack card">
      <div className="row"><strong>{l('已收集','Collected')} · {collection.length}</strong>
        {collection.map(item => <button key={item.id} title={item.name} disabled={busy} onClick={() => setCollection(collection.filter(v => v.id !== item.id))}>{item.id} ×</button>)}
      </div>
      <div className="row">
        <button disabled={busy} onClick={() => compose(l('请参考以下论文构图并注明来源','Use the following layouts as references and credit the original sources') + ' · ' + target + '\n' + collection.map(item => item.id + ' · ' + item.name).join('\n'))}>{t('gallery.send')}</button>
        <button disabled={busy || !/^fig_[\w-]+$/.test(target)} onClick={() => run(save)}>{l('应用至工作区','Apply to workspace')}</button>
        <span className="muted">{l('仅使用 CC-BY 许可。应用 CNS 图像时可能联网获取原图。','CC-BY only. Applying a CNS reference may retrieve its image online.')}</span>
      </div>
    </div>}
    <div className="fig-shelf">{items.map(item => <article className="card fig-tile" key={item.id}>
      {ai && <button className="fig-thumb" onClick={() => show(item)} aria-label={item.name}><img src={thumbs?.get(item.id)} alt=""/></button>}
      <div className="fig-content">
        <div className="row"><span className="badge">{item.journal || item.category} · {item.year}</span>{item.license}</div>
        <h3>{item.name}</h3>
        <span className="muted">{item.layout || item.pattern || item.id}</span>
        {item.caption && <p className="fig-summary" title={item.caption}>{item.caption}</p>}
        <div className="row">{(ai || item.cc_by) && collect(item)}<button onClick={() => show(item)}>{t('common.details')}</button></div>
      </div>
    </article>)}</div>
    {zoom && <Modal title={zoom.name} onClose={() => show(undefined)} wide>
      <div className="stack">
        {thumbs?.get(zoom.id) && <img src={thumbs.get(zoom.id)} className="fig-preview" alt={zoom.name}/>}
        <p>{zoom.caption}</p><span>{zoom.id} · {zoom.license || 'CC-BY'}</span>
        <div className="row"><span className="fig-grow">{zoom.doi || zoom.source}</span><Copy text={zoom.doi || zoom.source || zoom.id}/></div>
        {(ai || zoom.cc_by) && collect(zoom)}
      </div>
    </Modal>}
    {contact && <Modal title={t('gallery.references')} onClose={() => setContact(undefined)} wide>
      <div className="stack">
        {contact.images[0] && <img className="fig-preview" alt={target} src={contact.images[0]}/>}
        {contact.data.fallback_note}
        {contact.data.candidates.map(item => <div className="row" key={item.ref_id}>
          {collect({ id:item.ref_id,name:item.summary })}<span className="fig-grow">{item.index} · {item.summary}</span>
        </div>)}
      </div>
    </Modal>}
    {papers && <Modal title={l('CNS 构图指南','CNS layout notes')} onClose={() => setPapers(undefined)} wide>
      <div className="stack">
        {!papers.items.length && t('common.noResults')}
        {papers.items.map(p => <article className="card stack" key={p.id}><h3>{p.title}</h3>
          <span>{p.license} · {p.panel_count} {l('面板','panels')}</span>
          <p>{p.layout_notes}</p><p>{p.caption_playbook}</p>{p.cc_by_safe && collect({ id:p.id, name:p.title })}
        </article>)}
      </div>
    </Modal>}
  </div>
}
