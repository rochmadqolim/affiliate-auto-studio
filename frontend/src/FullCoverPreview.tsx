import {useEffect,useLayoutEffect,useRef,useState,type RefObject} from 'react'
import {createPortal} from 'react-dom'
import {Play,Pause,Volume2,VolumeX,X,RotateCcw} from 'lucide-react'
import {coverFrame,coverSeek,coverTimeline,layerKey,type SavedCover} from './liveCoverTimeline'

type Asset={key:string;url:string}
const forget=(a:Asset)=>{if(a.url.startsWith('blob:'))URL.revokeObjectURL(a.url)}
// Keep at most two decoded-layer URLs, never an MP4 blob. Timing-only edits
// reuse the image; the saved JPEG from Cover Studio is reused for prefixes.
function useLayer(saved:SavedCover,mediaVersion:string){
 const key=layerKey(saved,mediaVersion)
 const cache=useRef(new Map<string,Asset>())
 const [asset,setAsset]=useState<Asset|null>(null),[error,setError]=useState(''),[attempt,setAttempt]=useState(0)
 useEffect(()=>()=>{for(const a of cache.current.values())forget(a);cache.current.clear()},[])
 useEffect(()=>{
  let alive=true
  const cached=cache.current.get(key)
  if(cached){cache.current.delete(key);cache.current.set(key,cached);setAsset(cached);setError('');return}
  setAsset(null);setError('')
  const ac=new AbortController()
  let owned=''
  async function load(){
   try{
    let url=saved.config.type!=='overlay'?saved.picture:''
    if(!url){
     const r=await fetch('/api/projects/'+saved.id+'/smart/studio/video-layer?revision='+saved.revision,{cache:'no-store',signal:ac.signal})
     if(!r.ok)throw Error((await r.json().catch(()=>({detail:'Gagal memuat layer cover'}))).detail)
     const blob=await r.blob()
     if(!alive)return
     owned=URL.createObjectURL(blob);url=owned
    }
    // Resolve only a decodable image for this revision.
    const image=new Image()
    if(typeof image.decode==='function'){image.src=url;await image.decode()}
    else await new Promise<void>((resolve,reject)=>{image.onload=()=>resolve();image.onerror=()=>reject(Error('Layer cover tidak valid'));image.src=url})
    if(!alive)return
    const entry={key,url};owned=''
    cache.current.set(key,entry)
    while(cache.current.size>2){const k=cache.current.keys().next().value!;forget(cache.current.get(k)!);cache.current.delete(k)}
    setAsset(entry)
   }catch(e){if(alive&&!ac.signal.aborted)setError(e instanceof Error?e.message:String(e))}
   finally{if(owned){URL.revokeObjectURL(owned);owned=''}}
  }
  void load()
  return()=>{alive=false;ac.abort();if(owned){URL.revokeObjectURL(owned);owned=''}}
 },[key,saved.revision,saved.picture,attempt])
 return {url:asset?.key===key?asset.url:'',error,retry:()=>setAttempt(x=>x+1)}
}
const displayTime=(t:number)=>{const n=Math.max(0,Math.floor(t*10)),s=Math.floor(n/10);return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')+'.'+n%10}
type Props={saved:SavedCover;mediaVersion:string;mediaSrc:string;duration:number;videoRef:RefObject<HTMLVideoElement|null>;frameRef:RefObject<HTMLDivElement|null>;visible:boolean;pending:boolean;onExit:()=>void}
export function FullCoverPreview({saved,mediaVersion,mediaSrc,duration,videoRef,frameRef,visible,pending,onExit}:Props){
 const {url,error,retry}=useLayer(saved,mediaVersion)
 const [portal,setPortal]=useState<HTMLDivElement|null>(null)
 const [length,setLength]=useState(duration),[time,setTime]=useState(0)
 const [ready,setReady]=useState(false),[introPlaying,setIntroPlaying]=useState(false),[mediaPlaying,setMediaPlaying]=useState(false)
 const [muted,setMuted]=useState(false),[notice,setNotice]=useState('')
 const intro=useRef(0),clock=useRef(0),mediaClock=useRef(0),isIntroPlaying=useRef(false),epoch=useRef(0),alive=useRef(true)
 const current=useRef({saved,visible,pending,length,url});current.current={saved,visible,pending,length,url}
 const timeline=coverTimeline(saved.config,length)
 function halt(video=videoRef.current){
  ++epoch.current;cancelAnimationFrame(clock.current);cancelAnimationFrame(mediaClock.current);isIntroPlaying.current=false
  setIntroPlaying(false);video?.pause()
 }
 function seekTo(t:number){
  const video=videoRef.current;if(!video)return
  halt(video);setNotice('')
  const target=coverSeek(saved.config,length,t)
  intro.current=target.introTime;setTime(target.time)
  if(video.readyState>=1&&Math.abs(video.currentTime-target.mediaTime)>.001)video.currentTime=target.mediaTime
 }
 function playMedia(video:HTMLVideoElement){
  const n=++epoch.current
  void video.play().catch(()=>{if(alive.current&&n===epoch.current){setMediaPlaying(false);setNotice('Tekan Play untuk melanjutkan video.')}})
 }
 function toggle(){
  const video=videoRef.current;if(!video)return
  if(isIntroPlaying.current||!video.paused){halt(video);return}
  if(!url||pending||!visible)return
  // A mobile browser may defer metadata until interaction. Offer an explicit
  // load action instead of leaving a disabled transport indefinitely.
  if(!ready){if(video.readyState===0)video.load();setNotice('Memuat video. Tekan Play saat siap.');return}
  setNotice('')
  if(video.ended||time>=timeline.total-.005){intro.current=0;video.currentTime=0;setTime(0)}
  if(intro.current<timeline.prefix){
   video.pause();if(Math.abs(video.currentTime)>.001){video.currentTime=0;setNotice('Tekan Play setelah posisi video siap.');return}
   const n=++epoch.current,from=intro.current,start=performance.now()
   isIntroPlaying.current=true;setIntroPlaying(true)
   const tick=(now:number)=>{
    if(!alive.current||!isIntroPlaying.current||n!==epoch.current)return
    const x=current.current
    if(!x.visible||x.pending||!x.url){halt(video);return}
    const prefix=coverTimeline(x.saved.config,x.length).prefix
    const next=Math.min(prefix,from+(now-start)/1000)
    intro.current=next;setTime(next)
    if(next>=prefix){isIntroPlaying.current=false;setIntroPlaying(false);playMedia(video)}
    else clock.current=requestAnimationFrame(tick)
   }
   clock.current=requestAnimationFrame(tick)
  }else playMedia(video)
 }
 // Reuse the original element/URL; the only synthetic clock is the silent prefix.
 // On saved changes reset the full preview to its opening without autoplay.
 useLayoutEffect(()=>{
  const video=videoRef.current;if(!video)return
  alive.current=true;setPortal(frameRef.current);halt(video)
  intro.current=0;setTime(0);setNotice('');setMediaPlaying(false)
  const refresh=()=>{if(Number.isFinite(video.duration)&&video.duration>0)setLength(video.duration);setReady(video.readyState>=1&&!video.seeking);setMuted(video.muted)}
  const reset=()=>{if(video.readyState>=1&&Math.abs(video.currentTime)>.001)video.currentTime=0;refresh()}
  const update=()=>{const prefix=coverTimeline(current.current.saved.config,Number.isFinite(video.duration)?video.duration:current.current.length).prefix
   if(intro.current>=prefix)setTime(prefix+video.currentTime)
  }
  const animateOverlay=()=>{
   cancelAnimationFrame(mediaClock.current)
   const tick=()=>{
    if(!alive.current||video.paused||video.ended||current.current.saved.config.type!=='overlay')return
    update()
    if(video.currentTime<coverTimeline(current.current.saved.config,current.current.length).layer)mediaClock.current=requestAnimationFrame(tick)
   }
   tick()
  }
  const onPlay=()=>{if(!current.current.visible||current.current.pending||!current.current.url||intro.current<coverTimeline(current.current.saved.config,current.current.length).prefix){video.pause();return}setMediaPlaying(true);setNotice('');animateOverlay()}
  const onPause=()=>{cancelAnimationFrame(mediaClock.current);setMediaPlaying(false);update()}
  const onEnded=()=>{setMediaPlaying(false);update()}
  const onSeek=()=>{refresh();update();if(!video.paused)animateOverlay()}
  const onEmpty=()=>{setReady(false);setMediaPlaying(false)}
  video.addEventListener('loadedmetadata',reset);video.addEventListener('timeupdate',update)
  video.addEventListener('play',onPlay);video.addEventListener('pause',onPause);video.addEventListener('ended',onEnded)
  video.addEventListener('seeking',onSeek);video.addEventListener('seeked',onSeek);video.addEventListener('emptied',onEmpty);video.addEventListener('volumechange',refresh)
  reset()
  return()=>{alive.current=false;++epoch.current;cancelAnimationFrame(clock.current);cancelAnimationFrame(mediaClock.current);isIntroPlaying.current=false
   video.removeEventListener('loadedmetadata',reset);video.removeEventListener('timeupdate',update);video.removeEventListener('play',onPlay);video.removeEventListener('pause',onPause)
   video.removeEventListener('ended',onEnded);video.removeEventListener('seeking',onSeek);video.removeEventListener('seeked',onSeek);video.removeEventListener('emptied',onEmpty);video.removeEventListener('volumechange',refresh);video.pause()}
 },[saved.id,saved.revision,saved.designKey,saved.config.type,saved.config.duration,saved.config.transition,mediaSrc])
 useEffect(()=>{if(!visible||pending||!url)halt()},[visible,pending,url])
 const frame=coverFrame(saved.config,length,time)
 const playing=introPlaying||mediaPlaying
 const usable=!!url&&!pending&&visible
 return <>
  {portal&&url&&frame.visible&&createPortal(<img className="live-cover-layer" alt="" src={url} style={{opacity:frame.opacity,transform:'scale('+frame.scale+')'}}/>,portal)}
  <div className="live-cover-controls" aria-label="Full Video Preview">
   <div className="live-cover-transport">
    <button type="button" className="icon-btn" aria-label={playing?'Pause full preview':!ready?'Load full preview':'Play full preview'} disabled={!usable&&!playing} onClick={toggle}>{playing?<Pause size={19}/>:<Play size={19}/>}</button>
    <input type="range" min={0} max={Math.max(.01,timeline.total)} step={.01} value={Math.min(time,timeline.total)} aria-label="Full preview timeline" disabled={!usable||!ready} onChange={e=>seekTo(Number(e.target.value))}/>
    <small className="live-cover-time">{displayTime(time)} / {displayTime(timeline.total)}</small>
    <button type="button" className="icon-btn" aria-label={muted?'Unmute':'Mute'} onClick={()=>{const v=videoRef.current;if(v){v.muted=!v.muted;setMuted(v.muted)}}}>{muted?<VolumeX size={17}/>:<Volume2 size={17}/>}</button>
    <button type="button" className="icon-btn" aria-label="Close full preview" title="Kembali ke preview biasa" onClick={onExit}><X size={17}/></button>
   </div>
   {error?<div className="live-cover-status" role="alert"><small>{error}</small><button type="button" className="text-btn" onClick={retry}><RotateCcw size={13}/> Coba lagi</button></div>:
    <small role="status">{pending?'Menunggu Auto Save…':!url?'Memuat layer cover…':notice||(!ready?'Memuat video…':'Full preview · treatment final saat render')}</small>}
  </div>
 </>
}
