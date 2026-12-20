import {useEffect,useMemo,useRef,useState} from 'react'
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
 if(e.blur){ctx.shadowColor=e.runs[0]?.color.fill??s.outline.fill;ctx.shadowBlur=e.blur*2;ctx.filter='blur('+e.blur/2+'px)'}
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
export function SubtitleOverlay({ass,time}:{ass:string;time:number}){
 const events=useMemo(()=>parseAss(ass),[ass]),ref=useRef<HTMLCanvasElement>(null)
 const [fontTick,setFontTick]=useState(0)
 useEffect(()=>{let live=true;void Promise.all([loadFonts(),ass.includes('Style: Studio,')?loadStudioFonts():Promise.resolve()]).then(()=>{if(live)setFontTick(t=>t+1)}).catch(()=>{});return()=>{live=false}},[ass])
 useEffect(()=>{
  const canvas=ref.current;if(!canvas)return
  const ctx=canvas.getContext('2d');if(!ctx)return
  ctx.clearRect(0,0,1080,1920)
  for(const e of activeEvents(events,time))drawEvent(ctx,e,time)
 },[events,time,fontTick])
 return <div className="realtime-subtitle" aria-hidden="true"><canvas ref={ref} width={1080} height={1920}/></div>
}

export function SubtitleSample({ass,y,active}:{ass:string;y:number;active:boolean}){
 const ref=useRef<HTMLCanvasElement>(null),events=useMemo(()=>parseAss(ass),[ass])
 useEffect(()=>{let cancelled=false,frame=0;const canvas=ref.current;if(!canvas)return;const ctx=canvas.getContext('2d');if(!ctx)return
 let last=-100;const start=performance.now();const draw=(now:number)=>{if(cancelled)return;if(now-last>=33){last=now;ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,480,144);ctx.setTransform(480/1080,0,0,480/1080,0,72-y*19.2*480/1080);for(const e of activeEvents(events,active?(now-start)/1000%3.6:.28))drawEvent(ctx,e,active?(now-start)/1000%3.6:.28)}if(active)frame=requestAnimationFrame(draw)}
 void loadStudioFonts().then(()=>{if(!cancelled)frame=requestAnimationFrame(draw)}).catch(()=>{})
 return()=>{cancelled=true;cancelAnimationFrame(frame)}
 },[ass,y,active,events])
 return <canvas className="studio-sample" ref={ref} width={480} height={144} aria-hidden="true"/>
}
