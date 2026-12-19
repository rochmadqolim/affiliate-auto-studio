/** Mirror engine.creative.word_intervals for the subtitle-review preview. */
type TimedCue = { start: number; end: number; text: string; words?: {start:number; end:number; text:string}[] }

export function activeWordIndex(cue: TimedCue, time: number): number {
  const tokens = cue.text.trim().split(/\s+/).filter(Boolean)
  const {start, end} = cue
  if (!tokens.length || end <= start || time < start || time >= end) return -1
  const words = cue.words ?? []
  const aligned = words.length === tokens.length && words.every(w =>
    Number.isFinite(w.start) && Number.isFinite(w.end) && w.end > w.start
  )
  if (!aligned) return Math.min(tokens.length - 1, Math.floor((time - start) / ((end - start) / tokens.length)))
  let cursor = start
  for (let i=0; i<words.length; i++) {
    const a = Math.max(cursor,start,Math.min(end,words[i].start))
    let b = Math.max(a,Math.min(end,words[i].end))
    if (i+1<words.length) b=Math.min(b,Math.max(a,words[i+1].start))
    if (time >= a && time < b) return i
    cursor=b
  }
  return -1
}
