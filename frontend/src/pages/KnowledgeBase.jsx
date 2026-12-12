import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, MessagesSquare, Search } from 'lucide-react'
import { api } from '../lib/api'
import { Card, Empty, ErrorBox, PageHeader, Spinner, useApi } from '../components/ui.jsx'

const normalize = text => text.toLowerCase().replace(/[-‐‑]/g, '')

export default function KnowledgeBase() {
  const { data, error, loading, reload } = useApi(api.articles)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const articles = data?.items || []
  const categories = [...new Set(articles.map(a => a.category))].sort()
  const terms = normalize(query).trim().split(/\s+/).filter(Boolean)
  const matches = articles.filter(a => {
    if (category && a.category !== category) return false
    const text = normalize([a.title, a.category, a.content].join(' '))
    return terms.every(term => text.includes(term))
  }).sort((a, b) => a.title.localeCompare(b.title))

  return <>
    <PageHeader title="Knowledge base" subtitle="Search IT guides and open an article to follow the steps.">
      <Link className="btn-ghost" to="/assistant"><MessagesSquare size={17} /> Ask assistant</Link>
    </PageHeader>
    <Card pad={false}>
      <div className="flex flex-col gap-3 rounded-t-2xl bg-ai p-4 sm:flex-row sm:items-center sm:p-5">
        <div className="relative flex-1">
          <Search size={18} aria-hidden className="absolute left-3 top-1/2 -translate-y-1/2 text-secondary" />
          <input type="search" aria-label="Search articles" className="field !pl-10" placeholder="Search articles, e.g. VPN or Wi-Fi"
            value={query} onChange={e => setQuery(e.target.value)} />
        </div>
        <select aria-label="Category" className="field sm:!w-48" value={category} onChange={e => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {categories.map(c => <option key={c}>{c}</option>)}
        </select>
      </div>
      {error ? <ErrorBox error={error} onRetry={reload} /> : loading ? <div className="px-5"><Spinner /></div> : <>
        <div className="flex items-center justify-between px-5 py-4 text-sm text-secondary">
          <span role="status">{matches.length} {matches.length === 1 ? 'article' : 'articles'}</span>
          {(query || category) && <button className="font-semibold text-primary-hover" onClick={() => {
            setQuery('')
            setCategory('')
          }}>Clear filters</button>}
        </div>
        {!matches.length && <Empty title="No articles found">Try another keyword or category.</Empty>}
        {matches.map(a => (
          <details key={a.chunk_id} className="group border-t border-line last:rounded-b-2xl open:bg-ai/40">
            <summary className="flex cursor-pointer list-none items-center gap-3 px-5 py-4 hover:text-primary-hover">
              <span className="flex flex-1 flex-col-reverse gap-1 sm:flex-row-reverse sm:items-center sm:gap-5">
                <span className="font-semibold sm:flex-1">{a.title}</span>
                <span className="text-sm font-medium text-primary-hover sm:w-24">{a.category}</span>
              </span>
              <ChevronDown aria-hidden size={18} className="shrink-0 transition group-open:rotate-180" />
            </summary>
            <div className="px-5 pb-6 sm:ml-[7.25rem]">
              <p className="max-w-3xl whitespace-pre-wrap leading-7">{a.content}</p>
              <Link to="/tickets/new" className="mt-4 inline-block text-sm font-semibold text-primary-hover hover:underline">Still need help? Create a ticket</Link>
            </div>
          </details>
        ))}
      </>}
    </Card>
  </>
}
