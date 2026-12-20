import assert from 'node:assert/strict'
import {build} from '../frontend/node_modules/esbuild/lib/main.js'
const {outputFiles}=await build({entryPoints:[new URL('../frontend/src/MobileDesign.tsx',import.meta.url).pathname],bundle:true,platform:'node',format:'esm',write:false})
const {dragPoint}=await import('data:text/javascript;base64,'+Buffer.from(outputFiles[0].text).toString('base64'))
const min={x:10,y:10},max={x:90,y:90}
assert.deepEqual(dragPoint({x:30,y:70},20,-40,100,200,min,max),{x:50,y:50})
assert.deepEqual(dragPoint({x:45,y:55},4,-4,100,100,min,max),{x:50,y:50})
assert.deepEqual(dragPoint({x:50,y:50},400,-400,100,200,min,max),{x:90,y:10})
assert.deepEqual(dragPoint({x:50,y:50},-400,400,100,200,min,max),{x:10,y:90})
assert.deepEqual(dragPoint({x:50,y:50},10,20,100,200,min,max),{x:60,y:60})
const bmin={x:50-200/10.8,y:50-200/19.2},bmax={x:50+200/10.8,y:50+200/19.2}
const b=dragPoint({x:50,y:50},1000,-1000,100,200,bmin,bmax)
assert.equal(Math.round((b.x-50)*10.8),200)
assert.equal(Math.round((b.y-50)*19.2),-200)
console.log('PASS: 7 mobile coordinate/snap/clamp assertions')
