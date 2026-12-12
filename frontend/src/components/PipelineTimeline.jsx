import { Stethoscope, BookOpen, Wand2, ArrowUpFromLine, CheckCircle2, XCircle } from 'lucide-react'
import { ms, summarizeRun } from '../lib/format'

const ICONS = {
  'Diagnosis Agent': Stethoscope, 'Knowledge Retrieval Agent': BookOpen, 'Resolution Agent': Wand2, 'Escalation Agent': ArrowUpFromLine,
}

export default function PipelineTimeline({ runs }) {
  return (
    <ol className="relative space-y-3 pl-1">
      {runs.map((r, i) => {
        const Icon = ICONS[r.agent_name] || Wand2
        const failed = r.status === 'failed'
        return (
          <li key={r.run_id} className="relative flex gap-3">
            {i < runs.length - 1 && <span aria-hidden className="absolute left-[19px] top-10 h-[calc(100%-1rem)] w-px bg-line" />}
            <div className={`relative z-10 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ring-1 ${failed ? 'bg-status-critical/10 ring-status-critical/40' : 'bg-white ring-primary/40'}`}>
              <Icon className="h-4 w-4 text-primary" aria-hidden />
            </div>
            <div className="min-w-0 flex-1 pb-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-display font-semibold text-heading">{r.agent_name}</span>
                {failed ? <XCircle className="h-4 w-4 text-status-critical" aria-label="failed" /> : <CheckCircle2 className="h-4 w-4 text-status-resolved" aria-label="completed" />}
                <span className="muted text-xs">{ms(r.duration_ms)}</span>
              </div>
              <p className="mt-0.5 text-sm text-secondary">{summarizeRun(r)}</p>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
