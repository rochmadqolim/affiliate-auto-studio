"""Small JSON-lines protocol. Heavy model imports run in a short-lived child."""
import json
import sys
from pathlib import Path

def emit(kind, **data):
    print("AAS:"+json.dumps({"kind":kind,**data},ensure_ascii=True),flush=True)

def main():
    request=json.loads(sys.stdin.readline())
    if request["task"]=="transcribe":
        from .subtitles import _transcribe_local
        result=_transcribe_local(Path(request["video"]),Path(request["model"]),
                                 lambda p,m:emit("progress",value=p,message=m),
                                 hotwords=request.get("hotwords",""),start=request.get("start"),end=request.get("end"),recover=request.get("recover",True))
    elif request["task"]=="vad":
        from .smart_cut import _detect_speech_local
        result=_detect_speech_local(Path(request["video"]),float(request["duration"]))
    else:raise ValueError("Unsupported worker task.")
    emit("result",value=result)
if __name__=="__main__":
    try:main()
    except Exception as exc:
        emit("error",message=str(exc)[:1500])
        sys.exit(1)
