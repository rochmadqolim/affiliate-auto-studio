import {useEffect,useId,useLayoutEffect,useRef,useState,type CSSProperties,type ReactNode} from 'react'
import {createPortal} from 'react-dom'
import {ChevronDown,Pipette,Check,Type,Move,Sparkles,Square,Library,ListTree,Highlighter,LayoutGrid,WandSparkles,Image,Film,RefreshCw,ScanText,SlidersHorizontal} from 'lucide-react'

type Option=[string,string]
type ControlProps={label:string;disabled?:boolean}
export function CompactSlider({label,value,min,max,step=1,unit='px',disabled,onChange,id}:{label:string;value:number;min:number;max:number;step?:number;unit?:string;disabled?:boolean;onChange:(n:number)=>void;id?:string}){
 const uid=useId(),controlId=id??uid
 return <div className="compact-slider"><label htmlFor={controlId}>{label}</label><input id={controlId} type="range" min={min} max={max} step={step} value={value} disabled={disabled} onChange={e=>onChange(+e.target.value)}/><output htmlFor={controlId}>{Number.isFinite(value)?value:'—'}{unit}</output></div>
}
export function ToggleSwitch({label,description,value,onChange,disabled=false}:{label:string;description?:string;value:boolean;onChange:(v:boolean)=>void;disabled?:boolean}){
 return <div className="compact-toggle"><div><strong>{label}</strong>{description&&<small>{description}</small>}</div><button type="button" className="toggle-switch" role="switch" aria-label={label} aria-checked={value} disabled={disabled} onClick={()=>onChange(!value)}><span/></button></div>
}
// Popovers are attached to the nearest native dialog (or body) so they do not
// get clipped by scrolling editor panes. Position is constrained to the viewport.
function usePopup(open:boolean,anchor:React.RefObject<HTMLElement|null>,panel:React.RefObject<HTMLElement|null>,close:()=>void,width?:number){
 const [placement,setPlacement]=useState<CSSProperties>({})
 const [host,setHost]=useState<HTMLElement|null>(null)
 useLayoutEffect(()=>{
  if(!open||!anchor.current)return
  const el=anchor.current;setHost(el.closest('dialog')??document.body)
  const position=()=>{
   const a=el.getBoundingClientRect(),d=el.closest('dialog')?.getBoundingClientRect()
   const leftBound=Math.max(8,d?.left??8),rightBound=Math.min(window.innerWidth-8,d?.right??window.innerWidth-8)
   const topBound=Math.max(8,d?.top??8),bottomBound=Math.min(window.innerHeight-8,d?.bottom??window.innerHeight-8)
   const w=Math.max(80,Math.min(width??Math.max(a.width,160),rightBound-leftBound))
   const below=bottomBound-a.bottom-5,above=a.top-topBound-5
   const up=below<180&&above>below,available=Math.max(64,up?above:below)
   setPlacement({position:'fixed',width:w,left:Math.max(leftBound,Math.min(a.left,rightBound-w)),maxHeight:Math.min(300,available),...(up?{bottom:window.innerHeight-a.top+5}:{top:a.bottom+5})})
  }
  position();window.addEventListener('resize',position);window.addEventListener('scroll',position,true)
  const outside=(e:PointerEvent)=>{if(!el.contains(e.target as Node)&&!panel.current?.contains(e.target as Node))close()}
  document.addEventListener('pointerdown',outside,true)
  return()=>{window.removeEventListener('resize',position);window.removeEventListener('scroll',position,true);document.removeEventListener('pointerdown',outside,true)}
 },[open,width])
 return {host,placement}
}
export function ThemedSelect({label,value,options,disabled,onChange,hideLabel=false}:ControlProps&{value:string;options:Option[];onChange:(s:string)=>void;hideLabel?:boolean}){
 const id=useId(),anchor=useRef<HTMLButtonElement>(null),panel=useRef<HTMLDivElement>(null)
 const [open,setOpen]=useState(false),[active,setActive]=useState(0),typed=useRef({text:'',at:0})
 const selected=Math.max(0,options.findIndex(o=>o[0]===value))
 const close=()=>setOpen(false)
 const {host,placement}=usePopup(open,anchor,panel,close)
 useEffect(()=>{if(disabled)setOpen(false)},[disabled])
 useEffect(()=>{if(open)panel.current?.querySelector('[data-active=true]')?.scrollIntoView({block:'nearest'})},[open,active,host])
 function choose(i:number){if(options[i])onChange(options[i][0]);close();anchor.current?.focus()}
 function show(i=selected){if(!disabled&&options.length){setActive(i);setOpen(true)}}
 return <div className={'themed-select-field'+(hideLabel?' no-label':'')}>
  {!hideLabel&&<span className="control-label" id={id+'-label'}>{label}</span>}
  <button type="button" ref={anchor} className="themed-select-trigger" role="combobox" aria-label={label} aria-haspopup="listbox" aria-expanded={open} aria-controls={open?id+'-options':undefined} aria-activedescendant={open?id+'-option-'+active:undefined} disabled={disabled} onClick={()=>open?close():show()} onKeyDown={e=>{
   if(e.key==='Escape'&&open){e.preventDefault();e.stopPropagation();close();return}
   if(e.key==='Tab'){close();return}
   if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();const pos=e.key==='Home'?0:e.key==='End'?options.length-1:Math.max(0,Math.min(options.length-1,(open?active:selected)+(e.key==='ArrowDown'?1:-1)));open?setActive(pos):show(pos);return}
   if(e.key==='Enter'||e.key===' '){e.preventDefault();open?choose(active):show();return}
   if(e.key.length===1&&!e.ctrlKey&&!e.metaKey&&!e.altKey){const now=Date.now(),s=(now-typed.current.at<650?typed.current.text:'')+e.key.toLowerCase();typed.current={text:s,at:now};const i=options.findIndex(o=>o[1].toLowerCase().startsWith(s));if(i>=0){e.preventDefault();open?setActive(i):show(i)}}
  }}><span>{options.find(o=>o[0]===value)?.[1]??value}</span><ChevronDown size={15}/></button>
  {open&&host&&createPortal(<div ref={panel} id={id+'-options'} className="themed-popover themed-options" role="listbox" aria-label={label+' options'} style={placement}>{options.map(([v,n],i)=><div key={v} id={id+'-option-'+i} role="option" aria-selected={v===value} data-active={i===active} className="themed-option" onPointerMove={()=>setActive(i)} onPointerDown={e=>e.preventDefault()} onClick={()=>choose(i)}><span>{n}</span>{v===value&&<Check size={14}/>}</div>)}</div>,host)}
 </div>
}
const palette=['#F5DE59','#FFFFFF','#111111']
const valid=(v:string)=>/^#[0-9a-f]{6}$/i.test(v)
export function CompactColor({label,value,onChange,disabled,hideLabel=false,quickColors=palette}:ControlProps&{value:string;onChange:(s:string)=>void;hideLabel?:boolean;quickColors?:string[]}){
 const anchor=useRef<HTMLButtonElement>(null),panel=useRef<HTMLDivElement>(null),[open,setOpen]=useState(false),[hex,setHex]=useState(value)
 const color=valid(value)?value.toUpperCase():'#111111'
 const custom=!quickColors.some(c=>c.toUpperCase()===color)
 const close=()=>setOpen(false)
 const {host,placement}=usePopup(open,anchor,panel,close,220)
 useEffect(()=>setHex(value.toUpperCase()),[value])
 useEffect(()=>{if(disabled)setOpen(false)},[disabled])
 return <div className={'compact-color'+(hideLabel?' color-only':'')}>
  {!hideLabel&&<span className="control-label">{label}</span>}
  <div className="compact-swatches" role="group" aria-label={label}>
   {quickColors.map(c=><button key={c} type="button" className="color-swatch" aria-label={label+' '+c} aria-pressed={c.toUpperCase()===color} disabled={disabled} style={{background:c}} onClick={()=>{close();onChange(c)}}/>)}
   <button type="button" className={'color-swatch custom-swatch'+(custom?' custom-active':'')} ref={anchor} aria-label={'Custom '+label} aria-expanded={open} aria-pressed={custom} disabled={disabled} style={custom?{background:color}:undefined} onClick={()=>{setHex(color);setOpen(v=>!v)}}>{!custom&&<Pipette size={14}/>}</button>
  </div>
  {open&&host&&createPortal(<div ref={panel} className="themed-popover color-popover" style={placement} onKeyDown={e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();anchor.current?.focus()}}}>
   <strong>{label}</strong><div className="color-edit"><input aria-label={label+' native color'} type="color" value={color} onChange={e=>{setHex(e.target.value.toUpperCase());onChange(e.target.value.toUpperCase())}}/><input aria-label={label+' HEX'} value={hex} maxLength={7} aria-invalid={!valid(hex)} onChange={e=>{const h=e.target.value.toUpperCase();setHex(h);if(valid(h))onChange(h)}} onKeyDown={e=>{if(e.key==='Enter'&&valid(hex)){close();anchor.current?.focus()}}}/></div><button className="secondary" type="button" onClick={()=>{close();anchor.current?.focus()}}>Done</button>
  </div>,host)}
 </div>
}
const categoryIcons={title:Type,'Text Appearance':Type,'Text Structure':ListTree,'Typography':Type,'Position':Move,'Font Library':Library,'Spacing & Block Position':Move,'Keyword Styling':Highlighter,'Text Effects':Sparkles,'Text Background':Square,'Global Layout':LayoutGrid,'Hook & Automatic Text Structure':WandSparkles,'Logo Overlay':Image,'Manual Frame Selection':Film,'Smart Regenerate':RefreshCw,'OCR Reference Importer & Saved Templates':ScanText}
const categoryIcon=(title:string)=>Object.entries(categoryIcons).find(([k])=>k.toLowerCase()===title.toLowerCase())?.[1]??SlidersHorizontal
export function Accordion({title,group,context,children}:{title:string;group:string;context?:string;children:ReactNode}){
 const Icon=categoryIcon(title)
 return <details className="simple-options compact-accordion" name={group} onToggle={e=>{const el=e.currentTarget;if(el.open){document.querySelectorAll<HTMLDetailsElement>('details.compact-accordion').forEach(other=>{if(other!==el&&other.getAttribute('name')===group&&other.open)other.open=false})}}}><summary><span className="accordion-title"><Icon size={15} aria-hidden="true"/><span>{title}</span></span>{context&&<small className="accordion-context">{context}</small>}<ChevronDown className="accordion-chevron" size={16} aria-hidden="true"/></summary><div className="accordion-body">{children}</div></details>
}
