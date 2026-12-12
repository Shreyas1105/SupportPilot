import { api } from '../lib/api'
import { colorForName, ms, pct } from '../lib/format'
import { Card, ErrorBox, PageHeader, Spinner, Stat, useApi } from '../components/ui.jsx'
import { AreaChart, BarList, Donut } from '../components/charts.jsx'
import { Bot, ArrowUpFromLine, Timer, Gauge, ThumbsUp, Star, RotateCcw, ShieldCheck } from 'lucide-react'

export default function Analytics() {
  const { data: d, error, loading, reload } = useApi(() => api.analytics(), [])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !d) return <Spinner />
  const k = d.tracking || {}
  const dash = (v, f) => (v === null || v === undefined ? '–' : f(v))
  return (
    <>
      <PageHeader title="Analytics" subtitle="Volume, mix, and how well the agents are doing against the project targets." />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat index={0} icon={Bot} label="Automation rate" value={pct(d.totals.automation_rate)} hint="resolved without a person" />
        <Stat index={1} icon={ArrowUpFromLine} label="Escalation rate" value={pct(d.totals.escalation_rate)} />
        <Stat index={2} icon={Timer} label="Avg answer time" value={ms(d.avg_response_ms)} hint="target under 5s" />
        <Stat index={3} icon={Gauge} label="Avg confidence" value={pct(d.avg_confidence)} />
      </div>
      <h2 className="mb-3 mt-8 font-display text-xl font-semibold text-heading">Outcomes confirmed by people</h2>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat index={0} icon={ThumbsUp} label="Fix confirmed" value={dash(k.confirmation_rate, pct)} hint={`${k.confirmed_fixed || 0} fixed · ${k.need_help || 0} needed help`} />
        <Stat index={1} icon={ShieldCheck} label="Verified answers that worked" value={dash(k.verified_answer_success, pct)} hint="knowledge-base answers confirmed by the requester" />
        <Stat index={2} icon={Star} label="Average rating" value={dash(k.avg_rating, (v) => `${v} / 5`)} hint={`${k.ratings || 0} rating${k.ratings === 1 ? '' : 's'}`} />
        <Stat index={3} icon={RotateCcw} label="Reopen rate" value={dash(k.reopen_rate, pct)} hint={`${k.reopened_tickets || 0} ticket${k.reopened_tickets === 1 ? '' : 's'} reopened`} />
      </div>
      <div className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat index={0} icon={Timer} label="SLA compliance" value={dash(k.sla_compliance, pct)} hint="resolved tickets that met their deadlines" />
        <Stat index={1} icon={ArrowUpFromLine} label="SLA breached now" value={k.sla_breached_open || 0} hint={`${k.sla_at_risk || 0} more at risk`} />
        <Stat index={2} icon={Bot} label="Unassigned" value={k.unassigned_open || 0} hint="open tickets with no owner" />
        <Stat index={3} icon={Gauge} label="Waiting for confirmation" value={k.awaiting_confirmation || 0} hint={`${k.auto_closed || 0} closed automatically so far`} />
      </div>
      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <Card title="Open tickets per person">{k.workload?.length ? <BarList data={k.workload} color="#1E293B" /> : <p className="muted text-sm">Nobody has an open ticket assigned.</p>}</Card>
        <Card title="How tickets were answered"><Donut data={(k.answer_tiers || []).map((x) => ({ ...x, name: ({ verified: 'Verified answer', suggested: 'AI-suggested', restricted: 'Handled by a person', none: 'No answer', unknown: 'Older tickets' })[x.name] || x.name }))} label="Tickets by answer type" /></Card>
      </div>
      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card title="Ticket volume, last 14 days" className="xl:col-span-3"><AreaChart data={d.volume} height={230} /></Card>
        <Card title="Category"><Donut data={d.by_category} label="Tickets by category" /></Card>
        <Card title="Priority"><Donut data={d.by_priority} label="Tickets by priority" colorFor={colorForName} /></Card>
        <Card title="Severity"><Donut data={d.by_severity} label="Tickets by severity" colorFor={colorForName} /></Card>
        <Card title="Escalations by team">{d.escalations_by_team.length ? <BarList data={d.escalations_by_team} /> : <p className="muted text-sm">No escalations yet.</p>}</Card>
        <Card title="Agent speed (average)">{d.agent_latency_ms.length ? <BarList data={d.agent_latency_ms} unit="ms" color="#1E293B" /> : <p className="muted text-sm">No agent runs yet.</p>}</Card>
        <Card title="Status">{d.by_status.length ? <BarList data={d.by_status} color="#64748B" colorFor={colorForName} /> : <p className="muted text-sm">No tickets yet.</p>}</Card>
      </div>
    </>
  )
}
