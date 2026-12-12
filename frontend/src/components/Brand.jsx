import { Send } from 'lucide-react'

export default function Brand() {
  return <span className="inline-flex items-center gap-2.5 font-display text-xl font-bold tracking-tight">
    <span className="grid h-10 w-10 place-items-center rounded-[14px] bg-primary text-white">
      <Send size={22} aria-hidden />
    </span>
    SupportPilot
  </span>
}
