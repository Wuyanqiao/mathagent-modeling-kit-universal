import { useState } from 'react'
import { Paperclip, Wrench } from 'lucide-react'
import type { AgentMessage, ApprovalCard, ApprovalResponse } from '@modus/shared'
import { Markdown, Modal, Result, useModus } from './ui'
import { Intake } from './Intake'
import { Preview } from './Inspector'

export function Message({ message, workspaceId }: { message: AgentMessage; workspaceId: string }) {
  const { t, l } = useModus()
  const assistant = message.role === 'assistant' ? message : undefined
  return <article className={'bubble ' + message.role}>
    <strong>{message.role === 'user' ? l('你', 'You') : 'MODUS'}</strong>
    {assistant?.reasoning && <details><summary>{t('agent.reasoning')}</summary><Markdown text={assistant.reasoning}/></details>}
    {message.content && <Markdown text={message.content}/>}
    {message.role === 'user' && message.attachments?.map(a => <span className="badge" key={a.id}><Paperclip/>{a.name}</span>)}
    {assistant?.toolCalls?.map(call => <details key={call.id} className="tool">
      <summary><Wrench/>{t('agent.toolCalls')} · {call.name} <small>{call.status}</small></summary>
      <pre>{JSON.stringify(call.arguments, null, 2)}</pre>
      {call.status === 'succeeded' && <Result result={call.result}/>}
      {call.status === 'failed' && <p className="error">{call.error}</p>}
    </details>)}
    {assistant?.approvals?.map(card => <Approval key={card.id} card={card} workspaceId={workspaceId}/>)}
  </article>
}

function Approval({ card, workspaceId }: { card: ApprovalCard; workspaceId: string }) {
  const { t, l, report } = useModus()
  const [note, setNote] = useState('')
  const [option, setOption] = useState('')
  const [editing, setEditing] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  async function respond(response: ApprovalResponse) {
    setSubmitted(true)
    try {
      await window.modus.agent.respond({ ...response, note })
      setEditing(false)
    } catch (e) { setSubmitted(false); report(e) }
  }
  const cardId = card.id
  const choices = card.kind === 'figure-selection' ? card.candidates : card.kind === 'human-gate' ? card.options : []
  return <section className="card stack approval">
    <h3>{t(`approval.${card.kind}`)} · {card.kind === 'intake' ? card.checklist.answers.title || t('intake.title') : card.title}</h3>
    <p>{card.kind === 'intake'
      ? l('请核对赛题、数据和交付要求。可以沿用推荐设置，也可以按组调整。', 'Review the problem, data and deliverables. Keep the recommendations or edit individual groups.')
      : card.description}</p>
    {card.kind === 'execution' && <><b>{t(`approval.${card.reason}`)}</b><pre>{JSON.stringify(card.arguments, null, 2)}</pre></>}
    {card.status === 'pending' && !submitted ? <>
      <div className="grid2">{choices.map(o => <button key={o.id} aria-pressed={option === o.id}
        className="stack" onClick={() => setOption(o.id)}>
        {'previewPath' in o && <Preview workspaceId={workspaceId} path={String(o.previewPath)} compact/>}
        <strong>{o.label}</strong>{o.description && <small>{o.description}</small>}
      </button>)}</div>
      <input aria-label={t('agent.note')} placeholder={t('agent.note')} value={note} onChange={e => setNote(e.target.value)}/>
      <div className="row">
        <button className="danger" onClick={() => respond({ cardId, approved: false })}>{t('agent.reject')}</button>
        <button className="primary" disabled={(card.kind === 'human-gate' || card.kind === 'figure-selection') && !option} onClick={() => {
          if (card.kind === 'intake') return setEditing(true)
          if (card.kind === 'execution') return respond({ cardId, approved: true, kind: 'execution' })
          return respond({ cardId, approved: true, kind: card.kind, optionId: option })
        }}>{t(card.kind === 'intake' ? 'intake.review' : card.kind === 'figure-selection' ? 'agent.selectCandidate' : 'agent.approve')}</button>
      </div>
      {editing && card.kind === 'intake' && <Modal wide title={t('approval.intake')} onClose={() => setEditing(false)}>
        <Intake initial={card.checklist.answers} approval onBack={() => setEditing(false)}
          confirm={intake => respond({ cardId, approved: true, kind: 'intake', intake })}/>
      </Modal>}
    </> : <small>{card.status === 'pending' ? t('common.success') : card.status}</small>}
  </section>
}
