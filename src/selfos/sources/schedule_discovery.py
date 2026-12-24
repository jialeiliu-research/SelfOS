"""Resumable bounded directory metadata discovery, without source body reads."""
import os
from pathlib import Path
from selfos.sources.selection import allowed_source,validate_selection

class DirectoryCursor:
    def __init__(self,selection,state=None):
        self.selection=validate_selection(selection);self.closed=False
        if state is None:
            roots=[Path(root) for root in self.selection['roots']]
            roots=[root for root in roots if not any(root!=other and root.is_relative_to(other) for other in roots)]
            frames=[dict(path=str(root),offset=0) for root in reversed(roots)]
        else:
            if not isinstance(state,dict) or set(state)!={'version','frames'} or type(state['version']) is not int or state['version']!=1:
                raise ValueError('Invalid discovery cursor')
            frames=state['frames']
            if not isinstance(frames,list) or len(frames)>128:raise ValueError('Invalid discovery depth')
        self.frames=[]
        for frame in frames:
            if not isinstance(frame,dict) or set(frame)!={'path','offset'} or not isinstance(frame['path'],str) or not Path(frame['path']).is_absolute() or not allowed_source(frame['path'],self.selection):
                raise ValueError('Discovery cursor is outside selected sources')
            if type(frame['offset']) is not int or not 0<=frame['offset']<=1000000000:raise ValueError('Invalid discovery offset')
            self.frames.append({**frame,'skip':frame['offset'],'iterator':None})

    def __enter__(self):return self
    def __exit__(self,*args):self.close()

    def close(self):
        for frame in self.frames:
            if frame['iterator'] is not None:frame['iterator'].close()
        self.closed=True

    def state(self):
        return dict(version=1,frames=[dict(path=frame['path'],offset=frame['offset']) for frame in self.frames])

    def next_batch(self,*,entry_limit=2000,file_limit=2):
        if self.closed:raise RuntimeError('Discovery cursor is closed')
        if type(entry_limit) is not int or not 1<=entry_limit<=2000 or type(file_limit) is not int or not 1<=file_limit<=2:
            raise ValueError('Invalid discovery limits')
        found=[];warnings=[];scanned=0
        def warning(code,path):
            if len(warnings)<10:warnings.append(dict(code=code,path=str(path)))
        def pop():
            frame=self.frames.pop()
            if frame['iterator'] is not None:frame['iterator'].close()
        while self.frames and scanned<entry_limit and len(found)<file_limit:
            frame=self.frames[-1];directory=Path(frame['path'])
            if not allowed_source(directory,self.selection) or directory.is_symlink() or (hasattr(directory,'is_junction') and directory.is_junction()):
                warning('excluded_or_link',directory);pop();continue
            try:
                if frame['iterator'] is None:frame['iterator']=os.scandir(directory)
                item=next(frame['iterator']);scanned+=1
                if frame['skip']:
                    frame['skip']-=1;continue
                frame['offset']+=1;path=Path(item.path)
                if item.is_symlink() or (hasattr(path,'is_junction') and path.is_junction()):
                    warning('symlink',path);continue
                if not allowed_source(path,self.selection):continue
                if item.is_dir(follow_symlinks=False):
                    if len(self.frames)>=128:warning('depth_limit',path)
                    else:self.frames.append(dict(path=str(path),offset=0,skip=0,iterator=None))
                elif item.is_file(follow_symlinks=False) and path.suffix.lower()=='.jsonl':
                    if item.stat(follow_symlinks=False).st_size>8*1024*1024:warning('oversize',path)
                    else:found.append(str(path))
            except StopIteration:pop()
            except OSError:
                warning('unavailable',directory);pop()
        return dict(files=found,scanned=scanned,complete=not self.frames,warnings=warnings)
