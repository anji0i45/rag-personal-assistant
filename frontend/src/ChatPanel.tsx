import { Copy, Download } from 'lucide-react'
import { streamChat, exportChat, locationLabel } from './features'
import { useEffect, useRef, useState } from 'react'
import { Plus, BookOpen, MessageCircle, Search as Lens, ArrowUp, Paperclip, Upload, ChevronDown, Menu, X, Pencil, Trash2, FileText, Sparkles, ShieldCheck, PanelLeft, Flower2 } from 'lucide-react'
import { Bloom, Garden } from './Garden'
import Search from './Search'
import Connections from './Connections'

type Summary = { id: string; title: string }
type Source = { original_url?: string; provider?: string; name: string | null; page: number; passage: string }
type Turn = { searched?: string; id: number; question: string; answer: string; scope: string | null; sources: Source[] }
export type Chat = Summary & { turns: Turn[] }
type Props = {
  refresh: () => void
  documents: { id: string; name: string; chunk_count: number }[]
  disabled: boolean
  library: () => void
  attach: () => void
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
  const [draft, setDraft] = useState<string | null>(null)
  const [copied, setCopied] = useState<number>()
  const [drawer, setDrawer] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const composer = useRef<HTMLTextAreaElement>(null)
  const [list, setList] = useState<Summary[]>([])
  const [chat, setChat] = useState<Chat>()
  const [query, setQuery] = useState('')
  const [connections, setConnections] = useState(new URLSearchParams(location.search).has('connected'))
  const [retrieval, setRetrieval] = useState('hybrid')
  const providers: Record<string,string> = {upload:'Uploads', drive:'Google Drive', slack:'Slack', notion:'Notion'}
  const [mode, setMode] = useState('auto')
  const [scope, setScope] = useState('')
  const [search, setSearch] = useState(false)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const log = useRef<HTMLDivElement>(null)
  const indexed = props.documents.filter(d => d.chunk_count)
  const locked = busy || props.disabled

  function select(next?: Chat) {
    setDrawer(false)
    setChat(next)
    setQuery('')
    setError('')
    setSearch(false)
    const previous = next?.turns.at(-1)?.scope
    setScope((previous && providers[previous]) || indexed.some(d => d.id === previous) ? previous! : '')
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

  const libraryKey = props.documents.map(doc => doc.id + doc.chunk_count).join()
  useEffect(() => {
    void run(async () => {
      const summaries: Summary[] = await api()
      setList(summaries)
      const id = sessionStorage.getItem('activeChat')
      if (id && summaries.some(c => c.id === id)) {
        const current = await api('/' + id)
        if (chat) setChat(current)
        else select(current)
      }
      if (scope && !providers[scope] && !indexed.some(d => d.id === scope)) setScope('')
    })
  }, [libraryKey])

  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight
  }, [chat, search, draft])

  function submit() {
    if (!query.trim() || locked) return
    void run(async () => {
      setDraft('')
      const next = await streamChat({
        query: query.trim(), mode, retrieval, route_sources: true, chat_id: chat?.id,
        provider: providers[scope] ? scope : null, document_id: providers[scope] ? null : scope || null,
      }, setDraft).finally(() => setDraft(null))
      setChat(next)
      setQuery('')
      sessionStorage.setItem('activeChat', next.id)
      setList(old => [{id: next.id, title: next.title}, ...old.filter(item => item.id !== next.id)])
    })
  }

  async function copyAnswer(turn: Turn) {
    try {
      await navigator.clipboard.writeText(turn.answer)
      setCopied(turn.id)
      setTimeout(() => setCopied(id => id === turn.id ? undefined : id), 2000)
    } catch { setError('Clipboard unavailable. Select the answer and copy it manually.') }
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


  const title = search ? 'Search passages' : chat?.title || 'New chat'
  const empty = !search && !chat && draft === null
  return <div className={'layout' + (drawer ? ' open' : '') + (collapsed ? ' collapsed' : '')}
    onKeyDown={e => { if (e.key === 'Escape') setDrawer(false) }}>
    {drawer && <button className="shade" aria-label="Close menu" onClick={() => setDrawer(false)}/>}
    {connections && <Connections close={()=>{setConnections(false); window.history.replaceState({},'',location.pathname); props.refresh()}}/>}
    <aside className="rail">
      <div className="brand"><Bloom/>Petal
        <button className="icon mobile" aria-label="Close sidebar" onClick={() => setDrawer(false)}><X/></button>
      </div>
      <button className="new" disabled={locked} onClick={() => select()}><Plus/>New chat</button>
      <button className={'navItem'+(search ? ' current':'')} onClick={() => {setSearch(true); setDrawer(false)}} disabled={locked}><Lens/>Search passages</button>
      <button className="navItem" onClick={() => {setDrawer(false); props.library()}}><BookOpen/>My library <small>{props.documents.length}</small></button>
      <button className="navItem" disabled={locked} onClick={()=>{setDrawer(false); setConnections(true)}}><Plus/>Connected apps</button>
      <h2 className="kicker">Recent chats</h2>
      <nav>
        {!list.length && <p>Your conversations will appear here.</p>}
        {list.map(item => <button className="navItem" key={item.id} disabled={locked} title={item.title}
          onClick={() => run(async () => select(await api('/' + item.id)))}
          aria-current={chat?.id === item.id && !search}><MessageCircle/><span>{item.title}</span></button>)}
      </nav>
      <div className="privacy"><ShieldCheck/><div>Local workspace<small>Private on this device</small></div></div>
    </aside>
    <div className="desk">
      <header className="top">
        <button className="icon desktop" aria-label="Toggle sidebar" onClick={() => setCollapsed(!collapsed)}><PanelLeft/></button>
        <button className="icon mobile" aria-label="Open menu" onClick={() => setDrawer(true)}><Menu/></button>
        <span className="trail">{title}</span>
        {chat && !search && <>
          <button className="icon" title="Export chat as text" aria-label="Export chat" disabled={locked} onClick={() => exportChat(chat)}><Download/></button>
          <button disabled={locked} title="Rename" aria-label="Rename" className="icon" onClick={() => rename(chat)}><Pencil/></button>
          <button disabled={locked} title="Delete chat" aria-label="Delete chat" className="icon" onClick={() => remove(chat)}><Trash2/></button>
        </>}
        <select className="max-w-28 rounded-full border border-pink-100 p-1 text-xs" aria-label="Chat retrieval" value={retrieval} disabled={locked} onChange={e=>setRetrieval(e.target.value)}>
          <option value="hybrid">Hybrid</option><option value="reranked">Rerank</option><option value="semantic">Semantic</option>
        </select>
        <button className="upload" onClick={props.library}><Upload/>Upload<span> files</span></button>
      </header>
      <div className={'canvas'+(empty ? ' welcome':'')}>
        {empty && <div aria-hidden="true" className="art">
          <Garden side="left"/><Garden side="right"/>
          {Array.from({length:11},(_,i) => <i key={i}/>)}
        </div>}
        <div className={'stage'+((chat || draft !== null) && !search ? ' thread':'')}>
          {search ? <><button className="mb-5 text-sm text-teal-900 underline" onClick={() => setSearch(false)}>Back to chat</button><h1>Search <em>passages</em></h1><Search key={libraryKey} {...props}/></> : <>
            {empty && <div className="hero">
              <div className="crest"><Sparkles/><Bloom/><Sparkles/></div>
              <h1>What’s on your <em>mind?</em></h1>
              <p>Ask questions, explore ideas, and find answers in your documents.</p>
            </div>}
            {(chat || draft !== null) && <div ref={log} role="log" className="history">
              {chat?.turns.map(turn => <div key={turn.id} className="turn">
                <p className="question">{turn.question}</p>
                <div className="reply"><Bloom/><div><strong>Petal</strong>
                  {turn.searched && <small className="block mb-1 text-stone-600">Searched {turn.searched}</small>}
                  <p>{turn.answer}</p>
                  {turn.answer.startsWith('No indexed Notion pages') && <button className="block underline" onClick={()=>setConnections(true)}>Open Connected apps</button>}
                  <button className="mb-2 inline-flex items-center gap-2 text-xs text-teal-900" onClick={() => copyAnswer(turn)}>
                    <Copy/>{copied === turn.id ? 'Copied' : 'Copy answer'}
                  </button>
                  {turn.answer.startsWith('AI guidance (local model') && turn.sources.length > 0 &&
                    <p className="text-xs">Files used as context. Suggestions come from the model.</p>}
                  {turn.sources.map((source,i) => source.name ?
                    <details key={i}>
                      <summary><FileText/>[{i+1}] {source.name} · {locationLabel(source.name, source.page)}</summary>
                      {source.original_url && <a className="underline" href={source.original_url} target="_blank" rel="noreferrer">Open original in {providers[source.provider || '']}</a>}
                      <p>{source.passage}</p>
                    </details> : <small key={i}>[{i+1}] Source removed</small>)}
                </div></div>
              </div>)}
              {draft !== null && <div className="turn">
                <p className="question">{query}</p>
                <div className="reply"><Bloom/><div><strong>{draft?.startsWith('AI guidance') ? 'Writing suggestions...' : draft ? 'Draft - checking sources' : 'Reading your documents...'}</strong><p>{draft}</p></div></div>
              </div>}
            </div>}
            {!search && error && <p className="mb-2 text-sm text-red-800" role="alert">{error}{query.trim() && ' Your question remains in the box if you need to retry.'}</p>}
            <form className="composer" onSubmit={e => {e.preventDefault(); submit()}}>
              <textarea ref={composer} id="query" aria-label="Question" disabled={locked} rows={2} maxLength={1000}
                value={draft === null ? query : ''} onChange={e => setQuery(e.target.value)}
                onKeyDown={e => { if(e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  if (indexed.length || mode !== 'files') submit()
                  else props.library()
                } }}
                placeholder={draft !== null ? 'Checking your documents...' : chat ? 'Ask a follow-up…' : 'Ask Petal anything about your files…'}/>
              <div className="bar">
                <button type="button" className="icon clip" title="Attach files" aria-label="Attach files" disabled={locked} onClick={props.attach}><Paperclip/></button>
                <label className="scope"><BookOpen/><span>{providers[scope] || indexed.find(d => d.id === scope)?.name || 'All documents'}</span><ChevronDown/>
                  <select aria-label="Chat scope" value={scope} onChange={e => setScope(e.target.value)} disabled={locked}>
                    <option value="">All documents</option>
                    {Object.entries(providers).map(([key,name])=><option key={key} value={key}>{name}</option>)}
                    {indexed.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </label>
                <label className="scope shrink-0" title="Auto uses local AI for advice and file search for factual questions">
                  <span>{mode === 'auto' ? 'Auto' : mode === 'ai' ? 'AI + files' : 'Files only'}</span><ChevronDown/>
                  <select aria-label="Answer mode" value={mode} onChange={e => setMode(e.target.value)} disabled={locked}>
                    <option value="auto">Auto</option>
                    <option value="ai">AI + files</option>
                    <option value="files">Files only</option>
                  </select>
                </label>
                <button className="send" aria-label="Ask" title="Ask" disabled={locked || !query.trim()}
                  onClick={e => { if (!indexed.length && mode === 'files') {e.preventDefault(); props.library()} }}><ArrowUp/></button>
              </div>
            </form>
            {empty && <div className="ideas">
              {['Summarize a file','Find key points','Compare documents'].map((label,i) =>
                <button key={label} disabled={locked} onClick={() => {
                  if (!indexed.length) {props.library(); return}
                  setQuery(['Summarize the main ideas in this document.', 'What are the key points in my documents?', 'What similarities and differences are there between my documents?'][i])
                  if(i===2) setScope('')
                  composer.current?.focus()
                }}>{i===0 ? <FileText/> : i===1 ? <Sparkles/> : <BookOpen/>}{label}</button>)}
            </div>}
            <p className="hint" role="status">{busy ? 'Working locally…' : props.disabled ? 'Updating library…' :
              mode === 'files' ? 'Answers require evidence from your files.' :
              mode === 'ai' ? 'Local model knowledge and relevant files. No live web search.' :
              'Auto uses local AI for advice. Choose AI + files for general questions.'}</p>
          </>}
          {search && error && <p role="alert">{error}</p>}
        </div>
        <footer><Flower2/>Petal can make mistakes. Check the cited sources.</footer>
      </div>
    </div>
  </div>
}
