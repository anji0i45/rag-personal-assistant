import ChatPanel from './ChatPanel'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

type DocumentInfo = { id: string; name: string; size: number; page_count: number; chunk_count: number }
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

  function upload(files: File[]) {
    if (!files.length) return
    void run('Extracting text and creating local embeddings…', async () => {
      const failures: string[] = []
      for (const file of files) {
        if (!/\.(pdf|txt)$/i.test(file.name) || file.size > 10 * 1024 * 1024) {
          failures.push(file.name + ': Choose a PDF or TXT up to 10 MiB.')
          continue
        }
        const body = new FormData()
        body.append('file', file)
        try {
          const saved = await request<DocumentInfo>('', { method: 'POST', body })
          setDocs(list => [saved, ...list])
          if (!saved.chunk_count) failures.push(file.name + ': Saved without embeddings. Retry with Index document.')
        } catch (e) {
          failures.push(file.name + ': ' + (e instanceof Error ? e.message : 'Upload failed'))
        }
      }
      setError(failures.join('\n'))
    })
  }

  return <main className="min-h-screen bg-[#f7f7f2] px-5 py-9 text-stone-900">
    <section className="mx-auto max-w-5xl">
      <header className="flex items-center justify-between border-b border-stone-300 pb-5">
        <strong>Research Assistant</strong>
        <button disabled={!!busy} onClick={refresh} className="text-sm text-teal-900 underline underline-offset-4">Refresh library</button>
      </header>
      <h1 className="mt-12 font-serif text-5xl tracking-tight">Research workspace</h1>
      <p className="mt-3 text-stone-600">Ask follow-up questions or search your local document library.</p>
      <ChatPanel key={docs.map(d => d.id + d.chunk_count).join()} documents={docs} disabled={!!busy} />
      <input hidden multiple ref={input} type="file" accept=".pdf,.txt" onChange={e => {
        upload(Array.from(e.target.files ?? []))
        e.target.value = ''
      }} />
      <button disabled={!!busy} onClick={() => input.current?.click()}
        onDragOver={e => { e.preventDefault(); setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); upload(Array.from(e.dataTransfer.files)) }}
        className={'my-7 flex w-full flex-col items-center gap-3 rounded-2xl border-2 border-dashed border-teal-700/50 py-10 hover:bg-teal-50 ' + (drag ? 'bg-teal-100' : 'bg-white')}>
        <span className="rounded-lg bg-teal-900 px-5 py-3 font-medium text-white">↑ Browse files</span>
        <span>or drop documents here</span>
        <span className="text-sm text-stone-500">PDF or UTF-8 TXT · 10 MiB each · up to 300 PDF pages</span>
      </button>
      <p role="status" className="text-sm text-teal-800">{busy || (online && docs.length === 0 ? 'Your library is empty. Try sample.txt from the project folder.' : '')}</p>
      {error && <p role="alert" className="my-3 whitespace-pre-wrap wrap-anywhere text-red-800">{error}</p>}
      <h2 className="my-5 font-semibold">Saved documents ({docs.length})</h2>
      {docs.map(doc => <article key={doc.id} className="mb-3 rounded-xl border border-stone-200 bg-white p-5">
        <div className="flex flex-wrap items-center gap-4">
          <div className="min-w-0 flex-1 basis-48">
            <h3 className="font-medium wrap-anywhere">{doc.name}</h3>
            <p className="text-sm text-stone-500">{doc.page_count} {doc.page_count === 1 ? 'page' : 'pages'} · {Math.ceil(doc.size / 1024)} KB</p>
          </div>
          {doc.chunk_count > 0 ? (
            <span className="rounded-full bg-teal-50 px-3 py-1 text-sm text-teal-900">
              {doc.chunk_count} {doc.chunk_count === 1 ? 'chunk' : 'chunks'} indexed
            </span>
          ) : (
            <button disabled={!!busy} className="rounded-lg bg-teal-900 px-3 py-2 text-white"
              onClick={() => run('Creating local embeddings…', async () => {
                const result = await request<{chunk_count: number}>('/' + doc.id + '/index', {method: 'POST'})
                setDocs(list => list.map(item => item.id === doc.id ? {...item, ...result} : item))
              })}>Index document</button>
          )}
          <button disabled={!!busy} aria-expanded={preview?.id === doc.id} className="text-teal-900 underline underline-offset-4" onClick={() => {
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
            <h4 className="my-3 text-sm font-semibold text-teal-900">Page {page.page}</h4>
            <p className="whitespace-pre-wrap wrap-anywhere">{page.text || 'No text detected on this page.'}</p>
          </section>)}
        </div>}
      </article>)}
    </section>
  </main>
}

createRoot(document.getElementById('root')!).render(<Workspace />)
