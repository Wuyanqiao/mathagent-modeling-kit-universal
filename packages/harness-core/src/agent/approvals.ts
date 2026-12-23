import { randomUUID } from 'node:crypto'
import type { ApprovalCard, ApprovalResponse, JsonObject, JsonValue } from '@modus/shared'
import type { HarnessContext } from '../plugin'

export const cardEvents = {
  intake: 'intake_confirmation', 'human-gate': 'human_gate',
  execution: 'tool_approval', 'figure-selection': 'figure_variant_picker',
} as const

export class Denied extends Error {}

type CardFields<C> = C extends ApprovalCard
  ? Omit<C, 'id' | 'sessionId' | 'toolCallId' | 'createdAt' | 'status'>
  : never

export function decisionOptions(value: JsonValue | undefined) {
  if (!Array.isArray(value)) return []
  return value.map((entry, i) => {
    const data: JsonObject = entry && typeof entry === 'object' && !Array.isArray(entry) ? entry : {}
    const id = String(data.id ?? 'opt_' + (i + 1))
    return {
      id, label: typeof entry === 'string' ? entry : String(data.label ?? data.name ?? id),
      description: [data.pros, data.cons, data.risk_level].filter(Boolean).join(' / '),
    }
  })
}

type Approved<K extends ApprovalCard['kind']> = Extract<ApprovalResponse, { approved: true }> & { kind: K }

export class Approvals {
  private readonly pending = new Map<string, (response: ApprovalResponse) => void>()

  constructor(private readonly ctx: HarnessContext) {}

  respond(response: ApprovalResponse) {
    const resume = this.pending.get(response.cardId)
    if (!resume) throw new Error('No pending approval ' + response.cardId)
    resume(response)
  }

  async request<C extends CardFields<ApprovalCard>>(
    sessionId: string, toolCallId: string, details: C, signal: AbortSignal,
    update: (card: ApprovalCard) => void,
  ): Promise<Approved<C['kind']>> {
    signal.throwIfAborted()
    const card: ApprovalCard = {
      ...details, id: randomUUID(), sessionId, toolCallId, createdAt: new Date().toISOString(), status: 'pending',
    }
    const { storage } = this.ctx
    storage.saveApproval(card)
    let response: ApprovalResponse | undefined
    let aborted: () => void
    try {
      response = await new Promise<ApprovalResponse>((resolve, reject) => {
        aborted = () => reject(signal.reason)
        signal.addEventListener('abort', aborted, { once: true })
        this.pending.set(card.id, answer => {
          if (typeof answer.approved !== 'boolean') throw new Error('Explicit approval required')
          if (answer.approved) {
            if (answer.kind !== card.kind) throw new Error('Wrong approval type')
            if (answer.kind === 'intake' && (answer.intake?.confirmed !== true || !answer.intake.preset ||
              !answer.intake.problem_scope || !answer.intake.title || !answer.intake.data_source)) {
              throw new Error('Intake confirmation incomplete')
            }
            if (answer.kind === 'figure-selection' || answer.kind === 'human-gate') {
              const options = card.kind === 'figure-selection' ? card.candidates : card.kind === 'human-gate' ? card.options : []
              if (!options.some(o => o.id === answer.optionId)) throw new Error('Invalid selection')
            }
          }
          this.pending.delete(card.id)
          resolve(structuredClone(answer))
        })
        update(card)
      })
    } finally {
      this.pending.delete(card.id)
      signal.removeEventListener('abort', aborted!)
      const status = response ? response.approved ? 'approved' : 'rejected' : 'cancelled'
      storage.saveApproval({ ...card, status }, response)
      update({ ...card, status })
    }
    if (!response.approved) throw new Denied(response.note || 'User rejected ' + card.kind)
    signal.throwIfAborted()
    return response as Approved<C['kind']>
  }
}
