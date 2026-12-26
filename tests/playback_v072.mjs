import {test} from 'node:test'
import assert from 'node:assert/strict'
import {durationAllowed,canSwitchProxy,checkDuration} from '../frontend/src/mediaPlayback.ts'
test('60 second boundary and unknown metadata fallback',()=>{
  assert.equal(durationAllowed(60),true)
  assert.equal(durationAllowed(60.0001),false)
  assert.equal(durationAllowed(null),true)
})
test('only switch master to proxy when visible, paused, ready and safe',()=>{
  const state={current:'prepared.mp4',preferred:'preview-480.mp4',failed:false,visible:true,paused:true,seeking:false,ready:true,blocked:false}
  assert.equal(canSwitchProxy(state),true)
  for(const value of [{paused:false},{seeking:true},{visible:false},{ready:false},{blocked:true},{failed:true},{current:'preview-480.mp4'},{preferred:'prepared.mp4'}]){
    assert.equal(canSwitchProxy({...state,...value}),false)
  }
})
test('cancelled metadata check never creates a media element',async()=>{
  const signal=new AbortController();signal.abort()
  assert.equal(await checkDuration(new Blob(),signal.signal),null)
})
