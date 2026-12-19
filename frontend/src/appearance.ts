export type ThemeMode='dark'|'light'
export type Appearance={mode:ThemeMode;accent:string}
export const APPEARANCE_KEY='aas.appearance.v1'
export const DEFAULT_APPEARANCE:Appearance={mode:'dark',accent:'#D3ED96'}
export const ACCENT_PRESETS=[
 {name:'Lime',hex:'#D3ED96'},{name:'Sky',hex:'#86BDF5'},
 {name:'Lavender',hex:'#B6A0EF'},{name:'Teal',hex:'#68CBB5'},
 {name:'Peach',hex:'#F4BB91'},{name:'Rose',hex:'#E89DB6'},
 {name:'Slate',hex:'#C1CBD9'},{name:'Gold',hex:'#EAC96C'},
] as const
export function normalizeHex(value:unknown):string|null{
 return typeof value==='string'&&/^#[0-9a-f]{6}$/i.test(value)?value.toUpperCase():null
}
export function parseAppearance(raw:string|null):Appearance{
 try{
  const saved=JSON.parse(raw??'null')
  return {mode:saved?.mode==='light'?'light':'dark',accent:normalizeHex(saved?.accent)??DEFAULT_APPEARANCE.accent}
 }catch{return {...DEFAULT_APPEARANCE}}
}
function rgb(hex:string){return [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16))}
function blend(a:string,b:string,ratio:number){
 const x=rgb(a),y=rgb(b)
 return '#'+x.map((v,i)=>Math.round(v*(1-ratio)+y[i]*ratio).toString(16).padStart(2,'0')).join('').toUpperCase()
}
function luminance(hex:string){
 const [r,g,b]=rgb(hex).map(v=>{const x=v/255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4})
 return .2126*r+.7152*g+.0722*b
}
export function contrastRatio(a:string,b:string){
 const x=luminance(a),y=luminance(b)
 return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)
}
export function onAccent(accent:string){return contrastRatio(accent,'#000000')>=contrastRatio(accent,'#FFFFFF')?'#000000':'#FFFFFF'}
export function appearanceTokens(value:Appearance):Record<string,string>{
 const accent=normalizeHex(value.accent)??DEFAULT_APPEARANCE.accent
 const dark=value.mode==='dark'
 const bg=dark?'#141618':'#F3F5F7',panel=dark?'#1C1F22':'#FFFFFF'
 const soft=blend(panel,accent,dark ? .12 : .10),strong=blend(panel,accent,dark ? .21 : .16)
 // Keep the exact chosen color for filled controls; adapt only UI foreground
 // and borders so even black/white custom colors stay legible on both themes.
 const backgrounds=[bg,panel,soft,strong,dark?'#363D41':'#E5E9EE']
 let foreground=accent
 for(let i=0;i<=100;i++){
  foreground=blend(accent,dark?'#FFFFFF':'#000000',i/100)
  if(backgrounds.every(b=>contrastRatio(foreground,b)>=4.5))break
 }
 let line=foreground
 for(let i=0;i<=100;i++){
  line=blend(panel,foreground,i/100)
  if(contrastRatio(line,panel)>=3&&contrastRatio(line,soft)>=3)break
 }
 const on=onAccent(accent)
 return {'--accent-fill':accent,'--accent':foreground,'--accent-on':on,
  '--accent-soft':soft,'--accent-strong':strong,'--accent-line':line,
  '--accent-hover':blend(accent,on==='#000000'?'#FFFFFF':'#000000',.12)}
}
