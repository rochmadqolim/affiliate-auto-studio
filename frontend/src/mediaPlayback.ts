// Browser metadata only. Unsupported containers still get authoritative
// server-side validation; do not read the entire upload into a JS buffer.
export const MAX_SOURCE_SECONDS=60
export function checkDuration(file:File,signal:AbortSignal):Promise<number|null>{
  if(signal.aborted)return Promise.resolve(null)
  return new Promise(resolve=>{
    const media=document.createElement('video')
    const url=URL.createObjectURL(file)
    let done=false
    const finish=(value:number|null)=>{
      if(done)return
      done=true
      clearTimeout(timer)
      signal.removeEventListener('abort',abort)
      media.onloadedmetadata=null;media.onerror=null
      media.removeAttribute('src');media.load()
      URL.revokeObjectURL(url)
      resolve(value)
    }
    const abort=()=>finish(null)
    const timer=window.setTimeout(abort,8000)
    signal.addEventListener('abort',abort,{once:true})
    media.preload='metadata'
    media.onloadedmetadata=()=>finish(Number.isFinite(media.duration)&&media.duration>0?media.duration:null)
    media.onerror=abort
    media.src=url
  })
}
export function durationAllowed(seconds:number|null){return seconds===null||seconds<=MAX_SOURCE_SECONDS}
export function canSwitchProxy({current,preferred,failed,visible,paused,seeking,ready,blocked}:{current:string;preferred:string;failed:boolean;visible:boolean;paused:boolean;seeking:boolean;ready:boolean;blocked:boolean}){
  return current==='prepared.mp4'&&preferred!=='prepared.mp4'&&!failed&&visible&&paused&&!seeking&&ready&&!blocked
}
