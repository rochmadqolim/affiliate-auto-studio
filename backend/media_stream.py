"""Private, single-representation MP4 streaming with bounded disk reads."""
from email.utils import formatdate, parsedate_to_datetime
import re

import anyio
from fastapi import HTTPException, Request
from starlette.responses import Response, StreamingResponse

CHUNK_BYTES = 256 * 1024

def media_version(path):
    stat = path.stat()
    return f"{stat.st_mtime_ns:x}-{stat.st_size:x}"

def _date_matches(value, stat):
    try:
        return int(parsedate_to_datetime(value).timestamp()) >= int(stat.st_mtime)
    except (ValueError, TypeError, OverflowError, AttributeError):
        return False

def _stream_range(value, size):
    """None = ignore unsupported/malformed Range; () = unsatisfiable."""
    match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", value.strip(), re.I)
    if not match or not any(match.groups()):
        return None
    a, b = match.groups()
    if not a:
        count = int(b)
        return (max(0, size-count), size-1) if count and size else ()
    start = int(a)
    end = min(int(b), size-1) if b else size-1
    return (start, end) if start < size and start <= end else ()

async def _read(path, start, count):
    async with await anyio.open_file(path, "rb") as source:
        await source.seek(start)
        while count:
            chunk = await source.read(min(CHUNK_BYTES, count))
            if not chunk:
                break
            count -= len(chunk)
            yield chunk

def stream_video(path, request: Request, version=None):
    try:
        stat = path.stat()
    except OSError as exc:
        raise HTTPException(404, "Video belum tersedia.") from exc
    identity = f"{stat.st_mtime_ns:x}-{stat.st_size:x}"
    if version is not None and version != identity:
        raise HTTPException(404, "Versi preview berubah. Buka ulang project.")
    etag = f'"{identity}"'
    headers = {"Accept-Ranges": "bytes", "ETag": etag,
               "Last-Modified": formatdate(stat.st_mtime, usegmt=True),
               "Cache-Control": "private, no-cache, must-revalidate", "Vary": "Cookie"}
    size = stat.st_size
    conditional = request.headers.get("if-none-match")
    if conditional and any(tag.strip().removeprefix("W/") in (etag, "*")
                           for tag in conditional.split(",")):
        return Response(status_code=304, headers=headers)
    if not conditional and _date_matches(request.headers.get("if-modified-since"), stat):
        return Response(status_code=304, headers=headers)
    headers["Content-Length"] = str(size)
    if request.method == "HEAD":
        return Response(headers=headers, media_type="video/mp4")
    requested = request.headers.get("range")
    if_range = request.headers.get("if-range")
    if requested and (not if_range or if_range == etag or _date_matches(if_range, stat)):
        part = _stream_range(requested, size)
        if part == ():
            headers.update({"Content-Range": f"bytes */{size}", "Content-Length": "0"})
            return Response(status_code=416, headers=headers)
        if part is not None:
            start, end = part
            count = end-start+1
            headers.update({"Content-Range": f"bytes {start}-{end}/{size}", "Content-Length": str(count)})
            return StreamingResponse(_read(path, start, count), status_code=206, media_type="video/mp4", headers=headers)
    return StreamingResponse(_read(path, 0, size), media_type="video/mp4", headers=headers)
