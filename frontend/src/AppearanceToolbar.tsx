import {useEffect,useLayoutEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import {Check,ChevronDown,LockKeyhole,Moon,RotateCcw,Sun} from 'lucide-react'
import {ACCENT_PRESETS,APPEARANCE_KEY,DEFAULT_APPEARANCE,appearanceTokens,normalizeHex,onAccent,parseAppearance,type Appearance} from './appearance'

export function useAppearance(){
 const [value,setValue]=useState<Appearance>(()=>{
  try{return parseAppearance(localStorage.getItem(APPEARANCE_KEY))}catch{return {...DEFAULT_APPEARANCE}}
 })
 useLayoutEffect(()=>{
  const root=document.documentElement
  root.dataset.theme=value.mode
  root.style.colorScheme=value.mode
  for(const [key,v] of Object.entries(appearanceTokens(value)))root.style.setProperty(key,v)
  const meta=document.querySelector('meta[name="theme-color"]')
  meta?.setAttribute('content',value.mode==='dark'?'#141618':'#F3F5F7')
  try{localStorage.setItem(APPEARANCE_KEY,JSON.stringify(value))}catch{/* Preferences remain available for this session. */}
 },[value])
 return [value,setValue] as const
}
export function AppearanceToolbar({value,onChange}:{value:Appearance;onChange:(v:Appearance)=>void}){
 const [open,setOpen]=useState(false)
 const [custom,setCustom]=useState(value.accent)
 const [position,setPosition]=useState({left:0,top:0,width:380})
 const trigger=useRef<HTMLButtonElement>(null)
 const pop=useRef<HTMLDivElement>(null)
 useEffect(()=>setCustom(value.accent),[value.accent])
 const place=()=>{
  if(!trigger.current)return
  const rect=trigger.current.getBoundingClientRect()
  const width=Math.min(392,window.innerWidth-24)
  setPosition({width,left:Math.max(12,Math.min(rect.right-width,window.innerWidth-width-12)),top:rect.bottom+10})
 }
 useLayoutEffect(()=>{
  if(!open)return
  place()
  // Measured using the trigger; portal bypasses workspace overflow clipping.
  const outside=(e:PointerEvent)=>{
   const node=e.target as Node
   if(!trigger.current?.contains(node)&&!pop.current?.contains(node))setOpen(false)
  }
  const key=(e:KeyboardEvent)=>{
   if(e.key==='Escape'){setOpen(false);trigger.current?.focus();e.stopPropagation()}
  }
  window.addEventListener('resize',place)
  window.addEventListener('scroll',place,true)
  document.addEventListener('pointerdown',outside)
  document.addEventListener('keydown',key);
  (pop.current?.querySelector<HTMLButtonElement>('.accent-swatch[aria-pressed="true"]')??pop.current?.querySelector<HTMLButtonElement>('.accent-swatch'))?.focus({preventScroll:true})
  return()=>{window.removeEventListener('resize',place);window.removeEventListener('scroll',place,true);document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',key)}
 },[open])
 const pick=(accent:string)=>{setCustom(accent);onChange({...value,accent})}
 const input=(raw:string)=>{
  setCustom(raw)
  const normalized=normalizeHex(raw)
  if(normalized)onChange({...value,accent:normalized})
 }
 return <div className="appearance-toolbar" aria-label="Appearance">
  <button type="button" className="appearance-button" aria-label={value.mode==='dark'?'Switch to light mode':'Switch to dark mode'} title={value.mode==='dark'?'Light mode':'Dark mode'} onClick={()=>onChange({...value,mode:value.mode==='dark'?'light':'dark'})}>
   {value.mode==='dark'?<Sun size={19}/>:<Moon size={18}/>}
  </button>
  <button ref={trigger} type="button" className="appearance-button accent-trigger" aria-label="Accent color" title="Accent color" aria-haspopup="dialog" aria-expanded={open} aria-controls={open?'accent-popover':undefined} onClick={()=>{if(!open)place();setOpen(x=>!x)}}>
   <span className="accent-current" style={{background:value.accent}}/><ChevronDown size={14}/>
  </button>
  <button type="button" className="appearance-button" aria-label="Secure Access" title="Secure Access" onClick={()=>window.open("/auth/account","_blank","noopener,noreferrer")}><LockKeyhole size={17}/></button>
  {open&&createPortal(<div id="accent-popover" ref={pop} className="accent-popover" role="dialog" aria-label="Accent color" style={position}>
   <div className="accent-popover-head"><strong>Accent color</strong><button className="text-btn" type="button" onClick={()=>pick(DEFAULT_APPEARANCE.accent)}><RotateCcw size={13}/> Reset</button></div>
   <div className="accent-swatches" role="group" aria-label="Preset colors">
    {ACCENT_PRESETS.map(c=><button type="button" className="accent-swatch" key={c.hex} aria-label={c.name} aria-pressed={c.hex===value.accent} title={c.name+' · '+c.hex} style={{background:c.hex,color:onAccent(c.hex)}} onClick={()=>pick(c.hex)}>{c.hex===value.accent&&<Check size={17}/>}</button>)}
   </div>
   <div className="accent-custom">
    <label htmlFor="accent-hex">Custom color</label>
    <input className="accent-native" aria-label="Custom accent color picker" type="color" value={value.accent} onChange={e=>pick(e.target.value.toUpperCase())}/>
    <input id="accent-hex" aria-label="Custom HEX" className="accent-hex" type="text" spellCheck={false} maxLength={7} placeholder="#D3ED96" value={custom} aria-invalid={!normalizeHex(custom)} onChange={e=>input(e.target.value)} onBlur={()=>{if(!normalizeHex(custom))setCustom(value.accent)}} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();if(normalizeHex(custom))setOpen(false);trigger.current?.focus()}}}/>
   </div>
  </div>,document.body)}
 </div>
}
