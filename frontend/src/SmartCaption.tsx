import {useEffect,useRef,useState} from 'react'
import {Copy,RefreshCw,Sparkles,LoaderCircle} from 'lucide-react'
import {useToast} from './Toast'

type Item={pov:string;text:string;revision:number}
type Publishing={suggestions:[Item,Item];max_chars:number}
type Slot=0|1
const slots:Slot[]=[0,1]
const chars=(text:string)=>Array.from(text).length
const LIMIT=150
class ApiError extends Error{
 constructor(public status:number,message:string){super(message)}
}
async function request<T>(url:string,method:string,data?:unknown):Promise<T>{
 const res=await fetch(url,{method,headers:{'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data),keepalive:true})
 if(!res.ok){
  let msg='HTTP '+res.status
  try{const body=await res.json();msg=typeof body.detail==='string'?body.detail:msg}catch{}
  throw new ApiError(res.status,msg)
 }
 return res.json()
}

export function SmartCaption({id}:{id:string}){
 const base='/api/projects/'+id+'/publishing'
 const toast=useToast()
 const [items,setItems]=useState<Publishing|null>(null)
 const [drafts,setDrafts]=useState<[string,string]>(['',''])
 const [error,setError]=useState('')
 const [saving,setSaving]=useState(false)
 const [generating,setGenerating]=useState(false)
 const [loading,setLoading]=useState(true)
 const saved=useRef<Publishing|null>(null)
 const draft=useRef<[string,string]>(['',''])
 const mounted=useRef(true)
 const timer=useRef<ReturnType<typeof setTimeout>|null>(null)
 const chain=useRef<Promise<unknown>>(Promise.resolve())
 const conflict=useRef(false)
 const generatingRef=useRef(false)
 const loadingRef=useRef(false)
 const fields=useRef<(HTMLTextAreaElement|null)[]>([])
 const changed=()=>slots.some(i=>saved.current&&draft.current[i]!==saved.current.suggestions[i].text)
 const sync=()=>{if(mounted.current){setItems(saved.current);setDrafts([...draft.current])}}
 const fail=(e:unknown)=>{
  if(e instanceof ApiError&&e.status===409)conflict.current=true
  if(mounted.current)setError(e instanceof Error?e.message:String(e))
 }
 const clearTimer=()=>{if(timer.current!==null){clearTimeout(timer.current);timer.current=null}}
 async function load(){
  if(loadingRef.current||generatingRef.current)return
  loadingRef.current=true
  if(mounted.current){setLoading(true);setError('')}
  try{
   const data=await request<Publishing>(base+'/ensure','POST')
   saved.current=data;draft.current=[data.suggestions[0].text,data.suggestions[1].text]
   conflict.current=false;sync()
  }catch(e){fail(e)}
  finally{loadingRef.current=false;if(mounted.current)setLoading(false)}
 }
 // Serialize requests, so typing while a previous save is in flight cannot
 // reuse a stale revision. Other devices get an explicit conflict instead.
 const enqueue=(task:()=>Promise<void>)=>{
  const next=chain.current.catch(()=>{}).then(task)
  chain.current=next.catch(()=>{})
  return next
 }
 async function saveDrafts(){
  if(!saved.current||!changed())return
  if(conflict.current)throw new Error('Caption berubah di perangkat lain. Salin draft, lalu muat ulang dari server.')
  if(mounted.current){setSaving(true);setError('')}
  try{
   for(const i of slots){
    const original:Item=saved.current.suggestions[i],text:string=draft.current[i]
    if(original.text===text)continue
    const data:Publishing=await request<Publishing>(base+'/'+i,'PUT',{text,revision:original.revision})
    // Only update the saved slot; never replace the user's in-flight draft or
    // silently accept a different slot's revisions from another device.
    saved.current={...saved.current,suggestions:saved.current.suggestions.map((item,j):Item=>j===i?data.suggestions[i]:item) as [Item,Item]}
    sync()
   }
  }catch(e){fail(e);throw e}
  finally{if(mounted.current)setSaving(false)}
 }
 const flush=()=>{
  clearTimer()
  return enqueue(saveDrafts).catch(()=>{})
 }
 useEffect(()=>{
  mounted.current=true
  void load()
  const leaving=()=>{void flush()}
  window.addEventListener('pagehide',leaving)
  return()=>{mounted.current=false;window.removeEventListener('pagehide',leaving);void flush()}
 },[id])
 function edit(i:Slot,value:string){
  if(generatingRef.current||loadingRef.current)return
  const next=Array.from(value).slice(0,LIMIT).join('')
  draft.current=[...draft.current];draft.current[i]=next;sync()
  clearTimer();timer.current=setTimeout(()=>void flush(),500)
 }
 async function regenerate(slot?:Slot){
  if(generatingRef.current||loadingRef.current||!saved.current)return
  generatingRef.current=true;setGenerating(true);clearTimer()
  try{
   await enqueue(async()=>{
    await saveDrafts()
    if(conflict.current)throw new Error('Muat ulang caption terlebih dahulu.')
    const previous=saved.current!
    const data=await request<Publishing>(base+'/regenerate','POST',{slot:slot??null,revisions:previous.suggestions.map(x=>x.revision)})
    for(const i of slots){
     if(slot!==undefined&&i!==slot)continue
     previous.suggestions[i]=data.suggestions[i]
     draft.current[i]=data.suggestions[i].text
    }
    saved.current={...previous,suggestions:[...previous.suggestions]};sync()
   })
   if(mounted.current){setError('');toast('success',slot===undefined?'Dua caption dibuat ulang.':'Caption dibuat ulang.')}
  }catch(e){fail(e);if(mounted.current)toast('error','Caption gagal dibuat ulang.')}
  finally{generatingRef.current=false;if(mounted.current)setGenerating(false)}
 }
 async function reload(){
  if(generatingRef.current||loadingRef.current)return
  // Reload is explicit on conflict; warn before discarding a draft.
  if(changed()&&!window.confirm('Muat ulang caption dari server? Perubahan yang belum tersimpan akan hilang. Salin draft dahulu jika perlu.'))return
  clearTimer()
  await enqueue(load)
 }
 async function copy(i:Slot){
  const text=draft.current[i]
  if(!text.trim())return
  let ok=false
  try{
   if(navigator.clipboard&&window.isSecureContext){await navigator.clipboard.writeText(text);ok=true}
  }catch{}
  if(!ok){
   // Local HTTP/LAN (including mobile Safari) may lack Clipboard API.
   const field=fields.current[i]
   if(field){
    field.focus();field.select();field.setSelectionRange(0,field.value.length)
    try{ok=document.execCommand('copy')}catch{}
   }
  }
  if(ok)toast('success','Caption dan hashtag disalin.')
  else toast('info','Teks dipilih. Gunakan Salin pada perangkat Anda.')
 }
 return <section className="panel smart-caption">
  <div className="section-heading slim caption-heading"><div><h2><Sparkles size={17}/> Smart Caption</h2><p>Caption + hashtag · maksimal 150 karakter</p></div>
   {items&&<button type="button" className="secondary caption-regen" disabled={generating||loading||conflict.current} onClick={()=>void regenerate()}>{generating?<LoaderCircle size={15} className="spin"/>:<RefreshCw size={15}/>} Generate ulang</button>}
  </div>
  {loading&&!items&&<p className="caption-loading"><LoaderCircle size={15} className="spin"/> Membuat caption…</p>}
  {error&&<div className="caption-error" role="alert"><span>{error}</span><button type="button" className="text-btn" disabled={loading||generating} onClick={()=>void (items&&!conflict.current&&changed()?flush():reload())}>{items&&!conflict.current&&changed()?'Coba simpan lagi':'Muat ulang'}</button></div>}
  {items&&<><div className="caption-grid">
   {slots.map(i=><article className="caption-card" key={i}>
    <div className="caption-card-header"><span className="caption-pov">{items.suggestions[i].pov}</span><button type="button" className="icon-btn" aria-label={'Generate ulang caption '+(i+1)} title="Generate ulang caption ini" disabled={generating||loading||conflict.current} onClick={()=>void regenerate(i)}><RefreshCw size={16}/></button></div>
    <textarea ref={el=>{fields.current[i]=el}} aria-label={'Caption '+(i+1)+' dan hashtag'} value={drafts[i]} onChange={e=>edit(i,e.target.value)} onBlur={()=>void flush()} rows={5} disabled={generating||loading} spellCheck={false}/>
    <div className="caption-card-footer"><small className={chars(drafts[i])>=LIMIT?'caption-limit':''}>{chars(drafts[i])}/{LIMIT}</small><button type="button" className="secondary caption-copy" disabled={!drafts[i].trim()} onClick={()=>void copy(i)}><Copy size={15}/> Copy</button></div>
   </article>)}
  </div><small className="caption-status" role="status">{saving?'Menyimpan…':error?'Perubahan mungkin belum tersimpan.':changed()?'Belum tersimpan':'Tersimpan di project'}</small></>}
 </section>
}
