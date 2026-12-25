import { extensions, locationLabel } from './features'
import { RefreshCw, X } from 'lucide-react'
import ChatPanel from './ChatPanel'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

type DocumentInfo = { state?: string; attempts?: number; error?: string; provider?: string; id: string; name: string; size: number; page_count: number; chunk_count: number }
type Page = { page: number; text: string }

async function send(path: string, options?: RequestInit) {
  const response = await fetch('/api/documents' + path, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'Library unavailable. Check FastAPI and retry.')
  }
  return response
}

async function request<T>(path = '', options?: RequestInit): Promise<T> {
  return (await send(path, options)).json()
}

function Workspace() {
  const library = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const [docs, setDocs] = useState<DocumentInfo[]>([])
  const [preview, setPreview] = useState<{ id: string; pages: Page[] }>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [drag, setDrag] = useState(false)
  const [online, setOnline] = useState(false)

  async function run(label: string, action: () => Promise<void>) {
    if (busy) return
    setBusy(label)
    setError('')
    try {
      await action()
      setOnline(true)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not complete request.')
      setOnline(false)
    } finally {
      setBusy('')
    }
  }

  function refresh() {
    void run('Checking library…', async () => {
      setDocs(await request<DocumentInfo[]>())
      setPreview(undefined)
    })
  }
  useEffect(refresh, [])

  useEffect(() => {
    if (busy || !docs.some(doc => doc.state && doc.state !== 'failed')) return
    const controller = new AbortController()
    let timer: number
    async function poll() {
      try {
        const updated = await request<DocumentInfo[]>('', {signal: controller.signal})
        if (!controller.signal.aborted) {
          setDocs(updated)
          setOnline(true)
        }
      } catch {
        if (controller.signal.aborted) return
        setOnline(false)
        timer = window.setTimeout(poll, 5000)
      }
    }
    timer = window.setTimeout(poll, 2000)
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [docs, busy])

  function upload(files: File[]) {
    if (!files.length) return
    void run('Uploading files…', async () => {
      const failures: string[] = []
      for (const file of files) {
        if ((!file.name.includes('.') || !extensions.includes(file.name.split('.').pop()!.toLowerCase())) || file.size > 10 * 1024 * 1024) {
          failures.push(file.name + ': Choose a supported document or image up to 10 MiB.')
          continue
        }
        const body = new FormData()
        body.append('file', file)
        try {
          const saved = await request<DocumentInfo>('?background=true', { method: 'POST', body })
          setDocs(list => [saved, ...list])
        } catch (e) {
          failures.push(file.name + ': ' + (e instanceof Error ? e.message : 'Upload failed'))
        }
      }
      setError(failures.join('\n'))
    })
  }

  return <main>
    <ChatPanel refresh={refresh} documents={docs} disabled={!!busy}
      library={() => library.current?.showModal()} attach={() => input.current?.click()}/>
    <dialog ref={library} aria-labelledby="library-title" className="library"
      onClick={e => { if (e.target === library.current) library.current.close() }}>
      <div className="shelf">
        <header className="flex items-center gap-3">
          <h2 id="library-title" className="mr-auto">My library</h2>
          <button className="icon" title="Refresh library" aria-label="Refresh library" disabled={!!busy} onClick={refresh}><RefreshCw/></button>
          <button className="icon" aria-label="Close library" onClick={() => library.current?.close()}><X/></button>
        </header>
      <input hidden multiple ref={input} type="file" accept={extensions.map(ext => '.' + ext).join(',')} onChange={e => {
        library.current?.showModal()
        upload(Array.from(e.target.files ?? []))
        e.target.value = ''
      }} />
      <button disabled={!!busy} onClick={() => input.current?.click()}
        onDragOver={e => { e.preventDefault(); setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); upload(Array.from(e.dataTransfer.files)) }}
        className={'my-7 flex w-full flex-col items-center gap-3 rounded-2xl border-2 border-dashed border-teal-700/50 py-10 hover:bg-teal-50 ' + (drag ? 'bg-teal-100' : 'bg-white')}>
        <span className="rounded-lg bg-teal-900 px-5 py-3 font-medium text-white">Browse files</span>
        <span>or drop documents here</span>
        <span className="text-sm text-stone-500">PDF, DOCX, XLSX, PPTX, CSV, TXT, Markdown, PNG or JPEG<br/>10 MiB per file / 500,000 characters / 25 scanned pages</span>
      </button>
      <p role="status" className="text-sm text-teal-800">{busy || (online && docs.length === 0 ? 'Your library is empty. Add a file to get started.' : '')}</p>
      {error && <p role="alert" className="my-3 whitespace-pre-wrap wrap-anywhere text-red-800">{error}</p>}
      <h2 className="my-5 font-semibold">Saved documents ({docs.length})</h2>
      {docs.map(doc => <article key={doc.id} className="mb-3 rounded-xl border border-stone-200 bg-white p-5">
        <div className="flex flex-wrap items-center gap-4">
          <div className="min-w-0 flex-1 basis-48">
            <h3 className="font-medium wrap-anywhere">{doc.name}</h3>
            {doc.provider && doc.provider !== 'upload' && <small>Synced from {doc.provider}. Disconnect to stop syncing.</small>}
            <p className="text-sm text-stone-500">{doc.page_count ? locationLabel(doc.name, doc.page_count, true) : 'Uploaded'} · {Math.ceil(doc.size / 1024)} KB</p>
          </div>
          {doc.state && doc.state !== 'failed' ? (
            <span role="status" className="rounded-xl bg-pink-50 px-3 py-2 text-sm text-pink-900">
              {!online ? 'Reconnecting...' : doc.state === 'queued' ? 'Queued' :
                doc.state === 'retry' ? 'Retry scheduled' : 'Processing'} {doc.attempts ? '(' + doc.attempts + '/3)' : ''}
            </span>
          ) : doc.chunk_count > 0 ? (
            <span className="rounded-full bg-teal-50 px-3 py-1 text-sm text-teal-900">
              {doc.chunk_count} {doc.chunk_count === 1 ? 'chunk' : 'chunks'} indexed
            </span>
          ) : (
            <>
            {doc.error && <span role="alert" className="text-sm text-red-800">{doc.error}</span>}
            <button disabled={!!busy} className="rounded-lg bg-teal-900 px-3 py-2 text-white"
              onClick={() => run('Queuing file…', async () => {
                const result = await request<{chunk_count: number}>('/' + doc.id + '/index?background=true', {method: 'POST'})
                setDocs(list => list.map(item => item.id === doc.id ? {...item, ...result} : item))
              })}>{doc.state === 'failed' ? 'Retry' : 'Index document'}</button></>
          )}
          <button disabled={!!busy || !doc.page_count} aria-expanded={preview?.id === doc.id} className="text-teal-900 underline underline-offset-4" onClick={() => {
            if (preview?.id === doc.id) setPreview(undefined)
            else void run('Loading text…', async () => setPreview({id: doc.id, pages: await request<Page[]>('/' + doc.id)}))
          }}>{preview?.id === doc.id ? 'Close' : 'View text'}</button>
          <button disabled={!!busy} className="text-red-800" onClick={() => {
            if (confirm('Delete ' + doc.name + ' and its text? Saved chat answers will remain, but their citations will be unavailable.')) {
              void run('Deleting…', async () => {
                await send('/' + doc.id, {method: 'DELETE'})
                setDocs(list => list.filter(item => item.id !== doc.id))
                if (preview?.id === doc.id) setPreview(undefined)
              })
            }
          }}>Delete</button>
        </div>
        {preview?.id === doc.id && <div className="mt-4 max-h-96 overflow-auto border-t border-stone-200">
          {preview.pages.map(page => <section key={page.page}>
            <h4 className="my-3 text-sm font-semibold text-teal-900">{locationLabel(doc.name, page.page)}</h4>
            <p className="whitespace-pre-wrap wrap-anywhere">{page.text || 'No text detected on this page.'}</p>
            </section>)}
        </div>}
      </article>)}
      </div>
    </dialog>
  </main>
}

createRoot(document.getElementById('root')!).render(<Workspace />)
