import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, Eye, EyeOff, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth.jsx'
import AuthShell from './AuthShell.jsx'

export default function SignIn() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const loc = useLocation()
  const [f, setF] = useState({ email: '', password: '' })
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [needsVerify, setNeedsVerify] = useState(false)
  const [resent, setResent] = useState(null)
  if (user) return <Navigate to={loc.state?.from || '/'} replace />

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setError(null)
    try { await login(f.email.trim(), f.password); nav(loc.state?.from || '/', { replace: true }) }
    catch (err) { setError(err.message); setNeedsVerify(err.status === 403); setBusy(false) }
  }

  return (
    <AuthShell title="Welcome back" subtitle="Sign in to your support workspace." footer={<>New here? <Link to="/signup" className="font-semibold text-primary-hover hover:underline">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate={false}>
        <div><label className="label" htmlFor="email">Email</label><input id="email" type="email" required autoComplete="email" className="field" placeholder="name@company.com" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></div>
        <div>
          <label className="label" htmlFor="password">Password</label>
          <div className="relative">
            <input id="password" placeholder="Enter your password" type={show ? 'text' : 'password'} required autoComplete="current-password" className="field !pr-11" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
            <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'} className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-secondary hover:text-heading">{show ? <EyeOff className="h-4 w-4" aria-hidden /> : <Eye className="h-4 w-4" aria-hidden />}</button>
          </div>
        </div>
        <p className="-mt-1 text-right text-sm"><Link to="/forgot-password" className="font-medium text-primary-hover hover:underline">Forgot password?</Link></p>
        {error && <p role="alert" className="rounded-xl border border-status-critical/30 bg-status-critical/5 p-3 text-sm text-status-critical">{error}{needsVerify && <> <button type="button" className="underline" onClick={async () => { try { setResent((await api.resendVerification(f.email.trim())).message) } catch (e) { setResent(e.message) } }}>Send the link again</button></>}</p>}
        {resent && <p role="status" className="text-sm text-secondary">{resent}</p>}
        <button className="btn-primary w-full" disabled={busy}>{busy ? <><Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Signing in</> : <>Sign in <ArrowRight size={17} aria-hidden /></>}</button>
      </form>
    </AuthShell>
  )
}
