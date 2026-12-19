import {useEffect,useMemo,useRef,useState} from 'react'
import {loadFonts} from './SmartThumbnail'
import {activeEvents,frameFor,parseAss, type Event, type Run} from './assOverlay'
export type OverlayData={revision:number;visual_revision:number;ass:string}
function drawEvent(ctx:CanvasRenderingContext2D,e:Event,time:number){
 const f=frameFor(e,time),s=e.style
 ctx.save();ctx.globalAlpha=f.opacity;ctx.translate(f.x,f.y);ctx.scale(f.scale,f.scale)
 if(e.drawing){const n=e.drawing,c=e.runs[0]?.color;if(c){ctx.globalAlpha=f.opacity*c.opacity;ctx.fillStyle=c.fill;ctx.beginPath();ctx.moveTo(n[0],n[1]);for(let i=2;i<n.length;i+=2)ctx.lineTo(n[i],n[i+1]);ctx.closePath();ctx.fill()}ctx.restore();return}
 ctx.font=`${s.italic?'italic ':''}${s.bold?'bold ':''}${e.size}px "${s.font}", Arial, sans-serif`
 ctx.textBaseline='top';ctx.lineJoin='round'
 const lines:Run[][]=[[]]
 for(const r of e.runs){const split=r.text.split('\n');split.forEach((text,i)=>{if(i)lines.push([]);if(text)lines[lines.length-1].push({...r,text})})}
 const step=e.size*1.23, total=lines.length*step
 let y=e.align<=3?-total:e.align<=6?-total/2:0
 for(const line of lines){
  const width=line.reduce((w,r)=>w+ctx.measureText(r.text).width,0)
  let x=e.align%3===1?0:e.align%3===2?-width/2:-width
  if(s.border===3){ctx.globalAlpha=f.opacity*s.outline.opacity;ctx.fillStyle=s.outline.fill;const pad=Math.max(s.stroke,3);ctx.fillRect(x-pad,y-pad,width+pad*2,step+pad*2)}
  for(const r of line){
   const w=ctx.measureText(r.text).width
   if(!e.invisible&&r.color.opacity>0){
    ctx.globalAlpha=f.opacity*r.color.opacity
    if(s.shadow&&s.border!==3){ctx.fillStyle=s.back.fill;ctx.globalAlpha=f.opacity*s.back.opacity;ctx.fillText(r.text,x+s.shadow,y+s.shadow);ctx.globalAlpha=f.opacity*r.color.opacity}
    if(r.stroke&&s.border!==3){ctx.lineWidth=r.stroke*2;ctx.strokeStyle=s.outline.fill;ctx.strokeText(r.text,x,y)}
    ctx.fillStyle=r.color.fill;ctx.fillText(r.text,x,y)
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
 useEffect(()=>{let live=true;void loadFonts().then(()=>{if(live)setFontTick(t=>t+1)});return()=>{live=false}},[ass])
 useEffect(()=>{
  const canvas=ref.current;if(!canvas)return
  const ctx=canvas.getContext('2d');if(!ctx)return
  ctx.clearRect(0,0,1080,1920)
  for(const e of activeEvents(events,time))drawEvent(ctx,e,time)
 },[events,time,fontTick])
 return <div className="realtime-subtitle" aria-hidden="true"><canvas ref={ref} width={1080} height={1920}/></div>
}
