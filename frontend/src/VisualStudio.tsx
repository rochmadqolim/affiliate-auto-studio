import {useEffect,useRef,useState} from 'react'
type Kind='cover'|'subtitle'
type Config=Record<string,string|number|boolean>
type Template={id:string;name:string;builtin:boolean;config:Config}
type Catalog={templates:Template[];default:string|null}
type VisualState={visual_revision:number;hook:string;manual_hook:string;script_hook:string;keywords:string;index:number;cover:Config;subtitle:Config|null;has_cover:boolean}
type Meta={time:number;position:string;font_size:number;faces:number;face_detection_available:boolean;index:number;count:number}
type Field={key:string;label:string;options?:string[];min?:number;max?:number}
const fonts=['Arial','Georgia','Times New Roman','Segoe UI','Verdana','Impact','Trebuchet MS']
const common:Field[]=[{key:'font',label:'Font',options:fonts},{key:'size',label:'Ukuran font',min:22,max:150},{key:'weight',label:'Weight',options:['normal','bold']},{key:'italic',label:'Italic'},{key:'primary',label:'Primary color'},{key:'align',label:'Alignment',options:['left','center','right']},{key:'stroke',label:'Stroke',min:0,max:12},{key:'shadow',label:'Shadow',min:0,max:12}]
const fields:Record<Kind,Field[]>={cover:[{key:"layout",label:"Layout",options:["legacy","editorial","dynamic","minimal","retro","premium","brutalist","collage"]},...common.map(f=>f.key==='size'?{...f,min:28,max:160}:f),{key:'accent',label:'Accent color'},{key:'highlight',label:'Highlight keyword',options:['auto','manual','off']},{key:'position',label:'Posisi',options:['auto','top','middle','bottom']},{key:'gradient',label:'Gradient background'},{key:'line_break',label:'Line break',options:['auto','manual']},{key:'adaptive',label:'Adaptive sizing'}],subtitle:[...common,{key:'secondary',label:'Secondary color'},{key:'active',label:'Active word color'},{key:'x',label:'Posisi X (%)',min:5,max:95},{key:'y',label:'Posisi Y (%)',min:5,max:95},{key:'width',label:'Max width (%)',min:30,max:90},{key:'max_words',label:'Max words per cue',min:1,max:16},{key:'max_lines',label:'Max lines',min:1,max:4},{key:'spacing',label:'Line spacing',min:0,max:30},{key:'background',label:'Background color'},{key:'opacity',label:'Background opacity (%)',min:0,max:100},{key:'animation',label:'Animation',options:['none','pop','bounce','fade','slide','scale']},{key:'mode',label:'Subtitle mode',options:['word','phrase']},{key:'effect',label:'Word treatment',options:['highlight','box','editorial','plain','single','impact','split','banner']}]}
async function request<T>(url:string,method='GET',body?:unknown):Promise<T>{
 const r=await fetch('/api'+url,{method,headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})})
 if(!r.ok){const data=await r.json().catch(()=>({detail:r.statusText}));throw new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
 return r.json()
}
function Controls({kind,config,onChange,disabled}:{kind:Kind;config:Config;onChange:(c:Config)=>void;disabled:boolean}){
 return <div className="visual-fields">{fields[kind].map(f=>{
  const value=config[f.key];const set=(v:string|number|boolean)=>onChange({...config,[f.key]:v})
  return <label className="field" key={f.key}>{f.label}
   {f.options?<select value={String(value)} disabled={disabled} onChange={e=>set(e.target.value)}>{f.options.map(o=><option key={o}>{o}</option>)}</select>:
    typeof value==='boolean'?<input className="switch" type="checkbox" checked={value} disabled={disabled} onChange={e=>set(e.target.checked)}/>:
    typeof value==='number'?<input type="number" min={f.min} max={f.max} value={value} disabled={disabled} onChange={e=>set(Math.min(f.max??100,Math.max(f.min??0,Number(e.target.value))))}/>:
    <input type="color" value={String(value)} disabled={disabled} onChange={e=>set(e.target.value)}/>}
  </label>
 })}</div>
}
export function VisualStudio({id,revision,disabled,onRefresh,currentTime,hasCues,onClip}:{id:string;revision:number;disabled:boolean;onRefresh:()=>void;currentTime:number;hasCues:boolean;onClip:(url:string,start:number,applied:boolean)=>void}){
 const base='/projects/'+id+'/visuals'
 const [kind,setKind]=useState<Kind>('cover')
 const [catalogs,setCatalogs]=useState<Record<Kind,Catalog>|null>(null)
 const [state,setState]=useState<VisualState|null>(null)
 const [cover,setCover]=useState<Config>({})
 const [subtitle,setSubtitle]=useState<Config>({})
 const [selected,setSelected]=useState<Record<Kind,string>>({cover:'',subtitle:''})
 const [hook,setHook]=useState('')
 const [keywords,setKeywords]=useState('')
 const [index,setIndex]=useState(0)
 const [meta,setMeta]=useState<Meta|null>(null)
 const [picture,setPicture]=useState('')
 const [clip,setClip]=useState('')
 const mounted=useRef(true)
 const [previewTime,setPreviewTime]=useState(0)
 const [live,setLive]=useState(false)
 const [error,setError]=useState('')
 const [message,setMessage]=useState('')
 const [working,setWorking]=useState(false)
 const [previewBusy,setPreviewBusy]=useState(false)
 const [changed,setChanged]=useState<Record<Kind,boolean>>({cover:false,subtitle:false})
 const generation=useRef(0)
 const clipRef=useRef('')
 const refreshClip=(value:string,start:number,applied:boolean)=>{if(clipRef.current)URL.revokeObjectURL(clipRef.current);clipRef.current=value;setClip(value);onClip(value,start,applied)}
 useEffect(()=>{mounted.current=true;let alive=true;Promise.all([request<VisualState>(base),request<Catalog>('/templates/cover'),request<Catalog>('/templates/subtitle')]).then(([v,c,s])=>{if(!alive)return;setState(v);setCatalogs({cover:c,subtitle:s});setCover(v.cover);setSubtitle(v.subtitle??s.templates[0].config);setHook(v.manual_hook);setKeywords(v.keywords);setIndex(v.index);setPicture(v.has_cover?'/api'+base+'/cover-preview?v='+Date.now():'');setChanged({cover:false,subtitle:false});setSelected({cover:c.templates.find(t=>JSON.stringify(t.config)===JSON.stringify(v.cover))?.id??'',subtitle:s.templates.find(t=>JSON.stringify(t.config)===JSON.stringify(v.subtitle))?.id??''})}).catch(e=>alive&&setError(String(e)));return()=>{alive=false;mounted.current=false;generation.current++;if(clipRef.current)URL.revokeObjectURL(clipRef.current);clipRef.current="";onClip("",0,false)}},[id,revision])
 const config=kind==='cover'?cover:subtitle
 const setConfig=(c:Config)=>{(kind==='cover'?setCover:setSubtitle)(c);setChanged(old=>({...old,[kind]:true}))}
 const run=async(fn:()=>Promise<void>)=>{setWorking(true);setError('');setMessage('');try{await fn()}catch(e){setError((e as Error).message)}finally{setWorking(false)}}
 const coverBody=(i=index)=>({config:cover,hook,keywords,index:i})
 const previewCover=(i=index)=>run(async()=>{const m=await request<Meta>(base+'/cover-preview','POST',coverBody(i));setMeta(m);setIndex(m.index);setPicture('/api'+base+'/cover-preview?v='+Date.now());if(i!==state?.index)setChanged(old=>({...old,cover:true}))})
 const previewSubtitle=async(c:Config|null,t:number,seq:number,applied=false,visual_revision?:number)=>{
  const r=await fetch('/api'+base+'/subtitle-preview',{method:'POST',headers:{'Content-Type':'application/json'},cache:"no-store",body:JSON.stringify({config:c,time:t,applied,visual_revision})})
  if(!r.ok){const data=await r.json().catch(()=>({detail:r.statusText}));throw new Error(String(data.detail))}
  const blob=await r.blob();if(seq===generation.current&&mounted.current)refreshClip(URL.createObjectURL(blob),Number(r.headers.get("X-Preview-Start")??t),applied)
 }
 // Actual libass preview, not CSS imitation. Debounce visual edits while enabled.
 useEffect(()=>{if(!live||kind!=='subtitle'||disabled||!hasCues||!Object.keys(subtitle).length)return
  const seq=++generation.current
  const timer=window.setTimeout(()=>{setPreviewBusy(true);setError('');setMessage('Membuat preview FFmpeg…');void previewSubtitle(subtitle,previewTime,seq).then(()=>{if(seq===generation.current)setMessage('Preview aktual siap.')}).catch(e=>{if(seq===generation.current){setError(String(e));setMessage('')}}).finally(()=>{if(seq===generation.current)setPreviewBusy(false)})},650)
  return()=>{window.clearTimeout(timer);generation.current++;setPreviewBusy(false)}
 },[live,kind,subtitle,previewTime,disabled,id,revision,hasCues])
 if(!catalogs||!state)return <section className="panel"><h2>Visual Studio</h2><small>{error||'Memuat template…'}</small></section>
 const catalog=catalogs[kind], chosen=catalog.templates.find(t=>t.id===selected[kind])
 const selectTemplate=(tid:string)=>{setSelected({...selected,[kind]:tid});const t=catalog.templates.find(t=>t.id===tid);if(t)setConfig({...t.config})}
 const mutate=(action:string)=>run(async()=>{
  let name:string|undefined
  if(action==='save'||action==='duplicate'){name=window.prompt('Nama template',action==='duplicate'?chosen?.name+' Copy':'')?.trim();if(!name)return}
  if(action==='delete'&&!window.confirm('Hapus template ini? Project yang sudah menerapkan template tetap aman.'))return
  const next=await request<Catalog>('/templates/'+kind,'POST',{action,id:selected[kind]||null,name,config:action==='save'?config:undefined})
  setCatalogs(old=>old?{...old,[kind]:next}:old)
  if(name){const added=next.templates.find(t=>t.name===name);if(added)setSelected(old=>({...old,[kind]:added.id}))}
  if(action==='delete')setSelected(old=>({...old,[kind]:''}))
  setMessage('Template tersimpan.')
 })
 const apply=()=>run(async()=>{
  if(kind==='cover'){
   await request(base+'/cover','PUT',coverBody())
   setChanged(old=>({...old,cover:false}));setState(old=>old?{...old,index,manual_hook:hook,cover,keywords}:old)
   onRefresh()
   try{const m=await request<Meta>(base+'/cover-preview','POST',coverBody());setMeta(m);setIndex(m.index);setPicture('/api'+base+'/cover-preview?v='+Date.now())}catch(e){setPicture('');throw new Error('Konfigurasi cover tersimpan, preview gagal: '+String(e))}
  }else{
   setLive(false);onClip("",0,false)
   const result=await request<{visual_revision:number}>(base+'/subtitle','PUT',{config:subtitle})
   if(!mounted.current)return
   setChanged(old=>({...old,subtitle:false}));setState(old=>old?{...old,subtitle,visual_revision:result.visual_revision}:old);onRefresh()
   if(hasCues){
    const seq=++generation.current;setMessage('Konfigurasi tersimpan. Regenerasi preview aktual…')
    try{await previewSubtitle(null,currentTime,seq,true,result.visual_revision)}catch(e){throw new Error('Konfigurasi tersimpan, preview gagal: '+String(e))}
   }
  }
  setMessage('Konfigurasi diterapkan. Approval subtitle tetap sama.')
 })
 const blocked=disabled||working||previewBusy
 return <section className="panel visual-studio">
  <div className="section-heading slim"><div><h2>Visual Studio</h2><p>Cover & subtitle template · offline</p></div></div>
  <div className="segmented">{(['cover','subtitle'] as const).map(k=><button key={k} type="button" className={kind===k?'active':''} onClick={()=>{setKind(k);setError('');setMessage('')}}>{k==='cover'?'Cover':'Subtitle'}</button>)}</div>
  {disabled&&<small>Simpan review / editing settings dan tunggu proses selesai terlebih dahulu.</small>}
  <label className="field">Template<select disabled={blocked} value={selected[kind]} onChange={e=>selectTemplate(e.target.value)}><option value="">Custom / konfigurasi project</option>{catalog.templates.map(t=><option key={t.id} value={t.id}>{t.name}{catalog.default===t.id?' · Default':''}</option>)}</select></label>
  <div className="template-gallery">{catalog.templates.map(t=><button type="button" key={t.id} className={'template-card '+(selected[kind]===t.id?'selected':'')} disabled={blocked} onClick={()=>selectTemplate(t.id)}>{t.builtin?<img loading="lazy" src={'/assets/gallery/'+kind+'-'+t.id+'.jpg'} alt={'Contoh '+t.name}/>:<span className="custom-sample" style={{color:String(t.config.primary),background:String(t.config.background??'#34333c'),fontFamily:String(t.config.font)}}>Contoh teks</span>}<strong>{t.name}</strong></button>)}</div>
  <small>Contoh preset dirender pada footage demonstrasi. Pilih lalu Apply untuk preview video kamu.</small>
  <div className="visual-actions">
   <button className="secondary" disabled={blocked} onClick={()=>void apply()}>Apply Template</button>
   <button className="secondary" disabled={blocked} onClick={()=>void mutate('save')}>Save as Template</button>
   <button className="secondary" disabled={blocked||!chosen} onClick={()=>void mutate('duplicate')}>Duplicate</button>
   <button className="secondary" disabled={blocked||!chosen||chosen.builtin} onClick={()=>void mutate('delete')}>Delete</button>
   <button className="secondary" disabled={blocked||!chosen} onClick={()=>void mutate('default')}>Set as Default</button>
   {kind==='subtitle'&&<button className="secondary" disabled={blocked} onClick={()=>void run(async()=>{setLive(false);onClip('',0,false);const reset=await request<{visual_revision:number}>(base+'/subtitle','PUT',{config:null});setSubtitle(catalog.templates[0].config);setSelected(old=>({...old,subtitle:''}));setChanged(old=>({...old,subtitle:false}));setLive(false);onRefresh();if(hasCues)await previewSubtitle(null,currentTime,++generation.current,true,reset.visual_revision);setMessage('Reset ke styling legacy.')})}>Reset (legacy)</button>}
  </div>
  {kind==='cover'&&<>
   <label className="field">Hook text<textarea disabled={blocked} rows={3} maxLength={400} placeholder={state.hook||'Isi hook manual'} value={hook} onChange={e=>{setHook(e.target.value);setChanged(old=>({...old,cover:true}))}}/><small>Kosong = hook naskah atau subtitle pertama.</small></label>
   <button className="secondary" disabled={blocked||!state.script_hook} onClick={()=>{setHook(state.script_hook);setChanged(old=>({...old,cover:true}))}}>Ambil Hook dari naskah</button>
   {cover.highlight==='manual'&&<label className="field">Keyword manual<input disabled={blocked} maxLength={250} value={keywords} onChange={e=>{setKeywords(e.target.value);setChanged(old=>({...old,cover:true}))}}/></label>}
  </>}
  <details><summary>Customize layout & styling</summary><Controls kind={kind} config={config} onChange={setConfig} disabled={blocked}/></details>
  {changed[kind]&&<small>Perubahan belum diterapkan ke hasil final. Klik Apply Template.</small>}
  {kind==='cover'?<>
   <div className="visual-actions"><button className="primary" disabled={blocked} onClick={()=>void previewCover()}>Preview Cover</button><button className="secondary" disabled={blocked} onClick={()=>void previewCover(index+1)}>Regenerate frame</button>{picture&&<a className="secondary" href={picture} download="cover.jpg">Download preview</a>}</div>
   {picture&&<img className="visual-preview" alt="Cover preview hasil generator" src={picture}/>}
   {meta&&<small>Frame {meta.index+1}/{meta.count} · {meta.time.toFixed(2)}s · {meta.position} · font {meta.font_size}px · {meta.face_detection_available?meta.faces+' wajah terdeteksi':'fallback komposisi (face detection tidak tersedia)'}</small>}
  </>:<>
   <div className="visual-actions"><button className="primary" disabled={blocked||!hasCues} onClick={()=>{setPreviewTime(currentTime);setLive(true);if(live&&Math.abs(previewTime-currentTime)<.001){const seq=++generation.current;void run(()=>previewSubtitle(subtitle,currentTime,seq))}}}>Preview dari posisi video</button><button className="secondary" disabled={!live} onClick={()=>setLive(false)}>Stop live preview</button></div>
   <small>Preview aktual libass 3 detik; otomatis diperbarui selama live preview aktif. Gunakan posisi video utama untuk memilih segmen.</small>
   {clip&&<small>Preview FFmpeg tersedia di panel Video preview.</small>}
  </>}
  {(working||previewBusy)&&<small>Memproses…</small>}{message&&<small>{message}</small>}{error&&<div className="notice danger">{error}</div>}
 </section>
}
