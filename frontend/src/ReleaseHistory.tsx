import {useEffect,useRef,useState} from 'react'
import {ChevronDown,ScrollText,X} from 'lucide-react'
import {createPortal} from 'react-dom'

type Release={version:string;name:string;date:string|null;features:string[]}
const KEY='aas.release-history.last-viewed.v1'
function viewed(){try{return localStorage.getItem(KEY)}catch{return null}}

export function ReleaseHistory({version}:{version?:string}){
 const current=version?'v'+version.replace(/^v/,''):null
 const [seen,setSeen]=useState(viewed),[open,setOpen]=useState(false)
 const [entries,setEntries]=useState<Release[]|null>(null),[selected,setSelected]=useState<string|null>(null)
 const [error,setError]=useState(''),[attempt,setAttempt]=useState(0)
 const trigger=useRef<HTMLButtonElement>(null),dialog=useRef<HTMLDialogElement>(null),closeButton=useRef<HTMLButtonElement>(null)
 const newRelease=current!==null&&current!==seen
 useEffect(()=>{const sync=(e:StorageEvent)=>{if(e.key===KEY||e.key===null)setSeen(viewed())};window.addEventListener('storage',sync);return()=>window.removeEventListener('storage',sync)},[])
 useEffect(()=>{
  if(!open)return
  const d=dialog.current
  if(d&&!d.open){d.showModal();closeButton.current?.focus()}
  return()=>{if(d?.open)d.close();trigger.current?.focus()}
 },[open])
 useEffect(()=>{
  if(!open)return
  const controller=new AbortController()
  setEntries(null);setError('');setSelected(current)
  fetch('/api/releases',{signal:controller.signal}).then(async r=>{
   if(!r.ok)throw Error('Riwayat release tidak dapat dimuat.')
   const body=await r.json()
   if(!Array.isArray(body.releases))throw Error('Riwayat release tidak valid.')
   if(controller.signal.aborted)return
   const items:Release[]=body.releases
   setEntries(items);setSelected(items.find(x=>x.version===current)?.version??items[0]?.version??null)
  }).catch(e=>{if(!controller.signal.aborted)setError(String(e.message??e))})
  return()=>controller.abort()
 },[open,current,attempt])
 function show(){
  if(current){setSeen(current);try{localStorage.setItem(KEY,current)}catch{/* session-only fallback */}}
  setOpen(true)
 }
 const hide=()=>setOpen(false)
 const detail=(r:Release)=><div className="release-detail-body"><div className="release-detail-meta"><strong>{r.version}</strong>{r.version===current&&<span>Current version</span>}{r.date&&<time dateTime={r.date}>{r.date}</time>}</div>{r.name&&<h3>{r.name}</h3>}{r.features.length?<ul>{r.features.map((item,i)=><li key={i}>{item}</li>)}</ul>:<p className="storage-muted">Tidak ada catatan fitur.</p>}</div>
 const active=entries?.find(x=>x.version===selected)
 return <>
  <button ref={trigger} className="icon-btn release-trigger" aria-label={newRelease?'Release History — versi baru':'Release History'} title="Release History" aria-haspopup="dialog" onClick={show}><ScrollText size={18}/>{newRelease&&<span className="release-dot" aria-hidden="true"/>}</button>
  {createPortal(<dialog ref={dialog} className="release-dialog" aria-labelledby="release-title" onCancel={e=>{e.preventDefault();hide()}} onClick={e=>{if(e.target===dialog.current)hide()}}>
   <div className="release-modal"><header className="storage-modal-header"><h2 id="release-title"><ScrollText size={21}/> Release History</h2><button ref={closeButton} className="icon-btn" aria-label="Tutup Release History" onClick={hide}><X size={22}/></button></header>
    {error?<div className="release-message" role="alert"><p>{error}</p><button className="secondary" onClick={()=>setAttempt(x=>x+1)}>Coba lagi</button></div>:entries===null?<div className="release-message" role="status">Memuat riwayat…</div>:!entries.length?<div className="release-message">Belum ada catatan release.</div>:<>
     <div className="release-panels"><nav aria-label="Versi aplikasi" className="release-versions">{entries.map(r=><button key={r.version} className={selected===r.version?'selected':''} aria-pressed={selected===r.version} onClick={()=>setSelected(r.version)}><strong>{r.version}</strong>{r.name&&<small>{r.name}</small>}{r.version===current&&<span className="release-current-dot" title="Current version"/>}</button>)}</nav><section className="release-detail" aria-label="Detail release" key={selected}>{active&&detail(active)}</section></div>
     <div className="release-accordion">{entries.map(r=><section key={r.version} className={selected===r.version?'selected':''}><button aria-expanded={selected===r.version} onClick={()=>setSelected(selected===r.version?null:r.version)}><span><strong>{r.version}</strong>{r.name&&<small>{r.name}</small>}</span>{r.version===current&&<span className="release-current-dot" title="Current version"/>}<ChevronDown size={18}/></button>{selected===r.version&&detail(r)}</section>)}</div>
    </>}
   </div></dialog>,document.body)}
 </>
}
