import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Search, Plus, MessagesSquare, ChevronRight, Ticket } from 'lucide-react'
import { api } from '../lib/api'
import { LEVEL_TONE, SLA_LABEL, SLA_TONE, STATUS_TONE, isStaff, timeAgo } from '../lib/format'
import { useAuth } from '../lib/auth.jsx'
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner, useApi, useDebounced } from '../components/ui.jsx'

const STATUSES = ['', 'Processing', 'AI Resolved', 'Escalated', 'In Progress', 'Awaiting Requester', 'Resolved', 'Closed']
const VIEWS = [['all', 'All'], ['me', 'Assigned to me'], ['unassigned', 'Unassigned'], ['at_risk', 'SLA at risk'], ['breached', 'SLA breached']]
const CATEGORIES = ['', 'Network', 'VPN', 'Email', 'Software', 'Hardware', 'Access', 'Security', 'General IT']
const PRIORITIES = ['', 'Critical', 'High', 'Medium', 'Low']

export default function Tickets() {
  const { user } = useAuth()
  const staff = isStaff(user)
  const [f, setF] = useState({ q: '', status: '', category: '', priority: '' })
  const [view, setView] = useState('all')
  const q = useDebounced(f.q, 300)
  const { data, error, loading, reload } = useApi(() => api.listTickets({ q, status: f.status, category: f.category, priority: f.priority, limit: 200, ...(staff && view === 'me' ? { assigned: 'me' } : {}), ...(staff && view === 'unassigned' ? { assigned: 'unassigned' } : {}), ...(staff && (view === 'at_risk' || view === 'breached') ? { sla: view } : {}) }), [q, f.status, f.category, f.priority, view, staff])
  const filtered = Object.values(f).some(Boolean) || (staff && view !== 'all')
  const sel = (k, opts, label) => (
    <select aria-label={label} className="field min-w-0 !w-auto flex-auto sm:flex-none" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}>
      {opts.map((o) => <option key={o} value={o}>{o || `All ${label.toLowerCase()}`}</option>)}
    </select>
  )
  return (
    <>
      {staff ? <PageHeader title="Tickets" subtitle="Review requests, assignments and SLA deadlines.">
        <Link to="/tickets/new" className="btn-primary"><Plus size={17} /> New ticket</Link>
      </PageHeader> : <section className="mb-7 flex flex-wrap items-center justify-between gap-5 rounded-3xl bg-ai p-6 sm:p-8">
        <div>
        <p className="mb-2 text-sm font-semibold text-primary-hover">IT support</p>
        <h1 className="font-display text-4xl font-bold tracking-tight sm:text-5xl">My tickets</h1>
        <p className="mt-3 text-[15px]">Open a ticket to check its status, read replies or share an update.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/tickets/new" className="btn-primary"><Plus size={17} /> New ticket</Link>
          <Link to="/assistant" className="btn-ghost"><MessagesSquare size={17} /> Ask assistant</Link>
        </div>
      </section>}
      <Card pad={false}>
        {staff && (
          <div role="tablist" aria-label="Queue" className="flex flex-wrap gap-2 border-b border-line p-4">
            {VIEWS.map(([k, label]) => <button key={k} role="tab" aria-selected={view === k} onClick={() => setView(k)} className={`rounded-full px-3.5 py-1.5 text-sm ring-1 transition ${view === k ? 'bg-sidebar text-white ring-sidebar' : 'bg-white text-secondary ring-line hover:text-heading'}`}>{label}</button>)}
          </div>
        )}
        <div className="flex flex-wrap gap-3 border-b border-line p-4">
          <div className="relative min-w-0 basis-full sm:min-w-[14rem] sm:flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-secondary" aria-hidden />
            <input aria-label="Search tickets" className="field !pl-9" placeholder="Search by subject or ticket ID" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
          </div>
          {sel('status', STATUSES, 'Statuses')}{sel('category', CATEGORIES, 'Categories')}{sel('priority', PRIORITIES, 'Priorities')}
          {filtered && <button className="px-2 text-sm font-semibold text-primary-hover" onClick={() => {
            setF({ q: '', status: '', category: '', priority: '' })
            setView('all')
          }}>Clear filters</button>}
        </div>
        {error ? <div className="p-4"><ErrorBox error={error} onRetry={reload} /></div> : loading && !data ? <Spinner /> : data.items.length === 0 ? (
          <Empty title={filtered ? 'No tickets match' : 'No tickets yet'}>{filtered ? 'Try another search or clear your filters.' : 'When you submit a request it will show up here.'}</Empty>
        ) : (
          <div className="divide-y divide-line">
            {data.items.map(x => (
              <Link key={x.ticket_id} to={`/tickets/${x.ticket_id}`} className="ticket-row group flex items-center gap-3 p-4 transition hover:bg-ai/50 sm:p-5">
                <span className="hidden rounded-xl bg-ai p-3 text-primary-hover sm:block"><Ticket size={20} /></span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="break-words font-semibold group-hover:text-primary-hover">{x.subject}</h2>
                    <Badge tone={STATUS_TONE[x.status] || 'lav'}>{x.status}</Badge>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-secondary">
                    <span>{x.ticket_id} &middot; {timeAgo(x.created_at)}</span>
                    <Badge>{x.category}</Badge>
                    <span>Priority <Badge tone={LEVEL_TONE[x.priority]}>{x.priority}</Badge></span>
                    <span>Severity <Badge tone={LEVEL_TONE[x.severity]}>{x.severity}</Badge></span>
                  </div>
                  {staff && <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
                    <span>Requester <b>{x.requester_name || 'Deleted user'}</b></span>
                    <span>Assignee <b>{x.assigned_name || 'Unassigned'}</b></span>
                    <span>SLA {SLA_LABEL[x.sla_state] ? <Badge tone={SLA_TONE[x.sla_state]}>{SLA_LABEL[x.sla_state]}</Badge> : '-'}</span>
                    <span>Jira {x.jira_key || '-'}</span>
                  </div>}
                </div>
                <ChevronRight className="shrink-0 text-secondary" size={17} />
              </Link>
            ))}
            <p className="muted border-t border-line px-4 py-3 text-xs">{data.total} ticket{data.total === 1 ? '' : 's'}</p>
          </div>
        )}
      </Card>
    </>
  )
}
