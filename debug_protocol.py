"""Decode the debugger/runner's framed messages and map VM locations to project files."""
import base64
import re
from pathlib import Path


def event(line, prefix):
    if not line.startswith(prefix+'\t'): return None
    parts=line.rstrip('\r\n').split('\t')
    try:return parts[1], [base64.b64decode(x,validate=True).decode('utf-8') for x in parts[2:]]
    except (ValueError,UnicodeError,IndexError):return None


def source_file(root, cls, source):
    if not source or not source.endswith('.groovy'):return None
    root=Path(root)
    name=Path(source.replace('\\','/')).name
    pkg=cls.split('$',1)[0].rpartition('.')[0]
    candidates=[]
    for folder in ('Include/scripts/groovy','Scripts','Keywords','Test Suites'):
        for path in (root/folder).rglob(name):
            if not path.resolve().is_relative_to(root.resolve()):continue
            try:text=path.read_text(encoding='utf-8-sig')
            except (OSError,UnicodeError):continue
            m=re.search(r'(?m)^\s*package\s+([\w.]+)',text)
            if (m[1] if m else '')==pkg:candidates.append(path)
    return candidates[0] if len(candidates)==1 else None
