"""Per-startup passcode, hashed sessions and an outer request gate."""
from __future__ import annotations
import hashlib
import hmac
import os
import html
import secrets
import sqlite3
import threading
import time
import re
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import parse_qs
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from . import secure_network as net

ROOT = net.ROOT
COOKIE = "aas_session_v055"
DAY = 86400
ROUNDS = 600_000
MAX_TRIES = 5
GLOBAL_TRIES = 15
WINDOW = 900
PIN_RE = re.compile(r"[0-9]{6}\Z")
AUTH = None

def valid_pin(pin):
    return bool(PIN_RE.fullmatch(pin)) and len(set(pin)) > 1 and pin not in ("123456","654321","012345","987654","123123","112233","121212","000123")

def hash_pin(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, ROUNDS)
def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

class AuthStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.parent.name == "secure_access":
            ignore = self.path.parent / ".gitignore"
            if not ignore.exists(): ignore.write_text("*\n!.gitignore\n", encoding="utf-8")
        self.lock = threading.RLock()
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS secret (id INTEGER PRIMARY KEY CHECK(id=1), salt BLOB NOT NULL, digest BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, expires INTEGER NOT NULL, seen INTEGER NOT NULL, idle INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS failures (client TEXT NOT NULL, at INTEGER NOT NULL);
            """)
        if os.name != "nt": self.path.chmod(0o600)
    @contextmanager
    def db(self):
        # sqlite3.Connection.__exit__ commits/rolls back, but never closes.
        # Close deterministically even if a caller keeps a reference to db,
        # including worker threads and Windows temporary-file cleanup.
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            yield db
    def ready(self):
        with self.lock, self.db() as db:
            return db.execute("SELECT 1 FROM secret WHERE id=1").fetchone() is not None
    def set_pin(self, pin):
        if not valid_pin(pin): raise ValueError("Pilih 6 digit, jangan PIN mudah ditebak.")
        salt = secrets.token_bytes(32)
        with self.lock, self.db() as db:
            db.execute("INSERT OR REPLACE INTO secret VALUES (1,?,?)", (salt, hash_pin(pin, salt)))
            db.execute("DELETE FROM sessions")
            db.execute("DELETE FROM failures")
    def rotate_pin(self):
        """Create a different random PIN and revoke every session atomically.

        Failures stay intact across restarts: rotating the PIN is not a way
        to reset the existing rate limit. Only the salted digest is persisted.
        """
        with self.lock, self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT salt,digest FROM secret WHERE id=1").fetchone()
            while True:
                pin = f"{secrets.randbelow(1_000_000):06d}"
                if not valid_pin(pin):
                    continue
                if previous and hmac.compare_digest(hash_pin(pin, previous[0]), previous[1]):
                    continue
                break
            salt = secrets.token_bytes(32)
            db.execute("INSERT OR REPLACE INTO secret VALUES (1,?,?)", (salt, hash_pin(pin, salt)))
            db.execute("DELETE FROM sessions")
            return pin
    def login(self, pin, client, remember):
        # Serialize attempts so bursts cannot bypass limits; persist across restarts.
        now = int(time.time())
        with self.lock, self.db() as db:
            db.execute("DELETE FROM failures WHERE at<=?", (now-WINDOW,))
            db.execute("DELETE FROM sessions WHERE expires<=? OR seen+idle<=?", (now,now))
            count = db.execute("SELECT count(*) FROM failures WHERE client=?", (client,)).fetchone()[0]
            total = db.execute("SELECT count(*) FROM failures").fetchone()[0]
            if count >= MAX_TRIES or total >= GLOBAL_TRIES: return "limited", None
            row = db.execute("SELECT salt,digest FROM secret WHERE id=1").fetchone()
            if not row: return "setup", None
            if not PIN_RE.fullmatch(pin) or not hmac.compare_digest(hash_pin(pin, row[0]), row[1]):
                db.execute("INSERT INTO failures VALUES (?,?)", (client, now))
                return "wrong", None
            db.execute("DELETE FROM failures WHERE client=?", (client,))
            token = secrets.token_urlsafe(32)
            db.execute("INSERT INTO sessions VALUES (?,?,?,?)", (token_hash(token), now+(14*DAY if remember else 12*3600), now, 7*DAY if remember else 3600))
            return "ok", token
    def check(self, token):
        if not token or len(token) > 100: return False
        now = int(time.time()); key = token_hash(token)
        with self.lock, self.db() as db:
            row = db.execute("SELECT expires,seen,idle FROM sessions WHERE token=?", (key,)).fetchone()
            if not row: return False
            if row[0] <= now or row[1]+row[2] <= now:
                db.execute("DELETE FROM sessions WHERE token=?", (key,))
                return False
            if now-row[1] >= 60: db.execute("UPDATE sessions SET seen=? WHERE token=?", (now,key))
            return True
    def revoke(self, token, all_devices=False):
        with self.lock, self.db() as db:
            if all_devices: db.execute("DELETE FROM sessions")
            elif token: db.execute("DELETE FROM sessions WHERE token=?", (token_hash(token),))

def configure_store(store):
    global AUTH
    AUTH = store

def store():
    global AUTH
    # Fail closed if started via raw uvicorn; only the launcher provisions a run.
    return AUTH

STYLE = """*{box-sizing:border-box}html{color-scheme:dark}body{margin:0;background:#141618;color:#f2f4f6;font:16px system-ui,-apple-system,sans-serif;min-height:100dvh;display:grid;place-items:center;padding:20px}main{width:min(100%,390px);padding:28px;border:1px solid #363a3e;background:#1e2125;border-radius:18px}h1{font-size:23px;margin:10px 0 6px}p{color:#b7bec7;line-height:1.5;font-size:14px}label{display:block;margin:18px 0 8px}input[type=password]{width:100%;padding:14px;background:#111315;border:1px solid #69737e;border-radius:10px;color:white;font-size:22px;letter-spacing:8px;text-align:center}button,a.action{display:block;width:100%;border:0;border-radius:10px;padding:12px;font-size:15px;font-weight:650;margin-top:12px;text-align:center;text-decoration:none;background:#d3ed96;color:#18200c;cursor:pointer}button.secondary,a.secondary{background:#30353a;color:#f2f4f6}button.danger{background:#653437;color:#fff}small{color:#aeb7c0}input[type=checkbox]{accent-color:#d3ed96}.error{color:#fda4af}.mark{font-size:26px}"""
def page(title, content, status=200):
    return HTMLResponse(f"""<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} · Affiliate Auto Studio</title><style>{STYLE}</style></head><body><main><div class="mark" aria-hidden="true">&#128274;</div><h1>Affiliate Auto Studio</h1>{content}</main></body></html>""", status_code=status,
        headers={"Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})
def login_page(message="", status=200):
    msg = f'<p class="error" role="alert">{html.escape(message)}</p>' if message else ""
    return page("Secure Access", f"""<p>Masukkan passcode 6 digit yang tampil di terminal laptop.</p>{msg}<form method="post" action="/auth/login"><label for="pin">Passcode</label><input id="pin" name="pin" type="password" inputmode="numeric" pattern="[0-9]{{6}}" minlength="6" maxlength="6" required autocomplete="off"><label><input type="checkbox" name="remember" value="1" checked> Ingat perangkat ini (hingga server restart)</label><button type="submit">Buka Studio</button></form><p><small>v0.7.2 · Secure Access</small></p>""", status)
def account_page():
    return page("Secure Access", """<p>Kelola sesi perangkat yang sedang terhubung.</p><a class="action" href="/">Kembali ke Studio</a><form method="post" action="/auth/logout"><button class="secondary">Keluar dari perangkat ini</button></form><form method="post" action="/auth/logout-all"><button class="danger">Keluar dari semua perangkat</button></form><p><small>Passcode baru dibuat saat server direstart. Seluruh sesi lama dicabut. Ingat perangkat berlaku hingga restart atau kedaluwarsa (maks. 14 hari, idle 7 hari).</small></p>""")
def error(message,status):
    return JSONResponse({"detail":message},status_code=status)

async def small_form(request):
    if request.headers.get("content-type","").split(";",1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("Invalid form.")
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks)>512: raise ValueError("Form too large.")
    return parse_qs(chunks.decode("utf-8"), max_num_fields=4, strict_parsing=True)

class SecureAccess:
    def __init__(self, app): self.app = app
    async def __call__(self, scope, receive, send):
        if scope["type"]=="lifespan": return await self.app(scope,receive,send)
        if scope["type"]!="http":
            if scope["type"]=="websocket": await send({"type":"websocket.close","code":1008})
            return
        request = Request(scope, receive)
        media_cache_allowed=False
        async def secure_send(message):
            if message["type"]=="http.response.start":
                headers=[(k,v) for k,v in message.get("headers",[]) if k.lower() not in (b"cache-control",b"x-frame-options",b"x-content-type-options",b"referrer-policy")]
                # Only the authenticated streaming routes may revalidate a
                # private cache. Login, API data, errors and downloads stay no-store.
                cache=b"no-store"
                if media_cache_allowed and message.get("status") in (200,206,304) and (b"cache-control",b"private, no-cache, must-revalidate") in message.get("headers",[]):
                    cache=b"private, no-cache, must-revalidate"
                headers.extend([(b"cache-control",cache),(b"x-frame-options",b"DENY"),(b"x-content-type-options",b"nosniff"),(b"referrer-policy",b"same-origin")])
                message={**message,"headers":headers}
            await send(message)
        async def respond(response): await response(scope,receive,secure_send)
        hosts = request.headers.getlist("host")
        host = hosts[0].lower() if len(hosts)==1 else ""
        client = scope.get("client") or ("",0)
        server = scope.get("server") or ("",0)
        if server[1] != net.ACCESS.port or not net.ACCESS.allows(client[0],server[0],host):
            return await respond(error("Akses jaringan tidak diizinkan.",403))
        method,path=request.method,request.url.path
        origin=request.headers.get("origin")
        if origin and origin != "http://"+host:
            return await respond(error("Origin tidak diizinkan.",403))
        if method not in ("GET","HEAD","OPTIONS") and (request.headers.get("sec-fetch-site") in ("cross-site","same-site") or (request.headers.get("sec-fetch-site") and not origin)):
            return await respond(error("Cross-origin tidak diizinkan.",403))
        auth = store()
        if auth is None or not await run_in_threadpool(auth.ready):
            return await respond(page("Setup required","<p>Jalankan Studio melalui start.bat di laptop. Akses belum dibuka.</p>",503))
        token=request.cookies.get(COOKIE,"")
        signed=await run_in_threadpool(auth.check,token)
        if path=="/auth/login" and method=="POST":
            if origin != "http://"+host:
                return await respond(error("Origin login tidak diizinkan.",403))
            try: data=await small_form(request)
            except (ValueError, UnicodeError):return await respond(error("Form login tidak valid.",400))
            pin=data.get("pin",[""])[0]
            remember=data.get("remember",[""])[0]=="1"
            result,new=await run_in_threadpool(auth.login,pin,client[0],remember)
            if result=="limited":
                response=login_page("Terlalu banyak percobaan. Tunggu hingga 15 menit.",429)
                response.headers["Retry-After"]="900";return await respond(response)
            if result!="ok": return await respond(login_page("Passcode salah.",401))
            await run_in_threadpool(auth.revoke,token)
            response=RedirectResponse("/",303)
            response.set_cookie(COOKIE,new,httponly=True,samesite="strict",secure=False,path="/",max_age=14*DAY if remember else None)
            return await respond(response)
        if not signed:
            if method in ("GET","HEAD") and path in ("/","/auth/login","/auth/account"):
                return await respond(login_page())
            return await respond(error("Sesi belum login atau berakhir.",401))
        media_cache_allowed=(method in ("GET","HEAD") and re.fullmatch(
            r"/api/projects/[a-f0-9]{32}/(?:preview|outputs/[^/]+/video)",path) is not None)
        if path=="/auth/account" and method=="GET":return await respond(account_page())
        if path=="/auth/login" and method=="GET":return await respond(RedirectResponse("/",303))
        if path in ("/auth/logout","/auth/logout-all") and method=="POST":
            if origin != "http://"+host:return await respond(error("Origin logout tidak diizinkan.",403))
            await run_in_threadpool(auth.revoke,token,path.endswith("-all"))
            response=RedirectResponse("/",303);response.delete_cookie(COOKIE,path="/",httponly=True,samesite="strict")
            return await respond(response)
        # Browsers send Origin for unsafe same-origin requests. Reject missing
        # Origin if browser metadata indicates a cross-origin request (above).
        return await self.app(scope,receive,secure_send)
