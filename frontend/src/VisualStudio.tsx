import {usePreviewQueue,type RegisterPosition,type Point} from './MobileDesign'
import {CompactSlider,CompactColor,ThemedSelect,Accordion} from './Controls'
import {useEffect,useRef,useState} from 'react'
import {useToast} from './Toast'
import {SmartThumbnail,loadFonts,type FontItem} from './SmartThumbnail'
import type {SavedCover} from './liveCoverTimeline'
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
export function VisualStudio({id,revision,visualRevision,sharing,disabled,active,videoPlaying,onCoverPicture,onSavedCover,onFullPreview,onVideoCoverPreview,onShowCover,onShowVideo,onRefresh,onApplied,onDraft,onPending,onPositionTarget,snapPosition,mobile}:{id:string;revision:number;visualRevision:number;sharing:boolean;disabled:boolean;active:boolean;videoPlaying:boolean;onCoverPicture:(picture:string)=>void;onSavedCover:(saved:SavedCover)=>void;onFullPreview:()=>void;onVideoCoverPreview:(url:string)=>void;onShowCover:(force?:boolean)=>void;onShowVideo:()=>void;onRefresh:()=>void;onApplied:(data:unknown,overlay:OverlayData)=>void;onDraft:(data:OverlayData)=>void;onPending:(pending:boolean)=>void;onPositionTarget:RegisterPosition;snapPosition?:()=>((start:Point,next:Point)=>Point);mobile:boolean}){
 const base='/projects/'+id+'/subtitle-studio',notify=useToast()
 const [kind,setKind]=useState<'cover'|'subtitle'>('subtitle')
 const [tab,setTab]=useState('Basic'),[catalog,setCatalog]=useState<Catalog|null>(null),[config,setConfig]=useState<Config|null>(null),[fonts,setFonts]=useState<FontItem[]>([])
 const [status,setStatus]=useState('Memuat…'),[error,setError]=useState(''),[pending,setPending]=useState(false),[coverPending,setCoverPending]=useState(false),[hover,setHover]=useState('')
 const [visible,setVisible]=useState(true)
 const galleryRef=useRef<HTMLDivElement>(null)
 const live=useRef(true), latest=useRef<Config|null>(null),savedRev=useRef(visualRevision),generation=useRef(0),running=useRef(false),timer=useRef<ReturnType<typeof setTimeout>|null>(null),draftTimer=useRef<ReturnType<typeof setTimeout>|null>(null),draftRequest=useRef<AbortController|null>(null)
 const callbacks=useRef({onApplied,onDraft,onPending,onShowVideo});callbacks.current={onApplied,onDraft,onPending,onShowVideo}
 const gesturePreview=usePreviewQueue<Config,OverlayData>(c=>req<OverlayData>(base+'/overlay','POST',{config:c}),data=>callbacks.current.onDraft(data),100)
 useEffect(()=>{
  if(!mobile||!active||kind!=='subtitle'||!config||disabled){onPositionTarget('video',[]);return}
  const original=config
  const changed=(p:Point)=>({...original,x:Math.round(p.x),y:Math.round(p.y)})
  onPositionTarget('video',[{label:'Subtitle',point:{x:config.x,y:config.y},min:{x:10,y:10},max:{x:90,y:90},ready:!pending,snap:snapPosition,
   preview:p=>gesturePreview.submit(changed(p)),commit:p=>{gesturePreview.reset();const next=changed(p);if(next.x!==original.x||next.y!==original.y)change(next);else gesturePreview.submit(original)},
   cancel:()=>{gesturePreview.reset();gesturePreview.submit(original)}}])
  return()=>onPositionTarget('video',[])
 },[mobile,active,kind,config,disabled,pending,onPositionTarget,snapPosition])
 function mark(v:boolean){setPending(v);callbacks.current.onPending(v)}
 useEffect(()=>{live.current=true;let alive=true
  Promise.all([req<Catalog>('/subtitle-studio/catalog'),req<State>(base),loadStudioFonts(),loadFonts()]).then(([cat,state,,f])=>{
   if(!alive)return;setCatalog(cat);setConfig(state.config);latest.current=state.config;savedRev.current=state.visual_revision;setFonts(f);setStatus(state.legacy?'Style lama aktif':'All changes saved')
  }).catch(e=>{if(alive)setError(String(e))})
  return()=>{alive=false;live.current=false;if(timer.current)clearTimeout(timer.current);if(draftTimer.current)clearTimeout(draftTimer.current);draftRequest.current?.abort()}
 },[id])
 useEffect(()=>{if(!pending)savedRev.current=visualRevision},[visualRevision,pending])
 useEffect(()=>{const el=galleryRef.current;if(!el)return;const ob=new IntersectionObserver(entries=>setVisible(entries[0].isIntersecting));ob.observe(el);return()=>ob.disconnect()},[catalog,kind])

 useEffect(()=>{if(!pending)return;const fn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=''};window.addEventListener('beforeunload',fn);return()=>window.removeEventListener('beforeunload',fn)},[pending])
 async function save(){
  if(running.current||!latest.current||!live.current)return
  gesturePreview.reset();running.current=true;const seq=generation.current,c=latest.current
  setStatus('Saving changes…')
  try{
   draftRequest.current?.abort();const next=await req<Saved>(base,'PUT',{config:c,visual_revision:savedRev.current})
   if(!live.current)return
   savedRev.current=next.visual_revision
   if(seq===generation.current){gesturePreview.reset();callbacks.current.onApplied(next,next.subtitle_overlay);setStatus('All changes saved');setError('');mark(false)}
   else {callbacks.current.onApplied(next,next.subtitle_overlay);setStatus('Saving changes…')}
  }catch(e){if(live.current){setError(String(e));setStatus('Save failed');mark(true)}}
  finally{running.current=false;if(live.current&&seq!==generation.current){if(timer.current)clearTimeout(timer.current);timer.current=setTimeout(()=>void save(),500)}}
 }
 function change(next:Config){
  if(!mobile)gesturePreview.reset();
  latest.current=next;setConfig(next);const seq=++generation.current;setError('');mark(true);setStatus('Saving changes…');callbacks.current.onShowVideo()
  if(timer.current)clearTimeout(timer.current);timer.current=setTimeout(()=>void save(),500)
  if(draftTimer.current)clearTimeout(draftTimer.current);draftRequest.current?.abort()
  if(mobile){gesturePreview.submit(next);return}
  draftTimer.current=setTimeout(()=>{const ac=new AbortController();draftRequest.current=ac;req<OverlayData>(base+'/overlay','POST',{config:next},ac.signal).then(data=>{if(live.current&&seq===generation.current&&!ac.signal.aborted)callbacks.current.onDraft(data)}).catch(()=>{})},110)
 }
 function set<K extends keyof Config>(key:K,value:Config[K]){
  const c=latest.current;if(!c)return
  if((key==='x'||key==='y')&&snapPosition){const start={x:c.x,y:c.y},next={...start,[key]:Number(value)};change({...c,...snapPosition()(start,next)})}
  else change({...c,[key]:value})
 }
 async function reload(){gesturePreview.reset();try{const d=await req<State>(base);savedRev.current=d.visual_revision;latest.current=d.config;setConfig(d.config);setError('');setStatus(d.legacy?'Style lama aktif':'All changes saved');mark(false);onRefresh()}catch(e){setError(String(e))}}
 async function upload(file:File){try{const form=new FormData();form.append('file',file);const r=await fetch('/api/fonts',{method:'POST',body:form});if(!r.ok)throw Error(await r.text());setFonts(await loadFonts());notify('success','Font berhasil ditambahkan.')}catch(e){notify('error',String(e))}}
 const range=(label:string,key:keyof Config,min:number,max:number,step:number,unit=' px')=><CompactSlider label={label} value={Number(config?.[key])} min={min} max={max} step={step} unit={unit} disabled={disabled} onChange={v=>set(key,v)}/>
 const color=(label:string,key:'primary'|'active'|'stroke_color'|'background'|'box_text'|'box_color',hideLabel=false)=><CompactColor label={label} hideLabel={hideLabel} value={String(config?.[key])} disabled={disabled} onChange={v=>set(key,v)}/>
 const select=(label:string,key:keyof Config,opts:[string|number,string][],numeric=false)=><ThemedSelect label={label} value={String(config?.[key])} options={opts.map(([v,t])=>[String(v),t])} disabled={disabled} onChange={v=>{if(key==='font'&&!['Montserrat','Poppins','Inter'].includes(v)&&latest.current)change({...latest.current,font:v,weight:'regular'});else set(key,numeric?+v:v)}}/>
 const preset=catalog?.templates.find(t=>t.id===config?.preset_id)
 return <section className={"panel visual-studio studio051"+(kind==='cover'?' studio-cover-active':'')}>
  <div className="section-heading slim"><div><h2>Design</h2><p>Thumbnail & subtitle</p></div></div>
  {<div className="segmented">{(['cover','subtitle'] as const).map(k=><button key={k} type="button" className={kind===k?'active':''} disabled={pending||coverPending} onClick={()=>{if(k!==kind){document.querySelectorAll<HTMLDetailsElement>('.studio051 details.compact-accordion[open]').forEach(el=>el.open=false);setKind(k)}if(k==='subtitle'){onVideoCoverPreview('');onShowVideo()}}}>{k==='cover'?'Cover':'Subtitle'}</button>)}</div>}
  {<div hidden={kind!=='cover'}><SmartThumbnail id={id} disabled={disabled||kind!=='cover'||!active||pending} onPending={v=>{setCoverPending(v);onPending(v||pending)}} onCoverPicture={onCoverPicture} onSavedCover={onSavedCover} onFullPreview={onFullPreview} onVideoCoverPreview={onVideoCoverPreview} onShowCover={onShowCover} onRefresh={onRefresh} fonts={fonts} onFonts={setFonts} mobile={mobile} onPositionTarget={onPositionTarget}/></div>}
  {kind==='subtitle'&&<div className="studio-body">
   <div className="studio-gallery" ref={galleryRef}>{catalog?.templates.map(t=><button type="button" key={t.id} disabled={disabled} aria-pressed={config?.preset_id===t.id} className={'template-card '+(config?.preset_id===t.id?'selected':'')} onMouseEnter={()=>setHover(t.id)} onMouseLeave={()=>setHover('')} onFocus={()=>setHover(t.id)} onBlur={()=>setHover('')} onClick={()=>change({...t.config})}><SubtitleSample ass={t.ass} y={t.config.y} active={active&&!videoPlaying&&visible&&(hover===t.id||(!hover&&config?.preset_id===t.id))}/><strong>{t.name}</strong></button>)}</div>
   {!config&&catalog&&<small>Style proyek lama tetap aktif. Pilih preset untuk beralih ke Subtitle Studio.</small>}
   {config&&<>
   <div className="subtitle-animation"><strong>Animation</strong><div className="studio-effects animation-options">{effects.map(([v,t])=><button type="button" className={'secondary '+(config.animation===v?'selected':'')} aria-pressed={config.animation===v} disabled={disabled} key={v} onClick={()=>set('animation',v)}>{t}</button>)}</div></div>
   <div className="segmented studio-tabs">{['Basic','Advanced'].map(t=><button type="button" key={t} className={tab===t?'active':''} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}</button>)}</div>
   <div key={tab} className="subtitle-inspector">
   {tab==='Basic'?<>
    <Accordion group={"subtitle-"+id+"-Basic"} title="Text Appearance">
     <div className="subtitle-color-grid">{color('Primary Text','primary')}{config.animation==='box'?<>{color('Active Text','box_text')}{color('Active Box','box_color')}</>:color('Active Text','active')}</div>
     {config.animation==='box'&&range('Active box radius','box_radius',0,40,1)}
     <div className="subtitle-size-row"><CompactSlider id="studio-font-size" label="Font Size" value={config.size} min={18} max={75} disabled={disabled} onChange={v=>set('size',v)}/><button type="button" className="secondary uppercase-action" aria-label="UPPERCASE" title="Uppercase" aria-pressed={config.uppercase} disabled={disabled} onClick={()=>set('uppercase',!config.uppercase)}>Aa</button></div>
     {!config.uppercase&&catalog?.case_fonts?.[config.font]?<small className="studio-case-info">Font aktif: {catalog.case_fonts[config.font]} Bold (mendukung huruf kecil)</small>:null}
    </Accordion>
    <Accordion group={"subtitle-"+id+"-Basic"} title="Position">
     <div className="segmented compact-segmented">{([['Top',15],['Center',50],['Bottom',82]] as const).map(([n,y])=><button type="button" key={n} className={config.y===y?'active':''} aria-pressed={config.y===y} disabled={disabled} onClick={()=>set('y',y)}>{n}</button>)}</div>
     {range('Position X','x',10,90,1,'%')}{range('Position Y','y',10,90,1,'%')}<small>Safe margins otomatis.</small>
    </Accordion>
   </>:<>
    <Accordion group={"subtitle-"+id+"-Advanced"} title="Typography">
     <div className="subtitle-font-row">{select('Font family','font',[...new Set([...(catalog?.fonts.filter(f=>!Object.values(catalog.case_fonts??{}).includes(f.requested)).map(f=>f.requested)??[]),...fonts.map(f=>f.family),config.font])].map(f=>[f,f]))}
     <label className="secondary smart-upload">Import TTF / OTF<input type="file" accept=".ttf,.otf" disabled={disabled} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void upload(f)}}/></label></div>
     {!config.uppercase&&catalog?.case_fonts?.[config.font]?<small className="studio-case-info">Font aktif: {catalog.case_fonts[config.font]} Bold (mendukung huruf kecil)</small>:null}
     {range('Letter Spacing','letter_spacing',-3,12,.5)}{range('Word Spacing','word_spacing',0,40,1)}{select('Words on screen','chunk',[[1,'1 word'],[2,'2 words'],[3,'3 words'],[4,'4 words'],[5,'5 words'],[0,'Full sentence']],true)}{select('Long lines','long_lines',[['auto','Auto'],['single','One line at a time'],['wrap','Wrap']])}
    </Accordion>
    <Accordion group={"subtitle-"+id+"-Advanced"} title="Text Effects">
     {range('Text Shadow','shadow',0,6,.5)}{range('Text Stroke','stroke',0,12,.25)}{color('Stroke Color','stroke_color')}
    </Accordion>
    <Accordion group={"subtitle-"+id+"-Advanced"} title="Text Background">
     <div className="segmented compact-segmented">{([['Tight',6,3,4],['Balanced',14,7,10],['Wide',26,12,20]] as const).map(([n,x,y,r])=><button type="button" className={config.padding_x===x&&config.padding_y===y&&config.radius===r?'active':''} aria-pressed={config.padding_x===x&&config.padding_y===y&&config.radius===r} disabled={disabled} key={n} onClick={()=>change({...config,padding_x:x,padding_y:y,radius:r,opacity:config.opacity||80})}>{n}</button>)}</div>
     {range('Opacity','opacity',0,100,5,'%')}{range('Padding X','padding_x',0,40,1)}{range('Padding Y','padding_y',0,30,1)}{range('Corner radius','radius',0,40,1)}{color('Background color','background')}
    </Accordion>
   </>}
   </div>
   </>}
   <div className="studio-footer"><small role="status">{status}</small>{preset&&<button type="button" className="secondary" disabled={disabled} onClick={()=>change({...preset.config})}>Reset to Preset</button>}</div>
   {error&&<div role="alert" className="studio-error">{error}{pending?<><button onClick={()=>void save()}>Retry</button><button onClick={()=>void reload()}>Reload saved style</button></>:<button onClick={()=>location.reload()}>Reload</button>}</div>}
  </div>}
 </section>
}
