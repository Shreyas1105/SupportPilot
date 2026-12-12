import { motion } from 'framer-motion'
import { Check, CircleDot, ArrowUpFromLine, RotateCcw } from 'lucide-react'
import { fmtDate, timeAgo } from '../lib/format'

const DOT = {
  done: 'bg-status-resolved text-white',
  current: 'bg-primary text-white ring-4 ring-primary/20',
  upcoming: 'bg-white text-secondary ring-1 ring-line',
}

/** Journey of a ticket: Created > Under review > (Escalated) > In progress > Resolved > Closed. `progress` comes from the API. */
export default function ProgressTracker({ progress, updatedAt }) {
  if (!progress) return null
  const { stages, percent, headline, reopened } = progress
  return (
    <section className="glass p-5 sm:p-6" aria-label="Ticket progress" data-testid="progress">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-display text-lg font-semibold text-heading">Progress</h2>
          <p className="text-sm text-secondary" data-testid="progress-headline">{headline}</p>
        </div>
        <div className="flex items-center gap-3 text-xs text-secondary">
          {reopened > 0 && <span className="flex items-center gap-1"><RotateCcw className="h-3 w-3" aria-hidden /> Reopened {reopened}×</span>}
          <span className="flex items-center gap-1.5" aria-live="polite"><span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-status-low opacity-60" /><span className="relative inline-flex h-2 w-2 rounded-full bg-status-low" /></span>Live{updatedAt ? ` · updated ${timeAgo(updatedAt)}` : ''}</span>
          <span className="font-display font-semibold text-heading" data-testid="progress-percent">{percent}%</span>
        </div>
      </div>

      <div className="mb-5 h-2 overflow-hidden rounded-full bg-page" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-label="Ticket progress">
        <motion.div className="h-full rounded-full bg-primary" initial={false} animate={{ width: `${percent}%` }} transition={{ duration: 0.6 }} />
      </div>

      <ol className="grid gap-4 sm:flex sm:gap-2">
        {stages.map((s, i) => (
          <li key={s.key} className="flex gap-3 sm:flex-1 sm:flex-col sm:gap-2" aria-current={s.state === 'current' ? 'step' : undefined} data-state={s.state} data-stage={s.key}>
            <div className="flex items-center gap-2 sm:w-full">
              <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${DOT[s.state]}`}>
                {s.state === 'done' ? <Check className="h-4 w-4" aria-hidden /> : s.state === 'current' ? (s.key === 'escalated' ? <ArrowUpFromLine className="h-3.5 w-3.5" aria-hidden /> : <CircleDot className="h-3.5 w-3.5" aria-hidden />) : i + 1}
              </span>
              {i < stages.length - 1 && <span className={`hidden h-0.5 flex-1 rounded sm:block ${s.state === 'done' ? 'bg-status-resolved' : 'bg-line'}`} aria-hidden />}
            </div>
            <div className="min-w-0">
              <p className={`text-sm font-medium ${s.state === 'upcoming' ? 'text-secondary' : 'text-heading'}`}>{s.label}</p>
              {s.at && <p className="muted text-xs">{fmtDate(s.at)}</p>}
              {s.detail && <p className="mt-0.5 text-xs text-secondary">{s.detail}</p>}
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}
