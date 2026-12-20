import {useEffect,useRef,useState} from 'react'
import {useToast} from './Toast'
import {SmartThumbnail,loadFonts,type FontItem} from './SmartThumbnail'
import {SubtitleSample,loadStudioFonts,type OverlayData} from './SubtitleOverlay'
type Config={preset_id:string;font:string;size:number;primary:string;active:string;uppercase:boolean;box_text:string;box_color:string;box_radius:number;shadow:number;animation:string;stroke:number;stroke_color:string;background:string;opacity:number;padding_x:number;padding_y:number;radius:number;letter_spacing:number;word_spacing:number;weight:string;chunk:number;long_lines:string;x:number;y:number}
type Preset={id:string;name:string;config:Config;ass:string}
type Catalog={templates:Preset[];case_fonts:Record<string,string>;fonts:{requested:string;effective:string;file:string}[]}
type State={config:Config|null;visual_revision:number;legacy:boolean}
type Saved={visual_revision:number;subtitle_overlay:OverlayData}
async function req<T>(url:string,method='GET',body?:unknown,signal?:AbortSignal):Promise<T>{
 const r=await fetch('/api'+url,{method,signal,headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})})
 if(!r.ok){const data=await r.json().catch(()=>({detail:r.statusText}));throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
 return r.json()
}
const effects=[['pop','Scale Pop'],['bounce','Bounce'],['glow','Glow Pulse'],['box','Highlight Box'],['underline','Underline'],['color','Color Change']]
export function VisualStudio({id,revision,visualRevision,sharing,disabled,active,videoPlaying,onCoverPicture,onShowCover,onShowVideo,onRefresh,onApplied,onDraft,onPending}:{id:string;revision:number;visualRevision:number;sharing:boolean;disabled:boolean;active:boolean;videoPlaying:boolean;onCoverPicture:(picture:string)=>void;onShowCover:()=>void;onShowVideo:()=>void;onRefresh:()=>void;onApplied:(data:unknown,overlay:OverlayData)=>void;onDraft:(data:OverlayData)=>void;onPending:(pending:boolean)=>void}){
 const base='/projects/'+id+'/subtitle-studio',notify=useToast()
 const [kind,setKind]=useState<'cover'|'subtitle'>('subtitle')
 const [tab,setTab]=useState('Style'),[catalog,setCatalog]=useState<Catalog|null>(null),[config,setConfig]=useState<Config|null>(null),[fonts,setFonts]=useState<FontItem[]>([])
 const [status,setStatus]=useState('Memuat…'),[error,setError]=useState(''),[pending,setPending]=useState(false),[coverPending,setCoverPending]=useState(false),[hover,setHover]=useState('')
 const [effectAss,setEffectAss]=useState(''),[visible,setVisible]=useState(true)
 const galleryRef=useRef<HTMLDivElement>(null)
 const live=useRef(true), latest=useRef<Config|null>(null),savedRev=useRef(visualRevision),generation=useRef(0),running=useRef(false),timer=useRef<ReturnType<typeof setTimeout>|null>(null),draftTimer=useRef<ReturnType<typeof setTimeout>|null>(null),draftRequest=useRef<AbortController|null>(null)
 const callbacks=useRef({onApplied,onDraft,onPending,onShowVideo});callbacks.current={onApplied,onDraft,onPending,onShowVideo}
 function mark(v:boolean){setPending(v);callbacks.current.onPending(v)}
 useEffect(()=>{live.current=true;let alive=true
  Promise.all([req<Catalog>('/subtitle-studio/catalog'),req<State>(base),loadStudioFonts(),loadFonts()]).then(([cat,state,,f])=>{
   if(!alive)return;setCatalog(cat);setConfig(state.config);latest.current=state.config;savedRev.current=state.visual_revision;setFonts(f);setStatus(state.legacy?'Style lama aktif':'All changes saved')
  }).catch(e=>{if(alive)setError(String(e))})
  return()=>{alive=false;live.current=false;if(timer.current)clearTimeout(timer.current);if(draftTimer.current)clearTimeout(draftTimer.current);draftRequest.current?.abort()}
 },[id])
 useEffect(()=>{if(!pending)savedRev.current=visualRevision},[visualRevision,pending])
 useEffect(()=>{const el=galleryRef.current;if(!el)return;const ob=new IntersectionObserver(entries=>setVisible(entries[0].isIntersecting));ob.observe(el);return()=>ob.disconnect()},[catalog,kind])
 useEffect(()=>{if(!config||!active||kind!=='subtitle')return;const ac=new AbortController();const t=setTimeout(()=>{req<{ass:string}>('/subtitle-studio/sample','POST',{config},ac.signal).then(d=>setEffectAss(d.ass)).catch(()=>{})},120);return()=>{clearTimeout(t);ac.abort()}},[config,active,kind])
 useEffect(()=>{if(!pending)return;const fn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=''};window.addEventListener('beforeunload',fn);return()=>window.removeEventListener('beforeunload',fn)},[pending])
 async function save(){
  if(running.current||!latest.current||!live.current)return
  running.current=true;const seq=generation.current,c=latest.current
  setStatus('Saving changes…')
  try{
   draftRequest.current?.abort();const next=await req<Saved>(base,'PUT',{config:c,visual_revision:savedRev.current})
   if(!live.current)return
   savedRev.current=next.visual_revision
   if(seq===generation.current){callbacks.current.onApplied(next,next.subtitle_overlay);setStatus('All changes saved');setError('');mark(false)}
   else {callbacks.current.onApplied(next,next.subtitle_overlay);setStatus('Saving changes…')}
  }catch(e){if(live.current){setError(String(e));setStatus('Save failed');mark(true)}}
  finally{running.current=false;if(live.current&&seq!==generation.current){if(timer.current)clearTimeout(timer.current);timer.current=setTimeout(()=>void save(),500)}}
 }
 function change(next:Config){
  latest.current=next;setConfig(next);const seq=++generation.current;setError('');mark(true);setStatus('Saving changes…');callbacks.current.onShowVideo()
  if(timer.current)clearTimeout(timer.current);timer.current=setTimeout(()=>void save(),500)
  if(draftTimer.current)clearTimeout(draftTimer.current);draftRequest.current?.abort()
  draftTimer.current=setTimeout(()=>{const ac=new AbortController();draftRequest.current=ac;req<OverlayData>(base+'/overlay','POST',{config:next},ac.signal).then(data=>{if(live.current&&seq===generation.current&&!ac.signal.aborted)callbacks.current.onDraft(data)}).catch(()=>{})},110)
 }
 function set<K extends keyof Config>(key:K,value:Config[K]){if(latest.current)change({...latest.current,[key]:value})}
 async function reload(){try{const d=await req<State>(base);savedRev.current=d.visual_revision;latest.current=d.config;setConfig(d.config);setError('');setStatus(d.legacy?'Style lama aktif':'All changes saved');mark(false);onRefresh()}catch(e){setError(String(e))}}
 async function upload(file:File){try{const form=new FormData();form.append('file',file);const r=await fetch('/api/fonts',{method:'POST',body:form});if(!r.ok)throw Error(await r.text());setFonts(await loadFonts());notify('success','Font berhasil ditambahkan.')}catch(e){notify('error',String(e))}}
 const range=(label:string,key:keyof Config,min:number,max:number,step:number,unit=' px')=><label className="studio-field"><span>{label}<b>{String(config?.[key])}{unit}</b></span><input type="range" min={min} max={max} step={step} value={Number(config?.[key])} disabled={disabled} onChange={e=>set(key,+e.target.value)}/></label>
 const color=(label:string,key:'primary'|'active'|'stroke_color'|'background'|'box_text'|'box_color')=><label className="studio-field"><span>{label}<b>{config?.[key]}</b></span><input type="color" value={config?.[key]} disabled={disabled} onChange={e=>set(key,e.target.value)}/></label>
 const select=(label:string,key:keyof Config,opts:[string|number,string][],numeric=false)=><label className="field studio-field">{label}<select value={String(config?.[key])} disabled={disabled} onChange={e=>{if(key==='font'&&!['Montserrat','Poppins','Inter'].includes(e.target.value)&&latest.current)change({...latest.current,font:e.target.value,weight:'regular'});else set(key,numeric?+e.target.value:e.target.value)}}>{opts.map(([v,t])=><option key={v} value={v}>{t}</option>)}</select></label>
 const preset=catalog?.templates.find(t=>t.id===config?.preset_id)
 return <section className={"panel visual-studio studio051"+(kind==='cover'?' studio-cover-active':'')}>
  <div className="section-heading slim"><div><h2>Design</h2><p>{sharing?'Subtitle':'Thumbnail & subtitle'}</p></div></div>
  {!sharing&&<div className="segmented">{(['cover','subtitle'] as const).map(k=><button key={k} type="button" className={kind===k?'active':''} disabled={pending||coverPending} onClick={()=>{setKind(k);if(k==='subtitle')onShowVideo()}}>{k==='cover'?'Cover':'Subtitle'}</button>)}</div>}
  {!sharing&&<div hidden={kind!=='cover'}><SmartThumbnail id={id} disabled={disabled||kind!=='cover'||!active||pending} onPending={v=>{setCoverPending(v);onPending(v||pending)}} onCoverPicture={onCoverPicture} onShowCover={onShowCover} onRefresh={onRefresh} fonts={fonts} onFonts={setFonts}/></div>}
  {kind==='subtitle'&&<div className="studio-body">
   <div className="studio-gallery" ref={galleryRef}>{catalog?.templates.map(t=><button type="button" key={t.id} disabled={disabled} aria-pressed={config?.preset_id===t.id} className={'template-card '+(config?.preset_id===t.id?'selected':'')} onMouseEnter={()=>setHover(t.id)} onMouseLeave={()=>setHover('')} onFocus={()=>setHover(t.id)} onBlur={()=>setHover('')} onClick={()=>change({...t.config})}><SubtitleSample ass={t.ass} y={t.config.y} active={active&&!videoPlaying&&visible&&(hover===t.id||(!hover&&config?.preset_id===t.id))}/><strong>{t.name}</strong></button>)}</div>
   {!config&&catalog&&<small>Style proyek lama tetap aktif. Pilih preset untuk beralih ke Subtitle Studio.</small>}
   {config&&<>
   <div className="segmented studio-tabs">{['Style','Typography','Placement'].map(t=><button key={t} className={tab===t?'active':''} onClick={()=>setTab(t)}>{t}</button>)}</div>
   {tab==='Style'&&<>
    <div className="studio-effects">{effects.map(([v,t])=><button className={'secondary '+(config.animation===v?'selected':'')} disabled={disabled} key={v} onClick={()=>set('animation',v)}>{t}</button>)}</div>
    {effectAss&&<div className="studio-effect-demo"><SubtitleSample ass={effectAss} y={config.y} active={active&&!videoPlaying&&visible}/></div>}
    <div className="studio-cols">{color('Primary Text','primary')}{config.animation==='box'?<>{color('Active Text','box_text')}{color('Active Box','box_color')}{range('Active box radius','box_radius',0,40,1)}</>:color('Active Text','active')}</div>
    {range('Text Shadow','shadow',0,6,.5)}
    <details className="simple-options"><summary>Text Stroke</summary><div className="studio-cols">{range('Thickness','stroke',0,12,.25)}{color('Color','stroke_color')}</div></details>
    <details className="simple-options"><summary>Background Pill</summary>{range('Opacity','opacity',0,100,5,'%')}<div className="studio-effects">{([['Tight',6,3,4],['Balanced',14,7,10],['Wide',26,12,20]] as const).map(([n,x,y,r])=><button className="secondary" disabled={disabled} key={n} onClick={()=>change({...config,padding_x:x,padding_y:y,radius:r,opacity:config.opacity||80})}>{n}</button>)}</div><div className="studio-cols">{range('Padding X','padding_x',0,40,1)}{range('Padding Y','padding_y',0,30,1)}{range('Corner radius','radius',0,40,1)}{color('Color','background')}</div></details>
   </>}
   {tab==='Typography'&&<>
    {select('Font family','font',[...new Set([...(catalog?.fonts.filter(f=>!Object.values(catalog.case_fonts??{}).includes(f.requested)).map(f=>f.requested)??[]),...fonts.map(f=>f.family),config.font])].map(f=>[f,f]))}
    <label className="secondary smart-upload">Import TTF / OTF<input type="file" accept=".ttf,.otf" disabled={disabled} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void upload(f)}}/></label>
    <div className="studio-field studio-size"><div className="studio-size-header"><label htmlFor="studio-font-size">Font Size ({config.size}px)</label><button type="button" className="studio-uppercase" aria-pressed={config.uppercase} disabled={disabled} onClick={()=>set('uppercase',!config.uppercase)}>UPPERCASE</button></div><input id="studio-font-size" type="range" min={18} max={75} step={1} value={config.size} disabled={disabled} onChange={e=>set('size',+e.target.value)}/></div>
    {!config.uppercase&&catalog?.case_fonts?.[config.font]?<small className="studio-case-info">Font aktif: {catalog.case_fonts[config.font]} Bold (mendukung huruf kecil)</small>:null}
    {(config.uppercase||!catalog?.case_fonts?.[config.font])&&select('Font weight','weight',[['regular','Regular'],...(['Montserrat','Poppins','Inter'].includes(config.font)?[['bold','Bold'] as [string,string]]:[])])}
    <div className="studio-cols">{range('Letter Spacing','letter_spacing',-3,12,.5)}{range('Word Spacing','word_spacing',0,40,1)}{select('Words on screen','chunk',[[1,'1 word'],[2,'2 words'],[3,'3 words'],[4,'4 words'],[5,'5 words'],[0,'Full sentence']],true)}{select('Long lines','long_lines',[['auto','Auto'],['single','One line at a time'],['wrap','Wrap']])}</div>
   </>}
   {tab==='Placement'&&<><div className="studio-effects">{([['Top',15],['Center',50],['Bottom',82]] as const).map(([n,y])=><button key={n} className="secondary" disabled={disabled} onClick={()=>set('y',y)}>{n}</button>)}</div>{range('Position X','x',10,90,1,'%')}{range('Position Y','y',10,90,1,'%')}<small>Safe margins otomatis.</small></>}
   </>}
   <div className="studio-footer"><small role="status">{status}</small>{preset&&<button type="button" className="secondary" disabled={disabled} onClick={()=>change({...preset.config})}>Reset to Preset</button>}</div>
   {error&&<div role="alert" className="studio-error">{error}{pending?<><button onClick={()=>void save()}>Retry</button><button onClick={()=>void reload()}>Reload saved style</button></>:<button onClick={()=>location.reload()}>Reload</button>}</div>}
  </div>}
 </section>
}
