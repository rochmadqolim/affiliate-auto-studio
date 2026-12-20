// Deliberately limited to the ASS dialect emitted by this application's engine.
// Parse once per style/revision; do not invoke FFmpeg or change video source.
export type Color={fill:string;opacity:number}
export type Style={name:string;font:string;size:number;spacing?:number;studio?:boolean;studioFactor?:number;primary:Color;outline:Color;back:Color;bold:boolean;italic:boolean;border:number;stroke:number;shadow:number;align:number;ml:number;mr:number;mv:number}
export type Run={text:string;color:Color;stroke:number}
export type Event={start:number;end:number;layer:number;style:Style;x:number;y:number;align:number;size:number;scale:number;blur?:number;move?:number[];fade?:number[];transforms:number[][];runs:Run[];drawing?:number[];invisible:boolean}
const clamp=(n:number,min=0,max=1)=>Math.max(min,Math.min(max,n))
export function assColor(value:string):Color {
 const h=value.replace(/^&H/i,'').replace(/&+$/,'').padStart(8,'0')
 return {fill:'#'+h.slice(6,8)+h.slice(4,6)+h.slice(2,4),opacity:1-parseInt(h.slice(0,2),16)/255}
}
const stamp=(v:string)=>{const [h,m,s]=v.split(':').map(Number);return h*3600+m*60+s}
const nums=(s:string)=>s.split(',').map(Number)
export function parseAss(ass:string):Event[] {
 const styles=new Map<string,Style>(),events:Event[]=[]
 let studioFactor=1
 for(const line of ass.split(/\r?\n/)){
  if(line.startsWith('; AAS-StudioScale: '))studioFactor=Number(line.split(":")[1])||1
  if(line.startsWith('Style: ')){
   const a=line.slice(7).split(',')
   styles.set(a[0],{name:a[0],font:a[1],size:+a[2],spacing:+a[13],studio:a[0].startsWith("Studio"),studioFactor,primary:assColor(a[3]),outline:assColor(a[5]),back:assColor(a[6]),bold:+a[7]!==0,italic:+a[8]!==0,border:+a[15],stroke:+a[16],shadow:+a[17],align:+a[18],ml:+a[19],mr:+a[20],mv:+a[21]})
  }
  if(!line.startsWith('Dialogue: '))continue
  const a=line.slice(10).split(','),style=styles.get(a[3]);if(!style||a[3]==='Accent')continue
  const e:Event={start:stamp(a[1]),end:stamp(a[2]),layer:+a[0],style,x:540,y:1920-style.mv,align:style.align,size:style.size,scale:1,transforms:[],runs:[],invisible:false}
  let color={...style.primary},stroke=style.stroke,drawing=false
  const text=a.slice(9).join(',')
  for(const part of text.split(/(\{[^}]*\})/g)){
   if(!part)continue
   if(part.startsWith('{')&&part.endsWith('}')){
    // Transforms must be stripped before ordinary tags are read.
    const tags=part.slice(1,-1).replace(/\\t\((\d+),(\d+),\\fscx(\d+)\\fscy\d+\)/g,(_,a,b,c)=>{e.transforms.push([+a,+b,+c/100]);return ''})
    for(const tag of tags.matchAll(/\\(pos|move|fad)\(([^)]*)\)|\\(an|fs|fscx|bord|shad|blur|p)(-?\d+(?:\.\d+)?)|\\(1c|1a|3a|4a)(&H[0-9A-Fa-f]+&*)/g)){
     if(tag[1]){const n=nums(tag[2]);if(tag[1]==='pos'){[e.x,e.y]=n}else if(tag[1]==='move'){e.move=n;[e.x,e.y]=n}else e.fade=n}
     else if(tag[3]){const n=+tag[4];switch(tag[3]){case'an':e.align=n;break;case'fs':e.size=n;break;case'fscx':e.scale=n/100;break;case'bord':stroke=n;break;case'blur':e.blur=n;break;case'p':drawing=n!==0;break}}
     else if(tag[5]==='1c')color=assColor(tag[6])
     else if(tag[5]==='1a')color={...color,opacity:1-parseInt(tag[6].replace('&H',''),16)/255}
    }
   }else if(drawing){const n=part.match(/-?\d+(?:\.\d+)?/g)?.map(Number);if(n&&n.length>=8){e.drawing=n;e.runs.push({text:'',color,stroke:0})}}
   else e.runs.push({text:part.replace(/\\N/g,'\n'),color:{...color},stroke})
  }
  e.invisible=e.runs.every(r=>r.color.opacity===0)
  if(Number.isFinite(e.start)&&e.end>e.start)events.push(e)
 }
 return events.sort((a,b)=>a.start-b.start||a.layer-b.layer)
}
export function frameFor(e:Event,time:number){
 const duration=(e.end-e.start)*1000,t=clamp((time-e.start)*1000,0,duration)
 let scale=e.scale
 for(const [a,b,target] of e.transforms){if(t<a)break;scale+= (target-scale)*clamp((t-a)/Math.max(1,b-a))}
 let x=e.x,y=e.y,opacity=1
 if(e.move){const [x1,y1,x2,y2,a=0,b=duration]=e.move,d=clamp((t-a)/Math.max(1,b-a));x=x1+(x2-x1)*d;y=y1+(y2-y1)*d}
 if(e.fade){const [a,b]=e.fade;opacity=Math.min(1,a?t/a:1,b?(duration-t)/b:1)}
 return {x,y,scale,opacity:clamp(opacity)}
}
// Start times are sorted; prefix maximum ends avoid scanning a full transcript every frame.
const endIndex=new WeakMap<Event[],number[]>()
export function activeEvents(events:Event[],t:number){
 let ends=endIndex.get(events)
 if(!ends){let max=-Infinity;ends=events.map(e=>max=Math.max(max,e.end));endIndex.set(events,ends)}
 let lo=0,hi=events.length
 while(lo<hi){const mid=(lo+hi)>>>1;if(events[mid].start<=t)lo=mid+1;else hi=mid}
 const result:Event[]=[]
 for(let i=lo-1;i>=0&&ends[i]>t;i--)if(events[i].end>t)result.push(events[i])
 return result.reverse().sort((a,b)=>a.layer-b.layer)
}
