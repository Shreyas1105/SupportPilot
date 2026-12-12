import { useEffect, useRef, useState } from 'react'
import { Paperclip, Trash2, Download, FileText, Loader2 } from 'lucide-react'
import { api } from '../lib/api'

export const MAX_MB = 2
export const ALLOWED = '.png,.jpg,.jpeg,.gif,.webp,.pdf,.txt,.log'

export const readAsBase64 = (file) => new Promise((resolve, reject) => {
  const r = new FileReader()
  r.onload = () => resolve(String(r.result).split(',')[1] || '')
  r.onerror = () => reject(new Error(`Could not read ${file.name}.`))
  r.readAsDataURL(file)
})

export const checkFile = (file) => (file.size > MAX_MB * 1024 * 1024 ? `${file.name} is larger than ${MAX_MB} MB.` : file.size === 0 ? `${file.name} is empty.` : null)
const kb = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`)

/** Files chosen on the New ticket form. They are uploaded right after the ticket is created. */
export function AttachPicker({ files, setFiles, disabled }) {
  const input = useRef(null)
  const [error, setError] = useState('')
  function pick(list) {
    const next = [...files]
    for (const f of list) {
      const bad = checkFile(f)
      if (bad) { setError(bad); continue }
      if (next.length >= 5) { setError('You can attach up to 5 files.'); break }
      next.push(f); setError('')
    }
    setFiles(next)
    if (input.current) input.current.value = ''
  }
  return (
    <div data-testid="attach-picker">
      <label className="label">Screenshots or files <span className="muted font-normal">(optional)</span></label>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn-ghost" disabled={disabled || files.length >= 5} onClick={() => input.current?.click()}><Paperclip className="h-4 w-4" aria-hidden /> Attach a screenshot</button>
        <input ref={input} type="file" accept={ALLOWED} multiple className="sr-only" aria-label="Choose files to attach" onChange={(e) => pick([...e.target.files])} />
        <span className="muted text-xs">PNG, JPG, GIF, WebP, PDF or .txt/.log, up to {MAX_MB} MB each. Do not attach passwords.</span>
      </div>
      {error && <p role="alert" className="mt-1.5 text-sm text-status-critical">{error}</p>}
      {files.length > 0 && (
        <ul className="mt-2 space-y-1.5">{files.map((f, i) => (
          <li key={`${f.name}-${i}`} className="flex items-center justify-between gap-2 rounded-lg bg-page px-3 py-1.5 text-sm"><span className="truncate text-heading">{f.name} <span className="muted">· {kb(f.size)}</span></span>
            <button type="button" aria-label={`Remove ${f.name}`} className="text-secondary hover:text-status-critical" onClick={() => setFiles(files.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" aria-hidden /></button></li>))}</ul>
      )}
    </div>
  )
}

function Thumb({ ticketId, a, onRemove, canRemove }) {
  const [url, setUrl] = useState(null)
  useEffect(() => {
    if (!a.content_type.startsWith('image/')) return undefined
    let alive = true, made = null
    api.getAttachment(ticketId, a.attachment_id).then((r) => {
      if (!alive) return
      const bytes = Uint8Array.from(atob(r.data_b64), (c) => c.charCodeAt(0))
      made = URL.createObjectURL(new Blob([bytes], { type: a.content_type })); setUrl(made)
    }).catch(() => {})
    return () => { alive = false; if (made) URL.revokeObjectURL(made) }
  }, [ticketId, a.attachment_id, a.content_type])

  async function download() {
    const r = await api.getAttachment(ticketId, a.attachment_id)
    const bytes = Uint8Array.from(atob(r.data_b64), (c) => c.charCodeAt(0))
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' })); link.download = a.filename
    link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 4000)
  }
  return (
    <li className="flex items-center gap-3 rounded-xl bg-white p-2.5 ring-1 ring-line" data-testid="attachment">
      {url ? <a href={url} target="_blank" rel="noreferrer" aria-label={`Open ${a.filename}`}><img src={url} alt={a.filename} className="h-12 w-12 rounded-lg object-cover" /></a>
        : <span className="flex h-12 w-12 items-center justify-center rounded-lg bg-page"><FileText className="h-5 w-5 text-secondary" aria-hidden /></span>}
      <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium text-heading">{a.filename}</p><p className="muted text-xs">{kb(a.size)} · {a.uploader_name}</p></div>
      <button type="button" onClick={download} aria-label={`Download ${a.filename}`} className="rounded-lg p-1.5 text-secondary hover:text-heading"><Download className="h-4 w-4" aria-hidden /></button>
      {canRemove && <button type="button" onClick={onRemove} aria-label={`Remove ${a.filename}`} className="rounded-lg p-1.5 text-secondary hover:text-status-critical"><Trash2 className="h-4 w-4" aria-hidden /></button>}
    </li>
  )
}

/** Files on an existing ticket, with an add button. */
export default function Attachments({ ticketId, items, canAdd, user, staff, onChanged }) {
  const input = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function add(list) {
    setBusy(true); setError('')
    for (const f of list) {
      const bad = checkFile(f)
      if (bad) { setError(bad); continue }
      try { await api.uploadAttachment(ticketId, f.name, await readAsBase64(f)) } catch (e) { setError(e.message); break }
    }
    if (input.current) input.current.value = ''
    setBusy(false); onChanged()
  }
  async function remove(a) {
    try { await api.deleteAttachment(ticketId, a.attachment_id); onChanged() } catch (e) { setError(e.message) }
  }
  if (!items.length && !canAdd) return null
  return (
    <section className="glass p-5" aria-label="Attachments" data-testid="attachments">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="font-display text-lg font-semibold text-heading">Screenshots and files</h2>
        {canAdd && <><button type="button" className="btn-ghost" disabled={busy || items.length >= 5} onClick={() => input.current?.click()}>{busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Paperclip className="h-4 w-4" aria-hidden />} Attach</button>
          <input ref={input} type="file" accept={ALLOWED} multiple className="sr-only" aria-label="Choose files to attach" onChange={(e) => add([...e.target.files])} /></>}
      </div>
      {error && <p role="alert" className="mb-2 text-sm text-status-critical">{error}</p>}
      {items.length === 0 ? <p className="muted text-sm">Nothing attached yet.</p> : (
        <ul className="grid gap-2 sm:grid-cols-2">{items.map((a) => <Thumb key={a.attachment_id} ticketId={ticketId} a={a} canRemove={staff || a.uploader_name === user.name} onRemove={() => remove(a)} />)}</ul>)}
    </section>
  )
}
