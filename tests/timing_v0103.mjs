import test from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {activeWordIndex,cueWords,wordsFromSource} from '../frontend/src/wordTiming.ts'

const cue=(text,start,end,words=[])=>({text,start,end,words})
const w=(text,start,end,estimated=false)=>({text,start,end,...(estimated?{estimated:true}:{probability:.9})})
const original=[
  cue('aku kramas pagi',0,2,[w('aku',.1,.4),w('kramas',.7,1.3),w('pagi',1.5,1.9)]),
  cue('dan malam',2,3,[w('dan',2,2.2),w('malam',2.25,2.9)])
]
const cases=[
  {source:original,edited:cue('aku keramas pagi',0,2)},
  {source:original,edited:cue('aku biasanya kramas pagi',0,2)},
  {source:original,edited:cue('aku kramas pagi dan malam',0,3)},
  {source:original,edited:cue('kramas pagi',.7,2)},
  {source:[cue('a b',0,1,[w('a',0,.5),w('b',.5,1)])],edited:cue('a sisipan b',0,1)},
  {source:[],edited:cue('ini kelembapan',0,1.3)},
  {source:[cue('aku aku suka',0,2,[w('aku',.1,.3),w('aku',.5,.8),w('suka',1,1.9)])],edited:cue('aku suka',0,2)},
  {source:[cue('a panjang b',0,2,[w('a',0,.5),w('panjang',.5,1,true),w('b',1.5,2)])],edited:cue('a panjang b',0,2)},
]
const code=`
import sys,json
from engine.transcription_intelligence import preserve_words
from engine.word_timing import cue_words,intervals
result=[]
for item in json.load(sys.stdin):
 c=item['edited']
 c['words']=preserve_words(c['start'],c['end'],c['text'],item['source'])
 result.append({'anchors':c['words'],'words':cue_words(c),'intervals':intervals(c)})
print(json.dumps(result))
`
test('browser draft word anchors and active highlight match engine timing',()=>{
  const server=JSON.parse(execFileSync(process.env.PYTHON??'python',['-c',code],{input:JSON.stringify(cases),encoding:'utf8'}))
  cases.forEach(({source,edited},i)=>{
    const anchors=wordsFromSource(edited,source)
    assert.deepEqual(anchors,server[i].anchors)
    const c={...edited,words:anchors}
    assert.deepEqual(cueWords(c),server[i].words)
    for(let n=0;n<=Math.ceil(c.end*1000);n+=7){
      const t=n/1000
      const active=server[i].intervals.find(([a,b])=>a<=t&&t<b)?.[2]??-1
      assert.equal(activeWordIndex(c,t),active,`case ${i} time ${t}`)
    }
  })
})
test('corrected words keep real gaps and zero-room insertion does not steal time',()=>{
  const c={...cases[4].edited,words:wordsFromSource(cases[4].edited,cases[4].source)}
  assert.equal(c.words[1].start,c.words[1].end)
  assert.equal(c.words[1].estimated,true)
  assert.equal(activeWordIndex(c,.49),0)
  assert.equal(activeWordIndex(c,.5),2)
})
