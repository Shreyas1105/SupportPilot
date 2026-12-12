import { useState } from 'react'
import { CheckCircle2, LifeBuoy, Star } from 'lucide-react'
import { api } from '../lib/api'

/** For the requester once a fix is offered: "It's fixed" closes the ticket, "I still need help" hands it to a person. */
export default function FeedbackPanel({ ticketId, status, onChanged }) {
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  const [help, setHelp] = useState(false)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  async function send(outcome) {
    setBusy(outcome); setError('')
    try {
      await api.feedback(ticketId, { outcome, rating: rating || undefined, comment: outcome === 'need_help' ? comment.trim() || undefined : undefined })
      onChanged()
    } catch (e) { setError(e.message || 'Could not save your answer.') } finally { setBusy('') }
  }

  return (
    <section data-testid="feedback-panel" className="ai-panel p-5">
      <h2 className="font-display text-lg font-semibold text-heading">{status === 'Resolved' ? 'Support says this is resolved. Is it?' : 'Did these steps fix it?'}</h2>
      <p className="muted mt-1 text-sm">Your answer tells us whether the fix really worked. If you do nothing the ticket closes by itself after a few days.</p>
      <div className="mt-3 flex items-center gap-1" role="group" aria-label="Rating (optional)">
        <span className="muted mr-2 text-sm">Rating (optional)</span>
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" onClick={() => setRating(rating === n ? 0 : n)} aria-label={`${n} star${n > 1 ? 's' : ''}`} aria-pressed={rating >= n} className="rounded p-0.5">
            <Star className={`h-5 w-5 ${rating >= n ? 'fill-primary text-primary' : 'text-secondary/50'}`} aria-hidden />
          </button>
        ))}
      </div>
      {help && (
        <div className="mt-3">
          <label htmlFor="help-comment" className="text-sm text-heading">What happened? (optional, helps the engineer)</label>
          <textarea id="help-comment" className="field mt-1 min-h-[80px]" maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="For example: I tried steps 1 to 3 and the error is still there." />
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-status-critical">{error}</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        <button className="btn-primary" disabled={!!busy} onClick={() => send('fixed')}><CheckCircle2 className="h-4 w-4" aria-hidden /> {busy === 'fixed' ? 'Saving…' : "It's fixed"}</button>
        {!help
          ? <button className="btn-ghost" disabled={!!busy} onClick={() => setHelp(true)}><LifeBuoy className="h-4 w-4" aria-hidden /> I still need help</button>
          : <button className="btn-ghost" disabled={!!busy} onClick={() => send('need_help')}><LifeBuoy className="h-4 w-4" aria-hidden /> {busy === 'need_help' ? 'Sending…' : 'Send to a support engineer'}</button>}
      </div>
    </section>
  )
}
