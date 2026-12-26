"""Metadata-only validation of new source videos; never trims legacy media."""
from decimal import Decimal, InvalidOperation
import json
import subprocess

from .video import binary
from . import resources

MAX_SOURCE_SECONDS = Decimal("60")

class InvalidSource(ValueError):
    pass

def validate_source(path):
    try:
        p = subprocess.run(
            [binary("ffprobe"), "-v", "error", "-protocol_whitelist", "file",
             "-show_entries", "format=duration:stream=codec_type,duration:stream_disposition=attached_pic",
             "-of", "json", str(path.resolve())],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=20, **resources.process_options())
        if p.returncode:
            raise ValueError("ffprobe failed")
        data = json.loads(p.stdout)
        streams = [s for s in data["streams"] if
                   not s.get("disposition", {}).get("attached_pic")]
        if not any(s.get("codec_type") == "video" for s in streams):
            raise ValueError("no video")
        total = Decimal(data["format"]["duration"])
        if not total.is_finite() or total <= 0:
            raise ValueError("invalid duration")
        for stream in streams:
            if stream.get("codec_type") not in ("video", "audio"):
                continue
            try:
                value = Decimal(stream.get("duration", "N/A"))
            except (InvalidOperation, TypeError):
                continue
            if value.is_finite():
                total = max(total, value)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError,
            KeyError, TypeError, InvalidOperation) as exc:
        raise InvalidSource("Durasi video tidak dapat diperiksa. Pastikan file video valid dan FFmpeg tersedia.") from exc
    if total > MAX_SOURCE_SECONDS:
        raise InvalidSource(f"Durasi video {total.normalize():f} detik melebihi batas maksimal 60 detik. Pilih video yang lebih pendek.")
    return total
