// Node >=22 with native TypeScript support: compare timeline index against original linear filter.
import assert from 'node:assert/strict';
import {activeEvents} from '../src/assOverlay.ts';
let seed=51;
const random=()=>((seed=Math.imul(seed,1664525)+1013904223|0)>>>0)/2**32;
const items=Array.from({length:5000},(_,i)=>{const start=Math.floor(random()*6000)/10;return {start,end:start+.01+random()*5,layer:i%5,id:i}});
items.push({start:0,end:600,layer:0,id:'long-overlap'});
items.sort((a,b)=>a.start-b.start||a.layer-b.layer);
for(let i=0;i<1000;i++){
 const t=i<500?random()*600:items[i].start;
 assert.deepEqual(activeEvents(items,t),items.filter(e=>e.start<=t&&t<e.end).sort((a,b)=>a.layer-b.layer));
}
assert.deepEqual(activeEvents(items,-1),[]);
assert.deepEqual(activeEvents(items,700),[]);
console.log('PASS interval index matches linear scan for 1002 timestamps (5001 overlapping events)');
