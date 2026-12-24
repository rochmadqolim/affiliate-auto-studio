"""Read-only offline changelog. Plain text only; no HTML rendering."""
import re
from pathlib import Path

HEADER=re.compile(r'^#{1,3}\s+(?:\[)?(v\d+\.\d+\.\d+(?:\.\d+)?)(?:\])?(?:\s*(?:[—–:-])\s*(.*))?\s*$')
DATE=re.compile(r'^(.*?)\s+\((\d{4}-\d{2}-\d{2})\)$')

def parse(text):
    entries={};active=None
    for raw in text.splitlines():
        line=raw.strip()
        m=HEADER.fullmatch(line)
        if m:
            version=m.group(1)
            if version in entries:active=None;continue
            title=(m.group(2) or '').strip();date=None
            match=DATE.fullmatch(title)
            if match:title,date=match.groups()
            active={'version':version,'name':title,'date':date,'features':[]}
            entries[version]=active
        elif line.startswith('#'):
            active=None
        elif active is not None and line.startswith(('- ','* ')):
            item=line[2:].strip()
            if item and len(active['features'])<100:active['features'].append(item[:2000])
    return sorted(entries.values(),key=lambda r:tuple(map(int,r['version'][1:].split('.'))),reverse=True)

def read(root:Path):
    path=root/'CHANGELOG.md'
    if not path.is_file() or path.is_symlink() or path.stat().st_size>1024*1024:
        raise ValueError('CHANGELOG.md tidak tersedia atau tidak valid.')
    return parse(path.read_text(encoding='utf-8-sig'))
