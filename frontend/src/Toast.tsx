import {createContext,useCallback,useContext,useEffect,useRef,useState,type ReactNode} from 'react'
import {createPortal} from 'react-dom'
import {AlertCircle,AlertTriangle,CheckCircle2,Info,X} from 'lucide-react'
import {addToast,remainingTime,TOAST_MS,type Toast,type ToastType} from './toastState'

type Notify=(type:ToastType,message:string)=>void
const ToastContext=createContext<Notify>(()=>{})
export const useToast=()=>useContext(ToastContext)
const icons={success:CheckCircle2,info:Info,warning:AlertTriangle,error:AlertCircle}
const labels={success:'Berhasil',info:'Informasi',warning:'Perhatian',error:'Terjadi kesalahan'}
function ToastItem({item,dismiss}:{item:Toast;dismiss:(id:number)=>void}){
 const duration=TOAST_MS[item.type]
 const remaining=useRef(duration)
 const [hover,setHover]=useState(false),[focus,setFocus]=useState(false)
 const paused=hover||focus
 useEffect(()=>{
  if(!duration||paused)return
  const start=performance.now()
  const timer=window.setTimeout(()=>dismiss(item.id),remaining.current)
  return()=>{window.clearTimeout(timer);remaining.current=remainingTime(remaining.current,start,performance.now())}
 },[duration,paused,dismiss,item.id])
 const Icon=icons[item.type]
 return <div className={'toast toast-'+item.type} onMouseEnter={()=>setHover(true)} onMouseLeave={()=>setHover(false)} onFocus={()=>setFocus(true)} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setFocus(false)}}>
  <div className="toast-body">
   <Icon className="toast-icon" size={20}/>
   <div className="toast-message" role={item.type==='error'?'alert':'status'} aria-atomic="true"><strong>{labels[item.type]}</strong><span>{item.message}</span></div>
   <button className="toast-close icon-btn" type="button" aria-label="Tutup notifikasi" title="Tutup notifikasi" onClick={()=>dismiss(item.id)}><X size={16}/></button>
  </div>
  {duration>0&&<div className="toast-track" aria-hidden="true"><div className="toast-countdown" style={{animationDuration:duration+'ms',animationPlayState:paused?'paused':'running'}}/></div>}
 </div>
}
export function ToastProvider({children}:{children:ReactNode}){
 const [items,setItems]=useState<Toast[]>([])
 const seq=useRef(0)
 const notify=useCallback<Notify>((type,message)=>{
  const item={id:++seq.current,type,message}
  setItems(old=>addToast(old,item))
 },[])
 const dismiss=useCallback((id:number)=>setItems(old=>old.filter(x=>x.id!==id)),[])
 return <ToastContext.Provider value={notify}>{children}{createPortal(<section className="toast-stack" aria-label="Notifikasi">{items.map(item=><ToastItem key={item.id} item={item} dismiss={dismiss}/>)}</section>,document.body)}</ToastContext.Provider>
}
