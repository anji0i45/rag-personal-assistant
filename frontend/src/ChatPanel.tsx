import { useEffect, useRef, useState } from 'react'
import { Plus, BookOpen, MessageCircle, Search as Lens, ArrowUp, Paperclip, Upload, ChevronDown, Menu, X, Pencil, Trash2, FileText, Sparkles, ShieldCheck, PanelLeft, Flower2 } from 'lucide-react'
import { Bloom, Garden } from './Garden'
import Search from './Search'

type Summary = { id: string; title: string }
type Source = { name: string | null; page: number; passage: string }
type Turn = { id: number; question: string; answer: string; scope: string | null; sources: Source[] }
type Chat = Summary & { turns: Turn[] }
type Props = {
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
  const [drawer, setDrawer] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const composer = useRef<HTMLTextAreaElement>(null)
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
    setDrawer(false)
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
      if (scope && !indexed.some(d => d.id === scope)) setScope('')
    })
  }, [libraryKey])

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


  const title = search ? 'Search passages' : chat?.title || 'New chat'
  const empty = !search && !chat
  return <div className={'layout' + (drawer ? ' open' : '') + (collapsed ? ' collapsed' : '')}
    onKeyDown={e => { if (e.key === 'Escape') setDrawer(false) }}>
    {drawer && <button className="shade" aria-label="Close menu" onClick={() => setDrawer(false)}/>}
    <aside className="rail">
      <div className="brand"><Bloom/>Petal
        <button className="icon mobile" aria-label="Close sidebar" onClick={() => setDrawer(false)}><X/></button>
      </div>
      <button className="new" disabled={locked} onClick={() => select()}><Plus/>New chat</button>
      <button className={'navItem'+(search ? ' current':'')} onClick={() => {setSearch(true); setDrawer(false)}} disabled={locked}><Lens/>Search passages</button>
      <button className="navItem" onClick={() => {setDrawer(false); props.library()}}><BookOpen/>My library <small>{props.documents.length}</small></button>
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
          <button disabled={locked} title="Rename" aria-label="Rename" className="icon" onClick={() => rename(chat)}><Pencil/></button>
          <button disabled={locked} title="Delete chat" aria-label="Delete chat" className="icon" onClick={() => remove(chat)}><Trash2/></button>
        </>}
        <button className="upload" onClick={props.library}><Upload/>Upload<span> files</span></button>
      </header>
      <div className={'canvas'+(empty ? ' welcome':'')}>
        {empty && <div aria-hidden="true" className="art">
          <Garden side="left"/><Garden side="right"/>
          {Array.from({length:11},(_,i) => <i key={i}/>)}
        </div>}
        <div className={'stage'+(chat && !search ? ' thread':'')}>
          {search ? <><button className="mb-5 text-sm text-teal-900 underline" onClick={() => setSearch(false)}>Back to chat</button><h1>Search <em>passages</em></h1><Search key={libraryKey} {...props}/></> : <>
            {empty && <div className="hero">
              <div className="crest"><Sparkles/><Bloom/><Sparkles/></div>
              <h1>What’s on your <em>mind?</em></h1>
              <p>Ask questions, explore ideas, and find answers in your documents.</p>
            </div>}
            {chat && <div ref={log} role="log" className="history">
              {chat.turns.map(turn => <div key={turn.id} className="turn">
                <p className="question">{turn.question}</p>
                <div className="reply"><Bloom/><div><strong>Petal</strong>
                  <p>{turn.answer}</p>
                  {turn.sources.map((source,i) => source.name ?
                    <details key={i}>
                      <summary><FileText/>[{i+1}] {source.name} · Page {source.page}</summary>
                      <p>{source.passage}</p>
                    </details> : <small key={i}>[{i+1}] Source removed</small>)}
                </div></div>
              </div>)}
            </div>}
            <form className="composer" onSubmit={e => {e.preventDefault(); submit()}}>
              <textarea ref={composer} id="query" aria-label="Question" disabled={locked} rows={2} maxLength={1000}
                value={query} onChange={e => setQuery(e.target.value)}
                onKeyDown={e => { if(e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  if (indexed.length) submit()
                  else props.library()
                } }}
                placeholder={chat ? 'Ask a follow-up…' : 'Ask Petal anything about your files…'}/>
              <div className="bar">
                <button type="button" className="icon clip" title="Attach files" aria-label="Attach files" disabled={locked} onClick={props.attach}><Paperclip/></button>
                <label className="scope"><BookOpen/><span>{indexed.find(d => d.id === scope)?.name || 'All documents'}</span><ChevronDown/>
                  <select aria-label="Chat scope" value={scope} onChange={e => setScope(e.target.value)} disabled={locked}>
                    <option value="">All documents</option>
                    {indexed.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </label>
                <button className="send" aria-label="Ask" title="Ask" disabled={locked || !query.trim()}
                  onClick={e => { if (!indexed.length) {e.preventDefault(); props.library()} }}><ArrowUp/></button>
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
              !indexed.length ? 'Upload a PDF or text file to start chatting.' : ''}</p>
          </>}
          {error && <p role="alert">{error}</p>}
        </div>
        <footer><Flower2/>Petal can make mistakes. Check the cited sources.</footer>
      </div>
    </div>
  </div>
}
