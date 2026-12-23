import { useEffect, useState } from 'react'
import { Check, ChevronRight, FolderOpen } from 'lucide-react'
import type {
  ConfirmedIntake, ContestPreset, IntakeAnswers, IntakeChecklist, IntakeField, IntakeQuestion, Workspace,
} from '@modus/shared'
import { Modal, useModus } from './ui'

export function Wizard({ onCreated, onClose }: { onCreated: (ws: Workspace) => void; onClose: () => void }) {
  const { t, report, l } = useModus()
  const [presets, setPresets] = useState<ContestPreset[]>()
  const [search, setSearch] = useState('')
  const [preset, setPreset] = useState<ContestPreset>()
  const [error, setError] = useState('')
  useEffect(() => {
    window.modus.kit.presets().then(setPresets, e => { report(e); setError(String(e)) })
  }, [report])
  const matches = presets?.filter(p => [p.name, p.scene, p.id, p.mode, p.lang].join(' ').toLowerCase().includes(search.toLowerCase()))
  return <Modal wide title={preset ? t('intake.title') + ' · ' + preset.name : t('home.startContest')} onClose={onClose}>
    {preset ? <Intake initial={{ preset: preset.id }} onBack={() => setPreset(undefined)} confirm={async answers => {
      const path = await window.modus.workspace.chooseDirectory()
      if (path) onCreated(await window.modus.workspace.initialize(path, answers))
    }}/> : <div className="stack">
      <input type="search" placeholder={t('common.search') + ' · ' + t('plugins.presets')} value={search} onChange={e => setSearch(e.target.value)}/>
      {error ? <p className="error">{error}</p> : !matches ? <p>{t('common.loading')}</p> : !matches.length && <p>{t('common.noResults')}</p>}
      {[...new Set(matches?.map(p => p.lang))].map(lang => <section key={lang} className="stack">
        <h3>{lang === 'zh' ? l('中文赛制', 'Chinese') : lang === 'en' ? l('英文赛制', 'English') : lang}</h3>
        <div className="grid2">
          {matches?.filter(p => p.lang === lang).map(p => <button className="preset" key={p.id} onClick={() => setPreset(p)}>
            <span><b>{p.name}</b><small>{p.scene} · {p.mode}</small></span><ChevronRight/>
          </button>)}
        </div>
      </section>)}
    </div>}
  </Modal>
}

const display = (v: unknown) => v == null ? '' : Array.isArray(v) ? v.join(', ') : typeof v === 'object' ? JSON.stringify(v) : String(v)

function normalize(q: IntakeQuestion, raw: string) {
  switch (q.type) {
    case 'boolean': return raw === 'true'
    case 'integer': return Number(raw)
    case 'string_list': return raw.split(/[,，\n]/).map(s => s.trim()).filter(Boolean)
    case 'object': return JSON.parse(raw)
    case 'path_or_object': return raw.trim().startsWith('{') ? JSON.parse(raw) : raw
    default: return raw
  }
}

export function Intake({ initial, onBack, confirm, approval = false }: {
  initial: IntakeAnswers; onBack: () => void; confirm: (value: ConfirmedIntake) => Promise<void>; approval?: boolean
}) {
  const { t, l, settings, report } = useModus()
  const [answers, setAnswers] = useState<IntakeAnswers>({ ...initial, confirmed: false, use_defaults: initial.use_defaults ?? false })
  const [check, setCheck] = useState<IntakeChecklist>()
  const [index, setIndex] = useState(0)
  const [drafts, setDrafts] = useState<Partial<Record<IntakeField, string>>>({})
  const [invalid, setInvalid] = useState<Partial<Record<IntakeField, boolean>>>({})
  const [review, setReview] = useState(false)
  const [validating, setValidating] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const kit = window.modus.kit
  useEffect(() => {
    let valid = true
    setValidating(true)
    setError('')
    const timer = setTimeout(() => {
      kit.checklist(answers).then(data => {
        if (valid) { setCheck(data); setValidating(false) }
      }, e => { if (valid) { setValidating(false); setError(String(e)) } })
    }, 180)
    return () => { valid = false; clearTimeout(timer) }
  }, [answers, kit])
  function edit(q: IntakeQuestion, value: string) {
    setDrafts(prev => ({ ...prev, [q.key]: value }))
    const next = { ...answers }
    try {
      if (!value) delete next[q.key]
      else Object.assign(next, { [q.key]: normalize(q, value) })
      setInvalid(prev => ({ ...prev, [q.key]: false }))
      setAnswers(next)
    } catch { setInvalid(prev => ({ ...prev, [q.key]: true })) }
  }
  async function submit() {
    setBusy(true)
    setError('')
    try {
      const data = await kit.checklist({ ...answers, confirmed: true })
      if (!data.ready) {
        setCheck(data)
        setReview(false)
        setError(t('intake.invalid'))
        return
      }
      await confirm({ ...answers, confirmed: true } as ConfirmedIntake)
    } catch (e) { setError(String(e)) } finally { setBusy(false) }
  }

  if (!check) return error ? <div className="stack"><p className="error">{error}</p>
    <button onClick={() => setAnswers({ ...answers })}>{t('common.retry')}</button></div> : <p>{t('common.loading')}</p>
  const questions = check.questions.filter(q => q.applicable !== false)
  const group = check.groups[index]
  const missing = check.missing.filter(key => String(key) !== 'confirmed')
  const errors = check.errors.filter(e => e.field !== 'confirmed')
  const blocked = validating || !!error || missing.length > 0 || errors.length > 0 || questions.some(q => invalid[q.key])
  const title = (q: IntakeQuestion) => t(`intake.field.${q.key}`)
  function field(q: IntakeQuestion) {
    const value = drafts[q.key] ?? display(answers[q.key] ?? q.value)
    const placeholder = display(q.default)
    const attrs = { value, 'aria-label': title(q), onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => edit(q, e.target.value) }
    const choices = q.type === 'boolean' ? ['true', 'false'] : q.choices
    const problem = errors.find(e => e.field === q.key)
    return <div className="intake-field" key={q.key}>
      <b>{title(q)}{q.required_without_default && ' *'}</b>
      {settings.locale === 'zh-CN' && <small>{q.prompt}</small>}
      {q.type === 'object' ? <textarea rows={2} {...attrs} placeholder={placeholder || '{}'} /> :
        choices && (q.type === 'enum' || q.type === 'boolean') ? <select {...attrs}>
          <option value="">{placeholder || '—'}</option>
          {choices.map(choice => <option value={choice} key={choice}>{settings.locale === 'zh-CN' && q.choice_labels?.[choice] || choice}</option>)}
        </select> : <input {...attrs} type={q.type === 'integer' ? 'number' : 'text'} placeholder={placeholder}/>}
      {['problem_scope', 'data_source'].includes(q.key) && <div className="row">
        {Object.keys(q.choice_labels ?? {}).map(key => <button key={key} onClick={() => edit(q, key)}>{key}</button>)}
        {q.key === 'data_source' && <button onClick={() => window.modus.workspace.chooseDirectory().then(p => { if (p) edit(q, p) }, report)}><FolderOpen/>{t('common.open')}</button>}
      </div>}
      {invalid[q.key] ? <small className="error">{l('请输入有效的 JSON', 'Enter valid JSON')}</small>
        : problem ? <small className="error">{problem.message}</small>
        : placeholder && <small className="muted">{l('推荐', 'Suggested')} · {placeholder}</small>}
    </div>
  }
  return <div className="stack">
    {review ? <section className="intake-review">
      <h3>{t('intake.review')}</h3>
      {check.groups.map(g => <div key={g.id}>
        <h3>{t(`intake.group.${g.id}`)}</h3>
        {questions.filter(q => q.group === g.id).map(q => <p key={q.key}>
          <span>{title(q)}</span><b>{display(q.value ?? answers[q.key]) || '—'}</b>
        </p>)}
      </div>)}
      {check.official_rules && <details><summary>{t('intake.field.contest_context')}</summary><pre>{JSON.stringify(check.official_rules, null, 2)}</pre></details>}
    </section> : <>
      <div className="intake-grid">
        <nav className="stack">{check.groups.map((g, i) => {
          const count = g.question_keys.filter(key => missing.includes(key) || invalid[key] || errors.some(e => e.field === key)).length
          return <button key={g.id} className={i === index ? 'active' : ''} onClick={() => setIndex(i)}>
            <span>{i + 1} · {t(`intake.group.${g.id}`)}</span>
            {count > 0 ? <small>{count}</small> : <Check/>}
          </button>
        })}</nav>
        <section className="stack intake-fields" key={index}>{questions.filter(q => q.group === group?.id)
          .sort((a,b) => Number(!!b.required_without_default) - Number(!!a.required_without_default)).map(field)}
          {answers.control_mode === 'history' && index === 0 && <button onClick={() => window.modus.workspace.chooseDirectory().then(path => {
            if (path) setAnswers({ ...answers, history_from: path })
          }, report)}>{answers.history_from ?? t('intake.history')}</button>}
        </section>
      </div>
      <div className="row">
        <label><input type="checkbox" checked={!!answers.use_defaults} onChange={e => setAnswers({ ...answers, use_defaults: e.target.checked })}/>{t('intake.defaults')}</label>
        <label><input type="checkbox" checked={!!answers.allow_reinit} onChange={e => setAnswers({ ...answers, allow_reinit: e.target.checked })}/>{t('intake.reinitialize')}</label>
      </div>
      {!!missing.length && <small>{t('intake.missing')} · {missing.length}</small>}
      {errors.filter(e => !questions.some(q => q.group === group?.id && q.key === e.field))
        .map((e, i) => <small className="error" key={i}>{e.message}</small>)}
    </>}
    {error && <p className="error">{error}</p>}
    <div className="row justify-end">
      <button disabled={busy} onClick={() => review ? setReview(false) : index ? setIndex(index - 1) : onBack()}>{t('common.back')}</button>
      {!review && index < check.groups.length - 1 && <button onClick={() => setIndex(index + 1)}>{t('common.next')}</button>}
      {review ? <button className="primary" disabled={busy} onClick={submit}>{t(busy ? 'common.loading' : approval ? 'agent.approve' : 'intake.confirm')}</button>
        : <button className="primary" disabled={blocked} onClick={() => setReview(true)}>{t('intake.review')}</button>}
    </div>
  </div>
}
