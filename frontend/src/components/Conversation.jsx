import { useState } from 'react'
import { Sparkles, Bot, Lock, MessageSquare, Mail, UserRound, Flag, RotateCcw, CircleDot, UserPlus, Star } from 'lucide-react'
import { api } from '../lib/api'
import { fmtDate, timeAgo } from '../lib/format'

const ICON = { comment: MessageSquare, note: Lock, ai: Bot, created: CircleDot, escalated: Flag, assigned: UserPlus, status: CircleDot, feedback: Star, reopened: RotateCcw, system: CircleDot }

function Event({ e }) {
  const Icon = e.via === 'email' ? Mail : ICON[e.kind] || CircleDot
  const isMsg = e.kind === 'comment' || e.kind === 'note'
  const staffMsg = isMsg && e.role && e.role !== 'employee'
  return (
    <li className="flex gap-3">
      <span className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ring-1 ${e.kind === 'note' ? 'bg-status-medium/15 ring-status-medium/40' : 'bg-white ring-line'}`}><Icon className="h-3.5 w-3.5 text-secondary" aria-hidden /></span>
      <div className="min-w-0 flex-1">
        {isMsg ? (
          <div className={`rounded-xl px-3.5 py-2.5 ring-1 ${e.kind === 'note' ? 'bg-status-medium/10 ring-status-medium/40' : staffMsg ? 'bg-ai ring-orange-200' : 'bg-white ring-line'}`}>
            <p className="text-xs text-secondary"><b className="text-heading">{e.actor}</b>{staffMsg ? ' · IT support' : ''}{e.kind === 'note' ? ' · internal note, only staff can see this' : ''}{e.via === 'email' ? ' · by email' : ''}</p>
            <p className="mt-1 whitespace-pre-wrap break-words text-[15px] text-heading">{e.text}</p>
          </div>
        ) : (
          <p className="pt-1 text-sm text-heading">{e.text}{e.actor && e.kind !== 'created' && e.actor !== 'system' ? <span className="muted"> · {e.actor}</span> : null}</p>
        )}
        <p className="muted mt-0.5 text-xs" title={fmtDate(e.at)}>{timeAgo(e.at)}</p>
      </div>
    </li>
  )
}

/** Everything that happened on the ticket, oldest first, plus the box to reply. */
export default function Conversation({ ticketId, timeline, can, staff, onChanged }) {
  const [body, setBody] = useState('')
  const [mode, setMode] = useState('reply') // reply | note | ask
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState(null) // the AI draft note shown above the box

  async function send(e) {
    e.preventDefault()
    if (!body.trim()) return
    setBusy(true); setError('')
    try {
      await api.addComment(ticketId, { body: body.trim(), internal: mode === 'note', request_info: mode === 'ask' })
      setBody(''); setDraft(null); setMode('reply'); onChanged()
    } catch (err) { setError(err.message || 'Could not send.') } finally { setBusy(false) }
  }

  async function makeDraft() {
    setBusy(true); setError('')
    try { const d = await api.draftReply(ticketId); setBody(d.draft); setMode('reply'); setDraft(d) } catch (err) { setError(err.message || 'Could not write a draft.') } finally { setBusy(false) }
  }

  return (
    <div>
      <ol className="space-y-3.5" aria-label="Ticket timeline">{timeline.map((e, i) => <Event key={`${e.at}-${i}`} e={e} />)}</ol>
      {can.comment ? (
        <form onSubmit={send} className="mt-5 border-t border-line pt-4">
          {staff && (
            <div role="radiogroup" aria-label="Message type" className="mb-2 flex flex-wrap gap-2 text-sm">
              {[['reply', 'Reply to requester'], ['ask', 'Ask for information'], ['note', 'Internal note']].map(([k, label]) => (
                <button type="button" role="radio" aria-checked={mode === k} key={k} onClick={() => setMode(k)} className={`rounded-full px-3 py-1 ring-1 transition ${mode === k ? 'bg-sidebar text-white ring-sidebar' : 'bg-white text-secondary ring-line hover:text-heading'}`}>{label}</button>
              ))}
            </div>
          )}
          {staff && mode === 'reply' && (
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <button type="button" className="btn-ghost" disabled={busy} onClick={makeDraft} data-testid="draft-reply"><Sparkles className="h-4 w-4" aria-hidden /> Draft a reply</button>
              <span className="muted text-xs">You edit it, then press Send. Nothing is sent automatically.</span>
            </div>
          )}
          {draft && body && <p role="note" data-testid="draft-note" className="mb-2 rounded-xl border border-status-medium/50 bg-status-medium/10 p-2.5 text-xs text-heading"><b>Draft ({draft.source === 'ai' ? 'AI' : draft.source === 'holding' ? 'holding message' : 'from template'}).</b> {draft.note}{draft.articles?.length ? ` Based on: ${draft.articles.join(', ')}.` : ''}</p>}
          <label htmlFor="comment-body" className="sr-only">Message</label>
          <textarea id="comment-body" className="field min-h-[92px]" maxLength={5000} value={body} onChange={(e) => setBody(e.target.value)}
            placeholder={mode === 'note' ? 'Only support staff will see this note.' : staff ? 'Write to the requester. They are notified in the app and by email.' : 'Add details or ask a question. Support is notified.'} />
          {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
          <div className="mt-2 flex items-center justify-between gap-3">
            <p className="muted text-xs">{mode === 'ask' ? 'The ticket will show "Awaiting Requester" until they reply.' : mode === 'note' ? 'Hidden from the requester.' : ''}</p>
            <button className="btn-primary" disabled={busy || !body.trim()}>{busy ? 'Sending…' : mode === 'note' ? 'Add note' : 'Send'}</button>
          </div>
        </form>
      ) : <p className="muted mt-4 border-t border-line pt-3 text-sm"><UserRound className="mr-1 inline h-3.5 w-3.5" aria-hidden />This ticket is closed. Reopen it to add a message.</p>}
    </div>
  )
}
