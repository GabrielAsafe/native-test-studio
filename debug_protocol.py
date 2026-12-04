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


def source_key(path):
    """Use JVM source metadata instead of guessing the first class in a Groovy file."""
    path=Path(path)
    text=path.read_text(encoding='utf-8-sig')
    # Ignore block comments, including license headers mentioning a package.
    text=re.sub(r'/\*.*?\*/','',text,flags=re.S)
    m=re.search(r'(?m)^\s*package\s+([\w.]+)',text)
    return (m[1].replace('.','/')+'/' if m else '')+path.name


def breakpoint_command(path,line,remove=False):
    key=base64.b64encode(source_key(path).encode()).decode()
    return f'{"clear-source" if remove else "break-source"} {key} {line}'


def breakpoint_store(root):
    import hashlib, os
    base=Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'native-test-studio'/'breakpoints'
    key=hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()
    return base/(key+'.json')


def load_breakpoints(root):
    import json
    root=Path(root).resolve(); store=breakpoint_store(root)
    if not store.exists():return {}
    result={}
    for item in json.loads(store.read_text(encoding='utf-8')):
        path=(root/item['file']).resolve();line=item['line']
        if path.is_relative_to(root) and path.is_file() and path.suffix=='.groovy' and isinstance(line,int) and 1<=line<=len(path.read_text(encoding='utf-8-sig').splitlines()):
            result[(str(path),line)]=source_key(path)
    return result


def save_breakpoints(root,breakpoints):
    import json
    from project import atomic
    root=Path(root).resolve(); store=breakpoint_store(root)
    rows=[{'file':Path(path).relative_to(root).as_posix(),'line':line} for path,line in sorted(breakpoints) if Path(path).is_relative_to(root)]
    atomic(store,json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
