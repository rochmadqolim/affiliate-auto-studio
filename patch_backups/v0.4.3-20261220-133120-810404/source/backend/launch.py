"""Windows-friendly entry point: one local server, browser opens after readiness."""
import os
from pathlib import Path
import socket
import threading
import time
import urllib.request
import webbrowser
import uvicorn

HOST,PORT="127.0.0.1",8765
URL=f"http://{HOST}:{PORT}"
ROOT=Path(__file__).resolve().parents[1]

def ready():
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(100):
        try:
            with opener.open(URL+"/api/health",timeout=.4) as r:
                if r.status==200:
                    webbrowser.open(URL)
                    return
        except Exception:
            time.sleep(.3)
    print("Server belum merespon. Periksa log atau buka browser manual.")

if __name__=="__main__":
    if not (ROOT/"frontend/dist/index.html").is_file():
        raise SystemExit("Frontend belum dibangun. Jalankan setup.bat.")
    with socket.socket() as sock:
        try:
            sock.bind((HOST,PORT))
        except OSError:
            raise SystemExit(f"Port {PORT} sudah digunakan. Buka {URL} jika Studio sudah berjalan, atau hentikan proses sebelumnya.")
    os.environ.setdefault("HF_HUB_OFFLINE","1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE","1")
    print(f"Affiliate Auto Studio - {URL}\nTekan Ctrl+C untuk menghentikan server.")
    threading.Thread(target=ready,daemon=True).start()
    uvicorn.run("backend.main:app",host=HOST,port=PORT,workers=1)
