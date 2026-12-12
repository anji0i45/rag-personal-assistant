import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

function Workspace() {
  const [status, setStatus] = useState<'Checking' | 'Connected' | 'Unavailable'>('Checking')

  async function checkApi() {
    setStatus('Checking')
    try {
      const response = await fetch('/api/health', {
        cache: 'no-store',
        signal: AbortSignal.timeout(5000),
      })
      const healthy = response.ok && (await response.json()).status === 'ok'
      setStatus(healthy ? 'Connected' : 'Unavailable')
    } catch {
      setStatus('Unavailable')
    }
  }

  useEffect(() => { void checkApi() }, [])

  return (
    <main className="min-h-screen bg-stone-100 px-6 py-12 text-stone-900">
      <section className="mx-auto max-w-3xl">
        <header className="flex items-center justify-between border-b border-stone-300 pb-5">
          <strong>Research Assistant</strong>
          <span className="font-mono text-xs tracking-widest">LOCAL / 01</span>
        </header>
        <h1 className="mt-20 font-serif text-5xl tracking-tight">Research workspace</h1>
        <p className="mt-4 max-w-lg text-stone-600">
          Check the connection to your local API. PDF uploads and document search are planned for the next stages.
        </p>
        <div className="mt-10 flex flex-wrap items-center justify-between gap-5 rounded-xl border border-stone-200 bg-white p-6">
          <div>
            <h2 className="font-semibold">FastAPI server</h2>
            <p role="status" className={status === 'Connected' ? 'text-teal-800' : 'text-amber-800'}>
              {status}
            </p>
          </div>
          <button onClick={checkApi} disabled={status === 'Checking'}
            className="cursor-pointer rounded-lg bg-teal-900 px-5 py-3 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50">
            Check again
          </button>
        </div>
        {status === 'Unavailable' && <p className="mt-4">Start FastAPI and verify the API target in your frontend settings.</p>}
        <a className="mt-6 inline-block text-sm underline underline-offset-4" href="/api/health">View health response</a>
      </section>
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<Workspace />)
