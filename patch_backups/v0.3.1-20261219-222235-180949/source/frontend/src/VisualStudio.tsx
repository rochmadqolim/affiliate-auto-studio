import {useEffect,useRef,useState} from 'react'
import {SmartThumbnail,loadFonts,type FontItem} from './SmartThumbnail'
import type {OverlayData} from './SubtitleOverlay'
type Kind='cover'|'subtitle'
type Config=Record<string,string|number|boolean>
type Template={id:string;name:string;builtin:boolean;config:Config}
type Catalog={templates:Template[];default:string|null}
type VisualState={visual_revision:number;hook:string;manual_hook:string;script_hook:string;keywords:string;index:number;cover:Config;subtitle:Config|null;has_cover:boolean}
type Field={key:string;label:string;options?:string[];min?:number;max?:number}
const fonts=['Arial','Georgia','Times New Roman','Segoe UI','Verdana','Impact','Trebuchet MS']
const common:Field[]=[{key:'font',label:'Font',options:fonts},{key:'size',label:'Ukuran font',min:22,max:150},{key:'weight',label:'Weight',options:['normal','bold']},{key:'italic',label:'Italic'},{key:'primary',label:'Primary color'},{key:'align',label:'Alignment',options:['left','center','right']},{key:'stroke',label:'Stroke',min:0,max:12},{key:'shadow',label:'Shadow',min:0,max:12}]
const fields:Record<Kind,Field[]>={cover:[],subtitle:[...common,{key:'secondary',label:'Secondary color'},{key:'active',label:'Active word color'},{key:'x',label:'Posisi X (%)',min:5,max:95},{key:'y',label:'Posisi Y (%)',min:5,max:95},{key:'width',label:'Max width (%)',min:30,max:90},{key:'max_words',label:'Max words per cue',min:1,max:16},{key:'max_lines',label:'Max lines',min:1,max:4},{key:'spacing',label:'Line spacing',min:0,max:30},{key:'background',label:'Background color'},{key:'opacity',label:'Background opacity (%)',min:0,max:100},{key:'animation',label:'Animation',options:['none','pop','bounce','fade','slide','scale']},{key:'mode',label:'Subtitle mode',options:['word','phrase']},{key:'effect',label:'Word treatment',options:['highlight','box','editorial','plain','single','impact','split','banner']}]}
async function request<T>(url:string,method='GET',body?:unknown):Promise<T>{
 const r=await fetch('/api'+url,{method,headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})})
 if(!r.ok){const data=await r.json().catch(()=>({detail:r.statusText}));throw new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
 return r.json()
}
function Controls({kind,config,onChange,disabled,customFonts}:{kind:Kind;config:Config;onChange:(c:Config)=>void;disabled:boolean;customFonts:FontItem[]}){
 return <div className="visual-fields">{fields[kind].map(f=>{
  const value=config[f.key];const set=(v:string|number|boolean)=>onChange({...config,[f.key]:v})
  return <label className="field" key={f.key}>{f.label}
   {f.options?<select value={String(value)} disabled={disabled} onChange={e=>set(e.target.value)}>{(f.key==="font"?[...f.options,...customFonts.map(f=>f.family)]:f.options).map(o=><option key={o}>{o}</option>)}</select>:
    typeof value==='boolean'?<input className="switch" type="checkbox" checked={value} disabled={disabled} onChange={e=>set(e.target.checked)}/>:
    typeof value==='number'?<input type="number" min={f.min} max={f.max} value={value} disabled={disabled} onChange={e=>set(Math.min(f.max??100,Math.max(f.min??0,Number(e.target.value))))}/>:
    <input type="color" value={String(value)} disabled={disabled} onChange={e=>set(e.target.value)}/>}
  </label>
 })}</div>
}
export function VisualStudio({id,revision,disabled,onRefresh,onApplied}:{id:string;revision:number;disabled:boolean;onRefresh:()=>void;onApplied:(data:unknown,overlay:OverlayData)=>void}){
 const base='/projects/'+id+'/visuals'
 const [kind,setKind]=useState<Kind>('cover')
 const [customFonts,setCustomFonts]=useState<FontItem[]>([])
 useEffect(()=>{void loadFonts().then(setCustomFonts).catch(()=>{})},[])
 const [catalog,setCatalog]=useState<Catalog|null>(null)
 const [subtitle,setSubtitle]=useState<Config>({})
 const [selected,setSelected]=useState('')
 const [error,setError]=useState('')
 const [message,setMessage]=useState('')
 const [working,setWorking]=useState(false)
 const [changed,setChanged]=useState(false)
 const mounted=useRef(true)
 useEffect(()=>{mounted.current=true;let alive=true
  Promise.all([request<VisualState>(base),request<Catalog>('/templates/subtitle')]).then(([v,s])=>{if(!alive)return;setCatalog(s);setSubtitle(v.subtitle??s.templates[0].config);setSelected(s.templates.find(t=>JSON.stringify(t.config)===JSON.stringify(v.subtitle))?.id??'');setChanged(false)}).catch(e=>alive&&setError(String(e)))
  return()=>{alive=false;mounted.current=false}
 },[id,revision])
 const run=async(fn:()=>Promise<void>)=>{setWorking(true);setError('');setMessage('');try{await fn()}catch(e){setError((e as Error).message)}finally{setWorking(false)}}
 const chosen=catalog?.templates.find(t=>t.id===selected)
 const setConfig=(c:Config)=>{setSubtitle(c);setChanged(true)}
 const selectTemplate=(tid:string)=>{setSelected(tid);const t=catalog?.templates.find(t=>t.id===tid);if(t)setConfig({...t.config})}
 const mutate=(action:string)=>run(async()=>{
  let name:string|undefined
  if(action==='save'||action==='duplicate'){name=window.prompt('Nama template',action==='duplicate'?chosen?.name+' Copy':'')?.trim();if(!name)return}
  if(action==='delete'&&!window.confirm('Hapus template ini? Project yang sudah menerapkan template tetap aman.'))return
  const next=await request<Catalog>('/templates/subtitle','POST',{action,id:selected||null,name,config:action==='save'?subtitle:undefined})
  setCatalog(next)
  if(name){const added=next.templates.find(t=>t.name===name);if(added)setSelected(added.id)}
  if(action==='delete')setSelected('')
  setMessage('Template tersimpan.')
 })
 const apply=()=>run(async()=>{
  const result=await request<{visual_revision:number;subtitle_overlay:OverlayData}>(base+'/subtitle','PUT',{config:subtitle})
  if(!mounted.current)return
  setChanged(false);onApplied(result,result.subtitle_overlay)
  setMessage('Konfigurasi diterapkan. Approval subtitle tetap sama.')
 })
 const blocked=disabled||working
 return <section className="panel visual-studio">
  <div className="section-heading slim"><div><h2>Style</h2><p>Thumbnail & subtitle</p></div></div>
  <div className="segmented">{(['cover','subtitle'] as const).map(k=><button key={k} type="button" className={kind===k?'active':''} disabled={working} onClick={()=>{setKind(k);setError('');setMessage('')}}>{k==='cover'?'Cover':'Subtitle'}</button>)}</div>
  {disabled&&<small>Simpan review / editing settings dan tunggu proses selesai terlebih dahulu.</small>}
  <div hidden={kind!=='cover'}><SmartThumbnail id={id} disabled={blocked||kind!=='cover'} onRefresh={onRefresh} fonts={customFonts} onFonts={setCustomFonts}/></div>
  {kind==='subtitle'&&(catalog?<>
   <label className="field">Template<select disabled={blocked} value={selected} onChange={e=>selectTemplate(e.target.value)}><option value="">Custom / konfigurasi project</option>{catalog.templates.map(t=><option key={t.id} value={t.id}>{t.name}{catalog.default===t.id?' · Default':''}</option>)}</select></label>
   <div className="template-gallery">{catalog.templates.map(t=><button type="button" key={t.id} className={'template-card '+(selected===t.id?'selected':'')} disabled={blocked} onClick={()=>selectTemplate(t.id)}>{t.builtin?<img loading="lazy" src={'/assets/gallery/subtitle-'+t.id+'.jpg'} alt={'Contoh '+t.name}/>:<span className="custom-sample" style={{color:String(t.config.primary),background:String(t.config.background??'#34333c'),fontFamily:String(t.config.font)}}>Contoh teks</span>}<strong>{t.name}</strong></button>)}</div>
   <small>Contoh preset dirender pada footage demonstrasi. Pilih lalu Apply untuk preview video kamu.</small>
   <div className="visual-actions">
    <button className="secondary" disabled={blocked} onClick={()=>void apply()}>Apply Template</button>
    <button className="secondary" disabled={blocked} onClick={()=>void mutate('save')}>Save as Template</button>
    <button className="secondary" disabled={blocked||!chosen} onClick={()=>void mutate('duplicate')}>Duplicate</button>
    <button className="secondary" disabled={blocked||!chosen||chosen.builtin} onClick={()=>void mutate('delete')}>Delete</button>
    <button className="secondary" disabled={blocked||!chosen} onClick={()=>void mutate('default')}>Set as Default</button>
    <button className="secondary" disabled={blocked} onClick={()=>void run(async()=>{const reset=await request<{visual_revision:number;subtitle_overlay:OverlayData}>(base+'/subtitle','PUT',{config:null});if(!mounted.current)return;setSubtitle(catalog.templates[0].config);setSelected('');setChanged(false);onApplied(reset,reset.subtitle_overlay);setMessage('Reset ke styling legacy.')})}>Reset (legacy)</button>
   </div>
   <details><summary>Customize layout & styling</summary><Controls kind="subtitle" config={subtitle} onChange={setConfig} disabled={blocked} customFonts={customFonts}/></details>
   {changed&&<small>Perubahan belum diterapkan ke hasil final. Klik Apply Template.</small>}
   <small>Apply Template langsung mengubah subtitle sepanjang video tanpa mengganti sumber video.</small>
  </>:<small>Memuat template subtitle…</small>)}
  {kind==='subtitle'&&<>{working&&<small>Memproses…</small>}{message&&<small>{message}</small>}{error&&<div className="notice danger">{error}</div>}</>}
 </section>
}
