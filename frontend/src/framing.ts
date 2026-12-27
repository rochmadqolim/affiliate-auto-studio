export type Framing={scale:number;x:number;y:number}
export const DEFAULT_FRAMING:Framing={scale:100,x:0,y:0}
const clamp=(v:number,a:number,b:number)=>Math.max(a,Math.min(b,v))
export function normalizeFraming(v:Framing=DEFAULT_FRAMING):Framing{
 const scale=clamp(Math.round(v.scale),100,150),limit=(scale-100)/2
 return {scale,x:clamp(v.x,-limit,limit)||0,y:clamp(v.y,-limit,limit)||0}
}
export function positionFraming(f:Framing,axis:'x'|'y',value:number):Framing{
 return normalizeFraming({...f,[axis]:value,scale:Math.max(f.scale,Math.ceil(100+2*Math.abs(value)))})
}
const evenRound=(v:number)=>{const base=Math.floor(v);return 2*(v-base===.5?base+(base%2):Math.round(v))}
export function framingGeometry(f:Framing){
 const s=Math.ceil(f.scale*60/100)/60,w=Math.round(1080*s),h=Math.round(1920*s)
 const x=clamp(evenRound(((w-1080)/2-f.x*1080/100)/2),0,w-1080)
 const y=clamp(evenRound(((h-1920)/2-f.y*1920/100)/2),0,h-1920)
 return {w,h,x,y,scale:s}
}
export function framingTransform(f:Framing){
 const {w,h,x,y,scale}=framingGeometry(f)
 return `translate(${100*((w-1080)/2-x)/1080}%, ${100*((h-1920)/2-y)/1920}%) scale(${scale})`
}
export type Bounds={left:number;right:number;top:number;bottom:number}
// Conservative estimates from the normal Shopee screenshot, normalized to video.
export const SAFE={left:5,right:83,top:13,bottom:82}
export const TEMP={left:67,right:100,top:14,bottom:30}
export function zoneStatus(b:Bounds|null){
 if(!b)return 'idle'
 if(b.left<SAFE.left||b.right>SAFE.right||b.top<SAFE.top||b.bottom>SAFE.bottom)return 'danger'
 if(b.right>TEMP.left&&b.left<TEMP.right&&b.bottom>TEMP.top&&b.top<TEMP.bottom)return 'warning'
 return 'safe'
}
export function snapSubtitle(start:{x:number;y:number},next:{x:number;y:number},bounds:Bounds|null){
 if(!bounds)return next
 const snap=(delta:number,low:number,high:number)=>{
  const choices=[low,high].filter(n=>Math.abs(n)>.55&&Math.abs(n-delta)<=2).sort((a,b)=>Math.abs(a-delta)-Math.abs(b-delta))
  return choices[0]??delta
 }
 return {x:clamp(Math.round(start.x+(next.x===start.x?0:snap(next.x-start.x,SAFE.left-bounds.left,SAFE.right-bounds.right))),10,90),
         y:clamp(Math.round(start.y+(next.y===start.y?0:snap(next.y-start.y,SAFE.top-bounds.top,SAFE.bottom-bounds.bottom))),10,90)}
}
