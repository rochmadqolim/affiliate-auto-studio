import {useEffect,useRef,useState} from 'react'
import {useToast} from './Toast'

export type FontItem={family:string;file:string}
export async function loadFonts():Promise<FontItem[]>{
 const r=await fetch('/api/fonts');if(!r.ok)return []
 const items:FontItem[]=await r.json()
 await Promise.all(items.map(async f=>{try{const face=new FontFace(f.family,'url(/api/fonts/'+encodeURIComponent(f.file)+')');await face.load();document.fonts.add(face)}catch{}}))
 return items
}
type Layer={kind:'text'|'rect'|'subject'|'gradient'|'photo';text:string;visible:boolean;[key:string]:unknown}
type Source={source:'auto'|'manual'|'upload';time:number|null;upload:string}
type Design={name:string;source:Source['source'];time:number;upload:string;mask:string;layers:Layer[]}
type State={hook:string;hooks:string[];presets:Design[];design:Design|null;duration:number}
type Candidate={design:Design;image:string;error?:string}
type Options=Source&{options:Candidate[];recommended:string}
const autoSource:Source={source:'auto',time:null,upload:''}

async function req<T>(url:string,method='GET',body?:unknown):Promise<T>{
 const res=await fetch('/api'+url,{method,...(body instanceof FormData?{body}:{headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})})})
 if(!res.ok){const data=await res.json().catch(()=>({detail:res.statusText}));throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
 return res.json()
}
function form(file:File){const f=new FormData();f.append('file',file);return f}
function textOf(design:Design){return design.layers.filter(l=>l.kind==='text'&&l.visible!==false).map(l=>l.text).filter(Boolean).join(' ')}
function sourceOf(d:Design):Source{return {source:d.source,time:d.time,upload:d.upload}}

export function SmartThumbnail({id,disabled,onRefresh,fonts,onFonts,onCoverPicture,onShowCover}:{id:string;disabled:boolean;onRefresh:()=>void;fonts:FontItem[];onFonts:(f:FontItem[])=>void;onCoverPicture:(picture:string)=>void;onShowCover:()=>void}){
 const base='/projects/'+id+'/smart'
 const notify=useToast()
 const [state,S]=useState<State|null>(null),[hook,H]=useState(''),[source,U]=useState<Source>(autoSource)
 const [candidates,C]=useState<Candidate[]>([]),[recommended,R]=useState(''),[draft,D]=useState<Design|null>(null)
 const [picture,I]=useState(''),[selected,Q]=useState(''),[fontChoice,FC]=useState(''),[saved,A]=useState<Design|null>(null)
 const [dirty,T]=useState(false),[working,B]=useState(false),[error,E]=useState('')
 const started=useRef(false),alive=useRef(true)
 useEffect(()=>{onCoverPicture(picture)},[picture,onCoverPicture])

 const choose=(item:Candidate)=>{if(!item.image)return;D(item.design);I(item.image);Q(item.design.name);T(false)}
 const generate=async(value:string,from:Source,customFont:string,keepSaved=false,nextFrame=false)=>{
  const result=await req<Options>(base+'/options','POST',{...from,hook:value,font:customFont,next_frame:nextFrame})
  if(!alive.current)return
  C(result.options);R(result.recommended);U({source:result.source,time:result.time,upload:result.upload})
  if(!keepSaved){
   const preferred=result.options.find(c=>c.image&&c.design.name===selected)||result.options.find(c=>c.image&&c.design.name===result.recommended)||result.options.find(c=>c.image)
   if(preferred)choose(preferred)
   else {D(null);I('');Q('');T(false);throw Error('Tidak ada desain yang berhasil dirender. Pendekkan hook atau coba frame lain.')}
  }else T(false)
 }
 const run=async(fn:()=>Promise<void>)=>{B(true);E('');try{await fn()}catch(e){if(alive.current)notify('error',e instanceof Error?e.message:String(e))}finally{if(alive.current)B(false)}}

 useEffect(()=>{
  let live=true;alive.current=true;started.current=false
  req<State>(base).then(s=>{
   if(!live)return
   const h=(s.design&&textOf(s.design))||s.hooks[0]||s.hook
   H(h);D(s.design);A(s.design);U(s.design?sourceOf(s.design):autoSource);S(s)
  }).catch(e=>{if(live){E(String(e));notify('error',String(e))}})
  return()=>{live=false;alive.current=false}
 },[id])
 // An idle, prepared project gets one automatic frame selection and five
 // finished options. Loading a saved design never replaces it or applies settings.
 useEffect(()=>{
  if(!state||disabled||started.current)return
  started.current=true
  void run(async()=>{
   if(state.design){
    try{const p=await req<{image:string}>(base+'/preview','POST',state.design);if(alive.current)I(p.image)}
    catch(e){if(alive.current)notify('warning','Preview desain tersimpan: '+String(e))}
   }
   if(hook.trim())await generate(hook,source,fontChoice,!!state.design)
  })
 },[state,disabled])

 if(!state)return <p role="status">{error||'Memuat thumbnail…'}</p>
 const blocked=disabled||working
 const canExport=!!draft&&!dirty&&!blocked
 const unapplied=!!draft&&JSON.stringify(draft)!==JSON.stringify(saved)
 const refresh=()=>void run(async()=>{await generate(hook,source,fontChoice);if(alive.current)notify('success','Preview desain diperbarui.')})
 const changeText=(v:string)=>{H(v);T(true)}
 const download=()=>void run(async()=>{
  if(!draft)return
  const res=await fetch('/api'+base+'/download',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(draft)})
  if(!res.ok){const data=await res.json().catch(()=>({detail:res.statusText}));throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
  const blob=await res.blob();if(!alive.current)return
  const url=URL.createObjectURL(blob),link=document.createElement('a')
  const header=res.headers.get('Content-Disposition')??''
  const encoded=header.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
  const plain=header.match(/filename="([^"]+)"/i)?.[1]
  link.href=url;link.download=encoded?decodeURIComponent(encoded):plain??'thumbnail.jpg'
  document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)
  const reader=new FileReader();reader.onload=()=>{if(alive.current&&typeof reader.result==='string')I(reader.result)};reader.readAsDataURL(blob)
  notify('success','File thumbnail siap diunduh (1080 × 1920 JPG).')
 })
 const apply=()=>void run(async()=>{
  if(!draft)return
  const p=await req<{image:string}>(base,'PUT',draft)
  if(!alive.current)return
  I(p.image);A(draft);notify('success','Thumbnail diterapkan ke final render.');onRefresh()
 })
 return <div className="smart-designer simplified-thumbnail">
  <label className="field">Hook thumbnail<textarea aria-label="Hook thumbnail" rows={2} maxLength={400} disabled={blocked} value={hook} onChange={e=>changeText(e.target.value)} placeholder="Isi teks thumbnail"/></label>
  <div className="simple-hook-actions">
   {state.hook&&state.hook!==hook&&<button className="text-btn" disabled={blocked} onClick={()=>changeText(state.hook)}>Gunakan hook asli</button>}
   {(dirty||!candidates.length)&&<button className="secondary" disabled={blocked||!hook.trim()} onClick={refresh}>Perbarui desain</button>}
  </div>
  <div className="simple-preview">

    <div className="simple-preview-info">
     <h3>{draft?.name||'Preview'}</h3>
     <small>1080 × 1920 · JPG</small>
     {draft&&<small>{draft.source==='upload'?'Gambar upload':`Frame ${draft.time.toFixed(2)}s`}</small>}
     {draft&&saved&&JSON.stringify(saved)===JSON.stringify(draft)&&selected===''&&<small>Desain tersimpan tetap tersedia. Pilih template baru untuk menggantinya.</small>}
     {dirty?<small>Hook berubah. Perbarui desain sebelum export.</small>:unapplied?<small>Draft belum diterapkan ke final render.</small>:draft?<small>Desain tersimpan.</small>:null}
     <button className="secondary" disabled={!picture} onClick={onShowCover}>Preview Thumbnail</button>
     <button className="primary" disabled={!canExport||!unapplied} onClick={apply}>Apply Thumbnail</button>
     <button className="secondary" disabled={!canExport} onClick={download}>Download Thumbnail</button>
    </div>
  </div>
  <h3>Pilih template</h3>
  <div className="simple-template-grid">
   {state.presets.map(p=>{
    const item=candidates.find(c=>c.design.name===p.name)
    return <button type="button" className={'simple-template-card'+(selected===p.name?' selected':'')} key={p.name}
     aria-pressed={selected===p.name} disabled={blocked||dirty||!item?.image} onClick={()=>{if(item){choose(item);onShowCover()}}} title={item?.error}>
      <div className="simple-template-image">{item?.image?<img src={item.image} alt={p.name}/>:<span>{item?.error?'Preview gagal':working?'Memproses…':'Belum tersedia'}</span>}</div>
      <strong>{p.name}</strong>{recommended===p.name&&<small>Rekomendasi</small>}
    </button>
   })}
  </div>
  <details className="simple-options">
   <summary>Opsi tambahan</summary>
   <div className="visual-actions">
    <button className="secondary" disabled={blocked||!hook.trim()} onClick={()=>void run(async()=>{await generate(hook,autoSource,fontChoice);if(alive.current)notify('success','Best frame dipilih.')})}>Auto Best Frame</button>
    <button className="secondary" disabled={blocked||!hook.trim()} onClick={()=>void run(async()=>{await generate(hook,{source:'auto',time:source.time,upload:''},fontChoice,false,true);if(alive.current)notify('success','Frame thumbnail diperbarui.')})}>Ganti frame</button>
    <label className="secondary smart-upload">Upload gambar<input type="file" accept="image/*" disabled={blocked||!hook.trim()} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void run(async()=>{const r=await req<{upload:string}>(base+'/upload','POST',form(f));await generate(hook,{source:'upload',time:0,upload:r.upload},fontChoice);if(alive.current)notify('success','Gambar thumbnail diunggah.')})}}/></label>
   </div>
   <label className="field">Font kustom (opsional)<select disabled={blocked} value={fontChoice} onChange={e=>{FC(e.target.value);T(true)}}><option value="">Font bawaan template</option>{fonts.map(f=><option key={f.family}>{f.family}</option>)}</select></label>
   <label className="secondary smart-upload">Import TTF / OTF<input type="file" accept=".ttf,.otf" disabled={blocked} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void run(async()=>{await req('/fonts','POST',form(f));if(alive.current){onFonts(await loadFonts());notify('success','Font berhasil ditambahkan.')}})}}/></label>
  </details>
  {working&&<p role="status">Memproses thumbnail…</p>}
 </div>
}
