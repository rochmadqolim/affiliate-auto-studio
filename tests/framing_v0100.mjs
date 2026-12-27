import test from 'node:test'
import assert from 'node:assert/strict'
import {DEFAULT_FRAMING,normalizeFraming,positionFraming,framingGeometry,snapSubtitle,zoneStatus} from '../frontend/src/framing.ts'
test('auto fill and geometry never leave canvas blank',()=>{
 for(let scale=100;scale<=150;scale++)for(const x of [-25,0,25])for(const y of [-25,0,25]){
  const f=normalizeFraming({scale,x,y}),g=framingGeometry(f)
  assert.equal(g.w*16,g.h*9);assert.ok(g.x>=0&&g.y>=0&&g.x+1080<=g.w&&g.y+1920<=g.h)
 }
 assert.deepEqual(positionFraming(DEFAULT_FRAMING,'x',15),{scale:130,x:15,y:0})
 assert.deepEqual(normalizeFraming({scale:100,x:15,y:-15}),DEFAULT_FRAMING)
})
test('zone status uses full bounds, no card simulation',()=>{
 assert.equal(zoneStatus({left:10,right:70,top:40,bottom:64}),'safe')
 assert.equal(zoneStatus({left:10,right:84,top:40,bottom:64}),'danger')
 assert.equal(zoneStatus({left:60,right:78,top:17,bottom:24}),'warning')
 assert.equal(zoneStatus(null),'idle')
})
test('soft snapping only close to edge, permits unsafe manual position',()=>{
 const b={left:10,right:70,top:40,bottom:75},s={x:45,y:60}
 assert.deepEqual(snapSubtitle(s,{x:57,y:60},b),{x:58,y:60})
 assert.deepEqual(snapSubtitle(s,{x:70,y:60},b),{x:70,y:60})
 assert.deepEqual(snapSubtitle(s,{x:45,y:66},b),{x:45,y:67})
 assert.deepEqual(snapSubtitle({x:58,y:60},{x:59,y:60},{...b,left:23,right:83}),{x:59,y:60})
})
