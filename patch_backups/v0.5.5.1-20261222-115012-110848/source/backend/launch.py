"""Smart startup: local + explicitly selected private listeners; one editing worker."""
import argparse
import getpass
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from contextlib import contextmanager
import uvicorn
from backend import secure_network as net
from backend.secure_auth import AuthStore, configure_store, valid_pin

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

def enter_pin(auth):
    print("Buat passcode 6 digit. Passcode tidak ditampilkan atau disimpan sebagai teks.")
    if not sys.stdin.isatty(): raise RuntimeError("Jalankan start.bat secara interaktif untuk membuat passcode.")
    while True:
        pin = getpass.getpass("Passcode: ")
        if not valid_pin(pin): print("Pilih 6 digit yang tidak mudah ditebak.");continue
        if getpass.getpass("Ulangi passcode: ") != pin: print("Passcode tidak sama.");continue
        auth.set_pin(pin)
        print("[OK] Passcode disimpan; seluruh sesi sebelumnya dicabut.")
        return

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
    parser.add_argument("--lan-ip",help="Laptop IPv4 for explicitly enabled LAN")
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--reset-pin",action="store_true")
    args=parser.parse_args()
    port,mode,lan=net.read_config()
    mode=args.mode or mode; mode="lan" if mode=="network" else mode
    port=args.port if args.port is not None else port
    if not 1024<=port<=65535: raise ValueError("Port must be 1024-65535.")
    lan=args.lan_ip or lan
    if not (ROOT/"frontend/dist/index.html").is_file(): raise RuntimeError("Frontend belum dibangun.")
    with studio_lock():
        auth=AuthStore(ROOT/"secure_access"/"auth.sqlite3")
        if args.reset_pin or not auth.ready(): enter_pin(auth)
        if args.reset_pin: return
        access=net.choose_access(port,mode,lan)
        if mode in ("private","all") and not access.tail:
            print("[INFO] Tailscale tidak aktif; tidak membuka LAN sebagai fallback.")
        if mode in ("lan","all"):
            if not lan or not net.in_ranges(lan,net.PRIVATE):
                raise ValueError("LAN memerlukan AAS_LAN_IP atau --lan-ip alamat IPv4 laptop.")
            print("[WARNING] LAN memakai HTTP tanpa enkripsi. Gunakan hanya pada jaringan pribadi tepercaya.")
        while True:
            try: sockets=net.bind_sockets(access);break
            except OSError as exc:
                print(f"Port/alamat tidak dapat dibuka: {exc}")
                print("Pastikan IP masih aktif. Port tidak akan diubah diam-diam.")
                if not sys.stdin.isatty():raise
                choice=input("Masukkan port alternatif, L untuk local-only, atau Enter untuk batal: ").strip()
                if not choice:raise RuntimeError("Startup dibatalkan.")
                if choice.lower()=="l": access=net.Access(access.port,"local")
                elif choice.isdigit() and 1024<=int(choice)<=65535:
                    access=net.Access(int(choice),access.mode,access.tail,access.lan)
                else: print("Pilihan tidak valid.")
        net.configure(access);configure_store(auth)
        os.environ.setdefault("HF_HUB_OFFLINE","1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE","1")
        print("\nAffiliate Auto Studio v0.5.5 — Secure Access")
        print(f"[OK] Port {access.port} | Authentication ON | Mode {access.mode}")
        print(f"Local     : http://127.0.0.1:{access.port}")
        if access.tail:print(f"Tailscale : http://{access.tail}:{access.port}")
        if access.lan:print(f"LAN       : http://{access.lan}:{access.port}")
        print("Tekan Ctrl+C untuk menghentikan server.",flush=True)
        server=uvicorn.Server(uvicorn.Config("backend.main:app",host="127.0.0.1",port=access.port,workers=1,proxy_headers=False))
        if not args.no_browser:threading.Thread(target=open_when_ready,args=(access.port,server),daemon=True).start()
        try:server.run(sockets=sockets)
        finally:
            for sock in sockets:sock.close()

if __name__=="__main__":
    try:main()
    except KeyboardInterrupt:pass
    except Exception as exc:
        print("STARTUP GAGAL:",exc,file=sys.stderr);sys.exit(1)
