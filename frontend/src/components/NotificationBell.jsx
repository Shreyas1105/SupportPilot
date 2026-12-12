import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell } from 'lucide-react'
import { api } from '../lib/api'
import { timeAgo } from '../lib/format'

const POLL_MS = 20000

/** In-app notifications: assignments, replies, resolutions, SLA warnings. Polls while the tab is open. */
export default function NotificationBell({ dark = false }) {
  const nav = useNavigate()
  const [data, setData] = useState({ items: [], unread: 0 })
  const [open, setOpen] = useState(false)
  const box = useRef(null)

  const load = useCallback(() => { api.notifications().then(setData).catch(() => {}) }, [])
  useEffect(() => {
    load()
    const t = setInterval(() => { if (!document.hidden) load() }, POLL_MS)
    return () => clearInterval(t)
  }, [load])
  useEffect(() => {
    if (!open) return undefined
    const away = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', away); document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', away); document.removeEventListener('keydown', esc) }
  }, [open])

  async function go(n) {
    setOpen(false)
    if (!n.is_read) await api.readNotification(n.notif_id).catch(() => {})
    load()
    if (n.ticket_id) nav(`/tickets/${n.ticket_id}`)
  }
  async function readAll() { await api.readNotifications().catch(() => {}); load() }

  return (
    <div className="relative" ref={box}>
      <button onClick={() => { setOpen(!open); if (!open) load() }} aria-label={`Notifications${data.unread ? `, ${data.unread} unread` : ''}`} aria-expanded={open}
        className={`relative rounded-lg p-2 transition ${dark ? 'text-slate-300 hover:bg-white/10 hover:text-white' : 'text-secondary hover:bg-page hover:text-heading'}`}>
        <Bell className="h-[18px] w-[18px]" aria-hidden />
        {data.unread > 0 && <span data-testid="unread-count" className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[1rem] items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-white">{data.unread > 9 ? '9+' : data.unread}</span>}
      </button>
      {open && (
        <div role="dialog" aria-label="Notifications" className="absolute right-0 z-40 mt-2 w-[22rem] max-w-[92vw] overflow-hidden rounded-2xl border border-line bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
            <span className="font-display font-semibold text-heading">Notifications</span>
            {data.unread > 0 && <button onClick={readAll} className="text-xs text-secondary hover:text-heading">Mark all read</button>}
          </div>
          {data.items.length === 0 ? <p className="muted px-4 py-8 text-center text-sm">Nothing yet.</p> : (
            <ul className="max-h-96 divide-y divide-line overflow-y-auto">
              {data.items.map((n) => (
                <li key={n.notif_id}>
                  <button onClick={() => go(n)} className={`block w-full px-4 py-3 text-left hover:bg-page ${n.is_read ? '' : 'bg-ai/60'}`}>
                    <p className="flex items-start gap-2 text-sm font-medium text-heading">{!n.is_read && <i aria-hidden className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary" />}<span className="break-words">{n.title}</span></p>
                    <p className="muted mt-0.5 line-clamp-2 break-words text-xs">{n.body}</p>
                    <p className="muted mt-0.5 text-[11px]">{timeAgo(n.created_at)}</p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
