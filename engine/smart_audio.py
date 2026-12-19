"""Local FFmpeg mixing on the final composed timeline, with no extra AI dependency."""
from __future__ import annotations
import math

SAMPLE_RATE=48000
DENOISE_DELAY_SAMPLES=1200  # afftdn's 25 ms window delay at 48 kHz
DUCK_THRESHOLD=.025
DUCK_RATIO=5
DUCK_ATTACK_MS=35
DUCK_RELEASE_MS=350
LIMIT=.89  # ~ -1 dBFS sample peak ceiling before AAC encoding

def state(settings:dict,total:float,has_music:bool)->dict:
    if not math.isfinite(total) or total<=0:
        raise ValueError("Durasi timeline audio tidak valid.")
    volume=max(0.,min(.30,float(settings.get("music_volume",10))/100))
    mixed=bool(has_music and volume>0.)
    return {"engine":"smart-audio-v1","music_active":mixed,
            "music_volume":volume if mixed else 0.,
            "ducking":mixed,"duck_threshold":DUCK_THRESHOLD,"duck_ratio":DUCK_RATIO,
            "duck_attack_ms":DUCK_ATTACK_MS,"duck_release_ms":DUCK_RELEASE_MS,
            "music_fade_in_seconds":min(.35,total*.2) if mixed else 0.,
            "music_fade_out_seconds":min(.80,total*.25) if mixed else 0.,
            "voice_fade_seconds":min(.012,total*.05),
            "noise_reduction":bool(settings.get("noise_reduction",False)),
            "limiter_peak":LIMIT,"timeline_duration":total}

def filter_graph(voice:str,music_index:int|None,settings:dict,total:float)->tuple[list[str],str,dict]:
    info=state(settings,total,music_index is not None)
    samples=max(1,round(SAMPLE_RATE*total))
    # Align voice to output timeline, fill only missing tail if needed, no
    # amplitude normalization here: legacy preprocessing already handled it.
    audio=["aresample=48000:async=1:first_pts=0","aformat=sample_fmts=fltp:channel_layouts=stereo",
           f"apad=whole_len={samples}",f"atrim=end_sample={samples}","asetpts=N/SR/TB"]
    if info["noise_reduction"]:
        # Pad the tail before FFT; discard its measured 25 ms algorithm delay.
        # Thus the last spoken syllables and A/V alignment remain intact.
        audio += [f"apad=pad_len={DENOISE_DELAY_SAMPLES}",
                  "afftdn=nr=6:nf=-45:tn=1",
                  f"atrim=start_sample={DENOISE_DELAY_SAMPLES}:end_sample={samples+DENOISE_DELAY_SAMPLES}",
                  "asetpts=N/SR/TB"]
    fade=max(1,round(info["voice_fade_seconds"]*SAMPLE_RATE))
    fade=min(fade,max(1,samples//2))
    audio += [f"afade=t=in:ss=0:ns={fade}",f"afade=t=out:ss={max(0,samples-fade)}:ns={fade}"]
    graph=[voice+",".join(audio)+"[voice]"]
    mix="[voice]"
    if info["music_active"]:
        a=info["music_fade_in_seconds"]; b=info["music_fade_out_seconds"]
        graph += [
            "[voice]asplit=2[narration][sidechain]",
            f"[{music_index}:a:0]aresample=48000:async=1:first_pts=0,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"atrim=end_sample={samples},asetpts=N/SR/TB,volume={info['music_volume']:.6f},"
            f"afade=t=in:st=0:d={a:.6f},afade=t=out:st={max(0.,total-b):.6f}:d={b:.6f}[music]",
            f"[music][sidechain]sidechaincompress=threshold={DUCK_THRESHOLD}:ratio={DUCK_RATIO}:"
            f"attack={DUCK_ATTACK_MS}:release={DUCK_RELEASE_MS}:knee=2:makeup=1:link=maximum:detection=rms:mix=0.85[ducked]",
            "[narration][ducked]amix=inputs=2:duration=first:normalize=0:dropout_transition=0[mixed]",
        ]
        mix="[mixed]"
    # No automatic makeup gain. Compensate limiter lookahead and preserve
    # the final duration. This is a sample peak limiter, not true-peak AAC.
    graph.append(f"{mix}alimiter=limit={LIMIT}:attack=5:release=60:level=0:latency=1,"
                 f"apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB[a]")
    return graph,"[a]",info
