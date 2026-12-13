import { useEffect, useRef, useState } from 'react'
import Search from './Search'

type Summary = { id: string; title: string }
type Source = { name: string | null; page: number; passage: string }
type Turn = { id: number; question: string; answer: string; scope: string | null; sources: Source[] }
type Chat = Summary & { turns: Turn[] }
type Props = {
  documents: { id: string; name: string; chunk_count: number }[]
  disabled: boolean
}

async function api(path = '', method = 'GET', body?: object) {
  const response = await fetch('/api/chats' + path, {
    method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (response.status === 204) return
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check your input and try again.')
  return data
}

export default function ChatPanel(props: Props) {
  const [list, setList] = useState<Summary[]>([])
  const [chat, setChat] = useState<Chat>()
  const [query, setQuery] = useState('')
  const [scope, setScope] = useState('')
  const [search, setSearch] = useState(false)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const log = useRef<HTMLDivElement>(null)
  const indexed = props.documents.filter(d => d.chunk_count)
  const locked = busy || props.disabled

  function select(next?: Chat) {
    setChat(next)
    setQuery('')
    setError('')
    setSearch(false)
    const previous = next?.turns.at(-1)?.scope
    setScope(indexed.some(d => d.id === previous) ? previous! : '')
    if (next) sessionStorage.setItem('activeChat', next.id)
    else sessionStorage.removeItem('activeChat')
  }

  async function run(fn: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await fn() }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to load chat.') }
    finally { setBusy(false) }
  }

  useEffect(() => {
    void run(async () => {
      const summaries: Summary[] = await api()
      setList(summaries)
      const id = sessionStorage.getItem('activeChat')
      if (id && summaries.some(c => c.id === id)) select(await api('/' + id))
    })
  }, [])

  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight
  }, [chat, search])

  function submit() {
    if (!query.trim() || locked) return
    void run(async () => {
      const next: Chat = await api('', 'POST', {
        query: query.trim(), chat_id: chat?.id, document_id: scope || null,
      })
      setChat(next)
      setQuery('')
      sessionStorage.setItem('activeChat', next.id)
      setList(old => [{id: next.id, title: next.title}, ...old.filter(item => item.id !== next.id)])
    })
  }

  function rename(current: Chat) {
    const title = prompt('Chat name (up to 100 characters)', current.title)?.trim()
    if (!title) return
    void run(async () => {
      const updated = await api('/' + current.id, 'PATCH', { title })
      setList(old => old.map(item => item.id === current.id ? updated : item))
      setChat({...current, title: updated.title})
    })
  }

  function remove(current: Chat) {
    if (!confirm('Permanently delete this conversation? Your documents will stay in the library.')) return
    void run(async () => {
      await api('/' + current.id, 'DELETE')
      setList(old => old.filter(item => item.id !== current.id))
      select()
    })
  }

  return <section className="mt-7 grid gap-4 md:grid-cols-[14rem_minmax(0,1fr)]">
    <aside className="rounded-2xl bg-teal-950 p-4 text-white">
      <button disabled={locked} onClick={() => select()} className="w-full rounded-lg bg-white p-2 font-medium text-teal-950">+ New chat</button>
      <h2 className="my-4 text-xs font-semibold uppercase tracking-widest text-teal-200">Conversations</h2>
      <nav className="max-h-32 overflow-auto md:max-h-96">
        {!list.length && <p className="text-sm text-teal-100">Your first question starts a saved chat.</p>}
        {list.map(item => <button key={item.id} disabled={locked} title={item.title}
          onClick={() => run(async () => select(await api('/' + item.id)))}
          aria-current={chat?.id === item.id && !search}
          className="block w-full truncate rounded-lg p-2 text-left text-sm hover:bg-teal-900 aria-[current=true]:bg-teal-800">{item.title}</button>)}
      </nav>
    </aside>
    <div className="min-w-0">
      <div className="flex gap-5 border-b border-stone-300">
        {['Ask AI','Search passages'].map((label,i) => <button key={label} disabled={locked}
          className="border-b-2 border-transparent px-2 pb-2 font-medium aria-pressed:border-teal-800 aria-pressed:text-teal-900"
          aria-pressed={search === !!i} onClick={() => setSearch(!!i)}>{label}</button>)}
      </div>
      {search ? <Search {...props}/> : <div className="mt-3 rounded-2xl border border-stone-200 bg-white p-4 sm:p-6">
        {chat && <header className="mb-4 flex items-center gap-3 text-sm">
          <strong className="mr-auto truncate">{chat.title}</strong>
          <button disabled={locked} onClick={() => rename(chat)}>Rename</button>
          <button disabled={locked} className="text-red-800" onClick={() => remove(chat)}>Delete chat</button>
        </header>}
        <div ref={log} role="log" className="max-h-[48vh] space-y-6 overflow-y-auto">
          {chat?.turns.map(turn => <div key={turn.id} className="wrap-anywhere">
            <p className="ml-auto w-fit max-w-[90%] rounded-xl bg-teal-900 px-4 py-3 text-white">{turn.question}</p>
            <p className="my-3 whitespace-pre-wrap leading-relaxed">{turn.answer}</p>
            {turn.sources.map((source,i) => source.name ?
              <details key={i} className="mb-2 rounded-lg bg-stone-100 p-3 text-sm">
                <summary className="cursor-pointer text-teal-900">[{i+1}] {source.name} · Page {source.page}</summary>
                <p className="mt-3 whitespace-pre-wrap">{source.passage}</p>
              </details> : <p className="text-sm text-stone-500" key={i}>[{i+1}] Source removed</p>)}
          </div>)}
        </div>
        <form className="mt-4" onSubmit={e => {e.preventDefault(); submit()}}>
          <select aria-label="Chat scope" value={scope} onChange={e => setScope(e.target.value)}
            disabled={locked} className="mb-3 max-w-full truncate rounded-lg bg-stone-100 p-2 text-sm">
            <option value="">All indexed documents</option>
            {indexed.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <div className="flex gap-2">
            <input id="query" aria-label="Question" className="min-w-0 flex-1 rounded-lg border border-stone-300 p-3"
              disabled={locked || !indexed.length} maxLength={1000} value={query}
              onChange={e => setQuery(e.target.value)} placeholder={chat ? 'Ask a follow-up…' : 'Ask your documents…'}/>
            <button disabled={locked || !query.trim() || !indexed.length} className="rounded-lg bg-teal-900 px-5 text-white">Ask</button>
          </div>
        </form>
        <p role="status" className="mt-3 text-sm text-stone-500">{busy ? 'Working locally…' : !indexed.length ?
          'Upload or index a document below to start.' : 'Chats are saved locally. Expand a citation to check the source.'}</p>
      </div>}
      {error && <p role="alert" className="mt-3 text-red-800">{error}</p>}
    </div>
  </section>
}
