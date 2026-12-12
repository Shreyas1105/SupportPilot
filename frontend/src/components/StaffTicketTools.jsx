import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BookPlus, Siren, Loader2, X } from 'lucide-react'
import { api } from '../lib/api'

export const KB_CATEGORIES = ['Access', 'Email', 'Hardware', 'Network', 'Security', 'Software', 'VPN', 'General IT']

export function Dialog({ title, onClose, children }) {
  useEffect(() => {
    const k = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-sidebar/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className="glass max-h-[90vh] w-full max-w-xl overflow-y-auto p-5 sm:p-6">
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="font-display text-xl font-semibold text-heading">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-lg p-1 text-secondary hover:text-heading"><X className="h-5 w-5" aria-hidden /></button>
        </div>
        {children}
      </div>
    </div>
  )
}

/** Solved ticket -> editable knowledge-base article -> submitted for an admin to approve. */
export function ArticleDraftButton({ ticketId, status }) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [sent, setSent] = useState(false)
  const solved = ['Resolved', 'Closed', 'AI Resolved'].includes(status)

  async function start() {
    setOpen(true); setBusy(true); setError(''); setSent(false); setDraft(null)
    try { setDraft(await api.articleDraft(ticketId)) } catch (e) { setError(e.message) }
    setBusy(false)
  }
  async function submit() {
    setBusy(true); setError('')
    try { await api.kbSubmit({ title: draft.title, content: draft.content, category: draft.category, ticket_id: ticketId }); setSent(true) } catch (e) { setError(e.message) }
    setBusy(false)
  }
  return (
    <>
      <button type="button" className="btn-ghost" disabled={!solved} title={solved ? '' : 'Mark the ticket resolved first'} onClick={start} data-testid="make-article"><BookPlus className="h-4 w-4" aria-hidden /> Turn into article</button>
      {open && (
        <Dialog title="Knowledge-base article" onClose={() => setOpen(false)}>
          {busy && !draft && !error && <p className="flex items-center gap-2 text-sm text-secondary"><Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Writing a draft</p>}
          {error && <p role="alert" className="mb-3 text-sm text-status-critical">{error}</p>}
          {sent ? <p role="status" data-testid="article-sent" className="rounded-xl bg-ai p-4 text-sm text-heading">Submitted. An admin will review it. Once approved, SupportPilot can use it to answer similar tickets. <Link className="font-semibold underline" to="/articles">See article drafts</Link></p>
            : draft && (
              <div className="space-y-3">
                <p className="rounded-xl bg-ai p-3 text-sm text-heading">{draft.note}</p>
                <div><label className="label" htmlFor="at">Title</label><input id="at" className="field" maxLength={120} value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} /></div>
                <div><label className="label" htmlFor="ac">Category</label><select id="ac" className="field" value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>{KB_CATEGORIES.map((c) => <option key={c}>{c}</option>)}</select></div>
                <div><label className="label" htmlFor="ab">Article</label><textarea id="ab" className="field min-h-[200px]" maxLength={4000} value={draft.content} onChange={(e) => setDraft({ ...draft, content: e.target.value })} /></div>
                <div className="flex justify-end gap-2"><button type="button" className="btn-ghost" onClick={() => setOpen(false)}>Cancel</button><button type="button" className="btn-primary" disabled={busy} onClick={submit}>{busy ? 'Submitting…' : 'Submit for approval'}</button></div>
              </div>
            )}
        </Dialog>
      )}
    </>
  )
}

/** Put this ticket into an open major incident, or declare a new one. */
export function IncidentButton({ ticketId, incident, onChanged }) {
  const [open, setOpen] = useState(false)
  const [list, setList] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function show() { setOpen(true); setError(''); try { setList((await api.incidents()).items.filter((i) => i.status === 'open')) } catch (e) { setError(e.message) } }
  async function add(id) { setBusy(true); setError(''); try { await api.incidentAdd(id, ticketId); setOpen(false); onChanged() } catch (e) { setError(e.message) } setBusy(false) }
  return (
    <>
      <button type="button" className="btn-ghost" disabled={!!incident} title={incident ? 'Already part of an incident' : ''} onClick={show} data-testid="add-incident"><Siren className="h-4 w-4" aria-hidden /> Add to incident</button>
      {open && (
        <Dialog title="Major incident" onClose={() => setOpen(false)}>
          {error && <p role="alert" className="mb-3 text-sm text-status-critical">{error}</p>}
          {list === null ? <p className="text-sm text-secondary">Loading</p> : (
            <>
              {list.length > 0 && <ul className="mb-4 space-y-2">{list.map((i) => <li key={i.incident_id} className="flex items-center justify-between gap-3 rounded-xl bg-page px-3 py-2 ring-1 ring-line"><span className="text-sm text-heading">{i.title} <span className="muted">· {i.ticket_count} tickets</span></span><button className="btn-primary" disabled={busy} onClick={() => add(i.incident_id)}>Add</button></li>)}</ul>}
              <Link to={`/incidents?ticket=${encodeURIComponent(ticketId)}`} className="btn-ghost inline-flex">Declare a new incident with this ticket</Link>
            </>
          )}
        </Dialog>
      )}
    </>
  )
}
