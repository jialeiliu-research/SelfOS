"""Bounded live discovery. Restarting discovery never advances message positions."""
import os
import threading
import uuid
from collections import OrderedDict,deque
from pathlib import Path
from selfos.paths import canonical_path
from selfos.knowledge.identity import digest
from selfos.sources.documents import SourceUnavailable
from selfos.sources.deepseek_generations import generation_version
from selfos.sources.deepseek_logs import read_header

_builders=OrderedDict()
_lock=threading.RLock()

def stat_seal(path):
    value=Path(path).stat()
    return [value.st_size,value.st_mtime_ns,value.st_ctime_ns]

def check_catalog(catalog,directories,cancel):
    for path,seal in directories:
        if cancel():raise SourceUnavailable('cancelled','DeepSeek discovery cancelled')
        if stat_seal(path)!=seal:raise SourceUnavailable('source_changed','DeepSeek directory changed')
    for session in catalog:
        for path,seal in zip(session['paths'],session['seals']):
            if cancel():raise SourceUnavailable('cancelled','DeepSeek discovery cancelled')
            if stat_seal(path)!=seal:raise SourceUnavailable('source_changed','DeepSeek generation changed')

class Builder:
    def __init__(self,root,selection):
        self.root=root;self.selection=selection;self.key=digest([str(root),selection])
        self.queue=deque([(root,0)]);self.active=None;self.catalog=[];self.directories=[]
        self.excluded=[canonical_path(path) for path in selection['exclusions']+selection.get('privacy_exclusions',[])]
        self.count=0;self.bytes=0
    def close(self):
        if self.active is not None:self.active['iterator'].close();self.active=None
    def step(self,cancel):
        budget=2000
        while budget and (self.queue or self.active):
            if cancel():raise SourceUnavailable('cancelled','DeepSeek discovery cancelled')
            if self.active is None:
                path,depth=self.queue.popleft()
                if any(path.is_relative_to(rule) for rule in self.excluded):continue
                self.directories.append([str(path),stat_seal(path)])
                self.active=dict(path=path,depth=depth,iterator=os.scandir(path),children=[],generations={})
            current=self.active
            try:entry=next(current['iterator'])
            except StopIteration:
                current['iterator'].close();self.active=None
                if current['generations']:
                    version=max(current['generations']);paths=sorted(current['generations'][version])
                    session=dict(session_path=str(current['path']),version=version,paths=paths,seals=[stat_seal(p) for p in paths])
                    if version==4:
                        try:
                            head=read_header(paths[0],cancel=cancel)
                            session['copy_key']=digest([head['id'],head.get('cwd','')])
                        except SourceUnavailable as error:
                            if error.code=='cancelled':raise
                    self.catalog.append(session)
                elif current['depth']<2:
                    self.queue.extend((path,current['depth']+1) for path in sorted(current['children']))
                continue
            budget-=1;path=Path(entry.path);resolved=canonical_path(path)
            if any(resolved.is_relative_to(rule) for rule in self.excluded):continue
            if entry.is_symlink() or not resolved.is_relative_to(self.root):
                raise SourceUnavailable('unsafe_source','DeepSeek source contains a linked or external path')
            version=generation_version(entry.name)
            keep=entry.is_dir(follow_symlinks=False) and current['depth']<2
            if keep:current['children'].append(resolved)
            elif version is not None and entry.is_file(follow_symlinks=False):
                current['generations'].setdefault(version,[]).append(str(resolved));keep=True
            if keep:
                self.count+=1;self.bytes+=len(str(resolved).encode('utf-8'))+256
                if self.count>20000 or self.bytes>4*1024*1024:
                    raise SourceUnavailable('bounded_read','DeepSeek metadata catalog exceeds storage allowance')
        done=not self.queue and self.active is None
        if done:
            self.catalog.sort(key=lambda session:session['session_path'])
            check_catalog(self.catalog,self.directories,cancel)
        return done

def advance_catalog(root,selection,token,cancel):
    with _lock:
        builder=_builders.get(token)
        if builder is None:
            token=uuid.uuid4().hex;builder=Builder(root,selection)
            _builders[token]=builder
            while len(_builders)>4:_builders.popitem(last=False)[1].close()
        elif builder.key!=digest([str(root),selection]):
            raise SourceUnavailable('invalid_source_request','DeepSeek discovery does not match selection')
        _builders.move_to_end(token)
        try:done=builder.step(cancel)
        except (ValueError,OSError):
            builder.close();_builders.pop(token,None);raise
        if done:
            _builders.pop(token,None)
            return None,builder.catalog,builder.directories
        return token,None,None
