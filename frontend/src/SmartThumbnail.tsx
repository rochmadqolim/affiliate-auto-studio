import {useEffect,useRef,useState} from 'react'
export type FontItem={family:string;file:string}
export async function loadFonts():Promise<FontItem[]>{
 const r=await fetch('/api/fonts');if(!r.ok)return []
 const items:FontItem[]=await r.json()
 await Promise.all(items.map(async f=>{try{const face=new FontFace(f.family,'url(/api/fonts/'+encodeURIComponent(f.file)+')');await face.load();document.fonts.add(face)}catch{}}))
 return items
}
type Layer={kind:'text'|'rect'|'subject'|'gradient'|'photo';text:string;x:number;y:number;w:number;h:number;font:string;size:number;color:string;background:string;box:boolean;bold:boolean;italic:boolean;align:'left'|'center'|'right';stroke:number;opacity:number;visible:boolean;spacing:number}
type Design={name:string;source:'auto'|'manual'|'upload';time:number;upload:string;mask:string;layers:Layer[]}
type State={hook:string;hooks:string[];presets:Design[];templates:Design[];design:Design|null;duration:number;model_ready:boolean;ocr_ready:boolean}
type Candidate={design:Design;image:string;error?:string}
type Frame={time:number;image:string}
const newLayer:Layer={kind:'text',text:'Teks baru',x:70,y:100,w:940,h:360,font:'Arial',size:95,color:'#FFFFFF',background:'#181818',box:false,bold:true,italic:false,align:'center',stroke:3,opacity:100,visible:true,spacing:10}
const systemFonts=['Arial','Georgia','Times New Roman','Segoe UI','Verdana','Impact','Trebuchet MS']
async function req<T>(url:string,method='GET',body?:unknown):Promise<T>{
 const res=await fetch('/api'+url,{method,...(body instanceof FormData?{body}:{headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})})})
 const data=await res.json();if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));return data
}
function form(file:File){const f=new FormData();f.append('file',file);return f}
export function SmartThumbnail({id,disabled,onRefresh,fonts,onFonts}:{id:string;disabled:boolean;onRefresh:()=>void;fonts:FontItem[];onFonts:(f:FontItem[])=>void}){
 const base='/projects/'+id+'/smart'
 const [state,S]=useState<State|null>(null),[d,D]=useState<Design|null>(null),[image,I]=useState(''),[frames,F]=useState<Frame[]>([]),[recs,R]=useState<Candidate[]>([]),[gallery,G]=useState<Candidate[]>([]),[sel,Q]=useState(0),[working,B]=useState(false),[error,E]=useState(''),[message,M]=useState(''),[hook,H]=useState('')
 const [maskMode,MM]=useState(false),[brush,BR]=useState(35),[erase,ER]=useState(false)
 const stage=useRef<HTMLDivElement>(null),canvas=useRef<HTMLCanvasElement>(null),drag=useRef<{x:number;y:number;l:Layer;resize:boolean}|null>(null)
 const run=async(fn:()=>Promise<void>)=>{B(true);E('');M('');try{await fn()}catch(e){E(String(e))}finally{B(false)}}
 const preview=async(next:Design)=>{const r=await req<{image:string}>(base+'/preview','POST',next);I(r.image)}
 useEffect(()=>{let live=true;req<State>(base).then(async s=>{if(!live)return;S(s);H(s.hooks[0]||s.hook);D(s.design||s.presets[0]);if(s.design){F([{time:s.design.time,image:""}]);try{const p=await req<{image:string}>(base+'/preview','POST',s.design);if(live)I(p.image)}catch(e){if(live)E(String(e))}}}).catch(e=>live&&E(String(e)));return()=>{live=false}},[id])
 if(!state||!d)return <p>{error||'Memuat Smart Thumbnail…'}</p>
 const blocked=disabled||working,layer=d.layers[sel]
 const ensureSource=async(next:Design)=>{
   if(next.source==='auto'&&!frames.length){const list=await req<Frame[]>(base+'/frames');F(list);if(list.length){next={...next,time:list[0].time,mask:''};D(next)}}return next
 }
 const download=()=>void run(async()=>{
  const next=await ensureSource(d)
  const res=await fetch('/api'+base+'/download',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(next)})
  if(!res.ok){const data=await res.json().catch(()=>({detail:res.statusText}));throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail))}
  const blob=await res.blob()
  const url=URL.createObjectURL(blob)
  const link=document.createElement('a')
  link.href=url
  link.download='thumbnail-'+(next.name.replace(/[^a-zA-Z0-9_-]+/g,'-').replace(/^-+|-+$/g,'').slice(0,60)||'design')+'.jpg'
  document.body.appendChild(link);link.click();link.remove()
  setTimeout(()=>URL.revokeObjectURL(url),60000)
  // Show the same full-resolution composition, not the reduced gallery image.
  const reader=new FileReader()
  reader.onload=()=>{if(typeof reader.result==='string')I(reader.result)}
  reader.readAsDataURL(blob)
  M('File thumbnail siap diunduh (1080 × 1920 JPG).')
 })
 const setLayer=(v:Partial<Layer>)=>D({...d,layers:d.layers.map((l,i)=>i===sel?{...l,...v}:l)})
 const choose=(design:Design)=>{const parts=hook.split(/\s+/);const textIndices=design.layers.map((l,i)=>l.kind==="text"?i:-1).filter(i=>i>=0);const layers=state.presets.includes(design)?design.layers.map((l,i)=>i===textIndices[0]?{...l,text:textIndices.length>1?parts.slice(0,-1).join(" ")||hook:hook}:i===textIndices[1]?{...l,text:parts.length>1?parts.at(-1)||"":""}:l):design.layers;const next={...design,layers,source:d.source,time:d.time,upload:d.upload,mask:d.mask};D(next);Q(0);void run(async()=>preview(await ensureSource(next)))}
 const source=(next:Partial<Design>)=>{const x={...d,...next,mask:''};D(x);void run(()=>preview(x))}
 const changeHook=(text:string)=>{H(text);const words=text.split(/\s+/);const a=words.slice(0,-1).join(' '),b=words.at(-1)||'';const indices=d.layers.map((l,i)=>l.kind==='text'?i:-1).filter(i=>i>=0);D({...d,layers:d.layers.map((l,i)=>i===indices[0]?{...l,text:indices.length>1?a||b:text}:i===indices[1]?{...l,text:a?b:''}:l)})}
 const move=(delta:number)=>{const n=sel+delta;if(n<0||n>=d.layers.length)return;const layers=[...d.layers];[layers[sel],layers[n]]=[layers[n],layers[sel]];D({...d,layers});Q(n)}
 const startDrag=(e:React.PointerEvent,resize:boolean)=>{if(blocked||!layer)return;e.preventDefault();e.stopPropagation();e.currentTarget.setPointerCapture(e.pointerId);drag.current={x:e.clientX,y:e.clientY,l:layer,resize}}
 const during=(e:React.PointerEvent)=>{const a=drag.current,rect=stage.current?.getBoundingClientRect();if(!a||!rect)return;const x=Math.round((e.clientX-a.x)*1080/rect.width),y=Math.round((e.clientY-a.y)*1920/rect.height);setLayer(a.resize?{w:Math.max(20,Math.min(1080-a.l.x,a.l.w+x)),h:Math.max(20,Math.min(1920-a.l.y,a.l.h+y))}:{x:Math.max(0,Math.min(1080-a.l.w,a.l.x+x)),y:Math.max(0,Math.min(1920-a.l.h,a.l.y+y))})}
 const maskStart=()=>void run(async()=>{const res=await req<{mask:string}>(base+'/segment','POST',d);MM(true);setTimeout(()=>{const im=new Image();im.onload=()=>canvas.current?.getContext('2d')?.drawImage(im,0,0,1080,1920);im.src=res.mask},50)})
 const paint=(e:React.PointerEvent<HTMLCanvasElement>)=>{if(e.type==='pointerdown')e.currentTarget.setPointerCapture(e.pointerId);if(e.type==='pointermove'&&!e.buttons)return;const rect=e.currentTarget.getBoundingClientRect(),ctx=e.currentTarget.getContext('2d');if(!ctx)return;ctx.fillStyle=erase?'black':'white';ctx.beginPath();ctx.arc((e.clientX-rect.left)*1080/rect.width,(e.clientY-rect.top)*1920/rect.height,brush,0,Math.PI*2);ctx.fill()}
 const maskSave=()=>void run(async()=>{const blob=await new Promise<Blob|null>(r=>canvas.current?.toBlob(r,'image/png'));if(!blob)throw Error('Mask kosong');const res=await req<{mask:string}>(base+'/mask','POST',form(new File([blob],'mask.png')));const next={...d,mask:res.mask};D(next);MM(false);await preview(next)})
 return <div className="smart-designer">
  <p className="smart-status">U²-Net: {state.model_ready?'siap':'belum diunduh'} · OCR: {state.ocr_ready?'siap':'belum siap'}</p>
  <label className="field">Hook original<textarea readOnly value={state.hook} rows={2}/></label>
  <label className="field">Hook editable<textarea value={hook} onChange={e=>changeHook(e.target.value)} rows={2}/></label>
  <div className="visual-actions">{state.hooks.map((h,i)=><button key={i} disabled={blocked} className="secondary" onClick={()=>changeHook(h)}>{i===0?'Optimalkan hook':'Hook original'}</button>)}</div>
  <h3>Sumber thumbnail</h3>
  <div className="visual-actions"><button className="secondary" disabled={blocked} onClick={()=>void run(async()=>{const list=await req<Frame[]>(base+'/frames');F(list);if(list.length){const next={...d,source:'auto' as const,time:list[0].time,mask:''};D(next);await preview(next)}})}>Auto Best Frame</button>
   <label className="secondary smart-upload">Upload gambar<input disabled={blocked} type="file" accept="image/*" onChange={e=>{const f=e.target.files?.[0];if(f)void run(async()=>{const u=await req<{upload:string}>(base+'/upload','POST',form(f));const next={...d,source:'upload' as const,upload:u.upload,mask:''};D(next);await preview(next)})}}/></label></div>
  <label className="field">Manual frame ({d.time.toFixed(2)}s)<input disabled={blocked} type="range" min="0" max={Math.max(0,state.duration-.08)} step=".05" value={d.time} onChange={e=>D({...d,time:Number(e.target.value),source:'manual',mask:''})}/></label>
  <div className="smart-frames">{frames.map((f,i)=><button disabled={blocked} key={i} onClick={()=>source({source:'auto',time:f.time})}>{f.image&&<img src={f.image}/>}<small>{i===0?'Best · ':''}{f.time.toFixed(2)}s</small></button>)}</div>
  <h3>Template library</h3>
  <label className="field">Pilih komposisi<select disabled={blocked} value="" onChange={e=>{const p=[...state.presets,...state.templates][Number(e.target.value)];if(p)choose(p)}}><option value="">{d.name}</option>{[...state.presets,...state.templates].map((p,i)=><option key={i} value={i}>{p.name}</option>)}</select></label>
  <div className="visual-actions"><button disabled={blocked} className="secondary" onClick={()=>void run(async()=>R(await req<Candidate[]>(base+'/recommend','POST',await ensureSource(d))))}>Generate 4 variations</button>
   <label className="secondary smart-upload">Import reference<input disabled={blocked} type="file" accept="image/*" onChange={e=>{const f=e.target.files?.[0];if(f)void run(async()=>{const p=await req<Design>(base+'/reference','POST',form(f));const next={...p,source:d.source,time:d.time,upload:d.upload};D(next);Q(0);await preview(next)})}}/></label></div>
  <div className="smart-frames">{recs.map((r,i)=><button disabled={blocked} key={i} onClick={()=>{D(r.design);I(r.image);Q(0)}}><img src={r.image}/><small>{r.design.name}</small></button>)}</div>
  <button disabled={blocked} className="secondary" onClick={()=>void run(async()=>G(await req<Candidate[]>(base+'/gallery','POST',await ensureSource(d))))}>Render 12 desain gallery</button>
  <div className="smart-frames">{gallery.map((r,i)=><button disabled={blocked||!r.image} key={i} title={r.error} onClick={()=>{D(r.design);I(r.image);Q(0)}}>{r.image?<img src={r.image}/>:<small>{r.error}</small>}<small>{r.design.name}</small></button>)}</div>
  <h3>Visual editor</h3>
  <div ref={stage} className="smart-stage">
   {image?<img src={image} alt="Preview renderer aktual"/>:<div className="smart-empty">Pilih frame atau Preview</div>}
   {layer&&!maskMode&&<div className="smart-selection" style={{left:layer.x/10.8+'%',top:layer.y/19.2+'%',width:layer.w/10.8+'%',height:layer.h/19.2+'%'}} onPointerDown={e=>startDrag(e,false)} onPointerMove={during} onPointerUp={()=>{drag.current=null;void run(()=>preview(d))}} onPointerCancel={()=>{drag.current=null}}><span>{layer.kind}</span><button aria-label="Resize layer" onPointerDown={e=>startDrag(e,true)} /></div>}
   {maskMode&&<canvas ref={canvas} width={1080} height={1920} className="smart-mask" onPointerDown={paint} onPointerMove={paint}/>}
  </div>
  {maskMode&&<div className="visual-actions"><button className="secondary" onClick={()=>ER(!erase)}>{erase?'Erase':'Add'} mask</button><input type="range" min={10} max={120} value={brush} onChange={e=>BR(Number(e.target.value))}/><button disabled={blocked} className="primary" onClick={maskSave}>Save mask</button><button className="secondary" onClick={()=>MM(false)}>Cancel</button></div>}
  <div className="visual-actions"><button className="secondary" disabled={blocked} onClick={maskStart}>Refine subject mask</button><button className="secondary" disabled={blocked} onClick={()=>void run(async()=>preview(await ensureSource(d)))}>Preview</button><button className="secondary" disabled={blocked||maskMode} onClick={download}>Download Thumbnail</button></div>
  <div className="smart-layers">{d.layers.map((l,i)=><button className={'secondary '+(sel===i?'selected':'')} key={i} onClick={()=>Q(i)}>{i+1}. {l.kind==='text'?l.text.slice(0,26):l.kind}{l.visible?'':' (hidden)'}</button>)}</div>
  <div className="visual-actions">{(['text','rect','gradient','subject','photo'] as const).map(k=><button key={k} disabled={blocked||d.layers.length>=32} className="secondary" onClick={()=>{Q(d.layers.length);D({...d,layers:[...d.layers,{...newLayer,kind:k,...(k==='subject'?{x:0,y:0,w:1080,h:1920}:{})}]})}}>+ {k}</button>)}</div>
  {layer&&<><div className="visual-actions"><button disabled={blocked} className="secondary" onClick={()=>move(-1)}>Back</button><button disabled={blocked} className="secondary" onClick={()=>move(1)}>Front</button><button disabled={blocked} className="secondary" onClick={()=>setLayer({visible:!layer.visible})}>{layer.visible?'Hide':'Show'}</button><button disabled={blocked} className="secondary" onClick={()=>{D({...d,layers:d.layers.filter((_,i)=>i!==sel)});Q(Math.max(0,sel-1))}}>Remove</button></div>
  {layer.kind==='text'&&<><label className="field">Text layer<textarea disabled={blocked} value={layer.text} onChange={e=>setLayer({text:e.target.value})}/></label><label className="field">Font<select value={layer.font} onChange={e=>setLayer({font:e.target.value})}>{[...systemFonts,...fonts.map(f=>f.family)].map(f=><option key={f}>{f}</option>)}</select></label><label className="secondary smart-upload">Import TTF / OTF<input type="file" accept=".ttf,.otf" disabled={blocked} onChange={e=>{const f=e.target.files?.[0];if(f)void run(async()=>{await req('/fonts','POST',form(f));onFonts(await loadFonts())})}}/></label><label className="field">Alignment<select value={layer.align} onChange={e=>setLayer({align:e.target.value as Layer['align']})}>{['left','center','right'].map(x=><option key={x}>{x}</option>)}</select></label></>}
  <div className="visual-fields">{(['x','y','w','h','size','stroke','opacity','spacing'] as const).map(k=><label key={k} className="field">{k}<input type="number" value={layer[k]} onChange={e=>setLayer({[k]:Number(e.target.value)})}/></label>)}{(['color','background'] as const).map(k=><label className="field" key={k}>{k}<input type="color" value={layer[k]} onChange={e=>setLayer({[k]:e.target.value})}/></label>)}{(['bold','italic','box'] as const).map(k=><label className="field" key={k}>{k}<input type="checkbox" checked={layer[k]} onChange={e=>setLayer({[k]:e.target.checked})}/></label>)}</div></>}
  <div className="visual-actions"><button className="primary" disabled={blocked} onClick={()=>void run(async()=>{const r=await req<{image:string}>(base,'PUT',await ensureSource(d));I(r.image);M('Thumbnail diterapkan ke final render.');onRefresh()})}>Apply Thumbnail</button><button className="secondary" disabled={blocked} onClick={()=>void run(async()=>{const name=window.prompt('Nama template',d.name);if(!name)return;const templates=await req<Design[]>('/smart/templates','POST',{...d,name});S({...state,templates});M('Template global disimpan.')})}>Save global template</button><button className="secondary" disabled={blocked} onClick={()=>void run(async()=>{await req(base,'DELETE');M('Renderer legacy diaktifkan.');onRefresh()})}>Reset to legacy</button></div>
  {working&&<p>Memproses thumbnail…</p>}{message&&<p>{message}</p>}{error&&<div className="notice danger">{error}</div>}
 </div>
}
