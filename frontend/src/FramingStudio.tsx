import {useEffect,useRef,useState,type RefObject} from 'react'
import {Play,Pause,Volume2,VolumeX,RotateCcw} from 'lucide-react'
import {CompactSlider} from './Controls'
import {DEFAULT_FRAMING,normalizeFraming,positionFraming,SAFE,TEMP,zoneStatus,type Framing,type Bounds} from './framing'

export function FramingControls({value,change,disabled,pending,error,retry,revert}:{value:Framing;change:(f:Framing)=>void;disabled:boolean;pending:boolean;error:string;retry:()=>void;revert:()=>void}){
 return <details className="editing-advanced framing-options" open={error?true:undefined}><summary>Video Framing</summary>
  <CompactSlider label="Position X" min={-25} max={25} step={.5} unit="%" value={value.x} disabled={disabled} onChange={n=>change(positionFraming(value,'x',n))}/>
  <CompactSlider label="Position Y" min={-25} max={25} step={.5} unit="%" value={value.y} disabled={disabled} onChange={n=>change(positionFraming(value,'y',n))}/>
  <CompactSlider label="Scale" min={100} max={150} unit="%" value={value.scale} disabled={disabled} onChange={n=>change(normalizeFraming({...value,scale:n}))}/>
  <div className="framing-footer"><small role="status">{error?'Gagal menyimpan':pending?'Auto Save…':'Auto Fill · Tersimpan'}</small><button className="secondary" disabled={disabled} onClick={()=>change(DEFAULT_FRAMING)}><RotateCcw size={14}/> Reset</button></div>
  {error&&<div className="studio-error" role="alert">{error}<button onClick={retry}>Retry</button><button onClick={revert}>Reload saved</button></div>}
 </details>
}
export function SafeZone({bounds}:{bounds:Bounds|null}){
 const status=zoneStatus(bounds)
 return <div className="platform-safe-zone">
  <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
   <path d={`M0 0H100V100H0Z M${SAFE.left} ${SAFE.top}V${SAFE.bottom}H${SAFE.right}V${SAFE.top}Z`} fill="#ef4444" fillOpacity=".15" fillRule="evenodd"/>
   <rect x={TEMP.left} y={TEMP.top} width={TEMP.right-TEMP.left} height={TEMP.bottom-TEMP.top} fill="#f59e0b" fillOpacity=".23"/>
   <rect x={SAFE.left} y={SAFE.top} width={SAFE.right-SAFE.left} height={SAFE.bottom-SAFE.top} fill="none" stroke={status==='danger'?'#f87171':status==='warning'?'#fbbf24':'#4ade80'} strokeWidth=".6" strokeDasharray="2 1.5" vectorEffect="non-scaling-stroke"/>
   {bounds&&status!=='safe'&&status!=='idle'&&<rect x={bounds.left} y={bounds.top} width={bounds.right-bounds.left} height={bounds.bottom-bounds.top} fill="none" stroke={status==='danger'?'#f87171':'#fbbf24'} strokeWidth="1.5" vectorEffect="non-scaling-stroke"/>}
  </svg>
  <span role="status" className={'zone-readout '+status}>{status==='danger'?'Subtitle di luar Safe Zone':status==='warning'?'Area promosi sementara':'Safe Zone'}</span>
 </div>
}
export function FramedTransport({videoRef,src}:{videoRef:RefObject<HTMLVideoElement|null>;src:string}){
 const [state,setState]=useState({time:0,duration:0,playing:false,muted:false})
 useEffect(()=>{const v=videoRef.current;if(!v)return
  const sync=()=>setState({time:v.currentTime,duration:Number.isFinite(v.duration)?v.duration:0,playing:!v.paused&&!v.ended,muted:v.muted})
  const names=['timeupdate','loadedmetadata','play','pause','ended','volumechange','emptied','seeked']
  names.forEach(n=>v.addEventListener(n,sync));sync()
  return()=>names.forEach(n=>v.removeEventListener(n,sync))
 },[src,videoRef])
 return <div className="framed-transport">
  <button className="icon-btn" aria-label={state.playing?'Pause':'Play'} onClick={()=>{const v=videoRef.current;if(v){if(v.paused)void v.play().catch(()=>{});else v.pause()}}}>{state.playing?<Pause size={17}/>:<Play size={17}/>}</button>
  <input type="range" aria-label="Video timeline" min={0} max={state.duration||1} value={state.time} step=".01" disabled={!state.duration} onChange={e=>{if(videoRef.current)videoRef.current.currentTime=+e.target.value}}/>
  <small>{state.time.toFixed(1)} / {state.duration.toFixed(1)}s</small>
  <button className="icon-btn" aria-label={state.muted?'Unmute':'Mute'} onClick={()=>{const v=videoRef.current;if(v)v.muted=!v.muted}}>{state.muted?<VolumeX size={17}/>:<Volume2 size={17}/>}</button>
 </div>
}

type FramingServer={id:string;revision:number;framingRevision:number;value:Framing}
type FramingSaved={framing:Framing;framing_revision:number}
// One in-flight write and trailing latest edit. A failed or conflicting save
// remains pending until retry/reload; final render must not use an older draft.
export function useFramingDraft(server:FramingServer|null,onSaved:(id:string,saved:FramingSaved)=>void){
 const [draft,setDraft]=useState<{id:string;value:Framing}|null>(null)
 const [pending,setPending]=useState(false),[error,setError]=useState('')
 const state=useRef({id:'',revision:0,version:0,value:DEFAULT_FRAMING,seq:0,pending:false,running:false,timer:0})
 const current=useRef({server,onSaved});current.current={server,onSaved}
 const live=useRef(true)
 useEffect(()=>{live.current=true;return()=>{live.current=false;window.clearTimeout(state.current.timer)}},[])
 useEffect(()=>{
  const s=state.current
  if(server?.id!==s.id){window.clearTimeout(s.timer);s.id=server?.id??'';s.seq++;s.pending=false;s.version=server?.framingRevision??0;s.value=server?.value??DEFAULT_FRAMING;setDraft(null);setPending(false);setError('')}
  if(server&&!s.pending&&server.framingRevision>=s.version){s.version=server.framingRevision;s.value=server.value;setDraft({id:server.id,value:server.value})}
  if(server)s.revision=server.revision
 },[server?.id,server?.revision,server?.framingRevision,server?.value.scale,server?.value.x,server?.value.y])
 useEffect(()=>{if(!pending)return;const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=''};window.addEventListener('beforeunload',warn);return()=>window.removeEventListener('beforeunload',warn)},[pending])
 function schedule(){const s=state.current;window.clearTimeout(s.timer);s.timer=window.setTimeout(()=>void save(),350)}
 async function save(){
  const s=state.current;if(!s.pending||s.running||!s.id)return
  const {id,seq,version,revision,value}=s;s.running=true
  try{
   const r=await fetch('/api/projects/'+id+'/framing',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision,framing_revision:version,framing:value})})
   if(!r.ok){const msg=await r.json().catch(()=>({detail:r.statusText}));throw Error(typeof msg.detail==='string'?msg.detail:JSON.stringify(msg.detail))}
   const saved:FramingSaved=await r.json()
   if(!live.current||s.id!==id)return
   s.version=saved.framing_revision;current.current.onSaved(id,saved)
   if(seq===s.seq){s.value=saved.framing;s.pending=false;setDraft({id,value:saved.framing});setPending(false);setError('')}
  }catch(e){if(live.current&&s.id===id){setError(String(e));setPending(true)}}
  finally{s.running=false;if(live.current&&s.id===id&&s.seq!==seq&&s.pending)schedule()}
 }
 function change(value:Framing){
  const s=state.current;if(!server||s.id!==server.id)return
  s.value=normalizeFraming(value);s.pending=true;s.seq++;setPending(true);setError('');setDraft({id:s.id,value:s.value});schedule()
 }
 async function revert(){
  const s=state.current;if(s.running||!s.id)return
  window.clearTimeout(s.timer);s.running=true
  try{
   const r=await fetch('/api/projects/'+s.id+'/framing');if(!r.ok)throw Error('Gagal memuat framing tersimpan.')
   const saved:FramingSaved=await r.json();if(!live.current)return
   s.version=saved.framing_revision;s.value=saved.framing;s.pending=false;s.seq++;setDraft({id:s.id,value:s.value});setPending(false);setError('');current.current.onSaved(s.id,saved)
  }catch(e){if(live.current)setError(String(e))}
  finally{s.running=false}
 }
 return {value:draft&&draft.id===server?.id?draft.value:server?.value??DEFAULT_FRAMING,pending,error,change,retry:()=>void save(),revert:()=>void revert()}
}
