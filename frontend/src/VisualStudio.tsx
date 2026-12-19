import {useEffect,useRef,useState} from 'react'
import {SmartThumbnail,loadFonts,type FontItem} from './SmartThumbnail'
import type {OverlayData} from './SubtitleOverlay'
type Kind='cover'|'subtitle'
type Config=Record<string,string|number|boolean>
type Template={id:string;name:string;builtin:boolean;config:Config}
type Catalog={templates:Template[];default:string|null}
type VisualState={subtitle:Config|null}
const descriptions:Record<string,string>={'karaoke-highlight':'Sorot kata yang sedang diucapkan','active-word-box':'Kotak pada kata aktif','solid-banner':'Teks dalam banner solid'}
const presetIds=['karaoke-highlight','active-word-box','solid-banner']
async function request<T>(url:string,method='GET',body?:unknown):Promise<T>{
 const r=await fetch('/api'+url,{method,headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})})
 if(!r.ok){const data=await r.json().catch(()=>({detail:r.statusText}));throw new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
 return r.json()
}
function sameStyle(a:Config|null,b:Config|null,ignoreFont=false){
 if(!a||!b)return a===b
 const keys=new Set([...Object.keys(a),...Object.keys(b)])
 return [...keys].every(k=>(ignoreFont&&k==='font')||a[k]===b[k])
}
function uploadForm(file:File){const data=new FormData();data.append('file',file);return data}

export function VisualStudio({id,revision,disabled,active,onCoverPicture,onShowCover,onShowVideo,onRefresh,onApplied}:{id:string;revision:number;disabled:boolean;active:boolean;onCoverPicture:(picture:string)=>void;onShowCover:()=>void;onShowVideo:()=>void;onRefresh:()=>void;onApplied:(data:unknown,overlay:OverlayData)=>void}){
 const base='/projects/'+id+'/visuals'
 const [kind,setKind]=useState<Kind>('cover')
 const [customFonts,setCustomFonts]=useState<FontItem[]>([])
 useEffect(()=>{void loadFonts().then(setCustomFonts).catch(()=>{})},[])
 const [catalog,setCatalog]=useState<Catalog|null>(null)
 const [applied,setApplied]=useState<Config|null>(null)
 const [selected,setSelected]=useState('')
 const [fontChoice,setFontChoice]=useState('')
 const [error,setError]=useState('')
 const [message,setMessage]=useState('')
 const [working,setWorking]=useState(false)
 const mounted=useRef(true)
 useEffect(()=>{mounted.current=true;let alive=true
  Promise.all([request<VisualState>(base),request<Catalog>('/templates/subtitle')]).then(([v,s])=>{
   if(!alive)return
   const templates=presetIds.flatMap(i=>s.templates.filter(t=>t.id===i&&t.builtin))
   setCatalog({...s,templates});setApplied(v.subtitle)
   const active=templates.find(t=>sameStyle(t.config,v.subtitle))??templates.find(t=>sameStyle(t.config,v.subtitle,true))
   setSelected(active?.id??'');setFontChoice(active&&v.subtitle&&v.subtitle.font!==active.config.font?String(v.subtitle.font):'')
  }).catch(e=>alive&&setError(String(e)))
  return()=>{alive=false;mounted.current=false}
 },[id,revision])
 const run=async(fn:()=>Promise<void>)=>{setWorking(true);setError('');setMessage('');try{await fn()}catch(e){if(mounted.current)setError((e as Error).message)}finally{if(mounted.current)setWorking(false)}}
 const chosen=catalog?.templates.find(t=>t.id===selected)
 const draft:Config|null=chosen?{...chosen.config,...(fontChoice?{font:fontChoice}:{})}:null
 const changed=draft&&!sameStyle(draft,applied)
 const appliedTemplate=catalog?.templates.find(t=>sameStyle(t.config,applied,true))
 const blocked=disabled||working
 const selectTemplate=(t:Template)=>{setSelected(t.id);setFontChoice('');setMessage('');setError('')}
 const apply=()=>{if(!draft)return;void run(async()=>{
  const result=await request<{visual_revision:number;subtitle_overlay:OverlayData}>(base+'/subtitle','PUT',{config:draft})
  if(!mounted.current)return
  setApplied(draft);onApplied(result,result.subtitle_overlay)
  setMessage('Konfigurasi diterapkan. Approval subtitle tetap sama.')
 })}
 const uploadFont=(file:File)=>void run(async()=>{
  const r=await fetch('/api/fonts',{method:'POST',body:uploadForm(file)})
  if(!r.ok){const data=await r.json().catch(()=>({detail:r.statusText}));throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
  const items=await loadFonts()
  if(!mounted.current)return
  setCustomFonts(items);setMessage('Font berhasil ditambahkan.')
 })
 return <section className="panel visual-studio">
  <div className="section-heading slim"><div><h2>Design</h2><p>Thumbnail & subtitle</p></div></div>
  <div className="segmented">{(['cover','subtitle'] as const).map(k=><button key={k} type="button" className={kind===k?'active':''} disabled={working} onClick={()=>{setKind(k);if(k==='subtitle')onShowVideo();setError('');setMessage('')}}>{k==='cover'?'Cover':'Subtitle'}</button>)}</div>
  {disabled&&<small>Simpan review / editing settings dan tunggu proses selesai terlebih dahulu.</small>}
  <div hidden={kind!=='cover'}><SmartThumbnail id={id} disabled={blocked||kind!=='cover'||!active} onCoverPicture={onCoverPicture} onShowCover={onShowCover} onRefresh={onRefresh} fonts={customFonts} onFonts={setCustomFonts}/></div>
  {kind==='subtitle'&&(catalog?<div className="simple-subtitle">
   <h3>Pilih template subtitle</h3>
   <div className="simple-subtitle-grid">
    {catalog.templates.map(t=><button type="button" key={t.id} className={'template-card subtitle-choice '+(selected===t.id?'selected':'')} aria-pressed={selected===t.id} disabled={blocked} onClick={()=>selectTemplate(t)}>
     <img loading="lazy" src={'/assets/gallery/subtitle-'+t.id+'.jpg'} alt={'Contoh '+t.name}/>
     <strong>{t.name}</strong><small>{descriptions[t.id]}</small>
    </button>)}
   </div>
   <div className="simple-subtitle-actions">
    <div className="simple-subtitle-status">
     <strong>{appliedTemplate?appliedTemplate.name+' · Aktif':'Style proyek sebelumnya tetap aktif'}</strong>
     <small>{changed?'Pilihan baru belum diterapkan.':!selected?'Pilih salah satu template jika ingin mengganti.':'Preview mengikuti style yang diterapkan.'}</small>
    </div>
    <button className="primary" disabled={blocked||!draft} onClick={apply}>Apply Template</button>
   </div>
   <details className="simple-options">
    <summary>Font kustom (opsional)</summary>
    <label className="field">Font subtitle<select aria-label="Font subtitle" disabled={blocked||!chosen} value={fontChoice} onChange={e=>{setFontChoice(e.target.value);setMessage('')}}>
     <option value="">Font bawaan template</option>
     {fontChoice&&!customFonts.some(f=>f.family===fontChoice)&&<option value={fontChoice}>{fontChoice}</option>}
     {customFonts.map(f=><option key={f.family}>{f.family}</option>)}
    </select></label>
    <label className="secondary smart-upload">Import TTF / OTF<input type="file" accept=".ttf,.otf" disabled={blocked} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)uploadFont(f)}}/></label>
   </details>
   <small>Apply Template mengubah subtitle pada video penuh tanpa mengulang transkripsi atau render.</small>
  </div>:<small>{error||'Memuat template subtitle…'}</small>)}
  {kind==='subtitle'&&<>{working&&<small role="status">Memproses…</small>}{message&&<small role="status">{message}</small>}{error&&<div className="notice danger" role="alert">{error}</div>}</>}
 </section>
}
