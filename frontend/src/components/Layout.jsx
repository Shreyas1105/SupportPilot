import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, Link, useNavigate } from 'react-router-dom'
import Brand from './Brand.jsx'
import { BookOpen } from 'lucide-react'
import { Menu, X, MessagesSquare, LayoutDashboard, Ticket, Bot, Plug, BarChart3, Settings, Plus, LogOut, UserCheck, Info, FileText, Siren, BookPlus, ScrollText, Users as UsersIcon, MailCheck } from 'lucide-react'
import { useAuth } from '../lib/auth.jsx'
import { api } from '../lib/api'
import { ROLE_LABEL } from '../lib/format'
import NotificationBell from './NotificationBell.jsx'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true, roles: ['support_engineer', 'admin'] },
  { to: '/tickets', label: 'Tickets', icon: Ticket, roles: ['support_engineer', 'admin'], employeeLabel: 'My tickets', employee: true },
  { to: '/assistant', label: 'Support assistant', icon: MessagesSquare, roles: ['employee', 'support_engineer', 'admin'] },
  { to: '/knowledge', label: 'Knowledge base', icon: BookOpen, roles: ['employee', 'support_engineer', 'admin'] },
  { to: '/agents', label: 'AI Agent', icon: Bot, roles: ['support_engineer', 'admin'] },
  { to: '/integrations', label: 'Integrations', icon: Plug, roles: ['support_engineer', 'admin'] },
  { to: '/analytics', label: 'Analytics', icon: BarChart3, roles: ['support_engineer', 'admin'] },
  { to: '/incidents', label: 'Incidents', icon: Siren, roles: ['support_engineer', 'admin'] },
  { to: '/articles', label: 'Article drafts', icon: BookPlus, roles: ['support_engineer', 'admin'] },
  { to: '/reports', label: 'Reports', icon: FileText, roles: ['admin'] },
  { to: '/users', label: 'Users', icon: UsersIcon, roles: ['admin'] },
  { to: '/audit', label: 'Audit log', icon: ScrollText, roles: ['admin'] },
  { to: '/approvals', label: 'Approvals', icon: UserCheck, roles: ['admin'], badge: true },
  { to: '/settings', label: 'Settings', icon: Settings, roles: ['admin'] },
]

function navFor(user) {
  return NAV.filter((n) => n.roles.includes(user.role) || (user.role === 'employee' && n.employee))
    .map((n) => ({ ...n, label: user.role === 'employee' && n.employeeLabel ? n.employeeLabel : n.label }))
}

function UserChip({ user, onLogout, dark }) {
  const initial = (user.name || '?').trim().charAt(0).toUpperCase()
  return (
    <div className="flex items-center gap-3">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-ai font-display font-bold text-primary-hover" aria-hidden>{initial}</div>
      <div className="min-w-0 flex-1 leading-tight">
        <p className={`truncate text-sm font-semibold ${dark ? 'text-white' : 'text-heading'}`}>{user.name}</p>
        <p className={`truncate text-xs ${dark ? 'text-page/75' : 'text-secondary'}`}>{ROLE_LABEL[user.role]}</p>
      </div>
      <button onClick={onLogout} aria-label="Sign out" title="Sign out" className={`rounded-lg p-2 transition ${dark ? 'text-page hover:bg-white/10 hover:text-white' : 'text-secondary hover:bg-page hover:text-heading'}`}><LogOut className="h-4 w-4" aria-hidden /></button>
    </div>
  )
}

const POLL_MS = 30000

// Admins: number of access requests waiting. Employees with a pending request: notice, refreshed until an admin decides.
function useAccessStatus(user, pendingRole, refresh) {
  const [pendingCount, setPendingCount] = useState(0)
  const [notice, setNotice] = useState(null)
  const hadPending = useRef(pendingRole)

  const loadCount = useCallback(() => {
    if (user.role !== 'admin') return
    api.roleRequests('pending').then((r) => setPendingCount(r.pending || 0)).catch(() => {})
  }, [user.role])

  useEffect(() => {
    loadCount()
    window.addEventListener('sp:approvals-changed', loadCount)
    const t = user.role === 'admin' ? setInterval(loadCount, POLL_MS) : null
    return () => { window.removeEventListener('sp:approvals-changed', loadCount); if (t) clearInterval(t) }
  }, [user.role, loadCount])

  useEffect(() => {
    if (!pendingRole) return undefined
    const t = setInterval(() => { refresh().catch(() => {}) }, POLL_MS)
    return () => clearInterval(t)
  }, [pendingRole, refresh])

  useEffect(() => {
    if (hadPending.current && !pendingRole) {
      setNotice(user.role === 'employee'
        ? 'Your request for extra access was declined. Your account stays an employee account.'
        : `Your request was approved. You are now ${ROLE_LABEL[user.role]}.`)
    }
    hadPending.current = pendingRole
  }, [pendingRole, user.role])

  return { pendingCount, notice, dismiss: () => setNotice(null) }
}

function VerifyBanner() {
  const { user, emailAvailable } = useAuth()
  const [msg, setMsg] = useState(null)
  if (!user || user.email_verified !== false || !emailAvailable) return null
  return (
    <div role="status" data-testid="verify-banner" className="mb-5 flex flex-wrap items-center gap-3 rounded-2xl border border-status-medium/40 bg-status-medium/10 p-4 text-sm text-heading">
      <MailCheck className="h-4 w-4 shrink-0" aria-hidden />
      <p className="flex-1">Please confirm your email address. We sent a link to <b>{user.email}</b>.{msg && <span className="muted"> {msg}</span>}</p>
      <button className="underline" onClick={async () => { try { setMsg((await api.resendVerification(user.email)).message) } catch (e) { setMsg(e.message) } }}>Resend link</button>
    </div>
  )
}

function AccessBanner({ pendingRole, notice, dismiss }) {
  if (!pendingRole && !notice) return null
  return (
    <div role="status" data-testid="access-banner" className="mb-5 flex items-start gap-3 rounded-2xl border border-line bg-ai p-4 text-sm text-heading">
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden />
      <p className="flex-1">{pendingRole
        ? <>Your request for <b>{ROLE_LABEL[pendingRole]}</b> access is waiting for an admin. Until then you have employee access.</>
        : notice}</p>
      {!pendingRole && <button onClick={dismiss} className="text-secondary hover:text-heading" aria-label="Dismiss">Dismiss</button>}
    </div>
  )
}

export default function Layout() {
  const { user, logout, pendingRole, refresh } = useAuth()
  const nav = useNavigate()
  const items = navFor(user)
  const access = useAccessStatus(user, pendingRole, refresh)
  const signOut = () => { logout(); nav('/signin') }
  const drawer = useRef(null)
  const employee = user.role === 'employee'
  const close = () => drawer.current?.close()
  const groups = [
    ['Workspace', ['/', '/tickets', '/assistant', '/knowledge', '/incidents', '/articles']],
    ['Operations', ['/agents', '/analytics', '/reports', '/integrations']],
    ['Administration', ['/users', '/approvals', '/audit', '/settings']],
  ]
  const link = ({ to, label, icon: Icon, end, badge }) => (
    <NavLink key={to} to={to} end={end} onClick={close} className="nav-item">
      <Icon size={18} aria-hidden />{label}
      {badge && access.pendingCount > 0 && <span data-testid="approvals-count" className="ml-auto rounded-full bg-page px-2 text-xs text-heading">{access.pendingCount}</span>}
    </NavLink>
  )
  const menu = <>
    <div className="flex items-center justify-between px-2">
      <Link to="/" onClick={close}><Brand /></Link>
      <button className="p-2 lg:hidden" onClick={close} aria-label="Close menu"><X size={20} /></button>
    </div>
    <Link to="/tickets/new" onClick={close} className="btn mt-5 bg-page text-heading hover:bg-ai"><Plus size={17} /> New ticket</Link>
    <nav aria-label="Main" className="min-h-0 flex-1 overflow-y-auto pb-4">
      {groups.map(([title, paths]) => {
        const links = paths.map(path => items.find(item => item.to === path)).filter(Boolean)
        return links.length > 0 && <div key={title}>
          <p className="mb-1 mt-5 px-3 text-[10px] font-bold uppercase tracking-[.16em] text-page/70">{title}</p>
          {links.map(link)}
        </div>
      })}
    </nav>
    <div className="border-t border-white/15 pt-4"><UserChip user={user} onLogout={signOut} dark /></div>
  </>
  return (
    <div className="flex min-h-screen">
      {!employee && <aside className="rail sticky top-0 hidden lg:flex">{menu}</aside>}
      <dialog className="rail m-0 max-h-none open:flex backdrop:bg-heading/40" ref={drawer} aria-label="Navigation" onClick={e => { if (e.clientX > e.currentTarget.offsetWidth) close() }}>{menu}</dialog>
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 border-b border-line bg-white/95 backdrop-blur">
          <div className="mx-auto flex max-w-[1300px] items-center gap-3 px-4 py-3 sm:px-6 lg:px-8">
            <button className="p-1 lg:hidden" aria-label="Open menu" onClick={() => drawer.current.showModal()}><Menu size={23} /></button>
            <Link className={employee ? 'flex' : 'flex lg:hidden'} to="/"><Brand /></Link>
            {employee ? <nav aria-label="Main" className="hidden shrink-0 lg:flex xl:ml-8 xl:gap-2">{items.map(link)}</nav>
              : <span className="hidden text-sm font-semibold lg:block">{ROLE_LABEL[user.role]} workspace</span>}
            <div className="ml-auto"><NotificationBell /></div>
            <div className="hidden min-w-0 max-w-[260px] border-l border-line pl-4 lg:block">
              {employee ? <UserChip user={user} onLogout={signOut} /> : <span className="block truncate text-sm text-secondary">{user.email}</span>}
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-[1300px] p-4 sm:p-6 lg:p-8">
          <VerifyBanner /><AccessBanner pendingRole={pendingRole} notice={access.notice} dismiss={access.dismiss} /><Outlet />
        </main>
      </div>
    </div>
  )
}
