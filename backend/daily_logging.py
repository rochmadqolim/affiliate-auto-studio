"""Local calendar-day log; only YYYY-MM-DD.log files are eligible for retention."""
import logging
import os
import re
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

class DailyHandler(logging.Handler):
    def __init__(self, directory, clock=date.today, retention_days=7):
        super().__init__()
        self.directory=Path(directory)
        self.directory.mkdir(parents=True,exist_ok=True)
        self.clock=clock
        self.retention_days=retention_days
        self.day=None
        self.stream=None
        self.rotate()
    def rotate(self):
        with self.lock:
            day=self.clock()
            if day==self.day:return
            if self.stream:self.stream.close()
            self.stream=None
            cutoff=day-timedelta(days=self.retention_days or 365000)
            for p in self.directory.glob("????-??-??.log"):
                if p.is_symlink() or not p.is_file() or not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.log",p.name):continue
                try:
                    if self.retention_days is not None and date.fromisoformat(p.stem)<=cutoff:p.unlink()
                except (ValueError,OSError):pass
            self.stream=(self.directory/f"{day.isoformat()}.log").open("a",encoding="utf-8")
            self.day=day
    def emit(self,record):
        try:
            self.rotate()
            self.stream.write(self.format(record)+"\n")
            self.stream.flush()
        except Exception:self.handleError(record)
    def close(self):
        with self.lock:
            if self.stream:self.stream.close();self.stream=None
            self.day=None
        super().close()

LOG=logging.getLogger("aas")
LOG.setLevel(logging.INFO)
LOG.propagate=False
def configure(directory, retention_days=7):
    for h in list(LOG.handlers):
        LOG.removeHandler(h);h.close()
    h=DailyHandler(directory,retention_days=retention_days)
    h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s",datefmt="%Y-%m-%d %H:%M:%S"))
    LOG.addHandler(h)
    return h

def rss_mib():
    try:
        if os.name=="nt":
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(n,ctypes.c_size_t) for n in ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
            c=Counters();c.cb=ctypes.sizeof(c)
            kernel=ctypes.windll.kernel32;kernel.GetCurrentProcess.restype=wintypes.HANDLE
            api=ctypes.windll.psapi.GetProcessMemoryInfo
            api.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
            if api(kernel.GetCurrentProcess(),ctypes.byref(c),c.cb):return round(c.WorkingSetSize/1048576,1)
        else:
            for line in Path("/proc/self/status").read_text().splitlines():
                if line.startswith("VmRSS:"):return round(int(line.split()[1])/1024,1)
    except Exception:pass
    return None

@contextmanager
def measured(stage,pid="-",job=None):
    job=job or uuid.uuid4().hex
    start=time.perf_counter();cpu=time.process_time()
    LOG.info("stage=%s project=%s job=%s event=start",stage,pid,job)
    try:
        yield
    except Exception:
        LOG.exception("stage=%s project=%s job=%s event=error",stage,pid,job)
        raise
    finally:
        LOG.info("stage=%s project=%s job=%s elapsed_ms=%.1f backend_cpu_ms=%.1f backend_rss_mib=%s",stage,pid,job,(time.perf_counter()-start)*1000,(time.process_time()-cpu)*1000,rss_mib())
