import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { BookOpen, Mail, GitBranch, CheckCircle2, ArrowUpFromLine, Clock, ExternalLink, AlertTriangle, ShieldAlert, RotateCcw, UserRound, ShieldCheck, Mic, Siren } from 'lucide-react'
import { api } from '../lib/api'
import { ANSWER_TIER_LABEL, LEVEL_HEX, LEVEL_TONE, SLA_LABEL, SLA_TONE, STATUS_TONE, dueText, fmtDate, isStaff, ms, parseStep, pct, timeAgo } from '../lib/format'
import { useAuth } from '../lib/auth.jsx'
import { Badge, Card, ErrorBox, Spinner, useApi } from '../components/ui.jsx'
import PipelineTimeline from '../components/PipelineTimeline.jsx'
import Conversation from '../components/Conversation.jsx'
import FeedbackPanel from '../components/FeedbackPanel.jsx'
import ProgressTracker from '../components/ProgressTracker.jsx'
import Attachments from '../components/Attachments.jsx'
import { ArticleDraftButton, IncidentButton } from '../components/StaffTicketTools.jsx'
import { ScoreRing } from '../components/charts.jsx'

const REFRESH_MS = 8000

function SlaLine({ label, clock }) {
  if (!clock || !clock.due) return null
  return (
    <p className="flex items-center gap-1.5">
      <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden /> <span>{label}</span>
      <Badge tone={SLA_TONE[clock.state]}>{SLA_LABEL[clock.state]}</Badge>
      <span className="muted text-xs">{dueText(clock)}</span>
    </p>
  )
}

function AnswerCard({ t, response, escalation, steps, restrictedReason }) {
  const tier = t.answer_tier
  return (
    <Card ai title={escalation ? 'Handed to a human' : 'Suggested resolution'}>
      {escalation && (
        <div className="mb-4 rounded-xl border border-status-high/40 bg-white p-4 text-sm">
          <p className="flex items-center gap-2 font-semibold text-primary-hover"><ArrowUpFromLine className="h-4 w-4" aria-hidden /> Escalated to {escalation.assigned_team}</p>
          <p className="mt-1 text-heading">{escalation.escalation_reason}</p>
          <p className="muted mt-1 text-xs">Escalation {escalation.status.toLowerCase()} · {timeAgo(escalation.created_at)}</p>
        </div>
      )}
      {tier === 'suggested' && steps.length > 0 && (
        <div role="note" data-testid="unverified-banner" className="mb-4 flex gap-2.5 rounded-xl border border-status-medium/50 bg-status-medium/10 p-3.5 text-sm text-heading">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <p><b>AI-suggested, unverified.</b> No knowledge-base article matched your issue. These are general first steps written by an AI model. A support engineer will review them. Only try steps you are comfortable with.
            {response?.review_status === 'approved' && <span className="mt-1 block font-semibold text-status-resolved"><ShieldCheck className="mr-1 inline h-4 w-4" aria-hidden />A support engineer checked these steps.</span>}
            {response?.review_status === 'rejected' && <span className="mt-1 block font-semibold text-status-critical">A support engineer rejected these steps. Please wait for their reply.</span>}</p>
        </div>
      )}
      {tier === 'restricted' && (
        <div role="note" data-testid="restricted-banner" className="mb-4 flex gap-2.5 rounded-xl border border-line bg-white p-3.5 text-sm text-heading">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden />
          <p><b>A person will handle this.</b> {restrictedReason || 'For security incidents, critical outages and access changes SupportPilot does not generate an answer.'} Related guidance found in the knowledge base is listed below.</p>
        </div>
      )}
      {steps.length > 0 ? (
        <>
          {!escalation && tier === 'verified' && <p className="mb-3 flex items-center gap-2 text-sm text-status-resolved"><CheckCircle2 className="h-4 w-4" aria-hidden /> Verified answer from the knowledge base, {pct(response.confidence_score)} confidence</p>}
          {escalation && tier === 'verified' && <p className="muted mb-3 text-sm">Interim steps from the knowledge base, while the team picks it up:</p>}
          <ol className="space-y-3">
            {steps.map((s, i) => (
              <motion.li key={i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.06 }} className="flex gap-3">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-white">{i + 1}</span>
                <div><p className="text-[15px] text-heading">{s.text}</p>{s.source && <p className="muted mt-0.5 flex items-center gap-1 text-xs"><BookOpen className="h-3 w-3" aria-hidden /> {s.source}</p>}</div>
              </motion.li>
            ))}
          </ol>
        </>
      ) : tier !== 'restricted' && (
        <p className="text-sm text-heading">{response ? 'The knowledge base has no verified procedure for this issue, so no steps were generated. A person will reply.' : 'No resolution has been generated yet.'}</p>
      )}
      {response && response.provider !== 'none' && <p className="muted mt-4 text-xs">{ANSWER_TIER_LABEL[tier] || 'Answer'} · generated by {response.provider} ({response.model}) in {ms(response.processing_time_ms)}</p>}
    </Card>
  )
}

export default function TicketDetail() {
  const { id } = useParams()
  const { user: me } = useAuth()
  const staff = isStaff(me)
  const [params] = useSearchParams()
  const { data, error, loading, reload } = useApi(() => api.getTicket(id), [id])
  const canAssignOthers = me.role === 'admin'
  const team = useApi(() => (canAssignOthers ? api.staff() : Promise.resolve({ items: [] })), [canAssignOthers])
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')
  const [reason, setReason] = useState('')

  // Keep the page fresh without a manual refresh: replies, assignment and status changes show up by themselves.
  useEffect(() => {
    const t = setInterval(() => { if (!document.hidden) reload() }, REFRESH_MS)
    return () => clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  if (loading && !data) return <Spinner label="Loading ticket" />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  const { ticket: t, user, response, escalation, jira, agent_runs: runs, notifications, timeline, can, sla, assignee } = data
  const steps = (response?.steps || []).map(parseStep)
  const restrictedReason = timeline.find((e) => e.action === 'ai_restricted')?.text

  async function act(fn) {
    setBusy(true); setActionError('')
    try { await fn(); reload() } catch (e) { setActionError(e.message || 'That did not work.') } finally { setBusy(false) }
  }
  const setStatus = (status) => act(() => api.setStatus(id, status, undefined))
  const assignTo = (who) => act(() => api.assign(id, who))

  return (
    <div className="space-y-5">
      <div className="glass flex flex-wrap items-start justify-between gap-4 p-5 sm:p-6">
        <div className="min-w-0">
          <Link to="/tickets" className="muted text-sm hover:text-heading">All tickets</Link>
          <h1 className="mt-1 font-display text-2xl font-bold text-heading sm:text-3xl">{t.subject}</h1>
          <p className="muted mt-1 text-sm">{t.ticket_id} · {user ? `${user.name} (${user.email})` : 'Deleted user'}{user?.department ? ` · ${user.department}` : ''} · {fmtDate(t.created_at)}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Badge tone={STATUS_TONE[t.status] || 'lav'}>{t.status}</Badge>
            <Badge tone="lav">{t.category}</Badge>
            <Badge tone={LEVEL_TONE[t.priority]}>{t.priority} priority</Badge>
            <Badge tone={LEVEL_TONE[t.severity]}>{t.severity} severity</Badge>
            {staff && data.chain?.level > 0 && <Badge tone="high">Escalation level {data.chain.level} of {data.chain.max}</Badge>}
            {t.source === 'voice' && <Badge tone="neutral"><Mic className="h-3 w-3" aria-hidden /> Spoken</Badge>}
            {t.reopen_count > 0 && <Badge tone="high"><RotateCcw className="h-3 w-3" aria-hidden /> Reopened {t.reopen_count}×</Badge>}
            <Badge tone="neutral"><UserRound className="h-3 w-3" aria-hidden /> {assignee ? (staff ? `Assigned to ${assignee.name}` : `Handled by ${assignee.name}`) : staff ? 'Unassigned' : 'Waiting for an engineer'}</Badge>
            {staff && jira && <Badge tone="neutral"><GitBranch className="h-3 w-3" aria-hidden /> {jira.jira_issue_key} · {jira.jira_status}</Badge>}
          </div>
        </div>
        <div className="flex items-center gap-4">
          <ScoreRing value={t.severity_score ?? 0} label="severity" tone={LEVEL_HEX[t.severity]} />
          <div className="space-y-1 text-sm text-heading" data-testid="sla">
            <SlaLine label="First response" clock={sla?.response} />
            <SlaLine label="Resolution" clock={sla?.resolution} />
          </div>
        </div>
      </div>

      {params.get('files') === 'failed' && <p role="alert" className="rounded-xl border border-status-high/40 bg-status-high/10 p-3 text-sm text-heading">Your ticket was created, but some files could not be attached. Add them again under "Screenshots and files" below.</p>}
      {data.incident && (
        <div role="status" data-testid="incident-banner" className={`flex items-start gap-3 rounded-2xl border p-4 text-sm text-heading ${data.incident.status === 'open' ? 'border-status-high/40 bg-status-high/10' : 'border-status-resolved/30 bg-status-resolved/10'}`}>
          <Siren className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <div><p className="font-semibold">{data.incident.status === 'open' ? 'Part of a bigger issue we are working on' : 'Bigger issue resolved'}: {data.incident.title}</p>
            {data.incident.last_update && <p className="mt-1">Latest update{data.incident.last_update_at ? ` (${timeAgo(data.incident.last_update_at)})` : ''}: {data.incident.last_update}</p>}</div>
        </div>
      )}

      <ProgressTracker progress={data.progress} updatedAt={t.updated_at} />

      <div className="grid gap-5 xl:grid-cols-[1.25fr_1fr]">
        <div className="space-y-5">
          {can.feedback && <FeedbackPanel ticketId={id} status={t.status} onChanged={reload} />}
          <AnswerCard t={t} response={response} escalation={escalation} steps={steps} restrictedReason={restrictedReason} />

          <Card title="Conversation and history"><Conversation ticketId={id} timeline={timeline} can={can} staff={staff} onChanged={reload} /></Card>
          <Card title="Description"><p className="whitespace-pre-wrap text-[15px] text-heading">{t.description}</p></Card>
          <Attachments ticketId={id} items={data.attachments || []} canAdd={!!can.comment} user={me} staff={staff} onChanged={reload} />
          {response?.retrieved?.length > 0 && (
            <Card title="Knowledge used">
              <ul className="space-y-2">{response.retrieved.map((a, i) => <li key={i} className="flex items-center justify-between gap-3 rounded-xl bg-page px-3 py-2 ring-1 ring-line"><span className="text-heading">{a.title}</span><Badge tone="muted">{a.category} · {pct(a.score)}</Badge></li>)}</ul>
            </Card>
          )}
        </div>

        <div className="space-y-5">
          <Card ai title="Agent activity"><PipelineTimeline runs={runs} /></Card>

          {staff && (
            <Card title="Support actions">
              {actionError && <p role="alert" className="mb-3 text-sm text-status-critical">{actionError}</p>}
              {can.change_status && (
                <div className="flex flex-wrap gap-2">
                  <button className="btn-ghost" disabled={busy} onClick={() => setStatus('In Progress')}>Start work</button>
                  <button className="btn-primary" disabled={busy} onClick={() => setStatus('Resolved')}>Mark resolved</button>
                  <button className="btn-ghost" disabled={busy} onClick={() => setStatus('Closed')}>Close</button>
                </div>
              )}
              <div className="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
                <ArticleDraftButton ticketId={id} status={t.status} />
                <IncidentButton ticketId={id} incident={data.incident} onChanged={reload} />
              </div>
              <div className="mt-4 border-t border-line pt-4">
                <p className="mb-2 text-sm font-medium text-heading">Assignment</p>
                <div className="flex flex-wrap items-center gap-2">
                  {assignee?.user_id !== me.user_id && <button className="btn-ghost" disabled={busy || t.status === 'Closed'} onClick={() => assignTo('me')}>Assign to me</button>}
                  {assignee && (can.assign_others || assignee.user_id === me.user_id) && <button className="btn-ghost" disabled={busy || t.status === 'Closed'} onClick={() => assignTo(null)}>Unassign</button>}
                </div>
                {can.assign_others && (
                  <div className="mt-2">
                    <label htmlFor="assignee" className="sr-only">Assign to</label>
                    <select id="assignee" className="field" value={assignee?.user_id || ''} disabled={busy || t.status === 'Closed'} onChange={(e) => e.target.value && assignTo(e.target.value)}>
                      <option value="">Assign to someone…</option>
                      {(team.data?.items || []).map((p) => <option key={p.user_id} value={p.user_id}>{p.name} ({p.role === 'admin' ? 'admin' : 'engineer'}, {p.open_tickets} open)</option>)}
                    </select>
                  </div>
                )}
              </div>
              {can.review_suggestion && (
                <div className="mt-4 border-t border-line pt-4" data-testid="review-suggestion">
                  <p className="mb-1 text-sm font-medium text-heading">Review the AI-suggested steps</p>
                  <p className="muted mb-2 text-xs">The requester sees them labelled unverified until you decide.</p>
                  <div className="flex gap-2">
                    <button className="btn-primary" disabled={busy} onClick={() => act(() => api.reviewSuggestion(id, 'approve'))}>Approve steps</button>
                    <button className="btn-ghost" disabled={busy} onClick={() => act(() => api.reviewSuggestion(id, 'reject'))}>Reject</button>
                  </div>
                </div>
              )}
            </Card>
          )}

          {can.reopen && (
            <Card title="Reopen this ticket">
              <p className="muted mb-2 text-sm">{staff ? 'Put it back in the queue.' : 'Problem back? Tell us what happened and an engineer will pick it up again.'}</p>
              {actionError && !staff && <p role="alert" className="mb-2 text-sm text-status-critical">{actionError}</p>}
              <label htmlFor="reopen-reason" className="sr-only">Reason</label>
              <textarea id="reopen-reason" className="field min-h-[72px]" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="What is still wrong?" />
              <button className="btn-primary mt-2" disabled={busy || reason.trim().length < 3} onClick={() => act(async () => { await api.reopen(id, reason.trim()); setReason('') })}>Reopen ticket</button>
            </Card>
          )}

          <Card title="Emails sent">
            {notifications.length === 0 ? <p className="muted text-sm">No emails yet.</p> : (
              <ul className="space-y-2">{notifications.map((n) => (
                <li key={n.notification_id} className="rounded-xl bg-page p-3 ring-1 ring-line">
                  <p className="flex items-center gap-2 text-sm font-medium text-heading"><Mail className="h-3.5 w-3.5 shrink-0" aria-hidden /> <span className="truncate">{n.subject}</span></p>
                  <p className="muted mt-0.5 text-xs">To {n.recipient} · {String(n.status).startsWith('failed') ? 'failed' : n.status} · {timeAgo(n.created_at)}</p>
                </li>))}</ul>
            )}
          </Card>
          {staff && jira && (
            <Card title="Jira">
              <p className="flex items-center gap-2 text-sm text-heading"><GitBranch className="h-4 w-4" aria-hidden /> <b>{jira.jira_issue_key}</b> <Badge tone={jira.jira_status === 'Done' ? 'resolved' : 'neutral'}>{jira.jira_status}</Badge></p>
              <p className="muted mt-1 text-xs"><a href={jira.jira_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-secondary hover:text-heading">Open in Jira <ExternalLink className="h-3 w-3" aria-hidden /></a></p>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
