"""Stream progress, reap the child deterministically, and release native RAM."""
from __future__ import annotations
import json, os, subprocess, sys, tempfile
from pathlib import Path
from .resources import process_options

ROOT=Path(__file__).resolve().parents[1]
def run_worker(request, progress=None, command=None):
    result=None; error=None
    env={**os.environ,"PYTHONUTF8":"1","HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1"}
    with tempfile.TemporaryFile(mode="w+b") as err:
        proc=subprocess.Popen(command or [sys.executable,"-m","engine.isolated_worker"],
                              cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=err,text=True,encoding="utf-8",errors="replace",**process_options())
        try:
            proc.stdin.write(json.dumps(request,ensure_ascii=True)+"\n");proc.stdin.close()
            for line in proc.stdout:
                if not line.startswith("AAS:"):continue
                event=json.loads(line[4:])
                if event["kind"]=="progress" and progress:
                    progress(float(event["value"]),str(event["message"]))
                elif event["kind"]=="result":result=event["value"]
                elif event["kind"]=="error":error=event["message"]
            rc=proc.wait()
            if rc or result is None:
                err.seek(0,2);err.seek(max(0,err.tell()-1200))
                detail=err.read().decode("utf-8",errors="replace")
                raise RuntimeError("Worker AI gagal: "+str(error or detail or f"exit={rc}"))
            return result
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
            if proc.stdin and not proc.stdin.closed:proc.stdin.close()
            if proc.stdout:proc.stdout.close()
