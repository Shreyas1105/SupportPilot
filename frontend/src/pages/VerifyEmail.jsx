import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth.jsx'
import AuthShell from './AuthShell.jsx'

export default function VerifyEmail() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const { user, refresh } = useAuth()
  const [state, setState] = useState(token ? 'working' : 'bad')
  const [error, setError] = useState(null)

  const sent = useRef('')   // the link works once, and React's dev mode runs effects twice, so send only one request per link
  useEffect(() => {
    if (!token || sent.current === token) return
    sent.current = token
    api.verifyEmail(token).then(() => { setState('ok'); if (user) refresh().catch(() => {}) })
      .catch((e) => { setState('bad'); setError(e.message) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  return (
    <AuthShell title="Confirm your email" subtitle="One quick check." footer={<Link to={user ? '/' : '/signin'} className="font-semibold text-primary-hover hover:underline">{user ? 'Go to SupportPilot' : 'Go to sign in'}</Link>}>
      {state === 'working' && <p className="flex items-center gap-2 text-sm text-secondary"><Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Checking your link</p>}
      {state === 'ok' && <p role="status" data-testid="verify-ok" className="rounded-xl border border-line bg-ai p-4 text-sm text-heading">Thank you. Your email address is confirmed.</p>}
      {state === 'bad' && <p role="alert" data-testid="verify-bad" className="rounded-xl border border-status-critical/30 bg-status-critical/5 p-3 text-sm text-status-critical">{error || 'This link is incomplete.'} Sign in and use "Resend link" in the yellow bar to get a new one.</p>}
    </AuthShell>
  )
}
