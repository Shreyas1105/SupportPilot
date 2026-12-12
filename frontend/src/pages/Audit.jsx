import { useState } from 'react'
import { Download } from 'lucide-react'
import { api } from '../lib/api'
import { fmtDate } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner, useApi, useDebounced } from '../components/ui.jsx'

const PAGE = 50
const tone = (a) => (/failed|rejected|removed|deleted/.test(a) ? 'critical' : /login$|signup|published|approved|verified/.test(a) ? 'resolved' : /reset|role|incident|escalat/.test(a) ? 'high' : 'neutral')

export default function Audit() {
  const [action, setAction] = useState('')
  const [q, setQ] = useState('')
  const [actor, setActor] = useState('')
  const [page, setPage] = useState(0)
  const dq = useDebounced(q), da = useDebounced(actor)
  const { data, error, loading, reload } = useApi(() => api.audit({ action, q: dq, actor: da, limit: PAGE, offset: page * PAGE }), [action, dq, da, page])
  const [err, setErr] = useState('')

  async function exportCsv() {
    setErr('')
    try {
      const blob = await api.auditCsv({ action, q: dq, actor: da })
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'audit-log.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000)
    } catch (e) { setErr(e.message) }
  }
  if (error) return <ErrorBox error={error} onRetry={reload} />
  const reset = (fn) => (e) => { fn(e.target.value); setPage(0) }
  return (
    <>
      <PageHeader title="Audit log" subtitle="Who did what, and when. Only admins can see this page. Entries cannot be edited or deleted. Passwords, links and message text are never recorded.">
        <button className="btn-ghost" onClick={exportCsv}><Download className="h-4 w-4" aria-hidden /> Export CSV</button>
      </PageHeader>
      <Card className="mb-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <div><label className="label" htmlFor="aa">Action</label><select id="aa" className="field" value={action} onChange={reset(setAction)}><option value="">All actions</option>{(data?.actions || []).map((a) => <option key={a}>{a}</option>)}</select></div>
          <div><label className="label" htmlFor="ap">Person</label><input id="ap" className="field" placeholder="Name or email" value={actor} onChange={reset(setActor)} /></div>
          <div><label className="label" htmlFor="aq">Search</label><input id="aq" className="field" placeholder="Ticket number, text…" value={q} onChange={reset(setQ)} /></div>
        </div>
      </Card>
      {err && <p role="alert" className="mb-3 text-sm text-status-critical">{err}</p>}
      {loading && !data ? <Spinner /> : data.items.length === 0 ? <Empty title="No entries">Nothing matches these filters.</Empty> : (
        <div className="glass overflow-x-auto p-0">
          <table className="w-full text-left text-sm" data-testid="audit-table">
            <thead className="border-b border-line text-xs uppercase tracking-wide text-secondary"><tr><th className="p-3">Time</th><th className="p-3">Who</th><th className="p-3">Action</th><th className="p-3">On</th><th className="p-3">Details</th></tr></thead>
            <tbody>{data.items.map((r) => (
              <tr key={r.audit_id} className="border-b border-line/60 align-top last:border-0">
                <td className="whitespace-nowrap p-3 text-secondary">{fmtDate(r.at)}</td>
                <td className="p-3 text-heading">{r.actor_name}{r.actor_role && <span className="muted"> · {r.actor_role.replace('_', ' ')}</span>}</td>
                <td className="p-3"><Badge tone={tone(r.action)}>{r.action}</Badge></td>
                <td className="p-3 text-secondary">{r.target_id || '–'}</td>
                <td className="max-w-[320px] break-words p-3 text-secondary">{Object.entries(r.details || {}).map(([k, v]) => `${k}: ${v}`).join(' · ') || '–'}</td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {data && <div className="mt-4 flex items-center justify-between text-sm text-secondary"><span>{data.total} entries</span>
        <span className="flex gap-2"><button className="btn-ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</button><button className="btn-ghost" disabled={(page + 1) * PAGE >= data.total} onClick={() => setPage(page + 1)}>Older</button></span></div>}
    </>
  )
}
