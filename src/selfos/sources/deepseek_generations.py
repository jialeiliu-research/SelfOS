'''Canonical generation discovery without opening conversation content.'''
import os
import re
from pathlib import Path
from selfos.paths import canonical_path
from selfos.sources.documents import SourceUnavailable

_NAME=re.compile(r'session(?:\.v([1-9][0-9]*))?\.jsonl(?:\.zstd)?\Z')

def generation_version(name):
    match=_NAME.fullmatch(name)
    if match is None:return None
    text=match[1]
    if text is None:return 0
    if len(text)>16:return None
    version=int(text)
    return version if version<=9007199254740991 else None

def discover_generations(root,*,exclusions=(),cancel=lambda:False,max_entries=2000):
    root=Path(root)
    if not root.is_absolute() or not root.is_dir():
        raise SourceUnavailable('invalid_source_request','DeepSeek requires an explicit existing directory')
    root=canonical_path(root)
    if type(max_entries) is not int or not 1<=max_entries<=20000:
        raise SourceUnavailable('invalid_source_request','Invalid DeepSeek discovery allowance')
    if not isinstance(exclusions,(list,tuple)) or any(not isinstance(p,(str,Path)) or not Path(p).is_absolute() for p in exclusions):
        raise SourceUnavailable('invalid_source_request','DeepSeek exclusions must be absolute paths')
    excluded=[canonical_path(p) for p in exclusions];count=0
    def check():
        if cancel():raise SourceUnavailable('cancelled','DeepSeek discovery cancelled')
    def listing(directory):
        nonlocal count
        check();entries=[]
        with os.scandir(directory) as iterator:
            for entry in iterator:
                check();count+=1
                if count>max_entries:
                    raise SourceUnavailable('bounded_read','DeepSeek directory exceeds discovery allowance; narrow the selected root')
                path=Path(entry.path);resolved=canonical_path(path)
                if any(resolved.is_relative_to(rule) for rule in excluded):continue
                if entry.is_symlink() or not resolved.is_relative_to(root):
                    raise SourceUnavailable('unsafe_source','DeepSeek source contains a linked or external path')
                entries.append((entry,resolved))
        return sorted(entries,key=lambda pair:pair[0].name)
    result=[]
    if any(root.is_relative_to(rule) for rule in excluded):return result
    def visit(directory,depth):
        entries=listing(directory);generations={}
        for candidate,path in entries:
            version=generation_version(candidate.name)
            if version is not None and candidate.is_file(follow_symlinks=False):
                generations.setdefault(version,[]).append(str(path))
        if generations:
            newest=max(generations)
            result.append(dict(session_path=str(directory),version=newest,paths=sorted(generations[newest])))
            return
        if depth<2:
            for candidate,path in entries:
                if candidate.is_dir(follow_symlinks=False):visit(path,depth+1)
    visit(root,0)
    check()
    return result
