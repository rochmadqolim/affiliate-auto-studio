import {useEffect,useState} from 'react'
import {CalendarDays,ChevronLeft,ChevronRight,FilePenLine,CheckCircle2,Film,RefreshCw,LoaderCircle,BarChart3,AlertTriangle} from 'lucide-react'
import {ThemedSelect} from './Controls'

type Period='day'|'week'|'month'|'year'
type Mode='all'|'affiliate'|'sharing'
type Bucket={label:string;affiliate:number;sharing:number;renders:number}
type Overview={
  period:Period;mode:Mode;start:string;end:string;today:string;previous:string|null;next:string|null
  draft:number;completed:number;renders:number;rerenders:number;days:number
  distribution:{affiliate:number;sharing:number};frameworks:Record<'AIDA'|'PAS'|'BAB',number>
  buckets:Bucket[];tracking_since:string|null
}
const periods:[Period,string][]=[['day','Harian'],['week','Mingguan'],['month','Bulanan'],['year','Tahunan']]
const modes:[Mode,string][]=[['all','Semua mode'],['affiliate','Affiliate'],['sharing','Sharing']]
const number=(value:number)=>value.toLocaleString('id-ID')
const localDate=(s:string)=>new Date(s+'T00:00:00')
const formatDate=(s:string)=>localDate(s).toLocaleDateString('id-ID',{day:'numeric',month:'short',year:'numeric'})
function periodLabel(d:Overview){
  if(d.period==='day')return formatDate(d.start)
  if(d.period==='month')return localDate(d.start).toLocaleDateString('id-ID',{month:'long',year:'numeric'})
  if(d.period==='year')return localDate(d.start).getFullYear().toString()
  const start=localDate(d.start),end=localDate(d.end)
  return start.getFullYear()===end.getFullYear()&&start.getMonth()===end.getMonth()
    ?start.getDate()+'–'+formatDate(d.end)
    :formatDate(d.start)+' – '+formatDate(d.end)
}
const pct=(value:number,total:number)=>total>0?100*value/total:0
function niceScale(max:number){
  if(max<=2)return 2
  const magnitude=10**Math.floor(Math.log10(max)),ratio=max/magnitude
  return (ratio<=2?2:ratio<=5?5:10)*magnitude
}
function Trend({data}:{data:Overview}){
  const peak=niceScale(Math.max(0,...data.buckets.map(x=>x.affiliate+x.sharing)))
  return <section className="overview-card overview-trend" aria-labelledby="production-trend-title">
    <div className="overview-card-head"><h2 id="production-trend-title">Tren produksi</h2><small>Konten selesai</small></div>
    {data.completed===0&&<p className="overview-empty">Belum ada konten selesai pada periode ini.</p>}
    <div className="overview-chart" role="img" aria-label={data.buckets.map(b=>b.label+': Affiliate '+b.affiliate+', Sharing '+b.sharing).join('; ')}>
      <div className="overview-axis" aria-hidden="true"><span>{number(peak)}</span><span>{number(peak/2)}</span><span>0</span></div>
      <div className="overview-bars" style={{gridTemplateColumns:'repeat('+data.buckets.length+',minmax(0,1fr))'}} aria-hidden="true">
        {data.buckets.map(b=><div className="overview-bar-col" key={b.label} title={b.label+' · Affiliate '+b.affiliate+' · Sharing '+b.sharing}>
          <div className="overview-bar-slot"><div className="overview-bar-stack" style={{height:pct(b.affiliate+b.sharing,peak)+'%'}}>
            {b.sharing>0&&<i className="overview-sharing" style={{flex:b.sharing}}/>}{b.affiliate>0&&<i className="overview-affiliate" style={{flex:b.affiliate}}/>}
          </div></div><small>{b.label}</small>
        </div>)}
      </div>
    </div>
    <div className="overview-legend"><span><i className="overview-affiliate"/>Affiliate</span><span><i className="overview-sharing"/>Sharing</span></div>
    <div className="overview-trend-footer"><div><small>Rata-rata konten/hari</small><strong>{(data.completed/Math.max(1,data.days)).toLocaleString('id-ID',{maximumFractionDigits:1,minimumFractionDigits:1})}</strong></div><div><small>Render ulang</small><strong>{number(data.rerenders)}</strong></div></div>
  </section>
}
function Distribution({data}:{data:Overview}){
  const {affiliate,sharing}=data.distribution
  return <section className="overview-card overview-distribution" aria-labelledby="distribution-heading"><div className="overview-card-head"><h2 id="distribution-heading">Distribusi konten</h2></div>
    <div className="overview-distribution-meter" aria-hidden="true"><i className="overview-affiliate" style={{width:pct(affiliate,data.completed)+'%'}}/><i className="overview-sharing" style={{width:pct(sharing,data.completed)+'%'}}/></div>
    {([['affiliate','Affiliate',affiliate],['sharing','Sharing',sharing]] as const).map(([key,label,n])=><div className="overview-distribution-row" key={key}><span><i className={'overview-'+key}/>{label}</span><strong>{number(n)}</strong><small>{Math.round(pct(n,data.completed))}%</small></div>)}
  </section>
}
function Frameworks({data}:{data:Overview}){
  const total=data.distribution.affiliate
  return <section className="overview-card overview-framework" aria-labelledby="framework-heading"><div className="overview-card-head"><h2 id="framework-heading">Content framework</h2></div>
    {(['AIDA','PAS','BAB'] as const).map(name=><div className="overview-framework-row" key={name}><span>{name}</span><div className="overview-framework-meter"><i style={{width:pct(data.frameworks[name],total)+'%'}}/></div><strong>{number(data.frameworks[name])}</strong></div>)}
    {total!==Object.values(data.frameworks).reduce((a,b)=>a+b,0)&&<small>Riwayat lama tanpa framework yang diketahui tidak masuk distribusi ini.</small>}
  </section>
}
export function ContentOverview({refreshKey}:{refreshKey:string}){
  const [period,setPeriod]=useState<Period>('month')
  const [mode,setMode]=useState<Mode>('all')
  const [anchor,setAnchor]=useState<string|null>(null)
  const [reload,setReload]=useState(0)
  const [result,setResult]=useState<{key:string;data:Overview}|null>(null)
  const [error,setError]=useState('')
  const [pending,setPending]=useState(false)
  const key=JSON.stringify([period,mode,anchor])
  const data=result?.key===key?result.data:null
  useEffect(()=>{
    const controller=new AbortController()
    setPending(true);setError('')
    const q=new URLSearchParams({period,mode});if(anchor)q.set('anchor',anchor)
    void (async()=>{
      try{
        const res=await fetch('/api/content-overview?'+q.toString(),{cache:'no-store',signal:controller.signal})
        if(res.status===401){window.location.replace('/');return}
        const body=await res.json()
        if(!res.ok)throw Error(typeof body.detail==='string'?body.detail:'Statistik tidak dapat dimuat.')
        if(!controller.signal.aborted)setResult({key,data:body})
      }catch(e){if(!controller.signal.aborted)setError((e as Error).message)}
      finally{if(!controller.signal.aborted)setPending(false)}
    })()
    return ()=>controller.abort()
  },[key,refreshKey,reload])
  return <section className="content-overview" aria-label="Content Overview">
    <div className="overview-controls">
      <div className="overview-period" role="group" aria-label="Periode produksi">
        {periods.map(([value,label])=><button key={value} type="button" className={period===value?'selected':''} aria-pressed={period===value} onClick={()=>{if(period!==value){setPeriod(value);setAnchor(null)}}}>{label}</button>)}
      </div>
      <div className="overview-control-row">
        <div className="overview-date"><button className="icon-btn" title="Periode sebelumnya" aria-label="Periode sebelumnya" disabled={!data?.previous} onClick={()=>setAnchor(data?.previous??null)}><ChevronLeft size={17}/></button>
          <span aria-live="polite"><CalendarDays size={15}/><strong>{data?periodLabel(data):'Memuat periode…'}</strong></span>
          <button className="icon-btn" title="Periode berikutnya" aria-label="Periode berikutnya" disabled={!data?.next} onClick={()=>setAnchor(data?.next??null)}><ChevronRight size={17}/></button>
        </div>
        <div className="overview-mode"><ThemedSelect hideLabel label="Mode konten" options={modes} value={mode} onChange={v=>setMode(v as Mode)}/></div>
        <button className="icon-btn overview-refresh" title="Refresh statistik" aria-label="Refresh statistik" disabled={pending} onClick={()=>setReload(n=>n+1)}><RefreshCw size={16} className={pending?'spin':''}/></button>
      </div>
    </div>
    <div className="overview-scroll" aria-busy={pending}>
      {error&&<div className="notice danger" role="alert"><AlertTriangle size={17}/><div>{error}<button className="text-btn" onClick={()=>setReload(n=>n+1)}>Coba lagi</button></div></div>}
      {!data&&!error&&<div className="overview-loading" role="status"><LoaderCircle size={20} className="spin"/> Memuat statistik produksi…</div>}
      {data&&<>
        <div className="overview-stats">
          {([{label:'Draft aktif',value:data.draft,description:'Saat ini',Icon:FilePenLine,kind:'draft'},
             {label:'Konten selesai',value:data.completed,description:'Render pertama',Icon:CheckCircle2,kind:'completed'},
             {label:'Total render',value:data.renders,description:'Semua yang berhasil',Icon:Film,kind:'renders'}]).map(({label,value,description,Icon,kind})=><section className={'overview-stat overview-'+kind} key={kind}><Icon size={19}/><strong>{number(value)}</strong><span>{label}</span><small>{description}</small></section>)}
        </div>
        <div className="overview-layout"><Trend data={data}/><div className="overview-details"><Distribution data={data}/>{mode!=='sharing'&&<Frameworks data={data}/>}</div></div>
        <p className="overview-footnote"><BarChart3 size={14}/> Statistik mencakup hasil render yang masih tercatat saat upgrade dan produksi berikutnya. Riwayat yang sudah terhapus sebelum upgrade tidak tersedia. Periode mengikuti waktu lokal laptop.</p>
      </>}
    </div>
  </section>
}
