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
}
const hints = {drive: 'File ID', slack: 'Public channel ID', notion: 'Page ID'}

export default function Connections({close}: {close: () => void}) {
  const modal = useRef<HTMLDialogElement>(null)
  const [items, setItems] = useState<Service[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [ids, setIds] = useState<Record<Provider,string>>({drive:'', slack:'', notion:''})
  async function reload() {
    try {
      const res = await fetch('/api/connect')
      if (!res.ok) throw Error()
      setItems(await res.json())
    } catch {setError('Cannot reach the connections service.')}
  }
  useEffect(() => {
    modal.current?.showModal()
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
        body: task === '/start' ? JSON.stringify({resource:ids[p].trim()}) : undefined,
      })
      if (!res.ok) {
        const detail = (await res.json()).detail
        throw Error(typeof detail === 'string' ? detail : 'Check the resource ID.')
      }
      if (task === '/start') window.location.assign((await res.json()).url)
      else await reload()
    } catch (e) {setError(e instanceof Error ? e.message : 'Connection failed.')}
    finally {setBusy(false)}
  }
  return <dialog ref={modal} onCancel={close} aria-label="Connected apps" className="fixed inset-0 z-50 m-auto max-h-[90dvh] w-[min(92vw,590px)] overflow-y-auto rounded-3xl border border-pink-100 bg-white p-6 text-[#542838] shadow-2xl">
    <button aria-label="Close connections" className="float-right" onClick={close}><X/></button>
    <h2 className="text-2xl font-semibold">Connected apps</h2>
    <p className="my-3 text-sm">Select one file, channel or page per app. Petal checks for changes every 15 minutes. Slack keeps the latest 15 messages.</p>
    {items.map(({provider:p,status,count,checked,configured}) =>
      <section key={p} className="my-3 rounded-2xl border border-pink-100 bg-[#fff8fa] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><strong>{names[p]}</strong>
          <span className="text-xs">{status === 'disconnected' && !configured ? 'Setup required' : status}</span></div>
        {status === 'disconnected' ? configured ?
          <div className="mt-3 flex flex-wrap gap-3"><input aria-label={hints[p]} className="min-w-0 flex-1 rounded-xl border border-pink-200 bg-white p-2" placeholder={hints[p]}
            value={ids[p]} onChange={e=>setIds({...ids,[p]:e.target.value})}/>
            <button className="inline-flex items-center gap-1" disabled={busy || !ids[p].trim()} onClick={()=>action(p,'/start')}><Link2 size={16}/> Connect</button></div>
          : <p className="mt-2 text-sm">Set the local token key and {names[p]} OAuth credentials, then restart Petal.{p==='slack' && ' Slack also needs an HTTPS callback.'}</p>
          : <>
            <p className="my-2 text-sm">{count} indexed / Last successful check {checked ? new Date(checked).toLocaleString() : 'pending'}</p>
            <div className="flex flex-wrap gap-5 text-sm">
              <button className="inline-flex items-center gap-1" disabled={busy || status==='syncing'} onClick={()=>action(p,'/sync')}><RefreshCw size={15}/> Sync now</button>
              <button className="inline-flex items-center gap-1" disabled={busy} onClick={()=>action(p,'')}><Unplug size={15}/> Disconnect</button>
            </div></>}
      </section>)}
    {error && <p role="alert">{error}</p>}
    <p className="text-xs">Disconnect removes local synced files. Revoke app access separately in the provider account.</p>
  </dialog>
}
