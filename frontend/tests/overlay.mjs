import assert from 'node:assert/strict'
import fs from 'node:fs'
import {parseAss,activeEvents,frameFor,assColor} from '../src/assOverlay.ts'
const fixtures=JSON.parse(fs.readFileSync(process.argv[2]||new URL('./ass-fixtures.json',import.meta.url),'utf8'))
const all=Object.entries(fixtures)
assert.equal(all.length,10)
for(const [name,ass] of all){
 const ev=parseAss(ass)
 assert.ok(ev.length,name)
 assert.ok(activeEvents(ev,10.5).length,name+' later cue')
 assert.equal(activeEvents(ev,6).length,0,name+' silence')
 assert.equal(activeEvents(ev,14).length,0,name+' end')
 for(const e of ev){
  assert.ok(e.end>e.start)
  assert.ok(e.runs.every(r=>!r.text.includes('{\\')),name+' tag leak')
  assert.ok(Number.isFinite(e.size)&&e.size>0)
  const frame=frameFor(e,(e.start+e.end)/2)
  assert.ok(Number.isFinite(frame.x)&&Number.isFinite(frame.y)&&frame.opacity>=0&&frame.opacity<=1)
 }
 console.log(name,ev.length,'events OK')
}
const k=parseAss(fixtures['karaoke-highlight'])
assert.ok(activeEvents(k,.2).some(e=>e.runs.some(r=>r.color.fill.toLowerCase()==='#fde047')))
assert.ok(activeEvents(k,.45).every(e=>e.runs.every(r=>r.color.fill.toLowerCase()!=='#fde047')))
const box=parseAss(fixtures['active-word-box'])
assert.ok(activeEvents(box,.2).some(e=>e.style.border===3))
const banner=parseAss(fixtures['solid-banner'])
assert.ok(banner.some(e=>e.drawing?.length===8))
const impact=parseAss(fixtures['bold-impact'])
assert.ok(new Set(impact.map(e=>e.size)).size>1)
assert.deepEqual(assColor('&H8047E0FD&'),{fill:'#FDE047',opacity:1-128/255})
const pop=parseAss(fixtures['single-word-pop'])
assert.ok(pop.some(e=>e.transforms.length))
const split=parseAss(fixtures['split-typography'])
assert.ok(split.some(e=>e.move))
console.log('PASS: 10 templates / legacy, full timeline, seek, silence, karaoke, word boxes, animation and geometry')
