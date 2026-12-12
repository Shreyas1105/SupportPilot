import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import AuthShell from './AuthShell.jsx'

export default function ResetPassword() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const [pw, setPw] = useState('')
  const [pw2, setPw2] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState(null)

  async function submit(e) {
    e.preventDefault()
    if (pw.length < 8) return setError('Use at least 8 characters.')
    if (pw !== pw2) return setError('The two passwords do not match.')
    setBusy(true); setError(null)
    try { await api.resetPassword(token, pw); setDone(true) } catch (err) { setError(err.message) }
    setBusy(false)
  }

  return (
    <AuthShell title="Choose a new password" subtitle="You will be signed out everywhere else." footer={<Link to="/signin" className="font-semibold text-primary-hover hover:underline">Back to sign in</Link>}>
      {!token ? <p role="alert" className="rounded-xl border border-status-critical/30 bg-status-critical/5 p-3 text-sm text-status-critical">This link is incomplete. Open the link from your email again, or <Link className="underline" to="/forgot-password">request a new one</Link>.</p>
        : done ? <p role="status" data-testid="reset-done" className="rounded-xl border border-line bg-ai p-4 text-sm text-heading">Your password was changed. <Link to="/signin" className="font-semibold text-primary-hover underline">Sign in</Link> with the new one.</p>
        : (
          <form onSubmit={submit} className="space-y-4">
            <div><label className="label" htmlFor="np">New password</label><input id="np" type="password" required minLength={8} autoComplete="new-password" className="field" value={pw} onChange={(e) => setPw(e.target.value)} /></div>
            <div><label className="label" htmlFor="np2">Repeat the password</label><input id="np2" type="password" required autoComplete="new-password" className="field" value={pw2} onChange={(e) => setPw2(e.target.value)} /></div>
            {error && <p role="alert" className="rounded-xl border border-status-critical/30 bg-status-critical/5 p-3 text-sm text-status-critical">{error} {/expired|used|invalid/.test(error) && <Link className="underline" to="/forgot-password">Request a new link</Link>}</p>}
            <button className="btn-primary w-full" disabled={busy}>{busy ? <><Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Saving</> : 'Change password'}</button>
          </form>
        )}
    </AuthShell>
  )
}
