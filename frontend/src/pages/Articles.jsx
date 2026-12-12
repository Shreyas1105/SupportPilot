import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { fmtDate } from '../lib/format'
import { useAuth } from '../lib/auth.jsx'
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner, useApi } from '../components/ui.jsx'

const TABS = [['pending', 'Waiting for approval'], ['published', 'Published'], ['rejected', 'Rejected']]

export default function Articles() {
  const { user } = useAuth()
  const admin = user.role === 'admin'
  const [tab, setTab] = useState('pending')
  const { data, error, loading, reload } = useApi(() => api.kbArticles(tab), [tab])
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')

  async function decide(a, publish) {
    setBusy(a.article_id); setErr('')
    try { await (publish ? api.kbPublish(a.article_id) : api.kbReject(a.article_id)); reload() } catch (e) { setErr(e.message) }
    setBusy('')
  }
  if (error) return <ErrorBox error={error} onRetry={reload} />
  return (
    <>
      <PageHeader title="Article drafts" subtitle="Fixes written up by engineers. Once an admin approves an article, SupportPilot can use it to answer similar tickets." />
      <div role="tablist" className="mb-4 flex flex-wrap gap-2">{TABS.map(([k, label]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`rounded-full px-3.5 py-1.5 text-sm ring-1 transition ${tab === k ? 'bg-sidebar text-white ring-sidebar' : 'bg-white text-heading ring-line hover:bg-page'}`}>{label}</button>)}</div>
      {err && <p role="alert" className="mb-3 text-sm text-status-critical">{err}</p>}
      {loading && !data ? <Spinner /> : data.items.length === 0 ? <Empty title="Nothing here">{tab === 'pending' ? 'Open a solved ticket and choose "Turn into article" to write one.' : 'No articles in this list.'}</Empty> : (
        <ul className="space-y-4" data-testid="article-list">{data.items.map((a) => (
          <li key={a.article_id}><Card>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div><h2 className="font-display text-lg font-semibold text-heading">{a.title}</h2><p className="muted text-sm">{a.drafted_name} · {fmtDate(a.created_at)}{a.source_ticket_id && <> · from <Link className="underline" to={`/tickets/${a.source_ticket_id}`}>{a.source_ticket_id}</Link></>}</p></div>
              <div className="flex gap-2"><Badge tone="neutral">{a.category}</Badge><Badge tone={a.status === 'published' ? 'resolved' : a.status === 'rejected' ? 'critical' : 'medium'}>{a.status}</Badge></div>
            </div>
            <p className="mt-3 whitespace-pre-wrap text-[15px] text-heading">{a.content}</p>
            {a.status !== 'pending' && a.reviewed_by && <p className="muted mt-2 text-xs">Reviewed by {a.reviewed_by}</p>}
            {a.status === 'pending' && admin && <div className="mt-3 flex justify-end gap-2"><button className="btn-ghost" disabled={busy === a.article_id} onClick={() => decide(a, false)}>Reject</button><button className="btn-primary" disabled={busy === a.article_id} onClick={() => decide(a, true)}>Publish</button></div>}
            {a.status === 'pending' && !admin && <p className="muted mt-2 text-xs">Waiting for an admin.</p>}
          </Card></li>))}</ul>
      )}
    </>
  )
}
