"""Launcher-local network policy; no external services or firewall changes."""
from __future__ import annotations
import ipaddress
import os
import socket
import re
import subprocess
from pathlib import Path

PORT=8000
LOCAL_HOSTS=("localhost","127.0.0.1","[::1]")
# Explicit RFC1918 rather than is_private (which includes reserved/documentation ranges).
PRIVATE=(ipaddress.IPv4Network("10.0.0.0/8"),ipaddress.IPv4Network("172.16.0.0/12"),
         ipaddress.IPv4Network("192.168.0.0/16"))
MODE_ENV="AAS_LAUNCH_MODE"
HOSTS_ENV="AAS_NETWORK_HOSTS"


def private_ipv4(value):
    try:addr=ipaddress.ip_address(value)
    except ValueError:return False
    return isinstance(addr,ipaddress.IPv4Address) and any(addr in network for network in PRIVATE)


def ipconfig_addresses(output):
    # "IPv4" survives localization in Windows ipconfig labels; ignore gateways.
    return {ip for line in output.splitlines() if "ipv4" in line.lower()
            for ip in re.findall(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b",line)
            if private_ipv4(ip)}


def detect_lan_ips():
    """Return every discoverable RFC1918 interface address; no external socket connection."""
    ips=set()
    found_adapters=False
    if os.name=="nt":
        # ipconfig is authoritative on Windows, including multi-adapter
        # machines. Hostname lookup may return old or DNS-only addresses.
        command=Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32"/"ipconfig.exe"
        try:
            result=subprocess.run([str(command)],capture_output=True,text=True,errors="replace",timeout=5)
            if result.returncode==0:
                ips=ipconfig_addresses(result.stdout)
                found_adapters=True
        except (OSError,subprocess.SubprocessError):pass
    if not found_adapters:
        for name in {socket.gethostname(),socket.getfqdn()}:
            try:
                for entry in socket.getaddrinfo(name,None,socket.AF_INET,socket.SOCK_STREAM):
                    address=entry[4][0]
                    if private_ipv4(address):ips.add(address)
            except OSError:pass
    # Typical Wi-Fi addresses first, then other private adapters; show all,
    # because hostname resolution may include VPN/virtual adapters.
    return sorted(ips,key=lambda ip:(not ip.startswith("192.168."),int(ipaddress.IPv4Address(ip))))


def configure_mode(mode,ips):
    if mode not in ("local","network"):raise ValueError("Unknown launcher mode.")
    os.environ[MODE_ENV]=mode
    os.environ[HOSTS_ENV]=",".join(ip for ip in ips if private_ipv4(ip)) if mode=="network" else ""


def current_mode():
    mode=os.environ.get(MODE_ENV,"")
    return mode if mode in ("local","network") else None


def configured_hosts():
    hosts=list(LOCAL_HOSTS)
    if current_mode()=="network":
        hosts.extend(ip for ip in os.environ.get(HOSTS_ENV,"").split(",") if private_ipv4(ip))
    return list(dict.fromkeys(hosts))


def launcher_hosts(legacy_hosts):
    """Only override custom TrustedHost settings for explicit launcher modes."""
    if current_mode() is None:return legacy_hosts
    return configured_hosts()


def launcher_origins(legacy_origins):
    """Use exact origins matching the launcher port, not a wildcard or any private host."""
    if current_mode() is None:return legacy_origins
    return {f"http://{host}:{PORT}" for host in configured_hosts()}


def launcher_client_allowed(client_host):
    """Direct launcher connections are limited to loopback or RFC1918 clients.

    Not authentication: other devices on the private network can access the app.
    Standalone uvicorn retains the user's previous policy.
    """
    mode=current_mode()
    if mode is None:return True
    try:
        addr=ipaddress.ip_address(client_host)
        if isinstance(addr,ipaddress.IPv6Address) and addr.ipv4_mapped:
            addr=addr.ipv4_mapped
    except ValueError:return False
    return addr.is_loopback or (mode=="network" and private_ipv4(str(addr)))
