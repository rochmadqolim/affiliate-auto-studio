import {useCallback,useEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import {MonitorSmartphone,Laptop,Smartphone,Tablet,Monitor,LogOut,ShieldCheck,RefreshCw,X,AlertTriangle,LoaderCircle} from 'lucide-react'
import {ThemedSelect} from './Controls'

type Device={id:string;device:string;browser:string;ip:string;last_seen:number;active:boolean;current:boolean}
type SessionState={limit:number;used:number;now:number;devices?:Device[]}

function deviceHeaders():HeadersInit{
 // iPadOS desktop UA can resemble a Mac. Use a local UI hint, not a
 // fingerprint, hardware ID or trusted authentication attribute.
 return navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1?{'X-AAS-Device':'ipad'}:{}
}
function activity(device:Device,now:number){
 const age=Math.max(0,now-device.last_seen)
 if(device.active)return 'Aktif baru-baru ini'
 if(age<3600)return 'Terakhir aktif '+Math.max(1,Math.floor(age/60))+' menit lalu'
 if(age<86400)return 'Terakhir aktif '+Math.floor(age/3600)+' jam lalu'
 return 'Terakhir aktif '+Math.floor(age/86400)+' hari lalu'
}
function deviceIcon(name:string){
 return name==='iPad'?Tablet:name==='iPhone'||name==='Android'?Smartphone:name==='Windows'||name==='Mac / iPad'||name==='Linux'?Laptop:Monitor
}

export function DeviceManager(){
 const [open,setOpen]=useState(false)
 const [data,setData]=useState<SessionState|null>(null)
 const [error,setError]=useState('')
 const [pending,setPending]=useState(false)
 const [confirm,setConfirm]=useState<string|null>(null)
 const trigger=useRef<HTMLButtonElement>(null),dialog=useRef<HTMLDialogElement>(null)
 const inflight=useRef<AbortController|null>(null),generation=useRef(0),mutating=useRef(false)
 const fetchState=useCallback(async(details:boolean)=>{
  if(mutating.current||document.visibilityState!=='visible')return
  const seq=++generation.current
  inflight.current?.abort()
  const ac=new AbortController();inflight.current=ac
  try{
   const response=await fetch('/api/devices?details='+details,{headers:deviceHeaders(),cache:'no-store',signal:ac.signal})
   if(response.status===401){window.location.replace('/');return}
   if(!response.ok)throw Error('Status sesi tidak dapat dimuat.')
   const next:SessionState=await response.json()
   if(seq===generation.current&&!ac.signal.aborted){setData(next);setError('')}
  }catch(e){if(seq===generation.current&&!ac.signal.aborted)setError((e as Error).message)}
 },[])
 useEffect(()=>{
  const load=()=>void fetchState(open)
  load()
  const timer=window.setInterval(load,15000)
  document.addEventListener('visibilitychange',load)
  return()=>{window.clearInterval(timer);document.removeEventListener('visibilitychange',load);++generation.current;inflight.current?.abort()}
 },[open,fetchState])
 useEffect(()=>{
  if(!open)return
  const d=dialog.current
  if(d&&!d.open)d.showModal()
  return()=>{if(d?.open)d.close();trigger.current?.focus({preventScroll:true})}
 },[open])
 function close(){if(!mutating.current){setOpen(false);setConfirm(null)}}
 async function change(path:string,method:'PUT'|'DELETE',body?:{limit:number}){
  if(mutating.current)return
  mutating.current=true;setPending(true);setError('');setConfirm(null)
  ++generation.current;inflight.current?.abort()
  try{
   const res=await fetch('/api/devices'+path,{method,headers:{...deviceHeaders(),...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{}),cache:'no-store'})
   if(res.status===401){window.location.replace('/');return}
   const result=await res.json()
   if(!res.ok)throw Error(typeof result.detail==='string'?result.detail:'Perubahan sesi gagal.')
   setData(result as SessionState)
  }catch(e){setError((e as Error).message)}
  finally{mutating.current=false;setPending(false)}
 }
 const full=!!data&&data.used>=data.limit
 const devices=data?.devices
 const choices=Array.from({length:5},(_,i)=>i+1).filter(n=>n>=(data?.used??1)).map(n=>[String(n),n+' sesi'] as [string,string])
 return <>
  <button ref={trigger} className={'appearance-button device-trigger '+(full?'device-full':'')} type="button" aria-label={'Device Management'+(data?' · '+data.used+'/'+data.limit+' sesi':'')} title={error?'Status sesi belum dapat diperbarui':'Device Management · Secure Access'} aria-haspopup="dialog" aria-expanded={open} onClick={()=>setOpen(true)}><MonitorSmartphone size={17}/><span>{data&&!error?data.used+'/'+data.limit:'—'}</span></button>
  {createPortal(<dialog ref={dialog} className="device-dialog" aria-labelledby="device-manager-title" onCancel={e=>{e.preventDefault();close()}} onClick={e=>{if(e.target===dialog.current)close()}}>
   <div className="device-modal">
    <header className="storage-modal-header"><div><h2 id="device-manager-title"><MonitorSmartphone size={21}/> Device Management</h2><p>Kelola perangkat dan batas sesi Studio.</p></div><button className="icon-btn" aria-label="Tutup Device Management" disabled={pending} onClick={close}><X size={22}/></button></header>
    <div className="device-modal-content">
     {error&&<div className="notice danger" role="alert"><AlertTriangle size={16}/><div>{error}<button type="button" className="text-btn" disabled={pending} onClick={()=>void fetchState(true)}>Refresh</button></div></div>}
     {!data&&!error&&<div className="device-loading" role="status"><LoaderCircle className="spin" size={20}/> Memuat sesi…</div>}
     {data&&<section className="device-capacity">
      <div className="device-capacity-head"><div><small>Slot sesi terpakai</small><strong>{data.used}<span> / {data.limit}</span></strong></div><span className={'device-capacity-status '+(full?'full':'')}>{full?'Penuh':data.limit-data.used+' tersedia'}</span></div>
      <div className="device-meter" aria-label={data.used+' dari '+data.limit+' slot'}><i className={full?'full':''} style={{width:Math.min(100,data.used/Math.max(1,data.limit)*100)+'%'}}/></div>
      <div className="device-limit-row"><label>Batas sesi</label>{choices.length?<ThemedSelect label="Batas sesi" hideLabel value={String(data.limit)} options={choices} disabled={pending||!devices} onChange={v=>{if(Number(v)!==data.limit)void change('/limit','PUT',{limit:Number(v)})}}/>:<strong>Disconnect sesi dahulu</strong>}</div>
      {full&&<small>Login baru ditolak. Sesi yang sudah terhubung tetap aktif.</small>}
     </section>}
     <div className="device-list-heading"><h3>Perangkat terhubung</h3><button className="text-btn" disabled={pending} onClick={()=>void fetchState(true)}><RefreshCw size={14}/> Refresh</button></div>
     {data&&!devices&&!error&&<div className="device-loading" role="status"><LoaderCircle className="spin" size={18}/> Memuat detail…</div>}
     {devices?.map(device=>{const Icon=deviceIcon(device.device);return <section className="device-row" key={device.id}>
      <div className="device-row-main"><span className="device-icon"><Icon size={23}/></span><div className="device-row-details"><div className="device-name"><strong>{device.device}</strong>{device.current&&<span className="device-current">Perangkat ini</span>}</div><small>{device.browser}{device.ip?' · '+device.ip:''}</small><small className="device-activity"><i className={device.active?'active':''}/>{activity(device,data!.now)}</small></div>
       {!device.current&&<button type="button" className="icon-btn device-disconnect" title="Disconnect sesi" aria-label={'Disconnect '+device.device+' · '+device.browser+' · '+device.ip} disabled={pending} onClick={()=>setConfirm(device.id)}><LogOut size={18}/></button>}
      </div>
      {confirm===device.id&&<div className="device-confirm" role="group" aria-label="Konfirmasi disconnect"><strong>Putuskan sesi {device.device}?</strong><small>Perangkat ini harus login kembali. Project yang sedang diproses di laptop tetap berjalan.</small><div><button className="secondary" disabled={pending} onClick={()=>setConfirm(null)}>Batal</button><button className="delete-confirm" disabled={pending} onClick={()=>void change('/'+encodeURIComponent(device.id),'DELETE')}>Disconnect</button></div></div>}
     </section>})}
     <p className="device-note">Satu browser = satu sesi. Status aktif mengacu pada permintaan terakhir (sekitar 2 menit), bukan koneksi fisik. Sesi tidak aktif tetap memakai slot hingga logout, disconnect, kedaluwarsa, atau server direstart.</p>
    </div>
    <footer className="device-modal-footer"><a className="text-btn" href="/auth/account" target="_blank" rel="noopener noreferrer"><ShieldCheck size={15}/> Secure Access</a><button className="primary" disabled={pending} onClick={close}>Done</button></footer>
   </div>
  </dialog>,document.body)}
 </>
}
