import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import AuthShell from './AuthShell.jsx'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)
  const [error, setError] = useState(null)

  async function submit(e) {
    e.preventDefault(); setBusy(true); setError(null)
    try { setDone(await api.forgotPassword(email.trim())) } catch (err) { setError(err.message) }
    setBusy(false)
  }

  return (
    <AuthShell title="Forgot your password?" subtitle="Enter your email and we will send a link to choose a new one." footer={<Link to="/signin" className="font-semibold text-primary-hover hover:underline">Back to sign in</Link>}>
      {done ? (
        <p role="status" data-testid="forgot-done" className="rounded-xl border border-line bg-ai p-4 text-sm text-heading">{done.message}{done.email_available ? ' The link works once and expires in an hour.' : ''}</p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <div><label className="label" htmlFor="fe">Email</label><input id="fe" type="email" required autoComplete="email" className="field" placeholder="name@gmail.com" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
          {error && <p role="alert" className="rounded-xl border border-status-critical/30 bg-status-critical/5 p-3 text-sm text-status-critical">{error}</p>}
          <button className="btn-primary w-full" disabled={busy}>{busy ? <><Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Sending</> : 'Send reset link'}</button>
        </form>
      )}
    </AuthShell>
  )
}
