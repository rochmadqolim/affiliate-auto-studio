"""Explicit, IPv4-only listener selection. No wildcard or automatic LAN fallback."""
from __future__ import annotations
import ipaddress
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
from dataclasses import dataclass

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".env.aas"
TAILNET = ipaddress.IPv4Network("100.64.0.0/10")
PRIVATE = tuple(ipaddress.IPv4Network(x) for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
MODES = ("local", "private", "lan", "all")

def in_ranges(ip, ranges):
    try:
        addr = ipaddress.IPv4Address(ip)
        return any(addr in r for r in ranges)
    except (ValueError, TypeError): return False

def read_config(path=CONFIG):
    result = {"AAS_PORT": "8765", "AAS_ACCESS_MODE": "private", "AAS_AUTH_ENABLED": "true", "AAS_LAN_IP": ""}
    if path.is_file():
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"): continue
            key, sep, val = line.partition("=")
            if not sep or key.strip() not in result:
                raise ValueError(f"Invalid .env.aas line {number}")
            result[key.strip()] = val.strip()
    for key in result:
        if key in os.environ: result[key] = os.environ[key]
    port = int(result["AAS_PORT"])
    if not 1024 <= port <= 65535: raise ValueError("AAS_PORT must be 1024-65535.")
    if result["AAS_ACCESS_MODE"] not in MODES: raise ValueError("Invalid AAS_ACCESS_MODE.")
    if result["AAS_AUTH_ENABLED"].lower() != "true":
        raise ValueError("Authentication is mandatory in v0.5.5.1.")
    if result["AAS_LAN_IP"] and not in_ranges(result["AAS_LAN_IP"], PRIVATE):
        raise ValueError("AAS_LAN_IP must be a private IPv4 address of this computer.")
    return port, result["AAS_ACCESS_MODE"], result["AAS_LAN_IP"]

def tailscale_ip():
    candidates = []
    if os.name == "nt":
        for key in ("ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(key):
                candidates.append(Path(os.environ[key]) / "Tailscale" / "tailscale.exe")
    exe = shutil.which("tailscale") or next((str(p) for p in candidates if p.is_file()), None)
    if not exe: return None
    try:
        res = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, errors="replace", timeout=8)
        if res.returncode: return None
        info = json.loads(res.stdout)
        if info.get("BackendState") != "Running": return None
        own = info.get("Self") or {}
        return next((ip for ip in (own.get("TailscaleIPs") or info.get("TailscaleIPs") or []) if in_ranges(ip, (TAILNET,))), None)
    except (OSError, ValueError, subprocess.SubprocessError): return None

@dataclass(frozen=True)
class LanCandidate:
    name: str
    ip: str

# Get-NetAdapter -Physical excludes VPN/virtual adapters by default.
# Only assigned, Preferred, non-SkipAsSource RFC1918 IPv4 addresses on
# connected physical adapters are eligible for automatic selection.
WINDOWS_LAN_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$addresses = @(Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.AddressState -eq 'Preferred' -and -not $_.SkipAsSource })
$rows = @(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' } | ForEach-Object {
    $adapter = $_
    $addresses | Where-Object { $_.InterfaceIndex -eq $adapter.ifIndex } |
        ForEach-Object { [pscustomobject]@{Name=$adapter.Name; IP=$_.IPAddress} }
})
ConvertTo-Json -InputObject $rows -Compress
"""

def parse_lan_candidates(raw):
    rows = json.loads(raw)
    if not isinstance(rows, list):
        raise ValueError("Format hasil deteksi LAN tidak valid.")
    found = {}
    for row in rows:
        if not isinstance(row, dict): continue
        name, ip = row.get("Name"), row.get("IP")
        if not isinstance(name, str) or not isinstance(ip, str) or not in_ranges(ip, PRIVATE):
            continue
        name = "".join(c if c.isprintable() else " " for c in name).strip()[:100] or "Adapter"
        found.setdefault(ip, LanCandidate(name, ip))
    return sorted(found.values(), key=lambda c: (c.name.casefold(), int(ipaddress.IPv4Address(c.ip))))

def detect_lan_candidates():
    if os.name != "nt":
        raise RuntimeError("Deteksi otomatis LAN tersedia di Windows. Gunakan --lan-ip untuk IPv4 laptop.")
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    try:
        result = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", WINDOWS_LAN_SCRIPT],
                                capture_output=True, encoding="utf-8-sig", errors="strict", timeout=15)
        if result.returncode:
            raise RuntimeError("PowerShell tidak dapat mendeteksi adapter LAN.")
        return parse_lan_candidates(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Deteksi LAN gagal. Gunakan --lan-ip atau --mode local.") from exc

def select_lan_ip(manual="", *, interactive=False, ask=input, show=print):
    if manual:
        if not in_ranges(manual, PRIVATE):
            raise ValueError("LAN memerlukan IPv4 privat laptop, bukan IP publik atau Tailscale.")
        # bind_sockets validates that this address is actually assigned.
        return LanCandidate("Manual override", manual)
    candidates = detect_lan_candidates()
    if not candidates:
        raise RuntimeError("Tidak ada IPv4 LAN privat aktif. Sambungkan Wi-Fi/Ethernet, gunakan --lan-ip, atau --mode local.")
    if len(candidates) == 1:
        return candidates[0]
    if not interactive:
        raise RuntimeError("Beberapa adapter LAN aktif. Jalankan secara interaktif atau tentukan --lan-ip.")
    show("Pilih satu adapter LAN untuk akses Studio:")
    for i, candidate in enumerate(candidates, 1):
        show(f"  {i}. {candidate.name}: {candidate.ip}")
    while True:
        value = ask("Nomor adapter (Enter = batal): ").strip()
        if not value:
            raise RuntimeError("Startup dibatalkan.")
        if value.isascii() and value.isdigit() and len(value) <= 6 and 1 <= int(value) <= len(candidates):
            return candidates[int(value) - 1]
        show("Pilihan tidak valid.")

@dataclass(frozen=True)
class Access:
    port: int = 8765
    mode: str = "local"
    tail: str | None = None
    lan: str | None = None
    @property
    def addresses(self):
        return tuple(dict.fromkeys(x for x in ("127.0.0.1", self.tail, self.lan) if x))
    @property
    def hosts(self):
        return tuple(f"{x}:{self.port}" for x in (*self.addresses, "localhost"))
    def allows(self, client, server, host):
        if host not in self.hosts: return False
        try: client = str(ipaddress.IPv4Address(client))
        except (ValueError, TypeError): return False
        # HTTP Host must correspond to the actual listener, preventing rebinding.
        dest = host.rsplit(":", 1)[0]
        if dest == "localhost": dest = "127.0.0.1"
        if server != dest or server not in self.addresses: return False
        if server == "127.0.0.1": return client.startswith("127.")
        if server == self.tail: return in_ranges(client, (TAILNET,))
        if server == self.lan: return in_ranges(client, PRIVATE)
        return False

def choose_access(port, mode, lan_ip=""):
    if mode not in MODES:
        raise ValueError("Mode akses tidak valid.")
    if mode in ("lan", "all") and not in_ranges(lan_ip, PRIVATE):
        raise ValueError("Pilih IPv4 LAN privat sebelum binding.")
    tail = tailscale_ip() if mode in ("private", "all") else None
    lan = lan_ip or None if mode in ("lan", "all") else None
    return Access(port, mode, tail, lan)

# Only the in-process launcher may expand listener policy. Standalone imports are
# local-only even if launched manually with --host 0.0.0.0.
ACCESS = Access()
def configure(access):
    global ACCESS
    ACCESS = access

def bind_sockets(access):
    sockets = []
    try:
        for ip in access.addresses:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sockets.append(sock)
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((ip, access.port))
            sock.listen(128)
            sock.setblocking(False)
        return sockets
    except BaseException:
        for sock in sockets: sock.close()
        raise
