"""Resource policies for low-memory Windows PCs; no additional packages."""
from __future__ import annotations
from dataclasses import dataclass, asdict
import ctypes
import os
import subprocess
from pathlib import Path

MIB = 1024**2
GIB = 1024**3
PROFILES = ("auto", "eco", "balanced", "performance")
ENCODERS = ("auto", "cpu", "qsv")
# Conservative starting points, not measured minimum hardware guarantees.
MIN_AVAILABLE_MIB = {"prepare":512,"render":768,"preview":768,"thumbnail":512,
                     "tiny":600,"base":750,"small-id":1250,"small":1450,
                     "medium":2600,"large-v3-turbo":3500,"large-v3":5200}

def memory_bytes():
    """Return (total, physically available); never use installed RAM as free RAM."""
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length",ctypes.c_uint32),("load",ctypes.c_uint32)] + [
                (x,ctypes.c_uint64) for x in ("total_phys","avail_phys","total_page","avail_page",
                                             "total_virtual","avail_virtual","avail_extended")]
        m=MemoryStatus(); m.length=ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return int(m.total_phys), int(m.avail_phys)
    elif Path("/proc/meminfo").is_file():
        try:
            rows={}
            for line in Path("/proc/meminfo").read_text().splitlines():
                k,_,value=line.partition(":")
                if k in ("MemTotal","MemAvailable"):rows[k]=int(value.split()[0])*1024
            total,avail=rows["MemTotal"],rows["MemAvailable"]
            # Respect an actual Linux container memory limit when present.
            limit=Path("/sys/fs/cgroup/memory.max")
            current=Path("/sys/fs/cgroup/memory.current")
            if limit.is_file() and current.is_file() and limit.read_text().strip()!="max":
                cap=int(limit.read_text()); used=int(current.read_text())
                total=min(total,cap);avail=min(avail,max(0,cap-used))
            return total,avail
        except (OSError,ValueError,KeyError):pass
    return None,None

@dataclass(frozen=True)
class Profile:
    name:str
    whisper_threads:int
    ffmpeg_threads:int
    preview_width:int
    low_priority:bool

def choose_profile(total, available, logical, requested="auto"):
    if requested not in PROFILES:raise ValueError("Profil resource tidak valid.")
    if requested=="auto":
        requested=("eco" if total is None or total<5*GIB else
                   "balanced" if total<10*GIB else "performance")
    # Never increase work based only on installed RAM if the system is busy.
    if available is not None and available<2*GIB:requested="eco"
    elif available is not None and available<4*GIB and requested=="performance":requested="balanced"
    cfg={"eco":(2,2,480,True),"balanced":(4,3,540,True),"performance":(6,4,0,False)}
    w,f,h,low=cfg[requested];logical=max(1,logical or 1)
    # Near the existing memory guard, reduce concurrent native workspaces.
    # Keep model, precision, beam/word timestamps and final resolution unchanged.
    if available is not None and available<1.5*GIB:
        w=min(w,1);f=min(f,1)
    return Profile(requested,min(w,logical),min(f,logical),h,low)

def profile():
    total,available=memory_bytes()
    return choose_profile(total,available,os.cpu_count(),os.getenv("AAS_RESOURCE_PROFILE","auto"))

def ffmpeg_threads():
    cap=profile().ffmpeg_threads
    override=os.getenv("AAS_FFMPEG_THREADS")
    if override:
        try:cap=min(cap,max(1,int(override)))
        except ValueError:pass
    return str(cap)

def memory_message(stage, available):
    required=MIN_AVAILABLE_MIB.get(stage,MIN_AVAILABLE_MIB["small-id"])
    return (f"RAM tersedia {available//MIB} MB; {stage} memerlukan ruang kerja awal sekitar {required} MB. "
            "Tutup aplikasi yang tidak diperlukan, lalu coba lagi. Project tetap disimpan.")

class InsufficientMemory(RuntimeError):
    def __init__(self, stage, available):
        self.stage=stage
        self.available=available
        super().__init__(memory_message(stage,available))

def guard(stage):
    _,available=memory_bytes()
    required=MIN_AVAILABLE_MIB.get(stage,MIN_AVAILABLE_MIB["small-id"])
    if available is not None and available<required*MIB:
        raise InsufficientMemory(stage,available)
    return available

def process_options():
    # Windows priority applies only to our new subprocess, never other apps.
    if os.name=="nt" and profile().low_priority:
        return {"creationflags":subprocess.BELOW_NORMAL_PRIORITY_CLASS}
    return {}

def report():
    total,available=memory_bytes()
    p=profile()
    return {**asdict(p),"requested":os.getenv("AAS_RESOURCE_PROFILE","auto"),
            "ram_total_mb":total//MIB if total is not None else None,
            "ram_available_mb":available//MIB if available is not None else None,
            "logical_cpus":os.cpu_count(),
            "encoder_preference":os.getenv("AAS_ENCODER","auto")}
