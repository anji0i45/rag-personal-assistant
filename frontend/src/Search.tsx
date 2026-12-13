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
  const [ask, setAsk] = useState(true)
  const [answer, setAnswer] = useState('')
  const [query, setQuery] = useState('')
  const [scope, setScope] = useState('')
  const [hits, setHits] = useState<Hit[]>()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const indexed = documents.filter(doc => doc.chunk_count > 0)

  async function search() {
    setPending(true)
    setAnswer('')
    setHits(undefined)
    setError('')
    try {
      const response = await fetch(ask ? '/api/ask' : '/api/search', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: query.trim(), document_id: scope || null }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check your question and try again.')
      setHits(ask ? data.sources : data)
      if (ask) setAnswer(data.answer)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not search your library.')
    } finally {
      setPending(false)
    }
  }

  function reset() {
    setAnswer('')
    setError('')
    setHits(undefined)
  }

  return <section className="mt-8 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
    <div className="mb-5 flex gap-1 rounded-xl bg-stone-100 p-1">
      {['Ask AI', 'Search passages'].map((label, i) =>
        <button key={label} disabled={pending} aria-pressed={ask === (i === 0)}
          className="flex-1 rounded-lg py-2 font-medium text-stone-600 aria-pressed:bg-white aria-pressed:text-teal-900 aria-pressed:shadow-sm"
          onClick={() => { reset(); setAsk(i === 0) }}>{label}</button>)}
    </div>
    <form onSubmit={e => { e.preventDefault(); void search() }}>
      <fieldset disabled={pending || disabled || !indexed.length}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label htmlFor="query" className="text-lg font-semibold">{ask ? 'Ask your documents' : 'Search passages'}</label>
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
            {pending ? 'Working…' : ask ? 'Ask' : 'Search'}
          </button>
        </div>
      </fieldset>
    </form>
    <p className="mt-3 text-sm text-stone-600" role="status">
      {!indexed.length ? 'Upload or index a document to start searching.' :
        ask ? (pending ? 'Reading passages and generating an answer locally…' : 'Answers use your indexed documents. Check the sources for accuracy.') :
        hits?.length === 0 ? 'No indexed passages found. Refresh your library.' :
        'Up to four closest passages. Higher cosine scores mean closer matches, even when no passage answers the question.'}
    </p>
    {answer && <section aria-label="Answer" className="mt-5 rounded-xl bg-teal-50 p-5">
      <h2 className="mb-2 font-semibold text-teal-950">{hits?.length ? 'Answer' : 'Insufficient evidence'}</h2>
      <p className="whitespace-pre-wrap wrap-anywhere leading-relaxed">{answer}</p>
      {hits?.map((_, i) => <a key={i} href={'#source-' + i} className="mr-2 inline-block pt-2 font-semibold text-teal-900 underline">[{i + 1}]</a>)}
    </section>}
    {error && <p role="alert" className="mt-3 text-red-800">{error}</p>}
    {hits && hits.length > 0 && <>
      <div className="mt-5 flex justify-between">
        <strong>{ask ? 'Sources' : <>{hits.length} {hits.length === 1 ? 'match' : 'matches'}</>}</strong>
        <button className="text-sm text-teal-900 underline" onClick={() => { reset(); setQuery(''); input.current?.focus() }}>Clear results</button>
      </div>
      <ol>{hits.map((hit, i) => <li id={'source-' + i} key={hit.document_id + '/' + hit.position} className="mt-4 border-t border-stone-200 pt-4">
        <div className="flex flex-wrap justify-between gap-2 text-sm">
          <strong className="wrap-anywhere text-teal-900">{ask && '[' + (i + 1) + '] '}{hit.name} · Page {hit.page}</strong>
          <span className="font-mono text-stone-600">Cosine {hit.score.toFixed(3)}</span>
        </div>
        <p className="mt-2 whitespace-pre-wrap wrap-anywhere leading-relaxed">{hit.passage}</p>
      </li>)}</ol>
    </>}
  </section>
}
