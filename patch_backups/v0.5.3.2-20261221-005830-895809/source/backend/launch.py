"""Interactive Windows launcher: choose local or trusted private-LAN Studio."""
import argparse
import os
from pathlib import Path
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
import uvicorn
from backend.network import PORT, configure_mode, detect_lan_ips

ROOT=Path(__file__).resolve().parents[1]
URL=f"http://127.0.0.1:{PORT}"


def choose_mode():
    print("\nAffiliate Auto Studio v0.5.3.1")
    print("  [1] Local Studio    - hanya laptop")
    print("  [2] Network Studio  - laptop, iPhone, iPad pada Wi-Fi tepercaya (default)")
    if not sys.stdin.isatty():
        print("Input non-interaktif: menggunakan Local Studio.")
        return "local"
    while True:
        try:selection=input("Pilih mode [2]: ").strip()
        except EOFError:return "local"
        if selection=="1":return "local"
        if selection in ("","2"):return "network"
        print("Masukkan 1 atau 2.")


def ready():
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(100):
        try:
            with opener.open(URL+"/api/health",timeout=.4) as response:
                if response.status==200:
                    webbrowser.open(URL)
                    return
        except Exception:
            time.sleep(.3)
    print("Server belum merespon. Periksa log atau buka browser manual.")


def run(mode,open_browser=True):
    if not (ROOT/"frontend/dist/index.html").is_file():
        raise SystemExit("Frontend belum dibangun. Jalankan setup.bat.")
    ips=detect_lan_ips() if mode=="network" else []
    if mode=="network" and not ips:
        print("IP LAN pribadi tidak ditemukan. Sambungkan Wi-Fi lalu ulangi. Menjalankan Local Studio.")
        mode="local"
    bind="0.0.0.0" if mode=="network" else "127.0.0.1"
    configure_mode(mode,ips)
    # A bind probe can falsely fail on TIME_WAIT immediately after shutdown.
    # Check for an active listener; uvicorn performs the actual bind.
    with socket.socket() as sock:
        sock.settimeout(.5)
        if sock.connect_ex(("127.0.0.1",PORT))==0:
            raise SystemExit(f"Port {PORT} sudah digunakan. Hentikan server sebelumnya dahulu.")
    os.environ.setdefault("HF_HUB_OFFLINE","1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE","1")
    print("\n" + ("Network Studio" if mode=="network" else "Local Studio"))
    print(f"Local   : http://localhost:{PORT}")
    for ip in ips:print(f"Network : http://{ip}:{PORT}")
    if ips:
        print("Pilih IP Wi-Fi laptop dan gunakan Wi-Fi yang sama pada iPhone/iPad.")
        print("Gunakan jaringan tepercaya. Perangkat di jaringan lokal dapat mengakses Studio.")
        print("Tidak ada port forwarding atau perubahan firewall otomatis.")
        print("Jika IP berubah, restart Studio. Jika gagal terhubung, cek firewall/isolasi Wi-Fi.")
    print("Tekan Ctrl+C untuk menghentikan server.\n",flush=True)
    if open_browser:threading.Thread(target=ready,daemon=True).start()
    # Direct LAN requests, never trust proxy-supplied client IP headers.
    uvicorn.run("backend.main:app",host=bind,port=PORT,workers=1,proxy_headers=False)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=("local","network"))
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    run(args.mode or choose_mode(),not args.no_browser)

if __name__=="__main__":
    try:main()
    except KeyboardInterrupt:pass
