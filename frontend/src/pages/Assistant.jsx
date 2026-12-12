import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bot, Send, Ticket, Plus, BookOpen } from 'lucide-react'
import { PageHeader } from '../components/ui.jsx'
import { api } from '../lib/api'

function TicketLinks({ tickets = [] }) {
  return <ul className="mt-2 space-y-2">{tickets.map(t =>
    <li key={t.ticket_id}><Link className="font-medium underline" to={`/tickets/${t.ticket_id}`}>{t.subject}</Link>
      <div className="text-xs text-secondary">{t.ticket_id} · {t.status} · {t.priority}</div>
    </li>)}</ul>
}

const labels = { create: 'Create ticket', comment: 'Post public reply', set_status: 'Change status' }

function applyAction(a) {
  if (a.kind === 'create') return api.createTicket({ subject: a.subject, description: a.description })
  if (a.kind === 'comment') return api.addComment(a.ticket_id, { body: a.body })
  if (a.kind === 'set_status') return api.setStatus(a.ticket_id, a.status)
  throw new Error('Unknown ticket action.')
}

export default function Assistant() {
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [focus, setFocus] = useState(null)
  const [nextInput, setNextInput] = useState(null)
  const [pending, setPending] = useState(null)
  const [busy, setBusy] = useState(false)
  const inFlight = useRef(false)
  const bottom = useRef(null)
  const input = useRef(null)
  useEffect(() => { if (messages.length) bottom.current?.scrollTo({ top: bottom.current.scrollHeight }) }, [messages])
  const add = m => setMessages(prev => [...prev, m])

  async function ask(text) {
    if (inFlight.current || pending || !text.trim()) return
    inFlight.current = true
    setBusy(true)
    setDraft('')
    add({ fromUser: true, message: text })
    try {
      const result = await api.assistant(text.trim(), focus, nextInput)
      setNextInput(result.next_input || null)
      setFocus(result.focus || null)
      setPending(result.action || null)
      add(result)
    } catch (e) {
      add({ message: e.message })
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  async function confirm() {
    if (!pending || inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setPending(null)
    try {
      const { ticket } = await applyAction(pending)
      setFocus(ticket.ticket_id)
      add({ message: { create: 'Ticket created.', comment: 'Reply posted.', set_status: 'Status updated.' }[pending.kind], tickets: [ticket] })
    } catch (e) {
      add({ message: e.status === 0 ? 'The connection was interrupted. Check the ticket list before trying again.' : e.message })
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  return <div className="mx-auto max-w-4xl">
    <PageHeader title="Support assistant" subtitle="Get help with an IT issue or ask me to work on a ticket." />
    <section className="glass flex min-h-[55vh] flex-col p-4 sm:p-7" aria-label="Conversation">
      {!messages.length && <div className="my-auto py-6 text-center">
        <Bot className="mx-auto mb-4 h-16 w-16 rounded-2xl bg-ai p-4 text-primary-hover" aria-hidden />
        <p className="mb-6 font-display text-2xl font-bold">What can I help you with?</p>
        <div className="flex flex-wrap justify-center gap-2">
          <button className="btn-ghost" onClick={() => ask('Show my tickets')}><Ticket size={17} />Show my tickets</button>
          <button className="btn-ghost" onClick={() => ask('Create a ticket')}><Plus size={17} />Create a ticket</button>
          <button className="btn-ghost" onClick={() => { setDraft('How do I '); input.current.focus() }}><BookOpen size={17} />Find troubleshooting steps</button>
        </div>
      </div>}
      <div ref={bottom} role="log" aria-live="polite" className="max-h-[52dvh] space-y-3 overflow-y-auto">
        {messages.map((m, i) => <div key={i} className={`w-fit max-w-[92%] rounded-2xl px-4 py-3 text-[15px] ${m.fromUser ? 'ml-auto rounded-br-sm bg-page' : 'rounded-bl-sm bg-ai'}`}>
          <b className="block text-xs text-secondary">{m.fromUser ? 'You' : 'Support assistant'}</b>
          <p className="mt-1 whitespace-pre-wrap break-words">{m.message}</p>
          {m.source && <p className="mt-2 font-medium">Source · {m.source}</p>}
          {m.tickets?.length > 0 && <TicketLinks tickets={m.tickets} />}
          {m.action && <div className="mt-2 whitespace-pre-wrap break-words border-t border-line pt-2">
            <b>{labels[m.action.kind]}</b>
            {m.action.kind === 'create' && <><p>{m.action.subject}</p>{m.action.description !== m.action.subject && <p>{m.action.description}</p>}</>}
            {m.action.kind === 'comment' && <p>{m.action.ticket_id} · {m.action.body}</p>}
            {m.action.kind === 'set_status' && <p>{m.action.ticket_id} → {m.action.status}</p>}
          </div>}
        </div>)}
        {busy && <p role="status" className="text-sm text-secondary">Working…</p>}
      </div>
      {pending && <div className="mt-3 flex gap-2">
        <button className="btn-primary" onClick={confirm}>{labels[pending.kind]}</button>
        <button className="btn-ghost" onClick={() => { setPending(null); add({ message: 'Cancelled.' }) }}>Cancel</button>
      </div>}
      <form className="mt-auto bg-white pt-5 pb-1" onSubmit={e => { e.preventDefault(); ask(draft) }}>
        <label className="label" htmlFor="chat-message">Message{focus && <span className="muted"> · current ticket {focus}</span>}</label>
        <div className="flex gap-2">
          <input className="field min-w-0" ref={input} id="chat-message" value={draft} maxLength={4000} disabled={busy || !!pending}
            onChange={e => setDraft(e.target.value)} placeholder="Describe your issue" />
          <button className="btn-primary shrink-0" disabled={busy || !!pending || !draft.trim()}><Send size={16} aria-hidden /> Send</button>
        </div>
      </form>
    </section>
  </div>
}
