/** Same word anchors and weighted fallback as engine/word_timing.py.
 * Saved timestamps are authoritative; unsaved edits use the same calculation. */
export type TimingWord={start:number;end:number;text:string;probability?:number;estimated?:boolean}
export type TimedCue={start:number;end:number;text:string;words?:TimingWord[]}

const tokens=(s:string)=>s.trim().split(/\s+/).filter(Boolean)
const norm=(s:string)=>s.toLowerCase().replace(/[^\p{L}\p{N}_]/gu,'')
const key=(s:string)=>norm(s)||s.toLowerCase()
const ms=(n:number)=>Math.floor(n*1000+.5)
const weight=(s:string)=>2+Math.min(16,Array.from(norm(s)).length)

function pairs(a:string[],b:string[]):[number,number][]{
  const result:[number,number][]=[]
  if(a.length===b.length&&a.every((v,i)=>v===b[i]))return a.map((_,i)=>[i,i])
  if(a.length*b.length>262144){
    const positions=new Map<string,number[]>()
    b.forEach((v,i)=>{const list=positions.get(v)??[];list.push(i);positions.set(v,list)})
    let j=0
    a.forEach((v,i)=>{const list=positions.get(v)??[];let lo=0,hi=list.length;while(lo<hi){const k=(lo+hi)>>1;if(list[k]<j)lo=k+1;else hi=k}
      if(lo<list.length){j=list[lo];result.push([i,j]);j++}})
    return result
  }
  const rows=Array.from({length:a.length+1},()=>new Uint16Array(b.length+1))
  for(let i=a.length-1;i>=0;i--)for(let j=b.length-1;j>=0;j--)rows[i][j]=a[i]===b[j]?1+rows[i+1][j+1]:Math.max(rows[i+1][j],rows[i][j+1])
  let i=0,j=0
  while(i<a.length&&j<b.length){
    if(a[i]===b[j]){result.push([i,j]);i++;j++}
    else if(rows[i+1][j]>=rows[i][j+1])i++
    else j++
  }
  return result
}
function similar(a:string,b:string){
  if(a===b)return true
  const aa=Array.from(a),bb=Array.from(b)
  if(Math.min(aa.length,bb.length)<3||Math.max(aa.length,bb.length)>128)return false
  return 2*pairs(aa,bb).length/(aa.length+bb.length)>=.72
}
function estimate(ts:string[],a:number,b:number):TimingWord[]{
  if(!ts.length)return []
  const lo=ms(a),hi=ms(Math.max(a,b)),weights=ts.map(weight),total=weights.reduce((a,b)=>a+b,0)
  let used=0,cursor=lo
  return ts.map((text,i)=>{used+=weights[i];const end=lo+Math.floor((hi-lo)*used/total+.5),row={text,start:cursor/1000,end:end/1000,estimated:true};cursor=end;return row})
}
function anchorsIn(words:TimingWord[],start:number,end:number):TimingWord[]{
  const lo=ms(start),hi=ms(end);let cursor=lo
  const out:TimingWord[]=[]
  for(const w of words){
    if(!Number.isFinite(w.start)||!Number.isFinite(w.end))continue
    const ts=tokens(w.text),estimated=w.estimated===true
    if(!ts.length||w.end<w.start||(w.end===w.start&&!estimated))continue
    const a=Math.max(cursor,lo,ms(w.start)),b=Math.min(hi,ms(w.end))
    if(b<a||(b===a&&!estimated)||a>hi)continue
    if(ts.length>1)out.push(...estimate(ts,a/1000,b/1000))
    else {const row:TimingWord={text:ts[0],start:a/1000,end:b/1000}
      if(estimated)row.estimated=true
      else if(w.probability!==undefined&&Number.isFinite(w.probability))row.probability=Math.round(Math.max(0,Math.min(1,w.probability))*10000)/10000
      out.push(row)}
    cursor=b
  }
  return out
}

export function repairWords(start:number,end:number,text:string,words:TimingWord[],estimateAll=false):TimingWord[]{
  const ts=tokens(text)
  if(!ts.length||!Number.isFinite(start)||!Number.isFinite(end)||end<=start)return []
  const old=anchorsIn(words,start,end)
  if(!old.length)return estimateAll?estimate(ts,start,end):[]
  const a=old.map(w=>key(w.text)),b=ts.map(key),exact=pairs(a,b),matches:[number,number][]=[]
  let pi=-1,pj=-1
  for(const [i,j] of [...exact,[a.length,b.length]]){
    if(i-pi===j-pj)for(let x=pi+1,y=pj+1;x<i;x++,y++)if(similar(a[x],b[y]))matches.push([x,y])
    if(i<a.length)matches.push([i,j])
    pi=i;pj=j
  }
  if(!matches.length)return estimateAll?estimate(ts,start,end):[]
  const result:TimingWord[]=[];let cursor=start,index=0
  for(const [i,j] of matches){
    const row={...old[i],text:ts[j]}
    if(a[i]!==b[j])delete row.probability
    result.push(...estimate(ts.slice(index,j),cursor,row.start),row)
    cursor=row.end;index=j+1
  }
  result.push(...estimate(ts.slice(index),cursor,end))
  return result
}

export function wordsFromSource(cue:TimedCue,source:TimedCue[]):TimingWord[]{
  const words=source.filter(c=>c.start<cue.end+.005&&c.end>cue.start-.005)
    .flatMap(c=>c.words??[]).filter(w=>w.end>=cue.start-.002&&w.start<=cue.end+.002)
  return repairWords(cue.start,cue.end,cue.text,words)
}
const timingCache=new WeakMap<TimedCue,TimingWord[]>()
export function cueWords(cue:TimedCue){const cached=timingCache.get(cue);if(cached)return cached;const next=repairWords(cue.start,cue.end,cue.text,cue.words??[],true);timingCache.set(cue,next);return next}

export function activeWordIndex(cue:TimedCue,time:number):number{
  const {start,end}=cue
  if(time<start||time>=end||end<=start)return -1
  let cursor=start
  const words=cueWords(cue)
  for(let i=0;i<words.length;i++){
    const a=Math.max(cursor,start,Math.min(end,words[i].start)),b=Math.max(a,Math.min(end,words[i].end))
    if(time>=a&&time<b)return i
    cursor=b
  }
  return -1
}
