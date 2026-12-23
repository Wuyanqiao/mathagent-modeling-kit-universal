import { useState } from 'react'
import type { JsonObject, McpToolResult } from '@modus/shared'
import { ListChecks, Sparkles } from 'lucide-react'
import { Copy, Markdown, Modal, Result, useModus } from './ui'
import { Filter, queryKit, SearchBox, useAction, useQuery, type Item } from './figures'

interface Method extends Item {
  en?: string; solver_tier: string; domain: string; triggers?: string[]; conditions?: string
  knowledge?: { formula: string; applicability: string; exclusions: string; failure_conditions: string
    derivation: string; selection_validation: string; strong_baseline: string }
}
interface Algorithm { id: string; summary: string; domain: string }
interface Detail {
  method?: Method; role?: string; summary?: string; docstring?: string; help?: string; signature?: string
  python?: string; import_stmt?: string; pitfalls?: string[]; example?: string
}
type Mode = 'catalog' | 'algorithms' | 'laboratory'
type Entry = { id: string; title: string; domain: string; body: string; tier?: string }
const methodTool = 'recommend_modeling_methods'

/** The offline cards contain plain mathematical notation. Keep the source alongside KaTeX. */
export function formulaMarkdown(source: string) {
  // Braces in set notation must remain visible. Braces after a sub/superscript
  // group its contents, which is also how KaTeX interprets them.
  const tex = source.replaceAll('\\{', '\\setminus {')
    .replace(/(?<![_^])\{([^{}]+)\}/g, '\\lbrace $1\\rbrace ')
    .replace(/<=/g, '\\le ').replace(/>=/g, '\\ge ').replace(/->/g, '\\to ')
    .replace(/s\.t\./g, '\\quad\\text{s.t.}\\quad ').replaceAll('ᵀ', '^{\\mathsf T}')
    .replace(/(?<!,)Σ/g, '\\sum ').replace(/([_^])\(([a-z0-9]+)\)/g, '$1{($2)}')
    .replace(/_([a-zA-Z]{2,})(?![a-zA-Z])/g, '_{$1}')
    .replace(/(?<![a-zA-Z\\])(min|max|sum|lim|in|subset|approx|ln|log|exp|tanh|pi|phi|mu|alpha|beta|sigma|gamma|tau|lambda|rho|omega|Delta|xi)(?![a-zA-Z])/g, '\\$1 ')
    .replace(/\beps(?![a-zA-Z])/g, '\\epsilon ').replace(/arg(min|max)/g, '\\operatorname{arg$1}')
    .replaceAll(' ~ ', ' \\sim ').replaceAll(' U \\lbrace', ' \\cup \\lbrace')
    .replace(/sqrt\(([^()]+)\)/g, '\\sqrt{$1}')
    .replace(/[\u4e00-\u9fff，。]+/g, '\\text{$&}')
  return '$$\n' + tex + '\n$$'
}

function Details({ mode, entry, close }: { mode: Mode; entry: Entry; close: () => void }) {
  const { t, l, compose } = useModus()
  const { value, status } = useQuery(entry.id, () => queryKit<Detail>(methodTool, mode === 'catalog'
    ? { mode: 'get', method_id: entry.id } : { mode: mode === 'laboratory' ? mode : 'algorithm_spec', algo_ref: entry.id }))
  const detail = value?.data
  const k = detail?.method?.knowledge
  return <Modal title={entry.title} onClose={close} wide>
    {status || detail && <div className="stack">
      <div className="row"><span className="badge">{entry.id}</span>{detail.method?.en}{detail.role}</div>
      {k ? <>
        <div className="fig-formula"><Markdown text={formulaMarkdown(k.formula)}/></div>
        <div className="row"><code>{k.formula}</code><Copy text={k.formula}/></div>
        <div className="grid2">
          <div className="card stack"><h3>{l('适用条件', 'Applicability')}</h3>{k.applicability}
            <h3>{l('推导', 'Derivation')}</h3>{k.derivation}<h3>{l('对照基线', 'Baseline')}</h3>{k.strong_baseline}</div>
          <div className="card stack"><h3>{l('反例与排除条件', 'Counterexamples & exclusions')}</h3>{k.exclusions}
            <h3>{l('失效条件', 'Failure conditions')}</h3>{k.failure_conditions}<h3>{l('验证方法', 'Validation')}</h3>{k.selection_validation}</div>
        </div>
      </> : <>
        <p>{detail.summary || entry.body}</p>
        <pre>{detail.import_stmt || detail.python}{'\n'}{detail.signature}</pre>
        <p className="fig-notes">{detail.docstring || detail.help}</p>
        {detail.pitfalls?.length && <div className="muted">{detail.pitfalls.join(' · ')}</div>}
        {detail.example && <><Copy text={detail.example}/><pre>{detail.example}</pre></>}
      </>}
      <button onClick={() => compose(l('请根据实际数据检查适用条件、反例并验证方法', 'Check assumptions and counterexamples and validate against actual data') + ' · ' + entry.id + ' · ' + entry.title)}>{t('gallery.send')}</button>
      <details><summary>{t('common.details')}</summary>{value && <Result result={value.result}/>}</details>
    </div>}
  </Modal>
}

const skillLabels = [['mechanism','机理'], ['optimization','优化'], ['statistics','统计'], ['writing','写作']] as const
const axisLabels = [['cleanup_risk','清洗风险'], ['barrier','门槛'], ['explanation','解释性'], ['visual','图表'], ['testability','验证']] as const
type TriageResult = { table: string; shortlist: string[]; next: string; scope: string }

function Triage({ close }: { close: () => void }) {
  const { t, l } = useModus()
  const [topics, change] = useState<JsonObject[]>([{ description: '' }, { description: '' }])
  const [team, setTeam] = useState<Record<string, number>>({ mechanism: 2, optimization: 2, statistics: 2, writing: 2 })
  const [goal, setGoal] = useState('completion')
  const [output, setOutput] = useState<{ data: TriageResult; result: McpToolResult }>()
  const { run, busy } = useAction()
  function patch(i: number, key: string, v: string | number) {
    const next = { ...topics[i], [key]: v }
    if (v === '') delete next[key]
    change(topics.map((topic, j) => i === j ? next : topic))
  }
  return <Modal title={t('gallery.triage')} onClose={close} wide>
    <div className="stack" onChange={() => setOutput(undefined)}>
      <h3>{l('团队能力 · 0 至 4 分', 'Team strengths · 0 to 4')}</h3>
      <div className="row">
        <select aria-label={l('目标', 'Goal')} value={goal} onChange={e => setGoal(e.target.value)}>
          <option value="completion">{l('优先完赛', 'Completion')}</option>
          <option value="depth">{l('研究深度', 'Depth')}</option>
          <option value="communication">{l('成果表达', 'Communication')}</option>
        </select>
        {skillLabels.map(([key, zh]) => <label key={key}>{l(zh,key)}
          <select value={team[key]} onChange={e => setTeam({ ...team, [key]: +e.target.value })}>
            {[0,1,2,3,4].map(n => <option key={n}>{n}</option>)}
          </select>
        </label>)}
      </div>
      {topics.map((topic, i) => <div className="stack card" key={i}>
        <div className="row"><strong>{String.fromCharCode(65 + i)}</strong>
          <input className="fig-grow" aria-label={'Topic ' + (i+1)} placeholder={l('输入题目及已知条件', 'Describe the problem and constraints')}
            value={String(topic.description ?? '')} onChange={e => patch(i,'description',e.target.value)}/>
          <button disabled={topics.length < 3} onClick={() => { change(topics.filter((_,j) => j !== i)); setOutput(undefined) }}>{t('common.remove')}</button>
        </div>
        <div className="row">
          <Filter label={l('数据条件','Data')} value={String(topic.data ?? '')} change={v => patch(i,'data',v)}
            options={['available','partial','missing','not_needed'].map((id,j) => ({ id, name: l(['可用','部分','缺失','无需数据'][j]!, id) }))}/>
          <Filter label={l('平台','Platform')} value={String(topic.platform ?? '')} change={v => patch(i,'platform',v)}
            options={['none','ready','limited','blocked'].map((id,j) => ({ id, name: l(['无需平台','已就绪','受限','不可用'][j]!, id) }))}/>
          {axisLabels.map(([key, zh]) => <label key={key}>{l(zh,key)}
            <select value={String(topic[key] ?? '')} onChange={e => patch(i,key,e.target.value === '' ? '' : +e.target.value)}>
              <option value="">?</option>{[0,1,2,3,4].map(n => <option key={n}>{n}</option>)}
            </select></label>)}
        </div>
      </div>)}
      <div className="row"><button disabled={topics.length >= 20} onClick={() => { change([...topics, {}]); setOutput(undefined) }}>{t('common.add')}</button>
        <button className="primary" disabled={busy || topics.some(x => String(x.description ?? '').trim().length < 3)} onClick={() => run(async () => {
          setOutput(await queryKit<TriageResult>(methodTool, { mode: 'topic_triage', team, goal,
            topics: topics.map((topic,i) => ({ id: String.fromCharCode(i+65), ...topic })) }))
        })}>{busy ? t('common.loading') : t('gallery.triage')}</button>
      </div>
      {output && <><Markdown text={output.data.table}/><strong>{l('入围','Shortlist')} · {output.data.shortlist.join(', ')}</strong>
        <p>{output.data.next} {output.data.scope}</p><details><summary>{t('common.details')}</summary><Result result={output.result}/></details></>}
    </div>
  </Modal>
}

type Recommendations = { primary_candidates: Method[]; baseline_method?: Method; fallback_method?: Method; pre_risk_flags: string[] }
function Recommend({ close, initial }: { close: () => void; initial: string }) {
  const { t, l, workspace } = useModus()
  const { run, busy } = useAction()
  const [query, setQuery] = useState(initial)
  const [size, setSize] = useState('')
  const [output, setOutput] = useState<{ data: Recommendations; result: McpToolResult }>()
  const [entry, select] = useState<Method>()
  return <Modal title={t('gallery.recommend')} wide onClose={close}>
    <div className="stack">
      <textarea rows={3} aria-label={t('gallery.recommend')} value={query} onChange={e => setQuery(e.target.value)}
        placeholder={l('描述任务目标、约束和数据结构', 'Describe your goal, constraints and data structure')}/>
      <div className="row"><input type="number" min={1} value={size} onChange={e => setSize(e.target.value)} placeholder={l('样本量（可选）','Sample size (optional)')}/>
        <button className="primary" disabled={busy || !query.trim()} onClick={() => run(async () => {
          setOutput(await queryKit<Recommendations>(methodTool, { mode:'recommend', query, ...(+size > 0 && { sample_size: +size }) }, workspace))
        })}>{busy ? t('common.loading') : t('gallery.recommend')}</button>
      </div>
      {output && <>
        {output.data.baseline_method && <button onClick={() => select(output.data.baseline_method)}>{l('基线', 'Baseline')} · {output.data.baseline_method.name}</button>}
        {output.data.primary_candidates.map(m => <button className="card fig-item" key={m.id} onClick={() => select(m)}>
          <strong>{l(m.name, m.en || m.name)}</strong><span>{m.conditions}</span></button>)}
        {output.data.fallback_method && <button onClick={() => select(output.data.fallback_method)}>{l('备选', 'Fallback')} · {output.data.fallback_method.name}</button>}
        <details><summary>{t('common.details')}</summary><Result result={output.result}/></details>
      </>}
      {entry && <Details mode="catalog" entry={{ id: entry.id, title: entry.name, domain: entry.domain, body: '' }} close={() => select(undefined)}/>}
    </div>
  </Modal>
}

export function Methods() {
  const { t, l } = useModus()
  const [mode, setMode] = useState<Mode>('catalog')
  const [query, search] = useState('')
  const [domain, filter] = useState('')
  const [panel, open] = useState<'recommend' | 'triage' | Entry>()
  const { value, status } = useQuery('methods', async () => {
    const [cards, algos, lab] = await Promise.all([
      queryKit<{ domains: Record<string,Method[]> }>(methodTool, { mode:'catalog' }),
      queryKit<{ items: Algorithm[] }>(methodTool, { mode:'algorithms' }),
      queryKit<{ functions: Record<string,string> }>(methodTool, { mode:'laboratory' }),
    ])
    const entries: Record<Mode,Entry[]> = {
      catalog: Object.entries(cards.data.domains).flatMap(([domain, rows]) => rows.map(item => ({
        domain, title: item.name, id: item.id, body: item.triggers?.join(' · ') || '', tier: item.solver_tier,
      }))),
      algorithms: algos.data.items.map(a => ({ id:a.id, title:a.id, domain:a.domain, body:a.summary })),
      laboratory: Object.entries(lab.data.functions).map(([id, body]) => ({ id, title:id, domain:id.split('.')[0]!, body })),
    }
    return entries
  })
  const all = value?.[mode] ?? []
  const list = all.filter(item => (!domain || item.domain === domain) &&
    Object.values(item).join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  const labels = { catalog: l('方法卡','Method cards'), algorithms: l('核心算法','Algorithms'), laboratory: l('专项复算','Laboratory') }
  return <div className="stack">
    <div className="row">{(Object.keys(labels) as Mode[]).map(key =>
      <button key={key} aria-pressed={mode === key} className={mode === key ? 'primary' : ''} onClick={() => { setMode(key); filter(''); search('') }}>
        {labels[key]} {value?.[key].length}</button>)}
      <button onClick={() => open('recommend')}><Sparkles size={16}/>{t('gallery.recommend')}</button>
      <button onClick={() => open('triage')}><ListChecks size={16}/>{t('gallery.triage')}</button>
    </div>
    <div className="row">
      <SearchBox label={t('common.search')} value={query} change={search}/>
      <Filter value={domain} change={filter} label={t('common.all')}
        options={Array.from(new Set(all.map(item => item.domain)), id => ({ id, name:id.replaceAll('_',' ') }))}/>
    </div>
    {status || (!list.length && t('common.noResults'))}
    <div className="fig-shelf">{list.map(item =>
      <button className="card fig-item" key={item.id} onClick={() => open(item)}>
        <span className="badge">{[item.domain, item.tier].filter(Boolean).join(' · ')}</span>
        <strong>{item.title}</strong><span className="muted">{item.body}</span>
      </button>)}</div>
    {panel === 'recommend' ? <Recommend initial={query} close={() => open(undefined)}/> :
      panel === 'triage' ? <Triage close={() => open(undefined)}/> :
      panel && <Details mode={mode} entry={panel} close={() => open(undefined)}/>}
  </div>
}
