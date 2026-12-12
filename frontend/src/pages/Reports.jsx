import { useState } from 'react'
import { Mail, Printer, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { Badge, Card, ErrorBox, PageHeader, Spinner, Stat, useApi } from '../components/ui.jsx'

const fmt = (iso) => new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

export default function Reports() {
  const [days, setDays] = useState(7)
  const { data: r, error, loading, reload } = useApi(() => api.reportSummary(days), [days])
  const hist = useApi(() => api.reportHistory(), [])
  const [sending, setSending] = useState(false)
  const [note, setNote] = useState(null)

  async function send() {
    setSending(true); setNote(null)
    try { const out = await api.reportSend(days); setNote({ ok: out.status.includes('sent to'), text: out.status }); hist.reload() }
    catch (e) { setNote({ ok: false, text: e.message }) }
    setSending(false)
  }

  if (error) return <ErrorBox error={error} onRetry={reload} />
  return (
    <>
      <PageHeader title="Executive summary" subtitle="A one-page report in plain words. It is built only from real ticket data, with no AI-written guesses.">
        <div className="flex flex-wrap items-center gap-2 print:hidden">
          <label className="sr-only" htmlFor="days">Period</label>
          <select id="days" className="field !w-auto" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={7}>Last 7 days</option><option value={14}>Last 14 days</option><option value={30}>Last 30 days</option>
          </select>
          <button className="btn-ghost" onClick={() => window.print()}><Printer className="h-4 w-4" aria-hidden /> Print / PDF</button>
          <button className="btn-primary" onClick={send} disabled={sending}>{sending ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Mail className="h-4 w-4" aria-hidden />} Email to admins now</button>
        </div>
      </PageHeader>
      {note && <p role="status" className={`mb-4 rounded-xl border p-3 text-sm ${note.ok ? 'border-status-low/30 text-heading' : 'border-status-high/30 text-secondary'}`}>{note.text}</p>}
      {loading && !r ? <Spinner /> : r && (
        <div className="space-y-5" data-testid="report">
          <Card title={`${fmt(r.period_start)} to ${fmt(r.period_end)}`}><p className="text-[15px] text-heading">{r.headline}</p></Card>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat index={0} label="Raised" value={r.totals.raised} hint={`${r.totals.previous} the period before`} />
            <Stat index={1} label="Resolved or closed" value={r.totals.resolved} />
            <Stat index={2} label="Targets met" value={r.sla.compliance_pct === null ? '–' : `${r.sla.compliance_pct}%`} hint={`${r.sla.judged} finished tickets`} />
            <Stat index={3} label="Open, no owner" value={r.totals.unassigned_open} />
          </div>
          <div className="grid gap-5 md:grid-cols-2">
            <Card title="Wins"><ul className="space-y-2 text-sm text-heading">{r.wins.map((w) => <li key={w}>• {w}</li>)}</ul></Card>
            <Card title="Risks"><ul className="space-y-2 text-sm text-heading">{r.risks.map((w) => <li key={w}>• {w}</li>)}</ul></Card>
          </div>
          <Card title="What people asked about">
            {r.trends.length === 0 ? <p className="muted text-sm">No tickets in this period.</p> : (
              <ul className="space-y-1.5 text-sm">{r.trends.map((t) => (
                <li key={t.category} className="flex items-center justify-between gap-3"><span className="text-heading">{t.category}</span>
                  <span className="flex items-center gap-2"><span className="muted">before: {t.previous}</span><Badge tone={t.change > 0 ? 'high' : 'neutral'}>{t.count}</Badge></span></li>))}</ul>)}
          </Card>
        </div>
      )}
      <div className="print:hidden">
        <h2 className="mb-3 mt-8 font-display text-xl font-semibold text-heading">Sent reports</h2>
        <Card pad>
          {(hist.data?.items || []).length === 0 ? <p className="muted text-sm">Nothing sent yet. Turn on REPORT_ENABLED to send one automatically each week.</p> : (
            <ul className="space-y-1.5 text-sm">{hist.data.items.map((h) => <li key={h.run_id} className="flex flex-wrap justify-between gap-2"><span className="text-heading">{fmt(h.created_at)} · {h.days} days</span><span className="muted">{h.status}</span></li>)}</ul>)}
        </Card>
      </div>
    </>
  )
}
