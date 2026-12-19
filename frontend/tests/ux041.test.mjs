import {test} from 'node:test'
import assert from 'node:assert/strict'
import {ACCENT_PRESETS,DEFAULT_APPEARANCE,normalizeHex,parseAppearance,appearanceTokens,contrastRatio,onAccent} from '../src/appearance.ts'
import {addToast,remainingTime,TOAST_MS} from '../src/toastState.ts'

test('local appearance parser validates mode and six-digit HEX',()=>{
 assert.deepEqual(parseAppearance(null),DEFAULT_APPEARANCE)
 assert.deepEqual(parseAppearance('{broken'),DEFAULT_APPEARANCE)
 assert.deepEqual(parseAppearance('{"mode":"system","accent":"url(evil)"}'),DEFAULT_APPEARANCE)
 assert.deepEqual(parseAppearance('{"mode":"light","accent":"#abcDEF"}'),{mode:'light',accent:'#ABCDEF'})
 assert.equal(normalizeHex('#FFF'),null)
 assert.equal(normalizeHex('red'),null)
 assert.equal(normalizeHex('#123456;'),null)
 assert.equal(normalizeHex('#123456'),'#123456')
})
test('eight preset colors plus arbitrary custom colors meet contrast targets in both modes',()=>{
 assert.equal(ACCENT_PRESETS.length,8)
 const samples=[...ACCENT_PRESETS.map(x=>x.hex),'#000000','#FFFFFF','#808080','#010101','#FEFEFE','#FF0000','#0000FF','#00FF00','#663399']
 for(let i=0;i<256;i++){samples.push('#'+[i,255-i,(i*37)%256].map(x=>x.toString(16).padStart(2,'0')).join(''))}
 for(const mode of ['dark','light'])for(const accent of samples){
  const t=appearanceTokens({mode,accent})
  assert.equal(t['--accent-fill'],accent.toUpperCase())
  assert.ok(contrastRatio(t['--accent-fill'],t['--accent-on'])>=4.5,`${mode} ${accent} fill`)
  assert.ok(contrastRatio(t['--accent-hover'],t['--accent-on'])>=4.5)
  const panel=mode==='dark'?'#1C1F22':'#FFFFFF'
  const bg=mode==='dark'?'#141618':'#F3F5F7'
  for(const b of [panel,bg,t['--accent-soft'],t['--accent-strong'],mode==='dark'?'#363D41':'#E5E9EE']){
   assert.ok(contrastRatio(t['--accent'],b)>=4.5,`${mode} ${accent} foreground ${b}`)
  }
  for(const b of [panel,t['--accent-soft']])assert.ok(contrastRatio(t['--accent-line'],b)>=3)
 }
 assert.equal(onAccent('#000000'),'#FFFFFF')
 assert.equal(onAccent('#FFFFFF'),'#000000')
})
test('toast duration, stable stacking, dedupe, and independent timer remainder',()=>{
 assert.deepEqual(TOAST_MS,{success:3000,info:4000,warning:5000,error:0})
 const a={id:1,type:'success',message:'Saved'}
 const b={id:2,type:'error',message:'Failed'}
 const list=addToast(addToast([],a),b)
 assert.deepEqual(list,[a,b])
 assert.equal(addToast(list,{...b,id:3}),list)
 assert.equal(addToast(list,{id:3,type:'info',message:'  '}),list)
 assert.equal(remainingTime(3000,100,1100),2000)
 // Hover pause: elapsed while paused does not count, restart clock on resume.
 assert.equal(remainingTime(2000,10000,10400),1600)
 assert.equal(remainingTime(1600,10500,13000),0)
 assert.equal(remainingTime(1600,10500,10400),1600)
})
