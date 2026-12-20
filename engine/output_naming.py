"""Shared output names, safe for local Windows files and HTTP attachments."""
from datetime import datetime
import re
from urllib.parse import quote

def output_stem(settings, when=None):
    product=re.sub(r"[^\w-]+","_",str(settings.get("product","")),flags=re.UNICODE).strip("_-")[:65].rstrip("_-") or "Produk"
    framework=str(settings.get("framework","AIDA"))
    if settings.get("content_mode")=="sharing": framework="Sharing"
    elif framework not in {"AIDA","PAS","BAB"}:framework="AIDA"
    stamp=(when or datetime.now()).strftime("%Y%m%d_%H%M%S")
    return f"{product}_{framework}_{stamp}"

def attachment(filename):
    return "attachment; filename*=UTF-8''"+quote(filename,safe="")
