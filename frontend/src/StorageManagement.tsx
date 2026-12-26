import {ThemedSelect,ToggleSwitch} from './Controls'
import React,{useEffect,useRef,useState} from 'react'
import {HardDrive,History,Pin,PinOff,Trash2,X,Film,ChevronDown,RefreshCw,Folder,Archive,Search,ArrowUp,ArrowDown} from 'lucide-react'
export type Filter='all'|'pinned'|'soon'|'expired'
export type Policy={enabled:boolean;completed_days:number;unfinished_days:number;log_days:number;cache_hours:number;limit_bytes:number}
export type Meta={pinned:boolean;active:boolean;expires_at:number;state:string;bytes:number}
type Result={deleted:number;bytes:number;errors:string[];at:number}
export type StorageInfo={policy:Policy;categories:Record<string,number>;total_bytes:number;percent:number|null;disk_total:number;disk_free:number;minimum_free:number;projects:Record<string,Meta>;counts:Record<Filter,number>;last_cleanup:Result|null;next_cleanup:number;grace_until:number}
type Preview={_token:string}&Record<"projects"|"cache"|"logs"|"temp",{count:number;bytes:number}>
type LegacyPreview={count:number;bytes:number;token:string;blocked:boolean;boolean_count?:number;skipped?:{name:string;reason:string}[]}
type LegacyResult={deleted:number;bytes:number;errors:string[]}
type CleanupKind="projects"|"cache"|"logs"|"temp"
export const bytes=(n:number)=>n>=1024**3?(n/1024**3).toFixed(2)+' GB':n>=1024**2?(n/1024**2).toFixed(1)+' MB':n>=1024?Math.round(n/1024)+' KB':n+' B'
export const date=(n:number)=>n?new Date(n*1000).toLocaleString('id-ID',{dateStyle:'medium',timeStyle:'short'}):'—'
export async function storageApi<T>(path:string,method='GET',body?:unknown):Promise<T>{
 const res=await fetch('/api'+path,{method,...(body!==undefined?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})})
 const data=await res.json();if(!res.ok)throw new Error(typeof data.detail==='string'?data.detail:'Permintaan gagal.');return data
}
const groups=[
 {name:'Project Data',icon:Folder,keys:['projects','outputs']},
 {name:'System Data',icon:HardDrive,keys:['application','database','models','fonts','application_backups','backups']},
 {name:'Cache & Logs',icon:Archive,keys:['cache','logs']},
]
const labels:Record<string,string>={projects:'Project files',outputs:'Rendered output',application:'Application & Runtime',database:'Database & config',models:'AI Models',fonts:'Fonts & Presets',application_backups:'Application Backup',backups:'Other backups',cache:'Cache',logs:'Logs',temp:'Temporary files'}
const colors:Record<string,string>={projects:'#637cf5',outputs:'#1aa7aa',application:'#9274d9',database:'#8a99ac',models:'#e6a63c',fonts:'#dc83b2',application_backups:'#a5b861',backups:'#7b915a',cache:'#e47d50',logs:'#5595c6'}
const filters:Record<Filter,string>={all:'Total projects',pinned:'Pinned',soon:'Expiring soon',expired:'Expired'}
export function StorageButton({data,onClick}:{data:StorageInfo|null;onClick:()=>void}){
 const p=data?.percent;return <button className={'storage-trigger '+(p!=null&&p>=90?'storage-critical':p!=null&&p>=80?'storage-warning':'')} onClick={onClick} aria-label="Storage Management"><HardDrive size={17}/><span>Storage <strong>{p==null?(data?bytes(data.total_bytes):'—'):p+'%'}</strong></span>{p!=null&&<span className="storage-mini"><i style={{width:Math.min(100,p)+'%'}}/></span>}</button>
}
export function StorageModal({open,data,refresh,onClose,onFilter,onSave}:{open:boolean;data:StorageInfo|null;refresh:()=>Promise<void>;onClose:()=>void;onFilter:(f:Filter)=>void;onSave:(p:Partial<Policy>)=>Promise<void>}){
 const ref=useRef<HTMLDialogElement>(null)
 const [tab,setTab]=useState('Overview'),[expanded,setExpanded]=useState<string[]>([]),[preview,setPreview]=useState<Preview|null>(null),[chosen,setChosen]=useState<CleanupKind[]>(['projects','cache','logs','temp']),[error,setError]=useState(''),[pending,setPending]=useState(false),[result,setResult]=useState<Result|null>(null)
 const [confirm,setConfirm]=useState(false)
 const [legacy,setLegacy]=useState<LegacyPreview|null>(null),[legacyConfirm,setLegacyConfirm]=useState(false),[legacyResult,setLegacyResult]=useState<LegacyResult|null>(null)
 const [limit,setLimit]=useState('');const [closing,setClosing]=useState(false);const restoreFocus=useRef<HTMLElement|null>(null)
 useEffect(()=>{const d=ref.current;if(open&&!d?.open){restoreFocus.current=document.activeElement as HTMLElement;setClosing(false);d?.showModal();setTab('Overview');setExpanded([]);setError('');setConfirm(false);setLegacyConfirm(false);setLegacyResult(null);void refresh()}else if(!open&&d?.open){setClosing(true);const t=setTimeout(()=>{d.close();setClosing(false);restoreFocus.current?.focus()},200);return()=>clearTimeout(t)}},[open])
 useEffect(()=>{setLimit(data?.policy.limit_bytes?String(data.policy.limit_bytes/1024**3):'0')},[data?.policy.limit_bytes])
 async function loadPreview(){setError('');try{setPreview(await storageApi<Preview>('/storage/cleanup'))}catch(e){setError(String(e))}}
 async function loadLegacy(){setLegacy(null);setLegacyConfirm(false);try{setLegacy(await storageApi<LegacyPreview>('/storage/legacy-backups'))}catch(e){setError(String(e))}}
 useEffect(()=>{if(open&&tab==='Cleanup'){setConfirm(false);void loadPreview();void loadLegacy()}},[tab,open])
 async function cleanLegacy(){if(!legacy||legacy.blocked)return;setPending(true);setLegacyConfirm(false);setError('');try{setLegacyResult(await storageApi<LegacyResult>('/storage/legacy-backups','POST',{confirm:true,token:legacy.token}));await refresh()}catch(e){setError(String(e))}finally{await loadLegacy();setPending(false)}}
 async function save(p:Partial<Policy>){if(!data)return;setPending(true);setError('');try{await onSave(p)}catch(e){setError(String(e))}finally{setPending(false)}}
 async function clean(){setPending(true);setConfirm(false);setError('');try{setResult(await storageApi<Result>('/storage/cleanup','POST',{categories:chosen,confirm:true,token:preview?._token}));await refresh();await loadPreview()}catch(e){await loadPreview();setError(String(e))}finally{setPending(false)}}
 const selectedBytes=chosen.reduce((n,k)=>n+(preview?.[k]?.bytes??0),0)
 return <dialog ref={ref} className={"storage-dialog"+(closing?" closing":"")} aria-labelledby="storage-title" onCancel={e=>{e.preventDefault();if(!pending)onClose()}} onClick={e=>{if(e.target===ref.current&&!pending)onClose()}}>
  <div className="storage-modal-body"><header className="storage-modal-header"><div><h2 id="storage-title"><HardDrive size={21}/> Storage Management</h2><p>Monitor penyimpanan dan retensi project.</p></div><button aria-label="Tutup Storage Management" className="icon-btn" disabled={pending} onClick={onClose}><X size={22}/></button></header>
  <div className="storage-tabs" role="tablist">{['Overview','Retention','Cleanup'].map(t=><button role="tab" aria-selected={tab===t} className={tab===t?'selected':''} key={t} disabled={pending} onClick={()=>setTab(t)}>{t}</button>)}</div>
  <div className="storage-modal-content">
  {error&&<div role="alert" className="notice danger">{error}</div>}
  {!data?<p>Memuat storage… <button className="secondary" onClick={()=>void refresh()}>Refresh</button></p>:tab==='Overview'?<>
    <section className="storage-usage"><div className="storage-usage-top"><div><small>Total storage used</small><h3>{bytes(data.total_bytes)} <small>/ {data.policy.limit_bytes?bytes(data.policy.limit_bytes):'No limit'}</small></h3></div><strong className={(data.percent??0)>=90?'storage-critical':(data.percent??0)>=80?'storage-warning':''}>{data.percent==null?'—':data.percent+'%'}</strong></div>
     <div className="storage-meter" aria-label="Storage breakdown">{Object.entries(data.categories).map(([k,v])=><i key={k} title={labels[k]+': '+bytes(v)} style={{background:colors[k],width:(v/Math.max(data.total_bytes,data.policy.limit_bytes,1)*100)+'%'}}/>)}</div>
     <div className="storage-muted">Disk tersedia {bytes(data.disk_free)} dari {bytes(data.disk_total)}{data.percent!=null&&data.percent>=80?' · Storage hampir penuh':''}</div>
    </section>
    <div className="storage-counts">{(['all','pinned','soon'] as Filter[]).map((f,i)=><button key={f} className={'storage-count count-'+f} onClick={()=>onFilter(f)}><small>{filters[f]}</small><strong>{data.counts[f]}</strong>{i===2&&<small>≤ 24 jam</small>}</button>)}</div>
    <div className="storage-breakdown-head"><h3>Storage breakdown</h3><button className="text-btn" onClick={()=>setExpanded(expanded.length===groups.length?[]:groups.map(g=>g.name))}>{expanded.length===groups.length?'Collapse all':'Expand all'}</button></div>
    {groups.map(g=><section className="storage-group" key={g.name}><button className="storage-group-title" aria-expanded={expanded.includes(g.name)} onClick={()=>setExpanded(old=>old.includes(g.name)?old.filter(x=>x!==g.name):[...old,g.name])}><g.icon size={16} className="storage-group-icon"/><strong>{g.name}</strong><span>{bytes(g.keys.reduce((s,k)=>s+(data.categories[k]??0),0))}</span><ChevronDown size={16} style={{transform:expanded.includes(g.name)?'rotate(180deg)':''}}/></button>{expanded.includes(g.name)&&g.keys.map(k=><div className="storage-item" key={k}><i style={{background:colors[k]}}/>{labels[k]}<strong>{bytes(data.categories[k]??0)}</strong></div>)}</section>)}
    <section className="storage-schedule"><div><small>Next automatic cleanup</small><strong>{data.policy.enabled?date(data.next_cleanup):'Disabled'}</strong></div><div><small>Last cleanup</small><strong>{data.last_cleanup?bytes(data.last_cleanup.bytes)+' freed · '+date(data.last_cleanup.at):'Belum ada'}</strong></div></section>
  </>:tab==='Retention'?<>
    <div className="storage-policy-row"><ToggleSwitch label="Automatic cleanup" description="Startup, setiap jam, dan saat hampir penuh." value={data.policy.enabled} disabled={pending} onChange={v=>void save({enabled:v})}/></div>
    {([['completed_days','Completed projects','Hari'],['unfinished_days','Inactive projects','Hari'],['log_days','Daily logs','Hari'],['cache_hours','Thumbnail cache','Jam']] as const).map(([k,l,u])=><div className="storage-policy-row" key={k}><span><strong>{l}</strong><small>{u}</small></span><ThemedSelect label={l} hideLabel value={String(data.policy[k])} disabled={pending} onChange={v=>void save({[k]:Number(v)})} options={[...new Set([1,3,7,14,24,30,60,90,180,365,data.policy[k]])].sort((a,b)=>a-b).map(n=>[String(n),String(n)])}/></div>)}
    <div className="storage-policy-row"><span><strong>Hard storage limit</strong><small>0 = tanpa batas kuota Studio; ruang disk tetap dijaga.</small></span><div className="storage-limit"><input aria-label="Storage limit GB" type="number" min="0" max="1024" step=".1" value={limit} onChange={e=>setLimit(e.target.value)}/><span>GB</span><button className="secondary" disabled={pending||!limit||!Number.isFinite(Number(limit))||Number(limit)<0||Number(limit)>1024} onClick={()=>void save({limit_bytes:Math.round(Number(limit)*1024**3)})}>Save</button></div></div>
    <div className="notice">Pinned dan project aktif tidak dihapus otomatis. File aplikasi, model AI, font, preset dan backup dilindungi dari cleanup project. Output dari project expired ikut dihapus. Temp preprocessing dibersihkan setelah selesai atau setelah 24 jam jika tidak aktif.</div>
    <div className="storage-policy-row"><span><strong>Git backup retention</strong><small>Setelah update berhasil; rollback aktif, pinned, dan backup migrasi tetap dilindungi.</small></span><strong>2 terbaru</strong></div>
    {Date.now()/1000<data.grace_until&&<p className="storage-muted">Masa perlindungan awal project hingga {date(data.grace_until)}.</p>}
  </>:<>
    <div className="storage-usage"><small>Reclaimable storage (selected)</small><h3>{bytes(selectedBytes)}</h3><p>Hanya data yang memenuhi retensi dan tidak terlindungi.</p></div>
    {(['projects','cache','logs','temp'] as CleanupKind[]).map(k=><label className="storage-policy-row" key={k}><span><strong>{k==='projects'?'Expired projects + outputs':labels[k]}</strong><small>{preview?.[k]?.count??0} item · {bytes(preview?.[k]?.bytes??0)}</small></span><input type="checkbox" checked={chosen.includes(k)} disabled={pending} onChange={e=>setChosen(old=>e.target.checked?[...old,k]:old.filter(x=>x!==k))}/></label>)}
    {confirm?<div className="notice danger"><div><strong>Hapus data terpilih secara permanen?</strong><p>Project expired beserta output tidak dapat dipulihkan melalui rollback aplikasi.</p><div className="storage-confirm"><button className="secondary" onClick={()=>setConfirm(false)}>Batal</button><button className="delete-confirm" onClick={()=>void clean()}>Hapus permanen</button></div></div></div>:<button className="primary full" disabled={pending||!chosen.some(k=>(preview?.[k]?.count??0)>0)} onClick={()=>{setLegacyConfirm(false);setConfirm(true)}}><Trash2 size={16}/> Clean selected</button>}
    {result&&<div className={'notice '+(result.errors.length?'danger':'')} role="status">{result.deleted} item dibersihkan · {bytes(result.bytes)} freed. {result.errors.join('; ')}</div>}
    <section className="storage-legacy"><h3>Legacy Patch Backup</h3><p className="storage-muted">Cleanup manual backup lama. Backup v0.6.0, migrasi, rollback aktif, pinned dan folder tidak dikenal tetap dilindungi.</p>
     <div className="storage-policy-row"><span><strong>{legacy?bytes(legacy.bytes):'—'}</strong><small>{legacy?legacy.count+' backup aman untuk dihapus':'Memuat daftar backup…'}</small></span><button className="secondary" disabled={pending||!legacy||legacy.blocked||legacy.count===0||legacyConfirm} onClick={()=>{setConfirm(false);setLegacyConfirm(true)}}><Trash2 size={15}/> Clean legacy</button></div>
     {legacy?.blocked&&<div className="notice" role="status">Cleanup ditunda: update pending atau metadata rollback tidak aman.</div>}
     {!!legacy?.boolean_count&&<p className="storage-muted">{legacy.boolean_count} backup format lama: struktur file diverifikasi; checksum historis tidak tersedia.</p>}
     {!!legacy?.skipped?.length&&<details className="legacy-diagnostics"><summary>{legacy.skipped.length} backup tidak akan dihapus</summary><ul>{legacy.skipped.map(item=><li key={item.name}><strong>{item.name}</strong><small>{item.reason}</small></li>)}</ul></details>}
     {legacyConfirm&&<div className="notice danger"><div><strong>Hapus {legacy?.count} backup lama ({bytes(legacy?.bytes??0)})?</strong><p>Snapshot aplikasi lama tidak dapat dipulihkan setelah dihapus. Project, database hidup dan Git history tidak dihapus.</p>{!!legacy?.boolean_count&&<p>{legacy.boolean_count} backup menggunakan metadata lama tanpa checksum historis.</p>}<div className="storage-confirm"><button className="secondary" onClick={()=>setLegacyConfirm(false)}>Batal</button><button className="delete-confirm" onClick={()=>void cleanLegacy()}>Hapus backup permanen</button></div></div></div>}
     {legacyResult&&<div role="status" className={'notice '+(legacyResult.errors.length?'danger':'')}>{legacyResult.deleted} backup dibersihkan · {bytes(legacyResult.bytes)} freed. {legacyResult.errors.join('; ')}</div>}
    </section>
  </>}
  </div><footer className="storage-modal-footer"><button className="text-btn" disabled={pending} onClick={()=>{void refresh();if(tab==='Cleanup'){void loadPreview();void loadLegacy()}}}><RefreshCw size={14}/> Refresh</button><button className="primary" disabled={pending} onClick={onClose}>Done</button></footer></div>
 </dialog>
}
type HistoryProject={id:string;has_preview?:boolean;updated_at:string;created_at:string;status:string;settings:{product:string;framework:string};outputs:{id:string;has_cover?:boolean}[]}
export function applyMeta(data:StorageInfo,id:string,meta:Meta):StorageInfo{
 const projects={...data.projects,[id]:meta},all=Object.values(projects)
 return {...data,projects,counts:{all:all.length,pinned:all.filter(m=>m.state==='pinned').length,soon:all.filter(m=>m.state==='soon').length,expired:all.filter(m=>m.state==='expired').length}}
}
type SortKey='date'|'project'|'status'|'size'|'expiration'
export function ProjectHistory<T extends HistoryProject>({projects,data,filter,setFilter,onOpen,onDelete,onPin,busy,working,pinning,statusLabels}:{projects:T[];data:StorageInfo|null;filter:Filter;setFilter:(v:Filter)=>void;onOpen:(id:string)=>void;onDelete:(p:T)=>void;onPin:(id:string,pin:boolean)=>void;busy:(p:T)=>boolean;working:boolean;pinning:boolean;statusLabels:Record<string,string>}){
 const [search,setSearch]=useState(''),[searchOpen,setSearchOpen]=useState(false),[sort,setSort]=useState<{key:SortKey;desc:boolean}>({key:'date',desc:true})
 const meta=(p:T)=>data?.projects[p.id]
 const rows=projects.filter(p=>p.settings.product.toLowerCase().includes(search.toLowerCase())&&(filter==='all'||meta(p)?.state===filter)).sort((a,b)=>{
  const value=(p:T)=>sort.key==='project'?p.settings.product.toLowerCase():sort.key==='status'?(statusLabels[p.status]??p.status):sort.key==='size'?(meta(p)?.bytes??0):sort.key==='expiration'?meta(p)?.pinned?Infinity:meta(p)?.expires_at??Infinity:p.created_at
  const x=value(a),y=value(b);return (x<y?-1:x>y?1:0)*(sort.desc?-1:1)
 })
 const expiry=(m:Meta|undefined)=>{if(!m)return '—';if(m.pinned)return 'Pinned';if(m.active)return 'Active';const hours=Math.ceil((m.expires_at-Date.now()/1000)/3600);return hours<=0?'Expired':hours<=24?hours+' jam lagi':Math.ceil(hours/24)+' hari lagi'}
 const heading=(key:SortKey,label:string)=><button type="button" className={'history-sort '+(sort.key===key?'sorted':'')} aria-label={key==='date'?'Sort by date '+(sort.desc?'Newest':'Oldest'):'Sort by '+label} title={key==='date'?'Newest / Oldest':label} onClick={()=>setSort(s=>({key,desc:s.key===key?!s.desc:key==='date'||key==='size'}))}>{label}{sort.key===key&&(sort.desc?<ArrowDown size={12}/>:<ArrowUp size={12}/>)}</button>
 return <section className="history-page"><div className="history-tools"><div className="history-filters">{(Object.keys(filters) as Filter[]).map(f=>{const count=data?.counts[f]??(f==='all'?projects.length:0);return <button className={filter===f?'selected':''} key={f} onClick={()=>setFilter(f)}>{f==='all'?'All':filters[f]}{count>0&&<span>{count}</span>}</button>})}</div><div className="history-search">{searchOpen&&<input autoFocus aria-label="Search projects" placeholder="Search projects…" value={search} onChange={e=>setSearch(e.target.value)} onKeyDown={e=>{if(e.key==='Escape'){setSearch('');setSearchOpen(false)}}}/>}<button className="icon-btn" aria-label={searchOpen?'Close search':'Search projects'} onClick={()=>{if(searchOpen)setSearch('');setSearchOpen(v=>!v)}}>{searchOpen?<X size={17}/>:<Search size={18}/>}</button></div></div>
 <div className="history-table"><div className="history-table-head">{heading('date','#')}{heading('project','Project')}{heading('status','Status')}{heading('size','Size')}{heading('expiration','Expiration')}<span>Actions</span></div>
 {!rows.length&&<p className="history-empty">Tidak ada project.</p>}
 {rows.map((p,i)=>{const m=meta(p),cover=[...p.outputs].reverse().find(o=>o.has_cover);return <article className="history-row" key={p.id}><span className="history-number">{i+1}</span><button disabled={working} className="history-project" aria-label={p.settings.product+' · '+p.settings.framework} onClick={()=>onOpen(p.id)}><span className="history-thumbnail"><Film size={22}/>{(cover||(p.has_preview&&!busy(p)))&&<img loading="lazy" src={'/api/projects/'+p.id+(cover?'/outputs/'+cover.id+'/cover':'/history-thumbnail')} alt="" onError={e=>{e.currentTarget.style.display='none'}}/>}</span><span><strong>{p.settings.product}</strong><small>{p.settings.framework} · {new Date(p.created_at).toLocaleDateString('id-ID')}</small></span></button><span className={'status '+p.status}><span/>{statusLabels[p.status]??p.status}</span><span className="history-size">{m?bytes(m.bytes):'—'}</span><span className={'history-expiry expiry-'+m?.state} title={m?date(m.expires_at):undefined}>{expiry(m)}</span><div className="history-actions"><button className="icon-btn" disabled={working||pinning||!m} aria-label={(m?.pinned?'Unpin ':'Pin ')+p.settings.product} title={m?.pinned?'Unpin':'Pin'} onClick={()=>onPin(p.id,!m?.pinned)}>{m?.pinned?<PinOff size={17}/>:<Pin size={17}/>}</button><button className="icon-btn" aria-label={'Hapus project '+p.settings.product} title="Hapus" disabled={working||pinning||busy(p)||m?.pinned} onClick={()=>onDelete(p)}><Trash2 size={17}/></button></div></article>})}
 </div></section>
}
