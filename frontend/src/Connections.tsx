import { useEffect, useRef, useState } from 'react'
import { X, Link2, RefreshCw, Unplug } from 'lucide-react'

const names = { drive: 'Google Drive', slack: 'Slack', notion: 'Notion' }
type Provider = keyof typeof names
type Service = {
  provider: Provider
  status: string
  configured: boolean
  resource?: string
  count: number
  checked?: string
  redirect?: string
  pages?: {name:string; original_url:string}[]
}
const hints = {drive: 'File ID', slack: 'Public channel ID', notion: 'Page ID'}

export default function Connections({close}: {close: () => void}) {
  const modal = useRef<HTMLDialogElement>(null)
  const [setup, setSetup] = useState(() => {
    const step = new URLSearchParams(location.search).get('connected')
    return step === 'setup' || step === 'cancelled' || sessionStorage.getItem('notionPending') === 'yes'
  })
  const [clientId, setClientId] = useState('')
  const [secret, setSecret] = useState('')
  const [items, setItems] = useState<Service[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [ids, setIds] = useState<Record<Provider,string>>({drive:'', slack:'', notion:''})
  function requestClose() {
    if (busy) return
    if ((clientId.trim() || secret) && !confirm('Notion setup is unfinished. Closing clears these fields. Close anyway?')) return
    close()
  }
  async function reload() {
    try {
      const res = await fetch('/api/connect')
      if (!res.ok) throw Error()
      const services: Service[] = await res.json()
      setItems(services)
      if (services.some(item => item.provider === 'notion' && item.status !== 'disconnected')) {
        sessionStorage.removeItem('notionPending')
      }
    } catch {setError('Cannot reach the connections service.')}
  }
  useEffect(() => {
    modal.current?.showModal()
    if (new URLSearchParams(location.search).get('connected') === 'cancelled') setError('Sign-in cancelled. You can connect again.')
    void reload()
    const id = setInterval(reload, 4000)
    return () => clearInterval(id)
  }, [])
  async function action(p:Provider, task:string) {
    if (!task && !confirm('Disconnect and remove synced documents? Saved answers will remain.')) return
    setError('')
    setBusy(true)
    try {
      const res = await fetch('/api/connect/'+p+task, {
        method: task ? 'POST':'DELETE', headers:{'Content-Type':'application/json'},
        body: task === '/start' ? JSON.stringify(p === 'notion' ?
          {client_id:clientId.trim(), client_secret:secret.trim()} : {resource:ids[p].trim()}) : undefined,
      })
      if (!res.ok) {
        const detail = (await res.json()).detail
        throw Error(typeof detail === 'string' ? detail : 'Check the resource ID.')
      }
      if (task === '/start') {
        if (p === 'notion') sessionStorage.setItem('notionPending', 'yes')
        setSecret('')
        window.location.assign((await res.json()).url)
      }
      else await reload()
    } catch (e) {setError(e instanceof Error ? e.message : 'Connection failed.')}
    finally {setBusy(false)}
  }
  return <dialog ref={modal} onCancel={event => {event.preventDefault(); requestClose()}} aria-label="Connected apps" className="fixed inset-0 z-50 m-auto max-h-[90dvh] w-[min(92vw,590px)] overflow-y-auto rounded-3xl border border-pink-100 bg-white p-6 text-[#542838] shadow-2xl">
    <button aria-label="Close connections" className="float-right" onClick={requestClose} disabled={busy}><X/></button>
    <h2 className="text-2xl font-semibold">Connected apps</h2>
    <p className="my-3 text-sm">Select a Drive file, a Slack channel or multiple pages in Notion. Petal checks for changes every 15 minutes. Slack keeps the latest 15 messages.</p>
    {items.map(({provider:p,status,count,checked,configured,redirect,pages}) =>
      <section key={p} className="my-3 rounded-2xl border border-pink-100 bg-[#fff8fa] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><strong>{names[p]}</strong>
          <span className="text-xs">{status === 'disconnected' && !configured ? 'Setup required' : status}</span></div>
        {status === 'disconnected' && p === 'notion' ?
          <div className="mt-3 text-sm">
            <p className="my-2 rounded-xl bg-white px-3 py-2" role="status">
              <strong>Not connected.</strong> {sessionStorage.getItem('notionPending') === 'yes'
                ? 'Petal has not received approval. Retry and keep the tab open until you return to Petal.'
                : 'Signing into Notion alone does not share pages with Petal.'}
            </p>
            {!configured && setup && <div className="my-3 grid gap-2">
              <p>1. Open the <a className="font-semibold underline" href="https://www.notion.so/my-integrations" target="_blank" rel="noreferrer">Notion developer portal</a>. Create an OAuth integration with read content access. Register this redirect URL, then return to this tab.</p>
              <code className="select-all break-all rounded-lg bg-white p-2">{redirect}</code>
              <p>2. Copy the OAuth client ID and secret from the integration settings into these fields. Never enter your Notion password here.</p>
              <input aria-label="Notion OAuth client ID" autoComplete="off" placeholder="OAuth client ID" className="rounded-lg border border-pink-200 bg-white p-2" value={clientId} onChange={e=>setClientId(e.target.value)}/>
              <input aria-label="Notion OAuth client secret" type="password" autoComplete="off" placeholder="OAuth client secret" className="rounded-lg border border-pink-200 bg-white p-2" value={secret} onChange={e=>setSecret(e.target.value)}/>
            </div>}
            {(configured || setup) && <p className="mt-3">
              {!configured && '3. '}Choose <strong>Continue to Notion</strong>, select the pages to share, then click <strong>Allow access</strong>. Wait for Petal to reopen and show the indexed page count. Shared subpages can also be indexed.
            </p>}
            {redirect && new URL(redirect).hostname !== location.hostname ?
              <a className="underline" href={'http://'+new URL(redirect).hostname+':'+location.port+'/?connected=setup'}>Open Petal on the callback hostname to sign in</a> :
              <button className="mt-3 inline-flex items-center gap-2 rounded-full bg-[#ab365e] px-4 py-2 font-semibold text-white disabled:opacity-50"
                disabled={busy || (!configured && setup && (!clientId.trim() || !secret.trim()))}
                onClick={()=>!configured && !setup ? setSetup(true) : void action(p,'/start')}>
                <Link2 size={16}/>{configured || setup ? 'Continue to Notion' : 'Set up Notion'}
              </button>}
          </div>
          : status === 'disconnected' ? configured ?
          <div className="mt-3 flex flex-wrap gap-3"><input aria-label={hints[p]} className="min-w-0 flex-1 rounded-xl border border-pink-200 bg-white p-2" placeholder={hints[p]}
            value={ids[p]} onChange={e=>setIds({...ids,[p]:e.target.value})}/>
            <button className="inline-flex items-center gap-1" disabled={busy || !ids[p].trim()} onClick={()=>action(p,'/start')}><Link2 size={16}/> Connect</button></div>
          : <p className="mt-2 text-sm">Set the local token key and {names[p]} OAuth credentials, then restart Petal.{p==='slack' && ' Slack also needs an HTTPS callback.'}</p>
          : <>
            <p className="my-2 text-sm">{count} indexed / Last successful check {checked ? new Date(checked).toLocaleString() : 'pending'}</p>
            {p === 'notion' && status === 'ready' && !count && <p className="mb-2 text-sm">No pages found yet. Share pages with this integration in Notion, then try Sync now.</p>}
            {p === 'notion' && !!pages?.length && <details className="mb-3 text-sm">
              <summary className="cursor-pointer">Indexed Notion pages ({count})</summary>
              {pages.map(page=><a key={page.original_url} className="block break-words underline" href={page.original_url} target="_blank" rel="noreferrer">{page.name.replace(/\.txt$/,'')}</a>)}
            </details>}
            <div className="flex flex-wrap gap-5 text-sm">
              <button className="inline-flex items-center gap-1" disabled={busy || status==='syncing'} onClick={()=>action(p,'/sync')}><RefreshCw size={15}/> Sync now</button>
              <button className="inline-flex items-center gap-1" disabled={busy} onClick={()=>action(p,'')}><Unplug size={15}/> Disconnect</button>
            </div></>}
      </section>)}
    {error && <p role="alert">{error}</p>}
    <p className="text-xs">Disconnect removes local synced files. Revoke app access separately in the provider account.</p>
  </dialog>
}
