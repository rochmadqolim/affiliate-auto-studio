"""Smart startup: local + explicitly selected private listeners; one editing worker."""
import argparse
import os
import sys
import threading
import time
import urllib.request
import webbrowser
from contextlib import contextmanager
import uvicorn
from backend import secure_network as net
from backend.secure_auth import AuthStore, configure_store
from engine import resources

ROOT = net.ROOT

@contextmanager
def studio_lock():
    path = ROOT / "secure_access" / "run.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0)
        if not f.read(1):
            f.write(b"0"); f.flush()
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError: raise RuntimeError("Studio sedang berjalan. Hentikan dengan Ctrl+C.")
        else:
            import fcntl
            try: fcntl.flock(f.fileno(), fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError: raise RuntimeError("Studio sedang berjalan. Hentikan dengan Ctrl+C.")
        try: yield
        finally:
            if os.name=="nt":
                f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else: fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def show_startup(access, pin, adapter):
    print("\n" + "=" * 52)
    print(" AFFILIATE AUTO STUDIO v0.5.6")
    print(" Lightweight Studio & Resource Optimization")
    print("=" * 52)
    print("[OK] Application startup complete | Authentication ON")
    r=resources.report()
    print(f"Resource    : {r['name'].upper()} | Whisper {r['whisper_threads']} / FFmpeg {r['ffmpeg_threads']} threads")
    print(f"Access mode : {access.mode.upper()}   | Port: {access.port}")
    print(f"Local       : http://127.0.0.1:{access.port}")
    if access.tail: print(f"Tailscale   : http://{access.tail}:{access.port}")
    if access.lan:
        print(f"LAN         : http://{access.lan}:{access.port}")
        print(f"Adapter     : {adapter}")
    print("-" * 52)
    print(f"SESSION PASSCODE: {pin}")
    print("Valid until server restarts. Previous sessions revoked.")
    print("=" * 52)
    print("Tekan Ctrl+C untuk menghentikan server.", flush=True)

class ReadyServer(uvicorn.Server):
    def __init__(self, config, access, pin, adapter):
        super().__init__(config)
        self.access, self.pin, self.adapter = access, pin, adapter
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            show_startup(self.access, self.pin, self.adapter)
        self.pin = None

def open_when_ready(port, server):
    url=f"http://127.0.0.1:{port}"
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(100):
        if server.should_exit: return
        try:
            with opener.open(url,timeout=.5) as response:
                if response.status==200 and server.started:
                    webbrowser.open(url);return
        except Exception: pass
        time.sleep(.3)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=(*net.MODES,"network"),help="Override access mode; network = explicit LAN legacy alias")
    parser.add_argument("--port",type=int)
    parser.add_argument("--lan-ip",help="Manual laptop IPv4 override for explicitly enabled LAN")
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--reset-pin",action="store_true",help="Deprecated: PIN rotates automatically on normal startup")
    parser.add_argument("--profile",choices=resources.PROFILES,help="Resource profile (default auto)")
    parser.add_argument("--encoder",choices=resources.ENCODERS,help="auto: QSV proxy if available; cpu: CPU only; qsv: opt-in QSV final with fallback")
    args=parser.parse_args()
    if args.profile:os.environ["AAS_RESOURCE_PROFILE"]=args.profile
    if args.encoder:os.environ["AAS_ENCODER"]=args.encoder
    if os.getenv("AAS_RESOURCE_PROFILE","auto") not in resources.PROFILES or os.getenv("AAS_ENCODER","auto") not in resources.ENCODERS:raise ValueError("Konfigurasi resource tidak valid.")
    if args.reset_pin:
        print("PIN kini otomatis berubah. Jalankan start.bat tanpa --reset-pin.")
        return
    # Never emit the passcode to a redirected file, CI log or API.
    if not sys.stdout.isatty():
        raise RuntimeError("Jalankan start.bat di terminal lokal (tanpa redirect output).")
    port,mode,lan=net.read_config()
    mode=args.mode or mode; mode="lan" if mode=="network" else mode
    port=args.port if args.port is not None else port
    if not 1024<=port<=65535: raise ValueError("Port must be 1024-65535.")
    lan=args.lan_ip or lan
    if not (ROOT/"frontend/dist/index.html").is_file(): raise RuntimeError("Frontend belum dibangun.")
    with studio_lock():
        candidate = None
        if mode in ("lan", "all"):
            candidate = net.select_lan_ip(lan, interactive=sys.stdin.isatty())
            lan = candidate.ip
            print("[WARNING] LAN memakai HTTP tanpa enkripsi. Gunakan hanya pada jaringan pribadi tepercaya.")
        access=net.choose_access(port,mode,lan)
        if mode in ("private","all") and not access.tail:
            print("[INFO] Tailscale tidak aktif; tidak membuka LAN sebagai fallback.")
        while True:
            try: sockets=net.bind_sockets(access);break
            except OSError as exc:
                print(f"Port/alamat tidak dapat dibuka: {exc}")
                print("Pastikan IP masih aktif. Port tidak akan diubah diam-diam.")
                if not sys.stdin.isatty():raise
                choice=input("Masukkan port alternatif, L untuk local-only, atau Enter untuk batal: ").strip()
                if not choice:raise RuntimeError("Startup dibatalkan.")
                if choice.lower()=="l": access=net.Access(access.port,"local")
                elif choice.isascii() and choice.isdigit() and len(choice)<=5 and 1024<=int(choice)<=65535:
                    access=net.Access(int(choice),access.mode,access.tail,access.lan)
                else: print("Pilihan tidak valid.")
        try:
            auth=AuthStore(ROOT/"secure_access"/"auth.sqlite3")
            pin=auth.rotate_pin()
            net.configure(access);configure_store(auth)
            os.environ.setdefault("HF_HUB_OFFLINE","1")
            os.environ.setdefault("TRANSFORMERS_OFFLINE","1")
            server=ReadyServer(
                uvicorn.Config("backend.main:app",host="127.0.0.1",port=access.port,workers=1,proxy_headers=False),
                access, pin, candidate.name if candidate and access.lan else None)
            del pin
            if not args.no_browser:
                threading.Thread(target=open_when_ready,args=(access.port,server),daemon=True).start()
            server.run(sockets=sockets)
        finally:
            configure_store(None);net.configure(net.Access())
            for sock in sockets:sock.close()

if __name__=="__main__":
    try:main()
    except KeyboardInterrupt:pass
    except Exception as exc:
        print("STARTUP GAGAL:",exc,file=sys.stderr);sys.exit(1)
