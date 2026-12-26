import {usePreviewQueue,type RegisterPosition,type Point} from './MobileDesign'
import {CompactSlider as Range,CompactColor as Color,ThemedSelect as Select,ToggleSwitch as Toggle,Accordion} from './Controls'
import {useEffect,useRef,useState} from 'react'
import {useToast} from './Toast'
import {DEFAULT_VIDEO_COVER,type VideoCover,type SavedCover} from './liveCoverTimeline'
export type FontItem={family:string;file:string}
const loadedFonts=new Set<string>()
export async function loadFonts():Promise<FontItem[]>{
 const r=await fetch('/api/fonts');if(!r.ok)return []
 const items:FontItem[]=await r.json()
 await Promise.all(items.map(async f=>{try{if(loadedFonts.has(f.file))return;const face=new FontFace(f.family,'url(/api/fonts/'+encodeURIComponent(f.file)+')');await face.load();document.fonts.add(face);loadedFonts.add(f.file)}catch{}}))
 return items
}
type Source={source:'auto'|'manual'|'upload';time:number;upload:string}
type Block={role:string;text:string;visible:boolean;font:string;weight:'regular'|'bold';italic:boolean;uppercase:boolean;size:number;color:string;keyword:string;keyword_color:string;keyword_box:boolean;keyword_box_color:string;keyword_text_color:string;letter_spacing:number;word_spacing:number;line_spacing:number;align:'left'|'center'|'right';offset_x:number;offset_y:number;stroke:number;stroke_color:string;outer_stroke:number;outer_color:string;shadow:number;shadow_color:string;background:'none'|'box'|'marker'|'underline';background_color:string;opacity:number;padding_x:number;padding_y:number;radius:number;marker_height:number}
type Modern=Source&{name:string;hook:string;blocks:Block[];auto_fit:boolean;auto_position:boolean;x:number;y:number;scale:number;block_spacing:number;composition:'original'|'cards'|'contextual'|'split';background:'original'|'gradient'|'blur'|'solid'|'custom'|'cutout';background_color:string;intensity:number;assets:string[];background_asset:string;logo:string;logo_size:number;logo_x:number;logo_y:number;card_scale:number;card_y:number}
type LegacyLayer={kind:string;text:string;visible:boolean;font:string;size:number;bold:boolean;italic:boolean;color:string;[key:string]:unknown}
type Legacy=Source&{name:string;layers:LegacyLayer[];mask:string}
type Design=Modern|Legacy
type Candidate={design:Design;image:string;error?:string}
type Face={family:string;installed:boolean;optional:boolean;italic:boolean;bold:boolean}
type State={video_cover?:VideoCover;design:Modern|null;legacy:Legacy|null;revision:number;hook:string;hooks:string[];presets:string[];templates:Legacy[];duration:number;model_ready:boolean;fonts:Face[]}
type Options=Source&{options:Candidate[];recommended:string;y:number}
type Frame={time:number;image:string}
type Props={onSavedCover:(saved:SavedCover)=>void;onFullPreview:()=>void;onVideoCoverPreview:(url:string)=>void;id:string;disabled:boolean;onRefresh:()=>void;fonts:FontItem[];onFonts:(f:FontItem[])=>void;onCoverPicture:(picture:string)=>void;onShowCover:(force?:boolean)=>void;onPending:(v:boolean)=>void;mobile:boolean;onPositionTarget:RegisterPosition}
const isModern=(d:Design):d is Modern=>'blocks' in d
const textOf=(d:Design)=>isModern(d)?d.blocks.filter(b=>b.visible).map(b=>b.text).join(' ').trim():d.layers.filter(b=>b.kind==='text'&&b.visible).map(b=>b.text).join(' ').trim()
const sourceOf=(d:Design)=>({source:d.source,time:d.time,upload:d.upload})
async function req<T>(url:string,method='GET',body?:unknown):Promise<T>{
 const r=await fetch('/api'+url,{method,...(body instanceof FormData?{body}:{headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})})})
 if(!r.ok){const data=await r.json().catch(()=>({detail:r.statusText}));throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
 return r.json()
}
function form(f:File){const data=new FormData();data.append('file',f);return data}
const bodyOf=(d:Design,revision:number)=>({revision,design:isModern(d)?d:null,legacy:isModern(d)?null:d})
function Upload({label,onFile,disabled,accept='image/*'}:{label:string;onFile:(f:File)=>void;disabled:boolean;accept?:string}){return <label className={'secondary smart-upload cover-upload '+(disabled?'disabled':'')}>{label}<input type="file" aria-label={label} accept={accept} disabled={disabled} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)onFile(f)}}/></label>}

export function SmartThumbnail(props:Props){
 const {id,disabled}=props,notify=useToast(),base='/projects/'+id+'/smart',studio=base+'/studio'
 const [state,S]=useState<State|null>(null),[draft,D]=useState<Design|null>(null),[hook,H]=useState(''),[choices,C]=useState<Candidate[]>([]),[oldChoices,O]=useState<Candidate[]>([]),[collection,Coll]=useState<'modern'|'legacy'>('modern'),[tab,Tab]=useState('Typography'),[block,B]=useState(0),[frames,F]=useState<Frame[]>([]),[frameTime,FT]=useState(0),[fontSearch,FS]=useState(''),[status,Status]=useState('Memuat thumbnail…'),[error,E]=useState(''),[busy,Busy]=useState(false),[pending,Pending]=useState(false),[picture,Pic]=useState(''),[recommended,R]=useState(''),[fontItems,FI]=useState<Face[]>([])
 const [videoCover,VC]=useState<VideoCover>(DEFAULT_VIDEO_COVER),videoCoverRef=useRef<VideoCover>(DEFAULT_VIDEO_COVER)
 const live=useRef(true),started=useRef(false),current=useRef<Design|null>(null),revision=useRef(0),seq=useRef(0),running=useRef(false),timer=useRef<ReturnType<typeof setTimeout>|null>(null),active=useRef(!disabled),callbacks=useRef(props),saved=useRef<Design|null>(null),lastChangeAt=useRef(0),pendingRef=useRef(false),lockedRef=useRef(false)
 active.current=!disabled;callbacks.current=props
 const draftPreview=usePreviewQueue<Design,{image:string}>(d=>req(studio+'/preview','POST',bodyOf(d,revision.current)),r=>{if(active.current)show(r.image)},160)
 useEffect(()=>{
  if(!props.mobile||disabled||!draft||busy){props.onPositionTarget('cover',[]);return}
  const original=draft
  const target=(label:string,point:Point,min:Point,max:Point,make:(p:Point)=>Design)=>({label,point,min,max,ready:!pending,
   preview:(p:Point)=>draftPreview.submit(make(p)),commit:(p:Point)=>{draftPreview.reset();const next=make(p);if(JSON.stringify(next)!==JSON.stringify(original))change(next);else draftPreview.submit(original)},cancel:()=>{draftPreview.reset();draftPreview.submit(original)}})
  if(!isModern(original)){
   const layers=original.layers.map((l,i)=>({l,i})).filter(({l})=>l.kind==='text'&&l.visible&&Number.isFinite(Number(l.x))&&Number.isFinite(Number(l.y)))
   if(!layers.length){props.onPositionTarget('cover',[]);return}
   const targets=layers.map(({l,i})=>target('Text '+(i+1),{x:Number(l.x)/10.8,y:Number(l.y)/19.2},{x:0,y:0},{x:1079/10.8,y:1919/19.2},p=>({...original,layers:original.layers.map((row,j)=>i===j?{...row,x:Math.max(0,Math.min(1079,Math.round(p.x*10.8))),y:Math.max(0,Math.min(1919,Math.round(p.y*19.2)))}:row)})))
   const min={x:50-Math.min(...layers.map(({l})=>Number(l.x)))/10.8,y:50-Math.min(...layers.map(({l})=>Number(l.y)))/19.2},max={x:50+(1079-Math.max(...layers.map(({l})=>Number(l.x))))/10.8,y:50+(1919-Math.max(...layers.map(({l})=>Number(l.y))))/19.2}
   targets.unshift(target('Layout',{x:50,y:50},min,max,p=>({...original,layers:original.layers.map(row=>row.kind==='text'&&row.visible?{...row,x:Math.max(0,Math.min(1079,Math.round(Number(row.x)+(p.x-50)*10.8))),y:Math.max(0,Math.min(1919,Math.round(Number(row.y)+(p.y-50)*19.2)))}:row)})))
   props.onPositionTarget('cover',targets);return()=>props.onPositionTarget('cover',[])
  }
  const b=original.blocks[block]
  const targets=[target('Layout',{x:original.x,y:original.y},{x:5,y:5},{x:95,y:95},p=>({...original,x:Math.round(p.x),y:Math.round(p.y),auto_position:Math.round(p.x)===original.x&&Math.round(p.y)===original.y?original.auto_position:false}))]
  if(b)targets.push(target(b.role,{x:50+b.offset_x/10.8,y:50+b.offset_y/19.2},{x:50-200/10.8,y:50-200/19.2},{x:50+200/10.8,y:50+200/19.2},p=>({...original,blocks:original.blocks.map((row,i)=>i===block?{...row,offset_x:Math.max(-200,Math.min(200,Math.round((p.x-50)*10.8))),offset_y:Math.max(-200,Math.min(200,Math.round((p.y-50)*19.2)))}:row)})))
  props.onPositionTarget('cover',targets)
  return()=>props.onPositionTarget('cover',[])
 },[props.mobile,props.onPositionTarget,disabled,draft,block,busy,pending])
 function mark(v:boolean){pendingRef.current=v;Pending(v);callbacks.current.onPending(v||lockedRef.current)}
 function show(im:string,force=false){Pic(im);callbacks.current.onCoverPicture(im);if(active.current&&im)callbacks.current.onShowCover(force)}
 function publish(d:Design|null,config:VideoCover,rev:number,picture=''){callbacks.current.onSavedCover({id,revision:rev,config,designKey:d?JSON.stringify(d):'',picture})}
 useEffect(()=>{live.current=true;started.current=false;let alive=true
  req<State>(studio).then(s=>{if(!alive)return;S(s);FI(s.fonts);VC(s.video_cover??DEFAULT_VIDEO_COVER);videoCoverRef.current=s.video_cover??DEFAULT_VIDEO_COVER;revision.current=s.revision;const d=s.design||s.legacy;publish(d,videoCoverRef.current,s.revision);current.current=d;saved.current=d;D(d);H(d?(isModern(d)?d.hook:textOf(d)):s.hooks[0]||s.hook);Coll(d&&!isModern(d)?'legacy':'modern');FT(d?.time??0);Status(d?'Saved':'Pilih hook dan preset')}).catch(e=>{if(alive){E(String(e));Status('Gagal memuat')}})
  return()=>{alive=false;live.current=false;if(timer.current)clearTimeout(timer.current);callbacks.current.onPending(false)}
 },[id])
 useEffect(()=>{if(!pending)return;const fn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=''};window.addEventListener('beforeunload',fn);return()=>window.removeEventListener('beforeunload',fn)},[pending])
 useEffect(()=>{if(disabled||!state||started.current)return;started.current=true
  void run(async()=>{
   if(current.current){const d=current.current,rev=revision.current;const r=await req<{image:string}>(studio+'/preview','POST',bodyOf(d,rev));if(live.current&&rev===revision.current&&d===current.current){show(r.image);publish(d,videoCoverRef.current,rev,r.image)}}
   if(!hook.trim())return
   const r=await options(sourceFrom(current.current),hook)
   if(!live.current)return
   if(!current.current&&active.current){const d=r.options.find(c=>c.design.name===r.recommended)?.design||r.options[0]?.design;if(d)change(d)}
   if(current.current&&!isModern(current.current)&&active.current)await legacyOptions(current.current,hook)
  },false)
 },[state,disabled])
 useEffect(()=>{if(!disabled&&picture)show(picture)},[disabled])
 async function save(){
  if(running.current||!current.current||!live.current)return
  draftPreview.reset();running.current=true;const n=seq.current;const d=current.current,config=videoCoverRef.current;Status('Saving…')
  try{
   const r=await req<{image:string;revision:number}>(studio,'PUT',{...bodyOf(d,revision.current),video_cover:config});if(!live.current)return
   revision.current=r.revision;saved.current=d
   if(n===seq.current){draftPreview.reset();publish(d,config,r.revision,r.image);show(r.image);E('');Status('All changes saved');mark(false);callbacks.current.onRefresh()}
  }catch(e){if(live.current&&n===seq.current){E(String(e));Status('Save failed');mark(true)}}
  finally{running.current=false;if(live.current&&n!==seq.current){if(timer.current)clearTimeout(timer.current);timer.current=setTimeout(()=>void save(),Math.max(0,800-(Date.now()-lastChangeAt.current)))}}
 }
 function change(d:Design){if(!live.current)return;callbacks.current.onVideoCoverPreview("");current.current=d;D(d);++seq.current;lastChangeAt.current=Date.now();E('');mark(true);Status('Unsaved changes');if(timer.current)clearTimeout(timer.current);timer.current=setTimeout(()=>void save(),800);if(props.mobile&&active.current)draftPreview.submit(d)}
 async function reload(){draftPreview.reset();if(timer.current)clearTimeout(timer.current);++seq.current;await run(async()=>{const s=await req<State>(studio);if(!live.current)return;S(s);revision.current=s.revision;const config=s.video_cover??DEFAULT_VIDEO_COVER;VC(config);videoCoverRef.current=config;const d=s.design||s.legacy;saved.current=d;current.current=d;D(d);H(d?(isModern(d)?d.hook:textOf(d)):s.hooks[0]||s.hook);B(0);Coll(d&&!isModern(d)?'legacy':'modern');const image=d?(await req<{image:string}>(studio+'/preview','POST',bodyOf(d,revision.current))).image:'';if(!live.current)return;publish(d,config,revision.current,image);show(image);mark(false);Status('Saved');E('');callbacks.current.onRefresh()})}
 async function run(fn:()=>Promise<void>,lock=true){Busy(true);E('');if(lock){lockedRef.current=true;callbacks.current.onPending(true)}try{await fn()}catch(e){if(live.current){E(String(e));notify('error',e instanceof Error?e.message:String(e))}}finally{if(live.current){Busy(false);if(lock){lockedRef.current=false;callbacks.current.onPending(pendingRef.current)}}}}
 function sourceFrom(d:Design|null){return d?sourceOf(d):{source:'auto' as const,time:null,upload:''}}
 async function options(src:ReturnType<typeof sourceFrom>,value:string,next=false){const r=await req<Options>(studio+'/options','POST',{...src,hook:value,next_frame:next});if(live.current){C(r.options);R(r.recommended)}return r}
 async function legacyOptions(d:Design|null,value:string){const r=await req<Options>(base+'/options','POST',{...sourceFrom(d),hook:value});if(live.current)O(r.options);return r}
 async function newPreset(name:string,value=hook,reset=false){
  const previous=current.current
  const r=await req<Modern>(studio+'/preset','POST',{...sourceFrom(previous),hook:value,preset:name})
  if(previous&&isModern(previous)){const {composition,background,background_color,intensity,assets,background_asset,logo,logo_size,logo_x,logo_y,card_scale,card_y,x,y,scale,auto_position}=previous;Object.assign(r,{composition,background,background_color,intensity,assets,background_asset,logo,logo_size,logo_x,logo_y,card_scale,card_y,...(!reset?{x,y,scale,auto_position}:{})});if(r.name===previous.name){if(reset)r.blocks=r.blocks.map((b,i)=>({...b,text:previous.blocks[i].text,visible:previous.blocks[i].visible}));else {r.blocks=r.blocks.map((b,i)=>({...previous.blocks[i],text:b.text}));r.auto_fit=previous.auto_fit;r.block_spacing=previous.block_spacing}}}
  if(live.current){Coll('modern');B(0);H(value);change(r)}
 }
 async function chooseCandidate(c:Candidate){if(current.current?.name===c.design.name)return;if(isModern(c.design)){await newPreset(c.design.name)}else{const d={...c.design,...(current.current?sourceOf(current.current):{})};B(0);Coll('legacy');change(d)}}
 const setGlobal=<K extends keyof Modern>(k:K,v:Modern[K])=>{const d=current.current;if(d&&isModern(d))change({...d,[k]:v})}
 const setBlockAt=<K extends keyof Block>(index:number,k:K,v:Block[K])=>{const d=current.current;if(d&&isModern(d))change({...d,blocks:d.blocks.map((b,i)=>i===index?{...b,[k]:v}:b)})}
 const setBlock=<K extends keyof Block>(k:K,v:Block[K])=>setBlockAt(block,k,v)
 async function updateSource(src:{source:Source['source'];time:number|null;upload:string},next=false){
  const r=await req<Source&{y:number}>(studio+'/source','POST',{...src,hook,next_frame:next})
  const previous=current.current
  if(previous){const d={...previous,source:r.source,time:r.time,upload:r.upload};if(isModern(d)&&d.auto_position)d.y=r.y;change(d)}
  else {const d=await req<Modern>(studio+'/preset','POST',{...r,hook,preset:recommended||'Triple Impact'});change(d)}
  FT(r.time)
  if(hook.trim()){await options(r,hook);if(collection==='legacy')await legacyOptions(r as unknown as Design,hook)}
 }
 async function fontImport(f:File){await req('/fonts','POST',form(f));callbacks.current.onFonts(await loadFonts());FI(await req('/thumbnail-studio/fonts'));notify('success','Font berhasil ditambahkan')}
 async function fontSelect(family:string){const f=fontItems.find(x=>x.family===family);if(!f||!f.installed)return;const d=current.current;if(!d||!isModern(d))return;const b=d.blocks[block];change({...d,blocks:d.blocks.map((x,i)=>i===block?{...x,font:family,weight:f.bold?b.weight:'regular',italic:f.italic?b.italic:false}:x)})}
 async function installFont(family:string){FI(await req<Face[]>('/thumbnail-studio/fonts','POST',{family}));callbacks.current.onFonts(await loadFonts());notify('success',family+' tersedia secara offline')}
 async function addAsset(f:File,key:'assets'|'background_asset'|'logo',index=0){
  const a=await req<{asset:string}>(studio+'/asset','POST',form(f));const d=current.current;if(!d||!isModern(d))return
  if(key==='assets'){const assets=[...d.assets];assets[index]=a.asset;change({...d,assets:assets.filter(Boolean),composition:d.composition==='original'?'cards':d.composition})}
  else change({...d,[key]:a.asset,...(key==='background_asset'?{background:'custom' as const}:{})})
 }
 async function download(){
  const d=current.current;if(!d)return
  const r=await fetch('/api'+studio+'/download',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(bodyOf(d,revision.current))})
  if(!r.ok)throw Error((await r.json().catch(()=>({detail:r.statusText}))).detail)
  const blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement('a'),header=r.headers.get('Content-Disposition')??'',encoded=header.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
  a.href=url;a.download=encoded?decodeURIComponent(encoded):header.match(/filename="([^"]+)"/i)?.[1]||'thumbnail.jpg';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);notify('success','Thumbnail 1080 × 1920 siap diunduh')
 }
 async function restructure(){
  const d=current.current;if(!hook.trim())throw Error('Isi hook thumbnail')
  if(!d||isModern(d))await newPreset(d?.name||'Triple Impact',hook)
  else {const r=await legacyOptions(d,hook);const c=r.options.find(x=>x.design.name===d?.name)||r.options[0];if(c)change(c.design)}
  await options(sourceFrom(current.current),hook)
 }
 function updateVideoCover(next:VideoCover){if(!current.current)return;videoCoverRef.current=next;VC(next);change(current.current)}
 async function previewVideoCover(){
  const r=await fetch('/api'+studio+'/video-preview?revision='+revision.current,{cache:'no-store'})
  if(!r.ok)throw Error((await r.json()).detail)
  const blob=await r.blob();if(live.current&&active.current)callbacks.current.onVideoCoverPreview(URL.createObjectURL(blob))
 }
 const blocked=disabled||busy
 if(!state)return <p role="status">{error||status}</p>
 const modern=draft&&isModern(draft)?draft:null
 const legacy=draft&&!isModern(draft)?draft:null
 const selected=modern?.blocks[block]
 const face=selected&&fontItems.find(f=>f.family===selected.font)
 const br=(label:string,key:keyof Block,min:number,max:number,unit='px',step=1)=><Range label={label} value={Number(selected?.[key])} min={min} max={max} unit={unit} step={step} disabled={blocked} onChange={n=>setBlock(key,n as never)}/>
 const bc=(label:string,key:keyof Block,hideLabel=false)=><Color hideLabel={hideLabel} label={label} value={String(selected?.[key])} disabled={blocked} onChange={s=>setBlock(key,s as never)}/>
 const gr=(label:string,key:keyof Modern,min:number,max:number,unit='px')=><Range label={label} value={Number(modern?.[key])} min={min} max={max} unit={unit} disabled={blocked} onChange={n=>setGlobal(key,n as never)}/>
 return <div className="smart-designer cover-studio">
  <div className="cover-status cover-topbar"><small role="status">{busy?'Memproses thumbnail…':status}</small><div className="cover-actions"><button type="button" className="secondary" disabled={!picture||disabled} onClick={()=>show(picture,true)}>Preview Thumbnail</button><button type="button" className="primary" disabled={!draft||pending||blocked} onClick={()=>void run(download)}>Download Thumbnail</button></div></div>
  {error&&<div role="alert" className="studio-error">{error}<div className="cover-actions">{pending&&<button className="secondary" disabled={busy} onClick={()=>void save()}>Retry</button>}<button className="secondary" disabled={busy||running.current} onClick={()=>void reload()}>Reload saved design</button></div></div>}
  <div className="segmented studio-tabs">{['Typography','Composition','Source'].map(t=><button key={t} type="button" className={tab===t?'active':''} onClick={()=>Tab(t)}>{t}</button>)}</div>
  <Accordion group={"cover-video-"+id} title="Video Cover" context={videoCover.enabled?"ON":"OFF"}>
   <Toggle label="Include Cover in Video" value={videoCover.enabled} disabled={blocked||!draft} onChange={enabled=>updateVideoCover({...videoCover,enabled})}/>
   {videoCover.enabled&&<>
    <div className="segmented compact-segmented">{(["static","motion","overlay"] as const).map(t=><button key={t} type="button" className={videoCover.type===t?"active":""} aria-pressed={videoCover.type===t} disabled={blocked} onClick={()=>updateVideoCover({...videoCover,type:t})}>{t[0].toUpperCase()+t.slice(1)}</button>)}</div>
    <Range label="Duration" value={videoCover.duration} min={.5} max={3} step={.5} unit="s" disabled={blocked} onChange={duration=>updateVideoCover({...videoCover,duration})}/>
    <div className="segmented compact-segmented">{(["cut","fade"] as const).map(t=><button key={t} type="button" className={videoCover.transition===t?"active":""} aria-pressed={videoCover.transition===t} disabled={blocked} onClick={()=>updateVideoCover({...videoCover,transition:t})}>{t==="cut"?"Cut":"Fade (0.3s)"}</button>)}</div>
    <small>{videoCover.type==="overlay"?"Typography di atas footage; durasi tetap.":"Cover di awal; narasi mulai setelah cover."}</small>
    <button type="button" className="secondary full" disabled={blocked||pending||!draft} onClick={()=>void run(previewVideoCover)}>Preview Video Cover</button>
    <button type="button" className="secondary full" disabled={blocked||pending||!draft} onClick={props.onFullPreview}>Full Video Preview</button>
   </>}
  </Accordion>
  {tab==='Typography'&&<>
   <div className="cover-collection"><strong>Presets</strong><Select label="Preset collection" hideLabel value={collection} disabled={blocked} options={[[ 'modern','Modern Editorial'],['legacy','Legacy templates']]} onChange={v=>{const col=v as 'modern'|'legacy';Coll(col);if(col==='legacy'&&!oldChoices.length&&hook.trim())void run(async()=>{await legacyOptions(current.current,hook)})}}/></div>
   <div className="cover-preset-grid">{(collection==='modern'?choices:oldChoices).map(c=><button key={c.design.name} type="button" disabled={blocked||!c.image} className={'simple-template-card '+(draft?.name===c.design.name?'selected':'')} aria-pressed={draft?.name===c.design.name} onClick={()=>void run(()=>chooseCandidate(c))}><div className="cover-preset-image">{c.image?<img src={c.image} alt=""/>:<span>Preview gagal</span>}</div><strong>{c.design.name}</strong>{collection==='modern'&&recommended===c.design.name&&<small>Rekomendasi</small>}</button>)}</div>
   <Accordion group={"cover-"+id+"-"+tab} title="Hook & Automatic Text Structure"><label className="field">Hook thumbnail<textarea rows={2} maxLength={400} value={hook} disabled={blocked} onChange={e=>H(e.target.value)}/></label>
   <div className="cover-actions"><button className="secondary" disabled={blocked||!hook.trim()} onClick={()=>void run(restructure)}>Susun ulang teks</button>{state.hook&&hook!==state.hook&&<button className="secondary" disabled={blocked} onClick={()=>{H(state.hook);void run(async()=>{await newPreset(modern?.name||'Triple Impact',state.hook);await options(sourceFrom(current.current),state.hook)})}}>Hook asli</button>}</div></Accordion>
   {modern&&selected&&<>
    <Accordion group={"cover-"+id+"-"+tab} title="Text Structure" context={selected.role}><div className="cover-blocks compact-blocks">{modern.blocks.map((b,i)=><div key={b.role} className={'cover-block '+(block===i?'selected':'')}><button className="block-label" type="button" aria-pressed={block===i} onClick={()=>B(i)}>{b.role}{!b.visible?' · hidden':''}</button><textarea rows={1} aria-label={b.role+' text'} maxLength={400} value={b.text} disabled={blocked} onFocus={()=>B(i)} onChange={e=>setBlockAt(i,'text',e.target.value)}/></div>)}</div>
    </Accordion>
    <Accordion group={"cover-"+id+"-"+tab} title="Typography" context={selected.role}><div className="cover-inline"><Toggle label="Visible" value={selected.visible} disabled={blocked} onChange={n=>setBlock('visible',n)}/><Toggle label="UPPERCASE" value={selected.uppercase} disabled={blocked} onChange={n=>setBlock('uppercase',n)}/><Toggle label="Italic" value={selected.italic} disabled={blocked||face?.italic===false} onChange={n=>setBlock('italic',n)}/></div>
    <Select label="Font family" value={selected.font} disabled={blocked} options={fontItems.filter(a=>a.installed).map(f=>[f.family,f.family])} onChange={v=>void fontSelect(v)}/>
    <div className="studio-cols"><Select label="Font weight" value={selected.weight} options={[['regular','Regular'],...(face?.bold?[['bold','Bold'] as [string,string]]:[])]} disabled={blocked} onChange={s=>setBlock('weight',s as Block['weight'])}/>{br('Font size','size',24,250)}{bc('Text color','color')}<Select label="Alignment" value={selected.align} options={[['left','Left'],['center','Center'],['right','Right']]} disabled={blocked} onChange={s=>setBlock('align',s as Block['align'])}/></div>
    </Accordion>
    <Accordion group={"cover-"+id+"-"+tab} title="Font Library"><input aria-label="Search fonts" placeholder="Search fonts…" value={fontSearch} onChange={e=>FS(e.target.value)}/><div className="cover-font-catalog">{fontItems.filter(f=>f.family.toLowerCase().includes(fontSearch.toLowerCase())).map(f=><div className="cover-font-row" key={f.family}><span>{f.family}</span><button className="secondary" disabled={blocked} onClick={()=>f.installed?void fontSelect(f.family):void run(()=>installFont(f.family))}>{f.installed?(selected.font===f.family?'Selected':'Select'):'Download'}</button></div>)}</div><small>Font preset tersedia offline. Download font tambahan hanya saat dipilih.</small><Upload label="Import TTF / OTF" accept=".ttf,.otf" disabled={blocked} onFile={f=>void run(()=>fontImport(f))}/></Accordion>
    <Accordion group={"cover-"+id+"-"+tab} title="Spacing & Block Position"><div className="studio-cols">{br('Letter spacing','letter_spacing',-5,20,'px',.5)}{br('Word spacing','word_spacing',0,50)}{br('Line spacing','line_spacing',-25,60)}{br('Block offset X','offset_x',-200,200)}{br('Block offset Y','offset_y',-200,200)}</div></Accordion>
    <Accordion group={"cover-"+id+"-"+tab} title="Keyword Styling"><label className="field">Keyword<input value={selected.keyword} maxLength={100} disabled={blocked} onChange={e=>setBlock('keyword',e.target.value)}/></label><Toggle label="Keyword box" value={selected.keyword_box} disabled={blocked} onChange={v=>setBlock('keyword_box',v)}/><div className="studio-cols">{selected.keyword_box?<>{bc('Keyword box color','keyword_box_color')}{bc('Keyword text color','keyword_text_color')}</>:bc('Keyword color','keyword_color')}</div></Accordion>
    <Accordion group={"cover-"+id+"-"+tab} title="Text Effects"><div className="studio-cols"><div className="effect-row">{br('Inner stroke','stroke',0,16)}{bc('Inner stroke color','stroke_color',true)}</div><div className="effect-row">{br('Outer stroke','outer_stroke',0,16)}{bc('Outer stroke color','outer_color',true)}</div><div className="effect-row">{br('Soft shadow','shadow',0,24)}{bc('Shadow color','shadow_color',true)}</div></div></Accordion>
    <Accordion group={"cover-"+id+"-"+tab} title="Text Background"><Select label="Style" value={selected.background} options={[['none','None'],['box','Box'],['marker','Marker'],['underline','Underline']]} disabled={blocked} onChange={s=>setBlock('background',s as Block['background'])}/>{selected.background!=='none'&&<div className="studio-cols">{bc('Background color','background_color')}{br('Opacity','opacity',0,100,'%')}{br('Padding X','padding_x',0,60)}{br('Padding Y','padding_y',0,60)}{br('Border radius','radius',0,50)}{selected.background==='marker'&&br('Marker height','marker_height',10,70,'%')}</div>}</Accordion>
    <Accordion group={"cover-"+id+"-"+tab} title="Global Layout"><Toggle label="Auto Fit Typography" value={modern.auto_fit} disabled={blocked} onChange={v=>setGlobal('auto_fit',v)}/><Toggle label="Face-aware position" value={modern.auto_position} disabled={blocked} onChange={v=>{if(!v)setGlobal('auto_position',false);else void run(async()=>{const r=await req<Source&{y:number}>(studio+'/source','POST',{...sourceOf(modern),hook});change({...modern,auto_position:true,y:r.y})})}}/><div className="studio-cols">{gr('Block spacing','block_spacing',-30,80)}{gr('Position X','x',5,95,'%')}<Range label="Position Y" value={modern.y} min={5} max={95} unit="%" disabled={blocked} onChange={y=>change({...modern,y,auto_position:false})}/>{gr('Global scale','scale',40,125,'%')}</div></Accordion>
    <button className="secondary" disabled={blocked} onClick={()=>void run(()=>newPreset(modern.name,modern.hook,true))}>Reset to Preset</button>
   </>}
   {legacy&&<><small>Legacy design — desain lama tidak dikonversi otomatis.</small><Accordion group={"cover-"+id+"-"+tab} title="Text Structure">{legacy.layers.filter(l=>l.kind==='text').map((l,i)=><label key={i} className="field">Text {i+1}<textarea value={l.text} disabled={blocked} maxLength={400} onChange={e=>change({...legacy,layers:legacy.layers.map(x=>x===l?{...x,text:e.target.value}:x)})}/></label>)}</Accordion><Accordion group={"cover-"+id+"-"+tab} title="Typography"><Select label="Font kustom" disabled={blocked} value={legacy.layers.find(l=>l.kind==='text')?.font||''} onChange={v=>change({...legacy,layers:legacy.layers.map(l=>l.kind==='text'?{...l,font:v}:l)})} options={[...new Set([...legacy.layers.filter(l=>l.kind==='text').map(l=>l.font),...props.fonts.map(f=>f.family)])].map(f=>[f,f])}/><Upload label="Import TTF / OTF" accept=".ttf,.otf" disabled={blocked} onFile={f=>void run(()=>fontImport(f))}/></Accordion><button className="secondary" disabled={blocked} onClick={()=>void run(async()=>{await req('/smart/templates','POST',legacy);S({...state,templates:[...state.templates,legacy]});notify('success','Template disimpan')})}>Save legacy template</button></>}
  </>}
  {tab==='Composition'&&<>{modern?<><strong>Visual composition</strong><div className="cover-composition-grid">{([['original','Original portrait'],['cards','Floating cards'],['contextual','Contextual background'],['split','Split composition']] as const).map(([k,n])=><button className={'secondary '+(modern.composition===k?'selected':'')} disabled={blocked||(k==='contextual'&&!state.model_ready)} key={k} onClick={()=>{if(k==='original'||(k==='cards'||k==='split')&&modern.assets.length||k==='contextual'&&modern.background_asset){setGlobal('composition',k)}else {notify('info','Upload gambar pendukung terlebih dahulu');Tab('Composition')}}}>{n}</button>)}</div>
   <small>{state.model_ready?'U2-Net tersedia':'U2-Net belum tersedia. Setup model untuk background removal, blur dan contextual.'}</small>
   <div className="cover-actions"><Upload label={modern.assets[0]?'Ganti gambar 1':'Upload gambar 1'} disabled={blocked} onFile={f=>void run(()=>addAsset(f,'assets',0))}/><Upload label={modern.assets[1]?'Ganti gambar 2':'Upload gambar 2'} disabled={blocked||!modern.assets[0]} onFile={f=>void run(()=>addAsset(f,'assets',1))}/>{modern.assets.length>0&&<button className="secondary" disabled={blocked} onClick={()=>change({...modern,assets:[],composition:modern.composition==='cards'||modern.composition==='split'?'original':modern.composition})}>Remove cards</button>}</div>
   {modern.composition==='cards'&&<div className="studio-cols">{gr('Card scale','card_scale',60,125,'%')}{gr('Card position Y','card_y',5,65,'%')}</div>}
   <Select label="Background" value={modern.background} options={[['original','Original'],['gradient','Gradient'],...(state.model_ready?[['blur','Blur'],['solid','Solid color'],['cutout','Cutout'],['custom','Custom image']] as [string,string][]:[])]} disabled={blocked} onChange={s=>{if(s==='custom'&&!modern.background_asset){notify('info','Upload gambar background terlebih dahulu');return}setGlobal('background',s as Modern['background'])}}/>
   <div className="studio-cols">{gr('Intensity','intensity',0,100,'%')}<Color label="Background color" value={modern.background_color} disabled={blocked} onChange={s=>setGlobal('background_color',s)}/></div>
   <Upload label={modern.background_asset?'Ganti background image':'Upload background image'} disabled={blocked||!state.model_ready} onFile={f=>void run(()=>addAsset(f,'background_asset'))}/>
   <Accordion group={"cover-"+id+"-"+tab} title="Logo Overlay"><Upload label={modern.logo?'Ganti logo':'Upload logo (PNG)'} disabled={blocked} onFile={f=>void run(()=>addAsset(f,'logo'))}/>{modern.logo&&<><div className="studio-cols">{gr('Logo scale','logo_size',6,40,'%')}{gr('Logo X','logo_x',10,90,'%')}{gr('Logo Y','logo_y',5,90,'%')}</div><button className="secondary" disabled={blocked} onClick={()=>setGlobal('logo','')}>Remove logo</button></>}</Accordion>
  </>:<small>Pilih preset Modern Editorial untuk customize komposisi. Desain legacy tetap tersedia.</small>}</>}
  {tab==='Source'&&<>
   <small>{draft?.source==='upload'?'Gambar upload':draft?'Frame '+draft.time.toFixed(2)+'s':'Belum ada frame'}</small>
   <div className="cover-actions"><button className="secondary" disabled={blocked} onClick={()=>void run(()=>updateSource({source:'auto',time:null,upload:''}))}>Auto Best Frame</button><button className="secondary" disabled={blocked||!draft} onClick={()=>void run(()=>updateSource({source:'auto',time:draft?.time??null,upload:''},true))}>Ganti frame</button><Upload label="Upload gambar" disabled={blocked} onFile={f=>void run(async()=>{const r=await req<{upload:string}>(base+'/upload','POST',form(f));await updateSource({source:'upload',time:0,upload:r.upload})})}/></div>
   <Accordion group={"cover-"+id+"-"+tab} title="Manual Frame Selection"><Range label="Frame time" value={frameTime} min={0} max={Math.max(0,state.duration-.05)} step={.05} unit="s" disabled={blocked} onChange={FT}/><button className="secondary" disabled={blocked||!state.duration} onClick={()=>void run(()=>updateSource({source:'manual',time:Math.min(frameTime,state.duration-.05),upload:''}))}>Gunakan frame ini</button><button className="secondary" disabled={blocked} onClick={()=>void run(async()=>F(await req<Frame[]>(base+'/frames')))}>Frame rekomendasi</button><div className="cover-preset-grid">{frames.map(f=><button className="simple-template-card" key={f.time} disabled={blocked} onClick={()=>void run(()=>updateSource({source:'manual',time:f.time,upload:''}))}><div className="cover-preset-image"><img src={f.image} alt=""/></div><small>{f.time.toFixed(2)}s</small></button>)}</div></Accordion>
   <Accordion group={"cover-"+id+"-"+tab} title="Smart Regenerate"><div className="cover-actions"><button className="secondary" disabled={blocked||!hook.trim()} onClick={()=>void run(async()=>{const r=await options({source:'auto',time:draft?.source==='upload'?null:draft?.time??null,upload:''},hook,true);const d=(r.options.find(c=>c.design.name===r.recommended&&c.design.name!==draft?.name)||r.options.find(c=>c.design.name!==draft?.name)||r.options[0])?.design;if(d){B(0);Coll('modern');change(d)}})}>Regenerate All</button><button className="secondary" disabled={blocked||!modern} onClick={()=>void run(async()=>{if(!modern)return;const r=await req<Source&{y:number}>(studio+'/source','POST',{...sourceOf(modern),hook});change({...modern,y:modern.y===r.y?(r.y>50?28:72):r.y,auto_position:false})})}>Change Layout</button><button className="secondary" disabled={blocked||state.hooks.length<2} onClick={()=>void run(async()=>{const next=state.hooks[(state.hooks.indexOf(hook)+1)%state.hooks.length];H(next);await newPreset(modern?.name||'Triple Impact',next)})}>Rewrite Hook</button></div></Accordion>
   <Accordion group={"cover-"+id+"-"+tab} title="OCR Reference Importer & Saved Templates"><Upload label="Import reference image" disabled={blocked} onFile={f=>void run(async()=>{const d=await req<Legacy>(base+'/reference','POST',form(f));const next={...d,...(current.current?sourceOf(current.current):{source:'manual' as const,time:0,upload:''})};H(textOf(next));Coll('legacy');change(next);Tab('Typography')})}/>{state.templates.map((d,i)=><button className="secondary" key={i} disabled={blocked} onClick={()=>{if(current.current){change({...d,...sourceOf(current.current)});H(textOf(d));Coll('legacy');Tab('Typography')}}}>{d.name}</button>)}</Accordion>
  </>}
 </div>
}
