import {FramingControls,FramedTransport,SafeZone,useFramingDraft} from './FramingStudio'
import {DEFAULT_FRAMING,normalizeFraming,framingTransform,snapSubtitle,type Framing,type Bounds} from './framing'
import {PositionSurface,useMobileDesign,type PositionTarget,type RegisterPosition} from './MobileDesign'
import {CompactSlider,ThemedSelect,ToggleSwitch} from './Controls'
import React, {useEffect, useRef, useState, useCallback, useLayoutEffect} from 'react'
import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'
import {AudioLines, ArrowLeft, ArrowRight, Check, CheckCircle2, ChevronDown, Clapperboard, CloudOff, Crop, Download, Film, Folder, FolderOpen, HardDrive, History, LoaderCircle, Monitor, Music2, Plus, Scissors, Search, Sparkles, Upload, Video, X, AlertTriangle, Settings2, Pencil, Play, RotateCcw, Captions, Merge, RefreshCw, Trash2, Palette, PanelLeftClose, PanelLeftOpen, SlidersHorizontal, Scan, Image as ImageIcon} from 'lucide-react'
import {activeWordIndex} from './wordTiming'
import {checkDuration,durationAllowed,canSwitchProxy,MAX_SOURCE_SECONDS} from './mediaPlayback'
import './style.css'
import {VisualStudio} from './VisualStudio'
import {FullCoverPreview} from './FullCoverPreview'
import {DEFAULT_VIDEO_COVER,coverTimeline,type VideoCover,type SavedCover} from './liveCoverTimeline'
import {SubtitleOverlay,type OverlayData} from './SubtitleOverlay'
import {AppearanceToolbar,useAppearance} from './AppearanceToolbar'
import {ToastProvider,useToast} from './Toast'
import {SmartCaption} from './SmartCaption'
import {ReleaseHistory} from './ReleaseHistory'
import {ContentOverview} from './ContentOverview'
import {StorageButton,StorageModal,ProjectHistory,storageApi,type StorageInfo,type Filter,type Meta,type Policy,applyMeta} from './StorageManagement'

type RenderConfig={style:string;caption_mode:'word'|'phrase';motion:boolean;auto_zoom:boolean;music:string|null;music_volume:number;noise_reduction:boolean}
type ColorTreatment='natural'|'warm'|'vibrant'
type SmartColor={requested:ColorTreatment;effective:ColorTreatment;prepared_color:'natural'|'legacy_warm';locked:boolean}
const COLOR_LABELS:Record<ColorTreatment,string>={natural:'Natural',warm:'Warm',vibrant:'Vibrant'}
const COLOR_FILTERS:Record<ColorTreatment,string>={natural:'none',warm:'saturate(1.045) sepia(0.085) contrast(1.025)',vibrant:'saturate(1.14) contrast(1.035)'}
type CutMode='off'|'natural'|'dynamic'
type CutSummary={mode:CutMode;outcome:string;original_duration:number;prepared_duration:number;removed_seconds:number;cut_count:number}
type SharingProfile='natural_dynamic'|'cinematic_editorial'|'dynamic_pop'
type ContentMode='affiliate'|'sharing'
const SHARING_PROFILES:Record<SharingProfile,{label:string;detail:string}>={natural_dynamic:{label:'Natural Dynamic',detail:'Ringan · ritme natural'},cinematic_editorial:{label:'Cinematic Editorial',detail:'Editorial · tone hangat'},dynamic_pop:{label:'Dynamic Pop',detail:'Ekspresif · warna hidup'}}
type Settings=RenderConfig & {framing?:Framing;video_cover?:VideoCover;thumbnail_studio?:unknown;smart_thumbnail?:unknown;content_mode?:ContentMode;sharing_title?:string;sharing_profile?:SharingProfile;product:string;problem:string;framework:string;unmirror:boolean;cut_mode?:CutMode|null;remove_silence:boolean;silence_db:number;silence_min:number;normalize_audio:boolean;warm_grade:boolean;color_treatment?:ColorTreatment;model:string;vocabulary:string;reference_script?:string;hook_text?:string;subtitle_visual?:Record<string,unknown>|null}
type Word={start:number;end:number;text:string;probability?:number}
type Cue={start:number;end:number;text:string;words?:Word[]}
type HookCandidate={cue_index:number;start:number;end:number;text:string;added_seconds:number;action:'cold_copy'|'already_opening'}
type OpeningHook={selected:HookCandidate|null;recommended:HookCandidate|null;eligible_indices:number[]}
type PublicationState={published_at:string|null;publication_revision:number}
type Output=Partial<PublicationState> & {sharing_profile?:SharingProfile;id:string;folder:string;video_filename?:string;cover_filename?:string;created_at:string;revision:number;has_cover?:boolean;cover_error?:string|null;duration?:number;smart_color?:SmartColor;opening_hook?:{action:string;added_seconds:number}}
type TranscriptBackup={id:string;created_at:string;revision:number;model:string}
type Recovery={status:string;message:string;retry:boolean;available_mb:number|null;required_mb:number}
type ProcessingReport={total_seconds:number;min_available_mb:number|null;stages:{name:string;seconds:number;ok:boolean}[];ok:boolean}
type Project={framing_revision?:number;thumbnail_revision?:number;recovery?:Recovery;processing_report?:ProcessingReport;preview_variant?:string;preview_version?:string;preview_master_version?:string;smart_color?:SmartColor;opening_hook?:OpeningHook;cut_summary?:CutSummary;visual_revision?:number;id:string;created_at:string;updated_at:string;settings:Settings;original_name:string;status:string;stage:string;progress:number;message:string;error:string|null;duration:number|null;cues:Cue[];revision:number;approved_revision:number|null;subtitle_source:string|null;outputs:Output[];has_preview:boolean;has_original_srt:boolean;has_reviewed_srt:boolean;transcript_backups?:TranscriptBackup[]}
type Health={ffmpeg:boolean;models:string[];music:string[];output_dir:string;version:string;default_model?:string}
const BASE:RenderConfig={style:'Cinematic Editorial',caption_mode:'word',motion:true,auto_zoom:true,music:null,music_volume:10,noise_reduction:false}
const DEFAULT:Settings={...BASE,product:'',problem:'',framework:'AIDA',unmirror:true,cut_mode:'natural',remove_silence:true,silence_db:-35,silence_min:.55,normalize_audio:true,warm_grade:false,color_treatment:'natural',model:'small-id',vocabulary:'',reference_script:'',hook_text:''}
const ASR_MODELS=[
  ['tiny','Tiny · ringan'],['base','Base'],['small','Small'],
  ['small-id','Small ID · Bahasa Indonesia'],['medium','Medium · lebih berat'],
  ['large-v3-turbo','Large V3 Turbo · lebih berat'],['large-v3','Large V3 · berat']
]
const STYLES=['Cinematic Editorial','Dynamic UGC','Minimalist']
type ProfileId='clean'|'dynamic'|'cinematic'
type WorkspaceTab='review'|'editing'|'design'|'exports'
const PROFILES:Record<ProfileId,{label:string;detail:string;style:string;motion:boolean;auto_zoom:boolean;color_treatment:ColorTreatment;cut_mode:CutMode}>={
  clean:{label:'Clean',detail:'Minim motion · warna asli',style:'Minimalist',motion:false,auto_zoom:false,color_treatment:'natural',cut_mode:'natural'},
  dynamic:{label:'Dynamic',detail:'Ritme padat · warna hidup',style:'Dynamic UGC',motion:true,auto_zoom:true,color_treatment:'vibrant',cut_mode:'dynamic'},
  cinematic:{label:'Cinematic',detail:'Zoom naratif · warna asli',style:'Cinematic Editorial',motion:true,auto_zoom:true,color_treatment:'natural',cut_mode:'natural'},
}
function matchProfile(config:RenderConfig,color:ColorTreatment,cut?:CutMode|null,locked=false):ProfileId|'custom'{
  return (Object.keys(PROFILES) as ProfileId[]).find(id=>{const x=PROFILES[id];return config.style===x.style&&config.motion===x.motion&&config.auto_zoom===x.auto_zoom&&(locked||color===x.color_treatment)&&(cut==null||cut===x.cut_mode)})??'custom'
}
function ProfilePicker({value,onChange,disabled=false,before=false}:{value:ProfileId|'custom';onChange:(id:ProfileId)=>void;disabled?:boolean;before?:boolean}){
  return <div className="profile-picker"><div className="profile-label"><strong>Editing profile</strong>{value==='custom'&&<small>Custom</small>}</div><div className="profile-grid" role="group" aria-label="Editing profile">
    {(Object.keys(PROFILES) as ProfileId[]).map(id=><button type="button" key={id} className={'profile-choice '+(value===id?'selected':'')} aria-pressed={value===id} disabled={disabled} onClick={()=>onChange(id)}><strong>{PROFILES[id].label}</strong><small>{before?PROFILES[id].detail:PROFILES[id].detail.replace('Ritme padat','Motion aktif')}</small></button>)}
  </div></div>
}
const FRAMEWORKS=[['AIDA','Attention · Interest · Desire · Action'],['PAS','Problem · Agitate · Solution'],['BAB','Before · After · Bridge']]
const statusLabels:Record<string,string>={queued:'Dalam antrean',processing:'Memproses',needs_review:'Perlu review',approved:'Disetujui',rendering:'Rendering',rendered:'Selesai',error:'Perlu perhatian',waiting_memory:'Menunggu RAM',ready_to_retry:'Siap dicoba lagi'}
const busy=(p:Project)=>['queued','processing','rendering'].includes(p.status)
const time=(seconds:number)=>{let s=Math.max(0,seconds);return Math.floor(s/60).toString().padStart(2,'0')+':'+Math.floor(s%60).toString().padStart(2,'0')+'.'+Math.floor((s%1)*100).toString().padStart(2,'0')}
const configFrom=(s:Settings):RenderConfig=>({style:s.style,caption_mode:s.caption_mode,motion:s.motion,auto_zoom:s.auto_zoom,music:s.music,music_volume:s.music_volume,noise_reduction:s.noise_reduction??false})
const payload=(data:unknown):RequestInit=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
async function api<T>(path:string,options?:RequestInit):Promise<T>{
  const res=await fetch('/api'+path,options)
  if(res.status===401){window.location.replace('/');throw new Error('Sesi berakhir. Login kembali.')}
  if(!res.ok){let msg='HTTP '+res.status;try{const obj=await res.json();msg=typeof obj.detail==='string'?obj.detail:JSON.stringify(obj.detail??obj)}catch{}throw new Error(msg)}
  return res.json()
}
function Toggle({label,description,value,onChange,disabled=false}:{label:string;description?:string;value:boolean;onChange:(v:boolean)=>void;disabled?:boolean}){
  return <ToggleSwitch label={label} description={description} value={value} disabled={disabled} onChange={onChange}/>
}
function Badge({p}:{p:Project}){return <span className={'status '+p.status}><span/>{statusLabels[p.status]??p.status}</span>}
function RenderOptions({value,onChange,health,disabled=false,afterProcessing=false}:{value:RenderConfig;onChange:(v:RenderConfig)=>void;health:Health|null;disabled?:boolean;afterProcessing?:boolean}){
  const set=<K extends keyof RenderConfig>(k:K,v:RenderConfig[K])=>onChange({...value,[k]:v})
  return <div className="render-options">
    <ThemedSelect label="Editing style" disabled={disabled} value={value.style} options={STYLES.map(s=>[s,s])} onChange={v=>set('style',v)}/>
    <Toggle label="Motion graphics" description="Tipografi dan elemen narasi" value={value.motion} onChange={v=>set('motion',v)} disabled={disabled}/>
    <Toggle label="Contextual zoom" description="Penekanan narasi dan framing otomatis" value={value.auto_zoom} onChange={v=>set('auto_zoom',v)} disabled={disabled||!value.motion}/>
    <div className="field"><ThemedSelect label="Background music" disabled={disabled} value={value.music??''} options={[[ '', 'Tanpa musik'],...(health?.music??[]).map(m=>[m,m] as [string,string])]} onChange={v=>set('music',v||null)}/><small>Tambahkan file audio ke folder music/.</small></div>
    {value.music&&<CompactSlider label="Volume musik" value={value.music_volume} min={0} max={30} unit="%" disabled={disabled} onChange={v=>set('music_volume',v)}/>}
    {afterProcessing&&<div className="smart-audio-options">
      <div className="smart-treatment-title"><AudioLines size={17}/><strong>Smart Audio</strong><span className="treatment-status">Auto</span></div>
      <small>{value.music&&value.music_volume>0?'Music ducking dan fade otomatis · limiter aktif.':'Limiter dan fade ringan untuk narasi.'} Diproses saat render final.</small>
      <Toggle label="Noise reduction" description="Opsional untuk noise latar ringan" value={value.noise_reduction} onChange={v=>set('noise_reduction',v)} disabled={disabled}/>
    </div>}
  </div>
}
function SharingProfilePicker({value,onChange,disabled=false}:{value:SharingProfile;onChange:(v:SharingProfile)=>void;disabled?:boolean}){
 return <div className="sharing-profiles" role="group" aria-label="Sharing editing profile">{(Object.keys(SHARING_PROFILES) as SharingProfile[]).map(id=><button type="button" key={id} aria-pressed={value===id} className={'canvas-choice sharing-choice '+(value===id?'selected':'')} disabled={disabled} onClick={()=>onChange(id)}><strong>{SHARING_PROFILES[id].label}</strong><small>{SHARING_PROFILES[id].detail}</small></button>)}</div>
}
type MemoryState={enabled:boolean;entries:{source:string;target:string;projects:number;active:boolean}[]}
function LearningMemory({approvedRevision}:{approvedRevision:number|null}){
  const [open,setOpen]=useState(false)
  const [data,setData]=useState<MemoryState|null>(null)
  const [pending,setPending]=useState(false)
  const [error,setError]=useState('')
  const [query,setQuery]=useState('')
  const [newTerm,setNewTerm]=useState('')
  useEffect(()=>{if(!open)return;let live=true;setError('');api<MemoryState>('/transcription-memory').then(v=>{if(live)setData(v)}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[open,approvedRevision])
  async function change(path:string,body:unknown,method='POST'){
    setPending(true);setError('')
    try{setData(await api<MemoryState>(path,{...payload(body),method}))}catch(e){setError((e as Error).message)}finally{setPending(false)}
  }
  const entries=(data?.entries??[]).filter(v=>(v.source+' '+v.target).toLowerCase().includes(query.toLowerCase()))
  return <section className="panel asr-panel"><details open={open} onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary><div className="asr-heading"><Sparkles size={20}/><div><h2>Transcription Memory</h2><p>Kosakata dipelajari dari subtitle yang kamu approve</p></div></div><ChevronDown size={17}/></summary>
    <div className="asr-body">
      {error&&<small role="alert">{error}</small>}
      {data?<><Toggle label="Adaptive learning" value={data.enabled} disabled={pending} onChange={v=>void change('/transcription-memory',{enabled:v},'PUT')}/>
        <small>{data.entries.filter(x=>x.active).length} kosakata aktif · {data.entries.filter(x=>!x.active).length} kandidat. Aktif setelah koreksi serupa pada minimal dua project. Hanya petunjuk model, bukan penggantian paksa.</small>
        <div className="find-row"><input aria-label="Tambah kosakata" placeholder="Tambah kosakata" maxLength={48} value={newTerm} onChange={e=>setNewTerm(e.target.value)}/><button type="button" className="secondary" disabled={pending||newTerm.trim().length<2} onClick={()=>{void change('/transcription-memory/add',{term:newTerm});setNewTerm('')}}><Plus size={15}/> Tambah</button></div>
        {data.entries.length>0&&<><label className="field">Cari kosakata<input placeholder="Nama atau kata" value={query} onChange={e=>setQuery(e.target.value)}/></label>
          {entries.slice(0,50).map(x=><div className="output-row" key={x.source+'|'+x.target}><div className="output-label"><strong>{x.source==="@manual"?x.target:x.source+" → "+x.target}</strong><small>{x.source==="@manual"?"Manual":x.projects+" project"} · {x.active?'Aktif':'Kandidat'}</small></div><button type="button" className="icon-btn" disabled={pending} title="Hapus dari learning memory" aria-label={'Hapus '+x.target} onClick={()=>void change('/transcription-memory/dismiss',{source:x.source,target:x.target})}><Trash2 size={16}/></button></div>)}
          {entries.length>50&&<small>Tampil 50 pertama. Gunakan pencarian untuk lainnya.</small>}</>}
      </>:<small>{error?'Gagal memuat memory. Tutup dan buka kembali.':'Memuat…'}</small>}
    </div></details></section>
}
const wordNorm=(w:string)=>w.toLowerCase().replace(/[^\p{L}\p{N}_]/gu,'')
function similarWord(a:string,b:string){
  a=wordNorm(a);b=wordNorm(b)
  if(a===b&&a.length>0)return true
  if(Math.min(a.length,b.length)<3)return false
  // conservative LCS approximation; server validates all timings when saved.
  let row=Array(b.length+1).fill(0) as number[]
  for(const c of a){let next=[0];for(let j=1;j<=b.length;j++)next.push(c===b[j-1]?row[j-1]+1:Math.max(row[j],next[j-1]));row=next}
  return 2*row[b.length]/(a.length+b.length)>=.72
}
function editTimedCue(c:Cue,data:Partial<Cue>):Cue{
  const next={...c,...data}
  const old=c.text.trim().split(/\s+/),tokens=next.text.trim().split(/\s+/)
  if(next.start===c.start&&next.end===c.end&&c.words?.length===tokens.length&&old.length===tokens.length&&old.every((t,i)=>similarWord(t,tokens[i]))){
    next.words=c.words.map((w,i)=>({...w,text:tokens[i],probability:wordNorm(w.text)===wordNorm(tokens[i])?w.probability:undefined}))
  }else next.words=[]
  return next
}
function NewProject({health,onCreate,working,mobile}:{health:Health|null;onCreate:(file:File,s:Settings)=>void;working:boolean;mobile:boolean}){
  const [settings,setSettings]=useState<Settings>(DEFAULT)
  const [mode,setMode]=useState<ContentMode>('affiliate')
  const [sharingSettings,setSharingSettings]=useState<Settings>({...DEFAULT,content_mode:'sharing',framework:'Sharing',sharing_title:'',sharing_profile:'cinematic_editorial'})
  const isSharing=mode==='sharing'
  const values=isSharing?sharingSettings:settings
  const changeSettings=isSharing?setSharingSettings:setSettings
  const [file,setFile]=useState<File|null>(null)
  const [durationCheck,setDurationCheck]=useState<{file:File;seconds:number|null}|null>(null)
  useEffect(()=>{
    if(!file){setDurationCheck(null);return}
    const abort=new AbortController()
    void checkDuration(file,abort.signal).then(seconds=>{if(!abort.signal.aborted)setDurationCheck({file,seconds})})
    return ()=>abort.abort()
  },[file])
  const checked=!!file&&durationCheck?.file===file
  const seconds=checked?durationCheck.seconds:null
  const tooLong=checked&&!durationAllowed(seconds)
  const [over,setOver]=useState(false)
  const [advanced,setAdvanced]=useState(false)
  const [script,setScript]=useState(false)
  const fileInput=useRef<HTMLInputElement>(null)
  const set=<K extends keyof Settings>(k:K,v:Settings[K])=>changeSettings(s=>({...s,[k]:v}))
  const modelInitialized=useRef(false)
  useEffect(()=>{
    if(!health?.models.length)return
    const best=health.default_model&&health.models.includes(health.default_model)?health.default_model:health.models.includes('small-id')?'small-id':health.models[0]
    if(!modelInitialized.current){
      modelInitialized.current=true
      setSettings(s=>({...s,model:best}));setSharingSettings(s=>({...s,model:best}))
    }else if(!health.models.includes(values.model))changeSettings(s=>({...s,model:best}))
  },[health?.models.join(','),health?.default_model,mode])
  const cutModes=[['off','Off','Pertahankan semua jeda.'],['natural','Natural','Potong jeda panjang, ritme tetap natural.'],['dynamic','Dynamic','Padatkan jeda lebih agresif.']] as const
  const canSubmit=!!file&&checked&&!tooLong&&(isSharing||!!settings.product.trim()&&!!settings.problem.trim())&&!working&&health?.ffmpeg!==false
  return <form onSubmit={e=>{e.preventDefault();if(canSubmit&&file)onCreate(file,values)}} className="new-canvas-form">
    <div className="new-project-scroll canvas-scroll">
      <div className="create-canvas">
        <section className="panel source-panel" aria-labelledby="source-heading">
          <div className="source-head"><div className="section-heading"><div className="section-icon"><Video size={20}/></div><div><h2 id="source-heading">Source video</h2><p>Rekaman mentah dari kamera</p></div></div><div className="content-mode-bar" role="group" aria-label="Content mode">
        <button type="button" className={'mode-choice '+(!isSharing?'selected':'')} aria-pressed={!isSharing} disabled={working} onClick={()=>setMode('affiliate')}><Clapperboard size={17}/> Affiliate</button>
        <button type="button" className={'mode-choice '+(isSharing?'selected':'')} aria-pressed={isSharing} disabled={working} onClick={()=>setMode('sharing')}><Video size={17}/> Sharing</button>
      </div></div>
          <input type="file" accept=".mp4,.mov,.mkv,.m4v,.webm,.avi" hidden ref={fileInput} disabled={working} onChange={e=>{if(e.target.files?.[0])setFile(e.target.files[0])}}/>
          <div className={'drop-zone '+(over?'dragging':'')+(file?' chosen':'')} onDragOver={e=>{e.preventDefault();if(!working)setOver(true)}} onDragLeave={()=>setOver(false)} onDrop={e=>{e.preventDefault();setOver(false);if(!working&&e.dataTransfer.files[0])setFile(e.dataTransfer.files[0])}}>
            <button type="button" className="source-select" disabled={working} onClick={()=>fileInput.current?.click()} aria-label={file?'Ganti source video':'Pilih source video'}>
              <span className="upload-icon">{file?<Film size={28}/>:<Upload size={28}/>}</span>
              {file?<><strong>{file.name}</strong><span>{(file.size/1024/1024).toFixed(1)} MB · Klik untuk mengganti</span></>:<><strong>Drag &amp; drop video di sini</strong><span>atau klik untuk memilih file</span><small>MP4, MOV, MKV, WEBM · Maksimal 60 detik · 2 GB</small></>}
            </button>
            {file&&<button className="text-btn" type="button" disabled={working} onClick={()=>{setFile(null);if(fileInput.current)fileInput.current.value=''}}><X size={14}/> Hapus pilihan</button>}
          </div>
          {file&&<div className={'source-duration '+(tooLong?'invalid':'')} role={tooLong?'alert':'status'}>{!checked?'Memeriksa durasi video…':tooLong?'Durasi '+seconds+' detik melebihi batas '+MAX_SOURCE_SECONDS+' detik. Pilih video yang lebih pendek.':seconds===null?'Durasi akan diverifikasi di laptop (maks. 60 detik).':'Durasi '+Number(seconds.toFixed(3))+' detik · Maksimal 60 detik'}</div>}
          <div className="canvas-spec"><Monitor size={15}/><small>1080 × 1920 · 30 FPS</small><span className="aspect">9:16</span></div>
        </section>
        <section className="panel brief-panel" aria-labelledby="brief-heading">
          <div className="section-heading"><div className="section-icon"><Sparkles size={20}/></div><div><h2 id="brief-heading">{isSharing?"Sharing setup":"Content brief"}</h2><p>{isSharing?"Satu rekaman · edit otomatis":"Konteks dan arah konten"}</p></div></div>
          {isSharing?<><label className="field">Judul video (opsional)<input maxLength={100} disabled={working} placeholder="Nama file jika kosong" value={values.sharing_title??''} onChange={e=>set('sharing_title',e.target.value)}/></label>
          <div className="field"><span>Editing profile</span><SharingProfilePicker value={values.sharing_profile??'cinematic_editorial'} onChange={v=>set('sharing_profile',v)} disabled={working}/></div></>:<>
          <label className="field">Nama produk<input required maxLength={100} disabled={working} placeholder="Contoh: Shampoo" value={settings.product} onChange={e=>set('product',e.target.value)}/></label>
          <label className="field">Permasalahan produk<textarea required maxLength={500} rows={2} disabled={working} placeholder="Masalah yang ingin diselesaikan" value={settings.problem} onChange={e=>set('problem',e.target.value)}/></label>
          <div className="field compact-choice-field"><span id="framework-label">Content framework</span><div className="canvas-choices" role="group" aria-labelledby="framework-label">{FRAMEWORKS.map(([key])=><button type="button" key={key} disabled={working} aria-pressed={key===settings.framework} onClick={()=>set('framework',key)} className={'canvas-choice '+(key===settings.framework?'selected':'')}>{key}</button>)}</div><small>{FRAMEWORKS.find(([key])=>key===settings.framework)?.[1]}</small></div>
          <button type="button" className="canvas-disclosure script-disclosure" aria-expanded={script} aria-controls="reference-script" onClick={()=>{setScript(v=>!v);if(mobile)setAdvanced(false)}}><Plus size={16} className={script?'script-plus-open':''}/><strong>Naskah referensi</strong><small>{settings.reference_script?'Terisi':'Opsional'}</small><ChevronDown size={15} className={script?'rotated':''}/></button>
          <div id="reference-script" hidden={!script}>
            <label className="field"><span className="sr-only">Naskah referensi (opsional)</span><textarea rows={4} maxLength={12000} disabled={working} value={settings.reference_script??''} placeholder="Tempel naskah referensi di sini" onChange={e=>set('reference_script',e.target.value)}/><small>Koreksi konservatif; improvisasi tetap dipertahankan.</small></label>
          </div>
          </>}
          <fieldset className="canvas-cut"><legend><Scissors size={15}/> Smart Auto Cut</legend><div className="canvas-choices">{cutModes.map(([mode,label])=><label key={mode} className={'canvas-choice cut-choice '+(values.cut_mode===mode?'selected':'')}><input type="radio" name="cut-mode" value={mode} checked={values.cut_mode===mode} disabled={working} onChange={()=>changeSettings(s=>({...s,cut_mode:mode,remove_silence:mode!=='off'}))}/><span>{label}</span></label>)}</div><small>{cutModes.find(([mode])=>mode===values.cut_mode)?.[2]} {isSharing?'Jeda panjang saja dipadatkan sebelum transkripsi; ucapan tetap berurutan.':'Diproses sebelum transkripsi.'}</small></fieldset>
        </section>
      </div>
      <section className="panel processing-panel">
        <button type="button" className="canvas-disclosure processing-disclosure" aria-expanded={advanced} aria-controls="processing-fields" onClick={()=>{setAdvanced(v=>!v);if(mobile)setScript(false)}}><Settings2 size={19}/><span><strong>Pengaturan processing</strong><small>{ASR_MODELS.find(([m])=>m===values.model)?.[1]??values.model} · Unmirror {values.unmirror?'ON':'OFF'} · {values.normalize_audio?'Audio normalized':'Original audio'}</small></span><ChevronDown size={17} className={advanced?'rotated':''}/></button>
        <div id="processing-fields" className="canvas-advanced" hidden={!advanced}>
          <div className="compact-toggles"><Toggle label="Unmirror" description="Balik rekaman kamera depan" value={values.unmirror} onChange={v=>set('unmirror',v)} disabled={working}/><Toggle label="Audio normalization" value={values.normalize_audio} onChange={v=>set('normalize_audio',v)} disabled={working}/></div>
          <div><ThemedSelect label="Whisper model" value={values.model} disabled={working} options={ASR_MODELS.map(([m,label])=>[m,label+(health?.models.includes(m)?' · tersedia':' · belum diunduh')])} onChange={v=>set('model',v)}/><label className="field">Kosakata khusus (opsional)<textarea maxLength={300} rows={2} disabled={working} placeholder="Nama brand, nama produk, istilah Inggris dipisahkan koma" value={values.vocabulary} onChange={e=>set('vocabulary',e.target.value)}/><small>Membantu model mengenali istilah; bukan naskah yang dipaksakan.</small></label></div>
        </div>
      </section>
      {health&&!health.ffmpeg&&<div className="notice danger" role="alert"><AlertTriangle size={18}/> FFmpeg belum tersedia. Jalankan setup.bat.</div>}
      {health&&!health.models.includes(values.model)&&<div className="notice" role="status"><AlertTriangle size={18}/><span>Model {values.model} belum tersedia. Jalankan download-model.bat {values.model}.</span></div>}
    </div>
    <footer className="canvas-footer"><div className="footer-status"><strong><HardDrive size={15}/> Local processing</strong><small>MP4 · Portrait · 1080p</small></div><button className="primary canvas-submit" disabled={!canSubmit} type="submit">{working?<LoaderCircle className="spin" size={18}/>:<Sparkles size={18}/>} {working?'Mengunggah video…':'Mulai processing'}<ArrowRight size={18}/></button></footer>
  </form>
}
function App(){
  const [appearance,setAppearance]=useAppearance()
  const notify=useToast()
  const [tab,setTab]=useState<WorkspaceTab>('review')
  const [historyOpen,setHistoryOpen]=useState(false)
  const [historyTab,setHistoryTab]=useState<'projects'|'overview'>('projects')
  useEffect(()=>{if(!historyOpen)setHistoryTab('projects')},[historyOpen])
  const [storageOpen,setStorageOpen]=useState(false)
  const [historyFilter,setHistoryFilter]=useState<Filter>('all')
  const [storageData,setStorageData]=useState<StorageInfo|null>(null)
  const storageEpoch=useRef(0),storageBusy=useRef(false)
  const [storageMutating,setStorageMutating]=useState(false)
  async function refreshStorage(){if(storageBusy.current)return;const n=++storageEpoch.current;try{const next=await storageApi<StorageInfo>('/storage');if(n===storageEpoch.current&&!storageBusy.current)setStorageData(next)}catch(e){if(n===storageEpoch.current)notify('error','Storage: '+String(e))}}
  async function pinProject(id:string,pinned:boolean){
    const previous=storageData?.projects[id];if(!previous||storageBusy.current||!storageData)return
    storageBusy.current=true;setStorageMutating(true);++storageEpoch.current
    const project=projects.find(p=>p.id===id),days=project?.status==='rendered'?storageData.policy.completed_days:storageData.policy.unfinished_days
    const optimistic={...previous,pinned,state:pinned?'pinned':previous.active?'active':'normal',expires_at:pinned?previous.expires_at:Date.now()/1000+days*86400}
    setStorageData(d=>d?applyMeta(d,id,optimistic):d)
    try{const m=await storageApi<Meta>('/projects/'+id+'/pin','PUT',{pinned});setStorageData(d=>d?applyMeta(d,id,{...m,bytes:previous.bytes}):d);notify('success',pinned?'Project berhasil dipin.':'Project berhasil di-unpin.')}
    catch(e){setStorageData(d=>d?applyMeta(d,id,previous):d);notify('error',String(e))}
    finally{storageBusy.current=false;setStorageMutating(false)}
  }
  async function saveStoragePolicy(p:Partial<Policy>){
    if(storageBusy.current||!storageData)throw Error('Perubahan storage sedang diproses.')
    const previous=storageData;const policy={...previous.policy,...p}
    storageBusy.current=true;setStorageMutating(true);++storageEpoch.current
    setStorageData(d=>d?{...d,policy,percent:policy.limit_bytes?Math.round(d.total_bytes/policy.limit_bytes*1000)/10:null}:d)
    try{const next=await storageApi<StorageInfo>('/storage/policy','PUT',policy);setStorageData(next)}
    catch(e){setStorageData(previous);throw e}
    finally{storageBusy.current=false;setStorageMutating(false)}
  }
  useEffect(()=>{void refreshStorage();const t=setInterval(()=>void refreshStorage(),20000);return()=>clearInterval(t)},[])
  const [canvasMode,setCanvasMode]=useState<'video'|'cover'>('video')
  const [coverPicture,setCoverPicture]=useState('')
  const [videoCoverPreview,setVideoCoverPreview]=useState('')
  const [fullCoverProject,setFullCoverProject]=useState<string|null>(null)
  const [studioCover,setStudioCover]=useState<SavedCover|null>(null)
  const videoFrameRef=useRef<HTMLDivElement>(null)
  useEffect(()=>()=>{if(videoCoverPreview)URL.revokeObjectURL(videoCoverPreview)},[videoCoverPreview])
  const [designProject,setDesignProject]=useState<string|null>(null)
  const [studioSaving,setStudioPending]=useState(false)
  const mobile=useMobileDesign()
  const [dragging,setDragging]=useState(false),[moveMode,setMoveMode]=useState(false),[targetIndex,setTargetIndex]=useState(0),[previewHeight,setPreviewHeight]=useState(36)
  const [positionTargets,setPositionTargets]=useState<{video:PositionTarget[];cover:PositionTarget[]}>({video:[],cover:[]})
  const registerPosition=useCallback<RegisterPosition>((kind,targets)=>setPositionTargets(prev=>({...prev,[kind]:targets})),[])
  const [profileChoice,setProfileChoice]=useState<ProfileId|null>(null)
  const [projects,setProjects]=useState<Project[]>([])
  const [health,setHealth]=useState<Health|null>(null)
  const [selected,setSelected]=useState<string|null>(null)
  useEffect(()=>{if(!selected)return;const pulse=()=>void storageApi('/projects/'+selected+'/lease','POST').catch(()=>{});pulse();const t=setInterval(pulse,30000);const resume=()=>{if(document.visibilityState==='visible')pulse()};document.addEventListener('visibilitychange',resume);window.addEventListener('focus',pulse);return()=>{clearInterval(t);document.removeEventListener('visibilitychange',resume);window.removeEventListener('focus',pulse)}},[selected])
  const [draft,setDraft]=useState<Cue[]>([])
  const [revision,setRevision]=useState(-1)
  const [renderConfig,setRenderConfig]=useState<RenderConfig>(BASE)
  const [dirty,setDirty]=useState(false)
  const [configDirty,setConfigDirty]=useState(false)
  const [working,setWorking]=useState(false)
  const [deleteTargetId,setDeleteTargetId]=useState<string|null>(null)
  const deleteOpen=deleteTargetId!==null
  const setDeleteOpen=(open:boolean)=>{if(!open)setDeleteTargetId(null)}
  const [deleteOutputs,setDeleteOutputs]=useState(false)
  const [deleting,setDeleting]=useState(false)
  const [deleteError,setDeleteError]=useState('')
  const deleteDialog=useRef<HTMLDialogElement>(null)
  const lastPollError=useRef('')
  const statusHistory=useRef(new Map<string,string>())
  const [find,setFind]=useState('')
  const [replacement,setReplacement]=useState('')
  const [showFind,setShowFind]=useState(false)
  const [currentTime,setCurrentTime]=useState(0)
  const [videoPlaying,setVideoPlaying]=useState(false)
  const [asrModel,setAsrModel]=useState('small-id')
  const [asrScript,setAsrScript]=useState('')
  const [asrVocabulary,setAsrVocabulary]=useState('')
  const [activeOutput,setActiveOutput]=useState<Output|null>(null)
  const [renderDeleteTarget,setRenderDeleteTarget]=useState<{pid:string;output:Output}|null>(null)
  const [renderDeleting,setRenderDeleting]=useState(false)
  const [renderDeleteError,setRenderDeleteError]=useState('')
  const renderDeleteDialog=useRef<HTMLDialogElement>(null)
  const releaseOutputView=useRef<(()=>Promise<void>)|null>(null)
  const [publicationPending,setPublicationPending]=useState<string|null>(null)
  const publicationInFlight=useRef(false)
  const [colorChoice,setColorChoice]=useState<{id:string;value:ColorTreatment}|null>(null)
  const [hookPreview,setHookPreview]=useState(false)
  const hookPreviewRef=useRef<{start:number;end:number}|null>(null)
  const [overlay,setOverlay]=useState<{id:string;data:OverlayData}|null>(null)
  const [overlayError,setOverlayError]=useState('')
  const refreshGeneration=useRef(0)
  const overlayRequest=useRef(0)
  const videoRef=useRef<HTMLVideoElement>(null)
  useEffect(()=>setVideoPlaying(false),[selected,activeOutput?.id])
  const pendingSeek=useRef<number|null>(null)
  const importRef=useRef<HTMLInputElement>(null)
  const p=projects.find(item=>item.id===selected)
  // Keep final preview protected even when the native video buffer has no
  // outstanding Range request. Lease expires if the browser disappears.
  useEffect(()=>{
    if(!selected||!activeOutput)return
    const viewer=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')
    const path='/projects/'+encodeURIComponent(selected)+'/outputs/'+encodeURIComponent(activeOutput.id)+'/output-view/'+viewer
    let closed=false,inFlight:Promise<unknown>|null=null,release:Promise<void>|null=null
    const pulse=()=>{
      if(closed||inFlight)return
      inFlight=api(path,{method:'POST'}).catch(()=>{}).finally(()=>{inFlight=null})
    }
    const stop=()=>{
      if(release)return release
      closed=true
      clearInterval(timer)
      document.removeEventListener('visibilitychange',resume)
      release=(async()=>{if(inFlight)await inFlight;try{await api(path,{method:'DELETE',keepalive:true})}catch{}})()
      return release
    }
    const resume=()=>{if(document.visibilityState==='visible')pulse()}
    const timer=setInterval(pulse,15000)
    document.addEventListener('visibilitychange',resume)
    releaseOutputView.current=stop
    pulse()
    return()=>{if(releaseOutputView.current===stop)releaseOutputView.current=null;void stop()}
  },[selected,activeOutput?.id])
  useEffect(()=>{
    if(activeOutput&&!p?.outputs.some(o=>o.id===activeOutput.id)){
      const video=videoRef.current
      if(video){video.pause();video.removeAttribute('src');video.load()}
      setActiveOutput(null);setVideoPlaying(false)
    }
  },[p?.outputs,activeOutput?.id])
  useEffect(()=>{
    const dialog=renderDeleteDialog.current
    if(renderDeleteTarget&&dialog&&!dialog.open)dialog.showModal()
    if(!renderDeleteTarget&&dialog?.open)dialog.close()
  },[renderDeleteTarget])
  const affiliate=!!p&&p.settings.content_mode!=='sharing'
  const framing=useFramingDraft(affiliate&&p?{id:p.id,revision:p.revision,framingRevision:p.framing_revision??0,value:normalizeFraming(p.settings.framing??DEFAULT_FRAMING)}:null,(id,saved)=>{
    refreshGeneration.current++
    setProjects(old=>old.map(item=>item.id===id?{...item,framing_revision:saved.framing_revision,settings:{...item.settings,framing:saved.framing}}:item))
  })
  const studioPending=studioSaving||dragging||framing.pending
  const [safeZone,setSafeZone]=useState(true)
  const [subtitleBounds,setSubtitleBounds]=useState<Bounds|null>(null)
  const boundsRef=useRef<Bounds|null>(null)
  const onSubtitleBounds=useCallback((b:Bounds|null)=>{boundsRef.current=b;setSubtitleBounds(old=>JSON.stringify(old)===JSON.stringify(b)?old:b)},[])
  const snapPosition=useCallback(()=>{const bounds=safeZone&&affiliate?boundsRef.current:null;return (start:{x:number;y:number},next:{x:number;y:number})=>snapSubtitle(start,next,bounds)},[safeZone,affiliate])
  useEffect(()=>{setSafeZone(true);onSubtitleBounds(null)},[selected,onSubtitleBounds])

  const deleteTarget=projects.find(item=>item.id===deleteTargetId)
  const deletingActive=deleting&&deleteTargetId===selected
  const approved=p&&p.approved_revision===p.revision&&p.cues.length>0
  const isBusy=!!p&&busy(p)
  const initialBusy=isBusy&&!!p&&!p.cues.length&&['prepare','transcribe'].includes(p.stage)
  const coverConfig=p?.settings.video_cover??DEFAULT_VIDEO_COVER
  const serverDesign=p?.settings.thumbnail_studio||p?.settings.smart_thumbnail
  // Auto Save sends the freshly committed revision before the next /projects poll.
  // A later authoritative revision from another device takes precedence.
  const savedCover:SavedCover|null=p?(studioCover?.id===p.id&&studioCover.revision>=(p.thumbnail_revision??0)?studioCover:
    {id:p.id,revision:p.thumbnail_revision??0,config:coverConfig,designKey:serverDesign?JSON.stringify(serverDesign):'',picture:''}):null
  const fullRequested=!!p&&fullCoverProject===p.id
  const fullActive=fullRequested&&!!savedCover?.config.enabled&&!!savedCover.designKey&&canvasMode==='video'&&!videoCoverPreview&&!activeOutput&&tab==='design'&&!isBusy
  useEffect(()=>{if(fullRequested&&savedCover&&(!savedCover.config.enabled||!savedCover.designKey))setFullCoverProject(null)},[fullRequested,savedCover?.config.enabled,savedCover?.designKey])

  // A URL pins a byte representation. Prefer a completed lightweight
  // proxy only at a safe pause; never change the source mid-play or mid-seek.
  const previewSelection=useRef<{id:string;variant:string;version?:string;failed?:boolean}|null>(null)
  const [,mediaChanged]=useState(0)
  const signalMedia=()=>mediaChanged(n=>n+1)
  const [buffering,setBuffering]=useState(false)
  const [playbackError,setPlaybackError]=useState(false)
  const [pageVisible,setPageVisible]=useState(()=>document.visibilityState==='visible')
  useEffect(()=>{
    const change=()=>setPageVisible(document.visibilityState==='visible')
    document.addEventListener('visibilitychange',change)
    return ()=>document.removeEventListener('visibilitychange',change)
  },[])
  const videoVisible=pageVisible&&!historyOpen&&canvasMode==='video'&&!initialBusy&&!deletingActive
  const saveData=(navigator as Navigator&{connection?:{saveData?:boolean}}).connection?.saveData
  if(!p||!p.has_preview||initialBusy)previewSelection.current=null
  else if(previewSelection.current?.id!==p.id)previewSelection.current={id:p.id,variant:p.preview_variant??'prepared.mp4',version:p.preview_version}
  const previewVariant=previewSelection.current?.variant??'prepared.mp4'
  const previewVersion=previewSelection.current?.version
  const previewSrc=p?'/api/projects/'+p.id+'/preview?variant='+encodeURIComponent(previewVariant)+(previewVersion?'&version='+encodeURIComponent(previewVersion):''):''
  const mediaSrc=videoCoverPreview||(activeOutput&&p?'/api/projects/'+p.id+'/outputs/'+activeOutput.id+'/video':previewSrc)
  const framed=affiliate&&!activeOutput&&!videoCoverPreview&&framing.value.scale>100
  const zoneVisible=affiliate&&safeZone&&canvasMode==='video'&&!videoCoverPreview&&!fullActive

  useEffect(()=>{setPlaybackError(false);setBuffering(false)},[mediaSrc])
  useLayoutEffect(()=>{
    const selection=previewSelection.current,video=videoRef.current
    if(!p||!selection||!video||!p.preview_variant)return
    if(!canSwitchProxy({current:selection.variant,preferred:p.preview_variant,failed:!!selection.failed,visible:videoVisible,paused:video.paused,seeking:video.seeking,ready:video.readyState>=1,blocked:!!(activeOutput||videoCoverPreview||fullActive||hookPreviewRef.current||pendingSeek.current!==null||dragging||moveMode||deleteOpen||videoPlaying)}))return
    pendingSeek.current=video.currentTime
    previewSelection.current={id:p.id,variant:p.preview_variant,version:p.preview_version}
    signalMedia()
  })
  const handlePlaybackError=()=>{
    if(deletingActive)return
    const selection=previewSelection.current
    if(p&&selection&&selection.variant!=='prepared.mp4'&&!activeOutput&&!videoCoverPreview){
      pendingSeek.current=fullActive?0:pendingSeek.current??currentTime
      previewSelection.current={id:p.id,variant:'prepared.mp4',version:p.preview_master_version,failed:true}
      signalMedia()
    }else{setPlaybackError(true);setBuffering(false)}
  }

  useEffect(()=>{if(tab==='design'&&p?.has_preview&&!isBusy)setDesignProject(p.id)},[tab,p?.id,p?.has_preview,isBusy])
  const colorLocked=p?.smart_color?.locked??!!p?.settings.warm_grade
  const savedColor:ColorTreatment=p?.smart_color?.requested??p?.settings.color_treatment??'natural'
  const draftColor:ColorTreatment=colorChoice&&colorChoice.id===p?.id?colorChoice.value:savedColor
  const colorDirty=!colorLocked&&draftColor!==savedColor
  const colorPreview=colorLocked?'none':COLOR_FILTERS[draftColor]
  const currentProfile=p?matchProfile(configFrom(p.settings),savedColor,undefined,colorLocked):'custom'
  const showCover=(force=false)=>{if(fullRequested&&!force)return;setFullCoverProject(null);setVideoCoverPreview('');videoRef.current?.pause();stopHookPreview();setCanvasMode('cover')}
  const openFullCover=()=>{if(!p)return;videoRef.current?.pause();pendingSeek.current=null;stopHookPreview();setActiveOutput(null);setVideoCoverPreview('');setCanvasMode('video');setMoveMode(false);setFullCoverProject(p.id)}
  const closeFullCover=()=>{videoRef.current?.pause();setFullCoverProject(null)}
  const switchTab=(next:WorkspaceTab)=>{if(studioPending&&next!=='design'){notify('info','Tunggu penyimpanan Design Studio.');return}setTab(next);if(next!=='design'){setFullCoverProject(null);setVideoCoverPreview('');setCanvasMode('video')}}

  const stopHookPreview=()=>{hookPreviewRef.current=null;setHookPreview(false)}
  const monitorHook=(video:HTMLVideoElement)=>{
    const clip=hookPreviewRef.current
    if(clip&&video.currentTime>=clip.end&&!video.seeking){
      video.pause();stopHookPreview()
    }
  }
  const playHook=(video:HTMLVideoElement)=>{
    void video.play().catch(()=>notify('info','Tekan Play pada video untuk preview hook.'))
  }
  async function refresh(){
    const g=++refreshGeneration.current
    try{
      const [ps,h]=await Promise.all([api<Project[]>('/projects'),api<Health>('/health')])
      if(g!==refreshGeneration.current)return
      lastPollError.current=''
      for(const item of ps){
        const previous=statusHistory.current.get(item.id)
        if(previous&&['queued','processing','rendering'].includes(previous)&&!busy(item)){
          const name=item.settings.product
          if(item.status==='error')notify('error',name+' · '+(item.error||item.message))
          else if(item.status==='waiting_memory')notify('warning',name+' · Menunggu RAM. Project tetap disimpan.')
          else if(item.status==='ready_to_retry')notify('info',name+' · RAM sudah diperiksa. Coba lagi dari project.')
          else if(item.status==='rendered')notify('success',name+' · Render selesai.')
          else if(item.status==='needs_review')notify('success',name+' · Processing selesai. Subtitle siap direview.')
        }
      }
      statusHistory.current=new Map(ps.map(item=>[item.id,item.status]))
      setProjects(ps);setHealth(h)
    }catch(e){
      if(g===refreshGeneration.current&&String(e)!==lastPollError.current){
        lastPollError.current=String(e);notify('error','Gagal memuat status Studio. '+String(e))
      }
    }
  }
  useEffect(()=>{void refresh();const t=setInterval(()=>void refresh(),1800);return()=>clearInterval(t)},[])
  useEffect(()=>{
    if(p&&p.revision!==revision&&!dirty){setDraft(p.cues);setRevision(p.revision)}
    if(p&&!configDirty)setRenderConfig(configFrom(p.settings))
  },[p?.id,p?.revision,p?.settings.style,p?.settings.caption_mode,p?.settings.motion,p?.settings.auto_zoom,p?.settings.music,p?.settings.music_volume,p?.settings.noise_reduction,dirty,configDirty,revision])
  // timeupdate can be too infrequent for fast syllables. Update while the
  // source preview plays, not while paused or viewing the burned-in final MP4.
  useEffect(()=>{
    const video=videoRef.current
    if(!video||activeOutput)return
    let frame=0,last=0
    const tick=(now:number)=>{
      if(video.paused||video.ended)return
      if(now-last>=30){if(tab==='review'||dirty||configDirty||!overlay)setCurrentTime(video.currentTime);monitorHook(video);last=now}
      frame=requestAnimationFrame(tick)
    }
    const stop=()=>{cancelAnimationFrame(frame);setCurrentTime(video.currentTime);if(video.ended)stopHookPreview()}
    const start=()=>{cancelAnimationFrame(frame);last=0;frame=requestAnimationFrame(tick)}
    video.addEventListener('play',start)
    video.addEventListener('pause',stop)
    video.addEventListener('ended',stop)
    if(!video.paused)start()
    return()=>{cancelAnimationFrame(frame);video.removeEventListener('play',start);video.removeEventListener('pause',stop);video.removeEventListener('ended',stop)}
  },[p?.id,p?.has_preview,activeOutput?.id,deletingActive,tab,dirty,configDirty,overlay])
  useEffect(()=>{
    if(p){setAsrModel(p.settings.model);setAsrVocabulary(p.settings.vocabulary??'');setAsrScript(p.settings.reference_script??'')}
  },[p?.id,p?.settings.model,p?.settings.vocabulary,p?.settings.reference_script])
  const replaceProject=(next:Project)=>{statusHistory.current.set(next.id,next.status);setProjects(old=>[next,...old.filter(x=>x.id!==next.id)]);setDraft(next.cues);setRevision(next.revision);setDirty(false);setRenderConfig(configFrom(next.settings));setConfigDirty(false)}
  const chooseGeneration=useRef(0)
  const choose=async(id:string|null)=>{if(studioPending){notify('info','Tunggu penyimpanan Design Studio.');return}
    if((dirty||configDirty||colorDirty||profileChoice)&&!window.confirm('Perubahan belum disimpan. Tinggalkan project ini?'))return
    const generation=++chooseGeneration.current
    if(id){try{await storageApi('/projects/'+id+'/lease','POST')}catch(e){notify('error',String(e));void refresh();void refreshStorage();return}}
    if(generation!==chooseGeneration.current)return
    // Explicitly reopening the project starts a fresh preview session.
    previewSelection.current=null
    setPlaybackError(false);setBuffering(false)
    if(id===selected){const video=videoRef.current;if(video){video.pause();video.load()}}
    setHistoryOpen(false);setTab('review');setFullCoverProject(null);setStudioCover(null);setCanvasMode('video');setCoverPicture('');setVideoCoverPreview('');setDesignProject(null);setProfileChoice(null);stopHookPreview();setColorChoice(null);setOverlay(null);setOverlayError('');setSelected(id);setDirty(false);setConfigDirty(false);setRevision(-1);setDraft([]);setActiveOutput(null);setCurrentTime(0);setVideoPlaying(false);pendingSeek.current=null
  }
  useEffect(()=>{
    const dialog=deleteDialog.current
    if(deleteOpen&&dialog&&!dialog.open)dialog.showModal()
    if(!deleteOpen&&dialog?.open)dialog.close()
  },[deleteOpen])
  const openDelete=(item:Project)=>{
    if(busy(item)||working||deleting||studioPending)return
    setDeleteOutputs(false);setDeleteError('');setDeleteTargetId(item.id)
  }
  const deleteProject=async()=>{
    if(!deleteTarget||busy(deleteTarget)||working||deleting)return
    const id=deleteTarget.id
    const isActive=id===selected
    const label=deleteTarget.settings.product
    setDeleteError('')
    // Only release file handles if deleting the current project. Deleting a
    // different history row cannot unmount the active player or discard drafts.
    if(isActive){
      stopHookPreview()
      const video=videoRef.current
      if(video){pendingSeek.current=video.currentTime;video.pause();video.removeAttribute('src');video.load()}
    }
    flushSync(()=>{setDeleting(true);setWorking(true)})
    try{
      const result=await api<{id:string;deleted:boolean;cleanup_pending:string[]}>('/projects/'+encodeURIComponent(id)+'?delete_outputs='+deleteOutputs,{method:'DELETE'})
      if(!result.deleted)throw new Error('Penghapusan belum dikonfirmasi.')
      refreshGeneration.current++;statusHistory.current.delete(id)
      setProjects(old=>old.filter(x=>x.id!==id))
      if(isActive){
        overlayRequest.current++
        setTab('review');setFullCoverProject(null);setStudioCover(null);setCanvasMode('video');setCoverPicture('');setVideoCoverPreview('');setDesignProject(null);setProfileChoice(null);setSelected(null);setColorChoice(null);setDirty(false);setConfigDirty(false);setRevision(-1);setDraft([]);setActiveOutput(null);setCurrentTime(0);setVideoPlaying(false);pendingSeek.current=null;setOverlay(null);setOverlayError('')
      }
      setDeleteOpen(false)
      notify('success',label+' · '+(deleteOutputs?'Project dan output terkait dihapus.':'Project dihapus. Output final dan thumbnail tetap tersimpan di folder output.'))
      if(result.cleanup_pending.length)notify('warning','Project dihapus, tetapi pembersihan folder belum selesai. Periksa log: '+result.cleanup_pending.join(', '))
      void refresh();void refreshStorage()
    }catch(e){setDeleteError((e as Error).message)}
    finally{setDeleting(false);setWorking(false)}
  }
  const deleteRender=async()=>{
    const target=renderDeleteTarget
    if(!target||renderDeleting||working||studioPending||publicationInFlight.current)return
    const project=projects.find(item=>item.id===target.pid)
    if(!project||busy(project)||!project.outputs.some(o=>o.id===target.output.id)){
      setRenderDeleteError('Hasil render sudah tidak tersedia atau project sedang diproses.');return
    }
    setRenderDeleteError('')
    flushSync(()=>{setRenderDeleting(true);setWorking(true)})
    try{
      if(selected===target.pid&&activeOutput?.id===target.output.id){
        const release=releaseOutputView.current
        const video=videoRef.current
        if(video){video.pause();video.removeAttribute('src');video.load()}
        flushSync(()=>{setActiveOutput(null);setVideoPlaying(false);setCurrentTime(0);pendingSeek.current=null})
        if(release)await release()
      }
      const result=await api<{id:string;deleted:boolean;cleanup_pending:string[];project:Project}>('/projects/'+encodeURIComponent(target.pid)+'/outputs/'+encodeURIComponent(target.output.id),{method:'DELETE'})
      if(!result.deleted)throw new Error('Penghapusan belum dikonfirmasi.')
      refreshGeneration.current++
      // Merge only the output mutation, preserving locally unsaved subtitle
      // and editing settings and any newer publication state from polling.
      setProjects(old=>old.map(item=>{
        if(item.id!==target.pid)return item
        const outputs=item.outputs.filter(o=>o.id!==target.output.id)
        const next=result.project
        return item.updated_at<=next.updated_at?{...item,outputs,status:next.status,stage:next.stage,progress:next.progress,message:next.message,error:next.error,updated_at:next.updated_at}:{...item,outputs}
      }))
      setRenderDeleteTarget(null)
      notify('success','Hasil render dihapus. Project tetap tersimpan.')
      if(result.cleanup_pending.length)notify('warning','Output dihapus dari Studio, tetapi folder belum sepenuhnya dibersihkan. Periksa log.')
    }catch(e){setRenderDeleteError((e as Error).message)}
    finally{setRenderDeleting(false);setWorking(false);void refresh();void refreshStorage()}
  }
  const togglePublication=async(pid:string,o:Output)=>{
    if(publicationInFlight.current)return
    publicationInFlight.current=true;setPublicationPending(o.id)
    const published=!o.published_at
    try{
      const next=await api<PublicationState>('/projects/'+encodeURIComponent(pid)+'/outputs/'+encodeURIComponent(o.id)+'/publication',{...payload({published,publication_revision:o.publication_revision??0}),method:'PUT'})
      refreshGeneration.current++
      setProjects(old=>old.map(item=>item.id===pid?{...item,outputs:item.outputs.map(output=>output.id===o.id&&(output.publication_revision??0)<=next.publication_revision?{...output,...next}:output)}:item))
      notify('success',published?'Output ditandai Published.':'Tanda Published dibatalkan.')
    }catch(e){notify('error',(e as Error).message)}
    finally{publicationInFlight.current=false;setPublicationPending(null);void refresh()}
  }
  const action=async(fn:()=>Promise<Project>,message?:string)=>{
    if(framing.pending){notify('info','Tunggu Auto Save Framing.');return}
    setWorking(true)
    try{const next=await fn();refreshGeneration.current++;replaceProject(next);if(message)notify('success',message);else if(busy(next))notify('info',next.status==='rendering'||next.stage==='render'?'Rendering masuk antrean.':'Processing masuk antrean.')}catch(e){notify('error',(e as Error).message)}finally{setWorking(false)}
  }
  async function create(file:File,s:Settings){
    setWorking(true)
    try{const form=new FormData();form.append('video',file);form.append('config',JSON.stringify(s));const next=await api<Project>('/projects',{method:'POST',body:form});replaceProject(next);setTab('review');setFullCoverProject(null);setStudioCover(null);setCanvasMode('video');setCoverPicture('');setVideoCoverPreview('');setDesignProject(null);setProfileChoice(null);setColorChoice(null);setSelected(next.id);setActiveOutput(null);notify('info','Project dibuat. Processing dimulai.')}catch(e){notify('error',(e as Error).message)}finally{setWorking(false)}
  }
  const edit=(next:Cue[])=>{if(hookPreviewRef.current){videoRef.current?.pause();stopHookPreview()}setDraft(next);setDirty(true)}
  const cueEdit=(i:number,data:Partial<Cue>)=>edit(draft.map((c,j)=>i===j?{...c,...data,words:[]}:c))
  const split=(i:number)=>{
    const c=draft[i],tokens=c.text.trim().split(/\s+/)
    if(tokens.length<2){notify('warning','Subtitle perlu minimal dua kata untuk split.');return}
    const midpoint=Math.ceil(tokens.length/2),aligned=c.words?.length===tokens.length
    const at=aligned?c.words![midpoint].start:c.start+(c.end-c.start)*midpoint/tokens.length
    if(at<=c.start||at>=c.end){notify('warning','Timing split tidak valid.');return}
    const boundary=Math.round(at*1000)/1000
    edit([...draft.slice(0,i),{start:c.start,end:boundary,text:tokens.slice(0,midpoint).join(' '),words:aligned?c.words!.slice(0,midpoint):[]},{start:boundary,end:c.end,text:tokens.slice(midpoint).join(' '),words:aligned?c.words!.slice(midpoint):[]},...draft.slice(i+1)])
  }
  const merge=(i:number)=>{if(i<draft.length-1){const a=draft[i],b=draft[i+1];edit([...draft.slice(0,i),{start:a.start,end:b.end,text:a.text+' '+b.text,words:a.words?.length===a.text.trim().split(/\s+/).length&&b.words?.length===b.text.trim().split(/\s+/).length?[...a.words,...b.words]:[]},...draft.slice(i+2)])}}
  const save=()=>p&&action(()=>api<Project>('/projects/'+p.id+'/review',{...payload({revision,cues:draft.map(({start,end,text})=>({start,end,text}))}),method:'PUT'}),'Subtitle tersimpan.')
  const saveConfig=()=>p&&action(async()=>{const next=await api<Project>('/projects/'+p.id+'/render-config',{...payload(renderConfig),method:'PUT'});return next},'Editing settings tersimpan.')
  const applyProfile=()=>p&&profileChoice&&action(async()=>{
    const next=await api<Project>('/projects/'+p.id+'/render-profile',{...payload({revision,profile:profileChoice}),method:'PUT'})
    setProfileChoice(null);setColorChoice(null);setCanvasMode('video')
    if(activeOutput){pendingSeek.current=currentTime;setActiveOutput(null)}
    return next
  },'Editing profile diterapkan. Cut dan approval subtitle tidak berubah.')
  const pickColor=(value:ColorTreatment)=>{
    if(!p||colorLocked)return
    setCanvasMode('video');setColorChoice({id:p.id,value})
    if(activeOutput){stopHookPreview();pendingSeek.current=currentTime;setActiveOutput(null)}
  }
  const applyColor=()=>p&&action(async()=>{
    const next=await api<Project>('/projects/'+p.id+'/render-color',{...payload({revision,color_treatment:draftColor}),method:'PUT'})
    setColorChoice(null);return next
  },'Warna diterapkan. Approval subtitle tetap sama.')
  const seek=(t:number)=>{setFullCoverProject(null);setCanvasMode('video');stopHookPreview();if(activeOutput){pendingSeek.current=t;setCurrentTime(t);setActiveOutput(null)}else if(videoRef.current){if(videoRef.current.readyState===0||pendingSeek.current!==null)pendingSeek.current=t;else videoRef.current.currentTime=t;setCurrentTime(t)}}
  const chooseHook=(index:number|null)=>p&&action(()=>api<Project>('/projects/'+p.id+'/opening-hook',{...payload({revision,cue_index:index}),method:'PUT'}),index===null?'Opening hook dinonaktifkan.':'Opening hook tersimpan.')
  const previewHook=(clip:HookCandidate)=>{
    setCanvasMode('video')
    hookPreviewRef.current={start:clip.start,end:clip.end};setHookPreview(true)
    const video=videoRef.current
    if(activeOutput||!video||video.readyState===0){
      pendingSeek.current=clip.start;setActiveOutput(null)
    }else{
      video.currentTime=clip.start;setCurrentTime(clip.start);playHook(video)
    }

  }
  useEffect(()=>{stopHookPreview()},[p?.id,p?.revision])
  const chosenHook=p?.opening_hook?.selected
  const suggestedHook=p?.opening_hook?.recommended
  const eligibleHooks=new Set(p?.opening_hook?.eligible_indices??[])
  const hookDisabled=isBusy||working||dirty||configDirty||framing.pending||revision!==p?.revision
  // Fetch the persisted full timeline on project/revision/style changes, never per frame.
  useEffect(()=>{
    if(!p?.has_preview||initialBusy)return
    const id=p.id,seq=++overlayRequest.current
    const ac=new AbortController()
    setOverlayError('')
    api<OverlayData>('/projects/'+id+'/visuals/subtitle-overlay',{signal:ac.signal,cache:'no-store'}).then(data=>{
      if(seq===overlayRequest.current&&!ac.signal.aborted)setOverlay({id,data})
    }).catch(e=>{if(!ac.signal.aborted&&seq===overlayRequest.current)setOverlayError(String(e))})
    return()=>ac.abort()
  },[p?.id,p?.has_preview,p?.revision,p?.visual_revision,p?.settings.style,p?.settings.caption_mode,initialBusy])
  const readyOverlay=overlay?.id===p?.id&&overlay?.data.revision===p?.revision&&overlay?.data.visual_revision===(p?.visual_revision??0)?overlay.data:null
  const applyOverlay=(raw:unknown,data:OverlayData)=>{
    const next=raw as Project
    // Invalidate an in-flight project poll and prior timeline requests.
    refreshGeneration.current++;overlayRequest.current++
    const {subtitle_overlay:_,...project}=next as Project & {subtitle_overlay?:OverlayData}
    setProjects(old=>old.map(x=>x.id===project.id?project:x))
    setOverlay({id:project.id,data});setOverlayError('')
    if(activeOutput){pendingSeek.current=currentTime;setActiveOutput(null)}
  }
  const previousTranscript=p?.transcript_backups?.at(-1)
  const currentCue=draft.find(c=>c.start<=currentTime&&currentTime<c.end)
  const activeWord=currentCue&&renderConfig.caption_mode==='word'?activeWordIndex(currentCue,currentTime):-1
  const stages=[{label:'Preprocessing',icon:Scissors},{label:'Transkripsi',icon:AudioLines},{label:'Review',icon:Captions},{label:'Rendering',icon:Film}]
  const stageIndex=p?(['prepare','transcribe','review','render','done'].indexOf(p.stage)):0
  const mobileFocus=mobile&&!!p&&!historyOpen
  const mobilePreview=mobileFocus&&!!p?.has_preview&&!deletingActive&&!initialBusy
  const mobileDesign=mobilePreview&&tab==='design'
  const [previewInfo,setPreviewInfo]=useState(false)
  useEffect(()=>setPreviewInfo(false),[selected,tab,historyOpen])
  const exitFocus=()=>{
    if(studioPending){notify('info','Tunggu penyimpanan Design Studio.');return}
    if((dirty||configDirty||colorDirty||profileChoice)&&!window.confirm('Perubahan belum disimpan. Kembali ke Project History? Draft tetap ada selama project ini dipilih.'))return
    videoRef.current?.pause();setHistoryOpen(true);void refresh();void refreshStorage()
  }
  const positionTarget=positionTargets[canvasMode]?.[targetIndex]??positionTargets[canvasMode]?.[0]
  useEffect(()=>{setMoveMode(false);setTargetIndex(0)},[canvasMode,selected,mobileDesign])
  return <div className={'app workspace-shell sidebar-free '+(p?'project-workspace ':'new-workspace ')+(mobile?' mobile-shell ':'')+(mobileFocus?' mobile-focus ':'')+(mobilePreview?' mobile-design ':'')+(mobile&&historyOpen?' mobile-history ':'')+(historyOpen&&historyTab==='overview'?' overview-open ':'')+(mobile&&!p&&!historyOpen?' mobile-create ':'')+(dragging?' mobile-dragging':'')} style={mobilePreview?{'--mobile-preview-height':previewHeight+'dvh'} as React.CSSProperties:undefined}>
    <main className="main">
      {mobileFocus&&p&&<header className="focus-header"><button type="button" className="icon-btn focus-back" aria-label="Kembali ke Project History" title="Project History" disabled={working||deleting||dragging} onClick={exitFocus}><ArrowLeft size={21}/></button><div className="focus-title"><strong>{p.settings.product}</strong><small>{p.settings.framework}</small></div><Badge p={p}/></header>}
      <nav className="studio-navigation" aria-label="Project navigation">
        <div className="nav-brand"><div className="brand-mark"><Clapperboard size={19}/></div><strong>Affiliate Auto Studio</strong></div>
        <div className="nav-links"><button className={!historyOpen&&!p?'selected':''} disabled={working} onClick={()=>choose(null)} aria-label="Project baru"><Plus size={17}/><span>New Project</span></button><button className={historyOpen?'selected':''} disabled={working||framing.pending} onClick={()=>{setHistoryOpen(v=>!v);void refresh();void refreshStorage()}} aria-label="Project History"><History size={17}/><span>Project History</span></button></div>
        <StorageButton data={storageData} onClick={()=>setStorageOpen(true)}/>
        <AppearanceToolbar value={appearance} onChange={setAppearance}/>
      </nav>
      <header className={"topbar"+(historyOpen?" history-heading":"")}><div className="topbar-title">{!historyOpen&&<span className="eyebrow"><span className="online-dot"/> WORKSPACE / {historyOpen?'HISTORY':p?'PROJECT':'NEW PROJECT'}</span>}<h1>{historyOpen?'Project History':p?p.settings.product:'Buat project baru'}</h1>{!historyOpen&&<p>{p?p.original_name:'Siapkan video dan arah konten.'}</p>}</div><div className="header-right"><details className="studio-health"><summary>Local studio · v{health?.version??'—'}</summary><div>FFmpeg: {health?.ffmpeg?'Ready':'Not ready'}<br/>Whisper: {health?.models.join(', ')||'Setup needed'}<br/><button className="text-btn" onClick={()=>void refresh()}>Refresh status</button></div></details><ReleaseHistory version={health?.version}/>{p&&!historyOpen&&<Badge p={p}/>}</div></header>
      <StorageModal open={storageOpen} data={storageData} onSave={saveStoragePolicy} refresh={async()=>{await refreshStorage();void refresh()}} onClose={()=>setStorageOpen(false)} onFilter={f=>{setHistoryFilter(f);setHistoryTab('projects');setHistoryOpen(true);setStorageOpen(false)}}/>
      {historyOpen&&<>
        <div className="history-view-tabs" role="tablist" aria-label="Project History view">
          {(['projects','overview'] as const).map((name,i)=><button key={name} id={'history-tab-'+name} role="tab" aria-controls={'history-panel-'+name} aria-selected={historyTab===name} tabIndex={historyTab===name?0:-1} className={historyTab===name?'selected':''} onClick={()=>setHistoryTab(name)} onKeyDown={e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();const next=e.key==='Home'?'projects':e.key==='End'?'overview':i===0?'overview':'projects';setHistoryTab(next);document.getElementById('history-tab-'+next)?.focus()}}}>{name==='projects'?'Projects':'Overview'}</button>)}
        </div>
        <div id="history-panel-projects" className="history-projects-pane" role="tabpanel" aria-labelledby="history-tab-projects" hidden={historyTab!=='projects'}>
          <ProjectHistory projects={projects} data={storageData} filter={historyFilter} setFilter={setHistoryFilter} onOpen={id=>{if(id===selected){setHistoryOpen(false);return}choose(id)}} onDelete={openDelete} onPin={pinProject} pinning={storageMutating} busy={busy} working={working||deleting} statusLabels={statusLabels}/>
        </div>
        {historyTab==='overview'&&<div id="history-panel-overview" className="history-overview-pane" role="tabpanel" aria-labelledby="history-tab-overview"><ContentOverview refreshKey={JSON.stringify(projects.map(p=>[p.id,p.outputs.map(o=>[o.id,o.publication_revision??0])]).sort((a,b)=>String(a[0]).localeCompare(String(b[0]))))}/></div>}
      </>}
      <dialog ref={deleteDialog} className="delete-dialog" aria-labelledby="delete-title" onCancel={e=>{e.preventDefault();if(!deleting)setDeleteOpen(false)}}>
        <div className="delete-heading"><div className="delete-symbol"><Trash2 size={23}/></div><div><h2 id="delete-title">Hapus project?</h2><p>{deleteTarget?.settings.product}</p></div></div>
        <p>Video sumber, preview, subtitle, dan data project akan dihapus permanen dari Studio.</p>
        <label className="delete-option"><input type="checkbox" checked={deleteOutputs} disabled={deleting||!deleteTarget?.outputs.length} onChange={e=>setDeleteOutputs(e.target.checked)}/><span><strong>Hapus juga hasil render dan thumbnail</strong><small>{deleteTarget?.outputs.length??0} output tercatat. Jika tidak dicentang, file tetap tersimpan di folder output.</small></span></label>
        {deleteError&&<div role="alert" className="notice danger"><AlertTriangle size={18}/><span>{deleteError}</span></div>}
        {deleteTarget&&busy(deleteTarget)&&<p className="delete-warning">Project sedang diproses. Tunggu hingga selesai.</p>}
        <div className="delete-actions"><button className="secondary" autoFocus disabled={deleting} onClick={()=>setDeleteOpen(false)}>Batal</button><button className="delete-confirm" disabled={deleting||working||!deleteTarget||busy(deleteTarget)} onClick={()=>void deleteProject()}>{deleting?<LoaderCircle className="spin" size={17}/>:<Trash2 size={17}/>} {deleting?'Menghapus…':'Hapus permanen'}</button></div>
      </dialog>
      <dialog ref={renderDeleteDialog} className="delete-dialog" aria-labelledby="render-delete-title" onCancel={e=>{e.preventDefault();if(!renderDeleting)setRenderDeleteTarget(null)}}>
        <div className="delete-heading"><div className="delete-symbol"><Trash2 size={23}/></div><div><h2 id="render-delete-title">Hapus hasil render?</h2><p>{renderDeleteTarget?.output.video_filename??renderDeleteTarget?.output.folder}</p></div></div>
        <p>Video final, thumbnail dan folder render ini akan dihapus permanen. Project, subtitle, serta statistik produksi tetap tersimpan.</p>
        {renderDeleteTarget?.output.published_at&&<p className="delete-warning">Output sudah ditandai Published. Status historis tetap tercatat di Overview.</p>}
        {renderDeleteError&&<div role="alert" className="notice danger"><AlertTriangle size={18}/><span>{renderDeleteError}</span></div>}
        <div className="delete-actions"><button className="secondary" autoFocus disabled={renderDeleting} onClick={()=>setRenderDeleteTarget(null)}>Batal</button><button className="delete-confirm" disabled={renderDeleting||working||!renderDeleteTarget} onClick={()=>void deleteRender()}>{renderDeleting?<LoaderCircle className="spin" size={17}/>:<Trash2 size={17}/>} {renderDeleting?'Menghapus…':'Hapus render'}</button></div>
      </dialog>
      <div className="workspace-content" hidden={historyOpen}>
      {!p?<NewProject health={health} onCreate={create} working={working} mobile={mobile}/>:<>
        <div className="steps">{stages.map(({label,icon:Icon},i)=><div key={label} className={'step '+(stageIndex>=i?'current':'')+(stageIndex>i?' complete':'')}><div className="step-icon">{stageIndex>i?<Check size={15}/>:<Icon size={17}/>}</div><span>{label}</span>{i!==3&&<div className="step-line"/>}</div>)}</div>
        {isBusy&&<section className="panel progress-card"><div className="progress-head"><div className="working-icon"><LoaderCircle className="spin" size={25}/></div><div><h2>{p.message}</h2><p>Proses berlangsung di laptop. Biarkan server tetap berjalan.</p></div><strong>{p.progress}%</strong></div><div className="progress-track"><div style={{width:p.progress+'%'}}/></div></section>}
        {p.error&&<div className={'notice '+(p.status==='ready_to_retry'?'success':p.status==='waiting_memory'?'':'danger')} role="status"><AlertTriangle size={19}/><div><strong>{p.status==='ready_to_retry'?'Siap dicoba lagi':p.status==='waiting_memory'?'Menunggu RAM':'Proses mengalami kendala'}</strong><p>{p.message}</p>{['prepare','transcribe'].includes(p.stage)&&!p.cues.length&&(!p.recovery||p.recovery.retry)&&<button className="secondary" disabled={working||isBusy} onClick={()=>action(()=>api('/projects/'+p.id+'/retry',{method:'POST'}))}><RotateCcw size={15}/> Coba lagi</button>}{p.recovery&&<button className="text-btn" disabled={working} onClick={()=>void refresh()}><RefreshCw size={14}/> Periksa RAM</button>}</div></div>}
        {p.processing_report&&!isBusy&&<details className="processing-report"><summary>Processing terakhir · {p.processing_report.total_seconds.toFixed(1)} detik</summary><div>{p.processing_report.stages.map((s,i)=><div key={i}>{({preflight:'Pemeriksaan awal',preprocess:'Preprocessing',transcription:'Transkripsi',review_save:'Simpan subtitle'} as Record<string,string>)[s.name]??s.name}: {s.seconds.toFixed(1)} dtk{s.ok?'':' (terhenti)'}</div>)}{p.processing_report.min_available_mb!==null&&<div>RAM tersedia terendah (sampel): {p.processing_report.min_available_mb} MB</div>}<small>Proxy preview diproses terpisah.</small></div></details>}
        {p.has_preview&&!deletingActive&&!initialBusy&&<div className="editor-grid">
          <div className="preview-column">
            <section className={'panel preview-panel'+(fullActive?' full-preview-active':'')}>
              <div className="section-heading slim"><div><h2>{canvasMode==='cover'?'Cover preview':fullActive?'Full Video Preview':'Video preview'}</h2><p>{canvasMode==='cover'?'1080 × 1920 · JPG':videoCoverPreview?'Preview Video Cover · tanpa treatment final':fullActive?'Cover + video penuh · subtitle real-time':activeOutput?'Video final':hookPreview?'Preview opening hook':dirty?'Review subtitle (draft belum disimpan)':p.settings.content_mode==='sharing'?'Subtitle real-time · treatment lengkap saat render':'Subtitle real-time · video penuh'}</p></div><div className="canvas-switch" role="group" aria-label="Preview mode">{affiliate&&canvasMode==='video'&&!videoCoverPreview&&!fullActive&&<button type="button" aria-label="Shopee Safe Zone" title="Show / hide Safe Zone" aria-pressed={safeZone} className={safeZone?'safe-zone-active':''} onClick={()=>setSafeZone(v=>!v)}><Scan size={16}/></button>}<button aria-label="Video preview" disabled={dragging} aria-pressed={canvasMode==='video'} onClick={()=>setCanvasMode('video')} className={canvasMode==='video'?'active':''}><Video size={16}/></button><button aria-label="Cover preview" aria-pressed={canvasMode==='cover'} disabled={dragging||!coverPicture} onClick={()=>showCover(true)} className={canvasMode==='cover'?'active':''}><ImageIcon size={16}/></button></div></div>
              {mobilePreview&&<div className="mobile-preview-tools">
                <label className="mobile-resize"><span>Preview</span><input aria-label="Preview height" type="range" min={22} max={55} value={previewHeight} disabled={dragging} onChange={e=>setPreviewHeight(+e.target.value)}/></label>
                {!videoCoverPreview&&!fullActive&&mobileDesign&&positionTarget&&<button type="button" aria-pressed={moveMode} className={'secondary mobile-move '+(moveMode?'selected':'')} disabled={dragging||(!positionTarget.ready&&!moveMode)} onClick={()=>{if(!moveMode){videoRef.current?.pause();setPreviewInfo(false)}setMoveMode(v=>!v)}}>{moveMode?'Done':'Move text'}</button>}
                {mobileDesign&&moveMode&&positionTargets[canvasMode].length>1&&<select aria-label="Drag target" value={Math.min(targetIndex,positionTargets[canvasMode].length-1)} disabled={dragging} onChange={e=>setTargetIndex(+e.target.value)}>{positionTargets[canvasMode].map((t,i)=><option key={i} value={i}>{t.label}</option>)}</select>}
                <button type="button" className="secondary preview-info-trigger" disabled={dragging||moveMode} aria-expanded={previewInfo} aria-controls="preview-information" onClick={()=>setPreviewInfo(v=>!v)}>Info <ChevronDown size={12} className={previewInfo?'rotated':''}/></button>
              </div>}
              <div className="canvas-area"><div ref={videoFrameRef} className={'video-frame '+(canvasMode==='cover'?'cover-mode':'')}><video key={p.id+(videoCoverPreview||activeOutput?.id||'preview')} ref={videoRef} controls={!fullActive&&!framed} playsInline preload={videoVisible&&!saveData?'auto':'metadata'} onPlay={()=>{setVideoPlaying(true);setPlaybackError(false);if((videoRef.current?.readyState??0)<3)setBuffering(true)}} onPause={()=>{setVideoPlaying(false);setBuffering(false);signalMedia()}} onEnded={()=>{setVideoPlaying(false);setBuffering(false);signalMedia()}} onEmptied={()=>setVideoPlaying(false)} onWaiting={e=>{if(!e.currentTarget.paused)setBuffering(true)}} onStalled={e=>{if(!e.currentTarget.paused&&e.currentTarget.readyState<3)setBuffering(true)}} onPlaying={()=>{setBuffering(false);setPlaybackError(false)}} onCanPlay={()=>setBuffering(false)} onError={handlePlaybackError} style={{filter:activeOutput||videoCoverPreview?'none':colorPreview,transform:framed?framingTransform(framing.value):undefined,objectFit:framed?'cover':undefined}} src={mediaSrc} onLoadedMetadata={e=>{if(pendingSeek.current!==null){e.currentTarget.currentTime=Math.min(pendingSeek.current,e.currentTarget.duration||pendingSeek.current);pendingSeek.current=null;if(hookPreviewRef.current)playHook(e.currentTarget)}signalMedia()}} onTimeUpdate={e=>{if(!activeOutput&&!videoCoverPreview&&pendingSeek.current===null){setCurrentTime(e.currentTarget.currentTime);monitorHook(e.currentTarget)}}} onSeeked={e=>{const clip=hookPreviewRef.current;if(clip&&(e.currentTarget.currentTime<clip.start-.08||e.currentTarget.currentTime>=clip.end))stopHookPreview();signalMedia()}}/>
                {videoVisible&&(buffering||playbackError)&&<div className="playback-feedback" role="status">{buffering?<><LoaderCircle className="spin" size={15}/> Memuat video…</>:<>Preview tidak tersedia. Buka ulang project.</>}</div>}
                {!videoCoverPreview&&!activeOutput&&!dirty&&!configDirty&&readyOverlay&&<SubtitleOverlay key={p.id} ass={readyOverlay.ass} videoRef={videoRef} onBounds={zoneVisible&&!activeOutput?onSubtitleBounds:undefined}/>}
                {!videoCoverPreview&&!activeOutput&&(dirty||configDirty||!readyOverlay)&&currentCue&&<div className="preview-caption">{currentCue.text.trim().split(/\s+/).filter(Boolean).map((word,i)=><React.Fragment key={i}>{i>0?' ':''}<span className={i===activeWord?'preview-word-active':undefined}>{word}</span></React.Fragment>)}</div>}
                {zoneVisible&&<SafeZone bounds={!activeOutput&&!dirty&&!configDirty&&readyOverlay?subtitleBounds:null}/>}
                {canvasMode==='cover'&&coverPicture&&<img className="canvas-cover" src={coverPicture} alt="Preview thumbnail"/>}
                {!videoCoverPreview&&!fullActive&&mobileDesign&&moveMode&&positionTarget&&<PositionSurface key={canvasMode+targetIndex} target={positionTarget} onDragging={setDragging}/>}
              </div></div>
              {framed&&!fullActive&&canvasMode==='video'&&<FramedTransport videoRef={videoRef} src={mediaSrc}/>}
              {fullActive&&savedCover&&<FullCoverPreview key={p.id} saved={savedCover} mediaVersion={p.preview_master_version??''} mediaSrc={mediaSrc} duration={p.duration??0} videoRef={videoRef} frameRef={videoFrameRef} visible={videoVisible&&!deleteOpen} pending={studioPending} onExit={closeFullCover}/>}
              {!activeOutput&&overlayError&&<small className="notice danger">Overlay belum tersedia: {overlayError}</small>}
              {!activeOutput&&(dirty||configDirty)&&<small>Simpan perubahan untuk melihat kembali style render tersimpan.</small>}
              {canvasMode==='video'&&!activeOutput&&hookPreview&&<button className="secondary full" onClick={()=>{videoRef.current?.pause();stopHookPreview()}}><RotateCcw size={15}/> Kembali ke video penuh</button>}
              {videoCoverPreview&&<button className="secondary full" onClick={()=>setVideoCoverPreview('')}>Kembali ke preview</button>}
              {canvasMode==='video'&&activeOutput&&<button className="secondary full" onClick={()=>setActiveOutput(null)}><RotateCcw size={15}/> Kembali ke preview</button>}
              <div id="preview-information" className="preview-information" hidden={mobilePreview&&!previewInfo}>
              {p.settings.content_mode!=='sharing'&&canvasMode==='video'&&!activeOutput&&<div className="color-preview-label"><Palette size={13}/><span>{colorLocked?'Warm · prepared lama':COLOR_LABELS[draftColor]+(colorDirty?' · preview belum diterapkan':' · preview')}</span></div>}
              <div className="preview-meta"><span>{time(fullActive&&savedCover?coverTimeline(savedCover.config,p.duration??0).total:activeOutput?.duration??p.duration??0)}</span><span>1080 × 1920 · 30 FPS</span></div>
              {canvasMode==='video'&&!activeOutput&&p.cut_summary&&<div className="cut-summary">
                <div><strong>Smart Auto Cut · {p.cut_summary.mode==='off'?'Off':p.cut_summary.mode==='natural'?'Natural':'Dynamic'}</strong>
                <small>{time(p.cut_summary.original_duration)} → {time(p.cut_summary.prepared_duration)}</small></div>
                {p.cut_summary.outcome==='applied'?<small>{p.cut_summary.cut_count} jeda dipadatkan · hemat {Math.max(0,p.cut_summary.original_duration-p.cut_summary.prepared_duration).toFixed(1)} detik</small>:
                 <small>{({disabled:'Semua jeda dipertahankan.',no_speech:'Ucapan tidak terdeteksi dengan aman. Semua jeda dipertahankan.',
                    no_safe_gaps:'Tidak ada jeda yang memenuhi kriteria aman.',safety_limit:'Batas keamanan analisis. Semua jeda dipertahankan.',
                    analysis_unavailable:'Deteksi ucapan tidak tersedia. Semua jeda dipertahankan.'} as Record<string,string>)[p.cut_summary.outcome]??'Semua jeda dipertahankan.'}</small>}
              </div>}
              </div>
            </section>
          </div>
          <div className="editor-column">
            <nav className="workspace-tabs" aria-label="Workspace tabs">
              {([{id:'review',label:'Review',Icon:Captions},{id:'editing',label:'Editing',Icon:SlidersHorizontal},{id:'design',label:'Design',Icon:Palette},{id:'exports',label:'Exports',Icon:Download}] as const).map(({id,label,Icon})=><button key={id} aria-pressed={tab===id} onClick={()=>switchTab(id)} className={tab===id?'active':''} disabled={dragging}><Icon size={17}/>{label}{id==='exports'&&!!p.outputs.length&&<span>{p.outputs.length}</span>}</button>)}
            </nav>
            <div className="workspace-pane" hidden={tab!=='review'}>
            <section className="panel subtitle-panel">
              <div className="section-heading slim"><div><h2>Subtitle review</h2><p>{draft.length} cue · {draft.filter(c=>c.words?.length).length} dengan word timestamps</p></div>{approved&&!dirty?<span className="status approved"><Check size={14}/> Approved</span>:<span className="status needs_review"><Pencil size={13}/> {dirty?'Unsaved':'Review'}</span>}</div>
              {p.settings.content_mode!=='sharing'&&p.opening_hook&&draft.length>0&&<div className="opening-hook">
                <div className="hook-title"><Clapperboard size={18}/><div><strong>Smart Opening Hook</strong><small>{chosenHook?'Hook terpilih · '+(chosenHook.action==='already_opening'?'Sudah di awal, tanpa duplikasi':'Cold Copy'):'Tanpa opening hook'}</small></div>{chosenHook&&<button className="text-btn" disabled={hookDisabled} onClick={()=>chooseHook(null)}>Nonaktifkan</button>}</div>
                {chosenHook&&<div className="hook-choice selected"><div className="hook-line"><small>Cue {chosenHook.cue_index+1} · {time(chosenHook.start)} – {time(chosenHook.end)}</small><strong>{chosenHook.added_seconds>0?'+'+chosenHook.added_seconds.toFixed(2)+' detik':'Durasi tetap'}</strong></div><p>{chosenHook.text}</p><button className="secondary" disabled={hookDisabled} onClick={()=>previewHook(chosenHook)}><Play size={14}/> Preview hook</button></div>}
                {suggestedHook&&suggestedHook.cue_index!==chosenHook?.cue_index&&<div className="hook-choice"><div className="hook-line"><small><Sparkles size={13}/> Rekomendasi · Cue {suggestedHook.cue_index+1}</small><small>{time(suggestedHook.start)} – {time(suggestedHook.end)}</small></div><p>{suggestedHook.text}</p><div className="hook-actions"><button className="secondary" disabled={hookDisabled} onClick={()=>previewHook(suggestedHook)}><Play size={14}/> Preview rekomendasi</button><button className="secondary hook-use" disabled={hookDisabled} onClick={()=>chooseHook(suggestedHook.cue_index)}><Check size={14}/> Gunakan hook</button></div></div>}
                <small>{dirty?'Simpan subtitle terlebih dahulu. Pilihan hook akan direset jika subtitle berubah.':chosenHook?'Estimasi durasi final: '+time((p.duration??0)+chosenHook.added_seconds)+'. Video asli tetap utuh.':suggestedHook?'Pilih rekomendasi atau tandai cue lain. Potongan video dan audio akan disalin ke awal.':'Tidak ada rekomendasi yang cukup kuat. Tandai cue (0.55–12 detik) atau biarkan tanpa hook.'}</small>
              </div>}
              <div className="subtitle-actions">
                <button className="secondary" disabled={isBusy||working||configDirty} onClick={()=>setShowFind(!showFind)}><Search size={15}/> Find & replace</button>
                <button className="secondary" disabled={isBusy||working||dirty||configDirty} onClick={()=>importRef.current?.click()}><Upload size={15}/> Import SRT</button>
                {p.has_original_srt&&<a className="secondary" href={'/api/projects/'+p.id+'/subtitles/original'}><Download size={15}/> Original</a>}
                {p.has_reviewed_srt&&<a className="secondary" href={'/api/projects/'+p.id+'/subtitles/reviewed'}><Download size={15}/> Reviewed</a>}
                <input ref={importRef} type="file" accept=".srt" hidden onChange={async e=>{const file=e.target.files?.[0];if(file){const content=await file.text();await action(()=>api('/projects/'+p.id+'/import-srt',payload({revision,text:content})),'SRT diimpor.');e.target.value=''}}}/>
              </div>
              {showFind&&<div className="find-row"><input placeholder="Cari kata" value={find} onChange={e=>setFind(e.target.value)}/><input placeholder="Ganti dengan" value={replacement} onChange={e=>setReplacement(e.target.value)}/><button className="secondary" disabled={!find||isBusy||working||configDirty} onClick={()=>edit(draft.map(c=>c.text.includes(find)?editTimedCue(c,{text:c.text.split(find).join(replacement)}):c))}>Replace all</button></div>}
              <div className="cue-list">
                {draft.length===0&&<div className="empty-state"><Captions size={33}/><strong>{isBusy?'Menyiapkan subtitle…':'Belum ada subtitle'}</strong><p>{isBusy?'Subtitle muncul setelah transkripsi.':'Impor SRT atau tambah cue jika diperlukan.'}</p></div>}
                {draft.map((cue,i)=><div className={'cue '+(currentCue===cue?'playing ':'')+(!dirty&&chosenHook?.cue_index===i?'hook-marked':'')} key={i}><button className="cue-play" title="Seek ke cue" onClick={()=>seek(cue.start)}><Play size={14}/><span>{i+1}</span></button><div className="cue-content"><div className="timing"><label>Start <input aria-label={'Start cue '+(i+1)} type="number" min="0" step=".01" disabled={isBusy||working||configDirty} value={cue.start} onChange={e=>cueEdit(i,{start:Number(e.target.value)})}/></label><span>→</span><label>End <input aria-label={'End cue '+(i+1)} type="number" min="0" step=".01" disabled={isBusy||working||configDirty} value={cue.end} onChange={e=>cueEdit(i,{end:Number(e.target.value)})}/></label><small>{cue.words?.length?'Word aligned':'Estimated timing'}</small>{cue.words?.some(w=>(w.probability??1)<.55)&&<small className="notice" title={cue.words.filter(w=>(w.probability??1)<.55).map(w=>w.text).join(', ')}><AlertTriangle size={13}/> Periksa: {cue.words.filter(w=>(w.probability??1)<.55).map(w=>w.text).join(', ')}</small>}</div><textarea aria-label={'Text cue '+(i+1)} disabled={isBusy||working||configDirty} value={cue.text} rows={2} onChange={e=>cueEdit(i,{text:e.target.value})}/></div><div className="cue-tools"><button className="icon-btn" title="Transkripsi ulang cue" aria-label={'Transkripsi ulang cue '+(i+1)} disabled={dirty||isBusy||working||configDirty} onClick={()=>{if(!window.confirm('Transkripsi ulang cue ini? Cue lain tetap dipertahankan.'))return;setActiveOutput(null);void action(()=>api('/projects/'+p.id+'/retranscribe-segment',payload({revision,cue_index:i,model:asrModel})))}}><RefreshCw size={16}/></button>{eligibleHooks.has(i)&&<button className={'icon-btn hook-mark '+(!dirty&&chosenHook?.cue_index===i?'active':'')} aria-label={'Tandai cue '+(i+1)+' sebagai hook'} title={chosenHook?.cue_index===i?'Hook terpilih':'Tandai sebagai opening hook'} aria-pressed={!dirty&&chosenHook?.cue_index===i} disabled={hookDisabled} onClick={()=>chooseHook(i)}><Clapperboard size={16}/></button>}<button className="icon-btn" title="Split subtitle" disabled={isBusy||working||configDirty} onClick={()=>split(i)}><Scissors size={16}/></button><button className="icon-btn" title="Merge dengan cue berikutnya" disabled={isBusy||working||configDirty||i===draft.length-1} onClick={()=>merge(i)}><Merge size={16}/></button><button className="icon-btn" title="Hapus cue" disabled={isBusy||working||configDirty} onClick={()=>edit(draft.filter((_,j)=>i!==j))}><X size={16}/></button></div></div>)}
                <button className="text-btn add-cue" disabled={isBusy||working||configDirty} onClick={()=>{const start=draft.at(-1)?.end??0,end=Math.min(p.duration??0,start+1.5);if(end<=start){notify('warning','Tidak ada ruang timestamp setelah cue terakhir.');return}edit([...draft,{start,end,text:'Subtitle baru'}])}}><Plus size={16}/> Tambah cue</button>
              </div>
              <small>{dirty?'Simpan perubahan untuk membatalkan approval lama.':'Koreksi ejaan mempertahankan timing jika valid; perubahan lain dapat memakai estimasi.'} · {p.subtitle_source==='imported'?'SRT impor':p.subtitle_source==='whisper'?'Whisper lokal':'Manual'}</small>
            </section>
            <section className="panel asr-panel">
              <details>
                <summary><div className="asr-heading"><AudioLines size={20}/><div><h2>Transkripsi ulang</h2><p>Model aktif: {p.settings.model} · Tidak perlu upload atau cut video ulang</p></div></div><ChevronDown size={17}/></summary>
                <div className="asr-body">
                  <ThemedSelect label="Model Whisper" value={asrModel} disabled={isBusy||working||dirty||configDirty} options={ASR_MODELS.map(([m,label])=>[m,label+(health?.models.includes(m)?' · tersedia':' · belum diunduh')])} onChange={setAsrModel}/>
                  <label className="field">Kosakata khusus (opsional)<textarea disabled={isBusy||working||dirty||configDirty} maxLength={300} rows={2} placeholder="Contoh: nama brand, istilah produk" value={asrVocabulary} onChange={e=>setAsrVocabulary(e.target.value)}/><small>{p.settings.content_mode==='sharing'?'Judul video dapat membantu pengenalan istilah.':'Nama produk sudah disertakan otomatis sebagai petunjuk pengenalan.'}</small></label>
{p.settings.content_mode!=='sharing'&&<label className="field">Naskah referensi (opsional)<textarea rows={5} maxLength={12000} value={asrScript} onChange={e=>setAsrScript(e.target.value)}/></label>}
                  {!health?.models.includes(asrModel)&&<div className="notice"><AlertTriangle size={16}/><span>Model belum tersedia. Jalankan <code>download-model.bat {asrModel}</code>, lalu Refresh status.</span></div>}
                  <button className="secondary full" disabled={isBusy||working||dirty||configDirty||!health?.models.includes(asrModel)} onClick={()=>{if(p.cues.length&&!window.confirm('Transkripsi ulang akan mengganti subtitle review saat ini dengan hasil baru. Versi sebelumnya dibackup jika berhasil, dan approval dibatalkan. Lanjutkan?'))return;setActiveOutput(null);void action(()=>api('/projects/'+p.id+'/retranscribe',payload({revision,model:asrModel,vocabulary:asrVocabulary,reference_script:asrScript})))}}><RefreshCw size={15}/> Transkripsi ulang</button>
                  <small>Hasil baru harus direview dan di-approve lagi sebelum render.</small>
                </div>
              </details>
              {previousTranscript&&<a className="text-btn asr-backup" href={'/api/projects/'+p.id+'/transcript-backups/'+previousTranscript.id}><Download size={15}/> Download subtitle sebelumnya (rev {previousTranscript.revision} · {previousTranscript.model})</a>}
            </section>
            <LearningMemory approvedRevision={p.approved_revision}/>
            </div>
            <div className="workspace-pane" hidden={tab!=='editing'}>
            {p.settings.content_mode==='sharing'?<section className="panel">
              <div className="section-heading slim"><div><h2>Sharing editing profile</h2><p>Director mengatur framing, transisi, subtitle, dan warna.</p></div></div>
              <SharingProfilePicker value={p.settings.sharing_profile??'cinematic_editorial'} disabled={working||isBusy||dirty||configDirty||revision!==p.revision} onChange={profile=>{setActiveOutput(null);void action(()=>api('/projects/'+p.id+'/sharing-profile',{...payload({revision,profile}),method:'PUT'}),'Profil Sharing diterapkan.')}}/>
              <div className="sharing-status"><Sparkles size={18}/><span>Smart Cinematic Camera · Smart Transition · Dynamic Subtitle · Smart Color Grading</span></div>
              <small>Rekaman tetap urut. Smart Auto Cut sudah diproses. Preview subtitle langsung; lihat framing, transisi dan grading pada hasil render final.</small>
            </section>:<section className="panel">
              <div className="section-heading slim"><div><h2>Editing profile</h2><p>Pilih treatment untuk render final.</p></div></div>
              <ProfilePicker value={profileChoice??currentProfile} disabled={isBusy||working||dirty||configDirty||colorDirty||revision!==p.revision} onChange={id=>setProfileChoice(id===currentProfile?null:id)}/>
              <small>Smart Auto Cut sudah diproses{p.cut_summary?' · '+p.cut_summary.mode:''}. Profil ini hanya mengganti motion, zoom, style dan warna render{colorLocked?' (warna lama terkunci)':''}.</small>
              {profileChoice&&<div className="profile-actions"><button className="secondary" onClick={()=>setProfileChoice(null)}>Batal</button><button className="primary" disabled={isBusy||working||dirty||configDirty||colorDirty||revision!==p.revision} onClick={applyProfile}>Apply Profile</button></div>}
              <FramingControls value={framing.value} change={f=>{setCanvasMode('video');setActiveOutput(null);setVideoCoverPreview('');framing.change(f)}} disabled={isBusy||working||dirty||configDirty||studioSaving} pending={framing.pending} error={framing.error} retry={framing.retry} revert={framing.revert}/>
              <details className="editing-advanced" open={configDirty||colorDirty||undefined}><summary>Customize editing settings</summary>
              <RenderOptions afterProcessing value={renderConfig} onChange={v=>{setRenderConfig(v);setConfigDirty(true)}} health={health} disabled={isBusy||working||dirty||!!profileChoice}/>
              {configDirty&&<button className="secondary full" onClick={saveConfig} disabled={working||dirty}>Simpan editing settings</button>}
              <div className="smart-color-options">
                <div className="smart-treatment-title"><Palette size={17}/><strong>Smart Color</strong><span className="treatment-status">{colorLocked?'Legacy':COLOR_LABELS[savedColor]}</span></div>
                {colorLocked?<div className="legacy-color"><strong>Warm sudah diterapkan</strong><small>Prepared video lama sudah memiliki warm grade. Untuk mengganti warna, buat project baru dari video asli.</small></div>:<>
                  <div className="color-choice-grid" role="group" aria-label="Smart Color">
                    {(['natural','warm','vibrant'] as const).map(mode=><button type="button" key={mode} className={'color-choice '+(draftColor===mode?'selected':'')} aria-pressed={draftColor===mode} disabled={isBusy||working||dirty||configDirty||!!profileChoice||revision!==p.revision} onClick={()=>pickColor(mode)}>
                      <strong>{COLOR_LABELS[mode]}</strong><small>{mode==='natural'?'Warna asli':mode==='warm'?'Tone hangat':'Warna hidup'}</small>
                    </button>)}
                  </div>
                  <small>Preview langsung pada video. Treatment diterapkan saat final rendering.</small>
                  <div className="color-actions">
                    {colorDirty&&<button className="text-btn" disabled={working||isBusy} onClick={()=>setColorChoice(null)}>Reset</button>}
                    <button className="secondary color-apply" disabled={!colorDirty||isBusy||working||dirty||configDirty||revision!==p.revision} onClick={applyColor}><Check size={15}/> Apply Color</button>
                  </div>
                </>}
              </div>
              </details>
            </section>}
            </div>
            <div className="workspace-pane" hidden={tab!=='design'}>
              {designProject===p.id?<VisualStudio key={p.id} id={p.id} revision={p.revision} visualRevision={p.visual_revision??0} sharing={p.settings.content_mode==='sharing'} onPending={setStudioPending} mobile={mobileDesign} onPositionTarget={registerPosition} snapPosition={snapPosition} onDraft={data=>{setOverlay({id:p.id,data});setOverlayError('');setActiveOutput(null)}} disabled={isBusy||working||dirty||configDirty||framing.pending} active={tab==='design'} videoPlaying={videoPlaying} onCoverPicture={setCoverPicture} onSavedCover={setStudioCover} onFullPreview={openFullCover} onVideoCoverPreview={url=>{setVideoCoverPreview(url);if(url){setFullCoverProject(null);stopHookPreview();setActiveOutput(null);setCanvasMode('video');setMoveMode(false)}}} onShowCover={showCover} onShowVideo={()=>{setFullCoverProject(null);setCanvasMode('video')}} onRefresh={()=>void refresh()} onApplied={applyOverlay}/>:<section className="panel empty-state"><Palette size={30}/><strong>Design studio</strong><p>{isBusy?'Tunggu processing selesai.':'Memuat design…'}</p></section>}
            </div>
            <div className="workspace-pane" hidden={tab!=='exports'}>
            {!p.outputs.length&&<section className="panel empty-state"><Film size={33}/><strong>Belum ada output</strong><p>Approve subtitle dan render final untuk menyimpan video dan thumbnail.</p></section>}
            {!!p.outputs.length&&<section className="panel"><div className="section-heading slim"><div><h2>Render history</h2><p>{p.outputs.length} output tersimpan</p></div></div>{[...p.outputs].reverse().map(o=><div className="output-row render-output-row" key={o.id}><div className="project-icon"><Film size={20}/></div><div className="output-label"><strong>{o.folder}</strong><small>{o.video_filename??'final.mp4'} · Subtitle rev {o.revision}{o.duration?' · '+time(o.duration):''}</small>{o.opening_hook?.action==='cold_copy'&&<small>Cold Copy · +{o.opening_hook.added_seconds.toFixed(2)} detik</small>}{o.sharing_profile&&<small>{SHARING_PROFILES[o.sharing_profile]?.label??o.sharing_profile}</small>}{o.smart_color&&<small>Color · {o.smart_color.locked?'Warm (prepared)':COLOR_LABELS[o.smart_color.effective]}</small>}{o.has_cover&&<a href={'/api/projects/'+p.id+'/outputs/'+o.id+'/cover'} download={o.cover_filename??'cover.jpg'}>Download thumbnail</a>}{o.cover_error&&<small>Cover gagal: {o.cover_error}</small>}{o.published_at&&<small className="publication-date">Published · {new Date(o.published_at).toLocaleString('id-ID',{dateStyle:'medium',timeStyle:'short'})}</small>}</div><div className="render-output-actions"><button className="icon-btn" title="Preview hasil" onClick={()=>{setCanvasMode('video');stopHookPreview();setActiveOutput(o)}}><Play size={17}/></button><a className="icon-btn" title="Download final" href={'/api/projects/'+p.id+'/outputs/'+o.id+'/download'}><Download size={17}/></a><button className="icon-btn" title="Open output folder" onClick={async()=>{try{await api('/projects/'+p.id+'/outputs/'+o.id+'/open',{method:'POST'});notify('success','Folder dibuka.')}catch(e){notify('error',(e as Error).message)}}}><FolderOpen size={18}/></button><button type="button" className={'icon-btn publication-action'+(o.published_at?' is-published':'')} title={o.published_at?'Batalkan tanda Published':'Tandai Published'} aria-label={o.published_at?'Batalkan tanda Published':'Tandai Published'} aria-pressed={!!o.published_at} disabled={publicationPending!==null} onClick={()=>void togglePublication(p.id,o)}>{publicationPending===o.id?<LoaderCircle size={18} className="spin"/>:<CheckCircle2 size={18}/>}</button><button type="button" className="icon-btn render-delete-action" title="Hapus hasil render" aria-label={'Hapus hasil render '+o.folder} disabled={working||isBusy||studioPending||publicationPending!==null} onClick={()=>{setRenderDeleteError('');setRenderDeleteTarget({pid:p.id,output:o})}}><Trash2 size={17}/></button></div></div>)}</section>}
            {p.settings.content_mode!=='sharing'&&!!p.outputs.length&&<SmartCaption key={p.id} id={p.id}/>}
            </div>
          </div>
        </div>}
        {p.has_preview&&!deletingActive&&<footer className="workspace-footer">
          <div className="footer-status"><strong>{framing.pending?'Framing belum disimpan':dirty?'Subtitle belum disimpan':configDirty?'Editing belum disimpan':colorDirty?'Warna belum diterapkan':profileChoice?'Profil belum diterapkan':approved?'Subtitle approved':'Review diperlukan'}</strong><small>{p.settings.framework} · {p.settings.product}</small></div>
          <button className="secondary" disabled={studioPending||!dirty||working||isBusy||configDirty} onClick={save}>Simpan subtitle</button>
          <button className="secondary" disabled={studioPending||dirty||configDirty||working||isBusy||!draft.length||!!approved} onClick={()=>action(()=>api('/projects/'+p.id+'/approve',payload({revision})),'Subtitle disetujui.')}><Check size={16}/> {approved?'Disetujui':'Approve'}</button>
          <button className="primary" disabled={studioPending||!approved||dirty||configDirty||colorDirty||!!profileChoice||isBusy||working} onClick={()=>{switchTab('exports');void action(()=>api('/projects/'+p.id+'/render',payload({revision,visual_revision:p.visual_revision??0,framing_revision:p.framing_revision??0})))}}><Film size={17}/>{p.outputs.length?'Render ulang':'Render final'}<ArrowRight size={16}/></button>
        </footer>}
      </>}
      </div>
    </main>
  </div>
}
createRoot(document.getElementById('root')!).render(<ToastProvider><App/></ToastProvider>)