export type VideoCover={enabled:boolean;type:'static'|'motion'|'overlay';duration:number;transition:'cut'|'fade'}
export const DEFAULT_VIDEO_COVER:VideoCover={enabled:false,type:'overlay',duration:1.5,transition:'cut'}
export type SavedCover={id:string;revision:number;config:VideoCover;designKey:string;picture:string}
const clamp=(v:number,min:number,max:number)=>Math.min(max,Math.max(min,Number.isFinite(v)?v:min))
export function coverTimeline(config:VideoCover,mediaDuration:number){
 const video=Math.max(0,Number.isFinite(mediaDuration)?mediaDuration:0)
 const cover=config.enabled?Math.round(clamp(config.duration,.5,3)*30)/30:0
 const prefix=config.type==='overlay'?0:cover
 const layer=config.type==='overlay'?Math.min(video,cover):cover
 return {video,prefix,layer,total:video+prefix}
}
export function coverSeek(config:VideoCover,mediaDuration:number,t:number){
 const {prefix,total}=coverTimeline(config,mediaDuration),time=clamp(t,0,total)
 return {time,mediaTime:Math.max(0,time-prefix),introTime:Math.min(prefix,time),inIntro:time<prefix}
}
export function coverFrame(config:VideoCover,mediaDuration:number,time:number){
 const {layer}=coverTimeline(config,mediaDuration)
 const t=clamp(time,0,Number.MAX_SAFE_INTEGER)
 const visible=layer>0&&t<layer
 const fade=config.transition==='fade'?Math.min(.3,layer):0
 return {visible,opacity:!visible?0:fade?clamp((layer-t)/fade,0,1):1,
  scale:config.type==='motion'&&layer>0?1+.06*clamp(Math.floor(t*30)/Math.max(1,Math.round(layer*30)-1),0,1):1}
}
export function layerKey(saved:SavedCover,mediaVersion:string){
 return JSON.stringify([saved.id,mediaVersion,saved.config.type==='overlay'?'overlay':'cover',saved.designKey])
}
