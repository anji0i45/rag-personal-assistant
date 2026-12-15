import { locationLabel } from './features'
import { useRef, useState } from 'react'

type Hit = {
  document_id: string
  name: string
  page: number
  position: number
  passage: string
  score: number
}

type Props = {
  documents: { id: string; name: string; chunk_count: number }[]
  disabled: boolean
}

export default function Search({ documents, disabled }: Props) {
  const [query, setQuery] = useState('')
  const [scope, setScope] = useState('')
  const [retrieval, setRetrieval] = useState('hybrid')
  const [hits, setHits] = useState<Hit[]>()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const indexed = documents.filter(doc => doc.chunk_count > 0)

  async function search() {
    setPending(true)
    setHits(undefined)
    setError('')
    try {
      const response = await fetch('/api/search', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: query.trim(), retrieval, document_id: scope || null }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check your question and try again.')
      setHits(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not search your library.')
    } finally {
      setPending(false)
    }
  }

  function reset() {
    setError('')
    setHits(undefined)
  }

  return <section className="mt-3 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
    <form onSubmit={e => { e.preventDefault(); void search() }}>
      <fieldset disabled={pending || disabled || !indexed.length}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label htmlFor="query" className="text-lg font-semibold">Search passages</label>
          <select aria-label="Search method" value={retrieval} onChange={e => { reset(); setRetrieval(e.target.value) }}
            className="rounded-lg bg-stone-100 p-2 text-sm">
            <option value="hybrid">Hybrid search</option>
            <option value="reranked">Hybrid + reranking</option>
            <option value="semantic">Semantic only</option>
          </select>
          <select aria-label="Search scope" value={scope} onChange={e => { reset(); setScope(e.target.value) }}
            className="max-w-full truncate rounded-lg bg-stone-100 p-2 text-sm sm:max-w-64">
            <option value="">All indexed documents</option>
            {indexed.map(doc => <option key={doc.id} value={doc.id}>{doc.name}</option>)}
          </select>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <input id="query" ref={input} type="search" required maxLength={1000}
            placeholder="What are my technical skills?" value={query}
            onChange={e => { reset(); setQuery(e.target.value) }}
            className="min-w-0 flex-1 basis-56 rounded-lg border border-stone-300 px-3 py-3 focus:outline-teal-800"/>
          <button disabled={!query.trim()} className="rounded-lg bg-teal-900 px-6 py-3 font-medium text-white">
            {pending ? 'Searching…' : 'Search'}
          </button>
        </div>
      </fieldset>
    </form>
    <p className="mt-3 text-sm text-stone-600" role="status">
      {!indexed.length ? 'Upload or index a document to start searching.' :
        hits?.length === 0 ? 'No indexed passages found. Refresh your library.' :
        retrieval === 'reranked' ? 'Ranked by a local cross-encoder. Cosine shows the original semantic score.' :
        retrieval === 'hybrid' ? 'Ranked by meaning and keywords. Cosine measures meaning only.' :
        'Up to four closest passages. Higher cosine scores mean closer matches, even when no passage answers the question.'}
    </p>
    {error && <p role="alert" className="mt-3 text-red-800">{error}</p>}
    {hits && hits.length > 0 && <>
      <div className="mt-5 flex justify-between">
        <strong>{hits.length} {hits.length === 1 ? 'match' : 'matches'}</strong>
        <button className="text-sm text-teal-900 underline" onClick={() => { reset(); setQuery(''); input.current?.focus() }}>Clear results</button>
      </div>
      <ol>{hits.map(hit => <li key={hit.document_id + '/' + hit.position} className="mt-4 border-t border-stone-200 pt-4">
        <div className="flex flex-wrap justify-between gap-2 text-sm">
          <strong className="wrap-anywhere text-teal-900">{hit.name} · {locationLabel(hit.name, hit.page)}</strong>
          <span className="font-mono text-stone-600">Cosine {hit.score.toFixed(3)}</span>
        </div>
        <p className="mt-2 whitespace-pre-wrap wrap-anywhere leading-relaxed">{hit.passage}</p>
      </li>)}</ol>
    </>}
  </section>
}
