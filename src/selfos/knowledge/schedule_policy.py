"""Schedule domain validation and deadlines; never scan or start work."""
import math
from pathlib import PurePosixPath,PureWindowsPath

def default_config():
    return dict(version=1,enabled=False,entries=[],interval_minutes=60,max_requests=6)

def _entries(value):
    if not isinstance(value,list) or len(value)>20:raise ValueError('Invalid schedule sources')
    result=[]
    for item in value:
        if not isinstance(item,dict) or set(item)!={'kind','path'}:raise ValueError('Invalid schedule source')
        kind,path=item['kind'],item['path']
        if kind not in ('directory','opencode_database','deepseek_directory') or not isinstance(path,str) or not path or not (PurePosixPath(path).is_absolute() or PureWindowsPath(path).is_absolute()):
            raise ValueError('Invalid schedule source')
        if item in result:raise ValueError('Duplicate schedule source')
        result.append(dict(item))
    return result

def validate_config(value,allowed_entries):
    if not isinstance(value,dict) or set(value)!=set(default_config()):raise ValueError('Invalid schedule configuration')
    if type(value['version']) is not int or value['version']!=1 or type(value['enabled']) is not bool:
        raise ValueError('Invalid schedule version or enable flag')
    if type(value['interval_minutes']) is not int or value['interval_minutes'] not in (15,60,360,1440):
        raise ValueError('Invalid schedule frequency')
    if type(value['max_requests']) is not int or not 1<=value['max_requests']<=12:raise ValueError('Invalid schedule allowance')
    entries=_entries(value['entries']);allowed=_entries(allowed_entries)
    if (value['enabled'] and not entries) or any(item not in allowed for item in entries):raise ValueError('Schedule sources must be selected sources')
    return {**value,'entries':entries}

def _time(value):
    return type(value) in (int,float) and 0<=value<=253402300799 and math.isfinite(value)

def validate_state(value):
    if not isinstance(value,dict) or set(value)!={'version','next_run','last_result'} or type(value['version']) is not int or value['version']!=1:
        raise ValueError('Invalid schedule state')
    if value['next_run'] is not None and not _time(value['next_run']):raise ValueError('Invalid schedule deadline')
    result=value['last_result']
    if result is not None:
        if not isinstance(result,dict) or set(result)!={'status','finished_at','job_id','completed'}:
            raise ValueError('Invalid schedule result')
        if result['status'] not in ('completed','failed','stopped','empty','indexing','deferred','invalid') or not _time(result['finished_at']):
            raise ValueError('Invalid schedule outcome')
        if result['job_id'] is not None and (not isinstance(result['job_id'],str) or len(result['job_id'])>64):raise ValueError('Invalid schedule job')
        if type(result['completed']) is not int or result['completed']<0:raise ValueError('Invalid schedule completed count')
    return {**value,'last_result':None if result is None else dict(result)}

def decision(config,state,now,busy):
    try:
        config=validate_config(config,config.get('entries',[]));state=validate_state(state)
        if not _time(now) or type(busy) is not bool:raise ValueError('Invalid clock or job state')
        if not config['enabled']:return dict(action='disabled',next_run=None)
        deadline=state['next_run']
        if deadline is None:raise ValueError('Enabled schedule needs a deadline')
        if now<deadline:return dict(action='not_due',next_run=deadline)
        return dict(action='busy' if busy else 'ready',next_run=now+(60 if busy else config['interval_minutes']*60))
    except (ValueError,TypeError,AttributeError):
        return dict(action='invalid',next_run=None)
