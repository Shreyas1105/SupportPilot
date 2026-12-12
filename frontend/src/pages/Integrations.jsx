import { useState } from 'react'
import { Link } from 'react-router-dom'
import { GitBranch, Mail, Inbox, Cpu, Database, Layers } from 'lucide-react'
import { api } from '../lib/api'
import { timeAgo } from '../lib/format'
import { useAuth } from '../lib/auth.jsx'
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner, useApi } from '../components/ui.jsx'

function Tile({ icon: Icon, title, status, tone, children }) {
  return (
    <div className="glass p-5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5"><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-ai ring-1 ring-orange-200"><Icon className="h-[18px] w-[18px] text-primary" aria-hidden /></div><h3 className="font-display text-lg font-semibold text-heading">{title}</h3></div>
        <Badge tone={tone}>{status}</Badge>
      </div>
      <div className="muted mt-3 text-sm">{children}</div>
    </div>
  )
}

const btn = 'rounded-lg border border-line px-3 py-1.5 text-sm font-medium text-heading hover:bg-ai disabled:opacity-50'

export default function Integrations() {
  const { user } = useAuth()
  const { data, error, loading, reload } = useApi(() => api.integrations(), [])
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState(null)
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !data) return <Spinner />
  const { jira, email, inbox, llm, vector_store: vs, database: db } = data
  const isAdmin = user?.role === 'admin'

  async function run(name, fn, show) {
    setBusy(name); setMsg(null)
    try { const r = await fn(); setMsg({ ok: true, text: show(r) }) } catch (e) { setMsg({ ok: false, text: e.message || String(e) }) }
    setBusy(''); reload()
  }
  const checkText = (r) => ['jira', 'email', 'inbox'].map((k) => `${k}: ${r[k]?.message || (r[k]?.ok ? 'OK' : 'failed')}`).join(' · ')

  return (
    <>
      <PageHeader title="Integrations" subtitle="Real Jira, real email in and out, and the models and stores behind the answers. Nothing here is simulated." />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {isAdmin && <button className={btn} disabled={!!busy} onClick={() => run('check', api.checkIntegrations, checkText)}>{busy === 'check' ? 'Checking…' : 'Check connections'}</button>}
        <button className={btn} disabled={!!busy || !inbox.configured} onClick={() => run('poll', api.pollInbox, (r) => `Inbox checked: ${r.checked} read, ${r.tickets} new ticket(s), ${r.replies} repl${r.replies === 1 ? 'y' : 'ies'}, ${r.skipped} skipped, ${r.failed} failed.`)}>{busy === 'poll' ? 'Checking…' : 'Check inbox now'}</button>
        <button className={btn} disabled={!!busy} onClick={() => run('retry', api.retryIntegrations, (r) => `Retry finished. Jira: ${JSON.stringify(r.jira)} · Email: ${JSON.stringify(r.email)}`)}>{busy === 'retry' ? 'Retrying…' : 'Retry failed'}</button>
      </div>
      {msg && <p role="status" className={`mb-4 break-words rounded-lg px-3 py-2 text-sm ${msg.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-red-50 text-red-800'}`}>{msg.text}</p>}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <Tile icon={GitBranch} title="Jira" status={jira.configured ? 'Connected' : 'Not configured'} tone={jira.configured ? 'resolved' : 'medium'}>
          {jira.configured ? <>Project {jira.project}. {jira.total} issue{jira.total === 1 ? '' : 's'} created.{jira.tickets_without_issue > 0 && <> {jira.tickets_without_issue} ticket{jira.tickets_without_issue === 1 ? '' : 's'} have no issue yet. Use “Retry failed”.</>}</> : 'Set JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN and JIRA_PROJECT_KEY in the backend .env. Until then no issues are created.'}
        </Tile>
        <Tile icon={Mail} title="Email (outgoing)" status={!email.configured ? 'Not configured' : email.failed > 0 ? `${email.failed} failed` : 'SMTP'} tone={!email.configured ? 'medium' : email.failed > 0 ? 'high' : 'resolved'}>
          {email.configured ? <>Sending as {email.from}. {email.total} message{email.total === 1 ? '' : 's'} recorded.</> : 'Set SMTP_HOST, SMTP_USER and SMTP_PASSWORD in the backend .env. Until then no email is sent or recorded.'}
        </Tile>
        <Tile icon={Inbox} title="Email (incoming)" status={!inbox.configured ? 'Not configured' : inbox.last_error ? 'Error' : inbox.polling ? 'Polling' : 'Idle'} tone={!inbox.configured ? 'medium' : inbox.last_error ? 'high' : 'resolved'}>
          {inbox.configured ? <>Reading {inbox.mailbox} ({inbox.folder}) every {inbox.interval_seconds}s. {inbox.tickets_created} ticket{inbox.tickets_created === 1 ? '' : 's'} created from email.{inbox.last_run && <> Last check {timeAgo(inbox.last_run)}.</>}{inbox.last_error && <span className="block text-red-700">Last error: {inbox.last_error}</span>}</> : 'Set IMAP_HOST, IMAP_USER and IMAP_PASSWORD in the backend .env to turn emails sent to the support mailbox into tickets.'}
        </Tile>
        <Tile icon={Cpu} title="Language model" status={llm.provider === 'offline' ? 'Offline engine' : llm.provider} tone={llm.provider === 'offline' ? 'medium' : 'resolved'}>{llm.model}. {llm.provider === 'offline' && 'Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN on the backend to enable Workers AI.'}</Tile>
        <Tile icon={Layers} title="Knowledge search" status={vs.mode === 'chromadb' ? 'ChromaDB' : 'Local fallback'} tone={vs.mode === 'chromadb' ? 'resolved' : 'medium'}>{vs.articles} articles indexed. {vs.mode !== 'chromadb' && 'Run python -m scripts.build_index to enable semantic search.'}</Tile>
        <Tile icon={Database} title="Database" status={db.backend === 'supabase' ? 'Supabase' : 'SQLite'} tone={db.backend === 'supabase' ? 'resolved' : 'medium'}>{db.backend === 'sqlite' ? 'Using a local file. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY for Postgres.' : 'Postgres on Supabase.'}</Tile>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card title="Jira issues">
          {jira.items.length === 0 ? <Empty title="No issues yet" /> : <ul className="divide-y divide-line">{jira.items.map((j) => <li key={j.jira_id} className="flex items-center gap-3 py-2.5 text-sm"><b className="w-20 text-heading">{j.jira_issue_key}</b><Link to={`/tickets/${j.ticket_id}`} className="min-w-0 flex-1 truncate text-secondary hover:text-heading">{j.ticket_id}</Link><Badge tone={j.jira_status === 'Done' ? 'ok' : 'lav'}>{j.jira_status}</Badge><span className="muted w-14 text-right text-xs">{timeAgo(j.last_updated)}</span></li>)}</ul>}
        </Card>
        <Card title="Email sent">
          {email.items.length === 0 ? <Empty title="No emails yet" /> : <ul className="divide-y divide-line">{email.items.map((m) => <li key={m.notification_id} className="py-2.5 text-sm"><div className="flex items-center justify-between gap-2"><span className="truncate font-medium text-heading">{m.subject}</span><Badge tone={String(m.status).startsWith('failed') ? 'high' : 'muted'}>{String(m.status).startsWith('failed') ? 'failed' : m.status}</Badge></div><p className="muted text-xs">To {m.recipient} · {timeAgo(m.created_at)}</p>{String(m.status).startsWith('failed') && <p className="break-words text-xs text-red-700">{m.status}</p>}</li>)}</ul>}
        </Card>
        <Card title="Email received">
          {inbox.recent.length === 0 ? <Empty title="No emails received yet" /> : <ul className="divide-y divide-line">{inbox.recent.map((m) => <li key={m.message_id} className="py-2.5 text-sm"><div className="flex items-center justify-between gap-2"><span className="truncate font-medium text-heading">{m.subject || '(no subject)'}</span><Badge tone="muted">{m.outcome}</Badge></div><p className="muted text-xs">From {m.sender} · {timeAgo(m.received_at)}{m.ticket_id && <> · <Link className="underline" to={`/tickets/${m.ticket_id}`}>{m.ticket_id}</Link></>}</p></li>)}</ul>}
        </Card>
      </div>
    </>
  )
}
