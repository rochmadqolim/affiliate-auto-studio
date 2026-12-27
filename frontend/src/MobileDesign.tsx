import {useEffect,useRef,useState,type PointerEvent} from 'react'
export type Point={x:number;y:number}
export type PositionTarget={label:string;point:Point;min:Point;max:Point;ready:boolean;preview:(p:Point)=>void;commit:(p:Point)=>void;cancel:()=>void;snap?:()=>((start:Point,next:Point)=>Point)}
export type RegisterPosition=(kind:'video'|'cover',targets:PositionTarget[])=>void
export const mobileQuery='(max-width:650px), (max-width:950px) and (pointer:coarse) and (max-height:600px)'
export function useMobileDesign(){
 const [mobile,setMobile]=useState(()=>window.matchMedia(mobileQuery).matches)
 useEffect(()=>{const mq=window.matchMedia(mobileQuery);const sync=()=>setMobile(mq.matches);mq.addEventListener('change',sync);return()=>mq.removeEventListener('change',sync)},[])
 return mobile
}
export function dragPoint(start:Point,dx:number,dy:number,width:number,height:number,min:Point,max:Point):Point{
 const axis=(v:number,lo:number,hi:number)=>Math.round(Math.max(lo,Math.min(hi,Math.abs(v-50)<=2?50:v))*100)/100
 return {x:axis(start.x+dx*100/Math.max(1,width),min.x,max.x),y:axis(start.y+dy*100/Math.max(1,height),min.y,max.y)}
}
// Coalesce expensive, non-persisting preview renders: one in flight and latest request only.
// Reset invalidates stale results without cancelling server work already in progress.
export function usePreviewQueue<T,R>(render:(v:T)=>Promise<R>,apply:(r:R)=>void,delay=150){
 const refs=useRef({render,apply});refs.current={render,apply}
 const state=useRef<{generation:number;pending?:{v:T;g:number};running:boolean;timer?:ReturnType<typeof setTimeout>;live:boolean}>({generation:0,running:false,live:true})
 function reset(){const s=state.current;s.generation++;s.pending=undefined;if(s.timer)clearTimeout(s.timer);s.timer=undefined}
 function pump(){const s=state.current;if(!s.live||s.running||s.timer||!s.pending)return;s.timer=setTimeout(async()=>{s.timer=undefined;const job=s.pending;s.pending=undefined;if(!job||!s.live)return;s.running=true;try{const result=await refs.current.render(job.v);if(s.live&&job.g===s.generation)refs.current.apply(result)}catch{/* final save retains existing error reporting */}finally{s.running=false;pump()}},delay)}
 function submit(v:T){const s=state.current;s.pending={v,g:s.generation};pump()}
 useEffect(()=>{state.current.live=true;return()=>{state.current.live=false;reset()}},[])
 return {submit,reset}
}
export function PositionSurface({target,onDragging}:{target:PositionTarget;onDragging:(v:boolean)=>void}){
 const gesture=useRef<{id:number;target:PositionTarget;p:Point;cx:number;cy:number;w:number;h:number;snap?:((start:Point,next:Point)=>Point)}|null>(null)
 const [point,setPoint]=useState<Point|null>(null)
 const cb=useRef(onDragging);cb.current=onDragging
 function stop(cancel:boolean){const g=gesture.current;if(!g)return;gesture.current=null;setPoint(null);if(cancel)g.target.cancel();else g.target.commit(g.p);cb.current(false)}
 useEffect(()=>()=>{const g=gesture.current;if(g){gesture.current=null;g.target.cancel();cb.current(false)}},[])
 function down(e:PointerEvent<HTMLDivElement>){if(!target.ready||gesture.current||e.button!==0)return;e.preventDefault();const r=e.currentTarget.getBoundingClientRect();gesture.current={id:e.pointerId,target,p:target.point,cx:e.clientX,cy:e.clientY,w:r.width,h:r.height,snap:target.snap?.()};e.currentTarget.setPointerCapture(e.pointerId);setPoint(target.point);cb.current(true)}
 function move(e:PointerEvent<HTMLDivElement>){const g=gesture.current;if(!g||g.id!==e.pointerId)return;e.preventDefault();g.p=dragPoint(g.target.point,e.clientX-g.cx,e.clientY-g.cy,g.w,g.h,g.target.min,g.target.max);if(g.snap)g.p=g.snap(g.target.point,g.p);setPoint(g.p);g.target.preview(g.p)}
 const p=point??target.point
 return <div className={'position-surface'+(!target.ready&&!gesture.current?' position-wait':'')} role="group" aria-label={'Drag '+target.label} onPointerDown={down} onPointerMove={move} onPointerUp={e=>{if(gesture.current?.id===e.pointerId)stop(false)}} onPointerCancel={e=>{if(gesture.current?.id===e.pointerId)stop(true)}} onLostPointerCapture={e=>{if(gesture.current?.id===e.pointerId)stop(true)}}>
 <div className="position-safe"/><i className={'position-guide vx'+(Math.abs(p.x-50)<.01?' snapped':'')}/><i className={'position-guide hy'+(Math.abs(p.y-50)<.01?' snapped':'')}/><span className="position-hint">{target.label}{!target.ready&&!gesture.current?' · Saving…':' · Drag'}</span>
 <span className="position-readout">{Math.round(p.x)}% · {Math.round(p.y)}%</span>
 </div>
}
