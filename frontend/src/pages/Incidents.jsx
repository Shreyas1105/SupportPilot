import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Siren, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { fmtDate, timeAgo, STATUS_TONE } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner, useApi } from '../components/ui.jsx'

const SEV_TONE = { Critical: 'critical', High: 'high', Medium: 'medium', Low: 'low' }

export default function Incidents() {
  const nav = useNavigate()
  const [params] = useSearchParams()
  const prefill = params.get('ticket') || ''
  const { data, error, loading, reload } = useApi(() => api.incidents(), [])
  const [open, setOpen] = useState(!!prefill)
  const [f, setF] = useState({ title: '', description: '', severity: 'High', tickets: prefill })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  async function create(e) {
    e.preventDefault(); setBusy(true); setErr('')
    try {
      const ids = f.tickets.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean)
      const inc = await api.createIncident({ title: f.title, description: f.description, severity: f.severity, ticket_ids: ids })
      nav(`/incidents/${inc.incident_id}`)
    } catch (e2) { setErr(e2.message); setBusy(false) }
  }

  if (error) return <ErrorBox error={error} onRetry={reload} />
  return (
    <>
      <PageHeader title="Major incidents" subtitle="When many people have the same problem, group their tickets here. One update reaches everyone affected.">
        <button className="btn-primary" onClick={() => setOpen(!open)}><Siren className="h-4 w-4" aria-hidden /> Declare an incident</button>
      </PageHeader>
      {open && (
        <Card title="New incident" className="mb-5">
          <form onSubmit={create} className="space-y-3" data-testid="incident-form">
            <div><label className="label" htmlFor="it">Title</label><input id="it" className="field" required minLength={5} maxLength={150} placeholder="VPN outage in the Bengaluru office" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></div>
            <div><label className="label" htmlFor="id">What is happening?</label><textarea id="id" className="field min-h-[80px]" maxLength={2000} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></div>
            <div className="grid gap-3 sm:grid-cols-[160px_1fr]">
              <div><label className="label" htmlFor="is">Severity</label><select id="is" className="field" value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}>{['Critical', 'High', 'Medium', 'Low'].map((s) => <option key={s}>{s}</option>)}</select></div>
              <div><label className="label" htmlFor="ik">Ticket numbers to link <span className="muted font-normal">(optional, separated by commas)</span></label><input id="ik" className="field" placeholder="TKT-…, TKT-…" value={f.tickets} onChange={(e) => setF({ ...f, tickets: e.target.value })} /></div>
            </div>
            {err && <p role="alert" className="text-sm text-status-critical">{err}</p>}
            <div className="flex justify-end"><button className="btn-primary" disabled={busy}>{busy ? <><Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Creating</> : 'Create incident'}</button></div>
          </form>
        </Card>
      )}
      {loading && !data ? <Spinner /> : data.items.length === 0 ? <Empty title="No incidents">Nothing has been declared yet.</Empty> : (
        <ul className="space-y-3" data-testid="incident-list">{data.items.map((i) => (
          <li key={i.incident_id}><Link to={`/incidents/${i.incident_id}`} className="glass flex flex-wrap items-center justify-between gap-3 p-4 transition hover:shadow-md">
            <div className="min-w-0"><p className="font-display text-lg font-semibold text-heading">{i.title}</p><p className="muted text-sm">{i.ticket_count} {i.ticket_count === 1 ? 'ticket' : 'tickets'} · started {timeAgo(i.created_at)} by {i.created_by_name}</p></div>
            <div className="flex gap-2"><Badge tone={SEV_TONE[i.severity]}>{i.severity}</Badge><Badge tone={i.status === 'open' ? 'high' : 'resolved'}>{i.status === 'open' ? 'Open' : 'Resolved'}</Badge></div>
          </Link></li>))}</ul>
      )}
    </>
  )
}

export function IncidentDetail() {
  const { id } = useParams()
  const { data: inc, error, loading, reload } = useApi(() => api.incident(id), [id])
  const sug = useApi(() => api.incidentSuggestions(id), [id, inc?.tickets?.length])
  const [text, setText] = useState('')
  const [fin, setFin] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState(null)

  async function run(fn, okText) {
    setBusy(true); setNote(null)
    try { const r = await fn(); setNote({ ok: true, text: okText(r) }); reload() } catch (e) { setNote({ ok: false, text: e.message }) }
    setBusy(false)
  }
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !inc) return <Spinner />
  const open = inc.status === 'open'
  return (
    <div className="space-y-5">
      <div className="glass p-5 sm:p-6">
        <Link to="/incidents" className="muted text-sm hover:text-heading">All incidents</Link>
        <h1 className="mt-1 font-display text-2xl font-bold text-heading sm:text-3xl">{inc.title}</h1>
        <div className="mt-2 flex flex-wrap items-center gap-2"><Badge tone={SEV_TONE[inc.severity]}>{inc.severity}</Badge><Badge tone={open ? 'high' : 'resolved'}>{open ? 'Open' : 'Resolved'}</Badge><span className="muted text-sm">Started {fmtDate(inc.created_at)} by {inc.created_by_name}</span></div>
        {inc.description && <p className="mt-3 text-[15px] text-heading">{inc.description}</p>}
      </div>
      {note && <p role="status" data-testid="incident-note" className={`rounded-xl border p-3 text-sm ${note.ok ? 'border-status-resolved/30 text-heading' : 'border-status-critical/30 text-status-critical'}`}>{note.text}</p>}
      <div className="grid gap-5 xl:grid-cols-[1.2fr_1fr]">
        <div className="space-y-5">
          <Card title={`Linked tickets (${inc.tickets.length})`}>
            {inc.tickets.length === 0 ? <p className="muted text-sm">No tickets linked yet.</p> : (
              <ul className="space-y-2" data-testid="linked-tickets">{inc.tickets.map((t) => (
                <li key={t.ticket_id} className="flex items-center justify-between gap-3 rounded-xl bg-page px-3 py-2 ring-1 ring-line">
                  <Link to={`/tickets/${t.ticket_id}`} className="min-w-0 truncate text-sm font-medium text-heading hover:underline">{t.subject} <span className="muted">· {t.requester_name || t.ticket_id}</span></Link>
                  <span className="flex items-center gap-2"><Badge tone={STATUS_TONE[t.status] || 'lav'}>{t.status}</Badge>{open && <button className="text-xs text-secondary underline hover:text-status-critical" disabled={busy} onClick={() => run(() => api.incidentRemove(id, t.ticket_id), () => `${t.ticket_id} removed from the incident.`)}>Remove</button>}</span>
                </li>))}</ul>)}
          </Card>
          {open && (sug.data?.items || []).length > 0 && (
            <Card title="Tickets that look like the same problem">
              <ul className="space-y-2" data-testid="suggestions">{sug.data.items.map((t) => (
                <li key={t.ticket_id} className="flex items-center justify-between gap-3 rounded-xl bg-page px-3 py-2 ring-1 ring-line"><span className="min-w-0 truncate text-sm text-heading">{t.subject} <span className="muted">· {t.ticket_id}</span></span><button className="btn-ghost" disabled={busy} onClick={() => run(() => api.incidentAdd(id, t.ticket_id), () => `${t.ticket_id} linked. Its requester was told.`)}>Add</button></li>))}</ul>
            </Card>
          )}
        </div>
        <div className="space-y-5">
          {open ? (
            <>
              <Card title="Post an update">
                <label className="sr-only" htmlFor="iu">Update for everyone affected</label>
                <textarea id="iu" className="field min-h-[90px]" maxLength={2000} placeholder="What is known, and when is the next update?" value={text} onChange={(e) => setText(e.target.value)} />
                <p className="muted mt-1 text-xs">Every affected person is told once, in the app and by email (if email is set up), however many tickets they have.</p>
                <div className="mt-2 flex justify-end"><button className="btn-primary" disabled={busy || text.trim().length < 3} onClick={() => run(() => api.incidentUpdate(id, text.trim()), (r) => `Update sent to ${r.people_told} ${r.people_told === 1 ? 'person' : 'people'}.`).then(() => setText(''))}>Send update</button></div>
              </Card>
              <Card title="Resolve the incident">
                <label className="sr-only" htmlFor="ir">What fixed it</label>
                <textarea id="ir" className="field min-h-[70px]" maxLength={2000} placeholder="What was done to fix it?" value={fin} onChange={(e) => setFin(e.target.value)} />
                <p className="muted mt-1 text-xs">Linked tickets that are still open move to Resolved, and each person is asked to confirm.</p>
                <div className="mt-2 flex justify-end"><button className="btn-primary" disabled={busy || fin.trim().length < 3} onClick={() => run(() => api.incidentResolve(id, fin.trim()), (r) => `Resolved. ${r.tickets_resolved} tickets moved to Resolved, ${r.people_told} people told.`)}>Resolve incident</button></div>
              </Card>
            </>
          ) : null}
          <Card title="Updates">
            {inc.updates.length === 0 ? <p className="muted text-sm">No updates yet.</p> : (
              <ol className="space-y-3" data-testid="incident-updates">{[...inc.updates].reverse().map((u) => <li key={u.update_id} className="rounded-xl bg-white p-3 ring-1 ring-line"><p className="text-sm text-heading">{u.body}</p><p className="muted mt-1 text-xs">{u.author_name} · {timeAgo(u.created_at)}</p></li>)}</ol>)}
          </Card>
        </div>
      </div>
    </div>
  )
}
