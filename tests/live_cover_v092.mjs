import test from 'node:test'
import assert from 'node:assert/strict'
import {coverTimeline,coverSeek,coverFrame,layerKey} from '../frontend/src/liveCoverTimeline.ts'
const config=(type='static',transition='cut',duration=1.5,enabled=true)=>({enabled,type,transition,duration})

test('prefix duration and source time preserve narration and karaoke',()=>{
 for(const type of ['static','motion']){
  const c=config(type)
  assert.deepEqual(coverTimeline(c,60),{video:60,prefix:1.5,layer:1.5,total:61.5})
  assert.deepEqual(coverSeek(c,60,.75),{time:.75,mediaTime:0,introTime:.75,inIntro:true})
  assert.deepEqual(coverSeek(c,60,1.5),{time:1.5,mediaTime:0,introTime:1.5,inIntro:false})
  assert.equal(coverSeek(c,60,12).mediaTime,10.5)
  assert.equal(coverSeek(c,60,61.5).mediaTime,60)
 }
})
test('overlay has unchanged duration and follows actual video time',()=>{
 const c=config('overlay','fade')
 assert.deepEqual(coverTimeline(c,60),{video:60,prefix:0,layer:1.5,total:60})
 assert.equal(coverSeek(c,60,1.35).mediaTime,1.35)
 assert.equal(coverTimeline(c,.2).layer,.2)
 assert.equal(coverFrame(c,.2,0).opacity,1)
 assert.ok(Math.abs(coverFrame(c,.2,.1).opacity-.5)<1e-9)
})
test('cut and fade match first-frame transition without black frames',()=>{
 for(const type of ['static','motion','overlay']){
  assert.equal(coverFrame(config(type,'cut'),60,1.49).opacity,1)
  assert.equal(coverFrame(config(type,'cut'),60,1.5).visible,false)
  assert.equal(coverFrame(config(type,'fade'),60,1.1).opacity,1)
  assert.ok(Math.abs(coverFrame(config(type,'fade'),60,1.35).opacity-.5)<1e-9)
  assert.equal(coverFrame(config(type,'fade'),60,1.5).opacity,0)
 }
})
test('motion uses finite 6% zoom, static and overlay do not zoom',()=>{
 assert.equal(coverFrame(config('motion'),60,0).scale,1)
 assert.ok(coverFrame(config('motion'),60,.75).scale>1.02)
 assert.equal(coverFrame(config('motion'),60,44/30).scale,1.06)
 assert.equal(coverFrame(config('static'),60,1).scale,1)
 assert.equal(coverFrame(config('overlay'),60,1).scale,1)
})
test('disabled cover and invalid seek bounds preserve video',()=>{
 const c=config('motion','fade',1.5,false)
 assert.equal(coverTimeline(c,60).total,60)
 assert.equal(coverFrame(c,60,0).visible,false)
 assert.equal(coverSeek(c,60,Infinity).time,0)
 assert.equal(coverSeek(c,60,-5).mediaTime,0)
 assert.equal(coverSeek(c,60,70).mediaTime,60)
})
test('cache key ignores timing/revision, distinguishes design, kind, media and project',()=>{
 const base={id:'a',revision:1,config:config(),designKey:'original',picture:'saved.jpg'}
 assert.equal(layerKey(base,'v1'),layerKey({...base,revision:2,config:config('motion','fade',3)},'v1'))
 assert.notEqual(layerKey(base,'v1'),layerKey({...base,config:config('overlay')},'v1'))
 assert.notEqual(layerKey(base,'v1'),layerKey({...base,designKey:'edited'},'v1'))
 assert.notEqual(layerKey(base,'v1'),layerKey({...base,id:'b'},'v1'))
 assert.notEqual(layerKey(base,'v1'),layerKey(base,'v2'))
})
