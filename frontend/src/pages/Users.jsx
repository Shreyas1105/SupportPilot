import { useEffect, useRef, useState } from 'react'
import { Copy, KeyRound, MailCheck, UserMinus } from 'lucide-react'
import { useAuth } from '../lib/auth.jsx'
import { api } from '../lib/api'
import { fmtDate } from '../lib/format'
import { Badge, Card, ErrorBox, PageHeader, Spinner, useApi } from '../components/ui.jsx'

export default function Users() {
  const { user } = useAuth()
  const dialog = useRef(null)
  const [target, setTarget] = useState(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  useEffect(() => { if (target) dialog.current?.showModal() }, [target])
  const { data, error, loading, reload } = useApi(() => api.adminUsers(), [])
  const [link, setLink] = useState(null)
  const [err, setErr] = useState('')
  const [copied, setCopied] = useState(false)

  async function remove() {
    if (busy || !target) return
    setBusy(true)
    setErr('')
    try {
      await api.removeUser(target.user_id, target.email)
      setNotice(`${target.name} was permanently deleted. Ticket history was retained.`)
      setLink(null)
      dialog.current.close()
      window.dispatchEvent(new Event('sp:approvals-changed'))
      reload()
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function makeLink(u) {
    setErr(''); setCopied(false)
    try { const r = await api.resetLink(u.user_id); setLink({ user: u, ...r }) } catch (e) { setErr(e.message) }
  }
  async function verify(u) { setErr(''); try { await api.markVerified(u.user_id); reload() } catch (e) { setErr(e.message) } }
  async function copy() { try { await navigator.clipboard.writeText(link.link); setCopied(true) } catch { setErr('Copy failed. Select the link and copy it by hand.') } }

  if (error) return <ErrorBox error={error} onRetry={reload} />
  return (
    <>
      <PageHeader title="Users" subtitle="Manage account access, verify email addresses and create one-time password reset links." />
      {notice && <p role="status" className="mb-4 rounded-xl bg-ai p-4 text-sm">{notice}</p>}
      {!target && err && <p role="alert" className="mb-3 text-sm text-status-critical">{err}</p>}
      <dialog ref={dialog} aria-labelledby="remove-title" aria-describedby="remove-description"
        onCancel={e => { if (busy) e.preventDefault() }} onClose={() => { setTarget(null); setErr('') }}
        className="w-full max-w-md rounded-2xl p-6 text-heading shadow-pop backdrop:bg-heading/50">
        <h2 id="remove-title" className="font-display text-xl font-bold">Permanently delete this user?</h2>
        <div id="remove-description" className="my-4 space-y-3 text-sm">
          <p className="break-all rounded-xl bg-page p-3"><b>{target?.name}</b><br />{target?.email}</p>
          <p>This permanently deletes the account, private chats and notifications. This cannot be undone.</p>
          <p>Ticket history and audit records stay available to staff. The email can be used for a new account without access to previous tickets.</p>
          {err && <p role="alert" className="text-status-critical">{err}</p>}
        </div>
        <div className="flex flex-wrap justify-end gap-2">
          <button className="btn-ghost" disabled={busy} onClick={() => dialog.current.close()}>Cancel</button>
          <button className="btn bg-red-700 text-white hover:bg-red-800" disabled={busy} onClick={remove}>{busy ? 'Deleting…' : 'Delete permanently'}</button>
        </div>
      </dialog>
      {link && (
        <Card title={`Reset link for ${link.user.name}`} className="mb-5">
          <p className="break-all rounded-xl bg-page p-3 font-mono text-xs text-heading" data-testid="reset-link">{link.link}</p>
          <p className="muted mt-2 text-xs">Give it to {link.user.name} privately (chat or in person). It expires in {link.expires_minutes} minutes and stops working after one use. It will not be shown again.</p>
          <div className="mt-3 flex gap-2"><button className="btn-primary" onClick={copy}><Copy className="h-4 w-4" aria-hidden /> {copied ? 'Copied' : 'Copy link'}</button><button className="btn-ghost" onClick={() => setLink(null)}>Hide</button></div>
        </Card>
      )}
      {loading && !data ? <Spinner /> : (
        <div className="glass overflow-x-auto p-0"><table className="w-full text-left text-sm" data-testid="users-table">
          <thead className="border-b border-line text-xs uppercase tracking-wide text-secondary"><tr><th className="p-3">Name</th><th className="p-3">Email</th><th className="p-3">Role</th><th className="p-3">Email check</th><th className="p-3">Joined</th><th className="p-3" /></tr></thead>
          <tbody>{data.items.map((u) => (
            <tr key={u.user_id} className="border-b border-line/60 last:border-0">
              <td className="p-3 font-medium text-heading">{u.name}</td><td className="p-3 text-secondary">{u.email}</td>
              <td className="p-3"><Badge tone="neutral">{u.role.replace('_', ' ')}</Badge></td>
              <td className="p-3">{u.email_verified ? <Badge tone="resolved">Confirmed</Badge> : <Badge tone="medium">Not confirmed</Badge>}</td>
              <td className="p-3 text-secondary">{fmtDate(u.created_at)}</td>
              <td className="p-3"><div className="flex flex-wrap justify-end gap-2 whitespace-nowrap">
                <button className="btn-ghost" onClick={() => makeLink(u)}><KeyRound size={16} aria-hidden /> Reset link</button>
                {!u.email_verified && <button className="btn-ghost" onClick={() => verify(u)}><MailCheck size={16} aria-hidden /> Mark confirmed</button>}
                {u.user_id !== user.user_id && <button className="btn-ghost !text-red-700 hover:!bg-red-50" disabled={loading || busy}
                  onClick={() => { setErr(''); setNotice(''); setTarget(u) }}><UserMinus size={16} aria-hidden /> Remove</button>}
              </div></td>
            </tr>))}</tbody></table></div>
      )}
    </>
  )
}
