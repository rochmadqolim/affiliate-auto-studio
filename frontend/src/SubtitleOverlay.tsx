import type {Bounds} from './framing'
import {memo,useEffect,useMemo,useRef,type RefObject} from 'react'
import {loadFonts} from './SmartThumbnail'
let fontPromise:Promise<void>|null=null
export function loadStudioFonts(){return fontPromise??=(fetch('/api/subtitle-studio/catalog').then(r=>{if(!r.ok)throw Error('Font catalog unavailable');return r.json()}).then(async d=>{await Promise.all(d.fonts.map(async(f:{effective:string;file:string;weight:string})=>{const face=new FontFace(f.effective,'url(/api/subtitle-studio/fonts/'+encodeURIComponent(f.file)+')',{weight:f.weight==='bold'?'700':'400'});await face.load();document.fonts.add(face)}))}).catch(e=>{fontPromise=null;throw e}))}
import {activeEvents,frameFor,parseAss, type Event, type Run} from './assOverlay'
export type OverlayData={revision:number;visual_revision:number;ass:string}
function drawEvent(ctx:CanvasRenderingContext2D,e:Event,time:number){
 const f=frameFor(e,time),s=e.style
 ctx.save();ctx.globalAlpha=f.opacity;ctx.translate(f.x,f.y);ctx.scale(f.scale,f.scale)
 if(e.drawing){const n=e.drawing,c=e.runs[0]?.color;if(c){ctx.globalAlpha=f.opacity*c.opacity;ctx.fillStyle=c.fill;ctx.beginPath();ctx.moveTo(n[0],n[1]);for(let i=2;i<n.length;i+=2)ctx.lineTo(n[i],n[i+1]);ctx.closePath();ctx.fill()}ctx.restore();return}
 ctx.font=`${s.italic?'italic ':''}${s.bold?'bold ':''}${(e.size/(s.studio?s.studioFactor??1:1))}px "${s.font}", Arial, sans-serif`
 ctx.textBaseline=s.studio?'middle':'top';ctx.lineJoin=s.studio?'miter':'round';ctx.miterLimit=4
 if(e.blur){const pixelScale=s.studio?Math.abs(ctx.getTransform().a):1;if(s.name!=='StudioShadow'){ctx.shadowColor=e.runs[0]?.color.fill??s.outline.fill;ctx.shadowBlur=e.blur*2*pixelScale}ctx.filter='blur('+e.blur/2*pixelScale+'px)'}
 const space=s.studio?(s.spacing??0):0
 const widthOf=(t:string)=>ctx.measureText(t).width+Math.max(0,Array.from(t).length-1)*space
 const paint=(t:string,x:number,y:number,stroke:boolean)=>{const draw=stroke?ctx.strokeText.bind(ctx):ctx.fillText.bind(ctx);if(!space){draw(t,x,y);return}let dx=x;for(const ch of Array.from(t)){draw(ch,dx,y);dx+=ctx.measureText(ch).width+space}}
 const lines:Run[][]=[[]]
 for(const r of e.runs){const split=r.text.split('\n');split.forEach((text,i)=>{if(i)lines.push([]);if(text)lines[lines.length-1].push({...r,text})})}
 const step=e.size*1.23, total=lines.length*step
 let y=s.studio&&e.align===5?0:e.align<=3?-total:e.align<=6?-total/2:0
 for(const line of lines){
  const width=line.reduce((w,r)=>w+widthOf(r.text),0)
  let x=e.align%3===1?0:e.align%3===2?-width/2:-width
  if(s.border===3){ctx.globalAlpha=f.opacity*s.outline.opacity;ctx.fillStyle=s.outline.fill;const pad=Math.max(s.stroke,3);ctx.fillRect(x-pad,y-pad,width+pad*2,step+pad*2)}
  for(const r of line){
   const w=widthOf(r.text)
   if(!e.invisible&&r.color.opacity>0){
    ctx.globalAlpha=f.opacity*r.color.opacity
    if(s.shadow&&s.border!==3){ctx.fillStyle=s.back.fill;ctx.globalAlpha=f.opacity*s.back.opacity;ctx.fillText(r.text,x+s.shadow,y+s.shadow);ctx.globalAlpha=f.opacity*r.color.opacity}
    if(r.stroke&&s.border!==3){ctx.lineWidth=r.stroke*2;ctx.strokeStyle=s.outline.fill;paint(r.text,x,y,true)}
    ctx.fillStyle=r.color.fill;paint(r.text,x,y,false)
   }
   x+=w
  }
  y+=step
 }
 ctx.restore()
}
// Cache only the soft layer. The sharp fill and dual-layer stroke still draw
// directly from the shared ASS events. The final libass export is unchanged.
type Sprite={canvas:HTMLCanvasElement;w:number;h:number;pixels:number}
class SoftLayerCache {
 private entries=new Map<string,Sprite>()
 private pixels=0
 clear(){this.entries.clear();this.pixels=0}
 draw(ctx:CanvasRenderingContext2D,e:Event,t:number){
  if(!e.blur||!['StudioGlow','StudioShadow'].includes(e.style.name)||e.runs.length!==1){drawEvent(ctx,e,t);return}
  const r=e.runs[0],s=e.style,glow=s.name==='StudioGlow'
  const scale=Math.max(.35,Math.min(1,Math.abs(ctx.getTransform().a)))
  // Fixed halo radius; pulse uses the ASS opacity rather than rerasterizing blur.
  const blur=glow?10:e.blur,stroke=glow?6:r.stroke
  const key=JSON.stringify([s.name,s.font,s.bold,s.italic,s.spacing,e.size,s.studioFactor,r.text,r.color.fill,stroke,blur,Math.round(scale*100)])
  let sprite=this.entries.get(key)
  if(!sprite){
   ctx.save()
   ctx.font=`${s.italic?'italic ':''}${s.bold?'bold ':''}${e.size/(s.studioFactor??1)}px "${s.font}", Arial, sans-serif`
   const width=ctx.measureText(r.text).width+Math.max(0,Array.from(r.text).length-1)*Math.max(0,s.spacing??0)
   ctx.restore()
   const w=Math.ceil(width+112),h=Math.ceil(e.size*1.65+112)
   // Fall back to normal drawing for pathological/custom-font giant glyphs.
   if(w>1600||h>700){drawEvent(ctx,e,t);return}
   const canvas=document.createElement('canvas')
   canvas.width=Math.max(1,Math.ceil(w*scale));canvas.height=Math.max(1,Math.ceil(h*scale))
   const image=canvas.getContext('2d')
   if(!image){drawEvent(ctx,e,t);return}
   image.setTransform(canvas.width/w,0,0,canvas.height/h,0,0)
   drawEvent(image,{...e,x:w/2,y:h/2,scale:1,transforms:[],blur,runs:[{...r,stroke,color:{...r.color,opacity:1}}]},t)
   sprite={canvas,w,h,pixels:canvas.width*canvas.height}
   // Bounded LRU: about 12 MB uncompressed pixels per cache at most.
   while(this.entries.size&&(this.entries.size>=96||this.pixels+sprite.pixels>3_000_000)){
    const oldest=this.entries.keys().next().value!
    this.pixels-=this.entries.get(oldest)!.pixels;this.entries.delete(oldest)
   }
   this.entries.set(key,sprite);this.pixels+=sprite.pixels
  }else{this.entries.delete(key);this.entries.set(key,sprite)}
  const f=frameFor(e,t)
  ctx.save();ctx.globalAlpha=f.opacity*r.color.opacity
  ctx.translate(f.x,f.y);ctx.scale(f.scale,f.scale)
  ctx.drawImage(sprite.canvas,-sprite.w/2,-sprite.h/2,sprite.w,sprite.h);ctx.restore()
 }
}
// Estimate the full painted bounds in the same coordinate system as ASS.
export function paintedBounds(ctx:CanvasRenderingContext2D,events:Event[],time:number):Bounds|null{
 let l=Infinity,r=-Infinity,t=Infinity,b=-Infinity
 for(const e of events){
  const f=frameFor(e,time),s=e.style
  if(f.opacity<=0||e.invisible)continue
  ctx.save()
  const add=(x:number,y:number,w:number,h:number,pad=0)=>{
   l=Math.min(l,f.x+(x-pad)*f.scale);r=Math.max(r,f.x+(x+w+pad)*f.scale)
   t=Math.min(t,f.y+(y-pad)*f.scale);b=Math.max(b,f.y+(y+h+pad)*f.scale)
  }
  if(e.drawing){
   const xs=e.drawing.filter((_,i)=>i%2===0),ys=e.drawing.filter((_,i)=>i%2===1)
   add(Math.min(...xs),Math.min(...ys),Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))
  }else{
   ctx.font=`${s.italic?'italic ':''}${s.bold?'bold ':''}${e.size/(s.studio?s.studioFactor??1:1)}px "${s.font}", Arial, sans-serif`
   ctx.textBaseline=s.studio?'middle':'top'
   const lines:Run[][]=[[]],space=s.studio?s.spacing??0:0
   for(const run of e.runs)run.text.split('\n').forEach((text,i)=>{if(i)lines.push([]);if(text)lines[lines.length-1].push({...run,text})})
   const widthOf=(text:string)=>ctx.measureText(text).width+Math.max(0,Array.from(text).length-1)*space
   const step=e.size*1.23,total=lines.length*step
   let y=s.studio&&e.align===5?0:e.align<=3?-total:e.align<=6?-total/2:0
   for(const line of lines){
    const width=line.reduce((w,run)=>w+widthOf(run.text),0)
    let x=e.align%3===1?0:e.align%3===2?-width/2:-width
    if(s.border===3)add(x,y,width,step,Math.max(3,s.stroke))
    for(const run of line){
     const m=ctx.measureText(run.text)
     if(run.color.opacity>0){
      const pad=Math.max(run.stroke,s.shadow,0)+(e.blur??0)*2
      const left=Math.min(0,-(m.actualBoundingBoxLeft||0)),right=Math.max(widthOf(run.text),m.actualBoundingBoxRight||0)
      const ascent=Number.isFinite(m.actualBoundingBoxAscent)?m.actualBoundingBoxAscent:e.size*.7
      const descent=Number.isFinite(m.actualBoundingBoxDescent)?m.actualBoundingBoxDescent:e.size*.3
      add(x+left,y-ascent,right-left,ascent+descent,pad)
     }
     x+=widthOf(run.text)
    }
    y+=step
   }
  }
  ctx.restore()
 }
 if(!Number.isFinite(l))return null
 const q=(v:number)=>Math.round(v*10)/10
 return {left:q(l/10.8),right:q(r/10.8),top:q(t/19.2),bottom:q(b/19.2)}
}
const same=(a:Event[],b:Event[])=>a.length===b.length&&a.every((e,i)=>e===b[i])

export const SubtitleOverlay=memo(function SubtitleOverlay({ass,videoRef,onBounds}:{ass:string;videoRef:RefObject<HTMLVideoElement|null>;onBounds?:(b:Bounds|null)=>void}){
 const events=useMemo(()=>parseAss(ass),[ass]),ref=useRef<HTMLCanvasElement>(null)
 useEffect(()=>{
  const node=ref.current,media=videoRef.current;if(!node||!media)return
  const context=node.getContext('2d');if(!context)return
  const canvas=node,video=media,ctx=context
  const cache=new SoftLayerCache()
  let disposed=false,frame=0,lastTime=-Infinity,lastRegular:Event[]=[],lastAll:Event[]=[]
  let lastPaint=-Infinity,lastBounds=-Infinity
  function render(t:number,force=false){
   if(disposed||!Number.isFinite(t))return
   const active=activeEvents(events,t),regular=active.filter(e=>e.style.name!=='StudioGlow')
   const changed=!same(regular,lastRegular)
   const motion=regular.some(e=>e.transforms.length||e.move||e.fade)
   const glow=active.some(e=>e.style.name==='StudioGlow')
   const interval=motion?1/30:glow?1/15:0
   const since=Math.abs(t-lastTime)
   // Word boundaries repaint immediately, even between glow pulse frames.
   if(!force&&!changed){
    if(!motion&&!glow&&same(active,lastAll))return
    if(interval&&since<interval-.003)return
   }
   lastTime=t;lastRegular=regular;lastAll=active;lastPaint=performance.now()
   ctx.setTransform(canvas.width/1080,0,0,canvas.height/1920,0,0)
   ctx.clearRect(0,0,1080,1920)
   for(const e of active)cache.draw(ctx,e,t)
   if(onBounds&&(force||changed||Math.abs(t-lastBounds)>.10)){lastBounds=t;onBounds(paintedBounds(ctx,active,t))}
  }
  function resize(){
   const rect=canvas.getBoundingClientRect()
   const w=Math.max(1,Math.min(1080,Math.round(Math.min(rect.width,rect.height*9/16)*Math.min(2,window.devicePixelRatio||1))))
   const h=Math.max(1,Math.round(w*16/9))
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;cache.clear()}
   render(video.currentTime,true)
  }
  function tick(){
   if(disposed||video.paused||video.ended)return
   // Separate from React's review clock; read the real media time.
   if(performance.now()-lastPaint>=13)render(video.currentTime)
   frame=requestAnimationFrame(tick)
  }
  function start(){cancelAnimationFrame(frame);render(video.currentTime,true);frame=requestAnimationFrame(tick)}
  function stop(){cancelAnimationFrame(frame);render(video.currentTime,true)}
  function seek(){render(video.currentTime,true)}
  const ro=new ResizeObserver(resize);ro.observe(canvas)
  video.addEventListener('play',start);video.addEventListener('pause',stop);video.addEventListener('ended',stop)
  video.addEventListener('seeked',seek);video.addEventListener('seeking',seek);video.addEventListener('loadedmetadata',seek)
  resize()
  void Promise.all([loadFonts(),ass.includes('Style: Studio,')?loadStudioFonts():Promise.resolve()]).then(()=>{if(!disposed){cache.clear();resize()}}).catch(()=>{})
  if(!video.paused&&!video.ended)start()
  return()=>{disposed=true;onBounds?.(null);cancelAnimationFrame(frame);ro.disconnect();cache.clear();video.removeEventListener('play',start);video.removeEventListener('pause',stop);video.removeEventListener('ended',stop);video.removeEventListener('seeked',seek);video.removeEventListener('seeking',seek);video.removeEventListener('loadedmetadata',seek)}
 },[ass,events,videoRef,onBounds])
 return <div className="realtime-subtitle" aria-hidden="true"><canvas ref={ref} width={270} height={480}/></div>
})

export const SubtitleSample=memo(function SubtitleSample({ass,y,active}:{ass:string;y:number;active:boolean}){
 const ref=useRef<HTMLCanvasElement>(null),events=useMemo(()=>parseAss(ass),[ass])
 useEffect(()=>{let cancelled=false,frame=0;const canvas=ref.current;if(!canvas)return;const ctx=canvas.getContext('2d');if(!ctx)return
 const cache=new SoftLayerCache();let last=-100;const start=performance.now()
 const draw=(now:number)=>{if(cancelled)return;if(now-last>=66){last=now;const t=active?(now-start)/1000%3.6:.28;ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,480,144);ctx.setTransform(480/1080,0,0,480/1080,0,72-y*19.2*480/1080);for(const e of activeEvents(events,t))cache.draw(ctx,e,t)}if(active)frame=requestAnimationFrame(draw)}
 void loadStudioFonts().then(()=>{if(!cancelled)frame=requestAnimationFrame(draw)}).catch(()=>{})
 return()=>{cancelled=true;cancelAnimationFrame(frame);cache.clear()}
 },[ass,y,active,events])
 return <canvas className="studio-sample" ref={ref} width={480} height={144} data-animating={active?'true':'false'} aria-hidden="true"/>
})
